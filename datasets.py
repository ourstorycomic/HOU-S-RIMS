"""Persistent per-user dataset snapshots shared by clean, plot, statistics and exports."""
import io
import json
import time
import os
from uuid import uuid4
from pathlib import Path
from flask import abort, current_app, session
import pandas as pd
from data_store import DATASETS
from upload_store import remote_uploads, write_upload, hydrate_upload, delete_upload, discard_upload, list_uploads

def dataset_path(dataset_id):
    if not isinstance(dataset_id, str) or Path(dataset_id).name != dataset_id or '/' in dataset_id or '\\' in dataset_id or '..' in dataset_id:
        abort(400, description='Mã dữ liệu không hợp lệ.')
    return Path(current_app.config['UPLOAD_FOLDER']).resolve() / dataset_id

def save_dataset(dataset_id, record):
    path = dataset_path(dataset_id)
    published=dict(record)
    published.setdefault('owner_id', session.get('user_id'))
    published.setdefault('created_at', time.time())
    published['version'] = int(record.get('version', 0)) + 1
    published['revision'] = uuid4().hex
    published['snapshot_name'] = path.name+'.'+published['revision']+'.snapshot.json'
    snapshot=path.parent/published['snapshot_name']
    snapshot_temp=Path(str(snapshot)+'.tmp')
    metadata_temp=Path(str(path)+'.'+published['revision']+'.meta.tmp')
    metadata = {k:v for k,v in published.items() if k not in ('df','meta')}
    if record.get('meta'):
        metadata['spss_metadata']={key:getattr(record['meta'],key,{}) for key in ('column_names_to_labels','variable_value_labels')}
    committed=False
    try:
        published['df'].to_json(snapshot_temp,orient='table',date_format='iso',force_ascii=False)
        metadata_temp.write_text(json.dumps(metadata,ensure_ascii=False),encoding='utf8')
        os.replace(snapshot_temp,snapshot)
        if remote_uploads():
            write_upload(snapshot, snapshot.read_bytes())
            # Publish the immutable snapshot first; metadata is its commit pointer.
            write_upload(Path(str(path)+'.meta.json'), metadata_temp.read_bytes())
        # The atomic metadata replacement publishes one immutable snapshot.
        os.replace(metadata_temp,str(path)+'.meta.json')
        committed=True
    finally:
        snapshot_temp.unlink(missing_ok=True)
        metadata_temp.unlink(missing_ok=True)
        if not committed:discard_upload(snapshot)
    record.update(published)
    DATASETS[dataset_id] = published


def snapshot_path(path,metadata):
    name=metadata.get('snapshot_name')
    if not name:return Path(str(path)+'.snapshot.json')
    if not isinstance(name,str) or Path(name).name!=name or not name.startswith(path.name+'.') or not name.endswith('.snapshot.json'):
        abort(400,description='Thông tin phiên bản dữ liệu không hợp lệ.')
    return path.parent/name

def get_dataset(dataset_id):
    path = dataset_path(dataset_id)
    record = DATASETS.get(dataset_id)
    meta = Path(str(path)+'.meta.json')
    if remote_uploads():
        hydrate_upload(meta, refresh=True)
    disk_meta = json.loads(meta.read_text(encoding='utf-8')) if meta.exists() else None
    if disk_meta is None and record is not None and 'version' in record:
        DATASETS.pop(dataset_id,None)
        abort(404,description='Dữ liệu đã hết hạn hoặc đã được xóa.')
    if disk_meta and disk_meta.get('owner_id') not in (None,session.get('user_id')):
        abort(403, description='Bạn không có quyền truy cập bộ dữ liệu này.')
    snapshot=snapshot_path(path,disk_meta) if disk_meta else None
    if snapshot is not None and remote_uploads():
        hydrate_upload(snapshot)
    if disk_meta and not snapshot.exists():
        DATASETS.pop(dataset_id,None)
        abort(404,description='Không tìm thấy phiên bản dữ liệu đã lưu.')
    if record is not None and disk_meta and (disk_meta.get('version') != record.get('version') or disk_meta.get('revision') != record.get('revision')):
        record=None
    if record is None:
        if not meta.exists() or snapshot is None or not snapshot.exists():
            abort(404, description='Không tìm thấy dữ liệu. Vui lòng tải tệp lên lại.')
        record = disk_meta
        record['df'] = pd.read_json(snapshot, orient='table')
        if record.get('spss_metadata'):
            from types import SimpleNamespace
            record['meta']=SimpleNamespace(**record['spss_metadata'])
    if record.get('owner_id') is not None and record['owner_id'] != session.get('user_id'):
        abort(403, description='Bạn không có quyền truy cập bộ dữ liệu này.')
    # Bound the memory cache. Persisted snapshots are loaded again when needed.
    if len(DATASETS) > 32:
        DATASETS.pop(next(iter(DATASETS)))
    DATASETS[dataset_id] = record
    return record


def delete_dataset_files(dataset_id):
    path=dataset_path(dataset_id)
    candidates=list_uploads() if remote_uploads() else path.parent.iterdir()
    for candidate in candidates:
        if candidate.name==path.name or candidate.name.startswith(path.name+'.') and candidate.name.endswith(('.snapshot.json','.meta.json','.tmp')):
            delete_upload(candidate)
    DATASETS.pop(dataset_id,None)


def cleanup_datasets(max_age=30*86400,now=None):
    from werkzeug.exceptions import HTTPException
    now=time.time() if now is None else now
    root=Path(current_app.config['UPLOAD_FOLDER']).resolve()
    references=set();protected=set();removed=0
    stored = list_uploads() if remote_uploads() else None
    metadata_files = [path for path in stored if path.name.endswith('.meta.json')] if stored is not None else root.glob('*.meta.json')
    for metadata in metadata_files:
        name=metadata.name.removesuffix('.meta.json')
        try:
            hydrate_upload(metadata, refresh=remote_uploads())
            info=json.loads(metadata.read_text(encoding='utf8'))
            if not isinstance(info,dict):raise ValueError('Invalid dataset metadata')
            path=dataset_path(name)
            if now-float(info.get('created_at',now))>=max_age:
                delete_dataset_files(name);removed+=1
            else:
                references.add(snapshot_path(path,info))
        except (ValueError,TypeError,OSError,HTTPException):
            protected.add(name)
            current_app.logger.exception('Dataset cleanup failed')
    # Keep prior versions briefly for readers already using the previous metadata.
    for snapshot in root.glob('*.snapshot.json'):
        if snapshot not in references and not any(snapshot.name.startswith(name+'.') for name in protected) and now-snapshot.stat().st_mtime>3600:
            delete_upload(snapshot)
    return removed
