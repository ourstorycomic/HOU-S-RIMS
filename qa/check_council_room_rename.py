"""A room belongs to one council per day; topic rename ignores unrelated chat state."""
import os
os.environ['HOU_QA_DATABASE_NAME']='council-room-rename.sqlite.db'
from audit_system import *
from council_service import room_key


def first_council():
    seed_published_report()
    response=req(client(20),'POST','/api/councils',json=council_payload(location='P101'))
    expect(response,[201]);return response.json['id']


def prepare_second():
    topic=db.session.get(Topic,2);topic.status='approved';db.session.commit();seed_published_report(2)
    return council_payload(topics=[2],president=[10],secretary=[14],members=[15],meeting_time='16:30',location='P101')


def same_room_day_blocks_different_people_and_times():
    first_council();payload=prepare_second()
    before=Council.query.count(),Notification.query.count(),len(MAIL)
    for room in ('P101',' p101 ','Ｐ１０１','P 101'):
        response=req(client(20),'POST','/api/councils',json={**payload,'location':room})
        expect(response,[400]);assert 'Mỗi phòng' in response.json['error']
        assert before==(Council.query.count(),Notification.query.count(),len(MAIL))
        assert db.session.get(Topic,2).council_id is None


def other_room_or_other_day_is_allowed():
    first_council();payload=prepare_second()
    expect(req(client(20),'POST','/api/councils',json={**payload,'location':'P102'}),[201])


def room_on_another_day_is_allowed():
    first_council();payload=prepare_second()
    day=datetime.strptime(payload['meeting_date'],'%Y-%m-%d')+timedelta(days=1)
    expect(req(client(20),'POST','/api/councils',json={**payload,'meeting_date':day.strftime('%Y-%m-%d')}),[201])


def edits_exclude_self_but_reject_another_council():
    first=first_council();payload=prepare_second()
    expect(req(client(20),'PUT',f'/api/councils/{first}',json={'location':' p101 ','meeting_time':'10:00'}),[200])
    response=req(client(20),'POST','/api/councils',json={**payload,'location':'P102'});expect(response,[201]);second=response.json['id']
    before=(Notification.query.count(),len(MAIL))
    response=req(client(20),'PUT',f'/api/councils/{second}',json={'location':'P101'})
    expect(response,[400]);db.session.expire_all()
    assert db.session.get(Council,second).location=='P102'
    assert db.session.get(Topic,2).council_id==second
    assert before==(Notification.query.count(),len(MAIL))


def room_booking_applies_across_batches():
    first_council();payload=prepare_second()
    batch=Batch(name='QA another batch',academic_year='2099-2100',status='active');db.session.add(batch);db.session.flush()
    db.session.get(Topic,2).batch_id=batch.id;db.session.commit()
    response=req(client(20),'POST','/api/councils',json={**payload,'batch_id':batch.id})
    expect(response,[400]);assert 'Mỗi phòng' in response.json['error']


def automatic_preview_and_apply_respect_the_room():
    first_council();prepare_second()
    payload=dict(batch_id=1,meeting_date=council_payload()['meeting_date'],meeting_time='17:00',location='P101')
    before=Council.query.count(),Notification.query.count(),len(MAIL)
    for apply in (False,True):
        response=req(client(20),'POST','/api/councils/auto-group-topics',json={**payload,'apply':apply})
        expect(response,[400]);assert 'Mỗi phòng' in response.json['error']
        assert before==(Council.query.count(),Notification.query.count(),len(MAIL))


def one_automatic_plan_cannot_duplicate_its_own_room():
    seed_published_report();prepare_second()
    payload=dict(batch_id=1,meeting_date=council_payload()['meeting_date'],meeting_time='10:00',location='P200')
    for apply in (False,True):
        response=req(client(20),'POST','/api/councils/auto-group-topics',json={**payload,'apply':apply})
        expect(response,[400]);assert 'cùng phòng' in response.json['error']
        assert Council.query.count()==0 and not MAIL


def moving_a_council_releases_its_previous_room():
    first=first_council();payload=prepare_second()
    expect(req(client(20),'PUT',f'/api/councils/{first}',json={'location':'P103'}),[200])
    expect(req(client(20),'POST','/api/councils',json=payload),[201])


def rename_with_only_the_authoritative_topic_id():
    for uid in (1,2,10,20):
        response=req(client(uid),'POST','/api/topics/1/update-title',json={'title':f'QA renamed by {uid}','description':'<p>QA safe description</p>'})
        expect(response,[200]);assert response.json['success']
        assert db.session.get(Topic,1).title==f'QA renamed by {uid}'
    expect(req(client(3),'POST','/api/topics/1/update-title',json={'title':'Not authorized'}),[403])
    # The compatibility endpoint still requires a real group ID, never a room name.
    expect(req(client(1),'POST','/api/topics/0/update-title',json={'group_id':1,'title':'QA project chat rename'}),[200])
    expect(req(client(1),'POST','/api/topics/1/update-title',json={'group_id':'community','title':'QA invalid group'}),[400])


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (same_room_day_blocks_different_people_and_times,other_room_or_other_day_is_allowed,
                   room_on_another_day_is_allowed,edits_exclude_self_but_reject_another_council,
                   room_booking_applies_across_batches,automatic_preview_and_apply_respect_the_room,
                   one_automatic_plan_cannot_duplicate_its_own_room,moving_a_council_releases_its_previous_room,
                   rename_with_only_the_authoritative_topic_id):case(fn.__name__,fn)
    failures=[row for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),failures=failures),ensure_ascii=False,default=str));raise SystemExit(bool(failures))
