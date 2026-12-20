"""Uploads use opaque names and are served through authenticated routes."""
from pathlib import Path
from uuid import uuid4
from flask import abort,request,session,jsonify
from werkzeug.utils import secure_filename
import os

def upload_directory(namespace):
    from flask import current_app
    path=Path(current_app.config['UPLOAD_FOLDER'])/namespace
    path.mkdir(parents=True,exist_ok=True)
    return path

CHAT_EXTENSIONS={'.pdf','.docx','.xlsx','.pptx','.txt','.zip','.jpg','.jpeg','.png','.webp','.gif','.mp4','.webm','.ogg'}

def valid_external_link(value):
    from urllib.parse import urlsplit
    if not value:return True
    if not isinstance(value,str) or len(value)>500 or any(ord(c)<33 or c in '\\<>\"\'' for c in value):return False
    try:parsed=urlsplit(value)
    except ValueError:return False
    return parsed.scheme in ('https','http') and bool(parsed.netloc)
def chat_upload(folder):
    file=request.files.get('file')
    if not file or not file.filename:abort(400,description='Chọn tệp đính kèm.')
    name=secure_filename(file.filename)
    if Path(name).suffix.lower() not in CHAT_EXTENSIONS:abort(400,description='Định dạng tệp không được hỗ trợ.')
    target=Path(folder);target.mkdir(parents=True,exist_ok=True)
    saved=f'{session["user_id"]}_{uuid4().hex}_{name[:150]}'
    file.save(target/saved)
    return jsonify(file_url=f'/static/uploads/chat/{saved}',file_name=name),200

def valid_media_url(value):
    from urllib.parse import urlsplit
    if not value:return True
    if not isinstance(value,str) or len(value)>255:return False
    if any(c in value for c in ('"',"'",'<','>','\\','\r','\n')):return False
    try: parsed=urlsplit(value)
    except ValueError:return False
    if value.startswith('/static/uploads/chat/'):
        from posixpath import normpath
        return normpath(parsed.path).startswith('/static/uploads/chat/') and '%' not in parsed.path
    return parsed.scheme=='https' and bool(parsed.netloc)


def chat_payload(data):
    """Validate user messages; invitation metadata is created by group workflows."""
    if not isinstance(data,dict):raise ValueError('Nội dung tin nhắn không hợp lệ.')
    content=data.get('content')
    kind=data.get('message_type','text')
    if not isinstance(content,str) or len(content)>10000:
        raise ValueError('Tin nhắn tối đa 10.000 ký tự.')
    if kind not in ('text','image','video','file','sticker'):
        raise ValueError('Loại tin nhắn không hợp lệ.')
    file_url=data.get('file_url')
    if not valid_media_url(file_url) or (kind!='text' and not file_url) or (not content.strip() and not file_url):
        raise ValueError('Nhập tin nhắn hoặc chọn tệp đính kèm hợp lệ.')
    if file_url and file_url.startswith('/static/uploads/chat/'):
        name=Path(file_url).name
        if not name.startswith(str(session['user_id'])+'_'):
            raise ValueError('Tệp đính kèm phải do bạn tải lên.')
    file_name=data.get('file_name')
    if file_name is not None:
        if not isinstance(file_name,str) or len(file_name)>255:raise ValueError('Tên tệp tối đa 255 ký tự.')
        file_name=secure_filename(file_name)
    return dict(content=content,message_type=kind,file_url=file_url,file_name=file_name)

def avatar_png(data):
    """Decode and re-encode actual pixels; reject disguised files and excessive images."""
    from PIL import Image,UnidentifiedImageError
    from io import BytesIO
    if len(data)>5*1024*1024:raise ValueError('Ảnh tối đa 5 MB.')
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in ('PNG','JPEG','WEBP') or image.width*image.height>16_000_000:
                raise ValueError('Ảnh không hợp lệ hoặc quá lớn.')
            image.load();image=image.convert('RGBA');image.thumbnail((1024,1024))
            output=BytesIO();image.save(output,format='PNG');return output.getvalue()
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError):
        raise ValueError('Tệp không chứa ảnh PNG/JPEG/WEBP hợp lệ.')
