"""Report-round files bypass the serverless request body and remain transactional."""
import os
os.environ['HOU_QA_DATABASE_NAME']='report-direct-uploads.sqlite.db'
from check_submission_rounds import *
from check_batch_guidance import docx_bytes,upload_root
import hashlib
import warnings
from sqlalchemy.exc import SAWarning


def staged(staff,raw,purpose='report_round'):
    response=req(staff,'POST','/api/batches/guidance-uploads',json=dict(name='large-template.docx',size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),purpose=purpose));expect(response,[201])
    lease=response.json;expect(req(staff,'PUT',lease['upload_url'],data=raw,content_type='application/octet-stream'),[200]);return lease['ticket']


def large_template_publishes_with_a_small_json_body():
    with upload_root() as root:
        staff=client(20);raw=docx_bytes();ticket=staged(staff,raw)
        data=payload(topic_ids=[1],template_uploads=[ticket]);assert len(json.dumps(data))<4096
        response=req(staff,'POST','/api/submission-rounds/issue',json=data);expect(response,[201])
        rid=response.json['round']['id'];document=SubmissionRoundDocument.query.filter_by(round_id=rid).one()
        assert document.size_bytes==len(raw) and document.original_name=='large-template.docx'
        download=req(client(1),'GET',f'/api/submission-rounds/documents/{document.id}/download');expect(download,[200]);assert download.data==raw;download.close()


def purpose_and_integrity_cannot_be_bypassed():
    with upload_root() as root:
        staff=client(20);raw=docx_bytes(100)
        batch_ticket=staged(staff,raw,'batch')
        expect(req(staff,'POST','/api/submission-rounds/issue',json=payload(topic_ids=[1],template_uploads=[batch_ticket])),[400])
        ticket=staged(staff,raw)
        for path in root.glob('batch-staging/20/*'):path.write_bytes(b'x'*len(raw))
        expect(req(staff,'POST','/api/submission-rounds/issue',json=payload(topic_ids=[1],template_uploads=[ticket])),[400])
        assert SubmissionRound.query.count()==0 and not list((root/'report-rounds').glob('*'))


def later_document_updates_use_the_same_direct_upload():
    with upload_root() as root:
        rid=make();staff=client(20);raw=docx_bytes();ticket=staged(staff,raw)
        response=req(staff,'POST',f'/api/submission-rounds/{rid}/documents',json=dict(kind='template',reason='QA thêm mẫu báo cáo',template_uploads=[ticket]));expect(response,[201])
        document=SubmissionRoundDocument.query.filter_by(round_id=rid).one()
        assert document.revision==db.session.get(SubmissionRound,rid).revision and (root/'report-rounds'/document.storage_name).read_bytes()==raw


def failed_commit_restores_staging_for_retry():
    with upload_root() as root, warnings.catch_warnings():
        warnings.filterwarnings('error', message='Identity map already had an identity', category=SAWarning)
        staff=client(20);raw=docx_bytes(100);ticket=staged(staff,raw)
        data=payload(topic_ids=[1],template_uploads=[ticket])
        with patch.object(db.session,'commit',side_effect=RuntimeError('QA rollback direct report')):
            expect(req(staff,'POST','/api/submission-rounds/issue',json=data),[500])
        assert SubmissionRound.query.count()==0 and not list((root/'report-rounds').glob('*'))
        assert len(list(root.glob('batch-staging/20/*')))==1
        retried = req(staff,'POST','/api/submission-rounds/issue',json=data)
        expect(retried,[201])
        document = SubmissionRoundDocument.query.one()
        assert document.round_id == retried.json['round']['id']
        assert (root/'report-rounds'/document.storage_name).read_bytes() == raw
        assert not list(root.glob('batch-staging/20/*'))


def retry_document_addition_preserves_existing_files():
    with upload_root() as root, warnings.catch_warnings():
        warnings.filterwarnings('error', message='Identity map already had an identity', category=SAWarning)
        staff = client(20)
        rid = make()
        endpoint = f'/api/submission-rounds/{rid}/documents'
        first, second = docx_bytes(100), docx_bytes(200)
        data = dict(kind='template', reason='QA thêm tài liệu', template_uploads=[staged(staff, first)])
        expect(req(staff, 'POST', endpoint, json=data), [201])
        data['template_uploads'] = [staged(staff, second)]
        with patch.object(db.session, 'commit', side_effect=RuntimeError('QA rollback document addition')):
            expect(req(staff, 'POST', endpoint, json=data), [500])
        assert SubmissionRoundDocument.query.count() == 1
        expect(req(staff, 'POST', endpoint, json=data), [201])
        docs = SubmissionRoundDocument.query.order_by(SubmissionRoundDocument.id).all()
        assert [(root/'report-rounds'/doc.storage_name).read_bytes() for doc in docs] == [first, second]


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (large_template_publishes_with_a_small_json_body,purpose_and_integrity_cannot_be_bypassed,later_document_updates_use_the_same_direct_upload,failed_commit_restores_staging_for_retry,retry_document_addition_preserves_existing_files):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
