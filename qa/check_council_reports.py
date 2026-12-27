"""Council admission follows announced report rounds and explicit faculty decisions."""
from check_submission_rounds import *


def readiness():
    return db.session.get(Topic,1).council_report_readiness()


def reviewed(rid, kind='progress'):
    response=upload(rid,kind=kind);expect(response,[201]);sid=response.json['submission']['id']
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200])
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200])
    return sid


def create(status=201):
    response=req(client(20),'POST','/api/councils',json=council_payload())
    expect(response,[status]);return response


def no_announced_round_no_legacy_bypass():
    assert Submission.query.filter_by(status='approved',faculty_status='approved').count()==2
    assert not readiness()['eligible'] and readiness()['round_count']==0
    create(400)
    expect(req(client(20),'POST','/api/councils/auto-group-topics',json={'batch_id':1}),[400])
    rid=make(False)
    create(400)
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={'publication_at':(now_local()+timedelta(hours=1)).isoformat()}),[400])
    future=make(False,opens_at=(now_local()+timedelta(hours=2)).isoformat())
    expect(req(client(20),'POST',f'/api/submission-rounds/{future}/publish',json={'publication_at':(now_local()+timedelta(hours=1)).isoformat()}),[200])
    assert readiness()['round_count']==0;create(400)
    assert not Council.query.count()


def one_real_round_replaces_hardcoded_types():
    Submission.query.delete();db.session.commit()
    rid=make(report_type='outline')
    assert readiness()['rounds'][0]['state']=='not_submitted';create(400)
    response=upload(rid,kind='outline');expect(response,[201]);sid=response.json['submission']['id']
    assert readiness()['rounds'][0]['state']=='pending_mentor';create(400)
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200])
    assert readiness()['rounds'][0]['state']=='pending_faculty';create(400)
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200])
    assert readiness()['eligible'] and readiness()['faculty_approved_count']==1
    assert not Submission.query.filter_by(type='final').count()
    response=create();assert db.session.get(Topic,1).council_id==response.json['id']


def every_round_and_latest_version():
    first=make(report_type='outline');reviewed(first,'outline')
    second=make(report_type='outline',name='QA Đợt bổ sung đã công bố',required=False)
    assert readiness()['round_count']==2 and not readiness()['eligible'];create(400)
    sid=reviewed(second,'outline');assert readiness()['eligible']
    page=req(client(20),'GET','/faculty/council');expect(page,[200])
    assert 'Khoa đã duyệt 2/2 đợt báo cáo' in page.get_data(as_text=True)
    # A cached eligible page cannot admit a new, unreviewed version through the API.
    newer=upload(second,kind='outline');expect(newer,[201]);new_id=newer.json['submission']['id']
    assert readiness()['rounds'][1]['version']==2 and not readiness()['eligible'];create(400)
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[400])
    expect(req(client(10),'POST',f'/api/submissions/{new_id}/review',json={'status':'approved'}),[200])
    expect(req(client(20),'POST',f'/api/submissions/{new_id}/faculty-review',json={'faculty_status':'revision_required','faculty_feedback':'QA cần sửa nội dung'}),[200])
    assert readiness()['rounds'][1]['state']=='revision_required';create(400)
    expect(req(client(20),'POST',f'/api/submissions/{new_id}/faculty-review',json={'faculty_status':'approved'}),[200])
    assert readiness()['eligible'];create()


def scope_and_campaign_lifecycle():
    outsiders()
    rid=make();reviewed(rid)
    expect(req(client(30),'POST','/api/submission-rounds',json=payload()),[403])
    # Imported legacy records remain isolated; new outside-faculty campaigns are forbidden.
    legacy=SubmissionRound(name='QA legacy outside scope',batch_id=1,report_type='progress',
        faculty='OTHER',created_by_id=30,status='published',
        opens_at=now_local()-timedelta(hours=1),deadline=now_local()+timedelta(days=5))
    db.session.add(legacy);db.session.flush()
    db.session.add(SubmissionRoundTarget(round_id=legacy.id,topic_id=3));db.session.commit()
    make(False,name='QA Bản nháp')
    scheduled=make(False,name='QA Chưa công bố',opens_at=(now_local()+timedelta(hours=2)).isoformat())
    expect(req(client(20),'POST',f'/api/submission-rounds/{scheduled}/publish',json={'publication_at':(now_local()+timedelta(hours=1)).isoformat()}),[200])
    cancelled=make(name='QA Đợt được hủy')
    expect(req(client(20),'POST',f'/api/submission-rounds/{cancelled}/state',json={'status':'cancelled','reason':'QA thay kế hoạch'}),[200])
    assert readiness()['eligible'] and readiness()['round_count']==1
    round=db.session.get(SubmissionRound,rid);round.deadline=now_local()-timedelta(minutes=1);db.session.commit()
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'archived','reason':'QA đã hoàn tất'}),[200])
    from check_report_deletion import remove
    expect(remove(rid),[200]);assert readiness()['eligible'] and readiness()['round_count']==1
    create()


def faculty_confirmation_for_mentor_flow():
    outsiders()
    rid=make(report_type='outline',review_flow='mentor')
    response=upload(rid,kind='outline');expect(response,[201]);sid=response.json['submission']['id']
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200])
    assert db.session.get(Submission,sid).faculty_status=='not_required'
    assert not readiness()['eligible'] and readiness()['rounds'][0]['state']=='pending_faculty'
    create(400)
    for uid in (1,10,30):
        expect(req(client(uid),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[403])
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200])
    assert readiness()['eligible'] and db.session.get(Submission,sid).faculty_reviewer_id==20
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'revision_required','faculty_feedback':'QA xác nhận lại số liệu'}),[200])
    from submission_rounds import completed
    assert not completed(db.session.get(Submission,sid)) and not readiness()['eligible']


def supplemental_confirmation_of_archived_mentor_reports():
    rid=make(report_type='outline',review_flow='mentor')
    response=upload(rid,kind='outline');expect(response,[201]);sid=response.json['submission']['id']
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200])
    round=db.session.get(SubmissionRound,rid);round.deadline=now_local()-timedelta(minutes=1);db.session.commit()
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'archived','reason':'QA GVHD đã hoàn tất duyệt'}),[200])
    assert not readiness()['eligible']
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'revision_required','faculty_feedback':'QA không sửa hồ sơ đã lưu trữ'}),[400])
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200])
    assert readiness()['eligible'] and round.status=='archived'
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'revision_required','feedback':'QA hồ sơ đã khóa'}),[400])


def edit_and_auto_group_revalidate():
    rid=make();sid=reviewed(rid)
    expect(req(client(20),'POST','/api/councils/auto-group-topics',json={'batch_id':1}),[200])
    cid=create().json['id']
    response=upload(rid);expect(response,[201])
    expect(req(client(20),'PUT',f'/api/councils/{cid}',json=council_payload()),[400])
    assert db.session.get(Topic,1).council_id==cid and Council.query.count()==1
    # A second topic cannot borrow the first group's faculty-approved evidence.
    db.session.get(Topic,2).status='approved';db.session.commit()
    expect(req(client(20),'POST','/api/councils/auto-group-topics',json={'batch_id':1,'apply':True,
        'meeting_date':council_payload()['meeting_date'],'meeting_time':'10:00'}),[400])
    assert Council.query.count()==1


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('no legacy or unpublished bypass',no_announced_round_no_legacy_bypass),
                        ('faculty-approved published round admits the group',one_real_round_replaces_hardcoded_types),
                        ('every applicable round and newest version are checked',every_round_and_latest_version),
                        ('scope, cancellation and archived evidence',scope_and_campaign_lifecycle),
                        ('mentor approval does not substitute faculty approval',faculty_confirmation_for_mentor_flow),
                        ('faculty endorsement of archived mentor-only reports',supplemental_confirmation_of_archived_mentor_reports),
                        ('editing and automatic grouping enforce the same gate',edit_and_auto_group_revalidate)]:
            case(name,fn)
    print(json.dumps({'checks':len(RESULTS),'requests':len(REQUESTS),'failures':[{'name':row['name'],'error':row['error'],'trace':row.get('trace')} for row in RESULTS if row['status']!='PASS']},ensure_ascii=True))
    sys.exit(0 if all(row['status']=='PASS' for row in RESULTS) else 1)
