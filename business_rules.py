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

def academic_year_error(value, existing=None):
    if not isinstance(value,str) or not re.fullmatch(r'[1-9]\d{3}-[1-9]\d{3}',value) or int(value[5:]) != int(value[:4]) + 1:
        return 'Năm học có dạng YYYY-YYYY, hai năm liên tiếp.'
    if value == existing:
        return None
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

def registration_context(batch):
    error=batch_registration_error(batch) if batch else 'Khoa chưa mở đợt đăng ký NCKH. Vui lòng quay lại khi có thông báo triển khai.'
    return dict(batch_id=batch.id if batch else None,name=batch.name if batch else '',error=error or '',
        start_date=batch.start_date.strftime('%d/%m/%Y') if batch and batch.start_date else '',
        end_date=batch.end_date.strftime('%d/%m/%Y') if batch and batch.end_date else '',
        guidance_doc=batch.guidance_doc or '' if batch else '')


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


def normalize_research_interests(value):
    if isinstance(value, str):
        value = re.split(r'[,;\n]+', value)
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError('Nhập mỗi hướng nghiên cứu trên một dòng.')
    interests = []
    seen = set()
    for item in value:
        interest = ' '.join(item.split())
        if interest and interest.casefold() not in seen:
            interests.append(interest)
            seen.add(interest.casefold())
    if len(interests) > 20 or any(len(item) > 120 for item in interests):
        raise ValueError('Tối đa 20 hướng nghiên cứu, mỗi hướng không quá 120 ký tự.')
    return interests


def lecturer_research_interests(user, settings=None):
    settings = settings_for(user.id) if settings is None else settings
    if 'research_interests' in settings:
        return settings['research_interests']
    # Older lecturer profiles stored interests in the introduction.
    from communications import plain
    return [item.strip()[:120] for item in re.split(r'[,;\n]+', plain(user.bio or '')) if item.strip()][:20]


def mentor_quota(user, settings=None):
    settings = settings_for(user.id) if settings is None else settings
    return int(settings.get('quota', os.getenv('MENTOR_MAX_TOPICS', '5')))


def mentor_quotas(users):
    """Read directory quotas together; allocation checks still fetch fresh settings."""
    if not users:
        return {}
    rows = UserSettings.query.filter(UserSettings.user_id.in_([user.id for user in users])).all()
    settings = {row.user_id: json.loads(row.values_json) for row in rows}
    return {user.id: mentor_quota(user, settings.get(user.id, {})) for user in users}

MENTOR_ACCEPTED_STATUSES = ('faculty_pending', 'approved')


def mentor_count(mentor_id, batch_id, exclude_topic=None):
    batch = db.session.get(Batch, batch_id)
    query = Topic.query.join(Batch).filter(Topic.mentor_id == mentor_id, Topic.status.in_(MENTOR_ACCEPTED_STATUSES), Batch.status != 'hidden')
    query = query.filter(Batch.academic_year == batch.academic_year) if batch else query.filter(Topic.batch_id == batch_id)
    if exclude_topic:
        query = query.filter(Topic.id != exclude_topic)
    return query.count()

def validate_mentor(mentor_id, batch_id, exclude_topic=None, topic=None, confirm_research_mismatch=False):
    mentor = db.session.get(User, int(mentor_id))
    if not mentor or (mentor.role or '').lower() != 'lecturer':
        raise ValueError('Giảng viên hướng dẫn không hợp lệ.')
    # Serialize competing allocations on PostgreSQL; also prevent duplicate allocations per leader.
    User.query.filter_by(id=mentor.id).with_for_update().first()
    if mentor_count(mentor.id, batch_id, exclude_topic) >= mentor_quota(mentor):
        raise ValueError('Giảng viên đã đủ chỉ tiêu hướng dẫn. Vui lòng chọn giảng viên khác.')
    if topic and mentor.id != getattr(topic, 'mentor_id', None):
        from mentor_suggest import topic_research_field, research_fit
        field = topic_research_field(topic)
        if field and not research_fit(field, lecturer_research_interests(mentor))['matches_research'] and confirm_research_mismatch is not True:
            from werkzeug.exceptions import Conflict
            warning = Conflict(description='Hướng nghiên cứu của giảng viên khác với hướng nghiên cứu của đề tài. Bạn vẫn có thể tiếp tục sau khi xác nhận.')
            warning.api_code = 'MENTOR_RESEARCH_MISMATCH'
            raise warning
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
    if group is None:return False
    members=[member for member in group.members if member.status not in ('rejected','declined','cancelled')]
    return (1<=len(members)<=5 and any(m.student_id==group.leader_id for m in members)
            and all(m.status in ('accepted','joined') and m.student and m.student.role=='student' for m in members))


def synchronize_topic_decision(topic):
    from models import TopicRegistration
    for registration in TopicRegistration.query.filter_by(topic_id=topic.id).all():
        registration.mentor_id=topic.mentor_id
        registration.status=topic.status if topic.status!='waiting_for_members' else 'pending'
    from research_community import enroll_topic
    enroll_topic(topic)


def require_ungraded_topic(topic):
    """Lock the research record before changing the basis of a council evaluation."""
    from flask import abort
    from models import Evaluation
    topic = Topic.query.filter_by(id=topic.id).populate_existing().with_for_update().first()
    if topic is None:abort(404)
    if topic.defense_status in ('passed','failed') or Evaluation.query.filter_by(topic_id=topic.id).first():
        abort(409,description='Hồ sơ đã có phiếu chấm hoặc kết quả nghiệm thu; không thể thay đổi căn cứ đánh giá.')
    return topic


def require_roster_editable(group):
    from flask import abort
    Group.query.filter_by(id=group.id).with_for_update().first()
    topic = Topic.query.filter_by(group_id=group.id).with_for_update().first()
    if not group.batch or group.batch.status != 'active':
        abort(409,description='Đợt NCKH đã đóng; không thể thay đổi danh sách đăng ký.')
    if group.status == 'approved' or topic and (topic.status in ('faculty_pending','approved') or topic.council_id):
        abort(409,description='Danh sách nhóm đã chuyển phê duyệt; cần Khoa xử lý điều chỉnh hồ sơ chính thức.')
    return topic


def synchronize_pending_group(group, *, notify=False):
    """Recompute waiting-member state after a draft roster changes."""
    from models import TopicRegistration,Notification
    db.session.flush()
    topic = Topic.query.filter_by(group_id=group.id).first()
    if not topic or topic.status not in ('pending','waiting_for_members'):
        return topic
    previous = topic.status
    rows = GroupMember.query.filter(GroupMember.group_id==group.id,GroupMember.status.notin_(['rejected','declined','cancelled'])).all()
    topic.status = 'pending' if rows and all(row.status in ('accepted','joined') for row in rows) else 'waiting_for_members'
    for registration in TopicRegistration.query.filter_by(topic_id=topic.id).all():
        registration.mentor_id=topic.mentor_id
        registration.status='pending'
    if notify and previous=='waiting_for_members' and topic.status=='pending' and topic.mentor_id:
        message=f'Nhóm {group.name} đã xác nhận danh sách thành viên và gửi đề tài {topic.title} để giảng viên xem xét hướng dẫn.'
        db.session.add(Notification(user_id=topic.mentor_id,content=message))
        from email_utils import send_email_async
        mentor=db.session.get(User,topic.mentor_id)
        if mentor and mentor.email:send_email_async(mentor.email,'[HOU S-RIMS] Yêu cầu hướng dẫn đề tài',message)
    return topic


def select_pending_mentor(group,mentor_id,confirm_research_mismatch=False):
    from models import TopicRegistration
    topic=require_roster_editable(group)
    mentor=validate_mentor(mentor_id,group.batch_id,topic.id if topic else None,topic,confirm_research_mismatch)
    group.mentor_id=mentor.id
    group.status='pending_mentor'
    if topic:
        topic.mentor_id=mentor.id
        topic.status='pending' if group_confirmed(group) and not any(row.status in ('rejected','declined') for row in group.members) else 'waiting_for_members'
        for registration in TopicRegistration.query.filter_by(topic_id=topic.id).all():
            registration.mentor_id=mentor.id
            registration.status='pending'
    return mentor,topic

def delete_topic_data(topic):
    from models import Submission, Progress, Milestone, Evaluation, Meeting, AvailabilitySlot, TopicRegistration
    from models import MeetingAttachment, MeetingResponse
    for slot in AvailabilitySlot.query.join(Meeting, AvailabilitySlot.meeting_id == Meeting.id).filter(Meeting.topic_id == topic.id).all():
        slot.meeting_id = None
        slot.group_id = None
        slot.booked_by_id = None
        slot.booked_at = None
        slot.status = 'open'
    db.session.flush()
    milestones = [m.id for m in Milestone.query.filter_by(topic_id=topic.id).all()]
    from models import RoundMilestone, MilestonePolicy, RoundSubmission, SubmissionFile, SubmissionRoundTarget
    RoundMilestone.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    SubmissionRoundTarget.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    submission_ids=db.select(Submission.id).where(Submission.topic_id==topic.id)
    SubmissionFile.query.filter(SubmissionFile.submission_id.in_(submission_ids)).delete(synchronize_session=False)
    RoundSubmission.query.filter(RoundSubmission.submission_id.in_(submission_ids)).delete(synchronize_session=False)
    RoundSubmission.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    MilestonePolicy.query.filter(MilestonePolicy.milestone_id.in_(milestones)).delete(synchronize_session=False)
    Progress.query.filter(Progress.milestone_id.in_(milestones)).delete(synchronize_session=False)
    Submission.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    Evaluation.query.filter_by(topic_id=topic.id).delete(synchronize_session=False)
    meeting_ids = db.select(Meeting.id).where(Meeting.topic_id == topic.id)
    MeetingAttachment.query.filter(MeetingAttachment.meeting_id.in_(meeting_ids)).delete(synchronize_session=False)
    MeetingResponse.query.filter(MeetingResponse.meeting_id.in_(meeting_ids)).delete(synchronize_session=False)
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
    if isinstance(value, bool):
        raise ValueError('Điểm phải là số, không phải giá trị đúng hoặc sai.')
    try:
        score = float(value)
    except OverflowError:
        raise ValueError(f'Điểm phải là số hữu hạn từ 0 đến {maximum}.') from None
    if not math.isfinite(score) or not 0 <= score <= maximum:
        raise ValueError(f'Điểm phải từ 0 đến {maximum}.')
    return score

def milestone_progress(milestone):
    from models import Progress, SubmissionRoundTarget
    from submission_rounds import published, completed, latest_submission
    targets=[target for target in SubmissionRoundTarget.query.filter_by(milestone_id=milestone.id).all()
             if published(target.round) and target.round.lifecycle_status not in ('cancelled',)]
    if targets:
        return round(100*sum(completed(latest_submission(target.round_id,target.topic_id)) for target in targets)/len(targets))
    row=Progress.query.filter_by(milestone_id=milestone.id).order_by(Progress.updated_at.desc(),Progress.id.desc()).first()
    return row.percentage if row else 0


def council_grading_error(council, at=None):
    if not council.meeting_date:return 'Hội đồng chưa có ngày chấm. Khoa cần cập nhật lịch trước khi mở chấm điểm.'
    if (at or now_local()).date()<council.meeting_date:
        return f'Chưa đến ngày chấm. Hội đồng mở chấm từ ngày {council.meeting_date:%d/%m/%Y} (giờ Việt Nam).'
    return None


def topic_progress(topic):
    """Workflow completion is distinct from acceptance quality and approval count."""
    from models import Submission,Progress,Milestone
    def approved(kind):
        from submission_rounds import completed, latest_active_type
        row=latest_active_type(topic.id,kind)
        return completed(row)
    score=20 if topic.status=='approved' else 0
    score+=20 if approved('outline') else 0
    milestones=Milestone.query.filter_by(topic_id=topic.id).all()
    if milestones:
        values=[]
        for m in milestones:
            values.append(milestone_progress(m))
        score+=round(sum(values)/len(values)*0.3)
    score+=20 if approved('final') else 0
    score+=10 if topic.defense_status in ('passed','failed') else 0
    return min(100,max(0,score))
