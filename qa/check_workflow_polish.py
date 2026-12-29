"""Regression coverage for reported invitation, search, calendar and query-count issues."""
import os
os.environ['HOU_QA_DATABASE_NAME']='workflow-polish.sqlite.db'
from audit_system import *
from student_directory import directory_rows
from sqlalchemy import event
from business_rules import now_local
import time


def directory_is_bulk_and_counts_unique_members():
    counts=[]
    def count(*args): counts.append(1)
    event.listen(db.engine,'before_cursor_execute',count)
    try:
        rows=directory_rows(1);small=len(counts)
        assert next(row for row in rows if row['user'].id==1)['group_member_count']==2
        db.session.add_all([User(username=f'bulk{i}',full_name=f'QA bulk {i}',role='student',
            password_hash=PASSWORD_HASH, email=f'bulk{i}@example.invalid') for i in range(150)])
        db.session.commit();counts.clear();start=time.perf_counter()
        rows=directory_rows(1);large=len(counts)
        assert large<=small and large<=5,(small,large)
        assert len(rows)==156
        print(json.dumps(dict(directory_queries=large,students=len(rows),seconds=round(time.perf_counter()-start,4))))
    finally:event.remove(db.engine,'before_cursor_execute',count)


def invitation_banner_with_existing_topic():
    page=client(4).get('/student')
    assert page.status_code==200
    assert 'QA Group pending' in page.text and 'Bạn có' in page.text
    member=GroupMember.query.filter_by(student_id=4,group_id=2).one();member.status='rejected';db.session.commit()
    page=client(4).get('/student')
    assert page.status_code==200
    assert 'Bạn có <strong>1' not in page.text


def ajax_search_and_removal_refresh():
    db.session.get(User,4).full_name='Bùi Minh Thuận';db.session.commit()
    c=client(3)
    result=c.get('/api/students/directory?q=thuan')
    assert result.status_code==200 and result.json['count']==1
    assert 'Bùi Minh Thuận' in result.json['html']
    before=c.get('/api/students/directory?q=SV0002').json['html']
    assert '(2/5)' in before
    target=GroupMember.query.filter_by(group_id=1,student_id=2).one()
    db.session.delete(target);db.session.commit()
    after=c.get('/api/students/directory?q=SV0002').json['html']
    assert 'Đang tìm nhóm' in after and '(2/5)' not in after
    assert client().get('/api/students/directory').status_code==401
    assert client(10).get('/api/students/directory').status_code==403


def calendar_overlap_and_past_times():
    c=client(1);start=(now_local()+timedelta(days=2)).replace(hour=9,minute=0,second=0,microsecond=0)
    payload=dict(title='QA meeting',topic_id=1,start_time=start.isoformat(timespec='minutes'),end_time=(start+timedelta(hours=1)).isoformat(timespec='minutes'))
    first=c.post('/api/calendar/events',json=payload);assert first.status_code==201,first.json
    assert c.post('/api/calendar/events',json=payload).status_code==200
    overlap={**payload,'title':'Changed title','start_time':(start+timedelta(minutes=30)).isoformat(timespec='minutes')}
    warned=c.post('/api/calendar/events',json=overlap);assert warned.status_code==201 and warned.json['warning'],warned.json
    other=client(2).post('/api/calendar/events',json={**overlap,'title':'Other group member'})
    assert other.status_code==201 and other.json['warning'],other.json
    adjacent={**payload,'title':'Adjacent meeting','start_time':(start+timedelta(hours=1)).isoformat(timespec='minutes'),
        'end_time':(start+timedelta(hours=2)).isoformat(timespec='minutes')}
    response=c.post('/api/calendar/events',json=adjacent);assert response.status_code==201,response.json
    past=(now_local()-timedelta(days=1)).replace(hour=9,minute=0)
    assert c.post('/api/calendar/events',json={**payload,'start_time':past.isoformat(timespec='minutes'),
        'end_time':(past+timedelta(hours=1)).isoformat(timespec='minutes')}).status_code==400


def page_queries_and_login():
    c=app.test_client();start=time.perf_counter()
    response=c.post('/login',data=dict(username='qa1',password=PASSWORD),follow_redirects=True)
    assert response.status_code==200
    print(json.dumps(dict(login_and_page_seconds=round(time.perf_counter()-start,4))))
    for path in ('/student/register','/student/calendar','/student/members','/student/chat','/student/submit','/student/profile'):
        response=c.get(path);assert response.status_code==200,path


def public_assets_do_not_query_database():
    c=client(1);calls=[]
    def count(*args):calls.append(1)
    event.listen(db.engine,'before_cursor_execute',count)
    try:
        response=c.get('/static/assets/js/safe_ui.js')
        assert response.status_code==200
        assert not calls,len(calls)
    finally:event.remove(db.engine,'before_cursor_execute',count)
    assert client().get('/static/uploads/profile-evidence/unknown.pdf').status_code==401
    assert client().get('/static/uploads/../uploads/profile-evidence/unknown.pdf').status_code==401


def all_report_types_and_independent_campaigns():
    from check_submission_rounds import make, upload
    for kind in ('outline','progress','final','slide'):
        rid=make(report_type=kind,name='QA published '+kind)
        response=upload(rid,kind=kind);assert response.status_code==201,response.json
        sid=response.json['submission']['id']
        denied=client(20).post(f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'})
        assert denied.status_code==400,denied.json
        reviewed=client(10).post(f'/api/submissions/{sid}/review',json={'status':'approved'})
        assert reviewed.status_code==200,reviewed.json
        confirmed=client(20).post(f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'})
        assert confirmed.status_code==200,confirmed.json
    extra=make(report_type='progress',name='QA second progress campaign')
    response=upload(extra);assert response.status_code==201,response.json
    assert response.json['submission']['version']==1


def topic_progress_consistent_after_live_sync():
    c=client(3)
    for status,percent in [('pending',33),('faculty_pending',66),('approved',100)]:
        db.session.get(Topic,2).status=status;db.session.commit()
        topic=c.get('/api/topics/my-topic').json['topic']
        live=c.get('/api/notifications/sync').json['group_data']['topic']
        assert topic['pct']==live['pct']==percent,(topic['pct'],live['pct'])


def chat_senders_are_loaded_in_bulk():
    db.session.add_all([Message(sender_id=[1,2,10][index%3],group_id=1,content=f'QA message {index}',
        message_type='text') for index in range(90)])
    db.session.commit();db.session.expire_all();c=client(1);calls=[]
    def count(*args):calls.append(1)
    event.listen(db.engine,'before_cursor_execute',count)
    try:
        response=c.get('/api/chat/1/messages')
        assert response.status_code==200
        assert len(response.json)>=90
        assert len(calls)<15,len(calls)
        assert all(message['sender_name'].startswith('QA ') for message in response.json)
    finally:event.remove(db.engine,'before_cursor_execute',count)


def mentor_directory_queries_and_quota_freshness():
    from business_rules import mentor_quotas, mentor_quota
    c=client(1);calls=[]
    def count(*args):calls.append(1)
    event.listen(db.engine,'before_cursor_execute',count)
    try:
        db.session.expire_all()
        response=c.get('/student');assert response.status_code==200
        small=len(calls)
        db.session.add_all([User(username=f'mentorbulk{i}',full_name=f'QA bulk mentor {i}',role='lecturer',
            password_hash=PASSWORD_HASH,email=f'mentorbulk{i}@example.invalid') for i in range(60)])
        db.session.commit();db.session.expire_all();calls.clear()
        response=c.get('/student');assert response.status_code==200
        assert 'QA bulk mentor 59' in response.text
        assert len(calls)<=small+2,(small,len(calls))
    finally:event.remove(db.engine,'before_cursor_execute',count)
    lecturers=User.query.filter_by(role='lecturer').all()
    db.session.add(UserSettings(user_id=10,values_json='{"quota":3}'));db.session.commit()
    assert mentor_quotas(lecturers)[10]==mentor_quota(db.session.get(User,10))==3
    db.session.get(UserSettings,10).values_json='{"quota":7}';db.session.commit()
    assert mentor_quotas(lecturers)[10]==mentor_quota(db.session.get(User,10))==7
    assert mentor_quotas([])=={}


def paginated_directories_and_history():
    c=client(1)
    db.session.add_all([User(username=f'page{i}',full_name=f'Page Student {i:03}',role='student',password_hash=PASSWORD_HASH,email=f'page{i}@example.invalid',major='Kỹ thuật phần mềm') for i in range(29)])
    from models import Submission
    before=Submission.query.filter_by(topic_id=1).count()
    db.session.add_all([Submission(topic_id=1,uploader_id=1,type='outline',file_url='qa.pdf',file_name=f'Pagination report {i:02}.pdf',version=i+1) for i in range(15)])
    db.session.commit()
    first=c.get('/api/students/directory?page=1').json;second=c.get('/api/students/directory?page=2').json
    assert first['count']==35 and first['pages']==3 and first['html'].count('member-card-item')==12
    assert second['page']==2 and second['html'].count('member-card-item')==12
    match=c.get('/api/students/directory?page=99&q=Student%20028').json
    assert match['page']==1 and match['count']==1 and 'Page Student 028' in match['html']
    filtered=c.get('/api/students/directory?major=Kỹ%20thuật%20phần%20mềm&page=3').json
    assert filtered['count']==29 and filtered['html'].count('member-card-item')==5
    page=c.get('/api/submissions/topic/1?page=1').json
    assert page['total']==15+before and len(page['submissions'])==6 and page['pages']==3
    tail=c.get('/api/submissions/topic/1?page=3').json
    assert len(tail['submissions'])==3+before and set(x['id'] for x in tail['submissions']).isdisjoint(x['id'] for x in page['submissions'])
    assert c.get('/api/submissions/topic/1?page=1&q=report%2000').json['total']==1
    assert c.get('/api/submissions/topic/1?page=1&from=invalid').status_code==400


def paginated_mailbox_respects_ownership_and_filters():
    c=client(1)
    db.session.add_all([Notification(user_id=1,content=f'Pagination notice {i:02}',is_read=i%2==0) for i in range(25)])
    foreign=Notification(user_id=2,content='Private other account');db.session.add(foreign);db.session.commit()
    first=c.get('/api/notifications?page=1').json;second=c.get('/api/notifications?page=2').json
    assert len(first['items'])==10 and first['pages']==3
    assert set(x['id'] for x in first['items']).isdisjoint(x['id'] for x in second['items'])
    filtered=c.get('/api/notifications?page=1&filter=unread').json
    assert all(not row['is_read'] for row in filtered['items'])
    assert c.get('/api/notifications?page=1&q=notice%2000').json['total']==1
    assert c.get('/api/notifications?page=1&q=%25').json['total']==0
    assert c.get(f'/api/notifications/{foreign.id}').status_code==404
    selected=first['items'][0]['id'];assert c.patch(f'/api/notifications/{selected}/read').status_code==200
    assert c.get(f'/api/notifications/{selected}').json['is_read'] is True
    assert isinstance(c.get('/api/notifications').json,list)


def unread_badge_counts_messages_and_direct_profile_links():
    c=client(1);peer=client(2)
    c.get('/api/chat/1/messages');c.get('/api/chat/private/2/messages')
    assert c.get('/api/notifications/sync').json['chat_unread_count']==0
    assert peer.post('/api/chat/1/messages',json={'content':'New group message'}).status_code==201
    summary=c.get('/api/notifications/sync').json
    assert summary['chat_unread_count']==1 and summary['chat_groups'][0]['unread_count']==1
    c.get('/api/chat/1/messages');assert c.get('/api/notifications/sync').json['chat_unread_count']==0
    assert peer.post('/api/chat/private/1/messages',json={'content':'New private message'}).status_code==201
    assert c.get('/api/notifications/sync').json['chat_unread_count']==1
    c.get('/api/chat/private/2/messages');assert c.get('/api/notifications/sync').json['chat_unread_count']==0
    response=c.get('/chat?target_id=2');assert response.status_code==302 and response.location.endswith('/student/chat?target_id=2')
    assert c.get('/chat?target_id=99999').status_code==404
    assert 'data-chat-unread hidden' in c.get('/student').text


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for name,fn in [('bulk directory',directory_is_bulk_and_counts_unique_members),
            ('invitation banner',invitation_banner_with_existing_topic),('ajax search and live counts',ajax_search_and_removal_refresh),
            ('calendar conflicts',calendar_overlap_and_past_times),('login and pages',page_queries_and_login),
            ('public assets and private uploads',public_assets_do_not_query_database),
            ('all four report types and repeated rounds',all_report_types_and_independent_campaigns),
            ('registration progress stays consistent',topic_progress_consistent_after_live_sync),
            ('chat loads senders in bulk',chat_senders_are_loaded_in_bulk),
            ('mentor directory queries and live quotas',mentor_directory_queries_and_quota_freshness),
            ('paginated member directory and report history',paginated_directories_and_history),
            ('paginated mailbox and ownership',paginated_mailbox_respects_ownership_and_filters),
            ('message unread badge and profile links',unread_badge_counts_messages_and_direct_profile_links)]:
            case(name,fn)
    output=dict(checks=len(RESULTS),failures=[row for row in RESULTS if row['status']=='FAIL'])
    print(json.dumps(output,ensure_ascii=False,default=str))
    raise SystemExit(bool(output['failures']))
