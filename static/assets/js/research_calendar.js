// Shared calendar presentation; each role supplies its own scheduling actions.
window.loadResearchCalendar = function () {
    if (window.FullCalendar) return Promise.resolve();
    if (!window._researchCalendarLoading) {
        window._researchCalendarLoading = new Promise((resolve, reject) => {
            const script = document.createElement('script');
            script.src = window.RESEARCH_CALENDAR_ASSET || '/static/assets/vendor/fullcalendar/index.global.min.js';
            const fail = () => {
                clearTimeout(timeout);
                script.remove(); window._researchCalendarLoading = null;
                reject(new Error('Không tải được lịch. Vui lòng thử lại.'));
            };
            const timeout=setTimeout(fail,12000);
            script.onload = () => {clearTimeout(timeout);if(window.FullCalendar)resolve();else fail();};
            script.onerror = fail;
            document.head.append(script);
        });
    }
    return window._researchCalendarLoading;
};
window.createResearchCalendar = function (element, actions = {}) {
    const calendar = new FullCalendar.Calendar(element, {
        initialView: 'dayGridMonth', locale: 'vi', firstDay: 1,
        headerToolbar: {left: 'prev,next today', center: 'title', right: 'dayGridMonth,timeGridWeek'},
        buttonText: {today: 'Hôm nay', month: 'Tháng', week: 'Tuần'},
        allDayText: 'Cả ngày', noEventsText: 'Không có sự kiện', moreLinkText: count => `+${count} sự kiện`,
        height: '100%', expandRows: true, dayMaxEvents: 2, fixedWeekCount: false,
        slotMinTime: '06:00:00', slotMaxTime: '22:00:00', nowIndicator: true,
        eventTimeFormat: {hour: '2-digit', minute: '2-digit', hour12: false},
        eventContent(arg) {
            const colors = {pending: '#b45309', approved: '#15803d', milestone: '#dc2626', rejected: '#64748b'};
            const node = document.createElement('div'); node.className = 'research-calendar-event';
            node.style.backgroundColor = colors[arg.event.extendedProps.status] || '#6366f1';
            node.textContent = `${arg.timeText ? arg.timeText + ' · ' : ''}${arg.event.title}`;
            node.title = node.textContent;
            return {domNodes: [node]};
        },
        ...actions
    });
    element.classList.add('research-calendar');
    calendar.render();
    let frame;
    const observer = new ResizeObserver(() => {
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => { if (element.getBoundingClientRect().width) calendar.updateSize(); });
    });
    observer.observe(element);
    const destroy=calendar.destroy.bind(calendar);
    calendar.destroy=()=>{observer.disconnect();cancelAnimationFrame(frame);destroy();};
    return calendar;
};
