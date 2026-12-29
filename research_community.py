"""One shared discussion for Faculty and participants in officially approved topics.

Membership rows record enrollment/read position, never grant access by themselves.
Every read, write and file download rechecks the current approved affiliations.
"""
from datetime import datetime
from sqlalchemy import select, union, update, func
from models import db, User, Topic, Group, GroupMember, ResearchCommunityMember, ResearchCommunityMessage

NAME = 'NCKH chung'


def eligible_ids():
    approved = Topic.status == 'approved'
    return union(
        select(User.id).where(User.role.in_(('faculty', 'admin'))),
        select(User.id).join(Topic, Topic.mentor_id == User.id).where(approved, User.role == 'lecturer'),
        select(User.id).join(Group, Group.leader_id == User.id).join(Topic, Topic.group_id == Group.id)
        .where(approved, User.role == 'student'),
        select(User.id).join(GroupMember, GroupMember.student_id == User.id)
        .join(Topic, Topic.group_id == GroupMember.group_id)
        .where(approved, User.role == 'student', GroupMember.status.in_(('accepted', 'joined'))),
    ).subquery()


def can_access(user):
    ids = eligible_ids()
    return bool(user and db.session.query(ids.c.id).filter(ids.c.id == user.id).first())


def enroll(user_ids):
    """Idempotent and part of the caller's transaction, including approval rollback."""
    ids = sorted(set(uid for uid in user_ids if uid))
    if not ids:
        return
    dialect = db.session.get_bind().dialect.name
    if dialect == 'postgresql':
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    statement = insert(ResearchCommunityMember).values([
        dict(user_id=uid, joined_at=datetime.utcnow(), last_read_message_id=0) for uid in ids
    ]).on_conflict_do_nothing(index_elements=['user_id'])
    db.session.execute(statement)


def enroll_topic(topic):
    if topic.status != 'approved' or not topic.group:
        return
    participants = [topic.mentor_id, topic.group.leader_id]
    participants.extend(m.student_id for m in topic.group.members if m.status in ('accepted', 'joined'))
    enroll(participants)


def backfill():
    """Include approvals made before this feature and Faculty accounts."""
    enroll(db.session.scalars(select(eligible_ids().c.id)).all())


def member_for(user):
    member = db.session.get(ResearchCommunityMember, user.id)
    if member is None:
        enroll([user.id])
        db.session.commit()
        member = db.session.get(ResearchCommunityMember, user.id)
    return member


def summary(user):
    if not can_access(user):
        return None
    member = member_for(user)
    last = ResearchCommunityMessage.query.order_by(ResearchCommunityMessage.id.desc()).first()
    unread = ResearchCommunityMessage.query.filter(
        ResearchCommunityMessage.id > member.last_read_message_id,
        ResearchCommunityMessage.sender_id != user.id).count()
    from communications import plain
    return dict(id='community', name=NAME, unread_count=unread,
                last_message=plain(last.content)[:120] if last else '', last_message_id=last.id if last else 0,
                member_count=db.session.scalar(select(func.count()).select_from(eligible_ids())))


def mark_read(user, last_id):
    member_for(user)
    db.session.execute(update(ResearchCommunityMember).where(
        ResearchCommunityMember.user_id == user.id,
        ResearchCommunityMember.last_read_message_id < last_id).values(last_read_message_id=last_id))
    db.session.commit()
