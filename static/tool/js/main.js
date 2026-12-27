/**
 * Dataset visualization, statistical analysis and research assistance.
 */

let datasetId = null;
let currentCols = [];
let selectedMultiCols = new Set();
let lastUsedCols = [];
let tempChartType = null;
let currentMultiModal = null;
let currentCleanModal = null;
let showPct = false;
let lastStatsType = null;
let lastStatsData = null;

let datasetRevision=0;
function resetAnalysisResults(){
    datasetRevision++;lastStatsType=null;lastStatsData=null;lastUsedCols=[];selectedMultiCols.clear();
    if(els.plotArea)els.plotArea.innerHTML='<div class="p-4 text-muted">Dữ liệu đã thay đổi. Chọn biến và chạy phân tích mới.</div>';
    if(els.messages)els.messages.replaceChildren();
    document.getElementById('chatBox')?.classList.add('d-none');
}
// Hàm lấy Element an toàn (tránh lỗi null)
const getEl = (id) => document.getElementById(id);

const els = {
    fileInput: getEl('datasetFile'),
    uploadText: getEl('uploadText'),
    fileStatus: getEl('fileStatus'),
    colDisplay: getEl('colDisplay'),
    plotArea: getEl('plotArea'),
    chatBox: getEl('chatBox'),
    messages: getEl('messages'),
    chatInput: getEl('chatInput'),
    supportFab: getEl('supportFab'),
    multiModal: getEl('multiModal'),
    cleanModal: getEl('cleanModal'),
    colSearchInput: getEl('colSearchInput'),
    btnConfirmText: getEl('btnConfirmText'),
    availableList: getEl('availableList'),
    selectedList: getEl('selectedList'),
    selectedCountDisplay: getEl('selectedCountDisplay')
};

// --- EVENTS ---
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll(".accordion-header").forEach(header => {
        header.onclick = (e) => {
            e.preventDefault();
            header.parentElement.classList.toggle("active");
        };
    });
});

window.onclick = function (event) {
    if (event.target == els.multiModal) els.multiModal.style.display = "none";
    if (event.target == els.cleanModal) els.cleanModal.style.display = "none";
};

if (els.chatInput) {
    els.chatInput.addEventListener("keypress", (e) => { if (e.key === "Enter") { e.preventDefault(); sendChat(); } });
}

// Xử lý nút gạt phần trăm
document.addEventListener('change', function (e) {
    if (e.target && e.target.id === 'showPctToggle') {
        showPct = e.target.checked;
        if (datasetId && lastUsedCols && lastUsedCols.length > 0) {
            // Vẽ lại biểu đồ hiện tại với chế độ mới
            const activeChartType = tempChartType || 'column';
            // Nếu đang ở trong modal chọn cột thì không vẽ ngay, 
            // chỉ vẽ khi đã có dữ liệu và loại biểu đồ được xác định
            if (activeChartType !== 'selection') {
                drawPlot(activeChartType, lastUsedCols);
            }
        }
    }
});

function toggleChat() {
    if (els.chatBox) {
        els.chatBox.classList.toggle('open');
        if (els.supportFab) els.supportFab.style.display = els.chatBox.classList.contains('open') ? 'none' : 'flex';
    }
}

function sendPrompt(text) {
    const input = document.getElementById('chatInput');
    input.value = text;
    sendChat();
}

// --- UPLOAD ---
if (els.fileInput) {
    els.fileInput.onchange = async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        const fd = new FormData(); fd.append('file', file);
        try {
            els.uploadText.innerText = "Đang tải lên...";
            els.fileStatus.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Đang xử lý...`;
            const res = await fetch('/api/upload', { method: 'POST', body: fd });
            const data = await res.json();
            if (data.error) throw new Error(data.error);

            resetAnalysisResults();
            datasetId = data.dataset_id;
            currentCols = data.columns || [];
            lastRowCount = data.row_count || 0;
            lastColCount = data.col_count || 0;
            selectedMultiCols.clear(); lastUsedCols = [];

            if (els.colDisplay) {
                els.colDisplay.innerText = "Chưa chọn cột nào";
                els.colDisplay.style.color = "#9ca3af";
            }

            els.fileStatus.innerHTML = `<i class="fa-solid fa-file-excel"></i> <strong>${data.original_filename}</strong>`;
            els.uploadText.innerText = "Đổi file khác";

            window.showToast?.('Đã tải dữ liệu. Chọn biến để phân tích, hoặc mở Làm sạch dữ liệu.','success');
        } catch (err) {
            alert("Lỗi: " + err.message);
            els.uploadText.innerText = "Tải file Excel";
            els.fileStatus.innerText = "Lỗi tải file";
        }
    };
}

// --- DUAL LIST MODAL ---
function openMultiModal(type) {
    if (!datasetId) return alert("Vui lòng tải file trước!");
    tempChartType = type;

    const config = {
        'selection': { title: 'Chọn dữ liệu', btn: 'Lưu lựa chọn' },
        'grouped': { title: 'Cột Ghép nhóm – chọn nhiều cột', btn: 'Vẽ ngay' },
        'stacked': { title: 'Cột Chồng Dọc – chọn nhiều cột', btn: 'Vẽ ngay' },
        'stacked_h': { title: 'Cột Chồng Ngang – chọn nhiều cột', btn: 'Vẽ ngay' },
        'line': { title: 'Biểu đồ Đường (So sánh nhiều cột)', btn: 'Vẽ ngay' },
        'area': { title: 'Biểu đồ Miền (So sánh nhiều cột)', btn: 'Vẽ ngay' },
        'reliability': { title: 'Độ tin cậy Cronbach\'s Alpha (Chọn các mục)', btn: 'Tính toán' },
        'correlation': { title: 'Tương quan Pearson (Chọn các cột)', btn: 'Tính toán' },
        'regression': { title: 'Hồi quy (Cột 1: Biến phụ thuộc, còn lại: Độc lập)', btn: 'Chạy hồi quy' },
    };
    const cfg = config[type] || config['selection'];
    document.getElementById('multiTitle').innerText = cfg.title;
    document.getElementById('btnConfirmText').innerText = cfg.btn;

    if (els.colSearchInput) els.colSearchInput.value = "";
    renderDualList();

    // Tạo instance và hiển thị modal
    const modalEl = document.getElementById('multiModal');
    currentMultiModal = new bootstrap.Modal(modalEl);
    currentMultiModal.show();
}

function renderDualList() {
    const searchVal = els.colSearchInput ? els.colSearchInput.value.toLowerCase() : "";
    if (els.availableList) els.availableList.innerHTML = '';
    if (els.selectedList) els.selectedList.innerHTML = '';

    selectedMultiCols.forEach(col => {
        const div = document.createElement('div');
        div.className = 'dual-item target';
        div.innerHTML = `<span>${col}</span><i class="fa-solid fa-xmark remove-icon"></i>`;
        div.onclick = () => { selectedMultiCols.delete(col); renderDualList(); };
        if (els.selectedList) els.selectedList.appendChild(div);
    });

    currentCols.forEach(col => {
        if (selectedMultiCols.has(col)) return;
        if (searchVal && !col.toLowerCase().includes(searchVal)) return;
        const div = document.createElement('div');
        div.className = 'dual-item source';
        div.innerHTML = `<span>${col}</span>`;
        div.onclick = () => { selectedMultiCols.add(col); renderDualList(); };
        if (els.availableList) els.availableList.appendChild(div);
    });
    if (els.selectedCountDisplay) els.selectedCountDisplay.innerText = selectedMultiCols.size;
}

if (els.colSearchInput) els.colSearchInput.oninput = () => renderDualList();
function clearAllSelection() { selectedMultiCols.clear(); renderDualList(); }

function applyMulti() {
    const arr = Array.from(selectedMultiCols);
    // Đọc từ cả window.tempChartType (set bởi override trong HTML) lẫn biến let
    const chartType = window.tempChartType || tempChartType;
    const multiColTypes = ['grouped', 'stacked', 'stacked_h', 'line', 'area'];
    if (arr.length < 1) return alert("Chọn ít nhất 1 cột!");
    if (multiColTypes.includes(chartType) && arr.length < 2) {
        if (['line', 'area'].includes(chartType)) {
            // Cho phép vẽ biểu đồ đơn nếu chỉ chọn 1 cột cho line/area
        } else {
            return alert("Biểu đồ so sánh cần chọn ít nhất 2 cột!");
        }
    }
        
    // Chặn biểu đồ đơn khi chọn nhiều cột
    const singleColTypes = ['pie', 'donut'];
    if (singleColTypes.includes(chartType) && arr.length > 1) {
        alert("Biểu đồ tròn và vành khuyên chỉ hỗ trợ một biến. Hệ thống chuyển sang biểu đồ cột để so sánh các biến đã chọn.");
        window.tempChartType = 'column'; // Reset lại loại biểu đồ
    }
    
    lastUsedCols = arr;

    if (els.colDisplay) {
        els.colDisplay.style.color = "#1d4ed8";
        els.colDisplay.innerText = arr.length === 1 ? arr[0] : `${arr[0]} (+${arr.length - 1} cột)`;
    }

    // Đóng modal bằng Bootstrap API (dùng getInstance để luôn lấy đúng instance)
    const modalEl = document.getElementById('multiModal');
    const modal = bootstrap.Modal.getInstance(modalEl) || currentMultiModal || window.currentMultiModal;
    if (modal) { modal.hide(); }
    window.currentMultiModal = null;
    currentMultiModal = null;

    if (chartType && chartType !== 'selection') {
        const statsTypes = ['reliability', 'correlation', 'regression', 'chi2', 'anova', 'descriptive'];
        if (statsTypes.includes(chartType)) {
            runStatistics(chartType, arr);
        } else {
            drawPlot(chartType, arr);
        }
    }
}

// --- VẼ BIỂU ĐỒ ---
async function setType(type) {
    if (!datasetId) return alert("Chưa có file!");
    if (!lastUsedCols || lastUsedCols.length === 0) {
        if (confirm("Chưa chọn dữ liệu. Mở danh sách chọn?")) openMultiModal('selection');
        return;
    }
    drawPlot(type, lastUsedCols);
}

async function drawPlot(type, cols) {
    const revision=datasetRevision;
    tempChartType=type;
    lastStatsData=null;lastStatsType=null;
    if (!cols || cols.length === 0) return;
    lastUsedCols=[...cols];

    // Biểu đồ cần nhiều cột để so sánh
    const multiColTypes = ['grouped', 'stacked', 'stacked_h'];

    let plots = [];
    if (multiColTypes.includes(type)) {
        // grouped/stacked: dùng tất cả cột được chọn
        plots = [{ type, cols }];
    } else {
        // Biểu đồ đơn: nếu chọn nhiều cột vẽ từng cột riêng, hoặc gom lại
        if (cols.length === 1) {
            plots = [{ type, cols }];
        } else {
            // Với pie/donut chỉ dùng cột đầu, các loại khác gom nhiều cột
            if (type === 'pie' || type === 'donut') {
                plots = [{ type, cols: [cols[0]] }];
            } else {
                plots = [{ type, cols }];
            }
        }
    }

    document.getElementById('plotArea').innerHTML = `
    <div class="d-flex flex-column align-items-center justify-content-center gap-2" style="min-height:300px;">
      <div class="spinner-border text-primary" role="status"></div>
      <span class="text-muted small">Đang vẽ biểu đồ...</span>
    </div>`;

    try {
        const res = await fetch('/api/plot', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                dataset_id: datasetId,
                plots: plots.map(p => ({ ...p, show_pct: showPct }))
            })
        });
        const data = await res.json();
        if (data.error) throw new Error(data.error);
        if(revision!==datasetRevision)return;
        if (data.images && data.images.length) {
            document.getElementById('plotArea').innerHTML =
                `<img src="${data.images[0]}" class="fade-in" style="max-width:100%;height:auto;">`;
            if (document.getElementById('autoAnalyze')?.checked) {
                // Keep automatic suggestions in the assistant panel until the user opens it.
                sendPrompt(`Phân tích tóm tắt cho dữ liệu: ${cols.slice(0, 3).join(', ')}${cols.length > 3 ? '...' : ''}`);
            }
        } else {
            document.getElementById('plotArea').innerHTML =
                '<div class="text-center text-muted p-4"><i class="fa-solid fa-circle-exclamation fs-3 mb-2 d-block text-warning"></i>Không thể vẽ biểu đồ với dữ liệu này.</div>';
        }
    } catch (e) {
        document.getElementById('plotArea').innerHTML =
            `<div class="text-center text-danger p-4"><i class="fa-solid fa-triangle-exclamation fs-3 mb-2 d-block"></i>Lỗi: ${e.message}</div>`;
    }
}

// --- CHAT & UTILS ---
async function sendChat() {
    const input = document.getElementById('chatInput');
    const txt = input.value.trim();
    if (!txt) return;
    addMsg(txt, 'user');
    input.value = '';

    const modelEl = document.getElementById('engineModel');
    const modelVal = modelEl ? modelEl.value : "llama-3.3-70b-versatile";

    const botId = addMsg('<div class="loader" style="width:15px;height:15px;border-width:2px"></div>', 'bot');

    try {
        const res = await fetch('/api/assistant', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                prompt: txt,
                dataset_id: datasetId,
                cols: lastUsedCols,
                selected_col: lastUsedCols[0],
                model: modelVal
            })
        });
        const data = await res.json();
        const botMsg = document.getElementById(botId);
        if (botMsg) {
            botMsg.innerHTML = data.reply.replace(/\*\*(.*?)\*\*/g, '<b>$1</b>').replace(/\n/g, '<br>');
            if (data.suggestions && data.suggestions.length) {
                const chipsContainer = document.querySelector('.suggestion-chips');
                if (chipsContainer) {
                    chipsContainer.innerHTML = '';
                    data.suggestions.forEach(s => {
                        const chip = document.createElement('span');
                        chip.textContent = s;
                        chip.onclick = () => sendPrompt(s);
                        chipsContainer.appendChild(chip);
                    });
                }
            }
        }
    } catch (e) {
        const botMsg = document.getElementById(botId);
        if (botMsg) botMsg.innerHTML = `<span style='color:red'>Lỗi hệ thống: ${e.message}</span>`;
    }
}

function addMsg(txt, role) {
    const id = 'msg-' + Date.now();
    const isBot = (role === 'bot');
    const avatar = isBot ? 
        '<div class="chat-avatar bg-primary text-white">HĐ</div>' : 
        '<div class="chat-avatar bg-secondary text-white">Tôi</div>';
    
    // Tạo cấu trúc tin nhắn linh hoạt hơn
    const html = `
        <div class="message ${role}">
            ${avatar}
            <div class="bubble shadow-sm small" id="${id}">
                ${txt}
            </div>
        </div>
    `;
    
    if (els.messages) {
        els.messages.insertAdjacentHTML('beforeend', html);
        els.messages.scrollTop = els.messages.scrollHeight;
    }
    return id;
}

function openCleanModal() {
    if (!datasetId) return alert("Vui lòng tải file trước!");
    const modalEl = document.getElementById('cleanModal');
    currentCleanModal = new bootstrap.Modal(modalEl);
    currentCleanModal.show();
}
function closeModal(modalId) {
    const modalEl = document.getElementById(modalId);
    if (modalEl) {
        const modal = bootstrap.Modal.getInstance(modalEl);
        if (modal) modal.hide();
    }
}

async function runClean() {
    try {
        const btn = document.querySelector('#cleanModal .btn-primary');
        if (btn) {
            btn.innerText = "Đang xử lý...";
            btn.disabled = true;
        }

        const res = await fetch('/api/clean', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                dataset_id: datasetId,
                drop_na: document.getElementById('chkNa')?.checked,
                drop_duplicates: document.getElementById('chkDup')?.checked
            })
        });
        const d = await res.json();
        if (d.error) throw new Error(d.error);

        resetAnalysisResults();
        // Đóng modal ngay sau khi thành công
        const cleanModalEl = document.getElementById('cleanModal');
        const cleanModal = bootstrap.Modal.getInstance(cleanModalEl) || window.currentCleanModal;
        if (cleanModal) { cleanModal.hide(); }
        window.currentCleanModal = null;

        // Cập nhật kết quả vào bảng trong modal (nếu còn visible) và hiển thị toast
        const resultBox = document.getElementById('cleanResult');
        if (resultBox) {
            const oldRowsEl = document.getElementById('cleanOldRows');
            const oldColsEl = document.getElementById('cleanOldCols');
            const newRowsEl = document.getElementById('cleanNewRows');
            const newColsEl = document.getElementById('cleanNewCols');
            const diffRowsEl = document.getElementById('cleanDiffRows');
            if (oldRowsEl) oldRowsEl.innerText = d.old_shape[0];
            if (oldColsEl) oldColsEl.innerText = d.old_shape[1];
            if (newRowsEl) newRowsEl.innerText = d.new_shape[0];
            if (newColsEl) newColsEl.innerText = d.new_shape[1];
            if (diffRowsEl) diffRowsEl.innerText = d.old_shape[0] - d.new_shape[0];
        }
        showCleanToast(d.old_shape[0], d.new_shape[0]);
    } catch (e) {
        alert("Lỗi: " + e.message);
    } finally {
        const btn = document.getElementById('btnRunClean');
        if (btn) { btn.innerText = 'Thực hiện ngay'; btn.disabled = false; }
    }
}

function showCleanToast(oldRows, newRows) {
    const removed = oldRows - newRows;
    let toastEl = document.getElementById('cleanToast');
    if (!toastEl) return; // fallback
    document.getElementById('cleanToastBody').innerHTML =
        `<i class="fa-solid fa-circle-check text-success me-2"></i>
        <strong>Làm sạch thành công.</strong><br>
        <span class="small">Trước: <b>${oldRows}</b> dòng &nbsp;→&nbsp; Sau: <b>${newRows}</b> dòng &nbsp;
        <span class="badge bg-warning text-dark">Đã xóa ${removed} dòng</span></span>`;
    const toast = new bootstrap.Toast(toastEl, { delay: 4000 });
    toast.show();
}

function downloadImage() {
    const img = els.plotArea ? els.plotArea.querySelector('img') : null;
    if (img) { const a = document.createElement('a'); a.href = img.src; a.download = 'chart.png'; a.click(); }
    else alert("Chưa có biểu đồ!");
}

let lastRowCount = 0;
let lastColCount = 0;

async function exportReport() {
    const img = els.plotArea ? els.plotArea.querySelector('img') : null;
    if (!img && !lastStatsData) return alert("Vui lòng vẽ biểu đồ hoặc chạy thống kê SPSS trước khi xuất báo cáo!");

    const btn = document.querySelector('.top-actions .btn-primary') || document.querySelector('button[onclick="exportReport()"]');
    const oldHtml = btn ? btn.innerHTML : "";
    if (btn) { btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-1" aria-hidden="true"></i> Đang phân tích dữ liệu…'; btn.disabled = true; }

    try {
        let analysis2 = "Chưa có nhận xét mô tả.";
        let analysis3 = "Chưa có thông tin về cách thu thập và chọn mẫu.";
        let analysis4 = "Chưa có phân tích chi tiết.";
        let analysis5 = "Chưa có kết luận cụ thể.";
        
        // TỰ ĐỘNG: Tạo nhận xét đa tầng từ AI
        const statsSummary = lastStatsData ? JSON.stringify(lastStatsData) : "Thống kê mô tả tổng quát";
        const prompt = `Viết nhận xét ngắn, chỉ dựa trên số liệu ${statsSummary}. Biến: ${lastUsedCols.join(', ')}.
        Giữ bốn nhãn: [MÔ TẢ CHI TIẾT], [PHƯƠNG PHÁP], [CHUYÊN SÂU], [KÌ VỌNG & KẾT LUẬN].
        Chưa biết cách thu thập thì ghi chưa có thông tin. Không suy từ ID duy nhất/phân bố đều ra chọn mẫu ngẫu nhiên, thiết kế bao phủ hoặc tính đại diện. Không suy quan hệ nhân quả. Nêu giới hạn và điều kiện kiểm định; không thêm nhận định thiếu bằng chứng.`;

        try {
            const aiRes = await fetch('/api/assistant', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    prompt: prompt,
                    dataset_id: datasetId,
                    cols: lastUsedCols,
                    model: "llama-3.3-70b-versatile"
                })
            });
            const aiData = await aiRes.json();
            if (aiData.reply) {
                const fullText = aiData.reply.split('///')[0];
                analysis2 = fullText.split('[PHƯƠNG PHÁP]')[0].replace('[MÔ TẢ CHI TIẾT]:','').trim();
                const part345 = fullText.split('[PHƯƠNG PHÁP]')[1] || "";
                analysis3 = part345.split('[CHUYÊN SÂU]')[0].trim();
                const part45 = part345.split('[CHUYÊN SÂU]')[1] || "";
                analysis4 = part45.split('[KÌ VỌNG & KẾT LUẬN]')[0].trim();
                analysis5 = part45.split('[KÌ VỌNG & KẾT LUẬN]')[1] || "Cần kiểm chứng nhận xét bằng thông tin thu thập và thiết kế nghiên cứu.";
            }
        } catch (aiErr) {
            console.error("AI Multi-Stage Analysis Error:", aiErr);
        }

        // KẾT XUẤT WORD
        if (btn) btn.innerHTML = '<i class="fa-solid fa-file-word fa-bounce me-1"></i> Đang hoàn thiện báo cáo...';
        
        const res = await fetch('/api/generate_doc', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                image: img ? img.src : null,
                col_name: lastUsedCols.join(', '),
                dataset_id: datasetId,
                total_rows: lastRowCount,
                total_cols: lastColCount,
                analysis_ii: analysis2,
                analysis_meth: analysis3,
                analysis_iv: analysis4,
                analysis_v: analysis5,
                stats_type: lastStatsType,
                stats_data: lastStatsData
            })
        });

        if (!res.ok) throw new Error("Lỗi kết nối máy chủ tạo file Word.");

        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = window.URL.createObjectURL(blob);
        a.download = `Bao_cao_HOU_Professional_Full_${Date.now()}.docx`;
        a.click();
    } catch (e) {
        alert("Lỗi xuất báo cáo: " + e.message);
    } finally {
        if (btn) { btn.innerHTML = oldHtml; btn.disabled = false; }
    }
}

// --- SPSS STATISTICS ---
async function runStatistics(type, cols) {
    const revision=datasetRevision;
    lastUsedCols=[...cols];
    const plotArea = document.getElementById('plotArea');
    plotArea.innerHTML = `<div class="p-5 text-center"><div class="spinner-border text-primary"></div><p class="mt-2 small">Đang chạy thuật toán thống kê...</p></div>`;

    try {
        let endpoint = `/api/analysis/${type}`;
        let body = { dataset_id: datasetId, cols: cols };
        if (type === 'regression') {
            body = { dataset_id: datasetId, target: cols[0], predictors: cols.slice(1) };
        }

        const res = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        const data = await res.json();
        if (data.error) throw new Error(data.error);

        if(revision!==datasetRevision)return;
        lastStatsType = type;
        lastStatsData = data;
        renderStatsResult(type, data);

        // Tự động kích hoạt AI phân tích cho các chỉ số thống kê
        if (document.getElementById('autoAnalyze')?.checked) {
            // Keep automatic suggestions in the assistant panel until the user opens it.
            
            let promptText = `Hãy phân tích kết quả ${type} cho tôi.`;
            if (type === 'chi2') promptText = `Hãy phân tích kết quả kiểm định Chi-Square giữa ${data.col1} và ${data.col2} với P-value = ${Number(data.p_value)<0.0001?'<0,0001':Number(data.p_value).toFixed(4)}.`;
            if (type === 'anova') promptText = `Hãy phân tích kết quả ANOVA cho biến ${data.value_col} theo nhóm ${data.group_col} với Sig = ${Number(data.p_value)<0.0001?'<0,0001':Number(data.p_value).toFixed(4)}.`;
            if (type === 'descriptive') promptText = `Hãy phân tích tóm tắt các chỉ số thống kê mô tả vừa thực hiện.`;
            if (type === 'reliability') promptText = `Hãy phân tích độ tin cậy Cronbach's Alpha = ${data.alpha} của các thang đo.`;
            
            sendPrompt(promptText);
        }
    } catch (e) {
        plotArea.innerHTML = `<div class="alert alert-danger m-3">${e.message}</div>`;
    }
}

function renderStatsResult(type, data) {
    const plotArea = document.getElementById('plotArea');
    let html = `<div class="stats-result p-4 w-100 overflow-auto animate__animated animate__fadeIn">`;

    if (type === 'reliability') {
        html += `<h5 class="fw-bold text-primary mb-3">KẾT QUẢ ĐỘ TIN CẬY (CRONBACH'S ALPHA)</h5>
        <div class="row mb-4"><div class="col-md-6"><div class="card p-3 border-0 bg-white shadow-sm">
            <div class="small text-muted">Hệ số Cronbach's Alpha:</div>
            <div class="display-5 fw-bold text-success">${data.alpha}</div>
            <div class="badge bg-success mt-2">Mức độ: ${data.status}</div>
        </div></div>
        <div class="col-md-6"><ul class="list-group list-group-flush small">
            <li class="list-group-item d-flex justify-content-between"><span>Số cột quan sát:</span><b>${data.item_count}</b></li>
            <li class="list-group-item d-flex justify-content-between"><span>Số mẫu (N):</span><b>${data.sample_size}</b></li>
        </ul></div></div>`;
        html += `<div class="table-responsive"><table class="table table-sm table-bordered"><thead><tr><th>Biến</th><th>Tương quan biến–tổng hiệu chỉnh</th><th>Alpha nếu bỏ biến</th><th>Gợi ý xem xét</th></tr></thead><tbody>${(data.item_diagnostics || []).map(row=>`<tr><td>${uiText(row.column)}</td><td>${row.corrected_item_total_correlation ?? 'Không xác định'}</td><td>${row.alpha_if_deleted ?? 'Không xác định'}</td><td>${row.review_item?'Cần xem lại nội dung biến':'—'}</td></tr>`).join('')}</tbody></table></div><p class="small text-muted">${uiText(data.interpretation_note)}</p>`;
    } else if (type === 'correlation') {
        html += `<h5 class="fw-bold text-primary mb-3">MA TRẬN TƯƠNG QUAN PEARSON</h5>
        <div class="table-responsive"><table class="table table-sm table-bordered small bg-white">
            <thead class="bg-light text-dark fw-bold"><tr><th>Cột</th>${data.columns.map(c => `<th class="text-center">${c.substring(0, 15)}</th>`).join('')}</tr></thead>
            <tbody>${data.matrix.map(row => `<tr><td class="fw-bold">${row.column}</td>${data.columns.map(c => `<td class="text-center ${row[c] >= 0.5 && row[c] < 1.0 ? 'bg-primary-subtle fw-bold text-primary' : ''}">${row[c]}</td>`).join('')}</tr>`).join('')}</tbody>
        </table></div>`;
    } else if (type === 'regression') {
        html += `<h5 class="fw-bold text-primary mb-3">TÓM TẮT MÔ HÌNH HỒI QUY</h5>
        <div class="row g-2 mb-3">
            <div class="col-6 col-md-3"><div class="p-2 border rounded bg-white small text-center">R-Squared: <b>${data.r_squared}</b></div></div>
            <div class="col-6 col-md-3"><div class="p-2 border rounded bg-white small text-center">Adj R-Squared: <b>${data.adj_r_squared}</b></div></div>
            <div class="col-6 col-md-3"><div class="p-2 border rounded bg-white small text-center">F-Sig: <b>${data.f_pvalue}</b></div></div>
        </div>
        <table class="table table-sm table-striped small bg-white">
            <thead class="bg-light text-dark fw-bold"><tr><th>Biến</th><th>Hệ số B</th><th>Std.Error</th><th>P-value</th><th>Sig</th></tr></thead>
            <tbody>${data.coefficients.map(c => `<tr><td class="fw-bold">${c.variable}</td><td>${c.coefficient}</td><td>${c.std_err}</td><td>${c.p_value}</td><td class="text-danger fw-bold">${c.sig}</td></tr>`).join('')}</tbody>
        </table>`;
    } else if (type === 'chi2') {
        html += `<h5 class="fw-bold text-primary mb-3">KIỂM ĐỊNH CHI-SQUARE: ${data.col1} & ${data.col2}</h5>
        <div class="row mb-3"><div class="col-md-4"><div class="card p-2 border-0 bg-white shadow-sm text-center">
            <div class="small text-muted">Chi-square val:</div><div class="h4 fw-bold">${data.chi2}</div>
        </div></div>
        <div class="col-md-4"><div class="card p-2 border-0 bg-white shadow-sm text-center">
            <div class="small text-muted">P-value (Sig):</div><div class="h4 fw-bold ${data.p_value < 0.05 ? 'text-danger' : ''}">${Number(data.p_value)<0.0001?'<0,0001':Number(data.p_value).toFixed(4)}</div>
        </div></div>
        <div class="col-md-4"><div class="card p-2 border-0 bg-white shadow-sm text-center">
            <div class="small text-muted">Kết luận:</div><div class="small fw-bold">${data.sig}</div>
        </div></div></div>
        <div class="table-responsive"><table class="table table-sm table-bordered small bg-white">
            <thead class="bg-light text-dark fw-bold"><tr><th>${data.col1}</th>${data.columns.map(c => `<th>${c}</th>`).join('')}</tr></thead>
            <tbody>${data.matrix.map(row => `<tr><td class="fw-bold">${row.row}</td>${data.columns.map(c => `<td>${row[c]}</td>`).join('')}</tr>`).join('')}</tbody>
        </table></div>`;
    } else if (type === 'anova') {
        html += `<h5 class="fw-bold text-primary mb-3">PHÂN TÍCH ANOVA: ${data.value_col} theo ${data.group_col}</h5>
        <div class="row mb-3"><div class="col-md-6"><div class="card p-2 border-0 bg-white shadow-sm text-center">
            <div class="small text-muted">F-statistic:</div><div class="h4 fw-bold">${data.f_statistic}</div>
        </div></div>
        <div class="col-md-6"><div class="card p-2 border-0 bg-white shadow-sm text-center">
            <div class="small text-muted">P-value (Sig):</div><div class="h4 fw-bold ${data.p_value < 0.05 ? 'text-danger' : ''}">${Number(data.p_value)<0.0001?'<0,0001':Number(data.p_value).toFixed(4)}</div>
        </div></div></div>
        <table class="table table-sm table-striped small bg-white">
            <thead class="bg-light text-dark fw-bold"><tr><th>Nhóm</th><th>N</th><th>Trung bình</th><th>Độ lệch chuẩn</th></tr></thead>
            <tbody>${data.group_stats.map(s => `<tr><td>${s.group}</td><td>${s.n}</td><td>${s.mean}</td><td>${s.std}</td></tr>`).join('')}</tbody>
        </table>`;
    } else if (type === 'descriptive') {
        html += `<h5 class="fw-bold text-primary mb-3">THỐNG KÊ MÔ TẢ CHI TIẾT</h5>
        <div class="table-responsive"><table class="table table-sm table-bordered small bg-white">
            <thead class="bg-light text-dark fw-bold"><tr><th>Biến</th><th>N</th><th>Mean</th><th>Median</th><th>Std.Dev</th><th>Min</th><th>Max</th><th>Skew</th><th>Kurt</th></tr></thead>
            <tbody>${data.stats.map(s => `<tr><td class="fw-bold">${s.column}</td><td>${s.n}</td><td>${s.mean}</td><td>${s.median}</td><td>${s.std}</td><td>${s.min}</td><td>${s.max}</td><td>${s.skewness}</td><td>${s.kurtosis}</td></tr>`).join('')}</tbody>
        </table></div>`;
    }

    if(data.warnings?.length)html += '<div class="alert alert-warning mt-3">'+data.warnings.map(note=>`<p class="mb-1">${uiText(note)}</p>`).join('')+'</div>';
    if(data.dropped_rows)html += `<p class="small text-muted">Đã loại ${data.dropped_rows} dòng thiếu dữ liệu; phân tích trên ${data.n} dòng.</p>`;
    html += `</div>`;
    plotArea.innerHTML = html;
}

// --- POWER BI CONNECT ---
async function connectPowerBI() {
    if (!datasetId) return alert("Chưa có file dữ liệu!");
    try {
        const res = await fetch('/api/powerbi/generate_info', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ dataset_id: datasetId })
        });
        const data = await res.json();

        const msg = `
            <b>KẾT NỐI POWER BI THÀNH CÔNG!</b><br><br>
            Sử dụng URL sau trong Power BI Desktop (Get Data from Web):<br>
            <div class="bg-light p-2 my-2 border rounded text-break small" id="pbiUrl">${data.url}</div>
            <button class="btn btn-sm btn-outline-primary mb-3" onclick="copyPbiUrl()">Copy URL</button><br>
            <b>Hướng dẫn:</b><br>
            ${data.instructions.map(i => `<div class="small">${i}</div>`).join('')}
        `;

        const plotArea = document.getElementById('plotArea');
        plotArea.innerHTML = `<div class="p-4">${msg}</div>`;
    } catch (e) { alert(e.message); }
}

function copyPbiUrl() {
    const url = document.getElementById('pbiUrl').innerText;
    navigator.clipboard.writeText(url).then(() => alert("Đã copy URL!"));
}
