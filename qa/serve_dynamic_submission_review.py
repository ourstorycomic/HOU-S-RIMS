"""Disposable campaign tab fixtures; all SMTP blocked and .env never loaded."""
import os
import json
os.environ['HOU_QA_DATABASE_NAME']='dynamic-submission-browser.sqlite.db'
from audit_runtime import *
from business_rules import now_local

app.config['UPLOAD_FOLDER']=str(QA/'dynamic-submission-uploads')
with app.app_context():
    from scripts.migrate_schema import migrate
    migrate(db.engine,db.metadata,apply=True); seed()
    at=now_local()
    for id,name,status,opens,deadline in [
        (101,'Thu sản phẩm nghiên cứu — vòng một','published',at-timedelta(days=1),at+timedelta(days=3)),
        (102,'Bổ sung dữ liệu khảo sát & mã nguồn — vòng hai','published',at-timedelta(hours=1),at+timedelta(days=5)),
        (103,'Đợt tuần sau chưa mở','published',at+timedelta(days=1),at+timedelta(days=5)),
        (104,'Nháp bí mật của Khoa','draft',at-timedelta(days=1),at+timedelta(days=5)),
        (105,'Đợt trước đã đóng','published',at-timedelta(days=4),at-timedelta(days=1)),
        (106,'Đợt đã lưu trữ','archived',at-timedelta(days=5),at-timedelta(days=2))]:
        requirements=[dict(key='main',label='Sản phẩm nghiên cứu',required=True,extensions=['pdf'],max_mb=5)]
        if id==101:requirements.append(dict(key='data',label='Ghi chú dữ liệu',required=False,extensions=['txt'],max_mb=1))
        round=SubmissionRound(id=id,name=name,batch_id=1,report_type='progress',faculty='Khoa Công nghệ thông tin',created_by_id=20,
            description='<p>Thông báo do Khoa triển khai.</p>',content_requirements='Nộp đúng hồ sơ theo yêu cầu đợt.',contact='qa@example.invalid',
            opens_at=opens,deadline=deadline,publication_at=at-timedelta(days=6) if status!='draft' else None,
            status=status,file_requirements_json=json.dumps(requirements,ensure_ascii=False))
        db.session.add(round);db.session.flush();db.session.add(SubmissionRoundTarget(round_id=id,topic_id=1))
    db.session.flush()
    for rid in (101,102,105,106):
        sub=Submission(topic_id=1,uploader_id=1,type='progress',file_url='/qa/example.pdf',file_name=f'History-{rid}.pdf',
            version=1,status='approved',faculty_status='approved')
        db.session.add(sub);db.session.flush();db.session.add(RoundSubmission(submission_id=sub.id,round_id=rid,topic_id=1,version=1,configuration_revision=1,requirements_snapshot_json='{}'))
    db.session.commit()
    (QA/'dynamic-submission-report.pdf').write_bytes(qa_pdf_bytes())
    (QA/'dynamic-submission-data.txt').write_text('QA optional dataset notes',encoding='utf-8')
if __name__=='__main__':app.run(host='127.0.0.1',port=5058,debug=False,use_reloader=False)
