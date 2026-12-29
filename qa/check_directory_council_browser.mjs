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
try{
    const faculty=await newPage(20);await viewport(faculty,1440);await faculty.navigate('/faculty/students');
    await test('student cards share the lecturer grid and stay paginated',async()=>{
        assert.equal(await faculty.evaluate(`document.querySelectorAll('.student-directory-card').length`),20);
        assert.equal(await faculty.evaluate(`document.querySelectorAll('#facultyStudentList table').length`),0);
        const widths=await faculty.evaluate(`(()=>{const cards=[...document.querySelectorAll('.student-directory-card')].slice(0,3).map(n=>n.getBoundingClientRect());return {ys:cards.map(n=>n.y),widths:cards.map(n=>n.width),scroll:document.documentElement.scrollWidth,screen:innerWidth};})()`);
        assert.equal(new Set(widths.ys).size,1);assert.ok(widths.widths.every(n=>n>250));assert.ok(widths.scroll<=widths.screen+1);
        await new Promise(resolve=>setTimeout(resolve,450));await faculty.screenshot('student-directory-1440');
        await press(faculty,'[data-student-page="2"]');await faculty.until(`!document.querySelector('#facultyStudentList[aria-busy]') && document.querySelector('#facultyStudentList').textContent.includes('Trang 2/2')`);
        assert.ok(await faculty.evaluate(`document.querySelectorAll('.student-directory-card').length<20`));
        await faculty.fill('#facultyStudentSearch','2410A08KS');await faculty.until(`document.querySelectorAll('.student-directory-card').length===1`);
        assert.equal(await faculty.evaluate(`document.querySelector('.student-directory-card').dataset.studentId`),'1');
    });
    await test('student edit loads complete fields and saves without losing the list',async()=>{
        await press(faculty,'.student-directory-card [data-bs-toggle="dropdown"]');await press(faculty,'[data-student-action="edit"]');await visibleModal(faculty,'modalEditStudent');
        await faculty.until(`document.querySelector('#editStudentId').value==='1' && !document.querySelector('#saveStudent').disabled`);
        assert.equal(await faculty.evaluate(`document.querySelector('#editStudentClass').value`),'2410A08KS');
        assert.equal(await faculty.evaluate(`document.querySelector('#editStudentCode').readOnly`),true);
        await faculty.screenshot('student-editor-1440');await viewport(faculty,390);await faculty.screenshot('student-editor-390');
        await faculty.fill('#editStudentPhone','0912345678');await faculty.fill('#editStudentHometown','QA Hanoi');
        await faculty.evaluate(`window.qaDirectoryDocument='same'`);await press(faculty,'#saveStudent');await faculty.until(`!document.querySelector('#modalEditStudent.show')`);
        await faculty.until(`document.querySelector('.student-directory-card').textContent.includes('0912345678')`);
        assert.equal(await faculty.evaluate(`window.qaDirectoryDocument`),'same');assert.equal(await faculty.evaluate(`document.querySelector('#facultyStudentSearch').value`),'2410A08KS');
        await faculty.screenshot('student-directory-390');
    });
    await test('delete confirms the selected student and protects business history',async()=>{
        await press(faculty,'.student-directory-card [data-bs-toggle="dropdown"]');await press(faculty,'[data-student-action="delete"]');await faculty.until(`document.querySelector('.swal2-popup')`);
        assert.ok(await faculty.evaluate(`document.querySelector('.swal2-html-container').textContent.includes('SV0001')`));await press(faculty,'.swal2-cancel');
        assert.ok(await faculty.evaluate(`!!document.querySelector('[data-student-id="1"]')`));
        await press(faculty,'.student-directory-card [data-bs-toggle="dropdown"]');await press(faculty,'[data-student-action="delete"]');await faculty.until(`document.querySelector('.swal2-popup')`);await press(faculty,'.swal2-confirm');
        await faculty.until(`document.querySelector('.swal2-html-container')?.textContent.includes('nghiệp vụ')`);await faculty.screenshot('student-delete-protected-390');await press(faculty,'.swal2-confirm');
    });
    await test('add student persists class major contact and opens the canonical profile',async()=>{
        await press(faculty,'#addStudent');await visibleModal(faculty,'modalEditStudent');
        for(const [suffix,value] of Object.entries({Code:'ITDIRECTORYBROWSER',Name:'QA Directory Browser',Email:'dir-browser@example.invalid',Class:'QAClass',Major:'Cử nhân Công nghệ phần mềm',Phone:'0987654321',Dob:'2004-01-01',Gender:'Nam',Gpa:'3.25',Password:'QaDirectoryBrowser-2026!'}))await faculty.fill('#editStudent'+suffix,value);
        await press(faculty,'#saveStudent');await faculty.until(`!document.querySelector('#modalEditStudent.show')`);
        await faculty.fill('#facultyStudentSearch','ITDIRECTORYBROWSER');await faculty.until(`document.querySelectorAll('.student-directory-card').length===1 && document.querySelector('.student-directory-card').textContent.includes('QAClass')`);
        const uid=await faculty.evaluate(`document.querySelector('.student-directory-card').dataset.studentId`);
        await press(faculty,'.student-directory-card .border-top a');await faculty.until(`location.pathname==='/profile/${uid}' && document.readyState==='complete'`);
        assert.ok(await faculty.evaluate(`document.body.textContent.includes('QA Directory Browser')`));await faculty.navigate('/faculty/students?q=ITDIRECTORYBROWSER');
        await press(faculty,'.student-directory-card [data-bs-toggle="dropdown"]');await press(faculty,'[data-student-action="delete"]');await faculty.until(`document.querySelector('.swal2-popup')`);await press(faculty,'.swal2-confirm');
        await faculty.until(`document.querySelector('#facultyStudentList').textContent.includes('Không có kết quả phù hợp')`);
    });
    await test('directory uses two columns on tablet and filters majors independently',async()=>{
        await viewport(faculty,1024);await faculty.navigate('/faculty/students');await faculty.fill('#facultyStudentMajor','Cử nhân Công nghệ phần mềm');await faculty.until(`document.querySelectorAll('.student-directory-card').length===20`);
        const geometry=await faculty.evaluate(`[...document.querySelectorAll('.student-directory-card')].slice(0,3).map(n=>({y:n.getBoundingClientRect().y,w:n.getBoundingClientRect().width}))`);assert.equal(geometry[0].y,geometry[1].y);assert.ok(geometry[2].y>geometry[1].y);
        assert.ok(await faculty.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));await faculty.screenshot('student-directory-1024');
    });
    await faculty.navigate('/faculty/council');await viewport(faculty,1440);
    await test('manual and automatic creation share one modal and common meeting fields',async()=>{
        assert.equal(await faculty.evaluate(`!!document.querySelector('#modalAutoGroup')`),false);
        await press(faculty,'[data-bs-target="#modalAddCouncil"]');await visibleModal(faculty,'modalAddCouncil');
        assert.equal(await faculty.evaluate(`document.querySelector('#councilManualPanel').hidden`),false);
        assert.equal(await faculty.evaluate(`document.querySelector('#councilCreationMode')`),null);
        await closeModal(faculty,'modalAddCouncil');
        await press(faculty,'#openAutoCouncil');await visibleModal(faculty,'modalAddCouncil');
        await faculty.fill('#councilDate',day(30));await faculty.fill('#councilTime','10:00');await faculty.fill('#councilLocation','QA Browser Room');
        assert.equal(await faculty.evaluate(`document.querySelector('#councilManualPanel').hidden`),true);
        await press(faculty,'#btnPreviewAutoGroup');await faculty.until(`!document.querySelector('#btnApplyAutoGroup').disabled`);
        assert.ok(await faculty.evaluate(`document.querySelector('#autoGroupResultContainer').textContent.includes('1 đề tài · 1 hội đồng')`));await faculty.screenshot('council-allocation-1440');
        const structure=await faculty.evaluate(`(()=>{const content=document.querySelector('#modalAddCouncil .modal-content');return {body:content.querySelector(':scope > .modal-body')!==null,footer:content.querySelector(':scope > .modal-footer')!==null};})()`);assert.deepEqual(structure,{body:true,footer:true});
        await viewport(faculty,390);await faculty.screenshot('council-allocation-390');assert.ok(await faculty.evaluate(`document.documentElement.scrollWidth<=innerWidth+1`));
    });
    await test('review is invalidated when the meeting changes and past time fails inline',async()=>{
        await faculty.fill('#councilTime','11:00');assert.equal(await faculty.evaluate(`document.querySelector('#btnApplyAutoGroup').disabled`),true);
        await faculty.fill('#councilDate','2000-01-01');await press(faculty,'#btnPreviewAutoGroup');await faculty.until(`document.querySelector('#autoGroupResultContainer').textContent.includes('tương lai')`);
        assert.equal(await faculty.evaluate(`document.querySelectorAll('.modal.show').length`),1);
        await faculty.fill('#councilDate',day(30));await press(faculty,'#btnPreviewAutoGroup');await faculty.until(`!document.querySelector('#btnApplyAutoGroup').disabled`);
        await press(faculty,'#btnApplyAutoGroup');await faculty.until(`document.querySelector('.swal2-popup')`);await press(faculty,'.swal2-cancel');await faculty.until(`!document.querySelector('.swal2-popup')`);
        assert.equal(await faculty.evaluate(`document.querySelector('#btnApplyAutoGroup').disabled`),false);await closeModal(faculty,'modalAddCouncil');
    });
    await test('editing an existing council keeps manual membership and resets on close',async()=>{
        await viewport(faculty,1440);await press(faculty,'[onclick*="editCouncil(1)"]');await visibleModal(faculty,'modalAddCouncil');
        await faculty.fill('#councilFieldFilter','Công nghệ phần mềm');
        assert.deepEqual(await faculty.evaluate(`[...document.querySelectorAll('.topic-item-card')].filter(c=>c.style.display!=='none').map(c=>c.dataset.field)`),['Công nghệ phần mềm']);
        await press(faculty,'#clearCouncilField');
        assert.ok(await faculty.evaluate(`document.querySelector('#cbTopic1').checked && document.querySelector('#cbTopic1').closest('.topic-item-card').style.display!=='none'`));
        assert.equal(await faculty.evaluate(`document.querySelector('#councilManualPanel').hidden`),false);
        assert.ok(await faculty.evaluate(`document.querySelector('#tags-president').textContent.trim().length>0`));await closeModal(faculty,'modalAddCouncil');
        await press(faculty,'[data-bs-target="#modalAddCouncil"]');await visibleModal(faculty,'modalAddCouncil');assert.equal(await faculty.evaluate(`document.querySelector('#councilFieldFilter').value`),'');assert.equal(await faculty.evaluate(`document.querySelector('#councilName').value`),'');
    });
    await test('confirmed allocation creates only the reviewed council and records common details',async()=>{
        await closeModal(faculty,'modalAddCouncil');
        await press(faculty,'#openAutoCouncil');await visibleModal(faculty,'modalAddCouncil');
        await faculty.fill('#councilDate',day(30));await faculty.fill('#councilTime','11:00');await faculty.fill('#councilLocation','QA Browser Room');await faculty.fill('#councilDecision','QA-BROWSER');await press(faculty,'#btnPreviewAutoGroup');await faculty.until(`!document.querySelector('#btnApplyAutoGroup').disabled`);
        await press(faculty,'#btnApplyAutoGroup');await faculty.until(`document.querySelector('.swal2-popup')`);await press(faculty,'.swal2-confirm');await faculty.until(`document.querySelector('.swal2-title')?.textContent==='Đã thành lập hội đồng'`);await press(faculty,'.swal2-confirm');
        await faculty.until(`document.readyState==='complete' && document.querySelector('[href="#councilCollapse2"]')`);assert.ok(await faculty.evaluate(`document.querySelector('#councilCollapse2').textContent.includes('QA-BROWSER') && document.querySelector('#councilCollapse2').textContent.includes('QA Browser Room')`));
    });
    await test('no runtime exceptions or unexpected HTTP errors',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.stack});console.log(error.stack);}
finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'directory-council-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
