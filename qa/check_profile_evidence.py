"""Profile provenance, evidence files, scoped verification, invalidation and export labels.

Uses the isolated synthetic QA database and blocks SMTP through audit_runtime.
"""
from audit_system import *
from profile_evidence import current_evidence,status_for,official_records
from audit_extended import PageParser
from PIL import Image
from unittest.mock import patch
import subprocess

def image_bytes(fmt='PNG'):
    stream=io.BytesIO();Image.new('RGB',(18,24),(60,90,130)).save(stream,format=fmt);return stream.getvalue()

def add(kind='achievement',uid=1,proof=False,**extra):
    data={'name':'QA certificate','year':'2026','description':'QA claim'} if kind=='achievement' else {'name':'QA Python'} if kind=='skill' else {'project_name':'QA science project','role':'Researcher','duration':'2026','description':'QA contribution'}
    data.update(extra)
    if proof:
        data.update(issuer='QA issuing university',reference_code='QA-CERT-2026',source_url='https://example.edu/verify/QA-CERT-2026',files=(io.BytesIO(image_bytes()),'minh_chung.png'))
        response=req(client(uid),'POST',f'/api/profile/{dict(achievement="achievements",skill="skills",experience="experiences")[kind]}',data=data)
    else:response=req(client(uid),'POST',f'/api/profile/{dict(achievement="achievements",skill="skills",experience="experiences")[kind]}',json=data)
    expect(response,[201]);return response.json

def review_payload(**extra):
    data=dict(decision='verified',method='official_lookup',reference='QA university issuer record CERT-2026',reason='Đã đối chiếu nội dung với hồ sơ gốc của đơn vị cấp.')
    data.update(extra);return data

def verify(eid,uid=10,**extra):
    return req(client(uid),'POST',f'/api/profile/evidence/{eid}/review',json=review_payload(**extra))

def draft_immediate():
    for kind in ('skill','achievement','experience'):
        row=add(kind);assert row['verification']['status']=='self_declared'
    profile=req(client(3),'GET','/api/profile/1');expect(profile,[200]);assert all(len(profile.json[key])==1 for key in ('skills','achievements','experiences'))
    assert ProfileEvidence.query.count()==0

def photo_evidence_immediate():
    item=add(proof=True);eid=item['verification']['evidence_id']
    assert item['verification']['status']=='evidenced' and not item['verification']['scoring_eligible']
    row=db.session.get(ProfileEvidence,eid);assert not row.review_requested and row.files and row.reviews[0].action=='submitted'
    for uid in (1,3,10,20):
        page=req(client(uid),'GET','/profile/1');expect(page,[200]);assert 'QA certificate' in page.text and 'Có minh chứng, chưa xác minh' in page.text

def five_states():
    a=add();b=add(proof=True);c=add(proof=True);d=add(proof=True)
    expect(verify(c['verification']['evidence_id']),[200]);expect(verify(d['verification']['evidence_id'],decision='rejected',reason='Không tìm được mã chứng nhận trong dữ liệu của đơn vị cấp.'),[200])
    rows=req(client(3),'GET','/api/profile/1').json
    states={item['verification']['status'] for item in rows['achievements']};states.update(item['status'] for item in rows['official_records'])
    assert states=={'self_declared','evidenced','verified','official','rejected'},states
    fragment=req(client(3),'GET','/api/profile/1/portfolio');expect(fragment,[200])
    for status in states:assert 'verify-'+status in fragment.text

def optional_request():
    a=add(proof=True);eid=a['verification']['evidence_id'];assert not db.session.get(ProfileEvidence,eid).review_requested
    response=req(client(1),'POST',f'/api/profile/evidence/{eid}/request');expect(response,[200]);assert db.session.get(ProfileEvidence,eid).review_requested
    assert Notification.query.filter_by(user_id=10).count()==1 and Notification.query.filter_by(user_id=20).count()==1
    assert Notification.query.filter_by(user_id=11).count()==0 and Notification.query.filter_by(user_id=21).count()==0
    expect(req(client(1),'POST',f'/api/profile/evidence/{eid}/request'),[200]);assert len([r for r in db.session.get(ProfileEvidence,eid).reviews if r.action=='requested'])==1
    expect(verify(eid),[200]);assert not db.session.get(ProfileEvidence,eid).review_requested

def scoped_permissions():
    a=add(proof=True);eid=a['verification']['evidence_id']
    for uid in (1,2,11,21):expect(verify(eid,uid),[403])
    expect(verify(eid,10),[200]);expect(verify(eid,20),[200])
    db.session.get(User,20).faculty='Kinh tế';db.session.commit();expect(verify(eid,20),[403])
    for uid,expected in ((10,1),(11,0),(20,0),(21,1)):
        response=req(client(uid),'GET','/api/profile/evidence/queue');expect(response,[200]);assert len(response.json['items'])==expected

def authority_cannot_be_self_changed():
    expect(req(client(1),'PUT','/api/profile/1',json={'faculty':'Kinh tế'}),[403])
    expect(req(client(10),'PUT','/api/profile/10',json={'faculty':'Kinh tế'}),[403])
    expect(req(client(20),'PUT','/api/profile/20',json={'faculty':'Kinh tế'}),[403])
    expect(req(client(20),'PUT','/api/profile/1',json={'faculty':'Kinh tế'}),[403])
    expect(req(client(10),'PUT','/api/profile/1',json={'full_name':'QA overridden'}),[403])
    db.session.get(User,20).faculty='Kinh tế';db.session.commit()
    expect(req(client(20),'PUT','/api/profile/1',json={'full_name':'QA overridden'}),[403])

def private_files():
    item=add(proof=True);row=db.session.get(ProfileEvidence,item['verification']['evidence_id']);file=row.files[0]
    path=f'/api/profile/evidence/files/{file.id}';alias='/static/uploads/profile-evidence/'+file.storage_name
    for uid,allowed in ((None,False),(1,True),(2,False),(10,True),(11,False),(20,True),(21,True)):
        for url in (path,alias):
            response=req(client(uid),'GET',url);expect(response,[200] if allowed else [401,403])
            if allowed:assert response.mimetype=='image/png' and response.data.startswith(b'\x89PNG')
    db.session.get(User,20).faculty='Kinh tế';db.session.commit()
    expect(req(client(20),'GET',path),[403]);expect(req(client(20),'GET',alias),[403])
    response=req(client(1),'GET',path+'?download=1');assert 'attachment' in response.headers['Content-Disposition']

def sources_private():
    item=add(proof=True);eid=item['verification']['evidence_id'];expect(verify(eid,reason='Đã đối chiếu mã QA-PRIVATE-CODE từ đơn vị cấp.'),[200])
    response=req(client(2),'GET','/api/profile/1');expect(response,[200]);body=response.text
    assert 'QA-PRIVATE-CODE' not in body and 'QA-CERT-2026' not in body and '/evidence/files/' not in body
    expect(req(client(2),'GET','/api/profile/evidence?user_id=1'),[403]);expect(req(client(),'GET','/api/profile/evidence'),[401])

def edit_invalidates():
    item=add(proof=True);eid=item['verification']['evidence_id'];expect(verify(eid,20,scoring_eligible=True,rule_reference='Quy chế NCKH số QA-2026, Điều 5'),[200])
    response=req(client(1),'PUT',f'/api/profile/achievements/{item["id"]}',json={'name':'QA corrected name'});expect(response,[200]);assert response.json['verification']['status']=='self_declared' and not response.json['verification']['scoring_eligible']
    row=db.session.get(ProfileEvidence,eid);assert not row.is_current and not row.scoring_eligible and row.reviews[-1].action=='invalidated'
    expect(verify(eid),[409]);expect(req(client(1),'POST',f'/api/profile/evidence/{eid}/request'),[409])

def replace_invalidates():
    item=add(proof=True);old=item['verification']['evidence_id'];expect(verify(old),[200]);oldfile=db.session.get(ProfileEvidence,old).files[0].id
    response=req(client(1),'POST','/api/profile/evidence',data={'kind':'achievement','item_id':str(item['id']),'files':(io.BytesIO(qa_pdf_bytes()),'updated.pdf')});expect(response,[201]);new=response.json['evidence']
    assert new['version']==2 and new['status']=='evidenced' and new['reviewer_name'] is None
    assert not db.session.get(ProfileEvidence,old).is_current and EvidenceFile.query.get(oldfile)
    history=req(client(1),'GET','/api/profile/evidence').json['items'];assert len(history)==2 and all(item['history'] for item in history)

def same_content_keeps_verification():
    item=add(proof=True);eid=item['verification']['evidence_id'];expect(verify(eid),[200])
    response=req(client(1),'PUT',f'/api/profile/achievements/{item["id"]}',json={'name':'QA certificate'});expect(response,[200]);assert response.json['verification']['status']=='verified'

def identity_edit_invalidates():
    a=add(proof=True);expect(verify(a['verification']['evidence_id']),[200])
    transcript=req(client(1),'POST','/api/user/upload-transcript',data={'file':(io.BytesIO(qa_pdf_bytes()),'transcript.pdf')});expect(transcript,[200]);eid=transcript.json['evidence']['id'];expect(verify(eid),[200])
    expect(req(client(1),'PUT','/api/profile/1',json={'gpa':'3.45'}),[200]);assert status_for(1,'transcript')['status']=='self_declared'
    assert status_for(1,'achievement',a['id'])['status']=='verified'
    expect(req(client(1),'PUT','/api/profile/1',json={'full_name':'QA corrected full name'}),[200]);assert status_for(1,'achievement',a['id'])['status']=='self_declared'

def deleted_claim_history():
    item=add(proof=True);eid=item['verification']['evidence_id'];expect(verify(eid),[200])
    expect(req(client(1),'DELETE',f'/api/profile/achievements/{item["id"]}'),[200]);assert not db.session.get(Achievement,item['id'])
    row=db.session.get(ProfileEvidence,eid);assert row and row.reviews and not row.is_current
    expect(verify(eid),[409])

def review_requirements():
    item=add(proof=True);eid=item['verification']['evidence_id']
    for changes in ({'reason':'short'},{'reference':''},{'method':'upload_only'},{'decision':'official'},{'points':99},{'reference':'http://issuer.example/verify'},{'scoring_eligible':True,'rule_reference':'A school rule'}):
        expect(verify(eid,10,**changes),[400])
    expect(verify(eid,20,scoring_eligible=True,rule_reference=''),[400]);assert db.session.get(ProfileEvidence,eid).status=='evidenced'

def scoring_gate():
    achievement=add(proof=True);eid=achievement['verification']['evidence_id'];expect(verify(eid),[200]);assert not status_for(1,'achievement',achievement['id'])['scoring_eligible']
    expect(verify(eid,20,scoring_eligible=True,rule_reference='Quy chế NCKH QA-2026, Điều 5'),[200]);assert status_for(1,'achievement',achievement['id'])['scoring_eligible']
    skill=add('skill',proof=True);expect(verify(skill['verification']['evidence_id'],20,scoring_eligible=True,rule_reference='Quy chế QA'),[400])
    expect(verify(eid,20,decision='rejected',reason='Đơn vị cấp đã thu hồi xác nhận theo thông báo chính thức.'),[200]);assert not status_for(1,'achievement',achievement['id'])['scoring_eligible']

def admin_fraud():
    item=add(proof=True);eid=item['verification']['evidence_id'];expect(verify(eid),[200])
    for uid in (1,10,20):expect(req(client(uid),'POST',f'/api/profile/evidence/{eid}/fraud',json={'reason':'Đã xác định nội dung giả mạo theo hồ sơ gốc.','reference':'QA Fraud Case 2026'}),[403])
    expect(req(client(21),'POST',f'/api/profile/evidence/{eid}/fraud',json={'reason':'Đã xác định nội dung giả mạo theo hồ sơ gốc.','reference':'QA Fraud Case 2026'}),[200])
    row=db.session.get(ProfileEvidence,eid);assert row.status=='rejected' and row.reviews[-1].action=='fraud_rejected' and row.reviewer_id==21
    assert Notification.query.filter_by(user_id=1).count()>=3

def valid_formats():
    item=add()
    for fmt,suffix in (('PNG','png'),('JPEG','jpg'),('WEBP','webp')):
        response=req(client(1),'POST','/api/profile/evidence',data={'kind':'achievement','item_id':str(item['id']),'files':(io.BytesIO(image_bytes(fmt)),'photo.'+suffix)});expect(response,[201]);assert response.json['evidence']['status']=='evidenced'
    response=req(client(1),'POST','/api/user/upload-transcript',data={'transcript':(io.BytesIO(qa_pdf_bytes()),'bang_diem.pdf')});expect(response,[200]);assert response.json['verification']['status']=='evidenced'
    assert response.json['evidence']['files'][0]['mime_type']=='application/pdf'

def invalid_format(raw,name):
    item=add();before=ProfileEvidence.query.count()
    response=req(client(1),'POST','/api/profile/evidence',data={'kind':'achievement','item_id':str(item['id']),'files':(io.BytesIO(raw),name)});expect(response,[400]);assert ProfileEvidence.query.count()==before

def bad_file_atomic():
    response=req(client(1),'POST','/api/profile/achievements',data={'name':'QA never saved','files':(io.BytesIO(b'not an image'),'fake.png')});expect(response,[400]);assert Achievement.query.count()==0 and ProfileEvidence.query.count()==0

def active_pdf_rejected():
    from pypdf import PdfWriter
    from pypdf.generic import NameObject,DictionaryObject,TextStringObject
    writer=PdfWriter();writer.add_blank_page(width=100,height=100)
    writer._root_object[NameObject('/OpenAction')]=DictionaryObject({NameObject('/S'):NameObject('/JavaScript'),NameObject('/JS'):TextStringObject('/* QA inert validation fixture */')})
    stream=io.BytesIO();writer.write(stream);invalid_format(stream.getvalue(),'active.pdf')

def file_limits():
    item=add();base={'kind':'achievement','item_id':str(item['id'])}
    for data in (dict(base,files=[(io.BytesIO(image_bytes()),f'{i}.png') for i in range(6)]),dict(base,files=(io.BytesIO(b'x'*(10*1024*1024+1)),'large.png'))):expect(req(client(1),'POST','/api/profile/evidence',data=data),[400])

def no_reviewer_request():
    db.session.get(User,20).faculty='Kinh tế';db.session.commit()
    item=add(uid=5,proof=True);response=req(client(5),'POST',f'/api/profile/evidence/{item["verification"]["evidence_id"]}/request');expect(response,[200])
    assert response.json['reviewers_count']==0 and 'chưa có' in response.json['message']

def legacy_transcript_label():
    db.session.get(User,1).transcript_url='uploads/transcripts/legacy.pdf';db.session.commit()
    info=status_for(1,'transcript');assert info['status']=='evidenced' and not info['scoring_eligible']
    page=req(client(1),'GET','/profile/1');expect(page,[200]);assert 'Đã xác thực trên hệ thống' not in page.text

def static_aliases_private():
    item=add(proof=True);file=db.session.get(ProfileEvidence,item['verification']['evidence_id']).files[0]
    for path in (f'/static/uploads/PROFILE-EVIDENCE/{file.storage_name}',f'/static/uploads/avatars/../profile-evidence/{file.storage_name}',f'/static/assets/../uploads/profile-evidence/{file.storage_name}'):
        expect(req(client(2),'GET',path),[403]);expect(req(client(),'GET',path),[401])

def public_sources():
    item=add()
    for link in ('javascript:alert(1)','http://issuer.example/verify','https://127.0.0.1/verify','https://10.0.0.1/verify','https://localhost/x','https://example.internal/x','https://name:password@example.edu/x'):
        expect(req(client(1),'POST','/api/profile/evidence',data={'kind':'achievement','item_id':str(item['id']),'source_url':link}),[400])
    for metadata in ({'source_url':'https://issuer.example.edu/check'},{'issuer':'QA official issuer','reference_code':'CERT2026'}):
        with patch('socket.create_connection',side_effect=AssertionError('Source should never be fetched by the app')):
            response=req(client(1),'POST','/api/profile/evidence',data={'kind':'achievement','item_id':str(item['id']),**metadata});expect(response,[201]);assert response.json['evidence']['status']=='evidenced'

def ownership():
    item=add()
    expect(req(client(2),'PUT',f'/api/profile/achievements/{item["id"]}',json={'name':'Hijacked'}),[404])
    expect(req(client(2),'DELETE',f'/api/profile/achievements/{item["id"]}'),[404])
    expect(req(client(2),'POST','/api/profile/evidence',data={'kind':'achievement','item_id':str(item['id']),'issuer':'QA university','reference_code':'QA-1'}),[404])

def forged_status():
    for name,value in (('status','verified'),('verified',True),('scoring_eligible',True),('points',50)):
        expect(req(client(1),'POST','/api/profile/achievements',json={'name':'QA forged',name:value}),[400])
    item=add();expect(req(client(1),'POST','/api/profile/evidence',data={'kind':'achievement','item_id':str(item['id']),'issuer':'University','reference_code':'CERT','status':'official'}),[400])

def official_truth():
    rows=official_records(1);assert len(rows)==1 and rows[0]['status']=='official' and rows[0]['score'] is None
    topic=db.session.get(Topic,1);topic.defense_score=9.7;topic.defense_status='pending';db.session.commit();assert official_records(1)[0]['score'] is None
    topic.defense_status='passed';db.session.commit();assert official_records(1)[0]['score']==9.7
    assert official_records(3)==[] and len(official_records(2))==1

def staff_and_export_render():
    a=add(proof=True);expect(verify(a['verification']['evidence_id']),[200])
    for uid in (1,3,10,20,21):
        page=req(client(uid),'GET','/profile/1');expect(page,[200]);assert 'QA certificate' in page.text and 'Đã xác minh' in page.text and 'Xác thực từ dữ liệu chính thức' in page.text
        assert 'Đã xác thực trên hệ thống' not in page.text and 'data-profile-print' in page.text
        parser=PageParser();parser.feed(page.text);assert not [key for key,n in Counter(parser.ids).items() if n>1]
    for uid,path in ((20,'/faculty/verification'),(10,'/lecturer/verification'),(21,'/faculty/verification')):expect(req(client(uid),'GET',path),[200])
    expect(req(client(1),'GET','/api/profile/evidence/queue'),[403])
    style=(ROOT/'static/assets/css/profile_evidence.css').read_text(encoding='utf-8');assert '@media print' in style and '.verify-state' in style

def lecturer_portfolio():
    a=add(uid=10,proof=True);page=req(client(1),'GET','/profile/10');expect(page,[200]);assert 'QA certificate' in page.text and 'Có minh chứng, chưa xác minh' in page.text
    expect(verify(a['verification']['evidence_id'],10),[403]);expect(verify(a['verification']['evidence_id'],20),[200])

def rendered_js_details():
    item=add(proof=True);row=db.session.get(ProfileEvidence,item['verification']['evidence_id'])
    from profile_evidence import serialize
    data=serialize(row,True);data['issuer']='<img src=x onerror=QA>';data['claim']['name']='<script>QA</script>'
    script=r'''const vm=require('vm'),fs=require('fs');const context={window:{},document:{querySelector(){return null}},URL,fetch:async()=>{},console};vm.createContext(context);vm.runInContext(fs.readFileSync('static/assets/js/profile_evidence.js','utf8'),context);const row=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(context.window.ProfileEvidence.detail(row));'''
    process=subprocess.run(['node','-e',script],cwd=ROOT,input=json.dumps(data),capture_output=True,text=True,encoding='utf-8')
    assert process.returncode==0,process.stderr
    assert '<script>' not in process.stdout and '<img src=x' not in process.stdout and '&lt;script&gt;' in process.stdout and 'Cung cấp minh chứng' in process.stdout

def main():
    with app.app_context():
        db.create_all()
        checks=[('immediate drafts without review',draft_immediate),('image evidence is unverified and immediately public',photo_evidence_immediate),('all five independent status labels',five_states),('optional request notifies only scoped reviewers',optional_request),('lecturer faculty admin and self verification scope',scoped_permissions),('managed unit cannot be forged to gain scope',authority_cannot_be_self_changed),('API and static aliases enforce private file scope',private_files),('source details private while claim labels visible',sources_private),('editing claim invalidates verified credit and preserves history',edit_invalidates),('replacing evidence creates version and invalidates old review',replace_invalidates),('no-op edit preserves verification',same_content_keeps_verification),('name and GPA changes invalidate related evidence',identity_edit_invalidates),('delete retains provenance history',deleted_claim_history),('review requires source method reason and authority',review_requirements),('official scoring requires faculty verification and school rule',scoring_gate),('admin handles fraud without approving profiles',admin_fraud),('valid PNG JPEG WEBP PDF accepted without auto-authentication',valid_formats),('failed upload rolls back claim',bad_file_atomic),('file counts and sizes enforced',file_limits),('public source metadata with no network fetch',public_sources),('claim ownership enforced',ownership),('client cannot forge verification or points',forged_status),('official facts derive from approved and published records',official_truth),('all roles render labels and export controls',staff_and_export_render),('lecturer profile also supports evidence',lecturer_portfolio),('detail rendering escapes all supplied text',rendered_js_details)]
        for name,fn in checks:case('profile-evidence:'+name,fn)
        case('profile-evidence:active PDF fixture rejected',active_pdf_rejected)
        case('profile-evidence:optional request reports absence of authorized reviewer',no_reviewer_request)
        case('profile-evidence:legacy transcript is never implicitly authenticated',legacy_transcript_label)
        case('profile-evidence:normalized static aliases cannot bypass evidence ownership',static_aliases_private)
        for name,raw,filename in [('renamed script',b'<script>QA</script>','fake.png'),('corrupt PDF',b'%PDF QA invalid','fake.pdf'),('unsupported SVG',b'<svg/>','fake.svg')]:case('profile-evidence:reject '+name,lambda r=raw,n=filename:invalid_format(r,n))
        output={'summary':dict(Counter(row['status'] for row in RESULTS)),'cases':RESULTS}
        (QA/'profile-evidence-results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps({'summary':output['summary'],'failures':[row for row in RESULTS if row['status']=='FAIL']},ensure_ascii=False,indent=2))
        return int(any(row['status']=='FAIL' for row in RESULTS))

if __name__=='__main__':raise SystemExit(main())
