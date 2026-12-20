"""Create a separate manual-test database once, without replacing an existing test session."""
from pathlib import Path
import sqlite3,sys
ROOT=Path(__file__).resolve().parents[1]
QA=ROOT/'qa'
target=QA/'manual-test.sqlite.db'
if target.exists():
    print('Existing manual-test database preserved.');raise SystemExit(0)

from audit_runtime import app,db,seed,PASSWORD
from models import Submission,Council,CouncilMember,Topic
from datetime import datetime,timedelta
from matplotlib.figure import Figure

folder=QA/'manual-uploads'/'submissions';folder.mkdir(parents=True,exist_ok=True)
with app.app_context():
    db.create_all();seed()
    for submission in Submission.query.all():
        path=folder/f'manual_{submission.type}_{submission.id}.pdf'
        figure=Figure(figsize=(8.27,11.69));figure.text(.12,.85,'HOU S-RIMS - MANUAL TEST',fontsize=20)
        figure.text(.12,.76,f'Sample {submission.type} report for QA project.',fontsize=13)
        figure.text(.12,.68,'Synthetic demonstration document. Not an official submission.',fontsize=10)
        figure.savefig(path,format='pdf')
        submission.file_url=str(path.resolve());submission.file_name=path.name
    meeting=datetime.now()+timedelta(days=10)
    council=Council(id=1,name='Hội đồng test - Trí tuệ nhân tạo',batch_id=1,meeting_date=meeting.date(),meeting_time=datetime.strptime('09:30','%H:%M').time(),location='Phòng test cục bộ')
    db.session.add(council);db.session.flush()
    for mid,role in [(11,'president'),(12,'secretary'),(13,'member')]:db.session.add(CouncilMember(council_id=council.id,mentor_id=mid,role=role))
    db.session.get(Topic,1).council_id=council.id
    db.session.commit();db.session.remove();db.engine.dispose()
source=sqlite3.connect(QA/'audit.sqlite.db')
clone=sqlite3.connect(target)
source.backup(clone);clone.close();source.close()
print('Manual-test database ready. Synthetic accounts: qa1..qa6, qa10..qa15, qa20, qa21.')
print('Test password:',PASSWORD)
