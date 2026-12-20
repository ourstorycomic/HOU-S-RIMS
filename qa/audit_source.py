"""Read-only whole-source inventory and existing local database consistency."""
import ast
import json
import sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
files=[]
for folder in ('routes','API','templates','static/assets','static/tool','scripts'):
    files.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and p.suffix in ('.py','.html','.js','.css'))
files.extend(ROOT.glob('*.py'))
files.extend([ROOT/'requirements.txt',ROOT/'.env.example',ROOT/'run.bat'])
inventory=[];routes=[]
for p in sorted(set(files)):
    text=p.read_text(encoding='utf-8-sig')
    inventory.append({'path':str(p.relative_to(ROOT)),'lines':len(text.splitlines()),'bytes':len(text.encode('utf-8'))})
    if p.suffix=='.py':
        tree=ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                decorators=[ast.unparse(d) for d in node.decorator_list]
                if any('.route(' in d for d in decorators):
                    body=ast.get_source_segment(text,node) or ''
                    routes.append({'path':str(p.relative_to(ROOT)),'line':node.lineno,'name':node.name,'decorators':decorators,'has_session_reference':'session' in body,'has_jwt_decorator':any('jwt_required' in d for d in decorators)})
conn=sqlite3.connect(f'file:{(ROOT/"instance/database.db").as_posix()}?mode=ro',uri=True)
tables=[x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
counts={t:conn.execute('SELECT COUNT(*) FROM "'+t+'"').fetchone()[0] for t in tables}
orphans=list(conn.execute('PRAGMA foreign_key_check'))
roles=list(conn.execute('SELECT role,COUNT(*) FROM users GROUP BY role'))
indexes={t:list(conn.execute('PRAGMA index_list("'+t+'")')) for t in ('topics','group_members','evaluations','council_members','availability_slots') if t in tables}
schema={t:[r[1] for r in conn.execute('PRAGMA table_info("'+t+'")')] for t in tables}
conn.close()
out={'files':inventory,'total_lines':sum(x['lines'] for x in inventory),'route_functions':routes,'local_database':{'counts':counts,'foreign_key_errors':orphans,'roles':roles,'indexes':indexes,'columns':schema}}
(ROOT/'qa/source-inventory.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'files':len(inventory),'lines':out['total_lines'],'route_functions':len(routes),'tables':counts,'fk_errors':len(orphans),'roles':roles},ensure_ascii=True,indent=2))
