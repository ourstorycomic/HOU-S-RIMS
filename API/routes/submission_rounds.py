from upload_store import write_upload, discard_upload
"""Publication, attachments, target management and reporting for submission rounds."""
import csv
import io
import json
from datetime import datetime
from pathlib import Path

from flask import Blueprint, request, jsonify, abort, send_file, Response
from sqlalchemy import func
from models import (db, User, Batch, Topic, Submission, SubmissionRound, SubmissionRoundTarget,
                    SubmissionRoundDocument, SubmissionFile, RoundSubmission, AuditEvent, OutgoingEmail)
from security import current_user, require_topic
from business_rules import now_local, audit
from submission_rounds import (TYPE_LABELS, DOCUMENT_KINDS, can_manage, require_manager, scope_name,
    target_access, visible_to, eligible_topics, create_round, update_round, publish_round, round_dict,
    latest_submission, completed, notify_round, parse_time, select_topics, set_targets, sync_milestones,
    validate_file, save_file, published, submission_error, effective_deadline, faculty_key, round_recipients)

submission_rounds_bp = Blueprint('submission_rounds', __name__, url_prefix='/api/submission-rounds')
DOCUMENT_RULE = dict(label='Mẫu báo cáo / tài liệu hướng dẫn', required=True,
    extensions=['pdf', 'doc', 'docx', 'xlsx', 'pptx', 'zip'], max_mb=20)


def staff():
    user = current_user()
    if not user or user.role.lower() not in ('faculty', 'admin'):
        abort(403)
    scope_name(user)
    return user


def get_round(id, manage=False):
    round = SubmissionRound.query.filter_by(id=id).with_for_update().first() if manage else db.session.get(SubmissionRound, id)
    if not round:
        abort(404)
    if manage:
        require_manager(current_user(), round)
        if round.is_deleted:
            abort(409, description='Đợt đã xóa chỉ được tra cứu hồ sơ và lịch sử.')
    elif not visible_to(current_user(), round):
        abort(403)
    return round


def save_round_form(user, round=None, *, issue=False):
    """Save the configuration and initial templates in a single transaction."""
    if request.is_json:
        data = request.get_json() or {}
    elif request.mimetype == 'multipart/form-data':
        try:
            data = json.loads(request.form.get('config', ''))
        except (TypeError, ValueError):
            raise ValueError('Thông tin biểu mẫu đợt nộp không hợp lệ.')
        if not isinstance(data, dict) or set(request.files) - {'report_templates'}:
            raise ValueError('Thông tin biểu mẫu hoặc danh sách mẫu báo cáo không hợp lệ.')
    else:
        raise ValueError('Cần gửi thông tin biểu mẫu đợt nộp.')
    files = request.files.getlist('report_templates')
    if len(files) > 8:
        raise ValueError('Mỗi lần lưu đính kèm tối đa 8 mẫu báo cáo.')
    sizes = [validate_file(file, DOCUMENT_RULE) for file in files]
    if sum(sizes) > 45 * 1024 * 1024:
        raise ValueError('Tổng tệp mẫu báo cáo tối đa 45 MB.')
    saved = []
    try:
        if round is None:
            round = create_round(user, data)
        else:
            update_round(user, round, data, notify=False)
        for file, size in zip(files, sizes):
            name, path = save_file(file, 'report-rounds')
            saved.append(path)
            db.session.add(SubmissionRoundDocument(round=round, kind='template', original_name=file.filename,
                storage_name=name, size_bytes=size, revision=round.revision))
        if files:
            audit('attach_report_templates', 'submission_round', round.id,
                  {'count': len(files), 'revision': round.revision, 'reason': data.get('reason', '')})
        db.session.flush()
        if issue and round.status == 'draft':
            publish_round(user, round)
        elif published(round):
            notify_round(round, f'update:{round.revision}', 'Đã cập nhật yêu cầu / thời hạn', data.get('reason', ''))
        db.session.commit()
    except Exception:
        db.session.rollback()
        for path in saved:
            discard_upload(path)
        raise
    return round


@submission_rounds_bp.route('/issue', methods=['POST'])
@submission_rounds_bp.route('/<int:id>/issue', methods=['PUT'])
def save_and_issue(id=None):
    user = staff()
    round = get_round(id, True) if id is not None else None
    round = save_round_form(user, round, issue=True)
    return jsonify(round=round_dict(round, user), message='Đã lưu và ban hành. Thông báo đã tạo, email được đưa vào hàng đợi.'), 200 if id is not None else 201


@submission_rounds_bp.route('/options')
def options():
    user = staff()
    batches = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).all()
    topics = [topic for batch in batches for topic in eligible_topics(user, batch.id)]
    faculties = {topic.group.leader.faculty for topic in topics if topic.group.leader.faculty}
    faculties.update(row.faculty for row in SubmissionRound.query.all() if row.faculty and can_manage(user, row))
    if scope_name(user):
        faculties.add(scope_name(user))
    faculties = sorted(faculties)
    return jsonify(types=TYPE_LABELS, faculty=scope_name(user), is_admin=user.role.lower() == 'admin',
        batches=[dict(id=batch.id, name=batch.name, academic_year=batch.academic_year) for batch in batches],
        faculties=faculties, faculty_keys={name: faculty_key(name) for name in faculties}, topics=[dict(id=topic.id, title=topic.title, batch_id=topic.batch_id,
        group_name=topic.group.name, faculty=topic.group.leader.faculty,
        faculty_key=faculty_key(topic.group.leader.faculty),
        mentor_name=topic.mentor.full_name if topic.mentor else '') for topic in topics])


@submission_rounds_bp.route('/review-options')
def faculty_review_options():
    from faculty_report_reviews import options as review_options
    user = staff()
    return jsonify(options=review_options(user, review_topic_argument(), request.args.get('report_type')))


@submission_rounds_bp.route('/review-workbench')
def faculty_review_workbench():
    from faculty_report_reviews import workbench
    user = staff()
    return jsonify(workbench(user, request.args.get('key', ''), review_topic_argument()))


def review_topic_argument():
    if 'topic_id' not in request.args:
        return None
    value = request.args.get('topic_id', type=int)
    if value is None or value <= 0:
        raise ValueError('Mã đề tài không hợp lệ.')
    return value


@submission_rounds_bp.route('', methods=['GET', 'POST'])
def rounds():
    user = current_user()
    if request.method == 'POST':
        staff()
        round = save_round_form(user)
        return jsonify(round=round_dict(round, user), message='Đã lưu bản nháp. Kiểm tra trước khi công bố.'), 201
    topic_id = request.args.get('topic_id', type=int)
    if topic_id:
        require_topic(topic_id)
    rows = SubmissionRound.query.order_by(SubmissionRound.id.desc()).all()
    include_deleted = request.args.get('include_deleted') == '1'
    result = []
    for round in rows:
        if topic_id:
            target = next((target for target in round.targets if target.topic_id == topic_id), None)
            if target and target_access(user, target) and visible_to(user, round):
                # Keep a group's submitted evidence selectable in its history.
                if round.is_deleted and not latest_submission(round.id, topic_id):
                    continue
                result.append(round_dict(round, user, target))
        elif visible_to(user, round):
            if round.is_deleted and not (include_deleted and can_manage(user, round)):
                continue
            result.append(round_dict(round, user))
    return jsonify(rounds=result)


def target_row(target):
    sub = latest_submission(target.round_id, target.topic_id)
    status = 'not_submitted' if not sub else 'completed' if completed(sub) else 'revision_required' if (
        sub.status == 'revision_required' or sub.faculty_status == 'revision_required') else 'pending_faculty' if sub.status == 'approved' else 'pending_mentor'
    return dict(topic_id=target.topic_id, title=target.topic.title, group_name=target.topic.group.name if target.topic.group else '',
        faculty=target.topic.group.leader.faculty if target.topic.group and target.topic.group.leader else '',
        mentor_name=target.topic.mentor.full_name if target.topic.mentor else '', status=status,
        latest_submission=sub.to_dict() if sub else None,
        extension_deadline=target.extension_deadline.isoformat(timespec='minutes') if target.extension_deadline else None,
        extension_reason=target.extension_reason, revision_deadline=target.revision_deadline.isoformat(timespec='minutes') if target.revision_deadline else None,
        late=bool(sub and sub.round_link.is_late))


@submission_rounds_bp.route('/<int:id>', methods=['GET', 'PUT'])
def detail(id):
    user = current_user()
    round = get_round(id, request.method == 'PUT')
    if request.method == 'PUT':
        round = save_round_form(user, round)
    targets = [target_row(target) for target in round.targets if target_access(user, target)]
    statistics = {key: sum(target['status'] == key for target in targets) for key in (
        'not_submitted', 'completed', 'revision_required', 'pending_faculty', 'pending_mentor')}
    statistics.update(total=len(targets), submitted=sum(target['latest_submission'] is not None for target in targets),
        late=sum(target['late'] for target in targets))
    history = []
    if user.role.lower() in ('faculty', 'admin'):
        history = [dict(action=event.action, actor_id=event.actor_id,
            created_at=event.created_at.isoformat(), details=json.loads(event.details_json)) for event in
            AuditEvent.query.filter_by(entity_type='submission_round', entity_id=str(id)).order_by(AuditEvent.id.desc()).limit(30).all()]
    from report_notices import delivery_status
    return jsonify(round=round_dict(round, user), targets=targets, statistics=statistics, history=history,
                   email_delivery=delivery_status(round) if can_manage(user, round) else None)


@submission_rounds_bp.route('/<int:id>/email-preview')
def email_preview(id):
    staff()
    round = get_round(id)
    require_manager(current_user(), round)
    from report_notices import notice_body, notice_plain
    from communications import email_document
    body = notice_body(round)
    return Response(email_document('[HOU S-RIMS] Triển khai đợt nộp báo cáo: ' + round.name,
                                  notice_plain(body), body), mimetype='text/html')


@submission_rounds_bp.route('/<int:id>/announcement')
def announcement(id):
    round = get_round(id)
    from report_notices import notice_body
    from communications import presentation
    return jsonify(presentation=presentation(notice_body(round, role=current_user().role)))


@submission_rounds_bp.route('/<int:id>/publish', methods=['POST'])
def publish(id):
    staff()
    round = get_round(id, True)
    publish_round(current_user(), round, (request.get_json() or {}).get('publication_at'))
    db.session.commit()
    return jsonify(round=round_dict(round, current_user()), message='Đã công bố / lên lịch công bố đợt nộp.')


@submission_rounds_bp.route('/<int:id>/state', methods=['POST'])
def state(id):
    staff()
    round = get_round(id, True)
    data = request.get_json() or {}
    status, reason = data.get('status'), str(data.get('reason', '')).strip()
    if status not in ('archived', 'cancelled') or len(reason) < 5:
        raise ValueError('Chọn lưu trữ / hủy và nhập lý do ít nhất 5 ký tự.')
    if round.status in ('archived', 'cancelled'):
        raise ValueError('Đợt đã kết thúc xử lý.')
    if status == 'archived' and (round.status == 'draft' or now_local() < round.deadline):
        raise ValueError('Chỉ lưu trữ đợt đã công bố và hết hạn nhận.')
    if status == 'archived' and any(target_row(target)['status'] in ('pending_mentor', 'pending_faculty', 'revision_required') for target in round.targets):
        raise ValueError('Còn hồ sơ chờ xử lý / chỉnh sửa; cần xử lý trước khi lưu trữ.')
    was_published = published(round)
    round.status = status
    audit('change_round_state', 'submission_round', id, {'status': status, 'reason': reason})
    if was_published:
        notify_round(round, f'state:{status}', 'Cập nhật trạng thái đợt nộp', reason)
    db.session.commit()
    return jsonify(message='Đã cập nhật trạng thái.')


def deletion_impact(round):
    links = RoundSubmission.query.filter_by(round_id=round.id).order_by(RoundSubmission.submission_id).all()
    latest = {}
    for link in sorted(links, key=lambda link: link.version):
        latest[link.topic_id] = link.submission
    recipients = sorted(round_recipients(round.targets))
    will_cancel = round.status == 'published'
    notify = will_cancel and published(round)
    snapshot = [round.status, round.revision, round.updated_at.isoformat(), recipients, notify,
                [(link.submission_id, link.version, link.submission.status, link.submission.faculty_status) for link in links],
                sorted((doc.id, doc.active) for doc in round.documents),
                sorted((target.id, target.topic_id) for target in round.targets)]
    return dict(id=round.id, name=round.name, status=round.status, will_cancel=will_cancel,
        notify_count=len(recipients) if notify else 0, target_count=len(round.targets),
        submission_count=len(links), submitted_groups=len({link.topic_id for link in links}),
        pending_count=sum(not completed(sub) for sub in latest.values()),
        file_count=sum(len(link.submission.additional_files) + bool(link.submission.file_url) for link in links),
        document_count=len(round.documents), keeps_approved_results=round.status == 'archived',
        token=json.dumps(snapshot, ensure_ascii=False, separators=(',', ':')))


@submission_rounds_bp.route('/<int:id>/deletion-preview')
def deletion_preview(id):
    staff()
    round = get_round(id, True)
    return jsonify(impact=deletion_impact(round))


@submission_rounds_bp.route('/<int:id>', methods=['DELETE'])
def delete_round(id):
    user = staff()
    round = get_round(id, True)
    # Uploads and reviews take the same round lock before a target lock.
    SubmissionRoundTarget.query.filter_by(round_id=id).with_for_update().all()
    if round.status not in ('draft', 'published', 'cancelled', 'archived'):
        abort(409, description='Trạng thái đợt không cho phép xóa.')
    data = request.get_json() or {}
    reason = data.get('reason')
    if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 1000:
        raise ValueError('Nhập lý do xóa từ 5 đến 1.000 ký tự.')
    if data.get('confirm_name') != round.name:
        raise ValueError('Nhập chính xác tên đợt để xác nhận xóa.')
    impact = deletion_impact(round)
    if data.get('token') != impact['token']:
        abort(409, description='Dữ liệu đợt đã thay đổi. Mở lại xác nhận để kiểm tra trước khi xóa.')
    if impact['will_cancel'] and data.get('confirm_cancel') is not True:
        raise ValueError('Cần xác nhận hủy triển khai và dừng nhận bài trước khi xóa đợt.')
    old_status = round.status
    round.status = 'deleted_' + ('cancelled' if impact['will_cancel'] else old_status)
    round.updated_at = datetime.utcnow()
    suppressed = 0
    if old_status != 'draft':
        # A queued invitation/reminder must not arrive after its campaign was cancelled.
        for mail in OutgoingEmail.query.filter(OutgoingEmail.status.in_(('pending', 'failed')),
                OutgoingEmail.payload_json.contains('"category": "report_round"')).with_for_update().all():
            payload = json.loads(mail.payload_json)
            reference = payload.get('reference', {})
            if payload.get('category') == 'report_round' and reference.get('round_id') == id and reference.get('event_key') not in (
                    'state:cancelled', 'state:archived', 'delete:cancelled'):
                mail.status, mail.updated_at = 'cancelled', datetime.utcnow()
                suppressed += 1
    if impact['notify_count']:
        notify_round(round, 'delete:cancelled', 'Hủy đợt nộp báo cáo', reason.strip())
    audit('delete_submission_round', 'submission_round', id, dict(
        name=round.name, reason=reason.strip(), from_status=old_status, status=round.status,
        retained_history=True, suppressed_emails=suppressed,
        impact={key: value for key, value in impact.items() if key != 'token'}))
    db.session.commit()
    return jsonify(message='Đã xóa đợt khỏi danh sách. Hồ sơ, tệp và lịch sử vẫn được lưu để tra cứu.',
        round=round_dict(round, user))


@submission_rounds_bp.route('/<int:id>/targets', methods=['POST'])
def add_targets(id):
    staff()
    round = get_round(id, True)
    if round.status != 'published' or round.deadline <= now_local():
        raise ValueError('Bổ sung đề tài chỉ dùng cho đợt đã công bố.')
    data = request.get_json() or {}
    if len(str(data.get('reason', '')).strip()) < 5:
        raise ValueError('Nhập lý do bổ sung đề tài.')
    topics = select_topics(current_user(), dict(batch_id=round.batch_id, faculty=round.faculty), data.get('topic_ids'))
    old_ids = {target.topic_id for target in round.targets}
    set_targets(round, topics)
    db.session.flush()
    sync_milestones(round)
    added = [target for target in round.targets if target.topic_id not in old_ids]
    if not added:
        raise ValueError('Các đề tài đã nằm trong danh sách áp dụng.')
    audit('add_round_targets', 'submission_round', id, {'topics': [target.topic_id for target in added], 'reason': data['reason']})
    if published(round):
        notify_round(round, f'add:{uuid_key()}', 'Bổ sung nhóm vào đợt nộp', data['reason'], added)
    db.session.commit()
    return jsonify(message=f'Đã bổ sung {len(added)} đề tài.')


def uuid_key():
    from uuid import uuid4
    return uuid4().hex


@submission_rounds_bp.route('/<int:id>/targets/<int:topic_id>/extension', methods=['POST'])
def extension(id, topic_id):
    staff()
    round = get_round(id, True)
    target = SubmissionRoundTarget.query.filter_by(round_id=id, topic_id=topic_id).with_for_update().first_or_404()
    data = request.get_json() or {}
    deadline, reason = parse_time(data.get('deadline')), str(data.get('reason', '')).strip()
    if round.status != 'published' or not deadline or deadline <= max(now_local(), round.deadline, target.extension_deadline or round.deadline) or len(reason) < 5:
        raise ValueError('Hạn gia hạn phải sau hạn hiện tại và ở tương lai; cần lý do ít nhất 5 ký tự.')
    if round.review_deadline and deadline > round.review_deadline:
        raise ValueError('Hạn gia hạn vượt hạn xét duyệt; cập nhật hạn xét duyệt của đợt trước.')
    target.extension_deadline, target.extension_reason = deadline, reason
    audit('extend_round_target', 'submission_round', id, {'topic_id': topic_id, 'deadline': deadline, 'reason': reason})
    if published(round):
        notify_round(round, f'extension:{topic_id}:{deadline.isoformat()}', 'Gia hạn nộp báo cáo',
            f'Hạn riêng của nhóm: {deadline:%d/%m/%Y %H:%M}. {reason}', [target])
    db.session.commit()
    return jsonify(message='Đã gia hạn riêng cho nhóm và ghi nhận lý do.')


@submission_rounds_bp.route('/<int:id>/documents', methods=['POST'])
def upload_document(id):
    staff()
    round = get_round(id, True)
    if round.status in ('archived', 'cancelled'):
        raise ValueError('Đợt đã hủy / lưu trữ không nhận tài liệu mới.')
    kind = request.form.get('kind')
    reason = (request.form.get('reason') or '').strip()
    if kind not in DOCUMENT_KINDS:
        raise ValueError('Chọn loại tài liệu hướng dẫn.')
    if round.status == 'published' and len(reason) < 5:
        raise ValueError('Cần lý do khi bổ sung tài liệu sau công bố.')
    files = request.files.getlist('files')
    if not files or len(files) > 8:
        raise ValueError('Chọn từ 1 đến 8 tệp hướng dẫn mỗi lần.')
    rule = DOCUMENT_RULE
    sizes = [validate_file(file, rule) for file in files]
    if sum(sizes) > 45 * 1024 * 1024:
        raise ValueError('Tổng tệp mỗi lần tải tối đa 45 MB.')
    saved = []
    try:
        if round.status == 'published':
            round.revision += 1
        for file, size in zip(files, sizes):
            name, path = save_file(file, 'report-rounds')
            saved.append(path)
            db.session.add(SubmissionRoundDocument(round=round, kind=kind, original_name=file.filename,
                storage_name=name, size_bytes=size, revision=round.revision))
        audit('add_round_documents', 'submission_round', id, {'revision': round.revision, 'reason': reason})
        db.session.flush()
        if published(round):
            notify_round(round, f'documents:{round.revision}', 'Cập nhật tài liệu hướng dẫn', reason)
        db.session.commit()
    except Exception:
        db.session.rollback()
        for path in saved:
            discard_upload(path)
        raise
    return jsonify(message='Đã thêm tài liệu hướng dẫn.', round=round_dict(round, current_user())), 201


@submission_rounds_bp.route('/documents/<int:id>/retire', methods=['POST'])
def retire_document(id):
    staff()
    doc = db.session.get(SubmissionRoundDocument, id)
    if not doc:
        abort(404)
    round = get_round(doc.round_id, True)
    reason = str((request.get_json() or {}).get('reason', '')).strip()
    if round.status in ('archived', 'cancelled') or not doc.active or len(reason) < 5:
        raise ValueError('Cần tài liệu đang sử dụng và lý do ngừng áp dụng; đợt phải còn được xử lý.')
    doc.active = False
    round.revision += 1
    audit('retire_round_document', 'submission_round', round.id, {'document_id': id, 'reason': reason})
    if published(round):
        notify_round(round, f'documents:{round.revision}', 'Ngừng áp dụng tài liệu hướng dẫn', reason)
    db.session.commit()
    return jsonify(message='Đã ngừng áp dụng; tệp cũ vẫn được giữ trong lịch sử.')


@submission_rounds_bp.route('/documents/<int:id>/download')
def download_document(id):
    doc = db.session.get(SubmissionRoundDocument, id)
    if not doc:
        abort(404)
    round = get_round(doc.round_id)
    if not doc.active and current_user().role.lower() not in ('faculty', 'admin'):
        # Old requirements remain accessible to groups that actually submitted against that revision.
        if not any(target_access(current_user(), target) and RoundSubmission.query.filter(
            RoundSubmission.round_id == round.id, RoundSubmission.topic_id == target.topic_id,
            RoundSubmission.configuration_revision >= doc.revision).first() for target in round.targets):
            abort(403)
    from storage import upload_directory
    from upload_store import hydrate_upload
    path = hydrate_upload(upload_directory('report-rounds') / doc.storage_name)
    if not path.is_file():
        abort(404, description='Tệp hướng dẫn chưa có trong kho lưu trữ.')
    from document_names import document_filename
    return send_file(path, as_attachment=True, download_name=document_filename(doc))


@submission_rounds_bp.route('/files/<int:id>/download')
def download_submission_file(id):
    file = db.session.get(SubmissionFile, id)
    if not file:
        abort(404)
    require_topic(file.submission.topic_id)
    link = file.submission.round_link
    target = SubmissionRoundTarget.query.filter_by(round_id=link.round_id, topic_id=file.submission.topic_id).first()
    if not target or not target_access(current_user(), target):
        abort(403)
    from storage import upload_directory
    from upload_store import hydrate_upload
    path = hydrate_upload(upload_directory('report-submissions') / file.storage_name)
    if not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True, download_name=file.original_name)


@submission_rounds_bp.route('/<int:id>/export')
def export(id):
    staff()
    round = get_round(id)
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(['Mã đề tài', 'Tên đề tài', 'Nhóm', 'Khoa', 'GVHD', 'Trạng thái', 'Phiên bản', 'Ngày nộp', 'Nộp muộn', 'Hạn gia hạn'])
    def safe(value):
        value = str(value or '')
        return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value
    labels = dict(not_submitted='Chưa nộp', completed='Hoàn thành', revision_required='Cần chỉnh sửa', pending_faculty='Chờ Khoa', pending_mentor='Chờ GVHD')
    for target in round.targets:
        if not target_access(current_user(), target):
            continue
        row = target_row(target)
        sub = row['latest_submission'] or {}
        writer.writerow([safe(value) for value in [row['topic_id'], row['title'], row['group_name'], row['faculty'],
            row['mentor_name'], labels[row['status']], sub.get('version'), sub.get('submitted_at'),
            'Có' if row['late'] else '', row['extension_deadline']]])
    return Response('\ufeff' + stream.getvalue(), content_type='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename=report-round-{id}.csv'})


def upload_report():
    """Used by the existing upload endpoint, preserving its response contract."""
    from html_safety import clean_html
    from storage import valid_external_link
    from email_utils import enqueue_mail
    user = current_user()
    try:
        round_id, topic_id = int(request.form['round_id']), int(request.form['topic_id'])
    except (KeyError, ValueError, TypeError):
        raise ValueError('Chọn đợt nộp và đề tài hợp lệ.')
    SubmissionRound.query.filter_by(id=round_id).populate_existing().with_for_update().first()
    # Serialize versions for a group even when two members submit simultaneously.
    target = SubmissionRoundTarget.query.filter_by(round_id=round_id, topic_id=topic_id).with_for_update().first()
    if not target or not target_access(user, target):
        abort(403, description='Đề tài không nằm trong đợt nộp hoặc bạn không thuộc nhóm.')
    from business_rules import require_ungraded_topic
    require_ungraded_topic(target.topic)
    error = submission_error(user, target)
    if error:
        raise ValueError(error)
    round = target.round
    if request.form.get('type') != round.report_type:
        raise ValueError('Loại bài nộp không khớp với đợt đã chọn.')
    if round.report_type == 'final':
        from submission_rounds import latest_active_type
        outline = latest_active_type(topic_id, 'outline')
        if not completed(outline):
            abort(409, description='Cần đề cương mới nhất được phê duyệt trước khi nộp tổng kết.')
    external = (request.form.get('external_link') or '').strip()
    notes = request.form.get('notes') or ''
    if not valid_external_link(external) or len(notes) > 20000:
        raise ValueError('Link bổ trợ hoặc nội dung ghi chú không hợp lệ.')
    requirements = json.loads(round.file_requirements_json)
    files = []
    expected = {'file' if item['key'] == 'main' else 'file_' + item['key'] for item in requirements}
    if set(request.files) - expected or any(len(request.files.getlist(key)) != 1 for key in request.files):
        raise ValueError('Danh sách tệp không khớp với yêu cầu hồ sơ của đợt.')
    for requirement in requirements:
        file = request.files.get('file' if requirement['key'] == 'main' else 'file_' + requirement['key'])
        size = validate_file(file, requirement)
        if size:
            files.append((requirement, file, size))
    if sum(size for _, _, size in files) > 45 * 1024 * 1024:
        raise ValueError('Tổng hồ sơ mỗi lần nộp tối đa 45 MB.')
    previous = latest_submission(round_id, topic_id)
    version = previous.round_link.version + 1 if previous else 1
    late = now_local() > effective_deadline(target, previous)
    saved, rows = [], []
    try:
        for requirement, file, size in files:
            name, path = save_file(file, 'report-submissions')
            saved.append(path)
            rows.append((requirement, file, size, name))
        main = next(row for row in rows if row[0]['key'] == 'main')
        sub = Submission(topic_id=topic_id, uploader_id=user.id, type=round.report_type,
            milestone_id=target.milestone_id, file_url='report-submissions/' + main[3], file_name=main[1].filename,
            external_link=external or None, notes=clean_html(notes), version=version, status='submitted', faculty_status='pending')
        db.session.add(sub)
        db.session.flush()
        from document_names import document_filename
        snapshot = dict(files=requirements, description=round.description, content_requirements=round.content_requirements,
            contact=round.contact, documents=[dict(id=doc.id, name=document_filename(doc), kind_label=DOCUMENT_KINDS[doc.kind],
                url=f'/api/submission-rounds/documents/{doc.id}/download') for doc in round.documents if doc.active])
        db.session.add(RoundSubmission(submission_id=sub.id, round_id=round_id, topic_id=topic_id, version=version,
            is_late=late, configuration_revision=round.revision, requirements_snapshot_json=json.dumps(snapshot, ensure_ascii=False)))
        for requirement, file, size, name in rows:
            if requirement['key'] != 'main':
                db.session.add(SubmissionFile(submission_id=sub.id, requirement_key=requirement['key'], label=requirement['label'],
                    original_name=file.filename, storage_name=name, size_bytes=size))
        audit('submit_round_report', 'submission', sub.id, {'round_id': round_id, 'version': version, 'late': late})
        if target.topic.mentor:
            mentor = target.topic.mentor
            text = f'Nhóm {target.topic.group.name} đã nộp {round.name}, phiên bản {version}.'
            db.session.add(__import__('models').Notification(user_id=mentor.id, content=text))
            if mentor.email:
                enqueue_mail(mentor.email, '[HOU S-RIMS] Bài nộp mới', text)
        db.session.commit()
    except Exception as failure:
        db.session.rollback()
        for path in saved:
            discard_upload(path)
        from sqlalchemy.exc import IntegrityError
        if isinstance(failure, IntegrityError):
            abort(409, description='Nhóm vừa có bài nộp khác. Tải lại lịch sử trước khi gửi tiếp.')
        raise
    return jsonify(success=True, message=f'Đã nhận hồ sơ phiên bản {version}.' + (' Hồ sơ được ghi nhận nộp muộn.' if late else ''),
                   submission=sub.to_dict()), 201
