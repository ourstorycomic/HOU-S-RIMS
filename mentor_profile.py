"""Public lecturer portfolio data, separate from student degree/major metadata."""
from flask import request, session
from sqlalchemy import or_
from sqlalchemy.orm import joinedload
from models import Batch, CouncilMember, Group, GroupMember, Topic, db
from business_rules import lecturer_research_interests, mentor_quota
from mentor_suggest import mentor_loads, get_department


def portfolio_context(mentor):
    active = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    year = session.get('academic_year') or (active.academic_year if active else '')
    load = mentor_loads(year).get(mentor.id, {'total': 0, 'approved': 0, 'pending': 0, 'awaiting_mentor': 0, 'pending_faculty': 0})
    councils = db.select(CouncilMember.council_id).where(CouncilMember.mentor_id == mentor.id)
    projects = (Topic.query.join(Batch).options(joinedload(Topic.batch))
        .filter(Batch.status != 'hidden', Topic.status == 'approved',
                or_(Topic.mentor_id == mentor.id, Topic.council_id.in_(councils)))
        .order_by(Topic.id.desc()))
    total = projects.count()
    pages = max(1, (total + 9) // 10)
    page = min(pages, max(1, request.args.get('projects_page', 1, type=int)))
    can_select = False
    change_topic = None
    if session.get('role') == 'student' and active:
        own_topic = (Topic.query.join(Group).join(GroupMember).filter(
            GroupMember.student_id == session['user_id'], GroupMember.status.in_(['accepted', 'joined']),
            Group.batch_id == active.id).first())
        can_select = own_topic is None or own_topic.status in ('pending', 'waiting_for_members', 'rejected')
        change_topic = own_topic.id if own_topic and can_select else None
    return dict(mentor_portfolio=dict(year=year, load=load, quota=mentor_quota(mentor),
        department=get_department(mentor), interests=lecturer_research_interests(mentor),
        projects=projects.offset((page-1)*10).limit(10).all(), total=total, page=page, pages=pages,
        can_select=can_select, change_topic=change_topic))
