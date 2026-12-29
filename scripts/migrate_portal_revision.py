"""Create only the shared revision counter, without changing existing records."""
import os
import sys
import argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from models import db


def migrate_portal_revision(engine, apply=False):
    missing = 'portal_revisions' not in inspect(engine).get_table_names()
    if not apply:
        return dict(missing_table=missing)
    with engine.begin() as connection:
        db.metadata.create_all(connection, tables=[db.metadata.tables['portal_revisions']], checkfirst=True)
        if engine.dialect.name == 'postgresql':
            connection.execute(text('ALTER TABLE portal_revisions ENABLE ROW LEVEL SECURITY'))
        connection.execute(text('INSERT INTO portal_revisions (id,revision) VALUES (1,0) ON CONFLICT (id) DO NOTHING'))
    return dict(applied=True, created=missing, existing_records_unchanged=True)


if __name__ == '__main__':
    from dotenv import load_dotenv
    load_dotenv()
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    url=make_url(os.environ['DATABASE_URL'])
    if url.drivername.startswith('postgres'):
        url=url.set(drivername='postgresql+psycopg2')
    engine=create_engine(url)
    try:
        print(migrate_portal_revision(engine,args.apply))
    finally:
        engine.dispose()
