"""Progress campaigns can repeat; only an opened final campaign advances the phase."""
import os
os.environ['HOU_QA_DATABASE_NAME']='reporting-stages.sqlite.db'
from check_submission_rounds import *
from research_progress import reporting_state
from lxml import html


def approve(rid,faculty=True):
    response=upload(rid);expect(response,[201]);sub=db.session.get(Submission,response.json['submission']['id'])
    sub.status='approved';sub.faculty_status='approved' if faculty else 'pending';db.session.commit();return sub


def repeated_progress_does_not_open_final():
    first=make(report_type='progress');approve(first)
    second=make(report_type='progress')
    state=reporting_state(db.session.get(Topic,1));assert state['stage']==3
    assert state['progress']['done']==1 and state['progress']['total']==2 and not state['final']['opened']
    approve(second,False);assert reporting_state(db.session.get(Topic,1))['progress']['done']==1
    sub=Submission.query.join(RoundSubmission).filter(RoundSubmission.round_id==second).one();sub.faculty_status='approved';db.session.commit()
    state=reporting_state(db.session.get(Topic,1));assert state['progress']['done']==2 and state['stage']==3
    response=client(10).get('/lecturer/progress');expect(response,[200]);tree=html.fromstring(response.data)
    assert 'Đã duyệt 2/2 đợt' in tree.text_content() and 'Chưa mở đợt tổng kết' in tree.text_content()
    track=tree.xpath('//div[contains(@style,"left: 50%") and contains(@style,"height: 4px")]')[0]
    assert '#e2e8f0' in track.get('style')


def only_a_final_opened_for_this_topic_advances():
    rid=make(report_type='progress');approve(rid)
    final=make(publish=False,report_type='final');topic=db.session.get(Topic,1)
    assert reporting_state(topic)['stage']==3
    expect(req(client(20),'POST',f'/api/submission-rounds/{final}/publish',json={}),[200])
    db.session.expire_all();assert reporting_state(topic)['stage']==4
    round=db.session.get(SubmissionRound,final);round.opens_at=now_local()+timedelta(days=1);db.session.commit()
    assert reporting_state(topic)['stage']==3


def rich_faculty_feedback_renders_without_visible_tags():
    rid=make(report_type='progress');sub=approve(rid)
    sub.faculty_feedback='[23:27 28/12/2026] <p>Hello <strong>group</strong></p><img src="x" onerror="alert(1)">';db.session.commit()
    response=client(10).get('/lecturer/progress');expect(response,[200]);tree=html.fromstring(response.data)
    assert tree.xpath('//p[contains(text(),"Hello")]/strong[text()="group"]')
    assert '<p>Hello' not in tree.text_content() and not tree.xpath('//*[@onerror]')


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (repeated_progress_does_not_open_final,only_a_final_opened_for_this_topic_advances,rich_faculty_feedback_renders_without_visible_tags):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
