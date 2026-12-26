"""Confirmed roster counts, persistent invitation history and safe re-invitation."""
import os
os.environ['HOU_QA_DATABASE_NAME']='invitation-history-check.sqlite.db'
from audit_system import *


def invite(uid=5,target=6,group_id=None):
    path=f'/api/groups/{group_id}/invite' if group_id else '/api/groups/invite_direct'
    response=req(client(uid),'POST',path,json={'student_id':target});expect(response,[201]);return response.json


def state(uid=5):
    response=req(client(uid),'GET','/api/notifications/sync');expect(response,[200]);return response.json['group_data']


def decline_accept_reinvite():
    data=invite();gid=data['group_id'];member_id=data['member']['id']
    assert state()['member_count']==1 and len(state()['invitation_history'])==1
    assert state()['invitation_history'][0]['status']=='invited'
    expect(req(client(6),'POST','/api/topics/invitation',json={'group_id':gid,'action':'rejected','reason':'QA schedule conflict'}),[200])
    history=state()['invitation_history'];assert history[0]['reason']=='QA schedule conflict' and state()['member_count']==1
    reloaded=req(client(5),'GET','/api/topics/my-topic');expect(reloaded,[200])
    assert reloaded.json['group']['invitation_history'][0]['status']=='rejected'
    result=invite(group_id=gid);assert result['member']['id']==member_id
    assert state()['invitation_history'][0]['status']=='invited' and state()['member_count']==1
    expect(req(client(6),'POST','/api/topics/invitation',json={'group_id':gid,'action':'accepted'}),[200])
    assert state()['member_count']==2 and state()['invitation_history']==[]
    events=AuditEvent.query.filter_by(action='group_invitation',entity_id=str(gid)).all()
    assert [json.loads(event.details_json)['status'] for event in events]==['invited','rejected','invited','accepted']


def duplicate_and_permissions():
    first=invite();gid=first['group_id'];before=AuditEvent.query.count()
    expect(req(client(5),'POST','/api/groups/invite_direct',json={'student_id':6}),[400])
    assert AuditEvent.query.count()==before
    expect(req(client(6),'POST',f'/api/groups/{gid}/invite',json={'student_id':4}),[403])
    expect(req(client(),'POST','/api/groups/invite_direct',json={'student_id':6}),[401])
    expect(req(client(6),'GET',f'/api/chat/{gid}/messages'),[403])


def rejected_rows_survive_registration():
    result=invite();gid=result['group_id']
    expect(req(client(6),'POST','/api/topics/invitation',json={'group_id':gid,'action':'rejected','reason':'QA cannot join'}),[200])
    response=req(client(5),'POST','/api/topics/register',json={'name':'QA confirmed roster','batch_id':1,'group_id':gid,'mentor_id':10,'members':[]})
    expect(response,[201]);db.session.expire_all()
    assert GroupMember.query.filter_by(group_id=gid,student_id=6).one().status=='rejected'
    assert state()['member_count']==1 and state()['invitation_history'][0]['reason']=='QA cannot join'


def capacity_uses_reservations_without_false_member_counts():
    for uid in (7,8):db.session.add(User(id=uid,username=f'qa{uid}',full_name=f'QA student {uid}',role='student',password_hash=PASSWORD_HASH,student_id=f'SV{uid:04}',email=f'qa{uid}@example.invalid'))
    db.session.commit()
    for uid in (5,6,7):invite(uid=3,target=uid)
    assert state(3)['member_count']==1 and len(state(3)['invitation_history'])==4
    expect(req(client(3),'POST','/api/groups/invite_direct',json={'student_id':8}),[400])
    expect(req(client(4),'POST','/api/topics/invitation',json={'group_id':2,'action':'rejected','reason':'QA unavailable'}),[200])
    invite(uid=3,target=8)
    assert state(3)['member_count']==1 and len(state(3)['invitation_history'])==5


def old_invitation_message_keeps_its_response():
    data=invite();gid=data['group_id']
    old=Message.query.filter_by(receiver_id=6,message_type='invitation').one();old_id=old.id
    expect(req(client(6),'POST','/api/topics/invitation',json={'group_id':gid,'action':'rejected','reason':'QA first decline'}),[200])
    invite()
    expect(req(client(6),'POST','/api/topics/invitation',json={'group_id':gid,'action':'accepted'}),[200])
    db.session.expire_all()
    assert json.loads(db.session.get(Message,old_id).meta_data)['invite_status']=='rejected'
    newest=Message.query.filter_by(receiver_id=6,message_type='invitation').order_by(Message.id.desc()).first()
    assert json.loads(newest.meta_data)['invite_status']=='accepted'


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('decline reload reinvite accept keeps history and counts',decline_accept_reinvite),
            ('duplicate and unauthorized invitations',duplicate_and_permissions),
            ('registration preserves declined history',rejected_rows_survive_registration),
            ('pending reservations do not inflate confirmed count',capacity_uses_reservations_without_false_member_counts),
            ('old invitation messages retain prior response',old_invitation_message_keeps_its_response)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
