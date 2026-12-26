"""Invitation response persistence and mentor-to-faculty handoff regressions."""
import os
os.environ['HOU_QA_DATABASE_NAME']='invitation-banners-approval.sqlite.db'
from audit_system import *
from lxml import html


def banner(uid):
    response=req(client(uid),'GET','/student');expect(response,[200])
    tree=html.fromstring(response.data)
    return tree.get_element_by_id('globalPendingInvitationBanner')


def response_roundtrip(action):
    node=banner(4);assert 'hidden' not in node.attrib
    response=req(client(4),'POST','/api/topics/invitation',json={'group_id':2,'action':action,'reason':'QA timetable conflict'})
    expect(response,[200]);assert 'hidden' in banner(4).attrib
    state=req(client(4),'GET','/api/notifications/sync');expect(state,[200])
    assert state.json['invitations']==[] and state.json['pending_invitations_count']==0
    assert db.session.query(GroupMember).filter_by(group_id=2,student_id=4).one().status==action


def invalid_response_keeps_invitation():
    expect(req(client(4),'POST','/api/topics/invitation',json={'group_id':2,'action':'rejected'}),[400])
    assert 'hidden' not in banner(4).attrib
    assert db.session.query(GroupMember).filter_by(group_id=2,student_id=4).one().status=='pending'


def faculty_handoff():
    c=client(20)
    def ids():
        response=req(c,'GET','/faculty/topics');expect(response,[200])
        return html.fromstring(response.data).xpath('//*[@data-faculty-topic-row]/@data-faculty-topic-row')
    assert '1' in ids() and '2' not in ids()
    expect(req(client(4),'POST','/api/topics/invitation',json={'group_id':2,'action':'accepted'}),[200])
    assert '2' not in ids()
    expect(req(client(11),'POST','/api/topics/2/approve',json={'status':'faculty_pending'}),[200])
    assert ids().count('2')==1
    expect(req(c,'POST','/api/topics/2/faculty-approve',json={}),[200])
    assert ids().count('2')==1


def profile_links():
    response=req(client(1),'GET','/student/register');expect(response,[200])
    tree=html.fromstring(response.data)
    for uid in (1,2):
        assert tree.xpath(f'//*[@id="regMembersTableBody"]//a[@href="/profile/{uid}"]')
        profile=req(client(1),'GET',f'/profile/{uid}');expect(profile,[200])
        assert html.fromstring(profile.data).xpath(f'//*[@data-profile-owner="{uid}"]')


def chat_response_updates_only_matching_invitation():
    unrelated=Message(sender_id=1,receiver_id=4,message_type='invitation',content='QA unrelated invitation',meta_data=json.dumps({'invite_group_id':1}))
    matching=Message(sender_id=3,receiver_id=4,message_type='invitation',content='QA current invitation',meta_data=json.dumps({'invite_group_id':2}))
    db.session.add_all([unrelated,matching]);db.session.commit()
    unrelated_id,matching_id=unrelated.id,matching.id
    expect(req(client(4),'POST','/api/topics/invitation',json={'group_id':2,'action':'accepted','msg_id':unrelated_id}),[200])
    db.session.expire_all()
    assert 'invite_status' not in json.loads(db.session.get(Message,unrelated_id).meta_data)
    assert json.loads(db.session.get(Message,matching_id).meta_data)['invite_status']=='accepted'


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('accepted invitation disappears after reload',lambda:response_roundtrip('accepted')),
            ('declined invitation disappears after reload',lambda:response_roundtrip('rejected')),
            ('invalid response preserves invitation',invalid_response_keeps_invitation),
            ('faculty sees topic only after mentor approval',faculty_handoff),
            ('self and member profile links resolve',profile_links),
            ('chat response updates only matching invitation',chat_response_updates_only_matching_invitation)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
