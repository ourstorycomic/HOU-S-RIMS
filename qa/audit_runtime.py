"""Isolated QA runtime. Never loads .env or sends real email."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
QA = ROOT / 'qa'
QA.mkdir(exist_ok=True)
os.chdir(QA)
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
database_name=os.environ.get('HOU_QA_DATABASE_NAME','audit.sqlite.db')
if Path(database_name).name!=database_name or '/' in database_name or '\\' in database_name:
    raise ValueError('QA database name must be a local filename.')
os.environ['DATABASE_URL'] = 'sqlite:///' + (QA / database_name).as_posix()
for key in ('SUPABASE_DB_URL', 'VERCEL', 'AWS_LAMBDA_FUNCTION_NAME', 'LAMBDA_TASK_ROOT', 'GROQ_API_KEY'):
    os.environ.pop(key, None)
import dotenv
dotenv.load_dotenv = lambda *args, **kwargs: False
import email_utils
REAL_SEND_EMAIL_ASYNC=email_utils.send_email_async
REAL_SEND_NOTIFICATION_EMAIL=email_utils.send_notification_email
MAIL = []
def fake_mail(*args, **kwargs):
    MAIL.append({'args': list(args), 'kwargs': kwargs})
    return True
email_utils.send_email_async = fake_mail
email_utils.send_notification_email = fake_mail
import smtplib
def blocked_smtp(*args, **kwargs):
    raise RuntimeError('Network email disabled in QA')
smtplib.SMTP = blocked_smtp

from app import app
from models import *
from sqlalchemy import event
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

app.config.update(TESTING=False, PROPAGATE_EXCEPTIONS=False, UPLOAD_FOLDER=str(QA / 'uploads'))
Path(app.config['UPLOAD_FOLDER']).mkdir(exist_ok=True)
import API.routes.submissions as sub_routes
import API.routes.chat as chat_routes
sub_routes.SUBMISSIONS_UPLOAD_DIR = str(QA / 'submissions')
chat_routes.UPLOAD_FOLDER = str(QA / 'chat')
Path(sub_routes.SUBMISSIONS_UPLOAD_DIR).mkdir(exist_ok=True)
Path(chat_routes.UPLOAD_FOLDER).mkdir(exist_ok=True)

with app.app_context():
    @event.listens_for(db.engine, 'connect')
    def foreign_keys(connection, record):
        connection.execute('PRAGMA foreign_keys=ON')

PASSWORD = 'QaOnly-2026!'
PASSWORD_HASH = generate_password_hash(PASSWORD)

def qa_pdf_bytes():
    from pypdf import PdfWriter
    from io import BytesIO
    writer=PdfWriter();writer.add_blank_page(width=300,height=400)
    stream=BytesIO();writer.write(stream);return stream.getvalue()


def qa_docx_bytes():
    from io import BytesIO
    from zipfile import ZipFile
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        archive.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        archive.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>')
    return stream.getvalue()


def qa_xlsx_bytes():
    from io import BytesIO
    from zipfile import ZipFile
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        archive.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        archive.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>')
    return stream.getvalue()


def write_json_result(filename,value):
    """Publish complete QA artifacts despite transient Windows file-reader locks."""
    import json,time
    from uuid import uuid4
    target=QA/filename
    assert target.resolve().parent==QA.resolve()
    temporary=QA/(uuid4().hex+'.result.tmp')
    try:
        temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str),encoding='utf8')
        for attempt in range(5):
            try:
                os.replace(temporary,target)
                return
            except OSError:
                if attempt==4:raise
                time.sleep(0.1*(attempt+1))
    finally:
        temporary.unlink(missing_ok=True)

def seed():
    db.session.remove()
    with db.engine.connect() as connection:
        connection.exec_driver_sql('PRAGMA foreign_keys=OFF')
        for table in reversed(db.metadata.sorted_tables):
            connection.execute(table.delete())
        connection.commit()
        connection.exec_driver_sql('PRAGMA foreign_keys=ON')
    MAIL.clear()
    now = datetime.now()
    for uid in [1,2,3,4,5,6,10,11,12,13,14,15,20,21]:
        role = 'student' if uid < 10 else ('lecturer' if uid < 20 else ('faculty' if uid == 20 else 'admin'))
        db.session.add(User(id=uid, username=f'qa{uid}', password_hash=PASSWORD_HASH,
                            full_name=f'QA {role} {uid}', email=f'qa{uid}@example.invalid', role=role,
                            student_id=f'SV{uid:04}' if uid < 10 else None,
                            faculty='CNTT', bio='AI, machine learning' if uid in [10,11,13] else 'Web, software engineering'))
    db.session.add_all([
        Batch(id=1,name='QA NCKH active', academic_year='2026-2027', status='active',start_date=now-timedelta(days=10),end_date=now+timedelta(days=90),submission_deadline=now+timedelta(days=60)),
        Batch(id=2,name='QA NCKH closed', academic_year='2025-2026', status='completed',start_date=now-timedelta(days=100),end_date=now-timedelta(days=20))])
    db.session.commit()
    db.session.add_all([Group(id=1,name='QA Group approved',batch_id=1,leader_id=1,mentor_id=10,status='approved'),
                        Group(id=2,name='QA Group pending',batch_id=1,leader_id=3,mentor_id=11,status='pending_mentor')])
    db.session.commit()
    db.session.add_all([GroupMember(group_id=1,student_id=1,status='accepted'),GroupMember(group_id=1,student_id=2,status='accepted'),
                        GroupMember(group_id=2,student_id=3,status='accepted'),GroupMember(group_id=2,student_id=4,status='pending')])
    db.session.add_all([Topic(id=1,title='QA approved AI project',batch_id=1,group_id=1,mentor_id=10,status='approved',field='AI'),
                        Topic(id=2,title='QA pending web project',batch_id=1,group_id=2,mentor_id=11,status='pending',field='Web')])
    db.session.add(Rubric(id=1,name='QA rubric',total_score=10,criteria_json='[{"id":1,"name":"Quality","max_score":10}]'))
    db.session.commit()
    db.session.add_all([Milestone(id=1,topic_id=1,name='Required progress QA',deadline=now+timedelta(days=10)),
                        Milestone(id=2,topic_id=2,name='Other topic milestone',deadline=now+timedelta(days=15))])
    for sid,typ in [(1,'outline'),(2,'final')]:
        db.session.add(Submission(id=sid,topic_id=1,uploader_id=1,file_url='/qa/example.pdf',file_name='example.pdf',type=typ,status='approved',faculty_status='approved',version=1))
    db.session.add(Message(sender_id=1,group_id=1,content='QA private group content',message_type='text'))
    db.session.add(Notification(user_id=1,content='QA notification'))
    db.session.commit()
    # Historical approvals already have shared-room enrollment after migration.
    from research_community import backfill
    backfill(); db.session.commit()

def client(uid=None):
    c = app.test_client()
    if uid is not None:
        with c.session_transaction() as s:
            s.update(user_id=uid, role=db.session.get(User,uid).role, user_name=f'QA {uid}', academic_year='2026-2027')
    return c

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed()
    app.run(host='127.0.0.1',port=5055,debug=False,use_reloader=False)
