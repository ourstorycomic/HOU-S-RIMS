/* Per-item provenance. All user supplied text is escaped before insertion. */
(function () {
    'use strict';
    const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
    const titles = {skill:'Kỹ năng',achievement:'Thành tích / chứng nhận',experience:'Kinh nghiệm dự án',transcript:'Bảng điểm học tập'};
    const plurals = {skill:'skills',achievement:'achievements',experience:'experiences'};
    const actions = {submitted:'Cung cấp minh chứng',requested:'Đề nghị xác minh',verified:'Đã xác minh',rejected:'Từ chối xác minh',fraud_rejected:'Xử lý gian lận',invalidated:'Hủy hiệu lực phiên bản'};
    const methods = {official_lookup:'Tra cứu nguồn chính thức',issuer_confirmation:'Xác nhận với đơn vị cấp',document_comparison:'Đối chiếu tài liệu gốc',fraud_report:'Xử lý gian lận'};
    async function api(url, options = {}) {
        const response = await fetch(url, options);
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || data.message || 'Không thực hiện được thao tác. Vui lòng thử lại.');
        return data;
    }
    function badge(row) {
        const status = ['self_declared','evidenced','verified','official','rejected'].includes(row.status) ? row.status : 'self_declared';
        return `<span class="verify-state verify-${status}">${esc(row.status_label || row.label)}</span>`;
    }
    function evidenceDetail(row) {
        const claim = row.claim || {};
        const files = (row.files || []).map(file => {
            const url = /^\/api\/profile\/evidence\/files\/\d+$/.test(file.url) ? file.url : '';
            if (!url) return '';
            return `<div class="evidence-file-card"><strong>${esc(file.name)}</strong> <span class="text-muted small">(${Math.ceil(file.size / 1024)} KB)</span>${file.mime_type === 'image/png' ? `<img src="${url}" alt="Minh chứng: ${esc(file.name)}" loading="lazy">` : '<p class="small text-muted mt-2 mb-2">Tài liệu PDF</p>'}<div class="d-flex flex-wrap gap-3 mt-2"><a href="${url}" target="_blank" rel="noopener noreferrer">Mở tệp gốc</a><a href="${url}?download=1">Tải xuống</a></div></div>`;
        }).join('');
        const history = (row.history || []).map(event => `<li><strong>${esc(actions[event.action] || event.action)}</strong><div class="text-muted small">${esc(event.actor)} · ${esc(event.time)}</div><p>${esc(event.reason)}</p>${event.method ? `<p class="small">Cách đối chiếu: ${esc(methods[event.method] || event.method)}</p>` : ''}${event.reference ? `<p class="small">Căn cứ: ${esc(event.reference)}</p>` : ''}</li>`).join('');
        let link = '';
        try { const url = new URL(row.source_url); if (url.protocol === 'https:') link = `<a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${esc(row.source_url)}</a>`; } catch (_) { /* No public source URL. */ }
        return `<h4 class="fs-6 mb-2">${esc(claim.name || claim.project_name || titles[row.kind])}</h4><div class="mb-3">${badge(row)}${!row.is_current ? '<span class="small text-danger ms-2">Phiên bản hết hiệu lực</span>' : ''}</div><dl class="evidence-detail-source"><dt>Chủ hồ sơ</dt><dd>${esc(row.owner_name)}</dd><dt>Đơn vị cấp</dt><dd>${esc(row.issuer || 'Chưa cung cấp')}</dd><dt>Mã chứng nhận</dt><dd>${esc(row.reference_code || 'Không có')}</dd><dt>Link tra cứu</dt><dd>${link || 'Không có'}</dd><dt>Phiên bản</dt><dd>${esc(row.version)} · ${esc(row.submitted_at)}</dd>${row.reviewer_name ? `<dt>Người xác minh</dt><dd>${esc(row.reviewer_name)} · ${esc(row.reviewed_at)}</dd>` : ''}${row.review_note ? `<dt>Kết quả đối chiếu</dt><dd>${esc(row.review_note)}</dd>` : ''}${row.scoring_eligible ? `<dt>Điều kiện xét điểm</dt><dd>${esc(row.rule_reference)}</dd>` : ''}</dl><div class="evidence-file-list">${files || '<p class="small text-muted">Phiên bản này sử dụng thông tin nguồn, không đính kèm tệp.</p>'}</div><h4 class="fs-6 mt-4">Lịch sử xác minh</h4><ol class="evidence-history">${history}</ol>`;
    }
    window.ProfileEvidence = {api, badge, detail:evidenceDetail, escape:esc, titles};
    const root = document.querySelector('[data-profile-owner]');
    if (!root) return;
    const owner = root.dataset.profileOwner, owns = root.dataset.profileOwn === '1';
    const editor = root.querySelector('#portfolioEditor'), detail = root.querySelector('#portfolioEvidenceDetail');
    const form = root.querySelector('[data-portfolio-form]');
    const basicDialog = root.querySelector('#portfolioBasic');
    const basic = root.querySelector('[data-profile-basic-form]');
    // Animated page containers create stacking contexts above/below Bootstrap's body backdrop.
    // Keep scoped form references, then place every portfolio dialog beside that backdrop.
    [editor, basicDialog, detail].filter(Boolean).forEach(dialog => {
        dialog.classList.add('profile-portfolio-modal');
        document.body.append(dialog);
    });
    let objectUrls = [], currentItem = null;
    function feedback(message, success = false) {
        const element = root.querySelector('.profile-feedback');
        element.textContent = message; element.classList.toggle('success',success);
    }
    function clearPreviews() { objectUrls.forEach(url => URL.revokeObjectURL(url)); objectUrls = []; }
    async function refresh() {
        const response = await fetch(`/api/profile/${owner}/portfolio`);
        if (!response.ok) throw new Error('Đã lưu, nhưng chưa tải lại được danh sách hồ sơ. Hãy tải lại trang.');
        root.querySelector('[data-portfolio-items]').innerHTML = await response.text();
    }
    const field = (name,label,value = '',options = {}) => `<div class="mb-3"><label class="form-label" for="claim-${name}">${esc(label)}</label>${options.multiline ? `<textarea class="form-control" id="claim-${name}" name="${name}" rows="3" maxlength="5000">${esc(value)}</textarea>` : `<input class="form-control" id="claim-${name}" name="${name}" value="${esc(value)}" maxlength="${options.max || 200}" ${options.required ? 'required' : ''} ${options.year ? `inputmode="numeric" pattern="[0-9]{4}" placeholder="${new Date().getFullYear()}"` : ''}>`}</div>`;
    async function openEditor(kind, id) {
        if (!owns || !titles[kind]) return;
        form.reset(); clearPreviews(); currentItem = null;
        form.querySelector('.profile-form-error').textContent = '';
        form.querySelector('[data-evidence-previews]').replaceChildren();
        form.elements.kind.value = kind; form.elements.item_id.value = id || '';
        editor.querySelector('#portfolioEditorTitle').textContent = `${id ? 'Chỉnh sửa' : 'Cập nhật'} ${titles[kind].toLowerCase()}`;
        if (id) {
            const profile = await api(`/api/profile/${owner}`);
            currentItem = (profile[plurals[kind]] || []).find(item => String(item.id) === String(id));
            if (!currentItem) throw new Error('Mục hồ sơ không còn tồn tại. Hãy tải lại danh sách.');
        }
        const item = currentItem || {};
        form.querySelector('[data-claim-fields]').innerHTML = kind === 'transcript' ? '<p class="small text-muted">Bảng điểm tải lên không tự thay đổi GPA hoặc dữ liệu học tập chính thức.</p>' : kind === 'skill' ? field('name','Tên kỹ năng',item.name,{required:true,max:100}) : kind === 'achievement' ? field('name','Tên thành tích / chứng nhận',item.name,{required:true}) + field('year','Năm đạt được (nếu có)',item.year,{year:true,max:4}) + field('description','Mô tả',item.description,{multiline:true}) : field('project_name','Tên dự án',item.project_name,{required:true}) + field('role','Vai trò',item.role,{max:100}) + field('duration','Thời gian tham gia',item.duration,{max:100}) + field('description','Công việc / kết quả',item.description,{multiline:true});
        form.querySelector('[data-portfolio-delete]').hidden = !id;
        form.querySelector('[data-existing-proof]').textContent = item.verification?.evidence_id ? `Hiện tại: ${item.verification.label}. Nguồn/minh chứng mới sẽ thay thế toàn bộ phiên bản hiện tại; hãy chọn lại các tệp cần giữ.` : '';
        bootstrap.Modal.getOrCreateInstance(editor).show();
    }
    async function showDetail(id) {
        const body = detail.querySelector('[data-evidence-body]'); body.textContent = 'Đang tải nguồn và lịch sử…';
        bootstrap.Modal.getOrCreateInstance(detail).show();
        try {
            const data = await api(`/api/profile/evidence?user_id=${owner}`);
            const row = data.items.find(item => String(item.id) === String(id));
            if (!row) throw new Error('Không tìm thấy minh chứng.');
            body.innerHTML = evidenceDetail(row);
            if (owns && row.is_current && row.status !== 'verified') {
                const button = document.createElement('button'); button.type = 'button'; button.className = 'btn btn-outline-primary mt-3';
                button.textContent = row.review_requested ? 'Đã đề nghị xác minh' : 'Đề nghị xác minh khi cần'; button.disabled = row.review_requested;
                button.addEventListener('click', async () => {
                    button.disabled = true;
                    try { const result = await api(`/api/profile/evidence/${row.id}/request`,{method:'POST'});button.textContent = 'Đã đề nghị xác minh';const p = document.createElement('p');p.className = 'small text-muted mt-2';p.textContent = result.message;body.append(p); }
                    catch (error) { button.disabled = false; const p = document.createElement('p');p.className = 'text-danger small mt-2';p.textContent = error.message;body.append(p); }
                });
                body.append(button);
            }
            const older = data.items.filter(item => item.kind === row.kind && item.item_id === row.item_id && item.id !== row.id);
            if (older.length) {
                const history = document.createElement('details');history.className = 'mt-4';
                history.innerHTML = '<summary>Các phiên bản minh chứng khác</summary>' + older.map(item => `<div class="border-top mt-3 pt-3">${evidenceDetail(item)}</div>`).join('');body.append(history);
            }
        } catch (error) { body.textContent = error.message; }
    }
    root.addEventListener('click', async event => {
        const target = event.target.closest('button'); if (!target) return;
        try {
            if (target.hasAttribute('data-profile-add')) await openEditor(target.dataset.profileAdd);
            else if (target.hasAttribute('data-profile-edit')) await openEditor(target.dataset.profileEdit,target.dataset.id);
            else if (target.hasAttribute('data-evidence-detail')) await showDetail(target.dataset.evidenceDetail);
            else if (target.hasAttribute('data-profile-basic')) bootstrap.Modal.getOrCreateInstance(basicDialog).show();
            else if (target.hasAttribute('data-profile-print')) {
                document.body.classList.add('printing-portfolio');
                window.addEventListener('afterprint',() => document.body.classList.remove('printing-portfolio'),{once:true});
                window.print();
            }
        } catch (error) { feedback(error.message); }
    });
    if (!owns) return;
    editor.addEventListener('hidden.bs.modal',clearPreviews);
    form.elements.files.addEventListener('change', () => {
        clearPreviews();const list = form.querySelector('[data-evidence-previews]');list.replaceChildren();
        const files = Array.from(form.elements.files.files || []), error = form.querySelector('.profile-form-error');error.textContent = '';
        if (files.length > 5 || files.some(file => file.size > 10 * 1024 * 1024) || files.reduce((sum,file) => sum + file.size,0) > 25 * 1024 * 1024) { error.textContent = 'Tối đa 5 tệp, 10 MB/tệp, tổng 25 MB.';form.elements.files.value = '';return; }
        files.forEach(file => {
            const card = document.createElement('div');card.className = 'evidence-preview';
            if (['image/png','image/jpeg','image/webp'].includes(file.type)) { const img = document.createElement('img');const url = URL.createObjectURL(file);objectUrls.push(url);img.src = url;img.alt = 'Xem trước minh chứng';card.append(img); }
            const label = document.createElement('span');label.textContent = file.name;card.append(label);list.append(card);
        });
    });
    form.addEventListener('submit', async event => {
        event.preventDefault();const submit = form.querySelector('[type=submit]'), error = form.querySelector('.profile-form-error');error.textContent = '';submit.disabled = true;
        try {
            const kind = form.elements.kind.value, id = form.elements.item_id.value, data = new FormData(form);
            let url = '/api/profile/evidence', method = 'POST';
            if (kind !== 'transcript') { url = `/api/profile/${plurals[kind]}${id ? '/'+id : ''}`;method = id ? 'PUT' : 'POST'; }
            const result = await api(url,{method,body:data});
            await refresh();bootstrap.Modal.getInstance(editor).hide();feedback(result.message,true);
        } catch (failure) { error.textContent = failure.message; }
        finally { submit.disabled = false; }
    });
    form.querySelector('[data-portfolio-delete]').addEventListener('click', async () => {
        const answer = await Swal.fire({title:'Xóa mục hồ sơ này?',text:'Lịch sử minh chứng và xác minh vẫn được lưu.',icon:'question',showCancelButton:true,confirmButtonText:'Xóa mục',cancelButtonText:'Giữ lại'});
        if (!answer.isConfirmed) return;
        try { const result = await api(`/api/profile/${plurals[form.elements.kind.value]}/${form.elements.item_id.value}`,{method:'DELETE'});await refresh();bootstrap.Modal.getInstance(editor).hide();feedback(result.message,true); }
        catch (error) { form.querySelector('.profile-form-error').textContent = error.message; }
    });
    let avatarObjectUrl;
    basic.elements.avatar.addEventListener('change', () => {
        if (avatarObjectUrl) URL.revokeObjectURL(avatarObjectUrl);
        const file = basic.elements.avatar.files[0], preview = basic.querySelector('[data-avatar-preview]');preview.replaceChildren();
        if (!file) return;
        if (file.size > 5 * 1024 * 1024 || !['image/png','image/jpeg','image/webp'].includes(file.type)) { basic.querySelector('.profile-form-error').textContent = 'Ảnh đại diện phải là PNG/JPEG/WEBP, tối đa 5 MB.';basic.elements.avatar.value = '';return; }
        basic.querySelector('.profile-form-error').textContent = '';const image = document.createElement('img');avatarObjectUrl = URL.createObjectURL(file);image.src = avatarObjectUrl;image.className = 'portfolio-avatar';image.alt = 'Xem trước ảnh đại diện';preview.append(image);
    });
    basic.addEventListener('submit', async event => {
        event.preventDefault();const submit = basic.querySelector('[type=submit]'), error = basic.querySelector('.profile-form-error');submit.disabled = true;error.textContent = '';let saved = false;
        try {
            const values = Object.fromEntries(new FormData(basic));delete values.avatar;
            await api(`/api/profile/${owner}`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});saved = true;
            const avatar = basic.elements.avatar.files[0];
            if (avatar) { const data = new FormData();data.append('avatar',avatar);await api('/api/user/upload-avatar',{method:'POST',body:data}); }
            location.reload();
        } catch (failure) { error.textContent = (saved ? 'Thông tin đã lưu; ảnh chưa lưu được. ' : '') + failure.message; }
        finally { submit.disabled = false; }
    });
})();
