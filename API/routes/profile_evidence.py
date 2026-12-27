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
        can_verify=False,can_handle_fraud=False)

@evidence_bp.route('/evidence/queue',methods=['GET'])
def verification_queue():
    return jsonify(error='Tính năng xác minh minh chứng đã được gỡ.'),410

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
        message = 'Đã lưu GPA và bảng điểm để đối chiếu.' if kind == 'transcript' and 'gpa' in data else 'Đã lưu tài liệu hồ sơ.'
        return jsonify(message=message,evidence=serialize(row,True)),201
    except Exception as error:
        for path in paths:discard_upload(path)
        from api_errors import classify_error
        classify_error(error)

@evidence_bp.route('/evidence/<int:evidence_id>/request',methods=['POST'])
@evidence_bp.route('/evidence/<int:evidence_id>/review',methods=['POST'])
@evidence_bp.route('/evidence/<int:evidence_id>/fraud',methods=['POST'])
def verification_retired(evidence_id):
    return jsonify(error='Tính năng xác minh minh chứng đã được gỡ. Tài liệu hồ sơ vẫn được lưu.'),410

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
