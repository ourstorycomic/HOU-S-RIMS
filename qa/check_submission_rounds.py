"""Isolated integration checks; never reads .env, migrates Supabase or sends email."""
from audit_system import *
from unittest.mock import patch
from models import (SubmissionRound, SubmissionRoundTarget, SubmissionRoundDocument,
                    RoundSubmission, SubmissionFile, SubmissionRoundNotice, OutgoingEmail)
from submission_rounds import dispatch_round_reminders, migrate_legacy_rounds, now_local


def payload(**changes):
    at = now_local().replace(second=0, microsecond=0)
    data = dict(name='QA Báo cáo tiến độ lần 1', batch_id=1, report_type='progress',
        description='Triển khai báo cáo theo kế hoạch của Khoa.', content_requirements='Kết quả đã đạt\nKhó khăn\nKế hoạch tiếp theo',
        contact='Khoa CNTT · qa@example.invalid', opens_at=(at-timedelta(hours=1)).isoformat(),
        deadline=(at+timedelta(days=5)).isoformat(), review_flow='mentor_faculty', required=True)
    data.update(changes)
    return data


def make(publish=True, actor=20, **changes):
    response=req(client(actor),'POST','/api/submission-rounds',json=payload(**changes)); expect(response,[201])
    rid=response.json['round']['id']
    if publish:
        expect(req(client(actor),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    return rid


def upload(rid, uid=1, kind='progress', topic_id=1, **files):
    data=dict(round_id=str(rid),topic_id=str(topic_id),type=kind,file=(io.BytesIO(qa_pdf_bytes()),'report.pdf'))
    data.update(files)
    return req(client(uid),'POST','/api/submissions/upload',data=data)


def outsiders():
    db.session.add_all([User(id=30,username='qa_other_faculty',password_hash=PASSWORD_HASH,full_name='QA Other Faculty',email='qaf@example.invalid',role='faculty',faculty='OTHER'),
        User(id=31,username='qa_other_student',password_hash=PASSWORD_HASH,full_name='QA Other Student',email='qas@example.invalid',role='student',faculty='OTHER')])
    db.session.commit()
    db.session.add(Group(id=3,name='QA Other Group',batch_id=1,leader_id=31,mentor_id=11,status='approved'))
    db.session.commit()
    db.session.add(Topic(id=3,title='QA Other Topic',batch_id=1,group_id=3,mentor_id=11,status='approved'))
    db.session.add(GroupMember(group_id=3,student_id=31,status='accepted'));db.session.commit()


def permissions():
    outsiders()
    expect(req(client(),'GET','/api/submission-rounds'),[401])
    expect(req(client(1),'POST','/api/submission-rounds',json=payload()),[403])
    expect(req(client(10),'GET','/api/submission-rounds/options'),[403])
    options=req(client(20),'GET','/api/submission-rounds/options');expect(options,[200])
    assert [topic['id'] for topic in options.json['topics']]==[1]
    expect(req(client(20),'POST','/api/submission-rounds',json=payload(topic_ids=[3])),[403])
    expect(req(client(20),'POST','/api/submission-rounds',json=payload(faculty='OTHER')),[403])
    rid=make()
    expect(req(client(30),'GET',f'/api/submission-rounds/{rid}'),[403])
    expect(req(client(30),'PUT',f'/api/submission-rounds/{rid}',json={'contact':'Hijack'}),[403])
    expect(req(client(31),'GET',f'/api/submission-rounds/{rid}'),[403])
    assert not req(client(31),'GET','/api/submission-rounds?topic_id=3').json['rounds']
    school=make(actor=21,faculty='',topic_ids=[1,3])
    view=req(client(30),'GET',f'/api/submission-rounds/{school}');expect(view,[200])
    assert [row['topic_id'] for row in view.json['targets']]==[3] and not view.json['round']['can_manage']
    expect(req(client(30),'POST',f'/api/submission-rounds/{school}/state',json={'status':'cancelled','reason':'QA cancel'}),[403])


def faculty_aliases():
    db.session.get(User,20).faculty='Khoa CNTT'
    db.session.get(User,1).faculty='Khoa Công nghệ thông tin'
    db.session.commit()
    response=req(client(20),'GET','/api/submission-rounds/options');expect(response,[200])
    assert [topic['id'] for topic in response.json['topics']]==[1]
    assert response.json['faculty_keys']['Khoa CNTT']==response.json['topics'][0]['faculty_key']
    make()


def validation():
    data=payload()
    for change in [dict(deadline=data['opens_at']),dict(deadline=(now_local()-timedelta(days=2)).isoformat()),
                   dict(opens_at='0002-01-01T00:00'),dict(required='true'),dict(report_type='other'),dict(batch_id=2),
                   dict(review_deadline=data['opens_at']),dict(reminder_days=[0]),dict(file_requirements=[]),
                   dict(file_requirements=[dict(key='main',label='QA',required=False,extensions=['pdf'],max_mb=1)]),
                   dict(file_requirements=[dict(key='main',label='QA',required=True,extensions=['exe'],max_mb=1)])]:
        expect(req(client(20),'POST','/api/submission-rounds',json={**data,**change}),[400])
    assert SubmissionRound.query.count()==0
    rid=make(False,description='')
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[400])
    expect(req(client(1),'GET',f'/api/submission-rounds/{rid}'),[403])
    assert not req(client(1),'GET','/api/submission-rounds?topic_id=1').json['rounds']


def publication():
    rid=make(False)
    assert Notification.query.count()==1 and OutgoingEmail.query.count()==0
    before=Submission.query.count()
    expect(upload(rid),[400])
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    assert SubmissionRoundNotice.query.filter_by(round_id=rid).count()==3
    assert OutgoingEmail.query.count()==3
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[400])
    assert OutgoingEmail.query.count()==3 and Submission.query.count()==before
    assert req(client(1),'GET','/api/submission-rounds?topic_id=1').json['rounds'][0]['state']=='open'
    target=SubmissionRoundTarget.query.filter_by(round_id=rid).one()
    assert target.milestone_id and db.session.get(MilestonePolicy,target.milestone_id).required
    assert not db.session.get(Topic,1).check_council_eligibility()[0]


def documents():
    outsiders();rid=make(False)
    route=f'/api/submission-rounds/{rid}/documents'
    expect(req(client(20),'POST',route,data={'kind':'template','files':(io.BytesIO(b'not a pdf'),'bad.pdf')}),[400])
    response=req(client(20),'POST',route,data={'kind':'template','files':(io.BytesIO(qa_pdf_bytes()),'guide.pdf')});expect(response,[201])
    doc=response.json['round']['documents'][0]
    expect(req(client(1),'GET',doc['url']),[403])
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    expect(req(client(1),'GET',doc['url']),[200])
    expect(req(client(31),'GET',doc['url']),[403])
    expect(req(client(30),'POST',route,data={'kind':'template','reason':'QA changes','files':(io.BytesIO(qa_pdf_bytes()),'guide.pdf')}),[403])
    expect(req(client(20),'POST',route,data={'kind':'template','files':(io.BytesIO(qa_pdf_bytes()),'guide.pdf')}),[400])
    expect(req(client(20),'POST',f'/api/submission-rounds/documents/{doc["id"]}/retire',json={'reason':'QA outdated guidance'}),[200])
    assert not db.session.get(SubmissionRoundDocument,doc['id']).active
    assert SubmissionRoundNotice.query.filter_by(round_id=rid).count()==6


def initial_report_templates():
    data=payload(report_type='outline')
    invalid=req(client(20),'POST','/api/submission-rounds',data={'config':json.dumps(data),
        'report_templates':(io.BytesIO(b'not PDF'),'bad.pdf')})
    expect(invalid,[400]);assert SubmissionRound.query.count()==0
    missing={key:value for key,value in data.items() if key!='deadline'}
    expect(req(client(20),'POST','/api/submission-rounds',json=missing),[400])
    response=req(client(20),'POST','/api/submission-rounds',data={'config':json.dumps(data),
        'report_templates':[(io.BytesIO(qa_pdf_bytes()),'Mau_bao_cao.pdf'),(io.BytesIO(qa_docx_bytes()),'Mau_de_cuong.docx')]})
    expect(response,[201]);round=response.json['round'];rid=round['id']
    assert len(round['documents'])==2 and all(doc['kind']=='template' for doc in round['documents'])
    expect(req(client(1),'GET',round['documents'][0]['url']),[403])
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    listed=req(client(1),'GET','/api/submission-rounds?topic_id=1');expect(listed,[200])
    assert len(listed.json['rounds'][0]['documents'])==2
    expect(req(client(1),'GET',listed.json['rounds'][0]['documents'][0]['url']),[200])
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}',data={'config':json.dumps({'reason':'QA bổ sung mẫu báo cáo'}),
        'report_templates':(io.BytesIO(qa_pdf_bytes()),'Mau_bo_sung.pdf')}),[200])
    assert SubmissionRoundDocument.query.filter_by(round_id=rid,kind='template').count()==3


def rich_report_guidance():
    description='<h2>Kế hoạch báo cáo</h2><p><strong>Thông báo quan trọng</strong> <em>cho sinh viên</em></p><p class="ql-align-center"><span style="color:#e60000;background-color:#ffff00">Nội dung tô màu</span></p>'
    content='<ol><li>Kết quả đã đạt</li><li><u>Kế hoạch tiếp theo</u></li></ol><pre class="ql-syntax">Ví dụ</pre><p><a href="https://example.invalid/guide">Hướng dẫn</a></p>'
    response=req(client(20),'POST','/api/submission-rounds',json=payload(report_type='outline',description=description,content_requirements=content))
    expect(response,[201]);rid=response.json['round']['id']
    stored=db.session.get(SubmissionRound,rid)
    assert stored.description==description and stored.content_requirements==content
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    for uid in (20,21,1):
        view=req(client(uid),'GET',f'/api/submission-rounds/{rid}');expect(view,[200])
        assert view.json['round']['description']==description and view.json['round']['content_requirements']==content
    page=req(client(10),'GET','/lecturer/progress');expect(page,[200])
    assert description in page.get_data(as_text=True) and '&lt;h2&gt;' not in page.get_data(as_text=True)
    response=upload(rid,kind='outline');expect(response,[201])
    assert response.json['submission']['requirements_snapshot']['content_requirements']==content
    unsafe='<p onclick="alert(1)"><strong>Giữ định dạng</strong><script>alert(1)</script><img src="x" onerror="alert(1)"><a href="javascript:alert(1)">Liên kết</a></p>'
    response=req(client(20),'PUT',f'/api/submission-rounds/{rid}',json={'description':unsafe,'reason':'QA cập nhật văn bản định dạng'});expect(response,[200])
    sanitized=response.json['round']['description']
    assert '<strong>Giữ định dạng</strong>' in sanitized and not any(word in sanitized for word in ('onclick','script','onerror','<img','javascript:'))
    # Existing plain-text guidance keeps literal symbols and line breaks without changing the record on read.
    stored.description='A & B\nDòng tiếp theo';db.session.commit()
    view=req(client(20),'GET',f'/api/submission-rounds/{rid}');expect(view,[200])
    assert view.json['round']['description']=='<p>A &amp; B<br>Dòng tiếp theo</p>'
    assert db.session.get(SubmissionRound,rid).description=='A & B\nDòng tiếp theo'
    empty=make(False,description='<p><br></p>',content_requirements='<p> &nbsp; </p>')
    assert db.session.get(SubmissionRound,empty).description==''
    expect(req(client(20),'POST',f'/api/submission-rounds/{empty}/publish',json={}),[400])


def template_save_rollback():
    import API.routes.submission_rounds as routes
    original=routes.save_file
    saved=[]
    def fail_second(file,namespace):
        if saved:raise OSError('QA simulated storage failure')
        name,path=original(file,namespace);saved.append(path);return name,path
    with patch.object(routes,'save_file',side_effect=fail_second),patch.object(app.logger,'error'):
        response=req(client(20),'POST','/api/submission-rounds',data={'config':json.dumps(payload()),
            'report_templates':[(io.BytesIO(qa_pdf_bytes()),'first.pdf'),(io.BytesIO(qa_pdf_bytes()),'second.pdf')]})
    expect(response,[500])
    assert SubmissionRound.query.count()==0 and SubmissionRoundDocument.query.count()==0
    assert saved and not saved[0].exists()


def files_and_history():
    outsiders()
    requirements=[dict(key='main',label='Báo cáo chính',required=True,extensions=['pdf'],max_mb=1),
                  dict(key='summary',label='Tóm tắt',required=True,extensions=['txt'],max_mb=1)]
    rid=make(report_type='outline',file_requirements=requirements)
    expect(upload(rid,kind='outline'),[400])
    assert not RoundSubmission.query.count()
    expect(upload(rid,kind='progress'),[400])
    expect(upload(rid,uid=3,kind='outline'),[403])
    result=upload(rid,kind='outline',file_summary=(io.BytesIO('Tóm tắt QA'.encode()),'summary.txt'));expect(result,[201])
    sub=result.json['submission'];assert sub['round_id']==rid and sub['version']==1 and len(sub['additional_files'])==1
    for path in [sub['file_url'],sub['additional_files'][0]['url']]:
        expect(req(client(2),'GET',path),[200])
        expect(req(client(10),'GET',path),[200])
        expect(req(client(31),'GET',path),[403])
        expect(req(client(30),'GET',path),[403])
    history=req(client(1),'GET',f'/api/submissions/topic/1?type=outline&round_id={rid}');expect(history,[200]);assert len(history.json['submissions'])==1
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}',json={'description':'QA guidance version 2','reason':'QA sửa nội dung thông báo'}),[200])
    saved=db.session.get(Submission,sub['id']).to_dict()
    assert saved['requirements_snapshot']['description']!='QA guidance version 2'
    legacy=req(client(1),'GET','/api/submissions/topic/1?round_id=legacy');expect(legacy,[200]);assert all(not row['round_id'] for row in legacy.json['submissions'])
    expect(req(client(1),'POST','/api/submissions/upload',data={'topic_id':'1','type':'outline','file':(io.BytesIO(b'%PDF QA'),'bypass.pdf')}),[400])
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}',json={'file_requirements':requirements[:1],'reason':'QA changed policy'}),[400])


def independent_versions():
    a=make(report_type='outline');b=make(report_type='outline',name='QA Đề cương bổ sung')
    a1=upload(a,kind='outline');expect(a1,[201]);a2=upload(a,kind='outline');expect(a2,[201]);b1=upload(b,kind='outline');expect(b1,[201])
    assert [a1.json['submission']['version'],a2.json['submission']['version'],b1.json['submission']['version']]==[1,2,1]
    expect(req(client(10),'POST',f'/api/submissions/{a1.json["submission"]["id"]}/review',json={'status':'approved'}),[400])
    expect(req(client(20),'POST',f'/api/submissions/{a2.json["submission"]["id"]}/review',json={'status':'approved'}),[403])
    expect(req(client(10),'POST',f'/api/submissions/{a2.json["submission"]["id"]}/review',json={'status':'approved'}),[200])
    expect(req(client(20),'POST',f'/api/submissions/{a2.json["submission"]["id"]}/faculty-review',json={'faculty_status':'approved'}),[200])
    target=req(client(20),'GET',f'/api/submission-rounds/{a}').json['targets'][0]
    assert target['status']=='completed'
    mentor_only=make(report_type='outline',review_flow='mentor',required=False)
    result=upload(mentor_only,kind='outline');expect(result,[201]);sid=result.json['submission']['id']
    response=req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'});expect(response,[200])
    assert response.json['submission']['faculty_status']=='not_required'
    assert req(client(20),'GET',f'/api/submission-rounds/{mentor_only}').json['targets'][0]['status']=='completed'
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200])


def deadlines_revision_extension():
    rid=make(allow_resubmission=False)
    first=upload(rid);expect(first,[201]);sid=first.json['submission']['id']
    expect(upload(rid),[400])
    round=db.session.get(SubmissionRound,rid);round.opens_at=now_local()-timedelta(days=2);round.deadline=now_local()-timedelta(hours=1);db.session.commit()
    response=req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'revision_required','feedback':'QA cần sửa phương pháp'});expect(response,[200])
    target=SubmissionRoundTarget.query.filter_by(round_id=rid).one();assert target.revision_deadline>now_local()
    second=upload(rid);expect(second,[201]);assert second.json['submission']['version']==2 and not second.json['submission']['is_late']
    expect(upload(rid),[400])
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/targets/1/extension',json={'deadline':(now_local()+timedelta(days=2)).isoformat(),'reason':'QA nhóm xin gia hạn'}),[200])
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/targets/1/extension',json={'deadline':(now_local()-timedelta(days=1)).isoformat(),'reason':'QA invalid extension'}),[400])
    row=req(client(1),'GET','/api/submission-rounds?topic_id=1').json['rounds'][0];assert row['extension_deadline']
    # With repeat submissions enabled, private extension overrides the closed round.
    round.allow_resubmission=True;db.session.commit();expect(upload(rid),[201])
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'cancelled','reason':'QA hủy đợt triển khai'}),[200])
    expect(upload(rid),[400]);assert not db.session.get(Topic,1).check_council_eligibility()[0]


def late_and_future():
    rid=make(opens_at=(now_local()+timedelta(days=1)).isoformat())
    expect(upload(rid),[400])
    round=db.session.get(SubmissionRound,rid);round.opens_at=now_local()-timedelta(days=2);round.deadline=now_local()-timedelta(days=1);db.session.commit()
    expect(upload(rid),[400])
    round.allow_late=True;db.session.commit();response=upload(rid);expect(response,[201]);assert response.json['submission']['is_late']


def cancelled_outline():
    rid=make(report_type='outline')
    expect(upload(rid,kind='outline'),[201])
    assert not db.session.get(Topic,1).check_council_eligibility()[0]
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'cancelled','reason':'QA thay kế hoạch đề cương'}),[200])
    assert not db.session.get(Topic,1).check_council_eligibility()[0]
    final=make(report_type='final')
    expect(upload(final,kind='final'),[201])


def scheduling_and_reminders():
    at=now_local()
    rid=make(False,opens_at=(at+timedelta(hours=2)).isoformat(),deadline=(at+timedelta(days=3)).isoformat())
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={'publication_at':(at+timedelta(hours=1)).isoformat()}),[200])
    assert not req(client(1),'GET','/api/submission-rounds?topic_id=1').json['rounds']
    assert not OutgoingEmail.query.count()
    with patch('submission_rounds.now_local',return_value=at+timedelta(hours=1,minutes=1)):
        assert dispatch_round_reminders()==6
        count=OutgoingEmail.query.count();assert count==6
        assert dispatch_round_reminders()==0 and OutgoingEmail.query.count()==count


def updates_and_targets():
    rid=make(False)
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}',json={'name':'QA edited draft'}),[200])
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}',json={'description':'QA updated'}),[400])
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}',json={'description':'QA updated','reason':'QA thông báo cập nhật'}),[200])
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}',json={'report_type':'final','reason':'QA đổi loại'}),[400])
    db.session.get(Topic,2).status='approved';db.session.commit()
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/targets',json={'topic_ids':[2],'reason':'QA thêm nhóm mới'}),[200])
    assert SubmissionRoundTarget.query.filter_by(round_id=rid).count()==2
    response=req(client(20),'GET',f'/api/submission-rounds/{rid}');expect(response,[200]);assert response.json['statistics']['total']==2
    expect(req(client(20),'GET',f'/api/submission-rounds/{rid}/export'),[200])
    expect(req(client(1),'GET',f'/api/submission-rounds/{rid}/export'),[403])


def legacy_migration():
    old=ProgressRound(name='QA old round',batch_id=1,deadline=now_local()+timedelta(days=3),required=True,description='Old description')
    db.session.add(old);db.session.flush();db.session.add(RoundMilestone(round_id=old.id,topic_id=1,milestone_id=1));db.session.commit()
    db.session.add(Submission(topic_id=1,uploader_id=1,type='progress',milestone_id=1,file_url='/qa/old.pdf',file_name='old.pdf',status='submitted',version=8));db.session.commit()
    migrate_legacy_rounds();db.session.commit();migrate_legacy_rounds();db.session.commit()
    assert SubmissionRound.query.count()==1 and RoundSubmission.query.count()==1
    assert RoundSubmission.query.one().submission.version==8
    assert RoundSubmission.query.one().submission.to_dict()['version']==1
    assert not OutgoingEmail.query.count()


def pages():
    for uid in (20,21):
        page=req(client(uid),'GET','/faculty/report-rounds');expect(page,[200])
        text=page.get_data(as_text=True);assert 'report-round-manager' in text and 'report_rounds.js' in text
    page=req(client(1),'GET','/student/submit');expect(page,[200]);assert 'submission-round-select' in page.get_data(as_text=True)
    expect(req(client(1),'GET','/faculty/report-rounds'),[302])


def merged_validation_and_real_containers():
    invalid = [dict(batch_id=value) for value in (True,1.5,-1,0,2**64,{},[])]
    invalid += [dict(reason=value) for value in (True,{},[],None)]
    invalid += [dict(name='QA\x00name'), dict(contact='QA\ud800'), dict(topic_ids=[2**64]),
                dict(faculty=[]), dict(reminder_days=[True]), dict(allow_late='true')]
    for change in invalid:
        # Multipart config also passes through field validation after JSON decoding.
        expect(req(client(20),'POST','/api/submission-rounds',data={'config':json.dumps(payload(**change))}),[400])
        assert SubmissionRound.query.count()==0 and OutgoingEmail.query.count()==0
    rid=make(file_requirements=[dict(key='main',label='Báo cáo chính',required=True,
        extensions=['pdf','docx','xlsx','pptx','zip'],max_mb=5)])
    before=Submission.query.count()
    for name,raw in [('report.pdf',b'%PDF-1.4\nnot a document'),('report.docx',b'PK\x03\x04broken'),
                     ('report.xlsx',qa_docx_bytes()),('report.pptx',qa_docx_bytes()),('report.zip',b'PKbroken')]:
        expect(upload(rid,file=(io.BytesIO(raw),name)),[400])
        assert Submission.query.count()==before
    for reason in (True,{},[],None,'x'*1001):
        expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'cancelled','reason':reason}),[400])
        assert db.session.get(SubmissionRound,rid).status=='published'


def merged_grade_lock():
    rid=make(report_type='outline')
    draft=make(False,report_type='outline')
    add_council()
    db.session.add(Evaluation(council_id=1,topic_id=1,evaluator_id=11,rubric_id=1,score=8))
    db.session.commit()
    before=Submission.query.count()
    expect(upload(rid,kind='outline'),[409])
    assert Submission.query.count()==before
    detail=req(client(1),'GET',f'/api/submission-rounds/{rid}');expect(detail,[200])
    assert 'phiếu chấm' in req(client(1),'GET','/api/submission-rounds?topic_id=1').json['rounds'][0]['submission_error']
    expect(req(client(20),'POST',f'/api/submission-rounds/{draft}/publish',json={}),[409])
    expect(req(client(20),'POST','/api/submission-rounds',json=payload()),[400])
    assert db.session.get(SubmissionRound,draft).status=='draft'


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name, check in [('scope and permissions',permissions),('faculty abbreviations match their own unit',faculty_aliases),('validation and drafts',validation),('publication and transactional outbox',publication),
            ('guidelines and document ownership',documents),('templates saved with the initial form',initial_report_templates),('rich guidance survives editing and student display',rich_report_guidance),('failed template upload rolls back the draft',template_save_rollback),('required files and history',files_and_history),('independent versions and review flows',independent_versions),
            ('revision after close and private extension',deadlines_revision_extension),('late and future windows',late_and_future),('cancelled outlines do not block later reporting',cancelled_outline),
            ('scheduled publication and reminder deduplication',scheduling_and_reminders),('audited changes and explicit targets',updates_and_targets),
            ('legacy migration preserves submissions',legacy_migration),('faculty admin and student pages',pages),
            ('merged field validation and real document containers',merged_validation_and_real_containers),
            ('graded records cannot gain replacement files or obligations',merged_grade_lock)]:
            case(name,check)
    print(json.dumps({'checks':len(RESULTS),'requests':len(REQUESTS),'failures':[{'name':row['name'],'error':row['error'],'trace':row.get('trace')} for row in RESULTS if row['status']!='PASS']},ensure_ascii=True))
    sys.exit(0 if all(row['status']=='PASS' for row in RESULTS) else 1)
