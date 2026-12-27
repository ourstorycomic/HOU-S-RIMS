(() => {
    const root = () => document.getElementById('modalScheduleMeeting');
    const input = id => document.getElementById(id);
    const localDate = date => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
    let loading = 0, submitting = false, topicCount = 0;
    function updateKind() {
        const reminder = input('scheduleKind').value === 'reminder';
        root().querySelector('[data-schedule-end]').hidden = reminder;
        root().querySelector('[data-schedule-description]').hidden = reminder;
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
        input('scheduleKind').value = kind === 'reminder' && modal.dataset.scheduleRole === 'lecturer' ? 'reminder' : 'meeting';
        const tomorrow = new Date();tomorrow.setDate(tomorrow.getDate()+1);
        input('meetingDate').min = localDate(new Date());input('meetingDate').value = date || localDate(tomorrow);
        root().querySelector('[data-schedule-error]').textContent = '';
        input('btnSubmitMeeting').disabled = true;input('meetingTopicId').disabled = true;topicCount = 0;
        const status = root().querySelector('[data-schedule-topics-status]');status.textContent = 'Đang tải đề tài…';
        input('meetingTopicId').replaceChildren(new Option('Chọn đề tài',''));
        updateKind();bootstrap.Modal.getOrCreateInstance(modal).show();
        try {
            const response = await fetch('/api/calendar/topics');if (!response.ok) throw Error('Không tải được danh sách đề tài.');
            const rows = await response.json();if (sequence !== loading) return;
            topicCount = rows.length;
            for (const row of rows) input('meetingTopicId').add(new Option(row.label, row.id));
            if (rows.length === 1) input('meetingTopicId').value = rows[0].id;
            status.textContent = rows.length ? '' : 'Bạn chưa có đề tài đã được phê duyệt và phân công để tạo lịch.';
            input('meetingTopicId').disabled = !rows.length;input('btnSubmitMeeting').disabled = !rows.length;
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
        if (new Date(start) <= new Date()) {error.textContent = 'Thời gian phải sau thời điểm hiện tại.';return;}
        if (!reminder && new Date(end) <= new Date(start)) {error.textContent = 'Giờ kết thúc phải sau giờ bắt đầu.';return;}
        submitting = true;input('btnSubmitMeeting').disabled = true;input('btnSubmitMeeting').textContent = 'Đang gửi…';
        try {
            const topic = Number(input('meetingTopicId').value), title = input('meetingTitle').value.trim();
            const response = await fetch(reminder ? `/api/topics/${topic}/milestones` : '/api/calendar/events', {
                method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(reminder ?
                    {name:title, deadline:start} : {topic_id:topic,title,description:input('meetingDesc').value,start_time:start,end_time:end})});
            const data = await response.json();if (!response.ok) throw Error(data.error || 'Không thể lưu lịch.');
            bootstrap.Modal.getInstance(root()).hide();
            window.showToast?.(reminder ? 'Đã tạo nhắc hẹn.' : 'Đã gửi lịch hẹn để xác nhận.');
            window.lecturerCalendar?.refetchEvents();await window.loadStudentCalendarEvents?.();
        } catch(problem) {error.textContent = problem.message;}
        finally {submitting = false;input('btnSubmitMeeting').disabled = !topicCount;updateKind();}
    }
    window.ResearchSchedule = {open, updateKind, submit};
    window.openStudentScheduleModal = date => open({date});
    window.submitStudentMeetingRequest = window.submitLecturerMeeting = submit;
})();
