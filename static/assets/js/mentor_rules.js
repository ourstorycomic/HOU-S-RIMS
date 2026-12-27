// The server decides research compatibility. A mismatch is a warning, not a ban.
window.fetchMentorRequest = async function (url, options) {
    const response = await fetch(url, options);
    if (response.status !== 409) return response;
    const warning = await response.clone().json().catch(() => ({}));
    if (warning.code !== 'MENTOR_RESEARCH_MISMATCH') return response;
    const confirmed = await Swal.fire({title: 'Khác hướng nghiên cứu', text: warning.error,
        icon: 'warning', showCancelButton: true, focusCancel: true,
        confirmButtonText: 'Đồng ý, tiếp tục', cancelButtonText: 'Chọn lại'});
    if (!confirmed.isConfirmed) return null;
    return fetch(url, {...options, body: JSON.stringify({...JSON.parse(options.body), confirm_research_mismatch: true})});
};
