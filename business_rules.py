"""Reusable validation and deletion rules shared by all workflow entry points."""
import json
import math
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from models import db, User, Group, GroupMember, Topic, Batch, UserSettings, AuditEvent

def now_local():
    return datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).replace(tzinfo=None)

def academic_year_error(value):
    if not isinstance(value,str) or not re.fullmatch(r'[1-9]\d{3}-[1-9]\d{3}',value) or int(value[5:]) != int(value[:4]) + 1:
        return 'Năm học có dạng YYYY-YYYY, hai năm liên tiếp.'
    current_year = now_local().year
    if int(value[:4]) < current_year:
        return f'Năm bắt đầu của năm học phải lớn hơn hoặc bằng năm hiện tại ({current_year}).'
    return None

def batch_registration_error(batch, at=None):
    if not batch:
        return 'Chưa có đợt NCKH để đăng ký. Vui lòng liên hệ Khoa.'
    if batch.status != 'active':
        return f'Đợt {batch.name} hiện không nhận đăng ký. Vui lòng chọn đợt khác hoặc liên hệ Khoa.'
    at = at or now_local()
    if batch.start_date and at < batch.start_date:
        return f'Đợt {batch.name} bắt đầu nhận đăng ký từ ngày {batch.start_date:%d/%m/%Y}.'
    if batch.end_date and at.date() > batch.end_date.date():
        return f'Đợt {batch.name} đã kết thúc đăng ký ngày {batch.end_date:%d/%m/%Y}. Vui lòng liên hệ Khoa để gia hạn.'
    return None

def settings_for(user_id):
    value = db.session.get(UserSettings, user_id)
    return json.loads(value.values_json) if value else {}

def save_settings(user_id, values):
    row = db.session.get(UserSettings, user_id)
    if not row:
        row = UserSettings(user_id=user_id, values_json='{}')
        db.session.add(row)
    merged = json.loads(row.values_json)
    merged.update(values)
    row.values_json = json.dumps(merged, ensure_ascii=False)

def mentor_quota(user):
    return int(settings_for(user.id).get('quota', os.getenv('MENTOR_MAX_TOPICS', '5')))

def mentor_count(mentor_id, batch_id, exclude_topic=None):
    batch = db.session.get(Batch, batch_id)
    query = Topic.query.join(Batch).filter(Topic.mentor_id == mentor_id, Topic.status != 'rejected', Batch.status != 'hidden')
    query = query.filter(Batch.academic_year == batch.academic_year) if batch else query.filter(Topic.batch_id == batch_id)
    if exclude_topic:
        query = query.filter(Topic.id != exclude_topic)
    return query.count()

def validate_mentor(mentor_id, batch_id, exclude_topic=None, topic=None):
    mentor = db.session.get(User, int(mentor_id))
    if not mentor or (mentor.role or '').lower() != 'lecturer':
        raise ValueError('Giảng viên hướng dẫn không hợp lệ.')
    # Serialize competing allocations on PostgreSQL; also prevent duplicate allocations per leader.
    User.query.filter_by(id=mentor.id).with_for_update().first()
    if mentor_count(mentor.id, batch_id, exclude_topic) >= mentor_quota(mentor):
        raise ValueError('Giảng viên đã đủ chỉ tiêu hướng dẫn. Vui lòng chọn giảng viên khác.')
    if topic:
        from mentor_suggest import suggest_mentors
        choices = suggest_mentors(topic, topic.batch.academic_year, include_all=False)
        if not any(c['id'] == mentor.id for c in choices):
            raise ValueError('Hướng nghiên cứu của giảng viên chưa phù hợp với đề tài.')
    return mentor

def validate_members(ids, batch_id, group_id=None):
    if len(ids) > 5:
        raise ValueError('Nhóm tối đa 5 thành viên, bao gồm trưởng nhóm.')
    for uid in sorted(ids):
        user = db.session.get(User, uid)
        if not user or (user.role or '').lower() != 'student':
            raise ValueError('Thành viên phải là sinh viên hợp lệ.')
        User.query.filter_by(id=uid).with_for_update().first()
        query = GroupMember.query.join(Group).filter(GroupMember.student_id == uid, Group.batch_id == batch_id,
            GroupMember.status.in_(['accepted', 'joined', 'pending', 'invited']))
        if group_id:
            query = query.filter(Group.id != group_id)
        if query.first():
            raise ValueError('Sinh viên đã tham gia hoặc có lời mời đang chờ ở nhóm khác trong đợt này.')

def group_confirmed(group):
    return group is not None and all(m.status in ('accepted', 'joined') for m in group.members)

def delete_topic_data(topic):
    from models import Submission, Progress, Milestone, Evaluation, Meeting, AvailabilitySlot, TopicRegistration
    for slot in AvailabilitySlot.query.join(Meeting, AvailabilitySlot.meeting_id == Meeting.id).filter(Meeting.topic_id == topic.id).all():
        slot.meeting_id = None
        slot.group_id = None
        slot.booked_by_id = None
        slot.booked_at = None
        slot.status = 'open'
    db.session.flush()
    milestones = [m.id for m in Milestone.query.filter_by(topic_id=topic.id).all()]
    from models import RoundMilestone, MilestonePolicy
    RoundMilestone.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    MilestonePolicy.query.filter(MilestonePolicy.milestone_id.in_(milestones)).delete(synchronize_session=False)
    Progress.query.filter(Progress.milestone_id.in_(milestones)).delete(synchronize_session=False)
    Submission.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    Evaluation.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    Meeting.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    Milestone.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    TopicRegistration.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    db.session.expire(topic)
    db.session.delete(topic)
    db.session.flush()

def audit(action, entity_type, entity_id, details=None):
    from flask import session, has_request_context
    db.session.add(AuditEvent(actor_id=session.get('user_id') if has_request_context() else None,
        action=action, entity_type=entity_type, entity_id=str(entity_id), details_json=json.dumps(details or {}, ensure_ascii=False, default=str)))

def finite_score(value, maximum):
    score = float(value)
    if not math.isfinite(score) or not 0 <= score <= maximum:
        raise ValueError(f'Điểm phải từ 0 đến {maximum}.')
    return score

def topic_progress(topic):
    """Workflow completion is distinct from acceptance quality and approval count."""
    from models import Submission,Progress,Milestone
    def approved(kind):
        row=Submission.query.filter_by(topic_id=topic.id,type=kind).order_by(Submission.version.desc(),Submission.id.desc()).first()
        return bool(row and row.status=='approved' and row.faculty_status=='approved')
    score=20 if topic.status=='approved' else 0
    score+=20 if approved('outline') else 0
    milestones=Milestone.query.filter_by(topic_id=topic.id).all()
    if milestones:
        values=[]
        for m in milestones:
            p=Progress.query.filter_by(milestone_id=m.id).order_by(Progress.updated_at.desc(),Progress.id.desc()).first()
            values.append(p.percentage if p else 0)
        score+=round(sum(values)/len(values)*0.3)
    score+=20 if approved('final') else 0
    score+=10 if topic.defense_status in ('passed','failed') else 0
    return min(100,max(0,score))
