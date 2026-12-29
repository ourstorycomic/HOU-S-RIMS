"""Disposable chat/calendar/report review server with exception diagnostics."""
from serve_browser_review import *
from flask import got_request_exception
import traceback
with app.app_context():
    from audit_system import add_council,seed_published_report
    from business_rules import now_local
    add_council()
    db.session.get(Council,1).meeting_date=now_local().date()+timedelta(days=3)
    second=db.session.get(Topic,2);second.mentor_id=10;second.status='approved'
    second.group.name='QA Nhóm B · hệ thống quản lý'
    first=db.session.get(Topic,1);first.group.name='QA Nhóm A · nghiên cứu dữ liệu'
    pending_round=seed_published_report(1,'slide')
    pending_round.name='QA Slide để duyệt trong popup'
    submission=Submission.query.join(RoundSubmission).filter(RoundSubmission.round_id==pending_round.id).one()
    submission.faculty_status='pending';submission.faculty_feedback=None
    submission.file_url='/qa/browser-report.pdf';submission.file_name='QA báo cáo tiến độ và phụ lục kiểm tra bố cục dài.pdf'
    submission.notes='<p>QA Nội dung thảo luận dài.</p>'*90
    submission.feedback='<p>QA Nhận xét GVHD dài.</p>'*90
    db.session.get(SubmissionRound,1).status='archived'
    for kind in ('summary','other'):
        round=seed_published_report(1,kind)
        item=Submission.query.join(RoundSubmission).filter(RoundSubmission.round_id==round.id).one()
        item.status='submitted' if kind=='summary' else 'approved'
        item.faculty_status='pending' if kind=='summary' else 'revision_required'
        item.faculty_feedback=None if kind=='summary' else '<p>QA Cần bổ sung hồ sơ.</p>'
    context_round=seed_published_report(1,'progress')
    context_round.name='QA progress context regression'
    context_sub=Submission.query.join(RoundSubmission).filter(RoundSubmission.round_id==context_round.id).one()
    context_sub.status='submitted';context_sub.faculty_status='pending'
    context_sub.file_name='QA progress context.pdf'
    second_round=seed_published_report(2,'outline')
    second_sub=Submission.query.join(RoundSubmission).filter(RoundSubmission.round_id==second_round.id).one()
    second_sub.uploader_id=3
    for uid in range(130,150):
        db.session.add(User(id=uid,username=f'qa{uid}',password_hash=PASSWORD_HASH,full_name=f'Pagination student {uid}',role='student',student_id=f'SV{uid:04d}',email=f'qa{uid}@example.test'))
    for number in range(55):db.session.add(Notification(user_id=10,content=f'QA calendar notification {number}'))
    db.session.commit()
    from zipfile import ZipFile,ZIP_STORED
    with ZipFile(QA/'workspace-template-large.docx','w',compression=ZIP_STORED) as archive:
        archive.writestr('[Content_Types].xml','<Types/>')
        archive.writestr('word/document.xml','<document/>')
        archive.writestr('word/media/qa.bin',b'q'*6*1024*1024)
def log_exception(sender,exception,**extra):
    with (QA/'workspace-browser-exceptions.log').open('a',encoding='utf-8') as stream:
        traceback.print_exception(exception,file=stream)
got_request_exception.connect(log_exception,app,weak=False)
if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
