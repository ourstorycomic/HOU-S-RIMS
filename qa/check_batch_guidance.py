"""Large guidance attachments travel outside the batch request. Synthetic QA only."""
import os
os.environ['HOU_QA_DATABASE_NAME']='batch-guidance.sqlite.db'
from audit_system import *
from unittest.mock import patch
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from business_rules import now_local
from batch_uploads import serializer,decode_ticket,staging_path,FILE_LIMIT
import hashlib


def docx_bytes(size=6*1024*1024):
    import zipfile
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_STORED) as archive:
        archive.writestr('[Content_Types].xml','<Types/>');archive.writestr('word/document.xml','<document/>')
        archive.writestr('word/media/test.bin',b'q'*size)
    return stream.getvalue()


def batch_payload(**extra):
    data=dict(name='QA Large Guidance',academic_year=str(now_local().year+1)+'-'+str(now_local().year+2),start_date=now_local().strftime('%Y-%m-%d'),end_date=(now_local()+timedelta(days=30)).strftime('%Y-%m-%d'))
    data.update(extra);return data


def issue(client,raw,name='guidance.docx'):
    response=req(client,'POST','/api/batches/guidance-uploads',json=dict(name=name,size=len(raw),sha256=hashlib.sha256(raw).hexdigest()));expect(response,[201]);return response.json


def send(client,lease,raw):
    return req(client,'PUT',lease['upload_url'],data=raw,content_type='application/octet-stream')


@contextmanager
def upload_root():
    old=app.config['UPLOAD_FOLDER']
    with TemporaryDirectory(dir=QA) as folder:
        app.config['UPLOAD_FOLDER']=folder
        try:yield Path(folder)
        finally:app.config['UPLOAD_FOLDER']=old


def large_create_and_download():
    with upload_root() as root:
        raw=docx_bytes();staff=client(20);lease=issue(staff,raw);expect(send(staff,lease,raw),[200])
        payload=batch_payload(guidance_uploads=[lease['ticket']]);assert len(json.dumps(payload))<4096
        response=req(staff,'POST','/api/batches',json=payload);expect(response,[201]);batch=db.session.get(Batch,response.json['batch']['id'])
        assert len(batch.guidance_doc.split('|'))==1
        file=root/'batches'/batch.guidance_doc;assert file.read_bytes()==raw
        downloaded=req(client(1),'GET','/static/uploads/batches/'+batch.guidance_doc);expect(downloaded,[200]);assert downloaded.data==raw;downloaded.close()
        assert not list((root/'batch-staging').rglob('*_*'))


def large_update_replaces_only_after_validation():
    with upload_root() as root:
        staff=client(20);batch=db.session.get(Batch,1);batch.guidance_doc='existing.pdf';db.session.commit()
        invalid=b'not a document';lease=issue(staff,invalid);expect(send(staff,lease,invalid),[200])
        expect(req(staff,'PUT','/api/batches/1',json={'name':'Changed invalid','guidance_uploads':[lease['ticket']]}),[400])
        db.session.expire_all();assert batch.guidance_doc=='existing.pdf' and batch.name!='Changed invalid'
        raw=docx_bytes();lease=issue(staff,raw);expect(send(staff,lease,raw),[200])
        expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':[lease['ticket']]}),[200]);assert (root/'batches'/batch.guidance_doc).read_bytes()==raw


def leases_are_private_expiring_and_integrity_checked():
    with upload_root() as root:
        raw=docx_bytes(100);staff=client(20);lease=issue(staff,raw)
        for uid in (None,1,10):expect(req(client(uid),'POST','/api/batches/guidance-uploads',json={'name':'x.docx','size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}),[401,403])
        expect(send(client(21),lease,raw),[400]);expect(send(staff,lease,raw+b'x'),[400]);expect(send(staff,lease,raw),[200])
        expect(req(client(21),'PUT','/api/batches/1',json={'guidance_uploads':[lease['ticket']]}),[400])
        expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':[lease['ticket']+'bad']}),[400])
        with patch('batch_uploads.time.time',return_value=time.time()+3*60*60):
            expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':[lease['ticket']]}),[400])
        staff=client(20)
        staged=next(root.glob('batch-staging/20/*'));staged.write_bytes(b'X'*len(raw))
        expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':[lease['ticket']]}),[400]);assert not list((root/'batches').glob('*'))


def failures_preserve_the_batch_and_staging_for_retry():
    with upload_root() as root:
        staff=client(20);raw=docx_bytes(100);lease=issue(staff,raw)
        expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':[lease['ticket']]}),[400])
        expect(send(staff,lease,raw),[200]);original=db.session.get(Batch,1).name
        with patch.object(db.session,'commit',side_effect=RuntimeError('QA commit failed')):
            expect(req(staff,'PUT','/api/batches/1',json={'name':'Should rollback','guidance_uploads':[lease['ticket']]}),[500])
        db.session.rollback();assert db.session.get(Batch,1).name==original and not list((root/'batches').glob('*'))
        expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':[lease['ticket']]}),[200])


def invalid_metadata_and_mixed_attachments_are_bounded():
    staff=client(20);digest='a'*64
    for changes in (dict(size=FILE_LIMIT+1),dict(size=0),dict(size=True),dict(name='../evil.docx'),dict(name='file.exe'),dict(sha256='bad')):
        data=dict(name='file.docx',size=1,sha256=digest);data.update(changes)
        expect(req(staff,'POST','/api/batches/guidance-uploads',json=data),[400])
    expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':['token']*6}),[400])
    expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':['token','token']}),[400])
    expect(req(staff,'PUT','/api/batches/1',json={'guidance_uploads':'wrong json'}),[400])


def cancellation_cleans_only_the_owners_stage():
    with upload_root() as root:
        raw=docx_bytes(100);staff=client(20);lease=issue(staff,raw);expect(send(staff,lease,raw),[200])
        expect(req(client(21),'DELETE','/api/batches/guidance-uploads',json={'ticket':lease['ticket']}),[400])
        expect(req(staff,'DELETE','/api/batches/guidance-uploads',json={'ticket':lease['ticket']}),[200]);assert not list(root.glob('batch-staging/20/*'))


def supabase_lease_exposes_only_object_scoped_upload_url():
    with upload_root():
        previous=app.config.get('UPLOAD_BACKEND');app.config['UPLOAD_BACKEND']='supabase'
        try:
            with patch('batch_uploads.expire_old_uploads'),patch('batch_uploads.signed_upload_url',return_value='https://qa.supabase.co/storage/v1/object/upload/sign/private/staged?token=only-this-file') as sign:
                lease=issue(client(20),docx_bytes(100));assert sign.call_count==1 and set(lease)=={'ticket','upload_url','expires_in'}
                expect(req(client(20),'PUT','/api/batches/guidance-uploads/content?ticket='+lease['ticket'],data=b'ignored',content_type='application/octet-stream'),[404])
        finally:app.config['UPLOAD_BACKEND']=previous


def remote_promotion_never_uploads_the_file_a_second_time():
    with upload_root() as root:
        raw=docx_bytes(1024);staff=client(20);lease=issue(staff,raw);expect(send(staff,lease,raw),[200])
        source=next(root.glob('batch-staging/20/*')).relative_to(root).as_posix()
        objects={source:raw};calls=[];previous=app.config.get('UPLOAD_BACKEND');bucket=app.config.get('SUPABASE_STORAGE_BUCKET')
        app.config.update(UPLOAD_BACKEND='supabase',SUPABASE_STORAGE_BUCKET='qa-private')
        def remote(method,key,data=None,**kwargs):
            calls.append((method,key))
            if method=='POST' and key=='move/':
                move=json.loads(data);assert move['bucketId']=='qa-private'
                objects[move['destinationKey']]=objects.pop(move['sourceKey']);return b'{}'
            if method=='GET':return objects[key]
            raise AssertionError('Unexpected retransmission: '+method+' '+key)
        try:
            with patch('upload_store._request',side_effect=remote):
                response=req(staff,'POST','/api/batches',json=batch_payload(guidance_uploads=[lease['ticket']]));expect(response,[201])
            assert [method for method,key in calls]==['POST','GET'] and calls[0][1]=='move/'
            batch=db.session.get(Batch,response.json['batch']['id']);assert objects['batches/'+batch.guidance_doc]==raw
        finally:app.config.update(UPLOAD_BACKEND=previous,SUPABASE_STORAGE_BUCKET=bucket)


def later_staging_overwrite_cannot_change_the_validated_document():
    from upload_store import move_upload as actual_move
    with upload_root() as root:
        raw=docx_bytes(1024);staff=client(20);lease=issue(staff,raw);expect(send(staff,lease,raw),[200])
        def reupload(source,destination):
            actual_move(source,destination);Path(source).write_bytes(b'modified after promotion')
        with patch('upload_store.move_upload',side_effect=reupload):
            response=req(staff,'POST','/api/batches',json=batch_payload(guidance_uploads=[lease['ticket']]));expect(response,[201])
        batch=db.session.get(Batch,response.json['batch']['id']);assert (root/'batches'/batch.guidance_doc).read_bytes()==raw

if __name__=='__main__':
    import time
    with app.app_context():
        from scripts.migrate_schema import migrate
        migrate(db.engine,db.metadata,apply=True)
        for fn in (large_create_and_download,large_update_replaces_only_after_validation,leases_are_private_expiring_and_integrity_checked,failures_preserve_the_batch_and_staging_for_retry,invalid_metadata_and_mixed_attachments_are_bounded,cancellation_cleans_only_the_owners_stage,supabase_lease_exposes_only_object_scoped_upload_url,remote_promotion_never_uploads_the_file_a_second_time,later_staging_overwrite_cannot_change_the_validated_document):case(fn.__name__,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
