// A selected campaign controls requirements, availability and the history filter.
(() => {
    const select = document.getElementById('submission-round-select');
    if (!select) return;
    const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
    const labels = {draft:'Nháp', scheduled:'Đã lên lịch', upcoming:'Chưa mở nhận', open:'Đang nhận', closed:'Hết hạn', archived:'Đã lưu trữ', cancelled:'Đã hủy'};
    const format = iso => { if (!iso) return ''; const [date,time=''] = iso.split('T'), [year,month,day] = date.split('-'); return `${day}/${month}/${year} ${time.slice(0,5)}`.trim(); };
    let rounds = [], active = null, requestNumber = 0, loadError = '', timer;
    window.selectedReportRoundId = 'legacy';
    window.getSelectedReportRound = () => active;
    window.reportRoundSubmissionError = () => loadError || (!active ? 'Khoa chưa triển khai đợt nộp phù hợp. Bạn có thể xem lịch sử bên cạnh.' : active.submission_error || '');
    function setButton() {
        const button = document.getElementById('btn-submit-report');
        if (button) { button.disabled = !!window.reportRoundSubmissionError(); button.title = window.reportRoundSubmissionError(); }
        const message = document.getElementById('round-availability-message');
        if(message){message.textContent=window.reportRoundSubmissionError();message.classList.toggle('d-none',!window.reportRoundSubmissionError());}
    }
    function render() {
        active = rounds.find(round=>String(round.id)===select.value) || null;
        window.selectedReportRoundId = active ? active.id : 'legacy';
        const guidance = document.getElementById('submission-round-guidance');
        const files = document.getElementById('submission-round-files');
        const milestone = document.getElementById('submission-milestone-wrap');
        if (milestone) milestone.classList.add('d-none');
        if (!active) {
            guidance.innerHTML = `<p class="small text-muted mb-0">${esc(window.reportRoundSubmissionError())}</p>`; files.replaceChildren(); setButton(); return;
        }
        guidance.innerHTML = `<div class="d-flex flex-wrap gap-2 mb-2"><span class="badge ${active.state==='open'?'bg-success':'bg-secondary'}">${esc(labels[active.state])}</span>${active.required?'<span class="badge bg-warning-subtle text-dark">Bắt buộc</span>':''}<span class="badge bg-primary-subtle text-primary">Yêu cầu bản ${active.revision}</span></div><p class="small mb-1">Nhận từ <strong>${esc(format(active.opens_at))}</strong></p><p class="small">Hạn nộp: <strong>${esc(format(active.effective_deadline))}</strong> (giờ Việt Nam)</p>${active.revision_deadline?`<p class="small">Hạn chỉnh sửa: ${esc(format(active.revision_deadline))}</p>`:''}<h6>Thông báo triển khai</h6><div class="round-rich-text ql-editor small">${uiRichText(active.description)}</div><h6>Nội dung cần báo cáo</h6><div class="round-rich-text ql-editor small">${uiRichText(active.content_requirements)}</div><h6>Văn bản & biểu mẫu</h6><div class="round-documents mb-3">${active.documents.map(doc=>`<a class="btn btn-sm btn-outline-primary text-start" href="${esc(doc.url)}">${esc(doc.kind_label)}: ${esc(doc.name)}</a>`).join('') || '<span class="small text-muted">Thực hiện theo yêu cầu mô tả của đợt.</span>'}</div><p class="small mb-1">Luồng duyệt: ${active.review_flow==='mentor'?'GVHD':'GVHD → Khoa'}. ${active.submitter_role==='leader'?'Trưởng nhóm nộp thay mặt nhóm.':'Một thành viên đã xác nhận nộp thay mặt nhóm.'}</p><p class="small mb-2"><strong>Hỗ trợ:</strong> ${esc(active.contact)}</p><div id="round-availability-message" class="alert alert-warning small p-2 mb-0 ${active.submission_error?'':'d-none'}">${esc(active.submission_error || '')}</div>${active.allow_late?'<p class="small text-warning-emphasis mt-2 mb-0">Đợt cho phép nhận bài muộn; hệ thống ghi nhận thời điểm nộp thực tế.</p>':''}`;
        const main = active.file_requirements.find(item=>item.key==='main');
        document.getElementById('submission-file-input').accept = main.extensions.map(ext=>'.'+ext).join(',');
        const meta = document.getElementById('submission-file-meta');
        if (meta) meta.textContent = `${main.label}: ${main.extensions.join(', ').toUpperCase()} · tối đa ${main.max_mb} MB. Tổng hồ sơ tối đa 45 MB.`;
        files.innerHTML = active.file_requirements.filter(item=>item.key!=='main').map(item=>`<div class="round-file-input"><label for="round-file-${esc(item.key)}">${esc(item.label)} ${item.required?'<span class="text-danger">*</span>':'(tùy chọn)'}</label><input class="form-control form-control-sm mt-1" type="file" id="round-file-${esc(item.key)}" data-round-file="${esc(item.key)}" accept="${item.extensions.map(ext=>'.'+esc(ext)).join(',')}" ${active.submission_error?'disabled':''}><small class="text-muted">${esc(item.extensions.join(', '))} · tối đa ${item.max_mb} MB</small></div>`).join('');
        setButton();
    }
    window.loadStudentReportRounds = async type => {
        const topicId = document.getElementById('submission-topic-id')?.value;
        if (!topicId) return;
        const number = ++requestNumber, selected = select.value;
        loadError = 'Đang kiểm tra đợt nộp...'; setButton();
        try {
            const response = await fetch('/api/submission-rounds?topic_id='+encodeURIComponent(topicId));
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || 'Chưa tải được thông tin đợt nộp.');
            if (number!==requestNumber) return;
            const requestedRound = result.rounds.find(round=>String(round.id)===new URLSearchParams(location.search).get('round_id'));
            if(requestedRound && requestedRound.report_type !== type){selectSubmissionType(requestedRound.report_type);return;}
            rounds = result.rounds.filter(round=>round.report_type===type);
            select.replaceChildren();
            for (const round of rounds) select.add(new Option(round.name+' · '+labels[round.state],round.id));
            if (!rounds.length) select.add(new Option('Chưa có đợt nộp được công bố',''));
            select.add(new Option('Xem lịch sử trước khi triển khai đợt','legacy'));
            const requested = new URLSearchParams(location.search).get('round_id');
            const preferred = rounds.find(round=>String(round.id)===(requested || selected)) || rounds.find(round=>!round.submission_error) || rounds[0];
            select.value = preferred ? String(preferred.id) : '';
            loadError = ''; render();
            renderSubmissionHistory(Number(topicId),type);
        } catch(failure) {
            if(number!==requestNumber)return;
            loadError=failure.message; active=null; select.replaceChildren(new Option('Không tải được đợt nộp',''));
            document.getElementById('submission-round-guidance').textContent=loadError; setButton();
        }
    };
    window.appendReportRoundFiles = formData => {
        const error = window.reportRoundSubmissionError(); if(error)throw new Error(error);
        formData.append('round_id',active.id);
        let total = selectedSubmissionFile?.size || 0;
        const main = active.file_requirements.find(item=>item.key==='main');
        checkFile(selectedSubmissionFile,main);
        for(const item of active.file_requirements.filter(item=>item.key!=='main')) {
            const file=document.getElementById('round-file-'+item.key)?.files[0];
            if(!file && item.required)throw new Error('Thiếu hồ sơ bắt buộc: '+item.label);
            if(file){checkFile(file,item);formData.append('file_'+item.key,file);total+=file.size;}
        }
        if(total>45*1024*1024)throw new Error('Tổng hồ sơ một lần nộp tối đa 45 MB.');
    };
    function checkFile(file,item) {
        if(!file || !file.size)throw new Error('Chọn tệp có nội dung cho '+item.label+'.');
        const ext=file.name.split('.').pop().toLowerCase();
        if(!item.extensions.includes(ext) || file.size>item.max_mb*1024*1024)throw new Error(item.label+': chỉ nhận '+item.extensions.join(', ')+', tối đa '+item.max_mb+' MB.');
    }
    select.onchange = () => { render(); const topic=document.getElementById('submission-topic-id')?.value; if(topic)renderSubmissionHistory(Number(topic),currentSubmissionType); };
    // Update only availability while a draft is being edited; never rebuild file inputs on a timer.
    timer=setInterval(()=>{if(active){const at=nowVietnam();if(active.submission_error?.startsWith('Đợt bắt đầu nhận') || active.submission_error==='Đợt chưa đến thời điểm mở nhận.')active.submission_error=null;if(at<active.opens_at)active.submission_error='Đợt chưa đến thời điểm mở nhận.';else if(at>active.effective_deadline && !active.allow_late)active.submission_error='Đã hết hạn nộp. Liên hệ Khoa để được gia hạn.';setButton();}},30000);
    function nowVietnam(){return new Date(Date.now()+7*3600000).toISOString().slice(0,16);}
    window.addEventListener('beforeunload',()=>clearInterval(timer));
    document.addEventListener('DOMContentLoaded',()=>{
        loadStudentReportRounds(currentSubmissionType);
    });
})();
