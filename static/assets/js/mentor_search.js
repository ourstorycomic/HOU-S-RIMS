// Keep mentor suggestions attached to their search field, including on phones.
(() => {
    const root = document.getElementById('regMentorSearch');
    const input = document.getElementById('regDirectMentorInput');
    const list = document.getElementById('regMentorSuggestions');
    if (!root || !input || !list) return;
    const normalize = value => String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase().trim();
    let matches = [], active = -1, query = '';
    function close() {
        list.hidden = true;
        input.setAttribute('aria-expanded', 'false');
        input.removeAttribute('aria-activedescendant');
        active = -1;
    }
    function highlight(index) {
        active = index;
        const options = [...list.querySelectorAll('[role=option]')];
        options.forEach((option, i) => option.setAttribute('aria-selected', String(i === active)));
        if (options[active]) {
            input.setAttribute('aria-activedescendant', options[active].id);
            options[active].scrollIntoView({block: 'nearest'});
        } else input.removeAttribute('aria-activedescendant');
    }
    function choose(index) {
        const mentor = matches[index]?.mentor;
        if (!mentor) return;
        window.selectRegMentor(mentor.id, mentor.name, mentor.faculty, mentor.email, mentor.bio);
        close();
    }
    function render() {
        const ranked = window.regRankedMentors || (window.allMentorsList || []).map(mentor => ({mentor}));
        const term = normalize(query);
        matches = ranked.filter(({mentor, tag}) => normalize([mentor.name, mentor.email, mentor.bio, tag].join(' ')).includes(term));
        list.replaceChildren();
        matches.forEach(({mentor, tag}, index) => {
            const option = document.createElement('button');
            option.type = 'button'; option.tabIndex = -1; option.id = `regMentorOption-${mentor.id}`;
            option.setAttribute('role', 'option'); option.setAttribute('aria-selected', 'false');
            option.dataset.mentorId = mentor.id;
            const name = document.createElement('strong'); name.textContent = mentor.name;
            const specialty = document.createElement('small');
            specialty.textContent = tag && tag !== mentor.faculty ? tag : (mentor.bio || 'Xem thông tin giảng viên');
            option.append(name, specialty);
            option.addEventListener('pointerdown', event => event.preventDefault());
            option.addEventListener('click', () => choose(index));
            list.append(option);
        });
        if (!matches.length) {
            const empty = document.createElement('div');
            empty.className = 'reg-mentor-empty'; empty.setAttribute('role', 'status');
            empty.textContent = 'Không tìm thấy giảng viên phù hợp.'; list.append(empty);
        }
        active = -1; input.removeAttribute('aria-activedescendant');
        list.hidden = false; list.scrollTop = 0; input.setAttribute('aria-expanded', 'true');
    }
    input.addEventListener('focus', () => { query = ''; render(); });
    input.addEventListener('click', () => { if (list.hidden) render(); });
    input.addEventListener('input', () => { query = input.value; render(); });
    input.addEventListener('keydown', event => {
        if (event.isComposing) return;
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault(); if (list.hidden) render();
            if (matches.length) highlight(active < 0 ? (event.key === 'ArrowDown' ? 0 : matches.length - 1) : (active + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length);
        } else if (event.key === 'Enter' && !list.hidden) {
            event.preventDefault(); if (active >= 0) choose(active);
        } else if (event.key === 'Escape') close();
        else if (event.key === 'Tab') close();
    });
    root.addEventListener('focusout', event => { if (!root.contains(event.relatedTarget)) close(); });
    root.querySelector('.input-group button')?.addEventListener('click', close);
    document.addEventListener('pointerdown', event => { if (!root.contains(event.target)) close(); });
    window.RegistrationMentorSearch = {close, refresh() { if (!list.hidden) render(); }};
})();
