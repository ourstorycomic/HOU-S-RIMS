"""Batch deletion with report campaigns, foreign keys, rollback and scope isolation."""
import os
os.environ['HOU_QA_DATABASE_NAME']='batch-deletion-check.sqlite.db'
from check_submission_rounds import *
from API.routes.batches import cascade_delete_batch_data
from models import AuditEvent, AvailabilitySlot, ProgressRound, RoundMilestone, MilestonePolicy
from models import MeetingResponse, MeetingAttachment


def remove(batch_id=1,uid=20):
    return req(client(uid),'DELETE',f'/api/batches/{batch_id}')


def draft_without_topics():
    db.session.add(SubmissionRound(name='Empty campaign',batch_id=2,created_by_id=20,
        report_type='outline',opens_at=now_local(),deadline=now_local()+timedelta(days=5)))
    db.session.commit()
    expect(remove(2),[200])
    assert db.session.get(Batch,2) is None
    assert Batch.query.count()==1 and SubmissionRound.query.count()==0


def full_dependencies():
    rid=make(report_type='progress')
    response=upload(rid);expect(response,[201]);sid=response.json['submission']['id']
    response=req(client(20),'POST',f'/api/submission-rounds/{rid}/documents',data={
        'kind':'template','reason':'QA batch deletion template',
        'files':(io.BytesIO(qa_pdf_bytes()),'template.pdf')});expect(response,[201])
    db.session.add(SubmissionFile(submission_id=sid,requirement_key='appendix',label='QA appendix',
        original_name='appendix.pdf',storage_name='qa-batch-delete-appendix',size_bytes=100))
    legacy=ProgressRound(batch_id=1,name='Legacy progress',deadline=now_local()+timedelta(days=5))
    db.session.add(legacy);db.session.flush()
    db.session.get(SubmissionRound,rid).legacy_progress_round_id=legacy.id
    db.session.add(RoundMilestone(round_id=legacy.id,topic_id=1,milestone_id=1))
    db.session.add(MilestonePolicy(milestone_id=1,required=True))
    db.session.add(Progress(milestone_id=1,percentage=40,notes='QA progress'))
    SubmissionRoundTarget.query.filter_by(round_id=rid,topic_id=1).one().milestone_id=1
    council=Council(name='QA batch deletion council',batch_id=1)
    db.session.add(council);db.session.flush()
    db.session.get(Topic,1).council_id=council.id
    db.session.add(CouncilMember(council_id=council.id,mentor_id=11,role='president'))
    rubric=Rubric(name='QA deletion rubric',criteria_json='[]',total_score=10)
    db.session.add(rubric);db.session.flush()
    db.session.add(Evaluation(council_id=council.id,topic_id=1,evaluator_id=11,rubric_id=rubric.id,score=8))
    meeting=Meeting(title='QA related meeting',organizer_id=10,topic_id=1,
        start_time=now_local()+timedelta(days=1),end_time=now_local()+timedelta(days=1,hours=1))
    db.session.add(meeting);db.session.flush()
    reply = MeetingResponse(meeting_id=meeting.id, actor_id=1, status='rejected')
    db.session.add(reply);db.session.flush()
    for key, response_id in [('agenda', None), ('reply', reply.id)]:
        db.session.add(MeetingAttachment(meeting_id=meeting.id, response_id=response_id,
            storage_name=key, file_name=key + '.pdf', size=100))
    slot=AvailabilitySlot(lecturer_id=10,start_time=meeting.start_time,end_time=meeting.end_time,
        status='booked',group_id=1,booked_by_id=1,booked_at=now_local(),meeting_id=meeting.id)
    db.session.add(slot);db.session.commit()
    return rid,slot.id


def delete_all_linked_data():
    rid,slot_id=full_dependencies()
    assert SubmissionRoundNotice.query.filter_by(round_id=rid).count()
    assert RoundSubmission.query.filter_by(round_id=rid).count()
    # Preloaded collections must not cause ORM updates against removed children.
    batch=db.session.get(Batch,1);list(batch.groups);list(batch.topics)
    round_record=db.session.get(SubmissionRound,rid);list(round_record.targets);list(round_record.documents)
    users_before=User.query.count();rubrics_before=Rubric.query.count()
    response=remove();expect(response,[200]);assert response.json['deleted_id']==1
    db.session.expire_all()
    for model in (Batch,):assert db.session.get(model,1) is None
    for model in (Group,GroupMember,Topic,Meeting,MeetingResponse,MeetingAttachment,Milestone,MilestonePolicy,Progress,
                  Council,CouncilMember,Evaluation,ProgressRound,RoundMilestone,
                  Submission,RoundSubmission,SubmissionRound,SubmissionRoundTarget,
                  SubmissionRoundDocument,SubmissionRoundNotice,SubmissionFile):
        assert model.query.count()==0,model.__name__
    slot=db.session.get(AvailabilitySlot,slot_id)
    assert slot.status=='open' and all(getattr(slot,key) is None for key in ('group_id','booked_by_id','booked_at','meeting_id'))
    assert User.query.count()==users_before and Rubric.query.count()==rubrics_before
    assert AuditEvent.query.filter_by(action='delete_batch',entity_id='1').count()==1
    repeated=remove();expect(repeated,[200]);assert repeated.json['already_deleted']


def preserve_other_batch_and_mail():
    rid,_=full_dependencies()
    group=Group(name='Other batch group',batch_id=2,leader_id=5,mentor_id=12,status='approved')
    db.session.add(group);db.session.flush()
    topic=Topic(title='Other batch topic',batch_id=2,group_id=group.id,mentor_id=12,status='approved')
    db.session.add(topic);db.session.flush()
    other=SubmissionRound(name='Other batch campaign',batch_id=2,created_by_id=20,report_type='outline',
        opens_at=now_local(),deadline=now_local()+timedelta(days=5),status='published')
    db.session.add(other);db.session.flush()
    db.session.add(SubmissionRoundTarget(round_id=other.id,topic_id=topic.id))
    sub=Submission(topic_id=topic.id,uploader_id=5,type='outline',file_url='other.pdf',file_name='other.pdf')
    db.session.add(sub);db.session.flush()
    db.session.add(RoundSubmission(submission_id=sub.id,round_id=other.id,topic_id=topic.id,
        version=1,configuration_revision=1,requirements_snapshot_json='[]'))
    mail_ids={}
    for label,status,reference in [('owned_pending','pending',rid),('owned_failed','failed',rid),
        ('owned_sent','sent',rid),('other_pending','pending',other.id)]:
        row=OutgoingEmail(recipient='qa@example.invalid',subject=label,status=status,
            payload_json=json.dumps({'category':'report_round','reference':{'round_id':reference}}))
        db.session.add(row);db.session.flush();mail_ids[label]=row.id
    direct=Message(sender_id=1,receiver_id=2,content='Private message to keep')
    invitation=Message(sender_id=1,receiver_id=2,content='Owned invitation',message_type='invitation',meta_data=json.dumps({'invite_group_id':'1'}))
    other_invitation=Message(sender_id=5,receiver_id=6,content='Other invitation',message_type='invitation',meta_data=json.dumps({'invite_group_id':group.id}))
    malformed=Message(sender_id=5,receiver_id=6,content='Legacy invitation',message_type='invitation',meta_data='[]')
    db.session.add_all([direct,invitation,other_invitation,malformed]);db.session.commit()
    ids=(group.id,topic.id,other.id,sub.id,direct.id,invitation.id,other_invitation.id)
    expect(remove(),[200]);db.session.expire_all()
    for model,key in zip((Group,Topic,SubmissionRound,Submission,Message,Message),(ids[0],ids[1],ids[2],ids[3],ids[4],ids[6])):
        assert db.session.get(model,key) is not None,(model.__name__,key)
    assert db.session.get(Message,ids[5]) is None and db.session.get(Batch,2) is not None
    assert db.session.get(OutgoingEmail,mail_ids['owned_pending']).status=='cancelled'
    assert db.session.get(OutgoingEmail,mail_ids['owned_failed']).status=='cancelled'
    assert db.session.get(OutgoingEmail,mail_ids['owned_sent']).status=='sent'
    assert db.session.get(OutgoingEmail,mail_ids['other_pending']).status=='pending'


def rollback_every_related_change():
    full_dependencies()
    tables=(Batch,Group,Topic,SubmissionRound,SubmissionRoundTarget,Submission,SubmissionFile,AuditEvent)
    before={model.__tablename__:model.query.count() for model in tables}
    mail_before={row.id:row.status for row in OutgoingEmail.query.all()}
    def fail_after_cleanup(batch_id):
        cascade_delete_batch_data(batch_id)
        raise RuntimeError('QA rollback after cleanup')
    with patch('API.routes.batches.cascade_delete_batch_data',side_effect=fail_after_cleanup):
        expect(remove(),[500])
    db.session.expire_all()
    assert before=={model.__tablename__:model.query.count() for model in tables}
    assert mail_before=={row.id:row.status for row in OutgoingEmail.query.all()}
    expect(remove(),[200])


def cancel_only_owned_opening_mail():
    rows=[]
    for batch_id,status in ((1,'pending'),(1,'failed'),(1,'sent'),(2,'pending')):
        row=OutgoingEmail(recipient='qa@example.invalid',subject='QA batch opening',status=status,
            payload_json=json.dumps({'category':'batch_open','reference':{'batch_id':batch_id},'automatic_delivery':1}))
        db.session.add(row);rows.append(row)
    db.session.commit();ids=[row.id for row in rows]
    expect(remove(),[200]);db.session.expire_all()
    assert [db.session.get(OutgoingEmail,key).status for key in ids]==['cancelled','cancelled','sent','pending']


def permissions_and_empty_batch():
    for uid in (None,1,10):expect(remove(2,uid),[401 if uid is None else 403])
    assert db.session.get(Batch,2) is not None
    expect(remove(2,21),[200])
    assert db.session.get(Batch,1) is not None


def direct_topic_cleanup_with_report_links():
    rid,_=full_dependencies()
    from business_rules import delete_topic_data
    delete_topic_data(db.session.get(Topic,1));db.session.commit();db.session.expire_all()
    assert db.session.get(Topic,1) is None and db.session.get(Topic,2) is not None
    assert db.session.get(Batch,1) is not None and db.session.get(SubmissionRound,rid) is not None
    assert SubmissionRoundTarget.query.filter_by(topic_id=1).count()==0
    assert Submission.query.filter_by(topic_id=1).count()==0 and RoundSubmission.query.count()==0
    assert SubmissionFile.query.count()==0


def repeated_delete_and_stale_pages():
    page=client(20).get('/faculty/batches')
    assert page.status_code==200 and 'no-store' in page.headers['Cache-Control']
    assert 'data-batch-card="1"' in page.text
    full_dependencies()
    expect(remove(),[200]);audits=AuditEvent.query.filter_by(action='delete_batch').count()
    for uid in (20,21):
        response=remove(1,uid);expect(response,[200])
        assert response.json['already_deleted'] and response.json['deleted_id']==1
    assert AuditEvent.query.filter_by(action='delete_batch').count()==audits
    assert db.session.get(Batch,2) is not None
    sync=req(client(20),'GET','/api/notifications/sync');expect(sync,[200])
    assert sync.json['batch_ids']==[2]
    for uid in (None,1,10):expect(remove(1,uid),[401 if uid is None else 403])


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('empty batch and permissions',permissions_and_empty_batch),
            ('draft campaign without topics',draft_without_topics),
            ('all report and legacy dependencies',delete_all_linked_data),
            ('other batch and private data preserved',preserve_other_batch_and_mail),
            ('only unsent opening mail of the deleted batch is canceled',cancel_only_owned_opening_mail),
            ('atomic rollback and retry',rollback_every_related_change),
            ('shared topic cleanup with report links',direct_topic_cleanup_with_report_links),
            ('repeated deletion and stale-page synchronization',repeated_delete_and_stale_pages)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps({'checks':len(RESULTS),'requests':len(REQUESTS),'failures':failures},ensure_ascii=False,default=str))
    raise SystemExit(bool(failures))
