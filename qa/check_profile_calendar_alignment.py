"""Research direction, canonical lecturer portfolios and shared scheduling contracts."""
import os
os.environ['HOU_QA_DATABASE_NAME']='profile-calendar-alignment.sqlite.db'
from audit_system import *
from unittest.mock import patch,MagicMock
from mentor_suggest import suggest_mentors
from models import UserSettings,OutgoingEmail

def expertise():
    for uid,interests,department in [(10,['Công nghệ phần mềm','Web'],'Công nghệ phần mềm'),
            (12,['AI','Học máy'],'Công nghệ phần mềm'),(13,['Software engineering'],'Khoa học máy tính')]:
        row=db.session.get(UserSettings,uid) or UserSettings(user_id=uid)
        row.values_json=json.dumps(dict(research_interests=interests,department=department,quota=5));db.session.add(row)
    db.session.get(Topic,2).field='Công nghệ phần mềm';db.session.commit()

def distinct_degree_direction():
    expertise();student=db.session.get(User,5);student.major='Cử nhân Công nghệ thông tin';db.session.commit()
    rows=suggest_mentors(db.session.get(Topic,2),'2026-2027',True);choices={row['id']:row for row in rows}
    assert choices[13]['matches_research'] and not choices[12]['matches_research']
    assert choices[12]['department']=='Bộ môn Công nghệ phần mềm'
    response=req(client(5),'POST','/api/topics/register',json={'batch_id':1,'mentor_id':10,'research_field':'Công nghệ phần mềm','domain':'Kỹ thuật & Công nghệ','members':[]});expect(response,[201])
    topic=Topic.query.join(Group).filter(Group.leader_id==5).one()
    assert topic.field=='Công nghệ phần mềm' and student.major=='Cử nhân Công nghệ thông tin'
    assert 'Chuyên ngành:' not in topic.description

def confirm_mismatched_registration():
    expertise();c=client(5);data=dict(batch_id=1,mentor_id=12,research_field='Công nghệ phần mềm',members=[])
    response=req(c,'POST','/api/topics/register',json=data);expect(response,[409]);assert response.json['code']=='MENTOR_RESEARCH_MISMATCH'
    assert not Group.query.filter_by(leader_id=5).first()
    expect(req(c,'POST','/api/topics/register',json=dict(data,confirm_research_mismatch=True)),[201])
    topic=Topic.query.join(Group).filter(Group.leader_id==5).one();assert topic.field=='Công nghệ phần mềm' and topic.mentor_id==12

def confirm_faculty_transfer():
    expertise();topic=db.session.get(Topic,2);topic.status='faculty_pending'
    GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted';db.session.commit()
    payload=dict(topic_id=2,new_mentor_id=12)
    response=req(client(20),'POST','/api/assignment/reassign',json=payload);expect(response,[409]);assert response.json['code']=='MENTOR_RESEARCH_MISMATCH'
    assert db.session.get(Topic,2).mentor_id==11
    expect(req(client(20),'POST','/api/assignment/reassign',json=dict(payload,confirm_research_mismatch=True)),[200])
    assert db.session.get(Topic,2).status=='approved' and db.session.get(Topic,2).mentor_id==12

def quota_still_enforced():
    expertise();GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted'
    for index in range(5):db.session.add(Topic(title=f'Quota fixture {index}',batch_id=1,mentor_id=12,status='approved'))
    db.session.commit()
    response=req(client(20),'POST','/api/assignment/reassign',json=dict(topic_id=2,new_mentor_id=12,confirm_research_mismatch=True,force=True))
    expect(response,[409]);assert response.json['code']=='MENTOR_FULL'

def schedule_topics_permissions():
    assert req(client(1),'GET','/api/calendar/topics').json[0]['id']==1
    assert req(client(10),'GET','/api/calendar/topics').json[0]['id']==1
    assert req(client(3),'GET','/api/calendar/topics').json==[]
    expect(req(client(20),'GET','/api/calendar/topics'),[403]);expect(req(client(),'GET','/api/calendar/topics'),[401])

def same_schedule_form():
    from lxml import html
    for uid,path in [(1,'/student/calendar'),(10,'/lecturer/calendar'),(1,'/student/book-slot')]:
        response=req(client(uid),'GET',path);expect(response,[200]);tree=html.fromstring(response.data)
        assert len(tree.xpath('//*[@id="modalScheduleMeeting"]'))==1
        assert tree.xpath('//*[@id="meetingTopicId" and @required]')
        assert tree.xpath('//*[@id="meetingDate" and @type="date"]')
        assert tree.xpath('//*[@id="meetingStartTime" and @type="time"]')
        assert tree.xpath('//script[contains(@src,"research_schedule.js")]')

def canonical_profile_and_paging():
    for tid in range(20,32):db.session.add(Topic(id=tid,title=f'Old project {tid}',mentor_id=10,batch_id=2,status='approved'))
    db.session.commit();c=client(1)
    for route in ['/mentor/detail?id=10','/mentor/10','/student/mentors/10','/profile/qa10']:
        response=req(c,'GET',route);expect(response,[302]);assert response.location.endswith('/profile/10')
    from lxml import html
    response=req(c,'GET','/profile/10');expect(response,[200]);tree=html.fromstring(response.data)
    assert len(tree.xpath('//*[@data-mentor-project]'))==10
    assert '/profile/10?projects_page=2' in response.text
    response=req(c,'GET','/profile/10?projects_page=2');assert len(html.fromstring(response.data).xpath('//*[@data-mentor-project]'))==3
    response=req(c,'GET','/student/mentors');assert 'id="s-mentors-detail"' not in response.text and 'data-mentor-profile="10"' in response.text

def actual_registered_email():
    from email_utils import enqueue_mail
    user=db.session.get(User,1);user.email='registered-contact@example.invalid';db.session.commit()
    expect(req(client(1),'PUT','/api/profile/1',json={'full_name':'QA renamed account'}),[200])
    assert db.session.get(User,1).email=='registered-contact@example.invalid'
    enqueue_mail(user.email,'QA account notice','QA content');db.session.commit()
    assert OutgoingEmail.query.one().recipient=='registered-contact@example.invalid'

def simulated_addresses_are_preserved():
    from email_utils import enqueue_mail,drain_outbox
    db.session.get(User,1).email='simulated@students.hou.edu';db.session.commit()
    enqueue_mail('simulated@students.hou.edu','QA simulated','QA')
    enqueue_mail('real@example.invalid','QA real','QA');db.session.commit()
    simulated=OutgoingEmail.query.filter_by(recipient='simulated@students.hou.edu').one()
    assert simulated.status=='cancelled' and simulated.attempts==0
    assert db.session.get(User,1).email=='simulated@students.hou.edu'
    with patch('email_utils.send_notification_email',return_value=True) as sender:
        assert drain_outbox(automatic_only=True)==1
        assert sender.call_args.args[0]=='real@example.invalid'

def standard_email_headers():
    import email_utils
    smtp=MagicMock()
    with patch.dict(os.environ,{'MAIL_USERNAME':'sender@example.invalid','MAIL_PASSWORD':'qa-only'}),patch('email_utils.smtplib.SMTP',return_value=smtp):
        assert REAL_SEND_NOTIFICATION_EMAIL('receiver@example.invalid','QA header test','QA body')
        message=smtp.send_message.call_args.args[0]
        assert message['Date'] and message['Message-ID'] and message['Auto-Submitted']=='auto-generated'

def future_dates_follow_application_clock():
    import check_validation
    # At Vietnamese New Year the UTC host can still be in the previous year.
    # Test data must be future-dated relative to the application, not that host.
    with patch.object(check_validation,'now_local',return_value=datetime(2030,1,1,0,30)):
        achievement=next(row for row in check_validation.actions() if row.name=='achievement')
    assert dict(achievement.fields['achieved_on'])['future']=='2030-01-02'
    assert dict(achievement.fields['year'])['future year']=='2031'

if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('degree and research direction stay independent',distinct_degree_direction),
            ('registration allows a different direction after confirmation',confirm_mismatched_registration),
            ('faculty can confirm research mismatch and approve',confirm_faculty_transfer),
            ('confirmation never bypasses quota',quota_still_enforced),
            ('schedule topic list enforces role and ownership',schedule_topics_permissions),
            ('all calendar entry routes use one shared form',same_schedule_form),
            ('canonical lecturer profile pages actual projects',canonical_profile_and_paging),
            ('notification uses registered account email',actual_registered_email),
            ('simulation domains stay stored without SMTP delivery',simulated_addresses_are_preserved),
            ('notification email has standard transport headers',standard_email_headers),
            ('future-date cases use the application timezone',future_dates_follow_application_clock)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
