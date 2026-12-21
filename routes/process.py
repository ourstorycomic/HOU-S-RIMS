#routes/process.py
from flask import Blueprint, request, jsonify
from data_store import DATASETS

process_bp = Blueprint('process', __name__)

@process_bp.route("/api/clean", methods=["POST"])
def api_clean():
    data = request.get_json()
    dataset_id = data.get("dataset_id")
    
    from datasets import get_dataset, save_dataset
    record = dict(get_dataset(dataset_id))
    df = record['df'].copy()
    old_len = len(df)
    
    if data.get("drop_na"):
        df = df.dropna() # Match the selected "remove rows with missing values" operation.
    
    if data.get("drop_duplicates"):
        df = df.drop_duplicates()
        
    old_shape = [old_len, len(df.columns)]
    record['df'] = df
    save_dataset(dataset_id, record)
    new_len = len(df)
    new_shape = [new_len, len(df.columns)]
    
    return jsonify({
        "message": "Cleaned",
        "removed": old_len - new_len,
        "remaining": new_len,
        "columns": list(df.columns),
        "old_shape": old_shape,
        "new_shape": new_shape
    })
