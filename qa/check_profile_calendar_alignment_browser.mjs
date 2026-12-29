// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: node --experimental-websocket qa/check_invitation_banners_approval_browser.mjs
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
    const student=await newPage(5),owner=await newPage(1),lecturer=await newPage(10),faculty=await newPage(20),candidate=await newPage(6),emptyLecturer=await newPage(11),reminderLecturer=await newPage(12);
    await viewport(student,1440);
    await test('directory opens the canonical profile instead of a duplicate detail view',async()=>{
        await student.navigate('/student/mentors');assert.equal(await student.evaluate(`!!document.getElementById('s-mentors-detail')`),false);
        await student.click('[data-mentor-profile="10"]');await student.until(`location.pathname==='/profile/10' && document.readyState==='complete'`);
        assert.equal(await student.evaluate(`document.querySelector('[data-profile-owner] h2').textContent`),'TS. Trương Tiến Tùng');
        assert.equal(await student.evaluate(`document.querySelectorAll('[data-mentor-project]').length`),10);
        assert.ok(await student.evaluate(`document.querySelector('[data-mentor-projects]').textContent.includes('1/5')`));
        await student.screenshot('canonical-lecturer-profile-1440');
    });
    await test('canonical lecturer portfolio fits a phone without overflowing actions',async()=>{
        await viewport(student,390);
        assert.ok(await student.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));
        assert.ok(await student.evaluate(`[...document.querySelectorAll('.portfolio-header-actions .btn')].every(n=>{const b=n.getBoundingClientRect();return b.left>=0&&b.right<=innerWidth&&b.height<=44;})`));
        await student.screenshot('canonical-lecturer-profile-390');await viewport(student,1440);
    });
    await test('project pagination and a second teacher retain correct identities',async()=>{
        await student.click('a[href*="projects_page=2"]');await student.until(`location.search.includes('projects_page=2') && document.readyState==='complete'`);
        assert.equal(await student.evaluate(`document.querySelectorAll('[data-mentor-project]').length`),3);
        await student.navigate('/profile/11');assert.equal(await student.evaluate(`document.querySelector('[data-profile-owner] h2').textContent`),'ThS. Lê Thị Thanh Thủy');
        assert.ok(await student.evaluate(`document.querySelector('[data-mentor-projects]').textContent.includes('Thành viên hội đồng')`));
    });
    await test('registration preserves its chosen research field and academic major when choosing a mentor',async()=>{
        await student.navigate('/student/register');await student.fill('#registerMajorSelect','Công nghệ phần mềm');
        await student.evaluate(`void selectRegMentor(12,'QA lecturer 12','','qa12@example.invalid','AI')`);
        assert.equal(await student.evaluate(`document.getElementById('registerMajorSelect').value`),'Công nghệ phần mềm');
        assert.equal(await student.evaluate(`fetch('/api/profile/5').then(r=>r.json()).then(r=>r.major)`),'Cử nhân Công nghệ thông tin');
    });
    await test('mentor picker prioritizes proposal research, with separate explicit all-mentors option',async()=>{
        await student.evaluate(`void openMentorPickerModal()`);await visibleModal(student,'modalSpaMentorPicker');
        await student.until(`!!document.querySelector('[data-research-fit]')`);
        assert.equal(await student.evaluate(`document.querySelector('[data-mentor-id="12"]').classList.contains('d-none')`),true);
        assert.equal(await student.evaluate(`document.querySelector('[data-mentor-id="13"]').classList.contains('d-none')`),false);
        await student.click('#regShowAllMentors');await student.until(`!document.querySelector('[data-mentor-id="12"]').classList.contains('d-none')`);
        const ranked=await student.evaluate(`[...document.querySelectorAll('.mentor-picker-card:not(.d-none)')].map(n=>Number(n.dataset.mentorId))`);
        assert.ok(ranked.indexOf(13)<ranked.indexOf(12));await closeModal(student,'modalSpaMentorPicker');
    });
    await test('viewing a profile and choosing from it retains the registration draft',async()=>{
        await student.fill('#registerTopicNameVi','QA preserved registration draft');await student.evaluate(`void showMentorDetailInfo(13)`);
        await student.until(`location.pathname==='/profile/13' && document.readyState==='complete'`);
        await student.click('[data-select-profile-mentor]');await student.until(`location.pathname==='/student/register' && document.readyState==='complete' && !!window.regSelectedMentor`);
        assert.equal(await student.evaluate(`document.getElementById('registerTopicNameVi').value`),'QA preserved registration draft');
        assert.equal(await student.evaluate(`window.regSelectedMentor.id`),13);assert.equal(await student.evaluate(`document.getElementById('registerMajorSelect').value`),'Công nghệ phần mềm');
    });
    await test('registration research mismatch can be cancelled without changing the field',async()=>{
        await candidate.navigate('/student/register');await candidate.fill('#registerTopicNameVi','QA confirmed cross-direction proposal');await candidate.fill('#registerMajorSelect','Công nghệ phần mềm');
        await candidate.evaluate(`void selectRegMentor(12,'QA lecturer 12','','qa12@example.invalid','AI')`);
        await candidate.click('#submitTopicRegistration');await candidate.until(`document.querySelector('.swal2-title')?.textContent.includes('Xác nhận gửi')`);await candidate.click('.swal2-confirm');
        await candidate.until(`document.querySelector('.swal2-title')?.textContent==='Khác hướng nghiên cứu'`);await candidate.click('.swal2-cancel');await candidate.until(`!document.querySelector('.swal2-popup')`);
        assert.equal(await candidate.evaluate(`document.getElementById('registerMajorSelect').value`),'Công nghệ phần mềm');
    });
    await test('registration continues after explicit research-mismatch acceptance',async()=>{
        await candidate.click('#submitTopicRegistration');await candidate.until(`document.querySelector('.swal2-title')?.textContent.includes('Xác nhận gửi')`);await candidate.click('.swal2-confirm');
        await candidate.until(`document.querySelector('.swal2-title')?.textContent==='Khác hướng nghiên cứu'`);await candidate.click('.swal2-confirm');
        await candidate.until(`document.querySelector('.swal2-title')?.textContent.includes('thành công') || !!window.currentTopicId`);
        assert.ok(await candidate.evaluate(`!document.body.textContent.includes('chưa phù hợp với đề tài')`));
    });
    await test('faculty confirmation explains mismatch while preserving simultaneous approval',async()=>{
        await faculty.navigate('/faculty/assignment');await faculty.click('[data-reassign="2"]');await visibleModal(faculty,'modalReassign');await faculty.until(`!!document.querySelector('input[name=asgMentor]')`);
        assert.equal(await faculty.evaluate(`!!document.querySelector('input[name=asgMentor][value="12"]')`),false);
        await faculty.click('#asgShowAll');await faculty.until(`!!document.querySelector('input[name=asgMentor][value="12"]')`);await faculty.click('input[name=asgMentor][value="12"]');await faculty.click('#asgConfirm');
        await faculty.until(`!!document.querySelector('.swal2-title')`);assert.ok(await faculty.evaluate(`document.querySelector('.swal2-html-container').textContent.includes('khác hướng nghiên cứu')`));
        assert.equal(await faculty.evaluate(`document.querySelector('.swal2-confirm').textContent`),'Chuyển & phê duyệt');await faculty.click('.swal2-cancel');await closeModal(faculty,'modalReassign');
    });
    const shapes=[];
    for(const width of [1440,390])for(const [page,route,label] of [[owner,'/student/calendar','student'],[lecturer,'/lecturer/calendar','lecturer']]){
        await page.navigate(route);await viewport(page,width);
        await test('shared meeting form '+label+' '+width,async()=>{
            await openSchedule(page);
            assert.equal(await page.evaluate(`document.getElementById('meetingTopicId').value`),'1');
            shapes.push(await page.evaluate(`[...document.querySelectorAll('#formStudentScheduleMeeting input,#formStudentScheduleMeeting textarea')].map(n=>({id:n.id,type:n.type})).filter(n=>n.id)`));
            assert.ok(await page.evaluate(`(()=>{const modal=document.querySelector('#modalScheduleMeeting .modal-content').getBoundingClientRect();return modal.left>=0&&modal.right<=innerWidth&&modal.top>=0&&modal.bottom<=innerHeight;})()`));
            assert.ok(await page.evaluate(`[...document.querySelectorAll('#modalScheduleMeeting .btn')].every(n=>n.getBoundingClientRect().height<=44)`));
            await page.screenshot('shared-schedule-'+label+'-'+width);await closeModal(page,'modalScheduleMeeting');
        });
    }
    await test('both roles use identical common meeting fields',async()=>{for(const shape of shapes)assert.deepEqual(shape,shapes[0]);});
    await test('empty lecturer cannot submit a schedule with fabricated topic data',async()=>{
        await emptyLecturer.navigate('/lecturer/calendar');await openSchedule(emptyLecturer);assert.equal(await emptyLecturer.evaluate(`document.getElementById('btnSubmitMeeting').disabled`),true);await closeModal(emptyLecturer,'modalScheduleMeeting');
    });
    await test('student schedules through the common form without reloading the page',async()=>{
        await owner.navigate('/student/calendar');await openSchedule(owner);await meetingFields(owner,'QA student common meeting',future(4));
        await owner.evaluate(`window.qaCalendarDocument='stable'`);await owner.click('#btnSubmitMeeting');await owner.until(`!document.querySelector('#modalScheduleMeeting.show')`);
        await owner.until(`window.studentCalEvents?.some(row=>row.title==='QA student common meeting')`);
        assert.equal(await owner.evaluate('window.qaCalendarDocument'),'stable');
    });
    await test('lecturer schedules with the same title/date payload and no reload',async()=>{
        await lecturer.navigate('/lecturer/calendar');await openSchedule(lecturer);await meetingFields(lecturer,'QA lecturer common meeting',future(5),'11:00','12:00');
        await lecturer.evaluate(`window.qaCalendarDocument='stable'`);await lecturer.click('#btnSubmitMeeting');await lecturer.until(`!document.querySelector('#modalScheduleMeeting.show')`);
        await lecturer.until(`window.lecturerCalendar?.getEvents().some(row=>row.title==='QA lecturer common meeting')`);assert.equal(await lecturer.evaluate('window.qaCalendarDocument'),'stable');
    });
    await test('overlapping times warn and still create the meeting',async()=>{
        await openSchedule(lecturer);await meetingFields(lecturer,'QA conflicting common meeting',future(4));await lecturer.click('#btnSubmitMeeting');
        await lecturer.until(`!document.querySelector('#modalScheduleMeeting.show')`);await lecturer.until(`window.lecturerCalendar.getEvents().some(row=>row.title==='QA conflicting common meeting')`);await lecturer.until(`Swal.isVisible()`);await lecturer.click('.swal2-confirm');
    });
    await test('reminder uses the shared form with a date and deadline time',async()=>{
        await reminderLecturer.navigate('/lecturer/calendar');await viewport(reminderLecturer,390);await openSchedule(reminderLecturer,'reminder');assert.equal(await reminderLecturer.evaluate(`document.querySelector('[data-schedule-end]').hidden`),true);
        await reminderLecturer.fill('#meetingTitle','QA common reminder');await reminderLecturer.fill('#meetingDate',future(6));await reminderLecturer.fill('#meetingStartTime','14:00');await reminderLecturer.click('#btnSubmitMeeting');
        await reminderLecturer.until(`!document.querySelector('#modalScheduleMeeting.show')`);await reminderLecturer.until(`window.lecturerCalendar.getEvents().some(row=>row.title.includes('QA common reminder'))`);
    });
    await test('no runtime exceptions or unexpected HTTP errors',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.stack});console.log(error.stack);}
finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'profile-calendar-alignment-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
