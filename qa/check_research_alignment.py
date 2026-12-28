"""One research taxonomy and independent qualification/department matching."""
import os
os.environ['HOU_QA_DATABASE_NAME']='research-alignment.sqlite.db'
from audit_system import *
from research_directions import RESEARCH_FIELDS,LEGACY_DIRECTIONS
from lxml import html
from models import UserSettings
from mentor_suggest import research_fit


def selections(response,ident):
    tree=html.fromstring(response.data);return [value for value in tree.xpath('//*[@id="'+ident+'"]/option/@value') if value and value!='all']


def all_active_selectors_share_names_and_values():
    registration=req(client(5),'GET','/student/register');expect(registration,[200])
    listing=req(client(5),'GET','/student/mentors');expect(listing,[200])
    assert selections(registration,'registerMajorSelect')==list(RESEARCH_FIELDS)
    assert selections(registration,'modalMentorFieldSelect')==list(RESEARCH_FIELDS)
    assert selections(listing,'studentMentorField')==list(RESEARCH_FIELDS)
    assert html.fromstring(registration.data).xpath('//*[@id="registerMajorSelect"]/@name')==['research_field']


def legacy_direction_codes_match_the_same_profiles():
    for alias,canonical in LEGACY_DIRECTIONS.items():
        original=req(client(5),'GET','/api/mentors',query_string={'research_field':alias});updated=req(client(5),'GET','/api/mentors',query_string={'research_field':canonical})
        expect(original,[200]);expect(updated,[200])
        assert {row['id'] for row in original.json if row['matches_research']}=={row['id'] for row in updated.json if row['matches_research']},alias


def matching_uses_research_not_department_or_degree():
    for uid,interests,department in ((12,['Trí tuệ nhân tạo'],'Công nghệ phần mềm'),(13,['Software engineering'],'Khoa học máy tính')):
        row=db.session.get(UserSettings,uid) or UserSettings(user_id=uid);row.values_json=json.dumps(dict(research_interests=interests,department=department,quota=5));db.session.add(row)
    db.session.get(User,5).major='Kỹ sư Công nghệ phần mềm';db.session.commit()
    rows=req(client(5),'GET','/api/mentors',query_string={'research_field':'Công nghệ phần mềm'}).json;by_id={row['id']:row for row in rows}
    assert by_id[13]['matches_research'] and not by_id[12]['matches_research']
    assert not research_fit('Trí tuệ nhân tạo & Khoa học dữ liệu',['Hải Phòng'])['matches_research']


def selected_direction_saves_independently_of_training_program():
    student=db.session.get(User,5);student.major='Kỹ sư Mạng và an toàn hệ thống';db.session.commit()
    response=req(client(5),'POST','/api/topics/register',json={'batch_id':1,'mentor_id':10,'members':[],'research_field':'Hệ thống nhúng & IoT','confirm_research_mismatch':True});expect(response,[201])
    assert db.session.get(Topic,response.json['topic_id']).field=='Hệ thống nhúng & IoT'
    assert student.major=='Kỹ sư Mạng và an toàn hệ thống'


def accepted_draft_group_can_register_without_reinviting():
    group=Group(name='QA accepted roster',batch_id=1,leader_id=5,status='draft');db.session.add(group);db.session.flush()
    db.session.add_all([GroupMember(group_id=group.id,student_id=5,status='joined'),GroupMember(group_id=group.id,student_id=6,status='accepted')]);db.session.commit()
    response=req(client(5),'POST','/api/topics/register',json={'batch_id':1,'group_id':group.id,'mentor_id':10,'members':[5,6],'research_field':'Công nghệ phần mềm','confirm_research_mismatch':True});expect(response,[201])
    assert response.json['status']=='pending' and GroupMember.query.filter_by(group_id=group.id,student_id=6).one().status=='accepted'

if __name__=='__main__':
    with app.app_context():
        from scripts.migrate_schema import migrate
        migrate(db.engine,db.metadata,apply=True)
        for fn in (all_active_selectors_share_names_and_values,legacy_direction_codes_match_the_same_profiles,matching_uses_research_not_department_or_degree,selected_direction_saves_independently_of_training_program,accepted_draft_group_can_register_without_reinviting):case(fn.__name__,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
