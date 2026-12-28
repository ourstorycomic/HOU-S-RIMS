"""Field-by-field API validation checks using the isolated QA database."""
from audit_runtime import *
from audit_system import council_payload, seed_published_report
from copy import deepcopy
from collections import Counter
from dataclasses import dataclass
from contextlib import ExitStack
from unittest.mock import patch
import json
import logging
import re
import io
import csv
from tempfile import TemporaryDirectory
from business_rules import now_local

RESULTS = []
logging.getLogger('app').setLevel(logging.CRITICAL)


def text_cases(limit=None, required=False):
    cases = [('array', []), ('object', {}), ('number', 42), ('boolean', True),
             ('NUL', 'QA\x00value'), ('invalid Unicode', 'QA\ud800')]
    if required:
        cases += [('empty', ''), ('whitespace', '   '), ('null', None)]
    if limit:
        cases.append(('over length', 'x' * (limit + 1)))
    return cases


def id_cases():
    return [('object', {}), ('array', []), ('boolean', True), ('fraction', 1.5),
            ('negative', -1), ('zero', 0), ('invalid string', 'invalid-id')]


def boolean_cases():
    return [('object', {}), ('array', []), ('number', 2), ('invalid string', 'perhaps')]


def list_cases():
    return [('object', {}), ('string', '1'), ('number', 1), ('boolean', True), ('null', None),
            ('nested object', [{}]), ('nested array', [[]]), ('boolean item', [True]), ('fraction item', [1.5])]


def database_state():
    db.session.flush()
    return {table.name: [tuple(repr(value) for value in row) for row in
            db.session.execute(table.select().order_by(*table.primary_key.columns)).all()]
            for table in db.metadata.sorted_tables}


@dataclass
class Action:
    name: str
    path: str
    user: int | None
    payload: dict
    fields: dict
    method: str = 'POST'
    setup: object = None
    valid_codes: tuple = (200,201)
    headers: object = None


def setup_council():
    from council_service import save
    from flask import session
    seed_published_report()
    with app.test_request_context():
        session['user_id'] = 20
        council=save(council_payload())
        council.meeting_date=now_local().date();db.session.commit()


def setup_announced_report():
    seed_published_report()


def setup_meeting():
    db.session.add(Meeting(id=1, title='QA appointment', organizer_id=1, topic_id=1,
                          start_time=datetime.now()+timedelta(days=10),
                          end_time=datetime.now()+timedelta(days=10,hours=1), status='pending'))
    db.session.commit()

def setup_pending_topic():
    GroupMember.query.filter_by(group_id=2,student_id=4).first().status = 'accepted'
    db.session.commit()


def setup_faculty_pending():
    setup_pending_topic()
    db.session.get(Topic,2).status = 'faculty_pending'
    db.session.commit()


def setup_evidence():
    import io
    response = client(1).post('/api/profile/achievements',data={'name':'QA evidence',
        'files':(io.BytesIO(qa_pdf_bytes()),'qa.pdf')})
    assert response.status_code == 201


def setup_dataset():
    from data_store import DATASETS
    import pandas as pd
    DATASETS['qa_validation.csv'] = {'df':pd.DataFrame({'x':range(1,21),
        'y':[2*x+(x%3) for x in range(1,21)],'z':[x%7 for x in range(1,21)],
        'group':['A','B']*10,'category':['C','C','D','D']*5}),
        'owner_id':1,'filename':'qa_validation.csv'}


def setup_assistant():
    setup_dataset()
    return patch('routes.assistant.generate_insights',return_value='QA synthetic response')


def setup_ideas():
    return patch('routes.ai_ideas.chat_groq_ideas',return_value='QA synthetic ideas')


def jwt_headers():
    from flask_jwt_extended import create_access_token
    return {'Authorization':'Bearer '+create_access_token(identity='qa1')}


def actions():
    future = (datetime.now()+timedelta(days=20)).strftime('%Y-%m-%d')
    fields = {key: text_cases(limit, required) for key, limit, required in (
        ('full_name',100,True),('email',120,True),('phone',20,False),('bio',5000,False),
        ('gender',10,False),('hometown',100,False),('class_name',50,False),('major',100,False),
        ('id_card',30,False),('address',255,False))}
    profile = {'full_name':'QA Student','email':'updated@example.invalid','phone':'0987654321','bio':'QA bio',
               'gender':'Nam','hometown':'Hà Nội','class_name':'QA01','major':'CNTT','id_card':'012345678901','address':'Hà Nội'}
    account = dict(username='qa_new',password='QA-test-password-2026',full_name='QA New Lecturer',email='new@example.invalid',role='lecturer',quota=5)
    account_fields = {key:text_cases(limit, required) for key,limit,required in (
        ('username',50,True),('full_name',100,True),('email',120,True),('phone',20,False),
        ('faculty',100,False),('gender',10,False),('bio',5000,False),('student_id',20,False),('degree',50,False))}
    account_fields['quota'] = id_cases()+[('above quota',51)]
    result = [
        Action('profile', '/api/profile/1',1,profile,fields,'PUT'),
        Action('account creation','/api/accounts',20,account,account_fields),
        Action('registration','/api/auth/register',None,dict(account,role='student'),
               {key:text_cases(limit,key != 'student_id') for key,limit in (('username',50),('full_name',100),('email',120),('student_id',20))}),
        Action('login','/api/auth/login',None,{'username':'qa1','password':PASSWORD},
               {'username':text_cases(50,True),'password':[('array',[]),('object',{}),('number',123),('boolean',True)]}),
        Action('profile settings','/api/profile/10',20,{'quota':5,'degree':'TS','research_directions':['AI']},
               {'quota':id_cases()+[('above quota',51)],'degree':text_cases(50),'research_directions':[('object',{}),('string','AI'),('nested object',[{}]),('numeric item',[1])]},'PUT'),
        Action('achievement','/api/profile/achievements',1,{'name':'QA achievement','year':'2024','description':'QA description'},
               {'name':text_cases(200,True),'year':text_cases(4),'description':text_cases(5000),
                'issuer':text_cases(200),'reference_code':text_cases(150),
                'source_urls':[('invalid URL',['not a URL']),('too many URLs',[f'https://example.edu/{i}' for i in range(11)])]}),
        Action('experience','/api/profile/experiences',1,{'project_name':'QA project','role':'Researcher','duration':'2026','description':'QA work'},
               {'project_name':text_cases(200,True),'role':text_cases(100),'duration':text_cases(100),'description':text_cases(5000)}),
        Action('skill','/api/profile/skills',1,{'name':'QA Python'},{'name':text_cases(100,True)}),
        Action('group creation','/api/groups',5,{'name':'QA group','batch_id':1,'leader_id':5},
               {'name':text_cases(100,True),'batch_id':id_cases(),'leader_id':id_cases()}),
        Action('legacy group creation','/api/groups/create',5,{'name':'QA group'},
               {'name':text_cases(100)}),
        Action('group name','/api/groups/1/name',1,{'name':'QA changed name'},{'name':text_cases(100,True)},'PUT'),
        Action('group member','/api/groups/2/members',3,{'student_id':5},{'student_id':id_cases()}),
        Action('topic registration','/api/topics/register',5,{'name':'QA AI project','mentor_id':10,'batch_id':1,'members':[6],'description':'QA proposal'},
               {'name':text_cases(200),'mentor_id':id_cases(),'batch_id':id_cases(),'members':list_cases(),
                'description':text_cases(5000),'raw_description':text_cases(5000),'domain':text_cases(100),'major':text_cases(100),'faculty':text_cases(100)}),
        Action('topic edit','/api/topics/1',20,{'title':'QA updated AI topic','description':'QA summary'},
               {'title':text_cases(200,True),'description':text_cases(5000),'mentor_id':id_cases(),'batch_id':id_cases()},'PUT'),
        Action('topic title','/api/topics/1/update-title',1,{'title':'QA updated AI topic','description':'QA description'},
               {'title':text_cases(200,True),'description':text_cases(5000)}),
        Action('group mentor','/api/groups/2/select_mentor',3,{'mentor_id':14},{'mentor_id':id_cases()}),
        Action('batch creation','/api/batches',20,{'name':'QA next batch','academic_year':'2027-2028','start_date':future,'end_date':'2028-06-30','description':'QA plan'},
               {'name':text_cases(100,True),'description':text_cases(5000),
                'start_date':text_cases(10,True),'end_date':text_cases(10,True),'academic_year':text_cases(9,True)}),
        Action('batch edit','/api/batches/1',20,{'name':'QA changed batch'},
               {'name':text_cases(100,True),'description':text_cases(5000),'status':[('invalid status','bad'),('array',[]),('object',{})]},'PUT'),
        Action('milestone','/api/topics/1/milestones',10,{'name':'QA next milestone','deadline':future+'T12:00','description':'QA milestone','required':True},
               {'name':text_cases(100,True),'description':text_cases(5000),'required':boolean_cases()}),
        Action('progress','/api/topics/1/progress',10,{'milestone_id':1,'percentage':30,'notes':'QA progress'},
               {'milestone_id':id_cases(),'percentage':[('negative',-1),('above 100',101),('fraction',1.5),('boolean',True),('object',{})],
                'notes':text_cases(5000)}),
        Action('progress round','/api/progress-rounds',20,{'name':'QA progress round','batch_id':1,'deadline':future+'T12:00','required':True,'description':'QA round'},
               {'name':text_cases(100,True),'batch_id':id_cases(),'required':boolean_cases(),'description':text_cases(5000),'topic_ids':list_cases()}),
        Action('calendar','/api/calendar/events',1,{'title':'QA appointment','topic_id':1,'start_time':future+'T09:00','end_time':future+'T10:00','description':'QA agenda'},
               {'title':text_cases(200,True),'topic_id':id_cases(),'description':text_cases(5000)}),
        Action('calendar response','/api/calendar/events/1/status',10,{'status':'approved'},
               {'status':[('array',[]),('object',{}),('invalid status','bad'),('null',None)]},'PUT',setup_meeting),
        Action('availability','/api/slots',10,{'dates':[future],'start_time':'09:00','end_time':'10:00','slot_minutes':30,'location':'QA101','note':'QA agenda'},
               {'slot_minutes':[('zero',0),('negative',-1),('fraction',30.5),('above maximum',121),('boolean',True)],
                'dates':list_cases(),'location':text_cases(255),'note':text_cases(255)}),
        Action('council','/api/councils',20,council_payload(),
               {'name':text_cases(255,True),'batch_id':id_cases(),'topics':list_cases(),
                'president':list_cases(),'secretary':list_cases(),'members':list_cases(),
                'location':text_cases(255),'decision_number':text_cases(100),'block_supervisor':boolean_cases()},setup=setup_announced_report),
        Action('rubric','/api/rubrics',20,{'name':'QA rubric','total_score':10,'criteria_json':[{'id':1,'name':'Quality','max_score':10}]},
               {'name':text_cases(100,True),'total_score':[('boolean',True),('NaN',float('nan')),('negative',-1)],
                'criteria_json':[('object',{}),('empty',[]),('null item',[None]),('nested array',[[]]),('string item',['invalid'])]}),
        Action('grading','/api/councils/1/topics/1/grade',11,{'rubric_id':1,'criteria_scores':{'1':8},'total_score':8,'comments':'QA review'},
               {'rubric_id':id_cases(),'criteria_scores':[('array',[]),('wrong criteria',{'bad':8}),('boolean score',{'1':True}),('NaN score',{'1':float('nan')}),('above score',{'1':11})],
                'comments':text_cases(5000)},'POST',setup_council),
        Action('group message','/api/chat/1/messages',1,{'content':'QA message'},
               {'content':text_cases(10000,True),'file_url':[('object',{}),('array',[]),('boolean',True),('bad URL','javascript:invalid')],
                'file_name':text_cases(255),'message_type':[('array',[]),('object',{}),('bad kind','bad')]}),
        Action('private message','/api/chat/private/2/messages',1,{'content':'QA private message'},
               {'content':text_cases(10000,True),'file_url':[('object',{}),('array',[]),('boolean',True),('bad URL','javascript:invalid')]}),
        Action('student lookup','/api/students/lookup',1,{'student_id':'SV0002'}, {'student_id':text_cases(50,True)}),
    ]
    review = {'decision':'verified','method':'official_lookup',
              'reference':'QA issuer register','reason':'QA verified against the issuing record'}
    reason_fields = {'reason':text_cases(5000,True),'reference':text_cases(1000,True),
                     'rule_reference':text_cases(1000),'scoring_eligible':boolean_cases()}
    result += [
        Action('invitation to group','/api/groups/2/invite',3,{'student_id':'SV0005'},
               {'student_id':[('object',{}),('array',[]),('boolean',True),('fraction',1.5)]}),
        Action('direct invitation','/api/groups/invite_direct',5,{'student_code':'SV0006'},
               {'student_code':text_cases(50,True)}),
        Action('invitation response','/api/topics/invitation',4,{'group_id':2,'action':'rejected','reason':'QA other plans'},
               {'group_id':id_cases(),'action':[('invalid action','bad'),('object',{})],'reason':text_cases(5000,True)}),
        Action('lecturer approval','/api/topics/2/approve',11,{'status':'faculty_pending','note':'QA guidance'},
               {'note':text_cases(5000),'reason':text_cases(5000)},setup=setup_pending_topic),
        Action('lecturer rejection','/api/topics/2/approve',11,{'status':'rejected','reason':'QA unsuitable scope'},
               {'reason':text_cases(5000,True)}),
        Action('faculty approval','/api/topics/2/faculty-approve',20,{'change_reason':'QA unchanged mentor'},
               {'change_reason':text_cases(5000)},setup=setup_faculty_pending),
        Action('faculty rejection','/api/topics/2/faculty-reject',20,{'note':'QA missing proposal'},
               {'note':text_cases(5000,True)},setup=setup_faculty_pending),
        Action('submission review','/api/submissions/1/review',10,{'status':'revision_required','feedback':'QA clarify the methodology'},
               {'feedback':text_cases(5000,True),'status':[('invalid status','bad'),('object',{})]}),
        Action('submission feedback','/api/submissions/1/feedback',10,{'feedback':'QA detailed feedback'},
               {'feedback':text_cases(5000,True)}),
        Action('faculty submission review','/api/submissions/1/faculty-review',20,{'faculty_status':'revision_required','faculty_feedback':'QA clarify conclusions'},
               {'faculty_feedback':text_cases(5000,True),'faculty_status':[('invalid status','bad'),('object',{})],'approve_topic':boolean_cases()}),
        Action('evidence review','/api/profile/evidence/1/review',10,review,deepcopy(reason_fields),setup=setup_evidence),
        Action('evidence fraud decision','/api/profile/evidence/1/fraud',21,review,deepcopy(reason_fields),setup=setup_evidence),
        Action('automatic council plan','/api/councils/auto-group-topics',20,{'batch_id':1,'max_topics_per_council':5,'apply':False},
               {'batch_id':id_cases(),'max_topics_per_council':[('zero',0),('below minimum',1),('above maximum',11),('fraction',2.5),('boolean',True)],'apply':boolean_cases()},setup=setup_announced_report),
    ]
    for analysis,cols in (('descriptive',['x','y']),('correlation',['x','y']),('reliability',['x','y']),
                          ('chi2',['group','category']),('anova',['group','x'])):
        result.append(Action('analysis '+analysis,'/api/analysis/'+analysis,1,{'dataset_id':'qa_validation.csv','cols':cols},
            {'cols':[('object',{}),('string','xy'),('null',None),('empty',[]),('nested item',[{}]),('unknown column',['missing']),('duplicate columns',['x','x'])]},setup=setup_dataset))
    result += [
        Action('regression analysis','/api/analysis/regression',1,{'dataset_id':'qa_validation.csv','target':'y','predictors':['x']},
               {'target':[('object',{}),('array',[]),('empty',''),('unknown','missing')],
                'predictors':[('object',{}),('string','x'),('empty',[]),('nested item',[{}]),('duplicates',['x','x'])]},setup=setup_dataset),
        Action('dataset cleaning','/api/clean',1,{'dataset_id':'qa_validation.csv','drop_na':True,'drop_duplicates':True},
               {'drop_na':boolean_cases(),'drop_duplicates':boolean_cases()},setup=setup_dataset),
        Action('chart generation','/api/plot',1,{'dataset_id':'qa_validation.csv','plots':[{'cols':['group'],'type':'column'}]},
               {'plots':[('object',{}),('empty',[]),('scalar item',[1]),('missing columns',[{}]),('unknown type',[{'cols':['x'],'type':'bad'}])]},setup=setup_dataset),
        Action('Power BI URL','/api/powerbi/generate_info',1,{'dataset_id':'qa_validation.csv'},
               {'dataset_id':text_cases(255,True)},setup=setup_dataset),
        Action('Word export','/api/generate_doc',1,{'analysis_ii':'QA report'},
               {'col_name':text_cases(),'analysis_ii':text_cases(),'analysis_meth':text_cases(),'analysis_iv':text_cases(),'analysis_v':text_cases(),
                'total_rows':[('object',{}),('negative',-1),('fraction',1.5),('boolean',True)],'stats_data':[('array',[]),('scalar','bad')]}),
        Action('analysis assistant','/api/assistant',1,{'dataset_id':'qa_validation.csv','cols':['x'],'prompt':'QA explain these data'},
               {'cols':[('object',{}),('nested item',[{}])],'prompt':text_cases(10000,True),'model':text_cases(100)},setup=setup_assistant),
    ]
    for action in result:
        if 'dataset_id' in action.payload:
            action.fields['dataset_id'] = text_cases(255,True)+[('path traversal','../outside.csv'),('unknown dataset','qa_missing_dataset.csv')]
    by_name = {action.name:action for action in result}
    by_name['profile'].fields.update({
        'gpa':[('negative',-0.01),('above four',4.01),('boolean',True),('object',{}),('array',[]),
               ('not numeric','invalid'),('NaN','NaN'),('infinite','Infinity')],
        'dob':text_cases(10)+[('invalid date','31/02/2000'),('wrong format','2000-01-01'),
                             ('future','01/01/2100'),('too young','01/01/2020'),('too old','01/01/1900')],
        'email':by_name['profile'].fields['email']+[(kind,value) for kind,value in (
            ('missing host','qa@'),('missing local','@example.edu'),('double dot','qa..one@example.edu'),
            ('invalid host','qa@-example.edu'),('empty host label','qa@example..edu'))],
        'phone':by_name['profile'].fields['phone']+[(kind,value) for kind,value in (
            ('no digits','--------'),('misplaced plus','090+123456'),('too few digits','123-4567'),
            ('unbalanced parentheses','(0901234567'))],
    })
    by_name['profile settings'].fields['research_directions'] += [('too many',['AI']*21),('long item',['x'*121])]
    for name in ('account creation','registration'):
        action = by_name[name]
        minimum = 12 if name=='account creation' else 8
        action.fields['password'] = text_cases(256,True)+[('too short','x'*(minimum-1))]
        action.fields['username'] += [('below minimum','ab'),('invalid characters','qa name'),('duplicate case','QA1')]
        action.fields['email'] += [('duplicate case','QA1@EXAMPLE.INVALID')]
        action.fields['student_id'] += [('duplicate existing student','SV0001')]
    by_name['achievement'].fields['achieved_on'] = text_cases(10)+[
        ('invalid date','2026-02-30'),('future',(now_local()+timedelta(days=1)).strftime('%Y-%m-%d')),
        ('below minimum','1949-12-31'),('wrong format','01/01/2020')]
    by_name['achievement'].fields['year'] += [('old year','1949'),('future year',str(now_local().year+1))]
    by_name['batch creation'].fields['end_date'] += [('equal start',future),('before start','2000-01-01')]
    by_name['batch creation'].fields['submission_deadline'] = text_cases(30)+[
        ('before start','2000-01-01'),('after end','2029-01-01'),('invalid date','2027-02-30')]
    by_name['batch creation'].fields['academic_year'] += [('not consecutive','2027-2029'),('duplicate active','2026-2027')]
    for name in ('batch creation','rubric','progress round'):
        by_name[name].fields['name'] += [('below minimum length','aa')]
    by_name['council'].fields['name'] += [('below minimum length','abcd')]
    for name in ('milestone','progress round'):
        by_name[name].fields['deadline'] = text_cases(30,True)+[('past','2000-01-01T12:00'),('invalid','2026-02-30T12:00')]
    by_name['calendar'].fields['start_time'] = text_cases(30,True)+[
        ('past','2000-01-01T09:00'),('date without time',future),('before office hours',future+'T07:29')]
    by_name['calendar'].fields['end_time'] = text_cases(30,True)+[
        ('equal start',future+'T09:00'),('before start',future+'T08:59'),('after office hours',future+'T17:31'),
        ('overnight',(datetime.now()+timedelta(days=21)).strftime('%Y-%m-%d')+'T09:00')]
    by_name['council'].fields.update({
        'meeting_date':text_cases(10,True)+[('past','2000-01-01'),('invalid date','2026-02-30')],
        'meeting_time':text_cases(8,True)+[('invalid time','24:00')],
    })
    by_name['group member'].fields['student_id'] += [('lecturer',10),('unknown student',999999)]
    by_name['topic registration'].fields['members'] += [('duplicates',[6,6]),('mixed duplicate IDs',[6,'6'])]
    by_name['progress round'].fields['topic_ids'] += [('duplicate topics',[1,1]),('mixed duplicate IDs',[1,'1']),('empty',[])]
    by_name['group mentor'].fields['mentor_id'] += [('student role',1),('unknown mentor',999999)]
    by_name['grading'].fields['total_score'] = [('boolean',True),('negative',-1),('over maximum',11),
        ('mismatch',7),('NaN',float('nan')),('object',{}),('array',[])]
    by_name['rubric'].fields['criteria_json'] += [
        ('duplicate criteria',[{'id':1,'name':'A','max_score':5},{'id':1,'name':'B','max_score':5}]),
        ('total below ten',[{'id':1,'name':'A','max_score':9}]),
        ('missing maximum',[{'id':1,'name':'A'}]),
        ('invalid weight',[{'id':1,'name':'A','max_score':10,'weight':99}])]
    for name in ('evidence review','evidence fraud decision'):
        by_name[name].fields['reason'] += [('empty rich text','<p><br></p>')]
    by_name['evidence review'].fields.update({
        'decision':[('invalid','official'),('object',{}),('empty','')],
        'method':[('invalid','automatic'),('object',{}),('empty','')],
    })
    result += [
        Action('legacy calendar','/api/calendar/meetings',1,by_name['calendar'].payload,
               deepcopy(by_name['calendar'].fields)),
        Action('lecturer own interests','/api/profile/10',10,{'research_interests':['AI']},
               {'research_interests':[('object',{}),('number',1),('boolean',True),('nested',[{}]),
                   ('too many',[str(i) for i in range(21)]),('too long',['x'*121])]},'PUT'),
        Action('idea assistant','/api/ai/chat-ideas',1,{'message':'QA suggest a research topic','history':[]},
               {'message':text_cases(6000,True),'history':[('object',{}),('string','bad'),('null',None),
                   ('invalid item',[1]),('wrong role',[{'role':'system','content':'bad'}]),
                   ('invalid content',[{'role':'user','content':{}}]),
                   ('too many',[{'role':'user','content':'QA'}]*31)]},setup=setup_ideas),
        Action('mentor reassignment','/api/assignment/reassign',20,
               {'topic_id':1,'new_mentor_id':11,'confirm_approved':True,'reason':'QA change mentor'},
               {'topic_id':id_cases(),'new_mentor_id':id_cases(),'confirm_approved':boolean_cases(),'reason':text_cases(300)}),
        Action('Word statistical table','/api/generate_doc',1,{'stats_type':'descriptive','stats_data':{'stats':[
            {'column':'x','n':20,'mean':10.5,'median':10.5,'std':5.9,'min':1,'max':20,'skewness':0,'kurtosis':-1.2}]}},
            {'stats_type':[('unknown','unsupported')],'stats_data':[('array',[]),('scalar',1),
                ('wrong rows',{'stats':{}}),('wrong row',{'stats':[1]}),('missing cells',{'stats':[{}]})],
             'image':[('invalid base64','bad'),('not pixels','data:image/png;base64,SGVsbG8=')]}),
        Action('legacy JWT chat','/api/chat/messages',1,{'text':'QA private note','receiver_id':2},
               {'text':text_cases(10000,True),'receiver_id':id_cases()},headers=jwt_headers),
        Action('legacy JWT profile','/api/students/profile',1,{'bio':'QA introduction','phone':'0901234567'},
               {'bio':text_cases(5000),'phone':text_cases(20)},'PUT',headers=jwt_headers),
    ]
    return [action for action in result if action.name not in ('evidence review','evidence fraud decision')]


def run_case(action, field=None, label='valid', value=None, *, omit=False, valid=False):
    row = {'feature':action.name,'method':action.method,'path':action.path,'field':field,'input_case':label}
    try:
        seed()
        with ExitStack() as stack:
            if action.setup:
                context = action.setup()
                if context is not None:
                    stack.enter_context(context)
            payload = deepcopy(action.payload)
            if field:
                if omit:
                    payload.pop(field,None)
                else:
                    payload[field] = value
            before = database_state()
            headers = action.headers() if callable(action.headers) else action.headers
            response = client(action.user).open(action.path, method=action.method, json=payload,headers=headers)
        row['http_status'] = response.status_code
        if field and not valid:
            assert response.status_code in (400,401,403,404,409,413,415,422), f'Invalid field accepted or failed with HTTP {response.status_code}'
            db.session.rollback()
            after = database_state()
            changed = [name for name in before if before[name] != after[name]]
            assert not changed, f'Rejected request committed changes to {changed}'
        else:
            assert response.status_code in action.valid_codes, f'Valid control failed with HTTP {response.status_code}: {response.get_json(silent=True)}'
        row['status'] = 'PASS'
    except Exception as error:
        db.session.rollback()
        row.update(status='FAIL',error=str(error)[:1200])
    RESULTS.append(row)


def contract_cases():
    """Malformed bodies on every registered write API, including compatibility routes."""
    invalid_bodies = [('JSON null','null'),('JSON list','[]'),('JSON number','1'),
                      ('JSON boolean','true'),('JSON string','"value"'),('malformed JSON','{"field":')]
    for rule in sorted(app.url_map.iter_rules(),key=lambda rule:rule.rule):
        if not rule.rule.startswith('/api/'):
            continue
        for method in sorted(rule.methods & {'POST','PUT','PATCH','DELETE'}):
            path = re.sub(r'<(?:[^:>]+:)?[^>]+>','1',rule.rule)
            for label,body in invalid_bodies:
                row = dict(feature='JSON contract: '+rule.endpoint,method=method,path=path,
                           field='request body',input_case=label)
                try:
                    seed()
                    before = database_state()
                    response = client(21).open(path,method=method,data=body,content_type='application/json')
                    row['http_status'] = response.status_code
                    assert response.status_code == 400, f'Malformed JSON returned HTTP {response.status_code}'
                    db.session.rollback()
                    assert database_state()==before,'Malformed JSON changed committed records'
                    row['status'] = 'PASS'
                except Exception as error:
                    db.session.rollback()
                    row.update(status='FAIL',error=str(error)[:1200])
                RESULTS.append(row)


def retry_cases():
    def check(name,operation):
        row = dict(feature=name,field='request sequence',input_case='duplicate and retry')
        try:
            seed()
            operation()
            row['status'] = 'PASS'
        except Exception as error:
            db.session.rollback()
            row.update(status='FAIL',error=str(error)[:1200])
        RESULTS.append(row)

    future = (datetime.now()+timedelta(days=20)).strftime('%Y-%m-%d')
    payload = {'title':'QA appointment','topic_id':1,'start_time':future+'T09:00','end_time':future+'T10:00'}
    def appointment_retry():
        first = client(1).post('/api/calendar/events',json=payload)
        assert first.status_code==201
        before = database_state()
        second = client(1).post('/api/calendar/events',json=payload)
        assert second.status_code==200 and first.json['meeting_id']==second.json['meeting_id']
        assert database_state()==before,'Retry created duplicate records or notifications'
    def changed_appointment():
        first = client(1).post('/api/calendar/events',json=payload)
        second = client(1).post('/api/calendar/events',json=dict(payload,title='QA different meeting'))
        assert second.status_code in (201,409),'Changed request was reported as a duplicate success'
        if second.status_code==201:
            assert first.json['meeting_id']!=second.json['meeting_id']
    def approval_retry():
        setup_meeting()
        first = client(10).put('/api/calendar/events/1/status',json={'status':'approved'})
        assert first.status_code==200
        before = database_state()
        second = client(10).put('/api/calendar/events/1/status',json={'status':'approved'})
        assert second.status_code==200 and database_state()==before,'Duplicate response sent more notifications'
    def duplicate_student_constraint():
        from sqlalchemy.exc import IntegrityError
        before = database_state()
        db.session.add(User(username='qa_duplicate_student',email='duplicate@example.invalid',full_name='QA duplicate',
                            role='student',password_hash=PASSWORD_HASH,student_id=' sv0001 '))
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
        else:
            raise AssertionError('Database allowed a duplicate student identifier')
        assert database_state()==before
    def official_statistics_exports():
        setup_dataset()
        for kind,payload in (('descriptive',{'cols':['x','y']}),('correlation',{'cols':['x','y']}),
            ('chi2',{'cols':['group','category']}),('anova',{'cols':['group','x']}),
            ('reliability',{'cols':['x','y']}),('regression',{'target':'y','predictors':['x']})):
            analysis = client(1).post('/api/analysis/'+kind,json=dict(payload,dataset_id='qa_validation.csv'))
            assert analysis.status_code==200,(kind,analysis.json)
            exported = client(1).post('/api/generate_doc',json={'stats_type':kind,'stats_data':analysis.json})
            assert exported.status_code==200,(kind,exported.get_json(silent=True))
            from docx import Document
            assert Document(io.BytesIO(exported.data)).tables
    def chart_category_ticks():
        import warnings
        import pandas as pd
        from API.main import plot_column
        with warnings.catch_warnings():
            warnings.filterwarnings('error',message='set_ticklabels.*')
            figure = plot_column(pd.DataFrame({'qa_values':[2,2,7,9]}),['qa_values'])
            figure.canvas.draw()
        axis = figure.axes[0]
        assert list(axis.get_xticks())==[0,1,2]
        assert [label.get_text() for label in axis.get_xticklabels()]==['2','7','9']
        assert [bar.get_height() for bar in axis.patches]==[2,1,1]
        from matplotlib import pyplot
        pyplot.close(figure)
    check('appointment retry is idempotent',appointment_retry)
    check('changed appointment is distinguished',changed_appointment)
    check('appointment approval retry is idempotent',approval_retry)
    check('student identifier database constraint',duplicate_student_constraint)
    check('all six analysis results export to Word',official_statistics_exports)
    check('column chart labels use explicit tick positions',chart_category_ticks)


def boundary_cases():
    """Accepted boundaries alongside negative cases so guards cannot reject everything."""
    by_name = {action.name:action for action in actions()}
    for name,field,limit in (
        ('profile','full_name',100),('profile','bio',5000),('profile','address',255),
        ('account creation','username',50),('account creation','password',256),
        ('registration','username',50),('registration','password',256),
        ('achievement','name',200),('achievement','description',5000),
        ('experience','project_name',200),('skill','name',100),
        ('group creation','name',100),('topic registration','name',200),
        ('batch creation','name',100),('milestone','name',100),
        ('calendar','title',200),('council','name',255),('rubric','name',100),
        ('group message','content',10000),('private message','content',10000)):
        run_case(by_name[name],field,'exact maximum accepted','x'*limit,valid=True)
    for value in (0,4,'0','4','3.08'):
        run_case(by_name['profile'],'gpa',f'valid GPA {value}',value,valid=True)
    for value in (1,50):
        run_case(by_name['profile settings'],'quota',f'quota boundary {value}',value,valid=True)
    for value in (0,100):
        run_case(by_name['progress'],'percentage',f'progress boundary {value}',value,valid=True)
    for name,minimum in (('registration',8),('account creation',12)):
        run_case(by_name[name],'password','minimum password length accepted','x'*minimum,valid=True)
    for field in ('reference_code','issuer'):
        run_case(by_name['achievement'],field,'optional omitted value accepted','',valid=True)


def extreme_numeric_cases():
    by_name = {action.name:action for action in actions()}
    for name,field,value in (
        ('profile','gpa',10**1000),('rubric','total_score',10**1000),
        ('rubric','criteria_json',[{'id':1,'name':'Quality','max_score':10**1000}]),
        ('grading','total_score',10**1000),('grading','criteria_scores',{'1':10**1000})):
        run_case(by_name[name],field,'excessively large integer',value)
    for value in (0,0.25,10):
        action = deepcopy(by_name['grading'])
        action.payload['criteria_scores'] = {'1':value}
        run_case(action,'total_score','valid finite score '+str(value),value,valid=True)


def run_upload_case(name, path, user, payload, files, *, valid=False, setup=None, fail_commit=False):
    row = {'feature':name,'method':'POST','path':path,'field':'file',
           'input_case':'commit failure cleanup' if fail_commit else 'valid file' if valid else 'invalid file',
           'filenames':[filename for _,filename,_ in files]}
    previous_root = app.config['UPLOAD_FOLDER']
    import API.routes.chat as chat_routes
    previous_chat_root = chat_routes.UPLOAD_FOLDER
    try:
        seed()
        if setup:
            setup()
        with TemporaryDirectory(prefix='validation-upload-',dir=QA) as directory:
            root = Path(directory).resolve()
            assert root.parent == QA.resolve()
            app.config['UPLOAD_FOLDER'] = str(root)
            chat_routes.UPLOAD_FOLDER = str(root/'chat')
            before = database_state()
            data = dict(payload)
            for key,filename,raw in files:
                file = (io.BytesIO(raw),filename)
                if key in data:
                    if not isinstance(data[key],list):
                        data[key] = [data[key]]
                    data[key].append(file)
                else:
                    data[key] = file
            with ExitStack() as stack:
                if fail_commit:
                    stack.enter_context(patch.object(db.session,'commit',side_effect=RuntimeError('QA injected commit failure')))
                response = client(user).post(path,data=data,content_type='multipart/form-data')
            row['http_status'] = response.status_code
            if valid:
                assert response.status_code in (200,201), f'Valid file rejected: {response.status_code}: {response.get_json(silent=True)}'
            else:
                expected = (500,) if fail_commit else (400,413,415,422)
                assert response.status_code in expected, f'Unexpected upload HTTP {response.status_code}'
                db.session.rollback()
                after = database_state()
                assert before == after, 'Invalid upload changed database records'
                assert not [item for item in root.rglob('*') if item.is_file()], 'Rejected upload left files behind'
        row['status'] = 'PASS'
    except Exception as error:
        db.session.rollback()
        row.update(status='FAIL',error=str(error)[:1200])
    finally:
        app.config['UPLOAD_FOLDER'] = previous_root
        chat_routes.UPLOAD_FOLDER = previous_chat_root
    RESULTS.append(row)


def upload_cases():
    endpoints = [
        ('report upload','/api/submissions/upload',1,{'topic_id':'1','type':'outline'},'file',None),
        ('official template','/api/documents/templates',20,{'name':'QA template'},'file',None),
        ('council minutes','/api/councils/1/upload-minutes',20,{},'file',setup_council),
        ('council decision','/api/councils/1/upload-decision',20,{},'file',setup_council),
        ('group chat attachment','/api/chat/1/upload',1,{},'file',None),
        ('private chat attachment','/api/chat/private/2/upload',1,{},'file',None),
        ('transcript upload','/api/user/upload-transcript',1,{},'file',None),
        ('legacy transcript upload','/api/students/upload-transcript',1,{},'transcript',None),
        ('review attachment','/api/submissions/1/review',10,{'status':'revision_required','feedback':'QA detailed feedback'},'feedback_file',None),
    ]
    for name,path,user,payload,key,setup in endpoints:
        run_upload_case(name,path,user,payload,[(key,'qa.pdf',qa_pdf_bytes())],valid=True,setup=setup)
        for filename,raw in [('empty.pdf',b''),('disguised.pdf',b'<p>Not a PDF document</p>'),('disguised.png',b'Not an image')]:
            run_upload_case(name,path,user,payload,[(key,filename,raw)],setup=setup)
        if name in ('report upload','official template','council minutes','council decision','review attachment'):
            run_upload_case(name,path,user,payload,[(key,'qa.pdf',qa_pdf_bytes())],setup=setup,fail_commit=True)
    run_upload_case('empty CSV dataset','/api/upload',1,{},[('file','empty.csv',b'')])
    run_upload_case('header-only CSV dataset','/api/upload',1,{},[('file','empty.csv',b'x,y\n')])
    run_upload_case('invalid XLSX dataset','/api/upload',1,{},[('file','invalid.xlsx',b'Not an Excel workbook')])
    run_upload_case('invalid SAV dataset','/api/upload',1,{},[('file','invalid.sav',b'Not SPSS data')])
    run_upload_case('valid CSV dataset','/api/upload',1,{},[('file','data.csv',b'x,y\n1,2\n3,4\n')],valid=True)
    future = (datetime.now()+timedelta(days=20)).strftime('%Y-%m-%d')
    batch = {'name':'QA batch documents','academic_year':'2028-2029','start_date':future,'end_date':'2029-06-30'}
    run_upload_case('batch guidance','/api/batches',20,batch,[('guidance_doc','qa.pdf',qa_pdf_bytes())],valid=True)
    run_upload_case('batch guidance fake PDF','/api/batches',20,batch,[('guidance_doc','fake.pdf',b'Not PDF')])
    run_upload_case('batch guidance commit failure','/api/batches',20,batch,[('guidance_doc','qa.pdf',qa_pdf_bytes())],fail_commit=True)
    run_upload_case('multiple batch guidance atomicity','/api/batches',20,batch,
        [('guidance_doc','first.pdf',qa_pdf_bytes()),('guidance_doc','invalid.exe',b'invalid format')])
    run_upload_case('invalid review with attachment atomicity','/api/submissions/1/review',10,
        {'status':'revision_required','feedback':''},[('feedback_file','qa.pdf',qa_pdf_bytes())])


def save_results():
    summary = dict(Counter(row['status'] for row in RESULTS))
    output = {'summary':summary,'cases':RESULTS}
    (QA/'validation-results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    columns = ['feature','method','path','field','input_case','http_status','status','error']
    with (QA/'validation-cases.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=columns,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(RESULTS)
    print(json.dumps({'summary':summary,'failures':[row for row in RESULTS if row['status']=='FAIL']},ensure_ascii=False,indent=2))
    write_inventory()
    return int(summary.get('FAIL',0)>0)


def write_inventory():
    """Trace cases to request fields and inventory the browser's native constraints."""
    import ast
    import inspect
    from html.parser import HTMLParser
    from input_validation import SCHEMAS,REQUIRED_FIELDS
    routes = []
    adapter = app.url_map.bind('localhost')
    endpoint_cases = {}
    for row in RESULTS:
        if not row.get('path'):
            continue
        try:
            endpoint = adapter.match(row['path'],method=row.get('method','POST'))[0]
        except Exception:
            continue
        endpoint_cases.setdefault(endpoint,[]).append(row)
    for route in sorted(app.url_map.iter_rules(),key=lambda route:route.rule):
        methods = sorted(route.methods & {'POST','PUT','PATCH','DELETE'})
        if not route.rule.startswith('/api/') or not methods:
            continue
        view = inspect.unwrap(app.view_functions[route.endpoint])
        keys = set(SCHEMAS.get(route.endpoint,{}))
        keys.update(row['field'] for row in endpoint_cases.get(route.endpoint,[])
                    if row.get('field') and row['field']!='request body')
        try:
            source = inspect.getsource(view)
            for node in ast.walk(ast.parse(source)):
                if (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
                        and node.func.attr in ('get','getlist') and node.args
                        and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str)):
                    owner = node.func.value
                    if isinstance(owner,ast.Name) and owner.id in ('data','d','payload') or isinstance(owner,ast.Attribute) and owner.attr in ('form','files','json'):
                        keys.add(node.args[0].value)
                if (isinstance(node,ast.Subscript) and isinstance(node.value,ast.Name)
                        and node.value.id in ('data','d','payload') and isinstance(node.slice,ast.Constant)
                        and isinstance(node.slice.value,str)):
                    keys.add(node.slice.value)
        except (OSError,TypeError,IndentationError):
            pass
        for key in sorted(keys) or ['(action without fields)']:
            policy = SCHEMAS.get(route.endpoint,{}).get(key)
            checks = [row for row in endpoint_cases.get(route.endpoint,[]) if row.get('field')==key]
            source_file = inspect.getsourcefile(view)
            source_name = str(Path(source_file).relative_to(ROOT)).replace('\\','/') if source_file else '(generated view)'
            routes.append(dict(path=route.rule,methods=' '.join(methods),endpoint=route.endpoint,field=key,
                required_key=key in REQUIRED_FIELDS.get(route.endpoint,()),
                policy=policy.kind if policy else 'controller / shared helper',
                max_length=policy.maximum if policy else None,
                explicit_cases=len(checks),passed=sum(row['status']=='PASS' for row in checks),
                source=source_name))
    with (QA/'validation-field-inventory.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(routes[0]))
        writer.writeheader();writer.writerows(routes)
    class FormInventory(HTMLParser):
        def handle_starttag(self,tag,attrs):
            if tag not in ('input','select','textarea'):
                return
            data = dict(attrs)
            if data.get('type') in ('hidden','submit','button','checkbox','radio'):
                return
            forms.append(dict(template=self.template,element=tag,id=data.get('id'),name=data.get('name'),
                type=data.get('type','text'),required='required' in data,maxlength=data.get('maxlength'),
                minimum=data.get('min'),maximum=data.get('max'),step=data.get('step'),accept=data.get('accept')))
    forms = []
    for file in sorted((ROOT/'templates').rglob('*.html')):
        parser = FormInventory()
        parser.template = str(file.relative_to(ROOT)).replace('\\','/')
        parser.feed(file.read_text(encoding='utf-8'))
    with (QA/'validation-form-inventory.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(forms[0]))
        writer.writeheader();writer.writerows(forms)
    (QA/'validation-coverage.json').write_text(json.dumps(dict(
        write_api_routes=len({(row['path'],row['methods']) for row in routes}),
        request_fields=len(routes),form_controls=len(forms),
        tested_feature_controls=sum(row.get('input_case') in ('valid','valid file') for row in RESULTS),
        limitation='Source/form inventory does not imply every field has a browser interaction test. See explicit_cases per field; shared business, file and authorization cases also run in the other QA suites.'),
        ensure_ascii=False,indent=2),encoding='utf-8')


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--section',choices=('all','fields','files','contracts'),default='all')
    parser.add_argument('--recheck-features',nargs='+',help='Replace selected feature cases in an existing full result artifact')
    options = parser.parse_args()
    from scripts.migrate_schema import migrate
    with app.app_context():
        migrate(db.engine,db.metadata,apply=True)
        if options.recheck_features:
            selected=set(options.recheck_features)
            available={action.name:action for action in actions()}
            if selected-set(available):raise ValueError('Unknown feature')
            prior=json.loads((QA/'validation-results.json').read_text(encoding='utf-8'))['cases']
            RESULTS.extend(row for row in prior if row['feature'] not in selected)
            from input_validation import REQUIRED_FIELDS
            for name in options.recheck_features:
                action=available[name]
                run_case(action)
                for field,cases in action.fields.items():
                    for label,value in cases:run_case(action,field,label,value)
                endpoint=app.url_map.bind('localhost').match(action.path,method=action.method)[0]
                for field in REQUIRED_FIELDS.get(endpoint,()):
                    if field in action.payload:run_case(action,field,'missing required key',omit=True)
            if 'council' in selected:
                run_case(available['council'],'name','exact maximum accepted','x'*255,valid=True)
            return save_results()
        if options.section in ('all','fields'):
            from input_validation import REQUIRED_FIELDS
            for action in actions():
                run_case(action)
                for field, cases in action.fields.items():
                    for label,value in cases:
                        run_case(action,field,label,value)
                endpoint = app.url_map.bind('localhost').match(action.path,method=action.method)[0]
                for field in REQUIRED_FIELDS.get(endpoint,()):
                    if field in action.payload:
                        run_case(action,field,'missing required key',omit=True)
                print(json.dumps({'feature':action.name,'completed':len(RESULTS)},ensure_ascii=False),flush=True)
            retry_cases()
            boundary_cases()
            extreme_numeric_cases()
        if options.section in ('all','files'):
            upload_cases()
        if options.section in ('all','contracts'):
            contract_cases()
        return save_results()


if __name__ == '__main__':
    raise SystemExit(main())
