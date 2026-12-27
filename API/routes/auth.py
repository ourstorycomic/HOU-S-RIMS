"""Account registration; login/logout live in routes.auth."""
import re
from flask import Blueprint, request, jsonify
from sqlalchemy import func
from werkzeug.security import generate_password_hash
from models import db, User
from sqlalchemy.exc import IntegrityError
from faculty_scope import FACULTY_NAME, is_cntt
auth_bp = Blueprint('auth_api', __name__, url_prefix='/api/auth')
@auth_bp.route('/register', methods=['POST'])
def register():
    data = request.get_json(silent=True) or {}
    username = str(data.get('username') or '').strip()
    password = data.get('password') or ''
    name = str(data.get('full_name') or '').strip()
    email = str(data.get('email') or '').strip().lower()
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,50}', username) or not name or len(name) > 100:
        return jsonify(error='Tên tài khoản hoặc họ tên không hợp lệ.'), 400
    if not isinstance(password, str) or not 8<=len(password)<=256 or len(email)>120 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        return jsonify(error='Mật khẩu tối thiểu 8 ký tự và email phải hợp lệ.'), 400
    if str(data.get('role', 'student')).lower() != 'student':
        return jsonify(error='Tài khoản giảng viên/Khoa phải do quản trị cấp.'), 403
    if data.get('faculty') and not is_cntt(data['faculty']):
        return jsonify(error='Cổng đăng ký dành cho sinh viên CNTT.'),400
    if User.query.filter((func.lower(User.username) == username.lower()) | (func.lower(User.email) == email)).first():
        return jsonify(error='Tài khoản hoặc email đã tồn tại.'), 409
    student_id = (data.get('student_id') or '').strip() or None
    if student_id and User.query.filter(func.lower(func.trim(User.student_id))==student_id.lower()).first():
        return jsonify(error='Mã sinh viên đã được sử dụng.'),409
    user = User(username=username, password_hash=generate_password_hash(password), full_name=name,
                email=email, role='student', student_id=student_id, faculty=FACULTY_NAME)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error='Tài khoản, email hoặc mã sinh viên đã được sử dụng.'),409
    return jsonify(message='Đã tạo tài khoản sinh viên.', id=user.id), 201
