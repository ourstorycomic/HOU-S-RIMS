"""Mailbox session ordering and registration isolation across research batches."""
import os
os.environ['HOU_QA_DATABASE_NAME']='mailbox-registration.sqlite.db'
from audit_system import *
from lxml import html
from business_rules import now_local


def snapshot(c):
    response=req(c,'GET','/api/notifications/view');expect(response,[200])
    return [row['id'] for row in response.json['entries']]


def mailbox_auth_and_ownership():
    expect(req(client(),'GET','/api/notifications/view'),[401])
    expect(req(client(),'POST','/api/notifications/view',json={'ids':[]}),[401])
    foreign=Notification(user_id=2,content='Foreign QA notice');db.session.add(foreign);db.session.commit()
    c=client(1);ids=snapshot(c)
    assert foreign.id not in ids
    result=req(c,'POST','/api/notifications/view',json={'ids':[foreign.id,*ids]});expect(result,[200])
    assert [row['id'] for row in result.json['items']]==ids


def stable_pages_after_read():
    for i in range(32):db.session.add(Notification(user_id=1,content=f'QA page {i:02}',is_read=i%4==0))
    db.session.commit();c=client(1);ids=snapshot(c)
    expect(req(c,'PATCH',f'/api/notifications/{ids[0]}/read'),[200])
    db.session.add(Notification(user_id=1,content='New while inbox is open'));db.session.commit()
    collected=[]
    for page in range(1,5):
        result=req(c,'POST','/api/notifications/view',json={'ids':ids,'page':page})
        expect(result,[200]);collected.extend(row['id'] for row in result.json['items'])
    assert collected==ids and len(set(collected))==len(ids)
    assert snapshot(c)!=ids


def search_order_and_deleted_rows():
    db.session.add_all([Notification(user_id=1,content='QA unique % literal'),Notification(user_id=1,content='QA unrelated')]);db.session.commit()
    c=client(1);ids=list(reversed(snapshot(c)))
    result=req(c,'POST','/api/notifications/view',json={'ids':ids,'q':'%'});expect(result,[200])
    assert len(result.json['items'])==1 and '%' in result.json['items'][0]['content']
    db.session.delete(db.session.get(Notification,ids[0]));db.session.commit()
    result=req(c,'POST','/api/notifications/view',json={'ids':ids,'page':99});expect(result,[200])
    assert [row['id'] for row in result.json['items']]==ids[1:] and result.json['page']==1


def invalid_mailbox_requests():
    c=client(1)
    for payload in ([],{}, {'ids':[True]},{'ids':[-1]},{'ids':['1']},{'ids':[1,1]},
                    {'ids':[],'page':0},{'ids':[],'page':True},{'ids':[],'per_page':31},
                    {'ids':[],'q':[]},{'ids':[],'q':'x'*201}):
        expect(req(c,'POST','/api/notifications/view',json=payload),[400])


def legacy_member_action():
    from communications import presentation
    view=presentation('<p>Cập nhật thành viên</p><button onclick="event.stopPropagation();showGroupMembersModal(1)">Xem thành viên nhóm</button>')
    assert {'label':'Xem thành viên nhóm','url':'/student/group?group_id=1'} in view['actions']
    assert 'onclick' not in view['body_html'] and 'showGroupMembersModal' not in view['body_html']
    view=presentation('<p>Xem thành viên nhóm chỉ là nội dung văn bản.</p>')
    assert not view['actions']


def registration_state(c,batch_id,closed):
    response=req(c,'GET','/api/topics/my-topic');expect(response,[200])
    data=response.json;state=data['registration_context']
    assert state['batch_id']==batch_id and bool(state['error'])==closed
    assert not data['has_topic'] and not data.get('has_group') and state['group_id'] is None
    sync=req(c,'GET','/api/notifications/sync');expect(sync,[200])
    assert sync.json['registration_context']==state and sync.json['group_data'] is None
    assert not sync.json['invitations']
    response=req(c,'GET','/student/register');expect(response,[200]);root=html.fromstring(response.text)
    form=root.get_element_by_id('registerTopicFormContainer')
    empty=root.get_element_by_id('registrationUnavailable')
    assert ('d-none' in form.get('class',''))==closed
    assert ('d-none' in empty.get('class',''))!=closed
    assert 'window.currentGroupId = 0;' in response.text
    assert "window.currentMentorId = 10" not in response.text
    return response


def no_active_batch_with_old_topics():
    db.session.get(Batch,1).status='completed';db.session.commit()
    registration_state(client(1),None,True)
    registration_state(client(4),None,True)


def new_batch_does_not_reuse_roster():
    db.session.get(Batch,1).status='completed'
    db.session.add(Batch(id=3,name='QA new registration',academic_year='2026-2027',status='active',
        start_date=now_local()-timedelta(days=1),end_date=now_local()+timedelta(days=30)))
    db.session.commit();registration_state(client(1),3,False);registration_state(client(2),3,False)


def future_and_expired_batches():
    batch=db.session.get(Batch,1)
    for start,end in ((now_local()+timedelta(days=1),now_local()+timedelta(days=30)),
                      (now_local()-timedelta(days=30),now_local()-timedelta(days=1))):
        batch.start_date=start;batch.end_date=end;db.session.commit()
        registration_state(client(6),1,True)


def deleted_batch_blocks_registration():
    expect(req(client(20),'DELETE','/api/batches/1'),[200])
    registration_state(client(1),None,True)
    response=req(client(1),'POST','/api/topics/register',json={'name':'QA stale attempt','batch_id':1,'mentor_id':10,'group_id':1})
    expect(response,[400,404]);assert Topic.query.count()==0 and Group.query.count()==0


def current_group_remains_authoritative():
    c=client(1);result=req(c,'GET','/api/topics/my-topic');expect(result,[200])
    assert result.json['has_topic'] and result.json['registration_context']['group_id']==1
    assert result.json['topic']['members'][1]['status']=='accepted'
    sync=req(c,'GET','/api/notifications/sync');expect(sync,[200])
    assert sync.json['registration_context']['group_id']==1


def delete_all_mail_is_private_and_complete():
    from models import SubmissionRoundNotice
    for uid in (1,2,10,20):
        for index in range(35):db.session.add(Notification(user_id=uid,content=f'QA mailbox {uid} {index}',is_read=index%2==0))
    private=Message(sender_id=1,receiver_id=2,content='QA private chat retained')
    db.session.add(private);db.session.commit()
    groups=GroupMember.query.count();messages=Message.query.count()
    expect(req(client(),'DELETE','/api/notifications'),[401])
    for uid in (1,2,10,20):
        c=client(uid);before=Notification.query.count();owned=Notification.query.filter_by(user_id=uid).count()
        result=req(c,'DELETE','/api/notifications');expect(result,[200])
        assert result.json['deleted_count']==owned
        assert Notification.query.count()==before-owned and Notification.query.filter_by(user_id=uid).count()==0
        assert not req(c,'GET','/api/notifications/view').json['entries']
        sync=req(c,'GET','/api/notifications/sync');expect(sync,[200])
        assert sync.json['unread_notifs_count']==0 and not sync.json['notifications']
        result=req(c,'DELETE','/api/notifications');expect(result,[200]);assert result.json['deleted_count']==0
    assert GroupMember.query.count()==groups and Message.query.count()==messages


def delete_all_leaves_invitation_actions():
    c=client(4);before=req(c,'GET','/api/notifications/sync').json
    assert before['pending_invitations_count']==1
    db.session.add(Notification(user_id=4,content='QA group invitation notice'));db.session.commit()
    expect(req(c,'DELETE','/api/notifications'),[200])
    after=req(c,'GET','/api/notifications/sync').json
    assert after['invitations']==before['invitations'] and after['total_badge_count']==1


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('mailbox authentication and ownership',mailbox_auth_and_ownership),
            ('stable pagination after read and incoming notices',stable_pages_after_read),
            ('search escaping, supplied order and deleted notices',search_order_and_deleted_rows),
            ('invalid mailbox requests',invalid_mailbox_requests),('legacy member action stays data only',legacy_member_action),
            ('no active batch cannot load old topics or invitations',no_active_batch_with_old_topics),
            ('new batch starts without old roster',new_batch_does_not_reuse_roster),
            ('future and expired batches hide registration',future_and_expired_batches),
            ('deleted batch cannot accept stale registration',deleted_batch_blocks_registration),
            ('current group remains authoritative',current_group_remains_authoritative),
            ('clear all mail respects owner and preserves chat and groups',delete_all_mail_is_private_and_complete),
            ('clear all mail preserves pending invitation actions',delete_all_leaves_invitation_actions)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str))
    raise SystemExit(bool(failures))
