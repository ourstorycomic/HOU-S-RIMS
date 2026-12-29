"""Synthetic chat fixtures; no production DB or email."""
import os
os.environ['HOU_QA_DATABASE_NAME'] = 'research-community-browser.sqlite.db'
from audit_runtime import *
from research_community import backfill

app.config['UPLOAD_FOLDER'] = str(QA / 'research-community-uploads')
with app.app_context():
    db.create_all(); seed()
    db.session.get(Topic, 2).status = 'faculty_pending'
    GroupMember.query.filter_by(group_id=2, student_id=4).one().status = 'accepted'
    backfill(); db.session.commit()
    (QA/'research-community-note.txt').write_text('Tài liệu trao đổi NCKH chung.', encoding='utf-8')

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5059, debug=False, use_reloader=False)
