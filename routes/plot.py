# routes/plot.py
from flask import Blueprint, request, jsonify
from API.main import plot_multiple
import pandas as pd
import os

plot_bp = Blueprint('plot', __name__)

@plot_bp.route("/api/plot", methods=["POST"])
def api_plot():
    try:
        data = request.get_json()
        dataset_id = data.get('dataset_id')
        plots_req = data.get('plots', [])

        if not dataset_id:
            return jsonify({"error": "Thiếu dataset_id"}), 400

        from datasets import get_dataset
        df = get_dataset(dataset_id)['df']

        # Gọi hàm vẽ
        images = plot_multiple(df, plots_req)
        return jsonify({"images": images})

    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        print(f"Lỗi API Plot: {e}")
        return jsonify({"error": str(e)}), 500
