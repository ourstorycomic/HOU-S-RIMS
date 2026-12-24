"""Uploads use opaque names and are served through authenticated routes."""
from pathlib import Path
from uuid import uuid4
from flask import abort,request,session,jsonify
from werkzeug.utils import secure_filename
import os
import io
import zipfile
from xml.etree import ElementTree
from upload_store import write_upload


def prepare_upload(file, allowed_extensions):
    """Check the actual container before writing an uploaded document or attachment."""
    from flask import current_app
    original = str(file.filename or '').replace('\\','/').rsplit('/',1)[-1]
    if not original or len(original)>255 or any(ord(character)<32 for character in original):
        raise ValueError('Tên tệp phải từ 1 đến 255 ký tự và không chứa ký tự điều khiển.')
    extension = Path(original).suffix.lower()
    if extension not in allowed_extensions:
        raise ValueError('Định dạng tệp không được hỗ trợ.')
    limit = current_app.config.get('MAX_CONTENT_LENGTH') or 50*1024*1024
    raw = file.read(limit+1)
    if not raw:
        raise ValueError('Tệp tải lên đang rỗng.')
    if len(raw)>limit:
        raise ValueError('Tệp tải lên vượt giới hạn dung lượng của hệ thống.')
    try:
        if extension == '.pdf':
            from pypdf import PdfReader
            from profile_evidence import inert_pdf
            reader = PdfReader(io.BytesIO(raw),strict=True)
            if reader.is_encrypted or not reader.pages:
                raise ValueError('PDF bị khóa hoặc không có trang.')
            inert_pdf(reader)
        elif extension in ('.docx','.xlsx','.pptx','.zip'):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                if extension != '.zip':
                    member = {'.docx':'word/document.xml','.xlsx':'xl/workbook.xml','.pptx':'ppt/presentation.xml'}[extension]
                    for name in ('[Content_Types].xml',member):
                        info = archive.getinfo(name)
                        if info.file_size>limit:
                            raise ValueError('Nội dung tài liệu vượt giới hạn dung lượng.')
                        ElementTree.fromstring(archive.read(name))
        elif extension in ('.png','.jpg','.jpeg','.webp','.gif'):
            from PIL import Image
            with Image.open(io.BytesIO(raw)) as image:
                expected = {'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.webp':'WEBP','.gif':'GIF'}[extension]
                if image.format != expected or image.width*image.height>16_000_000:
                    raise ValueError('Định dạng ảnh hoặc kích thước ảnh không hợp lệ.')
                image.verify()
        elif extension in ('.doc','.xls','.ppt'):
            if (not raw.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1') or len(raw)<512
                    or raw[28:30] != b'\xfe\xff' or int.from_bytes(raw[30:32],'little') not in (9,12)):
                raise ValueError('Tài liệu Office không có cấu trúc hợp lệ.')
        elif extension == '.rar' and not raw.startswith((b'Rar!\x1a\x07\x00',b'Rar!\x1a\x07\x01\x00')):
            raise ValueError('Tệp nén RAR không hợp lệ.')
        elif extension == '.7z' and not raw.startswith(b'7z\xbc\xaf\x27\x1c'):
            raise ValueError('Tệp nén 7Z không hợp lệ.')
        elif extension == '.txt':
            encoding = 'utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
            if '\x00' in raw.decode(encoding):
                raise ValueError('Tệp văn bản chứa ký tự không hợp lệ.')
        elif extension == '.mp4' and raw[4:8] != b'ftyp':
            raise ValueError('Tệp video MP4 không hợp lệ.')
        elif extension == '.webm' and not raw.startswith(b'\x1aE\xdf\xa3'):
            raise ValueError('Tệp video WEBM không hợp lệ.')
        elif extension == '.ogg' and not raw.startswith(b'OggS'):
            raise ValueError('Tệp âm thanh OGG không hợp lệ.')
    except (OSError,ValueError,KeyError,ElementTree.ParseError,zipfile.BadZipFile) as error:
        raise ValueError('Nội dung tệp không khớp định dạng, bị hỏng hoặc không thể đọc.') from error
    except Exception as error:
        raise ValueError('Không thể đọc nội dung tệp tải lên.') from error
    safe_name = secure_filename(original)
    if Path(safe_name).suffix.lower() != extension:
        safe_name = 'tai_lieu'+extension
    if len(safe_name)>150:
        safe_name = safe_name[:150-len(extension)]+extension
    return original,safe_name,raw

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
    original,name,raw=prepare_upload(file,CHAT_EXTENSIONS)
    target=Path(folder);target.mkdir(parents=True,exist_ok=True)
    saved=f'{session["user_id"]}_{uuid4().hex}_{name[:150]}'
    write_upload(target/saved, raw)
    return jsonify(file_url=f'/static/uploads/chat/{saved}',file_name=original),200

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
        file_name=file_name.replace('\\','/').rsplit('/',1)[-1]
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
