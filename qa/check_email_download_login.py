"""Email-file navigation, safe login return paths and unchanged download permissions."""
import os
os.environ.setdefault('HOU_QA_DATABASE_NAME','email-download-login.sqlite.db')
from check_submission_rounds import *
from urllib.parse import urlsplit,parse_qs,quote
from lxml import html
from security import safe_login_next

BROWSER_HEADERS={'Accept':'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Sec-Fetch-Mode':'navigate','Sec-Fetch-Dest':'document',
    'User-Agent':'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1'}


def document_fixture(publish=True):
    rid=make(False);raw=qa_pdf_bytes()
    response=req(client(20),'POST',f'/api/submission-rounds/{rid}/documents',
        data={'kind':'template','files':(io.BytesIO(raw),'Biểu mẫu QA điện thoại.pdf')})
    expect(response,[201]);url=response.json['round']['documents'][0]['url']
    if publish:expect(req(client(20),'POST',f'/api/submission-rounds/{rid}/publish',json={}),[200])
    return url,raw,rid


def login_return(response,target):
    expect(response,[302]);location=urlsplit(response.headers['Location'])
    assert not location.netloc and location.path=='/login'
    assert parse_qs(location.query).get('next')==[target]
    return response.headers['Location']


def fresh_mobile_download_survives_failed_login_and_returns_to_file():
    url,raw,_=document_fixture();target=url+'?source=email&version=1';visitor=client()
    location=login_return(req(visitor,'GET',target,headers=BROWSER_HEADERS),target)
    page=req(visitor,'GET',location);expect(page,[200]);tree=html.fromstring(page.data)
    assert tree.xpath('//form/input[@name="next"]/@value')==[target]
    assert 'Đăng nhập để tiếp tục' in tree.text_content()
    failed=req(visitor,'POST','/login',data={'username':'qa1','password':'wrong','next':target});expect(failed,[200])
    assert html.fromstring(failed.data).xpath('//input[@name="next"]/@value')==[target]
    logged=req(visitor,'POST','/login',data={'username':'qa1','password':PASSWORD,'next':target});expect(logged,[302])
    assert logged.headers['Location']==target
    response=req(visitor,'GET',logged.headers['Location'],headers=BROWSER_HEADERS);expect(response,[200])
    assert response.data==raw and response.mimetype=='application/pdf'
    assert response.headers['Content-Disposition'].startswith('attachment;') and '.pdf' in response.headers['Content-Disposition']
    response.close()
    part=req(visitor,'GET',url,headers={**BROWSER_HEADERS,'Range':'bytes=0-15'});expect(part,[206])
    assert part.data==raw[:16];part.close()


def navigation_headers_do_not_change_api_or_fetch_errors():
    url,_,_=document_fixture()
    for headers in (BROWSER_HEADERS,{'Accept':'text/html'},
                    {'Accept':'*/*','Sec-Fetch-Mode':'navigate'},
                    {'Accept':'*/*','Sec-Fetch-Dest':'document'}):
        login_return(req(client(),'GET',url,headers=headers),url)
    for headers in ({},{'Accept':'application/json'},
                    {'Accept':'application/json','Sec-Fetch-Mode':'navigate'},
                    {'Accept':'text/html','Sec-Fetch-Mode':'cors'},
                    {'Accept':'text/html','X-Requested-With':'XMLHttpRequest'}):
        response=req(client(),'GET',url,headers=headers);expect(response,[401])
        assert response.is_json and not response.headers.get('Location')
    expect(req(client(),'HEAD',url,headers=BROWSER_HEADERS),[401])
    response=req(client(),'GET','/api/notifications',headers=BROWSER_HEADERS);expect(response,[401]);assert response.is_json


def authorized_roles_keep_the_original_pdf():
    url,raw,_=document_fixture()
    for uid in (1,2,10,20,21):
        response=req(client(uid),'GET',url,headers=BROWSER_HEADERS);expect(response,[200])
        assert response.data==raw and response.mimetype=='application/pdf';response.close()
    response=req(client(1),'GET','/login',query_string={'next':url});expect(response,[302]);assert response.headers['Location']==url


def wrong_accounts_drafts_and_missing_files_are_not_exposed():
    url,_,_=document_fixture();outsiders()
    for uid in (3,11,30):
        response=req(client(uid),'GET',url,headers=BROWSER_HEADERS);expect(response,[403])
        assert response.mimetype=='text/html' and not response.headers.get('Content-Disposition')
        response=req(client(uid),'GET',url,headers={'Accept':'application/json'});expect(response,[403]);assert response.is_json
    missing='/api/submission-rounds/documents/999999/download'
    response=req(client(1),'GET',missing,headers=BROWSER_HEADERS);expect(response,[404]);assert response.mimetype=='text/html'
    response=req(client(1),'GET',missing,headers={'Accept':'application/json'});expect(response,[404]);assert response.is_json
    draft,raw,_=document_fixture(False)
    expect(req(client(1),'GET',draft,headers=BROWSER_HEADERS),[403])
    response=req(client(20),'GET',draft,headers=BROWSER_HEADERS);expect(response,[200]);assert response.data==raw;response.close()


def retired_documents_keep_history_permissions():
    url,raw,_=document_fixture()
    response=req(client(20),'POST',url.replace('/download','/retire'),json={'reason':'QA retire old document'});expect(response,[200])
    expect(req(client(1),'GET',url,headers=BROWSER_HEADERS),[403])
    response=req(client(20),'GET',url,headers=BROWSER_HEADERS);expect(response,[200]);assert response.data==raw;response.close()


def private_batch_guidance_uses_the_same_login_return():
    from storage import upload_directory
    raw=qa_pdf_bytes();name='qa-email-guidance.pdf';path=upload_directory('batches')/name
    path.write_bytes(raw);db.session.get(Batch,1).guidance_doc=name;db.session.commit()
    target='/static/uploads/batches/'+name;visitor=client()
    login_return(req(visitor,'GET',target,headers=BROWSER_HEADERS),target)
    expect(req(visitor,'GET',target,headers={'Accept':'image/*','Sec-Fetch-Mode':'no-cors','Sec-Fetch-Dest':'image'}),[401])
    logged=req(visitor,'POST','/login',data={'username':'qa1','password':PASSWORD,'next':target});expect(logged,[302])
    response=req(visitor,'GET',logged.headers['Location'],headers=BROWSER_HEADERS);expect(response,[200])
    assert response.data==raw and response.mimetype=='application/pdf';response.close()


def unsafe_next_values_cannot_leave_the_site_or_loop():
    rejected=['https://example.invalid/file','http://localhost/student','//example.invalid/file',
        'javascript:alert(1)','\\\\example.invalid/file','/\\example.invalid/file','/%5cexample.invalid',
        '/%2fexample.invalid','/%252fexample.invalid','/%255cexample.invalid','/\r\nLocation: https://example.invalid',
        '/%0d%0aLocation:%20https://example.invalid',' //example.invalid','/student\t',
        '/login','/login?next=/student','/logout','/student/../logout','/%6cogin','/./login',
        '/'+'a'*2048]
    for target in rejected:
        assert safe_login_next(target) is None,target
        visitor=client()
        response=req(visitor,'POST','/login',data={'username':'qa1','password':PASSWORD,'next':target});expect(response,[302])
        assert response.headers['Location']=='/student',target
        response=req(visitor,'GET','/login',query_string={'next':target});expect(response,[302])
        assert response.headers['Location']=='/student',target


def safe_paths_keep_queries_and_form_values_are_escaped():
    for target in ('/','/student/submit?round_id=1&tab=files','/api/submission-rounds/documents/1/download?source=email',
                   '/student?title='+quote('Đề cương tiến độ')):
        assert safe_login_next(target)==target
        response=req(client(),'GET','/login',query_string={'next':target});expect(response,[200])
        assert html.fromstring(response.data).xpath('//input[@name="next"]/@value')==[target]
    target='/student?label="><script>alert(1)</script>'
    response=req(client(),'GET','/login',query_string={'next':target});expect(response,[200]);tree=html.fromstring(response.data)
    assert tree.xpath('//input[@name="next"]/@value')==[target] and not tree.xpath('//script')


def normal_login_keeps_each_roles_home_page():
    for uid,destination in ((1,'/student'),(10,'/lecturer/dashboard'),(20,'/faculty/dashboard'),(21,'/admin')):
        response=req(client(),'POST','/login',data={'username':f'qa{uid}','password':PASSWORD});expect(response,[302])
        assert response.headers['Location']==destination


def stale_sessions_return_to_login_without_disclosing_files():
    url,_,_=document_fixture();visitor=client()
    with visitor.session_transaction() as data:data.update(user_id=999999,role='admin')
    login_return(req(visitor,'GET',url,headers=BROWSER_HEADERS),url)
    with visitor.session_transaction() as data:assert 'user_id' not in data


if __name__=='__main__':
    with app.app_context():
        db.create_all()
        for fn in (fresh_mobile_download_survives_failed_login_and_returns_to_file,
                   navigation_headers_do_not_change_api_or_fetch_errors,authorized_roles_keep_the_original_pdf,
                   wrong_accounts_drafts_and_missing_files_are_not_exposed,retired_documents_keep_history_permissions,
                   private_batch_guidance_uses_the_same_login_return,unsafe_next_values_cannot_leave_the_site_or_loop,
                   safe_paths_keep_queries_and_form_values_are_escaped,normal_login_keeps_each_roles_home_page,
                   stale_sessions_return_to_login_without_disclosing_files):case(fn.__name__,fn)
    failures=[{key:row.get(key) for key in ('name','error','trace')} for row in RESULTS if row['status']!='PASS']
    print(json.dumps(dict(checks=len(RESULTS),requests=len(REQUESTS),failures=failures),ensure_ascii=False,default=str))
    raise SystemExit(bool(failures))
