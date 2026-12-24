from flask import Blueprint, jsonify, send_file, request, session, abort, current_app
from models import DocumentTemplate
import os
from upload_store import write_upload, stored_upload, discard_upload

documents_bp = Blueprint('documents_api', __name__, url_prefix='/api/documents')

@documents_bp.route('/templates', methods=['GET'])
def get_templates():
    """
    Get list of document templates
    ---
    tags:
      - Documents
    responses:
      200:
        description: List of templates
    """
    templates = DocumentTemplate.query.all()
    result = []
    for t in templates:
        result.append({
            'id': t.id,
            'name': t.name,
            'file_url': t.file_url,
            'type': t.type
        })
    return jsonify(result), 200

@documents_bp.route('/templates/<int:template_id>/download', methods=['GET'])
def download_template(template_id):
    """
    Download a template file
    ---
    tags:
      - Documents
    parameters:
      - in: path
        name: template_id
        type: integer
        required: true
    responses:
      200:
        description: File downloaded
      404:
        description: Template not found
    """
    template = DocumentTemplate.query.get(template_id)
    if not template:
        return jsonify({'error': 'Template not found'}), 404
    path=stored_upload(template.file_url, 'documents')
    if not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True)

@documents_bp.route('/templates/builtin/<string:kind>',methods=['GET'])
def builtin_template(kind):
    if kind not in ('outline','progress','final'):abort(404)
    from docx import Document
    from io import BytesIO
    doc=Document()
    names={'outline':'ĐỀ CƯƠNG NGHIÊN CỨU','progress':'BÁO CÁO TIẾN ĐỘ','final':'BÁO CÁO TỔNG KẾT'}
    doc.add_heading(names[kind],0)
    doc.add_paragraph('Mẫu tham khảo của hệ thống. Ưu tiên biểu mẫu và hướng dẫn chính thức do Khoa ban hành.')
    for title in ['Tên đề tài','Thông tin nhóm và giảng viên hướng dẫn','Tổng quan và vấn đề nghiên cứu','Mục tiêu và câu hỏi nghiên cứu','Phương pháp và dữ liệu','Kế hoạch / Tiến độ và kết quả','Đánh giá, giới hạn và đóng góp','Tài liệu tham khảo']:
        doc.add_heading(title,1);doc.add_paragraph('[Điền nội dung]')
    output=BytesIO();doc.save(output);output.seek(0)
    return send_file(output,as_attachment=True,download_name=f'Mau_tham_khao_{kind}.docx',mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')

@documents_bp.route('/templates',methods=['POST'])
def upload_template():
    if session.get('role') not in ('faculty','admin'):abort(403)
    from pathlib import Path
    from uuid import uuid4
    from werkzeug.utils import secure_filename
    from models import db
    file=request.files.get('file');name=str(request.form.get('name') or '').strip()
    if not file or not name:return jsonify(error='Cần tên tài liệu và tệp đính kèm.'),400
    from storage import prepare_upload
    original,safe,raw=prepare_upload(file,{'.pdf','.docx','.xlsx','.pptx'})
    folder=Path(current_app.config['UPLOAD_FOLDER'])/'documents';folder.mkdir(parents=True,exist_ok=True)
    path=folder/(uuid4().hex+Path(safe).suffix.lower())
    row=DocumentTemplate(name=name[:100],file_url='uploads/documents/'+path.name,type=request.form.get('type','guideline'))
    try:
        write_upload(path, raw)
        db.session.add(row);db.session.commit()
    except Exception:
        db.session.rollback()
        discard_upload(path)
        raise
    return jsonify(id=row.id,message='Đã thêm tài liệu do Khoa ban hành.'),201
