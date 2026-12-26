const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../static/assets/js/chat.js'), 'utf8');
const payloads = [];
let checks = 0;

function setup(type = 'group') {
    const requests = [], alerts = [], revoked = [], nodes = new Map();
    const input = { value: 'Xin chào & hẹn gặp <b>nhóm</b>', dataset: {}, addEventListener() {} };
    const preview = { classList: { add() {}, remove() {} } };
    const container = { innerHTML: '', scrollHeight: 100, children: [], querySelector() { return null; }, appendChild(node) { this.children.push(node); } };
    nodes.set('chat-input-field', input);
    nodes.set('chat-upload-preview', preview);
    nodes.set('chat-messages-container', container);
    const context = {
        document: {
            getElementById: id => nodes.get(id) || null,
            querySelector: () => null, querySelectorAll: () => [], addEventListener() {},
            createElement: () => ({ innerHTML: '', querySelector: () => null, remove() { this.removed = true; } })
        },
        window: { addEventListener() {} }, console: { error() {} },
        uiText: value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),
        // Network tests use escaped fixture text; real DOM sanitizing/layout is covered in Chrome.
        uiRichText: value => value,
        setInterval() {}, clearInterval() {}, setTimeout() {},
        Swal: { fire: (...args) => alerts.push(args) },
        URL: { createObjectURL: () => 'blob:qa-image', revokeObjectURL: value => revoked.push(value) },
        FormData: class { append(name, value) { this[name] = value; } },
        fetch: async (url, options) => {
            requests.push({ url, options });
            if (url.endsWith('/upload')) return { ok: true, json: async () => ({ file_url: '/static/uploads/chat/1_qa.png', file_name: 'qa.png' }) };
            return { ok: true, json: async () => ({}) };
        }
    };
    vm.createContext(context);
    vm.runInContext(source, context);
    vm.runInContext(`activeChatId = ${type === 'group' ? 1 : 2}; activeChatType = '${type}';`, context);
    context.getCurrentUserId = () => 1;
    context.fetchChatMessages = async () => {};
    context.fetchPrivateConversations = async () => {};
    return { context, input, requests, alerts, revoked, container };
}

async function main() {
    for (const type of ['group', 'private']) {
        const state = setup(type);
        await state.context.sendChatMessage();
        assert.equal(state.requests.length, 1, `${type}: sending must reach the API`);
        const request = state.requests[0];
        assert.equal(request.url, type === 'group' ? '/api/chat/1/messages' : '/api/chat/private/2/messages');
        const payload = JSON.parse(request.options.body);
        assert.equal(payload.content, 'Xin chào &amp; hẹn gặp &lt;b&gt;nhóm&lt;/b&gt;');
        assert.equal(payload.message_type, 'text');
        assert.equal(state.input.value, '');
        assert.equal(state.alerts.length, 0);
        assert(state.container.children[0].innerHTML.includes('&lt;b&gt;'));
        payloads.push({ url: request.url, payload });
        checks++;
    }

    for (const failure of ['network', 'rejected', 'non-json']) {
        const state = setup();
        const draft = state.input.value;
        state.context.fetch = async () => {
            if (failure === 'network') throw new Error('Connection lost');
            return { ok: false, json: async () => { if (failure === 'non-json') throw new Error('Not JSON'); return { error: 'Không có quyền gửi tin.' }; } };
        };
        await state.context.sendChatMessage();
        assert.equal(state.input.value, draft, `${failure}: failed send must preserve the draft`);
        assert.equal(state.alerts.length, 1, `${failure}: show a useful error`);
        assert(state.container.children[0].removed);
        state.context.fetch = async (url, options) => { state.requests.push({ url, options }); return { ok: true }; };
        await state.context.sendChatMessage();
        assert.equal(state.requests.length, 1, 'Retry must work after a failure');
        assert.equal(state.input.value, '');
        checks++;
    }

    for (const failure of [false, true]) {
        const state = setup('private');
        const file = { name: 'qa.png' };
        state.context.qaFile = file;
        vm.runInContext('pendingUploadFile = qaFile;', state.context);
        const originalFetch = state.context.fetch;
        state.context.fetch = async (url, options) => {
            const result = await originalFetch(url, options);
            if (failure && url.endsWith('/upload')) throw new Error('Upload disconnected');
            return result;
        };
        await state.context.sendChatMessage();
        assert.equal(state.requests[0].url, '/api/chat/private/2/upload');
        assert.equal(vm.runInContext('pendingUploadFile', state.context), failure ? file : null);
        assert.equal(state.input.value.length > 0, failure);
        assert.deepEqual(state.revoked, ['blob:qa-image']);
        assert.equal(state.alerts.length, failure ? 1 : 0);
        if (!failure) {
            const payload = JSON.parse(state.requests[1].options.body);
            assert.equal(payload.message_type, 'image');
            payloads.push({ url: state.requests[1].url, payload });
        }
        checks++;
    }

    const pending = setup();
    let finish;
    pending.context.fetch = (url, options) => {
        pending.requests.push({ url, options });
        return new Promise(resolve => { finish = () => resolve({ ok: true }); });
    };
    const sending = pending.context.sendChatMessage();
    await pending.context.sendChatMessage();
    assert.equal(pending.requests.length, 1, 'Double-click must not send duplicates');
    pending.input.value = 'Tin nhắn tiếp theo';
    finish(); await sending;
    assert.equal(pending.input.value, 'Tin nhắn tiếp theo', 'Acknowledgement must preserve new edits');
    checks++;

    const switched = setup();
    switched.context.qaFile = { name: 'qa.png' };
    vm.runInContext('pendingUploadFile = qaFile;', switched.context);
    const originalFetch = switched.context.fetch;
    switched.context.fetch = async (url, options) => {
        const response = await originalFetch(url, options);
        if (url.endsWith('/upload')) vm.runInContext("activeChatId = 2; activeChatType = 'private';", switched.context);
        return response;
    };
    await switched.context.sendChatMessage();
    assert.equal(switched.requests[1].url, '/api/chat/1/messages', 'An in-flight upload must keep its original recipient');
    checks++;

    const empty = setup(); empty.input.value = '   ';
    await empty.context.sendChatMessage(); assert.equal(empty.requests.length, 0); checks++;
    process.stdout.write(JSON.stringify({ checks, payloads }));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
