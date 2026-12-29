// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: .venv/Scripts/python.exe qa/run_live_workspace_browser.py
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5066';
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
        const expected=route.startsWith('/chat?')?'/student/chat':canonical[route] || route.split('?')[0];
        await this.until(`document.readyState==='complete' && location.pathname===${JSON.stringify(expected)}`,25000);
    }
    async click(selector){await this.evaluate(`(()=>{const element=document.querySelector(${JSON.stringify(selector)});if(!element)throw Error('Missing control: '+${JSON.stringify(selector)});element.click();})()`);}
    async fill(selector,value){await this.evaluate(`(()=>{const element=document.querySelector(${JSON.stringify(selector)});if(!element)throw Error('Missing input');element.value=${JSON.stringify(value)};element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));})()`);}
    async attach(selector,file){const {root}=await this.call('DOM.getDocument');const {nodeId}=await this.call('DOM.querySelector',{nodeId:root.nodeId,selector});assert.ok(nodeId);await this.call('DOM.setFileInputFiles',{nodeId,files:[file]});}
    async screenshot(name){await this.call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false}).then(result=>fs.writeFile(path.join(QA,'browser-'+name+'.png'),Buffer.from(result.data,'base64')));}
}

const version=await fetch('http://127.0.0.1:9235/json/version').then(response=>response.json());
const browser=await CDP.connect(version.webSocketDebuggerUrl);
const contexts=[];
async function newPage(uid){
    const context=await browser.call('Target.createBrowserContext');contexts.push(context.browserContextId);
    const target=await browser.call('Target.createTarget',{url:'about:blank',browserContextId:context.browserContextId});
    const page=await CDP.connect('ws://127.0.0.1:9235/devtools/page/'+target.targetId);
    page.label='QA '+uid;page.contextId=context.browserContextId;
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
    await page.until("document.readyState==='complete' && location.pathname!='/login'",25000);
    return page;
}
async function test(name,operation){if(RESULTS.some(r=>r.status==='FAIL'))return;try{await operation();RESULTS.push({name,status:'PASS'});}catch(error){RESULTS.push({name,status:'FAIL',error:error.message});}
    console.log(JSON.stringify(RESULTS.at(-1)));}

try{
    const pending=await newPage(3),fresh=await newPage(6),rejected=await newPage(5),lecturer=await newPage(11),faculty=await newPage(20),otherFaculty=await newPage(20),student=await newPage(1),mentor=await newPage(10);
    for(const page of [pending,fresh,rejected,lecturer,faculty,otherFaculty,student,mentor])await page.call('Emulation.setDeviceMetricsOverride',{width:1440,height:960,deviceScaleFactor:1,mobile:false});
    await test('Directory separates pending requests from accepted load and exposes selection on cards',async()=>{
        await pending.navigate('/student/mentors');
        await pending.until("document.querySelector('[data-mentor-load=\"11\"]').textContent.includes('0/1')");
        assert.ok(await pending.evaluate("document.querySelector('[data-mentor-awaiting=\"11\"]').textContent.includes('1 yêu cầu')"));
        assert.ok(await pending.evaluate("document.querySelector('[data-directory-mentor-id=\"10\"]').href.includes('change_topic_id=2') && !document.querySelector('[data-directory-mentor-id=\"10\"]').classList.contains('d-none')"));
        assert.ok(await pending.evaluate("document.querySelector('[data-directory-mentor-id=\"11\"]').getAttribute('aria-disabled')==='true' && !document.getElementById('mentorRegisteredTopicNotice').textContent.includes('hoàn tất')"));
        await pending.screenshot('mentor-accepted-load-1440');
    });
    await test('New registrants can select a mentor directly from a directory card',async()=>{
        await fresh.navigate('/student/mentors');await fresh.click('[data-directory-mentor-id="13"]');
        await fresh.until("location.pathname==='/student/register' && Number(window.regSelectedMentor?.id)===13");
    });
    await test('Rejected applications can choose another mentor from the same directory',async()=>{
        await rejected.navigate('/student/mentors');await rejected.click('[data-directory-mentor-id="13"]');
        await rejected.until("location.pathname==='/student/register' && !!document.querySelector('.swal2-confirm')");
        await rejected.click('.swal2-confirm');
        await rejected.until("document.querySelector('.swal2-success') && getComputedStyle(document.querySelector('.swal2-success')).display!=='none'");
        await rejected.until("window.currentMyTopic?.mentor_id===13",15000);
    });
    await test('Teacher acceptance updates their list and the student directory without page reloads',async()=>{
        await lecturer.navigate('/lecturer/approve');await pending.navigate('/student/mentors');
        await lecturer.evaluate("window.qaDocumentMarker='persistent document';openApproveModal(2,'QA pending web project')");
        await lecturer.until("document.getElementById('modalConfirmGuide').classList.contains('show')");
        await lecturer.evaluate('doApprove()');
        await lecturer.until("document.querySelector('.swal2-success') && getComputedStyle(document.querySelector('.swal2-success')).display==='flex'");
        await lecturer.until("document.getElementById('view-l-approve').textContent.includes('Không có') || !document.getElementById('view-l-approve').textContent.includes('QA pending web project')",20000);
        assert.equal(await lecturer.evaluate('window.qaDocumentMarker'),'persistent document');
        await pending.until("document.querySelector('[data-mentor-load=\"11\"]').textContent.includes('1/1') && document.querySelector('[data-directory-mentor-id=\"10\"]').classList.contains('d-none')",20000);
    });
    await test('Calendar initializes when entered from another student tab and stays mounted across navigation',async()=>{
        await student.navigate('/student/mentors');await student.evaluate("window.qaDocumentMarker='student retained';switchTab('s-calendar')");
        await student.until("window.studentCalendarWidget && document.querySelector('#studentCalendar .fc-scrollgrid')");
        await student.until("studentCalendarWidget.getEvents().some(e=>e.title==='QA persistent calendar')");
        const date=await student.evaluate('studentCalendarWidget.getDate().toISOString()');
        for(let n=0;n<3;n++)await student.evaluate("switchTab('s-mentors');switchTab('s-calendar')");
        await student.until("document.querySelector('#studentCalendar .fc-scrollgrid') && studentCalendarWidget.getEvents().length>0");
        assert.equal(await student.evaluate('studentCalendarWidget.getDate().toISOString()'),date);
        assert.equal(await student.evaluate('window.qaDocumentMarker'),'student retained');
    });
    await test('Calendar receives another user\'s changes automatically and retains events through temporary failures',async()=>{
        await mentor.navigate('/lecturer/calendar');
        const status=await mentor.evaluate(`(async()=>{const d=new Date();d.setDate(d.getDate()+2);const y=d.getFullYear(),m=String(d.getMonth()+1).padStart(2,'0'),day=String(d.getDate()).padStart(2,'0');const r=await fetch('/api/calendar/events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({topic_id:1,title:'QA remote calendar update',start_time:y+'-'+m+'-'+day+'T10:00',end_time:y+'-'+m+'-'+day+'T11:00'})});return r.status;})()`);
        assert.equal(status,201);
        await student.until("studentCalendarWidget.getEvents().some(e=>e.title==='QA remote calendar update')",20000);
        await student.evaluate(`window.qaCalendarFetch=window.fetch;window.fetch=(...args)=>String(args[0]).startsWith('/api/calendar/events')?Promise.reject(Error('QA temporary network')):window.qaCalendarFetch(...args);`);
        await student.evaluate('CalendarWorkspace.refresh()');
        assert.ok(await student.evaluate("studentCalendarWidget.getEvents().some(e=>e.title==='QA persistent calendar') && document.querySelector('#studentCalendar .fc-scrollgrid')"));
        await student.evaluate('window.fetch=window.qaCalendarFetch;CalendarWorkspace.refresh()');
    });
    await test('Faculty page updates after a second session edits the batch, keeping the same document',async()=>{
        await faculty.navigate('/faculty/batches');await faculty.evaluate("window.qaDocumentMarker='faculty retained'");
        const status=await otherFaculty.evaluate(`fetch('/api/batches/1',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA Live Renamed Batch'})}).then(r=>r.status)`);
        assert.equal(status,200);
        await faculty.until("document.querySelector('[data-batch-card=\"1\"]').textContent.includes('QA Live Renamed Batch')",20000);
        assert.equal(await faculty.evaluate('window.qaDocumentMarker'),'faculty retained');
        await faculty.click('[data-batch-card="1"] .btn-edit-batch');
        await faculty.until("document.getElementById('editBatchName').value==='QA Live Renamed Batch'");
        await faculty.until("bootstrap.Modal.getInstance(document.getElementById('modalEditBatch'))?._isTransitioning===false");
        await faculty.click('#modalEditBatch [data-bs-dismiss=modal]');
        await faculty.until("!document.querySelector('.modal-backdrop') && !document.body.classList.contains('modal-open')");
    });
    await test('Success and refusal show animated tick and cross, with reduced-motion support',async()=>{
        await fresh.call('Page.bringToFront');await fresh.call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'no-preference'}]});await fresh.evaluate("showToast('QA success','success')");await fresh.until("getComputedStyle(document.querySelector('#liveToast .result-mark')).animationName==='result-mark-in'");
        assert.ok(await fresh.evaluate("getComputedStyle(document.querySelector('#liveToast .result-mark')).animationDuration==='0.4s'"));
        await fresh.evaluate("showToast('QA refusal','rejected')");
        assert.equal(await fresh.evaluate("document.querySelectorAll('#liveToast .result-mark').length"),2);
        await fresh.evaluate("Swal.fire({icon:'error',title:'Đã từ chối',text:'QA refusal result'});true");
        assert.ok(await fresh.evaluate("getComputedStyle(document.querySelector('.swal2-error')).display==='flex'"));
        await fresh.call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
        assert.equal(await fresh.evaluate("getComputedStyle(document.querySelector('#liveToast .result-mark')).animationName"),'none');
        await fresh.evaluate('Swal.close()');await fresh.call('Emulation.setEmulatedMedia',{features:[]});
    });
    await test('Automatic updates preserve an open edit draft and apply after the dialog closes',async()=>{
        await faculty.call('Page.bringToFront');
        await faculty.until("!document.querySelector('.modal-backdrop')");
        await faculty.click('[data-batch-card="1"] .btn-edit-batch');await faculty.until("document.getElementById('modalEditBatch').classList.contains('show')");
        await faculty.fill('#editBatchName','QA unsaved edit stays intact');
        assert.equal(await otherFaculty.evaluate("fetch('/api/batches/1',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA Updated While Editing'})}).then(r=>r.status)"),200);
        await faculty.evaluate('new Promise(resolve=>setTimeout(resolve,4200))');
        assert.equal(await faculty.evaluate("document.getElementById('editBatchName').value"),'QA unsaved edit stays intact');
        await faculty.click('#modalEditBatch [data-bs-dismiss=modal]');
        await faculty.until("document.querySelector('[data-batch-card=\"1\"]').textContent.includes('QA Updated While Editing')",15000);
    });
    await test('A newly created lecturer appears automatically in an already-open student directory',async()=>{
        await fresh.navigate('/student/mentors');await fresh.evaluate("window.qaDocumentMarker='directory retained'");
        const status=await otherFaculty.evaluate(`fetch('/api/accounts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'qa_auto_mentor',password:'QaOnly-2026!',full_name:'QA Live New Mentor',email:'qa_live_new_mentor@example.invalid',role:'lecturer',quota:5})}).then(r=>r.status)`);
        assert.equal(status,201);
        await fresh.until("document.getElementById('studentMentorsContainer').textContent.includes('QA Live New Mentor')",20000);
        assert.equal(await fresh.evaluate('window.qaDocumentMarker'),'directory retained');
        await fresh.until("window.allMentorsList.some(m=>m.name==='QA Live New Mentor')",15000);
    });
    await test('Deleting a batch clears shared chat on already-open clients without refreshing',async()=>{
        await student.navigate('/student/chat');await student.click('.chat-community-item');
        await student.until("document.getElementById('chat-messages-container').textContent.includes('QA history before batch deletion')");
        assert.equal(await otherFaculty.evaluate("fetch('/api/batches/2',{method:'DELETE'}).then(r=>r.status)"),200);
        await student.until("!document.getElementById('chat-messages-container').textContent.includes('QA history before batch deletion')",15000);
    });
    await test('Mentor selection and calendar remain usable on phone screens',async()=>{
        await fresh.navigate('/student/mentors');await fresh.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await fresh.until("document.querySelector('.sidebar').getBoundingClientRect().right<=1");
        assert.ok(await fresh.evaluate('document.documentElement.scrollWidth<=innerWidth'));
        await fresh.screenshot('mentor-selection-390');
        await fresh.evaluate("switchTab('s-calendar')");await fresh.until("document.querySelector('#studentCalendar .fc-scrollgrid')");
        assert.ok(await fresh.evaluate('document.documentElement.scrollWidth<=innerWidth'));
        await fresh.screenshot('live-calendar-390');
    });
    await test('New private messages appear in the conversation list without reopening the page',async()=>{
        await student.navigate('/student/chat');await student.click('#private-tab');
        assert.equal(await otherFaculty.evaluate("fetch('/api/chat/private/1/messages',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content:'QA live private conversation'})}).then(r=>r.status)"),201);
        await student.until("[...document.querySelectorAll('#private-chat-list [data-user-id=\"20\"]')].some(node=>node.textContent.includes('QA live private conversation'))",15000);
    });
    await test('Faculty student filters remain selected while records update from another account',async()=>{
        await faculty.navigate('/faculty/students');await faculty.fill('#facultyStudentSearch','SV0002');
        await faculty.until("document.getElementById('facultyStudentList').textContent.includes('QA student 2') && !document.getElementById('facultyStudentList').textContent.includes('QA student 1')");
        assert.equal(await otherFaculty.evaluate("fetch('/api/profile/2',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({full_name:'QA Filtered Student Updated'})}).then(r=>r.status)"),200);
        await faculty.until("document.getElementById('facultyStudentList').textContent.includes('QA Filtered Student Updated')",15000);
        assert.equal(await faculty.evaluate("document.getElementById('facultyStudentSearch').value"),'SV0002');
        assert.ok(await faculty.evaluate("!document.getElementById('facultyStudentList').textContent.includes('QA student 1')"));
    });
    await test('Dynamic report-round lists stay visible and refresh using their own data renderer',async()=>{
        await faculty.navigate('/faculty/report-rounds');await faculty.until("document.getElementById('round-list').textContent.includes('QA Live Round')");
        assert.equal(await otherFaculty.evaluate("fetch('/api/batches/1',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA Batch Refreshed In Round List'})}).then(r=>r.status)"),200);
        await faculty.until("document.getElementById('round-list').textContent.includes('QA Batch Refreshed In Round List')",15000);
        assert.ok(await faculty.evaluate("document.getElementById('round-list').textContent.includes('QA Live Round')"));
    });
    await test('No browser exceptions or failed application resources',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}finally{
    await fs.writeFile(path.join(QA,'live-workspace-browser-results.json'),JSON.stringify({checks:RESULTS.length,results:RESULTS,errors:ERRORS,network:NETWORK_ERRORS},null,2));
    for(const id of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:id});browser.ws.close();
}
if(RESULTS.some(r=>r.status!=='PASS'))process.exitCode=1;
