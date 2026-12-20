"""Persistent per-user dataset snapshots shared by clean, plot, statistics and exports."""
import io
import json
import time
from pathlib import Path
from flask import abort, current_app, session
import pandas as pd
from data_store import DATASETS

def dataset_path(dataset_id):
    if not isinstance(dataset_id, str) or Path(dataset_id).name != dataset_id or '/' in dataset_id or '\\' in dataset_id or '..' in dataset_id:
        abort(400, description='Mã dữ liệu không hợp lệ.')
    return Path(current_app.config['UPLOAD_FOLDER']).resolve() / dataset_id

def save_dataset(dataset_id, record):
    path = dataset_path(dataset_id)
    record.setdefault('owner_id', session.get('user_id'))
    record.setdefault('created_at', time.time())
    record['version'] = int(record.get('version', 0)) + 1
    from uuid import uuid4
    import os
    temporary=str(path)+'.'+uuid4().hex+'.tmp'
    record['df'].to_json(temporary, orient='table', date_format='iso', force_ascii=False)
    os.replace(temporary,str(path)+'.snapshot.json')
    metadata = {k:v for k,v in record.items() if k not in ('df','meta')}
    if record.get('meta'):
        metadata['spss_metadata']={key:getattr(record['meta'],key,{}) for key in ('column_names_to_labels','variable_value_labels')}
    temporary=str(path)+'.'+uuid4().hex+'.tmp'
    Path(temporary).write_text(json.dumps(metadata,ensure_ascii=False),encoding='utf-8')
    os.replace(temporary,str(path)+'.meta.json')
    DATASETS[dataset_id] = record

def get_dataset(dataset_id):
    path = dataset_path(dataset_id)
    record = DATASETS.get(dataset_id)
    meta = Path(str(path)+'.meta.json')
    disk_meta = json.loads(meta.read_text(encoding='utf-8')) if meta.exists() else None
    if disk_meta and disk_meta.get('owner_id') not in (None,session.get('user_id')):
        abort(403, description='Bạn không có quyền truy cập bộ dữ liệu này.')
    if record is not None and disk_meta and disk_meta.get('version') != record.get('version'):
        record=None
    if record is None:
        snapshot = Path(str(path)+'.snapshot.json')
        if not meta.exists() or not snapshot.exists():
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
