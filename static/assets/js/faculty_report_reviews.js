// One round per review form; the newest unreviewed versions and prior decisions are separate.
(() => {
    const modal=document.getElementById('facultyReportReviewModal');
    if(!modal)return;
    const $=id=>document.getElementById(id);
    const esc=value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
    const rich=value=>uiRichText(value||'');
    const format=value=>{if(!value)return 'Chưa ghi nhận thời gian';const [day,time='']=value.split('T'),[year,month,date]=day.split('-');return `${date}/${month}/${year} ${time.slice(0,5)}`;};
    const stateLabels={open:'Đang nhận',closed:'Hết hạn nhận',upcoming:'Chưa mở nhận',scheduled:'Chưa công bố',cancelled:'Đã hủy',archived:'Đã lưu trữ',deleted:'Đã xóa · chỉ tra cứu',legacy:'Hồ sơ trước triển khai'};
    const waitLabels={not_submitted:'Chưa nộp báo cáo',awaiting_mentor:'Bản mới đang chờ GVHD duyệt',awaiting_resubmission:'Chờ nhóm chỉnh sửa và nộp lại',closed:'Đợt đã khóa xử lý'};
    let state={}, data=null, editor=null, activeId=null, sequence=0, saving=false, timer;
    const drafts=new Map();
    function message(text='',kind='info') {
        const box=$('faculty-review-message');box.textContent=text;
        box.className=`alert alert-${kind} py-2${text?'':' d-none'}`;
    }
    async function api(path) {
        const response=await fetch('/api/submission-rounds/'+path);
        const result=await response.json().catch(()=>({}));
        if(!response.ok)throw new Error(result.error||result.message||'Không tải được hồ sơ duyệt.');
        return result;
    }
    function parameters() {
        const params=new URLSearchParams();
        if(state.topicId)params.set('topic_id',state.topicId);
        return params;
    }
    function saveDraft() {
        if(!activeId || !editor)return;
        drafts.set(activeId,{html:editor.innerHTML,decision:$('faculty-review-decision')?.value||'',deadline:$('faculty-review-deadline')?.value||''});
    }
    function isDirty() {
        return !!($('faculty-review-decision')?.value || editor?.textContent.trim());
    }
    function signature(view) {
        return JSON.stringify([view.selection.state,view.pending.map(row=>row.review_token),(view.editable||[]).map(row=>row.review_token),view.history.map(row=>row.id),view.waiting]);
    }
    async function load(quiet=false) {
        if(!state.key)return;
        const number=++sequence, params=parameters();params.set('key',state.key);
        const view=await api('review-workbench?'+params);
        if(number!==sequence)return;
        if(quiet && data && signature(data)===signature(view))return;
        saveDraft();data=view;render();
    }
    function matches(row) {
        const query=$('faculty-review-search').value.trim().toLocaleLowerCase('vi');
        return !query || `${row.group_name} ${row.topic_title||''} ${row.topic_id}`.toLocaleLowerCase('vi').includes(query);
    }
    function historyCard(row,index) {
        const revision=row.decision==='revision_required';
        return `<article class="faculty-review-history-card ${revision?'is-revision':''}">
            <header><strong>${esc(row.group_name)}</strong><span class="badge ${revision?'bg-warning text-dark':'bg-success'}">${revision?'Yêu cầu chỉnh sửa':'Đã phê duyệt'}</span></header>
            <small>Đề tài #${row.topic_id} · v${row.version}${row.is_latest?'':' · Phiên bản cũ'}<br>${esc(row.reviewer_name)} · ${esc(format(row.reviewed_at))}</small>
            <details ${index===0?'open':''}><summary>Nhận xét và tệp đã duyệt</summary>
                <div class="faculty-review-feedback ql-editor mt-2">${row.feedback_html?rich(row.feedback_html):'<p class="text-muted">Không có nhận xét riêng được lưu.</p>'}</div>
                <a href="${esc(row.file_url)}" class="d-block mt-2">${esc(row.file_name||'Tải báo cáo')}</a>
                ${row.additional_files.map(file=>`<a class="d-block mt-1" href="${esc(file.url)}">${esc(file.name)}</a>`).join('')}
                ${row.legacy_note?`<p class="small text-muted mt-2 mb-0">${esc(row.legacy_note)}</p>`:''}
            </details>${row.can_edit?`<button type="button" class="btn btn-sm btn-outline-primary mt-2" data-review-edit="${row.submission_id}">Cập nhật nhận xét</button>`:''}</article>`;
    }
    function reviewRow(id) {return [...data.pending,...(data.editable||[])].find(row=>row.id===id);}
    function render() {
        const pending=data.pending.filter(matches), history=data.history.filter(matches), waiting=data.waiting.filter(matches);
        if(!reviewRow(activeId) || !matches(reviewRow(activeId)))activeId=pending[0]?.id||null;
        $('faculty-review-title').textContent='Duyệt '+data.selection.type_label;
        $('faculty-review-context').textContent=`${data.selection.name} · ${stateLabels[data.selection.state]||data.selection.state}${state.topicTitle?' · '+state.topicTitle:''}`;
        $('faculty-review-content').innerHTML=`<div class="faculty-review-columns">
            <section class="faculty-review-column"><header><h3>Cần Khoa phê duyệt</h3><span class="badge bg-primary">${pending.length}/${data.counts.pending}</span></header>
                <div class="faculty-review-scroll">
                    ${pending.length?`<div class="faculty-review-queue" aria-label="Nhóm cần phê duyệt">${pending.map(row=>`<button type="button" data-review-sub="${row.id}" aria-pressed="${row.id===activeId}"><span><strong>${esc(row.group_name)}</strong>Đề tài #${row.topic_id} · ${esc(row.topic_title)}</span><span class="badge bg-primary-subtle text-primary">v${row.version}</span></button>`).join('')}</div>`:''}<div id="faculty-review-inspector">${!activeId?'<div class="faculty-review-empty">Không có bản nộp mới nhất đang chờ Khoa phê duyệt. Có thể chọn Cập nhật nhận xét trong lịch sử nếu đợt còn cho phép xử lý.</div>':''}</div>
                    ${waiting.length?`<details class="faculty-review-waiting" ${pending.length?'':'open'}><summary>${waiting.length} nhóm chưa sẵn sàng duyệt</summary><ul class="ps-3">${waiting.map(row=>`<li><strong>${esc(row.group_name)}</strong> · ${esc(waitLabels[row.state]||row.state)}${row.version?' (v'+row.version+')':''}</li>`).join('')}</ul></details>`:''}
                </div></section>
            <section class="faculty-review-column faculty-review-history"><header><h3>Lịch sử duyệt</h3><span class="badge bg-success">${history.length} lần duyệt</span></header>
                <div class="faculty-review-scroll">${history.length?history.map(historyCard).join(''):'<div class="faculty-review-empty">Chưa có quyết định duyệt trong đợt này. Sau khi lưu, quyết định và nhận xét sẽ xuất hiện tại đây.</div>'}</div></section>
        </div>`;
        mountForm();
    }
    function mountForm() {
        editor=null;
        const row=reviewRow(activeId), box=$('faculty-review-inspector');
        $('faculty-review-save').hidden=!row;
        $('faculty-review-save-context').textContent=row?`${row.group_name} · v${row.version} · ${data.selection.name}`:'Chọn bản nộp để lưu quyết định và nhận xét.';
        if(!row || !box)return;
        const draft=drafts.get(row.id)||{};
        box.innerHTML=`<div class="faculty-review-inspector">
            <h4>${esc(row.group_name)} · v${row.version}</h4><p class="small text-muted mb-2">${esc(row.topic_title)}<br>Nộp bởi ${esc(row.uploader_name)} · ${esc(format(row.submitted_at_vn))}</p>
            <div class="faculty-review-file"><div><strong>${esc(row.file_name)}</strong><div class="small text-success">GVHD ${esc(row.reviewer_name||'')} đã phê duyệt</div></div><a class="btn btn-sm btn-outline-primary" href="${esc(row.file_url)}">Tải báo cáo</a></div>
            ${row.additional_files.length?`<div class="small mb-2">${row.additional_files.map(file=>`<a class="d-block" href="${esc(file.url)}">${esc(file.label)}: ${esc(file.name)}</a>`).join('')}</div>`:''}
            <details><summary>Ghi chú sinh viên và nhận xét GVHD</summary><div class="faculty-review-feedback ql-editor mt-2">${rich(row.notes)||'<p>Không có ghi chú.</p>'}<hr>${rich(row.feedback)||'<p>GVHD không ghi nhận xét riêng.</p>'}${row.feedback_file_url?`<p><a href="/api/submissions/${row.id}/feedback-file">${esc(row.feedback_file_name||'Tải tệp góp ý của GVHD')}</a></p>`:''}</div></details>
            <form id="faculty-review-form">
                <label class="form-label" for="faculty-review-decision">Quyết định của Khoa <span class="text-danger">*</span></label>
                <select class="form-select mb-3" id="faculty-review-decision" hidden><option value="">Chọn quyết định...</option><option value="approved">Phê duyệt đạt yêu cầu</option>${data.selection.state==='archived'?'':'<option value="revision_required">Yêu cầu chỉnh sửa và nộp lại</option>'}</select>
                <label class="form-label" id="faculty-review-feedback-label">Nhận xét / nội dung cần chỉnh sửa</label><div id="faculty-review-editor" class="faculty-review-editor"></div>
                <div id="faculty-review-deadline-wrap" class="mt-3" hidden><label class="form-label" for="faculty-review-deadline">Hạn nộp lại (tùy chọn)</label><input type="datetime-local" class="form-control" id="faculty-review-deadline" placeholder="dd/mm/yyyy HH:mm" value="${esc(draft.deadline||'')}"><small class="text-muted">Để trống: cho nhóm 7 ngày chỉnh sửa.</small></div>
            </form></div>`;
        const host=$('faculty-review-editor');
        if(window.Quill) {
            const quill=new Quill(host,{theme:'snow',placeholder:'Nhập nhận xét hoặc yêu cầu nhóm chỉnh sửa...',modules:{toolbar:[
                [{font:[]},{size:['small',false,'large','huge']}],['bold','italic','underline','strike'],
                [{list:'ordered'},{list:'bullet'}],[{align:[]}],[{color:[]},{background:[]}],['link','clean']
            ]}});
            quill.clipboard.dangerouslyPasteHTML(rich(draft.html||''),'silent');
            editor=quill.root;quill.on('text-change',saveDraft);
        } else {
            host.innerHTML='<div class="form-control" contenteditable="true"></div>';
            editor=host.firstElementChild;editor.innerHTML=rich(draft.html||'');editor.addEventListener('input',saveDraft);
        }
        editor.setAttribute('role','textbox');editor.setAttribute('aria-multiline','true');editor.setAttribute('aria-labelledby','faculty-review-feedback-label');
        const decisionSelect=$('faculty-review-decision');
        const decisionChoices=document.createElement('div');decisionChoices.className='d-flex gap-3 flex-wrap mb-3';
        for(const option of decisionSelect.options){
            if(!option.value)continue;
            const label=document.createElement('label');label.className='form-check d-flex gap-2 align-items-center';
            const radio=document.createElement('input');radio.type='radio';radio.className='form-check-input';radio.name='faculty-decision';radio.value=option.value;radio.required=true;
            radio.checked=draft.decision===option.value;
            radio.onchange=()=>{decisionSelect.value=radio.value;decisionSelect.dispatchEvent(new Event('change'));};
            label.append(radio,document.createTextNode(option.text));decisionChoices.append(label);
        }
        decisionSelect.after(decisionChoices);
        $('faculty-review-decision').value=draft.decision||'';
        toggleDeadline();
        $('faculty-review-decision').onchange=()=>{
            for(const radio of decisionChoices.querySelectorAll('input'))radio.checked=radio.value===decisionSelect.value;
            toggleDeadline();saveDraft();
        };
        $('faculty-review-deadline').oninput=saveDraft;
    }
    function toggleDeadline() {$('faculty-review-deadline-wrap').hidden=$('faculty-review-decision').value!=='revision_required';}
    async function submit(event) {
        event.preventDefault();if(saving)return;
        const row=reviewRow(activeId);if(!row)return;
        saveDraft();const draft=drafts.get(row.id), decision=draft.decision;
        if(!decision){message('Chọn quyết định của Khoa trước khi lưu.','warning');return;}
        if(decision==='revision_required' && !editor.textContent.trim()){message('Nhập rõ nội dung nhóm cần chỉnh sửa.','warning');editor.focus();return;}
        const context={key:state.key,topicId:state.topicId}, button=$('faculty-review-save');
        saving=true;button.disabled=true;button.textContent='Đang lưu...';
        ['faculty-review-round','faculty-review-search','faculty-review-refresh'].forEach(id=>$(id).disabled=true);
        try {
            const response=await fetch(`/api/submissions/${row.id}/faculty-review`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
                faculty_status:decision,faculty_feedback:draft.html,revision_deadline:draft.deadline||undefined,review_token:row.review_token
            })});
            const result=await response.json().catch(()=>({}));
            if(!response.ok)throw new Error(result.error||result.message||'Không lưu được quyết định.');
            drafts.delete(row.id);editor=null;activeId=null;
            document.dispatchEvent(new CustomEvent('faculty-report-reviewed',{detail:{topicId:row.topic_id,roundId:row.round_id,key:state.key,decision}}));
            if(context.key===state.key && context.topicId===state.topicId){await load();message('Đã lưu quyết định. Hồ sơ đã chuyển sang cột Lịch sử duyệt.','success');}
        } catch(failure) {
            message(failure.message,'danger');
            try {await load();}catch{} // Reconcile a stale review or a response lost after commit.
        } finally {saving=false;['faculty-review-round','faculty-review-search','faculty-review-refresh'].forEach(id=>$(id).disabled=false);button.disabled=false;button.textContent='Lưu quyết định & nhận xét';}
    }
    async function open(config={}) {
        saveDraft();clearInterval(timer);sequence++;data=null;editor=null;activeId=null;
        state={topicId:config.topicId?Number(config.topicId):null,topicTitle:config.topicTitle||'',reportType:config.reportType||null,
               key:config.key||(config.roundId?'round:'+Number(config.roundId):'')};
        document.body.append(modal);bootstrap.Modal.getOrCreateInstance(modal).show();message();
        $('faculty-review-title').textContent='Duyệt báo cáo cấp Khoa';$('faculty-review-context').textContent=state.topicTitle;
        $('faculty-review-save').hidden=true;
        $('faculty-review-search').value='';$('faculty-review-content').innerHTML='<p class="text-muted">Đang tải các đợt báo cáo...</p>';
        const params=parameters();if(state.reportType)params.set('report_type',state.reportType);
        const current=++sequence;
        try {
            const result=await api('review-options?'+params);if(current!==sequence)return;
            const select=$('faculty-review-round');select.replaceChildren(new Option('Chọn riêng một đợt báo cáo...',''));
            result.options.forEach(option=>select.add(new Option(`${option.type_label} · ${option.name}${option.round_id?' · #'+option.round_id:''} [${stateLabels[option.state]||option.state}]`,option.key)));
            if(!result.options.some(option=>option.key===state.key))state.key=result.options.length===1?result.options[0].key:'';
            select.value=state.key;
            if(state.key)await load();else $('faculty-review-content').innerHTML='<div class="faculty-review-empty">Chọn đợt báo cáo phía trên. Mỗi đợt có biểu mẫu duyệt và lịch sử riêng.</div>';
        } catch(failure){message(failure.message,'danger');$('faculty-review-content').replaceChildren();}
        timer=setInterval(()=>{if(modal.classList.contains('show') && state.key && !saving && !isDirty())load(true).catch(()=>{});},30000);
    }
    $('faculty-review-round').onchange=async event=>{if(saving)return;saveDraft();state.key=event.target.value;data=null;activeId=null;editor=null;sequence++;message();
        $('faculty-review-save').hidden=true;
        $('faculty-review-content').innerHTML='<p class="text-muted">Đang tải biểu mẫu của đợt đã chọn...</p>';
        if(!state.key){$('faculty-review-content').innerHTML='<p class="text-muted">Chọn đợt báo cáo để bắt đầu.</p>';return;}
        try{await load();}catch(failure){message(failure.message,'danger');}
    };
    $('faculty-review-search').oninput=()=>{if(data && !saving){saveDraft();render();}};
    $('faculty-review-refresh').onclick=async()=>{if(saving)return;try{await load();message('Đã cập nhật danh sách.');}catch(failure){message(failure.message,'danger');}};
    modal.addEventListener('click',event=>{const button=event.target.closest('[data-review-sub],[data-review-edit]');if(button && !saving){
        saveDraft();activeId=Number(button.dataset.reviewSub||button.dataset.reviewEdit);
        const row=reviewRow(activeId);
        if(button.dataset.reviewEdit && row && !drafts.has(activeId))drafts.set(activeId,{html:'',decision:row.faculty_status,deadline:''});
        render();$('faculty-review-inspector')?.scrollIntoView({block:'nearest'});
    }});
    modal.addEventListener('submit',event=>{if(event.target.id==='faculty-review-form')submit(event);});
    modal.addEventListener('hidden.bs.modal',()=>{saveDraft();clearInterval(timer);sequence++;});
    document.addEventListener('faculty-report-reviewed',event=>{
        document.querySelectorAll('[data-faculty-review-key]').forEach(button=>{
            if(button.dataset.facultyReviewKey===event.detail.key && Number(button.dataset.facultyTopic)===event.detail.topicId){
                const badge=button.querySelector('[data-faculty-review-badge]');
                button.dataset.reviewState=event.detail.decision;
                if(badge){badge.className='faculty-report-status is-'+event.detail.decision;badge.textContent=event.detail.decision==='approved'?'Khoa đã duyệt':'Cần chỉnh sửa';}
                const row=button.closest('[data-faculty-topic-row]');
                if(row){
                    const reports=[...row.querySelectorAll('[data-review-state]')];
                    row.querySelectorAll('[data-faculty-summary]').forEach(counter=>{
                        const value=String(reports.filter(item=>item.dataset.reviewState===counter.dataset.facultySummary).length);
                        if(counter.textContent!==value)counter.textContent=value;
                    });
                    const notice=row.querySelector('[data-faculty-report-attention]');
                    if(notice){
                        const pending=reports.filter(item=>item.dataset.reviewState==='awaiting_faculty').length;
                        notice.classList.toggle('has-pending',pending>0);
                        notice.classList.toggle('is-clear',pending===0);
                        const hint=notice.querySelector('[data-faculty-pending-hint]');
                        if(hint)hint.hidden=pending===0;
                    }
                }
            }
        });
    });
    window.FacultyReportReviews={open};
    window.openFacultySubmissionsModal=(topicId,topicTitle,topicStatus,activeTab='auto',reportType=null,key=null)=>open({topicId,topicTitle,reportType,key});
})();
