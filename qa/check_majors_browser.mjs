// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: node --experimental-websocket qa/check_directory_council_browser.mjs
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
        await this.until(`document.readyState==='complete' && (location.pathname===${JSON.stringify(expected)} || (${JSON.stringify(route)}==='/lecturer/dashboard' && location.pathname.startsWith('/profile/')))`,25000);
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

async function viewport(page,width){await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});await page.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});await new Promise(resolve=>setTimeout(resolve,350));}
async function press(page,selector){await page.call('Page.bringToFront');await page.until(`(()=>{const n=document.querySelector(${JSON.stringify(selector)});if(!n)return false;n.scrollIntoView({block:'center',behavior:'instant'});const r=n.getBoundingClientRect();return n.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));})()`,4000);await new Promise(resolve=>setTimeout(resolve,250));const point=await page.evaluate(`(()=>{const node=document.querySelector(${JSON.stringify(selector)});if(!node)throw Error('Missing: '+${JSON.stringify(selector)});node.scrollIntoView({block:'center',behavior:'instant'});const box=node.getBoundingClientRect(),x=box.x+box.width/2,y=box.y+box.height/2;if(!node.contains(document.elementFromPoint(x,y)))throw Error('Covered: '+${JSON.stringify(selector)});return {x,y};})()`);await page.call('Input.dispatchMouseEvent',{type:'mousePressed',...point,button:'left',clickCount:1});await page.call('Input.dispatchMouseEvent',{type:'mouseReleased',...point,button:'left',clickCount:1});}
const day=offset=>{const date=new Date();date.setDate(date.getDate()+offset);return date.toISOString().slice(0,10);};
const expected=['Cử nhân Công nghệ thông tin','Cử nhân Công nghệ phần mềm','Kỹ sư Công nghệ phần mềm','Cử nhân Mạng và an toàn hệ thống','Kỹ sư Mạng và an toàn hệ thống','Cử nhân Công nghệ đa phương tiện'];
try{
    const student=await newPage(1),faculty=await newPage(20);await viewport(student,1440);await student.navigate('/student/members');
    await test('student filter always offers all six distinct training programs',async()=>{
        assert.deepEqual(await student.evaluate(`Array.from(document.querySelector('#studentMemberMajor').options).slice(1).map(n=>n.value)`),expected);
        await new Promise(resolve=>setTimeout(resolve,450));await student.screenshot('major-filter-student-1440');
        await student.fill('#studentMemberMajor','Kỹ sư Mạng và an toàn hệ thống');await student.until(`document.querySelector('#studentMembersContainer').textContent.includes('Không')`);
        const data=await student.evaluate(`fetch('/api/students/directory?major='+encodeURIComponent('Kỹ sư Mạng và an toàn hệ thống')).then(r=>r.json())`);assert.equal(data.count,0);assert.deepEqual(data.majors,expected);
    });
    await test('student can select a major in the personal profile and keep it after reloading',async()=>{
        await student.navigate('/profile/1');await viewport(student,390);await press(student,'[data-profile-basic]');await visibleModal(student,'portfolioBasic');
        assert.deepEqual(await student.evaluate(`Array.from(document.querySelector('#portfolioMajor').options).slice(1).map(n=>n.value)`),expected);
        await student.fill('#portfolioMajor','Kỹ sư Mạng và an toàn hệ thống');await student.fill('#portfolioClass','QA Network Class');await student.screenshot('major-profile-selector-390');await press(student,'#portfolioBasic button[type="submit"]');
        await student.until(`document.readyState==='complete' && !document.querySelector('#portfolioBasic.show') && document.querySelector('.portfolio-meta')?.textContent.includes('Kỹ sư Mạng và an toàn hệ thống')`);
        await student.navigate('/student/members');await student.fill('#studentMemberMajor','Kỹ sư Mạng và an toàn hệ thống');await student.until(`document.querySelector('#studentMembersContainer').textContent.includes('QA student 1')`);
        const rows=await student.evaluate(`fetch('/api/students/directory?major='+encodeURIComponent('Kỹ sư Mạng và an toàn hệ thống')).then(r=>r.json())`);assert.equal(rows.count,1);
        assert.deepEqual(await student.evaluate(`Array.from(document.querySelector('#studentMemberMajor').options).slice(1).map(n=>n.value)`),expected);await student.screenshot('major-filter-student-390');
    });
    await test('software and network qualifications save and filter independently',async()=>{
        for(const program of expected.slice(1,5)){
            await student.navigate('/profile/1');await press(student,'[data-profile-basic]');await visibleModal(student,'portfolioBasic');await student.fill('#portfolioMajor',program);await press(student,'#portfolioBasic button[type="submit"]');
            await student.until(`document.readyState==='complete' && !document.querySelector('#portfolioBasic.show') && document.querySelector('.portfolio-meta')?.textContent.includes(${JSON.stringify(program)})`);
            const profile=await student.evaluate(`fetch('/api/profile/1').then(r=>r.json())`);assert.equal(profile.major,program);
            const response=await student.evaluate(`fetch('/api/students/directory?major='+encodeURIComponent(${JSON.stringify(program)})).then(r=>r.json())`);assert.ok(response.html.includes('QA student 1'));
            const opposite=program.startsWith('Cử nhân ')?program.replace('Cử nhân ','Kỹ sư '):program.replace('Kỹ sư ','Cử nhân ');
            const other=await student.evaluate(`fetch('/api/students/directory?major='+encodeURIComponent(${JSON.stringify(opposite)})).then(r=>r.json())`);assert.equal(other.html.includes('QA student 1'),false);
        }
        await student.navigate('/student/members');await student.fill('#studentMemberMajor','Kỹ sư Mạng và an toàn hệ thống');await student.until(`document.querySelector('#studentMembersContainer').textContent.includes('QA student 1')`);
    });
    await test('faculty directory and editor use the same complete catalog',async()=>{
        await viewport(faculty,1440);await faculty.navigate('/faculty/students');assert.deepEqual(await faculty.evaluate(`Array.from(document.querySelector('#facultyStudentMajor').options).slice(1).map(n=>n.value)`),expected);
        await faculty.fill('#facultyStudentMajor','Kỹ sư Mạng và an toàn hệ thống');await faculty.until(`document.querySelectorAll('.student-directory-card').length===1`);assert.equal(await faculty.evaluate(`document.querySelector('.student-directory-card').dataset.studentId`),'1');
        await press(faculty,'.student-directory-card [data-bs-toggle="dropdown"]');await press(faculty,'[data-student-action="edit"]');await visibleModal(faculty,'modalEditStudent');await faculty.until(`document.querySelector('#editStudentId').value==='1' && !document.querySelector('#saveStudent').disabled`);
        assert.equal(await faculty.evaluate(`document.querySelector('#editStudentMajor').value`),'Kỹ sư Mạng và an toàn hệ thống');assert.deepEqual(await faculty.evaluate(`Array.from(document.querySelector('#editStudentMajor').options).slice(1).map(n=>n.value)`),expected);
        await faculty.screenshot('major-editor-faculty-1440');await closeModal(faculty,'modalEditStudent');
    });
    await test('new profile and filter controls have no horizontal overflow',async()=>{
        for(const page of [faculty,student]){await viewport(page,390);assert.ok(await page.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));}
    });
    await test('no runtime exceptions or unexpected HTTP errors',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.stack});console.log(error.stack);}
finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'major-catalog-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
