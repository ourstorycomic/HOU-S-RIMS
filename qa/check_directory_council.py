"""Faculty directory CRUD and reviewed council allocation; synthetic DB, SMTP blocked."""
import os
os.environ['HOU_QA_DATABASE_NAME']='directory-council.sqlite.db'
from audit_system import *
from business_rules import now_local


def student_payload(**extra):
    data=dict(role='student',username='itdirectory',student_id='ITDIRECTORY',full_name='QA Directory',email='directory@example.invalid',password='QaDirectory-2026!',
              major='Cử nhân Công nghệ phần mềm',class_name='2410A08KS',phone='0912345678',gender='Nữ',dob='01/01/2004',gpa='3.25',hometown='Hà Nội',address='QA address')
    data.update(extra);return data


def crud_and_privacy():
    staff=client(20);response=req(staff,'POST','/api/accounts',json=student_payload());expect(response,[201]);uid=response.json['id']
    user=db.session.get(User,uid);assert user.class_name=='2410A08KS' and user.major=='Cử nhân Công nghệ phần mềm' and user.dob=='01/01/2004'
    owner=req(staff,'GET',f'/api/profile/{uid}');assert owner.json['management']['gpa']=='3.25'
    public=req(client(1),'GET',f'/api/profile/{uid}');assert public.json['management']=={} and 'address' not in public.json
    expect(req(staff,'PUT',f'/api/profile/{uid}',json=dict(class_name='2410B',major='Cử nhân Công nghệ thông tin',dob='02/02/2004',gpa='3.5',hometown='QA hometown',address='QA changed')),[200])
    assert user.class_name=='2410B' and user.dob=='02/02/2004' and user.gpa=='3.5'
    expect(req(staff,'DELETE',f'/api/profile/{uid}'),[200]);assert db.session.get(User,uid) is None


def invalid_create_is_atomic():
    count=User.query.count()
    for extra in (dict(class_name='x'*51),dict(major='x'*101),dict(phone='bad'),dict(gender='unknown'),dict(dob='31/02/2004'),dict(gpa='5'),dict(student_id='')):
        expect(req(client(20),'POST','/api/accounts',json=student_payload(**extra)),[400])
        assert User.query.count()==count
    for uid in (1,10,None):expect(req(client(uid),'POST','/api/accounts',json=student_payload()),[401,403])


def deletion_preserves_business_history():
    expect(req(client(20),'DELETE','/api/profile/1'),[409]);assert db.session.get(User,1) and db.session.get(Group,1).leader_id==1


def filters_stay_separate_and_bounded():
    for n in range(25):db.session.add(User(username=f'dir{n}',password_hash=PASSWORD_HASH,full_name=f'Directory {n}',role='student',email=f'dir{n}@example.invalid',student_id=f'DIR{n}',major='Cử nhân Công nghệ phần mềm',class_name='CLASSDIR'))
    db.session.commit();staff=client(20)
    response=req(staff,'GET','/faculty/students?fragment=1&q=CLASSDIR&major=Cử nhân Công nghệ phần mềm');expect(response,[200])
    assert response.json['total']==25 and response.json['pages']==2 and response.json['html'].count('data-student-action="edit"')==20
    response=req(staff,'GET','/faculty/students?fragment=1&q=CLASSDIR&page=2');assert response.json['html'].count('data-student-action="edit"')==5
    assert db.session.get(Topic,1).field=='AI'


def allocation_data(**extra):
    data=dict(batch_id=1,max_topics_per_council=5,meeting_date=(now_local()+timedelta(days=30)).strftime('%Y-%m-%d'),meeting_time='10:00',location='QA Room',decision_number='QA-DEC',name_prefix='Hội đồng QA')
    data.update(extra);return data


def preview_and_apply():
    seed_published_report();staff=client(20);before=(Council.query.count(),Notification.query.count(),len(MAIL))
    response=req(staff,'POST','/api/councils/auto-group-topics',json=allocation_data());expect(response,[200]);plan=response.json['councils']
    assert before==(Council.query.count(),Notification.query.count(),len(MAIL)) and len(plan)==1
    assert 10 not in [plan[0]['president']['id'],plan[0]['secretary']['id'],plan[0]['members'][0]['id']]
    response=req(staff,'POST','/api/councils/auto-group-topics',json=allocation_data(apply=True,expected_plan=plan));expect(response,[201])
    council=db.session.get(Council,response.json['council_ids'][0]);assert council.location=='QA Room' and council.decision_number=='QA-DEC' and council.name.startswith('Hội đồng QA')
    assert council.topics[0].id==1 and len(council.members)==3


def stale_plan_cannot_apply():
    seed_published_report();staff=client(20)
    plan=req(staff,'POST','/api/councils/auto-group-topics',json=allocation_data()).json['councils']
    db.session.get(Topic,1).title='QA renamed after review';db.session.commit()
    expect(req(staff,'POST','/api/councils/auto-group-topics',json=allocation_data(apply=True,expected_plan=plan)),[409]);assert Council.query.count()==0


def preview_checks_time_and_reports():
    seed_published_report();staff=client(20)
    expect(req(staff,'POST','/api/councils/auto-group-topics',json=allocation_data(meeting_date='2000-01-01')),[400])
    expect(req(staff,'POST','/api/councils/auto-group-topics',json=allocation_data(meeting_time='')),[400])
    Submission.query.filter_by(topic_id=1).update(dict(faculty_status='pending'));db.session.commit()
    expect(req(staff,'POST','/api/councils/auto-group-topics',json=allocation_data()),[400]);assert not Council.query.count()


def busy_lecturers_are_excluded():
    seed_published_report();add_council();topic=db.session.get(Topic,2);topic.status='approved';db.session.commit();seed_published_report(2)
    council=db.session.get(Council,1)
    council.meeting_date=(now_local()+timedelta(days=2)).date();db.session.commit()
    response=req(client(20),'POST','/api/councils/auto-group-topics',json=allocation_data(meeting_date=council.meeting_date.isoformat(),meeting_time='10:00'));expect(response,[200])
    chosen=response.json['councils'][0];ids={chosen['president']['id'],chosen['secretary']['id'],chosen['members'][0]['id']}
    assert not ids & {member.mentor_id for member in council.members} and 11 not in ids


def insufficient_capacity_stops_before_saving():
    seed_published_report();topic=db.session.get(Topic,2);topic.status='approved';db.session.commit();seed_published_report(2)
    for user in User.query.filter(User.id.in_([14,15])).all():user.role='student'
    db.session.commit()
    expect(req(client(20),'POST','/api/councils/auto-group-topics',json=allocation_data()),[409])
    expect(req(client(20),'POST','/api/councils/auto-group-topics',json=allocation_data(apply=True)),[409]);assert Council.query.count()==0

if __name__=='__main__':
    with app.app_context():
        from scripts.migrate_schema import migrate
        migrate(db.engine,db.metadata,apply=True)
        for fn in (crud_and_privacy,invalid_create_is_atomic,deletion_preserves_business_history,filters_stay_separate_and_bounded,preview_and_apply,stale_plan_cannot_apply,preview_checks_time_and_reports,busy_lecturers_are_excluded,insufficient_capacity_stops_before_saving):case(fn.__name__,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
