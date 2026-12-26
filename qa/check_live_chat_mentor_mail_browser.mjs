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
    const leader=await newPage(5),recipient=await newPage(6),student=await newPage(3),faculty=await newPage(20),lecturer=await newPage(10);
    await test('desktop chat keeps conversation list and message panel side by side',async()=>{
        await student.navigate('/student/chat');await student.call('Emulation.setDeviceMetricsOverride',{width:1558,height:900,deviceScaleFactor:1,mobile:false});
        await student.evaluate(`startPrivateChat(11,'QA lecturer 11')`);
        const boxes=await student.evaluate(`(()=>{const list=document.querySelector('.chat-conversations').getBoundingClientRect(),main=document.getElementById('main-chat-area').getBoundingClientRect();return {list:list.width,main:main.width,delta:Math.abs(list.right-main.left),back:getComputedStyle(document.getElementById('chat-back-button')).display};})()`);
        assert.ok(boxes.list>250 && boxes.list<400 && boxes.main>600 && boxes.delta<2 && boxes.back==='none',JSON.stringify(boxes));await student.screenshot('chat-desktop-split');
    });
    await test('phone chat opens one screen, returns to list and preserves active conversation when resized',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await student.until(`document.querySelector('.sidebar').getBoundingClientRect().right<=1`);
        assert.ok(await student.evaluate(`getComputedStyle(document.querySelector('.chat-conversations')).display==='none' && getComputedStyle(document.getElementById('main-chat-area')).display!=='none'`));
        await student.screenshot('chat-phone-conversation');await student.click('#chat-back-button');
        assert.ok(await student.evaluate(`getComputedStyle(document.getElementById('main-chat-area')).display==='none' && document.querySelector('.chat-conversations').getBoundingClientRect().width>300`));
        await student.evaluate(`startPrivateChat(11,'QA lecturer 11')`);await student.call('Emulation.setDeviceMetricsOverride',{width:1558,height:900,deviceScaleFactor:1,mobile:false});
        assert.ok(await student.evaluate(`window.activeChatId===11 && document.querySelector('.chat-conversations').getBoundingClientRect().width>250 && document.getElementById('main-chat-area').getBoundingClientRect().width>600`));
    });
    await leader.navigate('/student/register');await recipient.navigate('/student');let gid;
    await test('new invitation appears through automatic polling without refresh or manual sync',async()=>{
        await leader.fill('#registerTopicNameVi','QA unchanged draft title');
        await leader.fill('#regInputStudentCode','SV0006');await leader.click('#btnRegInviteMember');await leader.until(`document.querySelector('[data-invitation-student-id="6"]')`);gid=await leader.evaluate('currentGroupId');
        await recipient.until(`!document.getElementById('globalPendingInvitationBanner').hidden && document.querySelector('[data-pending-invitation-group="${gid}"]')`,8000);
        assert.equal(await leader.evaluate(`document.getElementById('registerTopicNameVi').value`),'QA unchanged draft title');
    });
    await test('acceptance updates both rosters and invitation banners without refreshing either page',async()=>{
        await recipient.click('[data-pending-invitation-group] .btn-primary');await recipient.until(`document.getElementById('globalPendingInvitationBanner').hidden`);
        await leader.until(`document.getElementById('regMembersCountBadge').textContent.includes('2/5')`,8000);
        await leader.until(`document.querySelectorAll('#groupTabMembersList a[href^="/profile/"]').length===2`,8000);
        await recipient.until(`!document.getElementById('memberGroupInfoContainer').classList.contains('d-none') && document.querySelectorAll('#memberGroupTableBody tr').length===2`,8000);
        assert.ok(await leader.evaluate(`document.getElementById('sentPendingInvitationBanner').hidden && document.getElementById('registerTopicNameVi').value==='QA unchanged draft title'`));
    });
    await test('approval rail touches stage two at desktop, tablet and phone widths even after stale 33 percent styling',async()=>{
        const saved=await leader.evaluate(`fetch('/api/topics/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'QA live approval',batch_id:1,group_id:${gid},mentor_id:10,members:[6]})}).then(async r=>({status:r.status,data:await r.json()}))`);assert.equal(saved.status,201,JSON.stringify(saved));
        await leader.evaluate(`checkAndLoadMyTopic()`);await leader.until(`currentMyTopic?.status==='pending'`);
        for(const width of [1558,1100,768,390]){
            await leader.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<992});
            await leader.evaluate(`document.getElementById('topicProgressBar').style.width='33%';alignApprovalProgress('pending')`);
            await leader.until(`(()=>{const rail=document.getElementById('topicProgressBar').getBoundingClientRect(),circle=document.getElementById('step2Circle').getBoundingClientRect();return Math.abs(rail.right-circle.x-circle.width/2)<2;})()`);
        }
        await leader.screenshot('approval-aligned-phone');
    });
    await test('mentor decision advances the rail through automatic polling without refresh',async()=>{
        const tid=await leader.evaluate(`currentMyTopic.id`);
        assert.equal(await lecturer.evaluate(`fetch('/api/topics/${tid}/approve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:'faculty_pending'})}).then(r=>r.status)`),200);
        await leader.until(`currentMyTopic.status==='faculty_pending' && document.getElementById('step3Circle').classList.contains('bg-warning') && (()=>{const b=document.getElementById('topicProgressBar').getBoundingClientRect(),c=document.getElementById('step3Circle').getBoundingClientRect();return Math.abs(b.right-c.x-c.width/2)<2;})()`,8000);
        const metrics=await leader.evaluate(`(()=>{const b=document.getElementById('topicProgressBar').getBoundingClientRect(),c=document.getElementById('step3Circle').getBoundingClientRect();return Math.abs(b.right-c.x-c.width/2);})()`);assert.ok(metrics<2,metrics);
    });
    await test('faculty mentor picker retains specialty filter and supports accent-insensitive search',async()=>{
        await faculty.navigate('/faculty/assignment');await faculty.until(`document.querySelector('[data-reassign="2"]')`);await faculty.click('[data-reassign="2"]');await visibleModal(faculty,'modalReassign');await faculty.until(`document.querySelector('[data-suggested-mentor]')`);
        assert.ok(await faculty.evaluate(`!document.getElementById('asgShowAll').checked && Array.from(document.querySelectorAll('[data-suggested-mentor]')).every(node=>node.dataset.sameSpecialty==='true')`));
        const selected=await faculty.evaluate(`document.querySelector('[data-suggested-mentor] input').value`);
        await faculty.fill('#asgMentorSearch','lecturer '+selected);await faculty.until(`document.querySelectorAll('[data-suggested-mentor]').length===1`);
        assert.equal(await faculty.evaluate(`document.querySelector('[data-suggested-mentor]').dataset.suggestedMentor`),selected);
        await faculty.fill('#asgMentorSearch','zzzz-no-match');assert.ok(await faculty.evaluate(`document.getElementById('asgSuggestList').textContent.includes('Không tìm thấy')`));
        await faculty.fill('#asgMentorSearch','');await faculty.click('#asgShowAll');await faculty.until(`document.getElementById('asgSuggestTitle').textContent==='Tất cả giảng viên' && document.getElementById('asgShowAll').checked && document.querySelector('[data-suggested-mentor]')`);
        const flags=await faculty.evaluate(`Array.from(document.querySelectorAll('[data-suggested-mentor]'),node=>node.dataset.sameSpecialty==='true')`);assert.deepEqual(flags,[...flags].sort((a,b)=>Number(b)-Number(a)));
        await faculty.screenshot('assignment-search-specialty');await closeModal(faculty,'modalReassign');
    });
    await test('mentor search pagination keeps the selected identity across filtering',async()=>{
        await faculty.evaluate(`(()=>{window.qaFetch=fetch;window.fetch=async(url,options)=>String(url).includes('/api/assignment/suggest')?new Response(JSON.stringify({suggestions:Array.from({length:13},(_,i)=>({id:1000+i,full_name:'Giảng viên phù hợp '+i,department:'Bộ môn Web',research_interests:['Web'],same_department:true,same_specialty:true,matched_keywords:['web'],available:true,current_topics:0,approved:0,pending:0,quota:5}))}),{status:200,headers:{'Content-Type':'application/json'}}):window.qaFetch(url,options);})()`);
        await faculty.click('[data-reassign="2"]');await visibleModal(faculty,'modalReassign');await faculty.until(`document.querySelectorAll('[data-suggested-mentor]').length===10`);
        await faculty.click('#asgSuggestPages .pagination-controls button:last-child');await faculty.until(`document.querySelectorAll('[data-suggested-mentor]').length===3`);
        await faculty.fill('#asgMentorSearch','giang vien phu hop 12');assert.equal(await faculty.evaluate(`document.querySelector('[data-suggested-mentor]').dataset.suggestedMentor`),'1012');
        await faculty.click('[data-suggested-mentor="1012"] input');assert.ok(await faculty.evaluate(`!document.getElementById('asgConfirm').disabled`));
        await faculty.fill('#asgMentorSearch','');assert.ok(await faculty.evaluate(`document.querySelectorAll('[data-suggested-mentor]').length===10`));await closeModal(faculty,'modalReassign');await faculty.evaluate(`window.fetch=window.qaFetch`);
    });
    await test('faculty can inspect mail delivery status without sending queued email',async()=>{
        await faculty.navigate('/faculty/batches');await faculty.evaluate(`void showEmailDeliveryStatus()`);await faculty.until(`Swal.getTitle()?.textContent==='Trạng thái gửi email'`);assert.ok(await faculty.evaluate(`Swal.getHtmlContainer().textContent.includes('Chưa cấu hình') && Swal.getHtmlContainer().textContent.includes('Chưa có lần thử gửi')`));await faculty.click('.swal2-confirm');
    });
    await test('no runtime or unexpected HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'live-chat-mentor-mail-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
