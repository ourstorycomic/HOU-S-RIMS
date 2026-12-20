from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, Message

chat_bp = Blueprint('chat_bp', __name__, url_prefix='/api/chat')

@chat_bp.route('/messages', methods=['POST'])
@jwt_required()
def create_message():
    from flask import session
    data = request.get_json(silent=True) or {}
    text = str(data.get('text') or '').strip()
    if not text or not data.get('receiver_id'):
        return jsonify(error='Cần nội dung và người nhận.'), 400
    from models import User
    receiver = db.session.get(User, int(data['receiver_id']))
    if not receiver:
        return jsonify(error='Không tìm thấy người nhận.'), 404
    message = Message(sender_id=session['user_id'], receiver_id=receiver.id, content=text)
    db.session.add(message); db.session.commit()
    return jsonify(message=message.to_dict()), 201

@chat_bp.route('/messages', methods=['GET'])
@jwt_required()
def get_messages():
    from flask import session
    from sqlalchemy import or_
    uid = session['user_id']
    page = max(request.args.get('page', 1, type=int), 1)
    per_page = min(max(request.args.get('per_page', 20, type=int), 1), 100)
    rows = Message.query.filter(Message.group_id.is_(None), or_(Message.sender_id == uid, Message.receiver_id == uid)).order_by(Message.timestamp.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify(messages=[m.to_dict() for m in rows.items], total=rows.total, pages=rows.pages, current_page=page), 200
