"""Responsive HOU email with a public logo URL, never an image attachment."""
import ipaddress
import os
from html import escape
from urllib.parse import urlsplit
from lxml import html
from document_names import attachment_label, readable_filename


DEFAULT_MAIL_LOGO_URL = 'https://cdn.jsdelivr.net/npm/vnlogos@0.10.0/logos/brands/hou.png'


def public_https_url(value):
    """Validate configuration only; rendering an email never fetches an image."""
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or '').lower().rstrip('.')
        if (parsed.scheme != 'https' or not host or parsed.username or parsed.password
                or parsed.fragment or any(char.isspace() for char in value)
                or host == 'localhost' or host.endswith(('.localhost', '.local', '.internal', '.test', '.invalid'))):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return '.' in host
    except ValueError:
        return False


def mail_logo_url(base_url):
    configured = os.getenv('MAIL_LOGO_URL', '').strip()
    if configured and public_https_url(configured):
        return configured
    # A deployed system can serve its own unchanged logo; localhost cannot be
    # reached by Gmail's image proxy or by other recipients.
    if public_https_url(base_url) and not urlsplit(base_url).query:
        return base_url.rstrip('/') + '/static/assets/images/logo.png'
    return DEFAULT_MAIL_LOGO_URL


def render_email(view, base_url, attachment_paths=None, *, brand_image_url=None):
    from communications import plain
    absolute = lambda url: base_url + url if url.startswith('/') else url
    brand_image_url = brand_image_url or mail_logo_url(base_url)
    summary = view.get('email_summary') or {}
    root = html.fragment_fromstring(view['body_html'], create_parent='div')
    for node in list(root.xpath('.//p')):
        if plain(node.text_content()) in summary.get('excluded', []):
            node.drop_tree()
    for link in root.xpath('.//a[@href]'):
        link.set('href', absolute(link.get('href')))
    styles = {
        'p':'margin:0 0 14px;line-height:1.75;', 'div':'margin:0;line-height:1.75;',
        'h1':'font-size:26px;line-height:1.35;margin:26px 0 12px;color:#143c73;',
        'h2':'font-size:23px;line-height:1.4;margin:26px 0 12px;color:#143c73;',
        'h3':'font-size:20px;line-height:1.4;margin:26px 0 12px;color:#143c73;',
        'h4':'font-size:17px;line-height:1.45;margin:26px 0 10px;color:#143c73;',
        'h5':'font-size:16px;line-height:1.45;margin:24px 0 10px;color:#143c73;',
        'h6':'font-size:16px;line-height:1.45;margin:24px 0 10px;color:#143c73;',
        'ul':'padding-left:22px;margin:8px 0 20px;', 'ol':'padding-left:22px;margin:8px 0 20px;',
        'li':'padding:3px 0;line-height:1.7;',
        'table':'width:100%;border-collapse:collapse;margin:16px 0;',
        'td':'padding:10px;border:1px solid #dce6f3;text-align:left;vertical-align:top;',
        'th':'padding:10px;border:1px solid #dce6f3;text-align:left;background:#f0f6ff;',
        'a':'color:#1559c9;text-decoration:underline;',
        'blockquote':'border-left:3px solid #38bdf8;margin:16px 0;padding:4px 16px;color:#475569;',
        'pre':'white-space:pre-wrap;background:#f1f5f9;padding:14px;border-radius:6px;font-size:14px;'
    }
    for node in root.iterdescendants():
        if node.tag in styles:
            node.set('style', styles[node.tag] + node.get('style', ''))
    body = ''.join(html.tostring(child, encoding='unicode') for child in root)
    facts = ''.join(f'<tr><td style="padding:10px 14px;color:#64748b;width:40%;font-size:14px;">{escape(item["label"])}</td>'
                    f'<td style="padding:10px 14px;font-size:15px;font-weight:600;">{escape(item["value"])}</td></tr>' for item in view['metadata'])
    if facts:
        body = '<table role="presentation" width="100%" style="background:#f0f6ff;border:1px solid #dce6f3;border-radius:8px;margin:0 0 24px;">'+facts+'</table>'+body
    deadline = summary.get('deadline', '')
    deadline_box = ''
    if deadline:
        date, _, time = deadline.partition(' ')
        deadline_box = f'''<tr><td class="email-pad" style="padding:26px 32px 0;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eff6ff;border:1px solid #d5e6ff;border-left:4px solid #1570ef;border-radius:8px;">
<tr><td style="padding:18px 20px;"><div style="font-size:11px;font-weight:700;letter-spacing:1.1px;color:#486580;">HẠN NỘP BÁO CÁO</div>
<div style="font-size:27px;font-weight:700;line-height:1.4;color:#103b75;margin:5px 0;">{escape(date)} <span style="font-size:19px;white-space:nowrap;">· {escape(time)}</span></div>
<div style="font-size:13px;line-height:1.6;color:#526a85;">Giờ Việt Nam · Nhận từ {escape(summary.get('opens_at',''))}</div></td></tr></table></td></tr>'''
    documents = []
    for item in view['attachments']:
        name = attachment_label(item['name'])
        extension = name.rsplit('.',1)[-1].upper() if '.' in name else 'TỆP'
        documents.append(f'''<tr><td style="padding:14px 0;border-bottom:1px solid #e7edf5;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="52" valign="top"><div style="background:#eaf2ff;border:1px solid #d6e6ff;border-radius:6px;padding:12px 3px;text-align:center;color:#1559c9;font-size:11px;font-weight:700;">{escape(extension[:5])}</div></td>
<td style="padding:0 0 0 14px;vertical-align:middle;"><div style="font-size:14px;font-weight:600;line-height:1.6;color:#203653;overflow-wrap:anywhere;word-break:break-word;">{escape(name)}</div>
<a href="{escape(absolute(item['url']),quote=True)}" style="display:inline-block;margin-top:5px;color:#1559c9;font-size:13px;font-weight:600;text-decoration:none;">Tải tài liệu &#8594;</a></td></tr></table></td></tr>''')
    paths = attachment_paths if isinstance(attachment_paths, list) else [attachment_paths] if attachment_paths else []
    for path in paths:
        documents.append(f'<tr><td style="padding:12px 0;font-size:14px;border-bottom:1px solid #e7edf5;">{escape(readable_filename(path))} <span style="color:#64748b;">· đính kèm trong email</span></td></tr>')
    attachments = ''
    if documents:
        attachments = '<h3 style="font-size:17px;color:#143c73;margin:28px 0 4px;">Tài liệu &amp; biểu mẫu</h3><table role="presentation" width="100%" cellpadding="0" cellspacing="0">'+''.join(documents)+'</table><p style="font-size:12px;line-height:1.6;color:#64748b;margin:12px 0 0;">Đăng nhập tài khoản HOU S-RIMS để tải tài liệu thuộc phạm vi của bạn.</p>'
    action = ''
    if view['actions']:
        link = view['actions'][0]
        action = f'''<table role="presentation" cellpadding="0" cellspacing="0" style="margin:28px 0 8px;"><tr><td bgcolor="#1559c9" style="border-radius:7px;">
<a class="email-cta" href="{escape(absolute(link['url']),quote=True)}" style="display:inline-block;padding:15px 24px;color:#ffffff;background:#1559c9;border:1px solid #1559c9;border-radius:7px;font-size:15px;font-weight:700;line-height:1.4;text-decoration:none;">{escape(link['label'])} &#8594;</a></td></tr></table>'''
    title = summary.get('name') or view['title']
    subtitle = summary.get('context') or view['sender']
    preheader = f'{title} · Hạn nộp {deadline}' if deadline else view['summary'][:140]
    return f'''<!doctype html><html lang="vi"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"><title>{escape(view['title'])}</title>
<style>body{{margin:0!important;padding:0!important}}@media only screen and (max-width:600px){{.email-outer{{padding:12px 8px!important}}.email-pad{{padding-left:20px!important;padding-right:20px!important}}.email-hero-title{{font-size:25px!important}}.email-watermark{{display:none!important;width:0!important}}.email-brand-subtitle{{font-size:11px!important}}.email-cta{{display:block!important;text-align:center!important}}}}</style></head>
<body style="margin:0;background:#edf2f8;color:#26364b;font-family:Arial,Helvetica,sans-serif;">
<div style="display:none;max-height:0;max-width:0;overflow:hidden;font-size:1px;line-height:1px;color:#edf2f8;">{escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#edf2f8"><tr><td class="email-outer" align="center" style="padding:32px 16px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;max-width:640px;background:#ffffff;border:1px solid #dce6f3;border-radius:12px;overflow:hidden;">
<tr><td class="email-pad" bgcolor="#103d78" style="padding:24px 32px 28px;background:#103d78;background-image:linear-gradient(115deg,#10366d,#075c99);border-bottom:5px solid #37c8eb;border-radius:11px 11px 0 0;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="62" valign="middle"><img src="{escape(brand_image_url,quote=True)}" width="48" alt="Biểu trưng Trường Đại học Mở Hà Nội" style="display:block;width:48px;height:auto;border:0;"></td>
<td valign="middle"><div style="font-size:15px;font-weight:700;line-height:1.6;letter-spacing:.2px;color:#ffffff;">TRƯỜNG ĐẠI HỌC MỞ HÀ NỘI</div><div class="email-brand-subtitle" style="font-size:12px;line-height:1.7;color:#d9f3ff;">HANOI OPEN UNIVERSITY · HOU S-RIMS</div></td>
</tr></table>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:22px;"><tr><td valign="middle" style="color:#ffffff;overflow-wrap:anywhere;">
<div style="font-size:11px;font-weight:700;letter-spacing:1.2px;color:#c6f0ff;text-transform:uppercase;">{escape(view['category'])}</div>
<h1 class="email-hero-title" style="font-size:29px;line-height:1.35;font-weight:700;color:#ffffff;margin:9px 0 12px;">{escape(title)}</h1>
<p style="font-size:13px;line-height:1.75;color:#edf8ff;margin:0;">{escape(subtitle)}</p>
<p style="font-size:12px;line-height:1.7;color:#d9f3ff;margin:12px 0 0;">Đơn vị thông báo: <strong style="color:#ffffff;">{escape(view['sender'])}</strong></p>
</td><td class="email-watermark" width="155" align="right" valign="middle" style="width:155px;padding-left:12px;">
<img src="{escape(brand_image_url,quote=True)}" width="142" alt="" role="presentation" style="display:block;width:142px;max-width:100%;height:auto;opacity:.22;border:0;">
</td></tr></table></td></tr>
{deadline_box}
<tr><td class="email-pad" style="padding:24px 32px 30px;font-size:16px;line-height:1.75;color:#26364b;overflow-wrap:anywhere;">{body}{attachments}{action}</td></tr>
<tr><td class="email-pad" bgcolor="#10243e" style="padding:26px 32px;border-top:4px solid #31c5ef;border-radius:0 0 11px 11px;">
<div style="font-size:17px;font-weight:700;color:#ffffff;">HOU S-RIMS</div><p style="font-size:12px;line-height:1.8;color:#bdcddd;margin:8px 0 14px;">Hệ thống quản lý nghiên cứu khoa học sinh viên<br>Trường Đại học Mở Hà Nội</p>
<div style="height:1px;background:#33465d;line-height:1px;font-size:1px;">&nbsp;</div>
<p style="font-size:11px;line-height:1.8;color:#9eb4cb;margin:14px 0 0;">Email thông báo tự động từ HOU S-RIMS. Đăng nhập hệ thống để xem trạng thái và hồ sơ mới nhất.<br><a href="{escape(base_url,quote=True)}" style="color:#7dd3fc;text-decoration:none;">Mở hệ thống HOU S-RIMS &#8594;</a></p></td></tr>
</table></td></tr></table></body></html>'''
