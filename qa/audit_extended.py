"""Additional route, workflow, rendering and JavaScript checks."""
from audit_system import *
from html.parser import HTMLParser
import subprocess
import re
import shutil

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids=[];self.assets=[];self.scripts=[];self.current=None;self.handlers=[];self.script_type=''
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if a.get('id'):self.ids.append(a['id'])
        if tag=='script':
            self.script_type=a.get('type','')
            if a.get('src'):self.assets.append(a['src'])
            elif self.script_type not in ('application/json','application/ld+json'):self.current=''
        if tag in ('img','link'):
            v=a.get('src') if tag=='img' else a.get('href')
            if v:self.assets.append(v)
        self.handlers += [(k,v) for k,v in attrs if k.startswith('on') and v]
    def handle_data(self,data):
        if self.current is not None:self.current+=data
    def handle_endtag(self,tag):
        if tag=='script' and self.current is not None:
            self.scripts.append(self.current);self.current=None

RENDER=[]
def run_extended():
    with app.app_context():
        db.create_all()
        case('auth:JWT student profile works',lambda:jwt_check('/api/students/profile'))
        case('legacy:JWT chat GET works',lambda:jwt_check('/api/chat/messages'))
        case('legacy:JWT chat POST works',lambda:jwt_check('/api/chat/messages',True))
        for uid,label in [(None,'anonymous'),(3,'student'),(12,'unrelated lecturer')]:
            case('approval:'+label+' cannot approve someone elses topic',lambda u=uid:expect(req(client(u),'POST','/api/topics/2/approve',json={'status':'approved'}),[401,403]))
        case('approval:lecturer rejection requires reason',lambda:expect(req(client(11),'POST','/api/topics/2/approve',json={'status':'rejected'}),[400]))
        case('approval:unrelated lecturer cannot review report',lambda:expect(req(client(12),'POST','/api/submissions/1/review',json={'status':'approved'}),[403]))
        case('approval:revision request requires feedback',lambda:expect(req(client(10),'POST','/api/submissions/1/review',json={'status':'revision_required'}),[400]))
        case('approval:faculty review validates status enum',lambda:expect(req(client(20),'POST','/api/submissions/1/faculty-review',json={'faculty_status':'anything'}),[400]))
        def faculty_old_version():
            db.session.add(Submission(topic_id=1,uploader_id=1,file_url='qa_new.pdf',type='outline',version=2,status='approved',faculty_status='pending'));db.session.commit()
            expect(req(client(20),'POST','/api/submissions/1/faculty-review',json={'faculty_status':'approved'}),[400])
        case('approval:faculty cannot approve superseded version',faculty_old_version)
        def faculty_before_mentor():
            db.session.get(Submission,1).status='submitted';db.session.commit();expect(req(client(20),'POST','/api/submissions/1/faculty-review',json={'faculty_status':'approved'}),[400])
        case('approval:faculty must wait for mentor approval',faculty_before_mentor)
        case('approval:mentor report revision sends notification and mail',lambda:review_mail())
        def update_council_supervisor():
            seed_published_report();add_council();expect(req(client(20),'PUT','/api/councils/1',json=council_payload(president=[10],block_supervisor=True)),[400])
        case('council:update still blocks supervisor',update_council_supervisor)
        def update_council_eligibility():
            round=seed_published_report(report_type='final');add_council()
            link=RoundSubmission.query.filter_by(round_id=round.id).one()
            db.session.get(Submission,link.submission_id).faculty_status='revision_required';db.session.commit()
            expect(req(client(20),'PUT','/api/councils/1',json=council_payload()),[400])
        case('council:update rechecks latest document eligibility',update_council_eligibility)
        def auto_eligible():
            seed_published_report();expect(req(client(20),'POST','/api/councils/auto-group-topics',json={'batch_id':1,'max_topics_per_council':5}),[200])
        case('council:auto grouping eligible topics',auto_eligible)
        def auto_supervisor_fallback():
            for uid in (13,14,15):db.session.get(User,uid).role='student'
            for tid,mid in [(3,11),(4,12)]:
                db.session.add(Topic(id=tid,title=f'QA AI {tid}',batch_id=1,mentor_id=mid,status='approved',field='AI'))
            db.session.commit()
            for tid in (3,4):
                for typ in ('outline','final'):db.session.add(Submission(topic_id=tid,uploader_id=1,file_url='qa.pdf',type=typ,status='approved',faculty_status='approved'))
            db.session.commit()
            for tid in (1,3,4):seed_published_report(topic_id=tid)
            r=req(client(20),'POST','/api/councils/auto-group-topics',json={'batch_id':1,'apply':True});expect(r,[400,409])
        case('council:auto grouping must stop when every lecturer is supervisor',auto_supervisor_fallback)
        def auto_notifications():
            seed_published_report()
            r=req(client(20),'POST','/api/councils/auto-group-topics',json={'batch_id':1,'apply':True,'meeting_date':(datetime.now()+timedelta(days=30)).strftime('%Y-%m-%d'),'meeting_time':'09:00'});expect(r,[201]);assert MAIL,'Auto-apply creates councils without emailing participants'
        case('historical:auto-created councils send participant notifications and mail',auto_notifications)
        case('assignment:student denied',lambda:expect(req(client(1),'GET','/api/assignment/requests'),[403]))
        case('assignment:faculty list',lambda:expect(req(client(20),'GET','/api/assignment/requests'),[200]))
        def mentor_change_while_invited():
            t=db.session.get(Topic,2);t.status='waiting_for_members';db.session.commit()
            expect(req(client(3),'POST','/api/topics/2/change-mentor',json={'mentor_id':10,'confirm_research_mismatch':True}),[200]);assert db.session.get(Topic,2).status=='waiting_for_members','Mentor change skips still-pending student invitation'
        case('assignment:student mentor change preserves pending invitations',mentor_change_while_invited)
        def no_capacity():
            for k in range(5):db.session.add(Topic(title=f'QA quota {k}',mentor_id=10,batch_id=1,status='approved'))
            db.session.commit();expect(req(client(3),'POST','/api/topics/2/change-mentor',json={'mentor_id':10}),[400,409])
        case('historical:student mentor change enforces available capacity',no_capacity)
        case('historical:faculty reassign enforces research fit',lambda:expect(req(client(20),'POST','/api/assignment/reassign',json={'topic_id':1,'new_mentor_id':12,'confirm_approved':True}),[400,409]))
        case('group:create for new student',lambda:expect(req(client(5),'POST','/api/groups/create',json={'name':'QA group'}),[201]))
        case('group:duplicate active membership denied',lambda:expect(req(client(1),'POST','/api/groups/create',json={'name':'QA duplicate'}),[400]))
        case('group:outsider cannot rename',lambda:expect(req(client(3),'PUT','/api/groups/1/name',json={'name':'QA forged'}),[403]))
        case('group:outsider cannot invite',lambda:expect(req(client(3),'POST','/api/groups/1/invite',json={'student_id':'SV0005'}),[403]))
        case('notifications:anonymous denied',lambda:expect(req(client(),'GET','/api/notifications'),[401]))
        case('notifications:cannot mark others notification',lambda:expect(req(client(3),'PATCH','/api/notifications/1/read'),[404,403]))
        case('notifications:sync returns role state',lambda:expect(req(client(1),'GET','/api/notifications/sync'),[200]))
        def old_faculty_approval_sync():
            first=req(client(20),'GET','/api/notifications/sync').json['system_state_hash']
            db.session.get(Submission,1).faculty_status='revision_required';db.session.commit()
            second=req(client(20),'GET','/api/notifications/sync').json['system_state_hash']
            assert first!=second,'Changing faculty review on a non-latest submission leaves synchronization fingerprint unchanged'
        case('sync:older submission faculty review must change system fingerprint',old_faculty_approval_sync)
        def reminder():
            db.session.get(Milestone,1).deadline=datetime.utcnow()+timedelta(days=1);db.session.commit()
            from event_mailer import check_and_send_deadline_reminders
            first=check_and_send_deadline_reminders();second=check_and_send_deadline_reminders()
            assert first and not second, f'Expected reminders first run only; got {len(first)}, {len(second)}'
        case('historical:deadline reminder emits once per 24h',reminder)
        case('reminders:anonymous cannot trigger email cron',lambda:expect(req(client(),'GET','/api/notifications/cron/check-deadlines'),[401,403]))
        # File uploads and accesses are contained under qa/static because cwd is qa.
        case('profile:transcript upload',lambda:expect(req(client(1),'POST','/api/user/upload-transcript',data={'file':(io.BytesIO(qa_pdf_bytes()),'qa_transcript.pdf')}),[200]))
        case('profile:avatar upload',lambda:expect(req(client(1),'POST','/api/user/upload-avatar',data={'file':(qa_avatar_image(),'qa.png')}),[200]))
        case('chat:anonymous cannot upload executable HTML',lambda:expect(req(client(),'POST','/api/chat/1/upload',data={'file':(io.BytesIO(b'<p>QA</p>'),'qa.html')}),[401,403,400]))
        def download_template():
            p=QA/'qa_template.docx';p.write_bytes(b'QA template')
            db.session.add(DocumentTemplate(id=1,name='QA template',file_url=str(p),type='outline'));db.session.commit()
            expect(req(client(1),'GET','/api/documents/templates/1/download'),[200])
        case('documents:stored filesystem path downloads correctly',download_template)
        def submission_download():
            r=req(client(1),'POST','/api/submissions/upload',data={'topic_id':'1','type':'outline','file':(io.BytesIO(qa_pdf_bytes()),'qa_download.pdf')});expect(r,[201])
            expect(req(client(1),'GET',f'/api/submissions/download/{r.json["submission"]["id"]}'),[200])
        case('submission:uploaded report downloads',submission_download)
        def init_db_works():
            import runpy
            runpy.run_path(str(ROOT/'init_db.py'),run_name='__main__')
        case('setup:init_db runs with current models',init_db_works)
        case('permission:anonymous cannot delete unused student',lambda:expect(req(client(),'DELETE','/api/profile/6'),[401,403]))
        case('permission:anonymous cannot delete closed batch',lambda:expect(req(client(),'DELETE','/api/batches/2'),[401,403]))
        case('permission:anonymous cannot replace rubric',lambda:expect(req(client(),'PUT','/api/rubrics',json={'id':1,'name':'QA altered','criteria_json':[],'total_score':999}),[401,403]))
        def transcript_council():
            add_council();r=req(client(20),'POST','/api/councils/1/upload-minutes',data={'file':(io.BytesIO(qa_pdf_bytes()),'qa_minutes.pdf')});expect(r,[200]);assert MAIL and Notification.query.count()>1
        case('historical:council minutes emit result links to participants',transcript_council)
        def council_decision():
            add_council();expect(req(client(20),'POST','/api/councils/1/upload-decision',data={'file':(io.BytesIO(qa_pdf_bytes()),'qa_decision.pdf')}),[200])
        case('historical:council decision file upload supported',council_decision)
        def lecturer_case():
            for u in User.query.filter_by(role='lecturer'):u.role='Lecturer'
            db.session.commit();r=req(client(1),'GET','/api/ai/explore-data');expect(r,[200]);assert len(r.json['mentors'])==6,'AI context loses all uppercase Lecturer accounts'
        case('roles:AI mentor directory handles title-case Lecturer',lecturer_case)
        def numerical_statistics():
            from API.statistics import calculate_correlation,calculate_regression,calculate_descriptive_detailed,calculate_reliability
            import pandas as pd
            frame=pd.DataFrame({'x':[1,2,3,4,5,6],'y':[2,4,6,8,10,12]})
            corr=calculate_correlation(frame,['x','y']);assert corr['matrix'][0]['y']==1
            regression=calculate_regression(frame,'y',['x']);assert regression['r_squared']==1;assert regression['coefficients'][1]['coefficient']==2
            descriptive=calculate_descriptive_detailed(frame,['x']);assert descriptive['stats'][0]['mean']==3.5
            reliability=calculate_reliability(frame,['x','y']);assert abs(reliability['alpha']-0.889)<0.001
        case('analysis:numerical reference correlation regression mean alpha',numerical_statistics)
        def constant_correlation():
            from data_store import DATASETS
            import pandas as pd
            DATASETS['qa_const']={'df':pd.DataFrame({'a':[1,1,1],'b':[2,3,4]})}
            r=req(client(1),'POST','/api/analysis/correlation',json={'dataset_id':'qa_const','cols':['a','b']})
            assert 'NaN' not in r.get_data(as_text=True),'API emits nonstandard JSON NaN for undefined correlation'
        case('analysis:constant columns produce valid JSON',constant_correlation)
        def phantom_completion():
            db.session.add(Group(id=3,name='QA progress group',leader_id=5,mentor_id=10,batch_id=1,status='approved'));db.session.flush()
            db.session.add(GroupMember(group_id=3,student_id=5,status='accepted'))
            db.session.add(Topic(id=3,title='QA progress defaults',mentor_id=10,batch_id=1,group_id=3,status='approved'));db.session.commit()
            expect(req(client(5),'POST','/api/submissions/upload',data={'topic_id':'3','type':'progress','file':(io.BytesIO(qa_pdf_bytes()),'qa_progress.pdf')}),[400])
            assert Milestone.query.filter_by(topic_id=3,status='completed').count()==0,'Progress upload fabricates a completed milestone before review'
        case('progress:first upload cannot fabricate completed milestone',phantom_completion)
        case('ai:empty question rejected',lambda:expect(req(client(1),'POST','/api/ai/chat-ideas',json={'message':''}),[400]))
        def ai_missing_key():
            r=req(client(1),'POST','/api/ai/chat-ideas',json={'message':'QA synthetic test'});expect(r,[400,503]);assert not r.json.get('success')
        case('ai:missing provider key gives explicit failure status',ai_missing_key)
        case('export:Word report generates',lambda:expect(req(client(1),'POST','/api/generate_doc',json={'analysis_ii':'QA synthetic report'}),[200]))
        # All registered GET APIs: smoke only, separate from security/business assertions.
        for rule in app.url_map.iter_rules():
            if not str(rule).startswith('/api/') or 'GET' not in rule.methods:continue
            p=re.sub(r'<(?:\w+:)?\w+>','1',str(rule))
            case('api GET smoke:'+p,lambda path=p:expect(req(client(20),'GET',path),[200,400,401,403,404,410,422]))
        # Empty JSON validation on every JSON/multipart write endpoint: no 500s.
        for rule in app.url_map.iter_rules():
            if not str(rule).startswith('/api/') or not (rule.methods & {'POST','PUT','PATCH'}):continue
            method=sorted(rule.methods & {'POST','PUT','PATCH'})[0];p=re.sub(r'<(?:\w+:)?\w+>','1',str(rule))
            case('empty-body:'+method+' '+p,lambda path=p,m=method:expect(req(client(20),m,path,json={}),[200,201,400,401,403,404,409,410,415,422]))
        seed();add_council()
        # Render every HTML page, compile all inline scripts/handlers and check local assets/duplicate ids.
        for rule in app.url_map.iter_rules():
            p=str(rule)
            if '<' in p or 'GET' not in rule.methods or not p.startswith(('/student','/faculty','/lecturer','/admin','/analysis','/repository','/login')):continue
            uid=20 if p.startswith('/faculty') else 10 if p.startswith('/lecturer') else 21 if p=='/admin' else 1
            r=client(uid).get(p)
            if r.status_code!=200:continue
            parser=PageParser();parser.feed(r.get_data(as_text=True))
            tag=p.strip('/').replace('/','_') or 'index'
            folder=QA/'rendered';folder.mkdir(exist_ok=True)
            (folder/(tag+'.html')).write_text(r.get_data(as_text=True),encoding='utf-8')
            errors=[];compile_items=[]
            for k,script in enumerate(parser.scripts):
                js=folder/f'{tag}_{k}.js';js.write_text(script,encoding='utf-8')
                compile_items.append({'name':str(js.relative_to(ROOT)),'code':script})
            for k,(event_name,handler) in enumerate(parser.handlers):
                compile_items.append({'name':f'{tag} handler {k} {event_name}','code':'function handler(event){'+handler+'\n}'})
            compiler="let s='';process.stdin.setEncoding('utf8');process.stdin.on('data',d=>s+=d);process.stdin.on('end',()=>{const vm=require('vm');const out=[];for(const x of JSON.parse(s)){try{new vm.Script(x.code,{filename:x.name})}catch(e){out.push({name:x.name,error:e.message})}}process.stdout.write(JSON.stringify(out))});"
            compiled=subprocess.run(['node','-e',compiler],input=json.dumps(compile_items),capture_output=True,text=True,encoding='utf-8')
            errors=json.loads(compiled.stdout) if compiled.returncode==0 else [{'error':compiled.stderr[:500]}]
            bad_assets=[]
            for asset in sorted(set(parser.assets)):
                if asset.startswith('/static/') and client(uid).get(asset).status_code==404:bad_assets.append(asset)
            RENDER.append({'page':p,'script_errors':errors,'duplicate_ids':[x for x,n in Counter(parser.ids).items() if n>1],'missing_assets':bad_assets})
        js_sources=[]
        for path in (ROOT/'static').rglob('*.js'):
            if 'uploads' in path.parts:continue
            result=subprocess.run(['node','--check',str(path)],capture_output=True,text=True,encoding='utf-8')
            js_sources.append({'path':str(path.relative_to(ROOT)),'ok':not result.returncode,'error':result.stderr[:600]})
        out={'summary':dict(Counter(x['status'] for x in RESULTS)),'cases':RESULTS,'rendered_pages':RENDER,'static_js':js_sources}
        (QA/'audit-extended-results.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps({'summary':out['summary'],'render_issues':[x for x in RENDER if x['script_errors'] or x['duplicate_ids'] or x['missing_assets']],'failures':[{'name':x['name'],'error':x['error']} for x in RESULTS if x['status']=='FAIL']},ensure_ascii=False,indent=2))

def jwt_check(path,post=False):
    c=client();r=req(c,'POST','/api/auth/login',json={'username':'qa1','password':PASSWORD});expect(r,[200])
    h={'Authorization':'Bearer '+r.json['access_token']}
    expect(req(c,'POST' if post else 'GET',path,headers=h,**({'json':{'text':'QA JWT test','receiver_id':2}} if post else {})),[201] if post else [200])

def review_mail():
    expect(req(client(10),'POST','/api/submissions/1/review',json={'status':'revision_required','feedback':'QA please revise'}),[200])
    assert MAIL,'No email emitted';assert Notification.query.filter(Notification.user_id==1).count()>1,'No student notification'




def qa_avatar_image():
    from PIL import Image
    stream=io.BytesIO();Image.new('RGB',(8,8),(80,120,200)).save(stream,format='PNG');stream.seek(0);return stream

if __name__=='__main__':run_extended()
