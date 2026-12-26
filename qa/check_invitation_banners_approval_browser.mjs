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



try{
    const leader=await newPage(5),recipient=await newPage(6),faculty=await newPage(20),mentor=await newPage(10);
    let gid;
    await leader.navigate('/student/register');
    await test('profile actions resolve for self and pending invitation recipients',async()=>{
        assert.equal(await leader.evaluate(`document.querySelector('#regMembersTableBody a').getAttribute('href')`),'/profile/5');
        await leader.fill('#regInputStudentCode','SV0006');await leader.click('#btnRegInviteMember');await leader.until(`document.querySelector('[data-invitation-student-id="6"] a[href="/profile/6"]')`);
        gid=await leader.evaluate(`currentGroupId`);
        await leader.navigate('/profile/5');assert.ok(await leader.evaluate(`document.querySelector('[data-profile-owner="5"][data-profile-own="1"]')`));
        await leader.navigate('/profile/6');assert.ok(await leader.evaluate(`document.querySelector('[data-profile-owner="6"][data-profile-own="0"]') && document.querySelector('a[href="/chat?target_id=6"]')`));
    });
    await recipient.navigate('/student');
    await test('cancelling a decline preserves the banner and invitation',async()=>{
        await recipient.until(`!document.getElementById('globalPendingInvitationBanner').hidden`);
        await recipient.evaluate(`void(window.responseAttempt=handleGroupInvitation(${gid},'rejected'))`);await recipient.until(`Swal.getInput()`);await recipient.click('.swal2-cancel');
        assert.equal(await recipient.evaluate(`window.responseAttempt`),false);
        assert.ok(await recipient.evaluate(`!document.getElementById('globalPendingInvitationBanner').hidden && document.querySelectorAll('[data-pending-invitation-group]').length===1`));
    });
    await test('server rejection does not falsely dismiss the invitation',async()=>{
        assert.equal(await recipient.evaluate(`(async()=>{const original=window.fetch;window.fetch=(url,options)=>url==='/api/topics/invitation'?Promise.resolve(new Response(JSON.stringify({error:'QA simulated conflict'}),{status:400,headers:{'Content-Type':'application/json'}})):original(url,options);try{return await handleGroupInvitation(${gid},'accepted');}finally{window.fetch=original;}})()`),false);
        assert.ok(await recipient.evaluate(`!document.getElementById('globalPendingInvitationBanner').hidden`));
    });
    await test('declining in chat asks for a reason and clears received and sent banners',async()=>{
        await recipient.navigate('/chat?target_id=5');await recipient.until(`document.querySelector('.chat-invitation-actions')`);
        const msg=await recipient.evaluate(`fetch('/api/chat/private/5/messages').then(r=>r.json()).then(rows=>rows.findLast(row=>row.message_type==='invitation').id)`);
        await recipient.evaluate(`void(window.responseAttempt=respondInvitation(${gid},'rejected',${msg}))`);await recipient.until(`Swal.getInput()`);await recipient.fill('.swal2-textarea','QA conflicting timetable');await recipient.click('.swal2-confirm');
        assert.equal(await recipient.evaluate(`window.responseAttempt`),true);
        await recipient.until(`!document.querySelector('.chat-invitation-actions')`);
        await recipient.navigate('/student');assert.ok(await recipient.evaluate(`document.getElementById('globalPendingInvitationBanner').hidden`));
        await leader.navigate('/student');await leader.evaluate(`syncNotificationsLive(true)`);assert.ok(await leader.evaluate(`document.getElementById('sentPendingInvitationBanner').hidden`));
    });
    await test('a new invitation appears live and a reply in another tab clears it after sync and reload',async()=>{
        await leader.navigate('/student/register');await leader.until(`document.querySelector('[data-reinvite-id="6"]')`);await leader.click('[data-reinvite-id="6"]');await leader.until(`document.querySelector('[data-invitation-student-id="6"]').textContent.includes('Đang chờ')`);
        await recipient.evaluate(`syncNotificationsLive(true)`);await recipient.until(`!document.getElementById('globalPendingInvitationBanner').hidden`);
        const other=await newPage(6);assert.equal(await other.evaluate(`handleGroupInvitation(${gid},'accepted')`),true);
        await recipient.evaluate(`syncNotificationsLive(true)`);await recipient.until(`document.getElementById('globalPendingInvitationBanner').hidden`);
        await recipient.navigate('/student');assert.ok(await recipient.evaluate(`document.getElementById('globalPendingInvitationBanner').hidden`));
        await leader.navigate('/student/register');await leader.until(`document.querySelector('#reg-member-row-6 a[href="/profile/6"]')`);
    });
    await test('an older background response cannot restore a resolved invitation',async()=>{
        await leader.fill('#regInputStudentCode','SV0100');await leader.click('#btnRegInviteMember');await leader.until(`document.querySelector('[data-invitation-student-id="100"]')`);
        const invitee=await newPage(100);await invitee.until(`!document.getElementById('globalPendingInvitationBanner').hidden`);
        await invitee.evaluate(`(()=>{clearInterval(window._liveSyncTimer);window.qaFetch=window.fetch;window.fetch=async(url,options)=>{if(url==='/api/notifications/sync'&&!window.qaHeldOnce){window.qaHeldOnce=true;const result=await window.qaFetch(url,options);const snapshot=await result.text();return new Promise(resolve=>{window.qaRelease=()=>resolve(new Response(snapshot,{status:200,headers:{'Content-Type':'application/json'}}));});}return window.qaFetch(url,options);};void syncNotificationsLive(true);})()`);
        await invitee.until(`window.qaRelease`);assert.equal(await invitee.evaluate(`handleGroupInvitation(${gid},'accepted')`),true);
        assert.ok(await invitee.evaluate(`document.getElementById('globalPendingInvitationBanner').hidden`));
        await invitee.evaluate(`window.qaRelease()`);await invitee.until(`!notificationSyncPending`);assert.ok(await invitee.evaluate(`document.getElementById('globalPendingInvitationBanner').hidden`));
    });
    let tid;
    await test('submitting an application reaches mentor stage and stays out of faculty list',async()=>{
        const data=await leader.evaluate(`fetch('/api/topics/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA handoff layout',description:'<p>'+('Long text '.repeat(160))+'</p>',batch_id:1,group_id:${gid},mentor_id:10,members:[6,100]})}).then(async r=>({status:r.status,data:await r.json()}))`);assert.equal(data.status,201,JSON.stringify(data));
        tid=data.data.topic_id||data.data.id;await leader.evaluate(`checkAndLoadMyTopic()`);await leader.until(`window.currentMyTopic?.status==='pending'`);tid=await leader.evaluate(`currentMyTopic.id`);
        await faculty.navigate('/faculty/topics');assert.ok(await faculty.evaluate(`!document.querySelector('[data-faculty-topic-row="${tid}"]')`));
    });
    for(const width of [1440,390])await test('approval rail meets the current stage at '+width+'px',async()=>{
        await leader.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<500});
        if(width<500)await leader.until(`document.querySelector('.sidebar').getBoundingClientRect().right<=1`);
        const metrics=await leader.evaluate(`(()=>{const bar=document.getElementById('topicProgressBar').getBoundingClientRect(),step=document.getElementById('step2Circle').getBoundingClientRect();return {end:bar.right,center:step.x+step.width/2,page:document.documentElement.scrollWidth,viewport:innerWidth};})()`);
        assert.ok(Math.abs(metrics.end-metrics.center)<=2,JSON.stringify(metrics));assert.ok(metrics.page<=metrics.viewport+1,JSON.stringify(metrics));await leader.screenshot('approval-stage-'+width);
    });
    await test('mentor approval advances live to faculty stage and reveals one faculty row',async()=>{
        assert.equal(await mentor.evaluate(`fetch('/api/topics/${tid}/approve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:'faculty_pending'})}).then(r=>r.status)`),200);
        await leader.evaluate(`syncNotificationsLive(true)`);await leader.until(`currentMyTopic.status==='faculty_pending'`);
        assert.ok(await leader.evaluate(`document.getElementById('topicProgressBar').style.width==='100%' && document.getElementById('step3Circle').classList.contains('bg-warning')`));
        await faculty.navigate('/faculty/topics');assert.equal(await faculty.evaluate(`document.querySelectorAll('[data-faculty-topic-row="${tid}"]').length`),1);
        await faculty.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
        const cells=await faculty.evaluate(`Array.from(document.querySelector('[data-faculty-topic-row="${tid}"]').cells,cell=>({x:cell.getBoundingClientRect().x,width:cell.getBoundingClientRect().width}))`);
        assert.ok(cells[1].width>=300,JSON.stringify(cells));await faculty.screenshot('faculty-topic-handoff-layout');
    });
    await test('faculty approval completes the final stage without resetting the selected view',async()=>{
        assert.equal(await faculty.evaluate(`fetch('/api/topics/${tid}/faculty-approve',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(r=>r.status)`),200);
        await leader.evaluate(`syncNotificationsLive(true)`);await leader.until(`currentMyTopic.status==='approved'`);
        assert.ok(await leader.evaluate(`document.getElementById('topicPctDisplay').textContent==='100%' && document.querySelector('#step3Circle .fa-check')`));
    });
    await test('no runtime or unexpected HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'invitation-banners-approval-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
