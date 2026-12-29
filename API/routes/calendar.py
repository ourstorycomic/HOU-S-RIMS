from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Blueprint, request, jsonify, session
from models import db, Meeting

calendar_bp = Blueprint('calendar_api', __name__, url_prefix='/api/calendar')


def release_linked_booking(meeting,actor_id, preserve=False):
    from models import AvailabilitySlot
    from API.routes.slots import _release,_notify
    slots=AvailabilitySlot.query.filter_by(meeting_id=meeting.id).with_for_update().all()
    for slot in slots:
        recipients={slot.lecturer_id,slot.booked_by_id}-{None,actor_id}
        detail=f'Lịch hẹn {meeting.title} lúc {meeting.start_time.strftime("%H:%M %d/%m/%Y")} đã được hủy. Khung giờ đã mở lại.'
        if preserve:
            slot.meeting_id = None
        _release(slot)
        if not preserve:
            for recipient in recipients:
                _notify(recipient,detail,'Lịch hẹn đã được hủy')
    return bool(slots)

LOCAL_TZ = ZoneInfo('Asia/Ho_Chi_Minh')


def _now_local():
    """Giờ hiện tại theo giờ Việt Nam (naive) để so với giá trị lưu trong DB."""
    return datetime.now(LOCAL_TZ).replace(tzinfo=None)


def _parse_dt(value):
    """Nhận 'YYYY-MM-DDTHH:MM', 'YYYY-MM-DD HH:MM' (có thể kèm giây). Không có giờ -> None."""
    if not value or not isinstance(value, str):
        return None
    for fmt in ('%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
    return None


def _has_conflict(user_id, topic, start, end):
    from models import Topic
    from sqlalchemy import or_
    participants = {user_id, topic.mentor_id if topic else None} - {None}
    supervisor_topics = db.session.query(Topic.id).filter(Topic.mentor_id == topic.mentor_id) if topic and topic.mentor_id else []
    return Meeting.query.filter(Meeting.status.in_(('pending', 'approved')),
        Meeting.start_time < end, Meeting.end_time > start,
        or_(Meeting.organizer_id.in_(participants), Meeting.topic_id == topic.id if topic else False,
            Meeting.topic_id.in_(supervisor_topics))).first() is not None


@calendar_bp.route('/conflicts', methods=['GET'])
def check_conflicts():
    from security import require_topic
    from input_validation import validate_field, identifier
    topic_id = request.args.get('topic_id')
    validate_field(topic_id, identifier('Đề tài'))
    topic = require_topic(int(topic_id))
    start, end = _parse_dt(request.args.get('start_time')), _parse_dt(request.args.get('end_time'))
    if not start or not end or end <= start:
        return jsonify(error='Khoảng thời gian không hợp lệ.'), 400
    return jsonify(conflict=_has_conflict(session['user_id'], topic, start, end))


@calendar_bp.route('/events', methods=['GET'])
def get_events():
    """
    Get all calendar events/meetings
    ---
    tags:
      - Calendar
    parameters:
      - in: query
        name: user_id
        type: integer
        description: Filter events by user ID
    responses:
      200:
        description: List of events
    """
    from models import Milestone, User, Topic
    from sqlalchemy.orm import selectinload, joinedload
    from models import MeetingResponse
    from calendar_workflow import feedback_data
    meetings = Meeting.query.options(selectinload(Meeting.attachments),
        selectinload(Meeting.responses).joinedload(MeetingResponse.actor), joinedload(Meeting.topic)).all()
    result = []
    from security import topic_access, role
    for m in meetings:
        if role() not in ('faculty', 'admin') and m.organizer_id != session['user_id'] and not topic_access(m.topic):
            continue
        topic_title = m.topic.title if m.topic else None
        mentor_name = m.topic.mentor.full_name if (m.topic and m.topic.mentor) else None
        organizer = User.query.get(m.organizer_id) if m.organizer_id else None
        organizer_name = organizer.full_name if organizer else None
        organizer_role = (organizer.role if organizer else '').lower()
        result.append({
            'id': m.id,
            'title': m.title,
            'description': m.description,
            'start': m.start_time.strftime('%Y-%m-%d %H:%M:%S') if m.start_time else None,
            'end': m.end_time.strftime('%Y-%m-%d %H:%M:%S') if m.end_time else None,
            'organizer_id': m.organizer_id,
            'organizer_name': organizer_name,
            'organizer_role': organizer_role,
            'topic_id': m.topic_id,
            'topic_title': topic_title,
            'group_name': m.topic.group.name if m.topic and m.topic.group else None,
            'mentor_name': mentor_name,
            'status': m.status,
            'can_respond': m.status == 'pending' and m.organizer_id != session['user_id'] and (
                role() in ('faculty', 'admin') or (m.topic and m.topic.mentor_id == session['user_id'])
                or (role() == 'student' and organizer_role in ('lecturer', 'faculty', 'admin') and topic_access(m.topic))),
            'can_cancel': m.status in ('pending', 'approved') and (m.organizer_id == session['user_id']
                or role() in ('faculty', 'admin') or (m.topic and m.topic.mentor_id == session['user_id'])),
            **feedback_data(m)
        })

    milestones = Milestone.query.all()
    for ms in milestones:
        topic = db.session.get(Topic, ms.topic_id)
        if role() not in ('faculty', 'admin') and not topic_access(topic):
            continue
        result.append({
            'id': f'ms_{ms.id}',
            'title': f'Hạn nộp: {ms.name}',
            'description': f'Cột mốc NCKH: {ms.name}',
            'topic_id': ms.topic_id,
            'topic_title': topic.title if topic else None,
            'group_name': topic.group.name if topic and topic.group else None,
            'start': ms.deadline.strftime('%Y-%m-%d %H:%M:%S') if ms.deadline else None,
            'end': ms.deadline.strftime('%Y-%m-%d %H:%M:%S') if ms.deadline else None,
            'status': 'milestone'
        })

    from models import Council, CouncilMember
    from datetime import datetime, timedelta, time
    for council in Council.query.filter(Council.meeting_date.isnot(None)).all():
        council_topics=[topic for topic in council.topics if topic_access(topic)]
        member=CouncilMember.query.filter_by(council_id=council.id,mentor_id=session['user_id']).first()
        if role() not in ('faculty','admin') and not member and not council_topics:
            continue
        start=datetime.combine(council.meeting_date,council.meeting_time or time(8))
        result.append(dict(id=f'council_{council.id}',title=f'Hội đồng: {council.name}',
            description=f'Địa điểm: {council.location or "Chưa xác định"}. '+', '.join(topic.title for topic in council_topics),
            start=start.isoformat(),end=(start+timedelta(hours=1)).isoformat(),status='council',read_only=True))
    return jsonify(result), 200


@calendar_bp.route('/topics', methods=['GET'])
def scheduling_topics():
    from models import Topic, GroupMember, Batch
    from security import role
    from sqlalchemy.orm import joinedload
    query = Topic.query.join(Batch).options(joinedload(Topic.mentor)).filter(
        Batch.status == 'active', Topic.status == 'approved', Topic.mentor_id.isnot(None))
    if role() == 'lecturer':
        query = query.filter(Topic.mentor_id == session['user_id'], Topic.group_id.isnot(None))
    elif role() == 'student':
        query = query.join(GroupMember, GroupMember.group_id == Topic.group_id).filter(
            GroupMember.student_id == session['user_id'], GroupMember.status.in_(['accepted','joined']))
    else:
        return jsonify(error='Không có quyền tạo lịch cho đề tài.'), 403
    return jsonify([dict(id=topic.id, group_name=topic.group.name if topic.group else '', label=f'ĐT-{topic.id} · {topic.title} · {topic.mentor.full_name}')
        for topic in query.order_by(Topic.id.desc()).all()])


@calendar_bp.route('/events', methods=['POST'])
def create_event():
    """
    Create a new event/meeting
    """
    data = request.get_json(silent=True) if request.is_json else request.form
    if not data or 'title' not in data or 'start_time' not in data:
        return jsonify({'error': 'Missing required fields (title, start_time)'}), 400

    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Unauthorized'}), 401

    start = _parse_dt(data['start_time'])
    if not start:
        return jsonify({'error': 'Thời gian không hợp lệ hoặc thiếu giờ (định dạng YYYY-MM-DDTHH:MM)'}), 400
    end = _parse_dt(data.get('end_time')) if data.get('end_time') else start
    if not end:
        return jsonify({'error': 'Thời gian kết thúc không hợp lệ'}), 400

    # Không cho đặt lịch hẹn trong quá khứ (tính cả giờ)
    if start <= _now_local():
        return jsonify({'error': 'Không thể đặt lịch hẹn trong quá khứ (tính cả giờ)'}), 400
    if end <= start:
        return jsonify({'error': 'Giờ kết thúc phải sau giờ bắt đầu!'}), 400
    if end.date() != start.date():
        return jsonify(error='Lịch hẹn phải bắt đầu và kết thúc trong cùng ngày làm việc.'),400

    # Bắt lỗi khung giờ hành chính (07:30 - 17:30)
    from datetime import time as time_cls
    office_start = time_cls(7, 30)
    office_end = time_cls(17, 30)
    if start.time() < office_start or end.time() > office_end:
        return jsonify({'error': 'Lịch hẹn phải nằm trong khung giờ hành chính (từ 07:30 đến 17:30)!'}), 400

    # Tự động phát hiện topic_id nếu không truyền hoặc rỗng
    topic_id = data.get('topic_id')
    try:
        topic_id = int(topic_id) if topic_id else None
    except (ValueError, TypeError):
        topic_id = None

    from models import Topic, Group, GroupMember, User
    if not topic_id and 'topic_ids' not in data:
        lead_topic = Topic.query.join(Group).filter(Group.leader_id == user_id).order_by(Topic.id.desc()).first()
        if lead_topic:
            topic_id = lead_topic.id
        else:
            member_gm = GroupMember.query.filter_by(student_id=user_id, status='accepted').order_by(GroupMember.id.desc()).first()
            if member_gm:
                mem_topic = Topic.query.filter_by(group_id=member_gm.group_id).order_by(Topic.id.desc()).first()
                if mem_topic:
                    topic_id = mem_topic.id

    from security import require_topic
    if topic_id:
        require_topic(topic_id)

    from models import Batch
    from security import role
    from calendar_workflow import prepare_files, discard_files
    selected = [topic_id]
    if 'topic_ids' in data:
        from input_validation import validate_field, collection, identifier
        if role() != 'lecturer':
            return jsonify(error='Chỉ giảng viên được đặt lịch cho nhiều nhóm.'), 403
        values = data.get('topic_ids') if request.is_json else data.getlist('topic_ids')
        validate_field(values, collection('Nhóm nhận lịch', identifier('Đề tài'), minimum=1))
        selected = sorted({int(v) for v in values})
        allowed = Topic.query.join(Batch).filter(Topic.id.in_(selected), Topic.mentor_id == user_id,
            Topic.status == 'approved', Batch.status == 'active', Topic.group_id.isnot(None)).all()
        if len(allowed) != len(selected):
            return jsonify(error='Có nhóm không còn thuộc danh sách được đặt lịch.'), 403

    topics = [db.session.get(Topic, key) if key else None for key in selected]
    participants = {user_id} | {t.mentor_id for t in topics if t and t.mentor_id}
    User.query.filter(User.id.in_(participants)).order_by(User.id).with_for_update().all()
    existing = {m.topic_id: m.id for m in Meeting.query.filter_by(
        organizer_id=user_id, title=data['title'].strip(), description=(data.get('description') or '').strip(),
        start_time=start, end_time=end, status='pending').filter(
            Meeting.topic_id.is_(None) if selected == [None] else Meeting.topic_id.in_(selected)).all()}
    pending = [t for t in topics if (t.id if t else None) not in existing]
    conflict = any(_has_conflict(user_id, t, start, end) for t in pending)
    warning = 'Khung giờ này trùng lịch của nhóm hoặc giảng viên. Lịch hẹn vẫn được gửi.' if conflict else None
    prepared = prepare_files() if pending else []
    written = []
    try:
        for topic in pending:
            key = topic.id if topic else None
            existing[key] = _save_group_meeting(data, user_id, key, start, end, prepared, written)
        db.session.commit()
        ids = [existing[key] for key in selected]
        return jsonify(message='Đã gửi lịch hẹn.', meeting_id=ids[0], meeting_ids=ids, warning=warning), 201 if pending else 200
    except Exception as e:
        from api_errors import classify_error
        db.session.rollback()
        discard_files(written)
        classify_error(e)
        raise


def _save_group_meeting(data, user_id, topic_id, start, end, prepared, written):
    from models import Topic, User, Notification
    from calendar_workflow import save_files
    new_meeting = Meeting(
        title=data['title'].strip(),
        description=data.get('description', '').strip(),
        start_time=start,
        end_time=end,
        organizer_id=user_id,
        topic_id=topic_id,
        status='pending'
    )
    db.session.add(new_meeting)
    db.session.flush()
    save_files(new_meeting, prepared, written)

    # Gửi thông báo đến người nhận tương ứng
    if topic_id:
        topic = Topic.query.get(topic_id)
        actor = User.query.get(user_id)
        actor_name = actor.full_name if actor else session.get('full_name', 'Người dùng')
        start_str = start.strftime('%H:%M %d/%m/%Y')
        end_str = end.strftime('%H:%M %d/%m/%Y')

        # Nếu Giảng viên / Khoa tạo lịch -> Gửi thông báo đến toàn bộ sinh viên trong nhóm đề tài
        if (session.get('role') or '').lower() in ('lecturer', 'faculty') or (topic and user_id == topic.mentor_id):
            if topic and topic.group:
                notif_content = (
                    f"Giảng viên {actor_name} đã đề xuất lịch họp: '{data['title'].strip()}' "
                    f"({start_str} - {end_str}) cho đề tài '{topic.title}'. "
                    f"Vui lòng vào mục Lịch & Thông báo để xác nhận hoặc phản hồi."
                )
                notified_users = set()
                if topic.group.leader_id and topic.group.leader_id != user_id:
                    db.session.add(Notification(user_id=topic.group.leader_id, content=notif_content))
                    notified_users.add(topic.group.leader_id)
                from models import GroupMember
                members = GroupMember.query.filter(GroupMember.group_id == topic.group_id, GroupMember.status.in_(('accepted','joined'))).all()
                for m in members:
                    if m.student_id != user_id and m.student_id not in notified_users:
                        db.session.add(Notification(user_id=m.student_id, content=notif_content))
                        notified_users.add(m.student_id)

        # Nếu Sinh viên tạo lịch -> Gửi thông báo đến GVHD
        elif topic and topic.mentor_id:
            notif_content = (
                f"Sinh viên {actor_name} đã gửi yêu cầu lịch hẹn: '{data['title'].strip()}' "
                f"({start_str} - {end_str}) cho đề tài '{topic.title}'. "
                f"Vui lòng vào mục Lịch & Sự kiện để phê duyệt."
            )
            db.session.add(Notification(
                user_id=topic.mentor_id,
                content=notif_content
            ))

    return new_meeting.id


@calendar_bp.route('/events/<int:meeting_id>', methods=['DELETE'])
def delete_event(meeting_id):
    """
    Delete (revoke) an event/meeting
    """
    try:
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'error': 'Unauthorized'}), 401

        meeting = Meeting.query.get(meeting_id)
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        # Optional: check if user is organizer
        if meeting.organizer_id != user_id and (session.get('role') or '').lower() not in ('admin', 'faculty', 'lecturer'):
            return jsonify({'error': 'Permission denied'}), 403

        from storage import upload_directory
        from calendar_workflow import discard_files
        files = [upload_directory('meetings') / file.storage_name for file in meeting.attachments]
        if not release_linked_booking(meeting,user_id):
            db.session.delete(meeting)
        db.session.commit()
        discard_files(files)
        return jsonify({'message': 'Meeting deleted successfully'}), 200
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@calendar_bp.route('/events/<int:id>/status', methods=['PUT'])
def update_event_status(id):
    from models import MeetingResponse, Notification, User, GroupMember
    from calendar_workflow import prepare_files, save_files, discard_files
    from security import role, group_access
    from html_safety import clean_html
    from communications import plain
    user_id = session['user_id']
    meeting = Meeting.query.filter_by(id=id).populate_existing().with_for_update().first()
    if not meeting:
        return jsonify(error='Không tìm thấy lịch hẹn.'), 404
    data = request.get_json(silent=True) if request.is_json else request.form
    data = data or {}
    new_status = data.get('status')
    if new_status not in ('approved', 'rejected', 'cancelled', 'pending'):
        return jsonify(error='Trạng thái lịch hẹn không hợp lệ.'), 400
    manager = role() in ('faculty', 'admin') or (meeting.topic and meeting.topic.mentor_id == user_id)
    if new_status == 'cancelled':
        allowed = manager or meeting.organizer_id == user_id
    else:
        organizer = db.session.get(User, meeting.organizer_id)
        allowed = meeting.organizer_id != user_id and (manager or (
            role() == 'student' and organizer and organizer.role.lower() in ('lecturer', 'faculty', 'admin')
            and meeting.topic and group_access(meeting.topic.group)))
    if not allowed:
        return jsonify(error='Bạn không có quyền phản hồi lịch hẹn này.'), 403
    if meeting.status == new_status:
        return jsonify(message='Trạng thái lịch hẹn đã được cập nhật.', status=new_status), 200
    from models import AvailabilitySlot
    rejecting_booking = new_status == 'rejected' and AvailabilitySlot.query.filter_by(meeting_id=meeting.id).first()
    if meeting.status not in ('pending', 'approved') or (meeting.status == 'approved' and new_status != 'cancelled' and not rejecting_booking):
        return jsonify(error='Lịch hẹn đã được xử lý. Vui lòng tải lại danh sách.'), 409
    reason = clean_html(data.get('reason') or '').strip()
    if new_status == 'rejected' and not plain(reason):
        return jsonify(error='Vui lòng nhập lý do từ chối.'), 400
    prepared = prepare_files()
    written = []
    try:
        if new_status in ('rejected', 'cancelled'):
            release_linked_booking(meeting, user_id, preserve=True)
        elif new_status == 'pending':
            if AvailabilitySlot.query.filter_by(meeting_id=meeting.id).first():
                return jsonify(error='Lịch đã đặt được xác nhận; hãy hủy lịch nếu cần đổi khung giờ.'), 409
        meeting.status = new_status
        feedback = MeetingResponse(meeting_id=meeting.id, actor_id=user_id, status=new_status, reason=reason)
        db.session.add(feedback)
        db.session.flush()
        save_files(meeting, prepared, written, response=feedback)
        recipients = {meeting.organizer_id, meeting.topic.mentor_id if meeting.topic else None}
        if meeting.topic and meeting.topic.group:
            recipients.add(meeting.topic.group.leader_id)
            recipients.update(member.student_id for member in GroupMember.query.filter_by(
                group_id=meeting.topic.group_id).filter(GroupMember.status.in_(('accepted', 'joined'))))
        recipients -= {None, user_id}
        actor = db.session.get(User, user_id)
        action = {'approved': 'chấp nhận', 'rejected': 'từ chối', 'cancelled': 'hủy', 'pending': 'cập nhật'}[new_status]
        from html import escape
        message = f'{actor.full_name} đã {action} lịch hẹn "{meeting.title}".'
        # Feedback remains in the event history; notification links back to that detail.
        notification = escape(message)
        if reason:
            notification += '<div>' + reason + '</div>'
        if prepared:
            notification += f'<p>Có {len(prepared)} tệp đính kèm trong chi tiết lịch hẹn.</p>'
        for recipient in recipients:
            # Use each recipient's role when generating their navigation link.
            user = db.session.get(User, recipient)
            target = '/lecturer/calendar' if user and user.role.lower() == 'lecturer' else '/student/calendar'
            content = notification + f'<p><a href="{target}">Xem lịch &amp; phản hồi</a></p>'
            db.session.add(Notification(user_id=recipient, content=content))
        db.session.commit()
    except Exception as error:
        db.session.rollback()
        discard_files(written)
        from api_errors import classify_error
        classify_error(error)
    from email_utils import send_email_async
    for recipient in recipients:
        user = db.session.get(User, recipient)
        if user and user.email:
            try:
                send_email_async(user.email, f'[HOU S-RIMS] Lịch hẹn đã được {action}',
                    message + ('\nLý do / phản hồi: ' + plain(reason) if reason else '')
                    + '\nVào Lịch & Thông báo để xem chi tiết và tệp đính kèm.')
            except Exception:
                from flask import current_app
                current_app.logger.warning('Không gửi được email phản hồi lịch hẹn %s', meeting.id)
    return jsonify(message='Đã lưu phản hồi lịch hẹn.', status=new_status), 200


@calendar_bp.route('/attachments/<int:file_id>/download', methods=['GET'])
def download_meeting_attachment(file_id):
    from calendar_workflow import download_attachment
    return download_attachment(file_id)
