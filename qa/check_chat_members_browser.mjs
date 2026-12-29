// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: .venv/Scripts/python.exe qa/run_chat_members_browser.py
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5065';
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

const version=await fetch('http://127.0.0.1:9233/json/version').then(response=>response.json());
const browser=await CDP.connect(version.webSocketDebuggerUrl);
const contexts=[];
async function newPage(uid){
    const context=await browser.call('Target.createBrowserContext');contexts.push(context.browserContextId);
    const target=await browser.call('Target.createTarget',{url:'about:blank',browserContextId:context.browserContextId});
    const page=await CDP.connect('ws://127.0.0.1:9233/devtools/page/'+target.targetId);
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

try {
    const faculty=await newPage(20),student=await newPage(1),lecturer=await newPage(10);
    await test('All three roles see searchable member names, roles and count in the right sidebar',async()=>{
        for(const [page,route] of [[faculty,'/faculty/chat'],[student,'/student/chat'],[lecturer,'/lecturer/chat']]){
            await page.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
            await page.navigate(route);await page.click('.chat-community-item');await page.click('#chat-info-btn');
            await page.until("document.querySelectorAll('#sidebar-member-list .chat-member').length===25");
            assert.equal(await page.evaluate("document.getElementById('sidebar-member-count').textContent"),'(25)');
            assert.ok(await page.evaluate("document.querySelector('#sidebar-member-list').textContent.includes('Khoa') && document.querySelector('#sidebar-member-list').textContent.includes('Giảng viên') && document.querySelector('#sidebar-member-list').textContent.includes('Sinh viên')"));
        }
        await faculty.screenshot('chat-members-faculty-1440');
    });
    await test('Names can be searched without Vietnamese accents and filtered by role',async()=>{
        await faculty.fill('#sidebar-member-search','Nguyen Ha');
        assert.equal(await faculty.evaluate("document.querySelectorAll('#sidebar-member-list .chat-member').length"),20);
        await faculty.fill('#sidebar-member-search','giang vien');
        assert.equal(await faculty.evaluate("document.querySelectorAll('#sidebar-member-list .chat-member').length"),1);
        await faculty.fill('#sidebar-member-search','no matching member');
        assert.ok(await faculty.evaluate("document.getElementById('sidebar-member-list').textContent.includes('Không tìm thấy')"));
        await faculty.fill('#sidebar-member-search','');
    });
    await test('Clicking a member opens their actual profile and preserves the chat draft',async()=>{
        await faculty.fill('#chat-input-field','QA giữ nội dung đang soạn');
        const link='#sidebar-member-list a[href="/profile/2"]';
        assert.ok(await faculty.evaluate(`document.querySelector('${link}').getAttribute('aria-label').includes('Xem hồ sơ')`));
        const point=await faculty.evaluate(`(()=>{const a=document.querySelector('${link}');a.scrollIntoView({block:'center'});const r=a.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2};})()`);
        await faculty.call('Input.dispatchMouseEvent',{type:'mousePressed',button:'left',clickCount:1,...point});
        await faculty.call('Input.dispatchMouseEvent',{type:'mouseReleased',button:'left',clickCount:1,...point});
        let target;
        for(let attempt=0;attempt<60;attempt++){
            const {targetInfos}=await browser.call('Target.getTargets');
            target=targetInfos.find(t=>t.browserContextId===faculty.contextId&&t.url===BASE+'/profile/2');
            if(target)break;await new Promise(resolve=>setTimeout(resolve,100));
        }
        assert.ok(target,'Profile tab was not opened');
        const profile=await CDP.connect('ws://127.0.0.1:9233/devtools/page/'+target.targetId);
        await profile.until("document.readyState==='complete' && document.body.textContent.includes('QA student 2')");
        assert.equal(await faculty.evaluate("document.getElementById('chat-input-field').value"),'QA giữ nội dung đang soạn');
        await browser.call('Target.closeTarget',{targetId:target.targetId});profile.ws.close();
        await faculty.fill('#chat-input-field','');
    });
    await test('Project roster and private participants replace the common-room roster',async()=>{
        await student.click('.chat-info-close');await student.click('.chat-group-item');await student.click('#chat-info-btn');
        await student.until("document.querySelectorAll('#sidebar-member-list .chat-member').length===3");
        assert.ok(await student.evaluate("document.getElementById('sidebar-member-list').textContent.includes('Trưởng nhóm') && document.getElementById('sidebar-member-list').textContent.includes('Giảng viên hướng dẫn')"));
        await student.evaluate("startPrivateChat(10,'QA lecturer 10')");await student.click('#chat-info-btn');
        await student.until("document.querySelectorAll('#sidebar-member-list .chat-member').length===2");
        assert.deepEqual(await student.evaluate("[...document.querySelectorAll('#sidebar-member-list a')].map(a=>a.getAttribute('href')).sort()"),['/profile/1','/profile/10']);
    });
    await test('A delayed common-room response cannot overwrite a newly opened private roster',async()=>{
        await faculty.click('.chat-info-close');
        await faculty.evaluate(`window.originalChatMemberFetch=window.fetch;window.fetch=async(...args)=>{
            const response=await window.originalChatMemberFetch(...args);
            if(String(args[0]).endsWith('/community/members'))await new Promise(resolve=>setTimeout(resolve,1200));return response;
        };`);
        await faculty.click('#chat-info-btn');
        await faculty.evaluate("startPrivateChat(10,'QA lecturer 10')");await faculty.click('#chat-info-btn');
        await faculty.until("document.querySelectorAll('#sidebar-member-list .chat-member').length===2");
        await faculty.evaluate('new Promise(resolve=>setTimeout(resolve,1400))');
        assert.equal(await faculty.evaluate("document.querySelectorAll('#sidebar-member-list .chat-member').length"),2);
        await faculty.evaluate('window.fetch=window.originalChatMemberFetch');
    });
    await test('Failed member requests show a working retry control',async()=>{
        await faculty.click('.chat-community-item');
        await faculty.evaluate(`window.failedMemberFetch=window.fetch;let failMembers=true;window.fetch=(...args)=>{
            if(failMembers&&String(args[0]).endsWith('/community/members')){failMembers=false;return Promise.resolve(new Response('{}',{status:503}));}return window.failedMemberFetch(...args);
        };`);
        await faculty.click('#chat-info-btn');await faculty.until("!document.getElementById('sidebar-members-retry').hidden");
        await faculty.click('#sidebar-members-retry');
        await faculty.until("document.querySelectorAll('#sidebar-member-list .chat-member').length===25");
        await faculty.evaluate('window.fetch=window.failedMemberFetch');
    });
    await test('Mobile sidebar scrolls its member list and profile links stay reachable',async()=>{
        await faculty.click('.chat-info-close');
        await faculty.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await faculty.until("document.querySelector('.sidebar').getBoundingClientRect().right<=1");
        await faculty.click('#chat-info-btn');
        await faculty.until("document.querySelectorAll('#sidebar-member-list .chat-member').length===25");
        assert.ok(await faculty.evaluate("(()=>{const s=document.getElementById('chat-sidebar'),l=document.getElementById('sidebar-member-list'),r=s.getBoundingClientRect();return r.x>=0&&r.right<=innerWidth&&l.scrollHeight>l.clientHeight&&document.documentElement.scrollWidth<=innerWidth;})()"));
        await faculty.screenshot('chat-members-faculty-390');
        await faculty.evaluate("const l=document.getElementById('sidebar-member-list');l.scrollTop=l.scrollHeight");
        assert.ok(await faculty.evaluate("(()=>{const a=document.querySelector('#sidebar-member-list .chat-member:last-child'),r=a.getBoundingClientRect();return a.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));})()"));
        await faculty.click('.chat-members-section summary');
        assert.equal(await faculty.evaluate("document.querySelector('.chat-members-section').open"),false);
        await faculty.click('.chat-members-section summary');await faculty.click('.chat-info-close');
    });
    await test('No browser exceptions or failed app resources',async()=>{
        assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);
    });
} finally {
    await fs.writeFile(path.join(QA,'chat-members-browser-results.json'),JSON.stringify({checks:RESULTS.length,results:RESULTS,errors:ERRORS,network:NETWORK_ERRORS},null,2));
    for(const id of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:id});browser.ws.close();
}
if(RESULTS.some(r=>r.status!=='PASS'))process.exitCode=1;
