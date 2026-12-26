"""Invitation state is separate from the group's confirmed roster."""
import json
from flask import session
from models import AuditEvent

CONFIRMED=('accepted','joined')
PENDING=('pending','invited')
DECLINED=('rejected','declined')


def record_invitation(group, student_id, status, reason=''):
    from business_rules import audit
    audit('group_invitation','group',group.id,dict(student_id=student_id,status=status,reason=reason))


def invitation_history(group):
    if not group or session.get('user_id')!=group.leader_id:return []
    events={}
    for row in AuditEvent.query.filter_by(action='group_invitation',entity_type='group',entity_id=str(group.id)).order_by(AuditEvent.id).all():
        try:data=json.loads(row.details_json)
        except (TypeError,ValueError):continue
        if isinstance(data,dict):events[data.get('student_id')]=(data,row.created_at)
    history=[]
    for member in group.members:
        if member.student_id==group.leader_id or member.status not in PENDING+DECLINED:continue
        item=member.to_dict();event,at=events.get(member.student_id,({},None))
        item.update(reason=event.get('reason','') if member.status in DECLINED else '',
                    updated_at=at.isoformat()+'Z' if at else None)
        history.append(item)
    return history
