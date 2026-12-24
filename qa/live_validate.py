"""Check the local manual-test server, with no successful business mutations."""
import http.cookiejar
import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

BASE = 'http://127.0.0.1:5000'
rows = []
for role,username,path in [('student','student1','/student/profile'),
                           ('lecturer','lecturer1','/lecturer'),
                           ('faculty','faculty1','/faculty/lecturers'),
                           ('admin','admin','/admin')]:
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    result=opener.open(urllib.request.Request(BASE+'/login',data=urllib.parse.urlencode(
        {'username':username,'password':'123456'}).encode()),timeout=20)
    assert '/login' not in result.url,(role,'login failed')
    page=opener.open(BASE+path,timeout=20)
    assert page.status==200,(role,page.status)
    source=page.read().decode('utf8')
    rows.append({'case':role+' login and page','status':'PASS','http_status':page.status})
    if role=='faculty':
        assert 'id="editLecQuota" min="1" max="50" step="1" required' in source
        payload={'name':[],'start_date':'2027-01-01','end_date':'2027-06-30'}
        try:
            opener.open(urllib.request.Request(BASE+'/api/batches',data=json.dumps(payload).encode(),
                headers={'Content-Type':'application/json'}),timeout=20)
        except urllib.error.HTTPError as error:
            assert error.code==400
            rows.append({'case':'live rejects batch array name','status':'PASS','http_status':error.code})
        else:
            raise AssertionError('Invalid live batch was accepted')
for asset in ('assets/js/rich_text.js','assets/js/portal.js','assets/js/app.js','assets/css/profile_evidence.css'):
    response=urllib.request.urlopen(BASE+'/static/'+asset,timeout=20)
    assert response.status==200
    rows.append({'case':'serves '+asset,'status':'PASS','http_status':response.status})
output={'summary':{'PASS':len(rows)},'cases':rows}
Path(__file__).with_name('live-validation-smoke.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'summary':output['summary']},ensure_ascii=False))
