from flask import Blueprint, jsonify, session, request
from models import db, Notification
from communications import notification_record

notifications_bp = Blueprint('notifications_api', __name__, url_prefix='/api/notifications')


@notifications_bp.route('/delivery-status',methods=['GET','POST'])
def delivery_status():
    if session.get('role') not in ('faculty','admin'):
        return jsonify(error='Bạn không có quyền xem trạng thái gửi email.'),403
    if request.method=='POST':
        from email_utils import check_smtp_connection,request_mail_delivery
        if (request.get_json(silent=True) or {}).get('dispatch_only') is True:
            return jsonify(worker_requested=request_mail_delivery()),202
        result=check_smtp_connection()
        result['worker_requested']=request_mail_delivery() if result['connected'] else False
        if not result['worker_requested']:
            from flask import g
            result['worker_reason']=getattr(g,'mail_worker_error',None)
        return jsonify(result)
    from email_utils import outbox_status
    return jsonify(outbox_status())


@notifications_bp.route('/cron/deliver-mail',methods=['GET','POST'])
def deliver_mail():
    import os,hmac
    expected=os.getenv('CRON_SECRET','')
    provided=request.headers.get('Authorization','').removeprefix('Bearer ')
    if not expected or not hmac.compare_digest(expected,provided):
        return jsonify(error='Unauthorized'),401
    from email_utils import deliver_pending_mail
    result=deliver_pending_mail(limit=10,automatic_only=True)
    return jsonify(result),200 if result['status']=='ready' else 503


@notifications_bp.route('/view',methods=['GET','POST'])
def mailbox_view():
    user_id=session.get('user_id')
    if not user_id:return jsonify(error='Unauthorized'),401
    owned=Notification.query.filter_by(user_id=user_id)
    unread=owned.filter_by(is_read=False).count();total=owned.count()
    if request.method=='GET':
        entries=db.session.query(Notification.id,Notification.is_read).filter_by(user_id=user_id).order_by(
            Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).all()
        return jsonify(entries=[dict(id=row.id,is_read=bool(row.is_read)) for row in entries],unread=unread,read=total-unread)
    data=request.get_json(silent=True)
    if not isinstance(data,dict):return jsonify(error='Yêu cầu hộp thư không hợp lệ.'),400
    ids=data.get('ids')
    if not isinstance(ids,list) or len(ids)>100000 or any(type(value) is not int or not 1<=value<=2147483647 for value in ids):
        return jsonify(error='Danh sách thông báo không hợp lệ.'),400
    if len(set(ids))!=len(ids):return jsonify(error='Danh sách thông báo bị trùng.'),400
    page=data.get('page',1);per_page=data.get('per_page',10);search=data.get('q','')
    if type(page) is not int or page<1 or type(per_page) is not int or not 1<=per_page<=30 or not isinstance(search,str) or len(search)>200:
        return jsonify(error='Thông tin phân trang không hợp lệ.'),400
    matches=owned
    if search.strip():
        term=search.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        matches=matches.filter(Notification.content.ilike('%'+term+'%',escape='\\'))
    allowed={row[0] for row in matches.with_entities(Notification.id).all()}
    ordered_ids=[value for value in ids if value in allowed]
    count=len(ordered_ids);pages=max(1,(count+per_page-1)//per_page);page=min(page,pages)
    selected=ordered_ids[(page-1)*per_page:page*per_page]
    rows={row.id:row for row in owned.filter(Notification.id.in_(selected)).all()}
    return jsonify(items=[notification_record(rows[key]) for key in selected],page=page,pages=pages,total=count,
        per_page=per_page,unread=unread,read=total-unread)

@notifications_bp.route('', methods=['GET'])
def get_notifications():
    """
    Get all notifications for the current logged-in user
    ---
    tags:
      - Notifications
    responses:
      200:
        description: List of notifications
    """
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Unauthorized'}), 401

    query=Notification.query.filter_by(user_id=user_id)
    if 'page' in request.args:
        state=request.args.get('filter','all')
        if state in ('read','unread'):query=query.filter(Notification.is_read.is_(state=='read'))
        search=request.args.get('q','').strip()[:200]
        if search:query=query.filter(Notification.content.ilike('%'+search.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%',escape='\\'))
        per_page=min(30,max(1,request.args.get('per_page',10,type=int)))
        total=query.count();pages=max(1,(total+per_page-1)//per_page)
        page=min(pages,max(1,request.args.get('page',1,type=int)))
        rows=query.order_by(Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).offset((page-1)*per_page).limit(per_page).all()
        unread=Notification.query.filter_by(user_id=user_id,is_read=False).count()
        all_count=Notification.query.filter_by(user_id=user_id).count()
        return jsonify(items=[notification_record(n) for n in rows],page=page,pages=pages,total=total,per_page=per_page,unread=unread,read=all_count-unread)
    notifs = query.order_by(Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()).all()
    result = [notification_record(n) for n in notifs]
    return jsonify(result), 200

@notifications_bp.get('/<int:notif_id>')
def get_notification(notif_id):
    if not session.get('user_id'):return jsonify(error='Unauthorized'),401
    row=Notification.query.filter_by(id=notif_id,user_id=session['user_id']).first_or_404()
    return jsonify(notification_record(row))

@notifications_bp.route('/<int:notif_id>/read', methods=['PATCH'])
def mark_read(notif_id):
    """Mark a notification as read"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Unauthorized'}), 401

    notif = Notification.query.filter_by(id=notif_id, user_id=user_id).first()
    if not notif:
        return jsonify({'error': 'Not found'}), 404

    notif.is_read = True
    db.session.commit()
    return jsonify({'message': 'Marked as read'}), 200

@notifications_bp.route('/read', methods=['DELETE'])
def delete_read_notifications():
    """Delete all read notifications for the current user"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Unauthorized'}), 401

    Notification.query.filter_by(user_id=user_id, is_read=True).delete()
    db.session.commit()
    return jsonify({'message': 'Deleted read notifications'}), 200


@notifications_bp.delete('')
def delete_all_notifications():
    user_id=session.get('user_id')
    if not user_id:return jsonify(error='Unauthorized'),401
    deleted=Notification.query.filter_by(user_id=user_id).delete(synchronize_session=False)
    db.session.commit()
    return jsonify(message='Đã xóa tất cả thư thông báo của bạn.',deleted_count=deleted),200

@notifications_bp.route('/sync', methods=['GET'])
def sync_notifications():
    """
    Real-time synchronization endpoint for notifications, invitations, topic status, and role counters
    """
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Unauthorized'}), 401

    from models import Notification, GroupMember, Topic, Group, User, Batch
    
    current_u = User.query.get(user_id)
    user_role = (current_u.role if current_u else '').lower()
    batch_ids=[row[0] for row in db.session.query(Batch.id).all()] if user_role in ('faculty','admin') else None
    
    # 1. Notifications
    notifs = Notification.query.filter_by(user_id=user_id).order_by(
        Notification.is_read.asc(),Notification.created_at.desc(),Notification.id.desc()
    ).limit(30).all()
    
    unread_notifs_count = Notification.query.filter_by(user_id=user_id,is_read=False).count()
    
    active_batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    active_batch_id = active_batch.id if active_batch else None

    # 2. Received Invitations (memberships where current user is NOT leader)
    received_invitations = []
    memberships_q = GroupMember.query.filter_by(student_id=user_id)
    if active_batch_id:
        memberships_q = memberships_q.join(Group).filter(Group.batch_id == active_batch_id)
    memberships = memberships_q.all() if active_batch_id else []
    for m in memberships:
        if m.group and m.group.leader_id != user_id and m.status in ['pending', 'invited']:
            topic = m.group.topics[0] if (m.group.topics and len(m.group.topics) > 0) else None
            received_invitations.append({
                'id': m.id,
                'group_id': m.group_id,
                'group_name': m.group.name,
                'leader_name': m.group.leader.full_name if m.group.leader else '',
                'topic_title': topic.title if topic else 'NCKH',
                'status': m.status
            })
            
    pending_inv_count = sum(1 for inv in received_invitations if inv['status'] in ['pending', 'invited'])
    total_badge_count = unread_notifs_count + pending_inv_count
    
    # 3. Group and topic status (for live member acceptance & topic progress updates)
    group_data = None
    sent_pending_invitations = []
    led_group = None
    if active_batch_id:
        led_group = Group.query.filter_by(leader_id=user_id, batch_id=active_batch_id).order_by(Group.id.desc()).first()
        if not led_group and memberships:
            # Check any group user is member of (khi đã chính thức đồng ý tham gia)
            accepted_m = [m for m in memberships if m.status in ['accepted', 'joined']]
            if accepted_m:
                first_m = accepted_m[0]
                if first_m.group and first_m.group.batch_id == active_batch_id:
                    led_group = first_m.group

    if led_group:
        g_topic = led_group.topics[0] if (led_group.topics and len(led_group.topics) > 0) else None
        
        status_map = {'waiting_for_members': 0, 'pending': 1, 'faculty_pending': 2, 'approved': 3, 'rejected': 0}
        step = status_map.get(g_topic.status if g_topic else '', 1)
        pct = {'approved':100,'faculty_pending':66,'pending':33}.get(g_topic.status if g_topic else '',0)
        
        status_labels = {
            'approved': 'ĐÃ PHÊ DUYỆT CHÍNH THỨC',
            'faculty_pending': 'GV ĐÃ DUYỆT • CHỜ KHOA DUYỆT',
            'waiting_for_members': 'CHỜ THÀNH VIÊN XÁC NHẬN',
            'rejected': 'TỪ CHỐI PHÊ DUYỆT',
            'pending': 'ĐANG CHỜ GV DUYỆT'
        }
        
        # Check rejected members in group
        rejected_members = [gm for gm in led_group.members if gm.status in ['rejected', 'declined']]
        has_rejected = len(rejected_members) > 0
        rejected_names = [gm.student.full_name if gm.student else f"SV {gm.student_id}" for gm in rejected_members]

        # Check pending invitations sent by leader
        if led_group.leader_id == user_id:
            for gm in led_group.members:
                if gm.student_id != user_id and gm.status in ['pending', 'invited']:
                    sent_pending_invitations.append({
                        'student_id': gm.student_id,
                        'full_name': gm.student.full_name if gm.student else '',
                        'student_code': gm.student.student_id or (gm.student.username if gm.student else '')
                    })

        group_data = {
            'group_id': led_group.id,
            'member_count':led_group.member_count,
            'invitation_history':__import__('group_invitations').invitation_history(led_group),
            'leader_id': led_group.leader_id,
            'group_name': led_group.name,
            'is_leader': bool(led_group.leader_id == user_id),
            'topic': {
                'id': g_topic.id if g_topic else None,
                'title': g_topic.title if g_topic else '',
                'status': g_topic.status if g_topic else '',
                'status_label': status_labels.get(g_topic.status, 'ĐANG CHỜ GV DUYỆT') if g_topic else '',
                'step': step,
                'pct': pct,
                'mentor_id': g_topic.mentor_id if g_topic else None,
                'mentor_name': g_topic.mentor.full_name if (g_topic and g_topic.mentor) else 'Chưa có',
                'group_id': led_group.id,
                'group_name': led_group.name,
                'description': g_topic.description or '' if g_topic else '',
                'has_rejected_members': has_rejected,
                'rejected_names': rejected_names,
                'members': [
                    {
                        'student_id': gm.student_id,
                        'full_name': gm.student.full_name if gm.student else '',
                        'student_code': gm.student.student_id or (gm.student.username if gm.student else ''),
                        'faculty': gm.student.faculty if gm.student else '',
                        'status': gm.status,
                        'is_leader': bool(gm.student_id == led_group.leader_id)
                    }
                    for gm in led_group.members
                ]
            } if g_topic else None,
            'members': [
                {
                    'student_id': gm.student_id,
                    'name': gm.student.full_name if gm.student else '',
                    'email':gm.student.email if gm.student else '',
                    'code': gm.student.student_id or (gm.student.username if gm.student else ''),
                    'faculty': gm.student.faculty if gm.student else '',
                    'status': gm.status
                }
                for gm in led_group.members
            ]
        }

    # 4. Role-specific counts and system state hash (Lecturer, Faculty & Admin)
    lecturer_pending_count = 0
    faculty_pending_count = 0
    faculty_topic_count = 0
    if user_role == 'lecturer':
        lecturer_pending_count = Topic.query.filter_by(mentor_id=user_id, status='pending').count()
    elif user_role in ['faculty', 'admin']:
        faculty_pending_count = Topic.query.filter_by(status='faculty_pending').count()
        year=session.get('academic_year') or (active_batch.academic_year if active_batch else '')
        faculty_topic_count=Topic.query.join(Batch).filter(Batch.academic_year==year,Batch.status!='hidden',Topic.status.in_(['faculty_pending','approved','rejected'])).count()

    # Tính toán dấu vết dữ liệu hệ thống (data fingerprint) để đồng bộ tự động thời gian thực cho Khoa và Admin
    system_state_hash = ""
    try:
        from models import Submission, Batch
        latest_sub = Submission.query.order_by(Submission.id.desc()).first()
        latest_sub_id = latest_sub.id if latest_sub else 0
        latest_sub_status = latest_sub.status if latest_sub else ''
        latest_sub_fac = latest_sub.faculty_status if latest_sub else ''
        
        latest_topic_q = Topic.query
        if active_batch_id:
            latest_topic_q = latest_topic_q.filter_by(batch_id=active_batch_id)
        latest_topic = latest_topic_q.order_by(Topic.id.desc()).first()
        latest_topic_id = latest_topic.id if latest_topic else 0
        latest_topic_status = latest_topic.status if latest_topic else ''
        
        sub_count = Submission.query.count()
        topic_count = Topic.query.count()
        batch_count = len(batch_ids) if batch_ids is not None else Batch.query.count()
        approved_sub_count = Submission.query.filter_by(status='approved').count()
        
        import json
        from hashlib import sha256
        visible_topics = Topic.query.join(Batch).filter(Batch.status != 'hidden')
        if user_role == 'lecturer':
            visible_topics = visible_topics.filter(Topic.mentor_id == user_id)
        elif user_role == 'student':
            visible_topics = visible_topics.filter(Topic.group_id.in_([m.group_id for m in GroupMember.query.filter_by(student_id=user_id).all()]))
        ids = [t.id for t in visible_topics.all()]
        snapshot = {
            'topics':[(t.id,t.title,t.status,t.mentor_id,t.council_id,t.defense_status,t.defense_score) for t in visible_topics.order_by(Topic.id).all()],
            'submissions':[(s.id,s.status,s.faculty_status,s.feedback,s.faculty_feedback) for s in Submission.query.filter(Submission.topic_id.in_(ids)).order_by(Submission.id).all()],
            'groups':[(m.group_id,m.student_id,m.status) for m in GroupMember.query.filter(GroupMember.group_id.in_([t.group_id for t in visible_topics.all()])).order_by(GroupMember.id).all()],
        }
        system_state_hash = sha256(json.dumps(snapshot,ensure_ascii=False,default=str).encode('utf-8')).hexdigest()
    except Exception:
        system_state_hash = f"{faculty_pending_count}_{lecturer_pending_count}"

    chat_groups=__import__('chat_state').group_summaries([g for g in Group.query.filter_by(batch_id=active_batch_id).all() if (
        (g.leader_id == user_id or g.mentor_id == user_id or any(m.student_id==user_id and m.status in ('accepted','joined') for m in g.members))
        and any(t.status=='approved' for t in g.topics))],user_id)
    from models import Message
    private_unread=Message.query.filter(Message.group_id.is_(None),Message.receiver_id==user_id,Message.is_read.is_(False)).count()
    from sqlalchemy import or_,func
    private_chat_revision=db.session.query(func.max(Message.id)).filter(Message.group_id.is_(None),or_(Message.sender_id==user_id,Message.receiver_id==user_id)).scalar() or 0
    from research_community import summary as community_summary
    community = community_summary(db.session.get(User, user_id))
    return jsonify({
        'total_badge_count': total_badge_count,
        'batch_ids':batch_ids,
        'registration_context':{**__import__('business_rules').registration_context(active_batch),'group_id':led_group.id if led_group else None},
        'unread_notifs_count': unread_notifs_count,
        'pending_invitations_count': pending_inv_count,
        'invitations': received_invitations,
        'sent_pending_invitations': sent_pending_invitations,
        'notifications': [notification_record(n) for n in notifs],
        'group_data': group_data,
        'chat_groups':chat_groups,
        'chat_community':community,
        'private_chat_revision':private_chat_revision,
        'chat_unread_count':sum(group['unread_count'] for group in chat_groups)+private_unread+(community['unread_count'] if community else 0),
        'user_role': user_role,
        'lecturer_pending_count': lecturer_pending_count,
        'faculty_pending_count': faculty_pending_count,
        'faculty_topic_count': faculty_topic_count,
        'system_state_hash': system_state_hash,
        'portal_revision': __import__('live_revision').current_revision()
    }), 200


# API CRON NHẮC VIỆC TỰ ĐỘNG (DEADLINE & HỘI ĐỒNG)
@notifications_bp.route('/cron/check-deadlines', methods=['GET', 'POST'])
def trigger_deadline_reminders():
    """
    Trigger quét hạn deadline báo cáo và lịch họp Hội đồng để gửi email/thông báo nhắc việc
    """
    try:
        from submission_rounds import dispatch_round_reminders
        round_notices = dispatch_round_reminders()
        from event_mailer import check_and_send_deadline_reminders
        sent = check_and_send_deadline_reminders()
        return jsonify({
            'status': 'success',
            'message': f'Đã quét và gửi thành công {len(sent)} thông báo nhắc việc tự động!',
            'reminders_count': len(sent) + round_notices,
            'reminders': sent
        }), 200
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        return jsonify({'status': 'error', 'error': str(e)}), 500
