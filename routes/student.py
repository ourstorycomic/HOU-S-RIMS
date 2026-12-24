# routes/student.py
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, User

student_bp = Blueprint('student_api', __name__)

@student_bp.route('/api/students/profile', methods=['GET', 'PUT'])
@jwt_required()
def student_profile():
    # Lấy username từ token (đã được xác thực)
    current_username = get_jwt_identity()
    user = User.query.filter_by(username=current_username).first()

    if not user:
        return jsonify({"msg": "Người dùng không tồn tại"}), 404

    if request.method == 'GET':
        return jsonify(user.to_dict()), 200

    if request.method == 'PUT':
        data = request.get_json()
        if not data:
            return jsonify({"msg": "Thiếu dữ liệu (Body)"}), 400

        # Cập nhật thông tin nếu có truyền lên
        if 'bio' in data:
            user.bio = data['bio']
        if 'phone' in data:
            user.phone = (data['phone'] or '').strip()

        db.session.commit()

        return jsonify({
            "msg": "Cập nhật profile thành công!",
            "user": user.to_dict()
        }), 200

@student_bp.route('/api/students/lookup', methods=['GET', 'POST'])
def lookup_student():
    if request.method == 'POST':
        data = request.get_json(silent=True) or request.form or {}
        code = (data.get('student_id') or data.get('code') or '').strip()
    else:
        code = (request.args.get('student_id') or request.args.get('code') or '').strip()

    if not code:
        return jsonify({'success': False, 'error': 'Vui lòng nhập Mã sinh viên!'}), 400

    from sqlalchemy import func, or_
    student = User.query.filter(
        or_(
            func.lower(User.student_id) == code.lower(),
            func.lower(User.username) == code.lower()
        ),
        func.lower(User.role) == 'student'
    ).first()

    if not student:
        return jsonify({'success': False, 'error': f'Không tìm thấy sinh viên với mã "{code}"!'}), 404

    return jsonify({
        'success': True,
        'student': {
            'id': student.id,
            'student_id': student.student_id or student.username,
            'full_name': student.full_name,
            'username': student.username,
            'email': student.email,
            'faculty': student.faculty or 'Khoa Công nghệ Thông tin'
        }
    }), 200

@student_bp.route('/api/mentors/lookup', methods=['GET'])
def lookup_mentors():
    name = (request.args.get('name') or '').strip()
    from sqlalchemy import func
    query = User.query.filter(func.lower(User.role) == 'lecturer')
    if name:
        query = query.filter(User.full_name.ilike(f'%{name}%'))
    mentors = query.all()
    return jsonify({
        'success': True,
        'mentors': [
            {
                'id': m.id,
                'username': m.username,
                'full_name': m.full_name,
                'faculty': m.faculty,
                'email': m.email
            }
            for m in mentors
        ]
    })



# UPLOAD AVATAR & BẢNG ĐIỂM (TRANSCRIPT)
import os
from datetime import datetime
from werkzeug.utils import secure_filename
from flask import session

@student_bp.route('/api/students/upload-avatar', methods=['POST'])
@student_bp.route('/api/user/upload-avatar', methods=['POST'])
def upload_avatar():
    import base64
    from uuid import uuid4
    from storage import avatar_png,upload_directory
    user=User.query.get_or_404(session['user_id'])
    data=request.get_json(silent=True) or {}
    encoded=data.get('avatar_base64') or data.get('image')
    try:
        if encoded:
            if not isinstance(encoded,str):raise ValueError('Dữ liệu ảnh không hợp lệ.')
            raw=base64.b64decode(encoded.split(',',1)[-1],validate=True)
        else:
            file=request.files.get('avatar') or request.files.get('file')
            if not file:raise ValueError('Vui lòng chọn ảnh.')
            raw=file.read(5*1024*1024+1)
        image=avatar_png(raw)
        name=f'avatar_{user.id}_{uuid4().hex}.png'
        from upload_store import write_upload
        write_upload(upload_directory('avatars')/name, image)
        user.avatar_url=f'uploads/avatars/{name}'
        db.session.commit()
        return jsonify(message='Đã cập nhật ảnh đại diện.',avatar_url=user.avatar_url),200
    except (ValueError,TypeError) as exc:
        return jsonify(error=str(exc)),400

@student_bp.route('/api/students/upload-transcript', methods=['POST'])
@student_bp.route('/api/user/upload-transcript', methods=['POST'])
def upload_transcript():
    from profile_evidence import attach,serialize,status_for
    user=User.query.get_or_404(session['user_id']);paths=[]
    files=request.files.getlist('transcript')+request.files.getlist('file')+request.files.getlist('files')
    try:
        row,paths=attach(user,'transcript',None,request.form,files)
        db.session.commit()
        return jsonify(message='Đã lưu bảng điểm với nhãn có minh chứng, chưa xác minh.',transcript_url=user.transcript_url,
            verification=status_for(user.id,'transcript'),evidence=serialize(row,True)),200
    except Exception as error:
        from upload_store import discard_upload
        for path in paths:discard_upload(path)
        from api_errors import classify_error
        classify_error(error)
