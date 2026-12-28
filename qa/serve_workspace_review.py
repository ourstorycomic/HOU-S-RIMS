"""Disposable chat/calendar/report review server with exception diagnostics."""
from serve_browser_review import *
from flask import got_request_exception
import traceback
with app.app_context():
    from audit_system import add_council
    from business_rules import now_local
    add_council()
    db.session.get(Council,1).meeting_date=now_local().date()+timedelta(days=3)
    for number in range(55):db.session.add(Notification(user_id=10,content=f'QA calendar notification {number}'))
    db.session.commit()
    from zipfile import ZipFile,ZIP_STORED
    with ZipFile(QA/'workspace-template-large.docx','w',compression=ZIP_STORED) as archive:
        archive.writestr('[Content_Types].xml','<Types/>')
        archive.writestr('word/document.xml','<document/>')
        archive.writestr('word/media/qa.bin',b'q'*6*1024*1024)
def log_exception(sender,exception,**extra):
    with (QA/'workspace-browser-exceptions.log').open('a',encoding='utf-8') as stream:
        traceback.print_exception(exception,file=stream)
got_request_exception.connect(log_exception,app,weak=False)
if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
