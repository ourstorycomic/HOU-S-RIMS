# routes/web.py
from flask import Blueprint, render_template, session, redirect, url_for, request
from models import db, User, Topic, Group, GroupMember, Batch, Notification, Skill, Achievement, Experience
from majors import canonical_major,major_options

web_bp = Blueprint('web', __name__)

@web_bp.route('/api/students/directory')
def student_directory():
    from flask import jsonify, abort
    from student_directory import directory_rows
    import unicodedata
    if session.get('role') != 'student':
        abort(403)
    batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    rows = directory_rows(batch.id if batch else None)
    majors=major_options(row['user'].major for row in rows)
    normalize = lambda text: ''.join(c for c in unicodedata.normalize('NFD', str(text).lower().replace('đ','d')) if not unicodedata.combining(c))
    query = normalize(request.args.get('q', '')[:200]).strip()
    major, status = request.args.get('major', 'all'), request.args.get('status', 'all')
    rows = [row for row in rows if (not query or query in normalize(' '.join([
        row['user'].full_name or '', row['user'].student_id or '', *row['skills']])))
        and (major == 'all' or row['major'] == canonical_major(major)) and (status == 'all' or row['group_status'] == status)]
    invitations = GroupMember.query.join(Group).filter(Group.leader_id == session['user_id'],
        Group.batch_id == (batch.id if batch else None), GroupMember.status.in_(['pending','invited'])).all()
    total=len(rows)
    per_page=min(24,max(1,request.args.get('per_page',12,type=int)))
    pages=max(1,(total+per_page-1)//per_page)
    page=min(pages,max(1,request.args.get('page',1,type=int)))
    return jsonify(html=render_template('components/student_member_cards.html', students_list=rows[(page-1)*per_page:page*per_page],
        current_user=db.session.get(User, session['user_id']), sent_pending_invitations=invitations), count=total,page=page,pages=pages,per_page=per_page,majors=majors)

@web_bp.route('/chat')
def direct_chat():
    target=request.args.get('target_id',type=int)
    if 'target_id' not in request.args:
        if session.get('role') in ('student','lecturer'):
            return redirect('/'+session['role']+'/chat')
        return render_template('lecturer/chat.html',my_groups=[],target_user=None)
    user=db.session.get(User,target) if target else None
    if not user or target==session.get('user_id'):
        from flask import abort
        abort(404)
    if session.get('role') in ('student','lecturer'):
        return redirect('/'+session['role']+'/chat?target_id='+str(target))
    return render_template('lecturer/chat.html',my_groups=[],target_user=user)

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
    from business_rules import batch_registration_error,registration_context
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
                GroupMember.status.in_(['accepted', 'joined']),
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

        if my_topics:
            active_group=next((group for group in my_groups if group.id==my_topics[0].group_id),active_group)

        pending_invitations = GroupMember.query.join(Group).filter(
            GroupMember.student_id == current_user.id,
            Group.leader_id != current_user.id,
            Group.batch_id == active_batch_id,
            GroupMember.status.in_(['pending', 'invited'])
        ).all() if active_batch_id else []

        sent_pending_invitations = GroupMember.query.join(Group).filter(
            Group.leader_id == current_user.id,
            Group.batch_id == active_batch_id,
            GroupMember.student_id != current_user.id,
            GroupMember.status.in_(['pending', 'invited'])
        ).all() if active_batch_id else []

    from sqlalchemy import func
    mentors = User.query.filter(
        func.lower(User.role) == 'lecturer').all()
    from business_rules import mentor_quotas,lecturer_research_interests
    from models import UserSettings
    import json
    from mentor_suggest import mentor_loads
    loads = mentor_loads(active_batch.academic_year) if active_batch else {}
    quotas = mentor_quotas(mentors)
    mentor_settings={row.user_id:json.loads(row.values_json) for row in UserSettings.query.filter(UserSettings.user_id.in_([m.id for m in mentors])).all()} if mentors else {}
    for mentor in mentors:
        mentor.current_load = loads.get(mentor.id, {}).get('total', 0)
        mentor.awaiting_mentor = loads.get(mentor.id, {}).get('awaiting_mentor', 0)
        mentor.current_quota = quotas[mentor.id]
        mentor.directory_research_interests=lecturer_research_interests(mentor,mentor_settings.get(mentor.id,{}))
    if active_tab == 's-group':
        from business_rules import topic_progress, milestone_progress
        from models import Progress
        for topic in my_topics:
            topic.display_progress=topic_progress(topic)
            for milestone in topic.milestones:
                milestone.display_percentage=milestone_progress(milestone)

    notifications = Notification.query.filter_by(user_id=user_id).order_by(Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).all() if user_id else []

    # Danh sách sinh viên cho tính năng Tìm kiếm thành viên (ghép nhóm NCKH)
    from student_directory import directory_rows
    all_student_rows=directory_rows(active_batch_id) if active_tab == 's-members' else []
    students_list=all_student_rows[:12]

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
                           registration_state={**registration_context(active_batch),'group_id':active_group.id if active_group else None},
                           mentors=mentors,
                           notifications=notifications,
                           received_invitations=pending_invitations,
                           pending_invitations=pending_invitations,
                           sent_pending_invitations=sent_pending_invitations,
                           skills=skills,
                           achievements=achievements,
                           experiences=experiences,
                           students_list=students_list,
                           student_directory_count=len(all_student_rows),
                           student_majors=major_options(row['user'].major for row in all_student_rows),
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
@web_bp.route('/student/mentors/<int:mentor_id>')
def mentor_detail_page(mentor_id=None):
    from flask import request
    mentor_id=mentor_id or request.args.get('mentor_id',type=int) or request.args.get('id',type=int)
    if not mentor_id:
        return redirect('/student/mentors')
    user=User.query.filter(User.id==mentor_id,User.role.ilike('lecturer')).first_or_404()
    return redirect(url_for('view_profile',identifier=user.id))
