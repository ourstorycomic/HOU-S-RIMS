# routes/assistant.py
from flask import Blueprint, request, jsonify
import os, pandas as pd, re

def generate_insights(*args, **kwargs):
    """Load the provider when needed while keeping the route's test seam stable."""
    from API.InsightEngine import generate_insights as generate
    return generate(*args, **kwargs)

assistant_bp = Blueprint('assistant', __name__)

@assistant_bp.route("/api/assistant", methods=["POST"])
def api_assistant():
    """Endpoint xử lý hỗ trợ phân tích thông minh."""
    try:
        data = request.get_json()
        cols = data.get("cols", [])
        if not cols and data.get("selected_col"): cols = [data.get("selected_col")]
        
        # Đọc dữ liệu nhanh và tạo tóm tắt chi tiết cho AI
        stats = ""
        dataset_id = data.get("dataset_id")
        if dataset_id:
            from datasets import get_dataset
            df = get_dataset(dataset_id)['df']
            # Tóm tắt các cột quan trọng (tối đa 5 cột)
            target_cols = cols if cols else df.columns[:5]
            for c in target_cols[:5]:
                if c in df.columns:
                    counts = df[c].value_counts().head(5)
                    total = len(df)
                    stats += f"\n- Biến '{c}': " + ", ".join([f"{k} (n={v}, {v/total*100:.1f}%)" for k,v in counts.items()])

        # Gọi logic xử lý với Prompt giàu ngữ cảnh
        base_prompt = data.get('prompt','')
        if not isinstance(base_prompt,str) or not base_prompt.strip() or len(base_prompt)>10000:
            return jsonify(error='Nhập câu hỏi từ 1 đến 10.000 ký tự.'),400
        full_prompt = f"{base_prompt}\n\nDỮ LIỆU THỐNG KÊ CHI TIẾT:\n{stats}\n\n(Yêu cầu: Phân tích sâu sắc, dùng văn phong NCKH chuẩn mực)"
        reply = generate_insights("Bạn là một Chuyên gia phân tích dữ liệu cao cấp. Hãy đưa ra các nhận xét chuyên môn, logic và thực tiễn.", full_prompt, data.get("model"))
        if not reply or reply.startswith(('Lỗi','⚠️')):
            return jsonify(error='Dịch vụ phân tích AI chưa sẵn sàng. Vui lòng thử lại sau.'),503
        
        # Tách gợi ý câu hỏi liên quan
        suggestions = []
        if "///" in reply:
            parts = reply.split("///")
            reply = parts[0].strip()
            if len(parts) > 1:
                suggestions = [s.strip() for s in re.split(r'[|\n]', parts[1]) if s.strip()]

        return jsonify({"reply": reply, "suggestions": suggestions})
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        return jsonify({"reply": f"Lỗi hệ thống: {str(e)}", "suggestions": []})
