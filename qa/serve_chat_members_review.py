"""Synthetic large-room participants; no real accounts or outgoing messages."""
import os
os.environ['HOU_QA_DATABASE_NAME'] = 'chat-members-browser.sqlite.db'
from audit_runtime import *
from research_community import backfill

with app.app_context():
    db.create_all(); seed()
    for uid in range(100, 120):
        user = User(id=uid, username=f'qa{uid}', full_name=f'Nguyễn Hà {uid}', role='student',
                    password_hash=PASSWORD_HASH, email=f'qa{uid}@example.invalid', faculty='CNTT')
        db.session.add(user); db.session.flush()
        group = Group(name=f'QA approved group {uid}', batch_id=1, leader_id=uid, mentor_id=10, status='approved')
        db.session.add(group); db.session.flush()
        db.session.add_all([GroupMember(group_id=group.id, student_id=uid, status='accepted'),
                           Topic(title=f'QA approved topic {uid}', group_id=group.id, batch_id=1, mentor_id=10, status='approved')])
    db.session.commit(); backfill(); db.session.commit()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5065, debug=False, use_reloader=False)
