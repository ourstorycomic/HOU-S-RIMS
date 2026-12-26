// Use text escaping inside generated HTML and JSON literals in inline handlers.
function uiText(value) {
    return String(value ?? '').replace(/[&<>"']/g, character => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[character]));
}
function uiArgument(value) { return uiText(JSON.stringify(value ?? '')); }

// Render common assistant Markdown from escaped text; raw HTML is never accepted.
function uiMarkdown(value) {
    const inline = text => uiText(text).replace(/`([^`]+)`/g,'<code>$1</code>')
        .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/\*([^*\n]+)\*/g,'<em>$1</em>');
    const lines = String(value ?? '').replace(/\r\n?/g,'\n').split('\n');
    let html='', list='', code=null;
    const closeList=()=>{if(list){html+=`</${list}>`;list='';}};
    const cells=line=>line.trim().replace(/^\||\|$/g,'').split('|').map(cell=>cell.trim());
    for(let i=0;i<lines.length;i++){
        const line=lines[i];
        if(/^\s*```/.test(line)){
            closeList();if(code!==null){html+='<pre><code>'+uiText(code.join('\n'))+'</code></pre>';code=null;}else code=[];
            continue;
        }
        if(code!==null){code.push(line);continue;}
        if(line.includes('|') && i+1<lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[i+1])){
            closeList();const headings=cells(line);i++;
            html+='<div class="table-responsive"><table class="table table-sm table-bordered"><thead><tr>'+headings.map(c=>'<th>'+inline(c)+'</th>').join('')+'</tr></thead><tbody>';
            while(i+1<lines.length && lines[i+1].includes('|') && lines[i+1].trim()){
                html+='<tr>'+cells(lines[++i]).map(c=>'<td>'+inline(c)+'</td>').join('')+'</tr>';
            }
            html+='</tbody></table></div>';continue;
        }
        const item=line.match(/^\s*(?:([-*+])|\d+[.)])\s+(.+)/);
        if(item){const kind=item[1]?'ul':'ol';if(list!==kind){closeList();list=kind;html+=`<${kind}>`;}html+='<li>'+inline(item[2])+'</li>';continue;}
        closeList();
        const heading=line.match(/^(#{1,6})\s+(.+)/);
        if(heading){const n=Math.min(6,heading[1].length+2);html+=`<h${n}>${inline(heading[2])}</h${n}>`;}
        else if(/^\s*---+\s*$/.test(line))html+='<hr>';
        else if(line.trim())html+='<p>'+inline(line)+'</p>';
    }
    closeList();if(code!==null)html+='<pre><code>'+uiText(code.join('\n'))+'</code></pre>';
    return html;
}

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
