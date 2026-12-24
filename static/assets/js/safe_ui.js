// Use text escaping inside generated HTML and JSON literals in inline handlers.
function uiText(value) {
    return String(value ?? '').replace(/[&<>"']/g, character => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[character]));
}
function uiArgument(value) { return uiText(JSON.stringify(value ?? '')); }

function uiReportColors(color, background) {
    function luminance(value) {
        if (!value) return null;
        const probe = document.createElement('span'); probe.style.color = value;
        const normalized = probe.style.color;
        let channels = normalized.match(/^rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)/i)?.slice(1,4).map(Number);
        if (!channels) channels = {black:[0,0,0],white:[255,255,255]}[normalized];
        if (!channels) return null;
        channels = channels.map(value => {value /= 255; return value <= .04045 ? value/12.92 : ((value+.055)/1.055)**2.4;});
        return channels.reduce((sum,value,index)=>sum+value*[.2126,.7152,.0722][index],0);
    }
    let bg=luminance(background), fg=luminance(color);
    if (bg !== null && bg < .18) { background=''; bg=1; }
    bg ??= 1;
    if (fg !== null && (Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05)<3) color='';
    return {color,background};
}

function uiAttachmentName(value, fallback='Tài liệu') {
    const raw=String(value??'').replace(/\\/g,'/').split('/').pop().trim();
    const name=raw.replace(/^(?:(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})[_\s-]+)+/i,'');
    const suffix=name.match(/\.[a-z0-9]{1,8}$/i)?.[0].toLowerCase() || '';
    return name!==raw || name.length>86 || !name ? fallback+suffix : name;
}

// Inert report formatting for previews, guidance and historical snapshots.
function uiRichText(value) {
    const text = String(value ?? '');
    if (!/<\/?[a-z][^>]*>/i.test(text)) return uiText(text).replace(/\n/g, '<br>');
    const source = document.createElement('template'); source.innerHTML = text;
    const allowed = new Set('p br strong b em i u s ul ol li blockquote pre code div span h1 h2 h3 h4 h5 h6 table thead tbody tr th td a small hr font'.split(' '));
    const dropped = new Set('script style iframe object embed svg math template'.split(' '));
    const output = document.createElement('div');
    function copy(node, parent) {
        if (node.nodeType === Node.TEXT_NODE) { parent.append(document.createTextNode(node.textContent)); return; }
        if (node.nodeType !== Node.ELEMENT_NODE) return;
        const tag = node.localName.toLowerCase();
        if (dropped.has(tag)) return;
        if (!allowed.has(tag)) { node.childNodes.forEach(child => copy(child, parent)); return; }
        const element = document.createElement(tag);
        const colors = uiReportColors(node.style.color, node.style.backgroundColor);
        const classes = [...node.classList].filter(name => /^ql-(?:align-(?:center|right|justify)|direction-rtl|indent-[1-8]|size-(?:small|large|huge)|font-(?:serif|monospace)|syntax)$/.test(name));
        if (classes.length) element.className = classes.join(' ');
        for (const key of ['color', 'background-color', 'font-family', 'font-size', 'text-align', 'font-weight', 'font-style', 'text-decoration']) {
            const raw = node.style.getPropertyValue(key).trim();
            if ((key==='color' && !colors.color) || (key==='background-color' && !colors.background)) continue;
            let valid = false;
            if (key === 'color' || key === 'background-color') valid = /^(?:#[0-9a-f]{3,8}|rgba?\([\d\s.,%]+\)|[a-z]{1,25})$/i.test(raw);
            if (key === 'font-family') valid = /^[\w\s,'"-]+$/.test(raw);
            if (key === 'font-size') valid = /^\d{1,3}(?:\.\d{1,2})?(?:px|pt|em|rem|%)$/.test(raw);
            if (key === 'text-align') valid = /^(?:left|right|center|justify)$/.test(raw);
            if (key === 'font-weight') valid = /^(?:normal|bold|[4-9]00)$/.test(raw);
            if (key === 'font-style') valid = /^(?:normal|italic)$/.test(raw);
            if (key === 'text-decoration') valid = /^(?:none|underline|line-through|underline line-through)$/.test(raw);
            if (valid) element.style.setProperty(key, raw);
        }
        if (tag === 'a') {
            const href = (node.getAttribute('href') || '').replace(/[\x00-\x20]/g, '');
            if (!href.includes('\\') && /^(?:https?:|mailto:|\/(?!\/)|#)/i.test(href)) element.setAttribute('href', href);
            element.setAttribute('rel', 'noopener noreferrer');
        }
        node.childNodes.forEach(child => copy(child, element)); parent.append(element);
    }
    source.content.childNodes.forEach(node => copy(node, output));
    return output.innerHTML;
}
