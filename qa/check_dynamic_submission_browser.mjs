// Real Chrome interactions against the dedicated synthetic QA server.
// Start owned QA services with: .venv/Scripts/python.exe qa/run_dynamic_submission_browser.py
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const QA=path.dirname(fileURLToPath(import.meta.url));
const BASE='http://127.0.0.1:5058';
const RESULTS=[];
const ERRORS=[];
const NETWORK_ERRORS=[];
const FAILED_RESOURCES=[];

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

const version=await fetch('http://127.0.0.1:9228/json/version').then(response=>response.json());
const browser=await CDP.connect(version.webSocketDebuggerUrl);
const contexts=[];
async function newPage(uid){
    const context=await browser.call('Target.createBrowserContext');contexts.push(context.browserContextId);
    const target=await browser.call('Target.createTarget',{url:'about:blank',browserContextId:context.browserContextId});
    const page=await CDP.connect('ws://127.0.0.1:9228/devtools/page/'+target.targetId);
    page.label='QA '+uid;
    page.listeners.push(message=>{if(message.method==='Network.loadingFailed')FAILED_RESOURCES.push(message.params);});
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

async function viewport(page,width){
    await page.call('Page.bringToFront');await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<576});
    await page.call('Emulation.setTouchEmulationEnabled',{enabled:width<576});await page.evaluate('new Promise(resolve=>setTimeout(resolve,350))');
}
async function openSchedule(page,kind='meeting'){
    await page.evaluate(`void ResearchSchedule.open({kind:${JSON.stringify(kind)}})`);await visibleModal(page,'modalScheduleMeeting');
    await page.until(`!document.getElementById('meetingTopicId').disabled || document.querySelector('[data-schedule-topics-status]').textContent.includes('chưa có')`);
}
const future=days=>{const d=new Date();d.setDate(d.getDate()+days);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};
async function meetingFields(page,title,date,start='10:00',end='11:00'){
    await page.fill('#meetingTitle',title);await page.fill('#meetingDate',date);await page.fill('#meetingStartTime',start);await page.fill('#meetingEndTime',end);
}
try {
    const student=await newPage(1),faculty=await newPage(20),unassigned=await newPage(3);
    await test('only two faculty-opened campaigns are tabs, including repeated report types',async()=>{
        await student.navigate('/student/submit');await viewport(student,1440);
        await student.until(`getSelectedReportRound()?.id===102 && !document.getElementById('btn-submit-report').disabled`);
        assert.deepEqual(await student.evaluate(`[...document.querySelectorAll('#submission-type-tabs [role=tab]')].map(node=>node.textContent)`),['Bổ sung dữ liệu khảo sát & mã nguồn — vòng hai','Thu sản phẩm nghiên cứu — vòng một']);
        assert.equal(await student.evaluate(`!!document.querySelector('[id^="tab-btn-"]')`),false);
        assert.equal(await student.evaluate(`document.querySelector('#submission-type-title').textContent`),'Nộp hồ sơ: Bổ sung dữ liệu khảo sát & mã nguồn — vòng hai');
        assert.equal(await student.evaluate(`document.getElementById('submission-round-select').hidden`),true);
        await student.screenshot('dynamic-submission-tabs-1440');
    });
    await test('hover and keyboard focus keep active and inactive campaign labels readable',async()=>{
        const selected=await student.evaluate('getSelectedReportRound().id');
        for(const id of [101,102]){
            const point=await student.evaluate(`(()=>{const button=document.getElementById('tab-round-${id}');button.scrollIntoView({block:'center'});const box=button.getBoundingClientRect();return {x:box.x+box.width/2,y:box.y+box.height/2,title:button.textContent,width:box.width,height:box.height};})()`);
            await student.call('Input.dispatchMouseEvent',{type:'mouseMoved',x:point.x,y:point.y});
            await student.until(`document.getElementById('tab-round-${id}').matches(':hover')`);
            await student.evaluate('new Promise(resolve=>setTimeout(resolve,200))');
            const state=await student.evaluate(`(()=>{const button=document.getElementById('tab-round-${id}'),style=getComputedStyle(button),box=button.getBoundingClientRect();const rgb=value=>(value.match(/[\\d.]+/g)||[]).slice(0,3).map(Number);const lum=color=>rgb(color).map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);const a=lum(style.color),b=lum(style.backgroundColor);return {contrast:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),text:button.textContent,visibility:style.visibility,opacity:style.opacity,width:box.width,height:box.height,icon:getComputedStyle(button.querySelector('i')).visibility};})()`);
            assert.ok(state.contrast>=4.5,JSON.stringify(state));assert.equal(state.text,point.title);assert.equal(state.visibility,'visible');assert.equal(state.opacity,'1');assert.equal(state.icon,'visible');assert.equal(state.width,point.width);assert.equal(state.height,point.height);
        }
        assert.equal(await student.evaluate('getSelectedReportRound().id'),selected);
        await student.evaluate(`document.getElementById('tab-round-101').focus()`);
        await student.call('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
        await student.call('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
        assert.ok(await student.evaluate(`document.activeElement.matches(':focus-visible')`));
        await student.screenshot('dynamic-submission-hover-readable-1440');
    });
    await test('same-type campaigns and closed-campaign history remain separate',async()=>{
        await student.until(`document.querySelector('#submission-history-list').textContent.includes('History-102.pdf')`);
        assert.equal(await student.evaluate(`document.querySelector('#submission-history-list').textContent.includes('History-101.pdf')`),false);
        await student.click('#tab-round-101');await student.until(`document.querySelector('#submission-history-list').textContent.includes('History-101.pdf')`);
        assert.equal(await student.evaluate(`document.querySelector('#submission-history-list').textContent.includes('History-102.pdf')`),false);
        await student.fill('#submission-history-round','105');await student.until(`document.querySelector('#submission-history-list').textContent.includes('History-105.pdf')`);
        assert.equal(await student.evaluate(`getSelectedReportRound().id`),101);
        await student.fill('#submission-history-round','all');await student.until(`document.querySelector('#submission-history-list').textContent.includes('History-106.pdf')`);
        assert.ok(await student.evaluate(`document.querySelector('#submission-history-list').textContent.includes('History-101.pdf') && document.querySelector('#submission-history-list').textContent.includes('History-102.pdf')`));
    });
    await test('switching and refreshing tabs preserve separate file and text drafts',async()=>{
        await student.click('#tab-round-101');
        await student.attach('#submission-file-input',path.join(QA,'dynamic-submission-report.pdf'));await student.attach('#round-file-data',path.join(QA,'dynamic-submission-data.txt'));
        await student.evaluate(`document.getElementById('submissionNotesEditor').innerHTML='<p><b>Bản nháp đợt một</b></p>';syncSubmissionNotesFromEditor();`);
        await student.fill('#submission-external-link','https://example.invalid/round-one');
        await student.click('#tab-round-102');
        assert.equal(await student.evaluate('selectedSubmissionFile'),null);
        assert.equal(await student.evaluate(`document.getElementById('submission-notes').value`),'');
        assert.equal(await student.evaluate(`document.getElementById('submission-external-link').value`),'');
        await student.click('#tab-round-101');
        assert.equal(await student.evaluate('selectedSubmissionFile.name'),'dynamic-submission-report.pdf');
        assert.equal(await student.evaluate(`document.getElementById('round-file-data').files[0].name`),'dynamic-submission-data.txt');
        assert.ok(await student.evaluate(`document.getElementById('submission-notes').value.includes('Bản nháp đợt một')`));
        await student.evaluate('loadStudentReportRounds()');
        assert.equal(await student.evaluate(`document.getElementById('round-file-data').files[0].name`),'dynamic-submission-data.txt');
        assert.equal(await student.evaluate(`document.getElementById('submission-external-link').value`),'https://example.invalid/round-one');
    });
    await test('confirmation names the campaign and upload uses its exact id',async()=>{
        await student.click('#btn-submit-report');await student.until('Swal.isVisible()');
        assert.ok(await student.evaluate(`Swal.getHtmlContainer().textContent.includes('Thu sản phẩm nghiên cứu — vòng một')`));
        await student.click('.swal2-confirm');await student.until(`Swal.getTitle()?.textContent.includes('Nộp thành công')`);await student.click('.swal2-confirm');
        await student.until(`document.getElementById('submission-history-list').textContent.includes('dynamic-submission-report.pdf')`);
        const scope=await student.evaluate(`Promise.all([101,102].map(id=>fetch('/api/submissions/topic/1?round_id='+id+'&page=1').then(r=>r.json()).then(data=>data.total)))`);
        assert.deepEqual(scope,[2,1]);
    });
    await test('a closed deep link opens its history without a fake submission tab',async()=>{
        await student.navigate('/student/submit?round_id=105');
        await student.until(`document.getElementById('submission-history-round').value==='105' && document.getElementById('submission-history-list').textContent.includes('History-105.pdf')`);
        assert.equal(await student.evaluate(`document.getElementById('submission-round-compose').hidden`),true);
        assert.equal(await student.evaluate(`document.querySelector('#tab-round-105')`),null);
        await student.click('#tab-round-101');await student.until(`getSelectedReportRound()?.id===101 && !document.getElementById('submission-round-compose').hidden`);
    });
    await test('new and renamed campaigns reflect faculty names on refresh',async()=>{
        const fresh=await faculty.evaluate(`(async()=>{const now=Date.now()+7*3600000;const payload={name:'Khoa mở đợt kiểm tra bổ sung riêng',batch_id:1,report_type:'other',description:'Thông báo triển khai mới',content_requirements:'Sản phẩm ứng dụng của nhóm',contact:'qa@example.invalid',opens_at:new Date(now-3600000).toISOString().slice(0,16),deadline:new Date(now+5*86400000).toISOString().slice(0,16),topic_ids:[1]};const response=await fetch('/api/submission-rounds',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const data=await response.json();if(!response.ok)throw Error(data.error);const published=await fetch('/api/submission-rounds/'+data.round.id+'/publish',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});if(!published.ok)throw Error((await published.json()).error);return data.round.id;})()`);
        await student.evaluate('loadStudentReportRounds()');await student.until(`document.getElementById('tab-round-${fresh}')?.textContent.includes('Khoa mở đợt kiểm tra bổ sung riêng')`);
        const renamed=await faculty.evaluate(`fetch('/api/submission-rounds/102',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'Tên đợt thay đổi từ Khoa',reason:'Cập nhật tên gọi triển khai đợt.'})}).then(async r=>({status:r.status,data:await r.json()}))`);
        assert.equal(renamed.status,200,JSON.stringify(renamed.data));
        await student.evaluate('loadStudentReportRounds()');assert.equal(await student.evaluate(`document.getElementById('tab-round-102').textContent`),'Tên đợt thay đổi từ Khoa');
        await student.navigate('/student/submit?round_id='+fresh);await student.until(`getSelectedReportRound()?.id===${fresh}`);
        assert.equal(await student.evaluate(`document.querySelector('#submission-type-tabs [aria-selected=true]').id`),'tab-round-'+fresh);
        await student.evaluate(`document.getElementById('tab-round-${fresh}').focus()`);await student.call('Input.dispatchKeyEvent',{type:'keyDown',key:'End',code:'End'});await student.call('Input.dispatchKeyEvent',{type:'keyUp',key:'End',code:'End'});
        assert.equal(await student.evaluate('getSelectedReportRound().id'),101);
    });
    await test('no assigned campaign means no default tabs; errors keep submission closed and can retry',async()=>{
        await unassigned.navigate('/student/submit');await unassigned.until(`document.getElementById('submission-round-empty').textContent.includes('Khoa chưa mở')`);
        assert.equal(await unassigned.evaluate(`document.querySelectorAll('#submission-type-tabs button').length`),0);
        assert.equal(await unassigned.evaluate(`document.getElementById('btn-submit-report').disabled && document.getElementById('submission-round-compose').hidden`),true);
        await student.evaluate(`window.qaOriginalFetch=window.fetch;window.fetch=(url,options)=>String(url).includes('/api/submission-rounds?')?Promise.resolve(new Response(JSON.stringify({error:'The requested URL was not found on the server.'}),{status:404,headers:{'Content-Type':'application/json'}})):window.qaOriginalFetch(url,options);loadStudentReportRounds();`);
        await student.until(`document.querySelector('#submission-round-empty button')`);
        assert.equal(await student.evaluate(`document.querySelector('#submission-round-empty').textContent.includes('The requested URL')`),false);
        assert.equal(await student.evaluate(`document.querySelectorAll('#submission-type-tabs button').length`),0);
        assert.equal(await student.evaluate(`document.getElementById('btn-submit-report').disabled`),true);
        await student.evaluate('window.fetch=window.qaOriginalFetch');await student.click('#submission-round-empty button');await student.until('getSelectedReportRound() && !document.getElementById("btn-submit-report").disabled');
    });
    await test('campaign tabs fit phone and desktop with complete names',async()=>{
        for(const width of [390,1440]){
            await viewport(student,width);assert.equal(await student.evaluate('document.documentElement.scrollWidth<=innerWidth'),true);
            assert.ok(await student.evaluate(`getComputedStyle(document.querySelector('#submission-type-tabs button')).whiteSpace!=='nowrap'`));
            await student.screenshot('dynamic-submission-tabs-'+width);
        }
    });
    await test('no runtime exceptions or unexpected HTTP errors',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
}catch(error){RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.stack});console.log(error.stack);}
finally{
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'dynamic-submission-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
