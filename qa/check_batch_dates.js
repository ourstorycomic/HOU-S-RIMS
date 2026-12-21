// Execute the real form handlers without a network or a browser session.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../static/assets/js/app.js'), 'utf8');
const start = source.indexOf('function batchToday(');
const end = source.indexOf('\nasync function deleteBatch(', start);
assert(start >= 0 && end > start, 'Batch form handlers were not found');
const handlers = source.slice(start, end);

const cases = [
    { name: 'create: impossible end date', mode: 'create', end: '', badEnd: true, blocked: /không hợp lệ/ },
    { name: 'create: missing start', mode: 'create', start: '', blocked: /ngày bắt đầu/ },
    { name: 'create: missing end', mode: 'create', end: '', blocked: /ngày kết thúc/ },
    { name: 'create: reversed interval', mode: 'create', start: '2028-03-01', end: '2028-02-29', rangeUnderflow: true, blocked: /không thể sau/ },
    { name: 'create: past start blocked with a specific reason', mode: 'create', start: '2026-12-04', end: '2027-05-04', blocked: /Ngày bắt đầu.*hôm nay/ },
    { name: 'create: today accepted', mode: 'create', start: '2026-12-21', end: '2027-05-04', expected: '2027-05-04' },
    { name: 'create: leap day accepted', mode: 'create', end: '2028-02-29', deadline: '', expected: '2028-02-29' },
    { name: 'create: stale hidden deadline', mode: 'create', deadline: '2026-09-02', expected: '2028-08-02' },
    { name: 'edit: old deadline before new start', mode: 'edit', deadline: '2026-09-02', expected: '2028-08-02' },
    { name: 'edit: old deadline after new end', mode: 'edit', deadline: '2028-09-01', expected: '2028-08-02' },
    { name: 'edit: custom deadline preserved', mode: 'edit', deadline: '2028-01-15', expected: '2028-01-15' },
    { name: 'edit: missing end cannot reuse old date', mode: 'edit', end: '', blocked: /ngày kết thúc/ },
    { name: 'edit: impossible end date', mode: 'edit', end: '', badEnd: true, blocked: /không hợp lệ/ },
    { name: 'edit: same-day interval accepted', mode: 'edit', start: '2028-02-29', end: '2028-02-29', deadline: '', expected: '2028-02-29' },
    { name: 'edit: existing past start remains editable', mode: 'edit', start: '2026-12-04', end: '2027-05-04', expected: '2027-05-04' }
];

class FixedDate extends Date {
    constructor(...args) { super(...(args.length ? args : [2026, 11, 21, 12])); }
}

function checkDateTyping() {
    const ready = [];
    function field(value) {
        return {
            value, listeners: {},
            setAttribute(name, value) { this[name] = value; },
            removeAttribute(name) { delete this[name]; },
            addEventListener(name, handler) { (this.listeners[name] ??= []).push(handler); },
            change(value) {
                this.value = value;
                for (const handler of this.listeners.change ?? []) handler.call(this);
            }
        };
    }
    const fields = {
        createBatchStart: field('2026-12-21'),
        createBatchEnd: field('2027-12-08'),
        createBatchSubmitDeadline: field('2027-12-08')
    };
    const context = {
        Date: FixedDate, console, FormData,
        window: { addEventListener() {} },
        document: {
            getElementById: id => fields[id] ?? null,
            querySelector: () => null, querySelectorAll: () => [],
            addEventListener(name, handler) { if (name === 'DOMContentLoaded') ready.push(handler); }
        },
        setInterval() {}, clearInterval() {}, setTimeout() {},
        fetch: async () => ({ ok: false })
    };
    vm.createContext(context);
    vm.runInContext(source, context);
    for (const handler of ready) handler();
    assert.equal(fields.createBatchStart.min, '2026-12-21', 'New batches must start today or later');
    fields.createBatchStart.change('2026-12-04');
    assert.equal(fields.createBatchEnd.min, '2026-12-21', 'A past start must not remove the current-date minimum');
    assert.equal(fields.createBatchEnd.value, '2027-12-08', 'Choosing an earlier start changed the end date');
    fields.createBatchStart.change('2026-12-21');
    for (const year of ['0002', '0020', '0202', '2027']) {
        fields.createBatchEnd.change(`${year}-12-08`);
        assert.equal(fields.createBatchStart.value, '2026-12-21', 'Typing the end year changed the start date');
        assert.equal(fields.createBatchSubmitDeadline.value, '2027-12-08', 'Partial years changed the stored deadline');
    }
    for (const year of ['0002', '0020', '0202', '2028']) {
        fields.createBatchStart.change(`${year}-12-21`);
        assert.equal(fields.createBatchEnd.value, '2027-12-08', 'Typing the start year changed the end date');
    }
    return 3;
}

async function run() {
    const typingChecks = checkDateTyping();
    const payloads = [];
    for (const scenario of cases) {
        const fields = {};
        const calls = [];
        const alerts = [];
        const focused = [];
        const prefix = `${scenario.mode}Batch`;
        const values = {
            Id: '90', Name: 'QA NCKH 2027', Year: '2027-2028', Type: 'NCKH',
            Status: 'active', Start: scenario.start ?? '2027-08-02',
            End: scenario.end ?? '2028-08-02', SubmitDeadline: scenario.deadline ?? '',
            Desc: 'Synthetic batch date regression', Doc: ''
        };
        for (const [suffix, value] of Object.entries(values)) {
            const badInput = suffix === 'End' && Boolean(scenario.badEnd);
            const rangeUnderflow = suffix === 'End' && Boolean(scenario.rangeUnderflow);
            fields[prefix + suffix] = {
                value, files: [], validity: { badInput, rangeUnderflow },
                checkValidity: () => !badInput && !rangeUnderflow,
                focus: () => focused.push(suffix)
            };
        }
        const context = {
            Date: FixedDate, FormData, console,
            document: { getElementById: id => fields[id] ?? null },
            window: { location: { hash: '' } },
            location: { reload() {} }, sessionStorage: { setItem() {} },
            Swal: { async fire(...args) { alerts.push(args); } },
            async fetch(url, options) {
                calls.push({ url, options });
                return { ok: true, async json() { return {}; } };
            }
        };
        vm.createContext(context);
        vm.runInContext(handlers, context);
        await vm.runInContext(scenario.mode === 'create' ? 'submitCreateBatch()' : 'submitEditBatch()', context);
        const request = calls.find(call => call.url.startsWith('/api/batches'));
        if (scenario.blocked) {
            assert.equal(calls.length, 0, `${scenario.name}: invalid data reached the network`);
            assert.match(alerts[0]?.join(' ') ?? '', scenario.blocked, scenario.name);
            assert(focused.length, `${scenario.name}: invalid field was not focused`);
        } else {
            assert(request, `${scenario.name}: no batch request was sent`);
            const data = Object.fromEntries(request.options.body.entries());
            assert.equal(data.submission_deadline, scenario.expected, scenario.name);
            assert.equal(data.start_date, values.Start, scenario.name);
            assert.equal(data.end_date, values.End, scenario.name);
            assert.equal(request.options.method, scenario.mode === 'create' ? 'POST' : 'PUT');
            payloads.push({ name: scenario.name, method: request.options.method, url: request.url, data });
        }
    }
    process.stdout.write(JSON.stringify({ passed: cases.length + typingChecks, payloads }));
}

run().catch(error => { console.error(error); process.exitCode = 1; });
