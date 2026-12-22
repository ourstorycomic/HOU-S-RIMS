/* One presentation for notifications, inbox and read states across all roles. */
(function () {
    const records=new Map();let invitations=[];let currentFilter='all';let query='';let listSignature='';let reading=false;
    const esc=window.uiText || (value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])));
    const arg=window.uiArgument || (value=>esc(JSON.stringify(value)));
    const ordered=items=>[...items].sort((a,b)=>Number(a.is_read)-Number(b.is_read)||(b.created_at_iso||'').localeCompare(a.created_at_iso||'')||b.id-a.id);
    function remember(items) {
        window._allNotifications=window._allNotifications||{};window._notifsMetadata=window._notifsMetadata||{};
        for(const item of items){records.set(Number(item.id),item);window._allNotifications[item.id]=item.content;window._notifsMetadata[item.id]=item.created_at;}
    }
    function row(item,fromAll=false) {
        const view=item.presentation || {title:'Thông báo',category:'Hệ thống',summary:''};
        return `<li><button type="button" class="notice-row ${item.is_read?'':'is-unread'}" data-notif-id="${Number(item.id)}" onclick="readNotification(${Number(item.id)},null,${fromAll})"><span class="notice-row-top"><span class="notice-category">${esc(view.category)}</span>${item.is_read?'<span class="notice-read-label">Đã đọc</span>':'<span class="notice-unread-label">Chưa đọc</span>'}</span><span class="notice-row-title">${esc(view.title)}</span><span class="notice-row-summary">${esc(view.summary)}</span><time>${esc(item.created_at)}</time></button></li>`;
    }
    function inviteRow(item) {
        return `<li class="notice-row is-unread notice-invitation"><span class="notice-row-top"><span class="notice-category">Nhóm nghiên cứu</span><span class="notice-unread-label">Cần phản hồi</span></span><span class="notice-row-title">Lời mời tham gia nhóm</span><span class="notice-row-summary">${esc(item.leader_name)} mời bạn vào nhóm ${esc(item.group_name)}.</span><span class="notice-invite-actions"><button type="button" class="notice-button primary" onclick="handleGroupInvitation(${Number(item.group_id)},'accepted')">Đồng ý</button><button type="button" class="notice-button" onclick="handleGroupInvitation(${Number(item.group_id)},'rejected')">Từ chối</button></span></li>`;
    }
    function update(data) {
        remember(data.notifications||[]);invitations=(data.invitations||[]).filter(item=>['pending','invited'].includes(item.status));
        const items=ordered(data.notifications||[]);
        const signature=JSON.stringify([items.map(item=>[item.id,item.is_read,item.presentation?.summary]),invitations]);
        const list=document.getElementById('notifDropdownList');
        if(list && signature!==listSignature){listSignature=signature;list.innerHTML=invitations.map(inviteRow).join('')+items.map(item=>row(item)).join('')||'<li class="notice-empty">Bạn chưa có thông báo.</li>';}
        document.querySelectorAll('[data-notice-panel]').forEach(panel=>{panel.innerHTML=items.slice(0,5).map(item=>row(item)).join('')||'<li class="notice-empty">Bạn chưa có thông báo.</li>';});
        const inbox=document.getElementById('noticeInboxRows');if(inbox)renderInboxRows();
    }
    function detail(id,content,fromAll,createdAt) {
        return detailRecord(records.get(Number(id)),fromAll);
    }
    function detailRecord(record,fromAll=false) {
        const view=record?.presentation;
        if(!view)return '<div class="notice-empty">Đang tải thông báo…</div>';
        const metadata=view.metadata.map(item=>`<div><dt>${esc(item.label)}</dt><dd>${esc(item.value)}</dd></div>`).join('');
        const attachments=view.attachments.map(file=>{
            const name=file.name.replace(/^[a-f0-9]{32}_/i,'');const extension=(name.split('.').pop()||'').toUpperCase().slice(0,5);
            return `<li><span class="notice-file-extension">${esc(extension)}</span><span class="notice-file-name">${esc(name)}</span><a class="notice-button" href="${esc(file.url)}" target="_blank" rel="noopener noreferrer">Tải về</a></li>`;
        }).join('');
        const action=view.actions[0];
        const back=fromAll?`<button type="button" class="notice-link" onclick="Communications.showAll(${arg(currentFilter)})">Quay lại hộp thư</button>`:'<span></span>';
        return `<article class="notice-shell"><header class="notice-header"><div class="notice-eyebrow">HOU S-RIMS <span>/</span> ${esc(view.category)}</div><button type="button" class="notice-close" aria-label="Đóng thông báo" onclick="Swal.close()">×</button><h2 id="noticeDetailTitle">${esc(view.title)}</h2><p class="notice-byline">${esc(view.sender)}${record.created_at?' · '+esc(record.created_at):''}</p></header><div class="notice-body">${metadata?'<dl class="notice-metadata">'+metadata+'</dl>':''}<div class="notice-rich-content">${view.body_html}</div>${attachments?'<section class="notice-attachments"><h3>Tài liệu đính kèm <span>('+view.attachments.length+')</span></h3><ul>'+attachments+'</ul></section>':''}</div><footer class="notice-footer">${back}<div><button type="button" class="notice-button" onclick="Swal.close()">Đóng</button>${action?`<button type="button" class="notice-button primary" onclick="window.handleNotifActionClick(${arg(action.url)})">${esc(action.label)}</button>`:''}</div></footer></article>`;
    }
    function show(html,width=700) {
        return Swal.fire({html,showConfirmButton:false,showCloseButton:false,width,padding:0,background:'#fff',heightAuto:false,customClass:{popup:'notice-popup',htmlContainer:'notice-dialog-host',container:'notice-overlay'}});
    }
    async function read(id,content,fromAll=false) {
        if(reading)return;reading=true;
        try {
            if(!records.has(Number(id))){const response=await fetch('/api/notifications');if(!response.ok)throw new Error('Không thể tải thông báo.');remember(await response.json());}
            const item=records.get(Number(id));if(!item)throw new Error('Thông báo không còn tồn tại.');
            window._lastNotifModal={id,content:item.content,fromAll};window._isReadingNotifModal=true;
            if(!item.is_read){const response=await fetch(`/api/notifications/${Number(id)}/read`,{method:'PATCH'});if(!response.ok)throw new Error('Chưa thể cập nhật trạng thái đã đọc.');item.is_read=true;listSignature='';if(typeof syncNotificationsLive==='function')syncNotificationsLive(true);}
            show(detail(id,item.content,fromAll,item.created_at)).then(()=>{window._isReadingNotifModal=false;});
        }catch(error){Swal.fire({title:'Thông báo',text:error.message,confirmButtonText:'Đóng'});}finally{reading=false;}
    }
    function renderInboxRows() {
        const container=document.getElementById('noticeInboxRows');if(!container)return;
        const items=ordered(records.values()).filter(item=>(currentFilter==='all'||(currentFilter==='read'?item.is_read:!item.is_read))&&(!query||`${item.presentation?.title} ${item.presentation?.summary} ${item.presentation?.sender}`.toLocaleLowerCase('vi').includes(query)));
        container.innerHTML=items.map(item=>row(item,true)).join('')||'<li class="notice-empty">Không có thông báo phù hợp.</li>';
        const count=document.getElementById('noticeUnreadCount');if(count)count.textContent=[...records.values()].filter(item=>!item.is_read).length;
        const readCount=document.getElementById('noticeReadCount');if(readCount)readCount.textContent=[...records.values()].filter(item=>item.is_read).length;
    }
    async function showAll(filter='all') {
        try{
            const response=await fetch('/api/notifications');if(!response.ok)throw new Error('Không thể tải hộp thư.');
            const items=await response.json();records.clear();remember(items);currentFilter=['all','unread','read'].includes(filter)?filter:'all';query='';
            show(`<section class="notice-shell notice-inbox"><header class="notice-header"><div class="notice-eyebrow">HOU S-RIMS / Hộp thư</div><button type="button" class="notice-close" aria-label="Đóng hộp thư" onclick="Swal.close()">×</button><h2>Thông báo</h2><p class="notice-byline">${items.length} thông báo · Ưu tiên mục chưa đọc</p><div class="notice-toolbar"><div class="notice-tabs"><button type="button" class="is-active" data-notice-filter="all" onclick="Communications.filter('all')">Tất cả</button><button type="button" data-notice-filter="unread" onclick="Communications.filter('unread')">Chưa đọc <span id="noticeUnreadCount"></span></button><button type="button" data-notice-filter="read" onclick="Communications.filter('read')">Đã đọc <span id="noticeReadCount"></span></button></div><input type="search" class="notice-search" aria-label="Tìm thông báo" placeholder="Tìm thông báo…" oninput="Communications.search(this.value)"></div></header><div class="notice-body notice-inbox-body"><ul id="noticeInboxRows" class="notice-inbox-list"></ul></div><footer class="notice-footer"><span class="notice-retention-note">Thông báo đã đọc vẫn được lưu trong mục Đã đọc.</span><button type="button" class="notice-button" onclick="Swal.close()">Đóng</button></footer></section>`,760);
            renderInboxRows();
            document.querySelectorAll('[data-notice-filter]').forEach(button=>button.classList.toggle('is-active',button.dataset.noticeFilter===currentFilter));
        }catch(error){Swal.fire({title:'Hộp thư',text:error.message,confirmButtonText:'Đóng'});}
    }
    async function openRound(id) {
        try {
            const response=await fetch(`/api/submission-rounds/${Number(id)}/announcement`);
            if(!response.ok)throw new Error('Không tải được thông báo của đợt nộp.');
            const result=await response.json();show(detailRecord({presentation:result.presentation,created_at:''}));
        } catch(error) {Swal.fire({title:'Thông báo đợt nộp',text:error.message,confirmButtonText:'Đóng'});}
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
        Swal.close();
        if(target.origin===window.location.origin && target.pathname==='/student' && window.location.pathname==='/student' && target.hash.startsWith('#s-') && typeof switchTab==='function'){
            const tab=target.hash.slice(1);const link=document.querySelector(`a[href*="${tab.replace(/[^a-z0-9-]/gi,'')}"]`);switchTab(tab,link);return;
        }
        window.location.href=target.href;
    }
    window.Communications={update,detail,read,showAll,openRound,deleteRead,navigate,
        filter(value){currentFilter=value;document.querySelectorAll('[data-notice-filter]').forEach(button=>button.classList.toggle('is-active',button.dataset.noticeFilter===value));renderInboxRows();},
        search(value){query=value.trim().toLocaleLowerCase('vi');renderInboxRows();}};
})();
