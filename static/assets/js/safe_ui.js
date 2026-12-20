// Use text escaping inside generated HTML and JSON literals in inline handlers.
function uiText(value) {
    return String(value ?? '').replace(/[&<>"']/g, character => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[character]));
}
function uiArgument(value) { return uiText(JSON.stringify(value ?? '')); }
