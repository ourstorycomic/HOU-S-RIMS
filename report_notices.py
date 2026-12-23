"""One formatted report announcement for the inbox, email and email preview."""
import json
import os
from html import escape
from lxml import html

from html_safety import report_text_html, safe_style
from document_names import document_filename, attachment_label

MAIL_CATEGORY = 'report_round'


def notice_body(round, title='Triển khai đợt nộp báo cáo', detail='', role='student'):
    from submission_rounds import TYPE_LABELS, DOCUMENT_KINDS
    link = '/student/submit' if role.lower() == 'student' else '/lecturer/progress'
    requirements = json.loads(round.file_requirements_json)
    documents = [doc for doc in round.documents if doc.active]
    files = ''.join(f'<li>{escape(item["label"])} ({"bắt buộc" if item["required"] else "tùy chọn"}) · '
                    f'{escape(", ".join(item["extensions"]))}' + (f' · tối đa {item["max_mb"]} MB' if item.get('max_mb') else ' · không đặt giới hạn riêng') + '</li>' for item in requirements)
    attachments = ''.join(f'<p><a class="report-round-document" href="/api/submission-rounds/documents/{doc.id}/download">'
                          f'{escape(DOCUMENT_KINDS[doc.kind])}: {escape(document_filename(doc))}</a></p>' for doc in documents)
    cancelled = round.lifecycle_status == 'cancelled'
    return f'''<div class="report-round-notice">
<h3 class="report-round-title">{escape(title)}: {escape(round.name)}</h3>
<p class="report-round-sender">{escape(round.faculty or 'Bộ phận quản lý NCKH')}</p>
{'<p><strong>Đợt đã hủy và dừng nhận bài.</strong> Sinh viên không cần tiếp tục nộp cho đợt này. Hồ sơ và lịch sử đã phát sinh vẫn được lưu để tra cứu; đợt hủy không còn là yêu cầu bắt buộc nghiệm thu.</p>' if cancelled else ''}
<p class="report-round-context"><strong>{escape(TYPE_LABELS[round.report_type])}</strong> · {len(round.targets)} đề tài · {escape(round.batch.name)} · {escape(round.batch.academic_year)}</p>
<p class="report-round-window">Nhận từ <strong>{round.opens_at:%d/%m/%Y %H:%M}</strong> đến <strong>{round.deadline:%d/%m/%Y %H:%M}</strong> (giờ Việt Nam).</p>
{f'<p><strong>Nội dung cập nhật:</strong> {escape(detail)}</p>' if detail else ''}
<h4>Thông báo triển khai</h4><div>{report_text_html(round.description)}</div>
<h4>Nội dung cần báo cáo</h4><div>{report_text_html(round.content_requirements)}</div>
<h4>Hồ sơ cần nộp</h4><ul>{files}</ul>
<p>Luồng duyệt: {'GVHD' if round.review_flow == 'mentor' else 'GVHD → Khoa'}. {'' if cancelled else 'Đợt bắt buộc để đủ điều kiện nghiệm thu.' if round.required else 'Đợt bổ sung.'}</p>
{'' if cancelled else '<p>Điều kiện vào hội đồng: bản báo cáo mới nhất ở tất cả đợt đã công bố áp dụng cho nhóm phải được GVHD và Khoa phê duyệt.</p>'}
<div class="report-round-documents"><h4>Văn bản hướng dẫn &amp; mẫu báo cáo</h4>{attachments or '<p>Thực hiện theo yêu cầu mô tả của đợt.</p>'}</div>
<p><strong>Hỗ trợ:</strong> {escape(round.contact)}</p>
<p><a class="report-round-action" href="{link}?round_id={round.id}">{'Mở đợt nộp báo cáo' if role.lower() == 'student' else 'Xem yêu cầu và hồ sơ hướng dẫn'}</a></p>
</div>'''


def notice_plain(body):
    root = html.fragment_fromstring(body, create_parent='div')
    return '\n'.join(part.strip() for part in root.itertext() if part.strip())


def formatted_presentation(root):
    """Called after the shared HTML sanitizer, before legacy reformatting."""
    from communications import plain, safe_link
    heading = root.xpath('.//*[@class="report-round-title"]')
    sender = root.xpath('.//*[@class="report-round-sender"]')
    title = plain(heading[0].text_content()) if heading else 'Đợt nộp báo cáo'
    byline = plain(sender[0].text_content()) if sender else 'Bộ phận quản lý NCKH'
    for node in heading + sender:
        node.drop_tree()
    import re
    dates = []
    context = ''
    excluded = []
    for node in root.xpath('.//p'):
        value = plain(node.text_content())
        if ('report-round-context' in node.get('class','').split() or (not context and ' đề tài · ' in value)):
            context = value; excluded.append(value)
        if value.startswith('Nhận từ '):
            dates = re.findall(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}',value)
            excluded.append(value)
    attachments, actions = [], []
    for node in list(root.xpath('.//a[@href]')):
        url = safe_link(node.get('href'))
        classes = node.get('class', '').split()
        if not url:
            node.drop_tag()
        elif 'report-round-document' in classes:
            attachments.append(dict(name=attachment_label(plain(node.text_content())), url=url)); node.drop_tree()
        elif 'report-round-action' in classes:
            actions.append(dict(label=plain(node.text_content()), url=url)); node.drop_tree()
    for node in list(root.xpath('.//*[@class="report-round-documents"]')):
        node.drop_tree()
    for node in root.iterdescendants():
        classes = node.get('class', '').split()
        style = safe_style(node.get('style', ''))
        styles = [style] if style else []
        for name in classes:
            if name in ('ql-align-center', 'ql-align-right', 'ql-align-justify'):
                styles.append('text-align:' + name.removeprefix('ql-align-'))
            elif name in ('ql-size-small', 'ql-size-large', 'ql-size-huge'):
                styles.append('font-size:' + {'ql-size-small':'.75em', 'ql-size-large':'1.5em', 'ql-size-huge':'2.5em'}[name])
            elif name in ('ql-font-serif', 'ql-font-monospace'):
                styles.append('font-family:' + ('Georgia,serif' if name == 'ql-font-serif' else 'Courier New,monospace'))
            elif name.startswith('ql-indent-') and name[10:] in '12345678' and len(name) == 11:
                styles.append(f'margin-left:{int(name[-1])*3}em')
        for key in list(node.attrib):
            if not (node.tag == 'a' and key == 'href'):
                del node.attrib[key]
        if styles:
            node.set('style', ';'.join(styles))
    body = ''.join(html.tostring(child, encoding='unicode') for child in root)
    return dict(kind='submission_round', category='Đợt nộp báo cáo', title=title, sender=byline,
                tone='attention', metadata=[], body_html=body, summary=plain(body)[:190],
                attachments=attachments, actions=actions,
                email_summary=dict(context=context, opens_at=dates[0] if dates else '', deadline=dates[-1] if dates else '',
                                   excluded=excluded, name=title.split(': ',1)[-1]))


def smtp_configured():
    return bool((os.getenv('MAIL_USERNAME') or '').strip() and (os.getenv('MAIL_PASSWORD') or '').replace(' ', '').strip())


def delivery_status(round):
    from models import OutgoingEmail
    counts = dict(pending=0, processing=0, sent=0, failed=0)
    for row in OutgoingEmail.query.filter(OutgoingEmail.payload_json.contains('"category": "report_round"')).all():
        data = json.loads(row.payload_json)
        if data.get('reference', {}).get('round_id') == round.id and row.status in counts:
            counts[row.status] += 1
    return dict(counts=counts, smtp_configured=smtp_configured())


def upgrade_pending_notices():
    """Upgrade exact legacy publication messages, without creating or resending mail."""
    from models import db, SubmissionRound, SubmissionRoundNotice, Notification, OutgoingEmail, User
    result = dict(notifications_updated=0, queued_emails_updated=0)
    for round in SubmissionRound.query.filter_by(status='published').all():
        title = 'Triển khai đợt nộp báo cáo'
        old_text = f'{title}: {round.name}. Hạn nộp: {round.deadline:%d/%m/%Y %H:%M} (giờ Việt Nam).'.strip()
        for notice in SubmissionRoundNotice.query.filter_by(round_id=round.id, event_key='publish').all():
            user = db.session.get(User, notice.user_id)
            if not user:
                continue
            link = '/student/submit' if user.role.lower() == 'student' else '/lecturer/progress'
            old_notice = f'{escape(old_text)} <a href="{link}?round_id={round.id}">Xem yêu cầu</a>'
            body = notice_body(round, role=user.role)
            for item in Notification.query.filter_by(user_id=user.id, content=old_notice).all():
                item.content = body
                result['notifications_updated'] += 1
            for mail in OutgoingEmail.query.filter_by(recipient=user.email, subject='[HOU S-RIMS] ' + title, status='pending').all():
                payload = json.loads(mail.payload_json)
                if payload.get('content') != old_text or payload.get('category') or payload.get('html_content'):
                    continue
                mail.subject = ('[HOU S-RIMS] ' + title + ': ' + round.name)[:255]
                payload.update(content=notice_plain(body), html_content=body, category=MAIL_CATEGORY,
                               reference=dict(round_id=round.id, user_id=user.id, event_key='publish'))
                mail.payload_json = json.dumps(payload, ensure_ascii=False)
                result['queued_emails_updated'] += 1
    return result
