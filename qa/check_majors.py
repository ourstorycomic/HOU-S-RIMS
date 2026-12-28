"""The four IT training majors remain available independently of current students and research."""
import os
os.environ['HOU_QA_DATABASE_NAME']='major-catalog.sqlite.db'
from audit_system import *
from majors import IT_MAJORS,canonical_major
from lxml import html


def option_values(page,selector):
    tree=html.fromstring(page.data);return tree.xpath(selector+'/option/@value')


def complete_options_with_sparse_data():
    for user in User.query.filter_by(role='student').all():user.major='Cử nhân Công nghệ thông tin'
    db.session.commit()
    response=req(client(1),'GET','/student/members');expect(response,[200]);assert option_values(response,'//*[@id="studentMemberMajor"]')==['all',*IT_MAJORS]
    response=req(client(1),'GET','/api/students/directory');expect(response,[200]);assert response.json['majors']==list(IT_MAJORS)
    response=req(client(20),'GET','/faculty/students');expect(response,[200]);assert option_values(response,'//*[@id="facultyStudentMajor"]')==['',*IT_MAJORS]
    assert option_values(response,'//*[@id="editStudentMajor"]')==['',*IT_MAJORS]


def filter_matches_old_qualifications_and_new_major_names():
    for uid,major in ((1,'Cử nhân Công nghệ thông tin'),(2,'Kỹ sư Công nghệ phần mềm'),(3,'Cử nhân Mạng và an toàn hệ thống'),(4,'Công nghệ đa phương tiện')):db.session.get(User,uid).major=major
    db.session.commit()
    for uid,major in zip((1,2,3,4),IT_MAJORS):
        response=req(client(1),'GET','/api/students/directory',query_string={'major':major});expect(response,[200])
        assert response.json['count']==1 and db.session.get(User,uid).full_name in response.json['html']
        response=req(client(20),'GET','/faculty/students',query_string={'major':major,'fragment':'1'});expect(response,[200]);assert response.json['total']==1
    assert db.session.get(User,2).major=='Kỹ sư Công nghệ phần mềm'


def student_can_save_actual_major_without_changing_research():
    original=(db.session.get(Topic,1).field,db.session.get(Topic,1).mentor_id)
    expect(req(client(1),'PUT','/api/profile/1',json={'major':IT_MAJORS[2],'class_name':'QA network class'}),[200])
    assert db.session.get(User,1).major==IT_MAJORS[2] and db.session.get(User,1).class_name=='QA network class'
    assert original==(db.session.get(Topic,1).field,db.session.get(Topic,1).mentor_id)
    response=req(client(1),'GET','/profile/1');expect(response,[200]);assert option_values(response,'//*[@id="portfolioMajor"]')==['',*IT_MAJORS]
    assert html.fromstring(response.data).xpath('//*[@id="portfolioMajor"]/option[@selected]/@value')==[IT_MAJORS[2]]
    response=req(client(1),'GET','/profile/10');assert not html.fromstring(response.data).xpath('//*[@id="portfolioMajor"]')


def aliases_do_not_convert_research_into_a_degree():
    assert canonical_major('Cử nhân Công nghệ thông tin')==IT_MAJORS[0]
    assert canonical_major('Kỹ sư Công nghệ phần mềm')==IT_MAJORS[1]
    for field in ('Trí tuệ nhân tạo','Thị giác máy tính','Học sâu','Hệ thống thông tin'):
        assert canonical_major(field)==field and field not in IT_MAJORS

if __name__=='__main__':
    with app.app_context():
        from scripts.migrate_schema import migrate
        migrate(db.engine,db.metadata,apply=True)
        for fn in (complete_options_with_sparse_data,filter_matches_old_qualifications_and_new_major_names,student_can_save_actual_major_without_changing_research,aliases_do_not_convert_research_into_a_degree):case(fn.__name__,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
