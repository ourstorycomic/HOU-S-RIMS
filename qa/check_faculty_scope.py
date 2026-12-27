"""CNTT account boundaries and department/research matching, isolated data only."""
import os
os.environ['HOU_QA_DATABASE_NAME']='faculty-scope.sqlite.db'
from audit_system import *
from business_rules import settings_for
from faculty_scope import FACULTY_NAME
from mentor_suggest import get_department, suggest_mentors
from html.parser import HTMLParser


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.rows=[]
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.rows.append(dict(attrs, tag=tag))


def account_payload(**extra):
    return dict(username='qa_cntt_new',full_name='QA CNTT lecturer',email='cntt-new@example.invalid',
                password=PASSWORD,role='lecturer',**extra)


def fixed_unit_on_creation():
    response=req(client(20),'POST','/api/accounts',json=account_payload(department='Hệ thống thông tin'))
    expect(response,[201]);user=db.session.get(User,response.json['id'])
    assert user.faculty==FACULTY_NAME and settings_for(user.id)['department']=='Hệ thống thông tin'
    response=req(client(),'POST','/api/auth/register',json=dict(username='qa_cntt_student',
        full_name='QA CNTT student',email='cntt-student@example.invalid',password=PASSWORD))
    expect(response,[201]);assert db.session.get(User,response.json['id']).faculty==FACULTY_NAME


def external_units_rejected():
    for unit in ('Khoa Luật','Khoa Kinh tế','Khoa Ngoại ngữ'):
        expect(req(client(20),'POST','/api/accounts',json=account_payload(faculty=unit)),[400])
        expect(req(client(),'POST','/api/auth/register',json=account_payload(faculty=unit)|{'role':'student'}),[400])
        expect(req(client(21),'PUT','/api/profile/10',json={'faculty':unit}),[403])
    assert not User.query.filter_by(username='qa_cntt_new').first()


def legacy_it_department_maps_to_settings():
    response=req(client(20),'POST','/api/accounts',json=account_payload(faculty='Bộ môn Công nghệ phần mềm'))
    expect(response,[201]);user=db.session.get(User,response.json['id'])
    assert user.faculty==FACULTY_NAME and settings_for(user.id)['department']=='Công nghệ phần mềm'


def edit_and_filter_department():
    expect(req(client(20),'PUT','/api/profile/10',json={'department':'Mạng & An toàn thông tin'}),[200])
    assert db.session.get(User,10).faculty=='CNTT'
    assert get_department(db.session.get(User,10))=='Bộ môn Mạng & An toàn thông tin'
    response=req(client(20),'GET','/faculty/lecturers');expect(response,[200])
    rows=Elements(response.text).rows
    button=next(row for row in rows if row.get('data-id')=='10' and row.get('onclick')=='openEditLecturerFromBtn(this)')
    assert button['data-faculty']=='Mạng & An toàn thông tin'
    assert any('lecturer-col-item' in row.get('class','') and row.get('data-faculty')==button['data-faculty'] for row in rows)
    response=req(client(20),'GET','/api/profile/10');expect(response,[200])
    assert response.json['settings']['department']==button['data-faculty']


def department_permissions_and_specialty():
    expect(req(client(10),'PUT','/api/profile/10',json={'department':'Công nghệ phần mềm'}),[403])
    expect(req(client(20),'PUT','/api/profile/10',json={'department':'Khoa Luật'}),[400])
    db.session.get(User,13).bio='Ngôn ngữ học';db.session.commit()
    rows=suggest_mentors(db.session.get(Topic,2),db.session.get(Batch,1).academic_year,include_all=True)
    assert rows and [row['same_specialty'] for row in rows]==sorted((row['same_specialty'] for row in rows),reverse=True)
    assert any(not row['same_specialty'] for row in rows)


def student_major_stays_separate():
    expect(req(client(20),'PUT','/api/profile/1',json={'major':'Công nghệ phần mềm'}),[200])
    assert db.session.get(User,1).faculty=='CNTT' and db.session.get(User,1).major=='Công nghệ phần mềm'
    response=req(client(20),'GET','/faculty/students');expect(response,[200])
    assert 'editStudentMajor' in response.text and 'editStudentFaculty' not in response.text
    assert 'Công nghệ phần mềm' in response.text


def no_multifaculty_round_picker():
    for uid in (20,21):
        response=req(client(uid),'GET','/api/submission-rounds/options');expect(response,[200])
        assert response.json['faculty']==FACULTY_NAME and response.json['faculties']==[FACULTY_NAME]
    response=req(client(20),'GET','/faculty/report-rounds');expect(response,[200])
    field=next(row for row in Elements(response.text).rows if row.get('id')=='round-faculty')
    assert field['tag']=='input' and field['type']=='hidden' and field['value']==FACULTY_NAME


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('accounts always belong to CNTT',fixed_unit_on_creation),
            ('outside faculties rejected at write boundaries',external_units_rejected),
            ('legacy IT department input maps without creating a faculty',legacy_it_department_maps_to_settings),
            ('department edits feed the lecturer directory filter',edit_and_filter_department),
            ('department permissions and specialty order preserved',department_permissions_and_specialty),
            ('student major remains independent of faculty',student_major_stays_separate),
            ('report deployment uses a fixed internal unit',no_multifaculty_round_picker)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
