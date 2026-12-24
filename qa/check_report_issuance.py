"""Atomic issuance, custom formats and optional limits; SMTP is blocked."""
from check_submission_rounds import *
from submission_rounds import validate_file
from werkzeug.datastructures import FileStorage


def rules(**changes):
    return [dict(key='main',label='Báo cáo chính',required=True,extensions=['pdf','csv'],max_mb=None,**changes)]


def issue(**changes):
    data=payload(report_type='outline',file_requirements=rules())
    data.update(changes)
    response=req(client(20),'POST','/api/submission-rounds/issue',json=data)
    expect(response,[201]);return response.json['round']


def atomic_publication():
    response=req(client(20),'POST','/api/submission-rounds/issue',data={'config':json.dumps(payload(report_type='outline',file_requirements=rules())),
        'report_templates':(io.BytesIO(b'%PDF-1.4\nQA'),'Mau_bao_cao.pdf')})
    expect(response,[201]);round=response.json['round'];rid=round['id']
    assert round['status']=='published' and round['state']=='open' and len(round['documents'])==1
    assert SubmissionRound.query.filter_by(status='draft').count()==0
    assert SubmissionRoundNotice.query.filter_by(round_id=rid).count()==3 and OutgoingEmail.query.count()==3
    for mail in OutgoingEmail.query.all():
        data=json.loads(mail.payload_json)
        assert round['documents'][0]['url'] in data['html_content'] and 'không đặt giới hạn riêng' in data['html_content']
    expect(req(client(1),'GET',round['documents'][0]['url']),[200])
    response=req(client(1),'POST','/api/submissions/upload',data={'round_id':str(rid),'topic_id':'1','type':'outline',
        'file':(io.BytesIO(b'a,b\n1,2\n'),'report.csv')})
    expect(response,[201]);assert response.json['submission']['requirements_snapshot']['files'][0]['max_mb'] is None
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[400])
    assert SubmissionRoundNotice.query.filter_by(round_id=rid).count()==3


def custom_formats_and_limits():
    configured=[dict(key='main',label='Báo cáo chính',required=True,extensions=['.CSV','csv','tar.gz','pdf'],max_mb=None)]
    round=issue(file_requirements=configured)
    assert round['file_requirements'][0]['extensions']==['csv','pdf','tar.gz'] and round['file_requirements'][0]['max_mb'] is None
    for value in (0,-1,46,True,'25',1.5):
        configured[0]['max_mb']=value
        expect(req(client(20),'POST','/api/submission-rounds/issue',json=payload(file_requirements=configured)),[400])
    for extension in ('exe','js','html','../pdf','pdf,docx','', 'tar.exe'):
        configured[0].update(extensions=[extension],max_mb=None)
        expect(req(client(20),'POST','/api/submission-rounds/issue',json=payload(file_requirements=configured)),[400])
    assert SubmissionRound.query.count()==1
    assert validate_file(FileStorage(stream=io.BytesIO(b'QA compressed archive'),filename='source.tar.gz'),round['file_requirements'][0])>0
    large=FileStorage(stream=io.BytesIO(b'%PDF-1.4\n'+b'x'*(26*1024*1024)),filename='large.pdf')
    assert validate_file(large,round['file_requirements'][0])>25*1024*1024
    try:
        validate_file(large,{**round['file_requirements'][0],'max_mb':1})
        raise AssertionError('An explicit per-file limit must still apply')
    except ValueError:pass


def failure_rolls_back_all():
    import API.routes.submission_rounds as routes
    original=routes.save_file;saved=[]
    def remember(file,namespace):
        name,path=original(file,namespace);saved.append(path);return name,path
    data=payload(description='',file_requirements=rules())
    with patch.object(routes,'save_file',side_effect=remember):
        response=req(client(20),'POST','/api/submission-rounds/issue',data={'config':json.dumps(data),
            'report_templates':(io.BytesIO(b'%PDF-1.4\nQA'),'guide.pdf')})
    expect(response,[400])
    assert not SubmissionRound.query.count() and not SubmissionRoundDocument.query.count() and not SubmissionRoundNotice.query.count() and not OutgoingEmail.query.count()
    assert saved and all(not path.exists() for path in saved)
    with patch('email_utils.enqueue_mail',side_effect=RuntimeError('QA outbox failure')),patch.object(app.logger,'error'):
        response=req(client(20),'POST','/api/submission-rounds/issue',json=payload(file_requirements=rules()))
    expect(response,[500])
    assert not SubmissionRound.query.count() and not SubmissionRoundNotice.query.count() and not OutgoingEmail.query.count()


def permissions_and_existing_drafts():
    for uid in (None,1,10):expect(req(client(uid),'POST','/api/submission-rounds/issue',json=payload()),[401 if uid is None else 403])
    outsiders()
    expect(req(client(30),'POST','/api/submission-rounds/issue',json=payload(topic_ids=[1])),[403])
    rid=make(False,report_type='outline')
    expect(req(client(30),'PUT',f'/api/submission-rounds/{rid}/issue',json={}),[403])
    response=req(client(20),'PUT',f'/api/submission-rounds/{rid}/issue',json={'file_requirements':rules()});expect(response,[200])
    assert response.json['round']['status']=='published' and OutgoingEmail.query.count()==3
    response=req(client(20),'PUT',f'/api/submission-rounds/{rid}/issue',json={'contact':'QA updated contact','reason':'QA ban hành cập nhật'});expect(response,[200])
    assert response.json['round']['revision']==2 and OutgoingEmail.query.count()==6
    expect(req(client(20),'PUT',f'/api/submission-rounds/{rid}/issue',json={}),[400]);assert OutgoingEmail.query.count()==6


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('save issue templates and recipients atomically',atomic_publication),('custom extensions and optional size limits',custom_formats_and_limits),
                        ('issuance failure rolls back files data and notices',failure_rolls_back_all),('scope and existing draft issuance',permissions_and_existing_drafts)]:case(name,fn)
    print(json.dumps({'checks':len(RESULTS),'requests':len(REQUESTS),'failures':[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']},ensure_ascii=True))
    sys.exit(0 if all(row['status']=='PASS' for row in RESULTS) else 1)
