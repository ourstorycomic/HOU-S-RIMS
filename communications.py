"""Shared, accessible presentation for existing notifications and outbound mail."""
from datetime import timezone,timedelta
from html import escape
from pathlib import PurePosixPath
import re,unicodedata,os
from urllib.parse import urlsplit,quote
from lxml import html,etree
from html_safety import clean_html

DECORATION=re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\ufe0f\u200d]')
def words(value):
    return re.sub(r'\s+',' ',DECORATION.sub('',str(value or ''))).strip()

def plain(value):
    try:return words(' '.join(html.fragment_fromstring(str(value or ''),create_parent='div').itertext()))
    except (etree.ParserError,ValueError):return words(value)

def norm(value):
    return ''.join(c for c in unicodedata.normalize('NFD',words(value).lower().replace('đ','d')) if unicodedata.category(c)!='Mn')

def safe_link(value):
    value=str(value or '').strip()
    if not value or any(c in value for c in ('"',"'",'<','>','\\','\n','\r')):return ''
    try:parts=urlsplit(value)
    except ValueError:return ''
    return value if (value.startswith('/') and not value.startswith('//')) or (parts.scheme in ('https','http') and parts.netloc) else ''

def classify(text):
    t=norm(text)
    if any(s in t for s in ('ke hoach dot','nckh standard','loai hinh','mo dot nckh')):return ('batch','Kế hoạch NCKH','Kế hoạch nghiên cứu khoa học','Bộ phận quản lý NCKH','neutral')
    if 'bien ban' in t:return ('council_minutes','Hội đồng','Biên bản nghiệm thu đã được cập nhật','Bộ phận quản lý NCKH','neutral')
    if 'quyet dinh thanh lap' in t:return ('council_decision','Hội đồng','Quyết định thành lập hội đồng','Bộ phận quản lý NCKH','neutral')
    if 'ket qua nghiem thu' in t or ('ket qua:' in t and 'hoi dong' in t):return ('result','Kết quả','Kết quả nghiệm thu đề tài','Bộ phận quản lý NCKH','neutral')
    if any(s in t for s in ('dieu chuyen','doi giang vien','phan cong huong dan')):return ('mentor_change','Hướng dẫn','Cập nhật giảng viên hướng dẫn','Bộ phận quản lý NCKH','neutral')
    if any(s in t for s in ('sap den han','nhac han','nhac viec','han nop con','sap dien ra')):return ('reminder','Nhắc việc','Nhắc lịch và thời hạn','Hệ thống HOU S-RIMS','attention')
    if 'tu choi' in t and any(s in t for s in ('tham gia nhom','loi moi','thanh vien')):return ('member_declined','Nhóm nghiên cứu','Thành viên từ chối tham gia nhóm','Nhóm nghiên cứu','attention')
    if any(s in t for s in ('da chap nhan tham gia','da dong y tham gia nhom')):return ('member_accepted','Nhóm nghiên cứu','Cập nhật xác nhận thành viên','Nhóm nghiên cứu','positive')
    if 'moi' in t and any(s in t for s in ('tham gia nhom','vao nhom')):return ('invitation','Nhóm nghiên cứu','Lời mời tham gia nhóm nghiên cứu','Nhóm nghiên cứu','attention')
    if 'tu choi' in t and 'thanh vien' in t:return ('member_declined','Nhóm nghiên cứu','Thành viên từ chối tham gia nhóm','Nhóm nghiên cứu','attention')
    if any(s in t for s in ('chap nhan tham gia','dong y tham gia nhom','tat ca cac thanh vien')):return ('member_accepted','Nhóm nghiên cứu','Cập nhật xác nhận thành viên','Nhóm nghiên cứu','positive')
    if 'lich hen' in t or 'lich bao cao' in t or 'cuoc hop' in t:
        title='Lịch làm việc đã bị hủy' if 'huy' in t else 'Lịch hẹn chưa được chấp thuận' if 'tu choi' in t else 'Cập nhật lịch làm việc'
        return ('meeting','Lịch làm việc',title,'Hệ thống HOU S-RIMS','neutral')
    if 'dot bao cao tien do' in t:return ('progress_round','Tiến độ nghiên cứu','Đợt báo cáo tiến độ','Bộ phận quản lý NCKH','attention')
    if 'vua nop' in t or 'bai nop moi' in t:return ('submission','Hồ sơ nghiên cứu','Có tài liệu mới cần xem xét','Nhóm nghiên cứu','attention')
    document='đề cương' if 'de cuong' in t else 'báo cáo tiến độ' if 'bao cao tien do' in t else 'báo cáo tổng kết' if 'tong ket' in t else 'hồ sơ'
    if any(s in t for s in ('chinh sua','yeu cau sua','yeu cau hoan thien','bo sung ho so','revision_required')):
        sender='Bộ phận quản lý NCKH' if 'khoa' in t else 'Giảng viên hướng dẫn'
        return ('revision','Cần chỉnh sửa',f'Yêu cầu chỉnh sửa {document}',sender,'attention')
    if 'tu choi' in t or 'khong phe duyet' in t:return ('declined','Kết quả xét duyệt','Hồ sơ chưa được chấp thuận','Bộ phận quản lý NCKH' if 'khoa' in t else 'Giảng viên hướng dẫn','attention')
    if 'cho khoa' in t:return ('faculty_pending','Xét duyệt','Hồ sơ đang chờ Khoa phê duyệt','Giảng viên hướng dẫn','neutral')
    if 'dong y huong dan' in t:return ('mentor_accepted','Hướng dẫn','Giảng viên đã đồng ý hướng dẫn','Giảng viên hướng dẫn','positive')
    if any(s in t for s in ('da duyet','phe duyet','approved')):return ('approved','Kết quả xét duyệt',f'Đã phê duyệt {document}','Bộ phận quản lý NCKH' if 'khoa' in t else 'Giảng viên hướng dẫn','positive')
    if 'hoi dong' in t or 'nghiem thu' in t:return ('council','Hội đồng','Lịch và thông tin hội đồng','Bộ phận quản lý NCKH','neutral')
    if 'lich hen' in t or 'lich bao cao' in t or 'cuoc hop' in t:return ('meeting','Lịch làm việc','Cập nhật lịch làm việc','Hệ thống HOU S-RIMS','neutral')
    if any(s in t for s in ('ke hoach','nckh standard','loai hinh','mo dot','dot nckh','dot nghien cuu')):return ('batch','Kế hoạch NCKH','Kế hoạch nghiên cứu khoa học','Bộ phận quản lý NCKH','neutral')
    return ('general','Thông báo','Thông tin nghiên cứu khoa học','Hệ thống HOU S-RIMS','neutral')

def presentation(content,created_at=None,subject=None):
    pieces=str(content or '').split('|||')
    source=clean_html(pieces[0]) or ''
    root=html.fragment_fromstring(source or '<p></p>',create_parent='div')
    if root.xpath('.//div[contains(concat(" ",normalize-space(@class)," ")," report-round-notice ")]'):
        from report_notices import formatted_presentation
        return formatted_presentation(root)
    text=plain(source)
    kind,category,title,sender,tone=classify((subject or '')+' '+text)
    metadata=[];actions=[];attachments=[]
    for node in list(root.iterdescendants()):
        if node.tag=='i' or 'reminder-tag' in node.get('class','').split():node.drop_tree();continue
        for key in list(node.attrib):
            if not (node.tag=='a' and key=='href'):del node.attrib[key]
        if node.text:node.text=DECORATION.sub('',node.text)
        if node.tail:node.tail=DECORATION.sub('',node.tail)
        if node.tag=='a':
            url=safe_link(node.get('href'));label=words(node.text_content())
            if not url:node.drop_tag();continue
            is_file=bool(re.search(r'\.(pdf|docx?|xlsx?|pptx?|png|jpe?g|zip)(?:\?|$)',url,re.I)) or '/download/' in url
            if is_file:attachments.append(dict(name=label or PurePosixPath(urlsplit(url).path).name,url=url))
            else:actions.append(dict(label=label or 'Xem chi tiết',url=url))
            node.drop_tree()
    if kind=='batch':
        headings=root.xpath('.//h1|.//h2|.//h3|.//h4|.//h5|.//h6')
        if headings:
            batch_name=words(headings[0].text_content())
            if norm(batch_name) not in ('dot nckh','ke hoach dot nckh','thong bao ke hoach dot nghien cuu khoa hoc','ke hoach nghien cuu khoa hoc') and not norm(batch_name).startswith(('he thong','hou s-rims')):
                title='Kế hoạch: '+batch_name
                metadata.append(dict(label='Đợt NCKH',value=batch_name))
        table_metadata=[]
        for table in list(root.xpath('.//table')):
            rows=table.xpath('.//tr')
            if len(rows)>=2:
                labels=rows[0].xpath('./th|./td');values=rows[1].xpath('./td')
                mapping={'nam hoc':'Năm học','ngay bat dau':'Ngày bắt đầu','han cuoi nop':'Hạn nộp','han nop':'Hạn nộp','ngay ket thuc':'Ngày kết thúc'}
                for label,value in zip(labels,values):
                    key=mapping.get(norm(label.text_content()))
                    if key:table_metadata.append(dict(label=key,value=words(value.text_content())))
                if table_metadata:table.drop_tree()
        metadata.extend(table_metadata)
        if not table_metadata:
            year=re.search(r'\b20\d{2}\s*[-–]\s*20\d{2}\b',text)
            dates=re.findall(r'\b\d{2}/\d{2}/\d{4}\b',text)
            if year:metadata.append(dict(label='Năm học',value=re.sub(r'\s*[-–]\s*','–',year[0])))
            for label,value in zip(('Ngày bắt đầu','Hạn nộp'),dates[:2]):metadata.append(dict(label=label,value=value))
        # Keep the actual description rather than rebuilding a second copy of its header.
        markers=root.xpath('.//*[self::strong or self::b][contains(translate(text(),"M","m"),"mô tả chi tiết")]')
        if markers:
            container=markers[0].getparent();markers[0].drop_tree()
            root=html.fragment_fromstring(''.join(html.tostring(child,encoding='unicode') for child in container) or escape(container.text_content()),create_parent='div')
        else:
            for node in list(root.xpath('.//h1|.//h2|.//h3|.//h4|.//h5|.//h6')):
                if 'ke hoach' in norm(node.text_content()) or len(node.text_content())<160:node.drop_tree()
            for node in list(root.xpath('.//div')):
                value=words(node.text_content())
                if re.search(r'20\d{2}\s*[-–]\s*20\d{2}',value) and len(value)<130 and not node.xpath('.//p'):node.drop_tree()
    if subject:
        title=words(re.sub(r'^\[HOU[^\]]*\]\s*','',subject,flags=re.I)) or title
        for node in list(root.xpath('.//h1|.//h2|.//h3|.//p')):
            value=norm(node.text_content())
            if value in (norm(title),'tran trong,','tran trong','he thong hou s-rims','hou s-rims') or value.startswith('he thong quan ly nckh') or value.startswith('khoa cong nghe thong tin - truong'):node.drop_tree()
    for filename in pieces[1:]:
        filename=filename.strip()
        if filename and '/' not in filename and '\\' not in filename:
            attachments.append(dict(name=filename,url='/static/uploads/batches/'+quote(filename,safe='')))
    body=''.join(html.tostring(child,encoding='unicode') for child in root)
    if root.text and root.text.strip():body='<p>'+escape(root.text.strip())+'</p>'+body
    if not body.strip():body='<p>Thông tin đã được cập nhật. Vui lòng mở mục liên quan để xem chi tiết.</p>'
    snippet=plain(body)
    return dict(kind=kind,category=category,title=title,sender=sender,tone=tone,metadata=metadata,
        body_html=body,summary=snippet[:190],attachments=attachments,actions=actions[:3])

def notification_record(notification):
    timestamp=notification.created_at
    local=timestamp.replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=7))) if timestamp else None
    return dict(id=notification.id,content=notification.content,is_read=bool(notification.is_read),
        created_at=local.strftime('%d/%m/%Y %H:%M') if local else '',
        created_at_iso=timestamp.replace(tzinfo=timezone.utc).isoformat() if timestamp else '',
        presentation=presentation(notification.content))

def email_document(subject,content,html_content=None,attachment_paths=None):
    source=html_content or ''.join('<p>'+escape(line)+'</p>' for line in str(content or '').splitlines() if line.strip())
    view=presentation(source,subject=subject)
    base=os.getenv('APP_BASE_URL','http://127.0.0.1:5000').rstrip('/')
    def absolute(url):return base+url if url.startswith('/') else url
    root=html.fragment_fromstring(view['body_html'],create_parent='div')
    for link in root.xpath('.//a[@href]'):link.set('href',absolute(link.get('href')))
    # Inline formatting is intentionally simple for Gmail and small screens.
    styles={'p':'margin:0 0 16px;line-height:1.7;','div':'margin:0 0 12px;line-height:1.7;',
            'table':'width:100%;border-collapse:collapse;margin:16px 0;',
            'td':'padding:10px;border:1px solid #e2e8f0;text-align:left;vertical-align:top;',
            'th':'padding:10px;border:1px solid #e2e8f0;text-align:left;background:#f8fafc;',
            'h1':'font-size:20px;line-height:1.4;margin:24px 0 12px;',
            'h2':'font-size:18px;line-height:1.4;margin:24px 0 12px;',
            'h3':'font-size:16px;line-height:1.4;margin:20px 0 12px;'}
    for node in root.iterdescendants():
        if node.tag in styles:node.set('style',styles[node.tag]+node.get('style',''))
    body=''.join(html.tostring(child,encoding='unicode') for child in root)
    details=''.join(f'<tr><td style="padding:8px 12px;color:#64748b;width:40%;">{escape(item["label"])}</td><td style="padding:8px 12px;font-weight:600;">{escape(item["value"])}</td></tr>' for item in view['metadata'])
    if details:body='<table style="width:100%;background:#f8fafc;margin:0 0 24px;border-radius:8px;">'+details+'</table>'+body
    links=view['attachments']
    files=attachment_paths if isinstance(attachment_paths,list) else [attachment_paths] if attachment_paths else []
    names=[PurePosixPath(str(path).replace('\\','/')).name for path in files]
    attachments=''.join(f'<li style="padding:6px 0;"><a href="{escape(absolute(item["url"]),quote=True)}" style="color:#1d4ed8;">{escape(item["name"])}</a></li>' for item in links)
    attachments+=''.join('<li style="padding:6px 0;">'+escape(name)+'</li>' for name in names)
    if attachments:body+='<h3 style="font-size:15px;margin:28px 0 8px;">Tài liệu đính kèm</h3><ul style="padding-left:20px;">'+attachments+'</ul>'
    action=''
    if view['actions']:
        link=view['actions'][0]
        action=f'<p style="margin:28px 0 8px;"><a href="{escape(absolute(link["url"]),quote=True)}" style="display:inline-block;padding:12px 20px;background:#1d4ed8;color:#fff;text-decoration:none;border-radius:6px;font-weight:600;">{escape(link["label"])}</a></p>'
    return f'''<!doctype html><html lang="vi"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0;background:#f1f5f9;color:#1e293b;font-family:Arial,Helvetica,sans-serif;"><div style="display:none;max-height:0;overflow:hidden;">{escape(view['summary'][:140])}</div><table role="presentation" style="width:100%;border-collapse:collapse;"><tr><td style="padding:24px 12px;"><table role="presentation" style="width:100%;max-width:640px;margin:auto;background:#fff;border:1px solid #e2e8f0;border-radius:12px;"><tr><td style="padding:24px 28px;border-bottom:1px solid #e2e8f0;color:#475569;font-size:13px;letter-spacing:.4px;">HOU S-RIMS <span style="color:#94a3b8;">/</span> {escape(view['category'])}</td></tr><tr><td style="padding:28px;font-size:15px;line-height:1.7;overflow-wrap:anywhere;"><h1 style="font-size:23px;line-height:1.4;margin:0 0 24px;color:#0f172a;">{escape(view['title'])}</h1>{body}{action}</td></tr><tr><td style="padding:20px 28px;border-top:1px solid #e2e8f0;color:#64748b;font-size:12px;line-height:1.6;">Thông báo từ hệ thống quản lý nghiên cứu khoa học sinh viên HOU S-RIMS.<br>Đăng nhập hệ thống để xem trạng thái và hồ sơ mới nhất.</td></tr></table></td></tr></table></body></html>'''
