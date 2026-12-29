"""Focused regressions for new behavior added while repairing the system audit."""
from audit_system import *
from audit_extended import add_council,PageParser
import subprocess,sqlite3,shutil
from sqlalchemy import create_engine

def run_regressions():
    with app.app_context():
        db.create_all()
        case('profile:quota degree gender persist',profile_settings)
        case('batches:create and edit dates agree with API validation',batch_date_forms)
        case('batches:historical year is preserved while editing an existing batch',historical_batch_year)
        case('profile:portfolio dialogs escape animated containers and keep their controls',portfolio_dialogs)
        case('registration:dates explain availability and enforce the registration window',registration_dates)
        case('accounts:faculty creates lecturer with hashed password',account_create)
        case('accounts:student cannot create staff',lambda:expect(req(client(1),'POST','/api/accounts',json={'role':'lecturer'}),[403]))
        case('progress:faculty creates mandatory reporting round',progress_round)
        case('progress:student cannot create reporting round',lambda:expect(req(client(1),'POST','/api/progress-rounds',json={}),[403]))
        case('council:mandatory progress requires both reviews',mandatory_report)
        case('council:complete grading then explicit publication',publication)
        case('council:editing a valid existing council',council_update)
        case('council:members can review peer grades',peer_grades)
        case('topic:metadata-only edit has no missing-status failure',lambda:expect(req(client(20),'PUT','/api/topics/1',json={'title':'QA new title'}),[200]))
        case('dataset:clean survives empty process cache',dataset_restore)
        case('dataset:other user cannot read persisted snapshot',dataset_owner)
        case('mail:durable outbox delivers via fake SMTP adapter',outbox_delivery)
        case('mail:failed delivery retained for retry',outbox_retry)
        case('schema:migration on copy preserves local database rows',migration_copy)
        case('schema:duplicate preflight refuses before mutation',migration_duplicates)
        case('security:rich text stays inert after database load',rich_text)
        case('security:chat rejects invalid media URLs and dangerous formats',media_upload)
        case('documents:reference Word template is an actual DOCX',word_template)
        case('storage:protected transcript file readable only by owner or authorized staff',transcript_access)
        case('ui:apostrophes and quotes do not break inline event handlers',quote_handlers)
        case('security:JWT logout revokes token',token_logout)
        case('security:private uploads stay protected through static aliases',static_aliases)
        case('security:chat validates message types and file ownership',message_validation)
        case('security:JSON arrays are rejected at API boundary',lambda:expect(req(client(1),'POST','/api/chat/1/messages',json=[]),[400]))
        case('ai:provider context excludes unapproved projects and email addresses',ai_context)
        case('groups:nonstudents cannot create groups',lambda:expect(req(client(10),'POST','/api/groups/create',json={}),[403]))
        case('mail:successful HTTP operation persists its queued mail',request_outbox)
        case('dataset:other worker snapshot replaces stale cached version',dataset_worker)
        case('ui:generated chat HTML quotes and names stay inert',generated_chat)
        case('chat:group and private sends reach the API and preserve failed drafts',chat_sending)
        case('schema:PostgreSQL driver and schema compilation work without connection',postgres_schema)
        case('submission:unsafe supplemental URLs rejected before saving files',submission_link)
        case('analysis:Word report includes reliability item diagnostics',reliability_report)
        case('calendar:response queues email without calling SMTP in request',calendar_outbox)
        case('batches:creation requires an end date after the start date',batch_create_date_range)
        case('batches:editing repairs a same-day legacy batch and validates its deadline',batch_edit_date_range)
        for uid in (1,10,20,21):
            case(f'analysis:real account header and notifications for role {uid}',lambda user_id=uid:analysis_role_header(user_id))
        result={'summary':dict(Counter(c['status'] for c in RESULTS)),'cases':RESULTS}
        (QA/'fix-regression-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps({'summary':result['summary'],'failures':[dict(name=c['name'],error=c['error']) for c in RESULTS if c['status']=='FAIL']},ensure_ascii=False,indent=2))

def historical_batch_year():
    row=db.session.get(Batch,2)
    original=row.academic_year
    expect(req(client(20),'PUT','/api/batches/2',json={'name':'QA historical edit','academic_year':original}),[200])
    assert row.academic_year==original and row.name=='QA historical edit'
    expect(req(client(20),'PUT','/api/batches/2',json={'academic_year':'2001-2002'}),[400])
    assert row.academic_year==original


def portfolio_dialogs():
    output=subprocess.run(['node',str(QA/'check_portfolio_modals.js')],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
    assert output.returncode==0,output.stderr
    assert json.loads(output.stdout)['passed']


def batch_date_forms():
    from unittest.mock import patch
    output=subprocess.run(['node',str(QA/'check_batch_dates.js')],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
    assert output.returncode==0,output.stderr
    results=json.loads(output.stdout)
    assert results['passed']==19
    assert results['academic_year_checks']==21
    assert results['day_first_checks']==23
    for item in results['payloads']:
        seed()
        if item['method']=='PUT':
            db.session.add(Batch(id=90,name='QA old batch',academic_year='2027-2028',status='active',
                start_date=datetime(2026,9,2),end_date=datetime(2026,9,2),submission_deadline=datetime(2026,9,2)))
            db.session.commit()
        with patch('business_rules.now_local',return_value=datetime(2026,12,21,12)):
            response=req(client(20),item['method'],item['url'],data=item['data'])
        expect(response,[201] if item['method']=='POST' else [200])
        batch=db.session.get(Batch,response.json['batch']['id'] if item['method']=='POST' else 90)
        for field in ('start_date','end_date','submission_deadline'):
            assert getattr(batch,field).strftime('%Y-%m-%d')==item['data'][field],item['name']
        assert batch.academic_year==item['data']['academic_year'],item['name']
        if item['name']=='create: today accepted':
            with patch('business_rules.now_local',return_value=datetime(2026,12,21,12)):
                expect(registration(batch_id=batch.id),[201])
    seed()
    invalid=dict(name='QA invalid date',academic_year='2027-2028',start_date='2027-09-09',end_date='2028-02-31')
    expect(req(client(20),'POST','/api/batches',data=invalid),[400])
    original_end=db.session.get(Batch,1).end_date
    expect(req(client(20),'PUT','/api/batches/1',data={'end_date':'2028-02-31'}),[400])
    assert db.session.get(Batch,1).end_date==original_end
    with patch('business_rules.now_local',return_value=datetime(2026,12,21,12)):
        equal_dates=dict(name='QA equal dates',academic_year='2027-2028',start_date='2028-02-29',end_date='2028-02-29')
        count=Batch.query.count()
        response=req(client(20),'POST','/api/batches',data=equal_dates)
        expect(response,[400]);assert 'phải sau' in response.json['error'] and Batch.query.count()==count
        response=req(client(20),'PUT','/api/batches/1',data=equal_dates)
        expect(response,[400]);assert 'phải sau' in response.json['error']
        assert db.session.get(Batch,1).end_date==original_end
    past=dict(name='QA past start',academic_year='2027-2028',start_date='2026-12-04',end_date='2027-05-04')
    batches_before=Batch.query.count()
    with patch('business_rules.now_local',return_value=datetime(2026,12,21,12)):
        response=req(client(20),'POST','/api/batches',data=past)
    expect(response,[400])
    assert 'hôm nay (21/12/2026)' in response.json['error']
    assert Batch.query.count()==batches_before
    with patch('business_rules.now_local',return_value=datetime(2026,12,21,12)):
        for value in ('2024-2025','2025-2026'):
            response=req(client(20),'POST','/api/batches',data=dict(name='QA old academic year',academic_year=value,start_date='2030-01-01',end_date='2031-01-01'))
            expect(response,[400]);assert 'năm hiện tại (2026)' in response.json['error']
            before=(db.session.get(Batch,1).name,db.session.get(Batch,1).academic_year)
            response=req(client(20),'PUT','/api/batches/1',data=dict(name='QA must not persist',academic_year=value))
            expect(response,[400]);assert 'năm hiện tại (2026)' in response.json['error']
            assert (db.session.get(Batch,1).name,db.session.get(Batch,1).academic_year)==before
        db.session.get(Batch,1).status='completed';db.session.commit()
        response=req(client(20),'POST','/api/batches',data=dict(name='QA current academic year',academic_year='2026-2027',start_date='2026-12-21',end_date='2027-08-31'))
        expect(response,[201]);assert db.session.get(Batch,response.json['batch']['id']).academic_year=='2026-2027'
        page=req(client(20),'GET','/faculty/batches');expect(page,[200]);body=page.get_data(as_text=True)
        assert 'Hai năm liên tiếp, tự đồng bộ' not in body
        for mode in ('create','edit'):
            for part in ('Start','End'):
                assert f'<input type="text" id="{mode}Batch{part}Display"' in body
        assert '<option value="2024-2025">' not in body and '<option value="2026-2027">' in body
        expect(req(client(21),'GET','/admin',follow_redirects=True),[200])


def registration_dates():
    from business_rules import batch_registration_error,now_local
    import re
    now=now_local()
    batch=db.session.get(Batch,1)
    batch.start_date=now+timedelta(days=3)
    batch.end_date=now+timedelta(days=30)
    db.session.commit()
    groups_before=Group.query.count()
    response=registration()
    expect(response,[400])
    message=batch_registration_error(batch)
    assert response.json['error']==message and batch.start_date.strftime('%d/%m/%Y') in message
    assert Group.query.count()==groups_before
    page=req(client(5),'GET','/student/register');expect(page,[200])
    body=page.get_data(as_text=True)
    assert message in body
    assert 'disabled' in re.search(r'<button[^>]*id="submitTopicRegistration"[^>]*>',body).group()
    parser=PageParser();parser.feed(body)
    compiler="const vm=require('vm');let s='';process.stdin.on('data',d=>s+=d);process.stdin.on('end',()=>{for(const code of JSON.parse(s))new vm.Script(code)});"
    output=subprocess.run(['node','-e',compiler],input=json.dumps(parser.scripts),capture_output=True,text=True,encoding='utf-8')
    assert output.returncode==0,output.stderr
    batch.start_date=now-timedelta(days=10)
    batch.end_date=now-timedelta(days=1)
    db.session.commit()
    response=registration();expect(response,[400]);assert 'đã kết thúc' in response.json['error']
    batch.status='completed'
    db.session.commit()
    response=registration();expect(response,[400]);assert 'không nhận đăng ký' in response.json['error']
    response=registration(batch_id=999999);expect(response,[400]);assert 'Chưa có đợt' in response.json['error']
    batch.status='active'
    batch.start_date=now.replace(hour=0,minute=0,second=0,microsecond=0)
    batch.end_date=batch.start_date
    db.session.commit()
    assert batch_registration_error(batch,at=now.replace(hour=23,minute=59,second=59)) is None
    assert batch_registration_error(batch,at=batch.start_date-timedelta(seconds=1))
    assert batch_registration_error(batch,at=batch.start_date+timedelta(days=1))
    page=req(client(5),'GET','/student/register');expect(page,[200])
    body=page.get_data(as_text=True)
    assert 'disabled' not in re.search(r'<button[^>]*id="submitTopicRegistration"[^>]*>',body).group()
    response=registration();expect(response,[201])
    assert db.session.get(Topic,response.json['topic_id']).batch_id==batch.id


def profile_settings():
    expect(req(client(20),'PUT','/api/profile/10',json={'quota':8,'degree':'Tiến sĩ','gender':'Nam'}),[200])
    r=req(client(20),'GET','/api/profile/10');expect(r,[200]);assert r.json['settings']['quota']==8 and r.json['gender']=='Nam'
    from business_rules import mentor_quota
    assert mentor_quota(db.session.get(User,10))==8


def batch_create_date_range():
    faculty = client(20)
    payload = {'name': 'QA date range', 'academic_year': '2030-2031', 'start_date': '2030-12-31'}
    for end in ('2030-12-31', '2030-12-30', ''):
        expect(req(faculty, 'POST', '/api/batches', data=dict(payload, end_date=end)), [400])
    assert not Batch.query.filter_by(name=payload['name']).first()

    created = req(faculty, 'POST', '/api/batches', data=dict(payload, end_date='2031-01-01'))
    expect(created, [201])
    batch = db.session.get(Batch, created.json['batch']['id'])
    assert batch.start_date == datetime(2030, 12, 31)
    assert batch.end_date == batch.submission_deadline == datetime(2031, 1, 1)


def batch_edit_date_range():
    faculty = client(20)
    batch = db.session.get(Batch, 2)
    batch.start_date = datetime(2030, 6, 1, 9)
    batch.end_date = batch.submission_deadline = datetime(2030, 6, 1, 17)
    db.session.commit()
    url = '/api/batches/2'

    same_day = req(faculty, 'PUT', url, data={'start_date': '2030-06-01'})
    expect(same_day, [400])
    assert 'Ngày kết thúc phải sau ngày bắt đầu' in same_day.json['error']
    expect(req(faculty, 'PUT', url, json={'end_date': '2030-05-31'}), [400])
    expect(req(faculty, 'PUT', url, data={'end_date': '2030-06-05', 'submission_deadline': '2030-06-06'}), [400])
    assert batch.end_date == datetime(2030, 6, 1, 17)

    expect(req(faculty, 'PUT', url, data={'end_date': '2030-06-05', 'submission_deadline': '2030-06-03'}), [200])
    expect(req(faculty, 'PUT', url, json={'end_date': '2030-06-06'}), [200])
    assert batch.submission_deadline == datetime(2030, 6, 3)

    expect(req(faculty, 'PUT', url, data={'submission_deadline': ''}), [200])
    expect(req(faculty, 'PUT', url, json={'end_date': '2030-06-07'}), [200])
    assert batch.start_date == datetime(2030, 6, 1, 9)
    assert batch.end_date == batch.submission_deadline == datetime(2030, 6, 7)


def analysis_role_header(uid):
    marker=f'QA analysis real notification {uid}'
    db.session.add(Notification(user_id=uid,content=marker));db.session.commit()
    response=req(client(uid),'GET','/analysis');expect(response,[200])
    body=response.get_data(as_text=True)
    assert marker in body and 'HOU S-RIMS · Phân tích dữ liệu' in body
    assert 'Hạn nộp báo cáo tiến độ còn 2 ngày.' not in body and 'K21-CNTT / SV001' not in body
    assert 'lecturer_bp.calendar' not in body and f'/profile/{uid}' in body
    if uid==10:assert '/lecturer/calendar' in body
    parser=PageParser();parser.feed(body)
    assert not [value for value,total in Counter(parser.ids).items() if total>1]

def account_create():
    r=req(client(20),'POST','/api/accounts',json={'role':'lecturer','username':'qa_added','full_name':'QA Added','email':'added@example.invalid','password':PASSWORD,'quota':6});expect(r,[201])
    from werkzeug.security import check_password_hash
    u=db.session.get(User,r.json['id']);assert u.password_hash!=PASSWORD and check_password_hash(u.password_hash,PASSWORD)
    expect(req(client(),'POST','/api/auth/login',json={'username':'qa_added','password':PASSWORD}),[200])

def progress_round():
    r=req(client(20),'POST','/api/progress-rounds',json={'name':'QA round','batch_id':1,'deadline':(datetime.now()+timedelta(days=7)).isoformat(timespec='minutes'),'required':True});expect(r,[201])
    row=RoundMilestone.query.filter_by(round_id=r.json['id']).one();assert db.session.get(MilestonePolicy,row.milestone_id).required
    assert Notification.query.filter_by(user_id=1).count()>1 and MAIL
    assert not db.session.get(Topic,1).check_council_eligibility()[0]

def mandatory_report():
    round=seed_published_report(reviewed=False)
    assert not db.session.get(Topic,1).check_council_eligibility()[0]
    r=req(client(1),'POST','/api/submissions/upload',data={'topic_id':'1','type':'progress','round_id':str(round.id),'file':(io.BytesIO(qa_pdf_bytes()),'qa_required.pdf')});expect(r,[201]);sid=r.json['submission']['id']
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200])
    assert not db.session.get(Topic,1).check_council_eligibility()[0]
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200])
    assert db.session.get(Topic,1).check_council_eligibility()[0]

def publication():
    add_council()
    for uid,score in [(11,8),(12,7),(13,9)]:expect(req(client(uid),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':score}}),[200])
    assert db.session.get(Topic,1).defense_status=='pending'
    expect(req(client(20),'POST','/api/councils/1/topics/1/result',json={'defense_status':'passed','defense_score':8}),[200])
    expect(req(client(11),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'total_score':2}),[409])
    assert db.session.get(Topic,1).defense_score==8

def peer_grades():
    add_council();expect(req(client(11),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'total_score':8}),[200])
    r=req(client(12),'GET','/api/councils/1/topics/1/evaluations');expect(r,[200]);assert r.json['evaluations'][0]['score']==8

def council_update():
    seed_published_report()
    r=req(client(20),'POST','/api/councils',json=council_payload());expect(r,[201])
    expect(req(client(20),'PUT',f'/api/councils/{r.json["id"]}',json={'location':'QA new room'}),[200])
    assert db.session.get(Council,r.json['id']).location=='QA new room'

def upload_dataset():
    r=req(client(1),'POST','/api/upload',data={'file':(io.BytesIO(b'x,y\n1,2\n1,2\n2,4\n'),'qa_restore.csv')});expect(r,[200]);return r.json['dataset_id']
def dataset_restore():
    did=upload_dataset();expect(req(client(1),'POST','/api/clean',json={'dataset_id':did,'drop_duplicates':True}),[200])
    from data_store import DATASETS
    DATASETS.clear();r=req(client(1),'POST','/api/analysis/descriptive',json={'dataset_id':did,'cols':['x']});expect(r,[200]);assert r.json['stats'][0]['n']==2
def dataset_owner():
    did=upload_dataset();expect(req(client(2),'POST','/api/analysis/descriptive',json={'dataset_id':did,'cols':['x']}),[403])

def outbox_delivery():
    from email_utils import enqueue_mail,drain_outbox
    enqueue_mail('qa1@example.invalid','QA subject','QA body');db.session.commit()
    assert drain_outbox()==1
    assert OutgoingEmail.query.one().status=='sent'
def outbox_retry():
    from email_utils import enqueue_mail,drain_outbox
    from unittest.mock import patch
    enqueue_mail('qa1@example.invalid','QA subject','QA body');db.session.commit()
    with patch('email_utils.send_notification_email',return_value=False):assert drain_outbox()==0
    row=OutgoingEmail.query.one();assert row.status=='pending' and row.attempts==1 and row.available_at>datetime.utcnow()

def migration_copy():
    from scripts.migrate_schema import migrate
    target=QA/'migration_copy.db'
    if target.exists():target.unlink()
    clone=sqlite3.connect(target)
    source_path=ROOT/'instance/database.db'
    if source_path.exists():
        source=sqlite3.connect(f'file:{source_path.as_posix()}?mode=ro',uri=True)
        source.backup(clone);source.close()
    else:
        from sqlalchemy.schema import CreateTable
        from sqlalchemy.dialects.sqlite import dialect
        clone.execute(str(CreateTable(User.__table__).compile(dialect=dialect())))
        clone.execute("INSERT INTO users(username,password_hash,full_name,email,role) VALUES('qa_legacy','qa_fake_hash','QA Legacy','legacy@example.invalid','Student')");clone.commit()
    before=clone.execute('SELECT COUNT(*) FROM users').fetchone()[0];clone.close()
    engine=create_engine('sqlite:///'+target.as_posix())
    try:
        migrate(engine,db.metadata,True)
        with engine.connect() as connection:assert connection.exec_driver_sql('SELECT COUNT(*) FROM users').scalar()==before
        migrate(engine,db.metadata,True)
    finally:engine.dispose()
def migration_duplicates():
    from scripts.migrate_schema import migrate
    target=QA/'migration_duplicates.db'
    if target.exists():target.unlink()
    engine=create_engine('sqlite:///'+target.as_posix())
    try:
        with engine.begin() as c:
            c.exec_driver_sql('CREATE TABLE group_members (group_id INTEGER,student_id INTEGER)');c.exec_driver_sql('INSERT INTO group_members VALUES(1,2),(1,2)')
        try:migrate(engine,db.metadata,True)
        except RuntimeError:pass
        else:raise AssertionError('Duplicate preflight did not stop migration')
        from sqlalchemy import inspect
        assert inspect(engine).get_table_names()==['group_members']
    finally:engine.dispose()

def rich_text():
    t=db.session.get(Topic,1);t.description='<p>QA <strong>bold</strong><script>QA script text</script><img src=x onerror="QA"></p>';db.session.commit();db.session.expire_all()
    text=db.session.get(Topic,1).description;assert '<strong>bold</strong>' in text and '<script' not in text and '<img' not in text and 'onerror' not in text
def media_upload():
    expect(req(client(1),'POST','/api/chat/1/upload',data={'file':(io.BytesIO(b'<p>QA</p>'),'qa.html')}),[400])
    expect(req(client(1),'POST','/api/chat/1/messages',json={'content':'QA','file_url':'javascript:QA'}),[400])
def word_template():
    r=client(1).get('/api/documents/templates/builtin/outline');expect(r,[200]);assert r.data[:2]==b'PK'
def transcript_access():
    r=req(client(1),'POST','/api/user/upload-transcript',data={'file':(io.BytesIO(qa_pdf_bytes()),'qa_transcript.pdf')});expect(r,[200]);url='/static/'+r.json['transcript_url']
    expect(req(client(1),'GET',url),[200]);expect(req(client(3),'GET',url),[403]);expect(req(client(),'GET',url),[401]);expect(req(client(20),'GET',url),[200])

def quote_handlers():
    for user in User.query.all():user.full_name='QA O\'Neil "quoted"'
    db.session.get(Topic,1).title='QA O\'Neil "quoted"';db.session.commit()
    add_council();db.session.get(Council,1).name='QA O\'Neil "quoted" council';db.session.commit()
    scripts=[]
    for uid,path in [(1,'/student'),(20,'/faculty/topics'),(20,'/faculty/council'),(10,'/lecturer/approve'),(20,'/faculty/lecturers')]:
        r=req(client(uid),'GET',path);expect(r,[200]);parser=PageParser();parser.feed(r.get_data(as_text=True))
        for key,value in parser.handlers:scripts.append({'name':path+' '+key,'code':'function handler(event){'+value+'\n}'})
        for js in parser.scripts:scripts.append({'name':path,'code':js})
    compiler="let s='';process.stdin.on('data',d=>s+=d);process.stdin.on('end',()=>{let errors=[];for(const x of JSON.parse(s)){try{new (require('vm').Script)(x.code)}catch(e){errors.push({name:x.name,error:e.message,code:x.code.slice(0,300)})}}process.stdout.write(JSON.stringify(errors))});"
    output=subprocess.run(['node','-e',compiler],input=json.dumps(scripts),capture_output=True,text=True,encoding='utf-8')
    assert output.returncode==0,output.stderr
    errors=json.loads(output.stdout);assert not errors,errors[:8]

def token_logout():
    c=client();r=req(c,'POST','/api/auth/login',json={'username':'qa1','password':PASSWORD});expect(r,[200]);token=r.json['access_token']
    expect(req(c,'POST','/api/auth/logout',json={},headers={'Authorization':'Bearer '+token}),[200])
    assert RevokedToken.query.count()==1
    expect(req(client(),'GET','/api/chat/1/messages',headers={'Authorization':'Bearer '+token}),[401])

def static_aliases():
    from storage import upload_directory
    target=upload_directory('chat')/'1_qa_protected.txt';target.write_text('QA private',encoding='utf-8')
    db.session.add(Message(sender_id=1,group_id=1,content='QA',message_type='file',file_url='/static/uploads/chat/1_qa_protected.txt'));db.session.commit()
    for path in ['/static/uploads/chat/1_qa_protected.txt','/static/./uploads/chat/1_qa_protected.txt','/static/uploads/avatars/../chat/1_qa_protected.txt','/static/UPLOADS/chat/1_qa_protected.txt']:
        expect(req(client(),'GET',path),[401]);expect(req(client(3),'GET',path),[403])
    expect(req(client(1),'GET','/static/uploads/chat/1_qa_protected.txt'),[200])

def message_validation():
    for payload in [{'content':1},{'content':'QA','message_type':'invitation'},{'content':'QA','file_url':'/static/uploads/chat/3_qa_other.txt'},{'content':'QA','file_url':'https://[invalid'},{'content':''}]:
        expect(req(client(1),'POST','/api/chat/1/messages',json=payload),[400])
    expect(req(client(1),'POST','/api/chat/private/99999/messages',json={'content':'QA'}),[404])

def ai_context():
    from unittest.mock import patch
    db.session.get(Topic,2).title='QA_UNAPPROVED_PRIVATE';db.session.commit()
    with patch('routes.ai_ideas.chat_groq_ideas',return_value='QA generated reply') as adapter:
        expect(req(client(1),'POST','/api/ai/chat-ideas',json={'message':'QA idea'}),[200])
        prompt=adapter.call_args.kwargs['system_prompt']
        assert 'QA_UNAPPROVED_PRIVATE' not in prompt and '@example.invalid' not in prompt
    expect(req(client(1),'POST','/api/ai/chat-ideas',json={'message':'QA','history':[{'role':'system','content':'QA'}]}),[400])

def request_outbox():
    from audit_runtime import REAL_SEND_EMAIL_ASYNC
    from unittest.mock import patch
    with patch('API.routes.submissions.send_email_async',REAL_SEND_EMAIL_ASYNC):
        r=req(client(1),'POST','/api/submissions/upload',data={'topic_id':'1','type':'outline','file':(io.BytesIO(qa_pdf_bytes()),'qa.pdf')});expect(r,[201])
    assert OutgoingEmail.query.count()>0
    assert {row.status for row in OutgoingEmail.query.all()}=={'pending'}
    assert Submission.query.filter_by(topic_id=1,type='outline').count()==2

def dataset_worker():
    did=upload_dataset()
    from data_store import DATASETS
    import copy
    old=copy.deepcopy(DATASETS[did])
    expect(req(client(1),'POST','/api/clean',json={'dataset_id':did,'drop_duplicates':True}),[200])
    DATASETS[did]=old
    r=req(client(1),'POST','/api/analysis/descriptive',json={'dataset_id':did,'cols':['x']});expect(r,[200]);assert r.json['stats'][0]['n']==2

def chat_sending():
    output=subprocess.run(['node',str(ROOT/'qa/check_chat_send.js')],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
    assert output.returncode==0,output.stderr
    result=json.loads(output.stdout)
    assert result['checks']==10
    for item in result['payloads']:
        response=req(client(1),'POST',item['url'],json=item['payload'])
        expect(response,[201])
        saved=db.session.get(Message,response.json['data']['id'])
        assert saved.sender_id==1 and saved.content==item['payload']['content']
        assert saved.message_type==item['payload']['message_type']
        assert (saved.group_id,saved.receiver_id)==((1,None) if item['url']=='/api/chat/1/messages' else (None,2))
        recipient=client(2)
        path='/api/chat/1/messages' if saved.group_id else '/api/chat/private/1/messages'
        inbox=req(recipient,'GET',path)
        expect(inbox,[200])
        assert any(message['id']==saved.id for message in inbox.json)
    expect(req(client(10),'POST','/api/chat/1/messages',json={'content':'QA lecturer reply'}),[201])
    expect(req(client(3),'POST','/api/chat/1/messages',json={'content':'QA outsider'}),[403])
    for uid,path in [(1,'/student/chat'),(10,'/lecturer/chat')]:
        page=req(client(uid),'GET',path)
        expect(page,[200])
        from urllib.parse import urlsplit, parse_qs
        parser=PageParser();parser.feed(page.get_data(as_text=True))
        scripts=[source for source in parser.assets if urlsplit(source).path=='/static/assets/js/chat.js']
        assert len(scripts)==1,f'{path} must load the chat script exactly once: {scripts}'
        assert parse_qs(urlsplit(scripts[0]).query).get('v'),f'{path} must version the chat asset for cache updates'
        script=req(client(uid),'GET',scripts[0]);expect(script,[200])
        assert script.data==(ROOT/'static/assets/js/chat.js').read_bytes(),f'{path} loaded unexpected chat code'


def generated_chat():
    # Execute the actual renderer against a minimal DOM; this is not a browser test.
    script=r'''const vm=require('vm'),fs=require('fs');
    const rendered=[];const container={innerHTML:'',appendChild(e){rendered.push(e.innerHTML)}};
    const context={document:{getElementById(id){return id==='chat-messages-container'?container:null},querySelector(){return null},querySelectorAll(){return []},addEventListener(){},createElement(){return {innerHTML:'',className:''}}},window:{addEventListener(){}},setInterval(){},setTimeout(){},console};
    vm.createContext(context);vm.runInContext(fs.readFileSync('static/assets/js/safe_ui.js','utf8'),context);
    vm.runInContext(fs.readFileSync('static/assets/js/chat.js','utf8'),context);
    context.getCurrentUserId=()=>1;context.renderChatMessages([{id:1,sender_id:2,sender_name:'QA O\'Neil "quoted" <img src=x onerror=QA>',sender_role:'student',content:'QA text',message_type:'text',timestamp:'09:00 01/01/2030'}]);
    process.stdout.write(JSON.stringify({html:rendered.join(''),argument:context.uiArgument('QA O\'Neil "quoted"')}));'''
    output=subprocess.run(['node','-e',script],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
    assert output.returncode==0,output.stderr
    result=json.loads(output.stdout);assert '<img src=x' not in result['html'] and '&lt;img' in result['html']
    import html
    decoded=html.unescape(result['argument']);assert json.loads(decoded)=='QA O\'Neil "quoted"'

def postgres_schema():
    import psycopg2
    from sqlalchemy.dialects.postgresql import dialect
    from sqlalchemy.schema import CreateTable
    for table in db.metadata.sorted_tables:
        assert 'CREATE TABLE' in str(CreateTable(table).compile(dialect=dialect()))

def submission_link():
    r=req(client(1),'POST','/api/submissions/upload',data={'topic_id':'1','type':'outline','external_link':'javascript:QA','file':(io.BytesIO(qa_pdf_bytes()),'qa.pdf')})
    expect(r,[400]);assert Submission.query.count()==2

def reliability_report():
    from API.statistics import calculate_reliability
    from docx import Document
    import pandas as pd
    frame=pd.DataFrame({'x':[1,2,3,4,5,6],'y':[2,4,6,8,10,12]})
    stats=calculate_reliability(frame,['x','y'])
    assert stats['item_diagnostics'][0]['corrected_item_total_correlation']==1
    r=req(client(1),'POST','/api/generate_doc',json={'stats_type':'reliability','stats_data':stats});expect(r,[200])
    doc=Document(io.BytesIO(r.data));cells=' '.join(cell.text for table in doc.tables for row in table.rows for cell in row.cells)
    assert 'Tương quan biến–tổng hiệu chỉnh' in cells and 'Alpha nếu bỏ biến' in cells

def calendar_outbox():
    from audit_runtime import REAL_SEND_EMAIL_ASYNC
    from unittest.mock import patch
    db.session.add(Meeting(id=1,title='QA mentor proposal',start_time=datetime.now()+timedelta(days=1),end_time=datetime.now()+timedelta(days=1,hours=1),organizer_id=10,topic_id=1,status='pending'));db.session.commit()
    with patch('email_utils.send_email_async',REAL_SEND_EMAIL_ASYNC),patch('email_utils.send_notification_email',side_effect=AssertionError('SMTP called within request')):
        expect(req(client(1),'PUT','/api/calendar/events/1/status',json={'status':'approved'}),[200])
    assert OutgoingEmail.query.filter_by(recipient='qa10@example.invalid').count()==1

if __name__=='__main__':run_regressions()
