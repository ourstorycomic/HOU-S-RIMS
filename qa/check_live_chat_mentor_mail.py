"""Mentor reselection, preserved specialty ranking and mail-worker readiness."""
import os
os.environ['HOU_QA_DATABASE_NAME']='live-chat-mentor-mail.sqlite.db'
from audit_system import *
from unittest.mock import patch
import email_utils


def reselect_rejected_mentor():
    row=db.session.get(Topic,2);row.status='rejected'
    db.session.query(GroupMember).filter_by(group_id=2,student_id=4).one().status='accepted'
    db.session.add(TopicRegistration(topic_id=2,group_id=2,mentor_id=11,status='rejected'));db.session.commit()
    response=req(client(3),'POST','/api/topics/2/change-mentor',json={'mentor_id':11});expect(response,[200])
    db.session.expire_all()
    assert db.session.get(Topic,2).status=='pending'
    assert db.session.get(Group,2).mentor_id==11
    assert TopicRegistration.query.filter_by(topic_id=2).one().status=='pending'
    assert Notification.query.filter_by(user_id=11).count()==1


def different_mentor_still_requires_relevant_expertise():
    db.session.get(User,13).bio='Ngôn ngữ học, Văn học';db.session.commit()
    response=req(client(3),'POST','/api/topics/2/change-mentor',json={'mentor_id':13});expect(response,[409])
    assert response.json['code']=='MENTOR_RESEARCH_MISMATCH'
    assert db.session.get(Topic,2).mentor_id==11
    response=req(client(3),'POST','/api/topics/2/change-mentor',json={'mentor_id':13,'confirm_research_mismatch':True});expect(response,[200])
    assert db.session.get(Topic,2).mentor_id==13


def suggestions_keep_matching_first():
    db.session.get(User,13).bio='Ngôn ngữ học, Văn học';db.session.commit()
    c=client(20)
    limited=req(c,'GET','/api/assignment/suggest?topic_id=2');expect(limited,[200])
    assert limited.json['suggestions'] and all(row['same_specialty'] for row in limited.json['suggestions'])
    full=req(c,'GET','/api/assignment/suggest?topic_id=2&all=1');expect(full,[200])
    flags=[row['same_specialty'] for row in full.json['suggestions']]
    assert flags==sorted(flags,reverse=True)
    assert any(not flag for flag in flags)


def missing_smtp_preserves_queue():
    email_utils.enqueue_mail('qa@example.invalid','QA queued email','QA content');db.session.commit()
    with patch.dict(os.environ,{'MAIL_USERNAME':'','MAIL_PASSWORD':''}),patch.object(email_utils,'drain_outbox') as drain:
        result=email_utils.deliver_pending_mail()
        assert result['status']=='configuration_missing' and result['counts']['pending']==1
        drain.assert_not_called()
    assert OutgoingEmail.query.one().attempts==0


def worker_delivers_with_configured_transport():
    email_utils.enqueue_mail('qa@example.invalid','QA queued email','QA content');db.session.commit()
    with patch.dict(os.environ,{'MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'QA synthetic app password'}):
        result=email_utils.deliver_pending_mail()
    assert result['delivered']==1 and result['counts']['sent']==1
    assert OutgoingEmail.query.one().attempts==1


def delivery_permissions_and_cron():
    expect(req(client(3),'GET','/api/notifications/delivery-status'),[403])
    expect(req(client(),'GET','/api/notifications/delivery-status'),[401])
    email_utils.enqueue_mail('qa-private@example.invalid','QA subject','QA content');db.session.commit()
    c=client()
    with patch.dict(os.environ,{'CRON_SECRET':'QA-test-only-cron-secret','MAIL_USERNAME':'','MAIL_PASSWORD':''}):
        expect(req(c,'GET','/api/notifications/cron/deliver-mail'),[401])
        expect(req(c,'GET','/api/notifications/cron/deliver-mail',headers={'Authorization':'Bearer wrong'}),[401])
        result=req(c,'GET','/api/notifications/cron/deliver-mail',headers={'Authorization':'Bearer QA-test-only-cron-secret'});expect(result,[503])
        assert OutgoingEmail.query.one().attempts==0
    result=req(client(20),'GET','/api/notifications/delivery-status');expect(result,[200])
    assert 'recipient' not in str(result.json) and 'qa-private' not in str(result.json)
    assert result.json['counts']['pending']==1 and result.json['last_attempt'] is None


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('same mentor can receive resubmission after rejecting',reselect_rejected_mentor),
            ('different mentor still needs related expertise',different_mentor_still_requires_relevant_expertise),
            ('specialty filter and matching-first ranking remain intact',suggestions_keep_matching_first),
            ('missing SMTP leaves queue untouched',missing_smtp_preserves_queue),
            ('configured worker marks a message sent once',worker_delivers_with_configured_transport),
            ('delivery status and cron protect their boundaries',delivery_permissions_and_cron)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
