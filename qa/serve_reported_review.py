"""Disposable browser fixtures for the reported issues; all mail blocked."""
from serve_browser_review import *
with app.app_context():
    db.session.get(User,10).full_name='TS. Trương Tiến Tùng'
    db.session.get(User,11).full_name='ThS. Lê Thị Thanh Thủy'
    db.session.get(User,13).full_name='ThS. Nguyễn Thùy Linh'
    db.session.get(Topic,2).status='faculty_pending'
    db.session.get(Topic,2).description='<p>QA topic description</p>'
    GroupMember.query.filter_by(group_id=2,student_id=4).one().status='accepted'
    db.session.commit()
    from audit_system import add_council,seed_published_report
    seed_published_report();add_council()
    db.session.add(Evaluation(council_id=1,topic_id=1,evaluator_id=11,rubric_id=1,score=7.5,criteria_scores='{"1":7.5}',comments='QA saved council comment'))
    db.session.commit()
    (QA/'review-students.csv').write_text('MSSV,Họ tên,Email,Chuyên ngành\nITBROWSER2027,QA Import Browser,browser-import@example.invalid,Công nghệ phần mềm\n',encoding='utf-8-sig')
    (QA/'review-analysis.csv').write_text('Nhom,Diem,Diem2,PhuongAn\nA,1,2,Dat\nA,2,4,Dat\nB,3,6,Dat\nB,4,8,ChuaDat\nB,5,10,ChuaDat\nC,6,12,ChuaDat\n',encoding='utf-8-sig')
if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
