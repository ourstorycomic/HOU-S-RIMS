// Faculty-issued campaigns are the student's tabs; report types stay internal metadata.
(() => {
    const select = document.getElementById('submission-round-select');
    if (!select) return;
    const el = id => document.getElementById(id);
    const esc = value => uiText(value ?? '');
    const labels = {draft:'Nháp', scheduled:'Đã lên lịch', upcoming:'Chưa mở nhận', open:'Đang nhận', closed:'Hết hạn', archived:'Đã lưu trữ', cancelled:'Đã hủy', deleted:'Đã xóa · lưu hồ sơ'};
    const format = iso => {if (!iso) return ''; const [date,time=''] = iso.split('T'), [year,month,day] = date.split('-'); return `${day}/${month}/${year} ${time.slice(0,5)}`.trim();};
    const nowVietnam = () => new Date(Date.now()+7*3600000).toISOString().slice(0,16);
    const inWindow = round => round.status === 'published' && !round.deleted && round.opens_at <= nowVietnam() && (round.allow_late || round.effective_deadline >= nowVietnam());
    const openAt = round => round.accepting_submissions === true && inWindow(round);
    let rounds = [], active = null, loadError = '', requestedApplied = false, pendingLoad, notice = '';
    const drafts = new Map();
    const tabs = el('submission-type-tabs'), history = el('submission-history-round');
    window.selectedReportRoundId = null;
    window.getSelectedReportRound = () => active;
    window.getSubmissionHistoryRoundId = () => history.value;
    window.reportRoundSubmissionError = () => loadError || (!active ? 'Khoa chưa mở đợt nộp cho nhóm. Bạn vẫn có thể xem lịch sử đã nộp.' :
        !openAt(active) ? 'Đợt này đã hết thời gian nhận hồ sơ.' : active.submission_error || '');

    function saveDraft() {
        if (!active) return;
        window.syncSubmissionNotesFromEditor?.();
        drafts.set(String(active.id), {main: selectedSubmissionFile, notes: el('submission-notes')?.value || '',
            link: el('submission-external-link')?.value || '', files: Object.fromEntries([...document.querySelectorAll('[data-round-file]')].map(input => [input.dataset.roundFile, input.files[0]]))});
    }
    function restoreDraft(id) {
        clearSubmissionFile();
        const draft = drafts.get(String(id));
        el('submission-external-link').value = draft?.link || '';
        if (!draft) return;
        if (draft.main) handleFileSelect(draft.main);
        el('submission-notes').value = draft.notes;
        el('submissionNotesEditor').innerHTML = uiRichText(draft.notes);
        window.syncSubmissionNotesFromEditor?.();
        for (const [key,file] of Object.entries(draft.files)) {
            const input = el('round-file-'+key); if (!input || !file) continue;
            const data = new DataTransfer(); data.items.add(file); input.files = data.files;
        }
    }
    function setButton() {
        const error = window.reportRoundSubmissionError();
        const button = el('btn-submit-report'); button.disabled = !!error; button.title = error;
        el('submission-file-input').disabled = !!error;
        document.querySelectorAll('[data-round-file]').forEach(input => input.disabled = !!error);
        el('submission-dropzone').setAttribute('aria-disabled', String(!!error));
        const message = el('round-availability-message');
        if (message) {message.textContent = error; message.classList.toggle('d-none', !error);}
    }
    function renderTabs() {
        tabs.replaceChildren();
        const available = rounds.filter(openAt);
        tabs.parentElement.hidden = !available.length;
        for (const round of available) {
            const button = document.createElement('button');
            button.type = 'button'; button.className = 'nav-link submission-round-tab';
            button.id = 'tab-round-'+round.id; button.dataset.roundId = round.id;
            button.setAttribute('role', 'tab'); button.setAttribute('aria-controls', 'submission-round-compose');
            const selected = round.id === active?.id;
            button.classList.toggle('active', selected); button.setAttribute('aria-selected', String(selected));
            button.tabIndex = selected || (!active && round === available[0]) ? 0 : -1;
            const icon = document.createElement('i'); icon.className = 'fa-regular fa-folder-open'; icon.setAttribute('aria-hidden', 'true');
            const name = document.createElement('span'); name.textContent = round.name; button.title = round.name;
            button.append(icon, name); button.onclick = () => choose(round.id);
            button.onkeydown = event => {
                const index = available.indexOf(round);
                const target = {ArrowRight:(index+1)%available.length, ArrowLeft:(index+available.length-1)%available.length, Home:0, End:available.length-1}[event.key];
                if (target === undefined) return;
                event.preventDefault(); choose(available[target].id); el('tab-round-'+available[target].id).focus();
            };
            tabs.append(button);
        }
    }
    function reloadHistory() {
        const topic = el('submission-topic-id').value;
        if (topic) return renderSubmissionHistory(Number(topic), null);
    }
    function renderHistoryChoices(preferred) {
        const previous = preferred ?? history.value;
        history.replaceChildren(new Option('Tất cả đợt và hồ sơ trước đây', 'all'));
        for (const round of rounds) history.add(new Option(`${round.name} · ${labels[round.state] || round.state}`, round.id));
        history.add(new Option('Hồ sơ trước khi quản lý theo đợt', 'legacy'));
        history.value = [...history.options].some(option => option.value === String(previous)) ? String(previous) : 'all';
    }
    function renderEmpty() {
        const empty = el('submission-round-empty'); empty.hidden = !!active;
        empty.replaceChildren();
        if (active) return;
        const text = document.createElement('p'); text.className = 'small text-muted mb-0';
        text.textContent = loadError || notice || 'Khoa chưa mở đợt nộp cho nhóm. Các tab sẽ xuất hiện với đúng tên đợt khi Khoa mở nhận hồ sơ. Lịch sử đã nộp vẫn xem được bên dưới.';
        empty.append(text);
        if (loadError && !pendingLoad) {
            const retry = document.createElement('button'); retry.type = 'button'; retry.className = 'btn btn-outline-primary btn-sm mt-2'; retry.textContent = 'Thử tải lại';
            retry.onclick = () => window.loadStudentReportRounds(); empty.append(retry);
        }
    }
    function choose(id, syncHistory = true) {
        saveDraft();
        active = rounds.find(round => String(round.id) === String(id) && openAt(round)) || null;
        window.selectedReportRoundId = active?.id || null;
        currentSubmissionType = active?.report_type || null;
        select.value = active ? String(active.id) : '';
        el('student-round-panel').hidden = !active;
        el('submission-round-compose').hidden = !active;
        el('submission-milestone-wrap').classList.add('d-none');
        renderTabs(); renderEmpty();
        if (!active) {setButton(); return;}
        el('submission-type-title').textContent = 'Nộp hồ sơ: '+active.name;
        el('submission-type-badge').textContent = active.type_label;
        el('submission-round-compose').setAttribute('aria-labelledby', 'tab-round-'+active.id);
        el('submission-round-guidance').innerHTML = `<div class="submission-round-dates"><span>${esc(labels[active.state])}</span><span>Hạn nộp gốc <strong>${esc(format(active.deadline))}</strong> · giờ Việt Nam</span>${active.revision_deadline ? `<span>Hạn sửa ${esc(format(active.revision_deadline))}</span>` : ''}${active.effective_deadline !== active.deadline ? `<span>Được nộp đến ${esc(format(active.effective_deadline))}</span>` : ''}</div>
            <button type="button" class="btn btn-sm btn-outline-primary submission-round-detail" onclick="Communications.openRound(${Number(active.id)})">Thông báo chi tiết</button>
            <div id="round-availability-message" class="alert alert-warning small p-2 d-none"></div>
            ${active.allow_late ? '<p class="small text-warning-emphasis submission-late-note">Cho phép nộp muộn; thời điểm nộp thực tế được ghi nhận.</p>' : ''}`;
        const main = active.file_requirements.find(item => item.key === 'main');
        el('submission-file-input').accept = main.extensions.map(ext => '.'+ext).join(',');
        el('submission-file-meta').textContent = `${main.label}: ${main.extensions.join(', ').toUpperCase()}${main.max_mb ? ' · tối đa '+main.max_mb+' MB' : ''}. Tổng hồ sơ tối đa 45 MB.`;
        el('submission-round-files').innerHTML = active.file_requirements.filter(item => item.key !== 'main').map(item => `<div class="round-file-input"><label for="round-file-${esc(item.key)}">${esc(item.label)} ${item.required ? '<span class="text-danger">*</span>' : '(tùy chọn)'}</label><input class="form-control form-control-sm mt-1" type="file" id="round-file-${esc(item.key)}" data-round-file="${esc(item.key)}" accept="${item.extensions.map(ext => '.'+esc(ext)).join(',')}"><small class="text-muted">${esc(item.extensions.join(', '))}${item.max_mb ? ' · tối đa '+item.max_mb+' MB' : ''}</small></div>`).join('');
        restoreDraft(active.id); setButton();
        if (syncHistory) {history.value = String(active.id); reloadHistory();}
    }
    window.loadStudentReportRounds = () => {
        const topicId = el('submission-topic-id')?.value; if (!topicId) return Promise.resolve();
        if (pendingLoad) return pendingLoad;
        loadError = 'Đang tải các đợt nộp do Khoa mở…'; setButton(); renderEmpty();
        pendingLoad = (async () => {
            let historyId = history.value, previous = active?.id;
            try {
                const url = new URL(el('student-round-panel').dataset.roundsUrl, location.origin); url.searchParams.set('topic_id', topicId);
                const response = await fetch(url);
                const result = await response.json().catch(() => null);
                if (!response.ok || !Array.isArray(result?.rounds)) throw Error(response.status === 401 ? 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.' : 'Chưa tải được danh sách đợt nộp do Khoa mở. Vui lòng thử lại.');
                rounds = result.rounds;
                select.replaceChildren(new Option('Chọn đợt đang mở', ''));
                rounds.filter(openAt).forEach(round => select.add(new Option(round.name, round.id)));
                const requested = new URLSearchParams(location.search).get('round_id');
                notice = '';
                if (!requestedApplied && requested) {
                    const row = rounds.find(round => String(round.id) === requested);
                    requestedApplied = true;
                    if (row) {historyId = String(row.id); previous = openAt(row) ? row.id : null;
                        if (!openAt(row)) notice = `Đợt “${row.name}” hiện không nhận hồ sơ. Bạn có thể xem bài đã nộp và đánh giá trong phần lịch sử.`;
                    } else notice = 'Đợt trong liên kết chưa được công bố hoặc không áp dụng cho nhóm của bạn.';
                }
                const preferred = rounds.find(round => round.id === previous && openAt(round)) || (!notice ? rounds.find(openAt) : null);
                if (!previous && preferred && historyId === 'all') historyId = String(preferred.id);
                loadError = ''; renderHistoryChoices(historyId); choose(preferred?.id, false); await reloadHistory();
            } catch (error) {
                saveDraft(); rounds = []; active = null; currentSubmissionType = null; window.selectedReportRoundId = null;
                loadError = error.message; select.replaceChildren(new Option('Không tải được đợt nộp', ''));
                el('student-round-panel').hidden = true; el('submission-round-compose').hidden = true;
                renderTabs(); setButton(); await reloadHistory();
            } finally {pendingLoad = null; renderEmpty();}
        })();
        return pendingLoad;
    };
    window.StudentReportRounds = {select: choose, selectType(type) {const round = rounds.find(row => row.report_type === type && openAt(row)); if (round) choose(round.id);}};
    window.appendReportRoundFiles = formData => {
        const error = window.reportRoundSubmissionError(); if (error) throw Error(error);
        formData.append('round_id', active.id);
        let total = selectedSubmissionFile?.size || 0;
        const main = active.file_requirements.find(item => item.key === 'main'); checkFile(selectedSubmissionFile, main);
        for (const item of active.file_requirements.filter(item => item.key !== 'main')) {
            const file = el('round-file-'+item.key)?.files[0];
            if (!file && item.required) throw Error('Thiếu hồ sơ bắt buộc: '+item.label);
            if (file) {checkFile(file, item); formData.append('file_'+item.key, file); total += file.size;}
        }
        if (total > 45*1024*1024) throw Error('Tổng hồ sơ một lần nộp tối đa 45 MB.');
    };
    function checkFile(file, item) {
        if (!file || !file.size) throw Error('Chọn tệp có nội dung cho '+item.label+'.');
        if (!item.extensions.some(ext => file.name.toLowerCase().endsWith('.'+ext)) || (item.max_mb && file.size > item.max_mb*1024*1024)) throw Error(item.label+': chỉ nhận '+item.extensions.join(', ')+(item.max_mb ? ', tối đa '+item.max_mb+' MB' : '')+'.');
    }
    select.onchange = () => choose(select.value);
    history.onchange = reloadHistory;
    document.addEventListener('DOMContentLoaded', () => {if (!el('view-s-submit')?.classList.contains('hidden')) window.loadStudentReportRounds();});
    const timer = setInterval(() => {
        if (document.hidden || el('view-s-submit')?.classList.contains('hidden')) return;
        setButton();
        if (rounds.some(round => !!round.accepting_submissions !== inWindow(round))) window.loadStudentReportRounds();
    }, 30000);
    window.addEventListener('beforeunload', () => clearInterval(timer));
    document.addEventListener('visibilitychange', () => {if (!document.hidden && !el('view-s-submit')?.classList.contains('hidden')) window.loadStudentReportRounds();});
})();
