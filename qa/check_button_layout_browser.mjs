// Real Chrome interactions against the dedicated synthetic QA server.
// Run against qa/serve_reported_review.py with Chrome's QA debugging port 9227.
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
    if(uid===5 && !baseline && !quick){
        for(const width of sizes){
            await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});
            await page.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});
            await test('login at '+width,()=>inspect(page,'/login',width));
        }
        await page.call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
        await page.call('Emulation.setTouchEmulationEnabled',{enabled:false});
    }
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
async function press(page,selector){
    await page.call('Page.bringToFront');
    const point=await page.evaluate(`(()=>{const node=document.querySelector(${JSON.stringify(selector)});if(!node)throw Error('Missing action');node.scrollIntoView({block:'center',behavior:'instant'});const box=node.getBoundingClientRect(),x=box.x+box.width/2,y=box.y+box.height/2;if(!node.contains(document.elementFromPoint(x,y)))throw Error('Action is covered by '+document.elementFromPoint(x,y)?.className);return {x,y};})()`);
    await page.call('Input.dispatchMouseEvent',{type:'mousePressed',button:'left',clickCount:1,...point});
    await page.call('Input.dispatchMouseEvent',{type:'mouseReleased',button:'left',clickCount:1,...point});
}

const baseline=process.argv.includes('--baseline'),quick=process.argv.includes('--quick');
const inventory=[];
const sizes=[1440,1024,390];
async function inspect(page,route,width){
    const metrics=await page.evaluate(`(()=>{
        const visible=node=>{const box=node.getBoundingClientRect(),style=getComputedStyle(node);return box.width>0&&box.height>0&&style.visibility!=='hidden'&&style.display!=='none';};
        const scope=document.querySelector('.swal2-popup') || document.querySelector('.modal.show') || document;
        const buttons=[...scope.querySelectorAll('.btn,.notice-button,.swal2-styled,.fc-button,.btn-export-report')].filter(visible).map(node=>{
            const box=node.getBoundingClientRect(),style=getComputedStyle(node),label=node.textContent.trim().replace(/\\s+/g,' ');
            const walker=document.createTreeWalker(node,NodeFilter.SHOW_TEXT);const lines=[];let child;
            while(child=walker.nextNode()){if(!child.textContent.trim())continue;const range=document.createRange();range.selectNodeContents(child);for(const rect of range.getClientRects()){const center=rect.y+rect.height/2;if(rect.width>1&&!lines.some(y=>Math.abs(center-y)<7))lines.push(center);}}
            const scrollable=!!node.closest('.table-responsive,.submission-history-scroll');
            const badgeOverflow=!!node.querySelector('.badge.position-absolute');
            return {label,id:node.id,classes:node.className,width:Math.round(box.width),height:Math.round(box.height),font:style.fontSize,lines:lines.length,clipped:!badgeOverflow && node.scrollWidth>node.clientWidth+2,offscreen:!scrollable && (box.left < -1 || box.right > innerWidth+1)};
        });
        return {overflow:document.documentElement.scrollWidth>innerWidth+1,buttons};
    })()`);
    const oversized=metrics.buttons.filter(button=>button.label && button.height>48);
    const wrapped=metrics.buttons.filter(button=>button.label.length<65 && button.lines>(button.classes.includes('faculty-report-button')?2:1));
    const offscreen=metrics.buttons.filter(button=>button.offscreen);
    const clipped=metrics.buttons.filter(button=>button.clipped);
    inventory.push({route,width,...metrics,oversized,wrapped,offscreen,clipped});
    if(!baseline){assert.deepEqual(oversized,[],'oversized buttons');assert.deepEqual(wrapped,[],'short button labels wrap');assert.deepEqual(clipped,[],'button content overflows');assert.deepEqual(offscreen,[],'buttons outside viewport');assert.equal(metrics.overflow,false,'page overflows horizontally');}
}

try {
    const student=await newPage(5),owner=await newPage(1),faculty=await newPage(20),lecturer=await newPage(11);
    const routes=(baseline || quick) ? [
        [faculty,'/faculty/council'],[lecturer,'/lecturer/council'],[student,'/student/register'],[student,'/student/mentors'],[owner,'/student/submit'],[owner,'/student/calendar']
    ] : [
        ...['dashboard','batches','report-rounds','topics','lecturers','students','council','rubric','stats','assignment'].map(route=>[faculty,'/faculty/'+route]),
        ...['dashboard','approve','progress','calendar','council','chat'].map(route=>[lecturer,'/lecturer/'+route]),
        ...['register','mentors','members','profile','templates'].map(route=>[student,'/student/'+route]),
        ...['group','register','submit','calendar','chat'].map(route=>[owner,'/student/'+route]),
        [student,'/analysis'],[student,'/repository'],[student,'/profile/11']
    ];
    for(const [page,route] of routes){
        await page.navigate(route);
        await page.until('!!document.querySelector(".main-content")');
        await page.evaluate('document.fonts.ready.then(()=>true)');
        for(const width of sizes){
            await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});
            await page.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});
            await page.evaluate('new Promise(resolve=>setTimeout(resolve,350))');
            await test(route+' at '+width,()=>inspect(page,route,width));
            if(['/faculty/council','/student/register','/lecturer/council'].includes(route))await page.screenshot('buttons-'+(baseline?'before-':'')+route.split('/').slice(1).join('-')+'-'+width);
        }
    }
    if(!baseline && !quick){
        await faculty.navigate('/faculty/council');
        for(const width of [1440,390]){
            await faculty.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});
            await faculty.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});
            await faculty.evaluate('new Promise(resolve=>setTimeout(resolve,350))');
            for(const [selector,id] of [
                ['[data-bs-target="#modalAddCouncil"]','modalAddCouncil'],
                ['button[onclick^="openUploadMinutesModal("]','modalUploadMinutes'],
                ['button[onclick^="openUploadDecisionModal("]','modalUploadDecision'],
                ['button[onclick^="openUpdateTopicResultModal("]','modalTopicResult']
            ]){
                await test(id+' clickable and compact at '+width,async()=>{
                    await press(faculty,selector);await visibleModal(faculty,id);
                    await inspect(faculty,id,width);
                    await faculty.screenshot('buttons-'+id+'-'+width);
                    await closeModal(faculty,id);
                });
                await faculty.evaluate('document.querySelectorAll(".modal.show").forEach(node=>bootstrap.Modal.getInstance(node)?.hide())');
                await faculty.until('!document.querySelector(".modal.show,.modal-backdrop")');
            }
        }
        await test('compact minutes upload completes through the visible button',async()=>{
            await press(faculty,'button[onclick^="openUploadMinutesModal("]');await visibleModal(faculty,'modalUploadMinutes');
            await faculty.attach('#minutesFileInput',path.join(QA,'browser-report.pdf'));await press(faculty,'#btnDoUploadMinutes');
            await faculty.until(`document.querySelector('.swal2-title')?.textContent==='Thành công'`);
            await inspect(faculty,'minutes upload confirmation',390);await press(faculty,'.swal2-confirm');
            await faculty.until(`document.readyState==='complete' && !document.querySelector('.modal.show,.swal2-popup') && document.querySelector('.council-file-caption')?.textContent.includes('Đã nộp')`);
            await inspect(faculty,'council with uploaded minutes',390);
        });
        await test('compact decision upload completes and file actions remain accessible',async()=>{
            await press(faculty,'button[onclick^="openUploadDecisionModal("]');await visibleModal(faculty,'modalUploadDecision');
            await faculty.attach('#decisionFileInput',path.join(QA,'browser-report.pdf'));await press(faculty,'#btnSubmitDecision');
            await faculty.until(`document.readyState==='complete' && !document.querySelector('.modal.show,.swal2-popup') && !!document.querySelector('.council-file-actions a')`);
            await inspect(faculty,'council with uploaded decision',390);await faculty.screenshot('buttons-uploaded-files-390');
        });
        for(const width of [1440,390]){
            await lecturer.navigate('/lecturer/council');
            await lecturer.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});
            await lecturer.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});
            await lecturer.evaluate('new Promise(resolve=>setTimeout(resolve,350))');
            await test('grading actions at '+width,async()=>{
                await press(lecturer,'button[onclick^="openGradeModal("]');await visibleModal(lecturer,'modalGradeRubric');
                await lecturer.until(`!document.getElementById('btnSubmitGrade').disabled`);
                await inspect(lecturer,'grade rubric',width);await lecturer.screenshot('buttons-grading-'+width);await closeModal(lecturer,'modalGradeRubric');
            });
            await owner.navigate('/student/calendar');
            await owner.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});
            await owner.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});
            await owner.evaluate('new Promise(resolve=>setTimeout(resolve,350))');
            await test('mailbox and delete confirmation actions at '+width,async()=>{
                await owner.evaluate('void Communications.showAll()');await owner.until(`!!document.getElementById('noticeInboxRows')`);
                await inspect(owner,'notification mailbox',width);
                await owner.until(`!document.querySelector('[data-notice-clear]').disabled`);
                await press(owner,'[data-notice-clear]');await owner.until(`document.querySelector('.notice-delete-confirm')?.open`);
                await inspect(owner,'notification delete confirmation',width);
                await press(owner,'.notice-delete-confirm .notice-button');
                await owner.until(`!document.querySelector('.notice-delete-confirm')?.open`);
                await owner.evaluate('Swal.close()');
            });
        }
        await test('no runtime exceptions or unexpected HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
    }
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.message});console.log(error.stack);}
finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'button-layout'+(baseline?'-baseline':'')+'-results.json'),JSON.stringify({summary,cases:RESULTS,inventory,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary,problemViews:inventory.filter(row=>row.oversized.length || row.wrapped.length || row.offscreen.length || row.overflow).map(row=>({route:row.route,width:row.width}))}));
    await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
