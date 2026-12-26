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
    const faculty=await newPage(20),staleFaculty=await newPage(20),syncFaculty=await newPage(20);
    for(const page of [faculty,staleFaculty,syncFaculty])await page.navigate('/faculty/batches');
    await staleFaculty.evaluate(`clearInterval(window._liveSyncTimer);window.autoSync=window.syncNotificationsLive;window.syncNotificationsLive=async()=>{};`);
    await test('cancel batch deletion restores controls and preserves records',async()=>{
        await faculty.click('.btn-delete-batch[data-id="1"]');await faculty.until(`document.getElementById('batchDeleteDialog').open`);
        assert.ok(await faculty.evaluate(`document.querySelector('.btn-delete-batch[data-id="1"]').disabled`));
        await faculty.click('[data-batch-delete-cancel]');await faculty.until(`!document.getElementById('batchDeleteDialog').open && !document.querySelector('.btn-delete-batch[data-id="1"]').disabled`);
        assert.ok(await faculty.evaluate(`fetch('/api/batches').then(r=>r.json()).then(rows=>rows.some(row=>row.id===1))`));
    });
    await test('batch failure stays inline without removing an existing card',async()=>{
        await faculty.evaluate(`window.qaFetch=window.fetch;window.fetch=(url,options)=>url==='/api/batches/1'&&options?.method==='DELETE'?Promise.resolve(new Response(JSON.stringify({error:'QA dependent data error'}),{status:409,headers:{'Content-Type':'application/json'}})):qaFetch(url,options);`);
        await faculty.click('.btn-delete-batch[data-id="1"]');await faculty.until(`document.getElementById('batchDeleteDialog').open`);await faculty.click('[data-batch-delete-confirm]');
        await faculty.until(`document.querySelector('[data-batch-delete-error]').textContent.includes('QA dependent data error')`);
        assert.ok(await faculty.evaluate(`!!document.querySelector('[data-batch-card="1"]')`));
        await faculty.evaluate(`window.fetch=qaFetch;document.querySelector('[data-batch-delete-cancel]').click()`);await faculty.until(`!document.getElementById('batchDeleteDialog').open`);
    });
    await test('delete removes card immediately without reload; repeated clicks send one request',async()=>{
        await faculty.evaluate(`window.deleteCalls=0;window.originalFetch=window.fetch;window.fetch=async(url,options)=>{if(url==='/api/batches/1'&&options?.method==='DELETE')deleteCalls++;return originalFetch(url,options);};window.qaPageIdentity='same-document';void deleteBatch(1,'QA NCKH active');void deleteBatch(1,'QA NCKH active');`);
        await faculty.until(`document.getElementById('batchDeleteDialog').open`);await faculty.click('[data-batch-delete-confirm]');
        await faculty.until(`document.getElementById('liveToast').classList.contains('show') && !document.getElementById('batchDeleteDialog').open`);
        assert.ok(await faculty.evaluate(`deleteCalls===1 && !document.querySelector('[data-batch-card="1"]') && qaPageIdentity==='same-document'`));
        await faculty.screenshot('batch-delete-immediate');await faculty.until(`!document.getElementById('batchDeleteDialog').open`);
    });
    await test('another open faculty window removes deleted card on sync',async()=>{
        await syncFaculty.evaluate(`syncNotificationsLive(true)`);await syncFaculty.until(`!document.querySelector('[data-batch-card="1"]')`);
        assert.ok(await syncFaculty.evaluate(`!!document.querySelector('[data-batch-empty]')`));
    });
    await test('stale card deletion succeeds without a 404 error and shows empty state once',async()=>{
        assert.ok(await staleFaculty.evaluate(`!!document.querySelector('[data-batch-card="1"]')`));
        await staleFaculty.click('.btn-delete-batch[data-id="1"]');await staleFaculty.until(`document.getElementById('batchDeleteDialog').open`);await staleFaculty.click('[data-batch-delete-confirm]');
        await staleFaculty.until(`document.getElementById('toastMessage').textContent.includes('đã được xóa') && !document.getElementById('batchDeleteDialog').open`);
        assert.ok(await staleFaculty.evaluate(`!document.querySelector('[data-batch-card="1"]') && !!document.querySelector('[data-batch-empty]')`));
        await staleFaculty.until(`!document.getElementById('batchDeleteDialog').open`);
        await staleFaculty.evaluate(`reconcileBatchCards([]);reconcileBatchCards([]);`);
        assert.equal(await staleFaculty.evaluate(`document.querySelectorAll('[data-batch-empty]').length`),1);
    });
    const student=await newPage(1);
    await student.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await student.navigate('/student');await student.until(`window._notifInitDone`);
    await test('clear-all confirmation floats above mailbox and Cancel leaves every page untouched',async()=>{
        await student.evaluate(`Communications.showAll()`);await student.until(`document.querySelectorAll('#noticeInboxRows [data-notif-id]').length===10 && !document.querySelector('[data-notice-clear]').disabled`);
        await student.evaluate(`(async()=>{window.beforeIds=Array.from(document.querySelectorAll('#noticeInboxRows [data-notif-id]'),n=>n.dataset.notifId);window.beforeMailCount=await fetch('/api/notifications/view').then(r=>r.json()).then(d=>d.entries.length);})()`);
        await student.click('[data-notice-clear]');
        assert.ok(await student.evaluate(`document.querySelector('[data-notice-clear-panel]').open && document.querySelectorAll('.swal2-popup').length===1`));
        await student.click('[data-notice-clear-panel] button:first-child');
        assert.ok(await student.evaluate(`(async()=>document.querySelector('[data-notice-clear-panel]').hidden && JSON.stringify(beforeIds)===JSON.stringify(Array.from(document.querySelectorAll('#noticeInboxRows [data-notif-id]'),n=>n.dataset.notifId)) && await fetch('/api/notifications/view').then(r=>r.json()).then(d=>d.entries.length===beforeMailCount))()`));
    });
    await test('clear-all popup and button fit the phone viewport',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await student.click('[data-notice-clear]');
        const box=await student.evaluate(`(()=>{const button=document.querySelector('[data-notice-clear-confirm]').getBoundingClientRect(),header=document.querySelector('[data-notice-clear]').getBoundingClientRect();return {right:button.right,top:button.top,bottom:button.bottom,headerRight:header.right,width:innerWidth,height:innerHeight};})()`);
        assert.ok(box.right<=box.width && box.headerRight<=box.width && box.bottom<=box.height,JSON.stringify(box));
        await student.screenshot('mailbox-clear-confirm-mobile');await student.click('[data-notice-clear-panel] button:first-child');
        await student.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    });
    await test('failed clear-all keeps messages and shows a readable popup error',async()=>{
        await student.evaluate(`window.realFetch=window.fetch;window.fetch=(url,options)=>url==='/api/notifications'&&options?.method==='DELETE'?Promise.resolve(new Response(JSON.stringify({error:'QA temporary failure'}),{status:500,headers:{'Content-Type':'application/json'}})):realFetch(url,options);`);
        await student.click('[data-notice-clear]');await student.click('[data-notice-clear-confirm]');
        await student.until(`document.querySelector('[data-notice-clear-error]').textContent.includes('QA temporary failure')`);
        assert.ok(await student.evaluate(`document.querySelectorAll('#noticeInboxRows [data-notif-id]').length===10 && !document.querySelector('[data-notice-clear-confirm]').disabled && document.querySelectorAll('.swal2-popup').length===1`));
        await student.evaluate(`window.fetch=realFetch;Communications.cancelDeleteAll()`);
    });
    await test('clear-all waits for an in-flight read then removes all pages exactly once',async()=>{
        await student.evaluate(`(async()=>{window.mailDeleteCalls=0;window.realFetch=window.fetch;window.staleSyncData=await realFetch('/api/notifications/sync').then(r=>r.json());window.syncGate=new Promise(resolve=>window.releaseSync=resolve);window.readGate=new Promise(resolve=>window.releaseRead=resolve);window.deleteGate=new Promise(resolve=>window.releaseDelete=resolve);window.fetch=async(url,options)=>{if(url==='/api/notifications/sync'&&!window.qaSyncHeld){window.qaSyncHeld=true;await syncGate;return new Response(JSON.stringify(staleSyncData),{headers:{'Content-Type':'application/json'}});}if(String(url).endsWith('/read')&&options?.method==='PATCH'){window.qaReadStarted=true;await readGate;}if(url==='/api/notifications'&&options?.method==='DELETE'){mailDeleteCalls++;await deleteGate;}return realFetch(url,options);};document.querySelector('#noticeInboxRows .is-unread').click();})()`);
        await student.until(`window.qaReadStarted`);await student.click('[data-notice-clear]');
        await student.evaluate(`void Communications.deleteAll();void Communications.deleteAll();`);
        assert.equal(await student.evaluate(`mailDeleteCalls`),0);
        await student.evaluate(`releaseRead()`);await student.until(`mailDeleteCalls===1`);
        assert.ok(await student.evaluate(`document.querySelector('[data-notice-clear-confirm]').disabled`));
        await student.evaluate(`releaseDelete()`);await student.until(`!Communications.isClearing() && !document.querySelector('#noticeInboxRows [data-notif-id]')`);
        assert.ok(await student.evaluate(`(async()=>mailDeleteCalls===1 && Object.keys(_allNotifications).length===0 && !document.querySelector('[data-notice-clear-panel]:not([hidden])') && document.querySelector('[data-notice-clear]').disabled && await fetch('/api/notifications/view').then(r=>r.json()).then(d=>d.entries.length===0))()`));
        await student.evaluate(`releaseSync()`);await student.until(`!notificationSyncPending`);assert.ok(await student.evaluate(`!document.querySelector('#notifDropdownList [data-notif-id]') && document.getElementById('notifBellBadge').style.display==='none'`));await student.evaluate(`window.fetch=realFetch;syncNotificationsLive(true)`);
        assert.ok(await student.evaluate(`!document.querySelector('#notifDropdownList [data-notif-id]') && document.getElementById('notifBellBadge').style.display==='none'`));
        await student.screenshot('mailbox-all-deleted');
    });
    await test('closing and reopening the mailbox keeps the deleted state',async()=>{
        await student.evaluate(`Swal.close()`);await student.until(`!document.querySelector('.notice-popup')`);
        await student.evaluate(`Communications.showAll()`);await student.until(`!document.querySelector('#noticeInboxRows[aria-busy]') && document.querySelector('.notice-popup')`);
        assert.ok(await student.evaluate(`!document.querySelector('#noticeInboxRows [data-notif-id]') && document.querySelector('[data-notice-clear]').disabled && document.querySelector('[data-notice-filter="all"]').classList.contains('is-active')`));
    });

    await test('empty mailbox status text is centered in both panels',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
        assert.ok(await student.evaluate(`(()=>{const left=document.querySelector('#noticeInboxRows .notice-empty'),right=document.querySelector('#noticeInboxDetail .notice-empty');return [left,right].every(node=>node && getComputedStyle(node).textAlign==='center' && getComputedStyle(node).display==='grid' && getComputedStyle(node).justifyItems==='center');})()`));
        await student.screenshot('mailbox-empty-centered');
    });
    await test('all cases have no runtime or unexpected HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){
    RESULTS.push({name:"browser harness completed",status:"FAIL",error:error.message});
    console.log(JSON.stringify(RESULTS.at(-1)));
}finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'batch-repeat-mail-clear-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
