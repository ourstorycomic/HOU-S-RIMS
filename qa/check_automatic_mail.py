"""Automatic delivery boundaries, durable handoff and legacy backlog protection."""
import os
os.environ['HOU_QA_DATABASE_NAME']='automatic-mail.sqlite.db'
from audit_system import *
from unittest.mock import patch,MagicMock
import email_utils
from datetime import timedelta


def automatic_scope():
    old=OutgoingEmail(recipient='old@example.invalid',subject='QA old mail',payload_json=json.dumps({'content':'old'}))
    db.session.add(old);email_utils.enqueue_mail('new@example.invalid','QA new mail','new');db.session.commit()
    sent=[]
    def transport(recipient,subject,**payload):
        sent.append((recipient,payload));assert 'automatic_delivery' not in payload;return True
    with patch('email_utils.send_notification_email',side_effect=transport):
        assert email_utils.drain_outbox(automatic_only=True)==1
        assert email_utils.drain_outbox(automatic_only=True)==0
    assert [row[0] for row in sent]==['new@example.invalid']
    db.session.refresh(old);assert old.status=='pending' and old.attempts==0
    status=email_utils.outbox_status();assert status['automatic_pending']==0 and status['legacy_pending']==1


def stale_lease_scope():
    old=OutgoingEmail(recipient='old@example.invalid',subject='QA old lease',status='processing',
        updated_at=datetime.utcnow()-timedelta(hours=1),payload_json=json.dumps({'content':'old'}))
    db.session.add(old);db.session.commit()
    with patch('email_utils.send_notification_email') as send:
        assert email_utils.drain_outbox(automatic_only=True)==0
        send.assert_not_called()
    db.session.refresh(old);assert old.status=='processing' and old.attempts==0


def commit_then_handoff():
    for creator in ('queued','direct'):
        seed();c=client(1)
        endpoint='/qa-automatic-'+creator
        # Routes are registered once before this test, before requests start.
        with patch('email_utils.send_email_async',REAL_SEND_EMAIL_ASYNC),patch('email_utils.request_mail_delivery') as wake:
            response=c.post(endpoint,json={});assert response.status_code==200
            wake.assert_called_once()
            row=OutgoingEmail.query.one();assert json.loads(row.payload_json)['automatic_delivery']==1


def failed_action_does_not_dispatch():
    with patch('email_utils.send_email_async',REAL_SEND_EMAIL_ASYNC),patch('email_utils.request_mail_delivery') as wake:
        response=client(1).post('/qa-automatic-failure',json={});assert response.status_code==400
        wake.assert_not_called();assert OutgoingEmail.query.count()==0


def failed_transport_retries_new_only():
    old=OutgoingEmail(recipient='old@example.invalid',subject='QA old',payload_json='{"content":"old"}')
    db.session.add(old);email_utils.enqueue_mail('new@example.invalid','QA retry','new');db.session.commit()
    with patch('email_utils.send_notification_email',return_value=False):
        assert email_utils.drain_outbox(automatic_only=True)==0
        assert email_utils.drain_outbox(automatic_only=True)==0
    new=OutgoingEmail.query.filter_by(recipient='new@example.invalid').one()
    assert new.attempts==1 and new.status=='pending' and new.available_at>datetime.utcnow()
    assert old.attempts==0


def worker_registration_and_nonproduction():
    import mail_jobs
    from vercel.schedules import get_registered_schedules
    schedules=get_registered_schedules();assert any(row.name=='deliver' for row in schedules)
    with patch.dict(os.environ,{'VERCEL_ENV':'preview'}):
        assert mail_jobs.deliver()['status']=='disabled_outside_production'


def sdk_handoff_failure_preserves_mail():
    from vercel.schedules import sync
    email_utils.enqueue_mail('qa@example.invalid','QA handoff','new');db.session.commit()
    with patch.dict(os.environ,{'VERCEL_ENV':'production','MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa-only'}),patch.object(sync,'invoke_schedule',side_effect=RuntimeError('QA unavailable')):
        assert not email_utils.request_mail_delivery()
    row=OutgoingEmail.query.one();assert row.status=='pending' and row.attempts==0


def worker_continuation_and_idempotence():
    import mail_jobs
    for i in range(12):email_utils.enqueue_mail(f'qa{i}@example.invalid','QA chain','new')
    db.session.commit()
    with patch.dict(os.environ,{'VERCEL_ENV':'production','MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa-only'}),patch('email_utils.send_notification_email',return_value=True),patch('email_utils.request_mail_delivery') as wake:
        assert mail_jobs.deliver()['delivered']==10
        wake.assert_called_once();wake.reset_mock()
        assert mail_jobs.deliver()['delivered']==2
        assert mail_jobs.deliver()['delivered']==0
        wake.assert_not_called()
    assert OutgoingEmail.query.filter_by(status='sent').count()==12


def connection_check_never_sends():
    c=client(20);fake=MagicMock()
    with patch.dict(os.environ,{'MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa-only'}),patch('email_utils.smtplib.SMTP',return_value=fake):
        response=c.post('/api/notifications/delivery-status',json={});assert response.status_code==200 and response.json['connected']
        fake.send_message.assert_not_called();fake.login.assert_called_once();fake.quit.assert_called_once()
    for uid in (None,1,10):
        assert client(uid).post('/api/notifications/delivery-status',json={}).status_code in (401,403)


def batch_opening_uses_automatic_worker():
    import mail_jobs
    from business_rules import now_local
    from sqlalchemy import func
    expected=User.query.filter(func.lower(User.role).in_(['student','lecturer']),User.email.isnot(None)).count()
    old=OutgoingEmail(recipient='legacy@example.invalid',subject='QA old batch',payload_json='{"content":"old"}')
    db.session.add(old);db.session.commit()
    start=now_local()+timedelta(days=1);year=start.year+1
    with patch('email_utils.send_email_async',REAL_SEND_EMAIL_ASYNC),patch('email_utils.request_mail_delivery') as wake:
        response=client(20).post('/api/batches',json={'name':'QA automatic batch email','academic_year':f'{year}-{year+1}',
            'start_date':start.strftime('%Y-%m-%d'),'end_date':(start+timedelta(days=60)).strftime('%Y-%m-%d')})
        assert response.status_code==201,response.json
        wake.assert_called_once()
    assert email_utils.automatic_outbox().count()==expected
    for queued in email_utils.automatic_outbox().all():
        payload=json.loads(queued.payload_json)
        assert payload['category']=='batch_open' and payload['reference']=={'batch_id':response.json['batch']['id']}
    sent=[]
    def transport(recipient,subject,**payload):
        sent.append(recipient);assert 'Mở đợt NCKH' in subject;return True
    with patch.dict(os.environ,{'VERCEL_ENV':'production','MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa-only'}),\
            patch('email_utils.send_notification_email',side_effect=transport),patch('email_utils.request_mail_delivery'):
        while email_utils.automatic_outbox().filter_by(status='pending').count():
            assert mail_jobs.deliver()['delivered']>0
        assert mail_jobs.deliver()['delivered']==0
    assert len(sent)==expected and len(set(sent))==expected
    db.session.refresh(old);assert old.status=='pending' and old.attempts==0


def attachment_timeout_is_recorded_and_retry_can_succeed():
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=QA) as folder:
        path=Path(folder)/'guidance.pdf';path.write_bytes(qa_pdf_bytes())
        email_utils.enqueue_mail('new@example.invalid','QA attachment','QA body',attachment_paths=[str(path)]);db.session.commit()
        transport=MagicMock();transport.send_message.side_effect=TimeoutError('QA slow attachment')
        with patch.dict(os.environ,{'MAIL_USERNAME':'sender@example.invalid','MAIL_PASSWORD':'qa-only'}),patch('email_utils.send_notification_email',REAL_SEND_NOTIFICATION_EMAIL),patch('email_utils.smtplib.SMTP',return_value=transport) as constructor:
            assert email_utils.drain_outbox(automatic_only=True)==0
            assert constructor.call_args.kwargs['timeout']==15
            transport.sock.settimeout.assert_any_call(90)
        row=OutgoingEmail.query.one();payload=json.loads(row.payload_json)
        assert row.status=='pending' and payload['last_delivery_error']['kind']=='smtp_timeout'
        row.available_at=datetime.utcnow()-timedelta(seconds=1);db.session.commit()
        transport=MagicMock()
        with patch.dict(os.environ,{'MAIL_USERNAME':'sender@example.invalid','MAIL_PASSWORD':'qa-only'}),patch('email_utils.send_notification_email',REAL_SEND_NOTIFICATION_EMAIL),patch('email_utils.smtplib.SMTP',return_value=transport):
            assert email_utils.drain_outbox(automatic_only=True)==1
        db.session.refresh(row);assert row.status=='sent' and 'last_delivery_error' not in json.loads(row.payload_json)
        assert len(transport.send_message.call_args.args[0].get_payload())==2


def acknowledged_message_is_not_retried_on_quit_failure():
    transport=MagicMock();transport.quit.side_effect=OSError('QA disconnected after acceptance')
    with patch.dict(os.environ,{'MAIL_USERNAME':'sender@example.invalid','MAIL_PASSWORD':'qa-only'}),patch('email_utils.smtplib.SMTP',return_value=transport):
        assert REAL_SEND_NOTIFICATION_EMAIL('receiver@example.invalid','QA acknowledged','QA body')
    transport.send_message.assert_called_once();transport.close.assert_called_once()


def render_failure_does_not_strand_processing_mail():
    email_utils.enqueue_mail('new@example.invalid','QA render','QA body');db.session.commit()
    with patch.dict(os.environ,{'MAIL_USERNAME':'sender@example.invalid','MAIL_PASSWORD':'qa-only'}),patch('email_utils.send_notification_email',REAL_SEND_NOTIFICATION_EMAIL),patch('communications.email_document',side_effect=ValueError('QA template error')):
        assert email_utils.drain_outbox(automatic_only=True)==0
    row=OutgoingEmail.query.one();assert row.status=='pending'
    assert json.loads(row.payload_json)['last_delivery_error']['kind']=='ValueError'
    assert email_utils.outbox_status()['recent_failures'][0]['id']==row.id


def worker_leaves_time_for_smtp_before_its_deadline():
    email_utils.enqueue_mail('first@example.invalid','QA first','first');email_utils.enqueue_mail('second@example.invalid','QA second','second');db.session.commit()
    with patch('email_utils.send_notification_email',return_value=True),patch('time.monotonic',side_effect=[0,0,151]):
        assert email_utils.drain_outbox(limit=10,automatic_only=True)==1
    assert OutgoingEmail.query.filter_by(status='pending').count()==1 and OutgoingEmail.query.filter_by(status='sent').count()==1


def deleted_batch_open_mail_is_never_delivered():
    email_utils.enqueue_mail('new@example.invalid','QA deleted batch','new',category='batch_open',reference={'batch_id':99999});db.session.commit()
    with patch('email_utils.send_notification_email') as transport:
        assert email_utils.drain_outbox(automatic_only=True)==0
        transport.assert_not_called()
    row=OutgoingEmail.query.one();assert row.status=='cancelled' and row.attempts==0


def browser_can_dispatch_committed_batch_mail_without_blocking_creation():
    from business_rules import now_local
    start=now_local()+timedelta(days=1);year=start.year+1
    with patch('email_utils.request_mail_delivery',return_value=True) as wake:
        response=client(20).post('/api/batches',headers={'Prefer':'respond-async'},json={'name':'QA nonblocking announcement','academic_year':f'{year}-{year+1}',
            'start_date':start.strftime('%Y-%m-%d'),'end_date':(start+timedelta(days=60)).strftime('%Y-%m-%d')})
        assert response.status_code==201 and response.json['mail_dispatch_deferred'] is True,response.json
        wake.assert_not_called();assert email_utils.automatic_outbox().count()>0
        with patch('email_utils.check_smtp_connection') as connection:
            response=client(20).post('/api/notifications/delivery-status',json={'dispatch_only':True})
            assert response.status_code==202
            connection.assert_not_called();wake.assert_called_once()


def queued_route():
    email_utils.send_email_async('qa@example.invalid','QA queued','body');return {'ok':True}


def direct_route():
    email_utils.enqueue_mail('qa@example.invalid','QA direct','body');db.session.commit();return {'ok':True}


def failed_route():
    email_utils.send_email_async('qa@example.invalid','QA failed action','body');return {'error':'QA failure'},400


app.add_url_rule('/qa-automatic-queued',view_func=queued_route,methods=['POST'])
app.add_url_rule('/qa-automatic-direct',view_func=direct_route,methods=['POST'])
app.add_url_rule('/qa-automatic-failure',view_func=failed_route,methods=['POST'])
if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('new mail sends once while old backlog remains untouched',automatic_scope),
            ('stale legacy leases remain untouched',stale_lease_scope),
            ('queued and direct committed mail both wake worker',commit_then_handoff),
            ('failed action never wakes worker',failed_action_does_not_dispatch),
            ('failed SMTP retries only new mail',failed_transport_retries_new_only),
            ('private schedule is registered and disabled in preview',worker_registration_and_nonproduction),
            ('scheduler outage preserves committed mail',sdk_handoff_failure_preserves_mail),
            ('bounded processing drains multiple batches without repeats',worker_continuation_and_idempotence),
            ('creating a batch delivers every new announcement without touching legacy',batch_opening_uses_automatic_worker),
            ('connection check authenticates without sending and enforces roles',connection_check_never_sends),
            ('attachment timeout is observable and retried successfully',attachment_timeout_is_recorded_and_retry_can_succeed),
            ('accepted SMTP messages remain sent after quit fails',acknowledged_message_is_not_retried_on_quit_failure),
            ('render failure releases processing mail for retry',render_failure_does_not_strand_processing_mail),
            ('worker leaves room for attachment delivery before deadline',worker_leaves_time_for_smtp_before_its_deadline),
            ('deleted batch announcements are canceled before SMTP',deleted_batch_open_mail_is_never_delivered),
            ('browser dispatch follows committed creation without SMTP in the request',browser_can_dispatch_committed_batch_mail_without_blocking_creation)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
