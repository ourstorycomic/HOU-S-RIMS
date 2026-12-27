import re
from flask import Blueprint,request,jsonify,session,abort
from werkzeug.security import generate_password_hash
from models import db,User
from sqlalchemy.exc import IntegrityError
from business_rules import save_settings,audit
from faculty_scope import account_unit

accounts_bp=Blueprint('accounts',__name__,url_prefix='/api/accounts')
@accounts_bp.route('',methods=['POST'])
def create():
    if session.get('role') not in ('faculty','admin'):abort(403)
    d=request.get_json(silent=True) or {}
    role=str(d.get('role','lecturer')).lower()
    if role not in ('lecturer','student') or not str(d.get('full_name') or '').strip():return jsonify(error='Vai trò hoặc họ tên không hợp lệ.'),400
    username=str(d.get('username') or '').strip();email=str(d.get('email') or '').strip().lower();password=d.get('password') or ''
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,50}',username) or len(email)>120 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or not isinstance(password,str) or not 12<=len(password)<=256:
        return jsonify(error='Tên tài khoản/email hợp lệ và mật khẩu ban đầu tối thiểu 12 ký tự là bắt buộc.'),400
    if User.query.filter((User.username.ilike(username))|(User.email.ilike(email))).first():return jsonify(error='Tài khoản/email đã tồn tại.'),409
    from sqlalchemy import func
    student_id = (d.get('student_id') or '').strip() or None
    if student_id and User.query.filter(func.lower(func.trim(User.student_id))==student_id.lower()).first():
        return jsonify(error='Mã sinh viên đã được sử dụng.'),409
    try:
        quota=int(d.get('quota',5))
        if not 1<=quota<=50:raise ValueError()
    except (ValueError,TypeError):return jsonify(error='Chỉ tiêu từ 1 đến 50 nhóm.'),400
    try:
        faculty, department = account_unit(d.get('faculty'), d.get('department'))
    except ValueError as exc:
        return jsonify(error=str(exc)),400
    user=User(username=username,email=email,password_hash=generate_password_hash(password),role=role,full_name=d['full_name'].strip()[:100],
        faculty=faculty,phone=str(d.get('phone') or '')[:20],gender=str(d.get('gender') or '')[:10],bio=str(d.get('bio') or '')[:5000],student_id=student_id)
    try:
        db.session.add(user);db.session.flush()
        save_settings(user.id,{'quota':quota,'degree':str(d.get('degree') or '')[:50], **({'department':department} if department else {})})
        audit('create_account','user',user.id,{'role':role})
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error='Tài khoản, email hoặc mã sinh viên đã được sử dụng.'),409
    return jsonify(id=user.id,message='Đã tạo tài khoản. Hãy bàn giao mật khẩu qua kênh riêng.'),201
