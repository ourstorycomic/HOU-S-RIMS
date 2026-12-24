from upload_store import write_upload, discard_upload
# routes/upload.py
from flask import Blueprint, request, jsonify, current_app
import os
import uuid
from werkzeug.utils import secure_filename
import pandas as pd
import pyreadstat
from data_store import DATASETS

upload_bp = Blueprint('upload', __name__)

@upload_bp.route("/api/upload", methods=["POST"])
def api_upload():
    if 'file' not in request.files:
        return jsonify({"error": "Không có file"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "Tên file rỗng"}), 400

    save_path = None
    new_name = None
    try:
        from storage import prepare_upload
        filename,safe_name,raw = prepare_upload(file,{'.csv','.xlsx','.sav'})
        ext = os.path.splitext(safe_name)[1].lower()
        
        # Tạo tên file ngẫu nhiên để tránh trùng
        new_name = f"{uuid.uuid4().hex}{ext}"
        save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], new_name)
        
        from pathlib import Path
        write_upload(save_path, raw)
        
        # Đọc thử để lấy danh sách cột gửi về cho Frontend
        cols = []
        try:
            if ext == '.csv':
                df = pd.read_csv(save_path)
            elif ext == '.sav':
                df, meta = pyreadstat.read_sav(save_path)
            else:
                df = pd.read_excel(save_path, engine='openpyxl')
        except (ValueError,UnicodeError,pd.errors.ParserError,pd.errors.EmptyDataError,pyreadstat.ReadstatError) as error:
            raise ValueError('Không thể đọc tệp dữ liệu. Hãy kiểm tra định dạng và nội dung tệp.') from error
        if df.empty or len(df.columns)==0:
            raise ValueError('Tệp dữ liệu phải có tên cột và ít nhất một dòng dữ liệu.')
        
        # Store in memory for cleaning/analysis
        DATASETS[new_name] = {'df': df, 'filename': filename}
        if ext == '.sav' and 'meta' in locals():
            DATASETS[new_name]['meta'] = meta
        from datasets import save_dataset
        save_dataset(new_name, DATASETS[new_name])
        
        cols = df.columns.tolist()

        return jsonify({
            "message": "Upload thành công",
            "dataset_id": new_name,
            "original_filename": filename,
            "columns": cols,
            "row_count": len(df),
            "col_count": len(df.columns)
        })

    except Exception as e:
        if new_name:
            from datasets import delete_dataset_files
            delete_dataset_files(new_name)
        elif save_path:
            from pathlib import Path
            for suffix in ('','.snapshot.json','.meta.json'):
                discard_upload(save_path+suffix)
        from api_errors import classify_error
        classify_error(e)
        return jsonify({"error": str(e)}), 500
