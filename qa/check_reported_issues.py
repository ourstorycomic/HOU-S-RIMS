"""Regression cases from the December 27 review; synthetic data and SMTP blocked."""
import os
os.environ['HOU_QA_DATABASE_NAME']='reported-issues.sqlite.db'
from audit_system import *
from unittest.mock import patch
from html.parser import HTMLParser
from flask import session
from business_rules import now_local


def csv_upload(text):return (io.BytesIO(text.encode('utf-8-sig')),'students.csv')


def student_search_pagination():
    response=req(client(20),'GET','/faculty/students?q=SV0001&fragment=1');expect(response,[200])
    assert response.json['total']==1 and 'QA student 1' in response.json['html']
    assert 'QA student 2' not in response.json['html']
    response=req(client(20),'GET','/faculty/students?q=zzzzzz&fragment=1');expect(response,[200])
    assert response.json['total']==0 and 'Không có kết quả phù hợp' in response.json['html']
    for index in range(30):db.session.add(User(username=f'newstudent{index}',password_hash=PASSWORD_HASH,full_name=f'QA extra {index}',role='student',email=f'extra{index}@example.invalid',faculty='CNTT'))
    db.session.commit()
    page=req(client(20),'GET','/faculty/students?fragment=1');expect(page,[200]);assert page.json['pages']==2
    assert page.json['html'].count('data-student-action="edit"')==20


def import_preview_commit_and_repeat():
    content='MSSV,Họ tên,Email,Chuyên ngành\nIT2027,QA Import,import2027@example.invalid,Công nghệ phần mềm\n'
    count=User.query.count();faculty=client(20)
    response=req(faculty,'POST','/api/accounts/import-students',data={'file':csv_upload(content)})
    expect(response,[200]);assert response.json['ready'] and User.query.count()==count
    assert 'credentials' not in response.json and 'password' not in str(response.json)
    response=req(faculty,'POST','/api/accounts/import-students',data={'file':csv_upload(content),'confirm':'1'})
    expect(response,[201]);assert User.query.count()==count+1
    from werkzeug.security import check_password_hash
    user=User.query.filter_by(username='it2027').one()
    assert user.faculty=='Khoa Công nghệ thông tin' and user.major=='Công nghệ phần mềm'
    assert check_password_hash(user.password_hash,response.json['credentials'][0]['password'])
    response=req(faculty,'POST','/api/accounts/import-students',data={'file':csv_upload(content),'confirm':'1'})
    expect(response,[400]);assert User.query.count()==count+1


def invalid_import_is_atomic_and_scoped():
    content='MSSV,Họ tên,Email\nIT2027,Good,good@example.invalid\nIT2028,Bad,not-email\n'
    count=User.query.count()
    for uid in (1,10,None):expect(req(client(uid),'POST','/api/accounts/import-students',data={'file':csv_upload(content),'confirm':'1'}),[401,403])
    expect(req(client(20),'POST','/api/accounts/import-students',data={'file':csv_upload(content),'confirm':'1'}),[400])
    assert User.query.count()==count


def source_shape_and_metadata_roundtrip():
    c=client(1)
    response=req(c,'POST','/api/profile/achievements',data={'name':'QA source','issuer':'QA Issuer',
        'source_urls':['https://example.edu/first','https://example.edu/second'],'files':(io.BytesIO(qa_pdf_bytes()),'proof.pdf')})
    expect(response,[201]);item=response.json['id'];eid=response.json['verification']['evidence_id']
    attachment=ProfileEvidence.query.get(eid);original_file=attachment.files[0].id
    attachment.source_urls=json.dumps(['https://example.edu/first','https://example.edu/second']);db.session.commit()
    response=req(c,'GET','/api/profile/1');expect(response,[200]);proof=response.json['achievements'][0]['attachment']
    assert proof['source_urls']==['https://example.edu/first','https://example.edu/second'] and proof['issuer']=='QA Issuer'
    expect(req(c,'PUT',f'/api/profile/achievements/{item}',data={'name':'QA changed','issuer':'QA Issuer',
        'source_urls':['https://example.edu/first','https://example.edu/second']}),[200])
    response=req(c,'GET','/api/profile/1');proof=response.json['achievements'][0]['attachment']
    assert proof['issuer']=='QA Issuer' and proof['files'][0]['id']==original_file
    assert proof['claim']['name']=='QA changed' and len(proof['source_urls'])==2
    expect(req(c,'GET',proof['files'][0]['url']),[200])
    expect(req(c,'PUT','/api/profile/1',json={'full_name':'QA renamed owner'}),[200])
    refreshed=req(c,'GET','/api/profile/1').json['achievements'][0]['attachment']
    assert refreshed['files'][0]['id']==original_file
    other=req(client(3),'GET','/api/profile/1');assert 'attachment' not in other.json['achievements'][0]


def verification_removed_preserves_files():
    response=req(client(1),'POST','/api/profile/skills',data={'name':'QA Python','files':(io.BytesIO(qa_pdf_bytes()),'proof.pdf')})
    expect(response,[201]);eid=response.json['verification']['evidence_id']
    for uid in (1,10,20,21):
        for action in ('request','review','fraud'):expect(req(client(uid),'POST',f'/api/profile/evidence/{eid}/{action}',json={}),[410])
    assert EvidenceReview.query.filter(EvidenceReview.action.in_(['requested','verified','fraud_rejected'])).count()==0
    file=ProfileEvidence.query.get(eid).files[0];expect(req(client(1),'GET',f'/api/profile/evidence/files/{file.id}'),[200])
    page=req(client(20),'GET','/faculty');assert 'Xác minh minh chứng' not in page.text


def teacher_routes_require_selected_id():
    for uid in (10,11):
        response=req(client(1),'GET',f'/mentor/detail?id={uid}');expect(response,[302])
        assert response.location.endswith('/profile/'+str(uid))
    response=req(client(1),'GET','/mentor/detail');expect(response,[302]);assert response.location.endswith('/student/mentors')


def no_topic_chat_empty_state():
    page=req(client(5),'GET','/student/chat');expect(page,[200])
    assert 'Bạn chưa đăng ký đề tài' in page.text
    assert 'Đề tài hiện đang trong quá trình thẩm định' not in page.text


def teacher_approved_topics_are_real_only():
    response=req(client(1),'GET','/student/mentors');expect(response,[200])
    assert 'data-mentor-profile="10"' in response.text and 'data-mentor-profile="11"' in response.text
    assert 'id="s-mentors-detail"' not in response.text
    assert 'Nghiên cứu ứng dụng công nghệ trong lĩnh vực ${finalTag}' not in response.text


def edit_topic_status_without_empty_disabled_fields():
    row=db.session.get(Topic,2);row.status='faculty_pending'
    GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted';db.session.commit()
    response=req(client(20),'PUT','/api/topics/2',json={'status':'rejected','reason':'QA needs clarification'})
    expect(response,[200]);assert row.batch_id==1 and row.mentor_id==11 and row.status=='rejected'


def grade_roundtrip_and_privacy():
    from check_council_reports import make, reviewed
    from council_service import save
    rid=make();reviewed(rid)
    with app.test_request_context():
        session.update(user_id=20,role='faculty')
        from flask import g
        g.user=db.session.get(User,20)
        council=save(council_payload())
    council.meeting_date=now_local().date();db.session.commit()
    response=req(client(11),'POST',f'/api/councils/{council.id}/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':7.5},'total_score':7.5,'comments':'QA preserved comment'})
    expect(response,[200])
    response=req(client(11),'GET',f'/api/councils/{council.id}/topics/1/evaluations');expect(response,[200])
    assert response.json['evaluations'][0]['criteria_scores']=={'1':7.5}
    assert response.json['is_provisional'] and response.json['submitted_count']==1 and response.json['required_count']==3
    assert response.json['evaluations'][0]['comments']=='QA preserved comment'
    page=req(client(11),'GET','/lecturer/council');expect(page,[200]);assert 'ĐÃ NỘP PHIẾU' in page.text
    other=req(client(12),'GET',f'/api/councils/{council.id}/topics/1/evaluations');expect(other,[200]);assert other.json['evaluations'][0]['criteria_scores']=={'1':7.5}
    calendar=req(client(1),'GET','/api/calendar/events');expect(calendar,[200])
    event=next(event for event in calendar.json if event['id']==f'council_{council.id}')
    assert event['start'].endswith('09:00:00') and event['read_only']
    assert any('Giờ họp: 09:00' in row.content for row in Notification.query.filter_by(user_id=1).all())


def progress_approval_updates_milestone_display():
    from check_submission_rounds import make,upload
    from business_rules import milestone_progress,topic_progress
    rid=make(report_type='progress');target=SubmissionRoundTarget.query.filter_by(round_id=rid,topic_id=1).one()
    response=upload(rid);expect(response,[201]);sid=response.json['submission']['id']
    milestone=db.session.get(Milestone,target.milestone_id);assert milestone_progress(milestone)==0
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200]);assert milestone_progress(milestone)==0
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200])
    assert milestone_progress(milestone)==100 and topic_progress(db.session.get(Topic,1))>20


def statistical_sample_keeps_all_groups():
    import pandas as pd
    from API.statistics import calculate_anova,calculate_chi2,calculate_descriptive_detailed
    from scipy.stats import f_oneway
    frame=pd.DataFrame({'Nhom':['A','A','B','B','B','C'],'Diem':[1,2,3,4,5,6], 'PhuongAn':['Dat','Dat','Dat','ChuaDat','ChuaDat','ChuaDat']})
    result=calculate_anova(frame,'Nhom','Diem');assert [row['n'] for row in result['group_stats']]==[2,3,1]
    assert abs(result['f_statistic']-f_oneway([1,2],[3,4,5],[6]).statistic)<.001
    assert result['warnings'] and result['n']==6
    assert 'error' in calculate_descriptive_detailed(frame,['Nhom','PhuongAn'])
    result=calculate_chi2(frame,'Nhom','PhuongAn');assert result['warnings'] and result['expected_below_five']>0


def charts_preserve_numeric_and_variable_domains():
    import pandas as pd
    import matplotlib.pyplot as plt
    from API.main import plot_line,plot_area,get_col_mapping,plot_column
    frame=pd.DataFrame({'Diem':range(1,7),'Diem2':range(2,13,2),'Nhom':['A','A','B','B','B','C'],'PhuongAn':['Dat','Dat','Dat','ChuaDat','ChuaDat','ChuaDat']})
    fig=plot_line(frame,['Diem','Diem2'],True)
    labels=[tick.get_text() for tick in fig.axes[0].get_xticklabels()]
    assert labels==['1','2','3','4','5','6','8','10','12'];plt.close(fig)
    fig=plot_area(frame,['Nhom','PhuongAn']);assert len(fig.axes)==2
    assert {tick.get_text() for tick in fig.axes[0].get_xticklabels()}=={'A','B','C'};plt.close(fig)
    assert get_col_mapping('ID')=={}
    fig=plot_column(pd.DataFrame({'ID':[1,2,3,4,5]}),['ID']);fig.canvas.draw()
    ax=fig.axes[0];assert all(label.get_position()[1]==4 for label in ax.texts);plt.close(fig)


def identifier_report_avoids_invented_sampling():
    from datasets import save_dataset
    from data_store import DATASETS
    import pandas as pd
    from docx import Document
    DATASETS['qa_identifier_report']={'df':pd.DataFrame({'ID':[1,2,3,4,5]}),'filename':'qa-id.csv'}
    with app.test_request_context():
        session.update(user_id=1,role='student')
        save_dataset('qa_identifier_report',DATASETS['qa_identifier_report'])
    response=req(client(1),'POST','/api/generate_doc',json={'dataset_id':'qa_identifier_report','col_name':'ID',
        'analysis_ii':'QA unsupported invented sampling','analysis_meth':'QA unsupported method',
        'analysis_iv':'QA unsupported inference','analysis_v':'QA unsupported conclusion','total_rows':999})
    expect(response,[200]);document=Document(io.BytesIO(response.data));text=' '.join(paragraph.text for paragraph in document.paragraphs)
    assert 'QA unsupported' not in text and 'không chứng minh mẫu ngẫu nhiên' in text
    assert any(cell.text=='5' for table in document.tables for row in table.rows for cell in row.cells)


def new_batch_remains_visible_in_its_year():
    from business_rules import now_local
    today=now_local().date();year=today.year+1
    faculty=client(20)
    response=req(faculty,'POST','/api/batches',json={'name':'QA refresh persistence','academic_year':f'{year}-{year+1}',
        'start_date':today.isoformat(),'end_date':(today+timedelta(days=90)).isoformat()})
    expect(response,[201])
    for _ in range(2):
        page=req(faculty,'GET','/faculty/batches');expect(page,[200]);assert 'QA refresh persistence' in page.text
    assert db.session.get(Batch,response.json['batch']['id']) is not None


if __name__=='__main__':
    from models import SubmissionRoundTarget,ProfileEvidence,EvidenceReview
    from scripts.migrate_schema import migrate
    with app.app_context():
        migrate(db.engine,db.metadata,apply=True)
        for name,fn in [('faculty student search and pagination',student_search_pagination),
            ('student import preview commit and duplicate handling',import_preview_commit_and_repeat),
            ('invalid student import is atomic and role scoped',invalid_import_is_atomic_and_scoped),
            ('attachment metadata and legacy URL shapes roundtrip',source_shape_and_metadata_roundtrip),
            ('verification is retired while attachments remain accessible',verification_removed_preserves_files),
            ('mentor detail compatibility URLs preserve selected identity',teacher_routes_require_selected_id),
            ('no-topic chat uses the actual empty state',no_topic_chat_empty_state),
            ('mentor details use IDs and real topic lists',teacher_approved_topics_are_real_only),
            ('faculty status editing does not overwrite disabled fields',edit_topic_status_without_empty_disabled_fields),
            ('council grades reload privately and calendar includes meeting time',grade_roundtrip_and_privacy),
            ('approved progress reports update linked milestone percentages',progress_approval_updates_milestone_display),
            ('statistics keep singleton groups and explain unsuitable data',statistical_sample_keeps_all_groups),
            ('chart axes numeric order and unrelated domains remain truthful',charts_preserve_numeric_and_variable_domains),
            ('ID report rejects invented sampling interpretations',identifier_report_avoids_invented_sampling),
            ('new batch stays visible after reloading its academic year',new_batch_remains_visible_in_its_year)]:case(name,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
