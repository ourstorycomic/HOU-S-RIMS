"""Dedicated browser review server; synthetic accounts and SMTP disabled."""
import os
os.environ['HOU_QA_DATABASE_NAME']='browser-review.sqlite.db'
from audit_runtime import *

app.config['UPLOAD_FOLDER']=str(QA/'browser-uploads')
Path(app.config['UPLOAD_FOLDER']).mkdir(exist_ok=True)
with app.app_context():
    from scripts.migrate_schema import migrate
    migrate(db.engine,db.metadata,apply=True)
    seed()
    for uid in range(100,126):
        db.session.add(User(id=uid,username=f'qa{uid}',password_hash=PASSWORD_HASH,full_name=f'Pagination student {uid}',role='student',student_id=f'SV{uid:04d}',email=f'qa{uid}@example.test',major='Kỹ thuật phần mềm'))
    for number in range(25):
        db.session.add(Notification(user_id=1,content=f'Pagination notice {number:02d}',is_read=number%3==0))
    db.session.commit()
    (QA/'browser-report.pdf').write_bytes(qa_pdf_bytes())

if __name__=='__main__':
    app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
