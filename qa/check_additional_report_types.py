"""Summary and custom requests must be issued by faculty before a student can submit."""
import os
os.environ['HOU_QA_DATABASE_NAME']='additional-report-types.sqlite.db'
from check_submission_rounds import *
from research_progress import reporting_state


def faculty_controls_summary_and_other_requests():
    for kind,title in (('summary','QA Báo cáo tóm tắt'),('other','QA Nộp bộ mã nguồn và dữ liệu')):
        expect(req(client(1),'POST','/api/submissions/upload',data=dict(topic_id='1',type=kind,file=(io.BytesIO(qa_pdf_bytes()),'report.pdf'))),[409])
        rid=make(publish=False,report_type=kind,name=title,topic_ids=[1])
        expect(upload(rid,kind=kind),[400,409])
        expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
        response=upload(rid,kind=kind);expect(response,[201]);assert response.json['submission']['type']==kind
        assert db.session.get(SubmissionRound,rid).name==title
    assert reporting_state(db.session.get(Topic,1))['stage']==1


def both_types_appear_in_faculty_and_student_controls():
    response=req(client(20),'GET','/api/submission-rounds/options');expect(response,[200])
    assert response.json['types']['summary']=='Báo cáo tóm tắt' and 'other' in response.json['types']
    response=req(client(20),'GET','/faculty/report-rounds');expect(response,[200])
    assert 'value="summary"' in response.text and 'value="other"' in response.text
    response=req(client(1),'GET','/student/submit');expect(response,[200])
    from lxml import html
    tree=html.fromstring(response.data)
    assert tree.xpath('//*[@id="submission-type-tabs" and not(button)]')
    assert 'tab-btn-summary' not in response.text and 'tab-btn-other' not in response.text


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (faculty_controls_summary_and_other_requests,both_types_appear_in_faculty_and_student_controls):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
