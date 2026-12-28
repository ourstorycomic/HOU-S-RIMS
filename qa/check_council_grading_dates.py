"""Council scoring and publication open on the Vietnamese meeting day only."""
import os
os.environ['HOU_QA_DATABASE_NAME']='council-grading-dates.sqlite.db'
from audit_system import *
from business_rules import now_local,council_grading_error
from lxml import html
from unittest.mock import patch


def future_grading_is_rejected_without_saving():
    add_council();council=db.session.get(Council,1);council.meeting_date=now_local().date()+timedelta(days=3);db.session.commit()
    for uid in (11,12,13):
        response=req(client(uid),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':8},'total_score':8})
        expect(response,[409]);assert response.json['code']=='COUNCIL_GRADING_NOT_OPEN'
    for uid in (20,21):expect(req(client(uid),'POST','/api/councils/1/topics/1/result',json={'defense_status':'passed'}),[409])
    assert Evaluation.query.count()==0 and db.session.get(Topic,1).defense_score is None
    response=req(client(11),'GET','/api/councils/1/topics/1/evaluations');expect(response,[200]);assert response.json['grading_open'] is False
    response=req(client(11),'GET','/lecturer/council');expect(response,[200]);tree=html.fromstring(response.data)
    assert tree.xpath('//button[@disabled and contains(text(),"Chấm điểm")]') or tree.xpath('//button[@disabled][i[contains(@class,"fa-pen-nib")]]')
    assert 'Chưa đến ngày chấm' in tree.text_content()


def missing_date_stays_locked_and_today_opens():
    add_council();council=db.session.get(Council,1);council.meeting_date=None;db.session.commit()
    response=req(client(11),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':8}});expect(response,[409])
    council.meeting_date=now_local().date();db.session.commit()
    for uid in (11,12,13):expect(req(client(uid),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':8}}),[200])
    expect(req(client(20),'POST','/api/councils/1/topics/1/result',json={'defense_status':'passed'}),[200])
    assert db.session.get(Topic,1).defense_score==8 and db.session.get(Topic,1).defense_status=='passed'


def midnight_is_checked_in_application_timezone():
    add_council();council=db.session.get(Council,1);council.meeting_date=datetime(2030,1,1).date();db.session.commit()
    with patch('business_rules.now_local',return_value=datetime(2029,12,31,23,59,59)):
        assert council_grading_error(council)
    with patch('business_rules.now_local',return_value=datetime(2030,1,1,0,0,0)):
        assert council_grading_error(council) is None


def rescheduling_locks_a_previously_open_form():
    add_council();expect(req(client(11),'GET','/api/councils/1/topics/1/evaluations'),[200])
    council=db.session.get(Council,1);council.meeting_date=now_local().date()+timedelta(days=1);db.session.commit()
    expect(req(client(11),'POST','/api/councils/1/topics/1/grade',json={'rubric_id':1,'criteria_scores':{'1':8}}),[409])
    assert not Evaluation.query.count()


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (future_grading_is_rejected_without_saving,missing_date_stays_locked_and_today_opens,midnight_is_checked_in_application_timezone,rescheduling_locks_a_previously_open_form):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
