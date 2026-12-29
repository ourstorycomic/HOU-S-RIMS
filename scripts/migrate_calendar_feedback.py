"""Add only private calendar feedback tables; leave all existing records unchanged."""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from models import db

TABLES = ('meeting_responses', 'meeting_attachments')


def migrate_calendar_feedback(engine, apply=False):
    existing = set(inspect(engine).get_table_names())
    if not {'users', 'meetings'} <= existing:
        raise RuntimeError('Cần cơ sở dữ liệu HOU S-RIMS đã có bảng users và meetings.')
    missing = [name for name in TABLES if name not in existing]
    if not apply:
        return dict(missing_tables=missing, existing_records_unchanged=True)
    with engine.begin() as connection:
        if engine.dialect.name == 'postgresql':
            connection.execute(text("SET LOCAL lock_timeout = '5s'"))
        db.metadata.create_all(connection, tables=[db.metadata.tables[name] for name in TABLES], checkfirst=True)
        if engine.dialect.name == 'postgresql':
            for name in TABLES:
                # Only the trusted backend database role accesses these internal tables.
                connection.execute(text(f'ALTER TABLE {name} ENABLE ROW LEVEL SECURITY'))
    return dict(applied=True, created_tables=missing, existing_records_unchanged=True)


if __name__ == '__main__':
    from dotenv import load_dotenv
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    url = os.getenv('DATABASE_URL') or os.getenv('SUPABASE_DB_URL')
    if not url:
        raise RuntimeError('Cần cấu hình DATABASE_URL cho môi trường cần nâng cấp.')
    parsed = make_url(url)
    if parsed.drivername.startswith(('postgres', 'postgresql')):
        parsed = parsed.set(drivername='postgresql+psycopg2')
    engine = create_engine(parsed)
    try:
        print(migrate_calendar_feedback(engine, apply=args.apply))
    finally:
        engine.dispose()
