"""Upload-only leases for batch guidance, validated before any academic write."""
import hashlib
import io
import json
from pathlib import Path
import re
import time
from uuid import uuid4
from flask import current_app, request, session, url_for
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import ServiceUnavailable
from storage import prepare_upload, upload_directory
from upload_store import remote_uploads, signed_upload_url, read_staged_upload, discard_upload

EXTENSIONS={'.pdf','.docx','.xlsx','.pptx'}
FILE_LIMIT=25*1024*1024
TOTAL_LIMIT=45*1024*1024
MAX_FILES=5
LEASE_SECONDS=2*60*60


def serializer():
    return URLSafeTimedSerializer(current_app.secret_key,salt='batch-guidance-upload-v1')


def decode_ticket(ticket):
    try:
        data=serializer().loads(ticket,max_age=LEASE_SECONDS)
        if (not isinstance(data,dict) or data.get('owner')!=session.get('user_id')
                or not re.fullmatch(r'batch-staging/'+str(session.get('user_id'))+r'/[0-9]+_[a-f0-9]{32}',str(data.get('key','')))):
            raise ValueError()
        return data
    except (BadSignature,SignatureExpired,TypeError,ValueError):
        raise ValueError('Phiên tải tài liệu không hợp lệ hoặc đã hết hạn. Vui lòng chọn lại tệp.') from None


def staging_path(data):
    return Path(current_app.config['UPLOAD_FOLDER'])/data['key']


def expire_old_uploads():
    """Bounded cleanup, only the signed-in operator's abandoned staging objects."""
    from upload_store import _request
    prefix='batch-staging/'+str(session['user_id'])
    try:
        if remote_uploads():
            rows=json.loads(_request('POST','list/',json.dumps({'prefix':prefix,'limit':100,'offset':0,'sortBy':{'column':'name','order':'asc'}}).encode(),content_type='application/json',max_bytes=65536))
            names=[row.get('name','') for row in rows if isinstance(row,dict)]
        else:
            folder=Path(current_app.config['UPLOAD_FOLDER'])/prefix
            names=[p.name for p in list(folder.glob('*'))[:100]]
        for name in names:
            if re.fullmatch(r'[0-9]+_[a-f0-9]{32}',name) and int(name.split('_')[0])<time.time()-3*60*60:
                discard_upload(Path(current_app.config['UPLOAD_FOLDER'])/prefix/name)
    except (ServiceUnavailable,ValueError,TypeError,OSError):
        current_app.logger.warning('Could not clean abandoned batch guidance uploads')


def issue_upload(data):
    purpose=data.get('purpose','batch')
    if purpose not in ('batch','report_round'):raise ValueError('Mục đích tải tài liệu không hợp lệ.')
    extensions=EXTENSIONS if purpose=='batch' else {'.pdf','.doc','.docx','.xlsx','.pptx','.zip'}
    limit=FILE_LIMIT if purpose=='batch' else 20*1024*1024
    name=data.get('name');size=data.get('size');digest=data.get('sha256')
    if (not isinstance(name,str) or not 1<=len(name)<=255 or '/' in name or '\\' in name
            or any(ord(c)<32 for c in name) or Path(name).suffix.lower() not in extensions):
        raise ValueError('Chỉ hỗ trợ tài liệu PDF, DOCX, XLSX hoặc PPTX với tên tệp hợp lệ.')
    if type(size) is not int or not 1<=size<=limit:
        raise ValueError(f'Mỗi tài liệu phải có dung lượng từ 1 byte đến {limit//(1024*1024)} MB.')
    if not isinstance(digest,str) or not re.fullmatch(r'[a-f0-9]{64}',digest):
        raise ValueError('Không đọc được tài liệu. Vui lòng chọn lại tệp.')
    expire_old_uploads()
    data=dict(owner=session['user_id'],key=f"batch-staging/{session['user_id']}/{int(time.time())}_{uuid4().hex}",name=name,size=size,sha256=digest,purpose=purpose)
    ticket=serializer().dumps(data)
    if remote_uploads():url=signed_upload_url(staging_path(data))
    else:url=url_for('batches.receive_guidance_upload',ticket=ticket)
    return dict(ticket=ticket,upload_url=url,expires_in=LEASE_SECONDS)


def prepared_guidance(data):
    supplied=data.get('guidance_uploads',[])
    if isinstance(supplied,str):
        try:supplied=json.loads(supplied)
        except ValueError:raise ValueError('Danh sách tài liệu tải lên không hợp lệ.') from None
    if not isinstance(supplied,list) or len(supplied)>MAX_FILES or any(not isinstance(token,str) or len(token)>2048 for token in supplied):
        raise ValueError('Mỗi đợt được đính kèm tối đa 5 tài liệu.')
    if len(set(supplied))!=len(supplied):raise ValueError('Danh sách tài liệu không được trùng.')
    files=[file for file in request.files.getlist('guidance_doc') if file and file.filename]
    if len(files)+len(supplied)>MAX_FILES:raise ValueError('Mỗi đợt được đính kèm tối đa 5 tài liệu.')
    prepared=[];staged=[];total=0
    for token in supplied:
        lease=decode_ticket(token);total+=lease['size']
        if total>TOTAL_LIMIT:raise ValueError('Tổng văn bản hướng dẫn tối đa 45 MB.')
        path=staging_path(lease);raw=read_staged_upload(path,lease['size'])
        if hashlib.sha256(raw).hexdigest()!=lease['sha256']:raise ValueError('Nội dung tài liệu đã thay đổi. Vui lòng chọn lại tệp.')
        prepared.append(prepare_upload(FileStorage(stream=io.BytesIO(raw),filename=lease['name']),EXTENSIONS));staged.append(path)
    for file in files:
        entry=prepare_upload(file,EXTENSIONS)
        if len(entry[2])>FILE_LIMIT:raise ValueError('Mỗi văn bản hướng dẫn tối đa 25 MB.')
        total+=len(entry[2])
        if total>TOTAL_LIMIT:raise ValueError('Tổng văn bản hướng dẫn tối đa 45 MB.')
        prepared.append(entry)
    return prepared,staged


class SavedGuidance:
    def __init__(self):
        self.paths=[]
        self.promoted=[]
        self.documents=[]

    def rollback(self):
        from upload_store import move_upload
        promoted={destination for source,destination in self.promoted}
        for source,destination in reversed(self.promoted):
            try:move_upload(destination,source)
            except (OSError,ServiceUnavailable):discard_upload(destination)
        for path in self.paths:
            if path not in promoted:discard_upload(path)


def save_guidance(data, *, purpose='batch', file_field='guidance_doc'):
    """Move staging into an immutable destination, then validate the exact saved bytes."""
    from upload_store import move_upload,write_upload,_atomic_cache
    from werkzeug.utils import secure_filename
    extensions=EXTENSIONS if purpose=='batch' else {'.pdf','.doc','.docx','.xlsx','.pptx','.zip'}
    limit=FILE_LIMIT if purpose=='batch' else 20*1024*1024
    max_files=MAX_FILES if purpose=='batch' else 8
    supplied=data.get('guidance_uploads',[])
    if isinstance(supplied,str):
        try:supplied=json.loads(supplied)
        except ValueError:raise ValueError('Danh sách tài liệu tải lên không hợp lệ.') from None
    if not isinstance(supplied,list) or len(supplied)>max_files or any(not isinstance(token,str) or len(token)>2048 for token in supplied):
        raise ValueError(f'Mỗi lần được đính kèm tối đa {max_files} tài liệu.')
    if len(set(supplied))!=len(supplied):raise ValueError('Danh sách tài liệu không được trùng.')
    files=[file for file in request.files.getlist(file_field) if file and file.filename]
    if len(files)+len(supplied)>max_files:raise ValueError(f'Mỗi lần được đính kèm tối đa {max_files} tài liệu.')
    leases=[decode_ticket(token) for token in supplied]
    if any(lease.get('purpose','batch')!=purpose or lease['size']>limit or Path(lease['name']).suffix.lower() not in extensions for lease in leases):
        raise ValueError('Tài liệu không đúng mục đích hoặc vượt giới hạn của biểu mẫu.')
    total=sum(lease['size'] for lease in leases)
    if total>TOTAL_LIMIT:raise ValueError('Tổng văn bản hướng dẫn tối đa 45 MB.')
    saved=SavedGuidance();folder=upload_directory('batches' if purpose=='batch' else 'report-rounds')
    try:
        for lease in leases:
            original=lease['name'];safe_name=secure_filename(original)
            if not safe_name or Path(safe_name).suffix.lower() not in extensions:safe_name='tai_lieu'+Path(original).suffix.lower()
            safe_name=safe_name[-150:]
            source=staging_path(lease);destination=folder/(uuid4().hex+'_'+safe_name)
            # The client's signed PUT can modify staging only. Moving first means
            # validation and the database reference use the same immutable bytes.
            try:move_upload(source,destination)
            except FileNotFoundError:raise ValueError('Tài liệu chưa tải xong. Vui lòng chọn lại tệp.') from None
            saved.promoted.append((source,destination));saved.paths.append(destination)
            raw=read_staged_upload(destination,lease['size'])
            if hashlib.sha256(raw).hexdigest()!=lease['sha256']:raise ValueError('Nội dung tài liệu đã thay đổi. Vui lòng chọn lại tệp.')
            prepare_upload(FileStorage(stream=io.BytesIO(raw),filename=original),extensions)
            _atomic_cache(destination,raw)
            saved.documents.append(dict(original_name=original,path=destination,size=len(raw)))
        for file in files:
            original,safe_name,raw=prepare_upload(file,extensions)
            if len(raw)>limit:raise ValueError(f'Mỗi tài liệu tối đa {limit//(1024*1024)} MB.')
            total+=len(raw)
            if total>TOTAL_LIMIT:raise ValueError('Tổng văn bản hướng dẫn tối đa 45 MB.')
            destination=folder/(uuid4().hex+'_'+safe_name)
            saved.paths.append(destination);write_upload(destination,raw)
            saved.documents.append(dict(original_name=original,path=destination,size=len(raw)))
        return saved
    except Exception:
        saved.rollback();raise
