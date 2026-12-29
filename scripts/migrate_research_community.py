"""Add the shared discussion and enroll existing approved participants, idempotently."""
import argparse
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, inspect, select, literal, func, text
from sqlalchemy.engine import make_url
from models import db, ResearchCommunityMember
from research_community import eligible_ids

TABLES = ('research_community_members', 'research_community_messages')


def migrate_research_community(engine, apply=False):
    existing = set(inspect(engine).get_table_names())
    if not {'users', 'topics', 'groups', 'group_members'} <= existing:
        raise RuntimeError('Cần cơ sở dữ liệu HOU S-RIMS hiện có.')
    missing = [name for name in TABLES if name not in existing]
    if not apply:
        return dict(missing_tables=missing, existing_records_unchanged=True)
    with engine.begin() as connection:
        if engine.dialect.name == 'postgresql':
            connection.execute(text("SET LOCAL lock_timeout = '5s'"))
        db.metadata.create_all(connection, tables=[db.metadata.tables[name] for name in TABLES], checkfirst=True)
        if engine.dialect.name == 'postgresql':
            from sqlalchemy.dialects.postgresql import insert
            for name in TABLES:
                connection.execute(text(f'ALTER TABLE {name} ENABLE ROW LEVEL SECURITY'))
        else:
            from sqlalchemy.dialects.sqlite import insert
        ids = eligible_ids()
        statement = insert(ResearchCommunityMember).from_select(
            ['user_id', 'joined_at', 'last_read_message_id'],
            select(ids.c.id, func.current_timestamp(), literal(0)).where(ids.c.id.is_not(None))
        ).on_conflict_do_nothing(index_elements=['user_id'])
        added = connection.execute(statement).rowcount
    return dict(applied=True, created_tables=missing, enrolled=added, existing_records_unchanged=True)


if __name__ == '__main__':
    from dotenv import load_dotenv
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    url = make_url(os.environ['DATABASE_URL'])
    if url.drivername.startswith('postgres'):
        url = url.set(drivername='postgresql+psycopg2')
    engine = create_engine(url)
    try:
        print(migrate_research_community(engine, apply=args.apply))
    finally:
        engine.dispose()
