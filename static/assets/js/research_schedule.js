(() => {
    const root = () => document.getElementById('modalScheduleMeeting');
    const input = id => document.getElementById(id);
    const localDate = date => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
    let loading = 0, submitting = false, topicCount = 0, conflictSequence = 0, conflictTimer;
    const files = () => CalendarFiles.picker(input('meetingFiles'), input('meetingFileList'));
    const multipleGroups = () => Boolean(input('meetingGroupOptions')) && input('scheduleKind').value === 'meeting';
    const selectedGroups = () => Array.from(input('meetingGroupOptions').querySelectorAll('input:checked'), box => box.value);
    function syncGroups() {
        const count = selectedGroups().length;
        const all = input('meetingAllGroups');
        all.checked = topicCount > 0 && count === topicCount;
        all.indeterminate = count > 0 && count < topicCount;
        all.disabled = !topicCount;
    }
    async function checkConflict() {
        const sequence = ++conflictSequence;
        const warning = root().querySelector('[data-schedule-warning]');
        warning.hidden = true;
        const firstTopic = multipleGroups() ? selectedGroups()[0] : input('meetingTopicId').value;
        if (input('scheduleKind').value !== 'meeting' || !firstTopic || !input('meetingDate').value || !input('meetingStartTime').value || !input('meetingEndTime').value) return;
        const start = `${input('meetingDate').value}T${input('meetingStartTime').value}`;
        const end = `${input('meetingDate').value}T${input('meetingEndTime').value}`;
        if (end <= start) return;
        try {
            const query = new URLSearchParams({topic_id: firstTopic, start_time: start, end_time: end});
            const response = await fetch('/api/calendar/conflicts?' + query);
            const data = await response.json();
            if (sequence !== conflictSequence || !root().classList.contains('show')) return;
            warning.hidden = false;
            warning.textContent = response.ok ? (data.conflict ? 'Khung giờ này trùng lịch của nhóm hoặc giảng viên. Bạn vẫn có thể gửi lịch hẹn; hãy trao đổi để thống nhất thời gian.' : '') : 'Chưa kiểm tra được trùng lịch. Bạn vẫn có thể gửi lịch hẹn.';
            if (response.ok && !data.conflict) warning.hidden = true;
        } catch (error) {
            if (sequence !== conflictSequence) return;
            warning.hidden = false; warning.textContent = 'Chưa kiểm tra được trùng lịch. Bạn vẫn có thể gửi lịch hẹn.';
        }
    }
    function updateKind() {
        const reminder = input('scheduleKind').value === 'reminder';
        root().querySelector('[data-single-topic]').hidden = multipleGroups();
        if (input('meetingGroupOptions')) root().querySelector('[data-meeting-groups]').hidden = reminder;
        input('meetingTopicId').disabled = multipleGroups() || !topicCount;
        root().querySelector('[data-schedule-end]').hidden = reminder;
        root().querySelector('[data-schedule-description]').hidden = reminder;
        root().querySelector('[data-schedule-files]').hidden = reminder;
        root().querySelector('[data-schedule-warning]').hidden = true;
        input('meetingEndTime').required = !reminder;
        for (const id of ['meetingStartTime','meetingEndTime']) {
            input(id).min = reminder ? '' : '07:30'; input(id).max = reminder ? '' : '17:30';
        }
        root().querySelector('[data-schedule-start-label]').textContent = reminder ? 'Giờ đến hạn' : 'Giờ bắt đầu';
        root().querySelector('[data-schedule-help]').textContent = reminder ? 'Nhắc hẹn được hiển thị trong lịch của nhóm.' :
            `Cuộc họp trong giờ 07:30–17:30. ${root().dataset.scheduleRole === 'lecturer' ? 'Sinh viên trong nhóm' : 'Giảng viên hướng dẫn'} sẽ nhận yêu cầu để đồng ý hoặc từ chối.`;
        input('btnSubmitMeeting').textContent = reminder ? 'Tạo nhắc hẹn' : 'Gửi lịch hẹn';
    }
    async function open({kind = 'meeting', date} = {}) {
        const modal = root();if (!modal || submitting) return;
        const sequence = ++loading;
        input('formStudentScheduleMeeting').reset();
        input('meetingDesc').value = '';
        window.RichText?.mount(input('formStudentScheduleMeeting'));
        files().clear(); ++conflictSequence;
        input('scheduleKind').value = kind === 'reminder' && modal.dataset.scheduleRole === 'lecturer' ? 'reminder' : 'meeting';
        const tomorrow = new Date();tomorrow.setDate(tomorrow.getDate()+1);
        input('meetingDate').min = localDate(new Date());input('meetingDate').value = date || localDate(tomorrow);
        root().querySelector('[data-schedule-error]').textContent = '';
        input('btnSubmitMeeting').disabled = true;input('meetingTopicId').disabled = true;topicCount = 0;
        const status = root().querySelector('[data-schedule-topics-status]');status.textContent = 'Đang tải đề tài…';
        input('meetingTopicId').replaceChildren(new Option('Chọn đề tài',''));
        input('meetingGroupOptions')?.replaceChildren();
        if (input('meetingAllGroups')) syncGroups();
        updateKind();bootstrap.Modal.getOrCreateInstance(modal).show();
        try {
            const response = await fetch('/api/calendar/topics');if (!response.ok) throw Error('Không tải được danh sách đề tài.');
            const rows = await response.json();if (sequence !== loading) return;
            topicCount = rows.length;
            for (const row of rows) {
                input('meetingTopicId').add(new Option(row.label, row.id));
                if (!input('meetingGroupOptions')) continue;
                const label = document.createElement('label');
                label.className = 'd-flex align-items-center gap-2 py-1';
                const box = document.createElement('input');
                box.type = 'checkbox'; box.value = row.id; box.checked = rows.length === 1;
                label.append(box, document.createTextNode([row.group_name, row.label].filter(Boolean).join(' · ')));
                input('meetingGroupOptions').append(label);
            }
            if (input('meetingAllGroups')) syncGroups();
            if (rows.length === 1) input('meetingTopicId').value = rows[0].id;
            status.textContent = rows.length ? '' : 'Bạn chưa có đề tài đã được phê duyệt và phân công để tạo lịch.';
            input('meetingTopicId').disabled = multipleGroups() || !rows.length;input('btnSubmitMeeting').disabled = !rows.length;
            checkConflict();
        } catch(error) {if (sequence === loading) status.textContent = error.message;}
    }
    async function submit() {
        if (submitting || !topicCount) return;
        const form = input('formStudentScheduleMeeting');
        if (!form.reportValidity() || (window.RichText && !RichText.validate(form))) return;
        const reminder = input('scheduleKind').value === 'reminder';
        const start = `${input('meetingDate').value}T${input('meetingStartTime').value}`;
        const end = `${input('meetingDate').value}T${input('meetingEndTime').value}`;
        const error = root().querySelector('[data-schedule-error]');error.textContent = '';
        if (multipleGroups() && !selectedGroups().length) {error.textContent = 'Vui lòng chọn ít nhất một nhóm nhận lịch.';input('meetingAllGroups').focus();return;}
        const fileError = reminder ? '' : files().validate();
        if (fileError) {error.textContent = fileError; return;}
        if (new Date(start) <= new Date()) {error.textContent = 'Thời gian phải sau thời điểm hiện tại.';return;}
        if (!reminder && new Date(end) <= new Date(start)) {error.textContent = 'Giờ kết thúc phải sau giờ bắt đầu.';return;}
        submitting = true;input('btnSubmitMeeting').disabled = true;input('btnSubmitMeeting').textContent = 'Đang gửi…';
        try {
            const topic = Number(input('meetingTopicId').value), title = input('meetingTitle').value.trim();
            const body = new FormData();
            for (const [key, value] of Object.entries({topic_id:topic, title, description:input('meetingDesc').value, start_time:start, end_time:end})) body.set(key, value);
            if (multipleGroups()) {
                body.delete('topic_id');
                selectedGroups().forEach(id => body.append('topic_ids', id));
            }
            files().get().forEach(file => body.append('files', file));
            const response = await fetch(reminder ? `/api/topics/${topic}/milestones` : '/api/calendar/events', {
                method: 'POST', ...(reminder ? {headers: {'Content-Type':'application/json'}, body: JSON.stringify({name:title, deadline:start})} : {body})});
            const data = await response.json();if (!response.ok) throw Error(data.error || 'Không thể lưu lịch.');
            bootstrap.Modal.getInstance(root()).hide();
            if (data.warning) Swal.fire({title: 'Đã gửi lịch hẹn', text: data.warning, icon: 'warning', confirmButtonText: 'Đã hiểu'});
            else if (multipleGroups()) window.showToast?.(`Đã gửi lịch hẹn đến ${data.meeting_ids.length} nhóm để xác nhận.`);
            else window.showToast?.(reminder ? 'Đã tạo nhắc hẹn.' : 'Đã gửi lịch hẹn để xác nhận.');
            await window.CalendarWorkspace?.refresh();
        } catch(problem) {error.textContent = problem.message;}
        finally {submitting = false;input('btnSubmitMeeting').disabled = !topicCount;updateKind();}
    }
    window.ResearchSchedule = {open, updateKind, submit};
    window.openStudentScheduleModal = date => open({date});
    window.submitStudentMeetingRequest = window.submitLecturerMeeting = submit;
    document.addEventListener('DOMContentLoaded', () => {
        root()?.addEventListener('change', event => {
            if (event.target.closest('[data-meeting-groups]')) {
                if (event.target.id === 'meetingAllGroups') {
                    for (const box of input('meetingGroupOptions').querySelectorAll('input')) box.checked = event.target.checked;
                }
                syncGroups();
            } else if (!['meetingTopicId', 'meetingDate', 'meetingStartTime', 'meetingEndTime', 'scheduleKind'].includes(event.target.id)) return;
            ++conflictSequence; clearTimeout(conflictTimer); conflictTimer = setTimeout(checkConflict, 200);
        });
        root()?.addEventListener('hidden.bs.modal', () => {++conflictSequence; clearTimeout(conflictTimer);});
    });
})();
