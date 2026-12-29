"""Round-specific faculty queues and immutable review decisions."""
import json
from datetime import datetime, timedelta

from flask import abort
from models import (db, Topic, User, Submission, SubmissionRound, SubmissionRoundTarget,
                    RoundSubmission, AuditEvent)
from submission_rounds import TYPE_LABELS, can_manage, target_access, topic_in_scope, visible_to, round_dict
from html_safety import report_text_html


def review_key(sub):
    return f'round:{sub.round_link.round_id}' if sub.round_link else f'legacy:{sub.type}:{sub.milestone_id or 0}'


def review_token(sub):
    return json.dumps([sub.id, sub.status, sub.faculty_status,
                       sub.faculty_reviewed_at.isoformat() if sub.faculty_reviewed_at else None], separators=(',', ':'))


def vn_time(value):
    return (value + timedelta(hours=7)).isoformat(timespec='microseconds') if value else None


def newest(rows):
    return max(rows, key=lambda sub: (sub.round_link.version if sub.round_link else sub.version or 1,
                                     sub.submitted_at or datetime.min, sub.id)) if rows else None


def topic_entries(topic):
    grouped = {}
    for sub in topic.submissions:
        grouped.setdefault(review_key(sub), []).append(sub)
    entries = []
    for key, rows in grouped.items():
        sub = newest(rows)
        if sub.status == 'revision_required' or sub.faculty_status == 'revision_required':
            state, label = 'revision_required', 'Cần chỉnh sửa'
        elif sub.status != 'approved':
            state, label = 'awaiting_mentor', 'Chờ GVHD duyệt'
        elif sub.faculty_status == 'approved':
            state, label = 'approved', 'Khoa đã duyệt'
        else:
            state, label = 'awaiting_faculty', 'Chờ Khoa duyệt'
        round = sub.round_link.round if sub.round_link else None
        read_only = bool(round and not review_allowed(sub, round))
        lifecycle = ('Đợt đã xóa' if round.is_deleted else
                     {'archived':'Đợt đã lưu trữ', 'cancelled':'Đợt đã hủy', 'draft':'Chưa công bố'}.get(round.status, '')) if round else ''
        entries.append(dict(review_key=key, type=sub.type, round_id=sub.round_link.round_id if sub.round_link else None,
            name=sub.round_link.round.name if sub.round_link else f'{TYPE_LABELS.get(sub.type, sub.type)} · Hồ sơ trước triển khai',
            faculty_status=sub.faculty_status, mentor_status=sub.status, sub_id=sub.id,
            version=sub.round_link.version if sub.round_link else sub.version or 1,
            review_state=state, review_label=label, lifecycle_label=lifecycle, read_only=read_only))
    return entries


def scoped_topic(user, topic_id):
    topic = db.session.get(Topic, topic_id)
    if not topic:
        abort(404)
    if not topic_in_scope(user, topic):
        abort(403, description='Hồ sơ không thuộc đơn vị Khoa phụ trách.')
    return topic


def options(user, topic_id=None, report_type=None):
    if report_type and report_type not in TYPE_LABELS:
        raise ValueError('Loại báo cáo không hợp lệ.')
    topic = scoped_topic(user, topic_id) if topic_id else None
    result = []
    for round in SubmissionRound.query.order_by(SubmissionRound.id.desc()).all():
        if round.lifecycle_status == 'draft' or (report_type and round.report_type != report_type) or not visible_to(user, round):
            continue
        targets = [target for target in round.targets if target_access(user, target) and (not topic or target.topic_id == topic.id)]
        if not targets and not (not topic and can_manage(user, round)):
            continue
        result.append(dict(key=f'round:{round.id}', round_id=round.id, name=round.name,
            report_type=round.report_type, type_label=TYPE_LABELS[round.report_type], state=round_dict(round)['state']))
    if topic:
        for entry in topic_entries(topic):
            if not entry['round_id'] and (not report_type or entry['type'] == report_type):
                result.append(dict(key=entry['review_key'], round_id=None, name=entry['name'],
                    report_type=entry['type'], type_label=TYPE_LABELS.get(entry['type'], entry['type']), state='legacy'))
    return result


def submission_row(sub):
    data = sub.to_dict()
    data.update(topic_title=sub.topic.title, group_name=sub.topic.group.name if sub.topic.group else 'Chưa có nhóm',
                submitted_at_vn=vn_time(sub.submitted_at), review_token=review_token(sub))
    return data


def review_allowed(sub, round):
    if not round:
        return True
    return round.status == 'published' or (round.status == 'archived' and round.review_flow == 'mentor'
        and sub.faculty_status == 'not_required')


def workbench(user, key, topic_id=None):
    topic = scoped_topic(user, topic_id) if topic_id else None
    round = None
    if key.startswith('round:'):
        try:
            round = db.session.get(SubmissionRound, int(key[6:]))
        except ValueError:
            raise ValueError('Đợt duyệt không hợp lệ.')
        if not round:
            abort(404)
        if not visible_to(user, round):
            abort(403)
        targets = [target for target in round.targets if target_access(user, target) and (not topic or target.topic_id == topic.id)]
        if not targets and not (not topic and can_manage(user, round)):
            abort(403)
        topics = [target.topic for target in targets]
        subs = Submission.query.join(RoundSubmission).filter(RoundSubmission.round_id == round.id,
            RoundSubmission.topic_id.in_([item.id for item in topics])).all()
        config = dict(key=key, round_id=round.id, name=round.name, report_type=round.report_type,
            type_label=TYPE_LABELS[round.report_type], state=round_dict(round)['state'],
            opens_at=round.opens_at.isoformat(timespec='minutes'), deadline=round.deadline.isoformat(timespec='minutes'))
    elif key.startswith('legacy:') and topic:
        parts = key.split(':')
        if len(parts) != 3 or parts[1] not in TYPE_LABELS or not parts[2].isdigit():
            raise ValueError('Hồ sơ duyệt không hợp lệ.')
        subs = [sub for sub in topic.submissions if review_key(sub) == key]
        if not subs:
            abort(404)
        topics = [topic]
        config = dict(key=key, round_id=None, name=f'{TYPE_LABELS[parts[1]]} · Hồ sơ trước triển khai',
                      report_type=parts[1], type_label=TYPE_LABELS[parts[1]], state='legacy')
    else:
        raise ValueError('Chọn riêng một đợt báo cáo để xét duyệt.')
    latest = {item.id: newest([sub for sub in subs if sub.topic_id == item.id]) for item in topics}
    pending, waiting = [], []
    counts = dict(approved=0, awaiting_mentor=0, awaiting_resubmission=0, not_submitted=0)
    for item in topics:
        sub = latest[item.id]
        if sub and sub.status == 'approved' and sub.faculty_status in ('pending', 'not_required', None) and review_allowed(sub, round):
            pending.append(submission_row(sub))
            continue
        state = ('not_submitted' if not sub else 'awaiting_resubmission' if sub.status == 'revision_required' or
            sub.faculty_status == 'revision_required' else 'approved' if sub.status == 'approved' and
            sub.faculty_status == 'approved' else 'awaiting_mentor' if sub.status != 'approved' else 'closed')
        if state in counts:
            counts[state] += 1
        if state != 'approved':
            waiting.append(dict(topic_id=item.id, group_name=item.group.name if item.group else item.title,
                                state=state, version=(sub.round_link.version if sub.round_link else sub.version or 1) if sub else None))
    by_id = {str(sub.id): sub for sub in subs}
    events = AuditEvent.query.filter_by(action='faculty_review', entity_type='submission').filter(
        AuditEvent.entity_id.in_(by_id)).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).all() if by_id else []
    history, seen = [], set()
    for event in events:
        sub = by_id[event.entity_id]
        details = json.loads(event.details_json)
        decision = details.get('after')
        if decision not in ('approved', 'revision_required'):
            continue
        snapshot = details.get('faculty_report_review')
        actor = db.session.get(User, event.actor_id) if event.actor_id else None
        feedback = snapshot.get('feedback_html', '') if snapshot else (sub.faculty_feedback or '') if sub.id not in seen and sub.faculty_status == decision else ''
        history.append(history_row(sub, latest, f'audit:{event.id}', decision, report_text_html(feedback),
            (snapshot or {}).get('reviewer_name') or (actor.full_name if actor else 'Khoa'), event.created_at,
            None if snapshot else 'Nhật ký cũ: nhận xét trên hồ sơ có thể bao gồm nhiều lần duyệt.'))
        seen.add(sub.id)
    for sub in subs:
        if sub.id not in seen and sub.faculty_status in ('approved', 'revision_required'):
            history.append(history_row(sub, latest, f'legacy:{sub.id}', sub.faculty_status,
                report_text_html(sub.faculty_feedback or ''), sub.faculty_reviewer.full_name if sub.faculty_reviewer else 'Khoa',
                sub.faculty_reviewed_at, 'Quyết định được lưu trên hồ sơ trước khi có nhật ký chi tiết.'))
    history.sort(key=lambda row: (row['reviewed_at'] or '', row['id']), reverse=True)
    pending.sort(key=lambda row: (row['submitted_at_vn'] or '', row['id']))
    # Reuse the same form for a new note on the latest reviewed version. Historical
    # versions and cancelled/archived campaigns remain read-only.
    editable = [submission_row(sub) for sub in latest.values() if sub and sub.status == 'approved'
                and sub.faculty_status in ('approved', 'revision_required') and review_allowed(sub, round)]
    editable_ids = {row['id'] for row in editable}
    shown_edit_actions = set()
    for row in history:
        row['can_edit'] = row['is_latest'] and row['submission_id'] in editable_ids and row['submission_id'] not in shown_edit_actions
        shown_edit_actions.add(row['submission_id'])
    return dict(selection=config, pending=pending, editable=editable, history=history, waiting=waiting,
                counts=dict(pending=len(pending), history=len(history), total_groups=len(topics), **counts))


def history_row(sub, latest, event_id, decision, feedback, reviewer, at, legacy_note):
    return dict(id=event_id, submission_id=sub.id, topic_id=sub.topic_id,
        topic_title=sub.topic.title, group_name=sub.topic.group.name if sub.topic.group else sub.topic.title,
        version=sub.round_link.version if sub.round_link else sub.version or 1,
        is_latest=bool(latest.get(sub.topic_id) and latest[sub.topic_id].id == sub.id),
        decision=decision, feedback_html=feedback, reviewer_name=reviewer, reviewed_at=vn_time(at), legacy_note=legacy_note,
        file_name=sub.file_name, file_url=f'/api/submissions/download/{sub.id}',
        additional_files=[dict(name=file.original_name, url=f'/api/submission-rounds/files/{file.id}/download') for file in sub.additional_files])
