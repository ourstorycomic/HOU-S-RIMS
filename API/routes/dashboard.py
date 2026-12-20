from sqlalchemy import func
from flask import Blueprint, jsonify
from models import Topic, Group, User

dashboard_bp = Blueprint('dashboard_api', __name__, url_prefix='/api/dashboard')

@dashboard_bp.route('/progress', methods=['GET'])
def get_progress_dashboard():
    """
    Get progress dashboard data
    ---
    tags:
      - Dashboard
    responses:
      200:
        description: Progress data
    """
    from flask import session
    from models import Batch
    current_year = session.get('academic_year')
    if not current_year or not Batch.query.filter(Batch.academic_year == current_year, Batch.status != 'hidden').first():
        active_b = Batch.query.filter_by(status='active').first()
        current_year = active_b.academic_year if active_b else '2025-2026'
    total = Topic.query.join(Batch).filter(Batch.academic_year == current_year).count()
    approved = Topic.query.join(Batch).filter(Topic.status=='approved', Batch.academic_year == current_year).count()
    pending = Topic.query.join(Batch).filter(Topic.status.in_(['pending', 'faculty_pending']), Batch.academic_year == current_year).count()
    rejected = Topic.query.join(Batch).filter(Topic.status=='rejected', Batch.academic_year == current_year).count()

    from business_rules import topic_progress,now_local
    topics=Topic.query.join(Batch).filter(Batch.academic_year==current_year,Batch.status!='hidden').all()
    progress_pct=round(sum(topic_progress(t) for t in topics)/len(topics)) if topics else 0
    on_track=sum(t.status=='approved' and all(m.deadline is None or m.deadline>=now_local() or m.status=='completed' for m in t.milestones) for t in topics)
    return jsonify({
        'overall_progress': progress_pct,
        'progress_kind': 'research_workflow',
        'topic_approval_percentage':round(approved/total*100) if total else 0,
        'topics_on_track': on_track,
        'topics_approved':approved,
        'topics_waiting_members':sum(t.status=='waiting_for_members' for t in topics),
        'topics_pending': pending,
        'topics_rejected': rejected
    }), 200

@dashboard_bp.route('/stats', methods=['GET'])
def get_stats():
    """
    Get system statistics
    ---
    tags:
      - Dashboard
    responses:
      200:
        description: System stats
    """
    from flask import session
    from models import Batch
    current_year = session.get('academic_year')
    if not current_year or not Batch.query.filter(Batch.academic_year == current_year, Batch.status != 'hidden').first():
        active_b = Batch.query.filter_by(status='active').first()
        current_year = active_b.academic_year if active_b else '2025-2026'
    
    total_topics = Topic.query.join(Batch).filter(Batch.academic_year == current_year).count()
    total_groups = Group.query.join(Batch).filter(Batch.academic_year == current_year).count()
    total_students = User.query.filter(func.lower(User.role) == 'student').count()
    total_mentors = User.query.filter(func.lower(User.role) == 'lecturer').count()
    
    return jsonify({
        'total_topics': total_topics,
        'total_groups': total_groups,
        'total_students': total_students,
        'total_mentors': total_mentors
    }), 200
