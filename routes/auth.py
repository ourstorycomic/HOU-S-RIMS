# routes/auth.py
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from models import User

auth_bp = Blueprint('auth', __name__)

from werkzeug.security import check_password_hash
from sqlalchemy import func, or_
from security import safe_login_next

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    next_url = safe_login_next(request.form.get('next') if request.method == 'POST' else request.args.get('next'))
    # Nếu user đã đăng nhập mà truy cập lại /login (hoặc bấm nút Back trình duyệt về /login) -> tự động chuyển về trang chủ tương ứng của role
    if request.method == 'GET' and session.get('user_id'):
        if next_url:
            return redirect(next_url)
        role = session.get('role', '').lower()
        if role == 'student':
            return redirect(url_for('web.student_page'))
        elif role == 'lecturer':
            return redirect(url_for('lecturer.dashboard'))
        elif role == 'faculty':
            return redirect(url_for('faculty.dashboard'))
        elif role == 'admin':
            return redirect(url_for('web.admin_page'))

    if request.method == 'POST':
        raw_username = (request.form.get('username') or '').strip()
        password = request.form.get('password', '')

        # Ánh xạ bí danh (alias) đăng nhập tiện lợi
        alias_map = {
            'sv': '24a1001d0341',
            'sv01': '24a1001d0341',
            'student': '24a1001d0341',
            'student1': '24a1001d0341',
            'student2': '24a1001d0391',
            'student3': '24a1001d0111',
            'gv': 'lecturer1',
            'gv1': 'lecturer1',
            'gv01': 'lecturer1',
            'lecturer': 'lecturer1',
            'lecture': 'lecturer1',
            'lecture1': 'lecturer1',
            'lecturer1': 'lecturer1',
            'lecturer2': 'lecturer2',
            'lecturer3': 'lecturer3',
            'lecturer4': 'lecturer4',
            'lecturer5': 'lecturer5',
            'lecturer6': 'lecturer6',
            'lecturer7': 'lecturer7',
            'khoa': 'faculty1',
            'faculty': 'faculty1',
            'admin': 'admin'
        }
        lookup_username = alias_map.get(raw_username.lower(), raw_username)

        user = User.query.filter(
            or_(
                func.lower(User.username) == lookup_username.lower(),
                func.lower(User.username) == raw_username.lower(),
                func.lower(User.student_id) == lookup_username.lower(),
                func.lower(User.student_id) == raw_username.lower(),
                func.lower(User.email) == lookup_username.lower(),
                func.lower(User.email) == raw_username.lower()
            )
        ).first()

        valid_pw = False
        if user and user.password_hash:
            try:
                if check_password_hash(user.password_hash, password):
                    valid_pw = True
            except Exception:
                pass

        if user and valid_pw:
            # Store user info in session
            session.clear()
            session['user_id'] = user.id
            session['role'] = user.role.lower()
            session['user_name'] = user.full_name

            if next_url:
                return redirect(next_url)
            role = user.role.lower()
            if role == 'admin':
                return redirect(url_for('web.admin_page'))
            if role == 'faculty':
                return redirect(url_for('faculty.dashboard'))
            if role == 'student':
                return redirect(url_for('web.student_page'))
            if role == 'lecturer':
                return redirect(url_for('lecturer.dashboard'))
            return redirect(url_for('web.admin_page'))
        else:
            flash('Sai tên đăng nhập hoặc mật khẩu!')

    return render_template('login.html', next_url=next_url)

@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))

# --- API Endpoints ---
@auth_bp.route('/api/auth/login', methods=['POST'])
def api_login():
    data = request.get_json()
    if not data:
        return jsonify({"msg": "Missing JSON in request"}), 400

    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({"msg": "Missing username or password"}), 400

    user = User.query.filter_by(username=username).first()
    
    valid_pw = False
    if user and user.password_hash:
        try:
            if check_password_hash(user.password_hash, password):
                valid_pw = True
        except Exception:
            pass

    if user and valid_pw:

        session.clear()
        session.update(user_id=user.id, role=(user.role or '').lower(), user_name=user.full_name)
        access_token = create_access_token(identity=user.username, additional_claims={"role": user.role.lower(), "name": user.full_name})
        return jsonify(access_token=access_token, user=user.to_dict()), 200

    return jsonify({"msg": "Sai tên đăng nhập hoặc mật khẩu"}), 401

@auth_bp.route('/api/auth/logout', methods=['POST'])
def api_logout():
    if request.headers.get('Authorization','').startswith('Bearer '):
        from flask_jwt_extended import verify_jwt_in_request,get_jwt
        from models import db,RevokedToken
        from datetime import datetime,timezone
        verify_jwt_in_request()
        claims=get_jwt()
        db.session.merge(RevokedToken(jti=claims['jti'],expires_at=datetime.fromtimestamp(claims['exp'],timezone.utc).replace(tzinfo=None)))
        db.session.commit()
    session.clear()
    return jsonify(msg='Đã đăng xuất.'), 200
