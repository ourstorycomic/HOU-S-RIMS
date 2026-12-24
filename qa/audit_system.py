"""Reproducible functional and permission audit, synthetic local data only."""
from audit_runtime import *
import ast
import io
import json
import traceback
import warnings
from collections import defaultdict, Counter
warnings.filterwarnings('ignore', category=DeprecationWarning)

RESULTS = []
REQUESTS = []

def safe_evidence(value):
    if isinstance(value,dict):return {key:('[QA credential omitted]' if key in ('access_token','refresh_token','password','password_hash') else safe_evidence(item)) for key,item in value.items()}
    if isinstance(value,list):return [safe_evidence(item) for item in value]
    return value
def req(c, method, path, **kwargs):
    r = c.open(path,method=method,**kwargs)
    body = r.get_json(silent=True)
    fallback = r.get_data(as_text=True)[:160] if r.mimetype.startswith('text/') or r.mimetype in ('application/json','application/problem+json') else {'bytes':len(r.data),'mimetype':r.mimetype}
    REQUESTS.append({'method':method,'path':path,'status':r.status_code,'response':safe_evidence(body if body is not None else fallback)})
    return r

def expect(r, codes):
    assert r.status_code in codes, f'Expected HTTP {codes}, got {r.status_code}: {r.get_json(silent=True)}'

def case(name, fn):
    start = len(REQUESTS)
    try:
        seed()
        fn()
        RESULTS.append({'name':name,'status':'PASS','requests':REQUESTS[start:]})
    except Exception as e:
        db.session.rollback()
        RESULTS.append({'name':name,'status':'FAIL','error':str(e),'trace':traceback.format_exc(limit=3),'requests':REQUESTS[start:]})

def council_payload(**extra):
    data = dict(name='QA council',batch_id=1,meeting_date=(datetime.now()+timedelta(days=30)).strftime('%Y-%m-%d'),meeting_time='09:00',location='QA101',topics=[1],president=[11],secretary=[12],members=[13],block_supervisor=True)
    data.update(extra)
    return data

def seed_published_report(topic_id=1, report_type='progress', reviewed=True):
    """Council fixtures include an announced obligation, not legacy files alone."""
    from submission_rounds import default_requirements, now_local
    topic = db.session.get(Topic, topic_id)
    at = now_local()
    round = SubmissionRound(name=f'QA published {report_type} for topic {topic_id}',
        batch_id=topic.batch_id, report_type=report_type, faculty='CNTT', created_by_id=20,
        description='QA report announcement', content_requirements='QA research results', contact='qa@example.invalid',
        opens_at=at-timedelta(hours=1), deadline=at+timedelta(days=7), publication_at=at-timedelta(hours=1),
        status='published', review_flow='mentor_faculty', required=True,
        file_requirements_json=json.dumps(default_requirements()))
    db.session.add(round);db.session.flush()
    db.session.add(SubmissionRoundTarget(round_id=round.id, topic_id=topic_id))
    if reviewed:
        sub = Submission(topic_id=topic_id, uploader_id=1, type=report_type,
            file_url='/qa/example.pdf', file_name='example.pdf', version=1,
            status='approved', faculty_status='approved', reviewer_id=topic.mentor_id, faculty_reviewer_id=20)
        db.session.add(sub);db.session.flush()
        db.session.add(RoundSubmission(submission_id=sub.id, round_id=round.id, topic_id=topic_id, version=1,
            configuration_revision=round.revision, requirements_snapshot_json=round.file_requirements_json))
    db.session.commit()
    return round


def eligible_council_request(**changes):
    seed_published_report()
    return req(client(20),'POST','/api/councils',json=council_payload(**changes))


def add_council():
    c=Council(id=1,name='QA Council seeded',batch_id=1,meeting_date=(datetime.now()+timedelta(days=30)).date())
    db.session.add(c);db.session.commit()
    db.session.get(Topic,1).council_id=1
    db.session.add_all([CouncilMember(council_id=1,mentor_id=11,role='president'),CouncilMember(council_id=1,mentor_id=12,role='secretary'),CouncilMember(council_id=1,mentor_id=13,role='member')])
    db.session.commit()

def registration(c=None,**extra):
    data=dict(name='QA registered topic',mentor_id=10,batch_id=1,members=[])
    data.update(extra)
    return req(c or client(5),'POST','/api/topics/register',json=data)

def run():
    with app.app_context():
        db.create_all()
        # All source files and all Jinja templates compile.
        sources=list(ROOT.glob('*.py'))+list((ROOT/'routes').rglob('*.py'))+list((ROOT/'API').rglob('*.py'))+list((ROOT/'scripts').glob('*.py'))
        for path in sources:
            case('syntax:'+str(path.relative_to(ROOT)),lambda p=path: ast.parse(p.read_text(encoding='utf-8-sig')))
        for name in app.jinja_env.list_templates():
            case('template:'+name,lambda n=name: app.jinja_env.get_template(n))
        # Every static HTML page reachable for its intended role.
        for rule in app.url_map.iter_rules():
            path=str(rule)
            if '<' in path or path == '/mentor/detail' or 'GET' not in rule.methods or path.startswith(('/api','/static','/logout','/flasgger')): continue
            uid = 20 if path.startswith('/faculty') else 10 if path.startswith('/lecturer') else 21 if path=='/admin' else 1
            case('page:'+path,lambda p=path,u=uid: expect(req(client(u),'GET',p),[200,302]))
        def login_form():
            c=client();expect(req(c,'POST','/login',data={'username':'qa1','password':PASSWORD}),[302]);expect(req(c,'GET','/student/dashboard'),[200])
        case('auth:form valid login session',login_form)
        case('auth:wrong password denied',lambda: expect(req(client(),'POST','/api/auth/login',json={'username':'qa1','password':'wrong'}),[401]))
        def api_login_session():
            c=client();expect(req(c,'POST','/api/auth/login',json={'username':'qa1','password':PASSWORD}),[200]);expect(req(c,'GET','/student/dashboard'),[200])
        case('auth:API login grants working session',api_login_session)
        def api_register():
            expect(req(client(),'POST','/api/auth/register',json={'username':'qa_new','password':PASSWORD,'full_name':'QA new','email':'new@example.invalid'}),[201])
        case('auth:register account stores password',api_register)
        # Authentication and cross-role boundaries on write routes.
        for uid,label in [(None,'anonymous'),(1,'student')]:
            case('permission:'+label+' cannot create batch',lambda u=uid: expect(req(client(u),'POST','/api/batches',json={'name':'QA unauthorized batch','academic_year':'2030-2031','start_date':'2030-09-01','end_date':'2031-06-01'}),[401,403]))
            case('permission:'+label+' cannot create council',lambda u=uid: expect(req(client(u),'POST','/api/councils',json=council_payload()),[401,403]))
            case('permission:'+label+' cannot modify other profile',lambda u=uid: expect(req(client(u),'PUT','/api/profile/3',json={'full_name':'QA changed by stranger'}),[401,403]))
            case('permission:'+label+' cannot update progress',lambda u=uid: expect(req(client(u),'POST','/api/topics/1/progress',json={'milestone_id':1,'percentage':60}),[401,403]))
            def result_permission(u=uid):
                add_council();expect(req(client(u),'POST','/api/councils/1/topics/1/result',json={'defense_status':'passed','defense_score':9}),[401,403])
            case('permission:'+label+' cannot publish result',result_permission)
        case('permission:anonymous cannot read group chat',lambda: expect(req(client(),'GET','/api/chat/1/messages'),[401,403]))
        case('permission:nonmember cannot read group chat',lambda: expect(req(client(3),'GET','/api/chat/1/messages'),[401,403]))
        case('permission:nonmember cannot post group chat',lambda: expect(req(client(3),'POST','/api/chat/1/messages',json={'content':'QA unauthorized post'}),[401,403]))
        case('permission:anonymous cannot impersonate group sender',lambda: expect(req(client(),'POST','/api/chat/1/messages',json={'sender_id':1,'content':'QA forged sender'}),[401,403]))
        case('permission:anonymous cannot read submissions',lambda: expect(req(client(),'GET','/api/submissions/topic/1'),[401,403]))
        case('permission:anonymous cannot create legacy group',lambda: expect(req(client(),'POST','/api/groups',json={'name':'QA unauthorized','leader_id':1,'batch_id':1}),[401,403]))
        # Historical registration failure and workflow edge cases.
        def cancel_reregister():
            c=client(5);r=registration(c,group_id=99999);expect(r,[201]);tid=r.json.get('id') or r.json.get('topic',{}).get('id') or r.json.get('topic_id')
            tid=tid or Topic.query.filter_by(title='QA registered topic').first().id
            expect(req(c,'DELETE',f'/api/topics/{tid}'),[200]);expect(registration(c,group_id=99999),[201])
        case('historical:stale group id cancel and reregister',cancel_reregister)
        def reject_reregister():
            r=registration(client(5),members=[6]);expect(r,[201]);g=Group.query.filter_by(leader_id=5).first();gid=g.id
            expect(req(client(6),'POST','/api/topics/invitation',json={'group_id':gid,'action':'rejected','reason':'QA refusal'}),[200])
            t=Topic.query.filter_by(group_id=gid).first()
            if t:expect(req(client(5),'DELETE',f'/api/topics/{t.id}'),[200])
            expect(registration(client(5),group_id=gid,members=[6]),[201])
        case('historical:invitation rejection cancel and reregister',reject_reregister)
        def duplicate_registration():
            c=client(5);expect(registration(c),[201]);expect(registration(c),[400,409])
        case('registration:duplicate without group_id blocked',duplicate_registration)
        case('registration:existing member cannot lead second group',lambda: expect(registration(client(2)),[400,403,409]))
        case('registration:completed batch blocked',lambda: expect(registration(batch_id=2),[400,403]))
        case('registration:student cannot be mentor',lambda: expect(registration(mentor_id=6),[400]))
        case('registration:lecturer cannot be group member',lambda: expect(registration(members=[12]),[400]))
        case('registration:already joined member cannot join second group',lambda: expect(registration(members=[2]),[400,409]))
        case('registration:more than five members blocked',lambda: expect(registration(members=[1,2,3,4,6,12]),[400]))
        case('invitation:rejection needs reason',lambda: expect(req(client(4),'POST','/api/topics/invitation',json={'group_id':2,'action':'rejected'}),[400]))
        case('invitation:invalid action blocked',lambda: expect(req(client(4),'POST','/api/topics/invitation',json={'group_id':2,'action':'typo'}),[400]))
        case('group:lowercase student accepted by member API',lambda: expect(req(client(1),'POST','/api/groups/1/members',json={'student_id':5}),[201]))
        def cancel_with_progress():
            db.session.add(Progress(milestone_id=2,percentage=40));db.session.commit()
            expect(req(client(3),'DELETE','/api/topics/2'),[200])
        case('historical:cancel topic with milestone progress preserves FK integrity',cancel_with_progress)
        def cancel_wrong_id():
            expect(req(client(3),'DELETE','/api/topics/999999'),[404]);assert db.session.get(Topic,2) is not None
        case('cancellation:nonexistent topic must not delete different topic',cancel_wrong_id)
        case('cancellation:approved project protected',lambda: expect(req(client(1),'DELETE','/api/topics/1'),[400]))
        # Council creation and all historic eligibility/toggle checks.
        case('council:valid eligible project',lambda: expect(eligible_council_request(),[201]))
        case('historical:council supervisor blocked when enabled',lambda: expect(eligible_council_request(president=[10]),[400]))
        case('historical:council supervisor allowed when disabled',lambda: expect(eligible_council_request(president=[10],block_supervisor=False),[201]))
        def no_final():
            seed_published_report(report_type='final',reviewed=False)
            expect(req(client(20),'POST','/api/councils',json=council_payload()),[400])
        case('council:legacy approval cannot replace an announced final report',no_final)
        def latest_unapproved():
            round=seed_published_report(report_type='final')
            expect(req(client(1),'POST','/api/submissions/upload',data={'topic_id':'1','round_id':str(round.id),'type':'final','file':(io.BytesIO(b'%PDF QA revised final'),'qa_final_v2.pdf')}),[201])
            expect(req(client(20),'POST','/api/councils',json=council_payload()),[400])
        case('historical:council checks latest submission version',latest_unapproved)
        def missing_required_progress():
            seed_published_report(reviewed=False)
            expect(req(client(20),'POST','/api/councils',json=council_payload()),[400])
        case('historical:council requires assigned progress report approval',missing_required_progress)
        for name,payload in [('past meeting',{'meeting_date':'2001-01-01'}),('no meeting time',{'meeting_time':None}),('same lecturer twice',{'secretary':[11]}),('student as president',{'president':[6]}),('no ordinary member',{'members':[]}),('topic from another batch',{'batch_id':2}),('partly nonexistent topics',{'topics':[1,999999]})]:
            case('council:reject '+name,lambda p=payload: expect(eligible_council_request(**p),[400,404]))
        # Grade integrity and finalization.
        def grade(payload,tid=1):
            add_council();return req(client(11),'POST',f'/api/councils/1/topics/{tid}/grade',json=payload)
        case('grading:valid score',lambda: expect(grade({'rubric_id':1,'criteria_scores':{'1':8},'total_score':8}),[200]))
        case('grading:score above rubric blocked',lambda: expect(grade({'rubric_id':1,'criteria_scores':{'1':999},'total_score':999}),[400]))
        case('grading:negative score blocked',lambda: expect(grade({'rubric_id':1,'total_score':-1}),[400]))
        case('grading:total must match criteria sum',lambda: expect(grade({'rubric_id':1,'criteria_scores':{'1':1},'total_score':10}),[400]))
        case('grading:cannot grade another councils topic',lambda: expect(grade({'rubric_id':1,'total_score':8},2),[400,403]))
        def first_grade_not_final():
            expect(grade({'rubric_id':1,'total_score':8}),[200]);assert db.session.get(Topic,1).defense_status=='pending','Passed published after only one of three council members grades'
        case('grading:one grade must not finalize full council result',first_grade_not_final)
        def decreasing_grade():
            expect(grade({'rubric_id':1,'total_score':8}),[200]);expect(req(client(11),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'total_score':2}),[200]);assert db.session.get(Topic,1).defense_status!='passed','Score decreased to 2 but result stays passed'
        case('grading:passed status consistent after score falls below threshold',decreasing_grade)
        # Progress/calendar validation.
        case('progress:past deadline blocked',lambda: expect(req(client(10),'POST','/api/topics/1/milestones',json={'name':'QA past','deadline':'2001-01-01T08:00'}),[400]))
        case('progress:future deadline accepted',lambda: expect(req(client(10),'POST','/api/topics/1/milestones',json={'name':'QA future','deadline':'2030-01-01T08:00'}),[201]))
        case('progress:percentage cannot exceed 100',lambda: expect(req(client(10),'POST','/api/topics/1/progress',json={'milestone_id':1,'percentage':150}),[400]))
        case('progress:milestone must belong to URL topic',lambda: expect(req(client(10),'POST','/api/topics/1/progress',json={'milestone_id':2,'percentage':50}),[400,403]))
        case('calendar:past meeting blocked',lambda: expect(req(client(1),'POST','/api/calendar/events',json={'title':'QA past','start_time':'2001-01-01T09:00','end_time':'2001-01-01T10:00'}),[400]))
        case('calendar:end before start blocked',lambda: expect(req(client(1),'POST','/api/calendar/events',json={'title':'QA reverse','start_time':'2030-01-01T10:00','end_time':'2030-01-01T09:00'}),[400]))
        case('calendar:outside office hours blocked',lambda: expect(req(client(1),'POST','/api/calendar/events',json={'title':'QA late','start_time':'2030-01-01T20:00','end_time':'2030-01-01T21:00'}),[400]))
        case('calendar:legacy meeting endpoint works',lambda: expect(req(client(1),'POST','/api/calendar/meetings',json={'date_time':'2030-01-01T09:00','notes':'QA'}),[201]))
        # Slots real create-book-repeat-cancel workflow.
        def slots_workflow():
            r=req(client(10),'POST','/api/slots',json={'dates':['2030-01-01'],'start_time':'09:00','end_time':'10:00','slot_minutes':30,'location':'QA101'});expect(r,[201]);assert r.json['created']==2
            slot=r.json['slots'][0]['id'];expect(req(client(1),'POST',f'/api/slots/{slot}/book',json={}),[200]);expect(req(client(2),'POST',f'/api/slots/{slot}/book',json={}),[409]);expect(req(client(1),'POST',f'/api/slots/{slot}/cancel',json={}),[200]);assert Meeting.query.count()==0
        case('slots:create book double-book blocked cancel releases meeting',slots_workflow)
        case('slots:student cannot create availability',lambda: expect(req(client(1),'POST','/api/slots',json={'dates':['2030-01-01'],'start_time':'09:00','end_time':'10:00'}),[403]))
        # Upload, review, profile, docs.
        def upload(c=None,**extra):
            data={'topic_id':'1','type':'outline','file':(io.BytesIO(b'%PDF-1.4 QA synthetic report'),'qa_report.pdf')};data.update(extra)
            return req(c or client(1),'POST','/api/submissions/upload',data=data)
        case('submission:valid upload',lambda: expect(upload(),[201]))
        case('submission:unrelated student blocked',lambda: expect(upload(client(3)),[403]))
        case('submission:anonymous spoof uploader blocked',lambda: expect(upload(client(),uploader_id='1'),[401,403]))
        case('submission:invalid type blocked',lambda: expect(upload(type='invented'),[400]))
        def expired_upload():
            b=db.session.get(Batch,1);b.submission_deadline=datetime.now()-timedelta(days=1);db.session.commit();expect(upload(),[400,403])
        case('submission:deadline enforced',expired_upload)
        def filename_collision():
            from unittest.mock import patch
            with patch('API.routes.submissions.time.time',return_value=1234567890):
                a=upload();expect(a,[201]);b=upload();expect(b,[201])
            assert a.json['submission']['file_url']!=b.json['submission']['file_url'],'Two versions point to the same overwritten file'
        case('submission:same filename same second preserves both versions',filename_collision)
        case('profile:invalid calendar DOB blocked',lambda: expect(req(client(1),'PUT','/api/profile/1',json={'dob':'31/02/2005'}),[400]))
        case('profile:invalid GPA blocked',lambda: expect(req(client(1),'PUT','/api/profile/1',json={'gpa':'900'}),[400]))
        case('profile:achievement added',lambda: expect(req(client(1),'POST','/api/profile/achievements',json={'name':'QA prize','year':'2026'}),[201]))
        case('chat:member send and search',lambda: expect(req(client(1),'POST','/api/chat/1/messages',json={'content':'QA hello'}),[201]))
        case('documents:template list',lambda: expect(req(client(1),'GET','/api/documents/templates'),[200]))
        # Analysis: upload, clean, and deterministic statistical sample.
        def dataset_workflow():
            r=req(client(1),'POST','/api/upload',data={'file':(io.BytesIO(b'x,y,g\n1,2,A\n2,4,A\n2,4,A\n3,6,B\n4,8,B\n'),'qa.csv')});expect(r,[200]);did=r.json['dataset_id']
            expect(req(client(1),'POST','/api/clean',json={'dataset_id':did,'drop_duplicates':True}),[200])
            from data_store import DATASETS
            assert len(DATASETS[did]['df'])==4,'Cleaning updates disk but analysis still uses five uncleaned rows in DATASETS'
        case('analysis:cleaned data must reach downstream statistics',dataset_workflow)
        from data_store import DATASETS
        import pandas as pd
        DATASETS['qa_stats']={'df':pd.DataFrame({'x':[1,2,3,4,5,6],'y':[2,4,6,8,10,12],'z':[2,3,2,5,4,7],'g':['A','A','A','B','B','B']}),'filename':'qa.csv'}
        for endpoint,payload in [('descriptive',{'cols':['x','y']}),('correlation',{'cols':['x','y']}),('reliability',{'cols':['x','y','z']}),('regression',{'target':'y','predictors':['x']}),('chi2',{'cols':['g','z']}),('anova',{'cols':['g','x']})]:
            case('analysis:'+endpoint+' valid sample',lambda e=endpoint,p=payload: expect(req(client(1),'POST','/api/analysis/'+e,json=dict(dataset_id='qa_stats',**p)),[200]))
        case('analysis:unknown column produces controlled validation error',lambda: expect(req(client(1),'POST','/api/analysis/correlation',json={'dataset_id':'qa_stats','cols':['missing','x']}),[400]))
        # Route collisions are saved as direct evidence.
        signatures=defaultdict(list)
        for rule in app.url_map.iter_rules():
            for method in rule.methods-{'HEAD','OPTIONS'}:signatures[(str(rule),method)].append(rule.endpoint)
        collisions=[{'path':p,'method':m,'endpoints':v} for (p,m),v in signatures.items() if len(v)>1]
        out={'summary':dict(Counter(x['status'] for x in RESULTS)),'cases':RESULTS,'route_collisions':collisions,'routes':[{'path':str(r),'methods':sorted(r.methods-{'HEAD','OPTIONS'}),'endpoint':r.endpoint} for r in app.url_map.iter_rules()]}
        (QA/'audit-results.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps({'summary':out['summary'],'collisions':collisions,'failures':[{'name':x['name'],'error':x['error']} for x in RESULTS if x['status']=='FAIL']},ensure_ascii=False,indent=2))

if __name__=='__main__':run()
