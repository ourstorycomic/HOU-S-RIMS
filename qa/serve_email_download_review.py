"""A local email page and protected PDF, with synthetic users and SMTP blocked."""
import os
os.environ['HOU_QA_DATABASE_NAME']='email-download-browser.sqlite.db'
os.environ['APP_BASE_URL']='http://127.0.0.1:5056'
from check_email_download_login import *
from communications import email_document
from report_notices import notice_body,notice_plain

@app.route('/qa/email-download-mail')
def qa_email_download_mail():
    return EMAIL_HTML

@app.route('/favicon.ico')
def qa_email_favicon():
    return app.send_static_file('assets/images/logo.png')

with app.app_context():
    db.create_all();seed()
    DOCUMENT_URL,raw,round_id=document_fixture()
    expected=ROOT/'scratch/email-download-expected.pdf';expected.parent.mkdir(exist_ok=True)
    expected.write_bytes(raw)
    body=notice_body(db.session.get(SubmissionRound,round_id))
    EMAIL_HTML=email_document('QA thông báo đợt báo cáo',notice_plain(body),body)

if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
