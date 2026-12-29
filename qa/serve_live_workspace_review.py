"""Synthetic mentor, calendar and cross-account update scenarios."""
import os,json
os.environ['HOU_QA_DATABASE_NAME']='live-workspace-browser.sqlite.db'
from audit_runtime import *
from business_rules import now_local

with app.app_context():
    db.create_all();seed()
    GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted'
    db.session.add(UserSettings(user_id=11,values_json='{"quota":1}'))
    group=Group(name='QA rejected group',batch_id=1,leader_id=5,mentor_id=12,status='pending_mentor')
    db.session.add(group);db.session.flush()
    db.session.add_all([GroupMember(group_id=group.id,student_id=5,status='accepted'),
        Topic(title='QA rejected proposal',group_id=group.id,batch_id=1,mentor_id=12,status='rejected',field='AI')])
    start=(now_local()+timedelta(days=1)).replace(hour=9,minute=0,second=0,microsecond=0)
    db.session.add(Meeting(title='QA persistent calendar',topic_id=1,organizer_id=10,start_time=start,end_time=start+timedelta(hours=1),status='approved'))
    db.session.add(ResearchCommunityMessage(sender_id=20,content='QA history before batch deletion'))
    from submission_rounds import default_requirements
    db.session.add(SubmissionRound(name='QA Live Round',batch_id=1,faculty='CNTT',report_type='outline',created_by_id=20,
        opens_at=now_local()-timedelta(hours=1),deadline=now_local()+timedelta(days=7),status='draft',
        file_requirements_json=json.dumps(default_requirements())))
    db.session.commit()

if __name__=='__main__':
    app.run(host='127.0.0.1',port=5066,debug=False,use_reloader=False)
