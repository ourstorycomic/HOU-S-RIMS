"""Shared meeting feedback and private, optional attachments."""
from uuid import uuid4

from flask import abort, request, session

from models import db, MeetingAttachment

EXTENSIONS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.txt',
              '.zip', '.png', '.jpg', '.jpeg', '.webp'}
MAX_FILES = 5
# Keep multipart requests small enough for the deployed function gateway as well as Flask.
MAX_FILE_BYTES = 3 * 1024 * 1024
MAX_TOTAL_BYTES = 3 * 1024 * 1024


def can_view(meeting):
    from security import role, topic_access
    return meeting and (role() in ('faculty', 'admin') or meeting.organizer_id == session.get('user_id')
                        or topic_access(meeting.topic))


def prepare_files():
    from storage import prepare_upload
    files = [file for file in request.files.getlist('files') if file.filename]
    if len(files) > MAX_FILES:
        raise ValueError('Chỉ được đính kèm tối đa 5 tệp.')
    prepared = []
    total = 0
    for file in files:
        # Bound the read before running the format validator.
        from werkzeug.datastructures import FileStorage
        from io import BytesIO
        raw = file.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError('Mỗi tệp đính kèm tối đa 3 MB.')
        original, safe_name, raw = prepare_upload(
            FileStorage(stream=BytesIO(raw), filename=file.filename), EXTENSIONS)
        total += len(raw)
        if total > MAX_TOTAL_BYTES:
            raise ValueError('Tổng dung lượng tệp đính kèm tối đa 3 MB.')
        prepared.append((original, safe_name, raw))
    return prepared


def save_files(meeting, prepared, written, response=None):
    from storage import upload_directory
    from upload_store import write_upload
    for original, safe_name, raw in prepared:
        storage_name = f'{uuid4().hex}_{safe_name}'
        path = upload_directory('meetings') / storage_name
        # Include the current path in cleanup even if remote persistence fails.
        written.append(path)
        write_upload(path, raw)
        db.session.add(MeetingAttachment(meeting_id=meeting.id,
            response_id=response.id if response else None, storage_name=storage_name,
            file_name=original, size=len(raw)))


def discard_files(written):
    from upload_store import discard_upload
    for path in written:
        discard_upload(path)


def file_data(file):
    return dict(id=file.id, name=file.file_name, size=file.size,
                url=f'/api/calendar/attachments/{file.id}/download')


def feedback_data(meeting):
    from html_safety import clean_html
    return dict(
        attachments=[file_data(file) for file in meeting.attachments if file.response_id is None],
        responses=[dict(id=row.id, status=row.status, reason=clean_html(row.reason or ''),
                        actor_name=row.actor.full_name if row.actor else 'Người dùng',
                        created_at=row.created_at.isoformat() + 'Z',
                        attachments=[file_data(file) for file in meeting.attachments if file.response_id == row.id])
                   for row in meeting.responses])


def download_attachment(file_id):
    from flask import send_file
    from storage import upload_directory
    from upload_store import hydrate_upload
    file = db.session.get(MeetingAttachment, file_id)
    if not file:
        abort(404)
    if not can_view(file.meeting):
        abort(403)
    path = hydrate_upload(upload_directory('meetings') / file.storage_name)
    if not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True, download_name=file.file_name)
