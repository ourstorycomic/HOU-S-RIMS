"""Many-topic report fixtures; synthetic SQLite accounts and SMTP disabled."""
from serve_workspace_review import *

with app.app_context():
    for number in range(3,13):
        student=User(username=f'compact_student_{number}',password_hash=PASSWORD_HASH,
            full_name=f'QA compact student {number}',role='student',faculty='CNTT',
            student_id=f'COMPACT{number:04}',email=f'compact{number}@example.invalid')
        db.session.add(student);db.session.flush()
        group=Group(name=f'QA compact group {number}',batch_id=1,leader_id=student.id,
            mentor_id=10,status='approved')
        db.session.add(group);db.session.flush()
        db.session.add(GroupMember(group_id=group.id,student_id=student.id,status='accepted'))
        topic=Topic(title=f'QA compact topic {number}',batch_id=1,group_id=group.id,
            mentor_id=10,status='approved',field='AI')
        db.session.add(topic);db.session.commit()
        for kind in ('outline','progress','final'):
            report_round=seed_published_report(topic.id,kind)
            submission=Submission.query.join(RoundSubmission).filter(
                RoundSubmission.round_id==report_round.id).one()
            submission.uploader_id=student.id;db.session.commit()

if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
