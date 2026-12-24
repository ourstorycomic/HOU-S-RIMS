"""Add compatible tables/indexes; refuse ambiguous duplicate records before changing data."""
import sys,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import inspect,text,Index,Text

RULES=[('group_members',('group_id','student_id'),'uq_group_student'),('topics',('group_id','batch_id'),'uq_group_batch_topic'),
       ('council_members',('council_id','mentor_id'),'uq_council_member'),('evaluations',('council_id','topic_id','evaluator_id'),'uq_independent_grade')]
ADDED_COLUMNS = {'achievements': ('achieved_on',), 'profile_evidence': ('source_urls',)}

def migrate(engine,metadata,apply=False):
    inspector=inspect(engine);tables=set(inspector.get_table_names());issues=[]
    with engine.connect() as connection:
        for table,columns,name in RULES:
            if table not in tables:continue
            names=', '.join(columns);nonnull=' AND '.join(f'{col} IS NOT NULL' for col in columns)
            rows=connection.execute(text(f'SELECT {names},COUNT(*) AS duplicates FROM {table} WHERE {nonnull} GROUP BY {names} HAVING COUNT(*)>1')).fetchall()
            if rows:issues.append({'table':table,'duplicate_keys':[list(r) for r in rows]})
        if 'users' in tables:
            duplicates = connection.execute(text("SELECT COUNT(*) FROM (SELECT lower(trim(student_id)) FROM users WHERE trim(coalesce(student_id,''))<>'' GROUP BY lower(trim(student_id)) HAVING COUNT(*)>1) AS duplicate_student_ids")).scalar_one()
            if duplicates:
                issues.append({'table':'users','duplicate_student_id_groups':duplicates})
    if issues:raise RuntimeError(f'Duplicates require review; no migration was applied: {issues}')
    missing_columns = {}
    for table, columns in ADDED_COLUMNS.items():
        if table in tables:
            existing = {column['name'] for column in inspector.get_columns(table)}
            missing = [column for column in columns if column not in existing]
            if missing:
                missing_columns[table] = missing
    if not apply:
        return {'missing_tables':sorted(set(metadata.tables)-tables),'duplicate_keys':[], 'missing_columns':missing_columns}
    metadata.create_all(engine)
    # SQLite cannot reflect expression indexes through SQLAlchemy's has_index.
    with engine.begin() as connection:
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_student_id ON users (nullif(lower(trim(student_id)), ''))"))
    for table,columns,name in RULES:
        existing={i['name'] for i in inspect(engine).get_indexes(table)}
        if name not in existing:
            index=next((i for i in metadata.tables[table].indexes if i.name==name),None)
            if index is None:index=Index(name,*[metadata.tables[table].c[c] for c in columns],unique=True)
            index.create(engine,checkfirst=True)
    with engine.begin() as connection:
        if engine.dialect.name == 'postgresql' and 'batches' in tables:
            guidance = next((column for column in inspector.get_columns('batches') if column['name']=='guidance_doc'),None)
            if guidance and not isinstance(guidance['type'],Text):
                connection.execute(text('ALTER TABLE batches ALTER COLUMN guidance_doc TYPE TEXT'))
        for table, columns in missing_columns.items():
            for column in columns:
                column_type = metadata.tables[table].c[column].type.compile(dialect=engine.dialect)
                connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {column_type}'))
        connection.execute(text("UPDATE users SET role=lower(role) WHERE lower(role) IN ('student','lecturer','faculty','admin')"))
    return {'applied':True,'missing_tables':[]}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    from app import app
    from models import db
    with app.app_context():
        print(migrate(db.engine,db.metadata,args.apply))
        if args.apply:
            from submission_rounds import migrate_legacy_rounds
            migrate_legacy_rounds()
            db.session.commit()
