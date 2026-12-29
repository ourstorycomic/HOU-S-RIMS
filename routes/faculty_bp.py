from flask import Blueprint, render_template, session, redirect, url_for
from models import db, User, Batch, Group, Topic, TopicRegistration, Council, CouncilMember, GroupMember, Notification, Milestone, Progress, Submission
from datetime import datetime
from sqlalchemy import func
from collections import Counter
import json

faculty_bp = Blueprint('faculty', __name__, url_prefix='/faculty')


@faculty_bp.route('/chat')
def chat():
    from flask import request, abort
    target_id = request.args.get('target_id', type=int)
    target = db.session.get(User, target_id) if target_id else None
    if 'target_id' in request.args and (not target or target_id == session.get('user_id')):
        abort(404)
    return render_template('lecturer/chat.html', my_groups=[], target_user=target)


def department_distribution(topics):
    """Count declared departments, without treating a research direction as a department."""
    from models import UserSettings
    from faculty_scope import normalize_department
    ids = {topic.mentor_id for topic in topics if topic.mentor_id}
    settings = {row.user_id: json.loads(row.values_json or '{}') for row in
                UserSettings.query.filter(UserSettings.user_id.in_(ids)).all()} if ids else {}
    counts = Counter()
    for topic in topics:
        if not topic.mentor:
            label = 'Chưa phân công GVHD'
        else:
            declared = settings.get(topic.mentor_id, {}).get('department') or topic.mentor.faculty
            try:
                label = normalize_department(declared)
            except ValueError:
                label = 'Chưa cập nhật bộ môn'
        counts[label] += 1
    return [dict(label=label, count=count, percent=round(count / len(topics) * 100, 1))
            for label, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]

@faculty_bp.before_request
def require_faculty():
    if session.get('role') not in ['faculty', 'admin']:
        return redirect(url_for('auth.login'))

def get_effective_academic_year():
    year = session.get('academic_year')
    if year:
        has_visible = Batch.query.filter(Batch.academic_year == year, Batch.status != 'hidden').first()
        if has_visible:
            return year

    # Default to active batch's academic year
    active_b = Batch.query.filter_by(status='active').first()
    if active_b and active_b.academic_year:
        session['academic_year'] = active_b.academic_year
        return active_b.academic_year

    # Otherwise latest non-hidden batch
    latest_b = Batch.query.filter(Batch.status != 'hidden').order_by(Batch.id.desc()).first()
    if latest_b and latest_b.academic_year:
        session['academic_year'] = latest_b.academic_year
        return latest_b.academic_year

    fallback = year or '2025-2026'
    session['academic_year'] = fallback
    return fallback

@faculty_bp.context_processor
def inject_common_data():
    user_id = session.get('user_id')
    current_user = User.query.get(user_id) if user_id else None
    current_year = get_effective_academic_year()
    global_topic_count = Topic.query.join(Batch).filter(Batch.academic_year == current_year, Batch.status != 'hidden', Topic.status.in_(['faculty_pending','approved','rejected'])).count()
    notifications = Notification.query.filter_by(user_id=user_id).order_by(Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).all() if user_id else []
    
    # Query distinct academic years from non-hidden batches
    available_years = [r[0] for r in db.session.query(Batch.academic_year).filter(Batch.status != 'hidden').distinct().all() if r[0]]
    if current_year not in available_years:
        available_years.append(current_year)
    available_years.sort(reverse=True)

    return dict(
        current_user=current_user, 
        current_time=datetime.utcnow(), 
        global_topic_count=global_topic_count, 
        notifications=notifications,
        current_academic_year=current_year,
        available_academic_years=available_years
    )

@faculty_bp.route('/')
def index():
    return redirect(url_for('faculty.dashboard'))

@faculty_bp.route('/dashboard')
def dashboard():
    current_year = get_effective_academic_year()
    topics = Topic.query.join(Batch).filter(Batch.academic_year == current_year, Batch.status != 'hidden',
        Topic.status.in_(['faculty_pending', 'approved', 'rejected'])).all()
    groups = Group.query.join(Batch).filter(Batch.academic_year == current_year, Batch.status != 'hidden').all()
    mentors = User.query.filter(func.lower(User.role) == 'lecturer').all()
    students = User.query.filter(User.role.ilike('student')).all()
    
    recent_submissions = Submission.query.join(Topic).join(Batch).filter(
        Batch.academic_year == current_year, 
        Batch.status != 'hidden',
        Submission.status == 'approved'
    ).order_by(Submission.submitted_at.desc()).limit(10).all()

    # stats mapping from original web.py
    stats = {
        'total_topics': len(topics),
        'total_groups': len(groups),
        'total_mentors': len(mentors),
        'total_students': len(students),
        'total_submissions': Submission.query.join(Topic).join(Batch).filter(Batch.academic_year==current_year,Batch.status!='hidden').count()
    }
    from submission_rounds import TYPE_LABELS
    return render_template('faculty/dashboard.html', stats=stats, topics=topics, recent_submissions=recent_submissions,
                           department_distribution=department_distribution(topics), report_type_labels=TYPE_LABELS)

@faculty_bp.route('/batches')
def batches():
    current_year = get_effective_academic_year()
    all_batches = Batch.query.filter(Batch.academic_year == current_year, Batch.status != 'hidden').all()
    return render_template('faculty/batches.html', batches=all_batches)

@faculty_bp.route('/report-rounds')
def report_rounds():
    return render_template('faculty/report_rounds.html')


@faculty_bp.route('/topics')
def topics():
    current_year = get_effective_academic_year()
    all_topics = Topic.query.join(Batch).filter(Batch.academic_year == current_year, Batch.status != 'hidden', Topic.status.in_(['faculty_pending','approved','rejected'])).all()
    mentors = User.query.filter(func.lower(User.role) == 'lecturer').all()

    TYPE_CONFIG = {
        'outline': {
            'label': 'Tài liệu: Đề cương chi tiết',
            'short_label': 'Đề cương chi tiết',
            'icon': 'fa-book-bookmark',
            'bg': '#eff6ff',
            'color': '#1d4ed8',
            'border': '#bfdbfe'
        },
        'progress': {
            'label': 'Tài liệu: Báo cáo tiến độ',
            'short_label': 'Báo cáo tiến độ',
            'icon': 'fa-chart-line',
            'bg': '#f0f9ff',
            'color': '#0369a1',
            'border': '#bae6fd'
        },
        'final': {
            'label': 'Tài liệu: Báo cáo tổng kết',
            'short_label': 'Báo cáo tổng kết',
            'icon': 'fa-award',
            'bg': '#ecfdf5',
            'color': '#047857',
            'border': '#a7f3d0'
        },
        'slide': {
            'label': 'Tài liệu: Slide & Phụ lục',
            'short_label': 'Slide & Phụ lục',
            'icon': 'fa-file-powerpoint',
            'bg': '#fffbeb',
            'color': '#b45309',
            'border': '#fde68a'
        }
    }

    from security import current_user
    from submission_rounds import topic_in_scope, TYPE_LABELS
    from faculty_report_reviews import topic_entries
    all_topics = [topic for topic in all_topics if topic_in_scope(current_user(), topic)]
    for t in all_topics:
        entries = topic_entries(t)
        t.total_submission_count = len(t.submissions)
        t.pending_submission_count = sum(entry['mentor_status'] == 'submitted' for entry in entries)
        t.report_review_entries = []
        t.report_review_counts = Counter(entry['review_state'] for entry in entries)
        priority = {'revision_required':0, 'awaiting_faculty':1, 'awaiting_mentor':2, 'approved':3}
        entries.sort(key=lambda entry:(entry['read_only'], priority[entry['review_state']], -(entry['round_id'] or 0)))
        for entry in entries:
            cfg = TYPE_CONFIG.get(entry['type'], dict(short_label=TYPE_LABELS.get(entry['type'], entry['type']), icon='fa-file-lines'))
            t.report_review_entries.append(dict(cfg, **entry))

    return render_template('faculty/topics.html', topics=all_topics, mentors=mentors)

@faculty_bp.route('/lecturers')
def lecturers():
    all_lecturers = User.query.filter(func.lower(User.role) == 'lecturer').all()
    from mentor_suggest import get_department
    from models import UserSettings
    import json
    settings = {row.user_id:json.loads(row.values_json) for row in UserSettings.query.filter(
        UserSettings.user_id.in_([user.id for user in all_lecturers])).all()} if all_lecturers else {}
    for lecturer in all_lecturers:
        lecturer.directory_department = get_department(lecturer, settings.get(lecturer.id, {})).removeprefix('Bộ môn ')
    current_year = get_effective_academic_year()
    all_topics = Topic.query.join(Batch).filter(Batch.academic_year == current_year).all()
    return render_template('faculty/lecturers.html', mentors=all_lecturers, topics=all_topics)

@faculty_bp.route('/students')
def students():
    from flask import request, jsonify
    from sqlalchemy import or_
    query=User.query.filter(User.role.ilike('student'))
    search=request.args.get('q','').strip()[:200]
    from majors import canonical_major,major_options
    major=canonical_major(request.args.get('major','').strip()[:100])
    stored_majors=[row[0] for row in db.session.query(User.major).filter(
        User.role.ilike('student'),User.major.isnot(None),User.major!='').distinct().order_by(User.major).all()]
    majors=major_options(stored_majors)
    if major:
        query=query.filter(User.major.in_([value for value in stored_majors if canonical_major(value)==major]))
    if search:
        term='%'+search.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        query=query.filter(or_(*[column.ilike(term,escape='\\') for column in (User.full_name,User.student_id,User.email,User.major,User.class_name)]))
    total=query.count();pages=max(1,(total+19)//20)
    page=min(pages,max(1,request.args.get('page',1,type=int)))
    rows=query.order_by(User.full_name,User.id).offset((page-1)*20).limit(20).all()
    context=dict(students=rows,student_search=search,student_major=major,student_majors=majors,
                 student_page=page,student_pages=pages,student_total=total)
    if request.args.get('fragment')=='1':
        return jsonify(html=render_template('faculty/student_list.html',**context),page=page,pages=pages,total=total)
    return render_template('faculty/students.html',**context)

@faculty_bp.route('/council')
def council():
    current_year = get_effective_academic_year()
    active_batch = Batch.query.filter_by(academic_year=current_year, status='active').first()
    councils = Council.query.join(Batch).filter(Batch.academic_year == current_year).all()
    mentors = User.query.filter(func.lower(User.role) == 'lecturer').all()
    topics = Topic.query.join(Batch).filter(
        Batch.academic_year == current_year,
        Topic.status == 'approved'
    ).all()
    eligibility_by_topic = {topic.id: topic.council_report_readiness() for topic in topics}
    from council_service import schedule_overview, score_summary
    from models import Evaluation
    from collections import defaultdict
    ballots = defaultdict(list)
    for row in Evaluation.query.filter(Evaluation.council_id.in_([c.id for c in councils])).all():
        ballots[row.council_id, row.topic_id].append(row)
    summaries = {t.id: score_summary(c, ballots[c.id, t.id]) for c in councils for t in c.topics}
    bookings, conflicts = schedule_overview(councils)
    return render_template('faculty/council.html', councils=councils, mentors=mentors, active_batch=active_batch,
                           topics=topics, score_summaries=summaries, eligibility_by_topic=eligibility_by_topic, council_bookings=bookings, council_conflicts=conflicts)

@faculty_bp.route('/rubric')
def rubric():
    from models import Rubric
    rubrics = Rubric.query.order_by(Rubric.id).all()
    active_rubric = rubrics[0] if rubrics else None
    return render_template('faculty/rubric.html', rubrics=rubrics, active_rubric=active_rubric)

@faculty_bp.route('/stats')
def stats_page():
    current_year = get_effective_academic_year()
    all_topics = Topic.query.join(Batch).filter(Batch.academic_year == current_year, Batch.status != 'hidden',
        Topic.status.in_(['faculty_pending', 'approved', 'rejected'])).all()
    return render_template('faculty/stats.html', topics=all_topics, department_distribution=department_distribution(all_topics))

@faculty_bp.route('/set-academic-year', methods=['POST'])
def set_academic_year():
    from flask import request, jsonify
    year = request.json.get('year')
    if year:
        session['academic_year'] = year
        return jsonify({'success': True})
    return jsonify({'error': 'No year provided'}), 400

@faculty_bp.route('/assignment')
def assignment():
    return render_template('faculty/assignment.html')

@faculty_bp.route('/verification')
def verification():
    from flask import redirect
    return redirect('/profile/' + str(session['user_id']))
