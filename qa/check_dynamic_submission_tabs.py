"""Only faculty-opened campaigns become submission tabs; history is scoped by campaign."""
import os
os.environ['HOU_QA_DATABASE_NAME'] = 'dynamic-submission-tabs.sqlite.db'
from check_submission_rounds import *
from lxml import html


def issued_names_and_same_type():
    first=make(name='Thu sản phẩm thử nghiệm — vòng 1')
    second=make(name='Kiểm tra dữ liệu khảo sát — vòng 2')
    draft=make(publish=False,name='Nháp riêng của Khoa')
    rows=client(1).get('/api/submission-rounds?topic_id=1').json['rounds']
    assert {row['id'] for row in rows}=={first,second}
    assert all(row['accepting_submissions'] for row in rows)
    assert {row['name'] for row in rows}=={'Thu sản phẩm thử nghiệm — vòng 1','Kiểm tra dữ liệu khảo sát — vòng 2'}
    expect(req(client(20),'PUT',f'/api/submission-rounds/{second}',json=dict(name='Tên đợt mới từ Khoa',reason='Cập nhật tên đợt triển khai.')),[200])
    assert next(row for row in client(1).get('/api/submission-rounds?topic_id=1').json['rounds'] if row['id']==second)['name']=='Tên đợt mới từ Khoa'
    assert all(row['report_type']=='progress' for row in rows)


def time_and_lifecycle_visibility():
    at=now_local()
    opened=make()
    upcoming=make(opens_at=(at+timedelta(days=1)).isoformat(),deadline=(at+timedelta(days=3)).isoformat())
    closed=make(); db.session.get(SubmissionRound,closed).deadline=at-timedelta(minutes=5)
    archived=make(); db.session.get(SubmissionRound,archived).status='archived'
    cancelled=make(); db.session.get(SubmissionRound,cancelled).status='cancelled'
    db.session.commit()
    rows={row['id']:row for row in client(1).get('/api/submission-rounds?topic_id=1').json['rounds']}
    assert rows[opened]['accepting_submissions']
    for id in (upcoming,closed,archived,cancelled): assert not rows[id]['accepting_submissions']
    target=SubmissionRoundTarget.query.filter_by(round_id=closed,topic_id=1).one()
    target.extension_deadline=at+timedelta(days=1); db.session.commit()
    rows={row['id']:row for row in client(1).get('/api/submission-rounds?topic_id=1').json['rounds']}
    assert rows[closed]['accepting_submissions'] and rows[closed]['state']=='open'
    target.extension_deadline=None;db.session.get(SubmissionRound,closed).allow_late=True;db.session.commit()
    row=next(row for row in client(1).get('/api/submission-rounds?topic_id=1').json['rounds'] if row['id']==closed)
    assert row['accepting_submissions'] and row['state']=='closed'


def same_type_history_is_separate():
    first=make(name='Đợt thứ nhất');second=make(name='Đợt thứ hai')
    a=upload(first,file=(io.BytesIO(qa_pdf_bytes()),'First.pdf'));expect(a,[201])
    b=upload(second,file=(io.BytesIO(qa_pdf_bytes()),'Second.pdf'));expect(b,[201])
    for id,name in ((first,'First.pdf'),(second,'Second.pdf')):
        response=req(client(1),'GET',f'/api/submissions/topic/1?round_id={id}&page=1&per_page=6');expect(response,[200])
        assert response.json['total']==1 and response.json['submissions'][0]['file_name']==name
        assert response.json['submissions'][0]['round_id']==id
    db.session.get(SubmissionRound,first).status='archived';db.session.commit()
    assert next(row for row in client(1).get('/api/submission-rounds?topic_id=1').json['rounds'] if row['id']==first)['latest_submission_id']==a.json['submission']['id']
    expect(req(client(3),'GET',f'/api/submissions/topic/1?round_id={first}&page=1'),[403])


def empty_page_has_no_hardcoded_tabs():
    page=req(client(1),'GET','/student/submit');expect(page,[200]);tree=html.fromstring(page.data)
    assert tree.xpath('//*[@id="submission-type-tabs" and not(button)]')
    assert tree.xpath('//*[@id="submission-round-compose" and @hidden]')
    assert tree.xpath('//*[@id="submission-file-input" and @disabled]')
    assert tree.xpath('//*[@id="submission-history-round"]')
    assert not any(f'tab-btn-{kind}' in page.text for kind in ('outline','progress','final','summary','other','slide'))
    expect(req(client(1),'GET','/api/submission-rounds?topic_id=1'),[200])
    assert client(1).get('/api/submission-rounds?topic_id=1').json['rounds']==[]


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (issued_names_and_same_type,time_and_lifecycle_visibility,same_type_history_is_separate,empty_page_has_no_hardcoded_tabs):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
