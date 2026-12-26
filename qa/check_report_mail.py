"""Report announcements and scoped SMTP delivery on disposable fixtures only."""
from check_submission_rounds import *
from report_notices import MAIL_CATEGORY, notice_body, notice_plain, upgrade_pending_notices, delivery_status
from communications import email_document
from email_layout import DEFAULT_MAIL_LOGO_URL, mail_logo_url
import email_utils
import os
import subprocess
from lxml import html


def formatted_announcement():
    rid=make(False,report_type='outline',description='<h2>Thông báo quan trọng</h2><p class="ql-align-center"><strong><span style="color:#e60000;background-color:#ffff00">Nộp báo cáo</span></strong></p>',
             content_requirements='<ol><li>Kết quả</li><li><em>Kế hoạch</em></li></ol><p><span class="ql-size-large ql-font-serif">Định dạng lớn</span></p>')
    response=req(client(20),'POST',f'/api/submission-rounds/{rid}/documents',data={'kind':'template','files':(io.BytesIO(qa_pdf_bytes()),'Mau_bao_cao.pdf')});expect(response,[201])
    url=response.json['round']['documents'][0]['url']
    assert not OutgoingEmail.query.count()
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    assert SubmissionRoundNotice.query.count()==3
    recipients={db.session.get(User,uid).email for uid in (1,2,10)}
    assert {mail.recipient for mail in OutgoingEmail.query.all()}==recipients
    for mail in OutgoingEmail.query.all():
        data=json.loads(mail.payload_json)
        assert data['category']==MAIL_CATEGORY and data['reference']['round_id']==rid
        assert '<strong>' in data['html_content'] and 'Nội dung cần báo cáo' in data['html_content'] and url in data['html_content']
        assert 'Kế hoạch' in data['content'] and 'Mau_bao_cao.pdf' in data['content']
        rendered=email_document(mail.subject,data['content'],data['html_content'])
        assert 'color:#e60000' in rendered and 'background-color:#ffff00' in rendered and 'text-align:center' in rendered
        assert 'font-size:1.5em' in rendered and 'font-family:Georgia,serif' in rendered and bool(html.fromstring(rendered).xpath('.//ol'))
        assert 'http://127.0.0.1:5000'+url in rendered
        assert ('/student/submit?round_id=' in rendered)==(data['reference']['user_id'] in (1,2))
    for uid in (1,2,10):
        result=req(client(uid),'GET','/api/notifications');expect(result,[200])
        notice=next(row for row in result.json if row['presentation']['kind']=='submission_round')
        assert 'Thông báo quan trọng' in notice['presentation']['body_html'] and notice['presentation']['attachments'][0]['url']==url
        assert notice['presentation']['actions'][0]['url'].endswith(f'?round_id={rid}')
    for uid in (20,21):expect(req(client(uid),'GET',f'/api/submission-rounds/{rid}/email-preview'),[200])
    for uid in (1,10):expect(req(client(uid),'GET',f'/api/submission-rounds/{rid}/email-preview'),[403])
    for uid in (1,10):
        response=req(client(uid),'GET',f'/api/submission-rounds/{rid}/announcement');expect(response,[200])
        assert '<ol>' in response.json['presentation']['body_html']
    expect(req(client(3),'GET',f'/api/submission-rounds/{rid}/announcement'),[403])
    assert dispatch_round_reminders()==0 and OutgoingEmail.query.count()==3


def scoped_delivery():
    rid=make()
    email_utils.enqueue_mail('other@example.invalid','QA unrelated','Do not send in this worker')
    db.session.commit()
    messages=[]
    class SMTP:
        def starttls(self):pass
        def login(self,*args):pass
        def send_message(self,message):messages.append(message)
        def quit(self):pass
    with patch.dict(os.environ,{'MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa_fake'}),patch('smtplib.SMTP',return_value=SMTP()),patch.object(email_utils,'send_notification_email',REAL_SEND_NOTIFICATION_EMAIL):
        assert email_utils.drain_outbox(category=MAIL_CATEGORY)==3
        assert email_utils.drain_outbox(category=MAIL_CATEGORY)==0
    assert len(messages)==3
    for message in messages:
        parts=list(message.walk())
        assert any(part.get_content_type()=='text/plain' for part in parts)
        assert any(part.get_content_type()=='text/html' and 'Nội dung cần báo cáo' in part.get_payload(decode=True).decode() for part in parts)
        assert message.get_content_type()=='multipart/alternative'
        assert not any(part.get_content_maintype()=='image' or part.get_filename() or part['Content-ID'] for part in parts)
        markup=next(part.get_payload(decode=True).decode() for part in parts if part.get_content_type()=='text/html')
        assert 'cid:' not in markup and 'http://127.0.0.1:5000/static/assets/images/logo.png' not in markup
        assert markup.count('src="'+mail_logo_url(os.getenv('APP_BASE_URL','http://127.0.0.1:5000'))+'"')==2
    unrelated=OutgoingEmail.query.filter_by(recipient='other@example.invalid').one()
    assert unrelated.status=='pending' and unrelated.attempts==0
    assert delivery_status(db.session.get(SubmissionRound,rid))['counts']==dict(pending=0,processing=0,sent=3,failed=0)


def retry_failed_delivery():
    rid=make()
    with patch.object(email_utils,'send_notification_email',return_value=False):
        for attempt in range(5):
            assert email_utils.drain_outbox(category=MAIL_CATEGORY)==0
            rows=OutgoingEmail.query.all()
            assert all(row.attempts==attempt+1 for row in rows)
            if attempt<4:
                assert all(row.status=='pending' for row in rows)
                for row in rows:row.available_at=datetime.utcnow()-timedelta(seconds=1)
                db.session.commit()
        assert all(row.status=='failed' for row in rows)
    assert delivery_status(db.session.get(SubmissionRound,rid))['counts']['failed']==3


def legacy_queue_upgrade():
    rid=make()
    round=db.session.get(SubmissionRound,rid)
    old_text=f'Triển khai đợt nộp báo cáo: {round.name}. Hạn nộp: {round.deadline:%d/%m/%Y %H:%M} (giờ Việt Nam).'
    from html import escape
    for notice in Notification.query.filter(Notification.content.contains('report-round-notice')).all():
        role=db.session.get(User,notice.user_id).role
        path='/student/submit' if role=='student' else '/lecturer/progress'
        notice.content=f'{escape(old_text)} <a href="{path}?round_id={rid}">Xem yêu cầu</a>'
    for index,mail in enumerate(OutgoingEmail.query.order_by(OutgoingEmail.id).all()):
        mail.subject='[HOU S-RIMS] Triển khai đợt nộp báo cáo'
        mail.payload_json=json.dumps(dict(content=old_text,html_content=None,attachment_paths=None))
        if index==0:mail.status='sent'
    db.session.commit()
    count=OutgoingEmail.query.count()
    assert upgrade_pending_notices()==dict(notifications_updated=3,queued_emails_updated=2)
    db.session.commit()
    assert upgrade_pending_notices()==dict(notifications_updated=0,queued_emails_updated=0)
    assert OutgoingEmail.query.count()==count and OutgoingEmail.query.filter_by(status='sent').count()==1
    assert len([row for row in OutgoingEmail.query.all() if json.loads(row.payload_json).get('category')==MAIL_CATEGORY])==2


def new_attachment_in_email():
    rid=make()
    response=req(client(20),'PUT',f'/api/submission-rounds/{rid}',data={'config':json.dumps({'reason':'QA bổ sung mẫu mới'}),
        'report_templates':(io.BytesIO(qa_pdf_bytes()),'Mau_moi.pdf')});expect(response,[200])
    url=response.json['round']['documents'][0]['url']
    updates=[json.loads(mail.payload_json) for mail in OutgoingEmail.query.all() if json.loads(mail.payload_json)['reference']['event_key'].startswith('update:')]
    assert len(updates)==3 and all(url in data['html_content'] for data in updates)


def archived_notifications():
    for i in range(65):db.session.add(Notification(user_id=1,content=f'QA thông báo mới {i}',is_read=False))
    db.session.commit()
    before=Notification.query.filter_by(user_id=1).count()
    rows=req(client(1),'GET','/api/notifications').json
    id=rows[0]['id']
    expect(req(client(1),'PATCH',f'/api/notifications/{id}/read'),[200])
    expect(req(client(2),'PATCH',f'/api/notifications/{id}/read'),[404])
    assert Notification.query.filter_by(user_id=1).count()==before
    sync=req(client(1),'GET','/api/notifications/sync');expect(sync,[200])
    assert id not in [row['id'] for row in sync.json['notifications']]
    for _ in range(2):
        items=req(client(1),'GET','/api/notifications').json
        assert len(items)==before and next(row for row in items if row['id']==id)['is_read']
    read_page=req(client(1),'GET','/api/notifications?page=1&filter=read').json
    assert any(row['id']==id for row in read_page['items'])
    script=r'''const vm=require('vm'),fs=require('fs');const nodes={noticeInboxRows:{innerHTML:'',setAttribute(){},removeAttribute(){}},noticeUnreadCount:{textContent:''},noticeReadCount:{textContent:''}};const data=JSON.parse(fs.readFileSync(0,'utf8'));const ctx={console,document:{getElementById(id){return nodes[id]||null},querySelectorAll(){return []}},Map,URL,URLSearchParams,PortalPagination:{render(){}},fetch:async(url,options)=>({ok:true,json:async()=>options?data.page:{entries:data.all.map(item=>({id:item.id,is_read:item.is_read})),unread:data.page.unread,read:data.page.read}})};ctx.window=ctx;vm.createContext(ctx);vm.runInContext(fs.readFileSync('static/assets/js/safe_ui.js','utf8'),ctx);vm.runInContext(fs.readFileSync('static/assets/js/notifications.js','utf8'),ctx);(async()=>{ctx.Communications.update({notifications:data.all});ctx.Communications.update({notifications:data.sync});await ctx.Communications.filter('read');process.stdout.write(JSON.stringify(nodes));})().catch(e=>{console.error(e);process.exitCode=1});'''
    process=subprocess.run(['node','-e',script],cwd=ROOT,input=json.dumps(dict(all=items,sync=sync.json['notifications'],page=read_page)),capture_output=True,text=True,encoding='utf-8')
    assert process.returncode==0,process.stderr
    rendered=json.loads(process.stdout)
    assert f'data-notif-id="{id}"' in rendered['noticeInboxRows']['innerHTML'] and 'Đã đọc' in rendered['noticeInboxRows']['innerHTML']
    assert rendered['noticeReadCount']['textContent']>=1


def readable_report_design():
    from html_safety import report_text_html
    from urllib.parse import unquote
    dirty='<p><span style="background-color:rgb(40, 45, 51);color:rgb(223, 226, 231)"><strong>Nội dung dễ đọc</strong></span></p>'
    cleaned=report_text_html(dirty)
    assert 'Nội dung dễ đọc' in cleaned and '<strong>' in cleaned
    assert 'background-color' not in cleaned and 'color:' not in cleaned and report_text_html(cleaned)==cleaned
    assert 'background-color:#ffff00' in report_text_html('<p><span style="background-color:#ffff00;color:#e60000">Tô sáng</span></p>')
    original='b103fdc9c64d48248f784194b704205a_82277ad80a414de69389bab9866b39c9_RyzeHacks2026_PhanViec.xlsx'
    response=req(client(20),'POST','/api/submission-rounds',data={'config':json.dumps(payload(report_type='outline',description=dirty)),
        'report_templates':(io.BytesIO(qa_xlsx_bytes()),original)})
    expect(response,[201]);rid=response.json['round']['id'];doc=response.json['round']['documents'][0]
    assert doc['name']=='Mẫu đề cương chi tiết.xlsx'
    assert db.session.get(SubmissionRoundDocument,doc['id']).original_name==original
    expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    downloaded=req(client(1),'GET',doc['url']);expect(downloaded,[200])
    disposition=unquote(downloaded.headers['Content-Disposition'])
    assert 'Mẫu đề cương chi tiết.xlsx' in disposition and '82277ad' not in disposition
    expect(req(client(3),'GET',doc['url']),[403])
    email=req(client(20),'GET',f'/api/submission-rounds/{rid}/email-preview');expect(email,[200])
    markup=email.get_data(as_text=True)
    assert 'HẠN NỘP BÁO CÁO' in markup and '#103d78' in markup and 'max-width:640px' in markup and '@media' in markup
    assert 'TRƯỜNG ĐẠI HỌC MỞ HÀ NỘI' in markup and 'email-watermark' in markup
    assert mail_logo_url(os.getenv('APP_BASE_URL','http://127.0.0.1:5000')) in markup and 'cid:' not in markup
    assert 'Tải tài liệu' in markup and 'Mẫu đề cương chi tiết.xlsx' in markup and original not in markup
    assert 'rgb(40, 45, 51)' not in markup and 'rgb(223, 226, 231)' not in markup
    # An old notice also becomes readable on display, without modifying its text or creating mail.
    from communications import presentation
    legacy='<div class="report-round-notice"><h3 class="report-round-title">Triển khai báo cáo: QA</h3>'+dirty+'</div>'
    view=presentation(legacy)
    assert 'Nội dung dễ đọc' in view['body_html'] and 'background-color' not in view['body_html']
    preview=QA/'tmp'/'report-email-preview.html';preview.parent.mkdir(exist_ok=True);preview.write_text(markup,encoding='utf-8')


def hosted_brand_keeps_documents_and_content():
    rid=make(name='QA Báo cáo tổng kết với đầy đủ nội dung triển khai',description='<p>QA Nội dung thông báo đầy đủ.</p>',
        content_requirements='<ol><li>QA Kết quả nghiên cứu</li><li>QA Tài liệu minh chứng</li></ol>')
    round=db.session.get(SubmissionRound,rid)
    attachment=QA/'tmp'/'QA-Minh-chung.txt';attachment.parent.mkdir(exist_ok=True);attachment.write_text('QA attachment',encoding='utf-8')
    messages=[]
    class SMTP:
        def starttls(self):pass
        def login(self,*args):pass
        def send_message(self,message):messages.append(message)
        def quit(self):pass
    body=notice_body(round)
    with patch.dict(os.environ,{'MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa_fake'}),patch('smtplib.SMTP',return_value=SMTP()):
        assert REAL_SEND_NOTIFICATION_EMAIL('qa@example.invalid','QA Branded report',notice_plain(body),body,[str(attachment)])
    assert len(messages)==1 and messages[0].get_content_type()=='multipart/mixed'
    parts=list(messages[0].walk())
    assert not any(part.get_content_type()=='multipart/related' or part.get_content_maintype()=='image' or part['Content-ID'] for part in parts)
    attachments=[part for part in parts if part.get_content_disposition()=='attachment']
    assert len(attachments)==1 and attachments[0].get_filename()=='QA-Minh-chung.txt'
    assert attachments[0].get_payload(decode=True)==attachment.read_bytes()
    markup=next(part.get_payload(decode=True).decode() for part in parts if part.get_content_type()=='text/html')
    for expected in (round.name,'QA Nội dung thông báo đầy đủ.','QA Kết quả nghiên cứu','QA Tài liệu minh chứng',
                     'HẠN NỘP BÁO CÁO','Đơn vị thông báo:','Hồ sơ cần nộp','Hỗ trợ:'):
        assert expected in markup,expected
    assert markup.count('src="'+mail_logo_url(os.getenv('APP_BASE_URL','http://127.0.0.1:5000'))+'"')==2
    assert 'cid:' not in markup and 'hou-logo.png' not in messages[0].as_string()


def public_brand_configuration_and_cancelled_notices():
    with patch.dict(os.environ,{'MAIL_LOGO_URL':''}):
        for local in ('http://127.0.0.1:5000','https://localhost','https://192.168.1.10','https://[::1]','https://portal.internal'):
            assert mail_logo_url(local)==DEFAULT_MAIL_LOGO_URL
        assert mail_logo_url('https://reports.hou.edu.vn')=='https://reports.hou.edu.vn/static/assets/images/logo.png'
    for invalid in ('cid:logo','data:image/png;base64,QA','http://images.hou.edu.vn/logo.png','https://localhost/logo.png','https://qa:password@images.hou.edu.vn/logo.png'):
        with patch.dict(os.environ,{'MAIL_LOGO_URL':invalid}):
            assert mail_logo_url('http://127.0.0.1:5000')==DEFAULT_MAIL_LOGO_URL
    custom='https://images.hou.edu.vn/identity/hou.png'
    rid=make()
    round=db.session.get(SubmissionRound,rid)
    body=notice_body(round)
    messages=[]
    class SMTP:
        def starttls(self):pass
        def login(self,*args):pass
        def send_message(self,message):messages.append(message)
        def quit(self):pass
    with patch.dict(os.environ,{'MAIL_LOGO_URL':custom,'MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa_fake'}),patch('smtplib.SMTP',return_value=SMTP()):
        preview=req(client(20),'GET',f'/api/submission-rounds/{rid}/email-preview');expect(preview,[200])
        assert html.fromstring(preview.data).xpath('//img/@src')==[custom,custom]
        assert REAL_SEND_NOTIFICATION_EMAIL('qa@example.invalid','QA preview',notice_plain(body),body)
        expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/state',json={'status':'cancelled','reason':'QA hủy để kiểm tra email không đính logo'}),[200])
        cancelled=OutgoingEmail.query.order_by(OutgoingEmail.id.desc()).first()
        payload=json.loads(cancelled.payload_json)
        assert REAL_SEND_NOTIFICATION_EMAIL('qa@example.invalid',cancelled.subject,payload['content'],payload['html_content'])
    for message in messages:
        assert message.get_content_type()=='multipart/alternative'
        parts=list(message.walk())
        assert not any(part.get_filename() or part['Content-ID'] for part in parts)
        markup=next(part.get_payload(decode=True).decode() for part in parts if part.get_content_type()=='text/html')
        assert html.fromstring(markup).xpath('//img/@src')==[custom,custom]
        assert 'cid:' not in markup
    assert 'QA hủy để kiểm tra' in markup


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('formatted announcements reach students and mentors',formatted_announcement),('scoped SMTP delivers only report email once',scoped_delivery),
                        ('SMTP failures retry and become visible',retry_failed_delivery),('upgrade only exact unsent legacy notices',legacy_queue_upgrade),
                        ('new attachments appear in update email',new_attachment_in_email),('read notifications persist beyond sync limit',archived_notifications),
                        ('readable text branded email and business attachment names',readable_report_design),
                        ('hosted branding preserves full content and real attachments',hosted_brand_keeps_documents_and_content),
                        ('public logo configuration and cancellation without image attachments',public_brand_configuration_and_cancelled_notices)]:case(name,fn)
    print(json.dumps({'checks':len(RESULTS),'requests':len(REQUESTS),'failures':[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']},ensure_ascii=True))
    sys.exit(0 if all(row['status']=='PASS' for row in RESULTS) else 1)
