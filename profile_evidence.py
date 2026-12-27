"""Per-claim provenance. Uploads never imply authenticity; official facts use system records."""
import io,json,re,ipaddress,math
from pathlib import Path
from uuid import uuid4
from datetime import date,datetime,timezone,timedelta
from urllib.parse import urlsplit
from html import escape
from flask import abort,session
from sqlalchemy import func
from models import db,User,Skill,Achievement,Experience,ProfileEvidence,EvidenceFile,EvidenceReview,Notification,Topic,Group,GroupMember,Batch
from business_rules import audit
from storage import upload_directory
from upload_store import write_upload, discard_upload

KINDS={'skill':Skill,'achievement':Achievement,'experience':Experience}
PLURALS={'skills':'skill','achievements':'achievement','experiences':'experience'}
LABELS={'self_declared':'Tự khai','evidenced':'Có minh chứng, chưa xác minh','verified':'Đã xác minh','official':'Xác thực từ dữ liệu chính thức','rejected':'Bị từ chối xác minh'}
KIND_LABELS={'skill':'Kỹ năng','achievement':'Thành tích / chứng nhận','experience':'Kinh nghiệm dự án','transcript':'Bảng điểm'}
MAX_FILE=10*1024*1024

def department(value):
    from communications import norm
    text=norm(value).replace('khoa ','').strip()
    return 'cntt' if text in ('cntt','cong nghe thong tin','information technology','it') else text

def may_verify(owner,actor=None):
    actor=actor or db.session.get(User,session.get('user_id'))
    if not actor or actor.id==owner.id:return False
    if actor.role.lower()=='faculty':return bool(department(actor.faculty) and department(actor.faculty)==department(owner.faculty))
    if actor.role.lower()=='lecturer':
        return db.session.query(Topic.id).join(Group,Topic.group_id==Group.id).outerjoin(GroupMember,GroupMember.group_id==Group.id).filter(Topic.mentor_id==actor.id,Topic.status=='approved',((Group.leader_id==owner.id)|((GroupMember.student_id==owner.id)&GroupMember.status.in_(['accepted','joined'])))).first() is not None
    return False

def private_access(owner,actor=None):
    actor=actor or db.session.get(User,session.get('user_id'))
    return bool(actor and (actor.id==owner.id or actor.role.lower()=='admin' or may_verify(owner,actor)))

def timestamp(value):
    return value.replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=7))).strftime('%d/%m/%Y %H:%M') if value else None

def normalize_gpa(raw):
    raw = str(raw if raw is not None else '').strip().replace(',', '.')
    if not raw:
        return None
    try:
        gpa = float(raw)
    except ValueError:
        raise ValueError('GPA tích lũy phải từ 0 đến 4.') from None
    if not math.isfinite(gpa) or not 0 <= gpa <= 4:
        raise ValueError('GPA tích lũy phải từ 0 đến 4.')
    value = str(gpa + 0.0)
    if len(value) > User.gpa.type.length:
        raise ValueError('Hãy nhập GPA tích lũy với số chữ số thập phân như trên bảng điểm.')
    return value

def claim_snapshot(kind,item_id,owner):
    if kind=='transcript':return {'full_name':owner.full_name,'student_id':owner.student_id,'gpa':owner.gpa}
    model=KINDS.get(kind)
    if not model:raise ValueError('Loại hồ sơ không hợp lệ.')
    item=db.session.get(model,item_id)
    if not item or item.student_id!=owner.id:abort(404)
    keys={'skill':['name'],'achievement':['name','year','description'],'experience':['project_name','role','duration','description']}[kind]
    claim = {key:getattr(item,key) for key in keys}
    if kind == 'achievement' and item.achieved_on:
        claim['achieved_on'] = item.achieved_on.isoformat()
    return claim

def current_evidence(user_id,kind,item_id=None):
    return ProfileEvidence.query.filter_by(user_id=user_id,kind=kind,item_id=item_id,is_current=True).order_by(ProfileEvidence.id.desc()).first()

def status_for(user_id,kind,item_id=None):
    row=current_evidence(user_id,kind,item_id)
    status=row.status if row else 'self_declared'
    if not row and kind=='transcript' and not ProfileEvidence.query.filter_by(user_id=user_id,kind=kind).first():
        owner=db.session.get(User,user_id)
        if owner and owner.transcript_url:status='evidenced'
    return {'status':status,'label':LABELS[status],'evidence_id':row.id if row else None,
        'issuer':row.issuer if row else None,'reviewed_at':timestamp(row.reviewed_at) if row else None,
        'reviewer_name':row.reviewer.full_name if row and row.reviewer else None,
        'scoring_eligible':bool(row and row.is_current and row.status=='verified' and row.scoring_eligible and row.rule_reference),
        'rule_reference':row.rule_reference if row and row.scoring_eligible else None}

def normalized_source_urls(value, fallback=None):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = [value]
    if not isinstance(value, list):
        value = [value] if isinstance(value, str) else []
    return list(dict.fromkeys(item for item in [*value, fallback] if isinstance(item, str) and item.strip()))


def serialize(row,private=False):
    from html_safety import clean_html
    claim = json.loads(row.claim_json)
    if 'description' in claim:
        claim['description'] = clean_html(claim['description'])
    result=dict(id=row.id,kind=row.kind,kind_label=KIND_LABELS[row.kind],item_id=row.item_id,version=row.version,is_current=row.is_current,
        owner_id=row.user_id,owner_name=row.owner.full_name,claim=claim,
        status=row.status,status_label=LABELS[row.status],issuer=row.issuer,submitted_at=timestamp(row.submitted_at),
        review_requested=row.review_requested,reviewed_at=timestamp(row.reviewed_at),reviewer_name=row.reviewer.full_name if row.reviewer else None,
        scoring_eligible=bool(row.is_current and row.status=='verified' and row.scoring_eligible and row.rule_reference))
    if private:
        result.update(reference_code=row.reference_code,source_url=row.source_url,review_note=row.review_note,review_method=row.review_method,
            source_urls=normalized_source_urls(row.source_urls, row.source_url),
            review_reference=row.review_reference,rule_reference=row.rule_reference,
            files=[dict(id=file.id,name=file.original_name,mime_type=file.mime_type,size=file.size_bytes,url=f'/api/profile/evidence/files/{file.id}') for file in row.files],
            history=[dict(action=review.action,actor=review.actor.full_name,time=timestamp(review.created_at),reason=review.reason,method=review.method,reference=review.reference) for review in row.reviews])
    return result

def source_link(value):
    value=str(value or '').strip()
    if not value:return None
    if len(value)>1000 or any(ord(c)<33 or ord(c)==127 or c in ('\\','<','>','"',"'") for c in value):raise ValueError('Link nguồn không hợp lệ.')
    try:
        parts=urlsplit(value);host=(parts.hostname or '').rstrip('.').lower()
        if parts.scheme!='https' or not host or parts.username or parts.password or parts.port not in (None,443):raise ValueError()
        if host=='localhost' or host.endswith(('.local','.internal','.localhost')):raise ValueError()
        try:
            if not ipaddress.ip_address(host).is_global:raise ValueError('Địa chỉ nội bộ không được dùng làm nguồn.')
        except ValueError as error:
            if ':' in host or re.fullmatch(r'[0-9.]+',host):raise error
            if '.' not in host or len(host)>253 or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in host.encode('idna').decode('ascii').split('.')):raise ValueError()
    except (ValueError,TypeError):raise ValueError('Link nguồn phải là địa chỉ HTTPS công khai, không chứa thông tin đăng nhập.')
    return value

def evidence_links(data):
    entries = data.getlist('source_urls') if hasattr(data, 'getlist') else data.get('source_urls', [])
    if isinstance(entries, str):
        entries = [entries]
    if not isinstance(entries, list) or any(not isinstance(link, str) for link in entries):
        raise ValueError('Đường dẫn tra cứu không hợp lệ.')
    links = [line for entry in entries for line in entry.splitlines()]
    if data.get('source_url'):
        links = [data['source_url'], *links]
    if any(not isinstance(link, str) for link in links):
        raise ValueError('Đường dẫn tra cứu không hợp lệ.')
    unique = list(dict.fromkeys(link.strip() for link in links if link.strip()))
    if len(unique) > 10:
        raise ValueError('Mỗi mục tối đa 10 đường dẫn tra cứu.')
    return [source_link(link) for link in unique]

def inert_pdf(reader):
    """Reject active PDF objects anywhere in the referenced catalog, with bounded work."""
    from pypdf.generic import IndirectObject
    pending=[reader.trailer['/Root']];seen=set();objects=0
    while pending:
        item=pending.pop()
        if isinstance(item,IndirectObject):
            key=('ref',item.idnum,item.generation)
            if key in seen:continue
            seen.add(key);item=item.get_object()
        if not isinstance(item,(dict,list,tuple)):continue
        key=('object',id(item))
        if key in seen:continue
        seen.add(key);objects+=1
        if objects>100000:raise ValueError('PDF có cấu trúc quá phức tạp.')
        if isinstance(item,dict):
            if any(key in item for key in ('/AA','/JS','/JavaScript','/EmbeddedFiles','/EmbeddedFile','/XFA','/RichMediaContent')):raise ValueError('PDF chứa nội dung chủ động.')
            if item.get('/S') in ('/JavaScript','/Launch','/SubmitForm','/ImportData','/GoToR','/GoToE','/Movie','/Sound','/Rendition'):raise ValueError('PDF chứa hành động không hỗ trợ.')
            if '/URI' in item and urlsplit(str(item['/URI'])).scheme.lower() not in ('http','https','mailto'):raise ValueError('PDF chứa liên kết không hỗ trợ.')
            pending.extend(item.values())
        else:pending.extend(item)

def prepare_file(file):
    from PIL import Image,UnidentifiedImageError
    name=str(file.filename or '').strip()
    name=name.replace('\\','/').rsplit('/',1)[-1]
    if not name or len(name)>255 or any(ord(char)<32 or ord(char)==127 for char in name):raise ValueError('Tên tệp không hợp lệ hoặc vượt 255 ký tự.')
    raw=file.read(MAX_FILE+1)
    if not raw or len(raw)>MAX_FILE:raise ValueError('Mỗi minh chứng tối đa 10 MB.')
    suffix=Path(name).suffix.lower()
    if suffix in ('.png','.jpg','.jpeg','.webp'):
        try:
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in ('PNG','JPEG','WEBP') or image.width*image.height>16_000_000:raise ValueError('Ảnh tối đa 16 triệu điểm ảnh.')
                image.load();output=io.BytesIO();image.convert('RGBA' if image.mode in ('RGBA','LA') else 'RGB').save(output,format='PNG')
                raw=output.getvalue()
        except (UnidentifiedImageError,OSError,Image.DecompressionBombError):raise ValueError('Tệp không chứa ảnh PNG/JPEG/WEBP hợp lệ.')
        if len(raw)>MAX_FILE:raise ValueError('Ảnh sau xử lý quá lớn; hãy giảm độ phân giải.')
        return name,raw,'image/png','.png'
    if suffix=='.pdf':
        from pypdf import PdfReader
        try:
            if not raw.startswith(b'%PDF-'):raise ValueError()
            reader=PdfReader(io.BytesIO(raw),strict=True)
            if reader.is_encrypted or not 1<=len(reader.pages)<=100:raise ValueError()
            inert_pdf(reader)
            catalog=reader.trailer['/Root'];names=catalog.get('/Names',{})
            if hasattr(names,'get_object'):names=names.get_object()
            if '/AA' in catalog or any(key in names for key in ('/JavaScript','/EmbeddedFiles')):raise ValueError()
            action=catalog.get('/OpenAction')
            if hasattr(action,'get_object'):action=action.get_object()
            if isinstance(action,dict) and action.get('/S') not in (None,'/GoTo'):raise ValueError()
            for page in reader.pages:
                if '/AA' in page:raise ValueError()
                annotations=page.get('/Annots',[])
                if hasattr(annotations,'get_object'):annotations=annotations.get_object()
                for annotation in annotations:
                    annotation=annotation.get_object()
                    if '/AA' in annotation or annotation.get('/Subtype') in ('/RichMedia','/FileAttachment','/Screen','/Movie','/Sound'):raise ValueError()
                    action=annotation.get('/A')
                    if hasattr(action,'get_object'):action=action.get_object()
                    if action and action.get('/S') not in ('/GoTo','/URI'):raise ValueError()
        except Exception:raise ValueError('PDF không hợp lệ, có nội dung chủ động, bị khóa hoặc vượt 100 trang.')
        return name,raw,'application/pdf','.pdf'
    raise ValueError('Minh chứng chỉ nhận ảnh PNG/JPEG/WEBP hoặc PDF.')

def invalidate(user_id,kind=None,item_id=None,reason='Nội dung hồ sơ đã thay đổi.'):
    query=ProfileEvidence.query.filter_by(user_id=user_id,is_current=True)
    if kind:query=query.filter_by(kind=kind,item_id=item_id)
    for row in query.all():
        row.is_current=False;row.scoring_eligible=False
        db.session.add(EvidenceReview(evidence_id=row.id,actor_id=session['user_id'],action='invalidated',reason=reason))
        audit('invalidate_evidence','profile_evidence',row.id,{'reason':reason})

def attach(owner,kind,item_id,data,files,*,links=None):
    if kind not in (*KINDS,'transcript'):raise ValueError('Loại minh chứng không hợp lệ.')
    if any(key in data for key in ('status','verified','verification_status','scoring_eligible','points','research_points')):raise ValueError('Trạng thái xác minh và điểm chính thức do hệ thống quản lý.')
    if kind=='transcript' and item_id is not None:raise ValueError('Bảng điểm áp dụng cho hồ sơ cá nhân, không gắn với mục thành tích.')
    issuer=str(data.get('issuer') or '').strip();reference=str(data.get('reference_code') or '').strip()
    if links is None:
        links = evidence_links(data)
    if len(issuer)>200 or len(reference)>150:raise ValueError('Đơn vị cấp hoặc mã chứng nhận quá dài.')
    files=[file for file in files if file and file.filename]
    if kind == 'transcript' and not files:
        raise ValueError('Hãy chọn ảnh hoặc PDF bảng điểm.')
    gpa = None
    if kind == 'transcript' and 'gpa' in data:
        gpa = normalize_gpa(data['gpa'])
        if gpa is None:
            raise ValueError('Hãy nhập GPA tích lũy ghi trên bảng điểm.')
    if len(files)>5:raise ValueError('Mỗi mục tối đa 5 ảnh/PDF minh chứng.')
    if not files and not links and not issuer and not reference:raise ValueError('Chưa có tài liệu hoặc thông tin nguồn để lưu.')
    prepared=[prepare_file(file) for file in files]
    if sum(len(item[1]) for item in prepared)>25*1024*1024:raise ValueError('Tổng minh chứng cho một mục tối đa 25 MB.')
    User.query.filter_by(id=owner.id).populate_existing().with_for_update().first()
    if gpa is not None:
        owner.gpa = gpa
    snapshot=claim_snapshot(kind,item_id,owner)
    previous=ProfileEvidence.query.filter_by(user_id=owner.id,kind=kind,item_id=item_id).order_by(ProfileEvidence.version.desc()).first()
    if previous and previous.is_current and not files:
        previous.issuer=issuer
        previous.reference_code=reference or None
        previous.source_url=links[0] if links else None
        previous.source_urls=links or None
        previous.claim_json=json.dumps(snapshot,ensure_ascii=False)
        previous.scoring_eligible=False
        return previous,[]
    version=previous.version+1 if previous else 1
    invalidate(owner.id,kind,item_id,'Minh chứng được thay thế bằng phiên bản mới.')
    row=ProfileEvidence(user_id=owner.id,kind=kind,item_id=item_id,version=version,issuer=issuer,reference_code=reference or None,
        source_url=links[0] if links else None,source_urls=links or None,
        claim_json=json.dumps(snapshot,ensure_ascii=False),status='evidenced')
    db.session.add(row);db.session.flush()
    written=[]
    try:
        for name,raw,mime,suffix in prepared:
            saved=uuid4().hex+suffix;path=upload_directory('profile-evidence')/saved;write_upload(path,raw);written.append(path)
            db.session.add(EvidenceFile(evidence_id=row.id,storage_name=saved,original_name=name,mime_type=mime,size_bytes=len(raw)))
        db.session.add(EvidenceReview(evidence_id=row.id,actor_id=owner.id,action='submitted',reason='Người dùng cung cấp minh chứng; chưa xác minh nguồn.'))
        if kind=='transcript':
            owner.transcript_url=f'uploads/profile-evidence/{row.files[0].storage_name}' if row.files else None
        audit('attach_profile_evidence','profile_evidence',row.id,{'kind':kind,'version':version,'file_count':len(prepared)})
        db.session.flush()
    except Exception:
        for path in written:discard_upload(path)
        raise
    return row,written

def review(row,actor,data,fraud=False):
    if not row.is_current:abort(409,description='Minh chứng đã được thay thế hoặc nội dung đã thay đổi.')
    if fraud:
        if actor.role.lower()!='admin':abort(403)
        decision='rejected';method='fraud_report';reference=str(data.get('reference') or '').strip()
    else:
        if not may_verify(row.owner,actor):abort(403)
        decision=data.get('decision');method=data.get('method');reference=str(data.get('reference') or '').strip()
        if decision not in ('verified','rejected'):raise ValueError('Quyết định xác minh không hợp lệ.')
        if method not in ('official_lookup','issuer_confirmation','document_comparison'):raise ValueError('Chọn cách đối chiếu nguồn.')
        try:current=claim_snapshot(row.kind,row.item_id,row.owner)
        except Exception:abort(409,description='Nội dung gốc không còn tồn tại.')
        if json.dumps(current,ensure_ascii=False,sort_keys=True)!=json.dumps(json.loads(row.claim_json),ensure_ascii=False,sort_keys=True):abort(409,description='Nội dung đã thay đổi; cần cập nhật minh chứng trước khi xác minh.')
    reason=str(data.get('reason') or '').strip()
    if not 10<=len(reason)<=5000:raise ValueError('Ghi rõ kết quả đối chiếu hoặc lý do từ chối (10–5.000 ký tự).')
    if not 3<=len(reference)<=1000:raise ValueError('Cần căn cứ đối chiếu: mã hồ sơ, nguồn tra cứu hoặc xác nhận của đơn vị cấp.')
    if reference.startswith(('http:','https:')):source_link(reference)
    eligible=data.get('scoring_eligible') is True
    rule=str(data.get('rule_reference') or '').strip()
    if eligible and (actor.role.lower()!='faculty' or row.kind!='achievement' or decision!='verified' or not 5<=len(rule)<=1000):
        raise ValueError('Chỉ Khoa xác định thành tích đủ điều kiện tính điểm khi đã xác minh và ghi quy chế áp dụng.')
    if any(key in data for key in ('points','research_points')):raise ValueError('Không nhập điểm tùy ý qua thao tác xác minh.')
    row.status=decision;row.reviewer_id=actor.id;row.reviewed_at=datetime.utcnow();row.review_method=method;row.review_reference=reference;row.review_note=reason
    row.review_requested=False;row.scoring_eligible=eligible and not fraud;row.rule_reference=rule if row.scoring_eligible else None
    db.session.add(EvidenceReview(evidence_id=row.id,actor_id=actor.id,action='fraud_rejected' if fraud else decision,method=method,reference=reference,reason=reason))
    db.session.add(Notification(user_id=row.user_id,content=f'{escape(KIND_LABELS[row.kind])}: {escape(LABELS[decision])}. Kết quả đối chiếu: {escape(reason)}'))
    audit('review_profile_evidence','profile_evidence',row.id,{'decision':decision,'method':method,'scoring_eligible':row.scoring_eligible})

def official_records(user_id):
    user = db.session.get(User, user_id)
    approved = Topic.query.filter_by(status='approved')
    if user and user.role == 'lecturer':
        topics = approved.filter_by(mentor_id=user_id).all()
    else:
        topics = approved.join(Group, Topic.group_id == Group.id).outerjoin(GroupMember, GroupMember.group_id == Group.id).filter(
            (Group.leader_id == user_id) | ((GroupMember.student_id == user_id) & GroupMember.status.in_(['accepted', 'joined']))
        ).distinct().all()
    return [dict(id=topic.id,title=topic.title,batch=topic.batch.name if topic.batch else None,academic_year=topic.batch.academic_year if topic.batch else None,
        status='official',status_label=LABELS['official'],source='Hồ sơ đề tài và kết quả được công bố trên HOU S-RIMS',
        result=topic.defense_status if topic.defense_status in ('passed','failed') else None,
        score=topic.defense_score if topic.defense_status in ('passed','failed') else None) for topic in topics]

def save_portfolio(kind,item_id=None,remove=False):
    from flask import request,jsonify
    from html_safety import clean_html
    from communications import plain
    owner=db.session.get(User,session['user_id']);model=KINDS[kind]
    User.query.filter_by(id=owner.id).populate_existing().with_for_update().first()
    item=db.session.get(model,item_id) if item_id else None
    if item_id and (not item or item.student_id!=owner.id):abort(404)
    data=(request.get_json(silent=True) or {}) if request.is_json else request.form
    if any(key in data for key in ('status','verified','verification_status','scoring_eligible','points','research_points')):raise ValueError('Trạng thái xác minh và điểm chính thức do hệ thống quản lý.')
    paths=[]
    try:
        if remove:
            invalidate(owner.id,kind,item.id,'Người dùng xóa mục hồ sơ.');db.session.delete(item);audit('delete_portfolio','user',owner.id,{'kind':kind,'item_id':item_id});db.session.commit()
            return jsonify(message='Đã xóa mục hồ sơ; lịch sử minh chứng được giữ lại.'),200
        keys={'skill':{'name':100},'achievement':{'name':200,'year':20,'description':5000},'experience':{'project_name':200,'role':100,'duration':100,'description':5000}}[kind]
        values={}
        for key,limit in keys.items():
            if key in data:
                value=str(data.get(key) or '').strip()
                if len(plain(value) if key == 'description' else value)>limit:raise ValueError(f'Trường {key} tối đa {limit} ký tự.')
                if key == 'description':
                    value = clean_html(value)
                values[key]=value
        required='project_name' if kind=='experience' else 'name'
        if not str(values.get(required,getattr(item,required,'') if item else '')).strip():raise ValueError('Tên mục hồ sơ không được để trống.')
        if kind == 'achievement':
            today = datetime.now(timezone(timedelta(hours=7))).date()
            if 'achieved_on' in data:
                raw = str(data.get('achieved_on') or '').strip()
                try:
                    achieved_on = date.fromisoformat(raw) if raw else None
                    if achieved_on and (raw != achieved_on.isoformat() or not date(1950, 1, 1) <= achieved_on <= today):
                        raise ValueError()
                except ValueError:
                    raise ValueError('Ngày đạt thành tích không hợp lệ hoặc nằm trong tương lai.') from None
                values['achieved_on'] = achieved_on
                if achieved_on:
                    values['year'] = str(achieved_on.year)
            if values.get('year') and (not re.fullmatch(r'[0-9]{4}', values['year']) or not 1950 <= int(values['year']) <= today.year):
                raise ValueError('Năm đạt thành tích không hợp lệ.')
            if 'achieved_on' not in values and item and item.achieved_on and 'year' in values and values['year'] != item.year:
                values['achieved_on'] = None
        created=item is None
        if created:item=model(student_id=owner.id);db.session.add(item)
        for key,value in values.items():setattr(item,key,value)
        db.session.flush()
        files=request.files.getlist('files')+request.files.getlist('file')
        links = evidence_links(data)
        has_evidence=any(file.filename for file in files) or links or data.get('issuer') or data.get('reference_code')
        if has_evidence:row,paths=attach(owner,kind,item.id,data,files,links=links)
        else:
            row=current_evidence(owner.id,kind,item.id)
            if row:
                row.claim_json=json.dumps(claim_snapshot(kind,item.id,owner),ensure_ascii=False)
        audit('save_portfolio','user',owner.id,{'kind':kind,'item_id':item.id,'has_evidence':bool(has_evidence)})
        db.session.commit()
        return jsonify(id=item.id,message='Đã lưu hồ sơ.',verification=status_for(owner.id,kind,item.id)),201 if created else 200
    except Exception:
        for path in paths:discard_upload(path)
        db.session.rollback();raise
