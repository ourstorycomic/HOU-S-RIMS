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
    from lxml import html

    a=add();b=add(proof=True);c=add(proof=True);d=add(proof=True)
    expect(verify(c['verification']['evidence_id']),[200]);expect(verify(d['verification']['evidence_id'],decision='rejected',reason='Không tìm được mã chứng nhận trong dữ liệu của đơn vị cấp.'),[200])
    rows=req(client(3),'GET','/api/profile/1').json
    states={item['verification']['status'] for item in rows['achievements']};states.update(item['status'] for item in rows['official_records'])
    assert states=={'self_declared','evidenced','verified','official','rejected'},states
    fragment=req(client(3),'GET','/api/profile/1/portfolio');expect(fragment,[200])
    for status in states:assert 'verify-'+status in fragment.text

    add('skill', name='Python')
    language = add('skill', name='Tiếng Anh', proof=True)
    owner_page = req(client(1), 'GET', '/student/profile')
    expect(owner_page, [200])
    assert 'Ý nghĩa các trạng thái xác minh' not in owner_page.text
    assert 'portfolio-scoring-note' not in owner_page.text
    page = html.fromstring(owner_page.text)
    badges = page.xpath('//div[@data-portfolio-items]//span[contains(@class,"verify-self_declared")]')
    assert badges and all('portfolio-print-only' in badge.classes for badge in badges)
    chips = page.xpath('//ul[@class="portfolio-skill-strip"]/li')
    assert len(chips) == 2
    assert [chip.xpath('button[@data-profile-edit]/text()')[0] for chip in chips] == ['Python', 'Tiếng Anh']
    evidence_id = str(language['verification']['evidence_id'])
    assert chips[1].xpath('button/@data-evidence-detail') == [evidence_id]

    preview = req(client(1), 'GET', '/api/profile/1/portfolio?preview=1')
    expect(preview, [200])
    assert 'Python' in preview.text and 'Tiếng Anh' in preview.text
    assert 'data-profile-edit' not in preview.text and 'data-evidence-detail' not in preview.text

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


def transcript_requires_file():
    student = client(1)
    user = db.session.get(User, 1)
    user.gpa = '3.08'
    db.session.commit()
    proof_url = '/api/profile/evidence'
    upload = req(student, 'POST', proof_url, data={
        'kind': 'transcript', 'files': (io.BytesIO(image_bytes()), 'bang_diem.png'),
    })
    expect(upload, [201])
    evidence = upload.json['evidence']
    assert evidence['status'] == 'evidenced' and evidence['claim']['gpa'] == '3.08'
    assert len(evidence['files']) == 1

    source_only = {'kind': 'transcript', 'issuer': 'Test university', 'reference_code': 'QA-01',
                   'source_url': 'https://example.edu/qa'}
    for path in (proof_url, '/api/user/upload-transcript'):
        rejected = req(student, 'POST', path, data=source_only)
        expect(rejected, [400])
        assert 'chọn ảnh hoặc PDF bảng điểm' in rejected.json['error']
    assert current_evidence(1, 'transcript').id == evidence['id']
    assert user.gpa == '3.08'

def transcript_saves_gpa_with_file():
    student = client(1)
    path = '/api/profile/evidence'
    original = req(student, 'POST', path, data={
        'kind': 'transcript', 'gpa': '3,08', 'files': (io.BytesIO(image_bytes()), 'bang_diem.png'),
    })
    expect(original, [201])
    original_id = original.json['evidence']['id']
    expect(verify(original_id), [200])

    for gpa, file_bytes in (('', image_bytes()), ('4.01', image_bytes()), ('NaN', image_bytes()), ('3.76', b'broken')):
        expect(req(student, 'POST', path, data={
            'kind': 'transcript', 'gpa': gpa, 'files': (io.BytesIO(file_bytes), 'bang_diem.png'),
        }), [400])
    assert db.session.get(User, 1).gpa == '3.08'
    assert status_for(1, 'transcript')['status'] == 'verified'

    replacement = req(student, 'POST', path, data={
        'kind': 'transcript', 'gpa': '3,76', 'files': (io.BytesIO(qa_pdf_bytes()), 'bang_diem.pdf'),
    })
    expect(replacement, [201])
    assert replacement.json['evidence']['claim']['gpa'] == '3.76'
    assert db.session.get(User, 1).gpa == '3.76'
    assert not db.session.get(ProfileEvidence, original_id).is_current
    assert status_for(1, 'transcript')['status'] == 'evidenced'
    fragment = req(student, 'GET', '/api/profile/1/portfolio')
    expect(fragment, [200])
    assert '3.76/4' in fragment.text and 'data-gpa="3.76"' in fragment.text


def achievement_date_and_multiple_links():
    student = client(1)
    first, second = 'https://example.edu/certificates/a', 'https://example.edu/awards/b'
    legacy = add(proof=True, name='QA year only', year='2024')
    legacy_id = legacy['verification']['evidence_id']
    legacy_row = db.session.get(ProfileEvidence, legacy_id)
    legacy_row.source_urls = None
    db.session.commit()
    expect(verify(legacy_id), [200])
    before = req(student, 'GET', '/api/profile/evidence')
    assert before.json['items'][0]['source_urls'] == [legacy_row.source_url]

    path = f'/api/profile/achievements/{legacy["id"]}'
    payload = {'achieved_on': '2024-02-29', 'reference_code': '', 'source_urls': f'{first}\n\n{second}\n{first}'}
    expect(req(student, 'PUT', path, json=dict(payload, achieved_on='2024-02-30')), [400])
    expect(req(student, 'PUT', path, json=dict(payload, source_urls=[first, 'not a URL'])), [400])
    assert status_for(1, 'achievement', legacy['id'])['status'] == 'verified'

    saved = req(student, 'PUT', path, data=payload, content_type='multipart/form-data')
    expect(saved, [200])
    entry = req(student, 'GET', '/api/profile/evidence').json['items'][0]
    assert entry['source_urls'] == [first, second] and entry['source_url'] == first
    assert entry['reference_code'] is None and entry['status'] == 'evidenced'
    assert entry['claim']['achieved_on'] == '2024-02-29' and entry['claim']['year'] == '2024'
    assert not legacy_row.is_current

    from werkzeug.datastructures import MultiDict
    repeated = MultiDict([('source_urls', first), ('source_urls', ''), ('source_urls', second), ('source_urls', first)])
    expect(req(student, 'PUT', path, data=repeated, content_type='multipart/form-data'), [200])
    current = req(student, 'GET', '/api/profile/evidence').json['items'][0]
    assert current['source_urls'] == [first, second]
    assert current['claim']['achieved_on'] == '2024-02-29'
    invalid = MultiDict([('source_urls', first), ('source_urls', 'invalid second link')])
    expect(req(student, 'PUT', path, data=invalid, content_type='multipart/form-data'), [400])
    assert current_evidence(1, 'achievement', legacy['id']).id == current['id']

    profile = req(client(2), 'GET', '/api/profile/1')
    assert profile.json['achievements'][0]['achieved_on'] == '2024-02-29' and second not in profile.text
    preview = req(student, 'GET', '/api/profile/1/portfolio?preview=1')
    assert 'Ngày đạt 29/02/2024' in preview.text
    old_year = add(name='QA legacy year', year='2023')
    expect(req(student, 'PUT', f'/api/profile/achievements/{old_year["id"]}',
               json={'achieved_on': '', 'year': '2023'}), [200])
    assert 'Năm 2023' in req(student, 'GET', '/api/profile/1/portfolio').text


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


def dialogs_at_page_level():
    from lxml import html

    for uid, path in ((1, '/student/profile'), (10, '/lecturer/dashboard'), (10, '/profile/10')):
        response = req(client(uid), 'GET', path)
        expect(response, [200])
        page = html.fromstring(response.data.decode('utf-8'))
        for dialog in ('portfolioEditor', 'portfolioBasic', 'portfolioEvidenceDetail'):
            matches = page.xpath(f'//body/div[@id="{dialog}"]')
            assert len(matches) == 1, (path, dialog)
        for dialog in ('portfolioEditor', 'portfolioBasic'):
            content = page.xpath(f'//div[@id="{dialog}"]/div/form')
            assert len(content) == 1 and 'modal-content' in content[0].classes
        assert not page.xpath('//div[@id="modalEditProfile"]') or uid == 1
        if uid == 10:
            assert page.xpath('//textarea[@name="research_interests"]')
            assert page.xpath('//button[@data-profile-add="achievement"]')
            assert not page.xpath('//button[@data-profile-add="transcript"]')
            assert 'QA approved AI project' in response.text


def lecturer_profile_update_with_avatar():
    from business_rules import lecturer_research_interests, settings_for
    from mentor_suggest import suggest_mentors

    lecturer = client(10)
    user = db.session.get(User, 10)
    assert lecturer_research_interests(user) == ['AI', 'machine learning']
    fields = {'full_name': 'QA Lecturer Updated', 'bio': 'My introduction',
              'research_interests': 'Học máy\nDữ liệu y tế\nhọc máy'}
    invalid = req(lecturer, 'PUT', '/api/profile/10',
                  data=dict(fields, avatar=(io.BytesIO(b'not an image'), 'invalid.png')))
    expect(invalid, [400])
    assert user.full_name != fields['full_name'] and not user.avatar_url
    assert not settings_for(10).get('research_interests')

    saved = req(lecturer, 'PUT', '/api/profile/10',
                data=dict(fields, avatar=(io.BytesIO(image_bytes()), 'avatar.png')))
    expect(saved, [200])
    assert user.bio == fields['bio'] and user.full_name == fields['full_name']
    assert lecturer_research_interests(user) == ['Học máy', 'Dữ liệu y tế']
    assert saved.json['avatar_url'] == user.avatar_url
    expect(req(lecturer, 'GET', f'/static/{user.avatar_url}'), [200])
    page = req(lecturer, 'GET', '/lecturer/dashboard')
    expect(page, [200])
    assert 'My introduction' in page.text and 'Dữ liệu y tế' in page.text
    expect(req(lecturer, 'PUT', '/api/profile/10', json={'degree': 'TS'}), [403])
    expect(req(client(1), 'PUT', '/api/profile/1', json={'research_interests': ['Test']}), [403])
    expect(req(lecturer, 'PUT', '/api/profile/10', json={'research_interests': ['x' * 121]}), [400])
    expect(req(client(11), 'PUT', '/api/profile/11', json={'research_interests': ['Dữ liệu y tế']}), [200])
    topic = db.session.get(Topic, 1)
    matches = suggest_mentors(topic, topic.batch.academic_year)
    assert any(choice['id'] == 11 and 'du lieu y te' in choice['matched_keywords'] for choice in matches)

def rich_text_round_trip():
    from lxml import html
    user = db.session.get(User, 1)
    user.bio = 'Web & Mobile'
    db.session.commit()
    page = req(client(1), 'GET', '/student/profile')
    expect(page, [200])
    parsed = html.fromstring(page.text)
    introduction = parsed.xpath('//section[contains(@class,"portfolio-overview")]')[0].text_content()
    assert 'Web & Mobile' in introduction and '&amp;' not in introduction
    assert parsed.xpath('//textarea[@id="portfolioBio" and @data-rich-text]')

    description = '<p>Web &amp; <strong>Mobile</strong></p><ul><li>Ứng dụng học tập</li></ul>'
    unsafe = description + '<img src=x onerror="QA"><script>QA_script</script>'
    expect(req(client(1), 'PUT', '/api/profile/1', json={'bio': unsafe}), [200])
    item = add(proof=True, description=unsafe)
    expect(verify(item['verification']['evidence_id']), [200])
    expect(req(client(1), 'PUT', f'/api/profile/achievements/{item["id"]}', json={'description': description}), [200])
    assert status_for(1, 'achievement', item['id'])['status'] == 'verified'
    fragment = req(client(1), 'GET', '/api/profile/1/portfolio?preview=1')
    parsed = html.fromstring(fragment.text)
    assert parsed.xpath('//div[contains(@class,"rich-text")]//strong[text()="Mobile"]')
    assert parsed.xpath('//div[contains(@class,"rich-text")]//li[text()="Ứng dụng học tập"]')
    assert not parsed.xpath('//script|//img[@onerror]')
    assert 'QA_script' not in fragment.text and 'Web & Mobile' in parsed.text_content()
    evidence = req(client(1), 'GET', '/api/profile/evidence').json['items'][0]
    assert evidence['claim']['description'] == description


def rich_calendar_content():
    from html_safety import clean_html
    from models import Meeting, Milestone, ProgressRound
    body = '<p><strong>Chuẩn bị báo cáo</strong> &amp; tài liệu</p><script>QA_script</script>'
    expected = clean_html(body)
    milestone = db.session.get(Milestone, 1)
    milestone.description = body
    meeting = Meeting(title='QA meeting', description=body, organizer_id=1,
                      start_time=datetime.now() + timedelta(days=10), end_time=datetime.now() + timedelta(days=10, hours=1))
    db.session.add(meeting)
    round_record = ProgressRound(batch_id=1, name='QA progress', deadline=datetime.now() + timedelta(days=10), description=body)
    db.session.add(round_record)
    db.session.commit()
    assert meeting.description == milestone.description == round_record.description == expected
    events = req(client(1), 'GET', '/api/calendar/events')
    expect(events, [200])
    assert next(event for event in events.json if event['id'] == meeting.id)['description'] == expected
    assert 'QA_script' not in events.text


def rendered_js_details():
    item=add(proof=True);row=db.session.get(ProfileEvidence,item['verification']['evidence_id'])
    from profile_evidence import serialize
    data=serialize(row,True);data['issuer']='<img src=x onerror=QA>';data['claim']['name']='<script>QA</script>'
    script=r'''const vm=require('vm'),fs=require('fs');const context={window:{},document:{querySelector(){return null}},URL,fetch:async()=>{},console};vm.createContext(context);vm.runInContext(fs.readFileSync('static/assets/js/profile_evidence.js','utf8'),context);const row=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(context.window.ProfileEvidence.detail(row));'''
    process=subprocess.run(['node','-e',script],cwd=ROOT,input=json.dumps(data),capture_output=True,text=True,encoding='utf-8')
    assert process.returncode==0,process.stderr
    assert '<script>' not in process.stdout and '<img src=x' not in process.stdout and '&lt;script&gt;' in process.stdout and 'Cung cấp minh chứng' in process.stdout

def main():
    from scripts.migrate_schema import migrate
    with app.app_context():
        migrate(db.engine, db.metadata, apply=True)
        checks=[('immediate drafts without review',draft_immediate),('image evidence is unverified and immediately public',photo_evidence_immediate),('all five independent status labels',five_states),('optional request notifies only scoped reviewers',optional_request),('lecturer faculty admin and self verification scope',scoped_permissions),('managed unit cannot be forged to gain scope',authority_cannot_be_self_changed),('API and static aliases enforce private file scope',private_files),('source details private while claim labels visible',sources_private),('editing claim invalidates verified credit and preserves history',edit_invalidates),('replacing evidence creates version and invalidates old review',replace_invalidates),('no-op edit preserves verification',same_content_keeps_verification),('name and GPA changes invalidate related evidence',identity_edit_invalidates),('delete retains provenance history',deleted_claim_history),('review requires source method reason and authority',review_requirements),('official scoring requires faculty verification and school rule',scoring_gate),('admin handles fraud without approving profiles',admin_fraud),('valid PNG JPEG WEBP PDF accepted without auto-authentication',valid_formats),('failed upload rolls back claim',bad_file_atomic),('file counts and sizes enforced',file_limits),('public source metadata with no network fetch',public_sources),('claim ownership enforced',ownership),('client cannot forge verification or points',forged_status),('official facts derive from approved and published records',official_truth),('all roles render labels and export controls',staff_and_export_render),('lecturer profile also supports evidence',lecturer_portfolio),('detail rendering escapes all supplied text',rendered_js_details)]
        for name,fn in checks:case('profile-evidence:'+name,fn)
        case('profile-evidence:active PDF fixture rejected',active_pdf_rejected)
        case('profile-evidence:optional request reports absence of authorized reviewer',no_reviewer_request)
        case('profile-evidence:legacy transcript is never implicitly authenticated',legacy_transcript_label)
        case('profile-evidence:transcripts require an image or PDF and leave GPA unchanged',transcript_requires_file)
        case('profile-evidence:GPA and transcript update together and keep prior review on failed uploads',transcript_saves_gpa_with_file)
        case('profile-evidence:achievement date and multiple links work without a certificate code',achievement_date_and_multiple_links)
        case('profile-evidence:rich introductions and descriptions retain formatting without escaped entities',rich_text_round_trip)
        case('profile-evidence:meeting and progress descriptions are sanitized consistently',rich_calendar_content)
        case('profile-evidence:normalized static aliases cannot bypass evidence ownership',static_aliases_private)
        case('profile-evidence:edit dialogs render outside animated page containers',dialogs_at_page_level)
        case('profile-evidence:lecturer edits photo and research interests from a single form',lecturer_profile_update_with_avatar)
        for name,raw,filename in [('renamed script',b'<script>QA</script>','fake.png'),('corrupt PDF',b'%PDF QA invalid','fake.pdf'),('unsupported SVG',b'<svg/>','fake.svg')]:case('profile-evidence:reject '+name,lambda r=raw,n=filename:invalid_format(r,n))
        output={'summary':dict(Counter(row['status'] for row in RESULTS)),'cases':RESULTS}
        (QA/'profile-evidence-results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps({'summary':output['summary'],'failures':[row for row in RESULTS if row['status']=='FAIL']},ensure_ascii=False,indent=2))
        return int(any(row['status']=='FAIL' for row in RESULTS))

if __name__=='__main__':raise SystemExit(main())
