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
    const student=await newPage(5),owner=await newPage(1),faculty=await newPage(20),lecturer=await newPage(11);
    await student.navigate('/student/mentors');
    await test('distinct lecturer cards load the selected identity with real projects',async()=>{
        await student.click('[onclick*="showStudentMentorDetail(10)"]');
        assert.equal(await student.evaluate("document.getElementById('detailMentorName').textContent"),'TS. Trương Tiến Tùng');
        assert.equal(await student.evaluate("document.getElementById('detailMentorProjectsContainer').children.length"),1);
        await student.click('#btnBackToMentorList');
        await student.click('[onclick*="showStudentMentorDetail(11)"]');
        assert.equal(await student.evaluate("document.getElementById('detailMentorName').textContent"),'ThS. Lê Thị Thanh Thủy');
        assert.equal(await student.evaluate("document.getElementById('detailMentorProjectsCount').textContent"),'0 đề tài đã duyệt');
        assert.ok(await student.evaluate("document.getElementById('detailMentorProjectsContainer').textContent.includes('Chưa có đề tài')"));
        await student.screenshot('mentor-detail-correct-empty');await student.click('#btnBackToMentorList');
    });
    await test('mentor search accepts names without accents',async()=>{
        await student.fill('#studentMentorSearch','Truong Tien Tung');
        assert.deepEqual(await student.evaluate("Array.from(document.querySelectorAll('.mentor-item:not(.d-none)')).map(node=>node.dataset.name)"),['TS. Trương Tiến Tùng']);
        await student.fill('#studentMentorSearch','');
    });
    await test('sidebar hover preserves one line and animated horizontal movement',async()=>{
        await student.call('Emulation.setDeviceMetricsOverride',{width:1558,height:900,deviceScaleFactor:1,mobile:false});
        await student.call('Page.bringToFront');
        const box=await student.evaluate(`(()=>{const link=document.querySelector('.sidebar [data-tab="s-mentors"]'),text=link.querySelector('.nav-label'),b=link.getBoundingClientRect();return {height:text.getBoundingClientRect().height,whiteSpace:getComputedStyle(text).whiteSpace,x:b.x+10,y:b.y+10};})()`);
        await student.call('Input.dispatchMouseEvent',{type:'mouseMoved',x:box.x,y:box.y});
        assert.ok(await student.evaluate(`matchMedia('(prefers-reduced-motion: reduce)').matches || getComputedStyle(document.querySelector('.sidebar [data-tab="s-mentors"]')).transitionDuration!=='0s'`));
        assert.equal(await student.evaluate(`document.querySelector('.sidebar [data-tab="s-mentors"] .nav-label').getBoundingClientRect().height`),box.height);
        assert.equal(box.whiteSpace,'nowrap');
    });
    await test('availability labels remain compact on desktop and phone',async()=>{
        for(const width of [1558,390]){
            await student.call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<992});
            assert.ok(await student.evaluate(`Array.from(document.querySelectorAll('.mentor-availability')).every(node=>node.getBoundingClientRect().height<25 && getComputedStyle(node).whiteSpace==='nowrap')`));
            assert.ok(await student.evaluate(`document.documentElement.scrollWidth<=innerWidth+2`));
            await student.screenshot('mentor-availability-'+width);
        }
    });
    await test('faculty student search filters exact IDs and empty results',async()=>{
        await faculty.navigate('/faculty/students');await faculty.fill('#facultyStudentSearch','SV0001');
        await faculty.until(`document.querySelectorAll('#facultyStudentList tbody tr').length===1 && document.getElementById('facultyStudentList').textContent.includes('SV0001')`);
        await faculty.fill('#facultyStudentSearch','zzzzzz');await faculty.until(`document.getElementById('facultyStudentList').textContent.includes('Không có kết quả phù hợp')`);
        await faculty.fill('#facultyStudentSearch','');await faculty.until(`document.querySelectorAll('#facultyStudentList tbody tr').length===20`);
    });
    await test('student import previews before creating and produces a credential download',async()=>{
        await faculty.click('[data-bs-target="#importStudentsModal"]');await visibleModal(faculty,'importStudentsModal');
        await faculty.attach('#studentImportFile',path.join(QA,'review-students.csv'));
        await faculty.click('#previewStudentImport');await faculty.until(`!document.getElementById('confirmStudentImport').disabled`);
        assert.ok(await faculty.evaluate(`document.getElementById('studentImportPreview').textContent.includes('QA Import Browser')`));
        await faculty.click('#confirmStudentImport');await faculty.until(`document.getElementById('studentImportFeedback').textContent.includes('Đã tạo 1')`);
        assert.ok(await faculty.evaluate(`document.getElementById('studentImportPreview').textContent.includes('Tải thông tin đăng nhập')`));
        await closeModal(faculty,'importStudentsModal');
    });
    await test('full lecturer portfolio retains selected teacher and sidebar context',async()=>{
        await student.navigate('/student/mentors');await student.click('[onclick*="showStudentMentorDetail(11)"]');
        assert.equal(await student.evaluate(`document.getElementById('detailMentorProfileLink').getAttribute('href')`),'/profile/11');
        await student.navigate('/profile/11');
        assert.equal(await student.evaluate(`document.querySelector('[data-profile-owner] h2').textContent`),'ThS. Lê Thị Thanh Thủy');
        assert.ok(await student.evaluate(`document.querySelector('.sidebar [data-tab="s-profile"]').classList.contains('active-student') && !document.querySelector('.sidebar [data-tab="s-explore"]').classList.contains('active-student')`));
    });
    await test('reassignment explicitly confirms both mentor change and official approval',async()=>{
        await faculty.navigate('/faculty/assignment');await faculty.click('[data-reassign="2"]');await visibleModal(faculty,'modalReassign');
        await faculty.until(`!!document.querySelector('input[name=asgMentor]')`);await faculty.click('input[name=asgMentor]');
        await faculty.click('#asgConfirm');await faculty.until(`!!document.querySelector('.swal2-confirm')`);
        assert.ok(await faculty.evaluate(`document.querySelector('.swal2-title').textContent.includes('phê duyệt') && document.querySelector('.swal2-html-container').textContent.includes('phê duyệt chính thức')`));
        assert.equal(await faculty.evaluate(`document.querySelector('.swal2-confirm').textContent`),'Chuyển & phê duyệt');
        await faculty.click('.swal2-cancel');await faculty.until(`!document.querySelector('.swal2-container')`);await closeModal(faculty,'modalReassign');
    });
    await test('faculty topic status editor loads batch and description then saves rejection reason',async()=>{
        await faculty.navigate('/faculty/topics');await faculty.click('[onclick^="openEditTopicModal(2,"]');await visibleModal(faculty,'modalEditTopic');
        assert.equal(await faculty.evaluate(`document.getElementById('editTopicBatch').value`),'1');
        assert.ok(await faculty.evaluate(`document.getElementById('editTopicDescDisplay').textContent.includes('QA topic description')`));
        await faculty.fill('#editTopicStatus','rejected');await faculty.fill('#editTopicReason','QA report regression rejection');
        await faculty.click('[onclick="submitEditTopic()"]');await faculty.until(`document.querySelector('.swal2-title')?.textContent==='Thành công'`);
        await faculty.until(`document.readyState==='complete' && !document.querySelector('.swal2-container')`);
    });
    await test('portfolio edits reload issuer links and existing attachments',async()=>{
        await owner.navigate('/student/profile');
        // Use the existing synthetic local PDF, never an external account or real file.
        const bytes=await fs.readFile(path.join(QA,'browser-report.pdf'));
        await owner.evaluate(`(async()=>{const form=new FormData();form.append('name','QA Browser certificate');form.append('issuer','QA Browser Issuer');form.append('source_urls','https://example.edu/browser');const bytes=Uint8Array.from(atob(${JSON.stringify(bytes.toString('base64'))}),c=>c.charCodeAt(0));form.append('files',new Blob([bytes],{type:'application/pdf'}),'proof.pdf');const response=await fetch('/api/profile/achievements',{method:'POST',body:form});window.qaPortfolioItem=await response.json();if(!response.ok)throw Error('QA fixture failed');})()`);
        await owner.navigate('/student/profile');await owner.click('[data-profile-edit="achievement"]');await visibleModal(owner,'portfolioEditor');
        assert.equal(await owner.evaluate(`document.querySelector('[name=issuer]').value`),'QA Browser Issuer');
        assert.equal(await owner.evaluate(`document.getElementById('evidenceSource').value`),'https://example.edu/browser');
        assert.ok(await owner.evaluate(`document.querySelector('[data-existing-proof]').textContent.includes('proof.pdf')`));
        await closeModal(owner,'portfolioEditor');await owner.click('[data-evidence-detail]');await visibleModal(owner,'portfolioEvidenceDetail');
        assert.ok(await owner.evaluate(`document.querySelector('[data-evidence-body]').textContent.includes('QA Browser Issuer') && !document.querySelector('[data-evidence-body]').textContent.includes('Đề nghị xác minh')`));
        await closeModal(owner,'portfolioEvidenceDetail');
    });
    await test('saved rubric scores and comments reload after navigation',async()=>{
        await lecturer.navigate('/lecturer/council');
        assert.ok(await lecturer.evaluate(`document.body.textContent.includes('ĐÃ NỘP PHIẾU')`));
        await lecturer.click('[onclick^="openGradeModal("]');await visibleModal(lecturer,'modalGradeRubric');
        await lecturer.until(`document.querySelector('.rubric-score-input').value==='7.5'`);
        assert.equal(await lecturer.evaluate(`document.getElementById('gradeComments').value`),'QA saved council comment');
        assert.equal(await lecturer.evaluate(`document.getElementById('gradeTotalScoreDisplay').textContent`),'7.5');
        await closeModal(lecturer,'modalGradeRubric');
    });
    await test('chat details can close on a small desktop and search reports matches',async()=>{
        await owner.navigate('/student/chat');await owner.call('Emulation.setDeviceMetricsOverride',{width:1024,height:576,deviceScaleFactor:1,mobile:false});
        await owner.click('.chat-group-item');await owner.until(`!!document.querySelector('.chat-message-body')`);
        await owner.click('#chat-info-btn');await owner.until(`document.getElementById('chat-sidebar').classList.contains('active')`);
        assert.ok(await owner.evaluate(`(()=>{const b=document.querySelector('.chat-info-close').getBoundingClientRect();return b.left>=0&&b.right<=innerWidth&&b.top>=0&&b.bottom<=innerHeight;})()`));
        await owner.click('.chat-info-close');await owner.until(`!document.getElementById('chat-sidebar').classList.contains('active')`);
        await owner.click('#chat-search-btn');await owner.fill('#chat-search-input','zzzzzzz');
        assert.ok(await owner.evaluate(`document.querySelector('.chat-search-status').textContent.includes('Không có kết quả')`));
        await owner.fill('#chat-search-input','QA');assert.ok(await owner.evaluate(`!!document.querySelector('.chat-search-match')`));
        await owner.click('#chat-info-btn');await owner.call('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
        await owner.until(`!document.getElementById('chat-sidebar').classList.contains('active')`);
    });
    await test('switching private chats clears previous messages while loading',async()=>{
        await owner.evaluate(`window.qaSavedFetch=window.fetch;window.fetch=(url,options)=>String(url).includes('/api/chat/private/3/messages')?new Promise(resolve=>setTimeout(()=>qaSavedFetch(url,options).then(resolve),700)):qaSavedFetch(url,options);void startPrivateChat(3,'QA student 3');`);
        assert.ok(await owner.evaluate(`document.getElementById('chat-messages-container').textContent.includes('Đang tải cuộc trò chuyện')`));
        await owner.until(`!document.getElementById('chat-messages-container').textContent.includes('Đang tải cuộc trò chuyện')`);
        await owner.evaluate(`void(window.fetch=window.qaSavedFetch)`);
    });
    await test('analysis upload and cleaning reset old results without covering the page',async()=>{
        await owner.navigate('/analysis');await owner.attach('#datasetFile',path.join(QA,'review-analysis.csv'));
        const dialog=owner.listeners;
        // The upload confirmation is a native dialog; close it through CDP so no clean happens implicitly.
        await owner.until(`!!datasetId`);await owner.call('Page.handleJavaScriptDialog',{accept:false}).catch(()=>{});
        await owner.evaluate(`void(document.getElementById('autoAnalyze').checked=false)`);
        await owner.evaluate(`runStatistics('anova',['Nhom','Diem'])`);
        assert.ok(await owner.evaluate(`document.getElementById('plotArea').textContent.includes('một quan sát') && document.getElementById('plotArea').textContent.includes('C')`));
        await owner.evaluate(`drawPlot('line',['Diem','Diem2'])`);
        await owner.until(`!!document.querySelector('#plotArea img')`);
        await owner.call('Runtime.evaluate',{expression:`lastStatsData={qa:'old'};resetAnalysisResults();`,returnByValue:true});
        assert.ok(await owner.evaluate(`lastStatsData===null && !document.querySelector('#plotArea img')`));
    });
    await test('no runtime exceptions or unexpected local HTTP failures',async()=>{assert.deepEqual(ERRORS,[]);assert.deepEqual(NETWORK_ERRORS,[]);});
} catch(error) {RESULTS.push({name:'browser harness completed',status:'FAIL',error:error.message});console.log(JSON.stringify(RESULTS.at(-1)));}
finally {
    for(const context of contexts)await browser.call('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{});
    const summary={PASS:RESULTS.filter(row=>row.status==='PASS').length,FAIL:RESULTS.filter(row=>row.status==='FAIL').length};
    await fs.writeFile(path.join(QA,'reported-issues-browser-results.json'),JSON.stringify({summary,cases:RESULTS,exceptions:ERRORS,network_errors:NETWORK_ERRORS},null,2));
    console.log(JSON.stringify({summary}));await browser.call('Browser.close').catch(()=>{});process.exit(summary.FAIL?1:0);
}