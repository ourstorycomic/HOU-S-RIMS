// static/assets/js/app.js
// HOU S-RIMS application workflows.

// Real-time synchronization state
window._seenNotifIds = new Set();
window._notifInitDone = false;
window._liveSyncTimer = null;

// Align the rail to circle centers, independently of completed-stage percentages.
function alignApprovalProgress(status) {
    const bar=document.getElementById('topicProgressBar');if(!bar)return;
    if(status)bar.dataset.approvalStatus=status;
    const stage=({waiting_for_members:1,pending:2,faculty_pending:3,approved:3,rejected:1})[bar.dataset.approvalStatus] || 1;
    const circles=[1,2,3].map(id=>document.getElementById('step'+id+'Circle'));
    const track=bar.parentElement,parent=track?.parentElement;
    if(!parent || circles.some(circle=>!circle))return;
    const boxes=circles.map(circle=>circle.getBoundingClientRect()),origin=parent.getBoundingClientRect();
    if(!origin.width || boxes.some(box=>!box.width))return;
    const center=box=>box.x+box.width/2,span=center(boxes[2])-center(boxes[0]);
    track.style.left=(center(boxes[0])-origin.x)+'px';track.style.right='auto';track.style.width=span+'px';track.style.top=(boxes[0].y+boxes[0].height/2-origin.y-2)+'px';
    bar.style.width=((center(boxes[stage-1])-center(boxes[0]))/span*100)+'%';
    bar.setAttribute('aria-valuenow',String(stage));
}
window.alignApprovalProgress=alignApprovalProgress;
document.addEventListener('DOMContentLoaded',()=>{
    const parent=document.getElementById('topicProgressBar')?.parentElement?.parentElement;
    if(parent){alignApprovalProgress();new ResizeObserver(()=>alignApprovalProgress()).observe(parent);}
});

// Only outstanding server invitations belong in the banners.
function refreshInvitationBanners(invitations, sentInvitations) {
    const banner=document.getElementById('globalPendingInvitationBanner');
    if(banner && Array.isArray(invitations)){
        const pending=invitations.filter(row=>['pending','invited'].includes(row.status));
        const body=banner.querySelector('[data-pending-invitation-items]');
        const signature=JSON.stringify(pending);
        if(body && banner.dataset.invitationSignature!==signature){
            banner.dataset.invitationSignature=signature;body.replaceChildren();
            for(const invitation of pending){
                const row=document.createElement('div');row.className='pending-invitation-row';row.dataset.pendingInvitationGroup=Number(invitation.group_id);
                const info=document.createElement('div'),name=document.createElement('strong'),leader=document.createElement('div');
                name.textContent=invitation.group_name;leader.className='text-muted small';leader.textContent='Trưởng nhóm: '+(invitation.leader_name || '');info.append(name,leader);
                const actions=document.createElement('div');actions.className='invitation-history-actions';
                for(const [action,label,style] of [['accepted','Đồng ý tham gia','btn-primary'],['rejected','Từ chối','btn-outline-danger']]){
                    const button=document.createElement('button');button.type='button';button.className='btn btn-sm '+style;button.textContent=label;button.onclick=()=>handleGroupInvitation(Number(invitation.group_id),action);actions.append(button);
                }
                row.append(info,actions);body.append(row);
            }
        }
        banner.hidden=pending.length===0;
        const heading=banner.querySelector('[data-invitation-heading]');if(heading)heading.textContent=`Bạn có ${pending.length} lời mời tham gia nhóm NCKH`;
    }
    const sent=document.getElementById('sentPendingInvitationBanner');
    if(sent && Array.isArray(sentInvitations)){
        sent.hidden=sentInvitations.length===0;
        const summary=sent.querySelector('[data-sent-invitation-summary]');if(summary)summary.textContent=sentInvitations.map(row=>row.full_name || row.student_code).join(', ');
    }
}
window.refreshInvitationBanners=refreshInvitationBanners;
const pendingInvitationResponses=new Set();
async function handleGroupInvitation(groupId, action, msgId) {
    groupId=Number(groupId);
    if(!groupId || !['accepted','rejected'].includes(action) || pendingInvitationResponses.has(groupId))return false;
    pendingInvitationResponses.add(groupId);
    let controls=[];
    try{
        let reason='';
        if(action==='rejected'){
            const result=await Swal.fire({title:'Từ chối lời mời vào nhóm',input:'textarea',inputLabel:'Lý do từ chối *',inputAttributes:{maxlength:400,rows:3},showCancelButton:true,confirmButtonText:'Xác nhận từ chối',cancelButtonText:'Đóng',confirmButtonColor:'#dc2626',inputValidator:value=>!value?.trim()?'Vui lòng nhập lý do từ chối.':undefined});
            if(!result.isConfirmed)return false;
            reason=result.value.trim();
        }
        controls=Array.from(document.querySelectorAll(`[data-pending-invitation-group="${groupId}"] button,button[onclick*="handleGroupInvitation(${groupId},"],button[onclick*="respondInvitation(${groupId},"]`)).map(node=>[node,node.disabled]);
        controls.forEach(([node])=>node.disabled=true);
        window._registrationRevision=(window._registrationRevision || 0)+1;
        window._notificationRevision=(window._notificationRevision || 0)+1;
        const response=await fetch('/api/topics/invitation',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({group_id:groupId,action,reason,msg_id:msgId})});
        const data=await response.json().catch(()=>({}));
        if(!response.ok)throw new Error(data.error || 'Chưa thể phản hồi lời mời. Vui lòng thử lại.');
        const banner=document.getElementById('globalPendingInvitationBanner');
        if(banner){
            banner.querySelectorAll(`[data-pending-invitation-group="${groupId}"]`).forEach(node=>node.remove());
            const count=banner.querySelectorAll('[data-pending-invitation-group]').length;
            banner.hidden=count===0;delete banner.dataset.invitationSignature;
            const heading=banner.querySelector('[data-invitation-heading]');if(heading)heading.textContent=`Bạn có ${count} lời mời tham gia nhóm NCKH`;
        }
        window.showToast?.(action==='accepted'?'Đã tham gia nhóm nghiên cứu.':'Đã từ chối lời mời tham gia nhóm.',action==='accepted'?'success':'info');
        window.checkAndLoadMyTopic?.();
        if(window.activeChatId)window.fetchChatMessages?.(true);
        return true;
    }catch(error){window.showToast?.(error.message || 'Không thể kết nối đến máy chủ.','warning');return false;}
    finally{
        pendingInvitationResponses.delete(groupId);
        controls.forEach(([node,disabled])=>{if(node.isConnected)node.disabled=disabled;});
        window._registrationRevision=(window._registrationRevision || 0)+1;
        window._notificationRevision=(window._notificationRevision || 0)+1;
        window._rosterSyncRequested=true;
        window.syncNotificationsLive?.(true);
    }
}

async function showEmailDeliveryStatus(){
    try{
        const response=await fetch('/api/notifications/delivery-status',{cache:'no-store'}),data=await response.json();
        if(!response.ok)throw new Error(data.error || 'Không đọc được trạng thái gửi email.');
        const counts=data.counts || {},last=data.last_attempt?new Date(data.last_attempt).toLocaleString('vi-VN'):'Chưa có lần thử gửi';
        const configuration=data.smtp_configured?'Đã có cấu hình tài khoản gửi.':'Chưa cấu hình tài khoản gửi email trên máy chủ.';
        await Swal.fire({title:'Trạng thái gửi email',html:`<p>${uiText(configuration)}</p><dl class="text-start"><dt>Thư mới đang chờ gửi tự động</dt><dd>${Number(data.automatic_pending || 0)}</dd><dt>Thư cũ đang giữ lại</dt><dd>${Number(data.legacy_pending || 0)}</dd><dt>Đã gửi</dt><dd>${Number(counts.sent || 0)}</dd><dt>Gửi thất bại</dt><dd>${Number(counts.failed || 0)}</dd><dt>Lần thử gửi gần nhất</dt><dd>${uiText(last)}</dd></dl><button type="button" class="btn btn-outline-secondary btn-sm" onclick="checkEmailConnection(this)">Kiểm tra kết nối Gmail</button><p id="emailConnectionResult" class="small mt-2" role="status"></p>`,confirmButtonText:'Đóng'});
    }catch(error){window.showToast?.(error.message,'warning');}
}

async function checkEmailConnection(button){
    const result=document.getElementById('emailConnectionResult');if(!result)return;
    button.disabled=true;result.textContent='Đang kiểm tra kết nối…';
    try{
        const response=await fetch('/api/notifications/delivery-status',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
        const data=await response.json();if(!response.ok)throw Error('Không kiểm tra được kết nối.');
        result.textContent=data.connected?(data.worker_requested?'Đã kết nối Gmail và khởi động bộ gửi thư.':'Đã kết nối Gmail. Bộ gửi thư sẽ thử lại theo lịch nền.'):({configuration_missing:'Chưa cấu hình tài khoản gửi.',authentication_failed:'Gmail từ chối đăng nhập. Hãy kiểm tra mật khẩu ứng dụng.',connection_failed:'Chưa kết nối được tới Gmail. Vui lòng thử lại.'}[data.reason] || 'Không kiểm tra được kết nối.');
    }catch(error){result.textContent=error.message;}finally{button.disabled=false;}
}

function validateBatchDateFields(prefix, report = false) {
    const start = document.getElementById(`${prefix}Start`);
    const end = document.getElementById(`${prefix}End`);
    const deadline = document.getElementById(`${prefix}SubmitDeadline`);
    const earliestEnd = Number.isFinite(start.valueAsNumber)
        ? new Date(start.valueAsNumber + 86_400_000).toISOString().split('T')[0]
        : '';

    end.min = earliestEnd;
    deadline.min = start.value;
    deadline.max = end.value;

    const wrongOrder = start.value && end.value && end.value <= start.value;
    end.setCustomValidity(wrongOrder ? 'Ngày kết thúc phải sau ngày bắt đầu.' : '');
    end.classList.toggle('is-invalid', Boolean(wrongOrder));
    if (wrongOrder) end.setAttribute('aria-invalid', 'true');
    else end.removeAttribute('aria-invalid');

    if (report) return [start, end, deadline].every(input => input.reportValidity());
}

document.addEventListener('DOMContentLoaded', () => {
    const today = batchToday();
    const dateInputPairs = [
        { start: 'createBatchStart', end: 'createBatchEnd' },
        { start: 'batch-start-date', end: 'batch-end-date' },
        { start: 'batchStartDate', end: 'batchEndDate' }
    ];

    dateInputPairs.forEach(pair => {
        const startEl = document.getElementById(pair.start);
        const endEl = document.getElementById(pair.end);

        if (startEl) {
            startEl.min = today;
            startEl.addEventListener('change', function() {
                if (endEl) {
                    endEl.min = this.value > today ? this.value : today;
                }
            });
        }
        if (endEl) {
            endEl.min = startEl?.value > today ? startEl.value : today;
        }
    });
    ['create', 'edit'].forEach(prefix => {
        bindBatchDateInputs(prefix);
        bindBatchAcademicYear(prefix);
    });
});

// APPROVE TOPIC (Giảng viên)
let _approveTopicId = null;
let _rejectTopicId = null;

function openApproveModal(topicId, topicName) {
    _approveTopicId = topicId;
    const nameEl = document.getElementById('approveTopicId');
    const labelEl = document.getElementById('approveTopicName');
    if (nameEl) nameEl.value = topicId;
    if (labelEl) labelEl.textContent = '"' + topicName + '"';
    const modal = new bootstrap.Modal(document.getElementById('modalConfirmGuide'));
    modal.show();
}

function openRejectModal(topicId) {
    _rejectTopicId = topicId;
    const input = document.getElementById('rejectTopicId');
    if (input) input.value = topicId;
    const modal = new bootstrap.Modal(document.getElementById('modalRejectGuide'));
    modal.show();
}

function showTopicDetail(name, desc, students) {
    Swal.fire({
        title: name,
        html: `<strong>Mô tả:</strong> ${desc || 'Không có mô tả chi tiết.'}<br><br><strong>Sinh viên thực hiện:</strong> ${students || 'Chưa rõ'}`,
        icon: 'info',
        confirmButtonColor: '#6366f1',
        confirmButtonText: 'Đóng'
    });
}

async function doApprove() {
    const topicId = _approveTopicId || document.getElementById('approveTopicId')?.value;
    if (!topicId) { Swal.fire('Lỗi', 'Không tìm thấy đề tài.', 'error'); return; }

    // Close modal
    bootstrap.Modal.getInstance(document.getElementById('modalConfirmGuide'))?.hide();

    try {
        const resp = await fetch(`/api/topics/${topicId}/approve`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: 'faculty_pending' })
        });
        const data = await resp.json();
        if (resp.ok) {
            await Swal.fire({
                icon: 'success',
                title: 'Đã duyệt!',
                text: 'Đề tài đã được chấp nhận hướng dẫn.',
                timer: 1800,
                showConfirmButton: false
            });
            location.reload();
        } else {
            Swal.fire('Lỗi', data.error || 'Không thể duyệt.', 'error');
        }
    } catch (e) {
        Swal.fire('Lỗi kết nối', e.message, 'error');
    }
}

async function doReject() {
    const topicId = _rejectTopicId || document.getElementById('rejectTopicId')?.value;
    const reason = document.getElementById('rejectNote')?.value?.trim();
    if (!topicId) { Swal.fire('Lỗi', 'Không tìm thấy đề tài.', 'error'); return; }
    if (!reason) { Swal.fire('Thiếu thông tin', 'Vui lòng nhập lý do từ chối.', 'warning'); return; }

    bootstrap.Modal.getInstance(document.getElementById('modalRejectGuide'))?.hide();

    try {
        const resp = await fetch(`/api/topics/${topicId}/approve`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: 'rejected', reason: reason, note: reason })
        });
        const data = await resp.json();
        if (resp.ok) {
            await Swal.fire({
                icon: 'info',
                title: 'Đã từ chối',
                text: 'Đã gửi phản hồi từ chối đến sinh viên.',
                timer: 1800,
                showConfirmButton: false
            });
            location.reload();
        } else {
            Swal.fire('Lỗi', data.error || 'Không thể từ chối.', 'error');
        }
    } catch (e) {
        Swal.fire('Lỗi kết nối', e.message, 'error');
    }
}

async function facultyApprove(topicId) {
    try {
        const quotaResponse = await fetch(`/api/topics/${topicId}/quota-info`);
        const quota = await quotaResponse.json();
        if (!quotaResponse.ok) throw new Error(quota.error || 'Không tải được thông tin phân công.');
        const mentor = quota.current_mentor;
        const payload = {};
        if (mentor?.is_exceeded) {
            const options = Object.fromEntries((quota.available_mentors || [])
                .filter(candidate => candidate.is_available && candidate.id !== mentor.id)
                .map(candidate => [candidate.id, `${candidate.name} (${candidate.active_groups}/${candidate.max_allowed} nhóm)`]));
            if (!Object.keys(options).length) {
                await Swal.fire({title:'Chưa thể phê duyệt',text:'Giảng viên đã đủ chỉ tiêu và chưa có giảng viên phù hợp còn chỗ. Hãy cập nhật phân công trước.',icon:'warning'});
                return;
            }
            const selection = await Swal.fire({title:'Chọn giảng viên thay thế',
                text:`${mentor.name} đã đủ chỉ tiêu ${mentor.max_allowed} nhóm.`,input:'select',
                inputOptions:options,inputPlaceholder:'Chọn giảng viên',showCancelButton:true,
                confirmButtonText:'Tiếp tục',cancelButtonText:'Hủy',
                inputValidator:value=>value ? undefined : 'Vui lòng chọn giảng viên phù hợp.'});
            if (!selection.isConfirmed) return;
            const reason = await Swal.fire({title:'Lý do điều chuyển',input:'textarea',
                inputAttributes:{maxlength:'5000'},showCancelButton:true,confirmButtonText:'Phê duyệt',cancelButtonText:'Hủy',
                inputValidator:value=>value?.trim() ? undefined : 'Vui lòng nhập lý do điều chuyển.'});
            if (!reason.isConfirmed) return;
            payload.new_mentor_id=Number(selection.value);
            payload.change_reason=reason.value.trim();
        } else {
            const confirmation=await Swal.fire({title:'Phê duyệt đề tài?',
                text:`Xác nhận hồ sơ với giảng viên hướng dẫn ${mentor?.name || 'đã phân công'} và thông báo cho nhóm.`,
                icon:'question',showCancelButton:true,confirmButtonText:'Phê duyệt',cancelButtonText:'Hủy'});
            if (!confirmation.isConfirmed) return;
        }
        const resp = await fetch(`/api/topics/${topicId}/faculty-approve`, {
            method: 'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
        });
        const data = await resp.json();
        if (resp.ok) {
            await Swal.fire({
                icon: 'success',
                title: 'Duyệt thành công',
                text: 'Đề tài đã được Khoa phê duyệt.',
                timer: 1800,
                showConfirmButton: false
            });
            location.reload();
        } else {
            Swal.fire({title:'Không thể phê duyệt',text:data.error || 'Hãy kiểm tra trạng thái hồ sơ.',icon:'warning'});
        }
    } catch (e) {
        Swal.fire({title:'Không thể thực hiện',text:e.message,icon:'error'});
    }
}

// ĐĂNG KÝ ĐỀ TÀI (Sinh viên)
document.addEventListener('DOMContentLoaded', function () {
    const btnSubmit = document.getElementById('btnSubmitRegister');
    if (btnSubmit) {
        btnSubmit.addEventListener('click', async function (e) {
            e.stopPropagation();
            const name = document.getElementById('topicName')?.value?.trim();
            const desc = document.getElementById('topicDesc')?.value?.trim();
            const batchId = document.getElementById('batchId')?.value;
            const mentorId = document.getElementById('mentor_id')?.value || document.getElementById('mentorId')?.value;
            const groupId = document.getElementById('groupId')?.value;

            if (!name || !batchId || !mentorId) {
                Swal.fire('Thiếu thông tin', 'Vui lòng điền đầy đủ tên đề tài, đợt và giảng viên.', 'warning');
                return;
            }
            
            const batchSelect = document.getElementById('batchId');
            const selectedOption = batchSelect.options[batchSelect.selectedIndex];
            if (selectedOption && selectedOption.getAttribute('data-expired') === 'true') {
                Swal.fire('Đã hết hạn', 'Đợt đăng ký này đã hết hạn. Bạn không thể đăng ký đề tài.', 'error');
                return;
            }

            
            // Nếu chưa có group, truyền 0 để server tự tạo
            const finalGroupId = groupId ? parseInt(groupId) : 0;

            try {
                const resp = await fetch('/api/topics/register', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ name, description: desc, batch_id: parseInt(batchId), mentor_id: parseInt(mentorId), group_id: finalGroupId, members: window.selectedMembersForGroup || [] })
                });
                const data = await resp.json();
                if (resp.ok || resp.status === 201) {
                    // Close modal if open
                    const modalConfirm = (typeof bootstrap !== 'undefined') ? (
                        bootstrap.Modal.getInstance(document.getElementById('modalConfirmRegister')) ||
                        bootstrap.Modal.getInstance(document.getElementById('modalRegisterTopic'))
                    ) : null;
                    if (modalConfirm) modalConfirm.hide();

                    await Swal.fire({
                        icon: 'success', title: 'Đăng ký thành công.',
                        text: 'Đề tài đã được gửi và đang chờ giảng viên duyệt.',
                        timer: 2000, showConfirmButton: false
                    });

                    if (typeof checkAndLoadMyTopic === 'function') {
                        await checkAndLoadMyTopic();
                        window.scrollTo({ top: 0, behavior: 'smooth' });
                    } else {
                        location.reload();
                    }
                } else {
                    Swal.fire('Lỗi', data.error || 'Đăng ký thất bại.', 'error');
                }
            } catch (ex) {
                Swal.fire('Lỗi kết nối', ex.message, 'error');
            }
        });
    }
    
    // Cancel topic registration if waiting for members
    window.cancelTopicRegistration = async function(topicId) {
        const decision=await Swal.fire({title:'Hủy đăng ký đề tài?',text:'Các lời mời tham gia nhóm của đề tài này sẽ bị hủy.',icon:'warning',showCancelButton:true,confirmButtonText:'Hủy đăng ký',cancelButtonText:'Giữ đề tài'});
        if (!decision.isConfirmed) return;
        
        try {
            const resp = await fetch(`/api/topics/${topicId}`, {
                method: 'DELETE'
            });
            const data = await resp.json();
            if (resp.ok) {
                // Đặt lại ID nhóm và trạng thái đề tài trên client
                window.currentGroupId = 0;
                window.currentMyTopic = null;

                // Tự động loại bỏ các thành viên đã từ chối khỏi danh sách mời tạm thời
                if (Array.isArray(window.regInvitedMembers)) {
                    window.regInvitedMembers = window.regInvitedMembers.filter(m => m.status !== 'rejected' && m.status !== 'declined');
                    window.regInvitedMembers.forEach(m => { m.status = 'pending'; });
                }
                if (typeof window.saveRegistrationDraft === 'function') {
                    window.saveRegistrationDraft();
                }

                Swal.fire({icon: 'success', title: 'Đã hủy', text: 'Đã hủy đăng ký đề tài thành công.', timer: 2000, showConfirmButton: false});
                if (typeof renderTopicFormView === 'function') {
                    renderTopicFormView();
                    window.scrollTo({ top: 0, behavior: 'smooth' });
                } else {
                    location.reload();
                }
            } else {
                Swal.fire('Lỗi', data.error || 'Không thể hủy đề tài.', 'error');
            }
        } catch (ex) {
            Swal.fire('Lỗi', ex.message, 'error');
        }
    };
    
    // Check batch expiration on page load
    const batchSelect = document.getElementById('batchId');
    if (batchSelect) {
        checkBatchExpiration(batchSelect);
    }

    // NỘP FILE (Sinh viên)
    const btnUpload = document.getElementById('btnUploadSubmission');
    if (btnUpload) {
        btnUpload.addEventListener('click', async function (e) {
            e.stopPropagation();
            const fileInput = document.getElementById('submissionFile');
            const topicId = document.getElementById('submissionTopicId')?.value;
            const uploaderId = document.getElementById('submissionUploaderId')?.value;
            const type = document.getElementById('submissionType')?.value;

            if (!fileInput?.files?.length) { Swal.fire('Chưa chọn file', 'Vui lòng chọn file trước khi nộp.', 'warning'); return; }
            if (!topicId) { Swal.fire('Thiếu thông tin', 'Không xác định được đề tài.', 'warning'); return; }

            const formData = new FormData();
            formData.append('file', fileInput.files[0]);
            formData.append('topic_id', topicId);
            formData.append('uploader_id', uploaderId);
            formData.append('type', type || 'report');

            try {
                const resp = await fetch('/api/submissions/upload', { method: 'POST', body: formData });
                const data = await resp.json();
                if (resp.ok || resp.status === 201) {
                    const modal = bootstrap.Modal.getInstance(document.getElementById('modalConfirmSubmit'));
                    if (modal) modal.hide();
                    await Swal.fire({ icon: 'success', title: 'Nộp thành công.', timer: 1800, showConfirmButton: false });
                    location.reload();
                } else {
                    Swal.fire('Lỗi', data.error || 'Nộp file thất bại.', 'error');
                }
            } catch (ex) {
                Swal.fire('Lỗi kết nối', ex.message, 'error');
            }
        });
    }

    // TẠO ĐỢT NCKH (API)
    const btnCreateBatch = document.getElementById('btnCreateBatch');
    if (btnCreateBatch) {
        btnCreateBatch.addEventListener('click', async function () {
            const name = document.getElementById('batchName')?.value?.trim();
            const startDate = document.getElementById('batchStartDate')?.value;
            const endDate = document.getElementById('batchEndDate')?.value;
            if (!name || !startDate || !endDate) {
                Swal.fire('Thiếu thông tin', 'Vui lòng điền đủ tên đợt và ngày.', 'warning'); return;
            }
            if (endDate <= startDate) {
                Swal.fire('Ngày chưa hợp lệ', 'Ngày kết thúc phải sau ngày bắt đầu.', 'warning'); return;
            }
            try {
                const resp = await fetch('/api/batches', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ name, start_date: startDate, end_date: endDate, status: 'active' })
                });
                const data = await resp.json();
                if (resp.ok || resp.status === 201) {
                    sessionStorage.setItem('active_admin_tab', 'batches');
                    window.location.hash = '#batches';
                    await Swal.fire({ icon: 'success', title: 'Tạo đợt thành công.', timer: 1600, showConfirmButton: false });
                    location.reload();
                } else {
                    Swal.fire('Lỗi', data.error || 'Tạo đợt thất bại.', 'error');
                }
            } catch (ex) {
                Swal.fire('Lỗi kết nối', ex.message, 'error');
            }
        });
    }

    // SỬA / XÓA ĐỢT NCKH
    document.querySelectorAll('.btn-delete-batch').forEach(btn => {
        btn.addEventListener('click', function(event) {
            event.preventDefault();
            deleteBatch(Number(this.dataset.id),this.dataset.name || 'đã chọn');
        });
    });

    document.querySelectorAll('.btn-edit-batch').forEach(btn => {
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            document.getElementById('editBatchId').value = this.getAttribute('data-id');
            document.getElementById('editBatchName').value = this.getAttribute('data-name');
            const endDate = this.dataset.end || '';
            const deadline = this.dataset.deadline || '';
            document.getElementById('editBatchStart').value = this.dataset.start || '';
            document.getElementById('editBatchEnd').value = endDate;
            document.getElementById('editBatchSubmitDeadline').value = deadline === endDate ? '' : deadline;
            validateBatchDateFields('editBatch');
            
            const year = this.getAttribute('data-year');
            if (year) {
                const yearInput = document.getElementById('editBatchYear');
                yearInput.value = year;
                yearInput.dataset.originalYear = year;
                updateBatchYearValidity(yearInput);
            }
            
            const type = this.getAttribute('data-type');
            if (type) document.getElementById('editBatchType').value = type;
            
            const status = this.getAttribute('data-status');
            if (status) document.getElementById('editBatchStatus').value = status;
            
            const descValue = this.getAttribute('data-desc') || '';
            document.getElementById('editBatchDesc').value = descValue;
            if (window.quillEdit) {
                // Remove trailing whitespace but keep html
                window.quillEdit.root.innerHTML = descValue;
            }
            document.getElementById('editBatchDoc').value = '';
            
            const currentDoc = this.getAttribute('data-doc');
            const docLabel = document.getElementById('editBatchDocCurrent');
            if(docLabel) {
                docLabel.textContent = currentDoc ? `Tài liệu hiện tại: ${currentDoc}` : 'Chưa có tài liệu đính kèm.';
            }
        });
    });

    // TẠO NHÓM (API)
    const btnCreateGroup = document.getElementById('btnCreateGroup');
    if (btnCreateGroup) {
        btnCreateGroup.addEventListener('click', async function () {
            const name = document.getElementById('groupName')?.value?.trim();
            const batchId = document.getElementById('groupBatchId')?.value;
            const leaderId = document.getElementById('groupLeaderId')?.value;
            if (!name || !batchId || !leaderId) {
                Swal.fire('Thiếu thông tin', 'Vui lòng điền đủ thông tin nhóm.', 'warning'); return;
            }
            try {
                const resp = await fetch('/api/groups', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ name, batch_id: parseInt(batchId), leader_id: parseInt(leaderId) })
                });
                const data = await resp.json();
                if (resp.ok || resp.status === 201) {
                    await Swal.fire({ icon: 'success', title: 'Tạo nhóm thành công.', timer: 1600, showConfirmButton: false });
                    location.reload();
                } else {
                    Swal.fire('Lỗi', data.error || 'Tạo nhóm thất bại.', 'error');
                }
            } catch (ex) {
                Swal.fire('Lỗi kết nối', ex.message, 'error');
            }
        });
    }
});

// SAVE BATCH (standalone, called by onclick)
async function saveBatch() {
    if (typeof window.syncBatchDescFromEditor === 'function') {
        window.syncBatchDescFromEditor();
    }
    const name = document.getElementById('batch-name')?.value?.trim();
    const year = document.getElementById('batch-year')?.value?.trim() || '2025-2026';
    const startDate = document.getElementById('batch-start-date')?.value;
    const endDate = document.getElementById('batch-end-date')?.value;
    const type = document.getElementById('batch-type')?.value;
    const description = document.getElementById('batch-description')?.value;
    const fileInput = document.getElementById('batch-file');

    if (!name) {
        Swal.fire('Thiếu thông tin', 'Vui lòng nhập tên đợt triển khai.', 'warning');
        return;
    }
    if (!startDate || !endDate || endDate <= startDate) {
        Swal.fire('Ngày chưa hợp lệ', 'Chọn ngày bắt đầu và ngày kết thúc sau ngày bắt đầu.', 'warning');
        return;
    }

    const formData = new FormData();
    formData.append('name', name);
    formData.append('academic_year', year);
    formData.append('type', type || 'NCKH Standard');
    if (startDate) formData.append('start_date', startDate);
    if (endDate) {
        formData.append('end_date', endDate);
        formData.append('submission_deadline', endDate);
    }
    if (description) formData.append('description', description);
    if (fileInput && fileInput.files && fileInput.files.length > 0) {
        formData.append('guidance_doc', fileInput.files[0]);
    }

    // Close the modal
    const modalEl = document.getElementById('modalCreateBatch');
    if (modalEl) bootstrap.Modal.getInstance(modalEl)?.hide();

    try {
        const resp = await fetch('/api/batches', {
            method: 'POST',
            body: formData
        });
        const data = await resp.json();
        if (resp.ok || resp.status === 201) {
            sessionStorage.setItem('active_admin_tab', 'batches');
            window.location.hash = '#batches';
            await Swal.fire({ icon: 'success', title: 'Đã tạo đợt mới!', text: `"${name}" đã được ban hành.`, timer: 1800, showConfirmButton: false });
            location.reload();
        } else {
            Swal.fire('Lỗi', data.error || 'Tạo đợt thất bại.', 'error');
        }
    } catch (ex) {
        Swal.fire('Lỗi kết nối', ex.message, 'error');
    }
}

// ĐẶT LỊCH HẸN
document.addEventListener('DOMContentLoaded', function () {
    const btnSubmitMeeting = document.getElementById('btnSubmitMeeting');
    if (btnSubmitMeeting) {
        btnSubmitMeeting.addEventListener('click', async function() {
            const title = document.getElementById('meetingTitle')?.value?.trim();
            const desc = document.getElementById('meetingDesc')?.value?.trim();
            const dateVal = document.getElementById('meetingDate')?.value;
            const startTimeVal = document.getElementById('meetingStartTime')?.value;
            const endTimeVal = document.getElementById('meetingEndTime')?.value;
            const topicId = document.getElementById('meetingTopicId')?.value;

            // Hỗ trợ cả form cũ (meetingTime) nếu có
            let time = document.getElementById('meetingTime')?.value;
            let startIso = '';
            let endIso = '';

            if (dateVal && startTimeVal && endTimeVal) {
                // Validate giờ kết thúc > giờ bắt đầu
                if (endTimeVal <= startTimeVal) {
                    return Swal.fire('Lỗi thời gian', 'Giờ kết thúc cuộc họp phải sau giờ bắt đầu!', 'warning');
                }

                // Validate khung giờ hành chính (07:30 - 17:30)
                if (startTimeVal < '07:30' || endTimeVal > '17:30') {
                    return Swal.fire('Ngoài giờ hành chính', 'Lịch hẹn phải nằm trong khung giờ hành chính (từ 07:30 đến 17:30)!', 'warning');
                }

                startIso = `${dateVal}T${startTimeVal}`;
                endIso = `${dateVal}T${endTimeVal}`;
            } else if (time) {
                startIso = time;
                endIso = time;
            } else {
                return Swal.fire('Thiếu thông tin', 'Vui lòng chọn ngày họp, giờ bắt đầu và giờ kết thúc!', 'warning');
            }

            if (!title) {
                return Swal.fire('Thiếu thông tin', 'Vui lòng nhập tiêu đề cuộc họp.', 'warning');
            }

            try {
                const resp = await fetch('/api/calendar/events', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        title: title,
                        description: desc,
                        start_time: startIso,
                        end_time: endIso,
                        topic_id: topicId ? parseInt(topicId) : null
                    })
                });
                const data = await resp.json();
                if (resp.ok || resp.status === 201) {
                    bootstrap.Modal.getInstance(document.getElementById('modalScheduleMeeting'))?.hide();
                    await Swal.fire({
                        icon: 'success', title: 'Đặt lịch thành công.',
                        text: 'Lịch họp đã được lưu vào hệ thống.',
                        timer: 2000, showConfirmButton: false
                    });
                    location.reload();
                } else {
                    Swal.fire('Lỗi', data.error || 'Đặt lịch thất bại.', 'error');
                }
            } catch (e) {
                Swal.fire('Lỗi kết nối', e.message, 'error');
            }
        });
    }
});

// NỘP FILE BÁO CÁO
document.addEventListener('DOMContentLoaded', function () {
    const btnUpload = document.getElementById('btnUploadSubmission');
    if (btnUpload) {
        btnUpload.addEventListener('click', async function() {
            const fileInput = document.getElementById('submissionFile');
            const type = document.getElementById('submissionType')?.value;
            const topicId = document.getElementById('submissionTopicId')?.value;
            const uploaderId = document.getElementById('submissionUploaderId')?.value;

            if (!fileInput || !fileInput.files.length) {
                Swal.fire('Chưa chọn file', 'Vui lòng chọn file để nộp.', 'warning');
                return;
            }
            if (!topicId) {
                Swal.fire('Lỗi', 'Không tìm thấy đề tài. Hãy đăng ký đề tài trước.', 'error');
                return;
            }

            const formData = new FormData();
            formData.append('file', fileInput.files[0]);
            formData.append('topic_id', topicId);
            formData.append('uploader_id', uploaderId || '');
            formData.append('type', type || 'report');

            btnUpload.disabled = true;
            btnUpload.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang nộp...';

            try {
                const resp = await fetch('/api/submissions/upload', {
                    method: 'POST',
                    body: formData
                });
                const data = await resp.json();
                if (resp.ok || resp.status === 201) {
                    bootstrap.Modal.getInstance(document.getElementById('modalConfirmSubmit'))?.hide();
                    await Swal.fire({
                        icon: 'success', title: 'Nộp thành công.',
                        text: 'File báo cáo đã được lưu vào hệ thống.',
                        timer: 2000, showConfirmButton: false
                    });
                    fileInput.value = '';
                } else {
                    Swal.fire('Lỗi', data.error || 'Nộp file thất bại.', 'error');
                }
            } catch (e) {
                Swal.fire('Lỗi kết nối', e.message, 'error');
            } finally {
                btnUpload.disabled = false;
                btnUpload.innerHTML = 'Nộp ngay';
            }
        });
    }
});

// LỊCH ĐỘNG (DYNAMIC CALENDAR)
let currentCalDate = new Date();
const monthNames = ["Tháng 1", "Tháng 2", "Tháng 3", "Tháng 4", "Tháng 5", "Tháng 6", "Tháng 7", "Tháng 8", "Tháng 9", "Tháng 10", "Tháng 11", "Tháng 12"];

document.addEventListener('DOMContentLoaded', function() {
    if (document.getElementById('calendar-grid')) {
        renderCalendar();
        document.getElementById('prev-month-btn')?.addEventListener('click', () => {
            currentCalDate.setMonth(currentCalDate.getMonth() - 1);
            renderCalendar();
        });
        document.getElementById('next-month-btn')?.addEventListener('click', () => {
            currentCalDate.setMonth(currentCalDate.getMonth() + 1);
            renderCalendar();
        });
    }
});

async function renderCalendar() {
    const grid = document.getElementById('calendar-grid');
    const monthYearText = document.getElementById('calendar-month-year');
    if (!grid || !monthYearText) return;

    monthYearText.textContent = `${monthNames[currentCalDate.getMonth()]}, ${currentCalDate.getFullYear()}`;

    // Get first day of month
    const firstDayIndex = new Date(currentCalDate.getFullYear(), currentCalDate.getMonth(), 1).getDay();
    // Get total days in month
    const lastDay = new Date(currentCalDate.getFullYear(), currentCalDate.getMonth() + 1, 0).getDate();
    // Get prev month last days
    const prevLastDay = new Date(currentCalDate.getFullYear(), currentCalDate.getMonth(), 0).getDate();

    // Setup HTML string
    let html = '';
    
    // Fetch events from API
    let events = [];
    try {
        const resp = await fetch('/api/calendar/events');
        if (resp.ok) events = await resp.json();
    } catch (e) { console.error('Error fetching events:', e); }

    // Map events by date (DD)
    const eventMap = {};
    events.forEach(ev => {
        if (!ev.start_time) return;
        const d = new Date(ev.start_time);
        if (d.getMonth() === currentCalDate.getMonth() && d.getFullYear() === currentCalDate.getFullYear()) {
            const day = d.getDate();
            if (!eventMap[day]) eventMap[day] = [];
            eventMap[day].push(ev);
        }
    });

    let dayCount = 1;
    let nextDayCount = 1;

    for (let row = 0; row < 6; row++) {
        html += '<tr>';
        for (let col = 0; col < 7; col++) {
            if (row === 0 && col < firstDayIndex) {
                // Prev month days
                html += `<td class="opacity-25">${prevLastDay - firstDayIndex + col + 1}</td>`;
            } else if (dayCount > lastDay) {
                // Next month days
                html += `<td class="opacity-25">${nextDayCount++}</td>`;
            } else {
                // Current month days
                const todayClass = (dayCount === new Date().getDate() && currentCalDate.getMonth() === new Date().getMonth() && currentCalDate.getFullYear() === new Date().getFullYear()) ? 'calendar-today bg-light' : '';
                
                let dayEventsHtml = '';
                if (eventMap[dayCount]) {
                    eventMap[dayCount].forEach(e => {
                        dayEventsHtml += `<div class="event-chip bg-primary text-white mt-1 p-1 rounded small text-truncate" style="font-size:10px;" title="${uiText(e.title)}">${uiText(e.title)}</div>`;
                    });
                }
                
                html += `<td class="${todayClass} position-relative align-top" style="height:80px;">
                            <div class="d-flex justify-content-between"><span class="fw-bold">${dayCount}</span></div>
                            ${dayEventsHtml}
                         </td>`;
                dayCount++;
            }
        }
        html += '</tr>';
        if (dayCount > lastDay && row >= 4) break;
    }
    grid.innerHTML = html;
}

// UPDATE TOPIC (Faculty)
function openEditTopicModal(id, title, desc, mentorId, batchId, status, batchName = '') {
    document.getElementById('editTopicId').value = id;
    document.getElementById('editTopicTitle').value = title;
    document.getElementById('editTopicDesc').value = desc;
    document.getElementById('editTopicDescDisplay').innerHTML = window.uiRichText(desc || '<p>Chưa có mô tả.</p>');
    document.getElementById('editTopicReason').value = '';
    if (mentorId) {
        document.getElementById('editTopicMentor').value = mentorId;
    } else {
        document.getElementById('editTopicMentor').value = '';
    }
    if (batchId) {
        const batches = document.getElementById('editTopicBatch');
        if (!Array.from(batches.options).some(option=>option.value===String(batchId))) batches.add(new Option(batchName || `Đợt #${batchId}`, batchId));
        document.getElementById('editTopicBatch').value = batchId;
    } else {
        document.getElementById('editTopicBatch').value = '';
    }
    if (status) {
        document.getElementById('editTopicStatus').value = status;
    }
    
    const modal = new bootstrap.Modal(document.getElementById('modalEditTopic'));
    modal.show();
}

async function submitEditTopic() {
    const id = document.getElementById('editTopicId').value;
    const status = document.getElementById('editTopicStatus').value;

    try {
        const resp = await fetch(`/api/topics/${id}`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                status: status || null,
                reason: document.getElementById('editTopicReason').value.trim()
            })
        });
        const data = await resp.json();
        if (resp.ok) {
            await Swal.fire({
                icon: 'success',
                title: 'Thành công',
                text: 'Cập nhật đề tài thành công.',
                timer: 1500,
                showConfirmButton: false
            });
            location.reload();
        } else {
            Swal.fire('Lỗi', data.error || 'Cập nhật thất bại.', 'error');
        }
    } catch (e) {
        Swal.fire('Lỗi kết nối', e.message, 'error');
    }
}

function checkBatchExpiration(selectElement) {
    const btnSubmit = document.getElementById('btnSubmitRegister');
    const guidanceLink = document.getElementById('guidanceLink');
    if (!selectElement || !btnSubmit) return;
    
    const selectedOption = selectElement.options[selectElement.selectedIndex];
    if (selectedOption && selectedOption.getAttribute('data-expired') === 'true') {
        btnSubmit.disabled = true;
        btnSubmit.classList.add('opacity-50');
        btnSubmit.innerHTML = 'ĐỢT ĐĂNG KÝ ĐÃ KHÓA';
    } else {
        btnSubmit.disabled = false;
        btnSubmit.classList.remove('opacity-50');
        btnSubmit.innerHTML = '<i class="fa-solid fa-paper-plane" aria-hidden="true"></i> Gửi đăng ký';
    }
    
    if (guidanceLink && selectedOption) {
        const docName = selectedOption.getAttribute('data-guidance');
        if (docName) {
            guidanceLink.style.display = 'inline-block';
            guidanceLink.href = '/static/uploads/' + encodeURIComponent(docName);
        } else {
            guidanceLink.style.display = 'none';
        }
    }
}

// PORTFOLIO (Hồ sơ năng lực)
async function submitAddSkill() {
    const name = document.getElementById('skillName')?.value?.trim();
    if (!name) return Swal.fire('Lỗi', 'Vui lòng nhập tên kỹ năng.', 'warning');
    try {
        const res = await fetch('/api/profile/skills', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({name})
        });
        if (res.ok) location.reload();
        else Swal.fire('Lỗi', 'Thêm thất bại.', 'error');
    } catch (e) { console.error(e); }
}

async function submitAddAchievement() {
    const name = document.getElementById('achName')?.value?.trim();
    const year = document.getElementById('achYear')?.value?.trim();
    const desc = document.getElementById('achDesc')?.value?.trim();
    if (!name) return Swal.fire('Lỗi', 'Vui lòng nhập tên giải thưởng.', 'warning');
    try {
        const res = await fetch('/api/profile/achievements', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({name, year, description: desc})
        });
        if (res.ok) location.reload();
        else Swal.fire('Lỗi', 'Thêm thất bại.', 'error');
    } catch (e) { console.error(e); }
}

async function submitAddExperience() {
    const project_name = document.getElementById('expName')?.value?.trim();
    const role = document.getElementById('expRole')?.value?.trim();
    const duration = document.getElementById('expDuration')?.value?.trim();
    const desc = document.getElementById('expDesc')?.value?.trim();
    if (!project_name) return Swal.fire('Lỗi', 'Vui lòng nhập tên dự án.', 'warning');
    try {
        const res = await fetch('/api/profile/experiences', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({project_name, role, duration, description: desc})
        });
        if (res.ok) location.reload();
        else Swal.fire('Lỗi', 'Thêm thất bại.', 'error');
    } catch (e) { console.error(e); }
}

async function deletePortfolioItem(type, id) {
    if (!confirm('Bạn có chắc chắn muốn xóa mục này?')) return;
    try {
        const res = await fetch(`/api/profile/${type}/${id}`, {
            method: 'DELETE'
        });
        if (res.ok) location.reload();
        else Swal.fire('Lỗi', 'Xóa thất bại.', 'error');
    } catch (e) { console.error(e); }
}

let publicProfileRevision=0;
async function viewPublicProfile(userId) {
    const revision=++publicProfileRevision;
    const modal = new bootstrap.Modal(document.getElementById('modalPublicProfile'));
    modal.show();
    
    const content = document.getElementById('publicProfileContent');
    content.innerHTML = `
        <div class="text-center py-5">
            <div class="spinner-border text-primary" role="status"></div>
            <div class="mt-2 text-muted">Đang tải hồ sơ...</div>
        </div>
    `;
    
    try {
        const res = await fetch(`/api/profile/${userId}`);
        if (!res.ok) throw new Error('Không thể tải hồ sơ');
        const data = await res.json();
        
        const fragment = await fetch(`/api/profile/${userId}/portfolio?preview=1`);
        if (!fragment.ok) throw new Error('Không thể tải Portfolio');
        const portfolio=await fragment.text();
        if(revision!==publicProfileRevision)return;
        content.innerHTML = `<div class="mb-4"><h4 class="fw-bold">${uiText(data.full_name)}</h4><p class="small text-muted">${uiText(data.student_id || data.username)} · ${uiText(data.email)}</p><div class="rich-text">${data.bio || ''}</div><a class="btn btn-outline-primary btn-sm" href="/profile/${Number(data.id)}">Mở Portfolio đầy đủ</a></div>` + portfolio;

    } catch (e) {
        content.innerHTML = `<div class="text-center text-danger py-4"><i class="fa-solid fa-triangle-exclamation mb-2 fs-2"></i><br>${e.message}</div>`;
    }
}

// LECTURER PROGRESS TRACKING
function openAddMilestoneModal(topicId) {
    document.getElementById('milestoneTopicId').value = topicId;
    document.getElementById('milestoneName').value = '';
    document.getElementById('milestoneDeadline').value = '';
    new bootstrap.Modal(document.getElementById('modalAddMilestone')).show();
}

async function submitAddMilestone() {
    const topicId = document.getElementById('milestoneTopicId').value;
    const name = document.getElementById('milestoneName').value.trim();
    const deadline = document.getElementById('milestoneDeadline').value;
    if (!name || !deadline) return Swal.fire('Lỗi', 'Vui lòng điền đủ thông tin', 'warning');
    
    try {
        const res = await fetch(`/api/topics/${topicId}/milestones`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({name, deadline})
        });
        if (res.ok) {
            Swal.fire('Thành công', 'Đã thêm cột mốc!', 'success').then(() => location.reload());
        } else {
            Swal.fire('Lỗi', 'Thêm thất bại', 'error');
        }
    } catch (e) { console.error(e); }
}

function updateMilestoneProgress(milestoneId, currentPct, name) {
    document.getElementById('updateMilestoneId').value = milestoneId;
    document.getElementById('updateMilestoneNameLabel').innerText = name;
    document.getElementById('updateMilestonePct').value = currentPct;
    document.getElementById('pctDisplay').innerText = currentPct + '%';
    new bootstrap.Modal(document.getElementById('modalUpdateProgress')).show();
}

async function submitUpdateProgress() {
    const milestoneId = document.getElementById('updateMilestoneId').value;
    const pct = document.getElementById('updateMilestonePct').value;
    
    try {
        const res = await fetch(`/api/topics/0/progress`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({milestone_id: parseInt(milestoneId), percentage: parseInt(pct)})
        });
        if (res.ok) {
            Swal.fire('Thành công', 'Đã cập nhật tiến độ!', 'success').then(() => location.reload());
        } else {
            Swal.fire('Lỗi', 'Cập nhật thất bại', 'error');
        }
    } catch (e) { console.error(e); }
}

async function submitEditProfile() {
    const id = document.getElementById('editProfileId') ? document.getElementById('editProfileId').value : '';
    const dobInput = document.getElementById('editProfileDob');
    if (dobInput && dobInput.value.trim() && typeof validateDobString === 'function') {
        const valRes = validateDobString(dobInput.value);
        if (!valRes.valid) {
            Swal.fire('Ngày sinh không hợp lệ', valRes.message, 'warning');
            dobInput.focus();
            return;
        }
    }
    const name = document.getElementById('editProfileName') ? document.getElementById('editProfileName').value.trim() : '';
    const email = document.getElementById('editProfileEmail') ? document.getElementById('editProfileEmail').value.trim() : '';
    const phone = document.getElementById('editProfilePhone') ? document.getElementById('editProfilePhone').value.trim() : '';
    const bio = document.getElementById('editProfileBio') ? document.getElementById('editProfileBio').value.trim() : '';
    const faculty = document.getElementById('editProfileFaculty') ? document.getElementById('editProfileFaculty').value.trim() : '';
    const dob = document.getElementById('editProfileDob') ? document.getElementById('editProfileDob').value.trim() : '';
    const gender = document.getElementById('editProfileGender') ? document.getElementById('editProfileGender').value : '';
    const hometown = document.getElementById('editProfileHometown') ? document.getElementById('editProfileHometown').value.trim() : '';
    const id_card = document.getElementById('editProfileIdCard') ? document.getElementById('editProfileIdCard').value.trim() : '';
    const address = document.getElementById('editProfileAddress') ? document.getElementById('editProfileAddress').value.trim() : '';
    const class_name = document.getElementById('editProfileClass') ? document.getElementById('editProfileClass').value.trim() : '';
    const major = document.getElementById('editProfileMajor') ? document.getElementById('editProfileMajor').value : '';

    const payload = {
        full_name: name,
        email: email,
        phone: phone,
        bio: bio,
        faculty: faculty
    };
    if (dob) payload.dob = dob;
    if (gender) payload.gender = gender;
    if (hometown) payload.hometown = hometown;
    if (id_card) payload.id_card = id_card;
    if (address) payload.address = address;
    if (class_name) payload.class_name = class_name;
    if (major) payload.major = major;

    try {
        const res = await fetch(`/api/profile/${id}`, {
            method: 'PUT',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (res.ok) {
            Swal.fire({
                icon: 'success',
                title: 'Thành công',
                text: 'Cập nhật hồ sơ sinh viên thành công.',
                timer: 2000,
                showConfirmButton: false
            }).then(() => location.reload());
        } else {
            Swal.fire('Lỗi', data.error || 'Cập nhật thất bại', 'error');
        }
    } catch (e) {
        Swal.fire('Lỗi', 'Không thể kết nối đến máy chủ', 'error');
    }
}

function batchToday() {
    const date = new Date();
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

function batchDateText(value) {
    const parts = value.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    return parts ? `${parts[3]}/${parts[2]}/${parts[1]}` : '';
}

function syncBatchDateDisplay(input, force = false) {
    if (!input) return;
    const display = document.getElementById(`${input.id}Display`);
    if (!display) return;
    if (!force && (display.dataset.batchDateDirty === '1' || input.dataset.batchDateError)) return;
    display.value = batchDateText(input.value);
    display.dataset.batchDateDirty = '0';
    display.setCustomValidity('');
    display.classList.toggle('is-invalid', false);
    input.setCustomValidity('');
    input.dataset.batchDateError = '';
}

function focusBatchDate(input) {
    (document.getElementById(`${input.id}Display`) || input).focus();
}

function bindBatchDateInputs(prefix) {
    ['Start', 'End'].forEach(part => {
        const input = document.getElementById(`${prefix}Batch${part}`);
        const display = document.getElementById(`${prefix}Batch${part}Display`);
        if (!input || !display) return;
        const commit = () => {
            if (display.dataset.batchDateDirty !== '1' && display.value === batchDateText(input.value)) return;
            const text = display.value.trim();
            const match = text.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
            let iso = '', error = '';
            if (text) {
                const [day, month, year] = match ? match.slice(1).map(Number) : [0, 0, 0];
                const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
                const lastDay = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
                if (year > 0 && day > 0 && day <= lastDay) {
                    iso = `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
                } else {
                    error = 'Vui lòng nhập ngày có thật theo định dạng dd/mm/yyyy.';
                }
            }
            input.value = iso;
            input.dataset.batchDateError = error;
            input.setCustomValidity(error);
            display.setCustomValidity(error);
            display.classList.toggle('is-invalid', Boolean(error));
            display.dataset.batchDateDirty = '0';
            if (iso) input.dispatchEvent(new Event('change', { bubbles: true }));
        };
        display.commitBatchDate = commit;
        display.addEventListener('input', () => {
            // Preserve the user's text and caret until blur or Save commits the date.
            display.dataset.batchDateDirty = '1';
            display.setCustomValidity('');
            display.classList.toggle('is-invalid', false);
            input.setCustomValidity('');
            input.dataset.batchDateError = '';
        });
        display.addEventListener('blur', commit);
        input.addEventListener('change', () => syncBatchDateDisplay(input, true));
        document.getElementById(`${input.id}Picker`)?.addEventListener('click', () => {
            if (typeof input.showPicker === 'function') input.showPicker();
            else input.click();
        });
        document.getElementById(prefix === 'create' ? 'modalCreateBatch' : 'modalEditBatch')?.addEventListener('show.bs.modal', () => syncBatchDateDisplay(input, true));
        syncBatchDateDisplay(input);
    });
}

function commitBatchDates(prefix) {
    ['Start', 'End'].forEach(part => {
        document.getElementById(`${prefix}Batch${part}Display`)?.commitBatchDate?.();
    });
}

function batchAcademicYearError(value, existing = '') {
    const match = value.trim().match(/^([1-9]\d{3})-([1-9]\d{3})$/);
    if (!match || Number(match[2]) !== Number(match[1]) + 1) return 'Năm học có dạng YYYY-YYYY, hai năm liên tiếp.';
    if (value.trim() === existing) return '';
    const currentYear = Number(batchToday().slice(0, 4));
    if (Number(match[1]) < currentYear) return `Năm bắt đầu của năm học phải lớn hơn hoặc bằng năm hiện tại (${currentYear}).`;
    return '';
}

function updateBatchYearValidity(input) {
    const error = batchAcademicYearError(input.value, input.dataset?.originalYear || '');
    input.setCustomValidity(error);
    input.classList.toggle('is-invalid', Boolean(error));
    return error;
}

function readBatchAcademicYear(prefix) {
    const input = document.getElementById(`${prefix}BatchYear`);
    const error = updateBatchYearValidity(input);
    if (error) {
        Swal.fire('Năm học không hợp lệ', error, 'warning');
        input.focus();
        return null;
    }
    return input.value.trim();
}

function bindBatchAcademicYear(prefix) {
    const yearInput = document.getElementById(`${prefix}BatchYear`);
    const startInput = document.getElementById(`${prefix}BatchStart`);
    const endInput = document.getElementById(`${prefix}BatchEnd`);
    if (!yearInput || !startInput || !endInput) return;

    const dateInYear = (input, year, fallback) => {
        const parts = input.value.match(/^\d{4}-(\d{2})-(\d{2})$/);
        const [month, day] = parts ? [Number(parts[1]), Number(parts[2])] : fallback;
        const lastDay = new Date(year, month, 0).getDate();
        return `${year}-${String(month).padStart(2, '0')}-${String(Math.min(day, lastDay)).padStart(2, '0')}`;
    };
    const updateMinimum = () => {
        const today = prefix === 'create' ? batchToday() : '';
        endInput.min = startInput.value > today ? startInput.value : today;
    };
    const applyYears = (firstYear, changedDate) => {
        const startWasEmpty = !startInput.value;
        if (changedDate !== 'start') startInput.value = dateInYear(startInput, firstYear, [9, 1]);
        if (changedDate !== 'end') endInput.value = dateInYear(endInput, firstYear + 1, [8, 31]);
        const today = batchToday();
        if (prefix === 'create' && startWasEmpty && firstYear === Number(today.slice(0, 4)) && startInput.value < today) {
            startInput.value = today;
        }
        updateMinimum();
        syncBatchDateDisplay(startInput);
        syncBatchDateDisplay(endInput);
    };
    const fromAcademicYear = () => {
        if (updateBatchYearValidity(yearInput)) return;
        const match = yearInput.value.trim().match(/^([1-9]\d{3})-([1-9]\d{3})$/);
        yearInput.value = `${match[1]}-${match[2]}`;
        applyYears(Number(match[1]));
    };
    const fromDate = (input, changedDate) => {
        // Native date inputs expose 0002/0020/0202 while a year is still being typed.
        const match = input.value.match(/^([1-9]\d{3})-\d{2}-\d{2}$/);
        if (!match || input.validity.badInput || (prefix === 'create' && input.value < batchToday())) return;
        const firstYear = Number(match[1]) - (changedDate === 'end' ? 1 : 0);
        if (firstYear < 1000 || firstYear > 9998) return;
        const year = `${firstYear}-${firstYear + 1}`;
        if (batchAcademicYearError(year)) return;
        yearInput.value = year;
        updateBatchYearValidity(yearInput);
        applyYears(firstYear, changedDate);
    };

    yearInput.addEventListener('input', fromAcademicYear);
    yearInput.addEventListener('change', () => {
        fromAcademicYear();
        if (yearInput.validationMessage) yearInput.reportValidity();
    });
    startInput.addEventListener('change', () => fromDate(startInput, 'start'));
    endInput.addEventListener('change', () => fromDate(endInput, 'end'));
    if (prefix === 'create') {
        document.getElementById('modalCreateBatch')?.addEventListener('show.bs.modal', fromAcademicYear);
        fromAcademicYear();
    }
}

function readBatchDates(prefix) {
    commitBatchDates(prefix);
    const inputs = [
        [document.getElementById(`${prefix}BatchStart`), 'Ngày bắt đầu'],
        [document.getElementById(`${prefix}BatchEnd`), 'Ngày kết thúc']
    ];
    for (const [input, label] of inputs) {
        if (input && (input.validity.badInput || input.dataset?.batchDateError)) {
            Swal.fire('Ngày không hợp lệ', `${label} không hợp lệ. Vui lòng chọn ngày có thật bằng biểu tượng lịch.`, 'warning');
            focusBatchDate(input);
            return null;
        }
        if (!input || !input.value) {
            Swal.fire('Thiếu ngày', `Vui lòng chọn ${label.toLowerCase()} đợt NCKH.`, 'warning');
            if (input) focusBatchDate(input);
            return null;
        }
    }
    const startDate = inputs[0][0].value;
    const endDate = inputs[1][0].value;
    const today = batchToday();
    if (prefix === 'create' && startDate < today) {
        Swal.fire('Ngày bắt đầu đã qua', `Ngày bắt đầu đợt mới phải từ hôm nay (${today.split('-').reverse().join('/')}) trở đi.`, 'warning');
        focusBatchDate(inputs[0][0]);
        return null;
    }
    if (startDate >= endDate) {
        Swal.fire('Khoảng thời gian không hợp lệ', 'Ngày kết thúc phải sau ngày bắt đầu đợt NCKH.', 'warning');
        focusBatchDate(inputs[1][0]);
        return null;
    }

    // The deadline is hidden in these forms. Keep it only while it fits the new dates.
    const deadlineInput = document.getElementById(`${prefix}BatchSubmitDeadline`);
    let submitDeadline = deadlineInput?.value || endDate;
    if (submitDeadline < startDate || submitDeadline > endDate) submitDeadline = endDate;
    return { startDate, endDate, submitDeadline };
}

// THÊM ĐỢT NCKH MỚI
async function submitCreateBatch() {
    const name = document.getElementById('createBatchName').value.trim();
    const type = document.getElementById('createBatchType').value;
    const desc = document.getElementById('createBatchDesc').value.trim();
    
    if (!name) return Swal.fire('Lỗi', 'Vui lòng nhập tên đợt triển khai', 'warning');
    commitBatchDates('create');
    const year = readBatchAcademicYear('create');
    if (!year) return;
    const dates = readBatchDates('create');
    if (!dates) return;
    const { startDate, endDate, submitDeadline } = dates;
    
    try {
        const formData = new FormData();
        formData.append('name', name);
        formData.append('academic_year', year);
        formData.append('type', type);
        formData.append('start_date', startDate);
        formData.append('submission_deadline', submitDeadline);
        formData.append('end_date', endDate);
        formData.append('description', desc);
        
        const fileInput = document.getElementById('createBatchDoc');
        if (fileInput.files.length > 0) {
            for (let i = 0; i < fileInput.files.length; i++) {
                formData.append('guidance_doc', fileInput.files[i]);
            }
        }
        
        const res = await fetch('/api/batches', {
            method: 'POST',
            body: formData
        });
        const data = await res.json();
        if (res.ok) {
            if (year) {
                try {
                    await fetch('/faculty/set-academic-year', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({year: year})
                    });
                } catch (e) {
                    console.error('Error updating academic year:', e);
                }
            }
            Swal.fire('Thành công', 'Đã tạo đợt mới thành công.', 'success').then(() => location.reload());
        } else {
            Swal.fire('Lỗi', data.error || 'Tạo đợt thất bại', 'error');
        }
    } catch (e) {
        console.error(e);
        Swal.fire('Lỗi kết nối', 'Không thể kết nối đến máy chủ', 'error');
    }
}

async function submitEditBatch() {
    if (typeof window.syncEditBatchDesc === 'function') {
        window.syncEditBatchDesc();
    }
    const id = document.getElementById('editBatchId')?.value;
    const name = document.getElementById('editBatchName')?.value?.trim();
    const type = document.getElementById('editBatchType')?.value || 'NCKH Standard';

    const status = document.getElementById('editBatchStatus')?.value || 'active';
    const desc = document.getElementById('editBatchDesc')?.value?.trim() || '';
    
    if (!id) return Swal.fire('Lỗi', 'Không tìm thấy ID của đợt cần chỉnh sửa.', 'error');
    if (!name) return Swal.fire('Lỗi', 'Vui lòng nhập tên đợt triển khai.', 'warning');
    commitBatchDates('edit');
    const year = readBatchAcademicYear('edit');
    if (!year) return;
    const dates = readBatchDates('edit');
    if (!dates) return;
    const { startDate, endDate, submitDeadline } = dates;
    
    try {
        const formData = new FormData();
        formData.append('name', name);
        formData.append('academic_year', year);
        formData.append('type', type);
        formData.append('start_date', startDate);
        formData.append('submission_deadline', submitDeadline);
        formData.append('end_date', endDate);
        formData.append('status', status);
        formData.append('description', desc);
        
        const fileInput = document.getElementById('editBatchDoc');
        if (fileInput && fileInput.files && fileInput.files.length > 0) {
            for (let i = 0; i < fileInput.files.length; i++) {
                formData.append('guidance_doc', fileInput.files[i]);
            }
        }
        
        const res = await fetch(`/api/batches/${id}`, {
            method: 'PUT',
            body: formData
        });
        const data = await res.json();
        if (res.ok) {
            sessionStorage.setItem('active_admin_tab', 'batches');
            window.location.hash = '#batches';
            await Swal.fire({
                icon: 'success',
                title: 'Thành công',
                text: 'Đã cập nhật thông tin đợt NCKH!',
                timer: 1600,
                showConfirmButton: false
            });
            location.reload();
        } else {
            Swal.fire('Lỗi', data.error || 'Cập nhật đợt thất bại', 'error');
        }
    } catch (e) {
        console.error(e);
        Swal.fire('Lỗi kết nối', 'Không thể kết nối đến máy chủ', 'error');
    }
}

const pendingBatchDeletes=new Set();
function reconcileBatchCards(ids) {
    if(!Array.isArray(ids))return;
    const visible=new Set(ids.map(Number));
    document.querySelectorAll('[data-batch-card]').forEach(card=>{
        if(!visible.has(Number(card.dataset.batchCard)))card.remove();
    });
    document.querySelectorAll('[data-batch-list]').forEach(list=>{
        const empty=list.querySelector('[data-batch-empty]');
        if(list.querySelector('[data-batch-card]')){empty?.remove();return;}
        if(!empty){const message=document.createElement('div');message.className='col-12 text-center text-muted py-5';message.dataset.batchEmpty='';message.textContent='Chưa có đợt NCKH nào được khởi tạo';list.append(message);}
    });
}
async function deleteBatch(id, name) {
    id=Number(id);if(!Number.isInteger(id)||id<1||pendingBatchDeletes.has(id))return;
    const dialog=document.getElementById('batchDeleteDialog');
    if(!dialog || dialog.open)return;
    pendingBatchDeletes.add(id);
    const controls=Array.from(document.querySelectorAll('.btn-delete-batch,.btn-edit-batch')).filter(button=>Number(button.dataset.id)===id);
    const disabled=controls.map(button=>button.disabled);controls.forEach(button=>{button.disabled=true;});
    try {
        const result=await new Promise(resolve=>{
            const cancel=dialog.querySelector('[data-batch-delete-cancel]');
            const confirm=dialog.querySelector('[data-batch-delete-confirm]');
            const errorMessage=dialog.querySelector('[data-batch-delete-error]');
            let busy=false,finished=false;
            dialog.querySelector('[data-batch-delete-name]').textContent=name || 'đã chọn';
            errorMessage.hidden=true;errorMessage.textContent='';
            cancel.disabled=false;confirm.disabled=false;confirm.textContent='Xóa vĩnh viễn';
            function finish(value){
                if(finished)return;finished=true;
                cancel.removeEventListener('click',onCancel);confirm.removeEventListener('click',onConfirm);
                dialog.removeEventListener('cancel',onEscape);dialog.removeEventListener('close',onClose);
                if(dialog.open)dialog.close();resolve(value);
            }
            function onCancel(){if(!busy)finish(null);}
            function onEscape(event){event.preventDefault();onCancel();}
            // A close event from an earlier opening can arrive after this dialog reopens.
            function onClose(){if(!dialog.open && !busy)finish(null);}
            async function onConfirm(){
                if(busy || !dialog.open)return;busy=true;cancel.disabled=true;confirm.disabled=true;confirm.textContent='Đang xóa…';
                errorMessage.hidden=true;
                try {
                    const response=await fetch(`/api/batches/${id}`,{method:'DELETE'});
                    const data=await response.json().catch(()=>({}));
                    if(!response.ok){
                        if(response.status===404){
                            const latest=await fetch('/api/batches',{cache:'no-store'});
                            const rows=latest.ok?await latest.json():null;
                            if(Array.isArray(rows)&&!rows.some(row=>Number(row.id)===id)){finish({already_deleted:true,message:'Đợt NCKH này đã được xóa. Danh sách đã được cập nhật.'});return;}
                        }
                        throw new Error(data.error || 'Chưa thể xóa đợt. Vui lòng thử lại.');
                    }
                    finish(data);
                }catch(error){
                    errorMessage.textContent=error.message || 'Không thể kết nối đến máy chủ.';errorMessage.hidden=false;
                    busy=false;cancel.disabled=false;confirm.disabled=false;confirm.textContent='Thử xóa lại';cancel.focus();
                }
            }
            cancel.addEventListener('click',onCancel);confirm.addEventListener('click',onConfirm);
            dialog.addEventListener('cancel',onEscape);dialog.addEventListener('close',onClose);
            dialog.showModal();cancel.focus();
        });
        if(!result)return;
        document.querySelectorAll('[data-batch-card]').forEach(card=>{if(Number(card.dataset.batchCard)===id)card.remove();});
        reconcileBatchCards(Array.from(document.querySelectorAll('[data-batch-card]'),card=>Number(card.dataset.batchCard)));
        showToast(result.message || 'Đợt NCKH đã được xóa thành công.');
        window.syncNotificationsLive?.(true);
    }finally{pendingBatchDeletes.delete(id);controls.forEach((button,index)=>{button.disabled=disabled[index];});}
}
window.deleteBatch = deleteBatch;

// Notification presentation is shared in notifications.js.
function buildModernNotificationHtml(...args) { return window.Communications.detail(...args); }
function readNotification(...args) { return window.Communications.read(...args); }
function showAllNotifications(...args) { return window.Communications.showAll(...args); }
window.handleNotifActionClick = href => window.Communications.navigate(href);
window.goBackToAllNotifications = () => window.Communications.showAll();

// Real-time Live Synchronization for Notifications & Invitee Actions
let notificationSyncPending=false;
async function syncNotificationsLive(immediate = false) {
    if(notificationSyncPending){if(immediate===true)window._rosterSyncRequested=true;return;}
    if(document.hidden && !immediate)return;
    notificationSyncPending=true;
    const notificationRevision=window._notificationRevision || 0;
    const registrationRevision=window._registrationRevision || 0;
    try {
        const res = await fetch('/api/notifications/sync',{cache:'no-store'});
        if (!res.ok) return;
        const data = await res.json();
        const useRegistration=registrationRevision===(window._registrationRevision || 0);
        if(useRegistration){
            refreshInvitationBanners(data.invitations,data.sent_pending_invitations);
            const registrationSignature=JSON.stringify(data.registration_context);
            if(window._registrationContextSignature!==registrationSignature){window._registrationContextSignature=registrationSignature;window.applyRegistrationContext?.(data.registration_context);}
        }
        if(useRegistration && data.group_data?.topic)alignApprovalProgress(data.group_data.topic.status);
        reconcileBatchCards(data.batch_ids);
        const useNotifications=notificationRevision===(window._notificationRevision || 0) && !window.Communications?.isClearing?.();
        if (Array.isArray(data.chat_groups) && typeof syncChatGroupList === 'function') syncChatGroupList(data.chat_groups);
        const chatList=document.querySelector('.chat-workspace');
        if(chatList && !chatList.closest('.hidden'))window.fetchPrivateConversations?.();
        const unread=Math.max(0,Number(data.chat_unread_count)||0);
        document.querySelectorAll('[data-chat-unread]').forEach(node=>{node.textContent=String(unread);node.hidden=!unread;});
        if(window._lastChatUnreadCount!==undefined && unread>window._lastChatUnreadCount)window.showToast?.('Bạn có tin nhắn mới.','info');
        window._lastChatUnreadCount=unread;
        
        // 1. Update bell badge counter
        const totalBadge = data.total_badge_count || 0;
        if(useNotifications)document.querySelectorAll('#notifBellBadge, .notif-badge, [data-notif-count]').forEach(el => {
            el.textContent = totalBadge;
            el.style.display = totalBadge > 0 ? '' : 'none';
        });

        // 2. Cập nhật cache thông báo toàn cục (không tự ý bắn toast đè mất modal của người dùng)
        if (useNotifications && data.notifications && data.notifications.length > 0) {
            window._allNotifications = window._allNotifications || {};
            data.notifications.forEach(n => {
                window._allNotifications[n.id] = n.content;
                if (window._seenNotifIds) {
                    window._seenNotifIds.add(n.id);
                }
            });
        }
        window._notifInitDone = true;

        // One renderer keeps dropdown, inbox and read state consistent.
        if(useNotifications && window.Communications) window.Communications.update(data);

        const groupId=Number(data.group_data?.group_id || 0);
        if(useRegistration && Array.isArray(window.regInvitedMembers)){
            const roleSignature=JSON.stringify([groupId,data.group_data?.is_leader,Boolean(data.group_data?.topic)]);
            if(window._registrationRoleSignature!==undefined && window._registrationRoleSignature!==roleSignature)window.checkAndLoadMyTopic?.();
            window._registrationRoleSignature=roleSignature;
            if(groupId)window.currentGroupId=groupId;
        }
        // 4. Live update group member statuses on the leader's screen
        if (useRegistration && data.group_data && data.group_data.members) {
            const memberSignature=JSON.stringify([data.group_data.group_id,data.group_data.topic?.status,data.group_data.topic?.title,data.group_data.topic?.mentor_id,data.group_data.members.map(member=>[member.student_id,member.status])]);
            if(window._liveMemberSignature!==memberSignature){
                window._liveMemberSignature=memberSignature;
                const groupSummary=data.group_data,confirmed=groupSummary.members.filter(member=>Number(member.student_id)===Number(groupSummary.leader_id) || ['accepted','joined'].includes(member.status));
                const groupRoster=document.getElementById('groupTabMembersList');
                if(groupRoster){
                    groupRoster.innerHTML=confirmed.map(member=>`<div class="d-flex align-items-center justify-content-between flex-wrap gap-2 p-2 bg-light rounded-3"><div><strong class="small">${uiText(member.name)}</strong><div class="text-muted small">${uiText(member.code)}</div></div><div class="d-flex gap-2 align-items-center"><span class="badge bg-primary-subtle text-primary">${Number(member.student_id)===Number(groupSummary.leader_id)?'Trưởng nhóm':'Đã tham gia'}</span><a class="btn btn-sm btn-outline-secondary" href="/profile/${Number(member.student_id)}">Xem hồ sơ</a></div></div>`).join('');
                    const header=groupRoster.previousElementSibling;const name=header?.querySelector('h6'),count=header?.querySelector('.badge');
                    if(name)name.textContent=groupSummary.group_name;if(count)count.textContent=confirmed.length+'/5 thành viên';
                }
                if(groupSummary.is_leader===false)window.renderMemberGroupRoster?.({...groupSummary,id:groupSummary.group_id,members:groupSummary.members.map(member=>({...member,full_name:member.name,student_code:member.code,is_leader:Number(member.student_id)===Number(groupSummary.leader_id)}))});
                if(Array.isArray(window.regInvitedMembers)){
                    const history=new Map((data.group_data.invitation_history||[]).map(row=>[Number(row.user_id),row]));
                    window.regInvitedMembers=data.group_data.members.filter(row=>Number(row.student_id)!==Number(data.group_data.leader_id)).map(row=>({id:Number(row.student_id),full_name:row.name,student_id:row.code,email:row.email || '',status:row.status,reason:history.get(Number(row.student_id))?.reason || ''}));
                    window.renderRegMembersTable?.();
                    if(window.currentMyTopic && data.group_data.topic)window.renderTopicStatusView?.({...window.currentMyTopic,...data.group_data.topic,is_leader:data.group_data.is_leader,invitation_history:data.group_data.invitation_history});
                }
                const directory=document.getElementById('view-s-members');
                if(directory && !directory.classList.contains('hidden'))window.filterStudentMembers?.();
            }
            data.group_data.members.forEach(member => {
                const row=document.querySelector(`#regMembersTableBody [data-member-student-id="${Number(member.student_id)}"]`);
                if (row) {
                    const statusTd=row.querySelector('[data-member-status]');
                    if (statusTd) {
                        const isAccepted = member.status === 'accepted' || member.status === 'joined';
                        if(Number(member.student_id)===Number(data.group_data.leader_id)) {
                            statusTd.innerHTML='<span class="badge bg-primary">Trưởng nhóm</span>';
                        } else if(['rejected','declined'].includes(member.status)) {
                            statusTd.innerHTML='<span class="badge bg-danger-subtle text-danger">Đã từ chối</span>';
                        } else if (isAccepted && !statusTd.innerHTML.includes('Đã tham gia')) {
                            statusTd.innerHTML = '<span class="badge bg-success-subtle text-success rounded-pill px-2.5 py-1 small"><i class="fa-solid fa-check me-1"></i>Đã tham gia</span>';
                        }
                    }
                }
            });

            // Update topic status if topic was promoted to pending
            if (data.group_data.topic && data.group_data.topic.status) {
                const topicBadge = document.querySelector('#view-s-register .badge.bg-warning-subtle, #view-s-register .badge.bg-primary-subtle');
                if (topicBadge && data.group_data.topic.status_label && topicBadge.textContent !== data.group_data.topic.status_label) {
                    topicBadge.textContent = data.group_data.topic.status_label;
                }
            }
        }
    } catch(err) {
        // Silently catch background sync errors
    } finally {
        notificationSyncPending=false;
        if(window._rosterSyncRequested){window._rosterSyncRequested=false;setTimeout(()=>syncNotificationsLive(true),0);}
    }
}

function _refreshNotifBadge() {
    syncNotificationsLive(true);
}

// Automatically start background live polling on DOMContentLoaded
document.addEventListener('DOMContentLoaded', () => {
    if (!window._liveSyncTimer) {
        syncNotificationsLive();
        window._liveSyncTimer = setInterval(()=>syncNotificationsLive(), 3000);
    }
});

window.addEventListener('pageshow',event=>{if(event.persisted)syncNotificationsLive(true);});
window.addEventListener('online',()=>syncNotificationsLive(true));
window.addEventListener('focus',()=>syncNotificationsLive(true));
document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
        syncNotificationsLive(true);
    }
});

function _openNotifDetail(id) {
    const content = window._allNotifications[id];
    if (content === undefined) return;
    readNotification(id,content,true);
}

function deleteAllReadNotifications() { return window.Communications.deleteRead(); }

// Đảm bảo các hàm thông báo luôn khả dụng trên window phạm vi toàn cục
window.readNotification = readNotification;
window.showAllNotifications = showAllNotifications;
window._openNotifDetail = _openNotifDetail;
window.deleteAllReadNotifications = deleteAllReadNotifications;
window.handleNotifItemClick = function(el, e) {
    if (e) {
        e.preventDefault();
        e.stopPropagation();
    }
    const id = el.getAttribute('data-notif-id');
    let content = el.getAttribute('data-notif-content');
    if (!content && window._allNotifications && window._allNotifications[id]) {
        content = window._allNotifications[id];
    }
    if (id) {
        window.readNotification(id, content, false);
    }
};

// HIỂN THỊ DANH SÁCH THÀNH VIÊN NHÓM (MODAL)
window.showGroupMembersModal = async function(groupId) {
    if(window.Communications?.isOpen())return window.Communications.openGroup(groupId);
    if (typeof Swal === 'undefined') return;
    if (window._loadingGroupMembers) return; // Tránh bấm nhiều lần liên tiếp

    window._loadingGroupMembers = true;
    window._isOpeningMembersModal = true;

    // Hiển thị trạng thái đang tải nhẹ nhàng trên nút nếu có
    const targetBtn = document.activeElement && (document.activeElement.tagName === 'BUTTON' || document.activeElement.tagName === 'A')
        ? document.activeElement
        : null;
    let oldBtnHtml = '';
    if (targetBtn && targetBtn.textContent.includes('thành viên')) {
        oldBtnHtml = targetBtn.innerHTML;
        targetBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-1"></i> Đang mở...';
        targetBtn.style.pointerEvents = 'none';
    }

    try {
        let url = groupId ? `/api/groups/${groupId}` : '/api/groups/my_group';
        let resp = await fetch(url);
        let data = await resp.json();

        // Fallback sang my_group nếu groupId không tìm thấy
        if ((!data.success || !data.group) && groupId) {
            resp = await fetch('/api/groups/my_group');
            data = await resp.json();
        }

        if (!data.success || !data.group) {
            window._isOpeningMembersModal = false;
            Swal.fire('Thông báo', data.error || 'Chưa tìm thấy thông tin nhóm nghiên cứu.', 'info');
            return;
        }

        const group = data.group;
        const members = (group.members || []).filter(member=>Number(member.user_id)===Number(group.leader_id)||['accepted','joined'].includes(member.status));
        
        let membersRows = '';
        if (members.length === 0) {
            membersRows = `<tr><td colspan="4" class="text-center text-muted py-3">Chưa có thành viên nào khác.</td></tr>`;
        } else {
            members.forEach((m) => {
                const isLeader = (m.user_id === group.leader_id);
                const roleBadge = isLeader 
                    ? `<span class="badge bg-primary-subtle text-primary border border-primary-subtle rounded-pill px-2.5 py-1 small fw-bold">Trưởng nhóm</span>`
                    : `<span class="badge bg-secondary-subtle text-secondary border rounded-pill px-2.5 py-1 small">Thành viên</span>`;

                let statusBadge = '';
                const st = (m.status || '').toLowerCase();
                if (st === 'accepted' || st === 'joined' || isLeader) {
                    statusBadge = `<span class="badge bg-success-subtle text-success border border-success-subtle rounded-pill px-2.5 py-1 small fw-bold"><i class="fa-solid fa-circle-check me-1"></i>Đã tham gia</span>`;
                } else if (st === 'pending' || st === 'invited') {
                    statusBadge = `<span class="badge bg-warning-subtle text-warning border border-warning-subtle rounded-pill px-2.5 py-1 small fw-bold"><i class="fa-solid fa-clock me-1"></i>Đang chờ xác nhận</span>`;
                } else if (st === 'rejected' || st === 'declined') {
                    statusBadge = `<span class="badge bg-danger-subtle text-danger border border-danger-subtle rounded-pill px-2.5 py-1 small fw-bold"><i class="fa-solid fa-circle-xmark me-1"></i>Đã từ chối</span>`;
                } else {
                    statusBadge = `<span class="badge bg-light text-dark border rounded-pill px-2 py-1 small">${m.status || '-'}</span>`;
                }

                const initials = (m.full_name || 'SV').split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();

                membersRows += `
                    <tr>
                        <td class="text-start">
                            <div class="d-flex align-items-center gap-2">
                                <div class="rounded-circle ${isLeader ? 'bg-primary text-white' : 'bg-primary-subtle text-primary'} d-flex align-items-center justify-content-center fw-bold small" style="width: 32px; height: 32px; min-width: 32px; font-size: 11px;">
                                    ${initials}
                                </div>
                                <div>
                                    <div class="fw-bold text-dark small mb-0">${uiText(m.full_name || 'Chưa cập nhật')}</div>
                                    <div class="text-muted" style="font-size: 11px;">${uiText(m.email || '')}</div>
                                </div>
                            </div>
                        </td>
                        <td class="font-monospace small fw-semibold text-secondary">${uiText(m.student_id || '-')}</td>
                        <td class="text-center">${roleBadge}</td>
                        <td class="text-end">${statusBadge}</td>
                    </tr>
                `;
            });
        }

        const modalHtml = `
            <div class="text-start mb-3 pb-2 border-bottom">
                <div class="d-flex justify-content-between align-items-start mb-2">
                    <div>
                        <span class="badge bg-primary text-white rounded-pill px-3 py-1 small mb-1">
                            <i class="fa-solid fa-users me-1"></i> ${uiText(group.name)}
                        </span>
                        <div class="fw-bold text-dark fs-6 mt-1">${group.topic_title || 'Đề tài NCKH (Chưa đặt tên)'}</div>
                    </div>
                    <span class="badge bg-light text-muted border px-2.5 py-1 small">
                        ${members.length} thành viên
                    </span>
                </div>
                ${group.mentor_name ? `
                    <div class="small text-muted">
                        <i class="fa-solid fa-chalkboard-user text-primary me-1"></i> GVHD: <strong>${group.mentor_name}</strong> 
                        ${group.mentor_faculty ? `<span class="text-secondary">(${group.mentor_faculty})</span>` : ''}
                    </div>
                ` : ''}
            </div>

            <div class="table-responsive rounded-3 border bg-white" style="max-height: 320px; overflow-y: auto;">
                <table class="table table-hover align-middle mb-0 text-start">
                    <thead class="table-light text-muted small position-sticky top-0" style="z-index: 1;">
                        <tr>
                            <th>HỌ & TÊN</th>
                            <th>MSSV</th>
                            <th class="text-center">VAI TRÒ</th>
                            <th class="text-end">TRẠNG THÁI</th>
                        </tr>
                    </thead>
                    <tbody class="small">
                        ${membersRows}
                    </tbody>
                </table>
            </div>
        `;

        Swal.fire({
            title: 'Danh sách Thành viên Nhóm',
            html: modalHtml,
            width: '680px',
            showCancelButton: true,
            showDenyButton: !!window._lastNotifModal,
            confirmButtonText: '<i class="fa-solid fa-diagram-project me-1"></i> Đi đến Nhóm NCKH',
            denyButtonText: '<i class="fa-solid fa-arrow-left me-1"></i> Quay lại',
            cancelButtonText: 'Đóng',
            confirmButtonColor: '#4f46e5',
            denyButtonColor: '#4b5563',
            cancelButtonColor: '#9ca3af'
        }).then((result) => {
            window._isOpeningMembersModal = false;
            if (result.isConfirmed) {
                if (typeof switchTab === 'function') {
                    const groupNav = document.querySelector('a[href*="s-group"]');
                    switchTab('s-group', groupNav);
                } else {
                    window.location.hash = '#s-group';
                }
            } else if (result.isDenied && window._lastNotifModal) {
                readNotification(window._lastNotifModal.id, window._lastNotifModal.content, window._lastNotifModal.fromAll);
            }
        });

    } catch (err) {
        console.error('Error fetching group members:', err);
        window._isOpeningMembersModal = false;
        Swal.fire('Lỗi', 'Không thể lấy thông tin thành viên nhóm.', 'error');
    } finally {
        window._loadingGroupMembers = false;
        if (targetBtn && oldBtnHtml) {
            targetBtn.innerHTML = oldBtnHtml;
            targetBtn.style.pointerEvents = '';
        }
    }
};
