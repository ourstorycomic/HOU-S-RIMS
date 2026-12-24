"""Scoped deletion, cancellation delivery and retained evidence; synthetic data only."""
from check_submission_rounds import *
from models import AuditEvent
from storage import upload_directory


def preview(rid, uid=20):
    response=req(client(uid),'GET',f'/api/submission-rounds/{rid}/deletion-preview')
    expect(response,[200]);return response.json['impact']


def confirmation(impact, **changes):
    return dict(reason='QA đợt được tạo trùng kế hoạch',confirm_name=impact['name'],token=impact['token'],
                confirm_cancel=True,**changes)


def remove(rid, impact=None, uid=20):
    return req(client(uid),'DELETE',f'/api/submission-rounds/{rid}',json=confirmation(impact or preview(rid,uid)))


def permissions_and_confirmation():
    outsiders();rid=make(False)
    for uid in (None,1,10,30):
        for path,method in ((f'/{rid}/deletion-preview','GET'),(f'/{rid}','DELETE')):
            expect(req(client(uid),method,'/api/submission-rounds'+path,json={} if method=='DELETE' else None),[401 if uid is None else 403])
    impact=preview(rid);valid=confirmation(impact)
    for changes in (dict(reason=''),dict(reason='x'*1001),dict(confirm_name='Tên sai'),dict(token='')):
        expect(req(client(20),'DELETE',f'/api/submission-rounds/{rid}',json={**valid,**changes}),[400,409])
    assert db.session.get(SubmissionRound,rid).status=='draft'
    expect(remove(rid,uid=21),[200])
    assert db.session.get(SubmissionRound,rid).status=='deleted_draft'
    assert not req(client(20),'GET','/api/submission-rounds').json['rounds']
    assert len(req(client(20),'GET','/api/submission-rounds?include_deleted=1').json['rounds'])==1
    assert not req(client(30),'GET','/api/submission-rounds?include_deleted=1').json['rounds']
    expect(req(client(1),'GET',f'/api/submission-rounds/{rid}'),[403])
    assert not OutgoingEmail.query.count()
    expect(remove(rid,impact),[409]);assert AuditEvent.query.filter_by(action='delete_submission_round').count()==1


def publication_cancels_and_retains_evidence():
    rid=make(report_type='outline',file_requirements=[
        dict(key='main',label='Báo cáo chính',required=True,extensions=['pdf'],max_mb=None),
        dict(key='appendix',label='Phụ lục',required=False,extensions=['txt'],max_mb=None)])
    response=req(client(20),'POST',f'/api/submission-rounds/{rid}/documents',data={'kind':'template','reason':'QA mẫu báo cáo',
        'files':(io.BytesIO(b'%PDF-1.4\nQA template'),'template.pdf')});expect(response,[201])
    document=response.json['round']['documents'][0]
    response=upload(rid,kind='outline',file_appendix=(io.BytesIO(b'QA appendix'),'appendix.txt'));expect(response,[201]);sid=response.json['submission']['id']
    sub=db.session.get(Submission,sid);link=sub.round_link
    files=list(sub.additional_files);path=upload_directory('report-submissions')/files[0].storage_name
    assert path.exists() and not db.session.get(Topic,1).check_council_eligibility()[0]
    # Another campaign's mail must remain untouched.
    other=make(False,name='QA untouched draft')
    from email_utils import enqueue_mail
    enqueue_mail('qa@example.invalid','QA unrelated','QA',category='report_round',reference={'round_id':other})
    db.session.commit();untouched=OutgoingEmail.query.order_by(OutgoingEmail.id.desc()).first().id
    impact=preview(rid)
    assert (impact['submission_count'],impact['file_count'],impact['pending_count'],impact['document_count'])==(1,2,1,1)
    assert impact['will_cancel'] and impact['notify_count']==3
    expect(req(client(20),'DELETE',f'/api/submission-rounds/{rid}',json={**confirmation(impact),'confirm_cancel':False}),[400])
    before=Notification.query.count();expect(remove(rid,impact),[200])
    round=db.session.get(SubmissionRound,rid)
    assert round.status=='deleted_cancelled' and Notification.query.count()==before+3
    assert SubmissionRoundNotice.query.filter_by(round_id=rid,event_key='delete:cancelled').count()==3
    assert not db.session.get(Topic,1).check_council_eligibility()[0]
    assert db.session.get(Submission,sid) and db.session.get(RoundSubmission,sid)==link and path.exists()
    assert db.session.get(SubmissionFile,files[0].id)
    for url in (document['url'],f'/api/submission-rounds/files/{files[0].id}/download',f'/api/submission-rounds/{rid}'):
        expect(req(client(1),'GET',url),[200])
    selected=req(client(1),'GET','/api/submission-rounds?topic_id=1').json['rounds']
    assert selected[0]['deleted'] and selected[0]['submission_error']
    assert not req(client(3),'GET','/api/submission-rounds?include_deleted=1').json['rounds']
    expect(req(client(3),'GET',f'/api/submission-rounds/{rid}'),[403])
    for mail in OutgoingEmail.query.all():
        data=json.loads(mail.payload_json)
        if data.get('reference',{}).get('round_id')!=rid:continue
        if data['reference']['event_key']=='delete:cancelled':
            assert mail.status=='pending' and 'Đợt đã hủy và dừng nhận bài.' in data['html_content']
            assert 'Đợt bắt buộc để đủ điều kiện nghiệm thu.' not in data['html_content']
        else:assert mail.status=='cancelled'
    assert db.session.get(OutgoingEmail,untouched).status=='pending'
    expect(upload(rid,kind='outline'),[400])
    for method,suffix,data in [('PUT','',{'reason':'QA sửa đợt'}),('POST','/publish',{}),('POST','/state',{'status':'archived','reason':'QA lưu trữ'})]:
        expect(req(client(20),method,f'/api/submission-rounds/{rid}'+suffix,json=data),[409])
    expect(req(client(20),'POST',f'/api/submissions/{sid}/review',json={'faculty_status':'approved'}),[400])
    page=req(client(10),'GET','/lecturer/progress');expect(page,[200])
    assert 'Chỉ tra cứu hồ sơ' in page.get_data(as_text=True) and f'data-sub-id="{sid}"' not in page.get_data(as_text=True)
    count=OutgoingEmail.query.count();expect(remove(rid,impact),[409]);assert OutgoingEmail.query.count()==count


def archived_results_stay_valid():
    rid=make()
    response=upload(rid);expect(response,[201]);sid=response.json['submission']['id']
    sub=db.session.get(Submission,sid);sub.status=sub.faculty_status='approved'
    round=db.session.get(SubmissionRound,rid);round.deadline=now_local()-timedelta(minutes=1);db.session.commit()
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'archived','reason':'QA hoàn tất xét duyệt'}),[200])
    assert db.session.get(Topic,1).check_council_eligibility()[0]
    impact=preview(rid);assert impact['keeps_approved_results'] and not impact['will_cancel']
    before=OutgoingEmail.query.count();expect(remove(rid,impact),[200])
    assert db.session.get(SubmissionRound,rid).status=='deleted_archived'
    assert db.session.get(Topic,1).check_council_eligibility()[0] and OutgoingEmail.query.count()==before
    # The archived obligation is still evaluated, rather than silently dropped.
    sub.faculty_status='revision_required';db.session.commit()
    assert not db.session.get(Topic,1).check_council_eligibility()[0]


def stale_preview_and_rollback():
    rid=make();impact=preview(rid)
    expect(upload(rid),[201]);expect(remove(rid,impact),[409])
    fresh=preview(rid)
    sub=latest_submission_for_test(rid);sub.status='approved';db.session.commit()
    expect(remove(rid,fresh),[409])
    fresh=preview(rid);before=OutgoingEmail.query.count()
    with patch('email_utils.enqueue_mail',side_effect=RuntimeError('QA delete outbox failure')),patch.object(app.logger,'error'):
        expect(remove(rid,fresh),[500])
    assert db.session.get(SubmissionRound,rid).status=='published'
    assert not AuditEvent.query.filter_by(action='delete_submission_round').count()
    assert not SubmissionRoundNotice.query.filter_by(event_key='delete:cancelled').count()
    assert OutgoingEmail.query.count()==before and all(mail.status=='pending' for mail in OutgoingEmail.query.all())


def latest_submission_for_test(rid):
    return RoundSubmission.query.filter_by(round_id=rid).order_by(RoundSubmission.version.desc()).first().submission


def cancelled_and_scheduled_rounds():
    rid=make()
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'cancelled','reason':'QA kế hoạch bị hủy'}),[200])
    count=OutgoingEmail.query.count();expect(remove(rid),[200]);assert OutgoingEmail.query.count()==count
    assert OutgoingEmail.query.filter_by(status='cancelled').count()==3
    assert not req(client(1),'GET','/api/submission-rounds?topic_id=1').json['rounds']
    rid=make(False,opens_at=(now_local()+timedelta(days=1)).isoformat())
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={'publication_at':(now_local()+timedelta(hours=1)).isoformat()}),[200])
    impact=preview(rid);assert impact['will_cancel'] and impact['notify_count']==0
    expect(remove(rid,impact),[200]);assert OutgoingEmail.query.count()==count
    assert dispatch_round_reminders()==0


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('scope and explicit confirmation',permissions_and_confirmation),
                        ('cancel published round and preserve evidence',publication_cancels_and_retains_evidence),
                        ('archived results and obligations survive deletion',archived_results_stay_valid),
                        ('stale confirmation and atomic rollback',stale_preview_and_rollback),
                        ('cancelled and scheduled rounds do not send duplicates',cancelled_and_scheduled_rounds)]:
            case(name,fn)
    print(json.dumps({'checks':len(RESULTS),'requests':len(REQUESTS),'failures':[{'name':row['name'],'error':row['error'],'trace':row.get('trace')} for row in RESULTS if row['status']!='PASS']},ensure_ascii=True))
    sys.exit(0 if all(row['status']=='PASS' for row in RESULTS) else 1)
