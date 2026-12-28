"""Training programs preserve Bachelor/Engineer qualifications and research independence."""
import os
os.environ['HOU_QA_DATABASE_NAME']='major-catalog.sqlite.db'
from audit_system import *
from majors import IT_MAJORS,canonical_major,major_label
from lxml import html


def option_values(page,selector):
    tree=html.fromstring(page.data);return tree.xpath(selector+'/option/@value')


def complete_options_with_sparse_data():
    assert len(IT_MAJORS)==6 and len(set(IT_MAJORS))==6
    for user in User.query.filter_by(role='student').all():user.major=IT_MAJORS[0]
    db.session.commit()
    response=req(client(1),'GET','/student/members');expect(response,[200]);assert option_values(response,'//*[@id="studentMemberMajor"]')==['all',*IT_MAJORS]
    response=req(client(1),'GET','/api/students/directory');expect(response,[200]);assert response.json['majors']==list(IT_MAJORS)
    response=req(client(20),'GET','/faculty/students');expect(response,[200]);assert option_values(response,'//*[@id="facultyStudentMajor"]')==['',*IT_MAJORS]
    assert option_values(response,'//*[@id="editStudentMajor"]')==['',*IT_MAJORS]


def program_filters_never_mix_bachelor_and_engineer():
    for uid,major in zip(range(1,7),IT_MAJORS):db.session.get(User,uid).major=major
    db.session.commit()
    for uid,major in zip(range(1,7),IT_MAJORS):
        response=req(client(1),'GET','/api/students/directory',query_string={'major':major});expect(response,[200])
        assert response.json['count']==1 and db.session.get(User,uid).full_name in response.json['html']
        response=req(client(20),'GET','/faculty/students',query_string={'major':major,'fragment':'1'});expect(response,[200]);assert response.json['total']==1
    assert canonical_major('Kỹ sư CNPM')==IT_MAJORS[2] and canonical_major('Cử nhân CNPM')==IT_MAJORS[1]
    assert canonical_major('Kỹ sư Mạng và an toàn thông tin')==IT_MAJORS[4]
    assert canonical_major('Cử nhân Mạng và an toàn thông tin')==IT_MAJORS[3]


def student_can_save_each_program_without_changing_research():
    original=(db.session.get(Topic,1).field,db.session.get(Topic,1).mentor_id)
    for program in IT_MAJORS[1:5]:
        expect(req(client(1),'PUT','/api/profile/1',json={'major':program,'class_name':'QA qualification class'}),[200])
        assert db.session.get(User,1).major==program
        assert req(client(1),'GET','/api/profile/1').json['major']==program
        assert original==(db.session.get(Topic,1).field,db.session.get(Topic,1).mentor_id)
        response=req(client(1),'GET','/profile/1');expect(response,[200])
        assert option_values(response,'//*[@id="portfolioMajor"]')==['',*IT_MAJORS]
        assert html.fromstring(response.data).xpath('//*[@id="portfolioMajor"]/option[@selected]/@value')==[program]
    response=req(client(1),'GET','/profile/10');assert not html.fromstring(response.data).xpath('//*[@id="portfolioMajor"]')


def unqualified_legacy_values_are_not_assigned_a_degree():
    for uid,major in ((1,'Công nghệ phần mềm'),(2,'Mạng và an toàn hệ thống')):db.session.get(User,uid).major=major
    db.session.commit()
    for uid,major in ((1,'Công nghệ phần mềm'),(2,'Mạng và an toàn hệ thống')):
        assert canonical_major(major)==major and 'chưa cập nhật hệ đào tạo' in major_label(major)
        response=req(client(1),'GET','/api/students/directory',query_string={'major':major});assert response.json['count']==1
        assert 'chưa cập nhật hệ đào tạo' in response.json['html']
        for prefix in ('Cử nhân ','Kỹ sư '):
            response=req(client(1),'GET','/api/students/directory',query_string={'major':prefix+major});assert response.json['count']==0
        expect(req(client(20),'PUT',f'/api/profile/{uid}',json={'phone':'0912345678'}),[200]);assert db.session.get(User,uid).major==major


def unrelated_edits_preserve_qualification():
    for program in IT_MAJORS[1:5]:
        db.session.get(User,1).major=program;db.session.commit()
        expect(req(client(20),'PUT','/api/profile/1',json={'class_name':'QA keep qualification'}),[200])
        assert db.session.get(User,1).major==program and req(client(20),'GET','/api/profile/1').json['major']==program


def create_accounts_preserves_four_distinct_programs():
    for index,program in enumerate(IT_MAJORS[1:5]):
        response=req(client(20),'POST','/api/accounts',json=dict(role='student',username=f'program{index}',student_id=f'PROGRAM{index}',full_name=f'QA Program {index}',email=f'program{index}@example.invalid',password='QaProgram-2026!',major=program))
        expect(response,[201]);assert db.session.get(User,response.json['id']).major==program


def import_keeps_bachelor_and_engineer_separate():
    lines=['MSSV,Họ tên,Email,Chuyên ngành']
    for index,program in enumerate(IT_MAJORS[1:5]):lines.append(f'IMPDEG{index},QA Degree {index},impdegree{index}@example.invalid,{program}')
    content='\n'.join(lines).encode('utf-8-sig')
    response=req(client(20),'POST','/api/accounts/import-students',data={'file':(io.BytesIO(content),'programs.csv'),'confirm':'1'});expect(response,[201])
    assert [User.query.filter_by(student_id=f'IMPDEG{index}').one().major for index in range(4)]==list(IT_MAJORS[1:5])


def aliases_do_not_convert_research_into_a_degree():
    for program in IT_MAJORS:assert canonical_major(program)==program
    for field in ('Trí tuệ nhân tạo','Thị giác máy tính','Học sâu','Hệ thống thông tin'):
        assert canonical_major(field)==field and field not in IT_MAJORS

if __name__=='__main__':
    with app.app_context():
        from scripts.migrate_schema import migrate
        migrate(db.engine,db.metadata,apply=True)
        for fn in (complete_options_with_sparse_data,program_filters_never_mix_bachelor_and_engineer,student_can_save_each_program_without_changing_research,unqualified_legacy_values_are_not_assigned_a_degree,unrelated_edits_preserve_qualification,create_accounts_preserves_four_distinct_programs,import_keeps_bachelor_and_engineer_separate,aliases_do_not_convert_research_into_a_degree):case(fn.__name__,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
