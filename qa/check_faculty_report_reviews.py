"""Independent round queues, immutable faculty decisions, resubmissions and permissions."""
from check_submission_rounds import *
from models import AuditEvent
from urllib.parse import urlencode


def bench(key, topic_id=1, uid=20):
    query=dict(key=key)
    if topic_id is not None:query['topic_id']=topic_id
    response=req(client(uid),'GET','/api/submission-rounds/review-workbench?'+urlencode(query))
    expect(response,[200]);return response.json


def mentor_ready(rid, kind='progress', uid=1, mentor=10, topic=1):
    response=upload(rid,uid=uid,kind=kind,topic_id=topic);expect(response,[201]);sid=response.json['submission']['id']
    expect(req(client(mentor),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200])
    return sid


def decide(row, decision='approved', feedback='<p>QA Đạt yêu cầu.</p>', code=200, uid=20):
    response=req(client(uid),'POST',f'/api/submissions/{row["id"]}/faculty-review',json={
        'faculty_status':decision,'faculty_feedback':feedback,'review_token':row['review_token']})
    expect(response,[code]);return response


def separate_rounds_and_latest_versions():
    a=make(report_type='outline',name='QA Đề cương đợt A');b=make(report_type='final',name='QA Tổng kết đợt B')
    c=make(report_type='outline',name='QA Đề cương đợt C')
    old=mentor_ready(a,'outline');decide(bench(f'round:{a}')['pending'][0])
    final=mentor_ready(b,'final');newest=mentor_ready(a,'outline');other=mentor_ready(c,'outline')
    view=bench(f'round:{a}')
    assert [row['id'] for row in view['pending']]==[newest]
    assert [row['submission_id'] for row in view['history']]==[old]
    assert all(row['id'] not in (final,other) for row in view['pending'])
    assert [row['id'] for row in bench(f'round:{b}')['pending']]==[final]
    assert [row['id'] for row in bench(f'round:{c}')['pending']]==[other]
    response=req(client(20),'GET','/api/submission-rounds/review-options?topic_id=1&report_type=outline');expect(response,[200])
    keys={row['key'] for row in response.json['options']}
    assert f'round:{a}' in keys and f'round:{c}' in keys and f'round:{b}' not in keys
    expect(req(client(20),'GET',f'/api/submission-rounds/review-workbench?key=round:{a}&topic_id=2'),[403])
    expect(req(client(20),'GET','/api/submission-rounds/review-workbench'),[400])


def revision_then_resubmission():
    rid=make();sid=mentor_ready(rid);row=bench(f'round:{rid}')['pending'][0]
    decide(row,'revision_required','<p><strong>QA Sửa số liệu</strong> và nộp lại.</p>')
    view=bench(f'round:{rid}')
    assert not view['pending'] and view['counts']['awaiting_resubmission']==1 and len(view['history'])==1
    assert view['history'][0]['decision']=='revision_required' and '<strong>QA Sửa số liệu</strong>' in view['history'][0]['feedback_html']
    assert view['history'][0]['reviewer_name']=='QA faculty 20' and view['history'][0]['reviewed_at']
    response=upload(rid);expect(response,[201]);new_id=response.json['submission']['id']
    view=bench(f'round:{rid}')
    assert not view['pending'] and view['counts']['awaiting_mentor']==1 and not view['history'][0]['is_latest']
    expect(req(client(10),'POST',f'/api/submissions/{new_id}/review',json={'status':'approved'}),[200])
    view=bench(f'round:{rid}');assert [item['id'] for item in view['pending']]==[new_id] and view['pending'][0]['version']==2
    decide(view['pending'][0],feedback='<p>QA Bản sửa đã đạt.</p>')
    view=bench(f'round:{rid}')
    assert not view['pending'] and len(view['history'])==2 and view['history'][0]['version']==2
    assert 'QA Bản sửa đã đạt.' in view['history'][0]['feedback_html'] and 'QA Sửa số liệu' not in view['history'][0]['feedback_html']
    assert view['history'][1]['submission_id']==sid


def stale_decisions_and_immutable_comments():
    rid=make();mentor_ready(rid);row=bench(f'round:{rid}')['pending'][0]
    decide(row,feedback='<p>QA Nhận xét lần đầu.</p>')
    count=AuditEvent.query.filter_by(action='faculty_review').count();notices=Notification.query.count()
    decide(row,'revision_required','<p>QA Không được ghi bằng dữ liệu cũ.</p>',code=409)
    assert AuditEvent.query.filter_by(action='faculty_review').count()==count and Notification.query.count()==notices
    from faculty_report_reviews import review_token
    sub=db.session.get(Submission,row['id'])
    decide({**row,'review_token':review_token(sub)},feedback='<p>QA Nhận xét bổ sung.</p><script>alert(1)</script>')
    view=bench(f'round:{rid}')
    assert len(view['history'])==2 and 'QA Nhận xét bổ sung.' in view['history'][0]['feedback_html']
    assert 'script' not in view['history'][0]['feedback_html'] and 'QA Nhận xét lần đầu.' in view['history'][1]['feedback_html']
    assert 'QA Nhận xét bổ sung.' not in view['history'][1]['feedback_html']


def permissions_and_legacy_history():
    outsiders();rid=make();mentor_ready(rid)
    for uid in (None,1,10,30):
        expect(req(client(uid),'GET',f'/api/submission-rounds/review-workbench?key=round:{rid}&topic_id=1'),[401 if uid is None else 403])
        expect(req(client(uid),'GET','/api/submission-rounds/review-options?topic_id=1'),[401 if uid is None else 403])
    expect(req(client(30),'POST','/api/submissions/1/faculty-review',json={'faculty_status':'approved'}),[403])
    legacy=bench('legacy:outline:0')
    assert not legacy['pending'] and len(legacy['history'])==1 and legacy['history'][0]['legacy_note']
    assert legacy['history'][0]['reviewed_at'] is None
    assert all(row['submission_id']==1 for row in legacy['history'])
    assert all(row['submission_id']==2 for row in bench('legacy:final:0')['history'])
    assert bench(f'round:{rid}',uid=21)['pending']


def closed_rounds_keep_history_readable():
    rid=make();mentor_ready(rid);decide(bench(f'round:{rid}')['pending'][0])
    round=db.session.get(SubmissionRound,rid);round.deadline=now_local()-timedelta(minutes=1);db.session.commit()
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'archived','reason':'QA đã duyệt xong'}),[200])
    from check_report_deletion import remove
    expect(remove(rid),[200])
    view=bench(f'round:{rid}');assert not view['pending'] and len(view['history'])==1 and view['selection']['state']=='deleted'
    cancelled=make();mentor_ready(cancelled)
    expect(req(client(20),'POST',f'/api/submission-rounds/{cancelled}/state',json={'status':'cancelled','reason':'QA hủy triển khai'}),[200])
    assert not bench(f'round:{cancelled}')['pending']
    mentor=make(review_flow='mentor');mentor_ready(mentor)
    stored=db.session.get(SubmissionRound,mentor);stored.deadline=now_local()-timedelta(minutes=1);db.session.commit()
    expect(req(client(20),'POST',f'/api/submission-rounds/{mentor}/state',json={'status':'archived','reason':'QA GVHD đã hoàn thành'}),[200])
    view=bench(f'round:{mentor}');assert len(view['pending'])==1
    decide(view['pending'][0]);assert not bench(f'round:{mentor}')['pending']


def roundwide_scope_and_latest_per_group():
    outsiders();db.session.get(Topic,2).status='approved';db.session.commit()
    rid=make(actor=21,topic_ids=[1,2])
    # Imported school-wide history still enforces each reviewer’s ownership.
    db.session.get(SubmissionRound,rid).faculty=None
    db.session.add(SubmissionRoundTarget(round_id=rid,topic_id=3));db.session.commit()
    mentor_ready(rid);mentor_ready(rid,uid=3,mentor=11,topic=2)
    view=bench(f'round:{rid}',topic_id=None)
    assert {row['topic_id'] for row in view['pending']}=={1,2} and view['counts']['total_groups']==2
    assert bench(f'round:{rid}',topic_id=None,uid=21)['counts']['total_groups']==3
    decide(view['pending'][0])
    updated=bench(f'round:{rid}',topic_id=None)
    assert len(updated['pending'])==1 and len(updated['history'])==1
    assert not bench(f'round:{rid}',topic_id=1)['pending']


def invalid_feedback_and_superseded_versions():
    rid=make();mentor_ready(rid);row=bench(f'round:{rid}')['pending'][0]
    decide(row,'revision_required','<p><br></p>',code=400)
    assert not AuditEvent.query.filter_by(action='faculty_review').count()
    target=SubmissionRoundTarget.query.filter_by(round_id=rid).one();assert target.revision_deadline is None
    mentor_ready(rid)
    decide(row,code=400)
    view=bench(f'round:{rid}');assert len(view['pending'])==1 and view['pending'][0]['version']==2 and not view['history']


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('independent forms for each round and newest versions',separate_rounds_and_latest_versions),
                        ('revision history and the resubmission queue',revision_then_resubmission),
                        ('stale review protection and immutable comments',stale_decisions_and_immutable_comments),
                        ('staff scope and pre-existing review history',permissions_and_legacy_history),
                        ('closed rounds retain readable decisions',closed_rounds_keep_history_readable),
                        ('roundwide queues include only the facultys own groups',roundwide_scope_and_latest_per_group),
                        ('empty feedback and superseded versions are rejected',invalid_feedback_and_superseded_versions)]:
            case(name,fn)
    print(json.dumps({'checks':len(RESULTS),'requests':len(REQUESTS),'failures':[{'name':row['name'],'error':row['error'],'trace':row.get('trace')} for row in RESULTS if row['status']!='PASS']},ensure_ascii=True))
    sys.exit(0 if all(row['status']=='PASS' for row in RESULTS) else 1)
