/* One presentation for notifications, inbox and read states across all roles. */
(function () {
    const records=new Map();let invitations=[];let currentFilter='all';let query='';let listSignature='';
    let selectedId=null,page=1,pages=1,total=0,unread=0,readCount=0,items=[],loadSequence=0,selectionSequence=0,searchTimer;
    let viewEntries=null,viewPromise=null,viewEpoch=0,sidebarScroll=0,snapshotGeneration=0,clearPending=false;const locallyRead=new Set(),pendingReads=new Map();
    const esc=window.uiText || (value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])));
    const arg=window.uiArgument || (value=>esc(JSON.stringify(value)));
    const ordered=items=>[...items].sort((a,b)=>Number(a.is_read)-Number(b.is_read)||(b.created_at_iso||'').localeCompare(a.created_at_iso||'')||b.id-a.id);
    function remember(items) {
        window._allNotifications=window._allNotifications||{};window._notifsMetadata=window._notifsMetadata||{};
        for(const item of items){if(locallyRead.has(Number(item.id)))item.is_read=true;records.set(Number(item.id),item);window._allNotifications[item.id]=item.content;window._notifsMetadata[item.id]=item.created_at;}
    }
    function row(item,fromAll=false) {
        const view=item.presentation || {title:'Thông báo',category:'Hệ thống',summary:''};
        return `<li><button type="button" class="notice-row ${item.is_read?'':'is-unread'} ${fromAll&&Number(item.id)===selectedId?'is-selected':''}" ${fromAll&&Number(item.id)===selectedId?'aria-current="true"':''} data-notif-id="${Number(item.id)}" onclick="readNotification(${Number(item.id)},null,${fromAll})"><span class="notice-row-top"><span class="notice-category">${esc(view.category)}</span>${item.is_read?'<span class="notice-read-label">Đã đọc</span>':'<span class="notice-unread-label">Chưa đọc</span>'}</span><span class="notice-row-title">${esc(view.title)}</span><span class="notice-row-summary">${esc(view.summary)}</span><time>${esc(item.created_at)}</time></button></li>`;
    }
    function inviteRow(item) {
        return `<li class="notice-row is-unread notice-invitation"><span class="notice-row-top"><span class="notice-category">Nhóm nghiên cứu</span><span class="notice-unread-label">Cần phản hồi</span></span><span class="notice-row-title">Lời mời tham gia nhóm</span><span class="notice-row-summary">${esc(item.leader_name)} mời bạn vào nhóm ${esc(item.group_name)}.</span><span class="notice-invite-actions"><button type="button" class="notice-button primary" onclick="handleGroupInvitation(${Number(item.group_id)},'accepted')">Đồng ý</button><button type="button" class="notice-button" onclick="handleGroupInvitation(${Number(item.group_id)},'rejected')">Từ chối</button></span></li>`;
    }
    function update(data) {
        if(clearPending)return;
        remember(data.notifications||[]);invitations=(data.invitations||[]).filter(item=>['pending','invited'].includes(item.status));
        const items=ordered(data.notifications||[]);
        const signature=JSON.stringify([items.map(item=>[item.id,item.is_read,item.presentation?.summary]),invitations]);
        const list=document.getElementById('notifDropdownList');
        if(list && signature!==listSignature){listSignature=signature;list.innerHTML=invitations.map(inviteRow).join('')+items.map(item=>row(item)).join('')||'<li class="notice-empty">Bạn chưa có thông báo.</li>';}
        document.querySelectorAll('[data-notice-panel]').forEach(panel=>{panel.innerHTML=items.slice(0,5).map(item=>row(item)).join('')||'<li class="notice-empty">Bạn chưa có thông báo.</li>';});
        if(document.getElementById('noticeInboxRows')){unread=Number(data.unread_notifs_count ?? unread);updateCounts();}
    }
    function detail(id,content,fromAll,createdAt) {
        return detailRecord(records.get(Number(id)),fromAll);
    }
    function detailRecord(record,fromAll=false,embedded=false) {
        const view=record?.presentation;
        if(!view)return '<div class="notice-empty">Đang tải thông báo…</div>';
        const metadata=(view.metadata||[]).map(item=>`<div><dt>${esc(item.label)}</dt><dd>${esc(item.value)}</dd></div>`).join('');
        const attachments=(view.attachments||[]).map(file=>{
            const name=uiAttachmentName(file.name);const extension=(name.split('.').pop()||'').toUpperCase().slice(0,5);
            return `<li><span class="notice-file-extension">${esc(extension)}</span><span class="notice-file-name">${esc(name)}</span><a class="notice-button" href="${esc(file.url)}" target="_blank" rel="noopener noreferrer">Tải về</a></li>`;
        }).join('');
        const actions=(view.actions||[]).map(action=>`<button type="button" class="notice-button primary" onclick="window.handleNotifActionClick(${arg(action.url)})">${esc(action.label)}</button>`).join('');
        return `<article class="${embedded?'notice-detail':'notice-shell'}"><header class="notice-header"><div class="notice-eyebrow">${esc(view.category)}</div>${embedded?'<button type="button" class="notice-link notice-mobile-back" onclick="Communications.backToList()">← Thông báo</button>':'<button type="button" class="notice-close" aria-label="Đóng thông báo" onclick="Swal.close()">×</button>'}<h2 id="noticeDetailTitle">${esc(view.title)}</h2><p class="notice-byline">${esc(view.sender)}${record.created_at?' · '+esc(record.created_at):''}</p></header><div class="notice-body">${metadata?'<dl class="notice-metadata">'+metadata+'</dl>':''}<div class="notice-rich-content">${view.body_html}</div>${attachments?'<section class="notice-attachments"><h3>Tài liệu đính kèm <span>('+view.attachments.length+')</span></h3><ul>'+attachments+'</ul></section>':''}<p id="noticeDetailFeedback" class="small text-danger" role="status"></p></div>${actions?'<footer class="notice-footer"><div>'+actions+'</div></footer>':''}</article>`;
    }

    function show(html,width=700) {
        return Swal.fire({html,showConfirmButton:false,showCloseButton:false,width,padding:0,background:'#fff',heightAuto:false,customClass:{popup:'notice-popup',htmlContainer:'notice-dialog-host',container:'notice-overlay'}});
    }
    function updateCounts(){
        const count=document.getElementById('noticeUnreadCount');if(count)count.textContent=unread;
        const read=document.getElementById('noticeReadCount');if(read)read.textContent=readCount;
        document.querySelectorAll('[data-notice-clear]').forEach(button=>{button.disabled=clearPending || unread+readCount===0;});
    }
    function renderInboxRows(){
        const container=document.getElementById('noticeInboxRows');if(!container)return;
        container.innerHTML=items.map(item=>row(item,true)).join('')||'<li class="notice-empty">Không có thông báo phù hợp.</li>';
        PortalPagination.render(document.getElementById('noticeInboxPages'),{page,pages,total,perPage:10,onPage:loadPage});
        updateCounts();
    }
    function selectFilter(value){
        currentFilter=['all','read','unread'].includes(value)?value:'all';
        document.querySelectorAll('[data-notice-filter]').forEach(button=>{
            const active=button.dataset.noticeFilter===currentFilter;button.classList.toggle('is-active',active);button.setAttribute('aria-pressed',String(active));
        });
    }
    function ensureView(){
        if(viewEntries)return Promise.resolve(viewEntries);
        if(!viewPromise){
            const epoch=viewEpoch,generation=snapshotGeneration;
            viewPromise=(async()=>{
                await Promise.allSettled([...pendingReads.values()]);
                const response=await fetch('/api/notifications/view');if(!response.ok)throw new Error('Không thể tải hộp thư.');
                const data=await response.json();if(epoch!==viewEpoch || generation!==snapshotGeneration)return null;
                viewEntries=data.entries;unread=data.unread;readCount=data.read;updateCounts();return viewEntries;
            })().catch(error=>{if(epoch===viewEpoch && generation===snapshotGeneration)viewPromise=null;throw error;});
        }
        return viewPromise;
    }
    function refreshSidebarRows(){
        const list=document.getElementById('noticeInboxRows');if(!list)return;
        const scroll=list.scrollTop;
        list.querySelectorAll('[data-notif-id]').forEach(button=>{
            const id=Number(button.dataset.notifId),item=records.get(id);const selected=id===selectedId;
            button.classList.toggle('is-selected',selected);
            if(selected)button.setAttribute('aria-current','true');else button.removeAttribute('aria-current');
            if(item){button.classList.toggle('is-unread',!item.is_read);const label=button.querySelector('.notice-unread-label,.notice-read-label');
                if(label){label.className=item.is_read?'notice-read-label':'notice-unread-label';label.textContent=item.is_read?'Đã đọc':'Chưa đọc';}}
        });
        list.scrollTop=scroll;updateCounts();
    }
    function openDetail(){
        const list=document.getElementById('noticeInboxRows');
        if(list?.getClientRects().length)sidebarScroll=list.scrollTop;
        document.querySelector('.notice-workbench')?.classList.add('is-detail-open');
    }
    async function loadPage(target=1){
        if(clearPending)return;
        const sequence=++loadSequence,epoch=viewEpoch;
        const list=document.getElementById('noticeInboxRows');if(!list)return;list.setAttribute('aria-busy','true');
        try{
            const entries=await ensureView();if(!entries||epoch!==viewEpoch||sequence!==loadSequence)return;
            const ids=entries.filter(item=>currentFilter==='all'||(currentFilter==='read'?item.is_read:!item.is_read)).map(item=>item.id);
            const response=await fetch('/api/notifications/view',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids,page:target,per_page:10,q:query})});
            if(!response.ok)throw new Error('Không thể tải danh sách thông báo.');
            const data=await response.json();if(sequence!==loadSequence||epoch!==viewEpoch)return;
            items=data.items;page=data.page;pages=data.pages;total=data.total;unread=data.unread;readCount=data.read;
            remember(items);renderInboxRows();list.scrollTop=0;sidebarScroll=0;
        }catch(error){if(sequence===loadSequence&&epoch===viewEpoch){list.replaceChildren();const message=document.createElement('li');message.className='notice-empty';message.textContent=error.message;list.append(message);}}
        finally{if(sequence===loadSequence)list.removeAttribute('aria-busy');}
    }
    async function markRead(item,epoch){
        const id=Number(item.id);if(item.is_read||locallyRead.has(id))return;
        if(pendingReads.has(id))return pendingReads.get(id);
        const pending=(async()=>{
            const response=await fetch(`/api/notifications/${id}/read`,{method:'PATCH'});
            if(!response.ok)throw new Error('Chưa thể cập nhật trạng thái đã đọc.');
            item.is_read=true;const current=records.get(id);if(current)current.is_read=true;
            if(epoch===viewEpoch){locallyRead.add(id);unread=Math.max(0,unread-1);readCount++;refreshSidebarRows();}
            listSignature='';window.syncNotificationsLive?.(true);
        })();
        pendingReads.set(id,pending);
        try{await pending;}finally{if(pendingReads.get(id)===pending)pendingReads.delete(id);}
    }
    function openInbox(){
        if(document.getElementById('noticeInboxRows') && !document.querySelector('.notice-popup.swal2-hide'))return false;
        const epoch=++viewEpoch;viewEntries=null;viewPromise=null;items=[];selectedId=null;sidebarScroll=0;locallyRead.clear();currentFilter='all';query='';clearTimeout(searchTimer);
        window._isReadingNotifModal=true;
        document.querySelectorAll('[data-bs-toggle="dropdown"]').forEach(node=>bootstrap.Dropdown.getInstance(node)?.hide());
        show(`<section class="notice-workbench"><header class="notice-workbench-header"><h2>Thông báo</h2><div class="notice-workbench-actions"><button type="button" class="notice-button danger" data-notice-clear disabled onclick="Communications.confirmDeleteAll()">Xóa tất cả thư</button></div><button type="button" class="notice-close" aria-label="Đóng hộp thư" onclick="Swal.close()">×</button></header><dialog class="notice-delete-confirm" data-notice-clear-panel hidden aria-labelledby="noticeDeleteTitle" aria-describedby="noticeDeleteDescription" onkeydown="event.stopPropagation()" oncancel="event.preventDefault();Communications.cancelDeleteAll()"><h3 id="noticeDeleteTitle">Xóa tất cả thư?</h3><p id="noticeDeleteDescription">Xóa toàn bộ thư thông báo của tài khoản này, gồm cả thư chưa đọc ở tất cả các trang. Không thể khôi phục.</p><div><button type="button" class="notice-button" onclick="Communications.cancelDeleteAll()">Hủy</button><button type="button" class="notice-button danger" data-notice-clear-confirm onclick="Communications.deleteAll()">Xóa tất cả thư</button></div><p class="notice-delete-error" data-notice-clear-error role="status"></p></dialog><div class="notice-workbench-layout"><aside class="notice-workbench-sidebar"><div class="notice-inbox-tools"><input type="search" class="notice-search" aria-label="Tìm thông báo" placeholder="Tìm thông báo…" oninput="Communications.search(this.value)"><div class="notice-tabs"><button type="button" class="is-active" aria-pressed="true" data-notice-filter="all" onclick="Communications.filter('all')">Tất cả</button><button type="button" data-notice-filter="unread" onclick="Communications.filter('unread')">Chưa đọc <span id="noticeUnreadCount"></span></button><button type="button" data-notice-filter="read" onclick="Communications.filter('read')">Đã đọc <span id="noticeReadCount"></span></button></div></div><ul id="noticeInboxRows" class="notice-inbox-list"></ul><nav id="noticeInboxPages"></nav></aside><main id="noticeInboxDetail" class="notice-workbench-detail"><div class="notice-empty">Chọn thông báo để xem nội dung và tài liệu đính kèm.</div></main></div></section>`,'min(1200px,96vw)').then(()=>{if(viewEpoch!==epoch)return;viewEpoch++;loadSequence++;selectionSequence++;viewEntries=null;viewPromise=null;items=[];selectedId=null;locallyRead.clear();currentFilter='all';query='';clearTimeout(searchTimer);window._isReadingNotifModal=false;});
        return true;
    }
    async function read(id,content,fromAll=false){
        if(clearPending)return;
        const opened=openInbox(),epoch=viewEpoch,numericId=Number(id);
        const sequence=++selectionSequence;selectedId=numericId;
        try{
            const entries=await ensureView();if(!entries||sequence!==selectionSequence||epoch!==viewEpoch)return;
            if(opened){selectFilter('all');const index=entries.findIndex(item=>Number(item.id)===numericId);void loadPage(index<0?1:Math.floor(index/10)+1);}
            let item=records.get(numericId);
            if(!item){const response=await fetch('/api/notifications/'+numericId);if(!response.ok)throw new Error('Không tìm thấy thông báo.');item=await response.json();remember([item]);}
            if(sequence!==selectionSequence||epoch!==viewEpoch)return;
            const detail=document.getElementById('noticeInboxDetail');if(!detail)return;
            detail.innerHTML=detailRecord(item,false,true);detail.scrollTop=0;
            openDetail();refreshSidebarRows();
            window._lastNotifModal={id:item.id,content:item.content,fromAll:true};
            await markRead(item,epoch);
        }catch(error){if(sequence===selectionSequence&&epoch===viewEpoch){const detail=document.getElementById('noticeDetailFeedback')||document.getElementById('noticeInboxDetail');if(detail)detail.textContent=error.message;}}
    }
    async function showAll(filter='all'){
        const opened=openInbox();query='';selectFilter(opened?'all':filter);
        const search=document.querySelector('.notice-workbench .notice-search');if(search)search.value='';
        await loadPage(1);
    }
    async function openRound(id){
        if(clearPending)return;
        const opened=openInbox();if(opened){selectFilter('all');void loadPage(1);}
        const sequence=++selectionSequence,epoch=viewEpoch;selectedId=null;refreshSidebarRows();
        try{
            const response=await fetch(`/api/submission-rounds/${Number(id)}/announcement`);
            if(!response.ok)throw new Error('Không tải được thông báo của kỳ báo cáo.');
            const result=await response.json();if(sequence!==selectionSequence||epoch!==viewEpoch)return;
            document.getElementById('noticeInboxDetail').innerHTML=detailRecord({presentation:result.presentation,created_at:''},false,true);
            openDetail();
        }catch(error){if(sequence===selectionSequence&&epoch===viewEpoch)document.getElementById('noticeInboxDetail').textContent=error.message;}
    }
    async function openGroup(groupId){
        if(clearPending)return;
        if(!document.getElementById('noticeInboxDetail'))return;
        const sequence=++selectionSequence,epoch=viewEpoch;
        const detail=document.getElementById('noticeInboxDetail');
        detail.innerHTML='<div class="notice-empty" role="status">Đang tải thành viên nhóm…</div>';
        openDetail();
        try{
            const response=await fetch(groupId?'/api/groups/'+Number(groupId):'/api/groups/my_group');
            if(!response.ok)throw new Error('Nhóm không còn tồn tại hoặc bạn không có quyền xem.');
            const data=await response.json();if(!data.success||!data.group)throw new Error('Không tìm thấy nhóm nghiên cứu.');
            if(sequence!==selectionSequence||epoch!==viewEpoch)return;
            const group=data.group,members=(group.members||[]).filter(member=>Number(member.user_id)===Number(group.leader_id)||['accepted','joined'].includes(member.status));
            const rows=members.map(member=>{const leader=Number(member.user_id)===Number(group.leader_id);const status=leader||['accepted','joined'].includes(member.status)?'Đã tham gia':['declined','rejected'].includes(member.status)?'Đã từ chối':'Chờ xác nhận';return `<tr><td><strong>${esc(member.full_name||'Chưa cập nhật')}</strong><small>${esc(member.email||'')}</small></td><td>${esc(member.student_id||'')}</td><td>${leader?'Trưởng nhóm':'Thành viên'}</td><td>${status}</td></tr>`;}).join('');
            detail.innerHTML=`<article class="notice-detail"><header class="notice-header"><button type="button" class="notice-link notice-mobile-back" onclick="Communications.backToList()">← Thông báo</button><div class="notice-eyebrow">Nhóm nghiên cứu · ${members.length} thành viên</div><h2>Thành viên nhóm</h2><p class="notice-byline">${esc(group.name)}${group.mentor_name?' · GVHD: '+esc(group.mentor_name):''}</p></header><div class="notice-body"><p>${esc(group.topic_title||'')}</p><div class="notice-group-table"><table><thead><tr><th>Họ và tên</th><th>MSSV</th><th>Vai trò</th><th>Trạng thái</th></tr></thead><tbody>${rows||'<tr><td colspan="4">Chưa có thành viên.</td></tr>'}</tbody></table></div></div>${selectedId?`<footer class="notice-footer"><button type="button" class="notice-button" onclick="Communications.read(${selectedId},null,true)">Trở lại thông báo</button></footer>`:''}</article>`;
        }catch(error){if(sequence===selectionSequence&&epoch===viewEpoch){detail.replaceChildren();const message=document.createElement('p');message.className='notice-empty';message.textContent=error.message;detail.append(message);}}
    }
    function confirmDeleteAll(){
        if(clearPending)return;
        const panel=document.querySelector('[data-notice-clear-panel]');if(!panel)return;
        panel.hidden=false;panel.querySelector('[data-notice-clear-error]').textContent='';if(!panel.open)panel.showModal();panel.querySelector('button')?.focus();
    }
    function cancelDeleteAll(){
        if(clearPending)return;
        const panel=document.querySelector('[data-notice-clear-panel]');if(panel){panel.close();panel.hidden=true;}
        document.querySelector('[data-notice-clear]')?.focus();
    }
    async function deleteAll(){
        const panel=document.querySelector('[data-notice-clear-panel]');
        if(clearPending || !panel || panel.hidden)return;
        clearPending=true;snapshotGeneration++;viewPromise=null;loadSequence++;selectionSequence++;
        clearTimeout(searchTimer);
        window._notificationRevision=(window._notificationRevision || 0)+1;
        panel.querySelector('[data-notice-clear-error]').textContent='';
        const controls=document.querySelectorAll('[data-notice-clear-panel] button,[data-notice-filter],.notice-workbench .notice-search');
        controls.forEach(button=>{button.disabled=true;});updateCounts();
        const confirm=panel.querySelector('[data-notice-clear-confirm]');confirm.textContent='Đang xóa…';
        try{
            await Promise.allSettled([...pendingReads.values()]);
            const response=await fetch('/api/notifications',{method:'DELETE'});
            const result=await response.json().catch(()=>({}));
            if(!response.ok)throw new Error(result.error || 'Chưa thể xóa thư. Vui lòng thử lại.');
            records.clear();locallyRead.clear();window._allNotifications={};window._notifsMetadata={};window._lastNotifModal=null;
            viewEntries=[];viewPromise=null;items=[];selectedId=null;page=pages=1;total=unread=readCount=0;query='';sidebarScroll=0;listSignature='';
            const search=document.querySelector('.notice-workbench .notice-search');if(search)search.value='';selectFilter('all');
            const detail=document.getElementById('noticeInboxDetail');if(detail)detail.innerHTML='<div class="notice-empty">Đã xóa tất cả thư thông báo.</div>';
            document.querySelector('.notice-workbench')?.classList.remove('is-detail-open');
            const currentPanel=document.querySelector('[data-notice-clear-panel]');if(currentPanel){currentPanel.close();currentPanel.hidden=true;}
            clearPending=false;update({notifications:[],invitations,unread_notifs_count:0});renderInboxRows();
            document.querySelectorAll('#notifBellBadge,.notif-badge,[data-notif-count]').forEach(badge=>{badge.textContent=String(invitations.length);badge.style.display=invitations.length?'':'none';});
        }catch(error){
            const message=document.querySelector('[data-notice-clear-error]');
            if(message){message.textContent=error.message;const currentPanel=document.querySelector('[data-notice-clear-panel]');if(currentPanel){currentPanel.hidden=false;if(!currentPanel.open)currentPanel.showModal();}}
            else window.showToast?.(error.message,'error');
        }finally{
            window._notificationRevision=(window._notificationRevision || 0)+1;
            document.getElementById('noticeInboxRows')?.removeAttribute('aria-busy');
            clearPending=false;controls.forEach(button=>{button.disabled=false;});confirm.textContent='Xóa tất cả thư';updateCounts();
            window.syncNotificationsLive?.(true);
        }
    }
    async function deleteRead() {
        const answer=await Swal.fire({title:'Xóa thông báo đã đọc?',text:'Các thông báo chưa đọc được giữ lại.',showCancelButton:true,confirmButtonText:'Xóa đã đọc',cancelButtonText:'Hủy'});
        if(!answer.isConfirmed)return;
        try{const response=await fetch('/api/notifications/read',{method:'DELETE'});if(!response.ok)throw new Error('Chưa thể xóa thông báo.');for(const [id,item] of records)if(item.is_read)records.delete(id);listSignature='';if(typeof syncNotificationsLive==='function')syncNotificationsLive(true);showAll();}
        catch(error){Swal.fire({title:'Hộp thư',text:error.message,confirmButtonText:'Đóng'});}
    }
    function navigate(href) {
        let target;try{target=new URL(href,window.location.href);}catch{return;}
        if(!['http:','https:'].includes(target.protocol))return;
        const groupId=target.searchParams.get('group_id');
        if(document.getElementById('noticeInboxDetail') && target.origin===location.origin && target.pathname==='/student/group' && /^\d+$/.test(groupId||'')){void openGroup(Number(groupId));return;}
        Swal.close();
        if(target.origin===window.location.origin && target.pathname==='/student' && window.location.pathname==='/student' && target.hash.startsWith('#s-') && typeof switchTab==='function'){
            const tab=target.hash.slice(1);const link=document.querySelector(`a[href*="${tab.replace(/[^a-z0-9-]/gi,'')}"]`);switchTab(tab,link);return;
        }
        window.location.href=target.href;
    }
    window.Communications={update,detail,read,showAll,openRound,openGroup,deleteRead,confirmDeleteAll,cancelDeleteAll,deleteAll,navigate,isClearing:()=>clearPending,isOpen:()=>!!document.getElementById('noticeInboxDetail'),
        filter(value){selectFilter(value);return loadPage(1);},
        search(value){query=value.trim();clearTimeout(searchTimer);searchTimer=setTimeout(()=>loadPage(1),250);},
        backToList(){document.querySelector('.notice-workbench')?.classList.remove('is-detail-open');const list=document.getElementById('noticeInboxRows');if(list)list.scrollTop=sidebarScroll;}};
})();
