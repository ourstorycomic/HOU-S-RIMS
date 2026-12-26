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



try{
    const leader=await newPage(5),recipient=await newPage(6);let gid;
    await leader.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await leader.navigate('/student/register');
    await test('MSSV invitation persists on server but does not increase the confirmed roster',async()=>{
        await leader.fill('#regInputStudentCode','SV0006');await leader.click('#btnRegInviteMember');
        await leader.until(`document.querySelector('[data-invitation-student-id="6"]')?.textContent.includes('Đang chờ')`);
        gid=await leader.evaluate(`currentGroupId`);assert.ok(gid);
        assert.ok(await leader.evaluate(`document.getElementById('regMembersCountBadge').textContent.includes('1/5') && document.querySelectorAll('#regMembersTableBody tr').length===1 && !document.getElementById('reg-member-row-6')`));
        assert.ok(await leader.evaluate(`fetch('/api/groups/'+currentGroupId).then(r=>r.json()).then(data=>data.group.members.some(member=>member.user_id===6&&member.status==='invited') && data.group.member_count===1)`));
    });
    await test('declining moves the response into invitation history and keeps the count at one',async()=>{
        await recipient.evaluate(`void(window.invitationResponse=handleGroupInvitation(${gid},'rejected'))`);await recipient.until(`Swal.getInput()`);await recipient.fill('.swal2-textarea','QA lịch học trùng với thời gian nghiên cứu');await recipient.click('.swal2-confirm');
        await recipient.evaluate(`window.invitationResponse`);
        await leader.evaluate(`syncNotificationsLive(true)`);await leader.until(`document.querySelector('[data-invitation-student-id="6"]')?.textContent.includes('Đã từ chối')`);
        assert.ok(await leader.evaluate(`document.getElementById('regMembersCountBadge').textContent.includes('1/5') && document.querySelector('[data-reinvite-id="6"]') && !document.getElementById('reg-member-row-6') && document.querySelector('[data-invitation-student-id="6"]').textContent.includes('QA lịch học')`));
    });
    await test('invitation history and reason survive a page reload',async()=>{
        await leader.navigate('/student/register');await leader.until(`document.querySelector('[data-reinvite-id="6"]')`);
        await leader.evaluate(`checkAndLoadMyTopic()`);
        assert.ok(await leader.evaluate(`document.querySelector('[data-invitation-student-id="6"]').textContent.includes('QA lịch học') && document.getElementById('regMembersCountBadge').textContent.includes('1/5')`));
        await leader.evaluate(`document.getElementById('regInvitationHistory').scrollIntoView({block:'center'})`);await leader.screenshot('invitation-declined-history');
    });
    await test('reinvite changes only history to waiting without adding a member',async()=>{
        await leader.click('[data-reinvite-id="6"]');await leader.until(`document.querySelector('[data-invitation-student-id="6"]')?.textContent.includes('Đang chờ')`);
        assert.ok(await leader.evaluate(`document.getElementById('regMembersCountBadge').textContent.includes('1/5') && !document.getElementById('reg-member-row-6') && !document.querySelector('[data-reinvite-id="6"]')`));
    });
    await test('accepting adds the member and increases the count once',async()=>{
        await recipient.evaluate(`handleGroupInvitation(${gid},'accepted')`);
        await leader.evaluate(`syncNotificationsLive(true)`);await leader.until(`document.getElementById('reg-member-row-6')`);
        assert.ok(await leader.evaluate(`document.getElementById('regMembersCountBadge').textContent.includes('2/5') && document.querySelectorAll('#regMembersTableBody tr').length===2 && !document.querySelector('[data-invitation-student-id="6"]')`));
        await leader.navigate('/student/register');await leader.until(`document.getElementById('reg-member-row-6')`);
        assert.ok(await leader.evaluate(`document.getElementById('regMembersCountBadge').textContent.includes('2/5') && document.querySelectorAll('#reg-member-row-6').length===1`));
    });
    await test('directory invitations use the same history and preserve confirmed counts',async()=>{
        await leader.navigate('/student/members');await leader.until(`document.getElementById('btn-invite-student-100')`);
        await leader.click('#btn-invite-student-100');await leader.until(`Swal.getTitle()?.textContent.includes('Mời tham gia')`);await leader.click('.swal2-confirm');
        await leader.until(`document.getElementById('btn-invite-student-100')?.textContent.includes('Đang chờ')`);
        await leader.navigate('/student/register');await leader.until(`document.querySelector('[data-invitation-student-id="100"]')`);
        assert.ok(await leader.evaluate(`document.getElementById('regMembersCountBadge').textContent.includes('2/5') && !document.getElementById('reg-member-row-100') && document.querySelectorAll('#regMembersTableBody tr').length===2`));
    });
    await test('invitation history fits a phone without widening the page',async()=>{
        await leader.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await leader.evaluate(`document.getElementById('regInvitationHistory').scrollIntoView({block:'center'})`);
        const box=await leader.evaluate(`(()=>{const r=document.querySelector('[data-invitation-student-id="100"]').getBoundingClientRect();return {left:r.left,right:r.right,width:innerWidth};})()`);
        assert.ok(box.left>=0 && box.right<=box.width+1,JSON.stringify(box));await leader.screenshot('invitation-history-mobile');
        await leader.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    });

    await test('submitted topic keeps declined invitations in history and counts only joined members',async()=>{
        const declined=await newPage(100);
        assert.equal(await declined.evaluate(`fetch('/api/topics/invitation',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({group_id:${gid},action:'rejected',reason:'QA decline before registration'})}).then(r=>r.status)`),200);
        const saved=await leader.evaluate(`fetch('/api/topics/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA history after registration',batch_id:1,group_id:currentGroupId,mentor_id:10,members:[6]})}).then(async r=>({status:r.status,data:await r.json()}))`);assert.equal(saved.status,201,JSON.stringify(saved));
        await leader.evaluate(`checkAndLoadMyTopic()`);
        await leader.until(`document.querySelector('#topicInvitationHistory [data-reinvite-id="100"]')`);
        assert.ok(await leader.evaluate(`document.getElementById('topicMembersCountBadge').textContent.includes('2/5') && document.querySelector('#topicInvitationHistory [data-invitation-student-id="100"]').textContent.includes('QA decline before registration') && !document.getElementById('topicMembersList').textContent.includes('Pagination student 100')`));
        await leader.click('#topicInvitationHistory [data-reinvite-id="100"]');
        await leader.until(`document.querySelector('#topicInvitationHistory [data-invitation-student-id="100"]')?.textContent.includes('Đang chờ')`);
        assert.ok(await leader.evaluate(`document.getElementById('topicMembersCountBadge').textContent.includes('2/5')`));
    });

    await test('long invitation history is paginated without hiding its total',async()=>{
        const result=await leader.evaluate(`(()=>{const box=document.createElement('details');box.innerHTML='<summary>Lịch sử (<span data-invitation-count></span>)</summary><div data-invitation-items></div>';document.body.append(box);const rows=Array.from({length:13},(_,i)=>({id:1000+i,full_name:'QA recipient '+i,student_id:'QA'+i,status:'rejected'}));GroupRoster.renderHistory(box,rows,()=>{});const first=box.querySelectorAll('[data-invitation-student-id]').length,total=box.querySelector('[data-invitation-count]').textContent;box.querySelector('[data-invitation-pages] .pagination-controls button:last-child').click();const next=box.querySelectorAll('[data-invitation-student-id]').length;box.remove();return {first,total,next};})()`);
        assert.deepEqual(result,{first:10,total:'13',next:3});
    });
    await test('no runtime or unexpected HTTP failures in invitation flows',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'invitation-history-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
