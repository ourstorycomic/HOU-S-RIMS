// static/assets/js/main.js

/**
 * Hàm hỗ trợ Đăng ký đề tài
 * Gọi API POST /api/topics/register
 * 
 * @param {Object} data - Dữ liệu đăng ký (name, description, batch_id, mentor_id, group_id)
 */
async function registerTopic(data) {
    try {
        const response = await fetch('/api/topics/register', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(data)
        });
        
        const result = await response.json();
        
        if (response.ok) {
            Swal.fire('Thành công', 'Đăng ký đề tài thành công.', 'success');
            return result;
        } else {
            Swal.fire('Lỗi', result.error, 'error');
        }
    } catch (error) {
        console.error('Lỗi khi đăng ký đề tài:', error);
        Swal.fire('Lỗi', 'Đã xảy ra lỗi hệ thống khi đăng ký.', 'error');
    }
}

/**
 * Hàm hỗ trợ Xét duyệt đề tài
 * Gọi API POST /api/topics/{id}/approve
 * 
 * @param {Number} topicId - ID của đề tài
 * @param {String} status - Trạng thái mới (ví dụ: 'approved' hoặc 'rejected')
 */
async function approveTopic(topicId, status) {
    try {
        const response = await fetch(`/api/topics/${topicId}/approve`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ status: status })
        });
        
        const result = await response.json();
        
        if (response.ok) {
            Swal.fire('Thành công', `Đã cập nhật trạng thái thành: ${status}`, 'success');
            return result;
        } else {
            Swal.fire('Lỗi', result.error, 'error');
        }
    } catch (error) {
        console.error('Lỗi khi xét duyệt:', error);
        Swal.fire('Lỗi', 'Đã xảy ra lỗi hệ thống khi xét duyệt.', 'error');
    }
}

// Portal feature modules own their event listeners; no hard-coded topic bindings.
