(function () {
    'use strict';

    const editors = new WeakMap();
    const toolbar = [
        [{header: [2, 3, false]}, {font: []}, {size: ['small', false, 'large', 'huge']}],
        ['bold', 'italic', 'underline', 'strike'],
        [{color: []}, {background: []}],
        [{list: 'ordered'}, {list: 'bullet'}, {align: []}],
        ['blockquote', 'link', 'clean']
    ];
    const formats = ['header', 'font', 'size', 'bold', 'italic', 'underline', 'strike',
        'color', 'background', 'list', 'align', 'blockquote', 'link'];
    const toolNames = {bold: 'In đậm', italic: 'In nghiêng', underline: 'Gạch chân',
        strike: 'Gạch ngang', list: 'Danh sách', align: 'Căn lề', blockquote: 'Trích dẫn',
        link: 'Chèn liên kết', clean: 'Xóa định dạng', color: 'Màu chữ', background: 'Màu nền',
        header: 'Kiểu đoạn văn', font: 'Phông chữ', size: 'Cỡ chữ'};

    function loadSource(record) {
        if (record.value === record.source.value) return;
        const value = record.source.value || '';
        const html = /<\/?[a-z][^>]*>/i.test(value) ? value : value.replace(/\r?\n/g, '<br>');
        record.quill.setContents(record.quill.clipboard.convert(html), 'silent');
        record.value = record.source.value;
        record.error.textContent = '';
    }

    function mount(context = document) {
        if (!window.Quill) return;
        for (const source of context.querySelectorAll('textarea[data-rich-text]')) {
            const previous = editors.get(source);
            if (previous) {
                loadSource(previous);
                continue;
            }
            const container = document.createElement('div');
            container.className = 'rich-text-editor';
            const editor = document.createElement('div');
            container.append(editor);
            source.after(container);
            const quill = new Quill(editor, {theme: 'snow', formats,
                modules: {toolbar}, placeholder: source.placeholder || ''});
            const label = document.querySelector(`label[for="${source.id}"]`);
            quill.root.setAttribute('role', 'textbox');
            quill.root.setAttribute('aria-multiline', 'true');
            quill.root.setAttribute('aria-label', label?.textContent.trim() || 'Nội dung');
            quill.root.id = `${source.id}-editor`;
            if (label) label.addEventListener('click', () => quill.focus());
            for (const control of container.querySelectorAll('.ql-toolbar button, .ql-toolbar select')) {
                const command = Array.from(control.classList).find(name => name.startsWith('ql-'))?.slice(3);
                const name = toolNames[command];
                if (name) {
                    control.title = name;
                    control.setAttribute('aria-label', name);
                }
            }
            const error = document.createElement('div');
            error.className = 'rich-text-error';
            error.setAttribute('role', 'alert');
            container.append(error);
            const record = {source, quill, error, value: null, required: source.required};
            editors.set(source, record);
            loadSource(record);
            source.required = false;
            source.hidden = true;
            quill.on('text-change', () => {
                source.value = quill.getText().trim() ? quill.root.innerHTML : '';
                record.value = source.value;
                error.textContent = '';
                source.dispatchEvent(new Event('input', {bubbles: true}));
            });
        }
    }

    function validate(context) {
        for (const source of context.querySelectorAll('textarea[data-rich-text]')) {
            const record = editors.get(source);
            if (!record) continue;
            if (record.required && !record.quill.getText().trim()) {
                record.error.textContent = 'Vui lòng nhập nội dung.';
                record.quill.focus();
                return false;
            }
            if (source.maxLength < 0) continue;
            if (record.quill.getLength() - 1 > source.maxLength) {
                record.error.textContent = `Nội dung tối đa ${source.maxLength.toLocaleString('vi-VN')} ký tự.`;
                record.quill.focus();
                return false;
            }
        }
        return true;
    }

    window.RichText = {mount, validate};
    document.addEventListener('DOMContentLoaded', () => mount());
    document.addEventListener('show.bs.modal', event => mount(event.target));
    document.addEventListener('reset', event => {
        queueMicrotask(() => mount(event.target));
    });
    document.addEventListener('submit', event => {
        if (!validate(event.target)) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    }, true);
})();
