"""Add compatible tables/indexes; refuse ambiguous duplicate records before changing data."""
import sys,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import inspect,text,Index

RULES=[('group_members',('group_id','student_id'),'uq_group_student'),('topics',('group_id','batch_id'),'uq_group_batch_topic'),
       ('council_members',('council_id','mentor_id'),'uq_council_member'),('evaluations',('council_id','topic_id','evaluator_id'),'uq_independent_grade')]

def migrate(engine,metadata,apply=False):
    inspector=inspect(engine);tables=set(inspector.get_table_names());issues=[]
    with engine.connect() as connection:
        for table,columns,name in RULES:
            if table not in tables:continue
            names=', '.join(columns);nonnull=' AND '.join(f'{col} IS NOT NULL' for col in columns)
            rows=connection.execute(text(f'SELECT {names},COUNT(*) AS duplicates FROM {table} WHERE {nonnull} GROUP BY {names} HAVING COUNT(*)>1')).fetchall()
            if rows:issues.append({'table':table,'duplicate_keys':[list(r) for r in rows]})
    if issues:raise RuntimeError(f'Duplicates require review; no migration was applied: {issues}')
    if not apply:return {'missing_tables':sorted(set(metadata.tables)-tables),'duplicate_keys':[]}
    metadata.create_all(engine)
    for table,columns,name in RULES:
        existing={i['name'] for i in inspect(engine).get_indexes(table)}
        if name not in existing:
            index=next((i for i in metadata.tables[table].indexes if i.name==name),None)
            if index is None:index=Index(name,*[metadata.tables[table].c[c] for c in columns],unique=True)
            index.create(engine,checkfirst=True)
    with engine.begin() as connection:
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
