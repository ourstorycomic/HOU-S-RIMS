// Faculty and admin share the same scoped submission-round workbench.
(() => {
    const root = document.getElementById('report-round-manager');
    if (!root) return;
    const $ = id => document.getElementById(id);
    const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
    const form = $('round-form');
    const fields = form.elements;
    const editors = new Map();
    function loadEditors() {
        for (const [name, id] of [['description', 'round-description'], ['content_requirements', 'round-content']]) {
            const field = fields[name];
            if (!editors.has(name) && window.Quill) {
                const container = $(id + '-editor'); container.hidden = false;
                const editor = new Quill(container, {
                    theme: 'snow', placeholder: field.placeholder,
                    modules: {toolbar: [
                        [{font: []}, {size: ['small', false, 'large', 'huge']}],
                        ['bold', 'italic', 'underline', 'strike'],
                        ['blockquote', 'code-block'], [{header: 1}, {header: 2}],
                        [{list: 'ordered'}, {list: 'bullet'}], [{align: []}],
                        [{color: []}, {background: []}], ['link', 'clean']
                    ]}
                });
                editor.root.id = id + '-input';
                editor.root.setAttribute('role', 'textbox');
                editor.root.setAttribute('aria-multiline', 'true');
                editor.root.setAttribute('aria-required', 'true');
                editor.root.setAttribute('aria-labelledby', id + '-label');
                $(id + '-label').htmlFor = editor.root.id;
                field.hidden = true; field.required = false;
                editor.clipboard.addMatcher(Node.ELEMENT_NODE, (node, delta) => {
                    for (const op of delta.ops) {
                        if (!op.attributes) continue;
                        const colors=uiReportColors(op.attributes.color,op.attributes.background);
                        if (!colors.color) delete op.attributes.color;
                        if (!colors.background) delete op.attributes.background;
                    }
                    return delta;
                });
                editor.on('text-change', () => { field.value = editor.getText().trim() ? editor.root.innerHTML : ''; });
                const titles = {bold:'In đậm', italic:'In nghiêng', underline:'Gạch chân', strike:'Gạch ngang', blockquote:'Trích dẫn', 'code-block':'Khối mã', header:'Tiêu đề', list:'Danh sách', align:'Căn lề', color:'Màu chữ', background:'Màu nền', link:'Chèn liên kết', clean:'Xóa định dạng', font:'Phông chữ', size:'Cỡ chữ'};
                editor.getModule('toolbar').container.querySelectorAll('button, select').forEach(control => {
                    const key = [...control.classList].find(name => name.startsWith('ql-'))?.slice(3);
                    if (titles[key]) { control.title = titles[key]; control.setAttribute('aria-label', titles[key]); }
                });
                editors.set(name, editor);
            }
            const editor = editors.get(name);
            if (editor) { editor.clipboard.dangerouslyPasteHTML(uiRichText(field.value), 'silent'); editor.history.clear(); }
        }
    }
    function readEditors() {
        for (const [name, editor] of editors) {
            if (!editor.getText().replace(/\u200b/g, '').trim()) {
                editor.focus();
                throw new Error('Vui lòng nhập ' + (name === 'description' ? 'Thông báo triển khai.' : 'Nội dung cần báo cáo.'));
            }
            fields[name].value = editor.root.innerHTML;
            if (fields[name].value.length > 10000) {
                editor.focus(); throw new Error('Mỗi nội dung tối đa 10.000 ký tự, gồm định dạng.');
            }
        }
    }
    let options, rounds = [], editing = null, selectedDetail = null, busy = false;
    const statusLabels = {draft:'Bản nháp', scheduled:'Đã lên lịch', upcoming:'Chưa mở nhận', open:'Đang nhận', closed:'Hết hạn', archived:'Đã lưu trữ', cancelled:'Đã hủy', deleted:'Đã xóa · lưu hồ sơ'};
    const targetLabels = {not_submitted:'Chưa nộp', completed:'Hoàn thành', revision_required:'Cần chỉnh sửa', pending_faculty:'Chờ Khoa', pending_mentor:'Chờ GVHD'};
    const format = iso => {
        if (!iso) return '';
        const [date, time = ''] = iso.split('T');
        const [year, month, day] = date.split('-');
        return `${day}/${month}/${year} ${time.slice(0, 5)}`.trim();
    };
    function parse(value, required = true) {
        if (!value.trim() && !required) return null;
        const match = value.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4}) (\d{2}):(\d{2})$/);
        if (!match) throw new Error('Nhập thời gian theo định dạng dd/mm/yyyy HH:mm.');
        const [, day, month, year, hour, minute] = match.map(Number);
        const date = new Date(Date.UTC(year, month - 1, day, hour, minute));
        if (year < 1900 || date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day || hour > 23 || minute > 59) throw new Error('Ngày hoặc giờ không tồn tại.');
        return `${year}-${String(month).padStart(2,'0')}-${String(day).padStart(2,'0')}T${String(hour).padStart(2,'0')}:${String(minute).padStart(2,'0')}`;
    }
    const nowISO = (days = 0) => {
        const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {timeZone:'Asia/Ho_Chi_Minh', year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', hourCycle:'h23'}).formatToParts(new Date(Date.now() + days * 86400000 + 60000)).map(part => [part.type, part.value]));
        return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
    };
    async function api(path = '', data, method = 'GET') {
        const response = await fetch('/api/submission-rounds' + path, {method, ...(data === undefined ? {} : {headers: data instanceof FormData ? {} : {'Content-Type':'application/json'}, body: data instanceof FormData ? data : JSON.stringify(data)})});
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(result.error || result.message || 'Không xử lý được yêu cầu.');
        return result;
    }
    function error(box, message = '') { box.textContent = message; box.classList.toggle('d-none', !message); }
    async function act(callback) {
        if (busy) return;
        busy = true;
        const buttons = [...root.querySelectorAll('button')].map(button => [button, button.disabled]);
        buttons.forEach(([button]) => { button.disabled = true; });
        try { await callback(); error($('round-page-error')); }
        catch (failure) { error($('round-page-error'), failure.message); }
        finally { buttons.forEach(([button, disabled]) => { button.disabled = disabled; }); busy = false; }
    }
    const formatOptions = ['pdf','docx','doc','pptx','ppt','xlsx','xls','zip','txt'];
    function addRequirement(item = {}) {
        const key = item.key || 'item_' + Math.random().toString(36).slice(2, 10);
        const chosen = item.extensions || ['pdf','docx'];
        const other = chosen.filter(ext=>!formatOptions.includes(ext));
        const row = document.createElement('div'); row.className = 'round-requirement'; row.dataset.key = key;
        row.innerHTML = `<div><label for="${key}-label" class="form-label">Tên mục hồ sơ</label><input id="${key}-label" class="form-control" data-requirement="label" maxlength="150" required value="${esc(item.label || '')}"></div>
            <fieldset class="round-format-options"><legend class="form-label">Định dạng được nhận</legend><div class="round-format-checks">${formatOptions.map(ext=>`<label class="form-check"><input type="checkbox" class="form-check-input" data-extension value="${ext}" ${chosen.includes(ext)?'checked':''}> ${ext.toUpperCase()}</label>`).join('')}<label class="form-check"><input type="checkbox" class="form-check-input" data-extension-other ${other.length?'checked':''}> Khác</label></div>
            <div class="mt-2" data-other-wrap ${other.length?'':'hidden'}><label for="${key}-other" class="form-label small">Định dạng khác</label><input id="${key}-other" class="form-control" data-other-extensions maxlength="200" placeholder="VD: csv, odt, tar.gz" value="${esc(other.join(', '))}" ${other.length?'required':'disabled'}><small class="text-muted">Nhập phần mở rộng, cách nhau bằng dấu phẩy.</small></div></fieldset>
            <div><label for="${key}-limit" class="form-label">Tối đa MB <span class="text-muted fw-normal">(tùy chọn)</span></label><input id="${key}-limit" class="form-control" data-requirement="max_mb" type="number" min="1" max="45" step="1" placeholder="Để trống" value="${item.max_mb ?? ''}"></div>
            <div><label class="form-check"><input type="checkbox" class="form-check-input" data-requirement="required" ${item.required !== false ? 'checked' : ''} ${key === 'main' ? 'disabled' : ''}>Bắt buộc</label></div><button type="button" class="btn btn-outline-danger" data-remove-requirement ${key === 'main' ? 'disabled' : ''} aria-label="Bỏ mục hồ sơ">×</button>`;
        $('round-requirements').append(row);
    }
    function readRequirements() {
        return [...$('round-requirements').children].map(row=>{
            const chosen=[...row.querySelectorAll('[data-extension]:checked')].map(input=>input.value);
            if (row.querySelector('[data-extension-other]').checked) {
                const input=row.querySelector('[data-other-extensions]');
                const custom=input.value.trim().split(/[,;\s]+/).filter(Boolean).map(ext=>ext.replace(/^\./,'').toLowerCase());
                if (!custom.length || custom.some(ext=>! /^[a-z0-9]{1,12}(?:\.[a-z0-9]{1,12}){0,2}$/.test(ext))) {
                    input.focus(); throw new Error('Nhập định dạng khác hợp lệ, ví dụ csv, odt hoặc tar.gz.');
                }
                chosen.push(...custom);
            }
            if (!chosen.length) { row.querySelector('[data-extension]').focus(); throw new Error('Chọn ít nhất một định dạng cho mỗi mục hồ sơ.'); }
            const size=row.querySelector('[data-requirement="max_mb"]').value.trim();
            return {key:row.dataset.key,label:row.querySelector('[data-requirement="label"]').value.trim(),extensions:[...new Set(chosen)],max_mb:size?Number(size):null,required:row.querySelector('[data-requirement="required"]').checked};
        });
    }
    function readConfig() {
        readEditors();
        if (!form.reportValidity()) throw new Error('Vui lòng điền đầy đủ các trường bắt buộc.');
        const data = {};
        for (const name of ['name','report_type','description','content_requirements','contact','review_flow','submitter_role','faculty','reason']) data[name] = fields[name].value.trim();
        data.batch_id = Number(fields.batch_id.value);
        data.opens_at = parse(fields.opens_at.value); data.deadline = parse(fields.deadline.value);
        data.review_deadline = parse(fields.review_deadline.value, false);
        if (data.deadline <= data.opens_at) throw new Error('Hạn nộp phải sau thời điểm bắt đầu nhận.');
        if (data.review_deadline && data.review_deadline < data.deadline) throw new Error('Hạn xét duyệt phải sau hoặc bằng hạn nộp.');
        for (const key of ['required','allow_late','allow_resubmission']) data[key] = fields[key].checked;
        data.reminder_days = fields.reminders.checked ? [3,1] : [];
        data.file_requirements = readRequirements();
        if (!editing || editing.status === 'draft') {
            data.topic_ids = [...$('round-topic-options').querySelectorAll('input:checked')].map(input => Number(input.value));
            if (!data.topic_ids.length) throw new Error('Chọn ít nhất một đề tài áp dụng.');
        }
        return data;
    }
    function renderTopics(selectedIds = null) {
        const old = selectedIds || [...$('round-topic-options').querySelectorAll('input:checked')].map(input => Number(input.value));
        const available = options.topics.filter(topic => topic.batch_id === Number(fields.batch_id.value) && (!fields.faculty.value || topic.faculty_key === options.faculty_keys[fields.faculty.value]));
        $('round-topic-options').innerHTML = available.length ? available.map(topic => `<label class="round-topic-option"><input type="checkbox" value="${topic.id}" ${old.includes(topic.id) ? 'checked' : ''} ${editing && editing.status !== 'draft' ? 'disabled' : ''}><span><strong>#${topic.id} · ${esc(topic.title)}</strong><br><small class="text-muted">${esc(topic.group_name)} · ${esc(topic.faculty)} · ${esc(topic.mentor_name)}</small></span></label>`).join('') : '<p class="p-3 text-muted mb-0">Chưa có đề tài đã phê duyệt trong phạm vi này.</p>';
        countSelected();
    }
    function countSelected() { $('round-selected-count').textContent = $('round-topic-options').querySelectorAll('input:checked').length + ' đề tài được chọn'; }
    function selectedTemplates() {
        const files = [...$('round-report-templates').files];
        if (files.length > 8) throw new Error('Mỗi lần lưu chọn tối đa 8 tệp mẫu báo cáo.');
        let total = 0;
        for (const file of files) {
            if (!['pdf','doc','docx','xlsx','pptx','zip'].includes(file.name.split('.').pop().toLowerCase())) throw new Error('Mẫu báo cáo chỉ nhận PDF, DOC, DOCX, XLSX, PPTX hoặc ZIP.');
            if (!file.size || file.size > 20*1024*1024) throw new Error('Mỗi tệp mẫu phải có nội dung và không quá 20 MB.');
            total += file.size;
        }
        if (total > 45*1024*1024) throw new Error('Tổng tệp mẫu báo cáo tối đa 45 MB.');
        return files;
    }
    async function showEditor(round = null) {
        editing = round; form.reset(); error($('round-form-error'));
        $('round-template-selection').textContent = '';
        $('round-existing-templates').innerHTML = (round?.documents || []).filter(doc=>doc.kind==='template').map(doc=>`<p class="mb-1">Đã đính kèm: <a href="${esc(doc.url)}">${esc(doc.name)}</a></p>`).join('');
        fields.id.value = round?.id || '';
        for (const name of ['name','description','content_requirements','contact','faculty','report_type','review_flow','submitter_role','batch_id']) {
            if (round && round[name] != null) fields[name].value = round[name];
        }
        if (!round) {
            fields.faculty.value = options.faculty || '';
            fields.report_type.value = new URLSearchParams(location.search).get('new') || 'progress';
            if (!['outline','progress','final','slide'].includes(fields.report_type.value)) fields.report_type.value = 'progress';
        }
        for (const name of ['opens_at','deadline','review_deadline']) fields[name].value = format(round?.[name] || (name === 'opens_at' ? nowISO() : ''));
        for (const name of ['required','allow_late','allow_resubmission']) fields[name].checked = round ? round[name] : name !== 'allow_late';
        fields.reminders.checked = round ? round.reminder_days.length > 0 : true;
        for (const name of ['batch_id','report_type','faculty','review_flow','submitter_role','required']) fields[name].disabled = !!round && round.status !== 'draft' || name === 'faculty' && !options.is_admin;
        $('round-requirements').replaceChildren();
        for (const item of round?.file_requirements || [{key:'main',label:'Báo cáo chính',required:true,extensions:['pdf','docx'],max_mb:null}]) addRequirement(item);
        const detail = round ? await api('/' + round.id) : null;
        renderTopics(detail ? detail.targets.map(target => target.topic_id) : options.topics.filter(topic => topic.batch_id === Number(fields.batch_id.value)).map(topic => topic.id));
        $('round-reason-wrap').classList.toggle('d-none', !round || round.status === 'draft');
        fields.reason.required = !!round && round.status !== 'draft';
        $('round-save').textContent = 'Lưu và ban hành';
        $('round-editor-title').textContent = round ? 'Chỉnh sửa: ' + round.name : 'Thiết lập đợt nộp mới';
        $('round-editor').classList.remove('d-none'); loadEditors(); $('round-editor').scrollIntoView({behavior:'smooth', block:'start'});
    }
    function preview(data, documents = []) {
        const type = options.types[data.report_type] || '';
        const topics = data.topic_ids ? data.topic_ids.length : data.target_count;
        $('round-preview-body').innerHTML = `<h4>${esc(data.name)}</h4><p><strong>${esc(type)}</strong> · ${topics || 0} đề tài · ${esc(data.faculty || 'Phạm vi cấp trường')}</p><div class="alert alert-info">Nhận từ ${esc(format(data.opens_at))} đến ${esc(format(data.deadline))} (giờ Việt Nam)</div><h6>Thông báo triển khai</h6><div class="round-rich-text ql-editor">${uiRichText(data.description)}</div><h6>Nội dung cần báo cáo</h6><div class="round-rich-text ql-editor">${uiRichText(data.content_requirements)}</div><h6>Hồ sơ cần nộp</h6><ul>${data.file_requirements.map(item => `<li>${esc(item.label)} ${item.required ? '(bắt buộc)' : '(tùy chọn)'} · ${esc(item.extensions.join(', '))} · ${item.max_mb ? 'tối đa '+item.max_mb+' MB' : 'không đặt giới hạn riêng'}</li>`).join('')}</ul><p>Luồng duyệt: ${data.review_flow === 'mentor' ? 'GVHD' : 'GVHD → Khoa'}. ${data.required ? 'Đợt bắt buộc để đủ điều kiện nghiệm thu.' : 'Đợt bổ sung.'}</p><h6>Tài liệu hướng dẫn</h6>${documents.length ? documents.map(doc => `<p>${doc.url ? `<a href="${esc(doc.url)}">${esc(doc.kind_label)}: ${esc(doc.name)}</a>` : `${esc(doc.kind_label)}: ${esc(doc.name)} (sẽ đính kèm khi lưu)`}</p>`).join('') : '<p class="text-muted">Chưa đính kèm. Có thể chọn mẫu báo cáo đính kèm trong biểu mẫu.</p>'}<p><strong>Hỗ trợ:</strong> ${esc(data.contact)}</p>`;
        const modal = $('roundPreviewModal'); document.body.append(modal);
        bootstrap.Modal.getOrCreateInstance(modal).show();
    }
    function renderList() {
        const text = $('round-search').value.toLocaleLowerCase('vi');
        const type = $('round-filter-type').value;
        const deleted = $('round-show-deleted').checked;
        const filtered = rounds.filter(round => !!round.deleted === deleted && (!type || round.report_type === type) && `${round.name} ${round.academic_year} ${round.faculty || ''}`.toLocaleLowerCase('vi').includes(text));
        $('round-list').innerHTML = filtered.length ? filtered.map(round => `<div class="col-xl-6"><article class="round-card">
            <div class="round-card-heading d-flex gap-2 flex-wrap mb-2"><span class="badge bg-primary-subtle text-primary">${esc(round.type_label)}</span><span class="badge ${round.state === 'open' ? 'bg-success' : 'bg-secondary'}">${esc(statusLabels[round.state])}</span>${round.required ? '<span class="badge bg-warning-subtle text-dark">Bắt buộc</span>' : ''}</div>
            ${round.can_manage && !round.deleted ? `<button type="button" class="round-delete-button" data-delete="${round.id}" title="Xóa đợt nộp báo cáo" aria-label="Xóa đợt: ${esc(round.name)}"><svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg></button>` : ''}
            <h5>${esc(round.name)}</h5><p class="small text-muted mb-1">${esc(round.batch_name)} · ${esc(round.academic_year)} · ${esc(round.faculty || 'Cấp trường')}</p><p class="small mb-1">Nhận từ ${esc(format(round.opens_at))}</p><p class="small mb-3"><strong>Hạn nộp: ${esc(format(round.deadline))}</strong> · ${round.target_count} đề tài</p><div class="d-flex flex-wrap gap-2"><button class="btn btn-primary btn-sm" data-detail="${round.id}">${round.deleted ? 'Tra cứu hồ sơ' : 'Theo dõi & hồ sơ'}</button>${round.can_manage && ['draft','published'].includes(round.status) ? `<button class="btn btn-outline-primary btn-sm" data-edit="${round.id}">Chỉnh sửa</button>` : ''}</div></article></div>`).join('') : `<div class="col-12"><div class="round-panel text-muted">${deleted ? 'Chưa có đợt đã xóa phù hợp.' : 'Chưa có đợt nộp phù hợp. Chọn Tạo đợt nộp để bắt đầu.'}</div></div>`;
    }
    async function refresh() { rounds = (await api($('round-show-deleted').checked ? '?include_deleted=1' : '')).rounds; renderList(); }
    async function confirmDelete(id) {
        const {impact} = await api(`/${id}/deletion-preview`);
        const answer = await Swal.fire({
            title:impact.will_cancel ? 'Hủy và xóa đợt nộp?' : 'Xóa đợt nộp báo cáo?', icon:'warning',
            width:640, showCancelButton:true, showCloseButton:true, closeButtonAriaLabel:'Đóng xác nhận xóa', focusCancel:true, confirmButtonColor:'#dc2626',
            confirmButtonText:impact.will_cancel ? 'Hủy và xóa đợt' : 'Xác nhận xóa', cancelButtonText:'Giữ lại',
            customClass:{popup:'round-delete-dialog',htmlContainer:'round-delete-confirm'},
            html:`<p><strong>${esc(impact.name)}</strong></p>
                <p>${impact.target_count} đề tài · ${impact.submitted_groups} nhóm đã nộp · ${impact.submission_count} phiên bản bài nộp<br>${impact.file_count} tệp bài nộp · ${impact.document_count} tài liệu hướng dẫn / biểu mẫu</p>
                ${impact.pending_count ? `<p class="text-danger">${impact.pending_count} nhóm còn hồ sơ chưa hoàn tất xét duyệt. Sau khi xóa sẽ dừng xử lý hồ sơ của đợt.</p>` : ''}
                <p>${impact.will_cancel ? `Đợt sẽ bị hủy, dừng nhận bài và không còn là yêu cầu bắt buộc nghiệm thu. ${impact.notify_count ? `Thông báo tài khoản và email hủy đợt sẽ được gửi tới ${impact.notify_count} sinh viên, GVHD.` : 'Lịch công bố và nhắc hạn sẽ được dừng.'}` : impact.keeps_approved_results ? 'Kết quả xét duyệt và điều kiện nghiệm thu đã ghi nhận được giữ nguyên.' : 'Đợt sẽ được gỡ khỏi danh sách làm việc.'}</p>
                <p>Hồ sơ, tệp, thông báo cũ và lịch sử thao tác vẫn được lưu. Có thể tra cứu qua <strong>Xem đợt đã xóa</strong>.</p>
                <label for="round-delete-reason" class="form-label">Lý do xóa <span class="text-danger">*</span></label><textarea id="round-delete-reason" class="form-control mb-3" rows="2" minlength="5" maxlength="1000" placeholder="Ví dụ: Đợt được tạo trùng kế hoạch triển khai"></textarea>
                <label for="round-delete-name" class="form-label">Nhập lại tên đợt để xác nhận <span class="text-danger">*</span></label><input id="round-delete-name" class="form-control" maxlength="150" autocomplete="off">
                ${impact.will_cancel ? '<label class="form-check mt-3"><input type="checkbox" id="round-delete-cancel" class="form-check-input"> Tôi xác nhận hủy triển khai và dừng nhận, xét duyệt bài của đợt này.</label>' : ''}`,
            preConfirm:async()=>{
                const reason=$('round-delete-reason').value.trim(), name=$('round-delete-name').value.trim();
                const confirmCancel=!!$('round-delete-cancel')?.checked;
                if (reason.length<5) { Swal.showValidationMessage('Nhập lý do xóa ít nhất 5 ký tự.'); return false; }
                if (name!==impact.name) { Swal.showValidationMessage('Tên xác nhận chưa trùng với tên đợt.'); return false; }
                if (impact.will_cancel && !confirmCancel) { Swal.showValidationMessage('Cần tích xác nhận hủy triển khai đợt này.'); return false; }
                try { return await api(`/${id}`,{reason,confirm_name:name,confirm_cancel:confirmCancel,token:impact.token},'DELETE'); }
                catch(failure) { Swal.showValidationMessage(failure.message); return false; }
            }, showLoaderOnConfirm:true, allowOutsideClick:()=>!Swal.isLoading(), allowEscapeKey:()=>!Swal.isLoading()
        });
        if (!answer.isConfirmed) return;
        if (selectedDetail?.round.id===id) { closeDetail(); selectedDetail=null; }
        if (editing?.id===id) { $('round-editor').classList.add('d-none'); editing=null; }
        await refresh();
        await Swal.fire({icon:'success',title:'Đã xóa đợt',text:answer.value.message,confirmButtonText:'Đóng'});
    }
    function closeDetail() {
        const id = selectedDetail?.round.id;
        $('round-detail').classList.add('d-none');
        const opener = id ? root.querySelector(`[data-detail="${id}"]`) : null;
        if (opener) {
            opener.focus({preventScroll:true});
            opener.scrollIntoView({behavior:'smooth', block:'center'});
        }
    }
    async function showDetail(id) {
        const result = await api('/' + id); selectedDetail = result;
        const round = result.round;
        const documents = round.documents.map(doc => `<div class="d-flex flex-wrap gap-2 align-items-center mb-2"><a href="${esc(doc.url)}">${esc(doc.kind_label)}: ${esc(doc.name)}</a><small class="text-muted">bản hướng dẫn ${doc.revision}</small>${round.can_manage && ['draft','published'].includes(round.status) ? `<button class="btn btn-sm btn-outline-secondary" data-retire="${doc.id}">Ngừng áp dụng</button>` : ''}</div>`).join('');
        const mail = result.email_delivery;
        const mailStatus = mail ? `<div class="round-workbench mb-3"><div class="d-flex flex-wrap align-items-center justify-content-between gap-2"><h6 class="mb-0">Gửi email cho người tham gia</h6><button class="btn btn-sm btn-outline-secondary" data-delivery-refresh="${id}">Cập nhật trạng thái gửi</button></div><p class="small my-2">Đang chờ: <strong>${mail.counts.pending}</strong> · Đang gửi: <strong>${mail.counts.processing}</strong> · Đã gửi: <strong>${mail.counts.sent}</strong> · Gửi lỗi: <strong>${mail.counts.failed}</strong></p>${mail.smtp_configured ? '<p class="small text-muted mb-0">Email giữ định dạng nội dung đã soạn, kèm liên kết tải biểu mẫu. Trạng thái Đã gửi nghĩa là máy chủ thư đã tiếp nhận.</p>' : '<p class="small text-danger mb-0">Chưa cấu hình tài khoản gửi email. Thư được giữ trong hàng đợi.</p>'}</div>` : '';
        const stats = [['total','Phải nộp'],['not_submitted','Chưa nộp'],['submitted','Đã nộp'],['late','Nộp muộn'],['pending_mentor','Chờ GVHD'],['pending_faculty','Chờ Khoa'],['revision_required','Cần sửa'],['completed','Hoàn thành']];
        $('round-detail').innerHTML = `<div class="round-detail-header d-flex justify-content-between gap-3 flex-wrap mb-3"><button type="button" class="round-panel-close" data-close-detail aria-label="Đóng chi tiết đợt nộp" title="Đóng chi tiết"><span aria-hidden="true">&times;</span></button><div><h4>${esc(round.name)}</h4><span class="badge bg-primary">${esc(statusLabels[round.state])}</span> <span class="small text-muted">Yêu cầu phiên bản ${round.revision}</span></div><div class="d-flex flex-wrap gap-2 align-items-start"><button class="btn btn-outline-primary btn-sm" data-preview="${id}">Xem thông báo</button>${round.can_manage ? `<button class="btn btn-outline-primary btn-sm" data-email-preview="${id}">Xem trước email</button>` : ''}<a class="btn btn-outline-secondary btn-sm" href="/api/submission-rounds/${id}/export">Xuất CSV / Excel</a>${round.can_manage && ['draft','published'].includes(round.status) ? `<button class="btn btn-outline-danger btn-sm" data-state="cancelled">Hủy đợt</button>` : ''}${round.can_manage && round.state === 'closed' ? '<button class="btn btn-outline-secondary btn-sm" data-state="archived">Lưu trữ</button>' : ''}</div></div>${round.status === 'draft' ? '<div class="alert alert-info">Đợt đang là bản nháp, chưa gửi thông báo. Nhấn <strong>Công bố đợt nộp</strong> phía dưới để gửi tới tài khoản và email của sinh viên, GVHD trong danh sách áp dụng.</div>' : ''}${round.deleted ? '<div class="alert alert-secondary">Đợt đã xóa khỏi danh sách làm việc. Hồ sơ và lịch sử được giữ để tra cứu; không nhận thêm hoặc xét duyệt bài nộp.</div>' : ''}${mailStatus}<div class="round-stats mb-4">${stats.map(([key,label]) => `<div class="round-stat"><strong>${result.statistics[key]}</strong><span class="small">${label}</span></div>`).join('')}</div><div class="round-guidance mb-3"><h6>Yêu cầu triển khai</h6><div class="round-rich-text ql-editor">${uiRichText(round.description)}</div><h6>Nội dung cần báo cáo</h6><div class="round-rich-text ql-editor">${uiRichText(round.content_requirements)}</div><p class="small mb-0"><strong>Đầu mối:</strong> ${esc(round.contact)}</p></div><h6>Tài liệu hướng dẫn & biểu mẫu</h6>${documents || '<p class="small text-muted">Chưa có tài liệu đính kèm.</p>'}${round.can_manage && ['draft','published'].includes(round.status) ? `<form id="round-document-form" class="bg-light p-3 rounded mb-3"><div class="row g-2"><div class="col-md-4"><label class="form-label small" for="round-document-kind">Loại tài liệu</label><select id="round-document-kind" name="kind" class="form-select"><option value="guideline">Văn bản triển khai</option><option value="template">Biểu mẫu</option><option value="reference">Tài liệu tham khảo</option></select></div><div class="col-md-8"><label class="form-label small" for="round-document-files">Tệp hướng dẫn (mỗi tệp 20 MB, tổng 45 MB)</label><input id="round-document-files" type="file" name="files" multiple required accept=".pdf,.doc,.docx,.xlsx,.pptx,.zip" class="form-control"></div></div>${round.status === 'published' ? '<label class="form-label small mt-2" for="round-document-reason">Lý do bổ sung / thay thế</label><input id="round-document-reason" name="reason" class="form-control" required minlength="5" maxlength="1000">' : ''}<button class="btn btn-outline-primary btn-sm mt-2">Thêm tài liệu</button></form>` : ''}${round.can_manage && round.status === 'draft' ? `<div class="round-workbench mb-4"><h6>Công bố sau khi kiểm tra</h6><p class="small">Áp dụng cho ${round.target_count} đề tài. Khi công bố, thông báo gửi tới tài khoản và email của các thành viên hợp lệ, trưởng nhóm và GVHD. Email tự động gửi theo hàng đợi.</p><label class="form-label" for="round-publication-time">Lịch công bố (để trống để công bố ngay)</label><input id="round-publication-time" class="form-control mb-2" placeholder="dd/mm/yyyy HH:mm"><button class="btn btn-success fw-bold" data-publish="${id}">Công bố đợt nộp</button></div>` : ''}<div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2"><h5 class="mb-0">Theo dõi theo nhóm</h5><select id="round-target-filter" class="form-select form-select-sm round-status-filter" aria-label="Lọc trạng thái hồ sơ"><option value="">Tất cả trạng thái</option>${Object.entries(targetLabels).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></div><div class="table-responsive"><table class="table align-middle round-detail-table"><thead><tr><th>Đề tài / Nhóm</th><th>GVHD</th><th>Trạng thái</th><th>Hạn riêng</th><th>Hồ sơ</th><th>Thao tác</th></tr></thead><tbody>${result.targets.map(target => `<tr data-target-status="${target.status}"><td><strong>#${target.topic_id} · ${esc(target.title)}</strong><br><small>${esc(target.group_name)} · ${esc(target.faculty)}</small></td><td>${esc(target.mentor_name)}</td><td>${esc(targetLabels[target.status])}${target.late ? '<br><span class="badge bg-warning text-dark">Nộp muộn</span>' : ''}</td><td>${esc(format(target.revision_deadline || target.extension_deadline)) || 'Theo đợt'}</td><td>${target.latest_submission ? `<button class="btn btn-sm btn-outline-primary" data-review="${target.topic_id}">Xem v${target.latest_submission.version}</button>` : 'Chưa có'}</td><td>${round.can_manage && round.status === 'published' ? `<button class="btn btn-sm btn-outline-secondary" data-extension="${target.topic_id}">Gia hạn riêng</button>` : ''}</td></tr>`).join('')}</tbody></table></div><div id="round-review-panel"></div>${round.can_manage && round.status === 'published' ? '<button class="btn btn-outline-primary mt-3" id="round-add-targets">Bổ sung đề tài</button>' : ''}<details class="mt-4"><summary>Lịch sử triển khai</summary>${result.history.map(item=>`<p class="small mt-2 mb-1">${esc(item.created_at)} · ${esc(item.action)} · ${esc(item.details.reason || '')}</p>`).join('') || '<p class="small mt-2">Chưa có thay đổi.</p>'}</details>`;
        $('round-detail').classList.remove('d-none'); $('round-detail').scrollIntoView({behavior:'smooth',block:'start'});
    }
    async function reason(title) {
        const answer = await Swal.fire({title, input:'textarea', inputLabel:'Lý do (ít nhất 5 ký tự)', showCancelButton:true, confirmButtonText:'Xác nhận', cancelButtonText:'Hủy', inputValidator:value=>value.trim().length < 5 ? 'Vui lòng nhập lý do.' : undefined});
        return answer.isConfirmed ? answer.value.trim() : null;
    }
    function reviewPanel(topicId) {
        const target = selectedDetail.targets.find(target=>target.topic_id === topicId), sub = target.latest_submission;
        const round = selectedDetail.round;
        const archivedConfirmation = round.status==='archived' && round.review_flow==='mentor' && sub.faculty_status==='not_required';
        const canReview = sub.status==='approved' && round.can_manage && (round.status==='published' || archivedConfirmation);
        $('round-review-panel').innerHTML = `<div class="round-workbench mt-3"><h5>Hồ sơ #${topicId} · v${sub.version}</h5><p><a href="${esc(sub.file_url)}">Tải báo cáo: ${esc(sub.file_name)}</a></p>${sub.additional_files.map(file=>`<p><a href="${esc(file.url)}">${esc(file.label)}: ${esc(file.name)}</a></p>`).join('')}<p class="round-preserve">${esc(sub.notes || '')}</p><p><strong>GVHD:</strong> ${esc(sub.status)} · ${esc(sub.feedback || '')}</p><p><strong>Khoa:</strong> ${esc(sub.faculty_status)} · ${esc(sub.faculty_feedback || '')}</p>${canReview ? `<form id="round-review-form" data-submission="${sub.id}"><label class="form-label" for="round-review-status">${round.review_flow==='mentor' ? 'Khoa xác nhận báo cáo để xét điều kiện hội đồng' : 'Kết quả cấp Khoa'}</label><select class="form-select mb-2" id="round-review-status" name="faculty_status"><option value="approved">Phê duyệt đạt yêu cầu</option>${archivedConfirmation ? '' : '<option value="revision_required">Yêu cầu chỉnh sửa</option>'}</select><label for="round-review-feedback" class="form-label">Nhận xét / nội dung cần sửa</label><textarea id="round-review-feedback" name="faculty_feedback" class="form-control mb-2" maxlength="10000"></textarea><label for="round-revision-time" class="form-label">Hạn nộp lại khi yêu cầu sửa (để trống: 7 ngày)</label><input id="round-revision-time" name="revision_deadline" class="form-control mb-2" placeholder="dd/mm/yyyy HH:mm"><button class="btn btn-primary">Lưu kết quả xét duyệt</button></form>` : `<p class="small text-muted mb-0">${selectedDetail.round.deleted ? 'Hồ sơ được lưu để tra cứu. Đợt đã xóa không còn xét duyệt.' : 'Hồ sơ cần được GVHD xét duyệt trước; chỉ xử lý bản mới nhất của đợt.'}</p>`}</div>`;
    }
    form.addEventListener('submit', event => {
        event.preventDefault();
        act(async () => {
            try {
                const data = readConfig();
                const templates = selectedTemplates();
                error($('round-form-error'));
                const count = data.topic_ids?.length ?? editing?.target_count ?? 0;
                const answer = await Swal.fire({title:editing?.status==='published'?'Xác nhận ban hành thay đổi?':'Xác nhận ban hành đợt nộp?',
                    text:`${data.name}. Áp dụng cho ${count} đề tài. Hệ thống sẽ lưu và gửi thông báo tài khoản, email đến sinh viên và GVHD của các nhóm đã chọn.`,
                    icon:'question',showCancelButton:true,confirmButtonText:'Xác nhận ban hành',cancelButtonText:'Kiểm tra lại',focusCancel:true});
                if (!answer.isConfirmed) return;
                let payload = data;
                if (templates.length) {
                    payload = new FormData(); payload.append('config', JSON.stringify(data));
                    templates.forEach(file=>payload.append('report_templates',file));
                }
                const result = await api(editing ? '/' + editing.id + '/issue' : '/issue', payload, editing ? 'PUT' : 'POST');
                error($('round-form-error')); $('round-editor').classList.add('d-none');
                await refresh(); await showDetail(result.round.id);
            } catch(failure) { error($('round-form-error'),failure.message); }
        });
    });
    $('round-preview-form').onclick = () => { try { preview({...readConfig(),target_count:editing?.target_count},[...(editing?.documents || []),...selectedTemplates().map(file=>({kind_label:'Mẫu báo cáo',name:uiAttachmentName(file.name,'Mẫu báo cáo')}))]); } catch(failure) { error($('round-form-error'), failure.message); } };
    $('round-report-templates').onchange = () => {
        $('round-template-selection').textContent = [...$('round-report-templates').files].map(file=>uiAttachmentName(file.name,'Mẫu báo cáo')).join(' · ');
        try { selectedTemplates(); error($('round-form-error')); } catch(failure) { error($('round-form-error'),failure.message); }
    };
    $('round-editor-close').onclick = () => $('round-editor').classList.add('d-none');
    $('round-new').onclick = () => act(() => showEditor());
    $('round-add-requirement').onclick = () => { if ($('round-requirements').children.length < 8) addRequirement(); };
    $('round-requirements').onclick = event => { if (event.target.closest('[data-remove-requirement]')) event.target.closest('.round-requirement').remove(); };
    $('round-requirements').onchange = event => {
        if (!event.target.matches('[data-extension-other]')) return;
        const row=event.target.closest('.round-requirement'),input=row.querySelector('[data-other-extensions]');
        row.querySelector('[data-other-wrap]').hidden=!event.target.checked;
        input.disabled=!event.target.checked; input.required=event.target.checked;
        if (event.target.checked) input.focus();
    };
    $('round-select-all').onclick = () => { const inputs = [...$('round-topic-options').querySelectorAll('input:not(:disabled)')]; const selected = !inputs.every(input=>input.checked); inputs.forEach(input=>{input.checked=selected;}); countSelected(); };
    $('round-topic-options').onchange = countSelected;
    fields.batch_id.onchange = () => renderTopics([]); fields.faculty.onchange = () => renderTopics([]);
    $('round-search').oninput = renderList; $('round-filter-type').onchange = renderList;
    $('round-refresh').onclick = () => act(refresh);
    $('round-show-deleted').onchange = () => act(async()=>{closeDetail(); await refresh();});
    form.querySelectorAll('[data-calendar]').forEach(button => {
        const name = button.dataset.calendar, native = form.querySelector(`[data-native="${name}"]`);
        button.onclick = () => { try { native.value = parse(fields[name].value, false) || ''; native.showPicker ? native.showPicker() : native.click(); } catch(failure) { error($('round-form-error'), failure.message); } };
        native.onchange = () => { fields[name].value = format(native.value); };
    });
    root.addEventListener('click', event => {
        const button = event.target.closest('button'); if (!button) return;
        if (button.hasAttribute('data-close-detail')) { closeDetail(); return; }
        if (button.dataset.delete) { act(()=>confirmDelete(Number(button.dataset.delete))); return; }
        if (button.dataset.detail) act(()=>showDetail(Number(button.dataset.detail)));
        if (button.dataset.edit) act(async()=>showEditor((await api('/'+button.dataset.edit)).round));
        if (button.dataset.preview) preview(selectedDetail.round, selectedDetail.round.documents);
        if (button.dataset.deliveryRefresh) act(()=>showDetail(Number(button.dataset.deliveryRefresh)));
        if (button.dataset.emailPreview) {
            $('round-preview-body').innerHTML = `<iframe class="round-email-preview" title="Xem trước email đợt nộp báo cáo" src="/api/submission-rounds/${Number(button.dataset.emailPreview)}/email-preview"></iframe>`;
            const modal = $('roundPreviewModal'); document.body.append(modal); bootstrap.Modal.getOrCreateInstance(modal).show();
        }
        if (button.dataset.review) reviewPanel(Number(button.dataset.review));
        if (button.dataset.publish) act(async()=>{
            const answer = await Swal.fire({title:'Công bố đợt nộp?',text:`Thông báo trong tài khoản và email sẽ gửi tới sinh viên, GVHD của ${selectedDetail.round.target_count} đề tài.`,icon:'question',showCancelButton:true,confirmButtonText:'Công bố',cancelButtonText:'Kiểm tra lại'});
            if (!answer.isConfirmed) return;
            await api('/'+button.dataset.publish+'/publish',{publication_at:parse($('round-publication-time').value,false)},'POST');
            await refresh(); await showDetail(Number(button.dataset.publish));
        });
        if (button.dataset.state) act(async()=>{const why=await reason('Lý do '+(button.dataset.state==='cancelled'?'hủy đợt':'lưu trữ')); if(!why)return;await api('/'+selectedDetail.round.id+'/state',{status:button.dataset.state,reason:why},'POST');await refresh();await showDetail(selectedDetail.round.id);});
        if (button.dataset.retire) act(async()=>{const why=await reason('Ngừng áp dụng tài liệu');if(!why)return;await api('/documents/'+button.dataset.retire+'/retire',{reason:why},'POST');await showDetail(selectedDetail.round.id);});
        if (button.dataset.extension) act(async()=>{
            const deadline = await Swal.fire({title:'Gia hạn riêng cho nhóm',input:'text',inputLabel:'Hạn mới: dd/mm/yyyy HH:mm',showCancelButton:true,confirmButtonText:'Tiếp tục',cancelButtonText:'Hủy'});
            if(!deadline.isConfirmed)return;const iso=parse(deadline.value);const why=await reason('Lý do gia hạn');if(!why)return;
            await api(`/${selectedDetail.round.id}/targets/${button.dataset.extension}/extension`,{deadline:iso,reason:why},'POST');await showDetail(selectedDetail.round.id);
        });
        if (button.id === 'round-add-targets') act(async()=>{
            const current = new Set(selectedDetail.targets.map(target=>target.topic_id));
            const available = options.topics.filter(topic=>topic.batch_id===selectedDetail.round.batch_id && !current.has(topic.id) && (!selectedDetail.round.faculty || topic.faculty_key===options.faculty_keys[selectedDetail.round.faculty]));
            if(!available.length)throw new Error('Không còn đề tài đủ điều kiện để bổ sung.');
            const answer=await Swal.fire({title:'Bổ sung đề tài',html:available.map(topic=>`<label class="d-block text-start mb-2"><input type="checkbox" data-add-topic="${topic.id}"> #${topic.id} · ${esc(topic.title)}</label>`).join(''),showCancelButton:true,preConfirm:()=>[...Swal.getPopup().querySelectorAll('[data-add-topic]:checked')].map(input=>Number(input.dataset.addTopic))});
            if(!answer.isConfirmed)return;const why=await reason('Lý do bổ sung nhóm');if(!why)return;
            await api('/'+selectedDetail.round.id+'/targets',{topic_ids:answer.value,reason:why},'POST');await refresh();await showDetail(selectedDetail.round.id);
        });
    });
    root.addEventListener('change', event=>{if(event.target.id==='round-target-filter')$('round-detail').querySelectorAll('[data-target-status]').forEach(row=>row.hidden=!!event.target.value && row.dataset.targetStatus!==event.target.value);});
    root.addEventListener('submit', event=>{
        if(event.target.id==='round-document-form') {event.preventDefault();const data=new FormData(event.target);act(async()=>{await api('/'+selectedDetail.round.id+'/documents',data,'POST');await showDetail(selectedDetail.round.id);});}
        if(event.target.id==='round-review-form') {event.preventDefault();act(async()=>{
            const data=Object.fromEntries(new FormData(event.target));data.revision_deadline=parse(data.revision_deadline,false);
            const response=await fetch('/api/submissions/'+event.target.dataset.submission+'/faculty-review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
            const result=await response.json();if(!response.ok)throw new Error(result.error || result.message);await showDetail(selectedDetail.round.id);
        });}
    });
    act(async()=>{
        options=await api('/options');
        for(const batch of options.batches)fields.batch_id.add(new Option(batch.name+' · '+batch.academic_year,batch.id));
        if(options.is_admin)fields.faculty.add(new Option('Toàn trường / nhiều Khoa',''));
        for(const faculty of options.faculties)fields.faculty.add(new Option(faculty,faculty));
        if(options.faculty && !options.faculties.includes(options.faculty))fields.faculty.add(new Option(options.faculty,options.faculty));
        fields.faculty.value=options.faculty || '';
        await refresh();if(new URLSearchParams(location.search).has('new'))await showEditor();
    });
})();
