from majors import canonical_major
import re
from flask import Blueprint,request,jsonify,session,abort
from werkzeug.security import generate_password_hash
from models import db,User
from sqlalchemy.exc import IntegrityError
from business_rules import save_settings,audit
from faculty_scope import account_unit

accounts_bp=Blueprint('accounts',__name__,url_prefix='/api/accounts')

@accounts_bp.post('/import-students')
def import_students():
    if session.get('role') not in ('faculty','admin'):abort(403)
    from student_import import parse_students
    from sqlalchemy import func
    from secrets import token_urlsafe
    try:
        records,errors=parse_students(request.files.get('file'))
    except ValueError as exc:return jsonify(error=str(exc)),400
    identifiers=[row['student_id'].lower() for row in records];emails=[row['email'] for row in records]
    existing=User.query.filter((func.lower(User.username).in_(identifiers))|(func.lower(User.student_id).in_(identifiers))|(func.lower(User.email).in_(emails))).all()
    used_ids={str(value).lower() for user in existing for value in (user.username,user.student_id) if value};used_emails={user.email.lower() for user in existing if user.email}
    for index,row in enumerate(records,2):
        if row['student_id'].lower() in used_ids or row['email'] in used_emails:errors.append(f'Dòng {index}: MSSV hoặc email đã có tài khoản. Không ghi đè hồ sơ cũ.')
    public=[{key:value for key,value in row.items() if key!='password'} for row in records]
    if errors:return jsonify(error='Kiểm tra lại dữ liệu trước khi nhập.',errors=errors[:30],rows=public),400
    if request.form.get('confirm')!='1':return jsonify(rows=public,count=len(records),ready=True)
    credentials=[]
    try:
        for row in records:
            password=row.pop('password','') or 'HOU-'+token_urlsafe(14)
            username=row['student_id'].lower()
            db.session.add(User(username=username,password_hash=generate_password_hash(password),role='student',**row))
            credentials.append(dict(username=username,full_name=row['full_name'],password=password))
        db.session.flush();audit('import_students','user',session['user_id'],{'count':len(records)});db.session.commit()
    except IntegrityError:
        db.session.rollback();return jsonify(error='Danh sách vừa thay đổi. Kiểm tra lại tệp; chưa có tài khoản nào được tạo.'),409
    return jsonify(message=f'Đã tạo {len(records)} tài khoản CNTT.',count=len(records),credentials=credentials),201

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
    if role=='student':
        from datetime import datetime
        from business_rules import now_local
        from profile_evidence import normalize_gpa
        for key,limit in (('major',100),('class_name',50),('hometown',100),('address',255)):
            value=str(d.get(key) or '').strip()
            if len(value)>limit:return jsonify(error=f'Trường {key} quá dài.'),400
            setattr(user,key,canonical_major(value) if key=='major' else value)
        if not student_id or len(student_id)>50:return jsonify(error='Vui lòng nhập mã sinh viên hợp lệ.'),400
        if user.phone and not re.fullmatch(r'[+0-9 ()-]{8,20}',str(d.get('phone'))):return jsonify(error='Số điện thoại không hợp lệ.'),400
        if user.gender not in ('','Nam','Nữ','Khác'):return jsonify(error='Giới tính không hợp lệ.'),400
        try:
            user.gpa=normalize_gpa(d.get('gpa'))
            if d.get('dob'):
                born=datetime.strptime(str(d['dob']),'%d/%m/%Y').date();today=now_local().date()
                age=today.year-born.year-((today.month,today.day)<(born.month,born.day))
                if not 16<=age<=100:raise ValueError('Ngày sinh phải tương ứng độ tuổi từ 16 đến 100.')
                user.dob=born.strftime('%d/%m/%Y')
        except (ValueError,TypeError) as exc:return jsonify(error=str(exc) or 'Ngày sinh hoặc GPA không hợp lệ.'),400
    try:
        db.session.add(user);db.session.flush()
        save_settings(user.id,{'quota':quota,'degree':str(d.get('degree') or '')[:50], **({'department':department} if department else {})})
        audit('create_account','user',user.id,{'role':role})
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error='Tài khoản, email hoặc mã sinh viên đã được sử dụng.'),409
    return jsonify(id=user.id,message='Đã tạo tài khoản. Hãy bàn giao mật khẩu qua kênh riêng.'),201
