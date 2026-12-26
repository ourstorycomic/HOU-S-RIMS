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
    const student=await newPage(5),calendarStudent=await newPage(1),lecturer=await newPage(10),faculty=await newPage(20);
    await student.navigate('/student/register');
    await test('registration avoids loading the calendar library before opening its tab',async()=>{
        assert.ok(await student.evaluate(`!window.FullCalendar && !performance.getEntriesByType('resource').some(entry=>entry.name.includes('fullcalendar@'))`));
    });
    await test('mentor menu remains directly below the search at desktop, tablet and phone widths',async()=>{
        for(const width of [1558,1100,768,390]){
            await student.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<992});
            if(width<992)await student.until(`document.querySelector('.sidebar').getBoundingClientRect().right<=1`);
            await student.evaluate(`(()=>{const input=document.getElementById('regDirectMentorInput');input.scrollIntoView({block:'center'});input.focus();input.click();})()`);
            await student.until(`!document.getElementById('regMentorSuggestions').hidden`);
            const box=await student.evaluate(`(()=>{const root=document.getElementById('regMentorSearch').getBoundingClientRect(),menu=document.getElementById('regMentorSuggestions').getBoundingClientRect();return {left:menu.left-root.left,right:menu.right-root.right,top:menu.top-root.bottom,width:menu.width,height:menu.height,scroll:document.documentElement.scrollWidth,viewport:innerWidth};})()`);
            assert.ok(Math.abs(box.left)<2 && Math.abs(box.right)<2 && box.top>=0 && box.top<=6 && box.height<=282 && box.width>150 && box.scroll<=box.viewport+2,JSON.stringify({width,...box}));
            if(width===1558 || width===390)await student.screenshot('mentor-menu-'+width);
        }
    });
    await test('mentor search ignores accents and does not select a partial name automatically',async()=>{
        await student.evaluate(`window.regRankedMentors=[{mentor:{id:991,name:'ThS. Nguyễn Thùy Linh',email:'linh@example.test',bio:'Hệ thống thông tin'}},{mentor:{id:992,name:'TS. Lê Ngọc An',bio:'Trí tuệ nhân tạo'}}];`);
        await student.fill('#regDirectMentorInput','nguyen thuy');
        assert.equal(await student.evaluate(`document.querySelectorAll('#regMentorSuggestions [role=option]').length`),1);
        assert.ok(await student.evaluate(`!window.regSelectedMentor`));
        await student.evaluate(`document.getElementById('regDirectMentorInput').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true}));document.getElementById('regDirectMentorInput').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));`);
        assert.ok(await student.evaluate(`regSelectedMentor.id===991 && document.getElementById('regMentorSuggestions').hidden && document.getElementById('regDirectMentorInput').value==='ThS. Nguyễn Thùy Linh'`));
    });
    await test('no matches, escape and clicking outside close the menu; pointer selection uses the correct mentor',async()=>{
        await student.evaluate(`clearRegMentor();updateQuickMentorsByMajor('Công nghệ phần mềm');`);
        await student.fill('#regDirectMentorInput','no-such-mentor-xyz');assert.ok(await student.evaluate(`!!document.querySelector('#regMentorSuggestions [role=status]')`));
        await student.evaluate(`document.getElementById('regDirectMentorInput').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))`);
        assert.ok(await student.evaluate(`document.getElementById('regMentorSuggestions').hidden && document.getElementById('regDirectMentorInput').getAttribute('aria-expanded')==='false'`));
        await student.fill('#regDirectMentorInput','');
        const first=await student.evaluate(`Number(document.querySelector('#regMentorSuggestions [role=option]').dataset.mentorId)`);
        assert.ok(await student.evaluate(`document.querySelector('#regMentorSuggestions [role=option] small').textContent.toLowerCase().includes('web')`));
        await student.click('#regMentorSuggestions [role=option]');assert.equal(await student.evaluate('regSelectedMentor.id'),first);
        await student.evaluate(`document.getElementById('regDirectMentorInput').click();document.body.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));`);
        assert.ok(await student.evaluate(`document.getElementById('regMentorSuggestions').hidden`));
    });
    await test('long mentor results scroll internally and stay under the input after page scrolling',async()=>{
        await student.evaluate(`regRankedMentors=Array.from({length:30},(_,id)=>({mentor:{id:2000+id,name:'Giảng viên '+id,bio:'Công nghệ phần mềm'}}));document.getElementById('regDirectMentorInput').focus();document.getElementById('regDirectMentorInput').dispatchEvent(new Event('input',{bubbles:true}));`);
        await student.fill('#regDirectMentorInput','Giảng viên');
        assert.ok(await student.evaluate(`(()=>{const list=document.getElementById('regMentorSuggestions');list.scrollTop=300;return list.scrollHeight>list.clientHeight && list.scrollTop>200;})()`));
        await student.evaluate(`window.scrollBy(0,70)`);
        assert.ok(await student.evaluate(`Math.abs(document.getElementById('regMentorSuggestions').getBoundingClientRect().top-document.getElementById('regMentorSearch').getBoundingClientRect().bottom-4)<2`));
    });
    for(const [page,route,key] of [[calendarStudent,'/student/calendar','studentCalendarWidget'],[lecturer,'/lecturer/calendar','lecturerCalendar']]){
        await page.navigate(route);await page.until(`window.${key} && document.querySelector('.research-calendar .fc-dayGridMonth-view')`);
        await page.call('Emulation.setDeviceMetricsOverride',{width:1558,height:900,deviceScaleFactor:1,mobile:false});
        await test(route+' uses the shared month/week controls and scrollable notification panel',async()=>{
            if(key==='lecturerCalendar')await page.evaluate(`(()=>{const root=document.querySelector('.calendar-notifications-list');const list=document.createElement('ul');list.className='notice-cards';for(let i=0;i<8;i++){const li=document.createElement('li');li.innerHTML='<button class="notice-row"><strong class="notice-row-title">QA calendar notice '+i+'</strong><span class="notice-row-summary">Synthetic notification to verify independent scrolling</span></button>';list.append(li);}root.replaceChildren(list);})()`);
            assert.ok(await page.evaluate(`${key}.getOption('firstDay')===1 && ${key}.getOption('height')==='100%' && document.querySelector('.fc-timeGridWeek-button').textContent==='Tuần'`));
            const metrics=await page.evaluate(`(()=>{const list=document.querySelector('.calendar-notifications-list');list.scrollTop=100;return {height:list.clientHeight,scroll:list.scrollHeight,top:list.scrollTop,overflow:getComputedStyle(list).overflowY};})()`);
            assert.ok(metrics.height<=280 && metrics.scroll>metrics.height && metrics.top>0 && metrics.overflow==='auto',JSON.stringify(metrics));
            // Wheel over the list must scroll its contents without moving the calendar.
            await page.evaluate(`document.querySelector('.calendar-notifications-list').scrollTop=0`);
            await page.evaluate(`document.querySelector('.calendar-notifications-list').scrollIntoView({block:'nearest'})`);
            const box=await page.evaluate(`(()=>{const b=document.querySelector('.calendar-notifications-list').getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+80};})()`);
            await page.call('Input.dispatchMouseEvent',{type:'mouseWheel',x:box.x,y:box.y,deltaY:160,deltaX:0});
            await page.until(`document.querySelector('.calendar-notifications-list').scrollTop>0`);
            await page.click('.fc-timeGridWeek-button');await page.until(`!!document.querySelector('.fc-timeGridWeek-view')`);
            await page.click('.fc-dayGridMonth-button');
        });
        await test(route+' calendar fits desktop and phone without horizontal overflow',async()=>{
            for(const width of [1558,1100,768,390]){
                await page.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<992});
                if(width<992)await page.until(`document.querySelector('.sidebar').getBoundingClientRect().right<=1`);
                await page.evaluate('fitCalendarPanels()');await page.until(`document.querySelector('.research-calendar').getBoundingClientRect().width>100`);
                assert.ok(await page.evaluate(`document.documentElement.scrollWidth<=innerWidth+2`));
                if(width===1558)assert.ok(await page.evaluate(`document.querySelector('.calendar-board').getBoundingClientRect().bottom<=innerHeight+2`));
                if(width===1558 || width===390)await page.screenshot(key+'-'+width);
            }
        });
    }
    await test('student event details and more-events list stay within one popup at a time',async()=>{
        await calendarStudent.call('Emulation.setDeviceMetricsOverride',{width:1558,height:900,deviceScaleFactor:1,mobile:false});
        await calendarStudent.evaluate(`(()=>{const day=formatCalDateStr(new Date());window.studentCalEvents=[1,2,3,4].map(id=>({id:'qa'+id,title:'QA event '+id,start:day+'T09:00:00',end:day+'T10:00:00',status:'pending'}));renderStudentCalendar();})()`);
        await calendarStudent.until(`!!document.querySelector('.fc-daygrid-more-link')`);await calendarStudent.click('.fc-daygrid-more-link');
        await calendarStudent.until(`Swal.getTitle()?.textContent.includes('Lịch ngày')`);assert.equal(await calendarStudent.evaluate(`Swal.getHtmlContainer().querySelectorAll('[data-event-id]').length`),4);
        await calendarStudent.click('[data-event-id="qa1"]');await visibleModal(calendarStudent,'modalStudentEventDetail');
        assert.ok(await calendarStudent.evaluate(`document.getElementById('modalStudentEventTitle').textContent==='QA event 1' && !Swal.isVisible() && document.querySelectorAll('.modal.show').length===1`));await closeModal(calendarStudent,'modalStudentEventDetail');
    });
    await faculty.navigate('/faculty/batches');
    await faculty.evaluate(`window.deleteCalls=0;window.qaFetch=fetch;window.fetch=async(url,options)=>{if(url==='/api/batches/1'&&options?.method==='DELETE')deleteCalls++;return qaFetch(url,options);}`);
    await test('opening deletion does not send DELETE; Cancel and Escape preserve data and restore controls',async()=>{
        await faculty.click('.btn-delete-batch[data-id="1"]');await faculty.until(`document.getElementById('batchDeleteDialog').open`);
        assert.ok(await faculty.evaluate(`deleteCalls===0 && document.activeElement.hasAttribute('data-batch-delete-cancel') && document.querySelector('[data-batch-delete-name]').textContent.includes('QA')`));
        await faculty.click('[data-batch-delete-cancel]');await faculty.until(`!document.getElementById('batchDeleteDialog').open && !document.querySelector('.btn-delete-batch').disabled`);
        await faculty.click('.btn-delete-batch[data-id="1"]');await faculty.call('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await faculty.call('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
        assert.equal(await faculty.evaluate('deleteCalls'),0);if(await faculty.evaluate(`document.getElementById('batchDeleteDialog').open`))await faculty.click('[data-batch-delete-cancel]');
    });
    await test('Enter keeps the default safe choice and background notifications cannot dismiss confirmation',async()=>{
        await faculty.click('.btn-delete-batch[data-id="1"]');await faculty.evaluate(`showToast('QA notification during confirmation');void syncNotificationsLive(true)`);
        assert.ok(await faculty.evaluate(`document.getElementById('batchDeleteDialog').open && deleteCalls===0`));
        await faculty.call('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});await faculty.call('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});
        assert.equal(await faculty.evaluate('deleteCalls'),0);
        if(await faculty.evaluate(`document.getElementById('batchDeleteDialog').open`))await faculty.click('[data-batch-delete-cancel]');
    });
    await test('failed deletion stays in its confirmation popup and allows cancellation',async()=>{
        await faculty.evaluate(`window.qaCountingFetch=fetch;window.fetch=(url,options)=>url==='/api/batches/1'&&options?.method==='DELETE'?Promise.resolve(new Response(JSON.stringify({error:'QA conflict'}),{status:409,headers:{'Content-Type':'application/json'}})):qaCountingFetch(url,options);`);
        await faculty.click('.btn-delete-batch[data-id="1"]');await faculty.click('[data-batch-delete-confirm]');
        await faculty.until(`!document.querySelector('[data-batch-delete-error]').hidden`);assert.ok(await faculty.evaluate(`document.getElementById('batchDeleteDialog').open && document.querySelector('[data-batch-delete-error]').textContent==='QA conflict' && !!document.querySelector('[data-batch-card="1"]')`));
        await faculty.click('[data-batch-delete-cancel]');await faculty.evaluate(`window.fetch=qaCountingFetch`);
    });
    await test('confirmation fits phone; only explicit confirmation sends one DELETE and removes the card',async()=>{
        await faculty.call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await faculty.evaluate(`window.savedSwal=window.Swal;window.Swal=undefined;void deleteBatch(1,'QA NCKH active');void deleteBatch(1,'QA NCKH active');`);
        assert.ok(await faculty.evaluate(`(()=>{const dialog=document.getElementById('batchDeleteDialog'),b=dialog.getBoundingClientRect();return dialog.open && b.width>200 && b.left>=0 && b.right<=innerWidth && b.bottom<=innerHeight && deleteCalls===0;})()`));await faculty.screenshot('batch-delete-confirm-phone');
        await faculty.click('[data-batch-delete-confirm]');await faculty.until(`!document.getElementById('batchDeleteDialog').open && !document.querySelector('[data-batch-card="1"]')`);
        assert.equal(await faculty.evaluate('deleteCalls'),1);
        assert.ok(await faculty.evaluate(`fetch('/api/batches').then(r=>r.json()).then(rows=>!rows.some(row=>row.id===1))`));
        await faculty.evaluate(`void(window.Swal=window.savedSwal)`);
    });
    await test('no runtime or unexpected HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
} catch(error) {
    RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.message});console.log(JSON.stringify(RESULTS.at(-1)));
} finally {
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'mentor-calendar-delete-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}
