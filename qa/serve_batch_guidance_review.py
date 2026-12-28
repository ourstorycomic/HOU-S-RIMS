"""Synthetic fixtures with a real 6 MB DOCX and mail blocked."""
from serve_browser_review import *
from check_batch_guidance import docx_bytes
with app.app_context():
    (QA/'batch-guidance-large.docx').write_bytes(docx_bytes())
    (QA/'batch-guidance-small.pdf').write_bytes(qa_pdf_bytes())
    (QA/'batch-guidance-invalid.docx').write_bytes(b'not a valid document')
if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
