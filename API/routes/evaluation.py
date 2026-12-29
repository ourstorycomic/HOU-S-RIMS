from upload_store import write_upload, discard_upload
from flask import Blueprint, request, jsonify, session
from models import db, Council, Rubric, Evaluation, Topic, User, Notification, GroupMember, CouncilMember, Batch
import json
import os
from datetime import datetime
from werkzeug.utils import secure_filename
from uuid import uuid4
from pathlib import Path

evaluation_bp = Blueprint('evaluation_api', __name__, url_prefix='/api')

@evaluation_bp.route('/councils', methods=['POST'])
def create_council():
    from council_service import save
    try:
        council = save(request.get_json(silent=True) or {})
        return jsonify(message='Council created',id=council.id),201
    except Exception as exc:
        from api_errors import classify_error
        classify_error(exc)


@evaluation_bp.route('/councils/<int:council_id>', methods=['DELETE'])
def delete_council(council_id):
    try:
        council = Council.query.filter_by(id=council_id).with_for_update().first_or_404()
        if Evaluation.query.filter_by(council_id=council.id).first():
            return jsonify(error='Hội đồng có phiếu chấm; không thể xóa lịch sử nghiệm thu.'),409
        from business_rules import audit
        topics = Topic.query.filter_by(council_id=council.id).order_by(Topic.id).with_for_update().all()
        if any(topic.defense_status in ('passed', 'failed') for topic in topics):
            return jsonify(error='Hội đồng đã công bố kết quả; không thể xóa lịch sử nghiệm thu.'),409
        audit('delete_council','council',council.id,{'topic_ids':[topic.id for topic in topics],
              'preserved_submission_ids':[sub.id for topic in topics for sub in topic.submissions]})
        # Council cancellation only releases the appointment. Documents, round links,
        # review decisions, versions and group membership belong to the topic.
        for topic in topics:
            topic.council = None
            topic.presentation_time = None
        
        # Notify lecturers before deletion
        from email_utils import send_email_async
        members = CouncilMember.query.filter_by(council_id=council.id).all()
        for m in members:
            lecturer = User.query.get(m.mentor_id)
            if lecturer:
                msg = f"Hội đồng '{council.name}' đã bị hủy bỏ."
                db.session.add(Notification(user_id=lecturer.id, content=msg))
                if lecturer.email:
                    try:
                        send_email_async(lecturer.email, "[HOU S-RIMS] Hủy Hội đồng", msg)
                    except:
                        pass
        
        # Delete CouncilMembers and Council
        CouncilMember.query.filter_by(council_id=council.id).delete()
        Evaluation.query.filter_by(council_id=council.id).delete()
        db.session.delete(council)
        db.session.commit()
        return jsonify(message='Đã hủy hội đồng. Báo cáo, slide và các nhận xét đã duyệt được giữ nguyên.',
                       topic_ids=[topic.id for topic in topics])
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@evaluation_bp.route('/councils/<int:council_id>', methods=['PUT'])
def update_council(council_id):
    from council_service import save
    council=Council.query.get_or_404(council_id)
    if Evaluation.query.filter_by(council_id=council_id).first():
        return jsonify(error='Hội đồng đã có phiếu chấm; không thể đổi thành phần hoặc đề tài.'),409
    try:
        save(request.get_json(silent=True) or {},council)
        return jsonify(message='Đã cập nhật hội đồng.'),200
    except Exception as exc:
        from api_errors import classify_error
        classify_error(exc)


# CHỨC NĂNG UPLOAD BIÊN BẢN CỨNG (PDF/JPG) CHO TỪNG HỘI ĐỒNG
@evaluation_bp.route('/councils/<int:council_id>/upload-minutes', methods=['POST'])
def upload_council_minutes(council_id):
    """
    Xây dựng API upload file scan biên bản (PDF/JPG/PNG) lưu vào từng hội đồng
    """
    council = Council.query.get_or_404(council_id)
    if 'file' not in request.files:
        return jsonify({'error': 'Không tìm thấy file tải lên!'}), 400
        
    file = request.files['file']
    if not file or file.filename == '':
        return jsonify({'error': 'Tên file không hợp lệ!'}), 400
        
    from storage import prepare_upload
    _,filename,raw = prepare_upload(file,{'.pdf','.jpg','.jpeg','.png'})
    ext = Path(filename).suffix.lower()
        
    is_serverless = bool(os.getenv('VERCEL') or os.getenv('AWS_LAMBDA_FUNCTION_NAME') or os.getenv('LAMBDA_TASK_ROOT'))
    if is_serverless:
        upload_dir = str(__import__('storage').upload_directory('councils/minutes'))
    else:
        upload_dir = str(__import__('storage').upload_directory('councils/minutes'))
    try:
        os.makedirs(upload_dir, exist_ok=True)
    except Exception:
        pass
    
    unique_name = f"bienban_hd_{council.id}_{uuid4().hex}{ext}"
    save_path = os.path.join(upload_dir, unique_name)
    write_upload(save_path, raw)
    
    relative_path = f"uploads/councils/minutes/{unique_name}"
    council.minute_file_url = relative_path
    try:
        db.session.flush()
    except Exception:
        db.session.rollback()
        discard_upload(save_path)
        raise

    # Gửi file kết quả sau khi họp Hội đồng (Tự động kèm link tải vào thông báo/email cho SV & GV)
    try:
        from email_utils import send_email_async as send_notification_email
        minute_full_link = f"/static/{relative_path}"
        base_host = request.host_url.rstrip('/')
        
        # 1. Gửi cho các thành viên trong Hội đồng (Giảng viên)
        council_members = CouncilMember.query.filter_by(council_id=council.id).all()
        for cm in council_members:
            lecturer = User.query.get(cm.mentor_id)
            if lecturer:
                notif_msg = (
                    f"Biên bản nghiệm thu Hội đồng <strong>{council.name}</strong> đã được tải lên thành công. "
                    f"<a href='{minute_full_link}' target='_blank' class='btn btn-xs btn-outline-primary ms-1'>Xem/Tải file</a>"
                )
                db.session.add(Notification(user_id=lecturer.id, content=notif_msg))
                if lecturer.email:
                    send_notification_email(
                        to_email=lecturer.email,
                        subject=f"[HOU S-RIMS] Biên bản nghiệm thu {council.name}",
                        content=f"Xin chào Thầy/Cô {lecturer.full_name},\n\nBiên bản họp Hội đồng '{council.name}' đã được tải lên chính thức.\nBạn có thể xem và tải file biên bản tại liên kết:\n{base_host}{minute_full_link}\n\nTrân trọng,\nHOU S-RIMS"
                    )

        # 2. Gửi cho sinh viên các nhóm đề tài và GVHD của đề tài
        c_topics = Topic.query.filter_by(council_id=council.id).all()
        notified_student_ids = set()
        for top in c_topics:
            if top.mentor_id:
                mentor_user = User.query.get(top.mentor_id)
                if mentor_user and mentor_user.id not in [cm.mentor_id for cm in council_members]:
                    notif_msg = (
                        f"Hội đồng <strong>{council.name}</strong> đã tải lên biên bản nghiệm thu cho đề tài <em>'{top.title}'</em>. "
                        f"<a href='{minute_full_link}' target='_blank' class='btn btn-xs btn-outline-primary ms-1'>Xem/Tải file</a>"
                    )
                    db.session.add(Notification(user_id=mentor_user.id, content=notif_msg))
            
            if top.group_id:
                gms = GroupMember.query.filter_by(group_id=top.group_id).all()
                for gm in gms:
                    if gm.student_id not in notified_student_ids:
                        notified_student_ids.add(gm.student_id)
                        st_user = User.query.get(gm.student_id)
                        if st_user:
                            notif_msg = (
                                f"Hội đồng <strong>{council.name}</strong> đã tải lên Biên bản nghiệm thu đề tài NCKH. "
                                f"<a href='{minute_full_link}' target='_blank' class='btn btn-xs btn-outline-success ms-1'>Xem/Tải biên bản</a>"
                            )
                            db.session.add(Notification(user_id=st_user.id, content=notif_msg))
                            if st_user.email:
                                send_notification_email(
                                    to_email=st_user.email,
                                    subject=f"[HOU S-RIMS] Biên bản họp Hội đồng - Đề tài: {top.title}",
                                    content=f"Xin chào {st_user.full_name},\n\nHội đồng '{council.name}' đã tải lên Biên bản nghiệm thu cho đề tài '{top.title}'.\nBạn có thể xem và tải file tại:\n{base_host}{minute_full_link}\n\nTrân trọng,\nHOU S-RIMS"
                                )
        db.session.commit()
    except Exception as notif_err:
        db.session.rollback()
        discard_upload(save_path)
        from api_errors import classify_error
        classify_error(notif_err)
        print(f"Error sending minute notifications: {notif_err}")
    
    return jsonify({
        'message': 'Đã tải lên biên bản cứng và gửi thông báo kết quả thành công!',
        'minute_file_url': relative_path,
        'filename': unique_name
    }), 200

def record_result(council, topic, status, score):
    from business_rules import audit
    from email_utils import enqueue_mail
    if topic.defense_status == status and topic.defense_score == score:
        return
    audit('publish_result', 'topic', topic.id, {'before': topic.defense_status, 'after': status, 'score': score})
    topic.defense_status = status
    topic.defense_score = score
    recipients = {topic.mentor_id}
    if topic.group:
        recipients.add(topic.group.leader_id)
        recipients.update(m.student_id for m in topic.group.members if m.status in ('accepted', 'joined'))
    subject = 'Kết quả chấm hội đồng'
    if status == 'pending':
        message = f'{council.name} đã mở lại đánh giá đề tài “{topic.title}”. Kết quả đang chờ xác nhận.'
    else:
        result = 'Đạt' if status == 'passed' else 'Không đạt'
        group = topic.group.name if topic.group else f'Đề tài #{topic.id}'
        message = f'{council.name} · {group} · {topic.title}. Điểm trung bình: {score:.2f}/10. Kết quả: {result}.'
    for user in User.query.filter(User.id.in_(recipients - {None})).all():
        db.session.add(Notification(user_id=user.id, content=message))
        if user.email:
            enqueue_mail(user.email, '[HOU S-RIMS] ' + subject, message)


def checked_result(council, topic):
    from council_service import score_summary
    from flask import abort
    db.session.expire(topic, ['submissions', 'milestones'])
    eligible, reason = topic.check_council_eligibility()
    if not eligible:
        abort(409, description=reason)
    rows = Evaluation.query.filter_by(council_id=council.id, topic_id=topic.id).all()
    result = score_summary(council, rows)
    if not result['complete']:
        abort(409, description=f'Đề tài #{topic.id} chưa đủ phiếu chấm của tất cả thành viên hội đồng.')
    return result['average']


@evaluation_bp.route('/councils/<int:council_id>/publish-results', methods=['POST'])
def publish_council_results(council_id):
    council = Council.query.filter_by(id=council_id).with_for_update().first_or_404()
    if council.grading_error:
        return jsonify(error=council.grading_error), 409
    topics = Topic.query.filter_by(council_id=council_id).order_by(Topic.id).with_for_update().all()
    pending = [topic for topic in topics if topic.defense_status not in ('passed', 'failed')]
    if not pending:
        return jsonify(message='Hội đồng không còn kết quả chờ công bố.', published=0)
    scores = {str(t.id): checked_result(council, t) for t in pending}
    data = request.get_json(silent=True) or {}
    if scores != data.get('scores'):
        return jsonify(error='Danh sách hoặc điểm vừa thay đổi. Vui lòng kiểm tra lại trước khi công bố.'), 409
    for topic in pending:
        score = scores[str(topic.id)]
        record_result(council, topic, 'passed' if score >= 5 else 'failed', score)
    db.session.commit()
    return jsonify(message=f'Đã công bố và gửi thông báo cho {len(pending)} nhóm cùng giảng viên hướng dẫn.', published=len(pending))


@evaluation_bp.route('/councils/<int:council_id>/topics/<int:topic_id>/result', methods=['POST'])
def update_topic_result(council_id, topic_id):
    from business_rules import finite_score
    council = Council.query.get_or_404(council_id)
    topic = Topic.query.filter_by(id=topic_id).with_for_update().first_or_404()
    if topic.council_id != council.id:
        return jsonify(error='Đề tài không thuộc hội đồng.'), 400
    if council.grading_error:
        return jsonify(error=council.grading_error, code='COUNCIL_GRADING_NOT_OPEN'), 409
    data = request.get_json(silent=True) or {}
    status = data.get('defense_status')
    if status not in ('passed', 'failed', 'pending'):
        return jsonify(error='Trạng thái không hợp lệ.'), 400
    score = topic.defense_score if status == 'pending' else checked_result(council, topic)
    if status != 'pending' and ((score >= 5) != (status == 'passed')):
        return jsonify(error='Kết quả không khớp điểm trung bình (ngưỡng đạt 5/10).'), 400
    if data.get('defense_score') not in (None, '') and (score is None or abs(finite_score(data['defense_score'], 10) - score) > 0.01):
        return jsonify(error='Điểm tổng kết được tính từ phiếu chấm, không được ghi đè.'), 400
    record_result(council, topic, status, score)
    db.session.commit()
    return jsonify(message='Đã cập nhật kết quả.', defense_status=status, defense_score=score), 200


# QUẢN LÝ RUBRIC CHẤM ĐIỂM
@evaluation_bp.route('/rubrics', methods=['GET'])
def get_rubrics():
    """Lấy danh sách các cấu hình rubric"""
    rubrics = Rubric.query.all()
    results = []
    for r in rubrics:
        try:
            crit = json.loads(r.criteria_json) if isinstance(r.criteria_json, str) else r.criteria_json
        except:
            crit = []
        results.append({
            'id': r.id,
            'name': r.name,
            'total_score': r.total_score,
            'criteria': crit
        })
    return jsonify({'rubrics': results}), 200

@evaluation_bp.route('/rubrics', methods=['POST', 'PUT'])
def manage_rubrics():
    from business_rules import finite_score,audit
    data=request.get_json(silent=True) or {}
    try:
        name=str(data.get('name') or '').strip()
        criteria=data.get('criteria_json')
        if isinstance(criteria,str):criteria=json.loads(criteria)
        if not 3<=len(name)<=100 or not isinstance(criteria,list) or not criteria:raise ValueError('Tên và danh sách tiêu chí hợp lệ là bắt buộc.')
        ids=[];total=0;weight=0
        normalized=[]
        for c in criteria:
            cid=str(c['id']);label=str(c.get('name') or '').strip();maximum=finite_score(c['max_score'],10)
            if not cid or not label or len(label)>300 or maximum<=0:raise ValueError('Mã, tên và điểm tối đa của tiêu chí không hợp lệ.')
            ids.append(cid);total+=maximum
            entry=dict(id=c['id'],name=label,max_score=maximum,desc=str(c.get('desc') or '')[:2000])
            if 'weight' in c:entry['weight']=finite_score(c['weight'],100);weight+=entry['weight']
            normalized.append(entry)
        if len(ids)!=len(set(ids)) or abs(total-10)>0.01 or abs(finite_score(data.get('total_score'),10)-total)>0.01:raise ValueError('Rubric phải có tiêu chí không trùng và tổng điểm bằng 10.')
        if any('weight' in c for c in criteria) and abs(weight-100)>0.01:raise ValueError('Tổng trọng số phải bằng 100%.')
        rubric=Rubric.query.filter_by(id=data['id']).with_for_update().first() if data.get('id') else None
        if rubric and Evaluation.query.filter_by(rubric_id=rubric.id).first():return jsonify(error='Rubric đã có phiếu chấm; tạo rubric mới để bảo toàn lịch sử.'),409
        if not rubric:rubric=Rubric(name=name,criteria_json='[]',total_score=10);db.session.add(rubric)
        rubric.name=name;rubric.criteria_json=json.dumps(normalized,ensure_ascii=False);rubric.total_score=10
        db.session.flush();audit('save_rubric','rubric',rubric.id);db.session.commit()
        return jsonify(message='Đã lưu rubric.',id=rubric.id),200
    except Exception as exc:
        from api_errors import classify_error
        classify_error(exc)

# FORM NHẬP ĐIỂM ĐỘC LẬP CHO TỪNG THÀNH VIÊN HỘI ĐỒNG (RUBRIC GRADING)
@evaluation_bp.route('/councils/<int:council_id>/topics/<int:topic_id>/grade', methods=['POST'])
def grade_topic(council_id, topic_id):
    from business_rules import finite_score, audit
    uid=session['user_id']
    council=Council.query.get_or_404(council_id)
    topic=Topic.query.filter_by(id=topic_id).with_for_update().first_or_404()
    if topic.council_id != council.id:
        return jsonify(error='Đề tài không thuộc hội đồng.'),400
    if not CouncilMember.query.filter_by(council_id=council.id,mentor_id=uid).first():
        return jsonify(error='Chỉ thành viên hội đồng được ghi phiếu chấm độc lập.'),403
    if council.grading_error:return jsonify(error=council.grading_error,code='COUNCIL_GRADING_NOT_OPEN'),409
    if topic.defense_status in ('passed','failed'):
        return jsonify(error='Kết quả đã chốt. Khoa cần mở lại trước khi chỉnh điểm.'),409
    db.session.expire(topic,['submissions','milestones'])
    eligible,reason=topic.check_council_eligibility()
    if not eligible:return jsonify(error=reason),409
    data=request.get_json(silent=True) or {}
    rubric=Rubric.query.filter_by(id=data.get('rubric_id') or 1).populate_existing().with_for_update().first()
    if not rubric:
        return jsonify(error='Rubric không tồn tại.'),400
    try:
        criteria=json.loads(rubric.criteria_json)
        if 'expected_criteria' in data and data['expected_criteria'] != criteria:
            return jsonify(code='RUBRIC_CHANGED', criteria=criteria,
                error='Khoa đã cập nhật bộ tiêu chí. Vui lòng kiểm tra lại điểm trước khi lưu.'),409
        scores=data.get('criteria_scores') or {}
        if not isinstance(scores,dict):raise ValueError('Điểm tiêu chí phải là một danh sách có mã tiêu chí.')
        if not scores and len(criteria)==1 and data.get('total_score') is not None:
            scores={str(criteria[0]['id']):data['total_score']}
        expected={str(c['id']) for c in criteria}
        if set(scores)!=expected:raise ValueError('Cần nhập đầy đủ và đúng các tiêu chí của rubric.')
        normalized = {}
        for index, criterion in enumerate(criteria, 1):
            key = str(criterion['id'])
            try:
                normalized[key] = finite_score(scores[key], float(criterion['max_score']))
            except ValueError as exc:
                raise ValueError(f"Tiêu chí {index} ({criterion['name']}) — {exc}") from exc
        total=round(sum(normalized.values()),2)
        finite_score(total,rubric.total_score)
        if data.get('total_score') is not None and abs(finite_score(data['total_score'],rubric.total_score)-total)>0.01:
            raise ValueError('Tổng điểm không khớp tổng các tiêu chí.')
        evaluation=Evaluation.query.filter_by(council_id=council.id,topic_id=topic.id,evaluator_id=uid).first()
        if not evaluation:
            evaluation=Evaluation(council_id=council.id,topic_id=topic.id,evaluator_id=uid,rubric_id=rubric.id,score=total)
            db.session.add(evaluation)
        evaluation.score=total;evaluation.rubric_id=rubric.id
        evaluation.criteria_scores=json.dumps(normalized);evaluation.comments=str(data.get('comments') or '')[:5000]
        audit('grade_topic','topic',topic.id,{'score':total,'rubric_id':rubric.id})
        db.session.flush()
        evaluations=Evaluation.query.filter_by(council_id=council.id,topic_id=topic.id).all()
        topic.defense_score=round(sum(e.score for e in evaluations)/len(evaluations),2)
        # Scores remain provisional until an explicit result publication.
        db.session.commit()
        return jsonify(message='Đã lưu phiếu chấm.',score=total,avg_score=topic.defense_score,defense_status=topic.defense_status),200
    except Exception as exc:
        from api_errors import classify_error
        classify_error(exc)

@evaluation_bp.route('/councils/<int:council_id>/topics/<int:topic_id>/evaluations', methods=['GET'])
def get_topic_evaluations(council_id, topic_id):
    """
    Lấy danh sách tất cả các phiếu chấm của các thành viên trong Hội đồng cho đề tài
    """
    from council_service import score_summary
    from html_safety import clean_html
    council = Council.query.get_or_404(council_id)
    if session.get('role') not in ('faculty', 'admin') and not any(m.mentor_id == session['user_id'] for m in council.members):
        return jsonify(error='Chỉ Khoa và thành viên hội đồng được xem phiếu chấm.'), 403
    topic = Topic.query.get_or_404(topic_id)
    if topic.council_id != council_id:
        return jsonify(error='Đề tài không thuộc hội đồng.'), 400
    summary = score_summary(council, Evaluation.query.filter_by(council_id=council_id, topic_id=topic_id).all())
    evals = summary['ballots'].values()
    results = []
    for e in evals:
        evaluator = User.query.get(e.evaluator_id) if e.evaluator_id else None
        saved_rubric=db.session.get(Rubric,e.rubric_id)
        crit_scores = {}
        try:
            crit_scores = json.loads(e.criteria_scores) if e.criteria_scores else {}
        except:
            pass
        results.append({
            'id': e.id,
            'evaluator_id': e.evaluator_id,
            'evaluator_name': evaluator.full_name if evaluator else 'Thành viên HĐ',
            'score': e.score,
            'criteria_scores': crit_scores,
            'rubric_id': e.rubric_id,
            'rubric_criteria': json.loads(saved_rubric.criteria_json) if saved_rubric and saved_rubric.criteria_json else [],
            'comments': clean_html(e.comments or '')
        })
    waiting = [m.mentor.full_name for m in council.members if m.mentor_id not in summary['ballots']]
    active = Rubric.query.order_by(Rubric.id).first()
    rubric = dict(id=active.id, criteria=json.loads(active.criteria_json)) if active else None
    return jsonify({'evaluations': results,'active_rubric':rubric,'submitted_count':summary['submitted'],
        'required_count':summary['required'], 'is_provisional':not summary['complete'],
        'average':summary['average'], 'waiting':waiting,
        'grading_open':not bool(council.grading_error),'grading_error':council.grading_error}), 200


# UPLOAD QUYẾT ĐỊNH THÀNH LẬP HỘI ĐỒNG
@evaluation_bp.route('/councils/<int:council_id>/upload-decision', methods=['POST'])
def upload_council_decision(council_id):
    """
    API upload file Quyết định thành lập Hội đồng (PDF/JPG/PNG) lưu trữ và cập nhật decision_file_url
    """
    council = Council.query.get_or_404(council_id)
    if 'file' not in request.files:
        return jsonify({'error': 'Không tìm thấy file tải lên!'}), 400
        
    file = request.files['file']
    if not file or file.filename == '':
        return jsonify({'error': 'Tên file không hợp lệ!'}), 400
        
    from storage import prepare_upload
    _,filename,raw = prepare_upload(file,{'.pdf','.jpg','.jpeg','.png'})
    ext = Path(filename).suffix.lower()
        
    is_serverless = bool(os.getenv('VERCEL') or os.getenv('AWS_LAMBDA_FUNCTION_NAME') or os.getenv('LAMBDA_TASK_ROOT'))
    if is_serverless:
        upload_dir = str(__import__('storage').upload_directory('councils/decisions'))
    else:
        upload_dir = str(__import__('storage').upload_directory('councils/decisions'))
    try:
        os.makedirs(upload_dir, exist_ok=True)
    except Exception:
        pass
    
    unique_name = f"quyetdinh_hd_{council.id}_{uuid4().hex}{ext}"
    save_path = os.path.join(upload_dir, unique_name)
    write_upload(save_path, raw)
    
    relative_path = f"uploads/councils/decisions/{unique_name}"
    council.decision_file_url = relative_path
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        discard_upload(save_path)
        raise
    
    return jsonify({
        'message': 'Đã tải lên Quyết định thành lập Hội đồng thành công!',
        'decision_file_url': relative_path,
        'filename': unique_name
    }), 200


@evaluation_bp.route('/councils/auto-group-topics', methods=['POST'])
def auto_group_topics():
    from council_service import save, validate, room_key
    from mentor_suggest import normalize, keywords
    from business_rules import lecturer_research_interests
    from api_errors import classify_error
    data=request.get_json(silent=True) or {}
    batch_id=data.get('batch_id')
    batch=db.session.get(Batch,batch_id) if batch_id else Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    if not batch or batch.status!='active':return jsonify(error='Không có đợt đang hoạt động.'),400
    try:maximum=max(2,min(10,int(data.get('max_topics_per_council') or 5)))
    except (ValueError,TypeError):return jsonify(error='Số nhóm/hội đồng không hợp lệ.'),400
    topics=[t for t in Topic.query.filter_by(batch_id=batch.id,council_id=None,status='approved').order_by(Topic.id).all() if t.check_council_eligibility()[0]]
    if not topics:return jsonify(error='Không có đề tài đủ điều kiện hồ sơ.'),400
    apply=data.get('apply') is True
    scheduled=bool(data.get('meeting_date') or data.get('meeting_time') or apply)
    meeting=None
    if scheduled:
        try:meeting=datetime.strptime(str(data.get('meeting_date',''))+' '+str(data.get('meeting_time','')),'%Y-%m-%d %H:%M')
        except (ValueError,TypeError):return jsonify(error='Vui lòng chọn ngày và giờ họp hợp lệ trước khi phân bổ.'),400
    lecturers=User.query.filter(User.role.ilike('lecturer')).all()
    busy=set()
    if meeting:
        busy={row.mentor_id for row in CouncilMember.query.join(Council).filter(
            Council.meeting_date==meeting.date()).all()}
    groups={}
    for topic in topics:groups.setdefault(topic.field or 'Liên ngành CNTT',[]).append(topic)
    plans=[];loads={user.id:0 for user in lecturers};allocated=set()
    prefix=str(data.get('name_prefix') or 'Hội đồng NCKH').strip()
    if len(prefix)>100:return jsonify(error='Tiền tố tên hội đồng tối đa 100 ký tự.'),400
    for field,items in sorted(groups.items()):
        for offset in range(0,len(items),maximum):
            chunk=items[offset:offset+maximum];blocked={topic.mentor_id for topic in chunk}
            candidates=[user for user in lecturers if user.id not in blocked | busy and (not meeting or user.id not in allocated)]
            if len(candidates)<3:return jsonify(error='Không đủ 3 giảng viên độc lập với GVHD và chưa tham gia hội đồng nào trong ngày. Hãy chọn ngày khác hoặc bổ sung giảng viên.'),409
            terms=keywords(field)
            candidates.sort(key=lambda user:(loads[user.id],-sum(1 for term in terms if term in normalize(' '.join(lecturer_research_interests(user))+' '+(user.bio or ''))),user.id))
            selected=candidates[:3]
            for user in selected:loads[user.id]+=1
            allocated.update(user.id for user in selected)
            plans.append(dict(name=f'{prefix} {field} - {len(plans)+1}',field=field,
                topics=[dict(id=topic.id,title=topic.title,mentor_id=topic.mentor_id,field=topic.field) for topic in chunk],
                president=dict(id=selected[0].id,full_name=selected[0].full_name),secretary=dict(id=selected[1].id,full_name=selected[1].full_name),
                members=[dict(id=selected[2].id,full_name=selected[2].full_name)]))
    if apply and 'expected_plan' in data and data['expected_plan']!=plans:
        return jsonify(error='Danh sách đề tài hoặc giảng viên đã thay đổi. Xem lại phương án trước khi thành lập.'),409
    try:
        payloads=[]
        planned_rooms=set()
        if scheduled:
            for plan in plans:
                payload=dict(plan,batch_id=batch.id,president=[plan['president']['id']],secretary=[plan['secretary']['id']],members=[member['id'] for member in plan['members']],
                    meeting_date=data['meeting_date'],meeting_time=data['meeting_time'],location=data.get('location','Phòng Hội thảo Khoa CNTT'),
                    decision_number=data.get('decision_number',''),block_supervisor=True)
                key=room_key(payload['location'])
                if key and key in planned_rooms:
                    raise ValueError('Phương án đang xếp nhiều hội đồng vào cùng phòng trong một ngày. Mỗi phòng chỉ dành cho một hội đồng/ngày. Hãy chia hội đồng sang phòng hoặc ngày khác.')
                planned_rooms.add(key)
                validate(payload);payloads.append(payload)
        if not apply:return jsonify(councils=plans,total_topics=len(topics),total_councils=len(plans)),200
        ids=[save(payload,commit=False).id for payload in payloads]
        db.session.commit()
        return jsonify(message=f'Đã thành lập {len(ids)} hội đồng và gửi thông báo.',council_ids=ids,councils=plans),201
    except Exception as exc:
        classify_error(exc)
