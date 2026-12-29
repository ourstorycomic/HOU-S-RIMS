"""Owned synthetic room-conflict and topic-title browser fixtures."""
import os
os.environ['HOU_QA_DATABASE_NAME']='council-room-rename-browser.sqlite.db'
from audit_system import *
from council_service import save

with app.app_context():
    db.create_all();seed()
    topic=db.session.get(Topic,2);topic.status='approved';topic.mentor_id=11
    GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted'
    db.session.commit();seed_published_report(1);seed_published_report(2)
    # A booking on a different day leaves the first approved topic editable.
    day=(datetime.now()+timedelta(days=40)).strftime('%Y-%m-%d')
    existing=save(council_payload(topics=[2],president=[10],secretary=[14],members=[15],meeting_date=day,location='P101'))
    (QA/'council-room-browser-fixture.json').write_text(json.dumps({'day':day,'id':existing.id}),encoding='utf-8')

if __name__=='__main__':
    app.run(host='127.0.0.1',port=5067,debug=False,use_reloader=False)
