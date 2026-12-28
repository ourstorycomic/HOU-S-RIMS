"""Bulk queries for the student directory; query count does not grow per student."""
from majors import canonical_major
from collections import defaultdict
from sqlalchemy import func
from models import db, User, Skill, Group, GroupMember, Topic, Batch


def mentor_loads(batch):
    if not batch:
        return {}
    return dict(db.session.query(Topic.mentor_id, func.count(Topic.id)).join(Batch).filter(
        Topic.status != 'rejected', Batch.status != 'hidden',
        Batch.academic_year == batch.academic_year).group_by(Topic.mentor_id).all())


def directory_rows(batch_id):
    students = User.query.filter(func.lower(User.role) == 'student').order_by(User.id).all()
    skills = defaultdict(list)
    for uid, name in db.session.query(Skill.student_id, Skill.name).all():
        skills[uid].append(name)
    query = Group.query
    if batch_id:
        query = query.filter_by(batch_id=batch_id)
    groups = query.order_by(Group.id).all()
    group_ids = [group.id for group in groups]
    members = defaultdict(set)
    student_groups = {}
    for group in groups:
        members[group.id].add(group.leader_id)
        student_groups.setdefault(group.leader_id, group.id)
    if group_ids:
        for gid, uid in db.session.query(GroupMember.group_id, GroupMember.student_id).filter(
                GroupMember.group_id.in_(group_ids), GroupMember.status.in_(['accepted', 'joined'])).all():
            members[gid].add(uid)
            student_groups.setdefault(uid, gid)
    result = []
    for user in students:
        gid = student_groups.get(user.id)
        count = len(members[gid]) if gid else 0
        status = 'full' if count >= 5 else 'open' if gid else 'seeking'
        result.append(dict(user=user, major=canonical_major(user.major) or 'Chưa cập nhật', skills=skills[user.id],
            has_group=bool(gid), group_status=status, group_member_count=count,
            group_status_label='Đã đủ nhóm' if status == 'full' else f'Nhóm còn chỗ ({count}/5)' if gid else 'Đang tìm nhóm'))
    return result
