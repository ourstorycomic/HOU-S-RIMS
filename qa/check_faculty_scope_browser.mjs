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

try {
    const faculty=await newPage(20),student=await newPage(5);
    await faculty.navigate('/faculty/lecturers');
    await test('lecturer department filter uses department data inside CNTT',async()=>{
        await faculty.fill('#lecFpuFilter','Khoa học máy tính');
        const cards=await faculty.evaluate(`Array.from(document.querySelectorAll('.lecturer-col-item:not(.d-none)')).map(node=>node.dataset.faculty)`);
        assert.ok(cards.length>0 && cards.every(unit=>unit==='Khoa học máy tính'));
    });
    await test('editing a department persists without changing account faculty',async()=>{
        await faculty.fill('#lecFpuFilter','all');
        await faculty.click('[data-id="10"][onclick="openEditLecturerFromBtn(this)"]');await visibleModal(faculty,'modalEditLecturer');
        await faculty.until(`document.getElementById('editLecGender').value==='Nam' || document.getElementById('editLecQuota').value==='5'`);
        await faculty.fill('#editLecFaculty','Mạng & An toàn thông tin');
        await faculty.click('#modalEditLecturer button[onclick="submitEditLecturer()"]');
        await faculty.until(`document.querySelector('.swal2-confirm') && document.querySelector('.swal2-title').textContent==='Thành công'`);
        await faculty.click('.swal2-confirm');
        await faculty.until(`document.readyState==='complete' && document.querySelector('[data-id="10"]')?.dataset.faculty==='Mạng & An toàn thông tin'`);
        await faculty.fill('#lecFpuFilter','Mạng & An toàn thông tin');
        assert.ok(await faculty.evaluate(`!document.querySelector('[data-id="10"]').closest('.lecturer-col-item').classList.contains('d-none')`));
    });
    await test('student form edits specialty rather than faculty',async()=>{
        await faculty.navigate('/faculty/students');
        assert.ok(await faculty.evaluate(`!!document.getElementById('editStudentMajor') && !document.getElementById('editStudentFaculty')`));
    });
    await test('report issue editor has no unit or school-wide selection',async()=>{
        await faculty.navigate('/faculty/report-rounds');
        await faculty.until(`document.getElementById('round-faculty').value==='Khoa Công nghệ thông tin'`);
        assert.equal(await faculty.evaluate(`document.getElementById('round-faculty').type`),'hidden');
        assert.ok(await faculty.evaluate(`!document.body.textContent.includes('Toàn trường / nhiều Khoa')`));
    });
    await test('selecting a mentor still works after removing legacy faculty selectors',async()=>{
        await student.navigate('/student/register');
        await student.evaluate(`(()=>{const input=document.getElementById('regDirectMentorInput');input.scrollIntoView({block:'center'});input.focus();input.click();})()`);
        await student.until(`!document.getElementById('regMentorSuggestions').hidden`);
        await student.click('#regMentorSuggestions [role=option]');
        assert.ok(await student.evaluate(`!!window.regSelectedMentor?.id`));
    });
    await test('no runtime or unexpected HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
} catch(error) {
    RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.message});console.log(JSON.stringify(RESULTS.at(-1)));
} finally {
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'faculty-scope-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
