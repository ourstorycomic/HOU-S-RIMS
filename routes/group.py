from flask import Blueprint, request, jsonify, render_template, session, redirect, url_for
from models import db, Group, GroupMember, User, Batch, Notification, Topic
from datetime import datetime
from sqlalchemy import func, or_

group_bp = Blueprint('group_registration', __name__)

def get_current_user():
    """Helper lấy user hiện tại từ session hoặc JWT nếu có"""
    user_id = session.get('user_id')
    if user_id:
        return User.query.get(user_id)
    return None

# 1. VIEW ROUTE: Chuyển hướng sang SPA Cổng Sinh Viên (#s-register)
@group_bp.route('/student/group-registration')
@group_bp.route('/group/register')
def group_registration_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    return redirect(url_for('web.student_page') + '#s-register')

@group_bp.route('/api/groups/my_group', methods=['GET'])
def get_my_group():
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập!'}), 401
    
    active_batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
    if not active_batch:
        return jsonify({'success': True, 'group': None}), 200
        
    active_batch_id = active_batch.id
    
    active_group = Group.query.filter_by(
        leader_id=current_user.id,
        batch_id=active_batch_id
    ).order_by(Group.id.desc()).first()
    
    if not active_group:
        membership = GroupMember.query.join(Group).filter(
            GroupMember.student_id == current_user.id,
            Group.batch_id == active_batch_id
        ).order_by(GroupMember.id.desc()).first()
        if membership:
            active_group = Group.query.get(membership.group_id)
            
    if not active_group:
        return jsonify({'success': True, 'group': None}), 200
        
    return jsonify({
        'success': True,
        'group': active_group.to_dict()
    }), 200

@group_bp.route('/api/groups/<int:group_id>/name', methods=['PUT'])
def update_group_name(group_id):
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập!'}), 401
        
    group = Group.query.get(group_id)
    if not group:
        return jsonify({'success': False, 'error': 'Không tìm thấy nhóm!'}), 404
        
    if group.leader_id != current_user.id:
        return jsonify({'success': False, 'error': 'Chỉ trưởng nhóm mới có quyền đổi tên nhóm!'}), 403
        
    data = request.get_json(silent=True) or {}
    new_name = (data.get('name') or '').strip()
    if not new_name:
        return jsonify({'success': False, 'error': 'Tên nhóm không được để trống!'}), 400
        
    if len(new_name)>100:
        return jsonify(error='Tên nhóm tối đa 100 ký tự.'),400
    group.name = new_name
    db.session.commit()
    return jsonify({
        'success': True,
        'message': 'Đã cập nhật tên nhóm thành công!',
        'group': group.to_dict()
    }), 200


# 2. API: Khởi tạo nhóm mới
# POST /api/groups/create
@group_bp.route('/api/groups/create', methods=['POST'])
def create_group():
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập để thực hiện thao tác này!'}), 401
    
    try:
        data = request.get_json(silent=True) or {}
        
        if current_user.role.lower()!='student':return jsonify(error='Chỉ sinh viên được tạo nhóm.'),403
        # Kiểm tra đợt NCKH đang active nếu có
        active_batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
        if not active_batch:return jsonify(error='Chưa có đợt NCKH đang mở.'),400
        batch_id = active_batch.id
        from business_rules import validate_members
        validate_members({current_user.id},batch_id)
        
        # Kiểm tra xem sinh viên đã tham gia nhóm nào chưa trong đợt này
        existing_membership = None
        if batch_id:
            existing_membership = GroupMember.query.join(Group).filter(
                GroupMember.student_id == current_user.id,
                Group.batch_id == batch_id,
                GroupMember.status.in_(['joined', 'accepted'])
            ).first()
        else:
            existing_membership = GroupMember.query.filter(
                GroupMember.student_id == current_user.id,
                GroupMember.status.in_(['joined', 'accepted'])
            ).first()
            
        if existing_membership:
            return jsonify({
                'success': False,
                'error': 'Bạn đã là thành viên của một nhóm nghiên cứu! Mỗi sinh viên chỉ được tham gia 1 nhóm trong một đợt.'
            }), 400
        
        # Tên nhóm mặc định nếu không truyền
        group_name = (data.get('name') or '').strip() or f"Nhóm NCKH - {current_user.full_name}"
        
        # Tạo nhóm mới
        new_group = Group(
            name=group_name[:100],
            batch_id=batch_id,
            leader_id=current_user.id,
            mentor_id=None,
            status='draft',
            created_at=datetime.utcnow()
        )
        db.session.add(new_group)
        db.session.flush() # Lấy new_group.id
        
        # Tự động thêm Trưởng nhóm vào bảng group_members với status 'joined'
        leader_member = GroupMember(
            group_id=new_group.id,
            student_id=current_user.id,
            status='joined'
        )
        db.session.add(leader_member)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Khởi tạo nhóm nghiên cứu thành công!',
            'group': new_group.to_dict()
        }), 201

    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': f'Lỗi khi tạo nhóm: {str(e)}'
        }), 500


# 3. API: Thêm thành viên vào nhóm bằng Mã SV
# POST /api/groups/<group_id>/invite
@group_bp.route('/api/groups/<int:group_id>/invite', methods=['POST'])
def invite_member(group_id):
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập!'}), 401
    
    try:
        group = Group.query.get(group_id)
        if not group:
            return jsonify({'success': False, 'error': 'Không tìm thấy nhóm này!'}), 404
        
        # Kiểm tra quyền: Chỉ trưởng nhóm mới được mời thành viên
        if group.leader_id != current_user.id:
            return jsonify({'success': False, 'error': 'Chỉ trưởng nhóm mới có quyền mời thành viên!'}), 403
        
        from business_rules import require_roster_editable,synchronize_pending_group
        require_roster_editable(group)

        data = request.get_json(silent=True) or {}
        raw_student_id = str(data.get('student_id') or data.get('student_code') or '').strip()
        
        if not raw_student_id:
            return jsonify({'success': False, 'error': 'Vui lòng nhập Mã Sinh Viên!'}), 400
        
        # Tìm sinh viên trong hệ thống theo Mã SV (student_id), hoặc username
        target_student = User.query.filter(
            func.lower(User.role) == 'student',
            or_(
                func.lower(User.student_id) == raw_student_id.lower(),
                func.lower(User.username) == raw_student_id.lower(),
                User.id == (int(raw_student_id) if raw_student_id.isdigit() else -1)
            )
        ).first()
        
        if not target_student:
            return jsonify({
                'success': False,
                'error': f'Không tìm thấy sinh viên nào với Mã SV "{raw_student_id}" trong hệ thống!'
            }), 404
            
        # Không được tự mời chính mình (đã là leader)
        if target_student.id == group.leader_id:
            return jsonify({
                'success': False,
                'error': 'Bạn là Trưởng nhóm, đã có tên trong danh sách thành viên!'
            }), 400

        from business_rules import validate_members
        validate_members({target_student.id},group.batch_id,group.id)
        # Kiểm tra số lượng thành viên tối đa (tối đa 5 người/nhóm)
        current_members_cnt=len({group.leader_id}|{row.student_id for row in group.members if row.status in ('joined','accepted','invited','pending')})
        if current_members_cnt >= 5:
            return jsonify({
                'success': False,
                'error': 'Nhóm đã đủ thành viên hoặc đã gửi đủ lời mời đang chờ (tối đa 5 chỗ).'
            }), 400

        # Kiểm tra xem sinh viên được mời đã là thành viên chính thức của nhóm khác trong đợt này chưa
        other_membership_query = GroupMember.query.join(Group).filter(
            GroupMember.student_id == target_student.id,
            GroupMember.group_id != group.id,
            GroupMember.status.in_(['joined', 'accepted'])
        )
        if group.batch_id:
            other_membership_query = other_membership_query.filter(Group.batch_id == group.batch_id)
            
        other_membership = other_membership_query.first()
        if other_membership:
            return jsonify({
                'success': False,
                'error': f'Sinh viên {target_student.full_name} ({target_student.student_id or target_student.username}) hiện đã là thành viên chính thức của nhóm nghiên cứu khác trong đợt này!'
            }), 400
            
        # Kiểm tra xem sinh viên này đã có trong nhóm chưa
        existing_member = GroupMember.query.filter_by(group_id=group.id, student_id=target_student.id).first()
        if existing_member and existing_member.status in ('joined','accepted','pending','invited'):
            return jsonify(success=False,error='Sinh viên đã tham gia nhóm hoặc có lời mời đang chờ phản hồi.'),400
        if existing_member:
            existing_member.status='invited';new_member=existing_member
        else:
            new_member=GroupMember(group_id=group.id,student_id=target_student.id,status='invited')
            db.session.add(new_member)
        from group_invitations import record_invitation
        record_invitation(group,target_student.id,'invited')

        # Tạo thông báo gửi đến sinh viên được mời & thông báo cho người mời (Trưởng nhóm)
        try:
            notif = Notification(
                user_id=target_student.id,
                content=f"Sinh viên <strong>{current_user.full_name}</strong> đã mời bạn tham gia nhóm NCKH: <strong>{group.name}</strong>. Vui lòng vào mục Thông báo để xem chi tiết và xác nhận."
            )
            db.session.add(notif)

            inviter_notif = Notification(
                user_id=current_user.id,
                content=f"Bạn đã gửi lời mời tham gia nhóm NCKH <strong>{group.name}</strong> tới sinh viên <strong>{target_student.full_name}</strong> ({target_student.student_id or target_student.username}). Lời mời đang chờ phản hồi."
            )
            db.session.add(inviter_notif)
        except Exception:
            pass
            
        synchronize_pending_group(group)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Đã gửi lời mời thành công đến sinh viên {target_student.full_name} ({target_student.student_id or target_student.username})!',
            'member': new_member.to_dict()
        }), 201

    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': f'Lỗi khi mời thành viên: {str(e)}'
        }), 500


# 3.1 API: Mời sinh viên vào nhóm trực tiếp (tự động tạo nhóm nếu chưa có)
# POST /api/groups/invite_direct
@group_bp.route('/api/groups/invite_direct', methods=['POST'])
def invite_member_direct():
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập để thực hiện thao tác này!'}), 401
    
    try:
        data = request.get_json(silent=True) or {}
        raw_student_id = str(data.get('student_id') or data.get('student_code') or '').strip()
        
        if not raw_student_id:
            return jsonify({'success': False, 'error': 'Vui lòng cung cấp thông tin sinh viên cần mời!'}), 400
        
        # Tìm sinh viên trong hệ thống theo id, mã SV, hoặc username
        target_student = User.query.filter(
            func.lower(User.role) == 'student',
            or_(
                func.lower(User.student_id) == raw_student_id.lower(),
                func.lower(User.username) == raw_student_id.lower(),
                User.id == (int(raw_student_id) if raw_student_id.isdigit() else -1)
            )
        ).first()
        
        if not target_student:
            return jsonify({
                'success': False,
                'error': f'Không tìm thấy sinh viên nào với thông tin "{raw_student_id}" trong hệ thống!'
            }), 404
            
        if target_student.id == current_user.id:
            return jsonify({
                'success': False,
                'error': 'Bạn là Trưởng nhóm, không thể tự gửi lời mời cho chính mình!'
            }), 400

        if current_user.role.lower()!='student':return jsonify(error='Chỉ sinh viên được mời vào nhóm.'),403
        # Lấy đợt NCKH đang kích hoạt
        active_batch = Batch.query.filter_by(status='active').order_by(Batch.id.desc()).first()
        batch_id = active_batch.id if active_batch else None

        # Kiểm tra nhóm của người mời
        my_group = None
        if batch_id:
            my_group = Group.query.filter_by(leader_id=current_user.id, batch_id=batch_id).order_by(Group.id.desc()).first()
        else:
            my_group = Group.query.filter_by(leader_id=current_user.id).order_by(Group.id.desc()).first()

        from business_rules import require_roster_editable,synchronize_pending_group
        if my_group:
            require_roster_editable(my_group)

        from business_rules import validate_members
        if not batch_id:return jsonify(error='Chưa có đợt NCKH đang mở.'),400
        validate_members({current_user.id,target_student.id},batch_id,my_group.id if my_group else None)
        # Nếu chưa có nhóm do mình làm trưởng nhóm:
        if not my_group:
            # Kiểm tra xem có đang là thành viên chính thức của nhóm khác không
            other_m = None
            if batch_id:
                other_m = GroupMember.query.join(Group).filter(
                    GroupMember.student_id == current_user.id,
                    Group.batch_id == batch_id,
                    GroupMember.status.in_(['joined', 'accepted'])
                ).first()
            if other_m:
                return jsonify({
                    'success': False,
                    'error': 'Bạn đang là thành viên của nhóm NCKH khác. Chỉ Trưởng nhóm mới có quyền mời thêm thành viên!'
                }), 400

            # Khởi tạo nhóm mới cho sinh viên này làm trưởng nhóm
            group_name = f"Nhóm NCKH - {current_user.full_name}"
            my_group = Group(
                name=group_name[:100],
                batch_id=batch_id,
                leader_id=current_user.id,
                status='draft',
                created_at=datetime.utcnow()
            )
            db.session.add(my_group)
            db.session.flush()

            # Thêm trưởng nhóm
            leader_gm = GroupMember(
                group_id=my_group.id,
                student_id=current_user.id,
                status='joined'
            )
            db.session.add(leader_gm)

        if len({my_group.leader_id}|{m.student_id for m in my_group.members if m.status in ('joined','accepted','pending','invited')})>=5:
            return jsonify(error='Nhóm đã đủ thành viên hoặc đã gửi đủ lời mời đang chờ (tối đa 5 chỗ).'),400
        # Kiểm tra sinh viên được mời đã là thành viên chính thức nhóm khác chưa
        target_in_other = None
        if batch_id:
            target_in_other = GroupMember.query.join(Group).filter(
                GroupMember.student_id == target_student.id,
                Group.batch_id == batch_id,
                Group.id != my_group.id,
                GroupMember.status.in_(['joined', 'accepted'])
            ).first()
        if target_in_other:
            return jsonify({
                'success': False,
                'error': f'Sinh viên {target_student.full_name} ({target_student.student_id or target_student.username}) hiện đã là thành viên của một nhóm nghiên cứu khác trong đợt này!'
            }), 400

        # Kiểm tra số lượng thành viên trong nhóm (tối đa 5)
        current_count = GroupMember.query.filter(
            GroupMember.group_id == my_group.id,
            GroupMember.status.in_(['joined', 'accepted', 'invited', 'pending'])
        ).count()
        if current_count >= 5:
            return jsonify({
                'success': False,
                'error': 'Nhóm đã đủ thành viên hoặc đã gửi đủ lời mời đang chờ (tối đa 5 chỗ).'
            }), 400

        # Kiểm tra trạng thái trong nhóm hiện tại
        existing_gm = GroupMember.query.filter_by(group_id=my_group.id, student_id=target_student.id).first()
        if existing_gm:
            if existing_gm.status in ['joined', 'accepted']:
                return jsonify({
                    'success': False,
                    'error': f'Sinh viên {target_student.full_name} đã là thành viên trong nhóm của bạn!'
                }), 400
            elif existing_gm.status in ['invited', 'pending']:
                return jsonify({
                    'success': False,
                    'error': f'Lời mời đã được gửi tới sinh viên {target_student.full_name}. Vui lòng chờ phản hồi!'
                }), 400
            else:
                existing_gm.status = 'invited'
                new_member = existing_gm
        else:
            new_member = GroupMember(
                group_id=my_group.id,
                student_id=target_student.id,
                status='invited'
            )
            db.session.add(new_member)

        from group_invitations import record_invitation
        record_invitation(my_group,target_student.id,'invited')

        # Gửi thông báo cho sinh viên được mời
        try:
            notif_target = Notification(
                user_id=target_student.id,
                content=f"Sinh viên <strong>{current_user.full_name}</strong> đã mời bạn tham gia nhóm NCKH: <strong>{my_group.name}</strong>. Vui lòng vào mục Thông báo để xem chi tiết và xác nhận."
            )
            db.session.add(notif_target)

            # Gửi thông báo cho sinh viên mời (Trưởng nhóm)
            notif_inviter = Notification(
                user_id=current_user.id,
                content=f"Bạn đã gửi lời mời tham gia nhóm NCKH <strong>{my_group.name}</strong> tới sinh viên <strong>{target_student.full_name}</strong> ({target_student.student_id or target_student.username}). Lời mời đang chờ phản hồi."
            )
            db.session.add(notif_inviter)
        except Exception:
            pass

        # Gửi lời mời trong hệ thống tin nhắn Message nếu có
        try:
            from models import Message as Msg
            import json
            invite_msg = Msg(
                sender_id=current_user.id,
                receiver_id=target_student.id,
                group_id=None,
                content=f"📩 Mời bạn tham gia nhóm NCKH **{my_group.name}**. Nhấn Đồng ý để xác nhận.",
                message_type='invitation',
                meta_data=json.dumps({'invite_group_id': my_group.id, 'group_name': my_group.name})
            )
            db.session.add(invite_msg)
        except Exception:
            pass

        synchronize_pending_group(my_group)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': f'Đã gửi lời mời tham gia nhóm tới sinh viên {target_student.full_name} ({target_student.student_id or target_student.username}) thành công!',
            'group_id': my_group.id,
            'group_name': my_group.name,
            'member': new_member.to_dict()
        }), 201

    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': f'Lỗi khi mời thành viên: {str(e)}'
        }), 500


# 4. API: Chọn Mentor mong muốn & chuyển trạng thái
# POST /api/groups/<group_id>/select_mentor
@group_bp.route('/api/groups/<int:group_id>/select_mentor', methods=['POST'])
def select_mentor(group_id):
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập!'}), 401
        
    try:
        group = Group.query.get(group_id)
        if not group:
            return jsonify({'success': False, 'error': 'Không tìm thấy nhóm này!'}), 404
            
        if group.leader_id != current_user.id:
            return jsonify({'success': False, 'error': 'Chỉ trưởng nhóm mới có quyền chọn Mentor hướng dẫn!'}), 403
            
        data = request.get_json(silent=True) or {}
        mentor_id = data.get('mentor_id')
        
        if not mentor_id:
            return jsonify({'success': False, 'error': 'Vui lòng chọn Giảng viên hướng dẫn!'}), 400
            
        mentor = User.query.get(mentor_id)
        if not mentor or mentor.role.lower() != 'lecturer':
            return jsonify({'success': False, 'error': 'Giảng viên đã chọn không hợp lệ trong hệ thống!'}), 400

        from business_rules import select_pending_mentor,group_confirmed
        mentor,existing_topic=select_pending_mentor(group,mentor.id)

        # Gửi thông báo đến Mentor (Chỉ gửi nếu nhóm không có thành viên nào đang chờ xác nhận)
        try:
            pending_members_cnt = GroupMember.query.filter(
                GroupMember.group_id == group_id,
                GroupMember.student_id != current_user.id,
                GroupMember.status.in_(['pending', 'invited'])
            ).count()
            if pending_members_cnt == 0 and group_confirmed(group):
                notif = Notification(
                    user_id=mentor.id,
                    content=f"Nhóm NCKH của sinh viên {current_user.full_name} ({current_user.student_id or ''}) đã gửi lời mời bạn làm Giảng viên Hướng dẫn."
                )
                db.session.add(notif)
        except Exception:
            pass
            
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Đã gửi yêu cầu hướng dẫn đến Thầy/Cô {mentor.full_name} thành công!',
            'group': group.to_dict()
        }), 200

    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': f'Lỗi khi chọn Mentor: {str(e)}'
        }), 500


# 5. CÁC API PHỤ TRỢ: Lấy chi tiết & Xóa thành viên
@group_bp.route('/api/groups/<int:group_id>', methods=['GET'])
def get_group_detail(group_id):
    group = Group.query.get(group_id)
    if not group:
        return jsonify({'success': False, 'error': 'Không tìm thấy nhóm!'}), 404
    return jsonify({
        'success': True,
        'group': group.to_dict()
    }), 200

@group_bp.route('/api/groups/<int:group_id>/members/<int:member_id>', methods=['DELETE'])
def remove_member(group_id, member_id):
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập!'}), 401
        
    try:
        group = Group.query.get(group_id)
        if not group:
            return jsonify({'success': False, 'error': 'Không tìm thấy nhóm!'}), 404
            
        if group.leader_id != current_user.id:
            return jsonify({'success': False, 'error': 'Chỉ trưởng nhóm mới có quyền xóa thành viên!'}), 403
            
        from business_rules import require_roster_editable,synchronize_pending_group
        require_roster_editable(group)

        member = GroupMember.query.filter(
            GroupMember.group_id == group.id,
            GroupMember.id == member_id
        ).first()
        if not member:
            return jsonify({'success': False, 'error': 'Không tìm thấy thành viên trong nhóm!'}), 404
            
        if member.student_id == group.leader_id:
            return jsonify({'success': False, 'error': 'Không thể xóa Trưởng nhóm!'}), 400
            
        db.session.delete(member)
        synchronize_pending_group(group,notify=True)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Đã xóa thành viên / hủy lời mời thành công!'
        }), 200
        
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@group_bp.route('/api/groups/<int:group_id>/members/by-student/<int:student_id>',methods=['DELETE'])
def remove_student_member(group_id,student_id):
    member=GroupMember.query.filter_by(group_id=group_id,student_id=student_id).first()
    if not member:return jsonify(error='Không tìm thấy thành viên trong nhóm.'),404
    return remove_member(group_id,member.id)


# 4. API: Thành viên tự rời khỏi nhóm
# POST /api/groups/<group_id>/leave
@group_bp.route('/api/groups/<int:group_id>/leave', methods=['POST'])
def leave_group(group_id):
    current_user = get_current_user()
    if not current_user:
        return jsonify({'success': False, 'error': 'Vui lòng đăng nhập để thực hiện thao tác này!'}), 401

    try:
        group = db.session.get(Group, group_id)
        if not group:
            return jsonify({'success': False, 'error': 'Không tìm thấy nhóm nghiên cứu này!'}), 404

        # Trưởng nhóm không dùng chức năng này
        if group.leader_id == current_user.id:
            return jsonify({
                'success': False,
                'error': 'Bạn là Trưởng nhóm, không thể tự rời nhóm! Nếu không tiếp tục nghiên cứu, bạn có thể thực hiện Hủy đề tài.'
            }), 400

        # Kiểm tra xem đề tài đã được Khoa phê duyệt chính thức chưa
        approved_topic = Topic.query.filter_by(group_id=group.id, status='approved').first()
        if approved_topic:
            return jsonify({
                'success': False,
                'error': 'Đề tài của nhóm đã được Khoa phê duyệt chính thức. Bạn không thể tự ý rời nhóm ở giai đoạn này!'
            }), 400

        # Tìm bản ghi thành viên
        member = GroupMember.query.filter_by(group_id=group.id, student_id=current_user.id).first()
        if not member:
            return jsonify({'success': False, 'error': 'Bạn không phải là thành viên của nhóm này!'}), 404

        group_name = group.name
        leader_id = group.leader_id
        db.session.delete(member)

        # Gửi thông báo đến Trưởng nhóm
        try:
            notif_leader = Notification(
                user_id=leader_id,
                content=f"Sinh viên <strong>{current_user.full_name}</strong> ({current_user.student_id or current_user.username}) đã rời khỏi nhóm NCKH <strong>{group_name}</strong> của bạn."
            )
            db.session.add(notif_leader)

            notif_me = Notification(
                user_id=current_user.id,
                content=f"Bạn đã rời khỏi nhóm NCKH <strong>{group_name}</strong> thành công. Bạn hiện có thể đăng ký đề tài mới hoặc nhận lời mời từ nhóm khác."
            )
            db.session.add(notif_me)
        except Exception:
            pass

        db.session.commit()

        return jsonify({
            'success': True,
            'message': f'Bạn đã rời khỏi nhóm "{group_name}" thành công!'
        }), 200

    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        db.session.rollback()
        return jsonify({'success': False, 'error': f'Lỗi khi rời nhóm: {str(e)}'}), 500

@group_bp.route('/api/groups/mentors', methods=['GET'])
def get_mentors_list():
    try:
        mentors = User.query.filter(func.lower(User.role) == 'lecturer').all()
        return jsonify({
            'success': True,
            'mentors': [{
                'id': m.id,
                'name': m.full_name,
                'faculty': m.faculty or 'Khoa CNTT',
                'email': m.email,
                'bio': m.bio or ''
            } for m in mentors]
        }), 200
    except Exception as e:
        from api_errors import classify_error
        classify_error(e)
        return jsonify({'success': False, 'error': str(e)}), 500
