// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: node --experimental-websocket qa/check_browser_flows.mjs
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5056';
const RESULTS=[];
const ERRORS=[];
const NETWORK_ERRORS=[];

class CDP {
    constructor(ws){this.ws=ws;this.id=0;this.waiting=new Map();this.listeners=[];
        ws.addEventListener('message',event=>{
            const message=JSON.parse(String(event.data));
            if(message.id){const pending=this.waiting.get(message.id);if(!pending)return;
                this.waiting.delete(message.id);clearTimeout(pending.timer);
                message.error?pending.reject(new Error(message.error.message)):pending.resolve(message.result);
            }else for(const listener of this.listeners)listener(message);
        });
    }
    static async connect(url){const ws=new WebSocket(url);await new Promise((resolve,reject)=>{
        const timer=setTimeout(()=>reject(new Error('CDP connection timed out')),10000);
        ws.addEventListener('open',()=>{clearTimeout(timer);resolve();},{once:true});
        ws.addEventListener('error',reject,{once:true});
    });return new CDP(ws);}
    call(method,params={}){const id=++this.id;return new Promise((resolve,reject)=>{
        const timer=setTimeout(()=>{this.waiting.delete(id);reject(new Error(method+' timed out'));},20000);
        this.waiting.set(id,{resolve,reject,timer});this.ws.send(JSON.stringify({id,method,params}));
    });}
    async evaluate(expression){const result=await this.call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});
        if(result.exceptionDetails)throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
        return result.result.value;
    }
    async until(expression,timeout=15000){const end=Date.now()+timeout;while(Date.now()<end){
        try{if(await this.evaluate(`Boolean(${expression})`))return;}catch(error){if(!/context|navigat/i.test(error.message))throw error;}
        await new Promise(resolve=>setTimeout(resolve,100));
    }throw new Error('Timed out: '+expression);}
    async navigate(route){await this.call('Page.navigate',{url:BASE+route});
        this.label=route;
        const canonical={'/student/dashboard':'/student','/student/explore':'/student','/student/result':'/student/register'};
        const expected=canonical[route] || route.split('?')[0];
        await this.until(`document.readyState==='complete' && location.pathname===${JSON.stringify(expected)}`,25000);
    }
    async click(selector){await this.evaluate(`(()=>{const element=document.querySelector(${JSON.stringify(selector)});if(!element)throw Error('Missing control: '+${JSON.stringify(selector)});element.click();})()`);}
    async fill(selector,value){await this.evaluate(`(()=>{const element=document.querySelector(${JSON.stringify(selector)});if(!element)throw Error('Missing input');element.value=${JSON.stringify(value)};element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));})()`);}
    async attach(selector,file){const {root}=await this.call('DOM.getDocument');const {nodeId}=await this.call('DOM.querySelector',{nodeId:root.nodeId,selector});assert.ok(nodeId);await this.call('DOM.setFileInputFiles',{nodeId,files:[file]});}
    async screenshot(name){await this.call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false}).then(result=>fs.writeFile(path.join(QA,'browser-'+name+'.png'),Buffer.from(result.data,'base64')));}
}

const version=await fetch('http://127.0.0.1:9227/json/version').then(response=>response.json());
const browser=await CDP.connect(version.webSocketDebuggerUrl);
const contexts=[];
async function newPage(uid){
    const context=await browser.call('Target.createBrowserContext');contexts.push(context.browserContextId);
    const target=await browser.call('Target.createTarget',{url:'about:blank',browserContextId:context.browserContextId});
    const page=await CDP.connect('ws://127.0.0.1:9227/devtools/page/'+target.targetId);
    page.label='QA '+uid;
    page.listeners.push(message=>{if(message.method==='Runtime.exceptionThrown')ERRORS.push({page:page.label,error:message.params.exceptionDetails.exception?.description || message.params.exceptionDetails.text});});
    page.listeners.push(message=>{if(message.method==='Network.responseReceived'){
        const response=message.params.response;
        if(response.url.startsWith(BASE) && (response.status>=500 || response.status===404))
            NETWORK_ERRORS.push({page:page.label,url:response.url,status:response.status});
    }});
    await page.call('Page.enable');await page.call('Runtime.enable');await page.call('Network.enable');
    await page.navigate('/login');
    await page.fill('input[name=username]','qa'+uid);await page.fill('input[name=password]','QaOnly-2026!');
    await page.click('form button[type=submit]');
    try {
        await page.until("document.readyState==='complete' && location.pathname!='/login'",10000);
    } catch(error) {
        // Retry only if the isolated QA login returned to the login form.
        if(await page.evaluate('location.pathname')!=='/login')throw error;
        await page.fill('input[name=username]','qa'+uid);
        await page.fill('input[name=password]','QaOnly-2026!');
        await page.click('form button[type=submit]');
        await page.until("document.readyState==='complete' && location.pathname!='/login'",25000);
    }
    return page;
}
async function test(name,operation){try{await operation();RESULTS.push({name,status:'PASS'});}catch(error){RESULTS.push({name,status:'FAIL',error:error.message});}
    console.log(JSON.stringify(RESULTS.at(-1)));}
async function visibleModal(page,id){await page.until(`document.querySelector('#${id}.show') && document.querySelector('#${id}').getBoundingClientRect().height>0`);
    await page.until(`(()=>{const node=document.querySelector('#${id} .modal-header');const box=node.getBoundingClientRect();return node.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2));})()`);}
async function closeModal(page,id){await page.click('#'+id+' [data-bs-dismiss=modal]');await page.until(`!document.querySelector('#${id}.show') && !document.querySelector('.modal-backdrop')`);}

try{
    const student=await newPage(1);
    await test('student profile renders without a covering backdrop',async()=>{
        await student.navigate('/student/profile');await student.until('window.bootstrap && window.ProfileEvidence && window.Quill');
        assert.equal(await student.evaluate("document.querySelector('[data-profile-own=\"1\"]')!==null && !document.querySelector('.modal-backdrop')"),true);
        await student.click('[data-profile-basic]');await visibleModal(student,'portfolioBasic');
        await closeModal(student,'portfolioBasic');
    });
    await test('achievement required fields rich text source rows and save',async()=>{
        await student.click('[data-profile-add=achievement]');await visibleModal(student,'portfolioEditor');
        assert.equal(await student.evaluate("document.querySelector('[data-portfolio-form]').reportValidity()"),false);
        await student.fill('#claim-name','QA Browser achievement');
        await student.fill('#claim-achieved-on','2026-01-01');
        await student.until("document.querySelector('#portfolioEditor .ql-editor')");
        await student.evaluate("(()=>{const editor=Quill.find(document.querySelector('#portfolioEditor .ql-container'));editor.setText('QA browser description & source');editor.formatText(3,7,'bold',true);document.querySelector('[data-evidence-source]').open=true;})()");
        await student.fill('#evidenceIssuer','QA Issuer');
        await student.fill('#evidenceSource','https://example.edu/proof-one');
        await student.click('[data-source-add]');
        await student.fill('#evidenceSource-2','https://example.edu/proof-two');
        await student.click('[data-source-add]');
        await student.click('[data-source-row]:last-child [data-source-remove]');
        assert.equal(await student.evaluate("document.querySelectorAll('[data-source-row]').length"),2);
        await student.click('#portfolioEditor [type=submit]');
        await student.until("!document.querySelector('#portfolioEditor.show') && document.querySelector('[data-portfolio-items]').textContent.includes('QA Browser achievement')");
        assert.equal(await student.evaluate("document.querySelector('[data-portfolio-items] .rich-text strong')?.textContent"),'browser');
        await student.screenshot('student-portfolio');
    });
    await test('edit existing achievement and close leaves page usable',async()=>{
        await student.click('[data-profile-edit=achievement]');await visibleModal(student,'portfolioEditor');
        assert.equal(await student.evaluate("document.querySelector('#claim-name').value"),'QA Browser achievement');
        await closeModal(student,'portfolioEditor');
        assert.equal(await student.evaluate("!document.body.classList.contains('modal-open')"),true);
    });
    await test('mobile profile dialog stays within viewport',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await student.click('[data-profile-add=skill]');await visibleModal(student,'portfolioEditor');
        const box=await student.evaluate("(()=>{const r=document.querySelector('#portfolioEditor .modal-content').getBoundingClientRect();return {left:r.left,right:r.right,width:innerWidth};})()");
        assert.ok(box.left>=0 && box.right<=box.width+1,JSON.stringify(box));
        await student.screenshot('mobile-profile-dialog');await closeModal(student,'portfolioEditor');
        await student.call('Emulation.clearDeviceMetricsOverride');
    });
    const lecturer=await newPage(10);
    await test('lecturer profile offers editable photo and research interests',async()=>{
        await lecturer.navigate('/lecturer/dashboard');await lecturer.until('window.ProfileEvidence && window.bootstrap');
        await lecturer.click('[data-profile-basic]');await visibleModal(lecturer,'portfolioBasic');
        assert.equal(await lecturer.evaluate("!!document.querySelector('#portfolioBasic input[name=avatar]') && !!document.querySelector('#portfolioBasic textarea[name=research_interests]')"),true);
        await closeModal(lecturer,'portfolioBasic');
    });
    const faculty=await newPage(20);
    await test('faculty batch dates reject equal endpoints in the actual form',async()=>{
        await faculty.navigate('/faculty/batches');await faculty.until('window.bootstrap && typeof validateBatchDateFields===\'function\'');
        await faculty.evaluate("bootstrap.Modal.getOrCreateInstance(document.getElementById('modalCreateBatch')).show()");
        await visibleModal(faculty,'modalCreateBatch');
        await faculty.evaluate("(()=>{for(const part of ['Start','End']){const field=document.getElementById('createBatch'+part);field.value='2027-01-01';syncBatchDateDisplay(field,true);}})()");
        assert.equal(await faculty.evaluate("readBatchDates('create')"),null);
        assert.ok(await faculty.evaluate("document.querySelector('.swal2-popup').textContent.includes('Ngày kết thúc phải sau')"));
        await faculty.click('.swal2-confirm');
        await faculty.fill('#createBatchEndDisplay','30/06/2028');
        assert.ok(await faculty.evaluate("readBatchDates('create')!==null"));
        await closeModal(faculty,'modalCreateBatch');
    });
    await test('faculty lecturer editor preserves official unit and quota',async()=>{
        await faculty.navigate('/faculty/lecturers');await faculty.until("typeof openEditLecturer==='function' && window.bootstrap");
        await faculty.evaluate("openEditLecturer(10,'QA lecturer 10','qa10@example.invalid','CNTT','','QA introduction')");
        await visibleModal(faculty,'modalEditLecturer');
        assert.equal(await faculty.evaluate("document.querySelector('#editLecFaculty').value"),'CNTT');
        await faculty.fill('#editLecQuota','0');assert.equal(await faculty.evaluate("document.querySelector('#editLecQuota').checkValidity()"),false);
        await faculty.fill('#editLecQuota','5');
        await closeModal(faculty,'modalEditLecturer');
    });
    await test('faculty topics filters and search execute without duplicate declarations',async()=>{
        await faculty.navigate('/faculty/topics');await faculty.until("typeof filterTopics==='function'");
        await faculty.evaluate("filterTopics('approved',document.querySelector('.btn-filter'))");
        assert.equal(await faculty.evaluate("Array.from(document.querySelectorAll('tbody tr')).filter(row=>!row.hidden && !row.querySelector('td[colspan]')).every(row=>row.classList.contains('status-approved'))"),true);
        await faculty.fill('#topicSearchInput','QA definitely missing title');
        assert.equal(await faculty.evaluate("document.querySelector('#noFilterResultsRow') && !document.querySelector('#noFilterResultsRow').classList.contains('d-none')"),true);
        await faculty.fill('#topicSearchInput','');
        await faculty.evaluate("filterTopics('all',document.querySelector('.btn-filter'))");
    });
    await test('faculty approval shows the assigned mentor and supports cancellation',async()=>{
        await faculty.evaluate("window.__approvalBefore=null;fetch('/api/topics').then(r=>r.text()).then(body=>window.__approvalBefore=body)");
        await faculty.until('window.__approvalBefore!==null');
        await faculty.evaluate('void facultyApprove(2)');
        await faculty.until("document.querySelector('.swal2-popup') && document.querySelector('.swal2-cancel')");
        const content=await faculty.evaluate("document.querySelector('.swal2-popup').textContent");
        assert.ok(content.includes('QA lecturer 11') && !content.includes('undefined'),content);
        await faculty.click('.swal2-cancel');
        await faculty.until("!document.querySelector('.swal2-popup')");
        assert.equal(await faculty.evaluate("fetch('/api/topics').then(r=>r.text()).then(body=>body===window.__approvalBefore)"),true);
    });
    let reportRoundId, reportSubmissionId;
    await test('report form preview and cancelled issuance preserve input without saving',async()=>{
        await faculty.navigate('/faculty/report-rounds');await faculty.until("document.querySelector('#round-new') && !document.querySelector('#round-list').textContent.includes('Đang tải')");
        const countBeforeCancel=await faculty.evaluate("fetch('/api/submission-rounds').then(r=>r.json()).then(d=>d.rounds.length)");
        await faculty.click('#round-new');await faculty.until("!document.querySelector('#round-editor').classList.contains('d-none') && document.querySelector('#round-description-editor.ql-container')");
        await faculty.fill('#round-name','QA Browser report campaign');await faculty.fill('#round-type','outline');
        const times=await faculty.evaluate("(()=>{const format=d=>String(d.getDate()).padStart(2,'0')+'/'+String(d.getMonth()+1).padStart(2,'0')+'/'+d.getFullYear()+' '+String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');return [format(new Date(Date.now()-3600000)),format(new Date(Date.now()+86400000*4))];})()");
        await faculty.fill('#round-opens',times[0]);await faculty.fill('#round-deadline',times[1]);await faculty.fill('#round-contact','QA Khoa CNTT');
        await faculty.evaluate("(()=>{for(const id of ['round-description-editor','round-content-editor']){const host=document.getElementById(id);if(!host)throw Error('Missing editor '+id);Quill.find(host).setText('QA research report & results');}const target=document.querySelector('#round-topic-options input[value=\"1\"]');if(!target.checked)target.click();})()");
        await faculty.attach('#round-report-templates',path.join(QA,'browser-report.pdf'));
        await faculty.click('#round-preview-form');assert.equal(await faculty.evaluate("document.querySelector('#round-form-error').textContent"),'');await visibleModal(faculty,'roundPreviewModal');
        assert.ok(await faculty.evaluate("document.querySelector('#round-preview-body').textContent.includes('QA research report & results')"));
        await closeModal(faculty,'roundPreviewModal');
        await faculty.click('#round-save');await faculty.until("document.querySelector('.swal2-cancel')");await faculty.click('.swal2-cancel');
        assert.equal(await faculty.evaluate("fetch('/api/submission-rounds').then(r=>r.json()).then(d=>d.rounds.length)"),countBeforeCancel);
        assert.equal(await faculty.evaluate("document.querySelector('#round-report-templates').files.length"),1);
    });
    await test('report campaign issues with templates and updates the list immediately',async()=>{
        await faculty.click('#round-save');await faculty.until("document.querySelector('.swal2-confirm')");await faculty.click('.swal2-confirm');
        await faculty.until("document.querySelector('#round-list').textContent.includes('QA Browser report campaign') && !document.querySelector('#round-detail').classList.contains('d-none')");
        reportRoundId=await faculty.evaluate("fetch('/api/submission-rounds').then(r=>r.json()).then(d=>d.rounds.find(r=>r.name==='QA Browser report campaign').id)");
        assert.ok(reportRoundId);
        await faculty.click('[data-email-preview="'+reportRoundId+'"]');await visibleModal(faculty,'roundPreviewModal');
        await faculty.until("document.querySelector('.round-email-preview')?.contentDocument?.body?.textContent.includes('QA research report & results')");
        assert.ok(await faculty.evaluate("document.querySelector('.round-email-preview').contentDocument.body.textContent.includes('QA research report & results')"));
        await closeModal(faculty,'roundPreviewModal');
    });
    await test('student selects the campaign and uploads a real PDF in Chrome',async()=>{
        assert.ok(reportRoundId);await student.navigate('/student/submit');
        await student.until("document.querySelector('#submission-round-select')?.value==='"+reportRoundId+"'");
        await student.attach('#submission-file-input',path.join(QA,'browser-report.pdf'));
        await student.click('#btn-submit-report');await student.until("document.querySelector('.swal2-confirm')");await student.click('.swal2-confirm');
        await student.until("document.querySelector('.swal2-title')?.textContent.includes('Nộp thành công')");await student.click('.swal2-confirm');
        reportSubmissionId=await student.evaluate("fetch('/api/submissions/topic/1').then(r=>r.json()).then(d=>{const rows=Array.isArray(d)?d:d.submissions;return rows.find(s=>s.round_id==="+reportRoundId+").id;})");
        assert.ok(reportSubmissionId);
    });
    await test('mentor reviews the exact campaign version from the progress page',async()=>{
        assert.ok(reportSubmissionId);await lecturer.navigate('/lecturer/progress');
        await lecturer.click('[data-sub-id="'+reportSubmissionId+'"]');await visibleModal(lecturer,'modalFeedback');
        await lecturer.evaluate("document.querySelector('#feedbackTextEditor').innerHTML='<p>QA professional review</p>'");
        await lecturer.click('#btn-save-review');
        await lecturer.until("!document.querySelector('#modalFeedback.show') && document.querySelector('#toastMessage').textContent.includes('Đã lưu đánh giá')");
        assert.ok(await lecturer.evaluate(`fetch('/api/submissions/topic/1').then(r=>r.json()).then(data=>{const rows=Array.isArray(data)?data:data.submissions;const row=rows.find(item=>item.id===${reportSubmissionId});return row?.status==='approved' && JSON.stringify(row).includes('QA professional review');})`));
    });
    await test('faculty workbench saves the decision and displays immutable review history',async()=>{
        await faculty.navigate('/faculty/report-rounds');await faculty.until("window.FacultyReportReviews && document.querySelector('[data-detail]')");
        await faculty.click('[data-detail="'+reportRoundId+'"]');await faculty.until("document.querySelector('[data-round-review]')");
        await faculty.click('[data-round-review="'+reportRoundId+'"]');await visibleModal(faculty,'facultyReportReviewModal');
        await faculty.until("document.querySelector('[data-review-sub=\""+reportSubmissionId+"\"]')");await faculty.click('[data-review-sub="'+reportSubmissionId+'"]');
        await faculty.fill('#faculty-review-decision','approved');await faculty.click('#faculty-review-form button[type=submit]');
        await faculty.until("document.querySelector('#faculty-review-message').textContent.includes('Đã lưu quyết định') && document.querySelector('.faculty-review-history').textContent.includes('Đã phê duyệt')");
        await closeModal(faculty,'facultyReportReviewModal');
        await student.navigate('/student/submit');await student.until("document.querySelector('#submission-history-list').textContent.includes('Khoa')");
    });
    const admin=await newPage(21);
    await test('admin portal loads and has no forced logout',async()=>{
        assert.equal(await admin.evaluate("location.pathname!='/login' && document.body.textContent.includes('QA admin 21')"),true);
    });
    for(const [page,pages] of [
        [student,['/student/dashboard','/student/mentors','/student/members','/student/register','/student/group',
            '/student/calendar','/student/book-slot','/student/chat','/student/result','/student/templates','/student/submit','/analysis','/repository']],
        [lecturer,['/lecturer/approve','/lecturer/progress','/lecturer/chat','/lecturer/calendar','/lecturer/slots','/lecturer/council','/lecturer/verification']],
        [faculty,['/faculty/dashboard','/faculty/topics','/faculty/students','/faculty/council','/faculty/rubric','/faculty/stats','/faculty/assignment','/faculty/verification']]
    ])for(const route of pages)await test('runtime page '+route,async()=>{
        const previousErrors=ERRORS.length,previousNetwork=NETWORK_ERRORS.length;
        await page.navigate(route);
        await page.until('document.body && document.body.textContent.length>50');
        await new Promise(resolve=>setTimeout(resolve,400));
        assert.equal(await page.evaluate("location.pathname!='/login'"),true);
        assert.equal(ERRORS.length,previousErrors,JSON.stringify(ERRORS.slice(previousErrors)));
        assert.equal(NETWORK_ERRORS.length,previousNetwork,JSON.stringify(NETWORK_ERRORS.slice(previousNetwork)));
    });
    await test('assistant markdown renders tables without accepting HTML',async()=>{
        const result=await student.evaluate(`(()=>{const root=document.createElement('div');root.innerHTML=uiMarkdown('| Tên | Mô tả |\\n| --- | --- |\\n| **AI** | Ứng dụng |\\n<img src=x onerror=alert(1)>');return {table:!!root.querySelector('table'),bold:!!root.querySelector('strong'),image:!!root.querySelector('img')};})()`);
        assert.equal(result.table,true);assert.equal(result.bold,true);assert.equal(result.image,false);
    });
    await test('AJAX member search handles Vietnamese names and latest results',async()=>{
        await student.navigate('/student/members');
        await student.fill('#studentMemberSearch','SV0002');
        await student.until(`document.querySelectorAll('#studentMembersContainer .member-card-item').length===1`);
        assert.ok(await student.evaluate(`document.querySelector('#studentMembersContainer').textContent.includes('SV0002')`));
        await student.fill('#studentMemberSearch','not-a-member');
        await student.until(`document.querySelector('#studentMembersContainer').textContent.includes('Chưa có dữ liệu')`);
    });
    await test('rich text counters update and revision deadlines have native pickers',async()=>{
        await lecturer.navigate('/lecturer/approve');
        const result=await lecturer.evaluate(`(()=>{const editor=document.getElementById('rejectNoteEditor');editor.innerHTML='Đề tài chưa phù hợp';editor.dispatchEvent(new Event('input',{bubbles:true}));return document.getElementById('rejectNoteWordCount').textContent;})()`);
        assert.ok(!result.startsWith('0 từ'),result);
        await lecturer.navigate('/lecturer/progress');
        assert.equal(await lecturer.evaluate(`document.getElementById('feedbackRevisionDeadline').type`),'datetime-local');
    });
    await test('report availability stays compact with history search controls',async()=>{
        await student.navigate('/student/submit');
        await student.until(`getSelectedReportRound()`);
        assert.equal(await student.evaluate(`document.querySelector('.submission-round-options')===null`),true);
        assert.equal(await student.evaluate(`document.getElementById('submission-round-select').hidden`),true);
        assert.equal(await student.evaluate(`getComputedStyle(document.querySelector('.submission-action-bar')).position`),'static');
        assert.ok(await student.evaluate(`document.getElementById('submission-history-from').type==='date'`));
    });
    await test('report announcement links allow changing report type afterwards',async()=>{
        await student.navigate('/student/submit?round_id='+reportRoundId);
        await student.until(`getSelectedReportRound()?.id===${reportRoundId}`);
        await student.click('#tab-btn-progress');
        await student.until(`currentSubmissionType==='progress' && !document.getElementById('submission-round-guidance').textContent.includes('Đang kiểm tra')`);
        assert.equal(await student.evaluate(`document.getElementById('tab-btn-progress').getAttribute('aria-selected')`),'true');
        assert.equal(await student.evaluate(`document.querySelector('.submission-round-options')===null`),true);
    });
    await test('removing a member requires explicit confirmation',async()=>{
        await student.navigate('/student/register');
        await student.evaluate(`void handleRegRemoveMember(2,'QA member');`);
        await student.until(`Swal.isVisible() && Swal.getTitle().textContent.includes('Xóa thành viên')`);
        await student.evaluate(`Swal.clickCancel()`);
        await student.until(`!Swal.isVisible()`);
    });
    await test('chat images open inside a dismissible preview',async()=>{
        await student.navigate('/student/chat');
        await student.evaluate(`(()=>{const image=document.createElement('img');image.className='chat-message-media';image.src='/static/assets/images/logo.png';document.body.append(image);image.click();image.remove();})()`);
        await student.until(`Swal.isVisible() && Swal.getImage()`);
        assert.ok(await student.evaluate(`Swal.getImage().src.endsWith('/static/assets/images/logo.png')`));
        await student.evaluate(`Swal.close()`);
    });
    await test('calendar more-events control opens the selected day',async()=>{
        await student.navigate('/student/calendar');
        await student.evaluate(`(()=>{const current=window.studentCalCurrentDate;const day=current.getFullYear()+'-'+String(current.getMonth()+1).padStart(2,'0')+'-15';window.studentCalEvents=[1,2,3,4].map(id=>({id:'qa'+id,title:'QA event '+id,start:day+' 09:00:00',end:day+' 10:00:00',status:'pending'}));renderStudentCalendar();})()`);
        await student.click('#view-s-calendar .fc-daygrid-more-link');
        await student.until(`Swal.isVisible() && Swal.getTitle().textContent.includes('Lịch ngày')`);
        assert.equal(await student.evaluate(`Swal.getHtmlContainer().querySelectorAll('[data-event-id]').length`),4);
        await student.evaluate(`Swal.close()`);
    });
    await test('student landing avoids requests for unopened tabs',async()=>{
        await student.navigate('/student');
        await student.until(`window._notifInitDone`);
        const unnecessary=await student.evaluate(`performance.getEntriesByType('resource').map(item=>new URL(item.name).pathname).filter(name=>['/api/calendar/events','/api/documents/templates','/api/topics/my-topic','/api/submission-rounds'].includes(name))`);
        assert.deepEqual(unnecessary,[]);
    });
    await test('opening report and calendar tabs initializes them on demand',async()=>{
        await student.evaluate(`switchTab('s-submit')`);
        await student.until(`!document.getElementById('view-s-submit').classList.contains('hidden') && getSelectedReportRound()`);
        await student.evaluate(`switchTab('s-calendar')`);
        await student.until(`!document.getElementById('view-s-calendar').classList.contains('hidden') && document.querySelector('#studentCalendar .fc-daygrid-day')`);
    });
    for(const [page,route] of [[student,'/student'],[student,'/student/members'],[student,'/student/calendar'],[student,'/student/submit'],[lecturer,'/lecturer/approve'],[lecturer,'/lecturer/progress'],[faculty,'/faculty/topics']]){
        for(const width of [390,768])await test(`responsive ${width}px ${route}`,async()=>{
            await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:false});
            await page.navigate(route);
            const metrics=await page.evaluate(`({width:innerWidth,scroll:document.documentElement.scrollWidth})`);
            assert.ok(metrics.scroll<=metrics.width+2,JSON.stringify(metrics));
        });
        await page.call('Emulation.clearDeviceMetricsOverride');
    }
    await test('chat formatting preserves escaped text without double encoding',async()=>{
        await student.navigate('/student/chat');
        const result=await student.evaluate(`(()=>{renderChatMessages([{id:1,sender_id:1,sender_name:'QA',timestamp:'10:00 26/12/2026',message_type:'text',content:'Web &amp; Mobile **đã cập nhật** &lt;b&gt;văn bản&lt;/b&gt;'}]);const body=document.querySelector('.chat-message-body');return {text:body.textContent,bold:body.querySelector('strong')?.textContent,unsafe:!!body.querySelector('b')};})()`);
        assert.ok(result.text.includes('Web & Mobile'),result.text);
        assert.ok(result.text.includes('<b>văn bản</b>'),result.text);
        assert.equal(result.bold,'đã cập nhật');assert.equal(result.unsafe,false);
    });
    await test('lecturer calendar contains no invented research award',async()=>{
        await lecturer.navigate('/lecturer/calendar');
        assert.equal(await lecturer.evaluate(`document.body.textContent.includes('giải Nhất toàn Trường') || document.body.textContent.includes('Xem Bảng Vàng')`),false);
    });
    await test('history hover keeps text readable on a light background',async()=>{
        await student.navigate('/student/submit');
        await student.until(`!document.getElementById('submission-history-list').textContent.includes('Đang tải')`);
        await student.evaluate(`(()=>{const button=document.createElement('button');button.id='qa-history-hover';button.className='btn btn-outline-primary';button.style.backgroundColor='#f8faff';button.textContent='Xem thêm lịch sử';document.getElementById('submission-history-list').append(button);})()`);
        await student.call('DOM.enable');await student.call('CSS.enable');
        const root=await student.call('DOM.getDocument');
        const found=await student.call('DOM.querySelector',{nodeId:root.root.nodeId,selector:'#qa-history-hover'});
        assert.ok(found.nodeId);
        await student.call('CSS.forcePseudoState',{nodeId:found.nodeId,forcedPseudoClasses:['hover']});
        const color=await student.evaluate(`getComputedStyle(document.getElementById('qa-history-hover')).color`);
        assert.equal(color,'rgb(29, 78, 216)');
        await student.evaluate(`document.getElementById('qa-history-hover').remove()`);
    });
    await student.navigate('/student/chat');
    await student.evaluate(`new Promise(resolve=>setTimeout(resolve,250))`);
    await student.evaluate(`stopChatPolling();openChatConversation()`);
    await student.until(`!isFetchingChat`);
    for(const width of [1558,390])for(const mode of ['group','private']){
        for(const [label,text] of [['short','pp'],['single','d'],['multiline','Dòng một\nDòng hai'],['formatted','**Nội dung in đậm**'],['entities','Web & Mobile <b>văn bản</b>'],['long','Nội dung dài để kiểm tra xuống dòng. '.repeat(15)]]){
            await test(`chat bubble dimensions stay stable ${width}px ${mode} ${label}`,async()=>{
                await student.call('Emulation.setDeviceMetricsOverride',{width,height:844,deviceScaleFactor:1,mobile:false});
                await student.evaluate(`(()=>{
                    stopChatPolling();activeChatId=${mode==='group'?1:2};activeChatType=${JSON.stringify(mode)};openChatConversation();
                    document.getElementById('chat-input-field').value=${JSON.stringify(text)};
                    renderChatMessages([]);
                    const original=window.fetch;window.__qaOriginalChatFetch=original;
                    const endpoint=${JSON.stringify(mode==='group'?'/api/chat/1/messages':'/api/chat/private/2/messages')};
                    const now=new Date();const timestamp=String(now.getHours()).padStart(2,'0')+':'+String(now.getMinutes()).padStart(2,'0')+' 26/12/2026';
                    let message;
                    window.fetch=(url,options)=>{
                        if(String(url)===endpoint){
                            if(options?.method==='POST'){
                                message={...JSON.parse(options.body),id:99999,sender_id:getCurrentUserId(),timestamp};
                                return new Promise(resolve=>{window.__qaFinishChatSend=()=>resolve({ok:true,json:async()=>({data:message})});});
                            }
                            return Promise.resolve({ok:true,json:async()=>[message]});
                        }
                        return original(url,options);
                    };
                    void sendChatMessage();
                })()`);
                try{
                    await student.until(`!!window.__qaFinishChatSend && document.querySelector('.chat-message.is-sending .chat-message-body')`);
                    const dimensions=`(()=>{const element=document.querySelector('.chat-message-body');const box=element.getBoundingClientRect();const css=getComputedStyle(element);return {width:box.width,height:box.height,font:css.fontSize,line:css.lineHeight,padding:css.padding};})()`;
                    const pending=await student.evaluate(dimensions);
                    assert.ok(pending.width>0 && pending.height>0,JSON.stringify(pending));
                    await student.evaluate(`window.__qaFinishChatSend()`);
                    await student.until(`!chatSendInProgress && document.querySelector('.chat-message-body') && !document.querySelector('.chat-message.is-sending')`);
                    const sent=await student.evaluate(dimensions);
                    assert.ok(Math.abs(pending.width-sent.width)<=1,JSON.stringify({pending,sent}));
                    assert.ok(Math.abs(pending.height-sent.height)<=1,JSON.stringify({pending,sent}));
                    assert.equal(pending.font,sent.font);assert.equal(pending.padding,sent.padding);assert.equal(pending.line,sent.line);
                }catch(error){
    RESULTS.push({name:"browser harness completed",status:"FAIL",error:error.message});
    console.log(JSON.stringify(RESULTS.at(-1)));
}finally{
                    await student.evaluate(`window.__qaFinishChatSend?.();window.fetch=window.__qaOriginalChatFetch;delete window.__qaFinishChatSend;stopChatPolling();`);
                }
            });
        }
    }
    await student.call('Emulation.clearDeviceMetricsOverride');
    await test('calendar day list closes before opening event details',async()=>{
        await student.navigate('/student/calendar');
        const appointment=await student.evaluate(`(async()=>{const at=new Date(Date.now()+7*3600000+23*86400000);while([0,6].includes(at.getUTCDay()))at.setUTCDate(at.getUTCDate()+1);at.setUTCHours(14,0,0,0);const response=await fetch('/api/calendar/events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:'QA calendar detail',description:'QA meeting',topic_id:1,start_time:at.toISOString().slice(0,16),end_time:new Date(at.getTime()+30*60000).toISOString().slice(0,16)})});const data=await response.json();if(!response.ok)throw Error(JSON.stringify(data));await loadStudentCalendarEvents();const event=studentCalEvents.find(item=>item.title==='QA calendar detail');if(!event)throw Error('QA appointment missing');showStudentDayEvents(at.toISOString().slice(0,10));return event.id;})()`);
        await student.until(`Swal.isVisible() && document.querySelector('[data-event-id="${appointment}"]')`);
        await student.click('[data-event-id="'+appointment+'"]');
        await visibleModal(student,'modalStudentEventDetail');
        assert.equal(await student.evaluate(`!!document.querySelector('.swal2-container')`),false);
        assert.equal(await student.evaluate(`document.querySelectorAll('.modal-backdrop').length`),1);
        assert.equal(await student.evaluate(`document.getElementById('modalStudentEventTitle').textContent`),'QA calendar detail');
        await closeModal(student,'modalStudentEventDetail');
    });
    await test('desktop calendar and notifications scroll independently inside viewport',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:1558,height:667,deviceScaleFactor:1,mobile:false});
        await student.navigate('/student/calendar');
        await student.evaluate(`(()=>{const list=document.getElementById('studentCalNotifsList');for(let i=0;i<82;i++){const item=document.createElement('p');item.textContent='QA thông báo '+i;list.append(item);}fitCalendarPanels();})()`);
        const result=await student.evaluate(`(()=>{const page=document.getElementById('view-s-calendar');const aside=page.querySelector('.calendar-aside');const board=page.querySelector('.calendar-board');return {page:page.getBoundingClientRect().bottom,aside:aside.getBoundingClientRect().bottom,board:board.getBoundingClientRect().bottom,height:innerHeight,sideOverflow:getComputedStyle(aside).overflowY,noticeOverflow:getComputedStyle(page.querySelector('.calendar-notifications-list')).overflowY};})()`);
        assert.ok(result.page<=result.height+2,JSON.stringify(result));assert.ok(result.aside<=result.height+2,JSON.stringify(result));assert.ok(result.board<=result.height+2,JSON.stringify(result));
        assert.equal(result.sideOverflow,'auto');assert.equal(result.noticeOverflow,'auto');
        await student.click('[data-bs-target="#studentCalNotificationsBody"]');
        await student.until(`!document.getElementById('studentCalNotificationsBody').classList.contains('show') && !document.getElementById('studentCalNotificationsBody').classList.contains('collapsing')`);
        await student.click('[data-bs-target="#studentCalNotificationsBody"]');
        await student.until(`document.getElementById('studentCalNotificationsBody').classList.contains('show')`);
        await student.screenshot('calendar-contained-layout');
        await student.call('Emulation.clearDeviceMetricsOverride');
    });
    await test('member pagination limits cards and searches across every page',async()=>{
        await student.navigate('/student/members');
        assert.equal(await student.evaluate(`document.querySelectorAll('#studentMembersContainer .member-card-item').length`),12);
        await student.click('#studentMembersPagination .pagination-controls button:last-child');
        await student.until(`document.querySelector('#studentMembersPagination [aria-current="page"]')?.textContent==='2'`);
        await student.fill('#studentMemberSearch','Pagination student 125');
        await student.until(`document.querySelectorAll('#studentMembersContainer .member-card-item').length===1 && document.querySelector('#studentMembersContainer').textContent.includes('125')`);
        assert.equal(await student.evaluate(`!!document.querySelector('#studentMembersPagination [aria-current="page"]')`),false);
    });
    await test('public profile opens the intended private conversation',async()=>{
        await student.navigate('/profile/qa2');
        assert.equal(await student.evaluate(`document.querySelector('a[href="/chat?target_id=2"]')?.textContent`),'Nhắn tin riêng');
        await student.click('a[href="/chat?target_id=2"]');
        await student.until(`location.pathname==='/student/chat' && window.activeChatId===2 && document.querySelector('.chat-workspace.is-conversation-open')`);
        assert.equal(await student.evaluate(`document.getElementById('chat-header-name').textContent`),'QA student 2');
    });
    for(const width of [1558,390])await test(`chat uses ${width>=992?'desktop columns':'phone screens'} at ${width}px`,async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width,height:844,deviceScaleFactor:1,mobile:false});
        await student.navigate('/student/chat');await student.until(`document.querySelector('.chat-workspace')`);
        assert.equal(await student.evaluate(`getComputedStyle(document.getElementById('main-chat-area')).display==='none'`),width<992);
        await student.click('.chat-group-item');await student.until(`document.querySelector('.chat-workspace.is-conversation-open')`);
        const result=await student.evaluate(`(()=>{const root=document.querySelector('.chat-workspace'),main=document.getElementById('main-chat-area');return {list:getComputedStyle(root.querySelector('.chat-conversations')).display,width:main.getBoundingClientRect().width,root:root.clientWidth,bottom:root.getBoundingClientRect().bottom,height:innerHeight};})()`);
        await student.screenshot('chat-full-'+width);
        if(width>=992){
            assert.notEqual(result.list,'none');assert.ok(result.root-result.width>=250,JSON.stringify(result));
            assert.equal(await student.evaluate(`getComputedStyle(document.getElementById('chat-back-button')).display`),'none');
        }else{
            assert.equal(result.list,'none');assert.ok(Math.abs(result.width-result.root)<3,JSON.stringify(result));
            await student.click('#chat-back-button');
            assert.equal(await student.evaluate(`getComputedStyle(document.getElementById('main-chat-area')).display`),'none');
            assert.equal(await student.evaluate(`window.activeChatId`),null);
        }
        assert.ok(result.bottom<=result.height+2,JSON.stringify(result));
    });
    await student.call('Emulation.clearDeviceMetricsOverride');
    await test('mailbox switches details without replacing the popup and paginates',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:1558,height:844,deviceScaleFactor:1,mobile:false});
        await student.navigate('/student');await student.evaluate(`void Communications.showAll()`);
        await student.until(`document.querySelectorAll('#noticeInboxRows [data-notif-id]').length===10`);
        const ids=await student.evaluate(`Array.from(document.querySelectorAll('#noticeInboxRows [data-notif-id]')).map(node=>node.dataset.notifId)`);
        await student.click('#noticeInboxRows [data-notif-id="'+ids[0]+'"]');
        await student.until(`document.querySelector('#noticeInboxDetail article') && window._lastNotifModal?.id===Number(${JSON.stringify(ids[0])})`);
        await student.evaluate(`document.querySelector('.notice-workbench').dataset.qaIdentity='preserved'`);
        await student.click('#noticeInboxRows [data-notif-id="'+ids[1]+'"]');
        await student.until(`window._lastNotifModal?.id===Number(${JSON.stringify(ids[1])})`);
        assert.equal(await student.evaluate(`document.querySelector('.notice-workbench').dataset.qaIdentity`),'preserved');
        assert.equal(await student.evaluate(`document.querySelectorAll('.swal2-container').length`),1);
        await student.click('#noticeInboxPages .pagination-controls button:last-child');
        await student.until(`document.querySelector('#noticeInboxPages [aria-current="page"]')?.textContent==='2'`);
        assert.equal(await student.evaluate(`getComputedStyle(document.querySelector('.notice-workbench-sidebar')).display`),'flex');
        await student.screenshot('mailbox-desktop');await student.evaluate(`Swal.close()`);
    });
    await test('mobile mailbox shows either the list or detail with a back control',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});
        await student.evaluate(`void Communications.showAll()`);await student.until(`document.querySelector('#noticeInboxRows [data-notif-id]')`);
        await student.click('#noticeInboxRows [data-notif-id]');await student.until(`document.querySelector('.notice-workbench.is-detail-open')`);
        assert.equal(await student.evaluate(`getComputedStyle(document.querySelector('.notice-workbench-sidebar')).display`),'none');
        const box=await student.evaluate(`(()=>{const box=document.querySelector('.notice-workbench').getBoundingClientRect();return {right:box.right,bottom:box.bottom,width:innerWidth,height:innerHeight};})()`);
        assert.ok(box.right<=box.width+1&&box.bottom<=box.height+1,JSON.stringify(box));
        await student.screenshot('mailbox-mobile');await student.click('.notice-mobile-back');
        assert.equal(await student.evaluate(`getComputedStyle(document.querySelector('.notice-workbench-detail')).display`),'none');
        await student.evaluate(`Swal.close()`);await student.call('Emulation.clearDeviceMetricsOverride');
    });
    await test('unread badges reflect incoming messages and clear after reading',async()=>{
        const peer=await newPage(2);
        await student.navigate('/student/chat');
        await student.evaluate(`Promise.all([fetch('/api/chat/1/messages'),fetch('/api/chat/private/2/messages')])`);
        await student.evaluate(`syncNotificationsLive(true)`);
        await student.until(`document.querySelector('[data-chat-unread]').hidden`);
        await peer.evaluate(`fetch('/api/chat/1/messages',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content:'QA unread group check'})}).then(r=>{if(!r.ok)throw Error('send failed')})`);
        await student.evaluate(`syncNotificationsLive(true)`);
        await student.until(`document.querySelector('[data-chat-unread]').textContent==='1' && !document.querySelector('[data-chat-unread]').hidden && document.querySelector('.chat-group-item.is-unread')`);
        await student.click('.chat-group-item.is-unread');
        await student.until(`document.querySelector('[data-chat-unread]').hidden && document.querySelector('#chat-messages-container').textContent.includes('QA unread group check')`);
        await student.click('#chat-back-button');
        await peer.evaluate(`fetch('/api/chat/private/1/messages',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content:'QA unread private check'})}).then(r=>{if(!r.ok)throw Error('send failed')})`);
        await student.evaluate(`syncNotificationsLive(true)`);
        await student.click('#private-tab');
        await student.until(`document.querySelector('#private-chat-list [data-user-id="2"].is-unread')`);
        await student.click('#private-chat-list [data-user-id="2"]');
        await student.until(`document.querySelector('[data-chat-unread]').hidden && document.querySelector('#chat-messages-container').textContent.includes('QA unread private check')`);
    });
    await test('long table pagination preserves search matches outside page one',async()=>{
        await faculty.navigate('/faculty/topics');
        const result=await faculty.evaluate(`(()=>{const table=document.createElement('table');const body=table.createTBody();for(let i=0;i<30;i++){body.insertRow().insertCell().textContent='Pagination item '+i;}document.body.append(table);PortalPagination.elements(table,'tbody > tr',12);const initial=[...body.rows].filter(row=>row.dataset.pageHidden!=='true').length;for(const row of body.rows)row.hidden=!row.textContent.includes('item 29');PortalPagination.elements(table,'tbody > tr',12,true);const matches=[...body.rows].filter(row=>!row.hidden&&row.dataset.pageHidden!=='true').map(row=>row.textContent);table.nextElementSibling.remove();table.remove();return {initial,matches};})()`);
        assert.equal(result.initial,12);assert.deepEqual(result.matches,['Pagination item 29']);
    });
    await test('browser recorded no uncaught application exceptions',async()=>{assert.deepEqual(ERRORS,[]);});
    await test('browser pages loaded without internal HTTP failures',async()=>{assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){
    RESULTS.push({name:'browser setup and navigation',status:'FAIL',error:error.message});
}finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'browser-flow-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));
    await browser.call('Browser.close').catch(()=>{});
    process.exit(summary.FAIL?1:0);
}
