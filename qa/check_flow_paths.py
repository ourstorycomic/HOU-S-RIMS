"""Sequential workflow checks with isolated data, files and external services."""
from audit_runtime import *
from audit_system import council_payload, seed_published_report
from contextlib import ExitStack
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest.mock import patch
from collections import Counter
import csv
import io
import json
import logging
import traceback

logging.getLogger('app').setLevel(logging.CRITICAL)
RESULTS = []
STEPS = []
CLIENTS = {}


def state():
    db.session.flush()
    return {table.name:[tuple(repr(value) for value in row) for row in
        db.session.execute(table.select().order_by(*table.primary_key.columns)).all()]
        for table in db.metadata.sorted_tables}


def send(uid,method,path,codes=(200,201),**kwargs):
    c = CLIENTS.setdefault(uid,client(uid))
    response = c.open(path,method=method,**kwargs)
    STEPS.append(dict(method=method,path=path,http_status=response.status_code,actor=uid))
    assert response.status_code in codes, f'{method} {path}: {response.status_code}: {response.get_json(silent=True)}'
    return response


def denied(uid,method,path,**kwargs):
    before = state()
    response = send(uid,method,path,(400,403,404,409),**kwargs)
    db.session.rollback()
    assert state()==before,'Rejected transition changed committed data'
    return response


def upload(tid=1,kind='final',uid=1,**extra):
    data = dict(topic_id=str(tid),type=kind,file=(io.BytesIO(qa_pdf_bytes()),'flow.pdf'))
    data.update(extra)
    return data


def council():
    round = seed_published_report(report_type='final', reviewed=False)
    db.session.add(RoundSubmission(submission_id=2, round_id=round.id, topic_id=1,
        version=1, configuration_revision=round.revision,
        requirements_snapshot_json=round.file_requirements_json))
    db.session.commit()
    cid=send(20,'POST','/api/councils',(201,),json=council_payload()).json['id']
    from business_rules import now_local
    db.session.get(Council,cid).meeting_date=now_local().date();db.session.commit()
    return cid


def grades(cid,scores=(8,7,9)):
    for uid,score in zip((11,12,13),scores):
        send(uid,'POST',f'/api/councils/{cid}/topics/1/grade',json={
            'rubric_id':1,'criteria_scores':{'1':score},'total_score':score})


def publish(cid,status='passed'):
    return send(20,'POST',f'/api/councils/{cid}/topics/1/result',json={'defense_status':status})


def booked_slot():
    day=(datetime.now()+timedelta(days=7)).strftime('%Y-%m-%d')
    response=send(10,'POST','/api/slots',(201,),json={
        'dates':[day],'start_time':'09:00','end_time':'10:00','slot_minutes':30})
    sid=response.json['slots'][0]['id']
    booked=send(1,'POST',f'/api/slots/{sid}/book',json={'group_id':1})
    return sid,db.session.get(AvailabilitySlot,sid).meeting_id


def full_lifecycle():
    r=send(5,'POST','/api/topics/register',(201,),json={'name':'QA flow research',
        'batch_id':1,'mentor_id':10,'members':[6],'domain':'AI'})
    tid,gid=r.json['topic_id'],r.json['group_id']
    denied(10,'POST',f'/api/topics/{tid}/approve',json={'status':'faculty_pending'})
    send(6,'POST','/api/topics/invitation',json={'group_id':gid,'action':'accepted'})
    send(10,'POST',f'/api/topics/{tid}/approve',json={'status':'faculty_pending'})
    send(20,'POST',f'/api/topics/{tid}/faculty-approve',json={})
    deadline=(datetime.now()+timedelta(days=5)).strftime('%Y-%m-%dT12:00')
    r=send(20,'POST','/api/progress-rounds',(201,),json={
        'name':'QA required round','batch_id':1,'deadline':deadline,'topic_ids':[tid],'required':True})
    milestone=RoundMilestone.query.filter_by(round_id=r.json['id'],topic_id=tid).one().milestone_id
    for kind in ('outline','progress','final'):
        data=upload(tid,kind,5)
        round = SubmissionRound.query.filter_by(report_type=kind).join(SubmissionRoundTarget).filter(SubmissionRoundTarget.topic_id==tid).first()
        if not round:
            round = seed_published_report(tid, kind, reviewed=False)
        data['round_id'] = str(round.id)
        if kind=='progress':data['milestone_id']=str(milestone)
        sub=send(5,'POST','/api/submissions/upload',(201,),data=data).json['submission']['id']
        denied(20,'POST',f'/api/submissions/{sub}/faculty-review',json={'faculty_status':'approved'})
        send(10,'POST',f'/api/submissions/{sub}/review',json={'status':'approved'})
        send(20,'POST',f'/api/submissions/{sub}/faculty-review',json={'faculty_status':'approved'})
    cid=send(20,'POST','/api/councils',(201,),json=council_payload(topics=[tid])).json['id']
    from business_rules import now_local
    db.session.get(Council,cid).meeting_date=now_local().date();db.session.commit()
    for uid,score in ((11,8),(12,7),(13,9)):
        send(uid,'POST',f'/api/councils/{cid}/topics/{tid}/grade',json={'rubric_id':1,'criteria_scores':{'1':score}})
    send(20,'POST',f'/api/councils/{cid}/topics/{tid}/result',json={'defense_status':'passed'})
    send(20,'POST',f'/api/councils/{cid}/upload-minutes',data={'file':(io.BytesIO(qa_pdf_bytes()),'minutes.pdf')})
    topic=db.session.get(Topic,tid)
    assert topic.defense_status=='passed' and topic.defense_score==8
    send(5,'GET','/api/notifications')


def proceed_approved():
    denied(1,'POST','/api/topics/1/proceed-without-declined',json={})
    denied(1,'DELETE','/api/topics/1')


def decline_and_retry():
    r=send(5,'POST','/api/topics/register',(201,),json={'name':'QA declined flow','batch_id':1,'mentor_id':10,'members':[6]})
    tid,gid=r.json['topic_id'],r.json['group_id']
    send(6,'POST','/api/topics/invitation',json={'group_id':gid,'action':'rejected','reason':'QA unavailable'})
    send(5,'POST',f'/api/topics/{tid}/proceed-without-declined',json={})
    before=state()
    send(5,'POST',f'/api/topics/{tid}/proceed-without-declined',json={})
    assert state()==before,'Retry resent notifications or changed the application'
    send(10,'POST',f'/api/topics/{tid}/approve',json={'status':'faculty_pending'})
    send(20,'POST',f'/api/topics/{tid}/faculty-approve',json={})
    denied(5,'POST',f'/api/topics/{tid}/proceed-without-declined',json={})


def frozen_roster(path,method='POST',payload=None):
    denied(1,method,path,json=payload or {})


def pending_mentor_consistency():
    topic=db.session.get(Topic,2)
    topic.status='waiting_for_members'
    db.session.add(TopicRegistration(topic_id=2,group_id=2,mentor_id=11,status='pending'))
    db.session.commit()
    send(3,'POST','/api/groups/2/select_mentor',json={'mentor_id':14})
    db.session.expire_all()
    assert db.session.get(Topic,2).mentor_id==db.session.get(Group,2).mentor_id==14,'Group and topic disagree about mentor'
    assert TopicRegistration.query.filter_by(topic_id=2).one().mentor_id==14,'Registration still points to old mentor'
    assert Notification.query.filter_by(user_id=14).count()==0,'Mentor was notified before all members confirmed'
    send(4,'POST','/api/topics/invitation',json={'group_id':2,'action':'accepted'})
    denied(11,'POST','/api/topics/2/approve',json={'status':'faculty_pending'})
    send(14,'POST','/api/topics/2/approve',json={'status':'faculty_pending'})
    send(20,'POST','/api/topics/2/faculty-approve',json={})


def remove_waiting_member():
    topic=db.session.get(Topic,2);topic.status='waiting_for_members';db.session.commit()
    mid=GroupMember.query.filter_by(group_id=2,student_id=4).one().id
    send(3,'DELETE',f'/api/groups/2/members/{mid}')
    assert db.session.get(Topic,2).status=='pending','Application remained stuck waiting for a removed invitee'
    send(11,'POST','/api/topics/2/approve',json={'status':'faculty_pending'})


def unconfirmed_reassignment():
    denied(20,'POST','/api/assignment/reassign',json={'topic_id':2,'new_mentor_id':10,'reason':'QA reassignment'})


def feedback_roundtrip():
    round = seed_published_report(report_type='outline', reviewed=False)
    db.session.add(RoundSubmission(submission_id=1, round_id=round.id, topic_id=1,
        version=1, configuration_revision=round.revision, requirements_snapshot_json=round.file_requirements_json))
    db.session.commit()
    send(10,'POST','/api/submissions/1/feedback',json={'feedback':'QA change methodology','status':'revision_required'})
    row=db.session.get(Submission,1)
    assert row.faculty_status=='pending','Old faculty approval survived a mentor revision request'
    send(10,'POST','/api/submissions/1/feedback',json={'feedback':'QA revised version checked','status':'approved'})
    assert not db.session.get(Topic,1).check_council_eligibility()[0],'Legacy feedback bypassed faculty review'
    send(20,'POST','/api/submissions/1/faculty-review',json={'faculty_status':'approved'})
    assert db.session.get(Topic,1).check_council_eligibility()[0]


def report_after_grading(published=False):
    cid=council();grades(cid)
    if published:publish(cid)
    denied(1,'POST','/api/submissions/upload',data=upload(round_id=str(db.session.get(Submission,2).round_link.round_id)))


def published_transition(path,uid,method,payload):
    cid=council();grades(cid);publish(cid)
    denied(uid,method,path.format(cid=cid),json=payload)


def stale_documents_grade():
    cid=council()
    send(20,'POST','/api/submissions/2/faculty-review',json={'faculty_status':'revision_required','faculty_feedback':'QA missing conclusion'})
    denied(11,'POST',f'/api/councils/{cid}/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':8}})


def stale_documents_publish():
    cid=council();grades(cid)
    db.session.get(Submission,2).faculty_status='revision_required';db.session.commit()
    denied(20,'POST',f'/api/councils/{cid}/topics/1/result',json={'defense_status':'passed'})


def repeat_publication():
    cid=council();grades(cid);publish(cid)
    before=state();mail_count=len(MAIL)
    publish(cid)
    assert state()==before and len(MAIL)==mail_count,'Publishing identical result generated duplicate notifications/audit'


def failed_result():
    cid=council();grades(cid,(3,4,4))
    denied(20,'POST',f'/api/councils/{cid}/topics/1/result',json={'defense_status':'passed'})
    publish(cid,'failed')
    denied(11,'POST',f'/api/councils/{cid}/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':8}})
    publish(cid,'pending')
    send(11,'POST',f'/api/councils/{cid}/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':8}})


def delete_booked_meeting():
    sid,mid=booked_slot()
    send(1,'DELETE',f'/api/calendar/events/{mid}')
    slot=db.session.get(AvailabilitySlot,sid)
    assert slot.status=='open' and slot.meeting_id is None and slot.group_id is None
    send(2,'POST',f'/api/slots/{sid}/book',json={'group_id':1})


def reject_booked_meeting():
    sid,mid=booked_slot()
    send(10,'PUT',f'/api/calendar/events/{mid}/status',json={'status':'rejected','reason':'Giảng viên bận lịch dạy, đề nghị nhóm đổi giờ.'})
    slot=db.session.get(AvailabilitySlot,sid)
    assert slot.status=='open' and slot.meeting_id is None,'Rejected meeting left the availability reserved'


def closed_batch_booking():
    day=(datetime.now()+timedelta(days=7)).strftime('%Y-%m-%d')
    r=send(10,'POST','/api/slots',(201,),json={'dates':[day],'start_time':'09:00','end_time':'10:00','slot_minutes':30})
    db.session.get(Batch,1).status='completed';db.session.commit()
    denied(1,'POST',f'/api/slots/{r.json["slots"][0]["id"]}/book',json={'group_id':1})


def prior_bookings_visible():
    sid,mid=booked_slot()
    db.session.get(Batch,1).status='completed'
    db.session.add(Batch(id=3,name='QA new academic year',status='active',academic_year='2027-2028'))
    db.session.commit()
    response=send(1,'GET','/api/slots/my-bookings')
    assert any(row['id']==sid for row in response.json),'New active batch hid an existing booking'
    send(1,'POST',f'/api/slots/{sid}/cancel',json={})


def profile_provenance_flow():
    item=send(1,'POST','/api/profile/achievements',(201,),data={'name':'QA flow certificate','achieved_on':'2026-01-01',
        'issuer':'QA University','source_urls':['https://example.edu/one','https://example.edu/two'],
        'files':(io.BytesIO(qa_pdf_bytes()),'proof.pdf')}).json
    eid=item['verification']['evidence_id']
    send(1,'POST',f'/api/profile/evidence/{eid}/request',(410,))
    send(10,'POST',f'/api/profile/evidence/{eid}/review',(410,),json={})
    send(1,'PUT',f'/api/profile/achievements/{item["id"]}',json={'description':'QA revised achievement details'})
    attachment=send(1,'GET','/api/profile/1').json['achievements'][0]['attachment']
    assert attachment['files'] and attachment['source_urls']==['https://example.edu/one','https://example.edu/two']
    page=send(1,'GET','/api/profile/1/portfolio?preview=1')
    assert 'QA revised achievement details' in page.text
    send(3,'POST',f'/api/profile/evidence/{eid}/review',(410,),json={})


def chat_membership_flow():
    topic=db.session.get(Topic,2);topic.status='waiting_for_members';db.session.commit()
    denied(4,'POST','/api/chat/2/messages',json={'content':'QA premature group access'})
    send(4,'POST','/api/topics/invitation',json={'group_id':2,'action':'accepted'})
    send(4,'POST','/api/chat/2/messages',json={'content':'QA now a member'})
    response=send(3,'GET','/api/chat/2/messages')
    assert any(row['content']=='QA now a member' for row in response.json)
    send(3,'POST','/api/chat/private/4/messages',json={'content':'QA private followup'})
    send(4,'GET','/api/chat/private/3/messages')


def dataset_upload():
    return send(1,'POST','/api/upload',data={'file':(io.BytesIO(b'x,y\n1,2\n1,2\n2,4\n3,6\n'),'flow.csv')}).json['dataset_id']


def dataset_lifecycle():
    did=dataset_upload()
    r=send(1,'POST','/api/clean',json={'dataset_id':did,'drop_duplicates':True})
    assert r.json['remaining']==3
    from data_store import DATASETS
    DATASETS.clear()
    stats=send(1,'POST','/api/analysis/descriptive',json={'dataset_id':did,'cols':['x','y']}).json
    assert stats['stats'][0]['n']==3 and stats['stats'][0]['mean']==2
    send(1,'POST','/api/plot',json={'dataset_id':did,'plots':[{'cols':['x'],'type':'column'}]})
    doc=send(1,'POST','/api/generate_doc',json={'dataset_id':did,'stats_type':'descriptive','stats_data':stats})
    from docx import Document
    assert Document(io.BytesIO(doc.data)).tables
    send(1,'POST','/api/powerbi/generate_info',json={'dataset_id':did})
    denied(2,'POST','/api/analysis/descriptive',json={'dataset_id':did,'cols':['x']})


def failed_clean_keeps_cache():
    did=dataset_upload()
    from data_store import DATASETS
    before=DATASETS[did]['df'].copy()
    with patch('datasets.save_dataset',side_effect=OSError('QA injected disk error')):
        send(1,'POST','/api/clean',(500,),json={'dataset_id':did,'drop_duplicates':True})
    assert DATASETS[did]['df'].equals(before),'Failed clean changed the in-memory dataset'


def failed_dataset_publication():
    did=dataset_upload()
    import os
    real_replace=os.replace
    def failing_metadata(source,target):
        if str(target).endswith('.meta.json'):raise OSError('QA metadata publication failed')
        return real_replace(source,target)
    before=set(Path(app.config['UPLOAD_FOLDER']).iterdir())
    with patch('os.replace',side_effect=failing_metadata):
        send(1,'POST','/api/clean',(500,),json={'dataset_id':did,'drop_duplicates':True})
    from data_store import DATASETS
    DATASETS.clear()
    r=send(1,'POST','/api/analysis/descriptive',json={'dataset_id':did,'cols':['x']})
    assert r.json['stats'][0]['n']==4,'Failed clean published a new snapshot despite old metadata'
    assert set(Path(app.config['UPLOAD_FOLDER']).iterdir())==before,'Failed publication left temporary files'


def dataset_revision_collision():
    did=dataset_upload()
    from datasets import get_dataset,save_dataset
    from data_store import DATASETS
    with app.test_request_context():
        from flask import session
        session['user_id']=1
        first=deepcopy(get_dataset(did));second=deepcopy(first)
        first['df']=first['df'].iloc[:2].copy();save_dataset(did,first)
        second['df']=second['df'].iloc[:3].copy();save_dataset(did,second)
        DATASETS[did]=first
        assert len(get_dataset(did)['df'])==3,'Same integer version concealed a different worker revision'


def decision_registration_consistency():
    r=send(5,'POST','/api/topics/register',(201,),json={'name':'QA decisions','batch_id':1,'mentor_id':10,'members':[6]})
    tid,gid=r.json['topic_id'],r.json['group_id']
    send(6,'POST','/api/topics/invitation',json={'group_id':gid,'action':'accepted'})
    send(10,'POST',f'/api/topics/{tid}/approve',json={'status':'faculty_pending'})
    assert TopicRegistration.query.filter_by(topic_id=tid).one().status=='faculty_pending'
    send(20,'POST',f'/api/topics/{tid}/faculty-approve',json={})
    assert TopicRegistration.query.filter_by(topic_id=tid).one().status=='approved'


def repeat_decision(faculty=False):
    if faculty:
        path='/api/topics/1/faculty-approve';uid=20;payload={}
    else:
        GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted';db.session.commit()
        path='/api/topics/2/approve';uid=11;payload={'status':'faculty_pending'}
        send(uid,'POST',path,json=payload)
    before=state();mail_count=len(MAIL)
    send(uid,'POST',path,json=payload)
    assert state()==before and len(MAIL)==mail_count,'Repeated decision changed data or resent notifications'


def reject_approved():
    denied(20,'POST','/api/topics/1/faculty-reject',json={'note':'QA attempted late rejection'})


def empty_roster_approval():
    GroupMember.query.filter_by(group_id=2).delete()
    db.session.get(Topic,2).status='faculty_pending';db.session.commit()
    denied(20,'POST','/api/topics/2/faculty-approve',json={})


def chat_rename_alias(uid=1,published=False):
    if published:
        cid=council();grades(cid);publish(cid)
        denied(uid,'POST','/api/topics/0/update-title',json={'group_id':1,'title':'QA after publication'})
    elif uid in (1,10):
        send(uid,'POST','/api/topics/0/update-title',json={'group_id':1,'title':'QA group chat title'})
        assert db.session.get(Topic,1).title=='QA group chat title'
    else:
        denied(uid,'POST','/api/topics/0/update-title',json={'group_id':1,'title':'QA unauthorized title'})


def remove_exact_membership(by_student=False):
    db.session.add(User(id=7,username='qa7',email='qa7@example.invalid',full_name='QA student 7',
                        role='student',student_id='SV0007',password_hash=PASSWORD_HASH))
    db.session.flush()
    db.session.add_all([GroupMember(id=5,group_id=2,student_id=7,status='pending'),
                        GroupMember(id=7,group_id=2,student_id=5,status='pending')]);db.session.commit()
    send(3,'DELETE','/api/groups/2/members/'+('by-student/7' if by_student else '7'))
    remaining,removed=(5,7) if by_student else (7,5)
    assert GroupMember.query.filter_by(group_id=2,student_id=remaining).first(),'Removed a different student because ID namespaces collided'
    assert GroupMember.query.filter_by(group_id=2,student_id=removed).first() is None


def notification_failure_atomic(kind):
    if kind=='registration':
        path='/api/topics/register';uid=5;target='models.Notification'
        args={'json':{'name':'QA atomic registration','batch_id':1,'mentor_id':10,'members':[]}}
    elif kind=='round':
        path='/api/progress-rounds';uid=20
        args={'json':{'name':'QA atomic round','batch_id':1,'deadline':(datetime.now()+timedelta(days=5)).strftime('%Y-%m-%dT12:00'),'topic_ids':[1]}}
        target='API.routes.progress_rounds.send_email_async'
    elif kind=='minutes':
        cid=council();path=f'/api/councils/{cid}/upload-minutes';uid=20
        args={'data':{'file':(io.BytesIO(qa_pdf_bytes()),'minutes.pdf')}}
        target='API.routes.evaluation.Notification'
    elif kind in ('mentor decision','faculty decision'):
        GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted'
        if kind=='faculty decision':db.session.get(Topic,2).status='faculty_pending'
        db.session.commit()
        uid=20 if kind=='faculty decision' else 11
        path='/api/topics/2/faculty-approve' if kind=='faculty decision' else '/api/topics/2/approve'
        args={'json':{} if kind=='faculty decision' else {'status':'faculty_pending'}}
        target='models.Notification'
    else:
        uid=10;target='API.routes.submissions.Notification'
        if kind=='upload':uid=1;path='/api/submissions/upload';args={'data':upload()}
        elif kind=='review':path='/api/submissions/1/review';args={'data':{'status':'revision_required','feedback':'QA clarify',
            'feedback_file':(io.BytesIO(qa_pdf_bytes()),'review.pdf')}}
        elif kind=='faculty review':uid=20;path='/api/submissions/1/faculty-review';args={'json':{'faculty_status':'revision_required','faculty_feedback':'QA clarify'}}
        else:path='/api/submissions/1/feedback';args={'json':{'feedback':'QA clarify','status':'revision_required'}}
    before=state();files=set(Path(app.config['UPLOAD_FOLDER']).rglob('*'))
    with patch(target,side_effect=RuntimeError('QA notification construction failed')):
        send(uid,'POST',path,(500,),**args)
    db.session.rollback()
    assert state()==before,'Failure after a premature commit left business changes saved'
    assert not [file for file in Path(app.config['UPLOAD_FOLDER']).rglob('*') if file.is_file() and file not in files],'Failure left an unreferenced upload'


def legacy_dataset_restore():
    did=dataset_upload();root=Path(app.config['UPLOAD_FOLDER'])
    metadata=root/(did+'.meta.json');info=json.loads(metadata.read_text(encoding='utf8'))
    snapshot=root/info.pop('snapshot_name');info.pop('revision',None)
    (root/(did+'.snapshot.json')).write_bytes(snapshot.read_bytes());snapshot.unlink()
    metadata.write_text(json.dumps(info),encoding='utf8')
    from data_store import DATASETS
    DATASETS.clear()
    send(1,'POST','/api/clean',json={'dataset_id':did,'drop_duplicates':True})
    DATASETS.clear()
    assert send(1,'POST','/api/analysis/descriptive',json={'dataset_id':did,'cols':['x']}).json['stats'][0]['n']==3


def expired_dataset_cleanup():
    did=dataset_upload()
    from datasets import save_dataset,cleanup_datasets
    from data_store import DATASETS
    import time
    with app.test_request_context():
        from flask import session
        session['user_id']=1
        record=dict(DATASETS[did]);record['created_at']=time.time()-31*86400
        save_dataset(did,record)
        assert cleanup_datasets()==1
    assert did not in DATASETS
    assert not [path for path in Path(app.config['UPLOAD_FOLDER']).iterdir() if path.name.startswith(did)]
    send(1,'POST','/api/analysis/descriptive',(404,),json={'dataset_id':did,'cols':['x']})


def pending_mentor_decline_flow():
    db.session.get(Topic,2).status='waiting_for_members'
    GroupMember.query.filter_by(group_id=2,student_id=4).one().status='rejected';db.session.commit()
    response=send(3,'POST','/api/topics/2/change-mentor',json={'mentor_id':14})
    topic=response.json['topic']
    assert topic['status']=='waiting_for_members' and topic['has_rejected_members']
    assert topic['rejected_names']==['QA student 4']
    assert Notification.query.filter_by(user_id=14).count()==0
    send(3,'POST','/api/topics/2/proceed-without-declined',json={})
    assert db.session.get(Topic,2).status=='pending'
    assert Notification.query.filter_by(user_id=14).count()==1


def active_mentors_across_batches():
    db.session.add(Batch(id=3,name='QA other active year',academic_year='2027-2028',status='active'))
    db.session.flush()
    db.session.add(Group(id=3,name='QA parallel group',batch_id=3,mentor_id=11,leader_id=1,status='approved'))
    db.session.flush();db.session.add(GroupMember(group_id=3,student_id=1,status='accepted'));db.session.commit()
    response=send(1,'GET','/api/slots/mentors')
    assert {row['id'] for row in response.json}=={10,11}


def graded_project_excluded_from_new_round():
    cid=council();grades(cid);publish(cid)
    denied(20,'POST','/api/progress-rounds',json={'name':'QA late required round','batch_id':1,'topic_ids':[1],
        'deadline':(datetime.now()+timedelta(days=5)).strftime('%Y-%m-%dT12:00'),'required':True})


def corrupt_metadata_does_not_stop_cleanup():
    did=dataset_upload();root=Path(app.config['UPLOAD_FOLDER'])
    (root/'broken.csv.meta.json').write_text('[]',encoding='utf8')
    from datasets import cleanup_datasets
    assert cleanup_datasets(max_age=0)==1
    assert (root/'broken.csv.meta.json').exists()
    assert not [path for path in root.iterdir() if path.name.startswith(did)]


def flows():
    result=[('complete research lifecycle with required progress',full_lifecycle),
        ('approved application cannot be downgraded by proceed action',proceed_approved),
        ('decline proceed and retry preserve decisions',decline_and_retry),
        ('pending mentor choice updates every registration',pending_mentor_consistency),
        ('removing last pending invite advances application',remove_waiting_member),
        ('reassignment cannot approve unconfirmed membership',unconfirmed_reassignment),
        ('legacy report revision requires faculty reapproval',feedback_roundtrip),
        ('report cannot change after grading begins',lambda:report_after_grading()),
        ('report cannot change after result is published',lambda:report_after_grading(True)),
        ('grade requires still-eligible documents',stale_documents_grade),
        ('publication rechecks document eligibility',stale_documents_publish),
        ('repeat publication is idempotent',repeat_publication),('failed result and explicit reopening',failed_result),
        ('delete booked calendar event releases slot',delete_booked_meeting),
        ('reject booked calendar event releases slot',reject_booked_meeting),
        ('completed batch cannot create a new booking',closed_batch_booking),
        ('prior booking survives new active batch selection',prior_bookings_visible),
        ('profile proof request review edit export',profile_provenance_flow),
        ('group chat becomes accessible only after acceptance',chat_membership_flow),
        ('dataset upload clean reload analyze plot Word PowerBI',dataset_lifecycle),
        ('failed cleaning leaves cached data unchanged',failed_clean_keeps_cache),
        ('failed metadata publication preserves disk data',failed_dataset_publication),
        ('different worker revisions invalidate memory cache',dataset_revision_collision)]
    result += [('mentor and faculty decisions update registration status',decision_registration_consistency),
        ('mentor decision retry is idempotent',lambda:repeat_decision()),
        ('faculty decision retry is idempotent',lambda:repeat_decision(True)),
        ('faculty cannot reject an officially approved project',reject_approved),
        ('empty roster cannot receive official approval',empty_roster_approval),
        ('chat rename compatibility works for accepted student',lambda:chat_rename_alias()),
        ('chat rename compatibility works for assigned mentor',lambda:chat_rename_alias(10)),
        ('chat rename compatibility rejects outsider',lambda:chat_rename_alias(3)),
        ('chat rename compatibility preserves published title',lambda:chat_rename_alias(1,True)),
        ('removal uses the intended membership row',remove_exact_membership),
        ('legacy datasets upgrade without losing cleaned data',legacy_dataset_restore),
        ('expiration removes every snapshot and cached data',expired_dataset_cleanup)]
    result += [('student ID removal targets the intended member',lambda:remove_exact_membership(True)),
        ('changing mentor preserves declined-member workflow',pending_mentor_decline_flow),
        ('active mentors include every owned active batch',active_mentors_across_batches),
        ('published project cannot gain a new reporting obligation',graded_project_excluded_from_new_round),
        ('corrupt dataset metadata does not interrupt other expiration',corrupt_metadata_does_not_stop_cleanup)]
    for kind in ('registration','upload','review','faculty review','feedback','minutes','round','mentor decision','faculty decision'):
        result.append((kind+' notification failure rolls back the command',lambda k=kind:notification_failure_atomic(k)))
    for label,path,method,data in (
        ('standard invitation','/api/groups/1/invite','POST',{'student_id':'SV0005'}),
        ('member addition','/api/groups/1/members','POST',{'student_id':5}),
        ('direct invitation','/api/groups/invite_direct','POST',{'student_code':'SV0005'}),
        ('member removal','/api/groups/1/members/2','DELETE',{}),
        ('mentor choice','/api/groups/1/select_mentor','POST',{'mentor_id':11})):
        result.append(('official roster rejects '+label,lambda p=path,m=method,d=data:frozen_roster(p,m,d)))
    for label,path,uid,method,data in (
        ('mentor report revision','/api/submissions/2/review',10,'POST',{'status':'revision_required','feedback':'QA change'}),
        ('legacy report revision','/api/submissions/2/feedback',10,'POST',{'status':'revision_required','feedback':'QA change'}),
        ('faculty report revision','/api/submissions/2/faculty-review',20,'POST',{'faculty_status':'revision_required','faculty_feedback':'QA change'}),
        ('student title edit','/api/topics/1/update-title',1,'POST',{'title':'QA changed after publication'}),
        ('staff title edit','/api/topics/1',20,'PUT',{'title':'QA changed after publication'}),
        ('staff reassignment','/api/assignment/reassign',20,'POST',{'topic_id':1,'new_mentor_id':11,'confirm_approved':True})):
        result.append(('published result rejects '+label,lambda p=path,u=uid,m=method,d=data:published_transition(p,u,m,d)))
    return result


def main():
    from scripts.migrate_schema import migrate
    from data_store import DATASETS
    import API.routes.chat as chat_routes
    with app.app_context():
        migrate(db.engine,db.metadata,apply=True)
        for name,operation in flows():
            STEPS.clear();CLIENTS.clear();DATASETS.clear()
            row=dict(name=name)
            try:
                seed()
                with TemporaryDirectory(prefix='flow-review-',dir=QA) as directory:
                    root=Path(directory).resolve();assert root.parent==QA.resolve()
                    with patch.dict(app.config,UPLOAD_FOLDER=str(root)),patch.object(chat_routes,'UPLOAD_FOLDER',str(root/'chat')):
                        operation()
                        assert not db.session.execute(db.text('PRAGMA foreign_key_check')).all(),'Foreign-key integrity failed'
                row['status']='PASS'
            except Exception as error:
                db.session.rollback()
                row.update(status='FAIL',error=str(error),trace=traceback.format_exc(limit=4))
            row['steps']=list(STEPS);RESULTS.append(row)
            print(json.dumps(dict(name=name,status=row['status'],steps=len(STEPS),error=row.get('error')),ensure_ascii=False),flush=True)
    output=dict(summary=dict(Counter(row['status'] for row in RESULTS)),steps=sum(len(row['steps']) for row in RESULTS),cases=RESULTS)
    (QA/'flow-path-results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
    with (QA/'flow-path-cases.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['name','status','step','method','path','http_status','actor','error'])
        writer.writeheader()
        for row in RESULTS:
            for index,step in enumerate(row['steps'] or [{}],1):
                writer.writerow(dict(name=row['name'],status=row['status'],step=index,error=row.get('error',''),**step))
    print(json.dumps(dict(summary=output['summary'],steps=output['steps']),ensure_ascii=False))
    return int(output['summary'].get('FAIL',0)>0)


if __name__=='__main__':raise SystemExit(main())
