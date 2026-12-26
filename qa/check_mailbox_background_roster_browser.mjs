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
    await page.until("document.readyState==='complete' && location.pathname!='/login'",25000);
    return page;
}
async function test(name,operation){try{await operation();RESULTS.push({name,status:'PASS'});}catch(error){RESULTS.push({name,status:'FAIL',error:error.message});}
    console.log(JSON.stringify(RESULTS.at(-1)));}
async function visibleModal(page,id){await page.until(`document.querySelector('#${id}.show') && document.querySelector('#${id}').getBoundingClientRect().height>0`);
    await page.until(`(()=>{const node=document.querySelector('#${id} .modal-header');const box=node.getBoundingClientRect();return node.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2));})()`);}
async function closeModal(page,id){await page.click('#'+id+' [data-bs-dismiss=modal]');await page.until(`!document.querySelector('#${id}.show') && !document.querySelector('.modal-backdrop')`);}



async function escape(page){await page.call('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await page.call('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});}
try{
    const student=await newPage(1),sender=await newPage(2),faculty=await newPage(20);
    await student.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await student.navigate('/student');await student.until(`window._notifInitDone`);await student.evaluate(`syncNotificationsLive(true)`);
    await test('incoming chat toast keeps the exact mailbox, selected row, scroll and focus',async()=>{
        await student.evaluate(`Communications.showAll()`);await student.until(`document.querySelectorAll('#noticeInboxRows [data-notif-id]').length===10 && !document.querySelector('#noticeInboxRows[aria-busy]')`);
        await student.evaluate(`document.querySelectorAll('#noticeInboxRows [data-notif-id]')[4].click();`);await student.until(`document.querySelector('#noticeInboxDetail article') && !document.querySelectorAll('#noticeInboxRows [data-notif-id]')[4].classList.contains('is-unread')`);
        await student.evaluate(`window.mailboxBefore=Swal.getPopup();window.selectedBefore=document.querySelector('#noticeInboxRows .is-selected');window.detailBefore=document.querySelector('#noticeInboxDetail article');window.listBefore=Array.from(document.querySelectorAll('#noticeInboxRows [data-notif-id]'),n=>n.dataset.notifId);document.getElementById('noticeInboxRows').scrollTop=180;window.scrollBefore=document.getElementById('noticeInboxRows').scrollTop;document.querySelector('.notice-search').focus();window.focusBefore=document.activeElement;`);
        const sent=await sender.evaluate(`fetch('/api/chat/private/1/messages',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content:'QA incoming chat while reading mail'})}).then(r=>r.status)`);assert.equal(sent,201);
        await student.evaluate(`syncNotificationsLive(true)`);await student.until(`document.getElementById('liveToast').classList.contains('show')`);
        assert.ok(await student.evaluate(`Swal.getPopup()===mailboxBefore && selectedBefore.isConnected && detailBefore.isConnected && document.getElementById('noticeInboxRows').scrollTop===scrollBefore && document.activeElement===focusBefore && JSON.stringify(listBefore)===JSON.stringify(Array.from(document.querySelectorAll('#noticeInboxRows [data-notif-id]'),n=>n.dataset.notifId))`));
        assert.equal(await student.evaluate(`document.querySelectorAll('.swal2-popup').length`),1);
    });
    await test('real new report mail updates counters without closing or reordering the mailbox',async()=>{
        const before=await student.evaluate(`fetch('/api/notifications/view').then(r=>r.json()).then(d=>d.entries.length)`);
        const posted=await faculty.evaluate(`(async()=>{const now=new Date(Date.now()+7*3600000),iso=delta=>new Date(now.getTime()+delta).toISOString().slice(0,16);const r=await fetch('/api/submission-rounds',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA incoming report mail',batch_id:1,report_type:'progress',description:'QA notification arriving while mailbox is open.',content_requirements:'QA report content.',contact:'qa@example.invalid',opens_at:iso(-3600000),deadline:iso(5*86400000),review_flow:'mentor_faculty',required:true})});const data=await r.json();if(!r.ok)throw Error(JSON.stringify(data));const p=await fetch('/api/submission-rounds/'+data.round.id+'/publish',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});return p.status;})()`);assert.equal(posted,200);
        await student.evaluate(`syncNotificationsLive(true)`);
        assert.ok(await student.evaluate(`Swal.getPopup()===mailboxBefore && selectedBefore.isConnected && detailBefore.isConnected && document.activeElement===focusBefore && document.getElementById('noticeInboxRows').scrollTop===scrollBefore && JSON.stringify(listBefore)===JSON.stringify(Array.from(document.querySelectorAll('#noticeInboxRows [data-notif-id]'),n=>n.dataset.notifId))`));
        assert.ok(await student.evaluate(`fetch('/api/notifications/view').then(r=>r.json()).then(d=>d.entries.length>${before})`));
        await student.until(`!document.getElementById('liveToast').classList.contains('show')`,6000);
        assert.ok(await student.evaluate(`Swal.getPopup()===mailboxBefore && detailBefore.isConnected`));
    });
    await test('toast text is escaped and warning/error variants preserve the open mailbox',async()=>{
        await student.evaluate(`showToast('<img src=x onerror="window.qaToastInjected=true">','warning')`);
        assert.ok(await student.evaluate(`Swal.getPopup()===mailboxBefore && !document.getElementById('toastMessage').querySelector('img') && !window.qaToastInjected && document.getElementById('liveToast').classList.contains('bg-warning')`));
        await student.evaluate(`showToast('QA error message','error')`);
        assert.ok(await student.evaluate(`document.getElementById('liveToast').getAttribute('role')==='alert' && document.getElementById('liveToast').classList.contains('bg-danger') && Swal.getPopup()===mailboxBefore`));
    });
    await test('delete confirmation is a centered popup and does not move mailbox layout',async()=>{
        await student.evaluate(`window.beforeTop=document.getElementById('noticeInboxRows').getBoundingClientRect().top;window.beforeScroll=document.getElementById('noticeInboxRows').scrollTop;`);
        await student.click('[data-notice-clear]');
        assert.ok(await student.evaluate(`document.querySelector('[data-notice-clear-panel]').open && document.getElementById('noticeInboxRows').getBoundingClientRect().top===beforeTop && document.getElementById('noticeInboxRows').scrollTop===beforeScroll && Swal.getPopup()===mailboxBefore`));
        const box=await student.evaluate(`(()=>{const r=document.querySelector('[data-notice-clear-panel]').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,w:innerWidth,h:innerHeight};})()`);
        assert.ok(Math.abs(box.x-box.w/2)<2 && Math.abs(box.y-box.h/2)<2,JSON.stringify(box));
        await student.screenshot('mailbox-delete-floating-popup');
        await student.evaluate(`showToast('QA new notice during delete confirmation','info')`);
        assert.ok(await student.evaluate(`document.querySelector('[data-notice-clear-panel]').open && Swal.getPopup()===mailboxBefore`));
        await escape(student);await student.until(`!document.querySelector('[data-notice-clear-panel]').open`);
        assert.ok(await student.evaluate(`Swal.getPopup()===mailboxBefore && detailBefore.isConnected && selectedBefore.isConnected && document.getElementById('noticeInboxRows').scrollTop===beforeScroll`));
    });
    await test('floating confirmation fits mobile and Cancel returns to the same mailbox',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await student.click('[data-notice-clear]');
        const box=await student.evaluate(`(()=>{const r=document.querySelector('[data-notice-clear-panel]').getBoundingClientRect();return {left:r.left,right:r.right,bottom:r.bottom,width:innerWidth,height:innerHeight};})()`);
        assert.ok(box.left>=0 && box.right<=box.width && box.bottom<=box.height,JSON.stringify(box));
        await student.screenshot('mailbox-delete-floating-mobile');await student.click('[data-notice-clear-panel] button:first-child');
        assert.ok(await student.evaluate(`Swal.getPopup()===mailboxBefore && !document.querySelector('[data-notice-clear-panel]').open`));
        await student.evaluate(`Swal.close()`);await student.until(`!document.querySelector('.notice-popup')`);
        await student.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    });
    await test('new mail appears on the next opening and background toasts preserve confirmation dialogs',async()=>{
        await student.evaluate(`Communications.showAll()`);await student.until(`!document.querySelector('#noticeInboxRows[aria-busy]') && document.querySelector('#noticeInboxRows .notice-row')`);
        assert.ok(await student.evaluate(`document.querySelector('#noticeInboxRows').textContent.includes('QA incoming report mail')`));
        await student.evaluate(`Swal.close()`);await student.until(`!document.querySelector('.notice-popup')`);
        await student.evaluate(`void Swal.fire({title:'QA user confirmation',showCancelButton:true});window.confirmationBefore=Swal.getPopup();showToast('QA incoming update','info');`);
        assert.ok(await student.evaluate(`Swal.getPopup()===confirmationBefore && Swal.getTitle().textContent==='QA user confirmation'`));
        await student.evaluate(`Swal.close()`);await student.until(`!Swal.isVisible()`);
    });
    const leader=await newPage(3),member=await newPage(4);
    await test('registration roster has four columns in server markup and after rerender',async()=>{
        await leader.navigate('/student/register');await leader.until(`typeof renderRegMembersTable==='function'`);
        assert.ok(await leader.evaluate(`(()=>{const table=document.getElementById('regMembersTableBody').closest('table');return table.tHead.rows[0].cells.length===4 && !Array.from(table.tHead.rows[0].cells).some(cell=>cell.textContent.includes('KHOA')) && Array.from(table.tBodies[0].rows).every(row=>row.cells.length===4);})()`));
        await leader.evaluate(`renderRegMembersTable()`);
        assert.ok(await leader.evaluate(`document.querySelector('#reg-leader-row [data-member-status]').textContent.includes('Trưởng nhóm') && document.querySelector('#reg-member-row-4').cells.length===4 && document.querySelector('#reg-member-row-4 button[data-member-id="4"]')`));
    });
    await test('live rejected member status updates only its status cell and retains remove action',async()=>{
        const result=await member.evaluate(`fetch('/api/topics/invitation',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({group_id:2,action:'rejected',reason:'QA unavailable for this research group'})}).then(r=>r.status)`);assert.equal(result,200);
        await leader.evaluate(`syncNotificationsLive(true)`);
        await leader.until(`document.querySelector('#reg-member-row-4 [data-member-status]').textContent.includes('Đã từ chối')`);
        assert.ok(await leader.evaluate(`document.querySelector('#reg-member-row-4 button[data-member-id="4"]') && document.querySelector('#reg-member-row-4').cells[1].textContent.includes('SV0004') && document.querySelector('#reg-leader-row [data-member-status]').textContent.includes('Trưởng nhóm')`));
        await leader.evaluate(`renderTopicFormView(false)`);await leader.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await leader.evaluate(`document.getElementById('regMembersTableBody').scrollIntoView({block:'center'})`);await leader.screenshot('registration-roster-no-faculty');
    });
    await test('member view and standalone group popup also omit the faculty column',async()=>{
        await sender.navigate('/student/register');await sender.until(`document.getElementById('memberGroupTableBody')`);
        assert.equal(await sender.evaluate(`document.getElementById('memberGroupTableBody').closest('table').tHead.rows[0].cells.length`),4);
        await sender.evaluate(`showGroupMembersModal(1)`);await sender.until(`Swal.getTitle()?.textContent.includes('Thành viên')`);
        assert.ok(await sender.evaluate(`Swal.getHtmlContainer().querySelectorAll('thead th').length===4 && !Array.from(Swal.getHtmlContainer().querySelectorAll('thead th')).some(th=>th.textContent==='KHOA')`));
    });
    await test('reviewed flows recorded no runtime or unexpected HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'mailbox-background-roster-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
