"""Conversation participant lists and public profile links respect room membership."""
import os
os.environ['HOU_QA_DATABASE_NAME'] = 'chat-members.sqlite.db'
from audit_system import *


def community_roster_and_profiles():
    for uid in (1, 10, 20):
        response = req(client(uid), 'GET', '/api/chat/community/members'); expect(response, [200])
        rows = response.json
        assert {row['id'] for row in rows} == {1, 2, 10, 20, 21}
        assert len(rows) == 5
        for row in rows:
            assert set(row) == {'id', 'name', 'role', 'role_label', 'avatar_url', 'profile_url'}
            assert row['profile_url'] == f"/profile/{row['id']}"
            expect(req(client(uid), 'GET', row['profile_url']), [200])
        assert next(row for row in rows if row['id'] == 20)['role_label'] == 'Khoa'


def approval_revocation_and_unique_users():
    group = db.session.get(Group, 2)
    group.mentor_id = 10
    topic = db.session.get(Topic, 2); topic.mentor_id = 10; topic.status = 'approved'
    GroupMember.query.filter_by(group_id=2, student_id=4).one().status = 'accepted'
    from business_rules import synchronize_topic_decision
    synchronize_topic_decision(topic); db.session.commit()
    rows = req(client(1), 'GET', '/api/chat/community/members').json
    assert len(rows) == 7 and {row['id'] for row in rows} == {1, 2, 3, 4, 10, 20, 21}
    GroupMember.query.filter_by(group_id=1, student_id=2).one().status = 'declined'; db.session.commit()
    assert 2 not in {row['id'] for row in req(client(1), 'GET', '/api/chat/community/members').json}
    expect(req(client(2), 'GET', '/api/chat/community/members'), [403])


def group_roster():
    for uid in (1, 2, 10, 20):
        response = req(client(uid), 'GET', '/api/chat/1/members'); expect(response, [200])
        rows = response.json
        assert {row['id'] for row in rows} == {1, 2, 10}
        assert next(row for row in rows if row['id'] == 1)['role_label'] == 'Trưởng nhóm'
        assert next(row for row in rows if row['id'] == 10)['role_label'] == 'Giảng viên hướng dẫn'
    rows = req(client(11), 'GET', '/api/chat/2/members').json
    assert {row['id'] for row in rows} == {3, 11}  # Pending invitation is not a participant.
    expect(req(client(3), 'GET', '/api/chat/1/members'), [403])
    expect(req(client(20), 'GET', '/api/chat/999999/members'), [404])


def private_roster():
    for uid, target in ((1, 10), (10, 1), (20, 1)):
        response = req(client(uid), 'GET', f'/api/chat/private/{target}/members'); expect(response, [200])
        assert {row['id'] for row in response.json} == {uid, target}
    expect(req(client(1), 'GET', '/api/chat/private/999999/members'), [404])
    for route in ('/api/chat/community/members', '/api/chat/1/members', '/api/chat/private/10/members'):
        expect(req(client(), 'GET', route), [401])
    expect(req(client(3), 'GET', '/api/chat/community/members'), [403])


def roster_html_safe_and_shared_component():
    db.session.get(User, 2).full_name = '<img src=x onerror=alert(1)>'
    db.session.get(User, 2).avatar_url = 'uploads/avatars/qa-avatar.png'
    db.session.commit()
    row = next(row for row in req(client(1), 'GET', '/api/chat/community/members').json if row['id'] == 2)
    assert row['profile_url'] == '/profile/2'
    assert row['avatar_url'] == '/static/uploads/avatars/qa-avatar.png'
    for uid, route in ((1, '/student/chat'), (10, '/lecturer/chat'), (20, '/faculty/chat')):
        response = req(client(uid), 'GET', route); expect(response, [200])
        html = response.get_data(as_text=True)
        assert html.count('id="sidebar-member-list"') == 1
        assert html.count('id="sidebar-member-search"') == 1


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        for fn in (community_roster_and_profiles, approval_revocation_and_unique_users, group_roster,
                   private_roster, roster_html_safe_and_shared_component):
            case(fn.__name__, fn)
    failures = [row for row in RESULTS if row['status'] != 'PASS']
    print(json.dumps(dict(checks=len(RESULTS), failures=failures), ensure_ascii=False, default=str))
    raise SystemExit(bool(failures))
