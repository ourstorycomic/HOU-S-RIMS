// Real Chrome interactions against the dedicated synthetic QA server.
// Start owned QA services with: .venv/Scripts/python.exe qa/run_calendar_workspace_browser.py
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5057';
const RESULTS=[];
const ERRORS=[];
const NETWORK_ERRORS=[];
const FAILED_RESOURCES=[];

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
        await this.until(`document.readyState==='complete' && (location.pathname===${JSON.stringify(expected)} || (${JSON.stringify(route)}==='/lecturer/dashboard' && location.pathname.startsWith('/profile/')))`,25000);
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
    page.listeners.push(message=>{if(message.method==='Network.loadingFailed')FAILED_RESOURCES.push(message.params);});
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

async function viewport(page,width){
    await page.call('Page.bringToFront');await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});
    await page.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});await page.evaluate('new Promise(resolve=>setTimeout(resolve,350))');
}
async function openSchedule(page,kind='meeting'){
    await page.evaluate(`void ResearchSchedule.open({kind:${JSON.stringify(kind)}})`);await visibleModal(page,'modalScheduleMeeting');
    await page.until(`!document.getElementById('meetingTopicId').disabled || document.querySelector('[data-schedule-topics-status]').textContent.includes('chưa có')`);
}
const future=days=>{const d=new Date();d.setDate(d.getDate()+days);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};
async function meetingFields(page,title,date,start='10:00',end='11:00'){
    await page.fill('#meetingTitle',title);await page.fill('#meetingDate',date);await page.fill('#meetingStartTime',start);await page.fill('#meetingEndTime',end);
}
try {
    const lecturer=await newPage(10),student=await newPage(1);
    await test('lecturer sidebar collapses notifications and filters a complete list',async()=>{
        await lecturer.navigate('/lecturer/calendar');await viewport(lecturer,1440);
        assert.equal(await lecturer.evaluate('typeof bootstrap'), 'object',JSON.stringify(FAILED_RESOURCES));
        assert.equal(await lecturer.evaluate('typeof Quill'), 'function',JSON.stringify(FAILED_RESOURCES));
        await lecturer.until(`window.lecturerCalendar?.getEvents().length>=12 && document.querySelectorAll('#calendarEventList [data-calendar-event]').length===5`);
        assert.ok((await lecturer.evaluate(`document.querySelector('#calendarEventCount').textContent`)).includes('13'));
        await lecturer.click('[data-bs-target="#calendarNotificationsBody"]');await lecturer.until(`!document.querySelector('#calendarNotificationsBody.show') && !document.querySelector('#calendarNotificationsBody.collapsing')`);
        await lecturer.click('[data-bs-target="#calendarNotificationsBody"]');await lecturer.until(`document.querySelector('#calendarNotificationsBody.show')`);
        await lecturer.evaluate('CalendarWorkspace.openList()');await visibleModal(lecturer,'modalCalendarList');
        assert.equal(await lecturer.evaluate(`document.querySelectorAll('#calendarFullList [data-calendar-event]').length`),13);
        await lecturer.fill('#calendarListSearch','nghiên cứu 11');assert.equal(await lecturer.evaluate(`document.querySelectorAll('#calendarFullList [data-calendar-event]').length`),1);
        await closeModal(lecturer,'modalCalendarList');await lecturer.screenshot('calendar-workspace-lecturer-1440');
    });
    await test('deadline details use plain titles and compact dialogs for both roles',async()=>{
        await student.navigate('/student/calendar');await student.until(`window.studentCalendarWidget?.getEvents().length>0`);
        for(const page of [lecturer,student]){
            await page.evaluate(`CalendarWorkspace.openDetail(window.studentCalEvents.find(row=>row.status==='milestone').id)`);
            await visibleModal(page,'modalCalendarEventDetail');
            assert.ok(await page.evaluate(`document.getElementById('calendarDetailTitle').textContent.startsWith('Hạn nộp: ')`));
            assert.equal(await page.evaluate(`document.querySelector('#calendarDetailBody .swal2-icon')`),null);
            await closeModal(page,'modalCalendarEventDetail');
        }
        await lecturer.evaluate(`void Swal.fire({title:'Thông tin lịch hẹn',text:'Thời gian và nội dung cuộc họp.',icon:'info'})`);
        await lecturer.until('Swal.isVisible()');
        assert.equal(await lecturer.evaluate(`getComputedStyle(Swal.getIcon()).display`),'none');
        assert.ok(await lecturer.evaluate(`Swal.getTitle().getBoundingClientRect().height>0 && Swal.getHtmlContainer().textContent.includes('Thời gian')`));
        await lecturer.click('.swal2-confirm');
    });
    await test('rejection requires rich reason, allows removable optional files, and saves formatting',async()=>{
        await lecturer.fill('#calendarEventFilter','awaiting');await lecturer.click('#calendarEventList [data-calendar-event]');await visibleModal(lecturer,'modalCalendarEventDetail');
        await lecturer.click('#calendarDetailActions .btn-outline-danger');await visibleModal(lecturer,'modalCalendarResponse');
        const toolbar=await lecturer.evaluate(`['bold','italic','font','size','color','background','list'].every(name=>document.querySelector('#calendarResponseForm .ql-'+name))`);assert.ok(toolbar);
        await lecturer.click('#calendarResponseSubmit');await lecturer.until(`document.querySelector('#calendarResponseError').textContent.includes('lý do')`);
        await lecturer.click('#calendarResponseForm .ql-bold');await lecturer.click('#calendarResponseReason-editor');await lecturer.call('Input.insertText',{text:'Bận lịch giảng dạy, xin đổi giờ.'});
        await lecturer.until(`document.getElementById('calendarResponseReason').value.includes('<strong>')`);
        await lecturer.attach('#calendarResponseFiles',path.join(QA,'calendar-workspace-note.txt'));await lecturer.until(`document.querySelectorAll('#calendarResponseFileList button').length===1`);
        await lecturer.click('#calendarResponseFileList button');assert.equal(await lecturer.evaluate(`document.querySelectorAll('#calendarResponseFileList button').length`),0);
        await lecturer.attach('#calendarResponseFiles',path.join(QA,'calendar-workspace-note.txt'));await lecturer.screenshot('calendar-workspace-rich-rejection-1440');
        await lecturer.click('#calendarResponseSubmit');await lecturer.until(`!document.querySelector('#modalCalendarResponse.show')`);
        await lecturer.fill('#calendarEventFilter','rejected');await lecturer.until(`document.querySelector('#calendarEventList [data-calendar-event]')`);await lecturer.click('#calendarEventList [data-calendar-event]');await visibleModal(lecturer,'modalCalendarEventDetail');
        assert.ok(await lecturer.evaluate(`[...document.querySelectorAll('#calendarDetailBody .rich-text strong')].some(node=>node.textContent.includes('Bận lịch'))`));
        assert.equal(await lecturer.evaluate(`document.querySelectorAll('#calendarDetailBody .calendar-file-link').length`),1);
        await closeModal(lecturer,'modalCalendarEventDetail');
    });
    await test('student sees stored rejection and file after page reload',async()=>{
        await student.navigate('/student/calendar');await student.until(`window.studentCalendarWidget?.getEvents().length>0`);
        await student.fill('#calendarEventFilter','rejected');await student.click('#calendarEventList [data-calendar-event]');await visibleModal(student,'modalCalendarEventDetail');
        assert.ok(await student.evaluate(`document.querySelector('#calendarDetailBody').textContent.includes('Bận lịch giảng dạy')`));
        const file=await student.evaluate(`document.querySelector('#calendarDetailBody .calendar-file-link').getAttribute('href')`);
        assert.equal(await student.evaluate(`fetch(${JSON.stringify(file)}).then(r=>r.status)`),200);await closeModal(student,'modalCalendarEventDetail');
    });
    await test('invalid uploaded file keeps draft; student rejects without a file on mobile',async()=>{
        await viewport(student,390);await student.fill('#calendarEventFilter','awaiting');await student.click('#calendarEventList [data-calendar-event]');await visibleModal(student,'modalCalendarEventDetail');
        await student.click('#calendarDetailActions .btn-outline-danger');await visibleModal(student,'modalCalendarResponse');
        await student.click('#calendarResponseForm .ql-italic');await student.click('#calendarResponseReason-editor');await student.call('Input.insertText',{text:'Em bận lịch học, xin đổi buổi.'});
        await student.attach('#calendarResponseFiles',path.join(QA,'calendar-workspace-broken.pdf'));await student.click('#calendarResponseSubmit');
        await student.until(`document.querySelector('#calendarResponseError').textContent.length>0 && !document.querySelector('#calendarResponseSubmit').disabled`);
        assert.ok(await student.evaluate(`document.querySelector('#calendarResponseReason').value.includes('Em bận lịch học')`));
        await student.click('#calendarResponseFileList button');await student.screenshot('calendar-workspace-rich-rejection-390');
        const bounds=await student.evaluate(`(()=>{const modal=document.querySelector('#modalCalendarResponse .modal-content').getBoundingClientRect();const toolbar=document.querySelector('#calendarResponseForm .ql-toolbar').getBoundingClientRect();return {modal:modal.right,toolbar:toolbar.right,width:innerWidth,scroll:document.documentElement.scrollWidth};})()`);
        assert.ok(bounds.modal<=bounds.width && bounds.toolbar<=bounds.width && bounds.scroll<=bounds.width,bounds);
        await student.click('#calendarResponseSubmit');await student.until(`!document.querySelector('#modalCalendarResponse.show')`);
    });
    await test('overlap is visible before submit and still creates the meeting with file',async()=>{
        await lecturer.fill('#calendarEventFilter','upcoming');await openSchedule(lecturer);await meetingFields(lecturer,'QA overlapping schedule with attachment',future(1),'09:00','10:00');
        await lecturer.until(`!document.querySelector('[data-schedule-warning]').hidden && document.querySelector('[data-schedule-warning]').textContent.includes('vẫn có thể')`);
        assert.equal(await lecturer.evaluate(`document.getElementById('btnSubmitMeeting').disabled`),false);
        await lecturer.click('#modalScheduleMeeting .ql-bold');await lecturer.click('#meetingDesc-editor');await lecturer.call('Input.insertText',{text:'Tài liệu thảo luận có định dạng.'});
        await lecturer.attach('#meetingFiles',path.join(QA,'calendar-workspace-note.txt'));await lecturer.screenshot('calendar-workspace-overlap-warning-1440');
        await lecturer.click('#btnSubmitMeeting');await lecturer.until(`window.lecturerCalendar.getEvents().some(row=>row.title==='QA overlapping schedule with attachment')`);
        await lecturer.until(`Swal.isVisible() && Swal.getTitle().textContent==='Đã gửi lịch hẹn'`);await lecturer.click('.swal2-confirm');
        await lecturer.evaluate(`CalendarWorkspace.openDetail(window.lecturerCalendar.getEvents().find(row=>row.title==='QA overlapping schedule with attachment').id)`);await visibleModal(lecturer,'modalCalendarEventDetail');
        assert.ok(await lecturer.evaluate(`!!document.querySelector('#calendarDetailBody .rich-text strong')`));assert.equal(await lecturer.evaluate(`document.querySelectorAll('#calendarDetailBody .calendar-file-link').length`),1);
        await closeModal(lecturer,'modalCalendarEventDetail');
    });
    await test('both calendar pages fit phone and desktop; cancelled meeting remains searchable',async()=>{
        for(const [page,role] of [[lecturer,'lecturer'],[student,'student']]){
            for(const width of [390,1440]){
                await viewport(page,width);assert.equal(await page.evaluate(`document.documentElement.scrollWidth<=innerWidth`),true);
                await page.screenshot('calendar-workspace-'+role+'-'+width);
            }
        }
        await lecturer.fill('#calendarEventFilter','approved');await lecturer.click('#calendarEventList [data-calendar-event]');await visibleModal(lecturer,'modalCalendarEventDetail');
        await lecturer.click('#calendarDetailActions .btn-outline-danger');await visibleModal(lecturer,'modalCalendarResponse');
        await lecturer.click('#calendarResponseSubmit');await lecturer.until(`!document.querySelector('#modalCalendarResponse.show')`);
        await lecturer.fill('#calendarEventFilter','cancelled');await lecturer.until(`document.querySelector('#calendarEventList [data-calendar-event]')`);
        await lecturer.click('#calendarEventList [data-calendar-event]');await visibleModal(lecturer,'modalCalendarEventDetail');
        assert.ok(await lecturer.evaluate(`document.querySelector('#calendarDetailBody').textContent.includes('Lịch sử phản hồi')`));await closeModal(lecturer,'modalCalendarEventDetail');
    });
    await test('no runtime exceptions or unexpected HTTP errors',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.stack});console.log(error.stack);}
finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'calendar-workspace-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
