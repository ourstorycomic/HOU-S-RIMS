# routes/analysis.py
from flask import Blueprint, request, jsonify
from data_store import DATASETS
from datasets import get_dataset
import pandas as pd

analysis_bp = Blueprint('analysis_bp', __name__)

# 1. API ĐỘ TIN CẬY (CRONBACH'S ALPHA)
@analysis_bp.route("/api/analysis/reliability", methods=["POST"])
def api_reliability():
    data = request.get_json()
    dataset_id = data.get("dataset_id")
    cols = data.get("cols", [])
    
    record = get_dataset(dataset_id)
        
    df = record['df']
    selected = data.get('cols') or ([data.get('target')] + data.get('predictors', []) if data.get('target') else [])
    if any(c not in df.columns for c in selected):
        return jsonify(error='Cột được chọn không tồn tại trong dữ liệu.'), 400
    from API.statistics import calculate_reliability
    result = calculate_reliability(df, cols)
    
    from serialization import json_safe
    return jsonify(json_safe(result)), (400 if 'error' in result else 200)

# 2. API TƯƠNG QUAN (CORRELATION)
@analysis_bp.route("/api/analysis/correlation", methods=["POST"])
def api_correlation():
    data = request.get_json()
    dataset_id = data.get("dataset_id")
    cols = data.get("cols", [])
    
    record = get_dataset(dataset_id)
        
    df = record['df']
    selected = data.get('cols') or ([data.get('target')] + data.get('predictors', []) if data.get('target') else [])
    if any(c not in df.columns for c in selected):
        return jsonify(error='Cột được chọn không tồn tại trong dữ liệu.'), 400
    from API.statistics import calculate_correlation
    result = calculate_correlation(df, cols)
    
    from serialization import json_safe
    return jsonify(json_safe(result)), (400 if 'error' in result else 200)

# 3. API HỒI QUY (REGRESSION)
@analysis_bp.route("/api/analysis/regression", methods=["POST"])
def api_regression():
    data = request.get_json()
    dataset_id = data.get("dataset_id")
    target = data.get("target")
    predictors = data.get("predictors", [])
    
    record = get_dataset(dataset_id)
        
    df = record['df']
    selected = data.get('cols') or ([data.get('target')] + data.get('predictors', []) if data.get('target') else [])
    if any(c not in df.columns for c in selected):
        return jsonify(error='Cột được chọn không tồn tại trong dữ liệu.'), 400
    from API.statistics import calculate_regression
    result = calculate_regression(df, target, predictors)
    
    from serialization import json_safe
    return jsonify(json_safe(result)), (400 if 'error' in result else 200)

@analysis_bp.route("/api/analysis/chi2", methods=["POST"])
def api_chi2():
    data = request.get_json()
    dataset_id = data.get("dataset_id")
    cols = data.get("cols", [])
    
    record = get_dataset(dataset_id)
    if len(cols) < 2:
        return jsonify({"error": "Cần ít nhất 2 cột"}), 400
        
    df = record['df']
    selected = data.get('cols') or ([data.get('target')] + data.get('predictors', []) if data.get('target') else [])
    if any(c not in df.columns for c in selected):
        return jsonify(error='Cột được chọn không tồn tại trong dữ liệu.'), 400
    from API.statistics import calculate_chi2
    result = calculate_chi2(df, cols[0], cols[1])
    from serialization import json_safe
    return jsonify(json_safe(result)), (400 if 'error' in result else 200)

@analysis_bp.route("/api/analysis/anova", methods=["POST"])
def api_anova():
    data = request.get_json()
    dataset_id = data.get("dataset_id")
    cols = data.get("cols", [])
    
    record = get_dataset(dataset_id)
    if len(cols) < 2:
        return jsonify({"error": "Cần ít nhất 2 cột (Nhóm và Giá trị)"}), 400
        
    df = record['df']
    selected = data.get('cols') or ([data.get('target')] + data.get('predictors', []) if data.get('target') else [])
    if any(c not in df.columns for c in selected):
        return jsonify(error='Cột được chọn không tồn tại trong dữ liệu.'), 400
    from API.statistics import calculate_anova
    result = calculate_anova(df, cols[0], cols[1])
    from serialization import json_safe
    return jsonify(json_safe(result)), (400 if 'error' in result else 200)

@analysis_bp.route("/api/analysis/descriptive", methods=["POST"])
def api_descriptive():
    data = request.get_json()
    dataset_id = data.get("dataset_id")
    cols = data.get("cols", [])
    
    record = get_dataset(dataset_id)
        
    df = record['df']
    selected = data.get('cols') or ([data.get('target')] + data.get('predictors', []) if data.get('target') else [])
    if any(c not in df.columns for c in selected):
        return jsonify(error='Cột được chọn không tồn tại trong dữ liệu.'), 400
    from API.statistics import calculate_descriptive_detailed
    result = calculate_descriptive_detailed(df, cols)
    from serialization import json_safe
    return jsonify(json_safe(result)), (400 if 'error' in result else 200)
