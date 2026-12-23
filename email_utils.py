
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

from email.mime.base import MIMEBase
from email import encoders

def send_notification_email(to_email, subject, content, html_content=None, attachment_paths=None):
    from communications import email_document
    html_content=email_document(subject,content,html_content,attachment_paths,inline_images=True)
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
        
    try:
        from email.header import Header
        # Create the root message (mixed is needed if we have attachments)
        msg = MIMEMultipart('mixed')
        msg['From'] = f"HOU S-RIMS <{SENDER_EMAIL}>"
        msg['To'] = to_email
        msg['Reply-To'] = SENDER_EMAIL
        msg['Subject'] = Header(subject, 'utf-8')
        
        # Create the alternative part for text/html
        alt_part = MIMEMultipart('alternative')
        alt_part.attach(MIMEText(content, 'plain', 'utf-8'))
        if html_content:
            alt_part.attach(MIMEText(html_content, 'html', 'utf-8'))
            
        related_part = MIMEMultipart('related')
        related_part.attach(alt_part)
        from pathlib import Path
        from email.mime.image import MIMEImage
        logo_path = Path(__file__).resolve().parent / 'static' / 'assets' / 'images' / 'logo.png'
        if logo_path.is_file():
            logo = MIMEImage(logo_path.read_bytes(), _subtype='png')
            logo.add_header('Content-ID', '<hou-school-logo>')
            logo.add_header('Content-Disposition', 'inline', filename='hou-logo.png')
            related_part.attach(logo)
        msg.attach(related_part)
            
        # Attach files if provided
        if attachment_paths:
            if isinstance(attachment_paths, str):
                attachment_paths = [attachment_paths]
            for attachment_path in attachment_paths:
                if os.path.exists(attachment_path):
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
        server.send_message(msg)
        server.quit()
        print(f'Successfully sent email to {to_email}')
        return True
    except Exception as e:
        print(f'Error sending email: {e}')
        return False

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
        payload = {'content':content,'html_content':html_content,'attachment_paths':attachment_paths}
        if category:
            payload.update(category=category, reference=reference or {})
        db.session.add(OutgoingEmail(recipient=to_email,subject=subject[:255],payload_json=json.dumps(
            payload,ensure_ascii=False)))

def install_mail_outbox(app):
    @app.after_request
    def persist_mail(response):
        from flask import g
        from models import db
        pending=g.pop('outgoing_email_queue',[])
        if pending and response.status_code<400:
            db.session.rollback()
            for payload in pending:enqueue_mail(*payload)
            db.session.commit()
        return response

def drain_outbox(limit=50, *, category=None):
    from models import db,OutgoingEmail
    from datetime import datetime,timedelta
    import json
    now=datetime.utcnow()
    def scoped():
        query=OutgoingEmail.query
        if category:
            query=query.filter(OutgoingEmail.payload_json.contains(json.dumps({'category':category})[1:-1]))
        return query
    scoped().filter(OutgoingEmail.status=='processing',OutgoingEmail.updated_at<now-timedelta(minutes=10)).update({'status':'pending'},synchronize_session=False)
    db.session.commit()
    delivered=0
    for _ in range(limit):
        row=scoped().filter(OutgoingEmail.status=='pending',OutgoingEmail.available_at<=datetime.utcnow()).order_by(OutgoingEmail.id).with_for_update(skip_locked=True).first()
        if not row:break
        row.status='processing';row.attempts+=1;row.updated_at=datetime.utcnow();db.session.commit()
        payload=json.loads(row.payload_json)
        payload.pop('category',None);payload.pop('reference',None)
        success=send_notification_email(row.recipient,row.subject,**payload)
        row.status='sent' if success else ('failed' if row.attempts>=5 else 'pending')
        row.updated_at=datetime.utcnow();row.available_at=datetime.utcnow()+timedelta(minutes=min(60,2**row.attempts))
        db.session.commit();delivered+=int(success)
    return delivered

