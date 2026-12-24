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
    (QA/'browser-report.pdf').write_bytes(qa_pdf_bytes())

if __name__=='__main__':
    app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
