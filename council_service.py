"""The same council rules apply to manual creation, editing and automatic plans."""
from datetime import datetime
import re
import unicodedata
from sqlalchemy import text
from flask import abort
from models import db, Batch, Council, CouncilMember, Topic, User, Notification
from business_rules import now_local, audit


def score_summary(council, evaluations):
    members = {member.mentor_id for member in council.members}
    ballots = {row.evaluator_id: row for row in evaluations if row.evaluator_id in members}
    count = len(ballots)
    return dict(ballots=ballots, submitted=count, required=len(members),
                complete=len(members) >= 3 and count == len(members),
                average=round(sum(row.score for row in ballots.values()) / count, 2) if count else None)


def room_key(location):
    """Treat casing, Unicode variants and whitespace as the same room."""
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(location or '')).casefold())


def validate_room(day, location, council=None):
    key = room_key(location)
    if not key:
        return
    # A transaction lock also protects two concurrent bookings with disjoint
    # lecturers/topics/batches. No existing appointments are modified.
    connection = db.session.connection()
    if connection.dialect.name == 'postgresql':
        db.session.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))'),
                           {'scope': f'council-room:{day.isoformat()}:{key}'})
    elif connection.dialect.name == 'sqlite' and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql('BEGIN IMMEDIATE')
    rows = db.session.query(Council.id, Council.name, Council.location).filter(Council.meeting_date == day)
    if council:
        rows = rows.filter(Council.id != council.id)
    for other_id, name, booked_room in rows.all():
        if room_key(booked_room) == key:
            raise ValueError(f'Phòng "{str(location).strip()}" đã được xếp cho hội đồng "{name}" ngày {day:%d/%m/%Y}. '
                             'Mỗi phòng chỉ được xếp cho một hội đồng trong ngày, kể cả khác giờ. Hãy chọn phòng hoặc ngày khác.')


def schedule_overview(councils):
    """Use the same booking data for pickers and warnings about historical overlaps."""
    from collections import defaultdict
    rows = db.session.query(CouncilMember.mentor_id, User.full_name, Council.id, Council.meeting_date).join(
        Council, Council.id == CouncilMember.council_id).join(User, User.id == CouncilMember.mentor_id).filter(
        Council.meeting_date.isnot(None)).all()
    by_day = defaultdict(list)
    bookings = []
    for mentor_id, name, council_id, day in rows:
        by_day[(day, mentor_id)].append(council_id)
        bookings.append(dict(council_id=council_id, mentor_id=mentor_id, date=day.isoformat(), mentor_name=name))
    visible_ids = {council.id for council in councils}
    conflicts = defaultdict(list)
    for booking in bookings:
        cid = booking['council_id']
        if cid not in visible_ids:
            continue
        other_ids = sorted(set(by_day[(datetime.strptime(booking['date'], '%Y-%m-%d').date(), booking['mentor_id'])]) - {cid})
        if other_ids:
            conflicts[cid].append(dict(mentor_name=booking['mentor_name'], council_ids=other_ids))
    return bookings, dict(conflicts)

def validate(data, council=None):
    batch_id = data.get('batch_id') or (council.batch_id if council else None)
    batch = db.session.get(Batch, batch_id) if batch_id else None
    if not batch or batch.status != 'active':
        raise ValueError('Đợt NCKH không tồn tại hoặc đã kết thúc.')
    if council and batch.id!=council.batch_id:
        raise ValueError('Không thể chuyển hội đồng sang đợt NCKH khác.')
    name = str(data.get('name', council.name if council else '') or '').strip()
    if not 5 <= len(name) <= 255:
        raise ValueError('Tên hội đồng phải từ 5 đến 255 ký tự.')
    day = data.get('meeting_date') or (council.meeting_date.isoformat() if council and council.meeting_date else '')
    time = data.get('meeting_time') or (council.meeting_time.strftime('%H:%M') if council and council.meeting_time else '')
    try:
        meeting = datetime.strptime(day+' '+time, '%Y-%m-%d %H:%M')
    except (ValueError, TypeError):
        raise ValueError('Vui lòng nhập ngày và giờ họp hợp lệ.')
    if meeting <= now_local():
        raise ValueError('Thời gian họp phải ở tương lai.')
    location = str(data.get('location', council.location if council else '') or '').strip()
    if len(location) > 255:
        raise ValueError('Địa điểm tối đa 255 ký tự.')
    validate_room(meeting.date(), location, council)
    raw_topics = data.get('topics', [t.id for t in council.topics] if council else [])
    ids = [int(t.get('id') if isinstance(t, dict) else t) for t in raw_topics]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError('Cần ít nhất một đề tài; danh sách không được trùng.')
    topics = Topic.query.filter(Topic.id.in_(ids)).with_for_update().all()
    if len(topics) != len(ids):
        raise ValueError('Danh sách có đề tài không tồn tại.')
    # Use the same round locks as submission, review, publication and cancellation.
    from models import SubmissionRound, SubmissionRoundTarget
    SubmissionRound.query.join(SubmissionRoundTarget).filter(
        SubmissionRoundTarget.topic_id.in_(ids)).order_by(SubmissionRound.id).populate_existing().with_for_update(
            of=SubmissionRound).all()
    for topic in topics:
        if topic.batch_id != batch.id or (topic.council_id and (not council or topic.council_id != council.id)):
            raise ValueError('Đề tài khác đợt hoặc đã thuộc hội đồng khác.')
        ok, reason = topic.check_council_eligibility()
        if not ok:
            raise ValueError(f'{topic.title}: {reason}')
    roles = {}
    for key, saved in [('president','president'),('secretary','secretary'),('members','member')]:
        fallback = [m.mentor_id for m in council.members if m.role == saved] if council else []
        value = data.get(key, fallback)
        if not isinstance(value,list):
            raise ValueError('Thành phần hội đồng không hợp lệ.')
        roles[key] = [int(x) for x in value]
    if len(roles['president']) != 1 or len(roles['secretary']) != 1 or not roles['members']:
        raise ValueError('Cần một Chủ tịch, một Thư ký và ít nhất một Ủy viên.')
    all_ids = sum(roles.values(), [])
    if len(all_ids) != len(set(all_ids)):
        raise ValueError('Mỗi giảng viên chỉ giữ một vai trò trong hội đồng.')
    # Lock shared lecturers in one order so concurrent requests cannot both book a day.
    lecturers = User.query.filter(User.id.in_(all_ids), User.role.ilike('lecturer')).order_by(User.id).with_for_update().all()
    if len(lecturers) != len(all_ids):
        raise ValueError('Thành viên hội đồng phải là giảng viên hợp lệ.')
    block = data.get('block_supervisor', True)
    block = block.strip().lower() in ('true','1','yes') if isinstance(block,str) else bool(block)
    if block and any(t.mentor_id in all_ids for t in topics):
        raise ValueError('GVHD không được nghiệm thu đề tài do mình hướng dẫn khi bật chặn.')
    for membership in CouncilMember.query.join(Council).filter(
            CouncilMember.mentor_id.in_(all_ids), Council.meeting_date == meeting.date()).all():
        other = membership.council
        if council and other.id == council.id:
            continue
        lecturer = next(user for user in lecturers if user.id == membership.mentor_id)
        raise ValueError(f'{lecturer.full_name} đã tham gia hội đồng "{other.name}" ngày {meeting:%d/%m/%Y}. '
                         'Mỗi giảng viên chỉ được tham gia một hội đồng trong ngày; hãy chọn ngày hoặc giảng viên khác.')
    return dict(batch=batch,name=name,meeting=meeting,location=location,topics=topics,roles=roles,raw_topics=raw_topics)

def save(data, council=None, commit=True):
    checked = validate(data,council)
    council = council or Council(batch_id=checked['batch'].id,name=checked['name'])
    council.name = checked['name']
    council.meeting_date = checked['meeting'].date()
    council.meeting_time = checked['meeting'].time()
    council.location = checked['location']
    council.decision_number = str(data.get('decision_number',council.decision_number) or '')[:100]
    db.session.add(council);db.session.flush()
    for member in CouncilMember.query.filter_by(council_id=council.id).all():
        db.session.delete(member)
    db.session.flush()
    db.session.expire(council,['members'])
    for field,r in [('president','president'),('secretary','secretary'),('members','member')]:
        for mid in checked['roles'][field]:
            db.session.add(CouncilMember(council_id=council.id,mentor_id=mid,role=r))
    # Keep the ORM and the database consistent when retaining topics during an edit.
    # Bulk clearing without synchronization made a retained topic silently lose its council.
    selected_ids = {topic.id for topic in checked['topics']}
    for previous in Topic.query.filter_by(council_id=council.id).all():
        if previous.id not in selected_ids:
            previous.council_id = None
            previous.presentation_time = None
    for t in checked['topics']:
        t.council_id=council.id
        t.presentation_time=None  # One published council session, no per-group fixed times.
    audit('save_council','council',council.id,{'topic_ids':[t.id for t in checked['topics']]})
    db.session.flush()
    from email_utils import send_email_async
    recipient_ids = set(sum(checked['roles'].values(),[]))
    for t in checked['topics']:
        if t.group:
            recipient_ids.update(m.student_id for m in t.group.members if m.status in ('accepted','joined'))
    for uid in recipient_ids:
        user = db.session.get(User,uid)
        date = council.meeting_date.strftime('%d/%m/%Y')
        text = f'Hội đồng #{council.id}: {council.name}. Ngày báo cáo: {date}. Địa điểm: {council.location or "Chưa xác định"}.'
        text += f' Giờ họp: {council.meeting_time.strftime("%H:%M")}.'
        db.session.add(Notification(user_id=uid,content=text))
        if user.email:
            send_email_async(user.email,'[HOU S-RIMS] Lịch hội đồng NCKH',text)
    db.session.commit() if commit else db.session.flush()
    return council
