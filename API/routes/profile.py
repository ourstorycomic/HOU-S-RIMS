from majors import canonical_major
from flask import Blueprint, request, jsonify, session, render_template, abort
from models import User, db

profile_bp = Blueprint('profile_api', __name__, url_prefix='/api/profile')

@profile_bp.get('/<int:user_id>/portfolio')
def portfolio_fragment(user_id):
    from models import Skill, Achievement, Experience
    user=User.query.get_or_404(user_id)
    return render_template('components/portfolio_items.html',profile_user=user,
        portfolio_preview=request.args.get('preview') == '1',
        skills=Skill.query.filter_by(student_id=user.id).all(),
        achievements=Achievement.query.filter_by(student_id=user.id).all(),
        experiences=Experience.query.filter_by(student_id=user.id).all())

@profile_bp.route('/<int:user_id>', methods=['GET'])
def get_profile(user_id):
    """
    Get user profile
    ---
    tags:
      - Profile
    parameters:
      - in: path
        name: user_id
        type: integer
        required: true
    responses:
      200:
        description: User profile data
    """
    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
        
    from models import Skill, Achievement, Experience
    from profile_evidence import status_for,official_records
    from business_rules import lecturer_research_interests, settings_for
    skills = [{'id': s.id, 'name': s.name,'verification':status_for(user.id,'skill',s.id)} for s in Skill.query.filter_by(student_id=user.id).all()]
    achievements = [{'id': a.id, 'name': a.name, 'year': a.year, 'achieved_on': a.achieved_on.isoformat() if a.achieved_on else None, 'description': a.description,'verification':status_for(user.id,'achievement',a.id)} for a in Achievement.query.filter_by(student_id=user.id).all()]
    experiences = [{'id': e.id, 'project_name': e.project_name, 'role': e.role, 'duration': e.duration, 'description': e.description,'verification':status_for(user.id,'experience',e.id)} for e in Experience.query.filter_by(student_id=user.id).all()]
    from profile_evidence import private_access, current_evidence, serialize
    if private_access(user):
        for kind, entries in (('skill',skills),('achievement',achievements),('experience',experiences)):
            for entry in entries:
                attachment=current_evidence(user.id,kind,entry['id'])
                entry['attachment']=serialize(attachment,True) if attachment else None
    
    management = {}
    if private_access(user) and session.get('role') in ('faculty','admin'):
        management = {key:getattr(user,key) for key in ('dob','class_name','hometown','gpa','address')}
    return jsonify({
        'id': user.id,
        'username': user.username,
        'full_name': user.full_name,
        'email': user.email,
        'phone': user.phone,
        'bio': user.bio,
        'research_interests': lecturer_research_interests(user) if user.role == 'lecturer' else [],
        'gender': user.gender,
        'role': user.role,
        'student_id': user.student_id,
        'major': canonical_major(user.major),
        'management': management,
        'transcript_verification':status_for(user.id,'transcript'),
        'official_records':official_records(user.id),
        'skills': skills,
        'achievements': achievements,
        'settings': {key:value for key,value in settings_for(user.id).items() if key in ('quota','degree','department')},
        'experiences': experiences
    }), 200

@profile_bp.route('/<int:user_id>', methods=['PUT'])
def update_profile(user_id):
    import re
    from datetime import datetime,date
    from sqlalchemy import func
    from business_rules import save_settings,audit,normalize_research_interests
    from security import role
    from html_safety import clean_html
    from communications import plain
    user=User.query.filter_by(id=user_id).populate_existing().with_for_update().first_or_404()
    from profile_evidence import may_verify, normalize_gpa
    if user.id!=session['user_id'] and role()!='admin' and not (role()=='faculty' and may_verify(user)):
        abort(403)
    data = (request.get_json(silent=True) or {}) if request.is_json else request.form
    avatar = request.files.get('avatar')
    if avatar and user.id != session['user_id']:
        abort(403)
    values={}
    limits={'full_name':100,'email':120,'phone':20,'bio':5000,'faculty':100,'gender':10,'hometown':100,'class_name':50,'major':100,'id_card':30,'address':255}
    for key,limit in limits.items():
        if key in data:
            value=str(data[key] or '').strip()
            if len(plain(value) if key == 'bio' else value)>limit:return jsonify(error=f'Trường {key} quá dài.'),400
            if key == 'bio':
                value = clean_html(value)
            values[key]=value
    if 'full_name' in values and not values['full_name']:return jsonify(error='Họ tên không được để trống.'),400
    if 'email' in values:
        values['email']=values['email'].lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',values['email']):return jsonify(error='Email không hợp lệ.'),400
        if User.query.filter(func.lower(User.email)==values['email'],User.id!=user.id).first():return jsonify(error='Email đã được sử dụng.'),409
    if values.get('phone') and not re.fullmatch(r'[+0-9 ()-]{8,20}',values['phone']):return jsonify(error='Số điện thoại không hợp lệ.'),400
    if 'major' in values:
        values['major']=canonical_major(values['major'])
    if 'gender' in values and values['gender'] not in ('','Nam','Nữ','Khác'):return jsonify(error='Giới tính không hợp lệ.'),400
    if 'dob' in data:
        dob=str(data['dob'] or '').strip()
        try:
            parsed=datetime.strptime(dob,'%d/%m/%Y').date() if dob else None
            today=date.today()
            age=today.year-parsed.year-((today.month,today.day)<(parsed.month,parsed.day)) if parsed else None
            if parsed and not 16<=age<=100:raise ValueError()
        except (ValueError,TypeError):return jsonify(error='Ngày sinh không hợp lệ; người dùng phải từ 16 đến 100 tuổi.'),400
        values['dob']=parsed.strftime('%d/%m/%Y') if parsed else None
    if 'gpa' in data:
        try:
            values['gpa'] = normalize_gpa(data['gpa'])
        except ValueError as exc:
            return jsonify(error=str(exc)),400
    from faculty_scope import FACULTY_NAME, is_cntt, normalize_department
    if 'faculty' in values:
        if not is_cntt(values['faculty']):
            return jsonify(error='Cổng nội bộ CNTT không hỗ trợ chuyển sang khoa khác.'),403
        # Preserve existing ownership checks before normalizing equivalent CNTT names.
        if not is_cntt(user.faculty) and role() not in ('faculty','admin'):
            return jsonify(error='Liên hệ quản trị để cập nhật đơn vị quản lý.'),403
        values['faculty']=FACULTY_NAME
    settings={}
    if 'research_interests' in data:
        if user.id != session['user_id'] or user.role != 'lecturer':
            abort(403)
        try:
            settings['research_interests'] = normalize_research_interests(data['research_interests'])
        except ValueError as exc:
            return jsonify(error=str(exc)),400
    for key in ('quota','degree','research_directions','department'):
        if key in data:
            if role() not in ('faculty','admin'):return jsonify(error='Chỉ Khoa được cập nhật chỉ tiêu và chuyên môn chính thức.'),403
            settings[key]=data[key]
    if 'department' in settings:
        try:
            settings['department']=normalize_department(settings['department'])
        except ValueError as exc:
            return jsonify(error=str(exc)),400
    if 'quota' in settings:
        try:settings['quota']=int(settings['quota'])
        except (ValueError,TypeError):return jsonify(error='Chỉ tiêu phải là số nguyên.'),400
        if not 1<=settings['quota']<=50:return jsonify(error='Chỉ tiêu từ 1 đến 50 nhóm.'),400
    if 'research_directions' in settings and (not isinstance(settings['research_directions'],list) or len(settings['research_directions'])>20):return jsonify(error='Hướng nghiên cứu không hợp lệ.'),400
    avatar_bytes = None
    if avatar:
        from storage import avatar_png
        try:
            avatar_bytes = avatar_png(avatar.read(5 * 1024 * 1024 + 1))
        except ValueError as exc:
            return jsonify(error=str(exc)),400
    avatar_path = None
    try:
        if avatar_bytes is not None:
            from storage import upload_directory
            from uuid import uuid4
            avatar_path = upload_directory('avatars') / f'avatar_{user.id}_{uuid4().hex}.png'
            from upload_store import write_upload
            write_upload(avatar_path, avatar_bytes)
            values['avatar_url'] = f'uploads/avatars/{avatar_path.name}'
        if settings:
            save_settings(user.id, settings)
        audit('update_profile','user',user.id,{'fields':list(values)+list(settings)})
        for key,value in values.items():
            setattr(user,key,value)
        db.session.commit()
    except Exception:
        db.session.rollback()
        if avatar_path:
            from upload_store import discard_upload
            discard_upload(avatar_path)
        raise
    if user.id == session['user_id']:
        session['user_name'] = user.full_name
    return jsonify(message='Đã cập nhật hồ sơ.', avatar_url=user.avatar_url),200

# Portfolio entries display immediately; verification is separate per item.
def portfolio_operation(kind,item_id=None,remove=False):
    from profile_evidence import save_portfolio
    try:return save_portfolio(kind,item_id,remove)
    except Exception as error:
        from api_errors import classify_error
        classify_error(error)

@profile_bp.route('/skills',methods=['POST'])
def add_skill():return portfolio_operation('skill')

@profile_bp.route('/skills/<int:item_id>',methods=['PUT','DELETE'])
def edit_skill(item_id):return portfolio_operation('skill',item_id,request.method=='DELETE')

@profile_bp.route('/achievements',methods=['POST'])
def add_achievement():return portfolio_operation('achievement')

@profile_bp.route('/achievements/<int:item_id>',methods=['PUT','DELETE'])
def edit_achievement(item_id):return portfolio_operation('achievement',item_id,request.method=='DELETE')

@profile_bp.route('/experiences',methods=['POST'])
def add_experience():return portfolio_operation('experience')

@profile_bp.route('/experiences/<int:item_id>',methods=['PUT','DELETE'])
def edit_experience(item_id):return portfolio_operation('experience',item_id,request.method=='DELETE')

@profile_bp.route('/<int:user_id>', methods=['DELETE'])
def delete_user(user_id):
    from sqlalchemy import inspect
    from business_rules import audit
    user=User.query.get_or_404(user_id)
    if user.id==session['user_id']:return jsonify(error='Không thể tự xóa tài khoản đang dùng.'),400
    from models import UserSettings,Skill,Achievement,Experience,Notification
    disposable={'user_settings','skills','achievements','experiences','notifications','research_community_members'}
    for table in db.metadata.sorted_tables:
        if table.name in disposable:continue
        for column in table.columns:
            if any(fk.target_fullname=='users.id' for fk in column.foreign_keys):
                if db.session.execute(db.select(column).where(column==user.id).limit(1)).first():
                    return jsonify(error='Tài khoản có hồ sơ nghiệp vụ; hãy giữ để bảo toàn lịch sử.'),409
    for model,key in ((UserSettings,'user_id'),(Skill,'student_id'),(Achievement,'student_id'),(Experience,'student_id'),(Notification,'user_id')):
        model.query.filter_by(**{key:user.id}).delete(synchronize_session=False)
    audit('delete_user','user',user.id)
    db.session.delete(user);db.session.commit()
    return jsonify(message='Đã xóa tài khoản chưa có hồ sơ nghiệp vụ.'),200
