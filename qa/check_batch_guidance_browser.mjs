// Real Chrome interactions against the dedicated synthetic QA server.
// Run with: node --experimental-websocket qa/check_batch_guidance_browser.mjs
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
async function openCreate(page){await press(page,'[data-bs-target="#modalCreateBatch"]');await visibleModal(page,'modalCreateBatch');}
async function closePopup(page){await press(page,'.swal2-confirm');await page.until(`!document.querySelector('.swal2-popup')`);}
async function batchFields(page,prefix,name,offset=1){
    const year=new Date().getFullYear()+offset;
    await page.fill('#'+prefix+'BatchName',name);await page.fill('#'+prefix+'BatchYear',year+'-'+(year+1));
    const start='01/09/'+year,end='31/08/'+(year+1);
    await page.fill('#'+prefix+'BatchStartDisplay',start);await page.fill('#'+prefix+'BatchEndDisplay',end);
}
try{
    const faculty=await newPage(20);await viewport(faculty,1440);await faculty.navigate('/faculty/batches');
    await test('large DOCX bypasses the batch body and HTTP 413 is shown inline',async()=>{
        await openCreate(faculty);await batchFields(faculty,'create','QA Large Guidance Browser');await faculty.attach('#createBatchDoc',path.join(QA,'batch-guidance-large.docx'));
        await faculty.evaluate(`window.qaActualFetch=window.fetch;window.qaUploadCalls=[];window.qaFailOnce=true;window.fetch=async(url,options={})=>{const name=String(url);if(name.includes('guidance-uploads'))window.qaUploadCalls.push({url:name,method:options.method});if(name==='/api/batches' && options.method==='POST'){window.qaBatchBody=Array.from(options.body.entries()).map(([key,value])=>({key,size:typeof value==='string'?value.length:value.size}));if(window.qaFailOnce){window.qaFailOnce=false;return new Response('Request Entity Too Large',{status:413,headers:{'Content-Type':'text/plain'}});}}return window.qaActualFetch(url,options);};`);
        await press(faculty,'[data-batch-submit="Lưu & Ban hành"]');await faculty.until(`document.querySelector('#createBatchUploadStatus').textContent.includes('giới hạn tiếp nhận') && !BatchGuidance.isBusy('create')`);
        assert.equal(await faculty.evaluate(`document.querySelector('#createBatchName').value`),'QA Large Guidance Browser');
        assert.ok(await faculty.evaluate(`document.querySelector('#createBatchDoc').files[0].size>5*1024*1024`));
        const body=await faculty.evaluate('window.qaBatchBody');assert.ok(body.some(row=>row.key==='guidance_uploads'));assert.equal(body.some(row=>row.key==='guidance_doc'),false);assert.ok(body.reduce((sum,row)=>sum+row.size,0)<4096);
        assert.equal(await faculty.evaluate(`!!document.querySelector('.swal2-popup')`),false);await faculty.screenshot('batch-guidance-413-inline-1440');
        await viewport(faculty,390);await faculty.screenshot('batch-guidance-413-inline-390');
    });
    await test('retry reuses the uploaded file and blocks duplicate submission',async()=>{
        const calls=await faculty.evaluate(`window.qaUploadCalls.length`);
        await faculty.evaluate(`window.fetch=async(url,options={})=>{if(String(url)==='/api/batches' && options.method==='POST'){await new Promise(resolve=>setTimeout(resolve,500));}return window.qaActualFetch(url,options);};void submitCreateBatch();void submitCreateBatch();`);
        await faculty.until(`BatchGuidance.isBusy('create')`);assert.equal(await faculty.evaluate(`document.querySelector('[data-batch-submit="Lưu & Ban hành"]').disabled`),true);
        await faculty.until(`document.querySelector('.swal2-title')?.textContent==='Thành công'`);assert.equal(await faculty.evaluate(`window.qaUploadCalls.length`),calls);await closePopup(faculty);
        await faculty.until(`document.readyState==='complete' && document.body.textContent.includes('QA Large Guidance Browser')`);
        assert.equal(await faculty.evaluate(`Array.from(document.querySelectorAll('.btn-edit-batch')).filter(button=>button.dataset.name==='QA Large Guidance Browser').length`),1);
        const file=await faculty.evaluate(`document.querySelector('.btn-edit-batch[data-name="QA Large Guidance Browser"]').dataset.doc`);
        assert.ok(await faculty.evaluate(`document.body.textContent.includes('Tải tài liệu hướng dẫn')`));
    });
    await test('corrupt attachment keeps the edit form and existing batch unchanged',async()=>{
        await press(faculty,'.btn-edit-batch[data-name="QA Large Guidance Browser"]');await visibleModal(faculty,'modalEditBatch');assert.ok(await faculty.evaluate(`document.querySelector('#editBatchStartDisplay').value && document.querySelector('#editBatchEndDisplay').value`));await faculty.attach('#editBatchDoc',path.join(QA,'batch-guidance-invalid.docx'));
        await faculty.fill('#editBatchName','QA Name Should Not Persist');await press(faculty,'[data-batch-submit="Cập nhật"]');await faculty.until(`document.querySelector('#editBatchUploadStatus').textContent.includes('Nội dung tệp') && !BatchGuidance.isBusy('edit')`);
        assert.ok(await faculty.evaluate(`!!document.querySelector('#modalEditBatch.show')`));
        assert.equal(await faculty.evaluate(`document.querySelector('.btn-edit-batch[data-name="QA Large Guidance Browser"]').dataset.name`),'QA Large Guidance Browser');await faculty.screenshot('batch-guidance-corrupt-inline-390');
    });
    await test('edit retries with a valid large file and keeps the download readable',async()=>{
        await faculty.attach('#editBatchDoc',path.join(QA,'batch-guidance-large.docx'));await faculty.fill('#editBatchName','QA Edited Guidance Browser');await press(faculty,'[data-batch-submit="Cập nhật"]');
        await faculty.until(`document.querySelector('.swal2-title')?.textContent==='Thành công'`);await faculty.until(`document.readyState==='complete' && document.querySelector('.btn-edit-batch[data-name="QA Edited Guidance Browser"]')`);
        const response=await faculty.evaluate(`(async()=>{const button=document.querySelector('.btn-edit-batch[data-name="QA Edited Guidance Browser"]');const card=button.closest('[data-batch-card]');const link=card.querySelector('a[href*="uploads/batches/"]');const response=await fetch(link.href);return {status:response.status,size:(await response.arrayBuffer()).byteLength};})()`);assert.equal(response.status,200);assert.ok(response.size>5*1024*1024);
    });
    await test('oversized and unsupported files fail before any upload request',async()=>{
        await openCreate(faculty);await batchFields(faculty,'create','QA Invalid Guidance Browser');
        await faculty.evaluate(`const transfer=new DataTransfer();transfer.items.add(new File([new Uint8Array(26*1024*1024)],'too-large.docx',{type:'application/octet-stream'}));document.querySelector('#createBatchDoc').files=transfer.files;window.qaUploadAttempted=0;window.qaSavedFetch=window.fetch;window.fetch=(url,options)=>{if(String(url).includes('guidance-uploads'))window.qaUploadAttempted++;return window.qaSavedFetch(url,options);};`);
        await press(faculty,'[data-batch-submit="Lưu & Ban hành"]');await faculty.until(`document.querySelector('#createBatchUploadStatus').textContent.includes('25 MB')`);assert.equal(await faculty.evaluate('window.qaUploadAttempted'),0);
        await faculty.evaluate(`const unsupportedTransfer=new DataTransfer();unsupportedTransfer.items.add(new File(['bad'],'unsupported.exe'));document.querySelector('#createBatchDoc').files=unsupportedTransfer.files;`);await press(faculty,'[data-batch-submit="Lưu & Ban hành"]');await faculty.until(`document.querySelector('#createBatchUploadStatus').textContent.includes('Chỉ hỗ trợ')`);assert.equal(await faculty.evaluate('window.qaUploadAttempted'),0);
        await closeModal(faculty,'modalCreateBatch');
    });
    await test('batch creation still supports no attachment',async()=>{
        await openCreate(faculty);await batchFields(faculty,'create','QA Without Guidance Browser',2);await faculty.fill('#createBatchDoc','');
        await press(faculty,'[data-batch-submit="Lưu & Ban hành"]');await faculty.until(`document.querySelector('.swal2-title')?.textContent==='Thành công'`);await closePopup(faculty);await faculty.until(`document.readyState==='complete' && document.body.textContent.includes('QA Without Guidance Browser')`);
    });
    await test('no runtime exceptions or unexpected HTTP errors',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.stack});console.log(error.stack);}
finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'batch-guidance-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
