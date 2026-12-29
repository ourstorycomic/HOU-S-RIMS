(() => {
    'use strict';
    const byId = id => document.getElementById(id);
    const esc = value => uiText(value ?? '');
    const labels = {pending: 'Chờ xác nhận', approved: 'Đã xác nhận', rejected: 'Đã từ chối',
        cancelled: 'Đã hủy', milestone: 'Cột mốc / Nhắc hẹn', council: 'Hội đồng'};
    const colors = {pending: 'warning text-dark', approved: 'success', rejected: 'secondary', cancelled: 'secondary', milestone: 'danger', council: 'primary'};
    const parseDate = value => new Date(String(value || '').replace(' ', 'T'));
    const formatDate = value => value ? parseDate(value).toLocaleString('vi-VN', {day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}) : 'Chưa xác định';
    const formatSize = size => size < 1024 ? `${size} B` : `${(size / 1024).toLocaleString('vi-VN', {maximumFractionDigits: 1})} KB`;
    let events = [], calendar, calendarElement, refreshSequence = 0, responseState, sending = false, listDay = '', loaded = false, eventSignature = '';
    const filePickers = new WeakMap();
    const extensions = /\.(pdf|docx?|xlsx?|pptx?|txt|zip|png|jpe?g|webp)$/i;

    function picker(input, list) {
        if (filePickers.has(input)) return filePickers.get(input);
        let files = [];
        const render = () => {
            list.replaceChildren();
            files.forEach((file, index) => {
                const row = document.createElement('div'); row.className = 'calendar-selected-file';
                const name = document.createElement('span'); name.textContent = `${file.name} · ${formatSize(file.size)}`;
                const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'btn btn-sm btn-outline-secondary';
                remove.textContent = 'Gỡ'; remove.setAttribute('aria-label', `Gỡ ${file.name}`);
                remove.onclick = () => { files.splice(index, 1); render(); input.dispatchEvent(new Event('input', {bubbles: true})); };
                row.append(name, remove); list.append(row);
            });
        };
        input.addEventListener('change', () => {
            for (const file of input.files) {
                if (!files.some(item => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified)) files.push(file);
            }
            input.value = ''; render();
        });
        const controller = {clear() {files = []; input.value = ''; render();}, get: () => [...files],
            validate() {
                if (files.length > 5) return 'Chỉ được đính kèm tối đa 5 tệp. Hãy gỡ bớt tệp.';
                if (files.some(file => !extensions.test(file.name))) return 'Định dạng tệp không được hỗ trợ.';
                if (files.some(file => !file.size)) return 'Tệp đính kèm đang rỗng.';
                if (files.some(file => file.size > 3 * 1024 * 1024)) return 'Mỗi tệp đính kèm tối đa 3 MB.';
                if (files.reduce((sum, file) => sum + file.size, 0) > 3 * 1024 * 1024) return 'Tổng dung lượng tệp đính kèm tối đa 3 MB.';
                return '';
            }};
        filePickers.set(input, controller); return controller;
    }
    window.CalendarFiles = {picker};

    async function showModal(id) {
        for (const modal of document.querySelectorAll('.modal.show')) {
            if (modal.id === id) continue;
            await new Promise(resolve => {
                modal.addEventListener('hidden.bs.modal', resolve, {once: true});
                bootstrap.Modal.getOrCreateInstance(modal).hide();
            });
        }
        bootstrap.Modal.getOrCreateInstance(byId(id)).show();
    }
    function badge(event) {
        return `<span class="badge bg-${colors[event.status] || 'primary'}">${esc(labels[event.status] || 'Sự kiện')}</span>`;
    }
    function filterRows(filter, query = '') {
        const term = query.trim().toLocaleLowerCase('vi');
        return events.filter(event => {
            if (filter === 'upcoming' && (['rejected', 'cancelled'].includes(event.status) || parseDate(event.end || event.start) < new Date())) return false;
            if (filter === 'awaiting' && !event.can_respond) return false;
            if (!['all', 'upcoming', 'awaiting'].includes(filter) && event.status !== filter) return false;
            return !term || [event.title, event.topic_title, event.group_name, event.organizer_name].join(' ').toLocaleLowerCase('vi').includes(term);
        }).sort((a, b) => filter === 'upcoming' || filter === 'awaiting' ? parseDate(a.start) - parseDate(b.start) : parseDate(b.start) - parseDate(a.start));
    }
    function renderRows(container, rows) {
        container.innerHTML = rows.length ? rows.map(event => `<button type="button" class="calendar-list-item" data-calendar-event="${esc(event.id)}">
            <span class="d-flex flex-wrap align-items-center gap-2 mb-2">${badge(event)}${event.can_respond ? '<span class="small text-primary fw-bold">Chờ bạn phản hồi</span>' : ''}</span>
            <strong class="d-block">${esc(event.title || 'Sự kiện')}</strong><span class="small text-muted d-block mt-1">${esc(formatDate(event.start))}</span>
            ${event.group_name ? `<span class="small d-block mt-1">${esc(event.group_name)}</span>` : ''}
            ${event.topic_title ? `<span class="small text-muted d-block mt-1">${esc(event.topic_title)}</span>` : ''}</button>`).join('') : '<p class="text-muted small text-center py-4 mb-0">Không có lịch hoặc sự kiện phù hợp.</p>';
        container.querySelectorAll('[data-calendar-event]').forEach(button => button.onclick = () => openDetail(button.dataset.calendarEvent));
    }
    function renderLists() {
        if (byId('calendarEventList')) {
            const rows = filterRows(byId('calendarEventFilter').value);
            renderRows(byId('calendarEventList'), rows.slice(0, 5));
            byId('calendarEventCount').textContent = rows.length > 5 ? `Đang hiển thị 5 / ${rows.length} lịch. Xem danh sách đầy đủ để xem thêm.` : `${rows.length} lịch / sự kiện`;
        }
        if (byId('calendarFullList')) {
            const rows = filterRows(byId('calendarListFilter').value, byId('calendarListSearch').value).filter(row => !listDay || row.start?.slice(0,10) === listDay);
            renderRows(byId('calendarFullList'), rows);
            byId('calendarListCount').textContent = `${rows.length} lịch / sự kiện`;
        }
    }
    async function refresh() {
        const sequence = ++refreshSequence;
        try {
            const response = await fetch('/api/calendar/events');
            const data = await response.json();
            if (!response.ok) throw Error(data.error || 'Không tải được danh sách lịch.');
            if (sequence !== refreshSequence) return;
            if (!Array.isArray(data)) throw Error('Không tải được danh sách lịch.');
            events = data; loaded = true; window.studentCalEvents = events;
            const signature = JSON.stringify(events);
            if (calendar && signature !== eventSignature) calendar.batchRendering(() => {
                calendar.removeAllEventSources();
                calendar.addEventSource(events.filter(event => !['rejected', 'cancelled'].includes(event.status)));
            });
            eventSignature = signature;
            byId('calendarLiveError')?.remove();
            renderLists();
        } catch (error) {
            if (sequence !== refreshSequence) return;
            if (loaded) {
                let status=byId('calendarLiveError');
                if(!status){status=document.createElement('p');status.id='calendarLiveError';status.className='small text-warning mt-2';status.setAttribute('role','status');byId('calendarEventCount')?.after(status);}
                status.textContent='Chưa cập nhật được lịch mới. Các lịch đã tải vẫn được giữ lại.';
                return;
            }
            for (const id of ['calendarEventList', 'calendarFullList']) {
                if (!byId(id)) continue;
                byId(id).innerHTML = `<p class="text-danger small" role="alert">${esc(error.message)}</p><button type="button" class="btn btn-outline-primary btn-sm" data-calendar-retry>Thử lại</button>`;
                byId(id).querySelector('[data-calendar-retry]').onclick = refresh;
            }
            if (byId('calendarEventCount')) byId('calendarEventCount').textContent = '';
        }
    }
    async function init(elementId) {
        const element = byId(elementId); if (!element) return;
        if(calendar && (!calendarElement?.isConnected || calendarElement!==element)){calendar.destroy();calendar=null;eventSignature='';}
        if (!calendar) {
            try {
                element.textContent='Đang tải lịch...';
                await loadResearchCalendar();
                if (!calendar) {element.replaceChildren();calendar = createResearchCalendar(element, {
                    dateClick: info => ResearchSchedule.open({date: info.dateStr.slice(0, 10)}),
                    eventClick: info => openDetail(info.event.id),
                    moreLinkClick: 'popover'
                });}
                calendarElement=element;eventSignature='';
                window[elementId === 'calendar' ? 'lecturerCalendar' : 'studentCalendarWidget'] = calendar;
            } catch (error) {element.textContent = error.message;const retry=document.createElement('button');retry.className='btn btn-outline-primary btn-sm ms-2';retry.textContent='Thử tải lại lịch';retry.onclick=()=>{element.replaceChildren();init(elementId);};element.append(retry);return;}
        }
        await refresh(); requestAnimationFrame(()=>calendar?.updateSize());
    }
    const filesHtml = files => files?.length ? `<div class="calendar-attachments mt-2">${files.filter(file => /^\/api\/calendar\/attachments\/\d+\/download$/.test(file.url)).map(file => `<a class="calendar-file-link" href="${esc(file.url)}"><i class="fa-solid fa-paperclip me-1" aria-hidden="true"></i>${esc(file.name)} <small>(${formatSize(file.size)})</small></a>`).join('')}</div>` : '';
    async function openDetail(id, event) {
        event?.stopPropagation();
        const row = events.find(item => String(item.id) === String(id)); if (!row) return;
        byId('calendarDetailTitle').textContent = row.title || 'Chi tiết sự kiện';
        byId('calendarDetailBody').innerHTML = `${badge(row)}<dl class="mt-3"><dt>Thời gian</dt><dd>${esc(formatDate(row.start))}${row.end && row.end !== row.start ? ' – ' + esc(formatDate(row.end)) : ''}</dd>
            ${row.group_name ? `<dt>Nhóm nghiên cứu</dt><dd>${esc(row.group_name)}</dd>` : ''}${row.topic_title ? `<dt>Đề tài</dt><dd>${esc(row.topic_title)}</dd>` : ''}${row.organizer_name ? `<dt>Người tạo</dt><dd>${esc(row.organizer_name)}</dd>` : ''}</dl>
            ${row.description ? `<h6>Nội dung trao đổi</h6><div class="rich-text border rounded-3 p-3 mb-3">${uiRichText(row.description)}</div>` : ''}
            ${filesHtml(row.attachments)}
            ${row.responses?.length ? `<h6 class="mt-4">Lịch sử phản hồi</h6>${row.responses.map(response => `<div class="border rounded-3 p-3 mt-2"><div class="d-flex flex-wrap gap-2"><strong>${esc(response.actor_name)}</strong><span>${esc(labels[response.status])}</span></div><small class="text-muted">${esc(formatDate(response.created_at))}</small>${response.reason ? `<div class="rich-text mt-2">${uiRichText(response.reason)}</div>` : ''}${filesHtml(response.attachments)}</div>`).join('')}` : ''}`;
        const footer = byId('calendarDetailActions'); footer.replaceChildren();
        const action = (text, className, status) => {
            const button = document.createElement('button'); button.type = 'button'; button.className = `btn ${className}`; button.textContent = text;
            button.onclick = () => openResponse(row.id, status); footer.append(button);
        };
        if (row.can_respond) {action('Đồng ý', 'btn-success', 'approved'); action('Từ chối', 'btn-outline-danger', 'rejected');}
        if (row.can_cancel) action('Hủy lịch hẹn', 'btn-outline-danger', 'cancelled');
        const close = document.createElement('button'); close.type = 'button'; close.className = 'btn btn-light ms-auto'; close.textContent = 'Đóng'; close.dataset.bsDismiss = 'modal'; footer.append(close);
        await showModal('modalCalendarEventDetail');
    }
    async function openResponse(id, status, event) {
        event?.stopPropagation(); if (sending) return;
        const row = events.find(item => String(item.id) === String(id)); if (!row) return;
        const action = {approved: 'Đồng ý lịch hẹn', rejected: 'Từ chối lịch hẹn', cancelled: 'Hủy lịch hẹn'}[status];
        if (!action || (status === 'cancelled' ? !row.can_cancel : !row.can_respond)) return;
        responseState = {id, status};
        byId('calendarResponseForm').reset(); byId('calendarResponseReason').value = '';
        RichText.mount(byId('calendarResponseForm'));
        picker(byId('calendarResponseFiles'), byId('calendarResponseFileList')).clear();
        byId('calendarResponseTitle').textContent = action;
        byId('calendarResponseSummary').textContent = `${row.title} · ${formatDate(row.start)}`;
        byId('calendarResponseReasonLabel').textContent = status === 'rejected' ? 'Lý do từ chối (bắt buộc)' : 'Nội dung phản hồi (không bắt buộc)';
        const editor = byId('calendarResponseReason-editor');
        editor?.setAttribute('aria-label', byId('calendarResponseReasonLabel').textContent);
        editor?.setAttribute('aria-required', status === 'rejected' ? 'true' : 'false');
        editor?.setAttribute('aria-describedby', 'calendarResponseError');
        byId('calendarResponseSubmit').textContent = action; byId('calendarResponseError').textContent = '';
        await showModal('modalCalendarResponse');
    }
    async function submitResponse(event) {
        event.preventDefault(); if (sending || !responseState) return;
        const error = byId('calendarResponseError'); error.textContent = '';
        if (!RichText.validate(event.target)) return;
        const reason = byId('calendarResponseReason').value;
        const text = document.createElement('div'); text.innerHTML = uiRichText(reason);
        if (responseState.status === 'rejected' && !text.textContent.trim()) {error.textContent = 'Vui lòng nhập lý do từ chối.'; return;}
        const files = picker(byId('calendarResponseFiles'), byId('calendarResponseFileList'));
        const fileError = files.validate(); if (fileError) {error.textContent = fileError; return;}
        const body = new FormData(); body.set('status', responseState.status); body.set('reason', reason);
        files.get().forEach(file => body.append('files', file));
        sending = true;
        const controls = byId('modalCalendarResponse').querySelectorAll('.modal-header button, .modal-footer button'); controls.forEach(button => button.disabled = true);
        try {
            const response = await fetch(`/api/calendar/events/${responseState.id}/status`, {method: 'PUT', body});
            const data = await response.json().catch(() => ({}));
            if (!response.ok) throw Error(data.error || 'Không gửi được phản hồi. Vui lòng thử lại.');
            bootstrap.Modal.getInstance(byId('modalCalendarResponse')).hide();
            window.showToast?.('Đã lưu phản hồi lịch hẹn.',responseState.status==='rejected'?'rejected':'success'); await refresh();
        } catch (problem) {error.textContent = problem.message;}
        finally {sending = false; controls.forEach(button => button.disabled = false);}
    }
    function openList({day = ''} = {}) {
        listDay = day;
        byId('calendarListTitle').textContent = day ? `Lịch ngày ${day.split('-').reverse().join('/')}` : 'Danh sách lịch & sự kiện';
        byId('calendarListFilter').value = day ? 'all' : byId('calendarEventFilter')?.value || 'all';
        byId('calendarListSearch').value = ''; renderLists(); showModal('modalCalendarList');
    }
    document.addEventListener('DOMContentLoaded', () => {
        byId('calendarEventFilter')?.addEventListener('change', renderLists);
        byId('calendarListFilter')?.addEventListener('change', renderLists);
        byId('calendarListSearch')?.addEventListener('input', renderLists);
        byId('calendarResponseForm')?.addEventListener('submit', submitResponse);
        byId('calendarResponseForm')?.addEventListener('input', () => {byId('calendarResponseError').textContent = '';});
    });
    window.CalendarWorkspace = {init, refresh, openDetail, openResponse, openList};
    window.initStudentCalendar = () => init('studentCalendar');
    window.loadStudentCalendarEvents = () => init('studentCalendar');
    setInterval(()=>{
        if(document.hidden)return;
        const element=byId('studentCalendar') || byId('calendar');
        if(element && !element.closest('.hidden'))init(element.id);
    },8000);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){const element=byId('studentCalendar')||byId('calendar');if(element&&!element.closest('.hidden'))init(element.id);}});
    window.openStudentEventDetail = openDetail;
    window.showStudentDayEvents = (day, event) => {event?.stopPropagation(); openList({day});};
    window.respondToMeeting = openResponse;
    window.cancelStudentMeeting = window.revokeMeeting = (id, event) => openResponse(id, 'cancelled', event);
})();
