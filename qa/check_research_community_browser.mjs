// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: .venv/Scripts/python.exe qa/run_research_community_browser.py
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5059';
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

const version=await fetch('http://127.0.0.1:9231/json/version').then(response=>response.json());
const browser=await CDP.connect(version.webSocketDebuggerUrl);
const contexts=[];
async function newPage(uid){
    const context=await browser.call('Target.createBrowserContext');contexts.push(context.browserContextId);
    const target=await browser.call('Target.createTarget',{url:'about:blank',browserContextId:context.browserContextId});
    const page=await CDP.connect('ws://127.0.0.1:9231/devtools/page/'+target.targetId);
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
async function test(name,operation){if(RESULTS.some(r=>r.status==='FAIL'))return;try{await operation();RESULTS.push({name,status:'PASS'});}catch(error){RESULTS.push({name,status:'FAIL',error:error.message});}
    console.log(JSON.stringify(RESULTS.at(-1)));}
const faculty=await newPage(20),student=await newPage(1),lecturer=await newPage(10),waiting=await newPage(3);
try {
    await test('Faculty has Messages navigation and shared room on desktop', async()=>{
        await faculty.navigate('/faculty/chat');
        await faculty.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
        await faculty.click('.chat-community-item'); await faculty.until("window.activeChatType==='community' && window.activeChatId==='community'");
        assert.ok(await faculty.evaluate("[...document.querySelectorAll('.sidebar a')].some(a=>a.pathname==='/faculty/chat' && a.textContent.includes('Tin nhắn'))"));
        assert.ok(await faculty.evaluate("document.querySelector('.chat-conversations').getBoundingClientRect().width>200 && document.querySelector('#main-chat-area').getBoundingClientRect().width>500 && document.documentElement.scrollWidth<=innerWidth"));
        await faculty.screenshot('community-faculty-1440');
    });
    await test('Faculty message reaches approved students and lecturers in the same room', async()=>{
        await faculty.fill('#chat-input-field','QA Khoa trao đổi NCKH chung');await faculty.click('#chat-send-btn');
        await faculty.until("document.getElementById('chat-messages-container').textContent.includes('QA Khoa trao đổi NCKH chung') && !document.getElementById('chat-input-field').value");
        for(const page of [student,lecturer]){
            await page.navigate(page===student?'/student/chat':'/lecturer/chat');
            await page.click('.chat-community-item');
            await page.until("document.getElementById('chat-messages-container').textContent.includes('QA Khoa trao đổi NCKH chung')");
            assert.ok(await page.evaluate("!document.getElementById('btnChatUpdateTopicTitle') || document.getElementById('btnChatUpdateTopicTitle').classList.contains('d-none')"));
        }
    });
    await test('Faculty receives a student reply through normal polling', async()=>{
        await student.fill('#chat-input-field','QA Sinh viên phản hồi chung');await student.click('#chat-send-btn');
        await faculty.until("document.getElementById('chat-messages-container').textContent.includes('QA Sinh viên phản hồi chung')",10000);
        await lecturer.until("document.getElementById('chat-messages-container').textContent.includes('QA Sinh viên phản hồi chung')",10000);
    });
    await test('Faculty can attach a file without typing a message and view shared media', async()=>{
        await faculty.attach('#chat-file-input',path.join(QA,'research-community-note.txt'));
        await faculty.until("!document.getElementById('chat-upload-preview').classList.contains('d-none')");
        await faculty.click('#chat-send-btn');
        await faculty.until("document.getElementById('chat-messages-container').textContent.includes('research-community-note.txt') && document.getElementById('chat-upload-preview').classList.contains('d-none')");
        await faculty.click('#chat-info-btn');
        await faculty.until("document.getElementById('sidebar-file-list').textContent.includes('research-community-note.txt')");
        await student.until("document.getElementById('chat-messages-container').textContent.includes('research-community-note.txt')");
        const status=await student.evaluate("(async()=>{await fetchChatMessages(true);const a=[...document.querySelectorAll('#chat-messages-container .chat-attachment')].find(a=>a.textContent.includes('research-community-note.txt'))?.querySelector('a');if(!a)return 0;return (await fetch(a.href)).status;})()");
        assert.equal(status,200);
        await faculty.click('#chat-info-btn');
    });
    await test('Approval enrolls a previously waiting student and exposes the room without reload', async()=>{
        await waiting.navigate('/student/chat');
        assert.ok(await waiting.evaluate("document.getElementById('community-conversation').hidden"));
        const result=await faculty.evaluate("fetch('/api/topics/2/faculty-approve',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(r=>r.status)");
        assert.equal(result,200);
        await waiting.until("document.getElementById('community-conversation').hidden===false",20000);
        await waiting.click('#groups-tab');await waiting.click('.chat-community-item');
        await waiting.until("document.getElementById('chat-messages-container').textContent.includes('QA Khoa trao đổi NCKH chung')");
    });
    await test('Community selection survives project and private conversation switches', async()=>{
        await student.click('.chat-group-item');await student.until("window.activeChatType==='group'");
        await student.evaluate("startPrivateChat(10,'QA lecturer 10')");await student.until("window.activeChatType==='private'");
        await student.click('.chat-community-item');await student.until("window.activeChatType==='community' && document.querySelector('#groups-pane').classList.contains('active')");
        await student.until("document.getElementById('chat-messages-container').textContent.includes('QA Khoa trao đổi NCKH chung')");
        assert.ok(await student.evaluate("document.querySelector('.chat-community-item').classList.contains('is-active')"));
    });
    await test('Faculty and student chat fit phone screens with a reachable back button', async()=>{
        for(const page of [faculty,student]){
            await page.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
            await page.until("document.querySelector('.sidebar').getBoundingClientRect().right<=1");
            await page.evaluate('showChatConversationList()');
            await page.click('.chat-community-item');
            await page.until("getComputedStyle(document.querySelector('.chat-conversations')).display==='none'");
            assert.ok(await page.evaluate("document.documentElement.scrollWidth<=innerWidth && document.querySelector('#chat-back-button').getBoundingClientRect().width>0 && document.querySelector('#chat-send-btn').getBoundingClientRect().right<=innerWidth"));
            await page.until("(()=>{const b=document.getElementById('chat-back-button'),r=b.getBoundingClientRect();return b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));})()");
            await page.screenshot(page===faculty?'community-faculty-390':'community-student-390');
            await page.click('#chat-back-button');
            assert.ok(await page.evaluate("getComputedStyle(document.querySelector('#main-chat-area')).display==='none' && getComputedStyle(document.querySelector('.chat-conversations')).display!=='none'"));
        }
    });
    await test('No browser exceptions or failed app resources', async()=>{
        assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);
    });
} finally {
    await fs.writeFile(path.join(QA,'research-community-browser-results.json'),JSON.stringify({checks:RESULTS.length,results:RESULTS,errors:ERRORS,network:NETWORK_ERRORS},null,2));
    for(const id of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:id});
    browser.ws.close();
}
if(RESULTS.some(r=>r.status!=='PASS'))process.exitCode=1;
