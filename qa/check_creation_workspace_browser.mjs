// Real Chrome interactions against the dedicated synthetic QA server.
// Start qa/serve_workspace_review.py, then run with:
// node --experimental-websocket qa/check_creation_workspace_browser.mjs
// Email-file cases use qa/run_email_download_browser.py with its dedicated fixture.
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5056';
const RESULTS=[];
const ERRORS=[];
const NETWORK_ERRORS=[];
const TEST_FILTER=process.env.HOU_QA_BROWSER_FILTER ? new RegExp(process.env.HOU_QA_BROWSER_FILTER) : null;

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
    async screenshot(name){await this.evaluate(`Promise.race([Promise.all(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{}))),new Promise(resolve=>setTimeout(resolve,1200))])`);await this.call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false}).then(result=>fs.writeFile(path.join(QA,'browser-'+name+'.png'),Buffer.from(result.data,'base64')));}
}

const version=await fetch('http://127.0.0.1:9227/json/version').then(response=>response.json());
const browser=await CDP.connect(version.webSocketDebuggerUrl);
const contexts=[];
const emailDownloads=new Map();
browser.listeners.push(({method,params})=>{
 if(method==='Browser.downloadWillBegin')emailDownloads.set(params.guid,{...params,state:'started'});
 if(method==='Browser.downloadProgress')Object.assign(emailDownloads.get(params.guid)||{},params);
});
async function newPage(uid){
    const context=await browser.call('Target.createBrowserContext');contexts.push(context.browserContextId);
    const target=await browser.call('Target.createTarget',{url:'about:blank',browserContextId:context.browserContextId});
    const page=await CDP.connect('ws://127.0.0.1:9227/devtools/page/'+target.targetId);
    page.contextId=context.browserContextId;
    page.label='QA '+uid;
    page.listeners.push(message=>{if(message.method==='Runtime.exceptionThrown')ERRORS.push({page:page.label,error:message.params.exceptionDetails.exception?.description || message.params.exceptionDetails.text});});
    page.listeners.push(message=>{if(message.method==='Network.responseReceived'){
        const response=message.params.response;
        if(response.url.startsWith(BASE) && (response.status>=500 || response.status===404))
            NETWORK_ERRORS.push({page:page.label,url:response.url,status:response.status});
    }});
    await page.call('Page.enable');await page.call('Runtime.enable');await page.call('Network.enable');
    await page.navigate('/login');
    if(uid==null)return page;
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
async function test(name,operation){if(TEST_FILTER && !TEST_FILTER.test(name))return;try{await operation();RESULTS.push({name,status:'PASS'});}catch(error){RESULTS.push({name,status:'FAIL',error:error.message});}
    console.log(JSON.stringify(RESULTS.at(-1)));}
async function visibleModal(page,id){await page.until(`document.querySelector('#${id}.show') && document.querySelector('#${id}').getBoundingClientRect().height>0`);
    await page.until(`(()=>{const node=document.querySelector('#${id} .modal-header');const box=node.getBoundingClientRect();return node.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2));})()`);}
async function closeModal(page,id){await page.click('#'+id+' [data-bs-dismiss=modal]');await page.until(`!document.querySelector('#${id}.show') && !document.querySelector('.modal-backdrop')`);}

async function viewport(page,width){await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});await page.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});await new Promise(resolve=>setTimeout(resolve,350));}
async function press(page,selector){await page.call('Page.bringToFront');await page.until(`(()=>{const n=document.querySelector(${JSON.stringify(selector)});if(!n)return false;n.scrollIntoView({block:'center',behavior:'instant'});const r=n.getBoundingClientRect();return n.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));})()`,4000);await new Promise(resolve=>setTimeout(resolve,250));const point=await page.evaluate(`(()=>{const node=document.querySelector(${JSON.stringify(selector)});if(!node)throw Error('Missing: '+${JSON.stringify(selector)});node.scrollIntoView({block:'center',behavior:'instant'});const box=node.getBoundingClientRect(),x=box.x+box.width/2,y=box.y+box.height/2;if(!node.contains(document.elementFromPoint(x,y)))throw Error('Covered: '+${JSON.stringify(selector)});return {x,y};})()`);await page.call('Input.dispatchMouseEvent',{type:'mousePressed',...point,button:'left',clickCount:1});await page.call('Input.dispatchMouseEvent',{type:'mouseReleased',...point,button:'left',clickCount:1});}
const day=offset=>{const date=new Date();date.setDate(date.getDate()+offset);return date.toISOString().slice(0,10);};
async function openCreate(page){await press(page,'[data-bs-target="#modalCreateBatch"]');await visibleModal(page,'modalCreateBatch');}
async function closePopup(page){await press(page,'.swal2-confirm');await page.until(`!document.querySelector('.swal2-popup')`);}
async function batchFields(page,prefix,name,offset=1){
    const year=new Date().getFullYear()+offset;
    await page.fill('#'+prefix+'BatchName',name);await page.fill('#'+prefix+'BatchYear',year+'-'+(year+1));
    const start='01/09/'+year,end='31/08/'+(year+1);
    await page.fill('#'+prefix+'BatchStartDisplay',start);await page.fill('#'+prefix+'BatchEndDisplay',end);
}
async function size(page,width,height){await page.call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<576});await new Promise(resolve=>setTimeout(resolve,350));}
async function inside(page,selector){const b=await page.evaluate(`(()=>{const r=document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect();return {top:r.top,bottom:r.bottom,width:r.width,height:r.height,view:innerHeight};})()`);assert.ok(b.height>0 && b.bottom<=b.view+1 && b.top>=0,JSON.stringify(b));return b;}
async function prepareEmailDownloads(page){
 page.downloadPath=path.resolve(QA,'../scratch/email-browser-downloads',page.contextId);
 await fs.mkdir(page.downloadPath,{recursive:true});
 await browser.call('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:page.downloadPath,browserContextId:page.contextId,eventsEnabled:true});
}
async function emailDownload(page,trigger){
 const previous=new Set(emailDownloads.keys());await trigger();const end=Date.now()+25000;
 while(Date.now()<end){
  const download=[...emailDownloads.values()].find(item=>!previous.has(item.guid) && item.state==='completed');
  if(download){
   assert.ok(download.suggestedFilename.toLowerCase().endsWith('.pdf'),download.suggestedFilename);
   const actual=await fs.readFile(path.join(page.downloadPath,download.guid));
   assert.deepEqual(actual,await fs.readFile(path.resolve(QA,'../scratch/email-download-expected.pdf')));
   return download;
  }
  await new Promise(resolve=>setTimeout(resolve,100));
 }
 throw new Error('Expected a complete PDF download after login');
}
try{
 if(process.env.HOU_QA_EMAIL_DOWNLOAD==='1'){
 await test('email download returns a fresh phone and desktop browser to the PDF after login',async()=>{
  for(const width of [390,1440]){
   const visitor=await newPage();await size(visitor,width,900);await prepareEmailDownloads(visitor);
   await visitor.navigate('/qa/email-download-mail');
   const target=await visitor.evaluate(`new URL(document.querySelector('a[href*="/api/submission-rounds/documents/"]').href).pathname`);
   const before=emailDownloads.size;
   await press(visitor,'a[href*="/api/submission-rounds/documents/"]');
   await visitor.until(`location.pathname==='/login' && document.querySelector('input[name=next]')?.value===${JSON.stringify(target)}`);
   assert.equal(emailDownloads.size,before);
   assert.ok(await visitor.evaluate(`document.body.textContent.includes('Đăng nhập để tiếp tục') && document.documentElement.scrollWidth<=innerWidth+1`));
   await visitor.screenshot('email-file-login-'+width);
   await visitor.fill('input[name=username]','qa1');await visitor.fill('input[name=password]','wrong');
   await press(visitor,'form button[type=submit]');
   await visitor.until(`document.querySelector('.alert-danger') && document.querySelector('input[name=next]')?.value===${JSON.stringify(target)}`);
   await visitor.fill('input[name=username]','qa1');await visitor.fill('input[name=password]','QaOnly-2026!');
   const downloaded=await emailDownload(visitor,()=>press(visitor,'form button[type=submit]'));
   assert.ok(downloaded.url.endsWith(target));
  }
 });
 await test('email download stays direct for a user already signed in',async()=>{
  const visitor=await newPage(1);await prepareEmailDownloads(visitor);await visitor.navigate('/qa/email-download-mail');
  await emailDownload(visitor,()=>press(visitor,'a[href*="/api/submission-rounds/documents/"]'));
  assert.equal(await visitor.evaluate('location.pathname'),'/qa/email-download-mail');
 });
 await test('email download denies unrelated accounts with HTML while API fetches retain JSON',async()=>{
  const visitor=await newPage();await size(visitor,390,900);await prepareEmailDownloads(visitor);
  await visitor.navigate('/qa/email-download-mail');const before=emailDownloads.size;
  const target=await visitor.evaluate(`new URL(document.querySelector('a[href*="/api/submission-rounds/documents/"]').href).pathname`);
  await press(visitor,'a[href*="/api/submission-rounds/documents/"]');
  await visitor.until(`location.pathname==='/login' && document.querySelector('input[name=next]')`);
  await visitor.fill('input[name=username]','qa3');await visitor.fill('input[name=password]','QaOnly-2026!');
  await press(visitor,'form button[type=submit]');
  await visitor.until(`document.readyState==='complete' && location.pathname===${JSON.stringify(target)} && document.querySelector('h1')?.textContent.includes('Forbidden')`);
  assert.equal(await visitor.evaluate('document.contentType'),'text/html');assert.equal(emailDownloads.size,before);
  await visitor.screenshot('email-file-access-denied-phone');
  const anonymous=await newPage();
  const api=await anonymous.evaluate(`(async()=>{const response=await fetch(${JSON.stringify(target)},{headers:{Accept:'application/json'}});return {status:response.status,type:response.headers.get('Content-Type'),body:await response.json()};})()`);
  assert.equal(api.status,401);assert.ok(api.type.includes('application/json'));assert.ok(api.body.error);
 });
 }
 const lecturer=await newPage(10);
 await test('progress distinguishes two groups and switches the existing report workspace',async()=>{
  await size(lecturer,1440,900);await lecturer.navigate('/lecturer/progress');
  assert.equal(await lecturer.evaluate(`document.querySelectorAll('.mentored-group').length`),2);
  assert.equal(await lecturer.evaluate(`document.querySelectorAll('.mentored-group[open]').length`),0);
  assert.equal(await lecturer.evaluate(`document.querySelector('#mentored-group-choice').value`),'');
  await lecturer.fill('#mentored-group-choice','mentored-group-1');
  assert.equal(await lecturer.evaluate(`document.querySelector('.mentored-group[open]').id`),'mentored-group-1');
  assert.ok(await lecturer.evaluate(`document.querySelector('#mentored-group-1>summary').textContent.includes('QA Nhóm A')`));
  await lecturer.screenshot('lecturer-groups-separated-1440');
  await size(lecturer,390,844);await lecturer.screenshot('lecturer-groups-separated-390');
  assert.ok(await lecturer.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));
 });
 await test('lecturer desktop conversation keeps its input inside the viewport',async()=>{
  await size(lecturer,1917,901);await lecturer.navigate('/lecturer/chat');await lecturer.until(`document.querySelector('.chat-group-item')`);await press(lecturer,'.chat-group-item');
  await lecturer.until(`document.querySelector('#chat-messages-container .chat-message, #chat-messages-container .notice-empty') && !document.querySelector('#chat-messages-container').textContent.includes('Đang tải')`);
  await inside(lecturer,'#chat-send-btn');assert.equal(await lecturer.evaluate(`getComputedStyle(document.querySelector('#chat-back-button')).display`),'none');
  await lecturer.fill('#chat-input-field','QA visible lecturer composer');await press(lecturer,'#chat-send-btn');await lecturer.until(`document.querySelector('#chat-messages-container').textContent.includes('QA visible lecturer composer')`);
  await lecturer.screenshot('lecturer-chat-contained-1917');
 });
 await test('short desktop and phone chat retain separate layouts',async()=>{
  await size(lecturer,1024,650);await inside(lecturer,'#chat-send-btn');await size(lecturer,390,844);await inside(lecturer,'#chat-send-btn');
  assert.notEqual(await lecturer.evaluate(`getComputedStyle(document.querySelector('#chat-back-button')).display`),'none');await lecturer.screenshot('lecturer-chat-contained-390');
 });
 await test('lecturer calendar, centered badge and chat shortcut stay contained',async()=>{
  await size(lecturer,1917,901);await lecturer.navigate('/lecturer/calendar');await lecturer.until(`document.querySelector('.fc-daygrid')`);await inside(lecturer,'.calendar-board');
  const centered=await lecturer.evaluate(`(()=>{const e=document.querySelector('.calendar-notification-count');const r=e.getBoundingClientRect();const range=document.createRange();range.selectNodeContents(e);const t=range.getBoundingClientRect();return {x:Math.abs(t.x+t.width/2-r.x-r.width/2),y:Math.abs(t.y+t.height/2-r.y-r.height/2)};})()`);assert.ok(centered.x<2 && centered.y<2,JSON.stringify(centered));
  assert.equal(await lecturer.evaluate(`document.querySelectorAll('#view-l-calendar button[onclick="ResearchSchedule.open()"]').length`),1);
  await lecturer.screenshot('lecturer-calendar-contained-1917');await size(lecturer,1024,650);await inside(lecturer,'.calendar-board');
  await press(lecturer,'.calendar-help a');await lecturer.until(`location.pathname==='/lecturer/chat'`);
 });
 await test('one schedule entry opens the same form for meetings and reminders',async()=>{
  await size(lecturer,390,844);await lecturer.navigate('/lecturer/calendar');await lecturer.until(`document.querySelector('.fc-daygrid')`);
  await press(lecturer,'#view-l-calendar button[onclick="ResearchSchedule.open()"]');await visibleModal(lecturer,'modalScheduleMeeting');
  assert.equal(await lecturer.evaluate(`document.querySelector('#researchScheduleTitle').textContent.trim()`),'Đặt lịch');await lecturer.fill('#scheduleKind','reminder');assert.equal(await lecturer.evaluate(`document.querySelector('[data-schedule-end]').hidden`),true);
  await lecturer.fill('#scheduleKind','meeting');assert.equal(await lecturer.evaluate(`document.querySelector('[data-schedule-end]').hidden`),false);await closeModal(lecturer,'modalScheduleMeeting');
 });
 const student=await newPage(5);
 await test('group tab updates a newly registered topic without a page reload',async()=>{
  await size(student,1440,900);await student.navigate('/student/group');assert.ok(await student.evaluate(`document.querySelector('#view-s-group').textContent.includes('Chưa đăng ký')`));
  await student.evaluate(`window.qaPageIdentity='preserved';`);
  const result=await student.evaluate(`(async()=>{const r=await fetch('/api/topics/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA newly submitted group topic',batch_id:1,mentor_id:10,members:[5],research_field:'Công nghệ phần mềm',confirm_research_mismatch:true})});return {status:r.status,body:await r.json()};})()`);assert.equal(result.status,201,JSON.stringify(result));
  await student.evaluate(`switchTab('s-group')`);await student.until(`document.querySelector('#view-s-group h3')?.textContent.includes('QA newly submitted group topic')`);assert.equal(await student.evaluate(`window.qaPageIdentity`),'preserved');
  await student.screenshot('student-group-refreshed-after-register');
  const groupDiagnostic=await student.evaluate(`({text:document.querySelector('#view-s-group').textContent.slice(0,4000),children:[...document.querySelector('#view-s-group').children].map(n=>({tag:n.tagName,id:n.id})),headings:[...document.querySelectorAll('#view-s-group h3,#view-s-group h4')].map(n=>n.textContent)})`);
  await fs.writeFile(path.join(QA,'group-view-browser-diagnostic.json'),JSON.stringify(groupDiagnostic,null,2));
  assert.equal(groupDiagnostic.headings.some(text=>text.includes('Chưa đăng ký đề tài NCKH')),false);
 });
 const faculty=await newPage(20);
 await test('faculty report pending notices remain visible below collapsed controls on desktop and phone',async()=>{
  await faculty.navigate('/faculty/topics');await faculty.until(`document.querySelector('[data-faculty-report-attention]')`);
  for(const width of [1917,1440,390]){
   await size(faculty,width,900);
   assert.equal(await faculty.evaluate(`document.querySelectorAll('.faculty-topic-reports[open]').length`),0);
   const notice=await faculty.evaluate(`(()=>{const row=document.querySelector('[data-faculty-topic-row="1"]'),note=row.querySelector('[data-faculty-report-attention]'),toggle=row.querySelector('.faculty-topic-reports>summary');note.scrollIntoView({block:'center',inline:'center',behavior:'instant'});const box=note.getBoundingClientRect(),button=toggle.getBoundingClientRect();return {count:note.querySelector('[data-faculty-pending-count]').textContent,pending:note.classList.contains('has-pending'),visible:box.height>0,below:box.top>=button.bottom+8,aligned:Math.abs(box.left-button.left)<1,contained:box.left>=0 && box.right<=innerWidth+1,hint:!note.querySelector('[data-faculty-pending-hint]').hidden,fontWeight:Number(getComputedStyle(note.querySelector('[data-faculty-pending-count]')).fontWeight)};})()`);
   assert.equal(notice.count,'1');assert.ok(notice.pending && notice.visible && notice.below && notice.aligned && notice.contained && notice.hint && notice.fontWeight>=700,JSON.stringify(notice));
   assert.ok(await faculty.evaluate(`(()=>{const note=document.querySelector('[data-faculty-topic-row="2"] [data-faculty-report-attention]');return note.classList.contains('is-clear') && note.querySelector('[data-faculty-pending-count]').textContent==='0' && note.querySelector('[data-faculty-pending-hint]').hidden;})()`));
   assert.ok(await faculty.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));
   await faculty.screenshot('faculty-report-pending-notice-'+width);
  }
 });
 await test('faculty report lists start compact and expand independently for many topics',async()=>{
  await size(faculty,1440,900);await faculty.navigate('/faculty/topics');
  await faculty.until(`document.querySelectorAll('.faculty-topic-reports').length>=2`);
  if(process.env.HOU_QA_REPORT_SCALE)assert.ok(await faculty.evaluate(`document.querySelectorAll('[data-faculty-topic-row]').length>=12`));
  assert.equal(await faculty.evaluate(`document.querySelectorAll('.faculty-topic-reports[open]').length`),0);
  assert.equal(await faculty.evaluate(`document.querySelectorAll('.faculty-report-button').length>0 && [...document.querySelectorAll('.faculty-report-button')].every(button=>button.getBoundingClientRect().height===0)`),true);
  const secondPanel=await faculty.evaluate(`[...document.querySelectorAll('.faculty-topic-reports')].find(panel=>panel.id!=='faculty-topic-reports-1').id`);
  const collapsedHeight=await faculty.evaluate(`document.querySelector('[data-faculty-topic-row="1"]').getBoundingClientRect().height`);
  await faculty.screenshot('faculty-topic-reports-collapsed-1440');
  await press(faculty,'#faculty-topic-reports-1>summary');
  await faculty.until(`document.querySelector('#faculty-topic-reports-1').open`);
  assert.ok(await faculty.evaluate(`document.querySelector('[data-faculty-topic-row="1"]').getBoundingClientRect().height>${collapsedHeight}+100`));
  assert.ok(await faculty.evaluate(`document.querySelector('#faculty-topic-reports-1>summary').innerText.includes('Thu gọn hồ sơ')`));
  await press(faculty,'#'+secondPanel+'>summary');
  assert.equal(await faculty.evaluate(`document.querySelectorAll('.faculty-topic-reports[open]').length`),2);
  await press(faculty,'#faculty-topic-reports-1>summary');
  assert.ok(await faculty.evaluate(`!document.querySelector('#faculty-topic-reports-1').open && document.querySelector('#${secondPanel}').open`));
  assert.ok(await faculty.evaluate(`Math.abs(document.querySelector('[data-faculty-topic-row="1"]').getBoundingClientRect().height-${collapsedHeight})<2`));
  assert.ok(await faculty.evaluate(`document.querySelector('[data-faculty-topic-row="1"] .faculty-report-summary').getBoundingClientRect().height>0 && document.querySelector('[data-faculty-topic-row="1"] .faculty-topic-actions').getBoundingClientRect().height>0`));
  await press(faculty,'#'+secondPanel+'>summary');
 });
 await test('faculty report controls support keyboard and phone layouts',async()=>{
  await faculty.navigate('/faculty/topics');await faculty.until(`document.querySelector('#faculty-topic-reports-1>summary')`);
  for(const width of [1440,390]){
   await size(faculty,width,900);
   await faculty.call('Page.bringToFront');
   await faculty.evaluate(`(()=>{const summary=document.querySelector('#faculty-topic-reports-1>summary');summary.scrollIntoView({block:'center',inline:'center',behavior:'instant'});summary.focus();})()`);
   assert.equal(await faculty.evaluate(`document.activeElement===document.querySelector('#faculty-topic-reports-1>summary')`),true,'report summary receives keyboard focus');
   await faculty.call('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13,text:'\r',unmodifiedText:'\r'});
   await faculty.call('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});
   await faculty.until(`document.querySelector('#faculty-topic-reports-1').open`);
   assert.ok(await faculty.evaluate(`document.querySelector('#faculty-topic-reports-1 .faculty-report-button').getBoundingClientRect().height>0`));
   assert.ok(await faculty.evaluate(`(()=>{const box=document.querySelector('#faculty-topic-reports-1>summary').getBoundingClientRect();return box.left>=0 && box.right<=innerWidth+1;})()`));
   await faculty.screenshot('faculty-topic-reports-expanded-'+width);
   await faculty.call('Input.dispatchKeyEvent',{type:'keyDown',key:' ',code:'Space',windowsVirtualKeyCode:32,text:' ',unmodifiedText:' '});
   await faculty.call('Input.dispatchKeyEvent',{type:'keyUp',key:' ',code:'Space',windowsVirtualKeyCode:32});
   await faculty.until(`!document.querySelector('#faculty-topic-reports-1').open`);
   await press(faculty,'#faculty-topic-reports-1>summary');
   assert.ok(await faculty.evaluate(`document.querySelector('#faculty-topic-reports-1').open`));
   await press(faculty,'#faculty-topic-reports-1>summary');
   assert.ok(await faculty.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));
   await faculty.screenshot('faculty-topic-reports-collapsed-'+width);
  }
 });
 await test('faculty report collapse preserves topic search and status filtering',async()=>{
  await size(faculty,1440,900);await faculty.navigate('/faculty/topics');
  await faculty.fill('#topicSearchInput','QA compact topic 12');
  const hasScaledTopics=await faculty.evaluate(`!!document.querySelector('[data-faculty-topic-row="12"]')`);
  if(hasScaledTopics){
   assert.equal(await faculty.evaluate(`[...document.querySelectorAll('[data-faculty-topic-row]')].filter(row=>getComputedStyle(row).display!=='none').length`),1);
   assert.ok(await faculty.evaluate(`getComputedStyle(document.querySelector('[data-faculty-topic-row="12"]')).display!=='none'`));
  }
  await faculty.fill('#topicSearchInput','');
  await press(faculty,'.btn-filter[onclick*="faculty_pending"]');
  assert.equal(await faculty.evaluate(`[...document.querySelectorAll('[data-faculty-topic-row]')].filter(row=>getComputedStyle(row).display!=='none').length`),0);
  await press(faculty,'.btn-filter[onclick*="all"]');
  assert.equal(await faculty.evaluate(`document.querySelectorAll('.faculty-topic-reports[open]').length`),0);
 });
 await test('faculty report decisions and archived lifecycle stay separate with aligned actions',async()=>{
  await size(faculty,1917,901);await faculty.navigate('/faculty/topics');
  assert.ok(await faculty.evaluate(`document.querySelector('[data-faculty-review-key="round:1"] [data-faculty-review-badge]').textContent==='Khoa đã duyệt'`));
  assert.ok(await faculty.evaluate(`document.querySelector('[data-faculty-review-key="round:1"]').textContent.includes('Đợt đã lưu trữ')`));
  for(const state of ['awaiting_faculty','awaiting_mentor','revision_required','approved'])assert.ok(await faculty.evaluate(`!!document.querySelector('[data-review-state="${state}"]')`));
  await faculty.evaluate(`document.querySelectorAll('.faculty-topic-reports').forEach(panel=>panel.open=true)`);
  const geometry=await faculty.evaluate(`(()=>{const reports=[...document.querySelectorAll('.faculty-report-button')];const actions=[...document.querySelectorAll('.faculty-topic-actions')];return {
   reports:reports.every(button=>{const documentBox=button.querySelector('.faculty-report-document').getBoundingClientRect(),status=button.querySelector('[data-faculty-review-badge]').getBoundingClientRect(),box=button.getBoundingClientRect();return documentBox.right<=status.left-6 && status.right<=box.right-6;}),
   actions:actions.every(group=>{const boxes=[...group.querySelectorAll('.btn')].map(node=>node.getBoundingClientRect());return boxes.every(box=>Math.abs(box.left-boxes[0].left)<1 && Math.abs(box.width-boxes[0].width)<1 && box.height>=33);})};})()`);
  assert.ok(geometry.reports && geometry.actions,JSON.stringify(geometry));
  assert.ok(await faculty.evaluate(`(()=>{const table=document.querySelector('.faculty-topics-table');return Math.abs(table.getBoundingClientRect().width-table.tHead.getBoundingClientRect().width)<2 && getComputedStyle(table).display==='table';})()`));
  await faculty.screenshot('faculty-topic-reports-clear-1917');
  await size(faculty,1440,900);assert.ok(await faculty.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));await faculty.screenshot('faculty-topic-reports-clear-1440');
  await size(faculty,390,844);assert.ok(await faculty.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));await faculty.screenshot('faculty-topic-reports-clear-390');
 });
 await test('faculty lecturer name and view-profile button open the selected canonical profile',async()=>{
  await size(faculty,1440,900);await faculty.navigate('/faculty/lecturers');
  await press(faculty,'[data-lecturer-profile-button="10"]');await faculty.until(`document.readyState==='complete' && location.pathname==='/profile/10' && document.title.includes('QA lecturer 10')`);
  assert.ok(await faculty.evaluate(`document.querySelector('[data-mentor-project]')!==null`));
  assert.ok(await faculty.evaluate(`!document.body.textContent.includes('function current_academic_year')`));
  await faculty.screenshot('faculty-selected-lecturer-profile-10');
  await faculty.navigate('/faculty/lecturers');await press(faculty,'[data-lecturer-profile="11"]');await faculty.until(`document.readyState==='complete' && location.pathname==='/profile/11' && document.title.includes('QA lecturer 11')`);
  await faculty.screenshot('faculty-selected-lecturer-profile-11');
 });
 await test('faculty report save remains reachable with long notes on desktop and phone',async()=>{
  await size(faculty,1440,900);await faculty.navigate('/faculty/topics');
  await press(faculty,'#faculty-topic-reports-1>summary');
  await press(faculty,'[data-faculty-review-key="round:2"][data-faculty-topic="1"]');await visibleModal(faculty,'facultyReportReviewModal');
  await faculty.until(`document.querySelector('#faculty-review-form') && document.querySelector('#faculty-review-editor .ql-editor')`);
  await press(faculty,'#faculty-review-inspector details summary');
  for(const [width,height] of [[1440,900],[1024,650],[390,844]]){
   await size(faculty,width,height);await inside(faculty,'#faculty-review-save');
   await faculty.evaluate(`document.querySelector('.faculty-review-scroll').scrollTop=10000;`);
   await inside(faculty,'#faculty-review-save');await faculty.screenshot('faculty-review-save-reachable-'+width);
  }
  await press(faculty,'input[name="faculty-decision"][value="approved"]');
  await faculty.evaluate(`Quill.find(document.querySelector('#faculty-review-editor')).setText('QA saved faculty decision from phone');`);
  await press(faculty,'#faculty-review-save');await faculty.until(`document.querySelector('#faculty-review-message').textContent.includes('Đã lưu quyết định')`);
  assert.ok(await faculty.evaluate(`document.querySelector('.faculty-review-history').textContent.includes('QA saved faculty decision from phone')`));
  assert.ok(await faculty.evaluate(`(()=>{const note=document.querySelector('[data-faculty-topic-row="1"] [data-faculty-report-attention]');return note.classList.contains('is-clear') && !note.classList.contains('has-pending') && note.querySelector('[data-faculty-pending-count]').textContent==='0' && note.querySelector('[data-faculty-pending-hint]').hidden;})()`));
 });
 await test('faculty can append a note to the latest reviewed file without resubmission',async()=>{
  await size(faculty,1440,900);await press(faculty,'[data-review-edit]');
  await faculty.until(`document.querySelector('#faculty-review-form') && !document.querySelector('#faculty-review-save').hidden`);
  assert.equal(await faculty.evaluate(`document.querySelector('input[name="faculty-decision"]:checked').value`),'approved');
  await faculty.evaluate(`Quill.find(document.querySelector('#faculty-review-editor')).setText('QA extra note on the same version');`);
  await press(faculty,'#faculty-review-save');await faculty.until(`document.querySelectorAll('.faculty-review-history-card').length===2`);
  assert.ok(await faculty.evaluate(`document.querySelector('.faculty-review-history').textContent.includes('QA extra note on the same version')`));
  await faculty.screenshot('faculty-review-note-history-1440');await closeModal(faculty,'facultyReportReviewModal');
  assert.equal(await faculty.evaluate(`document.querySelector('[data-faculty-review-key="round:2"]').dataset.reviewState`),'approved');
  assert.ok(await faculty.evaluate(`document.querySelector('#faculty-topic-reports-1').open`));
  await press(faculty,'#faculty-topic-reports-1>summary');
  assert.ok(await faculty.evaluate(`!document.querySelector('#faculty-topic-reports-1').open && document.querySelector('[data-faculty-topic-row="1"] [data-faculty-summary="approved"]').textContent===[...document.querySelectorAll('#faculty-topic-reports-1 [data-review-state="approved"]')].length.toString()`));
  assert.equal(await faculty.evaluate(`document.querySelector('[data-faculty-topic-row="1"] [data-faculty-summary="awaiting_faculty"]').textContent`),'0');
  assert.ok(await faculty.evaluate(`document.querySelector('[data-faculty-topic-row="1"] [data-faculty-report-attention]').getBoundingClientRect().height>0`));
 });
 await test('faculty students use numeric shared pagination and preserve search',async()=>{
  await faculty.navigate('/faculty/students');await faculty.until(`document.querySelector('#facultyStudentList .pagination-button[aria-label="Trang 3"]')`);
  await press(faculty,'#facultyStudentList .pagination-button[aria-label="Trang 2"]');await faculty.until(`document.querySelector('#facultyStudentList nav').dataset.page==='2'`);
  await press(faculty,'#facultyStudentList .pagination-button[aria-label="Trang 3"]');await faculty.until(`document.querySelector('#facultyStudentList nav').dataset.page==='3'`);
  await faculty.screenshot('faculty-students-numeric-pagination-1440');
  await faculty.fill('#facultyStudentSearch','Pagination student 1');await faculty.until(`document.querySelector('#facultyStudentList nav').dataset.page==='1'`);
  assert.ok(await faculty.evaluate(`[...document.querySelectorAll('[data-student-name]')].every(node=>node.dataset.studentName.includes('Pagination student 1'))`));
  await size(faculty,390,844);await faculty.screenshot('faculty-students-numeric-pagination-390');
 });
 await test('faculty dashboard shows counted departments and readable report columns',async()=>{
  await size(faculty,1440,900);await faculty.navigate('/faculty/dashboard');
  assert.ok(await faculty.evaluate(`[...document.querySelectorAll('[data-department-chart] [data-count]')].reduce((total,node)=>total+Number(node.dataset.count),0)>=2`));
  assert.ok(await faculty.evaluate(`!document.querySelector('[data-department-chart]').textContent.includes('Chưa có đủ dữ liệu')`));
  await faculty.screenshot('faculty-dashboard-department-chart-1440');
  await size(faculty,390,844);assert.ok(await faculty.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));await faculty.screenshot('faculty-dashboard-department-chart-390');
 });
 await test('council member choices exclude lecturers booked on the same day',async()=>{
  await size(faculty,1440,900);await faculty.navigate('/faculty/council');
  await faculty.evaluate(`document.querySelector('[data-bs-target="#modalAddCouncil"]').click()`);await visibleModal(faculty,'modalAddCouncil');
  const booked=await faculty.evaluate(`window.COUNCIL_BOOKINGS.find(row=>row.mentor_id===11).date`);
  await faculty.fill('#councilDate',booked);
  assert.equal(await faculty.evaluate(`document.querySelector('#picker-president option[value="11"]').disabled`),true);
  assert.ok(await faculty.evaluate(`document.querySelector('#picker-president option[value="11"]').textContent.includes('Đã có hội đồng trong ngày')`));
  const free=new Date(booked+'T12:00:00Z');free.setUTCDate(free.getUTCDate()+1);
  await faculty.fill('#councilDate',free.toISOString().slice(0,10));assert.equal(await faculty.evaluate(`document.querySelector('#picker-president option[value="11"]').disabled`),false);
  await closeModal(faculty,'modalAddCouncil');
  const spacing=await faculty.evaluate(`(()=>{const rows=[...document.querySelectorAll('.council-workflow>div')];return rows.every((row,index)=>{const icon=row.firstElementChild.getBoundingClientRect(),text=row.lastElementChild.getBoundingClientRect(),previous=rows[index-1]?.getBoundingClientRect();return text.left-icon.right>=8 && (!previous || row.getBoundingClientRect().top-previous.bottom>=12);});})()`);assert.ok(spacing);
  await faculty.evaluate(`document.querySelector('.council-help').scrollIntoView({block:'center'});`);await faculty.screenshot('council-workflow-spaced-1440');
 });
 await test('report publication sends a small JSON body with a six MB template',async()=>{
  await size(faculty,1440,900);await faculty.navigate('/faculty/report-rounds');await faculty.until(`document.querySelector('#round-new') && !document.querySelector('#round-new').disabled`);await press(faculty,'#round-new');await faculty.until(`!document.querySelector('#round-editor').classList.contains('d-none')`);
  await faculty.until(`document.querySelector('#round-batch option[value="1"]')`);await faculty.fill('#round-batch','1');
  await faculty.until(`document.querySelector('#round-save') && !document.querySelector('#round-save').disabled && document.querySelector('#round-topic-options input')`);
  await faculty.fill('#round-name','QA direct template browser');await faculty.fill('#round-contact','QA office');
  await faculty.fill('#round-opens',day(1).split('-').reverse().join('/')+' 08:30');await faculty.fill('#round-deadline',day(6).split('-').reverse().join('/')+' 17:30');
  await faculty.evaluate(`Quill.find(document.querySelector('#round-description-editor')).setText('QA publication description');Quill.find(document.querySelector('#round-content-editor')).setText('QA expected report content');`);
  if(!await faculty.evaluate(`document.querySelector('#round-topic-options input:checked')!==null`))await press(faculty,'#round-select-all');await faculty.attach('#round-report-templates',path.join(QA,'workspace-template-large.docx'));
  await faculty.evaluate(`window.qaIssueBodySize=0;const original=window.fetch;window.fetch=(url,options)=>{if(String(url).endsWith('/api/submission-rounds/issue')){if(options.body instanceof FormData)return Promise.resolve(new Response('too large',{status:413}));window.qaIssueBodySize=options.body.length;}return original(url,options);};`);
  await press(faculty,'#round-save');
  await fs.writeFile(path.join(QA,'report-form-browser-diagnostic.json'),JSON.stringify(await faculty.evaluate(`({invalid:[...document.querySelector('#round-form').elements].filter(e=>e.willValidate && !e.validity.valid).map(e=>({id:e.id,value:e.value})),error:document.querySelector('#round-form-error').textContent,selected:document.querySelectorAll('#round-topic-options input:checked').length,disabled:document.querySelector('#round-save').disabled})`),null,2));
  await faculty.until(`document.querySelector('.swal2-confirm')`);await press(faculty,'.swal2-confirm');await faculty.until(`!document.querySelector('#round-detail').classList.contains('d-none') && document.querySelector('#round-detail').textContent.includes('QA direct template browser')`,30000);
  assert.ok(await faculty.evaluate(`window.qaIssueBodySize>0 && window.qaIssueBodySize<12000`));await faculty.screenshot('report-round-direct-template-success');
 });
 await test('summary and custom document types remain separate faculty choices',async()=>{
  await press(faculty,'#round-new');await faculty.until(`!document.querySelector('#round-editor').classList.contains('d-none')`);
  await faculty.fill('#round-type','summary');assert.equal(await faculty.evaluate(`document.querySelector('#round-type').selectedOptions[0].textContent`),'Báo cáo tóm tắt');
  await faculty.fill('#round-type','other');assert.ok(await faculty.evaluate(`document.querySelector('#round-type').selectedOptions[0].textContent.includes('Hồ sơ khác')`));
  await faculty.screenshot('report-round-custom-type');
 });
 const evaluator=await newPage(11);
 await test('future council scores are locked in both the page and API',async()=>{
  await size(evaluator,1440,900);await evaluator.navigate('/lecturer/council');
  assert.ok(await evaluator.evaluate(`[...document.querySelectorAll('#view-l-council button')].some(button=>button.disabled && button.textContent.includes('Chấm điểm'))`));
  assert.ok(await evaluator.evaluate(`document.querySelector('[data-grading-locked]').textContent.includes('Chưa đến ngày chấm')`));
  const response=await evaluator.evaluate(`(async()=>{const r=await fetch('/api/councils/1/topics/1/grade',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rubric_id:1,criteria_scores:{'1':8}})});return {status:r.status,body:await r.json()};})()`);
  assert.equal(response.status,409);assert.equal(response.body.code,'COUNCIL_GRADING_NOT_OPEN');await evaluator.screenshot('council-grading-locked-until-meeting');
 });
 await test('progress starts closed on desktop and phone; headers and selector stay synchronized',async()=>{
  for(const width of [1440,390]){
   await size(lecturer,width,900);await lecturer.navigate('/lecturer/progress');
   await lecturer.until(`document.querySelectorAll('.mentored-group').length===2 && !document.querySelector('.mentored-group[open]') && document.querySelector('#mentored-group-choice').value===''`);
   await press(lecturer,'#mentored-group-2>summary');
   await lecturer.until(`document.querySelector('#mentored-group-2').open && document.querySelector('#mentored-group-choice').value==='mentored-group-2' && new URL(location.href).searchParams.get('topic')==='2'`);
   await lecturer.fill('#mentored-group-choice','mentored-group-1');
   await lecturer.until(`document.querySelectorAll('.mentored-group[open]').length===1 && document.querySelector('#mentored-group-1').open && new URL(location.href).searchParams.get('topic')==='1'`);
   await press(lecturer,'#mentored-group-1>summary');
   await lecturer.until(`!document.querySelector('.mentored-group[open]') && document.querySelector('#mentored-group-choice').value==='' && !new URL(location.href).searchParams.has('topic')`);
   await lecturer.fill('#mentored-group-choice','mentored-group-2');await lecturer.fill('#mentored-group-choice','');
   await lecturer.until(`!document.querySelector('.mentored-group[open]') && !new URL(location.href).searchParams.has('topic')`);
   assert.ok(await lecturer.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));
   await lecturer.screenshot('lecturer-progress-initially-closed-'+width);
  }
 });
 await test('progress restores only a visible selected topic and preserves unrelated URL parameters',async()=>{
  await lecturer.navigate('/lecturer/progress?topic=999999&qa_context=keep');
  await lecturer.until(`location.search.includes('999999') && !document.querySelector('.mentored-group[open]') && document.querySelector('#mentored-group-choice').value===''`);
  await lecturer.fill('#mentored-group-choice','mentored-group-1');
  assert.equal(await lecturer.evaluate(`new URL(location.href).searchParams.get('qa_context')`),'keep');
  await lecturer.evaluate(`window.qaProgressBeforeReload=true`);await lecturer.call('Page.reload');
  await lecturer.until(`document.readyState==='complete' && !window.qaProgressBeforeReload && document.querySelector('#mentored-group-1')?.open && document.querySelector('#mentored-group-choice').value==='mentored-group-1'`);
  assert.equal(await lecturer.evaluate(`document.querySelectorAll('.mentored-group[open]').length`),1);
  assert.ok(await lecturer.evaluate(`document.querySelector('#view-l-progress').getBoundingClientRect().height>0`));
 });
 await test('approving and requesting revision reload the same second topic on desktop and phone',async()=>{
  assert.equal(await lecturer.evaluate(`document.querySelector('.mentored-group').id`),'mentored-group-2');
  const subId=await lecturer.evaluate(`[...document.querySelectorAll('#mentored-group-1 button[data-sub-id]')].find(button=>button.closest('.list-group-item').textContent.includes('QA progress context.pdf')).dataset.subId`);
  for(const [status,width] of [['approved',1440],['revision_required',390]]){
   await size(lecturer,width,900);await press(lecturer,'#mentored-group-1 button[data-sub-id="'+subId+'"]');await visibleModal(lecturer,'modalFeedback');
   await press(lecturer,'#modalFeedback .status-option:has(input[value="revision_required"])');
   await press(lecturer,'#btn-save-review');
   assert.ok(await lecturer.evaluate(`document.querySelector('#modalFeedback.show') && document.querySelector('#mentored-group-1').open && !document.querySelector('#btn-save-review').disabled`));
   await press(lecturer,'#modalFeedback .status-option:has(input[value="'+status+'"])');
   await lecturer.evaluate(`document.querySelector('#feedbackTextEditor').innerHTML='<p>QA context regression feedback.</p>';syncFeedbackTextFromEditor();window.qaProgressBeforeReview=true;`);
   await press(lecturer,'#btn-save-review');
   await lecturer.until(`document.readyState==='complete' && !window.qaProgressBeforeReview && document.querySelector('#mentored-group-1')?.open && document.querySelector('#mentored-group-1 button[data-sub-id="${subId}"]')?.dataset.status===${JSON.stringify(status)}`,30000);
   assert.equal(await lecturer.evaluate(`document.querySelector('#mentored-group-choice').value`),'mentored-group-1');
   assert.equal(await lecturer.evaluate(`new URL(location.href).searchParams.get('topic')`),'1');
   assert.equal(await lecturer.evaluate(`document.querySelectorAll('.mentored-group[open]').length`),1);
   await lecturer.screenshot('lecturer-progress-retained-after-'+status+'-'+width);
  }
 });
 await test('entering progress again from a plain link closes all topics',async()=>{
  await lecturer.navigate('/lecturer/progress');
  await lecturer.until(`!location.search && !document.querySelector('.mentored-group[open]') && document.querySelector('#mentored-group-choice').value===''`);
  await lecturer.call('Page.reload');
  await lecturer.until(`document.readyState==='complete' && !document.querySelector('.mentored-group[open]') && document.querySelector('#mentored-group-choice').value===''`);
 });
 await test('no runtime exceptions or unexpected HTTP errors',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.stack});console.log(error.stack);}
finally{for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});const summary={PASS:RESULTS.filter(r=>r.status==='PASS').length,FAIL:RESULTS.filter(r=>r.status==='FAIL').length};const filter=process.env.HOU_QA_BROWSER_FILTER || null;await fs.writeFile(path.join(QA,'creation-workspace-browser-results.json'),JSON.stringify({summary,filter,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));console.log(JSON.stringify({summary,filter}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);}
