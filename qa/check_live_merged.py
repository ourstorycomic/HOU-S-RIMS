"""Read-only smoke against the local test copy; credentials never enter the report."""
import json
import urllib.parse
import urllib.request
import http.cookiejar
from pathlib import Path

QA=Path(__file__).resolve().parent
BASE='http://127.0.0.1:5000'
accounts=json.loads((QA/'project-test-accounts.json').read_text(encoding='utf-8'))
cases=[]
routes={
    'student':['/student/profile','/student/submit','/api/notifications'],
    'lecturer':['/lecturer/dashboard','/lecturer/progress','/api/submission-rounds'],
    'faculty':['/faculty/report-rounds','/faculty/topics','/api/submission-rounds/options'],
    'admin':['/admin','/faculty/report-rounds'],
}
for role,paths in routes.items():
    account=next(row for row in accounts if row['role'].lower()==role)
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    try:
        data=urllib.parse.urlencode({'username':account['username'],'password':'123456'}).encode()
        with opener.open(BASE+'/login',data=data,timeout=30) as response:
            assert response.status==200 and urllib.parse.urlsplit(response.url).path!='/login'
        cases.append(dict(case=role+' existing account login',status='PASS'))
        for path in paths:
            with opener.open(BASE+path,timeout=30) as response:
                assert response.status==200 and urllib.parse.urlsplit(response.url).path!='/login'
            cases.append(dict(case=role+' '+path,status='PASS',http_status=200))
    except Exception as error:
        cases.append(dict(case=role+' local smoke',status='FAIL',error=str(error)))
summary={status:sum(row['status']==status for row in cases) for status in ('PASS','FAIL')}
(QA/'live-merged-smoke.json').write_text(json.dumps(dict(summary=summary,cases=cases),indent=2),encoding='utf-8')
print(json.dumps(summary))
raise SystemExit(bool(summary['FAIL']))
