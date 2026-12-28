(() => {
    let rankSequence = 0, pickerSequence = 0;
    const normalize = value => String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').toLowerCase();
    const selectedField = () => document.getElementById('registerMajorSelect')?.value || '';
    const filterFields = window.RESEARCH_DIRECTION_ALIASES || {};
    async function candidates(field) {
        const response = await fetch('/api/mentors?research_field=' + encodeURIComponent(field));
        if (!response.ok) throw Error('Không tải được gợi ý giảng viên.');
        return response.json();
    }
    window.updateRegistrationResearchSuggestions = async function(field = selectedField()) {
        const sequence = ++rankSequence, list = document.getElementById('regQuickMentorsList');
        if (!list) return;
        try {
            const rows = await candidates(field);
            if (sequence !== rankSequence) return;
            window.regResearchMatches = new Map(rows.map(row => [Number(row.id), row]));
            window.regRankedMentors = rows.map(row => ({mentor: window.allMentorsList.find(m => Number(m.id) === Number(row.id)),
                tag: row.research_interests.join(' · '), matchesResearch: row.matches_research, candidate: row})).filter(row => row.mentor);
            list.replaceChildren();
            for (const {mentor, tag, matchesResearch, candidate} of window.regRankedMentors.slice(0, 4)) {
                const card = document.createElement('div');card.className = 'border rounded-3 p-3 mb-2';
                const heading = document.createElement('a');heading.href = '/profile/' + mentor.id + '?from=registration';heading.textContent = mentor.name;heading.className = 'fw-semibold';
                heading.addEventListener('click', () => window.saveRegistrationDraft?.(true));
                const interests = document.createElement('p');interests.className = 'small text-muted mb-1';interests.textContent = tag || 'Chưa khai báo hướng nghiên cứu';
                const match = document.createElement('small');match.className = matchesResearch ? 'text-success' : 'text-muted';match.textContent = matchesResearch ? 'Cùng hướng nghiên cứu' : 'Khác hướng nghiên cứu – vẫn có thể chọn';
                const actions=document.createElement('div');actions.className='d-flex flex-wrap justify-content-between align-items-center gap-2 mt-2';
                const choose=document.createElement('button');choose.type='button';choose.className='btn btn-sm btn-primary';choose.dataset.quickMentorSelect=mentor.id;
                choose.disabled=candidate.current_load>=candidate.quota;choose.textContent=choose.disabled?'Đã đủ nhóm':'Chọn giảng viên';
                choose.addEventListener('click',()=>{
                    if(window._changeMentorForTopicId)window.selectRegMentorFromModal(mentor.id,mentor.name,mentor.faculty,mentor.email,mentor.bio);
                    else window.selectRegMentor(mentor.id,mentor.name,mentor.faculty,mentor.email,mentor.bio);
                    document.getElementById('regSelectedMentorCard')?.scrollIntoView({block:'nearest'});
                });
                actions.append(match,choose);card.append(heading,interests,actions);list.append(card);
            }
            window.RegistrationMentorSearch?.refresh();
        } catch(error) {if (sequence === rankSequence) list.textContent = error.message;}
    };
    // Old call sites use these aliases; they refer only to the proposal's direction.
    window.onRegisterMajorChange = window.updateQuickMentorsByMajor = window.updateRegistrationResearchSuggestions;
    window.filterMentorsInPickerModal = async function() {
        const sequence = ++pickerSequence, key = document.getElementById('modalMentorFieldSelect')?.value || '';
        const query = normalize(document.getElementById('modalMentorSearchInput')?.value).trim();
        try {
            const rows = await candidates(filterFields[key] || key || selectedField());
            if (sequence !== pickerSequence) return;
            const cards = new Map([...document.querySelectorAll('.mentor-picker-card')].map(card => [Number(card.dataset.mentorId), card]));
            let visible = 0;
            for (const row of rows) {
                const card = cards.get(Number(row.id));if (!card) continue;
                card.parentElement.append(card);
                const all = document.getElementById('regShowAllMentors')?.checked;
                const matches = (all || row.matches_research) && (!query || normalize([row.full_name, row.email, ...row.research_interests].join(' ')).includes(query));
                card.classList.toggle('d-none', !matches);if (matches) visible++;
                let note = card.querySelector('[data-research-fit]');
                if (!note) {note = document.createElement('small');note.dataset.researchFit = '';card.append(note);}
                note.className = row.matches_research ? 'text-success' : 'text-muted';
                note.textContent = row.matches_research ? 'Cùng hướng nghiên cứu' : 'Khác hướng nghiên cứu – có thể xác nhận để chọn';
            }
            document.getElementById('modalMentorPickerEmpty')?.classList.toggle('d-none', visible > 0);
            const count = document.getElementById('modalMentorPickerCountText');if (count) count.textContent = `Hiển thị ${visible} giảng viên`;
        } catch(error) {window.showToast?.(error.message, 'error');}
    };
    document.addEventListener('DOMContentLoaded', () => {
        document.getElementById('modalMentorFieldSelect')?.addEventListener('change',()=>{const all=document.getElementById('regShowAllMentors');if(all)all.checked=false;window.filterMentorsInPickerModal();});
        const url = new URL(location.href), id = Number(url.searchParams.get('mentor_id'));
        if (!id || !location.pathname.endsWith('/register')) return;
        const mentor = (window.allMentorsList || []).find(row => Number(row.id) === id);
        const changeTopic = Number(url.searchParams.get('change_topic_id'));
        url.searchParams.delete('mentor_id');url.searchParams.delete('change_topic_id');history.replaceState(null, '', url);
        if (!mentor) return window.showToast?.('Không tìm thấy giảng viên đã chọn.', 'warning');
        if (changeTopic) {window._changeMentorForTopicId = changeTopic;window.selectRegMentorFromModal(mentor.id, mentor.name, mentor.faculty, mentor.email, mentor.bio);}
        else window.selectRegMentor(mentor.id, mentor.name, mentor.faculty, mentor.email, mentor.bio);
    });
})();
