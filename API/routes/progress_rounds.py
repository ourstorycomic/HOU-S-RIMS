"""Faculty-wide progress reporting rounds, with explicit mandatory report policies."""
from flask import Blueprint,request,jsonify,session,abort
from models import db,ProgressRound,RoundMilestone,Milestone,MilestonePolicy,Topic,GroupMember,Notification,Batch,User,Evaluation
from API.routes.progress import _parse_deadline
from business_rules import now_local,audit
from email_utils import send_email_async

progress_rounds_bp=Blueprint('progress_rounds',__name__,url_prefix='/api/progress-rounds')

@progress_rounds_bp.route('',methods=['GET','POST'])
def rounds():
    if session.get('role') not in ('faculty','admin'):abort(403)
    from security import current_user
    from submission_rounds import eligible_topics, import_legacy_round, can_manage
    actor = current_user()
    if request.method=='GET':
        rows=[r for r in ProgressRound.query.order_by(ProgressRound.id.desc()).all() if session.get('role') == 'admin' or all(
            row.topic_id in {t.id for t in eligible_topics(actor, r.batch_id)} for row in RoundMilestone.query.filter_by(round_id=r.id).all())]
        return jsonify([dict(id=r.id,name=r.name,batch_id=r.batch_id,deadline=r.deadline.isoformat(),required=r.required,
            topics=[x.topic_id for x in RoundMilestone.query.filter_by(round_id=r.id).all()]) for r in rows])
    data=request.get_json(silent=True) or {}
    name=str(data.get('name') or '').strip()
    deadline=_parse_deadline(data.get('deadline'))
    batch=db.session.get(Batch,data['batch_id']) if data.get('batch_id') else None
    if not 3<=len(name)<=100 or not deadline or deadline<=now_local() or not batch or batch.status!='active':
        return jsonify(error='Tên, đợt và hạn báo cáo tương lai là bắt buộc.'),400
    ids=data.get('topic_ids')
    query=Topic.query.filter_by(batch_id=batch.id,status='approved')
    query=query.filter(Topic.id.notin_(db.select(Evaluation.topic_id)),
        (Topic.defense_status.is_(None)) | Topic.defense_status.notin_(['passed','failed']))
    if ids is not None:
        if not isinstance(ids,list) or not ids:return jsonify(error='Chọn ít nhất một đề tài.'),400
        query=query.filter(Topic.id.in_(ids))
    topics=query.all()
    allowed={topic.id for topic in eligible_topics(actor,batch.id)}
    if ids is not None and any(topic.id not in allowed for topic in topics):abort(403)
    topics=[topic for topic in topics if topic.id in allowed]
    if not topics or (ids is not None and len(topics)!=len(set(ids))):return jsonify(error='Danh sách có đề tài không hợp lệ.'),400
    round=ProgressRound(name=name,batch_id=batch.id,deadline=deadline,required=data.get('required',True) is True,description=str(data.get('description') or '')[:5000])
    db.session.add(round);db.session.flush()
    recipients=set()
    for topic in topics:
        m=Milestone(topic_id=topic.id,name=name,deadline=deadline,description=round.description,status='pending')
        db.session.add(m);db.session.flush()
        db.session.add(MilestonePolicy(milestone_id=m.id,required=round.required))
        db.session.add(RoundMilestone(round_id=round.id,topic_id=topic.id,milestone_id=m.id))
        recipients.add(topic.mentor_id)
        recipients.update(gm.student_id for gm in GroupMember.query.filter_by(group_id=topic.group_id).filter(GroupMember.status.in_(['accepted','joined'])).all())
    audit('create_progress_round','progress_round',round.id,{'topic_ids':[t.id for t in topics],'required':round.required})
    db.session.flush()
    import_legacy_round(round)
    db.session.flush()
    for uid in recipients:
        user=db.session.get(User,uid) if uid else None
        if not user:continue
        text=f'Khoa mở đợt báo cáo tiến độ: {name}. Hạn nộp: {deadline.strftime("%d/%m/%Y %H:%M")}. '+('Báo cáo bắt buộc để đủ điều kiện nghiệm thu.' if round.required else 'Báo cáo bổ sung.')
        db.session.add(Notification(user_id=uid,content=text))
        if user.email:send_email_async(user.email,'[HOU S-RIMS] Đợt báo cáo tiến độ',text)
    db.session.commit()
    return jsonify(id=round.id,message='Đã tạo đợt báo cáo và gửi thông báo.'),201
