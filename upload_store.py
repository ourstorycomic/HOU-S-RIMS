"""Private durable uploads, with a disposable local cache for document readers."""
import json
import mimetypes
import os
from pathlib import Path
import re
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

from flask import abort, current_app
from werkzeug.exceptions import ServiceUnavailable


def configure_uploads(app, serverless):
    backend = os.getenv('UPLOAD_BACKEND', 'filesystem').strip().lower()
    if backend not in ('filesystem', 'supabase'):
        raise RuntimeError('UPLOAD_BACKEND must be filesystem or supabase.')
    app.config['UPLOAD_BACKEND'] = backend
    if backend == 'supabase':
        origin = os.getenv('SUPABASE_URL', '').strip().rstrip('/')
        parsed = urlsplit(origin)
        key = (os.getenv('SUPABASE_SECRET_KEY') or os.getenv('SUPABASE_SERVICE_ROLE_KEY') or '').strip()
        bucket = os.getenv('SUPABASE_STORAGE_BUCKET', 'hou-s-rims-private').strip()
        if (parsed.scheme != 'https' or not parsed.hostname or not parsed.hostname.endswith('.supabase.co')
                or parsed.username or parsed.password or parsed.port or parsed.path or parsed.query or parsed.fragment):
            raise RuntimeError('SUPABASE_URL must be the HTTPS project origin from Supabase.')
        if len(key) < 32 or key.startswith('sb_publishable_'):
            raise RuntimeError('A server-only SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY is required.')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', bucket):
            raise RuntimeError('SUPABASE_STORAGE_BUCKET is invalid.')
        app.config.update(SUPABASE_URL=origin, SUPABASE_STORAGE_KEY=key, SUPABASE_STORAGE_BUCKET=bucket)
        # Every successful write is persisted remotely. This directory is only a cache.
        folder = os.getenv('UPLOAD_ROOT') or os.path.join(tempfile.gettempdir(), 'hou-s-rims', 'uploads')
    else:
        folder = os.getenv('UPLOAD_ROOT')
        if serverless and not folder:
            raise RuntimeError('Configure Supabase Storage or a durable UPLOAD_ROOT for serverless uploads.')
        folder = folder or os.path.join(os.getcwd(), 'uploads')
    Path(folder).mkdir(parents=True, exist_ok=True)
    app.config['UPLOAD_FOLDER'] = str(Path(folder).resolve())


def remote_uploads():
    return current_app.config.get('UPLOAD_BACKEND') == 'supabase'


def _key(path):
    root = Path(current_app.config['UPLOAD_FOLDER']).resolve()
    target = Path(path).resolve()
    if not target.is_relative_to(root) or target == root:
        raise ValueError('Đường dẫn tệp nằm ngoài kho lưu trữ.')
    return target.relative_to(root).as_posix()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(method, suffix, data=None, *, content_type=None, missing_ok=False, max_bytes=128 * 1024 * 1024):
    secret = current_app.config['SUPABASE_STORAGE_KEY']
    headers = {'apikey': secret}
    if secret.startswith('eyJ'):
        headers['Authorization'] = 'Bearer ' + secret
    if content_type:
        headers['Content-Type'] = content_type
    if method == 'POST' and not suffix.startswith(('list/', 'upload/sign/')):
        headers['x-upsert'] = 'true'
    bucket = quote(current_app.config['SUPABASE_STORAGE_BUCKET'], safe='')
    if suffix.startswith('list/'):
        endpoint = 'list/' + bucket
    elif suffix in ('move/',):
        endpoint = suffix.rstrip('/')
    elif suffix.startswith('upload/sign/'):
        endpoint = 'upload/sign/' + bucket + '/' + quote(suffix[len('upload/sign/'):], safe='/')
    elif method == 'DELETE':
        endpoint = bucket
    else:
        endpoint = bucket + '/' + quote(suffix, safe='/')
    request = Request(current_app.config['SUPABASE_URL'] + '/storage/v1/object/' + endpoint,
                      data=data, headers=headers, method=method)
    try:
        with build_opener(_NoRedirect()).open(request, timeout=25) as response:
            # Bound remote responses, including corrupt/incorrectly configured objects.
            limit = max_bytes
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ServiceUnavailable('Tệp trong kho lưu trữ vượt giới hạn xử lý.')
            return raw
    except HTTPError as error:
        status = error.code
        try:
            payload = json.loads(error.read(4096))
            not_found = str(payload.get('statusCode')) == '404'
        except (ValueError, AttributeError):
            not_found = False
        finally:
            error.close()
        if missing_ok and (status == 404 or status == 400 and not_found):
            return None
        current_app.logger.warning('Upload storage %s failed (HTTP %s)', method, status)
    except (URLError, OSError, TimeoutError):
        current_app.logger.warning('Upload storage %s could not connect', method)
    raise ServiceUnavailable('Kho tài liệu tạm thời không phản hồi. Vui lòng thử lại.') from None


def signed_upload_url(path):
    """Issue an upload-only URL for one opaque object; never expose the storage key."""
    key = _key(path)
    raw = _request('POST', 'upload/sign/' + key, b'{}', content_type='application/json', max_bytes=16384)
    try:
        from urllib.parse import urljoin
        url = urljoin(current_app.config['SUPABASE_URL'] + '/storage/v1/', json.loads(raw)['url'].lstrip('/'))
        parsed = urlsplit(url)
        expected = '/storage/v1/object/upload/sign/' + quote(current_app.config['SUPABASE_STORAGE_BUCKET'], safe='') + '/' + quote(key, safe='/')
        if (parsed.scheme != 'https' or parsed.netloc != urlsplit(current_app.config['SUPABASE_URL']).netloc
                or parsed.path != expected or not parsed.query or parsed.fragment):
            raise ValueError()
        return url
    except (ValueError, KeyError, TypeError):
        raise ServiceUnavailable('Không thể tạo đường dẫn tải tài liệu. Vui lòng thử lại.') from None


def read_staged_upload(path, size):
    key = _key(path)
    if remote_uploads():
        raw = _request('GET', key, missing_ok=True, max_bytes=size)
    else:
        try:
            with Path(path).open('rb') as stream:
                raw = stream.read(size + 1)
        except FileNotFoundError:
            raw = None
    if raw is None or len(raw) != size:
        raise ValueError('Tài liệu chưa tải xong hoặc dung lượng đã thay đổi. Vui lòng chọn lại tệp.')
    return raw


def _atomic_cache(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + __import__('uuid').uuid4().hex + '.tmp')
    try:
        temporary.write_bytes(raw)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_upload(path, raw):
    """Persist before reporting success; an unavailable store never becomes a local-only save."""
    path = Path(path)
    key = _key(path)
    _atomic_cache(path, raw)
    if remote_uploads():
        try:
            _request('POST', key, raw, content_type=mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
        except Exception:
            # Never serve an uncommitted local copy after a failed remote write.
            path.unlink(missing_ok=True)
            raise
    return path


def hydrate_upload(path, *, refresh=False):
    """Rebuild cache after a cold start. Authorization belongs to the calling route."""
    path = Path(path)
    key = _key(path)
    if remote_uploads() and (refresh or not path.is_file()):
        raw = _request('GET', key, missing_ok=True)
        if raw is None:
            path.unlink(missing_ok=True)
        else:
            _atomic_cache(path, raw)
    return path


def delete_upload(path):
    path = Path(path)
    key = _key(path)
    if remote_uploads():
        _request('DELETE', '', json.dumps({'prefixes': [key]}).encode(), content_type='application/json', missing_ok=True)
    path.unlink(missing_ok=True)


def move_upload(source, destination):
    """Promote a private object without retransmitting its bytes through the app."""
    source=Path(source);destination=Path(destination)
    source_key=_key(source);destination_key=_key(destination)
    if remote_uploads():
        payload=dict(bucketId=current_app.config['SUPABASE_STORAGE_BUCKET'],sourceKey=source_key,destinationKey=destination_key)
        _request('POST','move/',json.dumps(payload).encode(),content_type='application/json')
        source.unlink(missing_ok=True)
    else:
        destination.parent.mkdir(parents=True,exist_ok=True)
        source.rename(destination)


def discard_upload(path):
    """Rollback cleanup must preserve the original exception and database rollback."""
    try:
        delete_upload(path)
    except (OSError, ServiceUnavailable):
        current_app.logger.warning('Could not clean up an uncommitted upload')


def stored_upload(value, namespace=None):
    """Resolve new portable references and legacy Windows/Linux upload paths."""
    root = Path(current_app.config['UPLOAD_FOLDER']).resolve()
    text = str(value).replace('\\', '/')
    path = Path(value).resolve()
    if path.is_relative_to(root):
        return hydrate_upload(path)
    # Keep bundled legacy documents readable without exposing arbitrary remote keys.
    if path.is_file() and not text.startswith(('uploads/', 'static/uploads/')):
        return path
    if '/uploads/' in text:
        text = text.split('/uploads/', 1)[1]
    elif text.startswith('uploads/'):
        text = text[len('uploads/'):]
    elif namespace and '/' not in text:
        text = namespace + '/' + text
    elif Path(text).is_absolute() or ':' in text:
        abort(404)
    candidate = (root / text).resolve()
    if not candidate.is_relative_to(root) or candidate == root:
        abort(404)
    return hydrate_upload(candidate)


def list_uploads(prefix=''):
    """List exact file keys in one namespace; used by dataset expiry/deletion."""
    root = Path(current_app.config['UPLOAD_FOLDER']).resolve()
    folder = (root / prefix).resolve()
    if not folder.is_relative_to(root):
        raise ValueError('Đường dẫn tệp nằm ngoài kho lưu trữ.')
    names = {p.relative_to(root).as_posix() for p in folder.glob('*') if p.is_file()}
    if remote_uploads():
        offset = 0
        while True:
            raw = _request('POST', 'list/', json.dumps({'prefix': prefix, 'limit': 1000, 'offset': offset,
                           'sortBy': {'column': 'name', 'order': 'asc'}}).encode(), content_type='application/json')
            try:
                rows = json.loads(raw)
                if not isinstance(rows, list):
                    raise ValueError()
                for row in rows:
                    name = row['name']
                    if not isinstance(name, str) or '/' in name or '\\' in name or name in ('.', '..'):
                        raise ValueError()
                    if row.get('id'):
                        names.add((prefix.rstrip('/') + '/' if prefix else '') + name)
            except (ValueError, KeyError, TypeError):
                raise ServiceUnavailable('Không thể đọc danh sách tài liệu trong kho lưu trữ.') from None
            if len(rows) < 1000:
                break
            offset += len(rows)
    return [root / name for name in sorted(names)]
