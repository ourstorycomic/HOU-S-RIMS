"""Council cancellation, daily capacity and report workspaces use synthetic records only."""
import os
os.environ['HOU_QA_DATABASE_NAME']='council-workspace-integrity.sqlite.db'
from check_submission_rounds import *
from lxml import html
from faculty_report_reviews import workbench


def reviewed_report(kind, name=None):
    rid=make(report_type=kind, **({'name':name} if name else {}))
    response=upload(rid,kind=kind);expect(response,[201]);sid=response.json['submission']['id']
    expect(req(client(10),'POST',f'/api/submissions/{sid}/review',json={'status':'approved'}),[200])
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json={
        'faculty_status':'approved','faculty_feedback':'<p>QA faculty approval</p>'}),[200])
    return rid,sid


def grading_reloads_changed_rubric():
    add_council()
    base = '/api/councils/1/topics/1'
    def criteria(maxima):
        return [dict(id=i, name=f'QA {i}', max_score=score) for i, score in enumerate(maxima, 1)]

    original = criteria([2.3, 2.4, 2.8, 1.7, 0.8])
    revised = criteria([3, 1.7, 2.8, 1.7, 0.8])
    for version in (original, revised):
        expect(req(client(20), 'PUT', '/api/rubrics', json=dict(
            id=1, name='QA rubric', total_score=10, criteria_json=version)), [200])
        active = req(client(11), 'GET', base + '/evaluations').json['active_rubric']
        if version == original:
            draft = active['criteria']
    scores = {'1':2, '2':2, '3':2, '4':1.5, '5':0.8}
    payload = dict(rubric_id=1, criteria_scores=scores, total_score=8.3)
    changed = req(client(11), 'POST', base + '/grade', json=dict(payload, expected_criteria=draft))
    expect(changed, [409])
    assert changed.json['criteria'] == active['criteria'] and not Evaluation.query.count()
    invalid = req(client(11), 'POST', base + '/grade', json=payload)
    expect(invalid, [400])
    assert 'Tiêu chí 2' in invalid.json['error']
    scores['2'] = 1.7
    saved = req(client(11), 'POST', base + '/grade', json=dict(
        payload, expected_criteria=active['criteria'], total_score=8))
    expect(saved, [200])
    assert saved.json['score'] == 8


def council_publication():
    add_council()
    second = db.session.get(Topic, 2)
    second.status = 'approved'
    second.mentor_id = 10
    second.council_id = 1
    db.session.get(Group, 2).mentor_id = 10
    db.session.commit()
    seed_published_report(2)
    endpoint = '/api/councils/1/publish-results'
    payload = {'scores': {'1': 6, '2': 0}}

    def grade(uid, tid, score):
        expect(req(client(uid), 'POST', f'/api/councils/1/topics/{tid}/grade',
                   json={'rubric_id':1, 'criteria_scores':{'1':score}}), [200])

    grade(11, 1, 4)
    grade(12, 1, 8)
    details = '/api/councils/1/topics/1/evaluations'
    data = req(client(11), 'GET', details).json
    assert data['average'] == 6 and len(data['evaluations']) == 2 and len(data['waiting']) == 1
    for uid in (1, 10):
        expect(req(client(uid), 'GET', details), [403])
    grade(13, 1, 6)
    expect(req(client(11), 'POST', endpoint, json=payload), [403])
    expect(req(client(20), 'POST', endpoint, json=payload), [409])
    assert db.session.get(Topic, 1).defense_status == 'pending'
    for uid in (11, 12, 13):
        grade(uid, 2, 0)
    page = req(client(20), 'GET', '/faculty/council')
    expect(page, [200])
    assert '6.00/10' in page.text and '0.00/10' in page.text
    assert html.fromstring(page.data).xpath('//button[@data-publish-council="1" and not(@disabled)]')
    expect(req(client(20), 'POST', endpoint, json={'scores':{'1':7, '2':0}}), [409])
    published = req(client(20), 'POST', endpoint, json=payload)
    expect(published, [200])
    assert published.json['published'] == 2
    assert req(client(20), 'POST', endpoint, json=payload).json['published'] == 0
    assert db.session.get(Topic, 1).defense_status == 'passed'
    assert db.session.get(Topic, 2).defense_status == 'failed'
    notices = Notification.query.filter(Notification.content.contains('Điểm trung bình')).all()
    assert sorted(n.user_id for n in notices) == [1, 2, 3, 10, 10]
    assert all('6.00/10' in n.content for n in notices if n.user_id in (1, 2))
    assert all('0.00/10' in n.content for n in notices if n.user_id == 3)


def report_snapshot():
    db.session.expire_all()
    return {
        'submissions':[tuple(getattr(row,col.name) for col in Submission.__table__.columns)
                       for row in Submission.query.order_by(Submission.id).all()],
        'links':[tuple(getattr(row,col.name) for col in RoundSubmission.__table__.columns)
                 for row in RoundSubmission.query.order_by(RoundSubmission.submission_id).all()],
        'files':[tuple(getattr(row,col.name) for col in SubmissionFile.__table__.columns)
                 for row in SubmissionFile.query.order_by(SubmissionFile.id).all()],
        'reviews':[(row.id,row.details_json) for row in AuditEvent.query.filter_by(action='faculty_review').order_by(AuditEvent.id).all()]
    }


def cancellation_preserves_all_documents_and_readiness():
    reports=[reviewed_report(kind) for kind in ('outline','progress','progress','final','slide','summary','other')]
    snapshot=report_snapshot()
    created=req(client(20),'POST','/api/councils',json=council_payload());expect(created,[201]);cid=created.json['id']
    expect(req(client(20),'DELETE',f'/api/councils/{cid}'),[200])
    assert snapshot==report_snapshot(), 'Cancellation must not mutate any file, decision, version or link'
    topic=db.session.get(Topic,1)
    assert topic.council_id is None and topic.council_report_readiness()['eligible']
    assert topic.council_report_readiness()['round_count']==7
    for rid,sid in reports:
        expect(req(client(20),'GET',f'/api/submissions/download/{sid}'),[200])
        row=workbench(db.session.get(User,20),f'round:{rid}',1)
        assert row['counts']['approved']==1 and row['history'][0]['submission_id']==sid
    # Recreating consumes the same versions, with no resubmission or reapproval.
    recreated=req(client(20),'POST','/api/councils',json=council_payload(name='QA recreated council'));expect(recreated,[201])
    assert snapshot==report_snapshot()
    assert db.session.get(Topic,1).council_id==recreated.json['id']


def edit_preserves_selected_topics_and_documents():
    reviewed_report('slide');snapshot=report_snapshot()
    created=req(client(20),'POST','/api/councils',json=council_payload());expect(created,[201]);cid=created.json['id']
    changed=req(client(20),'PUT',f'/api/councils/{cid}',json=council_payload(name='QA updated council',meeting_time='15:00'));expect(changed,[200])
    db.session.expire_all()
    assert db.session.get(Topic,1).council_id==cid and [t.id for t in db.session.get(Council,cid).topics]==[1]
    assert snapshot==report_snapshot()
    expect(req(client(20),'DELETE',f'/api/councils/{cid}'),[200]);assert snapshot==report_snapshot()
    expect(req(client(20),'POST','/api/councils',json=council_payload()),[201])


def daily_conflict_manual_create_and_edit():
    seed_published_report();first=req(client(20),'POST','/api/councils',json=council_payload());expect(first,[201])
    db.session.get(Topic,2).status='approved';db.session.commit();seed_published_report(2)
    day=council_payload()['meeting_date']
    second=dict(topics=[2],president=[12],secretary=[14],members=[15],meeting_time='16:30',location='QA102')
    before=Council.query.count(),Notification.query.count(),len(MAIL)
    conflict=req(client(20),'POST','/api/councils',json=council_payload(**second));expect(conflict,[400])
    assert 'một hội đồng trong ngày' in conflict.json['error']
    assert before==(Council.query.count(),Notification.query.count(),len(MAIL))
    tomorrow=(datetime.strptime(day,'%Y-%m-%d')+timedelta(days=1)).strftime('%Y-%m-%d')
    created=req(client(20),'POST','/api/councils',json=council_payload(**second,meeting_date=tomorrow));expect(created,[201]);cid=created.json['id']
    expect(req(client(20),'PUT',f'/api/councils/{cid}',json={'meeting_date':day,'meeting_time':'18:00'}),[400])
    db.session.expire_all();assert db.session.get(Council,cid).meeting_date.isoformat()==tomorrow
    assert db.session.get(Topic,2).council_id==cid


def daily_conflict_across_batches():
    seed_published_report();expect(req(client(20),'POST','/api/councils',json=council_payload()),[201])
    batch=Batch(name='QA another active batch',academic_year='2099-2100',status='active');db.session.add(batch);db.session.flush()
    db.session.get(Topic,2).batch_id=batch.id;db.session.get(Topic,2).status='approved';db.session.commit();seed_published_report(2)
    expect(req(client(20),'POST','/api/councils',json=council_payload(batch_id=batch.id,topics=[2],
        president=[12],secretary=[14],members=[15],meeting_time='17:00',location='QA other room')),[400])


def automatic_plan_excludes_the_entire_day():
    seed_published_report();first=req(client(20),'POST','/api/councils',json=council_payload());expect(first,[201])
    db.session.get(Topic,2).status='approved';db.session.commit();seed_published_report(2)
    for time in ('09:00','16:00'):
        response=req(client(20),'POST','/api/councils/auto-group-topics',json=dict(batch_id=1,
            meeting_date=council_payload()['meeting_date'],meeting_time=time));expect(response,[200])
        plan=response.json['councils'][0]
        assert not {plan['president']['id'],plan['secretary']['id'],plan['members'][0]['id']} & {11,12,13}
    expect(req(client(20),'POST','/api/councils/auto-group-topics',json=dict(batch_id=1,
        meeting_date=council_payload()['meeting_date'],meeting_time='16:00',apply=True)),[201])
    assert Council.query.count()==2


def historical_conflicts_are_visible_without_changing_appointments():
    seed_published_report();response=req(client(20),'POST','/api/councils',json=council_payload());expect(response,[201])
    first=db.session.get(Council,response.json['id'])
    legacy=Council(name='QA historical overlap',batch_id=1,meeting_date=first.meeting_date,meeting_time=first.meeting_time)
    db.session.add(legacy);db.session.flush();db.session.add(CouncilMember(council_id=legacy.id,mentor_id=12,role='president'));db.session.commit()
    before=[(row.id,row.meeting_date,row.meeting_time) for row in Council.query.order_by(Council.id).all()]
    for uid,route in ((20,'/faculty/council'),(12,'/lecturer/council')):
        response=req(client(uid),'GET',route);expect(response,[200]);tree=html.fromstring(response.data)
        warnings=tree.xpath('//*[@data-council-conflict]')
        assert len(warnings)==2 and all('QA lecturer 12' in node.text_content() for node in warnings)
    assert before==[(row.id,row.meeting_date,row.meeting_time) for row in Council.query.order_by(Council.id).all()]


def reviewed_latest_version_can_receive_an_additional_note():
    rid,sid=reviewed_report('slide')
    view=workbench(db.session.get(User,20),f'round:{rid}',1)
    assert not view['pending'] and [row['id'] for row in view['editable']]==[sid]
    assert view['history'][0]['can_edit']
    row=view['editable'][0]
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json=dict(faculty_status='approved',
        faculty_feedback='<p>QA additional note</p>',review_token=row['review_token'])),[200])
    refreshed=workbench(db.session.get(User,20),f'round:{rid}',1)
    assert len(refreshed['history'])==2 and 'additional note' in refreshed['history'][0]['feedback_html']
    assert sum(row['can_edit'] for row in refreshed['history'])==1
    assert 'additional note' not in refreshed['history'][1]['feedback_html']
    expect(req(client(20),'POST',f'/api/submissions/{sid}/faculty-review',json=dict(faculty_status='approved',
        faculty_feedback='stale change',review_token=row['review_token'])),[409])
    assert len(workbench(db.session.get(User,20),f'round:{rid}',1)['history'])==2


def closed_campaigns_and_old_versions_stay_read_only():
    rid,sid=reviewed_report('progress')
    next_sub=upload(rid);expect(next_sub,[201])
    view=workbench(db.session.get(User,20),f'round:{rid}',1)
    assert not view['editable'] and not view['history'][0]['can_edit']
    new_id=next_sub.json['submission']['id']
    expect(req(client(10),'POST',f'/api/submissions/{new_id}/review',json={'status':'approved'}),[200])
    expect(req(client(20),'POST',f'/api/submissions/{new_id}/faculty-review',json={'faculty_status':'approved'}),[200])
    round=db.session.get(SubmissionRound,rid);round.status='archived';db.session.commit()
    view=workbench(db.session.get(User,20),f'round:{rid}',1)
    assert not view['editable'] and all(not row['can_edit'] for row in view['history'])


def dashboard_counts_unknown_departments_without_hiding_data():
    topic=db.session.get(Topic,2);topic.status='approved';db.session.commit()
    response=req(client(20),'GET','/faculty/dashboard');expect(response,[200]);tree=html.fromstring(response.data)
    bars=tree.xpath('//*[@data-department-chart]/*[@data-count]')
    assert sum(int(node.get('data-count')) for node in bars)==2
    assert 'Chưa có đủ dữ liệu' not in tree.text_content()
    # Departments and research directions remain independent.
    settings=db.session.get(UserSettings,10)
    if not settings:settings=UserSettings(user_id=10,values_json='{}');db.session.add(settings)
    settings.values_json=json.dumps({'department':'Hệ thống thông tin','research_interests':['AI']});db.session.commit()
    response=req(client(20),'GET','/faculty/dashboard');tree=html.fromstring(response.data)
    assert tree.xpath('//*[@data-department="Hệ thống thông tin" and @data-count="1"]')


def progress_separates_groups_and_reuses_the_existing_page():
    topic=db.session.get(Topic,2);topic.mentor_id=10;topic.status='approved';db.session.commit()
    response=req(client(10),'GET','/lecturer/progress');expect(response,[200]);tree=html.fromstring(response.data)
    groups=tree.xpath('//details[contains(@class,"mentored-group")]')
    assert len(groups)==2 and len(tree.xpath('//*[@id="mentored-group-choice"]/option'))==3
    assert tree.xpath('//*[@id="mentored-group-choice"]/option[1]/@value')==['']
    assert not tree.xpath('//details[contains(@class,"mentored-group") and @open]')
    assert tree.xpath('//script[contains(@src,"/assets/js/lecturer_progress.js?v=")]')
    for group in groups:
        summary=group.find('summary').text_content()
        assert db.session.get(Topic,int(group.get('id').split('-')[-1])).group.name in summary
        assert 'Trưởng nhóm:' in summary


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (council_publication,grading_reloads_changed_rubric,cancellation_preserves_all_documents_and_readiness,edit_preserves_selected_topics_and_documents,
                   daily_conflict_manual_create_and_edit,daily_conflict_across_batches,automatic_plan_excludes_the_entire_day,
                   historical_conflicts_are_visible_without_changing_appointments,
                   reviewed_latest_version_can_receive_an_additional_note,closed_campaigns_and_old_versions_stay_read_only,
                   dashboard_counts_unknown_departments_without_hiding_data,progress_separates_groups_and_reuses_the_existing_page):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
