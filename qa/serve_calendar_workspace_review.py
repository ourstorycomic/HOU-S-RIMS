"""Isolated calendar UI fixtures, without real credentials or outgoing mail."""
import os
os.environ['HOU_QA_DATABASE_NAME'] = 'calendar-workspace-browser.sqlite.db'
from audit_runtime import *
from business_rules import now_local

app.config['UPLOAD_FOLDER'] = str(QA / 'calendar-workspace-uploads')
with app.app_context():
    from scripts.migrate_schema import migrate
    migrate(db.engine, db.metadata, apply=True)
    seed()
    for index in range(12):
        start = (now_local()+timedelta(days=index+1)).replace(hour=9, minute=0, second=0, microsecond=0)
        db.session.add(Meeting(title=f'Lịch họp nghiên cứu {index+1}', description='<p><strong>Nội dung</strong> trao đổi của nhóm.</p>',
            topic_id=1, organizer_id=1 if index % 2 else 10, start_time=start, end_time=start+timedelta(hours=1),
            status='pending' if index % 3 else 'approved'))
    for uid in (1, 10):
        for index in range(15):
            db.session.add(Notification(user_id=uid, content=f'<p>Thông báo lịch nghiên cứu {index+1}</p>'))
    db.session.commit()
    (QA/'calendar-workspace-note.txt').write_text('Tài liệu tham khảo cho lịch họp.', encoding='utf-8')
    (QA/'calendar-workspace-broken.pdf').write_text('This is not a PDF.', encoding='utf-8')

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5057, debug=False, use_reloader=False)
