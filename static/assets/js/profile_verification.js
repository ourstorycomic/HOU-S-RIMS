(function () {
    'use strict';
    const root = document.querySelector('[data-verification-workspace]'); if (!root) return;
    const P = window.ProfileEvidence, esc = P.escape, role = root.dataset.reviewerRole;
    const list = root.querySelector('.verification-list'), count = root.querySelector('.verification-count');
    const filter = root.querySelector('#verificationScope'), search = root.querySelector('#verificationSearch');
    let rows = [];
    const field = (name,label,type = 'text',max = 1000) => `<div class="mb-3"><label class="form-label small" for="review-${name}-ID">${label}</label><input class="form-control" id="review-${name}-ID" name="${name}" type="${type}" maxlength="${max}" required></div>`;
    function reviewForm(row) {
        let fields = role === 'admin' ? '<p class="small text-muted">Chỉ dùng khi đã có căn cứ gian lận. Thao tác sẽ chuyển minh chứng sang trạng thái bị từ chối và thông báo chủ hồ sơ.</p>' : '<div class="mb-3"><label class="form-label small" for="review-decision-ID">Kết quả đối chiếu</label><select class="form-select" id="review-decision-ID" name="decision"><option value="verified">Xác minh hợp lệ</option><option value="rejected">Từ chối xác minh</option></select></div><div class="mb-3"><label class="form-label small" for="review-method-ID">Cách kiểm tra nguồn</label><select class="form-select" id="review-method-ID" name="method"><option value="official_lookup">Tra cứu nguồn chính thức</option><option value="issuer_confirmation">Xác nhận với đơn vị cấp</option><option value="document_comparison">Đối chiếu tài liệu gốc</option></select></div>';
        fields += field('reference',role === 'admin' ? 'Căn cứ xử lý / mã vụ việc' : 'Căn cứ đối chiếu (mã hồ sơ, link tra cứu, xác nhận đơn vị cấp)');
        fields += '<div class="mb-3"><label class="form-label small" for="review-reason-ID">Kết quả kiểm tra hoặc lý do từ chối</label><textarea class="form-control" id="review-reason-ID" name="reason" rows="3" minlength="10" maxlength="5000" required></textarea></div>';
        if (role === 'faculty' && row.kind === 'achievement') fields += '<div class="form-check mb-3"><input class="form-check-input" type="checkbox" id="review-scoring-ID" name="scoring_eligible"><label class="form-check-label small" for="review-scoring-ID">Thành tích đủ điều kiện xét điểm NCKH theo quy chế nhà trường</label></div><div class="mb-3" data-rule-field hidden><label class="form-label small" for="review-rule-ID">Quy chế / điều khoản áp dụng</label><input class="form-control" id="review-rule-ID" name="rule_reference" minlength="5" maxlength="1000"><p class="small text-muted mt-1">Xác minh hợp lệ chưa đồng nghĩa với được tính điểm. Không nhập điểm tùy ý tại đây.</p></div>';
        return `<form class="verification-review-form" data-review-id="${row.id}">${fields.replaceAll('-ID',`-${row.id}`)}<div class="profile-form-error mb-3" role="alert"></div><button class="btn ${role === 'admin' ? 'btn-outline-danger' : 'btn-primary'}" type="submit">${role === 'admin' ? 'Ghi nhận từ chối do gian lận' : 'Lưu kết quả xác minh'}</button></form>`;
    }
    function render() {
        const term = search.value.trim().toLocaleLowerCase('vi'), scope = filter.value;
        const visible = rows.filter(row => (scope === 'all' || (scope === 'requested' ? row.review_requested : row.status === scope)) && `${row.owner_name} ${JSON.stringify(row.claim)} ${row.issuer}`.toLocaleLowerCase('vi').includes(term));
        count.textContent = `${visible.length} minh chứng phù hợp. Các phiên bản đã bị thay thế được lưu trong lịch sử của chủ hồ sơ.`;
        list.innerHTML = visible.length ? visible.map(row => `<article class="verification-entry"><div class="verification-entry-head"><div><h3>${esc(row.owner_name)}</h3><p class="small text-muted mb-2">${esc(row.kind_label)} · ${esc(row.submitted_at)}${row.review_requested ? ' · Đã đề nghị xác minh' : ''}</p></div><a class="btn btn-sm btn-outline-secondary" href="/profile/${row.owner_id}">Xem Portfolio</a></div><details><summary class="small fw-semibold">Xem nguồn, tệp minh chứng và lịch sử</summary><div class="pt-3">${P.detail(row)}</div></details><details class="mt-3"><summary class="small fw-semibold">${role === 'admin' ? 'Xử lý trường hợp gian lận' : 'Ghi nhận kết quả đối chiếu'}</summary>${reviewForm(row)}</details></article>`).join('') : '<div class="portfolio-panel text-muted small">Không có minh chứng phù hợp trong phạm vi của bạn.</div>';
    }
    async function load() {
        count.textContent = 'Đang tải minh chứng…';
        try { const data = await P.api('/api/profile/evidence/queue');rows = data.items;render(); }
        catch (error) { count.textContent = error.message; }
    }
    filter.addEventListener('change',render);search.addEventListener('input',render);root.querySelector('[data-verification-refresh]').addEventListener('click',load);
    list.addEventListener('change',event => {
        const form = event.target.closest('form'); if (!form) return;
        const check = form.elements.scoring_eligible, rule = form.querySelector('[data-rule-field]');
        if (check && rule) { if (form.elements.decision.value !== 'verified') check.checked = false;check.disabled = form.elements.decision.value !== 'verified';rule.hidden = !check.checked;form.elements.rule_reference.required = check.checked; }
    });
    list.addEventListener('submit',async event => {
        const form = event.target.closest('form');if (!form) return;event.preventDefault();const button = form.querySelector('[type=submit]');button.disabled = true;
        try {
            const data = Object.fromEntries(new FormData(form));data.scoring_eligible = form.elements.scoring_eligible?.checked || false;
            const result = await P.api(`/api/profile/evidence/${form.dataset.reviewId}/${role === 'admin' ? 'fraud' : 'review'}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
            await load();count.textContent = result.message + ' ' + count.textContent;
        } catch (error) { form.querySelector('.profile-form-error').textContent = error.message; }
        finally { button.disabled = false; }
    });
    load();
})();
