"""Small inert rich-text format: no scripts, styles, embeds, event handlers or remote media."""
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit
import re

TAGS={'p','br','strong','b','em','i','u','s','ul','ol','li','blockquote','pre','code','div','span','h1','h2','h3','h4','h5','h6','table','thead','tbody','tr','th','td','a','small','hr','font'}
DROP={'script','style','iframe','object','embed','svg','math','template'}

def safe_style(value):
    output=[]
    for declaration in value.split(';'):
        key,separator,raw=declaration.partition(':');key=key.strip().lower();raw=raw.strip()
        if not separator or len(raw)>120:continue
        allowed=False
        if key in ('color','background-color'):
            allowed=bool(re.fullmatch(r'(?:#[0-9a-fA-F]{3,8}|rgba?\([\d\s.,%]+\)|[a-zA-Z]{1,25})',raw))
        elif key=='font-family':allowed=bool(re.fullmatch(r"[\w\s,'\"-]+",raw))
        elif key=='font-size':allowed=bool(re.fullmatch(r'\d{1,3}(?:\.\d{1,2})?(?:px|pt|em|rem|%)',raw))
        elif key=='text-align':allowed=raw in ('left','right','center','justify')
        elif key=='font-weight':allowed=raw in ('normal','bold','400','500','600','700','800','900')
        elif key=='font-style':allowed=raw in ('normal','italic')
        elif key=='text-decoration':allowed=raw in ('none','underline','line-through','underline line-through')
        if allowed:output.append(key+':'+raw)
    return ';'.join(output)

class Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.dropped=[]
    def handle_starttag(self,tag,attrs):
        if tag in DROP:
            self.dropped.append(tag);return
        if self.dropped or tag not in TAGS:return
        output=[]
        for key,value in attrs:
            value=value or ''
            if key=='class' and all(c.isalnum() or c in '_- ' for c in value):
                output.append(f'class="{escape(value,quote=True)}"')
            if key=='style':
                style=safe_style(value)
                if style:output.append(f'style="{escape(style,quote=True)}"')
            if tag=='font' and ((key=='size' and value in ('1','2','3','4','5','6','7')) or (key=='color' and safe_style('color:'+value)) or (key=='face' and safe_style('font-family:'+value))):
                output.append(f'{key}="{escape(value,quote=True)}"')
            if tag=='a' and key=='href':
                clean=''.join(c for c in value if ord(c)>32).strip()
                if '\\' in clean:continue
                try:scheme=urlsplit(clean).scheme.lower()
                except ValueError:continue
                if scheme in ('http','https','mailto') or (clean.startswith('/') and not clean.startswith('//')) or clean.startswith('#'):
                    output.append(f'href="{escape(clean,quote=True)}"')
        self.parts.append('<'+tag+(' '+' '.join(output) if output else '')+'>')
    def handle_endtag(self,tag):
        if self.dropped:
            if tag==self.dropped[-1]:self.dropped.pop()
            return
        if tag in TAGS and tag not in ('br','hr'):self.parts.append('</'+tag+'>')
    def handle_data(self,data):
        if not self.dropped:self.parts.append(escape(data))

def clean_html(value):
    if not value:return value
    cleaner=Cleaner();cleaner.feed(str(value));cleaner.close()
    return ''.join(cleaner.parts)

def rich_text(value):
    from markupsafe import Markup
    return Markup(clean_html(value) or '')

def normalize_report_contrast(value):
    """Remove copied dark-mode backgrounds while keeping readable highlights."""
    if not value or 'style=' not in value:
        return value
    from lxml import html
    from PIL import ImageColor
    root = html.fragment_fromstring(value, create_parent='div')
    changed = False
    def luminance(color):
        try:
            rgb = ImageColor.getrgb(color.strip())[:3]
        except (ValueError, TypeError):
            return None
        channels = [channel / 255 for channel in rgb]
        channels = [channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4 for channel in channels]
        return sum(weight * channel for weight, channel in zip((.2126,.7152,.0722), channels))
    def walk(node, background=1):
        nonlocal changed
        styles = dict(part.split(':', 1) for part in safe_style(node.get('style', '')).split(';') if ':' in part)
        bg = luminance(styles.get('background-color', ''))
        fg = luminance(styles.get('color', ''))
        if bg is not None:
            if bg < .18:
                styles.pop('background-color', None); changed = True
            else:
                background = bg
        if fg is not None and (max(fg,background)+.05)/(min(fg,background)+.05) < 3:
            styles.pop('color', None); changed = True
        if styles:
            node.set('style', ';'.join(f'{key}:{val}' for key,val in styles.items()))
        else:
            node.attrib.pop('style', None)
        for child in node:
            walk(child, background)
    walk(root)
    if not changed:
        return value
    return escape(root.text or '') + ''.join(html.tostring(child, encoding='unicode') for child in root)


def report_text_html(value):
    """Keep legacy plain text readable and accept only inert report formatting."""
    value = str(value or '').strip()
    if not value:
        return ''
    if not re.search(r'</?[a-z][^>]*>', value, re.I):
        return '<p>' + escape(value).replace('\n', '<br>') + '</p>'
    cleaned = normalize_report_contrast(clean_html(value))
    class TextContent(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.text = []
        def handle_data(self, data):
            self.text.append(data)
    text = TextContent()
    text.feed(cleaned)
    if not ''.join(text.text).replace('\u200b', '').strip():
        return ''
    return cleaned

def install_sanitizer():
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from models import Topic,Submission,Notification,Message,ResearchCommunityMessage,User,Batch,Achievement,Experience,Meeting,MeetingResponse,Milestone,ProgressRound,Evaluation
    from models import db
    from sqlalchemy.orm.attributes import set_committed_value
    def fields_for(obj):
        if isinstance(obj, MeetingResponse):
            return ('reason',)
        if isinstance(obj, (Topic, Batch, Achievement, Experience, Meeting, Milestone, ProgressRound)):
            return ('description',)
        if isinstance(obj, Submission):
            return ('notes', 'feedback', 'faculty_feedback')
        if isinstance(obj, (Notification, Message, ResearchCommunityMessage)):
            return ('content',)
        if isinstance(obj, User):
            return ('bio',)
        if isinstance(obj, Evaluation):
            return ('comments',)
        return ()
    @event.listens_for(db.Model,'load',propagate=True)
    def sanitize_existing(obj,context):
        # Older records are also safe on read, without changing data in read-only requests.
        for field in fields_for(obj):
            value=getattr(obj,field,None)
            if value and not (field=='feedback' and value.startswith('[')):
                set_committed_value(obj,field,clean_html(value))
        if isinstance(obj,(Message, ResearchCommunityMessage)) and obj.file_url:
            from storage import valid_media_url
            if not valid_media_url(obj.file_url):set_committed_value(obj,'file_url',None)
        if isinstance(obj,Submission) and obj.external_link:
            from storage import valid_external_link
            if not valid_external_link(obj.external_link):set_committed_value(obj,'external_link',None)
    @event.listens_for(Session,'before_flush')
    def sanitize(session,flush_context,instances):
        for obj in list(session.new)+list(session.dirty):
            fields = fields_for(obj)
            for field in fields:
                value=getattr(obj,field,None)
                # Legacy feedback can be a JSON array; sanitize its text values without corrupting JSON.
                if field=='feedback' and value and value.startswith('['):
                    import json
                    try:
                        rows=json.loads(value)
                        if isinstance(rows,list):
                            for row in rows:
                                if isinstance(row,dict):
                                    for key in ('text','content'):
                                        if key in row:row[key]=clean_html(row[key])
                            value=json.dumps(rows,ensure_ascii=False)
                        else:value=clean_html(value)
                    except ValueError:value=clean_html(value)
                else:value=clean_html(value)
                if getattr(obj,field,None)!=value:setattr(obj,field,value)
