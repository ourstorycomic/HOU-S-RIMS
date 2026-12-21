from flask import Blueprint, request, jsonify
from models import db, Group, GroupMember, User, Batch

groups_bp = Blueprint('groups', __name__, url_prefix='/api/groups')

@groups_bp.route('', methods=['POST'])
def create_group():
    """
    Create a new group
    ---
    tags:
      - Groups
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          properties:
            name:
              type: string
            batch_id:
              type: integer
            leader_id:
              type: integer
    responses:
      201:
        description: Group created successfully
      400:
        description: Missing required fields
    """
    data = request.get_json()
    if not data or 'name' not in data or 'batch_id' not in data or 'leader_id' not in data:
        return jsonify({'error': 'Missing required fields: name, batch_id, leader_id'}), 400
        
    try:
        from flask import session
        if data['leader_id'] != session['user_id'] or session.get('role') != 'student':
            return jsonify(error='Trưởng nhóm phải là sinh viên đang đăng nhập.'), 403
        from business_rules import validate_members
        batch=db.session.get(Batch,int(data['batch_id']))
        if not batch or batch.status!='active':return jsonify(error='Đợt NCKH chưa mở.'),400
        name=(data['name'] or '').strip()
        if not 1<=len(name)<=100:return jsonify(error='Tên nhóm từ 1 đến 100 ký tự.'),400
        validate_members({data['leader_id']}, batch.id)
        new_group = Group(
            name=name,
            batch_id=data['batch_id'],
            leader_id=data['leader_id']
        )
        db.session.add(new_group)
        db.session.flush()
        
        # Add leader to group members automatically
        member = GroupMember(group_id=new_group.id, student_id=new_group.leader_id,status='accepted')
        db.session.add(member)
        db.session.commit()
        
        return jsonify({
            'message': 'Group created successfully',
            'group': {
                'id': new_group.id,
                'name': new_group.name,
                'batch_id': new_group.batch_id,
                'leader_id': new_group.leader_id
            }
        }), 201
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@groups_bp.route('/<int:group_id>/members', methods=['POST'])
def add_member(group_id):
    """
    Add a member to a group
    ---
    tags:
      - Groups
    parameters:
      - in: path
        name: group_id
        type: integer
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          properties:
            student_id:
              type: integer
    responses:
      201:
        description: Member added successfully
      400:
        description: Invalid student or already a member
    """
    data = request.get_json()
    if not data or 'student_id' not in data:
        return jsonify({'error': 'Missing student_id'}), 400
        
    try:
        # Check if student exists
        student = User.query.get(data['student_id'])
        if not student or (student.role or '').lower() != 'student':
            return jsonify({'error': 'Invalid student'}), 400
            
        # Check if already a member
        existing = GroupMember.query.filter_by(group_id=group_id, student_id=data['student_id']).first()
        if existing:
            return jsonify({'error': 'Student is already a member of this group'}), 400
            
        from business_rules import validate_members
        group = db.session.get(Group, group_id)
        from flask import session
        if group.leader_id != session['user_id']:
            return jsonify(error='Chỉ trưởng nhóm được mời thành viên.'), 403
        from business_rules import require_roster_editable,synchronize_pending_group
        require_roster_editable(group)
        validate_members({data['student_id']}, group.batch_id, group.id)
        if len(group.members) >= 5:
            return jsonify(error='Nhóm tối đa 5 thành viên.'), 400
        member = GroupMember(
            status='pending',
            group_id=group_id,
            student_id=data['student_id']
        )
        db.session.add(member)
        synchronize_pending_group(group)
        db.session.commit()
        
        return jsonify({'message': 'Member added successfully'}), 201
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
