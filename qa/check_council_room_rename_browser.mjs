// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: .venv/Scripts/python.exe qa/run_council_room_rename_browser.py
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5067';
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

const version=await fetch('http://127.0.0.1:9237/json/version').then(response=>response.json());
const browser=await CDP.connect(version.webSocketDebuggerUrl);
const contexts=[];
async function newPage(uid){
    const context=await browser.call('Target.createBrowserContext');contexts.push(context.browserContextId);
    const target=await browser.call('Target.createTarget',{url:'about:blank',browserContextId:context.browserContextId});
    const page=await CDP.connect('ws://127.0.0.1:9237/devtools/page/'+target.targetId);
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

const fixture=JSON.parse(await fs.readFile(path.join(QA,'council-room-browser-fixture.json'),'utf8'));
try{
    const student=await newPage(1),faculty=await newPage(20);
    await test('Rename succeeds after returning from NCKH chung without sending its room ID',async()=>{
        await student.navigate('/student/chat');await student.click('.chat-community-item');
        await student.until("window.activeChatId==='community'");
        await student.evaluate("window.qaRenameFetch=window.fetch;window.fetch=(url,options)=>{if(String(url).includes('/update-title'))window.qaRenamePayload=JSON.parse(options.body);return window.qaRenameFetch(url,options);};window.qaDocumentMarker='rename retained';switchTab('s-register');openUpdateTopicTitleModal(1,'QA approved AI project','<p>QA description</p>');");
        await student.until("document.getElementById('modalUpdateTopicTitle').classList.contains('show')");
        await student.fill('#modalUpdateTopicTitleInput','Tên đề tài sau trao đổi NCKH chung');
        await student.click('#btnSubmitUpdateTopicTitle');
        await student.until("document.getElementById('topicTitleDisplay').textContent.includes('Tên đề tài sau trao đổi NCKH chung')");
        assert.equal(await student.evaluate('window.qaRenamePayload.group_id'),undefined);
        assert.equal(await student.evaluate('window.qaRenamePayload.topic_id'),undefined);
        assert.equal(await student.evaluate("document.getElementById('chat-header-name').textContent"),'NCKH chung');
        assert.equal(await student.evaluate('window.qaDocumentMarker'),'rename retained');
        await student.until("!document.querySelector('.swal2-container')");
        await student.screenshot('topic-rename-from-community');
    });
    await test('A private contact ID cannot contaminate the topic/group being renamed',async()=>{
        await student.evaluate("switchTab('s-chat');startPrivateChat(11,'QA lecturer 11');switchTab('s-register');openUpdateTopicTitleModal(1,'Tên đề tài sau trao đổi NCKH chung','');");
        await student.fill('#modalUpdateTopicTitleInput','Tên đề tài sau trò chuyện riêng');await student.click('#btnSubmitUpdateTopicTitle');
        await student.until("document.getElementById('topicTitleDisplay').textContent.includes('Tên đề tài sau trò chuyện riêng')");
        assert.equal(await student.evaluate('window.qaRenamePayload.group_id'),undefined);
        assert.equal(await student.evaluate("document.getElementById('chat-header-name').textContent"),'QA lecturer 11');
        await student.until("!document.querySelector('.swal2-container')");
    });
    await test('Manual council creation rejects the same room/day at another time and keeps the form',async()=>{
        await faculty.navigate('/faculty/council');
        await faculty.evaluate("bootstrap.Modal.getOrCreateInstance(document.getElementById('modalAddCouncil')).show()");
        await faculty.until("document.getElementById('modalAddCouncil').classList.contains('show')");
        await faculty.fill('#councilName','Hội đồng kiểm tra trùng phòng');await faculty.fill('#councilDate',fixture.day);await faculty.fill('#councilTime','16:00');await faculty.fill('#councilLocation',' p101 ');
        await faculty.click('#cbTopic1');
        await faculty.fill('#picker-president','11');await faculty.fill('#picker-secretary','12');await faculty.fill('#picker-member','13');
        await faculty.click('#btnSubmitCouncil');
        await faculty.until("document.body.textContent.includes('Mỗi phòng')");
        assert.equal(await faculty.evaluate("document.getElementById('councilLocation').value"),' p101 ');
        await faculty.screenshot('council-room-conflict');
        await faculty.evaluate('Swal.close()');
    });
    await test('A different room is accepted and the new council appears without reloading',async()=>{
        await faculty.fill('#councilLocation','P102');await faculty.evaluate("window.qaDocumentMarker='council retained'");await faculty.click('#btnSubmitCouncil');
        await faculty.until("[...document.querySelectorAll('[data-council-id]')].some(node=>node.textContent.includes('Hội đồng kiểm tra trùng phòng')) || (document.querySelector('[data-live-page]').textContent.includes('Hội đồng kiểm tra trùng phòng') && !document.getElementById('modalAddCouncil').classList.contains('show'))",20000);
        assert.equal(await faculty.evaluate('window.qaDocumentMarker'),'council retained');
    });
    await test('Rename controls fit a phone and do not throw a missing-listener error',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await student.evaluate("openUpdateTopicTitleModal(1,'Tên đề tài sau trò chuyện riêng','')");
        await student.until("document.getElementById('modalUpdateTopicTitle').classList.contains('show')");
        assert.ok(await student.evaluate('document.documentElement.scrollWidth<=innerWidth'));
        await student.screenshot('topic-rename-phone');
    });
    await test('No unexpected browser errors',async()=>{
        assert.deepEqual(ERRORS,[]);
        assert.deepEqual(NETWORK_ERRORS.filter(error=>!error.url.endsWith('/api/councils')),[]);
    });
}finally{
    await fs.writeFile(path.join(QA,'council-room-rename-browser-results.json'),JSON.stringify({checks:RESULTS.length,results:RESULTS,errors:ERRORS,network:NETWORK_ERRORS},null,2));
    for(const id of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:id});browser.ws.close();
}
if(RESULTS.some(r=>r.status!=='PASS'))process.exitCode=1;
