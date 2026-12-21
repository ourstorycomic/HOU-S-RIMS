from flask import Blueprint, request, jsonify
from models import db, Batch
from datetime import datetime
from uuid import uuid4
from academic_year import current_academic_year
from business_rules import academic_year_error

batches_bp = Blueprint('batches', __name__, url_prefix='/api/batches')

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
        
    import os
    from werkzeug.utils import secure_filename
    
    try:
        batch_name = (data.get('name') or '').strip()
        if not batch_name or not 3<=len(batch_name)<=100:
            return jsonify({'error': 'Tên Đợt NCKH phải có từ 3 đến 100 ký tự!'}), 400

        if not data.get('start_date'):
            return jsonify({'error': 'Vui lòng chọn Ngày bắt đầu đợt NCKH!'}), 400
        if not data.get('end_date'):
            return jsonify({'error': 'Vui lòng chọn Ngày kết thúc đợt NCKH!'}), 400

        try:
            start_date = datetime.strptime(data['start_date'], '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Định dạng Ngày bắt đầu không hợp lệ (YYYY-MM-DD)'}), 400

        try:
            end_date = datetime.strptime(data['end_date'], '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Định dạng Ngày kết thúc không hợp lệ (YYYY-MM-DD)'}), 400

        if start_date > end_date:
            return jsonify({'error': 'Ngày bắt đầu không được lớn hơn ngày kết thúc đợt!'}), 400

        from business_rules import now_local
        today = now_local().date()
        if start_date.date() < today:
            return jsonify(error=f'Ngày bắt đầu đợt mới phải từ hôm nay ({today:%d/%m/%Y}) trở đi.'), 400

        if data.get('submission_deadline'):
            try:
                submission_deadline = datetime.strptime(data['submission_deadline'], '%Y-%m-%d')
            except ValueError:
                return jsonify({'error': 'Định dạng Hạn nộp báo cáo không hợp lệ (YYYY-MM-DD)'}), 400
            if submission_deadline < start_date or submission_deadline > end_date:
                return jsonify({'error': 'Hạn nộp báo cáo phải nằm trong khoảng từ Ngày bắt đầu đến Ngày kết thúc đợt!'}), 400
        else:
            submission_deadline = end_date
            
        doc_filenames = []
        doc_paths = []
        files = request.files.getlist('guidance_doc')
        is_serverless = bool(os.getenv('VERCEL') or os.getenv('AWS_LAMBDA_FUNCTION_NAME') or os.getenv('LAMBDA_TASK_ROOT'))
        if is_serverless:
            upload_dir = str(__import__('storage').upload_directory('batches'))
        else:
            upload_dir = str(__import__('storage').upload_directory('batches'))
        try:
            os.makedirs(upload_dir, exist_ok=True)
        except Exception:
            pass
        
        for file in files:
            if file and file.filename != '':
                filename = secure_filename(file.filename)
                if os.path.splitext(filename)[1].lower() not in ('.pdf','.docx','.xlsx','.pptx'):
                    return jsonify(error='Tài liệu hướng dẫn chỉ nhận PDF, DOCX, XLSX hoặc PPTX.'),400
                filename = uuid4().hex+'_'+filename[:160]
                doc_path = os.path.join(upload_dir, filename)
                file.save(doc_path)
                doc_filenames.append(filename)
                doc_paths.append(doc_path)
                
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
        db.session.commit()
        
        from models import User, Notification
        from email_utils import send_email_async as send_notification_email
        from sqlalchemy import func
        users = User.query.filter(func.lower(User.role).in_(['student', 'lecturer'])).all()
        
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
            
        from email_utils import send_email_async
        for user in users:
            if user.email:
                content=f"Đợt {new_batch.name} ({new_batch.academic_year}) đã mở. Bắt đầu: {b_start_str}; hạn nộp: {b_submit_str}; kết thúc: {b_end_str}."
                send_email_async(user.email,'[HOU S-RIMS] Mở đợt NCKH',content,attachment_paths=doc_paths)

        db.session.commit()
        
        return jsonify({
            'message': 'Batch created successfully',
            'batch': {
                'id': new_batch.id,
                'name': new_batch.name,
                'type': new_batch.type,
                'status': new_batch.status
            }
        }), 201
    except ValueError:
        return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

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
    data = request.form
    new_academic_year = batch.academic_year
    if 'academic_year' in data:
        new_academic_year = data.get('academic_year','').strip()
        year_error = academic_year_error(new_academic_year)
        if year_error:
            return jsonify(error=year_error),400
    
    import os
    from werkzeug.utils import secure_filename
    
    if 'name' in data:
        name = (data.get('name') or '').strip()
        if not name or not 3<=len(name)<=100:
            return jsonify({'error': 'Tên Đợt NCKH phải có từ 3 đến 100 ký tự!'}), 400
        batch.name = name

    new_start = batch.start_date
    new_end = batch.end_date
    new_sub = batch.submission_deadline

    if data.get('start_date'):
        try:
            new_start = datetime.strptime(data['start_date'], '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Định dạng Ngày bắt đầu không hợp lệ!'}), 400

    if data.get('end_date'):
        try:
            new_end = datetime.strptime(data['end_date'], '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Định dạng Ngày kết thúc không hợp lệ!'}), 400

    if data.get('submission_deadline'):
        try:
            new_sub = datetime.strptime(data['submission_deadline'], '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Định dạng Hạn nộp không hợp lệ!'}), 400

    if new_start and new_end and new_start > new_end:
        return jsonify({'error': 'Ngày bắt đầu không được lớn hơn ngày kết thúc đợt!'}), 400

    if new_sub and new_start and new_end and (new_sub < new_start or new_sub > new_end):
        return jsonify({'error': 'Hạn nộp báo cáo phải nằm trong khoảng từ Ngày bắt đầu đến Ngày kết thúc!'}), 400

    batch.start_date = new_start
    batch.end_date = new_end
    batch.submission_deadline = new_sub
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
        
    files = request.files.getlist('guidance_doc')
    if files and any(f.filename for f in files):
        doc_filenames = []
        is_serverless = bool(os.getenv('VERCEL') or os.getenv('AWS_LAMBDA_FUNCTION_NAME') or os.getenv('LAMBDA_TASK_ROOT'))
        if is_serverless:
            upload_dir = str(__import__('storage').upload_directory('batches'))
        else:
            upload_dir = str(__import__('storage').upload_directory('batches'))
        try:
            os.makedirs(upload_dir, exist_ok=True)
        except Exception:
            pass
        for file in files:
            if file and file.filename != '':
                filename = secure_filename(file.filename)
                if os.path.splitext(filename)[1].lower() not in ('.pdf','.docx','.xlsx','.pptx'):
                    return jsonify(error='Tài liệu hướng dẫn chỉ nhận PDF, DOCX, XLSX hoặc PPTX.'),400
                filename = uuid4().hex+'_'+filename[:160]
                doc_path = os.path.join(upload_dir, filename)
                file.save(doc_path)
                doc_filenames.append(filename)
        if doc_filenames:
            # Replace the guidance document list when new files are supplied.
            batch.guidance_doc = '|'.join(doc_filenames)
            
    db.session.commit()
    return jsonify({'message': 'Batch updated successfully'}), 200

def cascade_delete_batch_data(batch_id):
    from models import Council, CouncilMember, Evaluation, Topic, Group, GroupMember, Message, ProgressRound, RoundMilestone, AvailabilitySlot
    from business_rules import delete_topic_data,audit
    import json
    audit('delete_batch','batch',batch_id)
    for topic in Topic.query.filter_by(batch_id=batch_id).all():
        delete_topic_data(topic)
    for group in Group.query.filter_by(batch_id=batch_id).all():
        AvailabilitySlot.query.filter_by(group_id=group.id).update({'group_id':None,'booked_by_id':None,'booked_at':None,'meeting_id':None,'status':'open'})
        Message.query.filter_by(group_id=group.id).delete(synchronize_session=False)
        for inv in Message.query.filter_by(message_type='invitation').all():
            try:meta=json.loads(inv.meta_data or '{}')
            except ValueError:continue
            if meta.get('invite_group_id',meta.get('group_id'))==group.id:db.session.delete(inv)
        GroupMember.query.filter_by(group_id=group.id).delete(synchronize_session=False)
        db.session.expire(group);db.session.delete(group);db.session.flush()
    for council in Council.query.filter_by(batch_id=batch_id).all():
        Evaluation.query.filter_by(council_id=council.id).delete(synchronize_session=False)
        CouncilMember.query.filter_by(council_id=council.id).delete(synchronize_session=False)
        db.session.expire(council);db.session.delete(council);db.session.flush()
    ProgressRound.query.filter_by(batch_id=batch_id).delete(synchronize_session=False)


@batches_bp.route('/<int:batch_id>', methods=['DELETE'])
def delete_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    try:
        batch_name = batch.name
        with db.session.no_autoflush:
            cascade_delete_batch_data(batch.id)
            db.session.delete(batch)
        db.session.commit()
        return jsonify({'message': f'Đã xóa vĩnh viễn đợt NCKH "{batch_name}" thành công!', 'deleted_id': batch_id}), 200
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'error': f'Không thể xóa đợt NCKH này do có lỗi: {str(e)}'}), 500
