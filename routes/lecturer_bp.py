from flask import Blueprint, render_template, session, redirect, url_for, request
from models import db, User, Batch, Group, Topic, TopicRegistration, Council, GroupMember, Milestone, Progress, Submission
from datetime import datetime

lecturer_bp = Blueprint('lecturer', __name__, url_prefix='/lecturer')

@lecturer_bp.before_request
def require_lecturer():
    if session.get('role') != 'lecturer':
        return redirect(url_for('auth.login'))

@lecturer_bp.context_processor
def inject_common_data():
    user_id = session.get('user_id')
    current_user = User.query.get(user_id) if user_id else None
    current_year = session.get('academic_year', '2025-2026')
    active_batch = Batch.query.filter_by(academic_year=current_year, status='active').first()
    if not active_batch:
        active_batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    
    global_pending_topics_count = Topic.query.filter(Topic.mentor_id == user_id, Topic.status == 'pending', Topic.batch_id == active_batch.id).count() if (user_id and active_batch) else 0
    global_my_groups_count = Topic.query.filter(Topic.mentor_id == user_id, Topic.status == 'approved', Topic.group_id.isnot(None), Topic.batch_id == active_batch.id).count() if (user_id and active_batch) else 0
    
    from models import Notification
    notifications = Notification.query.filter_by(user_id=user_id).order_by(Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).all() if user_id else []
    
    return dict(current_user=current_user, current_time=datetime.utcnow(), active_batch=active_batch, global_pending_topics_count=global_pending_topics_count, global_my_groups_count=global_my_groups_count, notifications=notifications)

@lecturer_bp.route('/')
def index():
    return redirect(url_for('lecturer.dashboard'))

@lecturer_bp.route('/dashboard')
def dashboard():
    return redirect(url_for('view_profile', identifier=session['user_id']))

@lecturer_bp.route('/approve')
def approve():
    user_id = session.get('user_id')
    current_year = session.get('academic_year', '2025-2026')
    active_batch = Batch.query.filter_by(academic_year=current_year, status='active').first()
    if not active_batch:
        active_batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    active_batch_id = active_batch.id if active_batch else None

    pending_topics = Topic.query.filter(Topic.mentor_id == user_id, Topic.status == 'pending', Topic.batch_id == active_batch_id).all() if active_batch_id else []
    approved_topics = Topic.query.filter(Topic.mentor_id == user_id, Topic.status.in_(['faculty_pending', 'approved']), Topic.batch_id == active_batch_id).all() if active_batch_id else []
    return render_template('lecturer/approve.html', pending_topics=pending_topics, approved_topics=approved_topics)

@lecturer_bp.route('/progress')
def progress():
    user_id = session.get('user_id')
    current_year = session.get('academic_year', '2025-2026')
    active_batch = Batch.query.filter_by(academic_year=current_year, status='active').first()
    if not active_batch:
        active_batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    active_batch_id = active_batch.id if active_batch else None

    my_topics = Topic.query.filter(Topic.mentor_id == user_id, Topic.status.in_(['faculty_pending', 'approved']), Topic.batch_id == active_batch_id).order_by(Topic.id.desc()).all() if active_batch_id else []
    all_milestones = []
    
    if my_topics:
        from models import Evaluation
        # Get progress for all topics mentored by this lecturer
        for t in my_topics:
            t.submissions = Submission.query.filter_by(topic_id=t.id).order_by(
                Submission.submitted_at.desc(), 
                Submission.version.desc(), 
                Submission.id.desc()
            ).all()
            t.milestones_list = Milestone.query.filter_by(topic_id=t.id).order_by(Milestone.deadline.asc()).all()
            
            # Đánh dấu bản nộp mới nhất vs bản nộp cũ (cho từng loại bài nộp/cột mốc)
            latest_by_group = {}
            for s in t.submissions:
                group_key = ('round', s.round_link.round_id) if s.round_link else ('legacy', s.type, s.milestone_id)
                s.display_version = s.round_link.version if s.round_link else s.version or 1
                if group_key not in latest_by_group:
                    latest_by_group[group_key] = s
                    s.is_latest = True
                    s.latest_version = s.display_version
                else:
                    s.is_latest = False
                    s.latest_version = latest_by_group[group_key].display_version
            from submission_rounds import round_dict, visible_to
            from security import current_user
            t.submission_rounds = [round_dict(target.round, current_user(), target) for target in t.report_round_targets if visible_to(current_user(), target.round)]
            
            # Phân loại bài nộp theo chu trình tiến độ NCKH
            outline_subs = [s for s in t.submissions if s.type == 'outline']
            progress_subs = [s for s in t.submissions if s.type == 'progress']
            final_subs = [s for s in t.submissions if s.type == 'final']
            slide_subs = [s for s in t.submissions if s.type == 'slide']
            
            latest_outline = next((s for s in outline_subs if getattr(s, 'is_latest', False)), None)
            latest_progress = next((s for s in progress_subs if getattr(s, 'is_latest', False)), None)
            latest_final = next((s for s in final_subs if getattr(s, 'is_latest', False)), None)
            latest_slide = next((s for s in slide_subs if getattr(s, 'is_latest', False)), None)

            t.outline_status = latest_outline.status if latest_outline else 'none'
            t.progress_status = latest_progress.status if latest_progress else 'none'
            t.final_status = latest_final.status if latest_final else 'none'
            t.slide_status = latest_slide.status if latest_slide else 'none'
            from research_progress import reporting_state
            t.reporting_state=reporting_state(t)
            for kind in ('outline','progress','final','slide'):
                setattr(t,kind+'_status',t.reporting_state[kind]['status'])
            
            evaluations = Evaluation.query.filter_by(topic_id=t.id).all()
            t.is_evaluated = len(evaluations) > 0
            
            # Tính toán tiến độ tổng thể theo Chu trình tiến độ thực của đề tài NCKH
            # 1. Giai đoạn Phê duyệt đề tài (Trọng số 20%):
            pct = 20 if t.status == 'approved' else (12 if t.status == 'faculty_pending' else 5)
            
            # 2. Giai đoạn Đề cương chi tiết (Trọng số 20%):
            if t.outline_status == 'approved':
                pct += 20
            elif t.outline_status == 'submitted':
                pct += 10
                
            # 3. Giai đoạn Thực hiện & Báo cáo tiến độ (Trọng số 30%):
            if t.milestones_list:
                ms_pct_sum = 0
                for m in t.milestones_list:
                    from business_rules import milestone_progress
                    m.progress_pct = milestone_progress(m)
                    ms_pct_sum += m.progress_pct
                    all_milestones.append(m)
                avg_ms = ms_pct_sum / len(t.milestones_list)
                if avg_ms == 0 and t.progress_status in ['approved', 'submitted']:
                    pct += 30 if t.progress_status == 'approved' else 15
                else:
                    pct += int(round(avg_ms * 0.3))
            else:
                if t.progress_status == 'approved':
                    pct += 30
                elif t.progress_status == 'submitted':
                    pct += 15
                    
            # 4. Giai đoạn Báo cáo tổng kết & Slide (Trọng số 20%):
            # Báo cáo tổng kết là tài liệu cốt lõi (15%), Slide là tài liệu bổ trợ (5%)
            if t.final_status == 'approved':
                pct += 20 if t.slide_status == 'approved' else 15
            elif t.final_status == 'submitted':
                pct += 12 if t.slide_status == 'approved' else 8
            elif t.slide_status == 'approved':
                pct += 5
            elif t.slide_status == 'submitted':
                pct += 3
                
            # 5. Giai đoạn Nghiệm thu & Bảo vệ hội đồng (Trọng số 10%):
            if t.is_evaluated:
                pct += 10
                
            from business_rules import topic_progress
            t.total_progress = topic_progress(t)
            
    return render_template('lecturer/progress.html', all_mentored_topics=my_topics, all_milestones=all_milestones)

@lecturer_bp.route('/chat')
def chat():
    user_id = session.get('user_id')
    # Lecturers get groups associated with the topics they mentor that are approved
    my_topics = Topic.query.join(Batch).filter(Topic.mentor_id == user_id, Topic.status == 'approved', Batch.status == 'active').all()
    group_ids = [t.group_id for t in my_topics if t.group_id]
    my_groups = Group.query.filter(Group.id.in_(group_ids)).all() if group_ids else []
    
    target_id = request.args.get('target_id')
    target_user = None
    if target_id:
        target_user = User.query.get(target_id)
        
    return render_template('lecturer/chat.html', my_groups=my_groups, target_user=target_user)

@lecturer_bp.route('/calendar')
def calendar():
    user_id = session.get('user_id')
    my_topics = Topic.query.join(Batch).filter(Topic.mentor_id == user_id, Topic.status == 'approved', Batch.status == 'active').all()
    return render_template('lecturer/calendar.html', my_topics=my_topics)

@lecturer_bp.route('/slots')
def slots():
    return render_template('lecturer/slots.html')

@lecturer_bp.route('/council')
def council():
    user_id = session.get('user_id')
    from models import CouncilMember, Council
    # Find all councils where this lecturer is a member
    memberships = CouncilMember.query.filter_by(mentor_id=user_id).all()
    council_ids = [m.council_id for m in memberships]
    my_councils = Council.query.filter(Council.id.in_(council_ids)).all() if council_ids else []
    from models import Rubric
    active_rubric = Rubric.query.first()
    from models import Evaluation
    my_evaluations={row.topic_id:row for row in Evaluation.query.filter(Evaluation.council_id.in_(council_ids),Evaluation.evaluator_id==user_id).all()} if council_ids else {}
    from council_service import schedule_overview
    _, conflicts = schedule_overview(my_councils)
    return render_template('lecturer/council.html', my_councils=my_councils, active_rubric=active_rubric,my_evaluations=my_evaluations,council_conflicts=conflicts)


@lecturer_bp.route('/verification')
def verification():
    from flask import redirect
    return redirect('/profile/' + str(session['user_id']))
