"""Communication behavior regressions on synthetic SQLite and a fake SMTP adapter."""
from audit_system import *
from communications import presentation,email_document,notification_record
from audit_runtime import REAL_SEND_NOTIFICATION_EMAIL
from unittest.mock import patch
import subprocess,html as html_module

LEGACY_BATCH='''<h5>Kế hoạch đợt NCKH</h5><table><tr><th>Loại hình</th><th>Năm học</th><th>Ngày bắt đầu</th><th>Hạn cuối nộp</th></tr><tr><td>NCKH Standard</td><td>2026-2027</td><td>29/10/2026</td><td>29/10/2027</td></tr></table><div><strong>Mô tả chi tiết:</strong><br><p>Chuẩn bị đề cương và thống nhất phương pháp nghiên cứu.</p></div>|||ke_hoach_nghien_cuu_co_ten_rat_dai.docx'''
SAMPLES=[
    ('batch',LEGACY_BATCH),
    ('invitation','<p>Nguyễn Hà Phương mời bạn tham gia nhóm NCKH.</p><a href="/student#s-register">Xem lời mời</a>'),
    ('mentor_accepted','<p>Giảng viên đã đồng ý hướng dẫn đề tài nghiên cứu của nhóm.</p>'),
    ('faculty_pending','<p>Đề tài đang chờ Khoa phê duyệt chính thức.</p>'),
    ('approved','<p>Khoa đã phê duyệt đề cương mới nhất.</p>'),
    ('revision','<p>GVHD yêu cầu chỉnh sửa báo cáo tiến độ.</p><p>Lý do: Cần bổ sung kết quả thực nghiệm.</p>'),
    ('submission','<p>Bài nộp mới từ nhóm: nhóm vừa nộp báo cáo tổng kết.</p>'),
    ('meeting','<p>Lịch hẹn với giảng viên đã được xác nhận.</p>'),
    ('progress_round','<p>Khoa mở đợt báo cáo tiến độ. Hạn nộp: 30/12/2026.</p>'),
    ('reminder','<p>Nhắc việc: Sắp đến hạn nộp báo cáo tiến độ.</p>'),
    ('council','<p>Hội đồng #1 tổ chức nghiệm thu đề tài vào 30/12/2026.</p>'),
    ('council_minutes','<p>Biên bản hội đồng đã được cập nhật.</p><a href="/static/uploads/councils/minutes/qa.pdf">Biên bản.pdf</a>'),
    ('result','<p>Kết quả nghiệm thu của nhóm đã được công bố. Điểm: 8/10.</p>'),
    ('mentor_change','<p>Khoa điều chuyển giảng viên hướng dẫn đề tài của nhóm.</p>'),
    ('member_declined','<p>Sinh viên Lê Thị Lan đã từ chối lời mời tham gia nhóm NCKH.</p>'),
    ('meeting','<p>Giảng viên từ chối lịch hẹn ngày 30/12/2026.</p>'),
    ('revision','<p>Khoa đã phê duyệt đề cương. Kết quả: KHOA YÊU CẦU HOÀN THIỆN.</p>'),
]

def unread_first():
    Notification.query.filter_by(user_id=1).delete();db.session.commit()
    for i in range(40):db.session.add(Notification(user_id=1,content=f'QA chưa đọc {i}',is_read=False,created_at=datetime(2020,1,1)+timedelta(minutes=i)))
    for i in range(35):db.session.add(Notification(user_id=1,content=f'QA đã đọc {i}',is_read=True,created_at=datetime(2026,1,1)+timedelta(minutes=i)))
    db.session.commit()
    data=req(client(1),'GET','/api/notifications').json
    assert len(data)==75 and all(not item['is_read'] for item in data[:40])
    assert all(item['is_read'] for item in data[40:])
    sync=req(client(1),'GET','/api/notifications/sync');expect(sync,[200])
    assert sync.json['unread_notifs_count']==40 and len(sync.json['notifications'])==30
    assert all(not item['is_read'] for item in sync.json['notifications'])
    expect(req(client(1),'PATCH',f"/api/notifications/{data[0]['id']}/read"),[200])
    sync=req(client(1),'GET','/api/notifications/sync');assert sync.json['unread_notifs_count']==39

def legacy_metadata():
    view=presentation(LEGACY_BATCH)
    values={item['label']:item['value'] for item in view['metadata']}
    assert values=={'Năm học':'2026-2027','Ngày bắt đầu':'29/10/2026','Hạn nộp':'29/10/2027'},values
    assert 'Chuẩn bị đề cương' in view['body_html']
    assert 'Standard' not in view['body_html'] and 'LOẠI HÌNH' not in view['body_html']
    assert len(view['attachments'])==1 and '.docx' in view['attachments'][0]['url']
    empty=presentation('<h5>Đợt NCKH</h5><p>Chưa công bố lịch.</p>')
    assert not empty['metadata'],'Unpublished dates/year must not be invented'
    named=presentation('<h5>Đợt 2 NCKH Sinh viên</h5><div>NCKH Standard · 2026-2027 · 20/12/2026 · 20/01/2027</div><p>Hướng dẫn nộp hồ sơ.</p>')
    assert 'Đợt 2 NCKH Sinh viên' in named['title'] and any(item['label']=='Năm học' for item in named['metadata'])

def private_order():
    db.session.add_all([Message(sender_id=2,receiver_id=1,content='QA unread older',is_read=False),Message(sender_id=3,receiver_id=1,content='QA read newer',is_read=True)])
    db.session.commit()
    r=req(client(1),'GET','/api/chat/private/conversations');expect(r,[200]);assert r.json[0]['id']==2 and r.json[0]['unread_count']==1
    expect(req(client(1),'GET','/api/chat/private/2/messages'),[200])
    r=req(client(1),'GET','/api/chat/private/conversations');assert r.json[0]['id']==3 and all(row.get('unread_count',0)==0 for row in r.json)

def group_receipts():
    Message.query.filter_by(group_id=1).delete();db.session.commit()
    db.session.add(Message(sender_id=10,group_id=1,content='QA unread group message'));db.session.commit()
    def unread(uid):
        r=req(client(uid),'GET','/api/notifications/sync');expect(r,[200]);return next(row for row in r.json['chat_groups'] if row['id']==1)['unread_count']
    assert unread(1)==1 and unread(2)==1
    expect(req(client(1),'GET','/api/chat/1/messages'),[200])
    assert unread(1)==0 and unread(2)==1
    r=req(client(3),'GET','/api/profile/1');expect(r,[200]);assert 'chat_group_reads' not in r.json['settings']

def smtp_preview():
    messages=[]
    class SMTP:
        def starttls(self):pass
        def login(self,*args):pass
        def send_message(self,message):messages.append(message)
        def quit(self):pass
    with patch.dict(os.environ,{'MAIL_USERNAME':'qa@example.invalid','MAIL_PASSWORD':'qa_fake'}),patch('smtplib.SMTP',return_value=SMTP()):
        assert REAL_SEND_NOTIFICATION_EMAIL('receiver@example.invalid','[HOU S-RIMS] Kế hoạch đợt NCKH','QA plain',LEGACY_BATCH)
    message=messages[0];parts=list(message.walk());assert any(part.get_content_type()=='text/plain' for part in parts)
    body=next(part.get_payload(decode=True).decode('utf-8') for part in parts if part.get_content_type()=='text/html')
    assert 'max-width:640px' in body and 'viewport' in body and 'Chuẩn bị đề cương' in body and '<i ' not in body
    assert 'NCKH Standard' not in body and '29/10/2027' in body

def render_inbox():
    record={'id':1,'content':LEGACY_BATCH,'is_read':False,'created_at':'29/10/2026 12:57','created_at_iso':'2026-10-29T05:57:00+00:00','presentation':presentation(LEGACY_BATCH)}
    script=r'''const vm=require('vm'),fs=require('fs');const list={innerHTML:''};const ctx={console,document:{getElementById(id){return id==='notifDropdownList'?list:null},querySelectorAll(){return []}},Map,URL};ctx.window=ctx;vm.createContext(ctx);vm.runInContext(fs.readFileSync('static/assets/js/safe_ui.js','utf8'),ctx);vm.runInContext(fs.readFileSync('static/assets/js/notifications.js','utf8'),ctx);const rows=JSON.parse(fs.readFileSync(0,'utf8'));ctx.Communications.update({notifications:rows});process.stdout.write(JSON.stringify({list:list.innerHTML,detail:ctx.Communications.detail(1,'',true,'')}));'''
    rows=[dict(record,id=2,is_read=True),record]
    process=subprocess.run(['node','-e',script],cwd=ROOT,input=json.dumps(rows),capture_output=True,text=True,encoding='utf-8')
    assert process.returncode==0,process.stderr
    output=json.loads(process.stdout);assert output['list'].index('data-notif-id="1"')<output['list'].index('data-notif-id="2"')
    assert output['detail'].count('class="notice-body"')==1 and '<i ' not in output['detail']
    assert 'ke_hoach_nghien_cuu_co_ten_rat_dai.docx' in output['detail'] and 'NCKH Standard' not in output['detail']

def assert_marker_hidden():
    view=presentation('<p>Nhắc việc: sắp đến hạn báo cáo.</p><span class="reminder-tag">[MILESTONE_REMINDER_1]</span>')
    assert 'MILESTONE_REMINDER' not in view['body_html'] and 'MILESTONE_REMINDER' not in view['summary']

def main():
    with app.app_context():
        db.create_all()
        case('notifications:unread older items first and total counts beyond page limit',unread_first)
        case('notifications:legacy dates descriptions and full attachments preserved',legacy_metadata)
        for kind,content in SAMPLES:
            def check(k=kind,c=content):
                view=presentation(c);assert view['kind']==k,(k,view['kind']);assert view['title'] and view['body_html']
                preview=email_document('[HOU S-RIMS] '+view['title'],'QA body',c)
                assert '<i ' not in preview and '<script' not in preview and 'viewport' in preview
            case('presentation:type '+kind,check)
        case('chat:unread conversations ahead of newer read conversations',private_order)
        case('chat:group read positions independent per member',group_receipts)
        case('mail:actual SMTP adapter builds readable HTML and plain MIME parts',smtp_preview)
        case('ui:shared inbox rendering sorts unread and keeps single scroll body',render_inbox)
        case('presentation:internal reminder markers stay hidden',lambda:assert_marker_hidden())
        output={'summary':dict(Counter(row['status'] for row in RESULTS)),'cases':RESULTS}
        (QA/'communications-results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps({'summary':output['summary'],'failures':[row for row in RESULTS if row['status']=='FAIL']},ensure_ascii=False,indent=2))
        return int(any(row['status']=='FAIL' for row in RESULTS))

if __name__=='__main__':raise SystemExit(main())
