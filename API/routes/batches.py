from upload_store import write_upload
from flask import Blueprint, request, jsonify, session
from models import db, Batch
from datetime import datetime
from academic_year import current_academic_year
from business_rules import academic_year_error

batches_bp = Blueprint('batches', __name__, url_prefix='/api/batches')


@batches_bp.post('/guidance-uploads')
def create_guidance_upload():
    from batch_uploads import issue_upload
    return jsonify(issue_upload(request.get_json(silent=True) or {})),201


@batches_bp.delete('/guidance-uploads')
def discard_guidance_upload():
    from batch_uploads import decode_ticket,staging_path
    from upload_store import delete_upload
    data=decode_ticket((request.get_json(silent=True) or {}).get('ticket',''))
    delete_upload(staging_path(data))
    return jsonify(message='Đã hủy tài liệu tạm.'),200


@batches_bp.put('/guidance-uploads/content')
def receive_guidance_upload():
    # A local-development adapter. Production bytes go directly to private Storage.
    from flask import abort
    from batch_uploads import decode_ticket,staging_path
    from upload_store import remote_uploads
    import hashlib
    if remote_uploads():abort(404)
    data=decode_ticket(request.args.get('ticket',''))
    if request.content_length!=data['size']:raise ValueError('Dung lượng tài liệu đã thay đổi.')
    raw=request.get_data()
    if hashlib.sha256(raw).hexdigest()!=data['sha256']:raise ValueError('Nội dung tài liệu đã thay đổi.')
    write_upload(staging_path(data),raw)
    return jsonify(message='Đã tải tài liệu.'),200


def parse_batch_date(value, label):
    if value is None or value == '':
        raise ValueError(f'Vui lòng chọn {label}.')
    try:
        return datetime.strptime(value, '%Y-%m-%d')
    except (TypeError, ValueError):
        raise ValueError(f'{label.capitalize()} không hợp lệ. Dùng định dạng YYYY-MM-DD.') from None


def validate_batch_schedule(start, end, deadline):
    if start is None or end is None:
        raise ValueError('Vui lòng chọn cả ngày bắt đầu và ngày kết thúc.')
    if end.date() <= start.date():
        raise ValueError('Ngày kết thúc phải sau ngày bắt đầu.')
    if deadline is not None and not start.date() <= deadline.date() <= end.date():
        raise ValueError('Hạn nộp báo cáo phải nằm trong khoảng từ ngày bắt đầu đến ngày kết thúc.')


@batches_bp.route('', methods=['POST'])
def create_batch():
    """
    Create a new batch
    ---
    tags:
      - Batches
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          properties:
            name:
              type: string
              example: Đợt 1 NCKH 2026
            start_date:
              type: string
              example: 2026-09-01
            end_date:
              type: string
              example: 2026-12-31
    responses:
      201:
        description: Batch created successfully
      400:
        description: Invalid input
    """
    if request.is_json:
        data = request.get_json() or {}
    else:
        data = request.form or {}
    
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Thiếu trường bắt buộc: Tên đợt (name)'}), 400

    academic_year = data.get('academic_year') or current_academic_year()
    if isinstance(academic_year,str):
        academic_year = academic_year.strip()
    year_error = academic_year_error(academic_year)
    if year_error:
        return jsonify(error=year_error),400
    if data.get('status','active') not in ('active','completed','hidden'):
        return jsonify(error='Trạng thái đợt không hợp lệ.'),400
    # Ràng buộc nghiệp vụ: Mỗi năm học chỉ được triển khai duy nhất 1 đợt NCKH
    existing_batch = Batch.query.filter(Batch.academic_year == academic_year, Batch.status == 'active').first()
    
    if existing_batch:
        msg = f"Năm học {academic_year} đã có đợt NCKH '{existing_batch.name}' đang có hiệu lực. Theo quy định, mỗi năm học chỉ được triển khai 1 đợt NCKH duy nhất. Vui lòng xóa hoặc kết thúc đợt hiện tại trước khi triển khai đợt mới cho năm học này."
        return jsonify({'error': msg}), 400
        
    
    doc_paths = []
    saved_guidance = None
    try:
        batch_name = (data.get('name') or '').strip()
        if not batch_name or not 3<=len(batch_name)<=100:
            return jsonify({'error': 'Tên Đợt NCKH phải có từ 3 đến 100 ký tự!'}), 400

        try:
            start_date = parse_batch_date(data.get('start_date'), 'ngày bắt đầu')
            end_date = parse_batch_date(data.get('end_date'), 'ngày kết thúc')
            deadline_value = data.get('submission_deadline')
            submission_deadline = (end_date if deadline_value in (None, '')
                                   else parse_batch_date(deadline_value, 'hạn nộp báo cáo'))
            validate_batch_schedule(start_date, end_date, submission_deadline)
            from business_rules import now_local
            today=now_local().date()
            if start_date.date()<today:
                raise ValueError(f'Ngày bắt đầu đợt mới phải từ hôm nay ({today:%d/%m/%Y}) trở đi.')
        except ValueError as error:
            return jsonify(error=str(error)), 400
            
        from batch_uploads import save_guidance
        saved_guidance=save_guidance(data)
        doc_filenames=[path.name for path in saved_guidance.paths]
        doc_paths=[str(path) for path in saved_guidance.paths]
                
        doc_filename_str = '|'.join(doc_filenames) if doc_filenames else ''
        
        new_batch = Batch(
            name=data['name'],
            type='NCKH',
            start_date=start_date,
            end_date=end_date,
            submission_deadline=submission_deadline,
            status=data.get('status', 'active'),
            academic_year=academic_year,
            description=data.get('description'),
            guidance_doc=doc_filename_str
        )
        db.session.add(new_batch)
        db.session.flush()
        
        from models import User, Notification
        from sqlalchemy import func
        users = db.session.execute(db.select(User.id,User.email).where(func.lower(User.role).in_(['student', 'lecturer']))).all()
        
        b_start_str = start_date.strftime('%d/%m/%Y') if start_date else 'Chưa công bố'
        b_submit_str = submission_deadline.strftime('%d/%m/%Y') if submission_deadline else 'Chưa công bố'
        b_end_str = end_date.strftime('%d/%m/%Y') if end_date else 'Chưa công bố'
        
        # Build compact timeline HTML for system notification
        notif_content = f"""
        <h5 style='color: #0f172a; margin-bottom: 8px; font-weight: 700;'>{new_batch.name}</h5>
        <div style='background: #f8f9fa; padding: 10px; border-radius: 6px; font-size: 13px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center;'>
            <span class='badge bg-primary'>{new_batch.type}</span>
            <span class='badge bg-secondary'>{new_batch.academic_year}</span>
            <span class='text-muted'><i class='fa-regular fa-calendar me-1'></i>{b_start_str}</span>
            <span class='text-muted'><i class='fa-solid fa-arrow-right'></i></span>
            <span class='text-danger fw-bold'><i class='fa-regular fa-calendar-xmark me-1'></i>{b_submit_str}</span>
        </div>
        """
        if new_batch.description:
            notif_content += f"<div style='margin-top: 15px;'><strong>Mô tả chi tiết:</strong><br>{new_batch.description}</div>"

        if doc_filename_str:
            # Join filenames with ||| for frontend parsing
            notif_content += "|||" + "|||".join(doc_filename_str.split('|'))
            
        for u in users:
            # Add to system notification
            notif = Notification(user_id=u.id, content=notif_content)
            db.session.add(notif)
            
        from email_utils import enqueue_mail
        for user in users:
            if user.email:
                content=f"Đợt {new_batch.name} ({new_batch.academic_year}) đã mở. Bắt đầu: {b_start_str}; hạn nộp: {b_submit_str}; kết thúc: {b_end_str}."
                enqueue_mail(user.email,'[HOU S-RIMS] Mở đợt NCKH',content,attachment_paths=doc_paths,
                             category='batch_open',reference={'batch_id':new_batch.id})

        db.session.commit()
        session['academic_year']=new_batch.academic_year
        from flask import g
        defer_mail=request.headers.get('Prefer')=='respond-async'
        g.mail_delivery_deferred=defer_mail
        
        return jsonify({
            'message': 'Batch created successfully',
            'mail_dispatch_deferred':defer_mail,
            'batch': {
                'id': new_batch.id,
                'academic_year':new_batch.academic_year,
                'name': new_batch.name,
                'type': new_batch.type,
                'status': new_batch.status
            }
        }), 201
    except ValueError as error:
        db.session.rollback()
        if saved_guidance:saved_guidance.rollback()
        return jsonify(error=str(error)),400
    except Exception as e:
        db.session.rollback()
        if saved_guidance:saved_guidance.rollback()
        from api_errors import classify_error
        classify_error(e)

@batches_bp.route('', methods=['GET'])
def get_batches():
    """
    Get all batches
    ---
    tags:
      - Batches
    responses:
      200:
        description: List of all batches
    """
    batches = Batch.query.all()
    result = []
    for batch in batches:
        result.append({
            'id': batch.id,
            'name': batch.name,
            'start_date': batch.start_date.strftime('%Y-%m-%d') if batch.start_date else None,
            'end_date': batch.end_date.strftime('%Y-%m-%d') if batch.end_date else None,
            'status': batch.status
        })
    return jsonify(result), 200

@batches_bp.route('/<int:batch_id>', methods=['PUT'])
def update_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    data = (request.get_json(silent=True) or {}) if request.is_json else request.form
    new_academic_year=batch.academic_year
    if 'academic_year' in data:
        new_academic_year=(data.get('academic_year') or '').strip()
        year_error=academic_year_error(new_academic_year, existing=batch.academic_year)
        if year_error:return jsonify(error=year_error),400
    
    
    if 'name' in data:
        name = (data.get('name') or '').strip()
        if not name or not 3<=len(name)<=100:
            return jsonify({'error': 'Tên Đợt NCKH phải có từ 3 đến 100 ký tự!'}), 400
        batch.name = name

    if {'start_date', 'end_date', 'submission_deadline'}.intersection(data):
        try:
            start = batch.start_date
            end = batch.end_date
            deadline = batch.submission_deadline
            if 'start_date' in data:
                start = parse_batch_date(data['start_date'], 'ngày bắt đầu')
            if 'end_date' in data:
                end = parse_batch_date(data['end_date'], 'ngày kết thúc')
            if 'submission_deadline' in data:
                value = data['submission_deadline']
                deadline = end if value in (None, '') else parse_batch_date(value, 'hạn nộp báo cáo')
            elif 'end_date' in data and deadline == batch.end_date:
                deadline = end
            validate_batch_schedule(start, end, deadline)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        batch.start_date = start
        batch.end_date = end
        batch.submission_deadline = deadline
    if data.get('status'):
        if data['status'] not in ('active','completed','hidden'):
            return jsonify(error='Trạng thái đợt không hợp lệ.'),400
        batch.status = data['status']
    if 'description' in data:
        batch.description = data['description']
    batch.academic_year = new_academic_year
    if batch.status=='active' and Batch.query.filter(Batch.academic_year==batch.academic_year,Batch.status=='active',Batch.id!=batch.id).first():
        return jsonify(error='Năm học đã có một đợt NCKH đang mở.'),409
    batch.type='NCKH'
        
    saved_guidance = None
    try:
        from batch_uploads import save_guidance
        saved_guidance=save_guidance(data)
        if saved_guidance.paths:batch.guidance_doc='|'.join(path.name for path in saved_guidance.paths)
            
        db.session.commit()
    except Exception:
        db.session.rollback()
        if saved_guidance:saved_guidance.rollback()
        raise
    return jsonify({'message': 'Batch updated successfully'}), 200

def cascade_delete_batch_data(batch_id):
    from models import ResearchCommunityMessage, ResearchCommunityMember
    # The shared NCKH conversation is reset when an academic batch is deleted.
    # Keep this in the same transaction as the rest of the cascade.
    ResearchCommunityMessage.query.delete(synchronize_session=False)
    ResearchCommunityMember.query.update({'last_read_message_id': 0}, synchronize_session=False)
    from models import (Council, CouncilMember, Evaluation, Topic, Group, GroupMember,
                        Message, ProgressRound, RoundMilestone, AvailabilitySlot,
                        SubmissionRound, SubmissionRoundTarget, SubmissionRoundDocument,
                        SubmissionRoundNotice, RoundSubmission, OutgoingEmail)
    from business_rules import delete_topic_data,audit
    import json
    report_round_ids=[row.id for row in SubmissionRound.query.filter_by(batch_id=batch_id).with_for_update().all()]
    suppressed=0
    for mail in OutgoingEmail.query.filter(OutgoingEmail.status.in_(('pending','failed')),
            OutgoingEmail.payload_json.contains('"batch_open"')).with_for_update().all():
        try:payload=json.loads(mail.payload_json)
        except (TypeError,ValueError):continue
        if isinstance(payload,dict) and payload.get('category')=='batch_open' and payload.get('reference')=={'batch_id':batch_id}:
            mail.status='cancelled';mail.updated_at=datetime.utcnow();suppressed+=1
    if report_round_ids:
        # Cancel only this batch's queued report mail before removing its campaign records.
        for mail in OutgoingEmail.query.filter(OutgoingEmail.status.in_(('pending','failed')),
                OutgoingEmail.payload_json.contains('"report_round"')).with_for_update().all():
            try:payload=json.loads(mail.payload_json)
            except (TypeError,ValueError):continue
            if not isinstance(payload,dict):continue
            reference=payload.get('reference')
            if payload.get('category')=='report_round' and isinstance(reference,dict) and reference.get('round_id') in report_round_ids:
                mail.status='cancelled';mail.updated_at=datetime.utcnow();suppressed+=1
        RoundSubmission.query.filter(RoundSubmission.round_id.in_(report_round_ids)).delete(synchronize_session=False)
        SubmissionRoundTarget.query.filter(SubmissionRoundTarget.round_id.in_(report_round_ids)).delete(synchronize_session=False)
        SubmissionRoundDocument.query.filter(SubmissionRoundDocument.round_id.in_(report_round_ids)).delete(synchronize_session=False)
        SubmissionRoundNotice.query.filter(SubmissionRoundNotice.round_id.in_(report_round_ids)).delete(synchronize_session=False)
        # Bulk removal avoids ORM relationship updates against the rows removed above.
        SubmissionRound.query.filter(SubmissionRound.id.in_(report_round_ids)).delete(synchronize_session=False)
    audit('delete_batch','batch',batch_id,dict(report_rounds=len(report_round_ids),suppressed_emails=suppressed))
    for topic in Topic.query.filter_by(batch_id=batch_id).all():
        delete_topic_data(topic)
    for group in Group.query.filter_by(batch_id=batch_id).all():
        AvailabilitySlot.query.filter_by(group_id=group.id).update({'group_id':None,'booked_by_id':None,'booked_at':None,'meeting_id':None,'status':'open'})
        Message.query.filter_by(group_id=group.id).delete(synchronize_session=False)
        for inv in Message.query.filter_by(message_type='invitation').all():
            try:meta=json.loads(inv.meta_data or '{}')
            except ValueError:continue
            if isinstance(meta,dict) and str(meta.get('invite_group_id',meta.get('group_id')))==str(group.id):db.session.delete(inv)
        GroupMember.query.filter_by(group_id=group.id).delete(synchronize_session=False)
        db.session.expire(group);db.session.delete(group);db.session.flush()
    for council in Council.query.filter_by(batch_id=batch_id).all():
        Evaluation.query.filter_by(council_id=council.id).delete(synchronize_session=False)
        CouncilMember.query.filter_by(council_id=council.id).delete(synchronize_session=False)
        db.session.expire(council);db.session.delete(council);db.session.flush()
    legacy_round_ids=db.select(ProgressRound.id).where(ProgressRound.batch_id==batch_id)
    RoundMilestone.query.filter(RoundMilestone.round_id.in_(legacy_round_ids)).delete(synchronize_session=False)
    ProgressRound.query.filter_by(batch_id=batch_id).delete(synchronize_session=False)


@batches_bp.route('/<int:batch_id>', methods=['DELETE'])
def delete_batch(batch_id):
    batch = Batch.query.filter_by(id=batch_id).with_for_update().first()
    if batch is None:
        return jsonify(message='Đợt NCKH này đã được xóa. Danh sách đã được cập nhật.',
                       deleted_id=batch_id,already_deleted=True),200
    try:
        batch_name = batch.name
        with db.session.no_autoflush:
            cascade_delete_batch_data(batch.id)
            db.session.expire(batch)
            db.session.delete(batch)
        db.session.commit()
        return jsonify({'message': f'Đã xóa vĩnh viễn đợt NCKH "{batch_name}" thành công!', 'deleted_id': batch_id}), 200
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
