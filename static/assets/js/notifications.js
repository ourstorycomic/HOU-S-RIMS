/* One presentation for notifications, inbox and read states across all roles. */
(function () {
    const records=new Map();let invitations=[];let currentFilter='all';let query='';let listSignature='';
    let selectedId=null,page=1,pages=1,total=0,unread=0,readCount=0,items=[],loadSequence=0,selectionSequence=0,searchTimer;
    const esc=window.uiText || (value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])));
    const arg=window.uiArgument || (value=>esc(JSON.stringify(value)));
    const ordered=items=>[...items].sort((a,b)=>Number(a.is_read)-Number(b.is_read)||(b.created_at_iso||'').localeCompare(a.created_at_iso||'')||b.id-a.id);
    function remember(items) {
        window._allNotifications=window._allNotifications||{};window._notifsMetadata=window._notifsMetadata||{};
        for(const item of items){records.set(Number(item.id),item);window._allNotifications[item.id]=item.content;window._notifsMetadata[item.id]=item.created_at;}
    }
    function row(item,fromAll=false) {
        const view=item.presentation || {title:'Thông báo',category:'Hệ thống',summary:''};
        return `<li><button type="button" class="notice-row ${item.is_read?'':'is-unread'} ${fromAll&&Number(item.id)===selectedId?'is-selected':''}" ${fromAll&&Number(item.id)===selectedId?'aria-current="true"':''} data-notif-id="${Number(item.id)}" onclick="readNotification(${Number(item.id)},null,${fromAll})"><span class="notice-row-top"><span class="notice-category">${esc(view.category)}</span>${item.is_read?'<span class="notice-read-label">Đã đọc</span>':'<span class="notice-unread-label">Chưa đọc</span>'}</span><span class="notice-row-title">${esc(view.title)}</span><span class="notice-row-summary">${esc(view.summary)}</span><time>${esc(item.created_at)}</time></button></li>`;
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
    }
    function renderInboxRows(){
        const container=document.getElementById('noticeInboxRows');if(!container)return;
        container.innerHTML=ordered(items).map(item=>row(item,true)).join('')||'<li class="notice-empty">Không có thông báo phù hợp.</li>';
        PortalPagination.render(document.getElementById('noticeInboxPages'),{page,pages,total,perPage:10,onPage:loadPage});
        updateCounts();
    }
    async function loadPage(target=1){
        const sequence=++loadSequence;
        const list=document.getElementById('noticeInboxRows');if(!list)return;list.setAttribute('aria-busy','true');
        try{
            const params=new URLSearchParams({page:String(target),per_page:'10',filter:currentFilter,q:query});
            const response=await fetch('/api/notifications?'+params);
            if(!response.ok)throw new Error('Không thể tải danh sách thông báo.');
            const data=await response.json();if(sequence!==loadSequence)return;
            items=data.items;page=data.page;pages=data.pages;total=data.total;unread=data.unread;readCount=data.read;
            remember(items);renderInboxRows();list.scrollTop=0;
        }catch(error){if(sequence===loadSequence&&list){list.replaceChildren();const message=document.createElement('li');message.className='notice-empty';message.textContent=error.message;list.append(message);}}
        finally{if(sequence===loadSequence)list?.removeAttribute('aria-busy');}
    }
    function openInbox(){
        if(document.getElementById('noticeInboxRows'))return false;
        window._isReadingNotifModal=true;
        document.querySelectorAll('[data-bs-toggle="dropdown"]').forEach(node=>bootstrap.Dropdown.getInstance(node)?.hide());
        show(`<section class="notice-workbench"><header class="notice-workbench-header"><h2>Thông báo</h2><button type="button" class="notice-close" aria-label="Đóng hộp thư" onclick="Swal.close()">×</button></header><div class="notice-workbench-layout"><aside class="notice-workbench-sidebar"><div class="notice-inbox-tools"><input type="search" class="notice-search" aria-label="Tìm thông báo" placeholder="Tìm thông báo…" oninput="Communications.search(this.value)"><div class="notice-tabs"><button type="button" data-notice-filter="all" onclick="Communications.filter('all')">Tất cả</button><button type="button" data-notice-filter="unread" onclick="Communications.filter('unread')">Chưa đọc <span id="noticeUnreadCount"></span></button><button type="button" data-notice-filter="read" onclick="Communications.filter('read')">Đã đọc <span id="noticeReadCount"></span></button></div></div><ul id="noticeInboxRows" class="notice-inbox-list"></ul><nav id="noticeInboxPages"></nav></aside><main id="noticeInboxDetail" class="notice-workbench-detail"><div class="notice-empty">Chọn thông báo để xem nội dung và tài liệu đính kèm.</div></main></div></section>`,'min(1200px,96vw)').then(()=>{window._isReadingNotifModal=false;selectedId=null;selectionSequence++;});
        return true;
    }
    async function read(id,content,fromAll=false){
        const opened=openInbox();
        if(opened){query='';currentFilter='all';void loadPage(1);}
        const sequence=++selectionSequence;selectedId=Number(id);
        try{
            let item=records.get(selectedId);
            if(!item){const response=await fetch('/api/notifications/'+selectedId);if(!response.ok)throw new Error('Không tìm thấy thông báo.');item=await response.json();remember([item]);}
            if(sequence!==selectionSequence)return;
            const detail=document.getElementById('noticeInboxDetail');if(!detail)return;
            detail.innerHTML=detailRecord(item,false,true);
            document.querySelector('.notice-workbench')?.classList.add('is-detail-open');
            detail.scrollTop=0;
            renderInboxRows();
            window._lastNotifModal={id:item.id,content:item.content,fromAll:true};
            if(!item.is_read){
                const response=await fetch(`/api/notifications/${Number(item.id)}/read`,{method:'PATCH'});
                if(!response.ok)throw new Error('Chưa thể cập nhật trạng thái đã đọc.');
                item.is_read=true;unread=Math.max(0,unread-1);readCount++;listSignature='';renderInboxRows();
                void loadPage(page);
                window.syncNotificationsLive?.(true);
            }
        }catch(error){if(sequence===selectionSequence){const detail=document.getElementById('noticeDetailFeedback')||document.getElementById('noticeInboxDetail');if(detail)detail.textContent=error.message;}}
    }
    async function showAll(filter='all'){
        openInbox();query='';currentFilter=['all','read','unread'].includes(filter)?filter:'all';
        const search=document.querySelector('.notice-workbench .notice-search');if(search)search.value='';
        document.querySelectorAll('[data-notice-filter]').forEach(button=>button.classList.toggle('is-active',button.dataset.noticeFilter===currentFilter));
        await loadPage(1);
    }
    async function openRound(id){
        openInbox();void loadPage(1);
        const sequence=++selectionSequence;selectedId=null;
        try{
            const response=await fetch(`/api/submission-rounds/${Number(id)}/announcement`);
            if(!response.ok)throw new Error('Không tải được thông báo của kỳ báo cáo.');
            const result=await response.json();if(sequence!==selectionSequence)return;
            document.getElementById('noticeInboxDetail').innerHTML=detailRecord({presentation:result.presentation,created_at:''},false,true);
            document.querySelector('.notice-workbench')?.classList.add('is-detail-open');
        }catch(error){if(sequence===selectionSequence)document.getElementById('noticeInboxDetail').textContent=error.message;}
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
        filter(value){currentFilter=value;document.querySelectorAll('[data-notice-filter]').forEach(button=>button.classList.toggle('is-active',button.dataset.noticeFilter===value));return loadPage(1);},
        search(value){query=value.trim();clearTimeout(searchTimer);searchTimer=setTimeout(()=>loadPage(1),250);},
        backToList(){document.querySelector('.notice-workbench')?.classList.remove('is-detail-open');}};
})();
