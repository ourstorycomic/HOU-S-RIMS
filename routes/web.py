# routes/web.py
from flask import Blueprint, render_template, session, redirect, url_for, request
from models import db, User, Topic, Group, GroupMember, Batch, Notification, Skill, Achievement, Experience

web_bp = Blueprint('web', __name__)

@web_bp.before_request
def check_login():
    if 'user_id' not in session and request.endpoint != 'auth.login':
        return redirect(url_for('auth.login'))

@web_bp.route('/')
def home():
    role = session.get('role', '').lower()
    if role == 'admin': return redirect(url_for('web.admin_page'))
    if role == 'student': return redirect(url_for('web.student_page'))
    if role == 'lecturer': return redirect(url_for('lecturer.dashboard'))
    if role == 'faculty': return redirect(url_for('faculty.dashboard'))
    return redirect(url_for('web.admin_page'))

@web_bp.route('/admin')
def admin_page():
    if session.get('role') not in ('faculty','admin'):return redirect(url_for('auth.login'))
    return redirect(url_for('faculty.dashboard'))

@web_bp.route('/repository')
def repository_page():
    from models import Submission,DocumentTemplate
    from security import topic_access
    from submission_rounds import completed
    reports=[s for s in Submission.query.filter_by(type='final',status='approved').order_by(Submission.submitted_at.desc()).all() if topic_access(s.topic) and completed(s)]
    return render_template('repository.html',reports=reports,documents=DocumentTemplate.query.all())

@web_bp.route('/analysis')
def analysis_page():
    notifications=Notification.query.filter_by(user_id=session['user_id']).order_by(
        Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).all()
    return render_template('analysis.html',notifications=notifications)

@web_bp.route('/student')
@web_bp.route('/student/<string:tab_name>')
def student_page(tab_name='explore'):
    if session.get('role') != 'student':
        return redirect(url_for('auth.login'))
        
    if tab_name == 'book-slot':
        return render_template('student/book_slot.html')
        
    tab_slug_map = {
        'explore': 's-explore',
        'dashboard': 's-explore',
        'mentors': 's-mentors',
        'members': 's-members',
        'profile': 's-profile',
        'portfolio': 's-profile',
        'register': 's-register',
        'group': 's-group',
        'progress': 's-group',
        'templates': 's-templates',
        'submit': 's-submit',
        'chat': 's-chat',
        'calendar': 's-calendar'
    }
    active_tab = tab_slug_map.get(tab_name, 's-explore')
    user_id = session.get('user_id')
    current_user = User.query.get(user_id) if user_id else None
    
    batches = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).all()
    if not batches:
        batches = Batch.query.filter(Batch.status != 'hidden').order_by(Batch.id.desc()).all()
    from business_rules import batch_registration_error
    registration_errors = {batch.id: batch_registration_error(batch) for batch in batches}
    active_batch = batches[0] if (batches and batches[0].status == 'active') else None
    active_batch_id = active_batch.id if active_batch else None

    # Tìm nhóm của sinh viên trong đợt active hiện tại
    active_group = None
    if current_user and active_batch_id:
        active_group = Group.query.filter_by(leader_id=current_user.id, batch_id=active_batch_id).order_by(Group.id.desc()).first()
        if not active_group:
            membership = GroupMember.query.join(Group).filter(
                GroupMember.student_id == current_user.id,
                Group.batch_id == active_batch_id,
                GroupMember.status.in_(['joined', 'accepted'])
            ).order_by(GroupMember.id.desc()).first()
            if membership:
                active_group = Group.query.get(membership.group_id)
                
    # Lấy danh sách nhóm & đề tài của sinh viên trong đợt active hiện tại
    my_groups = []
    my_topics = []
    approved_chat_groups = []
    pending_invitations = []
    sent_pending_invitations = []
    skills = []
    achievements = []
    experiences = []

    if current_user:
        skills = Skill.query.filter_by(student_id=current_user.id).all()
        achievements = Achievement.query.filter_by(student_id=current_user.id).all()
        experiences = Experience.query.filter_by(student_id=current_user.id).all()

        if active_batch_id:
            member_group_ids = [m.group_id for m in GroupMember.query.join(Group).filter(
                GroupMember.student_id == current_user.id,
                Group.batch_id == active_batch_id
            ).all()]
            my_groups = Group.query.filter(
                Group.batch_id == active_batch_id,
                (Group.leader_id == current_user.id) | (Group.id.in_(member_group_ids))
            ).all()
            if my_groups:
                group_ids = [g.id for g in my_groups]
                my_topics = Topic.query.filter(Topic.batch_id == active_batch_id, Topic.group_id.in_(group_ids)).order_by(Topic.id.desc()).all()
                for g in my_groups:
                    is_approved = (g.status == 'approved') or any(t.status == 'approved' for t in g.topics)
                    if is_approved:
                        approved_chat_groups.append(g)
            else:
                my_topics = Topic.query.join(Group).filter(
                    Group.leader_id == current_user.id,
                    Group.batch_id == active_batch_id,
                    Topic.batch_id == active_batch_id
                ).order_by(Topic.id.desc()).all()

        # Fallback an toàn nếu chưa gắn batch_id
        if not my_topics and current_user:
            if my_groups:
                g_ids = [g.id for g in my_groups]
                my_topics = Topic.query.filter(Topic.group_id.in_(g_ids)).order_by(Topic.id.desc()).all()
            if not my_topics:
                my_topics = Topic.query.join(Group).filter(Group.leader_id == current_user.id).order_by(Topic.id.desc()).all()
            if not my_topics:
                user_g_ids = [m.group_id for m in GroupMember.query.filter_by(student_id=current_user.id, status='accepted').all()]
                if user_g_ids:
                    my_topics = Topic.query.filter(Topic.group_id.in_(user_g_ids)).order_by(Topic.id.desc()).all()

            pending_invitations = GroupMember.query.join(Group).filter(
                GroupMember.student_id == current_user.id,
                Group.batch_id == active_batch_id,
                GroupMember.status.in_(['pending', 'invited'])
            ).all()

            sent_pending_invitations = GroupMember.query.join(Group).filter(
                Group.leader_id == current_user.id,
                Group.batch_id == active_batch_id,
                GroupMember.student_id != current_user.id,
                GroupMember.status.in_(['pending', 'invited'])
            ).all()

    from sqlalchemy import func
    mentors = User.query.filter(func.lower(User.role) == 'lecturer').all()
    from business_rules import mentor_count,mentor_quota
    for mentor in mentors:
        mentor.current_load = mentor_count(mentor.id,active_batch_id) if active_batch_id else 0
        mentor.current_quota = mentor_quota(mentor)
    faculties = {}
    for m in mentors:
        fac = m.faculty or 'Khoa Công nghệ thông tin'
        if fac not in faculties:
            faculties[fac] = []
        faculties[fac].append(m)

    notifications = Notification.query.filter_by(user_id=user_id).order_by(Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).all() if user_id else []

    # Danh sách sinh viên cho tính năng Tìm kiếm thành viên (ghép nhóm NCKH)
    all_students = User.query.filter(func.lower(User.role) == 'student').order_by(User.id.asc()).all()
    students_list = []
    for s in all_students:
        s_skills = [sk.name for sk in Skill.query.filter_by(student_id=s.id).all()]
        major = s.major or 'Chưa cập nhật'
        
        # Check active group membership in this batch
        lead_groups = []
        accepted_memberships = []
        if active_batch_id:
            lead_groups = Group.query.filter_by(leader_id=s.id, batch_id=active_batch_id).all()
            accepted_memberships = GroupMember.query.join(Group).filter(
                GroupMember.student_id == s.id,
                Group.batch_id == active_batch_id,
                GroupMember.status.in_(['accepted', 'joined'])
            ).all()
        else:
            lead_groups = Group.query.filter_by(leader_id=s.id).all()
            accepted_memberships = GroupMember.query.filter_by(student_id=s.id, status='accepted').all()
        
        has_group = bool(accepted_memberships or lead_groups)
        group_member_count = 0
        if lead_groups:
            group_member_count = GroupMember.query.filter(GroupMember.group_id == lead_groups[0].id, GroupMember.status.in_(['accepted', 'joined'])).count() + 1
        elif accepted_memberships:
            group_member_count = GroupMember.query.filter(GroupMember.group_id == accepted_memberships[0].group_id, GroupMember.status.in_(['accepted', 'joined'])).count() + 1
            
        group_status = 'seeking'
        group_status_label = 'Đang tìm nhóm'
        if has_group:
            if group_member_count >= 5:
                group_status = 'full'
                group_status_label = 'Đã đủ nhóm'
            else:
                group_status = 'open'
                group_status_label = f'Nhóm còn chỗ ({group_member_count}/5)'
                
        students_list.append({
            'user': s,
            'major': major,
            'skills': s_skills,
            'has_group': has_group,
            'group_status': group_status,
            'group_status_label': group_status_label,
            'group_member_count': group_member_count
        })

    # Dữ liệu động cho tab Khám phá ý tưởng từ DB
    explore_topics = Topic.query.filter_by(status='approved').order_by(Topic.id.asc()).limit(9).all()
    field_rows = db.session.query(Topic.field).distinct().filter(Topic.field.isnot(None)).all()
    explore_fields = [f[0] for f in field_rows if f[0] and f[0].strip()]
    explore_mentors = User.query.filter(func.lower(User.role) == 'lecturer').order_by(User.id.asc()).limit(4).all()

    return render_template('student.html', 
                           current_user=current_user,
                           current_group=active_group,
                           my_groups=my_groups,
                           approved_chat_groups=approved_chat_groups,
                           my_topics=my_topics,
                           batches=batches,
                           registration_errors=registration_errors,
                           mentors=mentors,
                           faculties=faculties,
                           notifications=notifications,
                           received_invitations=pending_invitations,
                           pending_invitations=pending_invitations,
                           sent_pending_invitations=sent_pending_invitations,
                           skills=skills,
                           achievements=achievements,
                           experiences=experiences,
                           students_list=students_list,
                           explore_topics=explore_topics,
                           explore_fields=explore_fields,
                           explore_mentors=explore_mentors,
                           active_tab=active_tab,
                           active_slug=tab_name)

# Danh sách giảng viên hướng dẫn (Mentor List)
@web_bp.route('/mentors')
def mentors_page():
    return redirect('/student#s-mentors')

# Chi tiết giảng viên (Mentor Detail)
@web_bp.route('/mentor/detail')
@web_bp.route('/mentor/<int:mentor_id>')
def mentor_detail_page(mentor_id=1):
    user=User.query.filter(User.id==mentor_id,User.role.ilike('lecturer')).first_or_404()
    return redirect(url_for('view_profile',identifier=user.username))
