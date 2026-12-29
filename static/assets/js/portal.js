// Portal actions and synchronization with the application API.
const portalEscape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let groupViewRefresh=null;
window.refreshStudentGroupView=function(){
    if(groupViewRefresh)return groupViewRefresh;
    const existing=document.getElementById('view-s-group');if(!existing)return Promise.resolve();
    existing.setAttribute('aria-busy','true');
    groupViewRefresh=(async()=>{
        try{
            const response=await fetch('/student/group',{cache:'no-store'});
            if(!response.ok || !new URL(response.url,location.href).pathname.endsWith('/group'))throw Error('Không tải được hồ sơ nhóm.');
            const page=new DOMParser().parseFromString(await response.text(),'text/html');
            const updated=page.getElementById('view-s-group');if(!updated)throw Error('Không tải được hồ sơ nhóm.');
            updated.classList.toggle('hidden',existing.classList.contains('hidden'));
            existing.replaceWith(document.importNode(updated,true));
        }catch(error){window.showToast?.(error.message,'error');}
        finally{existing.removeAttribute('aria-busy');groupViewRefresh=null;}
    })();
    return groupViewRefresh;
};
async function portalRequest(url, data, method='POST') {
    const response = await fetch(url, {method,headers:data instanceof FormData?{}:{'Content-Type':'application/json'},body:data instanceof FormData?data:JSON.stringify(data)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || result.message || 'Không thể thực hiện yêu cầu.');
    return result;
}
window.openUploadDecisionModal = (id,name,url) => {
    document.getElementById('decisionCouncilId').value=id;
    document.getElementById('decisionCouncilNameDisplay').textContent=name;
    document.getElementById('decisionFileInput').value='';
    const preview=document.getElementById('decisionCurrentFilePreview');
    preview.classList.toggle('d-none',!url);
    if(url)document.getElementById('decisionCurrentFileLink').href='/static/'+url.replace(/^\/?static\//,'');
    bootstrap.Modal.getOrCreateInstance(document.getElementById('modalUploadDecision')).show();
};
window.submitCouncilDecisionFile = async () => {
    const file=document.getElementById('decisionFileInput').files[0];
    if(!file)return Swal.fire('Thiếu tệp','Vui lòng chọn quyết định.','warning');
    try {
        const form=new FormData();form.append('file',file);
        await portalRequest(`/api/councils/${document.getElementById('decisionCouncilId').value}/upload-decision`,form);
        bootstrap.Modal.getInstance(document.getElementById('modalUploadDecision'))?.hide();window.LiveUpdates.afterMutation();
    } catch(error) { Swal.fire('Lỗi',error.message,'error'); }
};
window.createLecturerAccount = async () => {
    const modal=document.getElementById('modalAddLecturer');
    const fields=modal.querySelectorAll('input');const selects=modal.querySelectorAll('select');
    for (const input of fields) if (!input.reportValidity()) return;
    if (window.RichText && !window.RichText.validate(modal)) return;
    const credentials=await Swal.fire({title:'Thông tin đăng nhập',html:'<label>Tên tài khoản *<input id="new-account-name" class="swal2-input" autocomplete="off" minlength="3" maxlength="50" pattern="[A-Za-z0-9_.-]{3,50}" required></label><label>Mật khẩu ban đầu *<input id="new-account-password" type="password" class="swal2-input" autocomplete="new-password" minlength="12" maxlength="256" required></label>',showCancelButton:true,preConfirm:()=>{
        const username=document.getElementById('new-account-name');
        const password=document.getElementById('new-account-password');
        if (!username.reportValidity() || !password.reportValidity()) return false;
        return {username:username.value,password:password.value};
    }});
    if(!credentials.isConfirmed)return;
    try {
        const result=await portalRequest('/api/accounts',{...credentials.value,role:'lecturer',full_name:fields[0].value,email:fields[1].value,phone:fields[2].value,quota:Number(fields[3].value),gender:selects[0].value,degree:selects[1].value,department:selects[2].value,bio:modal.querySelector('textarea').value});
        bootstrap.Modal.getInstance(modal)?.hide();await Swal.fire('Đã tạo',result.message,'success');window.LiveUpdates.afterMutation();
    } catch(error) { Swal.fire('Lỗi',error.message,'error'); }
};
window.createProgressRound = async () => {
    location.href = '/faculty/report-rounds?new=progress';
};
window.uploadFacultyTemplate = async () => {
    const answer=await Swal.fire({title:'Tài liệu do Khoa ban hành',html:'<label>Tên tài liệu<input id="template-name" class="swal2-input"></label><input id="template-file" type="file" accept=".pdf,.docx,.xlsx,.pptx" class="swal2-file">',showCancelButton:true,preConfirm:()=>({name:document.getElementById('template-name').value,file:document.getElementById('template-file').files[0]})});
    if(!answer.isConfirmed || !answer.value.file)return;
    try {const form=new FormData();form.append('name',answer.value.name);form.append('file',answer.value.file);await portalRequest('/api/documents/templates',form);window.LiveUpdates.afterMutation();}
    catch(error){Swal.fire('Lỗi',error.message,'error');}
};
async function refreshTemplateList() {
    const containers=document.querySelectorAll('[data-official-templates]');if(!containers.length)return;
    try {
        const rows=await fetch('/api/documents/templates').then(r=>r.json());
        containers.forEach(container=>{container.replaceChildren();for(const row of rows){const link=document.createElement('a');link.className='list-group-item list-group-item-action';link.href=`/api/documents/templates/${row.id}/download`;link.textContent=row.name;container.append(link);}if(!rows.length)container.textContent='Khoa chưa ban hành tài liệu trên hệ thống.';});
    } catch(error){containers.forEach(c=>c.textContent='Chưa tải được danh sách tài liệu.');}
}
window.syncChatGroupList = groups => {
    const pane=document.querySelector('#groups-pane .list-group') || document.querySelector('#groups-pane');if(!pane)return;
    const signature=JSON.stringify(groups.map(group=>[group.id,group.name,group.unread_count,group.last_message_id]));
    if(pane.dataset.chatSignature===signature)return;pane.dataset.chatSignature=signature;
    pane.querySelectorAll('.chat-group-item').forEach(element=>element.remove());
    // A server-rendered empty placeholder must disappear when live groups arrive.
    if(groups.length) {
        for(const child of [...pane.children]) {
            if(!child.classList.contains('chat-group-item'))child.remove();
        }
    }
    for(const group of groups){
        const item=document.createElement('a');item.href='#';item.className='chat-conversation chat-group-item'+(group.unread_count?' is-unread':'')+(Number(window.activeChatId)===Number(group.id)&&window.activeChatType==='group'?' is-active':'');item.dataset.groupId=group.id;item.dataset.isApproved='true';
        item.innerHTML=`<span class="chat-conversation-main"><span class="chat-conversation-name">${portalEscape(group.name)}</span><span class="chat-conversation-preview">${portalEscape((group.last_message || 'Chưa có tin nhắn').replace(/\*\*([^*]+)\*\*/g,'$1'))}</span></span>${group.unread_count?`<span class="chat-unread-count" aria-label="${group.unread_count} tin nhắn chưa đọc">${group.unread_count}</span>`:''}`;
        item.onclick=event=>{event.preventDefault();updateChatHeader(group.name,group.id,'group',true);};pane.append(item);
    }
};
document.addEventListener('DOMContentLoaded',()=>{
    if(!document.getElementById('view-s-templates')?.classList.contains('hidden'))refreshTemplateList();
});
