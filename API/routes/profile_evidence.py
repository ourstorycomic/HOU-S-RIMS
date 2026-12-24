from pathlib import Path
from flask import Blueprint,request,jsonify,session,abort,send_file,current_app,render_template
from models import db,User,ProfileEvidence,EvidenceFile,EvidenceReview,Notification
from profile_evidence import KINDS,LABELS,attach,serialize,status_for,private_access,may_verify,review,official_records
from business_rules import audit
from html import escape
from upload_store import hydrate_upload, discard_upload

evidence_bp=Blueprint('profile_evidence',__name__,url_prefix='/api/profile')

def actor():return db.session.get(User,session['user_id'])

def locked_evidence(evidence_id):
    candidate=ProfileEvidence.query.get_or_404(evidence_id)
    User.query.filter_by(id=candidate.user_id).populate_existing().with_for_update().first()
    return ProfileEvidence.query.filter_by(id=evidence_id).populate_existing().with_for_update().first_or_404()

@evidence_bp.route('/evidence',methods=['GET'])
def list_evidence():
    viewer=actor();uid=request.args.get('user_id',viewer.id,type=int);owner=User.query.get_or_404(uid)
    if not private_access(owner,viewer):abort(403)
    rows=ProfileEvidence.query.filter_by(user_id=owner.id).order_by(ProfileEvidence.id.desc()).all()
    return jsonify(items=[serialize(row,True) for row in rows],official=official_records(owner.id),
        can_verify=may_verify(owner,viewer),can_handle_fraud=viewer.role=='admin')

@evidence_bp.route('/evidence/queue',methods=['GET'])
def verification_queue():
    viewer=actor()
    if viewer.role not in ('faculty','lecturer','admin'):abort(403)
    query=ProfileEvidence.query.filter_by(is_current=True)
    if request.args.get('requested')=='1':query=query.filter_by(review_requested=True)
    rows=query.order_by(ProfileEvidence.review_requested.desc(),ProfileEvidence.submitted_at.desc(),ProfileEvidence.id.desc()).all()
    rows=[row for row in rows if viewer.role=='admin' or may_verify(row.owner,viewer)]
    return jsonify(items=[serialize(row,True) for row in rows])

@evidence_bp.route('/evidence',methods=['POST'])
def upload_evidence():
    owner=actor();data=request.form
    kind=data.get('kind')
    try:item_id=int(data['item_id']) if data.get('item_id') else None
    except (TypeError,ValueError):abort(400)
    paths=[]
    try:
        row,paths=attach(owner,kind,item_id,data,request.files.getlist('files')+request.files.getlist('file'))
        db.session.commit()
        message = 'Đã lưu GPA và bảng điểm để đối chiếu.' if kind == 'transcript' and 'gpa' in data else 'Đã lưu minh chứng. Hồ sơ hiển thị ngay với nhãn chưa xác minh.'
        return jsonify(message=message,evidence=serialize(row,True)),201
    except Exception as error:
        for path in paths:discard_upload(path)
        from api_errors import classify_error
        classify_error(error)

@evidence_bp.route('/evidence/<int:evidence_id>/request',methods=['POST'])
def request_verification(evidence_id):
    row=locked_evidence(evidence_id);viewer=actor()
    if row.user_id!=viewer.id:abort(403)
    if not row.is_current or row.status=='verified':abort(409)
    reviewers=[person for person in User.query.filter(User.role.in_(['faculty','lecturer'])).all() if may_verify(viewer,person)]
    if not row.review_requested:
        row.review_requested=True
        db.session.add(EvidenceReview(evidence_id=row.id,actor_id=viewer.id,action='requested',reason='Chủ hồ sơ đề nghị xác minh theo nhu cầu.'))
        for reviewer in reviewers:
            db.session.add(Notification(user_id=reviewer.id,content=f'{escape(viewer.full_name)} đề nghị xác minh minh chứng hồ sơ. <a href="/{reviewer.role}/verification">Xem hồ sơ cần xác minh</a>'))
        audit('request_profile_verification','profile_evidence',row.id);db.session.commit()
    return jsonify(message='Đã ghi nhận đề nghị xác minh và thông báo người có thẩm quyền.' if reviewers else 'Đã ghi nhận đề nghị. Hiện chưa có giảng viên/Khoa có thẩm quyền trong hệ thống để nhận thông báo.',reviewers_count=len(reviewers))

@evidence_bp.route('/evidence/<int:evidence_id>/review',methods=['POST'])
def review_evidence(evidence_id):
    row=locked_evidence(evidence_id)
    try:review(row,actor(),request.get_json(silent=True) or {});db.session.commit()
    except Exception as error:
        from api_errors import classify_error
        classify_error(error)
    return jsonify(message='Đã lưu kết quả xác minh và lịch sử đối chiếu.',evidence=serialize(row,True))

@evidence_bp.route('/evidence/<int:evidence_id>/fraud',methods=['POST'])
def reject_fraud(evidence_id):
    row=locked_evidence(evidence_id)
    try:review(row,actor(),request.get_json(silent=True) or {},fraud=True);db.session.commit()
    except Exception as error:
        from api_errors import classify_error
        classify_error(error)
    return jsonify(message='Đã ghi nhận xử lý gian lận và lưu lịch sử.',evidence=serialize(row,True))

@evidence_bp.route('/evidence/files/<int:file_id>',methods=['GET'])
def evidence_file(file_id):
    file=EvidenceFile.query.get_or_404(file_id)
    if not private_access(file.evidence.owner,actor()):abort(403)
    root=(Path(current_app.config['UPLOAD_FOLDER'])/'profile-evidence').resolve()
    target=(root/file.storage_name).resolve()
    if target.parent!=root:abort(404)
    target=hydrate_upload(target)
    if not target.is_file():abort(404)
    return send_file(target,mimetype=file.mime_type,download_name=file.original_name,as_attachment=request.args.get('download')=='1',max_age=0)
