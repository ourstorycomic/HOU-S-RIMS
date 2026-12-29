"""Accepted guidance load, directory actions, committed revisions and chat reset."""
import os
os.environ['HOU_QA_DATABASE_NAME']='mentor-live-updates.sqlite.db'
from audit_system import *
from business_rules import mentor_count, mentor_quota
from mentor_suggest import mentor_loads
from live_revision import current_revision


def only_accepted_topics_count():
    assert mentor_count(11,1)==0
    loads=mentor_loads('2026-2027')
    assert loads[11]['total']==0 and loads[11]['awaiting_mentor']==1
    assert loads[10]['total']==1
    for status,expected in [('waiting_for_members',0),('pending',0),('faculty_pending',1),('approved',1),('rejected',0)]:
        db.session.get(Topic,2).status=status;db.session.commit()
        assert mentor_count(11,1)==expected
        assert mentor_loads('2026-2027').get(11,{}).get('total',0)==expected
    row=next(row for row in req(client(3),'GET','/api/mentors').json if row['id']==11)
    assert row['current_load']==0


def pending_requests_do_not_reserve_places_but_acceptance_checks_capacity():
    db.session.add(UserSettings(user_id=11,values_json='{"quota":1}'))
    GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted'
    group=Group(name='QA second request',batch_id=1,leader_id=5,mentor_id=11,status='pending_mentor')
    db.session.add(group);db.session.flush()
    db.session.add(GroupMember(group_id=group.id,student_id=5,status='accepted'))
    topic=Topic(title='QA second pending',group_id=group.id,batch_id=1,mentor_id=11,status='pending')
    db.session.add(topic);db.session.commit();tid=topic.id
    assert mentor_count(11,1)==0
    expect(req(client(11),'POST','/api/topics/2/approve',json={'status':'faculty_pending'}),[200])
    assert mentor_count(11,1)==1
    expect(req(client(11),'POST',f'/api/topics/{tid}/approve',json={'status':'faculty_pending'}),[400,409])
    assert db.session.get(Topic,tid).status=='pending'
    expect(req(client(11),'POST','/api/topics/2/approve',json={'status':'rejected','reason':'QA unable to guide'}),[200])
    assert mentor_count(11,1)==0
    expect(req(client(11),'POST',f'/api/topics/{tid}/approve',json={'status':'faculty_pending'}),[200])
    assert mentor_count(11,1)==1


def directory_has_contextual_selection_links():
    from lxml import html
    for uid in (1,3,5):
        response=req(client(uid),'GET','/student/mentors');expect(response,[200])
        root=html.fromstring(response.data);links=root.xpath('//*[@data-directory-mentor-id]')
        assert len(links)==6
        if uid==1:
            assert all('d-none' in link.get('class','') for link in links)
        elif uid==3:
            assert any('change_topic_id=2' in link.get('href','') for link in links)
        else:
            assert all('change_topic_id' not in link.get('href','') for link in links)
        assert not root.xpath('//*[text()="Bạn đã hoàn tất đăng ký đề tài NCKH"]')
    response=req(client(3),'GET','/student/mentors')
    assert '0/5 nhóm' in response.get_data(as_text=True)


def revision_commits_and_rollbacks():
    before=current_revision()
    db.session.get(User,10).full_name='QA Changed lecturer';db.session.flush();db.session.commit()
    assert current_revision()>before
    before=current_revision()
    db.session.get(User,10).full_name='QA rolled back';db.session.flush();db.session.rollback()
    assert current_revision()==before
    Group.query.filter_by(id=2).update({'name':'QA bulk changed'});db.session.commit()
    assert current_revision()>before
    before=current_revision()
    assert req(client(1),'GET','/api/notifications/sync').json['portal_revision']==before
    expect(req(client(1),'GET','/api/chat/1/messages'),[200])
    assert current_revision()==before
    expect(req(client(20),'POST','/api/chat/community/messages',json={'content':'QA independent chat polling'}),[201])
    assert current_revision()==before


def deleting_batch_resets_common_history_and_read_positions():
    db.session.add_all([ResearchCommunityMessage(sender_id=1,content='QA common history'),
        ResearchCommunityMessage(sender_id=20,content='QA faculty common history'),
        Message(sender_id=1,receiver_id=10,content='QA private history')])
    db.session.get(ResearchCommunityMember,1).last_read_message_id=42;db.session.commit()
    before=current_revision()
    expect(req(client(20),'DELETE','/api/batches/2'),[200])
    assert ResearchCommunityMessage.query.count()==0
    assert all(member.last_read_message_id==0 for member in ResearchCommunityMember.query)
    assert Message.query.filter_by(content='QA private history').count()==1
    assert Message.query.filter_by(group_id=1).count()==1
    assert current_revision()>before
    expect(req(client(20),'POST','/api/chat/community/messages',json={'content':'QA after reset'}),[201])
    assert req(client(1),'GET','/api/notifications/sync').json['chat_community']['unread_count']==1


def failed_batch_delete_restores_common_history():
    from unittest.mock import patch
    db.session.add(ResearchCommunityMessage(sender_id=1,content='QA retained history'))
    db.session.get(ResearchCommunityMember,1).last_read_message_id=42;db.session.commit()
    before=current_revision()
    with patch('business_rules.delete_topic_data',side_effect=RuntimeError('QA rollback')):
        expect(req(client(20),'DELETE','/api/batches/1'),[500])
    assert db.session.get(Batch,1)
    assert ResearchCommunityMessage.query.one().content=='QA retained history'
    assert db.session.get(ResearchCommunityMember,1).last_read_message_id==42
    assert current_revision()==before


def counter_migration_idempotent():
    from scripts.migrate_portal_revision import migrate_portal_revision
    before=current_revision()
    assert migrate_portal_revision(db.engine,True)['existing_records_unchanged']
    assert current_revision()==before


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (only_accepted_topics_count,pending_requests_do_not_reserve_places_but_acceptance_checks_capacity,
                   directory_has_contextual_selection_links,revision_commits_and_rollbacks,
                   deleting_batch_resets_common_history_and_read_positions,failed_batch_delete_restores_common_history,
                   counter_migration_idempotent):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str))
    raise SystemExit(bool(failures))
