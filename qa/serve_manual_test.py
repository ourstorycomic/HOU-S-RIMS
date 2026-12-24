"""Run the current app on a separate local database; never sends SMTP messages."""
import os,sys,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];QA=ROOT/'qa'
parser=argparse.ArgumentParser()
parser.add_argument('--project-accounts',action='store_true')
options=parser.parse_args()
database_name='project-local-test.sqlite.db' if options.project_accounts else 'manual-test.sqlite.db'
sys.path.insert(0,str(ROOT));os.chdir(ROOT)
os.environ.update(DATABASE_URL='sqlite:///'+(QA/database_name).as_posix(),
    APP_ENV='development',APP_BASE_URL='http://127.0.0.1:5000',UPLOAD_ROOT=str(QA/'manual-uploads'),
    MAIL_USERNAME='',MAIL_PASSWORD='',FLASK_DEBUG='0')
for name in ('VERCEL','AWS_LAMBDA_FUNCTION_NAME','LAMBDA_TASK_ROOT'):os.environ.pop(name,None)
from app import app
from models import db
from scripts.migrate_schema import migrate
with app.app_context():
    migrate(db.engine,db.metadata,True)
    from submission_rounds import migrate_legacy_rounds
    migrate_legacy_rounds()
    db.session.commit()

if __name__=='__main__':app.run(host='127.0.0.1',port=5000,debug=False,use_reloader=False)
