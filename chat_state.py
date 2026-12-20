"""Unread conversation summaries; group read positions belong to each user."""
from models import db,Message,User
from business_rules import settings_for,save_settings
from communications import plain
from sqlalchemy import func

def mark_group_read(user_id,group_id,last_id):
    values=settings_for(user_id);positions=dict(values.get('chat_group_reads',{}))
    if int(positions.get(str(group_id),0))>=last_id:return
    User.query.filter_by(id=user_id).with_for_update().first()
    positions[str(group_id)]=last_id
    save_settings(user_id,{'chat_group_reads':positions});db.session.commit()

def group_summaries(groups,user_id):
    groups=list(groups)
    if not groups:return []
    ids=[group.id for group in groups];positions=settings_for(user_id).get('chat_group_reads',{})
    messages=Message.query.filter(Message.group_id.in_(ids)).order_by(Message.id.desc()).all()
    latest={};counts={}
    for message in messages:
        latest.setdefault(message.group_id,message)
        if message.sender_id!=user_id and message.id>int(positions.get(str(message.group_id),0)):
            counts[message.group_id]=counts.get(message.group_id,0)+1
    result=[]
    for group in groups:
        row=group.to_dict();last=latest.get(group.id)
        row.update(unread_count=counts.get(group.id,0),last_message=plain(last.content)[:120] if last else '',last_message_id=last.id if last else 0)
        result.append(row)
    return sorted(result,key=lambda row:(not bool(row['unread_count']),-row['last_message_id'],-row['id']))
