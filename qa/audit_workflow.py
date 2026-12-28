"""Integrated lifecycle and targeted post-review checks using isolated QA data."""
from audit_system import *
from audit_extended import council_payload, add_council
import re
import subprocess
from html.parser import HTMLParser

STEPS=[]
def lifecycle():
    s=client(5);member=client(6);m=client(10);f=client(20)
    r=req(s,'POST','/api/topics/register',json={'name':'QA end to end research project','batch_id':1,'mentor_id':10,'members':[6],'domain':'AI','description':'QA synthetic full lifecycle'})
    expect(r,[201]);tid=r.json['topic_id'];gid=r.json['group_id'];assert db.session.get(Topic,tid).status=='waiting_for_members';STEPS.append('register waiting for member')
    expect(req(member,'POST','/api/topics/invitation',json={'group_id':gid,'action':'accepted'}),[200]);assert db.session.get(Topic,tid).status=='pending';STEPS.append('member accepted and topic sent to mentor')
    expect(req(m,'POST',f'/api/topics/{tid}/approve',json={'status':'faculty_pending','note':'QA mentor accepts'}),[200]);STEPS.append('mentor accepted')
    expect(req(f,'POST',f'/api/topics/{tid}/faculty-approve',json={}),[200]);assert db.session.get(Topic,tid).status=='approved';STEPS.append('faculty approved')
    expect(req(s,'POST',f'/api/topics/{tid}/update-title',json={'title':'QA official research title','description':'QA official scope'}),[200]);STEPS.append('title updated')
    for typ in ('outline','final'):
        round=seed_published_report(topic_id=tid,report_type=typ,reviewed=False)
        r=req(s,'POST','/api/submissions/upload',data={'topic_id':str(tid),'type':typ,'round_id':str(round.id),'file':(io.BytesIO(qa_pdf_bytes()),f'qa_e2e_{typ}.pdf')});expect(r,[201]);sid=r.json['submission']['id']
        expect(req(m,'POST',f'/api/submissions/{sid}/review',json={'status':'approved','feedback':'QA meets requirement'}),[200]);expect(req(f,'POST',f'/api/submissions/{sid}/faculty-review',json={'faculty_status':'approved'}),[200]);STEPS.append(typ+' uploaded and approved at both levels')
    r=req(f,'POST','/api/councils',json=council_payload(topics=[tid]));expect(r,[201]);cid=r.json['id'];STEPS.append('council created')
    from business_rules import now_local
    db.session.get(Council,cid).meeting_date=now_local().date();db.session.commit();STEPS.append('council grading day reached')
    for uid,score in [(11,8),(12,7),(13,9)]:expect(req(client(uid),'POST',f'/api/councils/{cid}/topics/{tid}/grade',json={'rubric_id':1,'criteria_scores':{'1':score},'total_score':score}),[200])
    assert db.session.get(Topic,tid).defense_score==8;STEPS.append('three independent grades average to 8')
    assert db.session.get(Topic,tid).defense_status=='pending'
    expect(req(f,'POST',f'/api/councils/{cid}/topics/{tid}/result',json={'defense_status':'passed'}),[200]);assert db.session.get(Topic,tid).defense_status=='passed';STEPS.append('faculty publishes final result after all grades')
    expect(req(f,'POST',f'/api/councils/{cid}/upload-minutes',data={'file':(io.BytesIO(qa_pdf_bytes()),'qa_e2e_minutes.pdf')}),[200]);STEPS.append('minutes uploaded and notifications emitted')
    expect(req(s,'GET','/api/notifications'),[200]);STEPS.append('student can retrieve outcome notifications')

def run_workflow():
    with app.app_context():
        db.create_all()
        case('integration:registration invitation mentor faculty reports council grades minutes',lifecycle)
        def traversal():
            p=QA/'outside_uploads_qa.csv';p.write_text('x\n1\n1\n2\n',encoding='utf-8')
            r=req(client(1),'POST','/api/clean',json={'dataset_id':'../outside_uploads_qa.csv','drop_duplicates':True});expect(r,[400,403,404])
        case('storage:dataset path cannot escape uploads directory',traversal)
        def faculty_forces_declined():
            db.session.get(GroupMember,4).status='rejected';db.session.commit()
            expect(req(client(20),'POST','/api/topics/2/faculty-approve',json={}),[400]);assert GroupMember.query.filter_by(group_id=2,student_id=4).first().status=='rejected'
        case('approval:faculty cannot force declined student into group',faculty_forces_declined)
        def unassigned_lecturer_rename():
            expect(req(client(12),'POST','/api/topics/1/update-title',json={'title':'QA unauthorized title'}),[403])
        case('permission:unrelated lecturer cannot rename official project',unassigned_lecturer_rename)
        def final_before_outline():
            Submission.query.filter_by(topic_id=1).delete();db.session.commit()
            expect(req(client(1),'POST','/api/submissions/upload',data={'topic_id':'1','type':'final','file':(io.BytesIO(qa_pdf_bytes()),'qa_final_first.pdf')}),[400,409])
        case('workflow:final report must follow approved outline',final_before_outline)
        def missing_file_404():
            expect(req(client(1),'GET','/api/submissions/download/1'),[404])
        case('storage:missing report returns 404 not 500',missing_file_404)
        case('permission:anonymous cannot read private group membership',lambda:expect(req(client(),'GET','/api/groups/1'),[401,403]))
        def calendar_private():
            db.session.add(Meeting(id=1,title='QA restricted meeting',start_time=datetime.now()+timedelta(days=1),end_time=datetime.now()+timedelta(days=1,hours=1),organizer_id=1,topic_id=1,status='approved'));db.session.commit()
        def anonymous_calendar():
            calendar_private();expect(req(client(),'GET','/api/calendar/events'),[401,403])
        case('calendar:anonymous cannot read private events',anonymous_calendar)
        def other_topic_calendar():
            calendar_private();r=req(client(3),'GET','/api/calendar/events');expect(r,[200]);assert not any(e.get('topic_id')==1 for e in r.json),'Unrelated student receives another groups meeting'
        case('calendar:student sees only own group events',other_topic_calendar)
        def lecturer_delete():
            calendar_private();expect(req(client(12),'DELETE','/api/calendar/events/1'),[403])
        case('calendar:unassigned lecturer cannot delete other groups event',lecturer_delete)
        case('calendar:student cannot create meeting on unrelated project',lambda:expect(req(client(3),'POST','/api/calendar/events',json={'title':'QA unrelated request','topic_id':1,'start_time':'2030-01-01T09:00','end_time':'2030-01-01T10:00'}),[403]))
        # Extract report paragraphs relevant to scope and implementation promises.
        import zipfile,xml.etree.ElementTree as E
        path=next((ROOT/'NEEDTOREAD').glob('*.docx'));root=E.fromstring(zipfile.ZipFile(path).read('word/document.xml'))
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        paras=[''.join(p.itertext()) for p in root.findall('.//w:p',ns)]
        selected=[p for p in paras if any(s in p.lower() for s in ('mục tiêu nghiên cứu','đối tượng khảo sát','corrected item','đóng góp mới','hệ thống phần mềm','hou data analytics'))]
        (QA/'research-document-excerpts.txt').write_text('\n\n'.join(selected),encoding='utf-8')
        output={'summary':dict(Counter(x['status'] for x in RESULTS)),'cases':RESULTS,'integrated_workflow_steps':STEPS}
        (QA/'audit-workflow-results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps(output,ensure_ascii=False,indent=2,default=str))

if __name__=='__main__':run_workflow()
