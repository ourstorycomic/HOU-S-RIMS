
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

AUTOMATIC_MAIL_VERSION = 1

# Deliberate simulation addresses in this project. Never rewrite them into real
# university addresses or hand them to SMTP as if delivery were possible.
SIMULATED_EMAIL_DOMAINS = frozenset(('hou.edu', 'students.hou.edu'))

def simulated_recipient(address):
    return str(address or '').strip().rsplit('@', 1)[-1].lower() in SIMULATED_EMAIL_DOMAINS

from email.mime.base import MIMEBase
from email import encoders

def smtp_configured():
    return bool((os.getenv('MAIL_USERNAME') or '').strip() and (os.getenv('MAIL_PASSWORD') or '').replace(' ', '').strip())


def check_smtp_connection():
    """Authenticate without sending a message or exposing account credentials."""
    if not smtp_configured():return {'connected':False,'reason':'configuration_missing'}
    server=None
    try:
        server=smtplib.SMTP('smtp.gmail.com',587,timeout=8)
        server.starttls()
        server.login(os.getenv('MAIL_USERNAME','').strip(),os.getenv('MAIL_PASSWORD','').replace(' ','').strip())
        return {'connected':True,'reason':'authenticated'}
    except smtplib.SMTPAuthenticationError:
        return {'connected':False,'reason':'authentication_failed'}
    except Exception:
        return {'connected':False,'reason':'connection_failed'}
    finally:
        if server:
            try:server.quit()
            except Exception:pass


def outbox_status():
    from models import db,OutgoingEmail
    from sqlalchemy import func
    counts={status:0 for status in ('pending','processing','sent','failed','cancelled')}
    counts.update(dict(db.session.query(OutgoingEmail.status,func.count(OutgoingEmail.id)).group_by(OutgoingEmail.status).all()))
    last_attempt=db.session.query(func.max(OutgoingEmail.updated_at)).filter(OutgoingEmail.attempts>0).scalar()
    automatic_pending=automatic_outbox().filter(OutgoingEmail.status=='pending').count()
    import json
    failures=[]
    for row in automatic_outbox().filter(OutgoingEmail.status.in_(('pending','failed'))).order_by(OutgoingEmail.updated_at.desc()).limit(5):
        detail=json.loads(row.payload_json).get('last_delivery_error')
        if detail:failures.append(dict(id=row.id,reason=detail,attempts=row.attempts))
    return dict(counts=counts,smtp_configured=smtp_configured(),last_attempt=last_attempt.isoformat()+'Z' if last_attempt else None,recent_failures=failures,
        automatic_pending=automatic_pending,legacy_pending=counts['pending']-automatic_pending,
        automatic_delivery='private_schedule',schedule='mail_delivery.deliver')


def automatic_outbox():
    from models import OutgoingEmail
    import json
    marker=json.dumps({'automatic_delivery':AUTOMATIC_MAIL_VERSION})[1:-1]
    return OutgoingEmail.query.filter(OutgoingEmail.payload_json.contains(marker))


def request_mail_delivery():
    """Wake the private worker; SMTP runs in a separate invocation, never here."""
    if os.getenv('VERCEL_ENV')!='production' or not smtp_configured():
        return False
    try:
        from datetime import timedelta
        from vercel.api import session
        from vercel.schedules.sync import invoke_schedule,SchedulesServiceOptions
        with session(service_options=[SchedulesServiceOptions(timeout=timedelta(seconds=4))]):
            invoke_schedule('mail_delivery.deliver')
        return True
    except Exception as error:
        # The durable rows remain pending; the recurring private schedule retries.
        reason=str(getattr(error,'code',None) or type(error).__name__)[:100]
        print('Mail worker handoff deferred: '+reason)
        from flask import has_request_context,g
        if has_request_context():g.mail_worker_error=reason
        return False


def deliver_pending_mail(limit=10, *, automatic_only=False):
    """Worker entry point: missing configuration never consumes retry attempts."""
    if not smtp_configured():
        return dict(status='configuration_missing',delivered=0,**outbox_status())
    delivered=drain_outbox(limit=limit,automatic_only=automatic_only)
    return dict(status='ready',delivered=delivered,**outbox_status())


def send_notification_email(to_email, subject, content, html_content=None, attachment_paths=None):
    if simulated_recipient(to_email):
        return False
    from communications import email_document
    # Cấu hình email tại đây hoặc qua biến môi trường
    SMTP_SERVER = 'smtp.gmail.com'
    SMTP_PORT = 587
    
    # ĐIỀN EMAIL CỦA BẠN VÀO DÒNG BÊN DƯỚI
    SENDER_EMAIL = (os.environ.get('MAIL_USERNAME') or '').strip()
    
    # Mật khẩu ứng dụng (tự động xóa khoảng trắng nếu người dùng copy cả dấu cách)
    raw_password = os.environ.get('MAIL_PASSWORD') or ''
    SENDER_PASSWORD = raw_password.replace(' ', '').strip() 
    
    if not SENDER_EMAIL or not SENDER_PASSWORD:
        print('Không thể gửi email: Chưa cấu hình MAIL_USERNAME đúng cách')
        return False
        
    server=None
    try:
        html_content=email_document(subject,content,html_content,attachment_paths)
        from email.header import Header
        # Branding is loaded by HTTPS, not represented as a MIME attachment.
        alt_part = MIMEMultipart('alternative')
        alt_part.attach(MIMEText(content, 'plain', 'utf-8'))
        if html_content:
            alt_part.attach(MIMEText(html_content, 'html', 'utf-8'))
            
        paths = [attachment_paths] if isinstance(attachment_paths, (str, os.PathLike)) else attachment_paths or []
        from flask import has_app_context
        from upload_store import stored_upload
        files = [stored_upload(path) if has_app_context() else path for path in paths]
        files = [path for path in files if os.path.isfile(path)]
        if len(files) != len(paths):
            raise FileNotFoundError('Tài liệu đính kèm chưa có trong kho lưu trữ.')
        msg = MIMEMultipart('mixed') if files else alt_part
        if files:
            msg.attach(alt_part)
        msg['From'] = f"HOU S-RIMS <{SENDER_EMAIL}>"
        msg['To'] = to_email
        msg['Reply-To'] = SENDER_EMAIL
        msg['Subject'] = Header(subject, 'utf-8')
        from email.utils import formatdate, make_msgid
        msg['Date'] = formatdate(usegmt=True)
        msg['Message-ID'] = make_msgid(domain=SENDER_EMAIL.rsplit('@', 1)[-1])
        msg['Auto-Submitted'] = 'auto-generated'
            
        # Attach files if provided
        for attachment_path in files:
            with open(attachment_path, "rb") as attachment:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(attachment.read())
            encoders.encode_base64(part)
            from document_names import readable_filename
            filename = readable_filename(os.path.basename(attachment_path))
            part.add_header(
                "Content-Disposition",
                'attachment', filename=filename,
            )
            msg.attach(part)
            
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=15)
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        socket=getattr(server,'sock',None)
        if socket:socket.settimeout(90 if files else 30)
        server.send_message(msg)
        print(f'Successfully sent email to {to_email}')
        return True
    except Exception as e:
        from flask import has_app_context,g
        from werkzeug.exceptions import ServiceUnavailable
        kind=('attachment_missing' if isinstance(e,FileNotFoundError) else
              'attachment_store_unavailable' if isinstance(e,ServiceUnavailable) else
              'smtp_timeout' if isinstance(e,TimeoutError) else
              'smtp_authentication' if isinstance(e,smtplib.SMTPAuthenticationError) else
              'smtp_rejected' if isinstance(e,smtplib.SMTPResponseException) else type(e).__name__)
        if has_app_context():
            g.mail_transport_error={'kind':kind,'smtp_code':getattr(e,'smtp_code',None)}
        print(f'Error sending email: {e}')
        return False
    finally:
        if server:
            try:
                socket=getattr(server,'sock',None)
                if socket:socket.settimeout(5)
                server.quit()
            except Exception:
                try:server.close()
                except Exception:pass

def send_email_async(to_email, subject, content, html_content=None, attachment_paths=None):
    """Queue durable mail. The maintenance worker delivers with bounded retries."""
    from flask import has_request_context, g
    from models import db
    payload=(to_email,subject,content,html_content,attachment_paths)
    if has_request_context():
        if not hasattr(g,'outgoing_email_queue'):g.outgoing_email_queue=[]
        g.outgoing_email_queue.append(payload)
    else:
        enqueue_mail(*payload)
        db.session.commit()
    return True

def enqueue_mail(to_email, subject, content, html_content=None, attachment_paths=None, *, category=None, reference=None):
    from models import db,OutgoingEmail
    import json
    if to_email:
        payload = {'content':content,'html_content':html_content,'attachment_paths':attachment_paths,
            'automatic_delivery':AUTOMATIC_MAIL_VERSION}
        if category:
            payload.update(category=category, reference=reference or {})
        simulated = simulated_recipient(to_email)
        if simulated:
            payload['suppressed_reason'] = 'simulation_address'
        db.session.add(OutgoingEmail(recipient=to_email,subject=subject[:255],payload_json=json.dumps(
            payload,ensure_ascii=False),status='cancelled' if simulated else 'pending'))
        from flask import has_request_context,g
        if has_request_context() and not simulated:g.mail_delivery_pending=True

def install_mail_outbox(app):
    @app.after_request
    def persist_mail(response):
        from flask import g
        from models import db
        pending=g.pop('outgoing_email_queue',[])
        direct=g.pop('mail_delivery_pending',False)
        if pending and response.status_code<400:
            db.session.rollback()
            for payload in pending:enqueue_mail(*payload)
            db.session.commit()
        deferred=g.pop('mail_delivery_deferred',False)
        if not deferred and response.status_code<400 and (direct or any(not simulated_recipient(payload[0]) for payload in pending)):request_mail_delivery()
        return response

def drain_outbox(limit=50, *, category=None,automatic_only=False):
    from models import db,OutgoingEmail
    from datetime import datetime,timedelta
    import json
    now=datetime.utcnow()
    def scoped():
        query=automatic_outbox() if automatic_only else OutgoingEmail.query
        if category:
            query=query.filter(OutgoingEmail.payload_json.contains(json.dumps({'category':category})[1:-1]))
        return query
    scoped().filter(OutgoingEmail.status=='processing',OutgoingEmail.updated_at<now-timedelta(minutes=10)).update({'status':'pending'},synchronize_session=False)
    db.session.commit()
    import time
    from flask import g
    started=time.monotonic()
    delivered=0
    for _ in range(limit):
        # Leave time for one upload, SMTP and cleanup before the 240-second worker limit.
        if time.monotonic()-started>=90:break
        row=scoped().filter(OutgoingEmail.status=='pending',OutgoingEmail.available_at<=datetime.utcnow()).order_by(OutgoingEmail.id).with_for_update(skip_locked=True).first()
        if not row:break
        stored_payload=json.loads(row.payload_json)
        if stored_payload.get('category')=='batch_open':
            from models import Batch
            reference=stored_payload.get('reference') or {}
            if not isinstance(reference,dict) or db.session.get(Batch,reference.get('batch_id')) is None:
                row.status='cancelled';row.updated_at=datetime.utcnow();db.session.commit();continue
        if simulated_recipient(row.recipient):
            row.status='cancelled';row.updated_at=datetime.utcnow();db.session.commit();continue
        row.status='processing';row.attempts+=1;row.updated_at=datetime.utcnow();db.session.commit()
        payload={key:value for key,value in stored_payload.items() if key not in ('category','reference','automatic_delivery','last_delivery_error')}
        g.pop('mail_transport_error',None)
        success=send_notification_email(row.recipient,row.subject,**payload)
        if success:stored_payload.pop('last_delivery_error',None)
        else:stored_payload['last_delivery_error']=g.pop('mail_transport_error',None) or {'kind':'transport_failed','smtp_code':None}
        row.payload_json=json.dumps(stored_payload,ensure_ascii=False)
        row.status='sent' if success else ('failed' if row.attempts>=5 else 'pending')
        row.updated_at=datetime.utcnow();row.available_at=datetime.utcnow()+timedelta(minutes=min(60,2**row.attempts))
        db.session.commit();delivered+=int(success)
    return delivered

