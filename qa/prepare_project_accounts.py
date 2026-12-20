"""Use existing project accounts on a separate local copy for manual testing."""
import json,sqlite3,sys
from pathlib import Path
from datetime import datetime
from werkzeug.security import generate_password_hash
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
source_path=ROOT/'instance/database.db'
target=ROOT/'qa/project-local-test.sqlite.db'
if target.exists():
    backup=target.with_name('project-local-test-backup-'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.db')
    source=sqlite3.connect(target);destination=sqlite3.connect(backup)
    source.backup(destination);destination.close();source.close()
else:
    source=sqlite3.connect(f'file:{source_path.as_posix()}?mode=ro',uri=True)
    destination=sqlite3.connect(target);source.backup(destination);destination.close();source.close()

from sqlalchemy import create_engine
from models import db
from scripts.migrate_schema import migrate
engine=create_engine('sqlite:///'+target.as_posix());migrate(engine,db.metadata,True);engine.dispose()
connection=sqlite3.connect(target);connection.row_factory=sqlite3.Row
password_hash=generate_password_hash('123456')
connection.execute('UPDATE users SET password_hash=?',(password_hash,));connection.commit()
accounts=[dict(row) for row in connection.execute('SELECT username,full_name,role,student_id FROM users ORDER BY id')]
connection.close()
(ROOT/'qa/project-test-accounts.json').write_text(json.dumps(accounts,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'account_count':len(accounts),'password':'123456','database':'qa/project-local-test.sqlite.db','original_database_modified':False},ensure_ascii=False))
