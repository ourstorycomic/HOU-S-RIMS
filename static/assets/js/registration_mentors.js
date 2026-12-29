(() => {
    window.refreshMentorDirectorySelection = function () {
        const view=document.getElementById('view-s-mentors');if(!view)return;
        const topic=window.hasRegisteredTopic ? (window.currentMyTopic || JSON.parse(view.dataset.directoryTopic || 'null')) : null;
        const context=window.currentRegistrationContext;
        const locked=!!(topic && (['faculty_pending','approved'].includes(topic.status) || topic.council_id));
        const unavailable=context && (!context.batch_id || (!topic && context.error));
        const notice=document.getElementById('mentorRegisteredTopicNotice');
        if(notice){
            notice.classList.toggle('d-none',!topic);
            notice.querySelector('[data-mentor-selection-title]').textContent=locked?'Giảng viên đã đồng ý hướng dẫn':topic?.status==='rejected'?'Yêu cầu hướng dẫn đã bị từ chối':'Đang chờ giảng viên phản hồi';
            notice.querySelector('[data-mentor-selection-note]').textContent=locked?'Nhóm đã chuyển phê duyệt. Nếu cần thay đổi GVHD, hãy liên hệ Khoa.':'Bạn có thể chọn GVHD ngay dưới đây để gửi lại yêu cầu hoặc chuyển sang giảng viên khác.';
            const icon=notice.querySelector('[data-mentor-selection-icon]');if(icon)icon.className=locked?'fa-solid fa-circle-check':topic?.status==='rejected'?'fa-solid fa-circle-xmark':'fa-regular fa-clock';
        }
        for(const link of view.querySelectorAll('[data-directory-mentor-id]')){
            const id=Number(link.dataset.directoryMentorId),full=Number(link.dataset.directoryLoad)>=Number(link.dataset.directoryQuota);
            const current=topic && Number(topic.mentor_id)===id && topic.status!=='rejected';
            link.classList.toggle('d-none',locked);
            const disabled=!!(full || current || unavailable);
            link.classList.toggle('disabled',disabled);link.setAttribute('aria-disabled',String(disabled));
            link.textContent=current?'Đang chờ phản hồi':full?'Đã đủ nhóm':topic?.status==='rejected'&&Number(topic.mentor_id)===id?'Gửi lại yêu cầu':'Chọn GVHD';
            if(disabled){link.removeAttribute('href');link.tabIndex=-1;}
            else{link.href=`/student/register?mentor_id=${id}${topic?'&change_topic_id='+Number(topic.id):''}`;link.removeAttribute('tabindex');}
        }
    };
    let directoryLoadsFetching=false,directoryLoadsPending=false,directoryLoadsAt=0,directoryLoadTopic='';
    window.refreshMentorDirectoryLoads = async function(force=false){
        const view=document.getElementById('view-s-mentors');if(!view || view.classList.contains('hidden'))return;
        if(directoryLoadsFetching){if(force)directoryLoadsPending=true;return;}
        const signature=JSON.stringify([window.currentMyTopic?.id,window.currentMyTopic?.status]);
        if(!force && signature===directoryLoadTopic && Date.now()-directoryLoadsAt<10000)return;
        directoryLoadsFetching=true;
        try{
            const response=await fetch('/api/mentors');if(!response.ok)return;
            const rows=await response.json();directoryLoadsAt=Date.now();directoryLoadTopic=signature;
            window.allMentorsList=rows.map(mentor=>({id:mentor.id,name:mentor.full_name,faculty:mentor.faculty,email:mentor.email,bio:mentor.bio,research_interests:mentor.research_interests,current_load:mentor.current_load,current_quota:mentor.quota}));
            for(const mentor of rows){
                const link=view.querySelector(`[data-directory-mentor-id="${mentor.id}"]`);if(link){link.dataset.directoryLoad=mentor.current_load;link.dataset.directoryQuota=mentor.quota;}
                const badge=link?.closest('.mentor-item')?.querySelector('.mentor-availability');
                if(badge){
                    const full=mentor.current_load>=mentor.quota;
                    badge.textContent=full?'Đã đủ chỉ tiêu':'Đang nhận nhóm';badge.style.color=full?'#64748b':'#166534';badge.style.backgroundColor=full?'#f8fafc':'#f0fdf4';
                }
                const load=view.querySelector(`[data-mentor-load="${mentor.id}"]`);if(load)load.textContent=`${mentor.current_load}/${mentor.quota} nhóm`;
                const pending=view.querySelector(`[data-mentor-awaiting="${mentor.id}"]`);if(pending)pending.textContent=`${mentor.awaiting_mentor || 0} yêu cầu chờ phản hồi`;
            }
            delete view.dataset.mentorLoadsUnavailable;
            window.refreshMentorDirectorySelection();
        }catch(error){view.dataset.mentorLoadsUnavailable='true';}
        finally{directoryLoadsFetching=false;if(directoryLoadsPending){directoryLoadsPending=false;window.refreshMentorDirectoryLoads(true);}}
    };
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
        window.refreshMentorDirectorySelection();window.refreshMentorDirectoryLoads();
        document.addEventListener('click',event=>{
            const link=event.target.closest('[data-directory-mentor-id]');if(!link)return;
            if(link.getAttribute('aria-disabled')==='true'){event.preventDefault();return;}
            window.saveRegistrationDraft?.(true);
        });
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
