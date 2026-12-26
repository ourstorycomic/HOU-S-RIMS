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
    const student=await newPage(1);await student.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await student.navigate('/student/register');
    await test('mailbox opens in All and preserves nodes, selection and scroll when read',async()=>{
        await student.evaluate(`Communications.showAll()`);
        await student.until(`document.querySelectorAll('#noticeInboxRows .notice-row').length===10 && !document.querySelector('#noticeInboxRows[aria-busy]')`);
        assert.equal(await student.evaluate(`document.querySelector('[data-notice-filter].is-active').dataset.noticeFilter`),'all');
        await student.evaluate(`window.mailboxIds=Array.from(document.querySelectorAll('#noticeInboxRows .notice-row'),n=>Number(n.dataset.notifId));window.mailboxNode=document.querySelectorAll('#noticeInboxRows .notice-row')[5];document.getElementById('noticeInboxRows').scrollTop=220;window.mailboxScroll=document.getElementById('noticeInboxRows').scrollTop;mailboxNode.click();`);
        await student.until(`mailboxNode.classList.contains('is-selected') && !mailboxNode.classList.contains('is-unread')`);
        await student.evaluate(`syncNotificationsLive(true)`);
        const stable=await student.evaluate(`({ids:mailboxIds,current:Array.from(document.querySelectorAll('#noticeInboxRows .notice-row'),n=>Number(n.dataset.notifId)),same:mailboxNode===document.querySelectorAll('#noticeInboxRows .notice-row')[5],before:mailboxScroll,after:document.getElementById('noticeInboxRows').scrollTop,width:innerWidth})`);console.log(JSON.stringify({stable}));assert.ok(await student.evaluate(`JSON.stringify(mailboxIds)===JSON.stringify(Array.from(document.querySelectorAll('#noticeInboxRows .notice-row'),n=>Number(n.dataset.notifId))) && mailboxNode===document.querySelectorAll('#noticeInboxRows .notice-row')[5] && document.getElementById('noticeInboxRows').scrollTop===mailboxScroll`));
        await student.screenshot('mailbox-stable-selection');
    });
    await test('Unread view keeps a selected read item until closing',async()=>{
        await student.evaluate(`Communications.filter('unread')`);
        await student.until(`!document.querySelector('#noticeInboxRows[aria-busy]')`);
        await student.evaluate(`window.unreadIds=Array.from(document.querySelectorAll('#noticeInboxRows .notice-row'),n=>n.dataset.notifId);window.chosenUnread=document.querySelector('#noticeInboxRows .is-unread');chosenUnread.click();`);
        await student.until(`!chosenUnread.classList.contains('is-unread')`);
        assert.ok(await student.evaluate(`chosenUnread.isConnected && JSON.stringify(unreadIds)===JSON.stringify(Array.from(document.querySelectorAll('#noticeInboxRows .notice-row'),n=>n.dataset.notifId))`));
    });
    await test('Read filter is not remembered after closing; unread moves up only next open',async()=>{
        await student.evaluate(`Communications.filter('read')`);await student.until(`!document.querySelector('#noticeInboxRows[aria-busy]')`);
        await student.evaluate(`Swal.close()`);await student.until(`!document.querySelector('.notice-popup')`);
        await student.evaluate(`Communications.showAll('read')`);await student.until(`!document.querySelector('#noticeInboxRows[aria-busy]') && document.querySelector('#noticeInboxRows .notice-row')`);
        assert.equal(await student.evaluate(`document.querySelector('[data-notice-filter].is-active').dataset.noticeFilter`),'all');
        assert.ok(await student.evaluate(`document.querySelector('#noticeInboxRows .notice-row').classList.contains('is-unread')`));
    });
    await test('member-list wording does not open a second popup; action renders on right',async()=>{
        await student.evaluate(`(async()=>{const node=document.querySelector('#noticeInboxRows .notice-row'),id=Number(node.dataset.notifId);window.groupNotice=await fetch('/api/notifications/'+id).then(r=>r.json());groupNotice.presentation.summary='Xem thành viên nhóm';groupNotice.presentation.actions=[{label:'Xem thành viên nhóm',url:'/student/group?group_id=1'}];Communications.update({notifications:[groupNotice]});node.querySelector('.notice-row-summary').textContent='Xem thành viên nhóm';node.querySelector('.notice-row-summary').click();})()`);
        await student.until(`document.querySelector('#noticeInboxDetail .notice-footer button')`);
        assert.equal(await student.evaluate(`document.querySelectorAll('.swal2-popup').length`),1);
        assert.ok(await student.evaluate(`!!document.getElementById('noticeInboxRows')`));
        await student.click('#noticeInboxDetail .notice-footer button');
        await student.until(`document.querySelector('#noticeInboxDetail .notice-group-table tbody tr')`);
        assert.equal(await student.evaluate(`document.querySelectorAll('.swal2-popup').length`),1);
        assert.ok(await student.evaluate(`document.querySelector('#noticeInboxDetail').textContent.includes('QA student 2') && document.querySelector('#noticeInboxRows .is-selected')`));
        await student.screenshot('mailbox-inline-group');
        await student.click('#noticeInboxDetail .notice-footer button');await student.until(`document.getElementById('noticeDetailTitle')`);
    });
    await test('mailbox mobile detail and back preserve selection without overflow',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await student.evaluate(`Communications.openGroup(1)`);await student.until(`document.querySelector('.notice-group-table')`);
        assert.ok(await student.evaluate(`getComputedStyle(document.querySelector('.notice-workbench-sidebar')).display==='none' && document.querySelector('.notice-popup').getBoundingClientRect().width<=390`));
        await student.click('#noticeInboxDetail .notice-mobile-back');
        assert.ok(await student.evaluate(`getComputedStyle(document.querySelector('.notice-workbench-sidebar')).display!=='none' && document.querySelector('#noticeInboxRows .is-selected')`));
        await student.screenshot('mailbox-inline-mobile');
        await student.evaluate(`Swal.close()`);await student.until(`!document.querySelector('.notice-popup')`);
        await student.call('Emulation.clearDeviceMetricsOverride');
    });
    const faculty=await newPage(20);
    await test('deleting batch clears an already open registration page and old accepted roster',async()=>{
        await student.evaluate(`localStorage.setItem('hou_s_rims_topic_draft_1',JSON.stringify({nameVi:'OLD DRAFT',mentor:{id:10,name:'OLD MENTOR'},invitedMembers:[{id:2,status:'accepted'}]}));localStorage.setItem('hou_s_rims_topic_draft_1_batch_1',JSON.stringify({batchId:1,groupId:1,nameVi:'OLD BATCH DRAFT'}));`);
        const result=await faculty.evaluate(`fetch('/api/batches/1',{method:'DELETE'}).then(async r=>({status:r.status,data:await r.json()}))`);assert.equal(result.status,200,JSON.stringify(result));
        await student.evaluate(`syncNotificationsLive(true)`);
        await student.until(`!currentRegistrationContext.batch_id && !currentGroupId && regInvitedMembers.length===0 && !regSelectedMentor`);
        assert.ok(await student.evaluate(`document.getElementById('registerTopicFormContainer').classList.contains('d-none') && !document.getElementById('registrationUnavailable').classList.contains('d-none') && document.getElementById('submitTopicRegistration').disabled && !document.getElementById('registerBatchSelect').value && !localStorage.getItem('hou_s_rims_topic_draft_1') && !localStorage.getItem('hou_s_rims_topic_draft_1_batch_1')`));
        await student.screenshot('registration-no-active-batch');
    });
    await test('reload with legacy draft cannot restore a form, mentor or accepted member',async()=>{
        await student.evaluate(`localStorage.setItem('hou_s_rims_topic_draft_1',JSON.stringify({nameVi:'OLD DRAFT',mentor:{id:10,name:'OLD MENTOR'},invitedMembers:[{id:2,status:'accepted'}]}))`);
        await student.navigate('/student/register');await student.until(`typeof checkAndLoadMyTopic==='function'`);await student.evaluate(`checkAndLoadMyTopic()`);
        assert.ok(await student.evaluate(`!currentGroupId && regInvitedMembers.length===0 && !regSelectedMentor && !document.getElementById('registerTopicNameVi').value && document.getElementById('registerTopicFormContainer').classList.contains('d-none') && !document.getElementById('registrationUnavailable').classList.contains('d-none')`));
    });

    await test('opening a new batch starts with only the student; new batch draft survives reload',async()=>{
        const result=await faculty.evaluate(`(async()=>{const now=new Date(Date.now()+7*3600000),end=new Date(now.getTime()+30*86400000);const response=await fetch('/api/batches',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA replacement batch',academic_year:now.getUTCFullYear()+'-'+(now.getUTCFullYear()+1),start_date:now.toISOString().slice(0,10),end_date:end.toISOString().slice(0,10),status:'active'})});return {status:response.status,data:await response.json()};})()`);assert.equal(result.status,201,JSON.stringify(result));
        await student.evaluate(`syncNotificationsLive(true)`);
        await student.until(`currentRegistrationContext.batch_id && !currentRegistrationContext.error && !document.getElementById('registerTopicFormContainer').classList.contains('d-none')`);
        assert.ok(await student.evaluate(`!currentGroupId && regInvitedMembers.length===0 && !regSelectedMentor && !serverGroupMentor && !document.getElementById('registerTopicNameVi').value && !document.getElementById('submitTopicRegistration').disabled`));
        await student.fill('#registerTopicNameVi','QA draft for replacement batch');await student.evaluate(`saveRegistrationDraft()`);
        await student.until(`localStorage.getItem('hou_s_rims_topic_draft_1_batch_'+currentRegistrationContext.batch_id)?.includes('QA draft for replacement batch')`);
        await student.navigate('/student/register');
        await student.until(`document.getElementById('registerTopicNameVi').value==='QA draft for replacement batch'`);
        assert.ok(await student.evaluate(`!currentGroupId && regInvitedMembers.length===0 && !regSelectedMentor`));
        await student.screenshot('registration-new-batch-clean');
    });
    await test('all reviewed pages recorded no runtime or HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'mailbox-registration-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
