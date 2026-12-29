"""Calendar warning, rich feedback, optional files and permission regressions. Synthetic data only."""
import os
os.environ['HOU_QA_DATABASE_NAME'] = 'calendar-workspace.sqlite.db'
from audit_system import *
from unittest.mock import patch
from business_rules import now_local
from calendar_workflow import MAX_FILE_BYTES, MAX_TOTAL_BYTES


def payload(**extra):
    start = (now_local() + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    return dict(title='QA calendar meeting', topic_id=1, description='<p><strong>Trao đổi</strong></p>',
                start_time=start.isoformat(timespec='minutes'),
                end_time=(start + timedelta(hours=1)).isoformat(timespec='minutes'), **extra)


def create(uid=1, **extra):
    data = payload()
    data.update(extra)
    response = req(client(uid), 'POST', '/api/calendar/events', json=data)
    expect(response, [201])
    return response.json['meeting_id']


def warnings_and_time_validation():
    data = payload()
    first = req(client(1), 'POST', '/api/calendar/events', json=data); expect(first, [201])
    assert not first.json['warning']
    duplicate = req(client(1), 'POST', '/api/calendar/events', json=data); expect(duplicate, [200])
    assert duplicate.json['meeting_id'] == first.json['meeting_id'] and Meeting.query.count() == 1
    query = dict(topic_id=1, start_time=data['start_time'], end_time=data['end_time'])
    check = req(client(1), 'GET', '/api/calendar/conflicts', query_string=query); expect(check, [200])
    assert check.json['conflict']
    for uid in (1, 2, 10):
        response = req(client(uid), 'POST', '/api/calendar/events', json={**data, 'title':f'Collision {uid}'})
        expect(response, [201]); assert response.json['warning']
    adjacent = {**data, 'title':'Adjacent', 'start_time':data['end_time'], 'end_time':data['end_time'].replace('10:00', '11:00')}
    response = req(client(1), 'POST', '/api/calendar/events', json=adjacent); expect(response, [201]); assert not response.json['warning']
    for changes in (dict(start_time='2000-01-01T09:00', end_time='2000-01-01T10:00'),
                    dict(end_time=data['start_time']), dict(end_time=data['end_time'][:10]+'T18:00')):
        expect(req(client(1), 'POST', '/api/calendar/events', json={**data, **changes}), [400])
    expect(req(client(3), 'GET', '/api/calendar/conflicts', query_string=query), [403])
    expect(req(client(), 'GET', '/api/calendar/conflicts', query_string=query), [401])
    expect(req(client(1), 'GET', '/api/calendar/conflicts', query_string={**query, 'topic_id':'no'}), [400])


def multi_group_meeting():
    data = payload()
    del data['topic_id']
    endpoint = '/api/calendar/events'
    expect(req(client(10), 'POST', endpoint, data={**data, 'topic_ids':['1','2']}), [403])
    assert Meeting.query.count() == 0
    db.session.add(Group(id=3,name='QA second group',batch_id=1,mentor_id=10,leader_id=5))
    db.session.flush()
    db.session.add(Topic(id=3,title='Second project',batch_id=1,mentor_id=10,group_id=3,status='approved'))
    db.session.commit()
    data['topic_ids'] = ['1','3','1']
    expect(req(client(1), 'POST', endpoint, data=data), [403])
    response = req(client(10), 'POST', endpoint, data={**data,'files':(io.BytesIO(b'QA'), 'agenda.txt')})
    expect(response,[201])
    first, second = response.json['meeting_ids']
    assert not response.json['warning'] and MeetingAttachment.query.count() == 2
    assert Notification.query.filter_by(user_id=5).filter(Notification.content.contains(data['title'])).first()
    expect(req(client(10), 'POST', endpoint, data=data), [200])
    assert Meeting.query.count() == 2
    expect(req(client(1), 'PUT', f'{endpoint}/{first}/status', json={'status':'approved'}), [200])
    assert db.session.get(Meeting,second).status == 'pending'


def optional_files_and_rich_history():
    mid = create()
    expect(req(client(10), 'PUT', f'/api/calendar/events/{mid}/status', json=dict(status='rejected', reason='<p><em>Bận lịch dạy</em></p>')), [200])
    row = next(row for row in client(1).get('/api/calendar/events').json if row['id'] == mid)
    assert row['status'] == 'rejected' and '<em>' in row['responses'][0]['reason'] and not row['responses'][0]['attachments']
    mid = create(title='With files')
    reason = '<p class="ql-font-serif"><strong>Xin đổi giờ</strong> <em>buổi chiều</em></p><script>alert(1)</script>'
    response = req(client(10), 'PUT', f'/api/calendar/events/{mid}/status', data=dict(status='rejected', reason=reason,
        files=[(io.BytesIO(qa_pdf_bytes()), 'Lý do từ chối.pdf'), (io.BytesIO(b'QA evidence'), 'Ghi chú.txt')]))
    expect(response, [200])
    row = next(row for row in client(1).get('/api/calendar/events').json if row['id'] == mid)
    feedback = row['responses'][0]
    assert len(feedback['attachments']) == 2 and '<strong>' in feedback['reason'] and '<em>' in feedback['reason']
    assert 'ql-font-serif' in feedback['reason'] and 'script' not in feedback['reason'] and 'alert(1)' not in feedback['reason']
    for file in feedback['attachments']:
        for uid in (1, 2, 10, 20):
            downloaded = req(client(uid), 'GET', file['url']); expect(downloaded, [200]); assert downloaded.data
            assert 'attachment;' in downloaded.headers['Content-Disposition']
        for uid in (3, 11): expect(req(client(uid), 'GET', file['url']), [403])
        expect(req(client(), 'GET', file['url']), [401])
    assert Notification.query.filter_by(user_id=1).filter(Notification.content.contains('Xin đổi giờ')).first()


def create_with_files():
    data = {key:str(value) for key,value in payload().items()}
    data['files'] = [(io.BytesIO(qa_pdf_bytes()), 'Nội dung họp.pdf')]
    response = req(client(10), 'POST', '/api/calendar/events', data=data); expect(response, [201])
    mid = response.json['meeting_id']
    row = next(row for row in client(2).get('/api/calendar/events').json if row['id'] == mid)
    assert row['can_respond'] and len(row['attachments']) == 1 and not row['responses']
    expect(req(client(2), 'PUT', f'/api/calendar/events/{mid}/status', data=dict(status='approved')), [200])
    assert MeetingResponse.query.filter_by(meeting_id=mid).count() == 1
    expect(req(client(1), 'PUT', f'/api/calendar/events/{mid}/status', json=dict(status='rejected', reason='Late response')), [409])


def invalid_feedback_is_atomic():
    mid = create()
    for reason in ('', '<p><br></p>', '<script>bad</script>'):
        expect(req(client(10), 'PUT', f'/api/calendar/events/{mid}/status', data=dict(status='rejected', reason=reason,
            files=(io.BytesIO(qa_pdf_bytes()), 'Optional.pdf'))), [400])
    expect(req(client(10), 'PUT', f'/api/calendar/events/{mid}/status', json=dict(status='rejected', reason='x'*5001)), [400])
    invalids = [[(io.BytesIO(b'bad'), 'broken.pdf')], [(io.BytesIO(b'exe'), 'run.exe')], [(io.BytesIO(b''), 'empty.txt')],
                [(io.BytesIO(b'x'), f'{i}.txt') for i in range(6)], [(io.BytesIO(b'x'*(MAX_FILE_BYTES+1)), 'large.txt')],
                [(io.BytesIO(b'x'*(2*1024*1024)), f'{i}.txt') for i in range(2)]]
    for files in invalids:
        expect(req(client(10), 'PUT', f'/api/calendar/events/{mid}/status', data=dict(status='rejected', reason='Busy', files=files)), [400])
        assert db.session.get(Meeting, mid).status == 'pending'
        assert not MeetingResponse.query.first() and not MeetingAttachment.query.first()
    with patch('upload_store.write_upload', side_effect=RuntimeError('QA storage down')):
        expect(req(client(10), 'PUT', f'/api/calendar/events/{mid}/status', data=dict(status='rejected', reason='Busy',
            files=(io.BytesIO(b'evidence'), 'Reason.txt'))), [500])
    assert db.session.get(Meeting, mid).status == 'pending' and not MeetingResponse.query.first()
    with patch('upload_store.write_upload', side_effect=RuntimeError('QA storage down')):
        expect(req(client(1), 'POST', '/api/calendar/events', data={**payload(), 'title':'Failed upload',
            'files':(io.BytesIO(b'data'), 'test.txt')}), [500])
    assert Meeting.query.count() == 1


def response_permissions_and_cancellation():
    mid = create()
    for uid in (1, 2, 3, 11):
        expect(req(client(uid), 'PUT', f'/api/calendar/events/{mid}/status', json=dict(status='approved')), [403])
    expect(req(client(3), 'PUT', f'/api/calendar/events/{mid}/status', json=dict(status='cancelled')), [403])
    expect(req(client(1), 'PUT', f'/api/calendar/events/{mid}/status', data=dict(status='cancelled', reason='<p><b>Đổi kế hoạch</b></p>',
        files=(io.BytesIO(b'QA'), 'Ke hoach.txt'))), [200])
    row = next(row for row in client(10).get('/api/calendar/events').json if row['id'] == mid)
    assert row['status'] == 'cancelled' and row['responses'][0]['attachments']
    assert not row['can_cancel'] and not row['can_respond']
    mid = create(10, title='Lecturer proposes')
    expect(req(client(1), 'PUT', f'/api/calendar/events/{mid}/status', json=dict(status='rejected', reason='<p><i>Xin đổi giờ</i></p>')), [200])
    assert MeetingResponse.query.filter_by(meeting_id=mid).one().actor_id == 1


def booking_release_keeps_feedback():
    start = (now_local()+timedelta(days=2)).replace(hour=9,minute=0,second=0,microsecond=0)
    meeting = Meeting(title='Booked meeting', topic_id=1, organizer_id=1, start_time=start, end_time=start+timedelta(hours=1), status='approved')
    db.session.add(meeting); db.session.flush()
    slot = AvailabilitySlot(lecturer_id=10, start_time=start, end_time=meeting.end_time, status='booked', group_id=1, booked_by_id=1, meeting_id=meeting.id)
    db.session.add(slot); db.session.commit(); mid=meeting.id
    expect(req(client(10), 'PUT', f'/api/calendar/events/{mid}/status', data=dict(status='cancelled', reason='<p>Bận đột xuất</p>')), [200])
    db.session.refresh(slot)
    assert slot.status == 'open' and slot.meeting_id is None and slot.group_id is None
    assert db.session.get(Meeting, mid).status == 'cancelled' and MeetingResponse.query.filter_by(meeting_id=mid).count() == 1


def both_role_pages():
    from lxml import html
    for uid, path in ((1, '/student/calendar'), (10, '/lecturer/calendar')):
        response=req(client(uid),'GET',path); expect(response,[200]); tree=html.fromstring(response.data)
        ids=tree.xpath('//@id'); assert len(ids)==len(set(ids))
        for id in ('calendarNotificationsBody', 'calendarEventList', 'calendarEventFilter', 'modalCalendarList', 'calendarResponseReason', 'calendarResponseFiles', 'meetingFiles'):
            assert tree.xpath('//*[@id=$id]', id=id), id
        assert not tree.xpath('//input[@type="file" and @required and (@id="calendarResponseFiles" or @id="meetingFiles")]')
        assert tree.xpath('//*[@id="calendarEventFilter"]/option[@value="awaiting"]')
        assert tree.xpath('//*[@id="calendarEventFilter"]/option[@value="all"]')
    for uid in (1,10):
        rows=client(uid).get('/api/calendar/events').json
        milestone=next(row for row in rows if row['status']=='milestone')
        assert milestone['title'].startswith('Hạn nộp: ') and '🚩' not in milestone['title'] and 'Deadline:' not in milestone['title']
        assert milestone['group_name']=='QA Group approved' and milestone['topic_id']==1 and milestone['topic_title']=='QA approved AI project'


def deletion_and_migration():
    from scripts.migrate_schema import migrate
    from sqlalchemy import create_engine, inspect
    from tempfile import TemporaryDirectory
    # Simulate an existing installation before the two compatible tables were added.
    with TemporaryDirectory(dir=QA) as folder:
        from scripts.migrate_calendar_feedback import migrate_calendar_feedback
        engine=create_engine('sqlite:///' + (Path(folder)/'migration.sqlite.db').as_posix())
        db.metadata.create_all(engine, tables=[table for table in db.metadata.sorted_tables if table.name not in ('meeting_responses','meeting_attachments')])
        state=migrate(engine,db.metadata)
        assert set(state['missing_tables']) == {'meeting_responses','meeting_attachments'}
        assert set(migrate_calendar_feedback(engine)['missing_tables']) == {'meeting_responses','meeting_attachments'}
        migrate_calendar_feedback(engine,apply=True)
        assert not migrate_calendar_feedback(engine)['missing_tables']
        migrate_calendar_feedback(engine,apply=True)
        assert not migrate(engine,db.metadata)['missing_tables']
        migrate(engine,db.metadata,apply=True)
        engine.dispose()
    mid=create()
    expect(req(client(10),'PUT',f'/api/calendar/events/{mid}/status',data=dict(status='rejected',reason='Busy',files=(io.BytesIO(b'QA'),'Reason.txt'))),[200])
    expect(req(client(1),'DELETE',f'/api/calendar/events/{mid}'),[200])
    assert not MeetingResponse.query.first() and not MeetingAttachment.query.first()


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        for name, fn in [('overlap warns but submits; adjacent and invalid times', warnings_and_time_validation),
                         ('multi-group invitations and independent replies', multi_group_meeting),
                         ('rich rejection and optional files survive reload with private downloads', optional_files_and_rich_history),
                         ('meeting files and student acceptance without file', create_with_files),
                         ('bad reasons, files and failed storage roll back', invalid_feedback_is_atomic),
                         ('response authorization and cancellation history', response_permissions_and_cancellation),
                         ('booking cancellation reopens slot and keeps response', booking_release_keeps_feedback),
                         ('shared role pages and optional file inputs', both_role_pages),
                         ('compatible migration and legacy meeting deletion', deletion_and_migration)]:
            case(name, fn)
    output=dict(checks=len(RESULTS), failures=[row for row in RESULTS if row['status']=='FAIL'])
    print(json.dumps(output, ensure_ascii=False))
    raise SystemExit(bool(output['failures']))
