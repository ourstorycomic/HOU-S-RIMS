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
        const links = (row.source_urls || (row.source_url ? [row.source_url] : [])).flatMap(value => {
            try {
                const url = new URL(value);
                if (url.protocol === 'https:') return [`<li><a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${esc(value)}</a></li>`];
            } catch (_) { /* The record has no usable URL. */ }
            return [];
        });
        const achievementDate = claim.achieved_on ? claim.achieved_on.split('-').reverse().join('/') : claim.year;
        const showEmptyFields = row.kind !== 'transcript';
        return `
            <h4 class="fs-6 mb-2">${esc(claim.name || claim.project_name || titles[row.kind])}</h4>
            ${claim.description ? `<div class="rich-text small mb-3">${claim.description}</div>` : ''}
            <div class="mb-3">${badge(row)}${!row.is_current ? '<span class="small text-danger ms-2">Phiên bản hết hiệu lực</span>' : ''}</div>
            <dl class="evidence-detail-source">
                <dt>Chủ hồ sơ</dt><dd>${esc(row.owner_name)}</dd>
                ${row.kind === 'transcript' && claim.gpa != null ? `<dt>GPA tích lũy</dt><dd>${esc(claim.gpa)}/4</dd>` : ''}
                ${row.kind === 'achievement' && achievementDate ? `<dt>${claim.achieved_on ? 'Ngày đạt' : 'Năm đạt'}</dt><dd>${esc(achievementDate)}</dd>` : ''}
                ${row.issuer || showEmptyFields ? `<dt>Đơn vị cấp</dt><dd>${esc(row.issuer || 'Chưa cung cấp')}</dd>` : ''}
                ${row.reference_code ? `<dt>Mã chứng nhận</dt><dd>${esc(row.reference_code)}</dd>` : ''}
                ${links.length ? `<dt>Đường dẫn tra cứu</dt><dd><ul class="list-unstyled mb-0">${links.join('')}</ul></dd>` : ''}
                <dt>Phiên bản</dt><dd>${esc(row.version)} · ${esc(row.submitted_at)}</dd>
                ${row.reviewer_name ? `<dt>Người xác minh</dt><dd>${esc(row.reviewer_name)} · ${esc(row.reviewed_at)}</dd>` : ''}
                ${row.review_note ? `<dt>Kết quả đối chiếu</dt><dd>${esc(row.review_note)}</dd>` : ''}
                ${row.scoring_eligible ? `<dt>Điều kiện xét điểm</dt><dd>${esc(row.rule_reference)}</dd>` : ''}
            </dl>
            <div class="evidence-file-list">${files || '<p class="small text-muted">Phiên bản này sử dụng thông tin nguồn, không đính kèm tệp.</p>'}</div>
            <h4 class="fs-6 mt-4">Lịch sử xác minh</h4>
            <ol class="evidence-history">${history}</ol>`;
    }
    window.ProfileEvidence = {api, badge, detail:evidenceDetail, escape:esc, titles};
    const root = document.querySelector('[data-profile-owner]');
    if (!root) return;

    const owner = root.dataset.profileOwner;
    const owns = root.dataset.profileOwn === '1';
    const editor = document.getElementById('portfolioEditor');
    const basicDialog = document.getElementById('portfolioBasic');
    const detail = document.getElementById('portfolioEvidenceDetail');
    // Bootstrap backdrops live under body; keep dialogs outside transformed cards.
    [editor, basicDialog, detail].filter(Boolean).forEach(dialog => {
        if (dialog.parentElement !== document.body) document.body.append(dialog);
    });
    const form = editor?.querySelector('[data-portfolio-form]');
    const basic = basicDialog?.querySelector('[data-profile-basic-form]');
    const sourceLinks = form?.querySelector('[data-source-links]');
    const addSourceLink = form?.querySelector('[data-source-add]');
    const fileUrls = [];
    let avatarUrl;

    function feedback(message, success = false) {
        const element = root.querySelector('.profile-feedback');
        element.textContent = message;
        element.classList.toggle('success', success);
    }

    function openDialog(dialog, trigger) {
        dialog.addEventListener('shown.bs.modal', () => {
            const field = dialog.querySelector('[data-profile-focus]');
            if (field) field.focus();
        }, {once: true});
        dialog.addEventListener('hidden.bs.modal', () => {
            const target = trigger?.isConnected ? trigger : root.querySelector('[data-profile-basic]');
            target?.focus({preventScroll: true});
        }, {once: true});
        bootstrap.Modal.getOrCreateInstance(dialog).show(trigger);
    }

    function setBusy(dialog, button, busy) {
        dialog.dataset.saving = busy ? '1' : '0';
        button.disabled = busy;
    }

    function protectPendingSave(dialog) {
        dialog.addEventListener('hide.bs.modal', event => {
            if (dialog.dataset.saving === '1') event.preventDefault();
        });
    }

    async function refresh() {
        const response = await fetch(`/api/profile/${owner}/portfolio`);
        if (!response.ok) throw new Error('Hãy tải lại trang để xem thay đổi vừa lưu.');
        root.querySelector('[data-portfolio-items]').innerHTML = await response.text();
    }

    function clearEvidencePreviews() {
        fileUrls.splice(0).forEach(url => URL.revokeObjectURL(url));
        form.querySelector('[data-evidence-previews]').replaceChildren();
        form.querySelector('[data-evidence-selection]').textContent = 'Chưa chọn tệp';
    }

    function field(name, label, value = '', options = {}) {
        const id = `claim-${name}`;
        const input = options.multiline
            ? `<textarea class="form-control" id="${id}" name="${name}" rows="3" maxlength="5000" data-rich-text>${esc(value)}</textarea>`
            : `<input class="form-control" id="${id}" name="${name}" value="${esc(value)}" maxlength="${options.max || 200}" ${options.required ? 'required data-profile-focus' : ''} ${options.year ? 'inputmode="numeric" pattern="[0-9]{4}"' : ''}>`;
        const required = options.required ? ' <span class="profile-required" aria-hidden="true">*</span>' : '';
        return `<div${options.wide ? ' class="profile-form-wide"' : ''}><label class="form-label" for="${id}">${label}${required}</label>${input}</div>`;
    }

    function updateSourceLinks() {
        const rows = sourceLinks.querySelectorAll('[data-source-row]');
        rows.forEach((row, index) => {
            const input = row.querySelector('input');
            input.id = index === 0 ? 'evidenceSource' : `evidenceSource-${index + 1}`;
            input.setAttribute('aria-label', `Đường dẫn tra cứu ${index + 1}`);
            row.querySelector('[data-source-remove]').setAttribute('aria-label', `Xóa đường dẫn tra cứu ${index + 1}`);
        });
        addSourceLink.disabled = rows.length >= 10;
        addSourceLink.title = addSourceLink.disabled ? 'Đã đủ 10 đường dẫn tra cứu' : 'Thêm đường dẫn tra cứu';
    }

    function claimFields(kind, item) {
        if (kind === 'transcript') {
            return `<div>
                <label class="form-label" for="claim-gpa">GPA tích lũy (thang 4) <span class="profile-required" aria-hidden="true">*</span></label>
                <input class="form-control" id="claim-gpa" name="gpa" inputmode="decimal" value="${esc(item.gpa)}" placeholder="Ví dụ 3,25" maxlength="12" aria-describedby="claim-gpa-help" required data-profile-focus>
            </div>
            <p id="claim-gpa-help" class="profile-form-wide form-text m-0">Nhập GPA ghi trên bảng điểm và đính kèm ảnh chụp từ cổng sinh viên hoặc PDF để đối chiếu.</p>`;
        }
        if (kind === 'skill') return field('name', 'Tên kỹ năng', item.name, {required: true, max: 100, wide: true});
        if (kind === 'achievement') {
            return field('name', 'Tên thành tích hoặc chứng nhận', item.name, {required: true, wide: true})
                + `<div><label class="form-label" for="claim-achieved-on">Ngày đạt</label>
                    <input class="form-control" id="claim-achieved-on" name="achieved_on" type="date" value="${esc(item.achieved_on)}"></div>`
                + field('year', 'Năm đạt (nếu không rõ ngày)', item.achieved_on ? '' : item.year, {year: true, max: 4})
                + field('description', 'Mô tả', item.description, {multiline: true, wide: true});
        }
        return field('project_name', 'Tên dự án', item.project_name, {required: true, wide: true})
            + field('role', 'Vai trò', item.role, {max: 100})
            + field('duration', 'Thời gian tham gia', item.duration, {max: 100})
            + field('description', 'Công việc và kết quả', item.description, {multiline: true, wide: true});
    }

    async function openEditor(kind, id, trigger) {
        if (!owns || !titles[kind]) return;
        trigger.disabled = true;
        try {
            let item = {gpa: trigger.dataset.gpa || ''};
            if (id) {
                const profile = await api(`/api/profile/${owner}`);
                item = (profile[plurals[kind]] || []).find(entry => String(entry.id) === String(id));
                if (!item) throw new Error('Mục hồ sơ đã thay đổi. Hãy tải lại danh sách.');
            }
            form.reset();
            sourceLinks.replaceChildren(sourceLinks.firstElementChild);
            updateSourceLinks();
            clearEvidencePreviews();
            form.querySelector('.profile-form-error').textContent = '';
            form.querySelector('[data-confirm-delete]').hidden = true;
            form.elements.kind.value = kind;
            form.elements.item_id.value = id || '';
            editor.querySelector('#portfolioEditorTitle').textContent = `${kind === 'transcript' ? 'Cập nhật' : id ? 'Chỉnh sửa' : 'Thêm'} ${titles[kind].toLowerCase()}`;
            form.querySelector('[data-claim-fields]').innerHTML = `<div class="profile-form-grid">${claimFields(kind, item)}</div>`;
            form.querySelector('[data-portfolio-delete]').hidden = !id;
            const isTranscript = kind === 'transcript';
            const source = form.querySelector('[data-evidence-source]');
            source.open = isTranscript;
            source.classList.toggle('is-transcript', isTranscript);
            form.querySelector('[data-evidence-summary]').hidden = isTranscript;
            const metadata = form.querySelector('[data-evidence-metadata]');
            metadata.hidden = isTranscript;
            metadata.disabled = isTranscript;
            form.querySelector('[data-transcript-upload-label]').hidden = !isTranscript;
            form.querySelector('[type=submit]').textContent = isTranscript ? 'Lưu bảng điểm' : 'Lưu mục';
            const proof = form.querySelector('[data-existing-proof]');
            proof.hidden = !item.verification?.evidence_id;
            proof.textContent = proof.hidden ? '' : `${item.verification.label}. Thay nội dung hoặc minh chứng sẽ hủy hiệu lực xác minh của phiên bản hiện tại.`;
            openDialog(editor, trigger);
        } finally {
            trigger.disabled = false;
        }
    }

    async function showDetail(id, trigger) {
        const body = detail.querySelector('[data-evidence-body]');
        body.textContent = 'Đang tải nguồn và lịch sử…';
        openDialog(detail, trigger);
        try {
            const data = await api(`/api/profile/evidence?user_id=${owner}`);
            const row = data.items.find(item => String(item.id) === String(id));
            if (!row) throw new Error('Không tìm thấy minh chứng.');
            body.innerHTML = evidenceDetail(row);
            if (owns && row.is_current && row.status !== 'verified') {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'btn btn-outline-primary mt-3';
                button.textContent = row.review_requested ? 'Đã đề nghị xác minh' : 'Đề nghị xác minh';
                button.disabled = row.review_requested;
                const status = document.createElement('p');
                status.className = 'small mt-2';
                status.setAttribute('role', 'status');
                button.addEventListener('click', async () => {
                    button.disabled = true;
                    status.textContent = '';
                    try {
                        const result = await api(`/api/profile/evidence/${row.id}/request`, {method: 'POST'});
                        button.textContent = 'Đã đề nghị xác minh';
                        status.textContent = result.message;
                    } catch (error) {
                        button.disabled = false;
                        status.textContent = error.message;
                    }
                });
                body.append(button, status);
            }
            const older = data.items.filter(item => item.kind === row.kind && item.item_id === row.item_id && item.id !== row.id);
            if (older.length) {
                const history = document.createElement('details');
                history.className = 'mt-4';
                history.innerHTML = '<summary>Các phiên bản minh chứng khác</summary>' + older.map(item => `<div class="border-top mt-3 pt-3">${evidenceDetail(item)}</div>`).join('');
                body.append(history);
            }
        } catch (error) {
            body.textContent = error.message;
        }
    }

    root.addEventListener('click', async event => {
        const target = event.target.closest('button');
        if (!target) return;
        try {
            if (target.hasAttribute('data-profile-add')) await openEditor(target.dataset.profileAdd, null, target);
            else if (target.hasAttribute('data-profile-edit')) await openEditor(target.dataset.profileEdit, target.dataset.id, target);
            else if (target.hasAttribute('data-evidence-detail')) await showDetail(target.dataset.evidenceDetail, target);
            else if (target.hasAttribute('data-profile-basic')) openDialog(basicDialog, target);
            else if (target.hasAttribute('data-profile-print')) {
                document.body.classList.add('printing-portfolio');
                window.addEventListener('afterprint', () => document.body.classList.remove('printing-portfolio'), {once: true});
                window.print();
            }
        } catch (error) {
            feedback(error.message);
        }
    });
    if (!owns) return;

    addSourceLink.addEventListener('click', () => {
        if (sourceLinks.children.length >= 10) return;
        const row = sourceLinks.firstElementChild.cloneNode(true);
        row.querySelector('input').value = '';
        sourceLinks.append(row);
        updateSourceLinks();
        row.querySelector('input').focus();
    });
    sourceLinks.addEventListener('click', event => {
        const remove = event.target.closest('[data-source-remove]');
        if (!remove) return;
        const row = remove.closest('[data-source-row]');
        if (sourceLinks.children.length === 1) {
            row.querySelector('input').value = '';
            row.querySelector('input').focus();
            return;
        }
        const nextRow = row.nextElementSibling || row.previousElementSibling;
        row.remove();
        updateSourceLinks();
        nextRow.querySelector('input').focus();
    });

    for (const dialog of [editor, basicDialog]) {
        protectPendingSave(dialog);
        dialog.querySelector('[data-choose-file]').addEventListener('click', event => {
            document.getElementById(event.currentTarget.dataset.chooseFile).click();
        });
    }
    editor.addEventListener('hidden.bs.modal', clearEvidencePreviews);
    form.elements.files.addEventListener('change', () => {
        clearEvidencePreviews();
        const list = form.querySelector('[data-evidence-previews]');
        const files = Array.from(form.elements.files.files);
        const error = form.querySelector('.profile-form-error');
        error.textContent = '';
        const total = files.reduce((sum, file) => sum + file.size, 0);
        if (files.length > 5 || files.some(file => file.size > 10 * 1024 * 1024) || total > 25 * 1024 * 1024) {
            error.textContent = 'Tối đa 5 tệp, 10 MB mỗi tệp và 25 MB tổng cộng.';
            form.elements.files.value = '';
            return;
        }
        if (files.length) form.querySelector('[data-evidence-selection]').textContent = `${files.length} tệp đã chọn`;
        for (const file of files) {
            const card = document.createElement('div');
            card.className = 'evidence-preview';
            if (['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
                const image = document.createElement('img');
                const url = URL.createObjectURL(file);
                fileUrls.push(url);
                image.src = url;
                image.alt = '';
                card.append(image);
            }
            const label = document.createElement('span');
            label.textContent = file.name;
            card.append(label);
            list.append(card);
        }
    });

    async function saveItem(button, url, options) {
        const error = form.querySelector('.profile-form-error');
        error.textContent = '';
        setBusy(editor, button, true);
        let result;
        try {
            result = await api(url, options);
        } catch (failure) {
            error.textContent = failure.message;
            return;
        } finally {
            setBusy(editor, button, false);
        }
        if (result.evidence?.kind === 'transcript' && basic.elements.gpa) {
            const gpa = result.evidence.claim.gpa;
            basic.elements.gpa.defaultValue = gpa;
            basic.elements.gpa.value = gpa;
        }
        bootstrap.Modal.getInstance(editor).hide();
        try {
            await refresh();
            feedback(result.message, true);
        } catch (failure) {
            feedback(failure.message);
        }
    }

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (editor.dataset.saving === '1') return;
        const kind = form.elements.kind.value;
        const id = form.elements.item_id.value;
        if (kind === 'transcript' && !form.elements.files.files.length) {
            form.querySelector('.profile-form-error').textContent = 'Hãy chọn ảnh hoặc PDF bảng điểm.';
            form.querySelector('[data-choose-file]').focus();
            return;
        }
        const url = kind === 'transcript' ? '/api/profile/evidence' : `/api/profile/${plurals[kind]}${id ? '/' + id : ''}`;
        const method = id ? 'PUT' : 'POST';
        await saveItem(form.querySelector('[type=submit]'), url, {method, body: new FormData(form)});
    });
    const deletePrompt = form.querySelector('[data-confirm-delete]');
    const confirmDelete = form.querySelector('[data-delete-confirm]');
    form.querySelector('[data-portfolio-delete]').addEventListener('click', () => {
        deletePrompt.hidden = false;
        confirmDelete.focus();
    });
    form.querySelector('[data-delete-cancel]').addEventListener('click', () => {
        deletePrompt.hidden = true;
        form.querySelector('[data-portfolio-delete]').focus();
    });
    confirmDelete.addEventListener('click', () => {
        if (editor.dataset.saving === '1') return;
        saveItem(confirmDelete, `/api/profile/${plurals[form.elements.kind.value]}/${form.elements.item_id.value}`, {method: 'DELETE'});
    });

    const preview = basic.querySelector('[data-avatar-preview]');
    const currentPhoto = basic.querySelector('[data-avatar-current]');
    const clearAvatar = basic.querySelector('[data-clear-avatar]');
    const avatarError = basic.querySelector('.profile-form-error');

    function resetAvatarPreview() {
        if (avatarUrl) URL.revokeObjectURL(avatarUrl);
        avatarUrl = null;
        preview.removeAttribute('src');
        preview.hidden = true;
        currentPhoto.hidden = false;
        clearAvatar.hidden = true;
    }

    clearAvatar.addEventListener('click', () => {
        basic.elements.avatar.value = '';
        avatarError.textContent = '';
        resetAvatarPreview();
        basic.querySelector('[data-choose-file]').focus();
    });
    basicDialog.addEventListener('hidden.bs.modal', () => {
        basic.reset();
        avatarError.textContent = '';
        resetAvatarPreview();
    });
    basic.elements.avatar.addEventListener('change', () => {
        resetAvatarPreview();
        avatarError.textContent = '';
        const file = basic.elements.avatar.files[0];
        if (!file) return;
        if (file.size > 5 * 1024 * 1024 || !/\.(png|jpe?g|webp)$/i.test(file.name)) {
            avatarError.textContent = 'Chọn ảnh PNG, JPG hoặc WebP tối đa 5 MB.';
            basic.elements.avatar.value = '';
            return;
        }
        avatarUrl = URL.createObjectURL(file);
        preview.src = avatarUrl;
        preview.hidden = false;
        currentPhoto.hidden = true;
        clearAvatar.hidden = false;
    });
    basic.addEventListener('submit', async event => {
        event.preventDefault();
        if (basicDialog.dataset.saving === '1') return;
        const submit = basic.querySelector('[type=submit]');
        avatarError.textContent = '';
        setBusy(basicDialog, submit, true);
        try {
            await api(`/api/profile/${owner}`, {method: 'PUT', body: new FormData(basic)});
            location.reload();
        } catch (failure) {
            avatarError.textContent = failure.message;
            setBusy(basicDialog, submit, false);
        }
    });
})();
