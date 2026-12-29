"""Shared NCKH room: enrollment, permissions, read positions, uploads and migration."""
import os
os.environ['HOU_QA_DATABASE_NAME'] = 'research-community.sqlite.db'
from audit_system import *
from research_community import backfill, can_access
from scripts.migrate_research_community import migrate_research_community
from sqlalchemy import func

ROOM = '/api/chat/community'


def send(uid, text='QA shared message', **extra):
    response = req(client(uid), 'POST', ROOM+'/messages', json=dict(content=text, **extra))
    expect(response, [201])
    return response.json['data']


def enrollment_and_approval():
    backfill(); db.session.commit()
    assert {m.user_id for m in ResearchCommunityMember.query} == {1, 2, 10, 20, 21}
    assert not can_access(db.session.get(User, 3))
    topic = db.session.get(Topic, 2); topic.status = 'faculty_pending'
    GroupMember.query.filter_by(group_id=2, student_id=4).one().status = 'accepted'
    db.session.commit()
    response = req(client(20), 'POST', '/api/topics/2/faculty-approve', json={}); expect(response, [200])
    assert {m.user_id for m in ResearchCommunityMember.query} == {1, 2, 3, 4, 10, 11, 20, 21}
    expect(req(client(20), 'POST', '/api/topics/2/faculty-approve', json={}), [200])
    assert ResearchCommunityMember.query.count() == 8
    sent = send(3)
    for uid in (1, 2, 4, 10, 11, 20, 21):
        response = req(client(uid), 'GET', ROOM+'/messages'); expect(response, [200])
        assert response.json[0]['id'] == sent['id']
    assert Message.query.filter_by(group_id=1).one().content == 'QA private group content'


def no_premature_enrollment_and_rollback():
    from business_rules import synchronize_topic_decision
    topic = db.session.get(Topic, 2)
    synchronize_topic_decision(topic); db.session.commit()
    assert not db.session.get(ResearchCommunityMember, 3)
    topic.status = 'approved'; synchronize_topic_decision(topic)
    assert db.session.get(ResearchCommunityMember, 3)
    db.session.rollback()
    assert not db.session.get(ResearchCommunityMember, 3)
    assert not can_access(db.session.get(User, 3))


def denied_access():
    for uid in (None, 3, 4, 11):
        for path in ('/messages', '/media'):
            expect(req(client(uid), 'GET', ROOM+path), [401] if uid is None else [403])
        expect(req(client(uid), 'POST', ROOM+'/messages', json={'content':'unauthorized'}), [401] if uid is None else [403])
        expect(req(client(uid), 'POST', ROOM+'/upload', data={'file':(io.BytesIO(b'private'), 'test.txt')}), [401] if uid is None else [403])
    assert ResearchCommunityMessage.query.count() == 0
    expect(req(client(1), 'GET', '/faculty/chat'), [302, 403])
    expect(req(client(), 'GET', '/faculty/chat'), [302, 401])


def historical_approved_and_revocation():
    db.session.get(Batch, 1).status = 'completed'; db.session.commit()
    send(1)
    expect(req(client(10), 'GET', ROOM+'/messages'), [200])
    member = GroupMember.query.filter_by(group_id=1, student_id=2).one()
    member.status = 'declined'; db.session.commit()
    expect(req(client(2), 'GET', ROOM+'/messages'), [403])
    db.session.get(Topic, 1).status = 'rejected'; db.session.commit()
    expect(req(client(1), 'GET', ROOM+'/messages'), [403])
    expect(req(client(10), 'POST', ROOM+'/messages', json={'content':'no access'}), [403])
    assert req(client(1), 'GET', '/api/notifications/sync').json['chat_community'] is None
    expect(req(client(20), 'GET', ROOM+'/messages'), [200])


def unread_search_and_identity():
    message = send(20, 'Khoa informs everyone', sender_id=1)
    assert message['sender_id'] == 20 and message['sender_role'] == 'faculty'
    first = req(client(1), 'GET', '/api/notifications/sync').json
    assert first['chat_community']['unread_count'] == 1
    assert first['chat_unread_count'] == 1
    assert req(client(20), 'GET', '/api/notifications/sync').json['chat_community']['unread_count'] == 0
    expect(req(client(1), 'GET', ROOM+'/messages?search=informs'), [200])
    assert req(client(1), 'GET', '/api/notifications/sync').json['chat_community']['unread_count'] == 1
    expect(req(client(1), 'GET', ROOM+'/messages'), [200])
    assert req(client(1), 'GET', '/api/notifications/sync').json['chat_community']['unread_count'] == 0
    assert req(client(2), 'GET', '/api/notifications/sync').json['chat_community']['unread_count'] == 1
    send(1, 'Student reply')
    assert req(client(1), 'GET', '/api/notifications/sync').json['chat_community']['unread_count'] == 0
    assert req(client(20), 'GET', '/api/notifications/sync').json['chat_community']['unread_count'] == 1


def attachments_and_privacy():
    response = req(client(1), 'POST', ROOM+'/upload', data={'file':(io.BytesIO(b'QA shared document'), 'notes.txt')})
    expect(response, [200]); uploaded = response.json
    sent = send(1, '', message_type='file', file_url=uploaded['file_url'], file_name=uploaded['file_name'])
    assert sent['file_name'] == 'notes.txt'
    for uid in (1, 2, 10, 20):
        expect(req(client(uid), 'GET', uploaded['file_url']), [200])
    expect(req(client(3), 'GET', uploaded['file_url']), [403])
    expect(req(client(), 'GET', uploaded['file_url']), [401])
    media = req(client(2), 'GET', ROOM+'/media'); expect(media, [200])
    assert media.json['files'][0]['url'] == uploaded['file_url']
    # Eligibility for the shared room must not reveal someone else's private files.
    response = req(client(2), 'POST', '/api/chat/private/10/upload', data={'file':(io.BytesIO(b'QA private'), 'private.txt')})
    expect(response, [200]); private = response.json
    expect(req(client(2), 'POST', '/api/chat/private/10/messages', json=dict(content='', message_type='file', **private)), [201])
    expect(req(client(1), 'GET', private['file_url']), [403])
    db.session.get(Topic, 1).status = 'rejected'; db.session.commit()
    expect(req(client(1), 'GET', uploaded['file_url']), [403])


def validation_and_safety():
    for payload in ({}, {'content':''}, {'content':'a'*10001}, {'content':'x','message_type':'invitation'},
                    {'content':'x','file_url':'javascript:alert(1)'},
                    {'content':'x','file_url':'/static/uploads/chat/2_forged.pdf','message_type':'file'}):
        expect(req(client(1), 'POST', ROOM+'/messages', json=payload), [400, 422])
    send(1, '<b>Safe</b><img src=x onerror=alert(1)><script>alert(2)</script>')
    response = req(client(2), 'GET', ROOM+'/messages')
    assert 'onerror' not in response.json[0]['content'] and '<script' not in response.json[0]['content']
    expect(req(client(1), 'POST', ROOM+'/upload', data={'file':(io.BytesIO(b'not pdf'), 'fake.pdf')}), [400, 422])


def route_and_template():
    for uid, route in ((1,'/student/chat'), (10,'/lecturer/chat'), (20,'/faculty/chat'), (21,'/faculty/chat')):
        response = req(client(uid), 'GET', route); expect(response, [200])
        html = response.get_data(as_text=True)
        assert html.count('id="community-conversation"') == 1
        assert 'NCKH chung' in html
        if uid >= 20:
            assert '/faculty/chat' in html and 'Tin nhắn' in html


def migration_idempotent():
    before = {t.name:db.session.execute(db.select(func.count()).select_from(t)).scalar() for t in db.metadata.sorted_tables if t.name not in ('research_community_members','research_community_messages')}
    db.session.commit()
    ResearchCommunityMessage.__table__.drop(db.engine)
    ResearchCommunityMember.__table__.drop(db.engine)
    first = migrate_research_community(db.engine, apply=True)
    assert set(first['created_tables']) == {'research_community_members', 'research_community_messages'}
    assert first['enrolled'] == 5
    db.session.get(ResearchCommunityMember, 1).last_read_message_id = 42
    db.session.commit()
    second = migrate_research_community(db.engine, apply=True)
    assert second['enrolled'] == 0
    assert db.session.get(ResearchCommunityMember, 1).last_read_message_id == 42
    assert {m.user_id for m in ResearchCommunityMember.query} == {1,2,10,20,21}
    for table, count in before.items():
        assert db.session.execute(db.select(func.count()).select_from(db.metadata.tables[table])).scalar() == count


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        for fn in (enrollment_and_approval, no_premature_enrollment_and_rollback, denied_access,
                   historical_approved_and_revocation, unread_search_and_identity, attachments_and_privacy,
                   validation_and_safety, route_and_template, migration_idempotent):
            case(fn.__name__, fn)
    failures = [r for r in RESULTS if r['status'] != 'PASS']
    print(json.dumps(dict(checks=len(RESULTS), failures=failures), ensure_ascii=False, default=str))
    raise SystemExit(bool(failures))
