const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../static/assets/js/profile_evidence.js'), 'utf8');

async function check(owns) {
    const nodes = [], shown = [];
    class Element {
        constructor(attrs = {}, parent = null) {
            this.attrs = attrs; this.children = []; this.parentElement = null; this.listeners = {};
            this.value = ''; this.files = []; this.innerHTML = ''; this.textContent = '';
            this.dataset = Object.fromEntries(Object.entries(attrs).filter(([key]) => key.startsWith('data-')).map(([key, value]) => [key.slice(5).replace(/-([a-z])/g, (_, letter) => letter.toUpperCase()), value]));
            const classes = new Set((attrs.class || '').split(' '));
            this.classList = { add: value => classes.add(value), contains: value => classes.has(value), toggle: (value, on) => on ? classes.add(value) : classes.delete(value) };
            nodes.push(this); if (parent) parent.append(this);
        }
        append(node) {
            if (node.parentElement) node.parentElement.children = node.parentElement.children.filter(child => child !== node);
            node.parentElement = this; this.children.push(node);
        }
        querySelector(selector) {
            return nodes.find(node => {
                let ancestor = node.parentElement;
                while (ancestor && ancestor !== this) ancestor = ancestor.parentElement;
                if (!ancestor) return false;
                if (selector === 'input') return node.attrs.tag === 'input';
                if (selector.startsWith('#')) return node.attrs.id === selector.slice(1);
                if (selector.startsWith('.')) return node.classList.contains(selector.slice(1));
                const match = selector.match(/^\[([^=\]]+)(?:=([^\]]+))?\]$/);
                return match && Object.hasOwn(node.attrs, match[1]) && (!match[2] || node.attrs[match[1]] === match[2]);
            }) || null;
        }
        querySelectorAll(selector) {
            const found = this.querySelector(selector);
            return found ? [found] : [];
        }
        get firstElementChild() { return this.children[0] || null; }
        setAttribute(name, value) { this.attrs[name] = value; }
        replaceChildren(...children) { this.children.forEach(node => { node.parentElement = null; }); this.children = []; children.filter(Boolean).forEach(node => this.append(node)); }
        addEventListener(name, handler) { (this.listeners[name] ??= []).push(handler); }
        async emit(name, event) { for (const handler of this.listeners[name] || []) await handler(event); }
        hasAttribute(name) { return Object.hasOwn(this.attrs, name); }
        closest() { return this; }
        reset() { Object.values(this.elements).forEach(input => { input.value = ''; }); }
    }
    const body = new Element(), root = new Element({ 'data-profile-owner': '1', 'data-profile-own': owns ? '1' : '0' }, body);
    new Element({ class: 'profile-feedback' }, root);
    const items = new Element({ 'data-portfolio-items': '' }, root);
    const detail = new Element({ id: 'portfolioEvidenceDetail' }, root);
    const evidenceBody = new Element({ 'data-evidence-body': '' }, detail);
    let editor, basicDialog, form, basic;
    if (owns) {
        editor = new Element({ id: 'portfolioEditor' }, root);
        new Element({ id: 'portfolioEditorTitle' }, editor);
        form = new Element({ 'data-portfolio-form': '' }, editor);
        form.elements = Object.fromEntries(['kind', 'item_id', 'files', 'issuer', 'reference_code'].map(name => [name, new Element({ name }, form)]));
        for (const key of ['data-evidence-previews', 'data-claim-fields', 'data-portfolio-delete', 'data-existing-proof',
            'data-evidence-selection', 'data-confirm-delete', 'data-evidence-source', 'data-evidence-summary',
            'data-evidence-metadata', 'data-transcript-upload-label', 'data-source-add', 'data-delete-confirm',
            'data-delete-cancel', 'data-choose-file']) new Element({ [key]: '' }, form);
        new Element({ type: 'submit' }, form);
        const links = new Element({ 'data-source-links': '' }, form);
        const row = new Element({ 'data-source-row': '' }, links);
        new Element({ tag: 'input' }, row);
        new Element({ 'data-source-remove': '' }, row);
        new Element({ class: 'profile-form-error' }, form);
        basicDialog = new Element({ id: 'portfolioBasic' }, root);
        basic = new Element({ 'data-profile-basic-form': '' }, basicDialog);
        basic.elements = { avatar: new Element({ name: 'avatar' }, basic) };
        for (const key of ['data-avatar-preview', 'data-avatar-current', 'data-clear-avatar', 'data-choose-file']) new Element({ [key]: '' }, basic);
        new Element({ class: 'profile-form-error' }, basic);
    }
    const instances = new Map();
    const bootstrap = { Modal: { getOrCreateInstance(dialog) {
        assert(dialog, 'A moved dialog was looked up inside its old container');
        if (!instances.has(dialog)) instances.set(dialog, { show() { assert.equal(dialog.parentElement, body); shown.push(dialog.attrs.id); }, hide() {} });
        return instances.get(dialog);
    }, getInstance(dialog) { return instances.get(dialog); } } };
    const context = {
        window: {}, document: { body, querySelector: selector => body.querySelector(selector),
            getElementById: id => body.querySelector('#' + id) }, bootstrap, URL, console,
        fetch: async () => ({ ok: true, json: async () => ({ items: [{ id: 17, kind: 'achievement', item_id: 1, claim: { name: 'QA certificate' }, status: 'verified', is_current: true, files: [], history: [] }] }) })
    };
    vm.createContext(context); vm.runInContext(source, context);
    for (const dialog of [editor, basicDialog, detail].filter(Boolean)) {
        assert.equal(dialog.parentElement, body);
    }
    async function click(attrs) {
        const button = new Element(attrs, root);
        await root.emit('click', { target: button });
    }
    if (owns) {
        assert.equal(root.querySelector('#portfolioBasic'), null);
        await click({ 'data-profile-basic': '' });
        assert.equal(shown.at(-1), 'portfolioBasic');
        for (const kind of ['skill', 'achievement', 'experience', 'transcript']) {
            await click({ 'data-profile-add': kind });
            assert.equal(shown.at(-1), 'portfolioEditor');
            assert.equal(form.elements.kind.value, kind);
        }
        assert.equal(form.listeners.submit.length, 1);
        assert.equal(basic.listeners.submit.length, 1);
        assert.equal(items.parentElement, root);
    }
    await click({ 'data-evidence-detail': '17' });
    assert.equal(shown.at(-1), 'portfolioEvidenceDetail');
    assert(evidenceBody.innerHTML.includes('QA certificate'));
}

Promise.resolve().then(() => check(true)).then(() => check(false)).then(() => process.stdout.write(JSON.stringify({ passed: true }))).catch(error => { console.error(error); process.exitCode = 1; });
