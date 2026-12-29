"""Faculty decisions stay distinct from round lifecycle; profile links open the selected lecturer."""
import os
os.environ['HOU_QA_DATABASE_NAME']='faculty-topics-profiles.sqlite.db'
from check_faculty_report_reviews import *
from faculty_report_reviews import topic_entries
from lxml import html


def archived_approved_reports_keep_their_decision():
    rid=make();sid=mentor_ready(rid);decide(bench(f'round:{rid}')['pending'][0])
    round=db.session.get(SubmissionRound,rid);round.status='archived';db.session.commit()
    entry=next(entry for entry in topic_entries(db.session.get(Topic,1)) if entry['round_id']==rid)
    assert entry['review_state']=='approved' and entry['review_label']=='Khoa đã duyệt' and entry['read_only']
    response=req(client(20),'GET','/faculty/topics');expect(response,[200]);tree=html.fromstring(response.data)
    button=tree.xpath(f'//*[@data-faculty-review-key="round:{rid}"]')[0]
    assert 'Khoa đã duyệt' in button.text_content() and 'Đợt đã lưu trữ' in button.text_content()
    assert button.xpath('.//*[@data-faculty-review-badge]')[0].text_content().strip()=='Khoa đã duyệt'
    round.status='deleted_archived';db.session.commit()
    entry=next(entry for entry in topic_entries(db.session.get(Topic,1)) if entry['round_id']==rid)
    assert entry['review_state']=='approved' and entry['lifecycle_label']=='Đợt đã xóa'


def pending_mentor_and_faculty_reports_are_distinct():
    baseline=sum(entry['review_state']=='approved' for entry in topic_entries(db.session.get(Topic,1)))
    a=make(name='QA Chờ GVHD');upload(a)
    b=make(name='QA Chờ Khoa');mentor_ready(b)
    entries={entry['round_id']:entry for entry in topic_entries(db.session.get(Topic,1))}
    assert entries[a]['review_state']=='awaiting_mentor' and entries[a]['review_label']=='Chờ GVHD duyệt'
    assert entries[b]['review_state']=='awaiting_faculty' and entries[b]['review_label']=='Chờ Khoa duyệt'
    response=req(client(20),'GET','/faculty/topics');tree=html.fromstring(response.data)
    row=tree.xpath('//*[@data-faculty-topic-row="1"]')[0]
    assert row.xpath('.//*[@data-faculty-summary="awaiting_faculty"]')[0].text=='1'
    assert row.xpath('.//*[@data-faculty-summary="approved"]')[0].text==str(baseline)


def latest_revision_replaces_the_previous_approved_badge():
    baseline=sum(entry['review_state']=='approved' for entry in topic_entries(db.session.get(Topic,1)))
    rid=make();mentor_ready(rid);decide(bench(f'round:{rid}')['pending'][0])
    sid=mentor_ready(rid);decide(bench(f'round:{rid}')['pending'][0],decision='revision_required',feedback='QA Sửa lại số liệu')
    entry=next(entry for entry in topic_entries(db.session.get(Topic,1)) if entry['round_id']==rid)
    assert entry['sub_id']==sid and entry['version']==2
    assert entry['review_state']=='revision_required' and entry['review_label']=='Cần chỉnh sửa'
    row=html.fromstring(req(client(20),'GET','/faculty/topics').data).xpath('//*[@data-faculty-topic-row="1"]')[0]
    assert row.xpath('.//*[@data-faculty-summary="approved"]')[0].text==str(baseline)
    assert row.xpath('.//*[@data-faculty-summary="revision_required"]')[0].text=='1'


def additional_types_retain_their_actual_labels():
    for kind in ('summary','other'):
        rid=make(report_type=kind);mentor_ready(rid,kind=kind)
    response=req(client(20),'GET','/faculty/topics');expect(response,[200]);tree=html.fromstring(response.data)
    names=[node.text_content() for node in tree.xpath('//*[contains(@class,"faculty-report-document")]/strong')]
    assert 'Báo cáo tóm tắt' in names and 'Hồ sơ khác' in names


def faculty_links_reach_each_selected_lecturer_profile():
    staff=client(20);response=req(staff,'GET','/faculty/lecturers');expect(response,[200]);tree=html.fromstring(response.data)
    for uid in (10,11):
        links=tree.xpath(f'//*[@data-lecturer-profile="{uid}" or @data-lecturer-profile-button="{uid}"]/@href')
        assert links and set(links)=={f'/profile/{uid}'}
        profile=req(staff,'GET',links[0]);expect(profile,[200]);profile_tree=html.fromstring(profile.data)
        assert profile_tree.xpath('//title')[0].text=='Portfolio · '+db.session.get(User,uid).full_name
        assert profile_tree.xpath('//*[@id="view-s-profile"]')
        assert profile_tree.xpath('//*[@data-mentor-projects]')
        assert 'function current_academic_year' not in profile_tree.text_content()
        assert '2026-2027' in profile_tree.text_content()
    topics=html.fromstring(req(staff,'GET','/faculty/topics').data)
    assert topics.xpath('//a[contains(@class,"faculty-mentor-profile") and @href="/profile/10"]')


def report_lists_start_collapsed_with_independent_topic_controls():
    second=db.session.get(Topic,2);second.status='approved';db.session.commit()
    tree=html.fromstring(req(client(20),'GET','/faculty/topics').data)
    empty=tree.xpath('//*[@data-faculty-topic-row="2"]')[0]
    assert 'Chưa nộp báo cáo' in empty.text_content()
    assert not empty.xpath('.//details[contains(@class,"faculty-topic-reports")]')
    assert not empty.xpath('.//*[@data-faculty-report-attention]')
    db.session.add(Submission(topic_id=2,uploader_id=3,type='outline',file_url='/qa/example.pdf',
        file_name='QA second topic outline.pdf',version=1,status='approved',faculty_status='approved'))
    db.session.commit()
    tree=html.fromstring(req(client(20),'GET','/faculty/topics').data)
    panels=tree.xpath('//details[contains(@class,"faculty-topic-reports")]')
    assert {panel.get('id') for panel in panels}=={'faculty-topic-reports-1','faculty-topic-reports-2'}
    assert all('open' not in panel.attrib and panel.find('summary') is not None for panel in panels)
    for panel in panels:
        topic_id=panel.get('id').rsplit('-',1)[1]
        buttons=panel.xpath('.//*[@data-faculty-review-key]')
        assert buttons and all(button.get('data-faculty-topic')==topic_id for button in buttons)
        assert f'Xem {len(buttons)} hồ sơ' in panel.find('summary').text_content()
        row=panel.getparent().getparent()
        assert row.xpath('.//*[@data-faculty-summary and not(ancestor::details)]')
        assert row.xpath('.//*[contains(@class,"faculty-topic-actions")]')


def pending_report_notices_count_only_faculty_work_for_each_topic():
    first=make(name='QA Faculty waiting A');mentor_ready(first)
    second=make(name='QA Faculty waiting B');mentor_ready(second)
    waiting_mentor=make(name='QA Still waiting for mentor');expect(upload(waiting_mentor),[201])
    other=db.session.get(Topic,2);other.status='approved'
    db.session.add(Submission(topic_id=2,uploader_id=3,type='outline',file_url='/qa/example.pdf',
        file_name='QA other approved report.pdf',version=1,status='approved',faculty_status='approved'))
    db.session.commit()

    def notice_for(topic_id):
        response=req(client(20),'GET','/faculty/topics');expect(response,[200])
        row=html.fromstring(response.data).xpath(f'//*[@data-faculty-topic-row="{topic_id}"]')[0]
        notices=row.xpath('.//*[@data-faculty-report-attention]')
        assert len(notices)==1 and not notices[0].xpath('ancestor::details')
        assert len(row.xpath('.//*[@data-faculty-summary="awaiting_faculty"]'))==1
        assert not row.xpath('.//details[@open]')
        assert notices[0].get('role')=='status' and notices[0].get('aria-live')=='polite'
        return notices[0]

    notice=notice_for(1)
    assert notice.xpath('.//*[@data-faculty-pending-count]')[0].text=='2'
    assert 'has-pending' in notice.get('class') and not notice.xpath('.//*[@data-faculty-pending-hint and @hidden]')
    clear=notice_for(2)
    assert clear.xpath('.//*[@data-faculty-pending-count]')[0].text=='0'
    assert 'is-clear' in clear.get('class') and clear.xpath('.//*[@data-faculty-pending-hint and @hidden]')
    decide(bench(f'round:{first}')['pending'][0])
    assert notice_for(1).xpath('.//*[@data-faculty-pending-count]')[0].text=='1'
    decide(bench(f'round:{second}')['pending'][0],decision='revision_required',feedback='QA cần bổ sung số liệu.')
    clear=notice_for(1)
    assert clear.xpath('.//*[@data-faculty-pending-count]')[0].text=='0' and 'is-clear' in clear.get('class')


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (archived_approved_reports_keep_their_decision,pending_mentor_and_faculty_reports_are_distinct,
                   latest_revision_replaces_the_previous_approved_badge,additional_types_retain_their_actual_labels,
                   faculty_links_reach_each_selected_lecturer_profile,
                   report_lists_start_collapsed_with_independent_topic_controls,
                   pending_report_notices_count_only_faculty_work_for_each_topic):case(fn.__name__,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
