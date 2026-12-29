"""Shared scheduling, cache freshness and current research-group identity."""
import os
os.environ['HOU_QA_DATABASE_NAME']='workspace-polish.sqlite.db'
from audit_system import *
from lxml import html
import hashlib


def current_topic_owns_the_displayed_group():
    draft=Group(name='QA unrelated draft',batch_id=1,leader_id=5,status='draft')
    real=Group(name='QA actual registered group',batch_id=1,leader_id=5,mentor_id=10,status='pending')
    db.session.add_all([draft,real]);db.session.flush()
    topic=Topic(title='QA registered topic visible everywhere',group_id=real.id,batch_id=1,mentor_id=10,status='pending')
    db.session.add(topic);db.session.commit()
    response=client(5).get('/api/topics/my-topic');expect(response,[200])
    assert response.json['topic']['id']==topic.id and response.json['registration_context']['group_id']==real.id
    for path in ('/student/register','/student/group'):
        response=client(5).get(path);expect(response,[200]);tree=html.fromstring(response.data)
        section=tree.xpath('//*[@id="view-s-group"]')[0].text_content()
        assert topic.title in section and real.name in section
        assert 'Chưa đăng ký đề tài NCKH' not in section and draft.name not in section


def layout_assets_have_content_versions():
    response=client(10).get('/lecturer/calendar');expect(response,[200]);tree=html.fromstring(response.data)
    urls=tree.xpath('//link/@href | //script/@src')
    for name in ('css/workflow_fixes.css','js/chat.js','js/script.js','js/app.js','js/portal.js','js/research_calendar.js'):
        digest=hashlib.sha256((ROOT/'static/assets'/name).read_bytes()).hexdigest()[:16]
        assert any('/static/assets/'+name+'?v='+digest in url for url in urls),name


def calendar_has_one_schedule_entry_and_a_chat_shortcut():
    response=client(10).get('/lecturer/calendar');expect(response,[200]);tree=html.fromstring(response.data)
    page=tree.xpath('//*[@id="view-l-calendar"]')[0]
    assert len(page.xpath('.//*[contains(@class,"calendar-board")]//button[@onclick="ResearchSchedule.open()"]'))==1
    assert len(page.xpath('.//*[contains(@class,"calendar-aside")]//button[@onclick="ResearchSchedule.open()"]'))==1
    assert len(tree.xpath('//*[@id="modalScheduleMeeting"]'))==1
    assert not page.xpath('.//button[contains(@onclick,"reminder")]')
    assert page.xpath('.//a[contains(@href,"/lecturer/chat")]')
    assert tree.xpath('//*[@id="scheduleKind"]/option/@value')==['meeting','reminder']
    assert tree.xpath('//*[@id="researchScheduleTitle"]')[0].text_content().strip()=='Đặt lịch'


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('current registered topic wins over a draft group',current_topic_owns_the_displayed_group),
            ('chat and calendar files use content-based cache versions',layout_assets_have_content_versions),
            ('one schedule form and calendar chat shortcut',calendar_has_one_schedule_entry_and_a_chat_shortcut)]:case(name,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
