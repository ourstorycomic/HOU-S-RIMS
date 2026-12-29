"""Submission campaigns: one policy, scoped targets, immutable submission versions."""
import json
import re
import unicodedata
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import abort
from sqlalchemy import func
from models import (db, User, Batch, Topic, Group, GroupMember, Submission, Milestone,
                    MilestonePolicy, ProgressRound, RoundMilestone, Notification,
                    SubmissionRound, SubmissionRoundTarget, SubmissionRoundDocument,
                    RoundSubmission, SubmissionFile, SubmissionRoundNotice)
from business_rules import now_local, audit
from html_safety import report_text_html
from document_names import document_filename

TYPE_LABELS = {'outline': 'Đề cương chi tiết', 'progress': 'Báo cáo tiến độ',
               'final': 'Báo cáo tổng kết', 'summary':'Báo cáo tóm tắt', 'slide': 'Slide & phụ lục','other':'Hồ sơ khác'}
EXTENSIONS = {'pdf', 'doc', 'docx', 'ppt', 'pptx', 'xls', 'xlsx', 'zip', 'txt'}
BLOCKED_EXTENSIONS = {'exe','com','msi','msix','scr','pif','dll','sys','cpl','bat','cmd','ps1','vbs','vbe','js','jse','mjs','cjs','html','htm','xhtml','svg','php','asp','aspx','jsp'}
MAX_REPORT_UPLOAD_MB = 45
DOCUMENT_KINDS = {'guideline': 'Văn bản triển khai', 'template': 'Biểu mẫu', 'reference': 'Tài liệu tham khảo'}


def parse_time(value):
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.strip())
        if result.tzinfo:
            result = result.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).replace(tzinfo=None)
        return result if 1900 <= result.year <= 9999 else None
    except ValueError:
        for fmt in ('%d/%m/%Y %H:%M', '%d/%m/%Y %H:%M:%S'):
            try:
                return datetime.strptime(value.strip(), fmt)
            except ValueError:
                pass
    return None


def default_requirements():
    return [dict(key='main', label='Báo cáo chính', required=True,
                 extensions=['docx', 'pdf', 'pptx', 'zip'], max_mb=None)]


def scope_name(user):
    if (user.role or '').lower() == 'admin':
        return None
    if (user.role or '').lower() != 'faculty' or not (user.faculty or '').strip():
        abort(403, description='Tài khoản Khoa cần được gán đơn vị quản lý.')
    return user.faculty.strip()


def faculty_key(value):
    text = ''.join(char for char in unicodedata.normalize('NFKD', value or '') if not unicodedata.combining(char)).casefold()
    text = re.sub(r'[^a-z0-9]+', ' ', text).strip()
    text = re.sub(r'^khoa\s+', '', text)
    return {'cntt': 'cong nghe thong tin'}.get(text, text)


def same_faculty(left, right):
    return bool(left and right and faculty_key(left) == faculty_key(right))


def topic_in_scope(user, topic):
    return (user.role or '').lower() == 'admin' or bool(
        topic.group and topic.group.leader and same_faculty(scope_name(user), topic.group.leader.faculty))


def can_manage(user, round):
    return (user.role or '').lower() == 'admin' or (
        (user.role or '').lower() == 'faculty' and same_faculty(scope_name(user), round.faculty))


def require_manager(user, round):
    if not can_manage(user, round):
        abort(403, description='Bạn chỉ được quản lý đợt nộp thuộc Khoa của mình.')


def target_access(user, target):
    topic = target.topic
    role = (user.role or '').lower()
    if role == 'admin':
        return True
    if role == 'faculty':
        return topic_in_scope(user, topic)
    if role == 'lecturer':
        return topic.mentor_id == user.id
    if role != 'student' or not topic.group:
        return False
    return topic.group.leader_id == user.id or any(
        member.student_id == user.id and member.status in ('accepted', 'joined') for member in topic.group.members)


def published(round, at=None):
    return round.status == 'published' and bool(round.publication_at and round.publication_at <= (at or now_local()))


def visible_to(user, round):
    if can_manage(user, round):
        return True
    return round.lifecycle_status != 'draft' and bool(round.publication_at and round.publication_at <= now_local()) and any(
        target_access(user, target) for target in round.targets)


def eligible_topics(user, batch_id):
    from models import Evaluation
    graded = {row[0] for row in db.session.query(Evaluation.topic_id).distinct()}
    rows = Topic.query.filter_by(batch_id=batch_id, status='approved').order_by(Topic.id).all()
    return [topic for topic in rows if topic.group and topic_in_scope(user, topic)
            and topic.id not in graded and topic.defense_status not in ('passed','failed')]


def validate_requirements(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 8:
        raise ValueError('Cần từ 1 đến 8 mục hồ sơ, bao gồm báo cáo chính.')
    result, keys = [], set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError('Mục hồ sơ không hợp lệ.')
        key, label = item.get('key'), item.get('label')
        if not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,39}', key) or key in keys:
            raise ValueError('Mã mục hồ sơ phải khác nhau và chỉ chứa chữ thường, số, dấu gạch dưới.')
        if not isinstance(label, str) or not 2 <= len(label.strip()) <= 150:
            raise ValueError('Tên mục hồ sơ phải có từ 2 đến 150 ký tự.')
        extensions = item.get('extensions')
        size = item.get('max_mb')
        if not isinstance(extensions, list) or not 1 <= len(extensions) <= 20:
            raise ValueError('Chọn định dạng tệp hợp lệ cho mỗi mục hồ sơ.')
        normalized = []
        for ext in extensions:
            if not isinstance(ext, str):
                raise ValueError('Định dạng tệp không hợp lệ.')
            ext = ext.strip().lower().removeprefix('.')
            if not re.fullmatch(r'[a-z0-9]{1,12}(?:\.[a-z0-9]{1,12}){0,2}',ext) or ext.rsplit('.',1)[-1] in BLOCKED_EXTENSIONS:
                raise ValueError('Định dạng không hợp lệ hoặc không được hỗ trợ để nộp hồ sơ: ' + ext)
            normalized.append(ext)
        if size == '':
            size = None
        if size is not None and (type(size) is not int or not 1 <= size <= MAX_REPORT_UPLOAD_MB):
            raise ValueError('Giới hạn riêng phải từ 1 đến 45 MB, hoặc để trống.')
        if type(item.get('required')) is not bool:
            raise ValueError('Cần xác định mục hồ sơ bắt buộc.')
        keys.add(key)
        result.append(dict(key=key, label=label.strip(), required=item['required'],
                           extensions=sorted(set(normalized)), max_mb=size))
    if 'main' not in keys or not next(item for item in result if item['key'] == 'main')['required']:
        raise ValueError('Báo cáo chính (main) phải là mục bắt buộc.')
    return result


def validated_config(user, data, existing=None):
    if not isinstance(data, dict):
        raise ValueError('Nội dung biểu mẫu không hợp lệ.')
    from input_validation import ROUND_CONFIG_FIELDS, validate_field, validate_json_values
    validate_json_values(data)
    for key, rule in ROUND_CONFIG_FIELDS.items():
        if key in data:
            validate_field(data[key], rule)
    base = round_dict(existing) if existing else {}
    merged = {**base, **data}
    name = merged.get('name', '')
    if not isinstance(name, str) or not 3 <= len(name.strip()) <= 150:
        raise ValueError('Tên đợt nộp phải có từ 3 đến 150 ký tự.')
    try:
        batch = db.session.get(Batch, int(merged.get('batch_id', 0)))
    except (TypeError, ValueError):
        batch = None
    if not batch or batch.status != 'active':
        raise ValueError('Chọn đợt NCKH đang hoạt động.')
    kind = merged.get('report_type', 'progress')
    if not isinstance(kind, str) or kind not in TYPE_LABELS:
        raise ValueError('Loại báo cáo không hợp lệ.')
    opens, deadline = parse_time(merged.get('opens_at')), parse_time(merged.get('deadline'))
    review = parse_time(merged.get('review_deadline')) if merged.get('review_deadline') else None
    if not opens or not deadline or deadline <= opens:
        raise ValueError('Hạn nộp phải sau thời điểm bắt đầu nhận hồ sơ.')
    if not existing and deadline <= now_local():
        raise ValueError('Hạn nộp của đợt mới phải ở tương lai.')
    if merged.get('review_deadline') and (not review or review < deadline):
        raise ValueError('Hạn xét duyệt phải lớn hơn hoặc bằng hạn nộp.')
    flow = merged.get('review_flow', 'mentor_faculty')
    submitter = merged.get('submitter_role', 'members')
    if flow not in ('mentor', 'mentor_faculty') or submitter not in ('leader', 'members'):
        raise ValueError('Quy trình duyệt hoặc quyền đại diện nhóm không hợp lệ.')
    if merged.get('faculty') is not None and not isinstance(merged.get('faculty'), str):
        raise ValueError('Đơn vị áp dụng không hợp lệ.')
    from faculty_scope import FACULTY_NAME, is_cntt
    faculty = scope_name(user)
    if faculty and not is_cntt(faculty):
        abort(403, description='Cổng triển khai nội bộ CNTT.')
    if data.get('faculty') and not is_cntt(data['faculty']):
        abort(403, description='Chỉ được triển khai trong CNTT.')
    faculty = FACULTY_NAME
    result = dict(name=name.strip(), batch_id=batch.id, report_type=kind, faculty=faculty,
                  opens_at=opens, deadline=deadline, review_deadline=review,
                  review_flow=flow, submitter_role=submitter)
    for key, default in [('required', True), ('allow_late', False), ('allow_resubmission', True)]:
        value = merged.get(key, default)
        if type(value) is not bool:
            raise ValueError('Các tùy chọn phải là giá trị bật/tắt hợp lệ.')
        result[key] = value
    for key, limit in [('description', 10000), ('content_requirements', 10000), ('contact', 300)]:
        value = merged.get(key, '')
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f'Nội dung {key} tối đa {limit} ký tự.')
        result[key] = report_text_html(value) if key in ('description', 'content_requirements') else value.strip()
        if len(result[key]) > limit:
            raise ValueError(f'Nội dung {key} tối đa {limit} ký tự, gồm định dạng.')
    requirements = validate_requirements(merged.get('file_requirements', default_requirements()))
    result['file_requirements_json'] = json.dumps(requirements, ensure_ascii=False)
    days = merged.get('reminder_days', [3, 1])
    if not isinstance(days, list) or any(type(day) is not int or not 1 <= day <= 30 for day in days):
        raise ValueError('Nhắc hạn phải là số ngày từ 1 đến 30.')
    result['reminder_days_json'] = json.dumps(sorted(set(days), reverse=True))
    return result


def select_topics(user, config, ids=None):
    topics = eligible_topics(user, config['batch_id'])
    if config.get('faculty'):
        topics = [topic for topic in topics if same_faculty(topic.group.leader.faculty, config['faculty'])]
    if ids is not None:
        if not isinstance(ids, list) or not ids or any(type(id) is not int for id in ids) or len(set(ids)) != len(ids):
            raise ValueError('Chọn ít nhất một đề tài hợp lệ, không trùng nhau.')
        chosen = [topic for topic in topics if topic.id in ids]
        if len(chosen) != len(ids):
            abort(403, description='Danh sách có đề tài chưa duyệt hoặc nằm ngoài phạm vi quản lý.')
        topics = chosen
    if not topics:
        raise ValueError('Chưa có đề tài đã phê duyệt trong phạm vi được chọn.')
    return topics


def set_targets(round, topics):
    existing = {target.topic_id for target in round.targets}
    for topic in topics:
        if topic.id in existing:
            continue
        target = SubmissionRoundTarget(round=round, topic=topic)
        db.session.add(target)


def create_round(user, data):
    config = validated_config(user, data)
    topics = select_topics(user, config, data.get('topic_ids'))
    round = SubmissionRound(**config, created_by_id=user.id, status='draft', revision=1)
    db.session.add(round)
    set_targets(round, topics)
    db.session.flush()
    audit('create_submission_round', 'submission_round', round.id, {'topics': [topic.id for topic in topics]})
    return round


def update_round(user, round, data, *, notify=True):
    require_manager(user, round)
    if round.is_deleted or round.status in ('cancelled', 'archived'):
        raise ValueError('Đợt đã hủy hoặc lưu trữ không thể chỉnh sửa.')
    config = validated_config(user, data, round)
    if round.status != 'draft':
        if len(str(data.get('reason', '')).strip()) < 5:
            raise ValueError('Cần ghi lý do thay đổi đợt đã công bố (ít nhất 5 ký tự).')
        for key in ('batch_id', 'report_type', 'faculty', 'review_flow', 'required', 'submitter_role'):
            if getattr(round, key) != config[key]:
                raise ValueError('Đợt đã công bố không thể đổi phạm vi, loại báo cáo hoặc luồng duyệt; hãy tạo đợt mới.')
        if 'topic_ids' in data:
            raise ValueError('Dùng thao tác Bổ sung đề tài để thêm đối tượng sau công bố.')
        if RoundSubmission.query.filter_by(round_id=round.id).first() and config['file_requirements_json'] != round.file_requirements_json:
            raise ValueError('Đợt đã có bài nộp: giữ nguyên cấu trúc hồ sơ và cập nhật hướng dẫn bằng văn bản.')
        round.revision += 1
    elif 'topic_ids' in data or config['batch_id'] != round.batch_id or config['faculty'] != round.faculty:
        topics = select_topics(user, config, data.get('topic_ids'))
        round.targets.clear()
        db.session.flush()
        set_targets(round, topics)
    for key, value in config.items():
        setattr(round, key, value)
    round.updated_at = datetime.utcnow()
    sync_milestones(round)
    audit('update_submission_round', 'submission_round', round.id,
          {'revision': round.revision, 'reason': data.get('reason', '')})
    if notify and published(round):
        notify_round(round, f'update:{round.revision}', 'Đã cập nhật yêu cầu / thời hạn', data.get('reason', ''))


def sync_milestones(round):
    if round.report_type != 'progress' or round.status == 'draft':
        return
    for target in round.targets:
        milestone = db.session.get(Milestone, target.milestone_id) if target.milestone_id else None
        if not milestone:
            milestone = Milestone(topic_id=target.topic_id, name=round.name[:100], deadline=round.deadline,
                                  description=round.description, status='pending')
            db.session.add(milestone)
            db.session.flush()
            target.milestone_id = milestone.id
            db.session.add(MilestonePolicy(milestone_id=milestone.id, required=round.required))
        else:
            milestone.name, milestone.deadline, milestone.description = round.name[:100], round.deadline, round.description


def publish_round(user, round, publication_at=None):
    require_manager(user, round)
    if round.status != 'draft':
        raise ValueError('Chỉ có thể công bố bản nháp một lần.')
    if not report_text_html(round.description) or not report_text_html(round.content_requirements) or not round.contact:
        raise ValueError('Điền mô tả, nội dung cần báo cáo và đầu mối hỗ trợ trước khi công bố.')
    if round.deadline <= now_local():
        raise ValueError('Không thể công bố đợt có hạn nộp đã qua.')
    when = parse_time(publication_at) if publication_at else now_local()
    if not when or (when > now_local() and when > round.opens_at):
        raise ValueError('Thời điểm công bố phải trước hoặc bằng thời điểm mở nhận.')
    for target in round.targets:
        from business_rules import require_ungraded_topic
        require_ungraded_topic(target.topic)
        if target.topic.status != 'approved' or not topic_in_scope(user, target.topic):
            raise ValueError('Có đề tài không còn đủ điều kiện hoặc đã chuyển Khoa; cần cập nhật bản nháp.')
    round.status, round.publication_at = 'published', when
    sync_milestones(round)
    audit('publish_submission_round', 'submission_round', round.id, {'publication_at': when})
    if when <= now_local():
        notify_round(round, 'publish', 'Triển khai đợt nộp báo cáo')


def round_recipients(targets):
    recipients = set()
    for target in targets:
        topic = target.topic
        if topic.mentor_id:
            recipients.add(topic.mentor_id)
        if topic.group:
            recipients.add(topic.group.leader_id)
            recipients.update(member.student_id for member in topic.group.members if member.status in ('accepted', 'joined'))
    return recipients


def notify_round(round, key, title, detail='', targets=None):
    from email_utils import enqueue_mail
    from report_notices import notice_body, notice_plain, MAIL_CATEGORY
    recipients = round_recipients(targets if targets is not None else round.targets)
    count = 0
    for uid in sorted(recipients):
        if SubmissionRoundNotice.query.filter_by(round_id=round.id, user_id=uid, event_key=key).first():
            continue
        user = db.session.get(User, uid)
        if not user:
            continue
        body = notice_body(round, title, detail, user.role)
        db.session.add(SubmissionRoundNotice(round_id=round.id, user_id=uid, event_key=key))
        db.session.add(Notification(user_id=uid, content=body))
        if user.email:
            enqueue_mail(user.email, '[HOU S-RIMS] ' + title + ': ' + round.name, notice_plain(body), body,
                         category=MAIL_CATEGORY, reference=dict(round_id=round.id, user_id=uid, event_key=key))
        count += 1
    return count


def latest_submission(round_id, topic_id):
    return Submission.query.join(RoundSubmission).filter(RoundSubmission.round_id == round_id,
        RoundSubmission.topic_id == topic_id).order_by(RoundSubmission.version.desc()).first()


def latest_active_type(topic_id, report_type):
    rows = Submission.query.filter_by(topic_id=topic_id, type=report_type).order_by(Submission.submitted_at.desc(), Submission.id.desc()).all()
    return next((sub for sub in rows if not sub.round_link or sub.round_link.round.lifecycle_status not in ('draft', 'cancelled')), None)


def completed(submission):
    return bool(submission and submission.status == 'approved' and submission.faculty_status != 'revision_required' and (
        submission.round_link and submission.round_link.round.review_flow == 'mentor' or submission.faculty_status == 'approved'))


def council_report_readiness(topic):
    """Council admission requires explicit faculty approval of every announced target."""
    if topic.status != 'approved':
        return dict(eligible=False, reason='Đề tài chưa được Khoa phê duyệt chính thức.', rounds=[],
                    round_count=0, faculty_approved_count=0)
    targets = SubmissionRoundTarget.query.join(SubmissionRound).filter(
        SubmissionRoundTarget.topic_id == topic.id,
        SubmissionRound.status.in_(('published', 'archived', 'deleted_archived')),
        SubmissionRound.publication_at <= now_local()).order_by(SubmissionRound.id).all()
    if not targets:
        return dict(eligible=False, reason='Chưa có đợt nộp báo cáo đã công bố áp dụng cho nhóm.', rounds=[],
                    round_count=0, faculty_approved_count=0)
    links = db.session.query(RoundSubmission, Submission).join(Submission,
        RoundSubmission.submission_id == Submission.id).filter(RoundSubmission.topic_id == topic.id,
        RoundSubmission.round_id.in_([target.round_id for target in targets])).order_by(
            RoundSubmission.round_id, RoundSubmission.version.desc()).populate_existing().all()
    latest = {}
    for link, sub in links:
        latest.setdefault(link.round_id, (link, sub))
    rows, blockers = [], []
    for target in targets:
        entry = latest.get(target.round_id)
        sub = entry[1] if entry else None
        if not sub:
            state, label = 'not_submitted', 'Chưa nộp báo cáo'
        elif sub.status == 'revision_required' or sub.faculty_status == 'revision_required':
            state, label = 'revision_required', 'Báo cáo đang bị yêu cầu chỉnh sửa'
        elif sub.status != 'approved':
            state, label = 'pending_mentor', 'Báo cáo chưa được GVHD phê duyệt'
        elif sub.faculty_status != 'approved':
            state, label = 'pending_faculty', 'Báo cáo chưa được Khoa phê duyệt'
        else:
            state, label = 'approved', 'Khoa đã phê duyệt'
        rows.append(dict(round_id=target.round_id, name=target.round.name, state=state, label=label,
                         submission_id=sub.id if sub else None, version=entry[0].version if entry else None))
        if state != 'approved':
            blockers.append(f'"{target.round.name}": {label.lower()}')
    reason = 'Đủ điều kiện: Khoa đã duyệt báo cáo của tất cả đợt đã công bố áp dụng cho nhóm.'
    if blockers:
        reason = '; '.join(blockers[:3]) + (f'; và {len(blockers)-3} đợt chưa hoàn thành khác.' if len(blockers)>3 else '.')
    return dict(eligible=not blockers, reason=reason, rounds=rows, round_count=len(rows),
                faculty_approved_count=sum(row['state'] == 'approved' for row in rows))


def effective_deadline(target, latest=None):
    dates = [target.round.deadline]
    if target.extension_deadline:
        dates.append(target.extension_deadline)
    if latest and (latest.status == 'revision_required' or latest.faculty_status == 'revision_required') and target.revision_deadline:
        dates.append(target.revision_deadline)
    return max(dates)


def submission_error(user, target, at=None):
    round, at = target.round, at or now_local()
    if not published(round, at):
        return 'Đợt nộp chưa công bố hoặc đã đóng / hủy.'
    if target.topic.status != 'approved':
        return 'Đề tài phải được Khoa phê duyệt trước khi nộp.'
    from models import Evaluation
    if target.topic.defense_status in ('passed', 'failed') or Evaluation.query.filter_by(topic_id=target.topic_id).first():
        return 'Hồ sơ đã có phiếu chấm hoặc kết quả nghiệm thu; không thể thay đổi căn cứ đánh giá.'
    if round.report_type == 'final' and not completed(latest_active_type(target.topic_id, 'outline')):
        return 'Cần đề cương mới nhất được phê duyệt trước khi nộp tổng kết.'
    if at < round.opens_at:
        return f'Đợt bắt đầu nhận từ {round.opens_at:%d/%m/%Y %H:%M}.'
    if user.role.lower() != 'student' or not target_access(user, target):
        return 'Chỉ thành viên hợp lệ của nhóm mới được nộp bài.'
    if round.submitter_role == 'leader' and target.topic.group.leader_id != user.id:
        return 'Đợt này chỉ cho phép trưởng nhóm nộp thay mặt nhóm.'
    latest = latest_submission(round.id, target.topic_id)
    needs_revision = latest and (latest.status == 'revision_required' or latest.faculty_status == 'revision_required')
    if latest and not round.allow_resubmission and not needs_revision:
        return 'Nhóm đã nộp; đợt này chỉ cho nộp lại khi có yêu cầu chỉnh sửa.'
    if at > effective_deadline(target, latest) and not round.allow_late:
        return 'Đã hết hạn nộp. Liên hệ Khoa để được gia hạn.'
    return None


def round_dict(round, user=None, target=None):
    iso = lambda value: value.isoformat(timespec='minutes') if value else None
    latest = latest_submission(round.id, target.topic_id) if target else None
    deadline = effective_deadline(target, latest) if target else round.deadline
    at = now_local()
    state = 'deleted' if round.is_deleted else round.status
    if round.status == 'published':
        state = 'scheduled' if not published(round, at) else 'upcoming' if at < round.opens_at else 'closed' if at > deadline else 'open'
    return dict(id=round.id, name=round.name, batch_id=round.batch_id, batch_name=round.batch.name,
        academic_year=round.batch.academic_year, report_type=round.report_type, type_label=TYPE_LABELS[round.report_type],
        faculty=round.faculty, description=report_text_html(round.description), content_requirements=report_text_html(round.content_requirements),
        contact=round.contact, opens_at=iso(round.opens_at), deadline=iso(round.deadline),
        effective_deadline=iso(deadline), review_deadline=iso(round.review_deadline), publication_at=iso(round.publication_at),
        status=round.status, state=state, deleted=round.is_deleted, lifecycle_status=round.lifecycle_status,
        accepting_submissions=bool(published(round, at) and at >= round.opens_at and (at <= deadline or round.allow_late)),
        review_flow=round.review_flow, required=round.required,
        allow_late=round.allow_late, allow_resubmission=round.allow_resubmission, submitter_role=round.submitter_role,
        file_requirements=json.loads(round.file_requirements_json), reminder_days=json.loads(round.reminder_days_json),
        revision=round.revision, target_count=len(round.targets), can_manage=bool(user and can_manage(user, round)),
        documents=[dict(id=doc.id, kind=doc.kind, kind_label=DOCUMENT_KINDS[doc.kind], name=document_filename(doc),
                        size_bytes=doc.size_bytes, revision=doc.revision, active=doc.active,
                        url=f'/api/submission-rounds/documents/{doc.id}/download') for doc in round.documents if doc.active],
        topic_id=target.topic_id if target else None, milestone_id=target.milestone_id if target else None,
        revision_deadline=iso(target.revision_deadline) if target else None,
        extension_deadline=iso(target.extension_deadline) if target else None,
        submission_error=submission_error(user, target) if user and target and user.role.lower() == 'student' else None,
        latest_submission_id=latest.id if latest else None, completed=completed(latest))


def validate_file(file, requirement):
    if not file or not file.filename:
        if requirement['required']:
            raise ValueError('Thiếu hồ sơ bắt buộc: ' + requirement['label'])
        return None
    if len(file.filename) > 255:
        raise ValueError('Tên tệp tối đa 255 ký tự.')
    extension = next((ext for ext in sorted(requirement['extensions'],key=len,reverse=True)
                      if file.filename.lower().endswith('.'+ext)), None)
    if not extension:
        raise ValueError(f'{requirement["label"]}: chỉ nhận {", ".join(requirement["extensions"])}.')
    file.stream.seek(0, 2)
    size = file.stream.tell()
    file.stream.seek(0)
    limit = requirement.get('max_mb') or MAX_REPORT_UPLOAD_MB
    if not 0 < size <= limit * 1024 * 1024:
        raise ValueError(f'{requirement["label"]}: tệp phải có nội dung, tối đa {limit} MB.')
    # Known containers use the same content checks as legacy uploads. Custom
    # extensions remain available when a campaign explicitly allows them.
    known = {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'zip', 'txt',
             'png', 'jpg', 'jpeg', 'webp', 'gif', 'rar', '7z', 'mp4', 'webm', 'ogg'}
    if extension in known:
        from storage import prepare_upload
        try:
            prepare_upload(file, {'.' + extension})
        finally:
            file.stream.seek(0)
    return size


def save_file(file, namespace):
    from storage import upload_directory
    from upload_store import write_upload
    extension = Path(file.filename).suffix.lower()
    name = uuid4().hex + extension
    path = upload_directory(namespace) / name
    write_upload(path, file.read())
    return name, path


def review_target(submission, user, data, *, faculty_confirmation=False):
    link = submission.round_link
    if not link:
        return None
    round = SubmissionRound.query.filter_by(id=link.round_id).populate_existing().with_for_update().one()
    target = SubmissionRoundTarget.query.filter_by(round_id=round.id, topic_id=submission.topic_id).with_for_update().one()
    db.session.refresh(submission)
    if not target_access(user, target):
        abort(403, description='Bài nộp nằm ngoài phạm vi phụ trách.')
    if data.get('status') and user.id != submission.topic.mentor_id:
        abort(403, description='Bước xét duyệt chuyên môn do GVHD phụ trách thực hiện.')
    if faculty_confirmation and 'review_token' in data:
        from faculty_report_reviews import review_token
        if data['review_token'] != review_token(submission):
            abort(409, description='Hồ sơ vừa được xử lý hoặc thay đổi. Làm mới danh sách trước khi duyệt.')
    archived_confirmation = (faculty_confirmation and round.status == 'archived' and round.review_flow == 'mentor'
        and user.role.lower() in ('faculty', 'admin') and data.get('faculty_status') == 'approved'
        and submission.status == 'approved' and submission.faculty_status == 'not_required')
    if round.is_deleted or round.status in ('draft', 'cancelled') or (round.status == 'archived' and not archived_confirmation):
        raise ValueError('Đợt chưa công bố, đã hủy hoặc đã lưu trữ.')
    if latest_submission(round.id, submission.topic_id).id != submission.id:
        raise ValueError('Chỉ được xét duyệt phiên bản mới nhất của đợt nộp này.')
    revision = data.get('status') == 'revision_required' or data.get('faculty_status') == 'revision_required'
    if revision:
        deadline = parse_time(data.get('revision_deadline')) if data.get('revision_deadline') else now_local() + timedelta(days=7)
        if not deadline or deadline <= now_local():
            raise ValueError('Hạn nộp lại phải ở tương lai.')
        target.revision_deadline = deadline
        audit('request_report_revision', 'submission', submission.id, {'deadline': deadline})
    return target


def import_legacy_round(legacy):
    existing = SubmissionRound.query.filter_by(legacy_progress_round_id=legacy.id).first()
    if existing:
        return existing
    mappings = RoundMilestone.query.filter_by(round_id=legacy.id).all()
    topics = [db.session.get(Topic, row.topic_id) for row in mappings]
    faculties = {topic.group.leader.faculty for topic in topics if topic and topic.group and topic.group.leader}
    publication = (legacy.created_at or datetime.utcnow()) + timedelta(hours=7)
    round = SubmissionRound(name=legacy.name, batch_id=legacy.batch_id, report_type='progress',
        faculty=next(iter(faculties)) if len(faculties) == 1 else None, description=legacy.description or '',
        content_requirements='Thực hiện báo cáo theo cột mốc đã được Khoa triển khai.', contact='Liên hệ Khoa / GVHD',
        opens_at=min(publication, legacy.deadline - timedelta(minutes=1)), deadline=legacy.deadline,
        publication_at=publication, status='published', required=legacy.required, review_flow='mentor_faculty',
        allow_late=False, allow_resubmission=True, submitter_role='members', revision=1,
        file_requirements_json=json.dumps(default_requirements()), legacy_progress_round_id=legacy.id)
    db.session.add(round)
    db.session.flush()
    for mapping in mappings:
        db.session.add(SubmissionRoundTarget(round_id=round.id, topic_id=mapping.topic_id, milestone_id=mapping.milestone_id))
        submissions = Submission.query.filter_by(topic_id=mapping.topic_id, milestone_id=mapping.milestone_id, type='progress').order_by(Submission.submitted_at, Submission.id).all()
        for version, sub in enumerate(submissions, 1):
            if sub.round_link:
                continue
            db.session.add(RoundSubmission(submission_id=sub.id, round_id=round.id, topic_id=sub.topic_id, version=version,
                is_late=sub.submitted_at + timedelta(hours=7) > round.deadline, configuration_revision=1,
                requirements_snapshot_json=round.file_requirements_json))
    db.session.flush()
    for uid in round_recipients(round.targets):
        db.session.add(SubmissionRoundNotice(round_id=round.id, user_id=uid, event_key='publish'))
    return round


def migrate_legacy_rounds():
    for legacy in ProgressRound.query.order_by(ProgressRound.id).all():
        import_legacy_round(legacy)
    db.session.flush()


def dispatch_round_reminders():
    """Called by the maintenance job; notices and mail outbox commit together."""
    total = 0
    at = now_local()
    for round in SubmissionRound.query.filter_by(status='published').with_for_update().all():
        if not published(round, at):
            continue
        total += notify_round(round, 'publish', 'Triển khai đợt nộp báo cáo')
        for target in round.targets:
            latest = latest_submission(round.id, target.topic_id)
            if latest and latest.status != 'revision_required' and latest.faculty_status != 'revision_required':
                continue
            deadline = effective_deadline(target, latest)
            remaining = (deadline - at).total_seconds() / 86400
            for days in json.loads(round.reminder_days_json):
                if days - 1 < remaining <= days:
                    key = f'remind:{target.topic_id}:{deadline.isoformat()}:{days}'
                    total += notify_round(round, key, 'Nhắc hạn nộp báo cáo', f'Hạn của nhóm: {deadline:%d/%m/%Y %H:%M}.', [target])
    db.session.commit()
    return total
