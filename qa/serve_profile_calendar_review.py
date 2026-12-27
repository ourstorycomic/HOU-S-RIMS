"""Synthetic identities/directions, separate from degree majors; all mail blocked."""
from serve_reported_review import *
import json
with app.app_context():
    from models import UserSettings
    for uid, interests, department in [(10,['Công nghệ phần mềm','Web'],'Công nghệ phần mềm'),
            (11,['Đa phương tiện','Đồ họa'],'Khoa học máy tính'),
            (12,['AI','Học máy'],'Công nghệ phần mềm'),
            (13,['Software engineering','Kiểm thử'],'Khoa học máy tính')]:
        row = db.session.get(UserSettings,uid)
        if row is None:row=UserSettings(user_id=uid);db.session.add(row)
        row.values_json=json.dumps(dict(research_interests=interests,department=department,quota=5))
    db.session.get(User,5).major='Cử nhân Công nghệ thông tin'
    for tid in (1,2):db.session.get(Topic,tid).field='Công nghệ phần mềm'
    db.session.add(User(id=7,username='qa7',password_hash=PASSWORD_HASH,full_name='QA reminder student',email='qa7@example.invalid',role='student',student_id='SV0007'))
    db.session.add(Group(id=3,name='QA reminder group',batch_id=1,leader_id=7,mentor_id=12,status='approved'))
    db.session.flush()
    db.session.add(GroupMember(group_id=3,student_id=7,status='accepted'))
    db.session.add(Topic(id=3,title='QA ungraded topic for reminder',batch_id=1,group_id=3,mentor_id=12,status='approved',field='AI'))
    for tid in range(20,32):db.session.add(Topic(id=tid,title=f'Historical lecturer project {tid}',batch_id=2,mentor_id=10,status='approved',field='Công nghệ phần mềm'))
    db.session.commit()
app.jinja_env.auto_reload=True
if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
