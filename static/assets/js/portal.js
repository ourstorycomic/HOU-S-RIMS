// Portal actions and synchronization with the application API.
const portalEscape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function portalRequest(url, data, method='POST') {
    const response = await fetch(url, {method,headers:data instanceof FormData?{}:{'Content-Type':'application/json'},body:data instanceof FormData?data:JSON.stringify(data)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || result.message || 'Không thể thực hiện yêu cầu.');
    return result;
}
window.openAutoGroupModal = () => bootstrap.Modal.getOrCreateInstance(document.getElementById('modalAutoGroup')).show();
window.calcAutoGroupPreview = async () => {
    try {
        const result=await portalRequest('/api/councils/auto-group-topics',{max_topics_per_council:Number(document.getElementById('autoMaxTopics').value)});
        document.getElementById('autoGroupResultContainer').innerHTML=result.councils.map(c=>`<section class="border rounded p-3 mb-2"><h6>${portalEscape(c.name)}</h6><p>${c.topics.map(t=>portalEscape(t.title)).join(' · ')}</p><p>Chủ tịch: ${portalEscape(c.president.full_name)} · Thư ký: ${portalEscape(c.secretary.full_name)} · Ủy viên: ${c.members.map(m=>portalEscape(m.full_name)).join(', ')}</p></section>`).join('');
        document.getElementById('btnApplyAutoGroup').classList.remove('d-none');
    } catch(error) { Swal.fire('Không thể phân bổ',error.message,'warning'); }
};
window.applyAutoGroupCouncils = async () => {
    try {
        const result=await portalRequest('/api/councils/auto-group-topics',{apply:true,max_topics_per_council:Number(document.getElementById('autoMaxTopics').value),meeting_date:document.getElementById('autoMeetingDate').value,meeting_time:document.getElementById('autoMeetingTime').value});
        bootstrap.Modal.getInstance(document.getElementById('modalAutoGroup'))?.hide();
        await Swal.fire('Thành công',result.message,'success');location.reload();
    } catch(error) { Swal.fire('Không thể thành lập',error.message,'warning'); }
};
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
        bootstrap.Modal.getInstance(document.getElementById('modalUploadDecision'))?.hide();location.reload();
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
        const result=await portalRequest('/api/accounts',{...credentials.value,role:'lecturer',full_name:fields[0].value,email:fields[1].value,phone:fields[2].value,quota:Number(fields[3].value),gender:selects[0].value,degree:selects[1].value,faculty:selects[2].value,bio:modal.querySelector('textarea').value});
        bootstrap.Modal.getInstance(modal)?.hide();await Swal.fire('Đã tạo',result.message,'success');location.reload();
    } catch(error) { Swal.fire('Lỗi',error.message,'error'); }
};
window.createProgressRound = async () => {
    const batches=await fetch('/api/batches').then(r=>r.json());
    const rows=Array.isArray(batches)?batches:(batches.batches || []);
    const current=rows.find(b=>b.status==='active');
    if(!current)return Swal.fire('Chưa có đợt','Cần đợt NCKH đang hoạt động.','warning');
    const answer=await Swal.fire({title:'Mở đợt báo cáo tiến độ',html:'<label>Tên đợt<input id="round-name" class="swal2-input"></label><label>Hạn nộp<input id="round-deadline" type="datetime-local" class="swal2-input"></label><p>Áp dụng cho tất cả đề tài đã phê duyệt trong đợt hiện tại. Báo cáo này bắt buộc để đủ điều kiện nghiệm thu.</p>',showCancelButton:true,preConfirm:()=>({name:document.getElementById('round-name').value,deadline:document.getElementById('round-deadline').value,batch_id:current.id,required:true})});
    if(!answer.isConfirmed)return;
    try {const result=await portalRequest('/api/progress-rounds',answer.value);await Swal.fire('Thành công',result.message,'success');location.reload();}
    catch(error){Swal.fire('Lỗi',error.message,'error');}
};
window.uploadFacultyTemplate = async () => {
    const answer=await Swal.fire({title:'Tài liệu do Khoa ban hành',html:'<label>Tên tài liệu<input id="template-name" class="swal2-input"></label><input id="template-file" type="file" accept=".pdf,.docx,.xlsx,.pptx" class="swal2-file">',showCancelButton:true,preConfirm:()=>({name:document.getElementById('template-name').value,file:document.getElementById('template-file').files[0]})});
    if(!answer.isConfirmed || !answer.value.file)return;
    try {const form=new FormData();form.append('name',answer.value.name);form.append('file',answer.value.file);await portalRequest('/api/documents/templates',form);location.reload();}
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
    for(const group of groups){
        const item=document.createElement('a');item.href='#';item.className='chat-conversation chat-group-item'+(group.unread_count?' is-unread':'');item.dataset.groupId=group.id;item.dataset.isApproved='true';
        item.innerHTML=`<span class="chat-conversation-main"><span class="chat-conversation-name">${portalEscape(group.name)}</span><span class="chat-conversation-preview">${portalEscape(group.last_message || 'Chưa có tin nhắn')}</span></span>${group.unread_count?`<span class="chat-unread-count" aria-label="${group.unread_count} tin nhắn chưa đọc">${group.unread_count}</span>`:''}`;
        item.onclick=event=>{event.preventDefault();updateChatHeader(group.name,group.id,'group',true);};pane.append(item);
    }
};
document.addEventListener('DOMContentLoaded',refreshTemplateList);
