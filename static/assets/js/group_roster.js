/* Confirmed members and invitation responses use separate views. */
(function(){
    const confirmed=member=>['accepted','joined'].includes(member.status)||member.is_leader;
    function renderHistory(container,members,onRetry){
        if(!container)return;
        const rows=members.filter(member=>!confirmed(member));
        const count=container.querySelector('[data-invitation-count]');if(count)count.textContent=String(rows.length);
        const body=container.querySelector('[data-invitation-items]');if(!body)return;
        body.replaceChildren();
        if(!rows.length){const empty=document.createElement('p');empty.className='text-muted small mb-0';empty.textContent='Chưa có lời mời đang chờ hoặc bị từ chối.';body.append(empty);return;}
        const pages=Math.max(1,Math.ceil(rows.length/10)),page=Math.min(pages,Math.max(1,Number(container.dataset.invitationPage)||1));
        container.dataset.invitationPage=String(page);
        for(const member of rows.slice((page-1)*10,page*10)){
            const declined=['rejected','declined'].includes(member.status);
            const card=document.createElement('div');card.className='invitation-history-row';card.dataset.invitationStudentId=Number(member.id);
            const text=document.createElement('div'),name=document.createElement('strong'),status=document.createElement('span');
            name.textContent=member.full_name||member.name||'Sinh viên';text.append(name);
            const code=document.createElement('small');code.textContent=member.student_id||member.code||'';text.append(code);
            status.className='badge '+(declined?'bg-danger-subtle text-danger':'bg-warning-subtle text-warning-emphasis');
            status.textContent=declined?'Đã từ chối':'Đang chờ phản hồi';text.append(status);
            if(declined && member.reason){const reason=document.createElement('p');reason.textContent=member.reason;text.append(reason);}
            card.append(text);
            const actions=document.createElement('div');actions.className='invitation-history-actions';
            if(Number(member.id)>0){const profile=document.createElement('a');profile.className='btn btn-outline-secondary btn-sm';profile.href='/profile/'+Number(member.id);profile.textContent='Xem hồ sơ';actions.append(profile);}
            if(declined && onRetry){const retry=document.createElement('button');retry.type='button';retry.className='btn btn-outline-primary btn-sm';retry.dataset.reinviteId=Number(member.id);retry.textContent='Mời lại';retry.onclick=()=>onRetry(member,retry);actions.append(retry);}
            card.append(actions);
            body.append(card);
        }
        if(pages>1){const nav=document.createElement('nav');nav.dataset.invitationPages='';body.append(nav);PortalPagination.render(nav,{page,pages,total:rows.length,perPage:10,onPage:next=>{container.dataset.invitationPage=String(next);renderHistory(container,members,onRetry);}});}
    }
    window.GroupRoster={confirmed,renderHistory,count:members=>1+members.filter(confirmed).length};
})();
