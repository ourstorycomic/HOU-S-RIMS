// Execute the real form handlers without a network or a browser session.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const guidanceSource = fs.readFileSync(path.join(__dirname, '../static/assets/js/batch_guidance.js'), 'utf8');
function loadGuidance(context) { vm.runInContext(guidanceSource, context); context.BatchGuidance=context.window.BatchGuidance; }
const source = fs.readFileSync(path.join(__dirname, '../static/assets/js/app.js'), 'utf8');
const start = source.indexOf('function batchToday(');
const end = source.indexOf('\nasync function deleteBatch(', start);
assert(start >= 0 && end > start, 'Batch form handlers were not found');
const handlers = source.slice(start, end);

const cases = [
    { name: 'create: impossible end date', mode: 'create', end: '', badEnd: true, blocked: /không hợp lệ/ },
    { name: 'create: missing start', mode: 'create', start: '', blocked: /ngày bắt đầu/ },
    { name: 'create: missing end', mode: 'create', end: '', blocked: /ngày kết thúc/ },
    { name: 'create: reversed interval', mode: 'create', start: '2028-03-01', end: '2028-02-29', rangeUnderflow: true, blocked: /phải sau/ },
    { name: 'create: same-day interval blocked', mode: 'create', start: '2028-02-29', end: '2028-02-29', blocked: /phải sau/ },
    { name: 'create: past start blocked with a specific reason', mode: 'create', start: '2026-12-04', end: '2027-05-04', blocked: /Ngày bắt đầu.*hôm nay/ },
    { name: 'create: today accepted', mode: 'create', start: '2026-12-21', end: '2027-05-04', expected: '2027-05-04' },
    { name: 'create: leap day accepted', mode: 'create', end: '2028-02-29', deadline: '', expected: '2028-02-29' },
    { name: 'create: stale hidden deadline', mode: 'create', deadline: '2026-09-02', expected: '2028-08-02' },
    { name: 'edit: old deadline before new start', mode: 'edit', deadline: '2026-09-02', expected: '2028-08-02' },
    { name: 'edit: old deadline after new end', mode: 'edit', deadline: '2028-09-01', expected: '2028-08-02' },
    { name: 'edit: custom deadline preserved', mode: 'edit', deadline: '2028-01-15', expected: '2028-01-15' },
    { name: 'edit: missing end cannot reuse old date', mode: 'edit', end: '', blocked: /ngày kết thúc/ },
    { name: 'edit: impossible end date', mode: 'edit', end: '', badEnd: true, blocked: /không hợp lệ/ },
    { name: 'edit: same-day interval blocked', mode: 'edit', start: '2028-02-29', end: '2028-02-29', deadline: '', blocked: /phải sau/ },
    { name: 'edit: existing past start remains editable', mode: 'edit', start: '2026-12-04', end: '2027-05-04', expected: '2027-05-04' }
];

class FixedDate extends Date {
    constructor(...args) { super(...(args.length ? args : [2026, 11, 21, 12])); }
}

function makeField(value) {
    return {
        value, files: [], dataset: {}, validity: { badInput: false }, listeners: {},
        classList: { toggle() {} },
        setCustomValidity(message) { this.validationMessage = message; this.validity.customError = Boolean(message); },
        reportValidity() { return !this.validationMessage; },
        setAttribute(name, value) { this[name] = value; },
        removeAttribute(name) { delete this[name]; },
        focus() {}, querySelectorAll() { return []; }, querySelector() { return null; },
        addEventListener(name, handler) { (this.listeners[name] ??= []).push(handler); },
        emit(name) { for (const handler of this.listeners[name] ?? []) handler.call(this); },
        dispatchEvent(event) { this.emit(event.type); return true; },
        change(value) { this.value = value; this.emit('change'); },
        input(value) { this.value = value; this.emit('input'); }
    };
}

function loadApp(fields) {
    const ready = [];
    const calls = [];
    const context = {
        Date: FixedDate, Event, console, FormData,
        window: { addEventListener() {}, location: { hash: '' }, LiveUpdates: { afterMutation() {} } },
        location: { reload() {} }, sessionStorage: { setItem() {} },
        Swal: { async fire() {} },
        document: {
            getElementById: id => fields[id] ?? null,
            querySelector: () => null, querySelectorAll: () => [],
            addEventListener(name, handler) { if (name === 'DOMContentLoaded') ready.push(handler); }
        },
        setInterval() {}, clearInterval() {}, setTimeout() {},
        async fetch(url, options) {
            const isBatch = url.startsWith('/api/batches');
            if (isBatch) calls.push({ url, options });
            return { ok: isBatch, async json() { return {}; }, async text() { return "{}"; } };
        }
    };
    vm.createContext(context);
    vm.runInContext(source, context);
    loadGuidance(context);
    for (const handler of ready) handler();
    return { context, calls };
}

function checkDateTyping() {
    const fields = {
        createBatchStart: makeField('2026-12-21'),
        createBatchEnd: makeField('2027-12-08'),
        createBatchSubmitDeadline: makeField('2027-12-08')
    };
    loadApp(fields);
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

async function checkAcademicYearSync() {
    const checks = [];
    const payloads = [];
    const form = (mode, year = '2027-2028') => Object.fromEntries(Object.entries({
        Id: '90', Name: 'QA year synchronization', Year: year, Type: 'NCKH', Status: 'active',
        Start: '', End: '', SubmitDeadline: '', Desc: 'Synthetic year synchronization', Doc: ''
    }).map(([suffix, value]) => [`${mode}Batch${suffix}`, makeField(value)]));
    for (const mode of ['create', 'edit']) {
        const fields = form(mode);
        const { context, calls } = loadApp(fields);
        const year = fields[`${mode}BatchYear`];
        const start = fields[`${mode}BatchStart`];
        const end = fields[`${mode}BatchEnd`];
        if (mode === 'edit') year.input('2027-2028');
        assert.equal(start.value, '2027-09-01');
        assert.equal(end.value, '2028-08-31');
        checks.push(`${mode}: complete academic year fills empty dates`);
        for (const past of ['2024-2025', '2025-2026']) {
            year.input(past);
            assert.match(year.validationMessage, /năm hiện tại \(2026\)/);
            assert.equal(start.value, '2027-09-01');
            assert.equal(end.value, '2028-08-31');
            await vm.runInContext(mode === 'create' ? 'submitCreateBatch()' : 'submitEditBatch()', context);
            assert.equal(calls.length, 0, 'A past academic year reached the API');
        }
        year.input('2027-2028');
        assert.equal(year.validationMessage, '');
        checks.push(`${mode}: past academic years are rejected without changing dates`);

        start.value = '2027-03-05';
        end.value = '2028-02-29';
        year.input(' 2030-2031 ');
        assert.equal(year.value, '2030-2031');
        assert.equal(start.value, '2030-03-05');
        assert.equal(end.value, '2031-02-28');
        checks.push(`${mode}: month and day preserved with leap day adjustment`);
        for (const partial of ['2032-', '2032-2', '2032-2034']) {
            year.input(partial);
            assert.equal(start.value, '2030-03-05');
            assert.equal(end.value, '2031-02-28');
        }
        checks.push(`${mode}: incomplete or nonconsecutive academic years ignored`);

        start.change('2032-04-06');
        assert.equal(year.value, '2032-2033');
        assert.equal(end.value, '2033-02-28');
        checks.push(`${mode}: changing start year updates academic year and end year`);
        end.change('2035-05-04');
        assert.equal(year.value, '2034-2035');
        assert.equal(start.value, '2034-04-06');
        checks.push(`${mode}: changing end year updates academic year and start year`);
        for (const partial of ['0002', '0020', '0203']) {
            start.change(`${partial}-04-06`);
            assert.equal(year.value, '2034-2035');
            assert.equal(end.value, '2035-05-04');
        }
        start.change('2034-04-06');
        checks.push(`${mode}: partial start years do not propagate`);
        for (const partial of ['0002', '0020', '0203']) {
            end.change(`${partial}-05-04`);
            assert.equal(year.value, '2034-2035');
            assert.equal(start.value, '2034-04-06');
        }
        end.change('2036-05-04');
        assert.equal(year.value, '2035-2036');
        assert.equal(start.value, '2035-04-06');
        checks.push(`${mode}: partial end years do not propagate`);

        await vm.runInContext(mode === 'create' ? 'submitCreateBatch()' : 'submitEditBatch()', context);
        const request = calls.at(-1);
        assert(request);
        const data = Object.fromEntries(request.options.body.entries());
        assert.equal(data.academic_year, '2035-2036');
        assert.equal(data.start_date, '2035-04-06');
        assert.equal(data.end_date, '2036-05-04');
        payloads.push({ name: `${mode}: synchronized academic year`, method: request.options.method, url: request.url, data });
        checks.push(`${mode}: synchronized dates sent in the actual form request`);
    }
    const current = form('create', '2026-2027');
    loadApp(current);
    assert.equal(current.createBatchStart.value, '2026-12-21');
    assert.equal(current.createBatchEnd.value, '2027-08-31');
    assert.equal(current.createBatchYear.validationMessage, '');
    checks.push('create: current-year defaults respect the current-date minimum');
    current.createBatchStart.change('2026-12-04');
    assert.equal(current.createBatchYear.value, '2026-2027');
    assert.equal(current.createBatchEnd.value, '2027-08-31');
    checks.push('create: past dates do not rewrite the academic year');

    const existing = form('edit', '2026-2027');
    existing.editBatchStart.value = '2026-12-04';
    existing.editBatchEnd.value = '2026-12-31';
    loadApp(existing);
    assert.equal(existing.editBatchStart.value, '2026-12-04');
    assert.equal(existing.editBatchEnd.value, '2026-12-31');
    checks.push('edit: loading an existing record does not reschedule it');
    return { checks, payloads };
}

async function run() {
    const typingChecks = checkDateTyping();
    const academicYear = await checkAcademicYearSync();
    const dayFirst = await checkDayFirstDates();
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
                ...makeField(value), validity: { badInput, rangeUnderflow },
                checkValidity: () => !badInput && !rangeUnderflow,
                focus: () => focused.push(suffix)
            };
        }
        const context = {
            Date: FixedDate, FormData, console,
            document: { getElementById: id => fields[id] ?? null },
            window: { location: { hash: '' }, LiveUpdates: { afterMutation() {} } },
            location: { reload() {} }, sessionStorage: { setItem() {} },
            Swal: { async fire(...args) { alerts.push(args); } },
            async fetch(url, options) {
                calls.push({ url, options });
                return { ok: true, async json() { return {}; }, async text() { return "{}"; } };
            }
        };
        vm.createContext(context);
        vm.runInContext(handlers, context);
        loadGuidance(context);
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
    process.stdout.write(JSON.stringify({ passed: cases.length + typingChecks, academic_year_checks: academicYear.checks.length, day_first_checks: dayFirst.checks.length, payloads: [...payloads, ...academicYear.payloads, ...dayFirst.payloads] }));
}

async function checkDayFirstDates() {
    const checks = [], payloads = [];
    function fixture(mode, year = '2027-2028') {
        const values = {
            Id: '90', Name: 'QA day first dates', Year: year, Type: 'NCKH', Status: 'active',
            Start: '', End: '', SubmitDeadline: '', Desc: 'Synthetic date format checks', Doc: '',
            StartDisplay: '', EndDisplay: '', StartPicker: '', EndPicker: ''
        };
        const fields = Object.fromEntries(Object.entries(values).map(([suffix, value]) => {
            const id = `${mode}Batch${suffix}`, field = makeField(value); field.id = id;
            return [id, field];
        }));
        const modalId = mode === 'create' ? 'modalCreateBatch' : 'modalEditBatch';
        fields[modalId] = makeField('');
        for (const part of ['Start', 'End']) {
            const input = fields[`${mode}Batch${part}`];
            input.showPicker = () => { input.pickerShown = true; };
        }
        return { fields, ...loadApp(fields) };
    }
    for (const mode of ['create', 'edit']) {
        const { fields, context, calls } = fixture(mode);
        const year = fields[`${mode}BatchYear`], start = fields[`${mode}BatchStart`], end = fields[`${mode}BatchEnd`];
        const startDisplay = fields[`${mode}BatchStartDisplay`], endDisplay = fields[`${mode}BatchEndDisplay`];
        if (mode === 'edit') year.input('2027-2028');
        assert.equal(startDisplay.value, '01/09/2027');
        assert.equal(endDisplay.value, '31/08/2028');
        checks.push(`${mode}: default dates are displayed as day/month/year`);
        fields[`${mode}BatchStartPicker`].emit('click');
        assert(start.pickerShown);
        checks.push(`${mode}: calendar button opens the date picker`);
        startDisplay.input('4/5/2027');
        assert.equal(startDisplay.value, '4/5/2027');
        startDisplay.emit('blur');
        endDisplay.input('09/06/2028');
        endDisplay.emit('blur');
        assert.equal(start.value, '2027-05-04');
        assert.equal(startDisplay.value, '04/05/2027');
        assert.equal(end.value, '2028-06-09');
        checks.push(`${mode}: manual dates normalize only after leaving the field`);
        for (const invalid of ['31/02/2028', '29/02/2027', '04/13/2028', '2/3/202', '12/31/2028', '21/12/20261', '/03/2027']) {
            endDisplay.input(invalid);
            assert.equal(endDisplay.value, invalid);
            assert.equal(endDisplay.validationMessage, '');
            await vm.runInContext(mode === 'create' ? 'submitCreateBatch()' : 'submitEditBatch()', context);
            assert.equal(end.value, '');
            assert.match(endDisplay.validationMessage, /dd\/mm\/yyyy/);
            assert.equal(calls.length, 0);
        }
        checks.push(`${mode}: invalid or month-first dates never reach the API`);
        endDisplay.input('29/02/2028');
        endDisplay.emit('blur');
        assert.equal(end.value, '2028-02-29');
        assert.equal(endDisplay.validationMessage, '');
        checks.push(`${mode}: a valid leap day clears the validation error`);
        start.change('2029-03-08');
        assert.equal(startDisplay.value, '08/03/2029');
        assert.equal(endDisplay.value, '28/02/2030');
        assert.equal(year.value, '2029-2030');
        checks.push(`${mode}: calendar selection updates both displayed dates and academic year`);
        year.input('2031-2032');
        assert.equal(startDisplay.value, '08/03/2031');
        assert.equal(endDisplay.value, '28/02/2032');
        checks.push(`${mode}: academic year changes refresh the visible dates`);
        startDisplay.input('04/05/2035');
        endDisplay.input('09/06/2036');
        assert.equal(year.value, '2031-2032');
        await vm.runInContext(mode === 'create' ? 'submitCreateBatch()' : 'submitEditBatch()', context);
        const request = calls.at(-1); assert(request);
        const data = Object.fromEntries(request.options.body.entries());
        assert.equal(data.academic_year, '2035-2036');
        assert.equal(data.start_date, '2035-05-04');
        assert.equal(data.end_date, '2036-06-09');
        payloads.push({ name: `${mode}: day first dates saved as ISO`, method: request.options.method, url: request.url, data });
        checks.push(`${mode}: requests retain ISO dates without swapping month and day`);
        for (const part of ['Start', 'End']) {
            const editing = fixture(mode);
            if (mode === 'edit') editing.fields.editBatchYear.input('2027-2028');
            const date = editing.fields[`${mode}Batch${part}`];
            const display = editing.fields[`${mode}Batch${part}Display`];
            const other = editing.fields[`${mode}Batch${part === 'Start' ? 'End' : 'Start'}Display`];
            const appliedYear = editing.fields[`${mode}BatchYear`];
            const before = { date: date.value, other: other.value, year: appliedYear.value };
            const targetYear = part === 'Start' ? '2032' : '2033';
            let draft = display.value, writes = 0;
            Object.defineProperty(display, 'value', {
                get() { return draft; },
                set(value) { draft = value; writes++; display.selectionStart = display.selectionEnd = value.length; }
            });
            for (const day of ['', '2', '21']) {
                draft = `${day}/03/${targetYear}`;
                display.selectionStart = display.selectionEnd = day.length;
                display.emit('input');
                assert.equal(writes, 0, 'Typing rewrote the visible input');
                assert.equal(display.value, `${day}/03/${targetYear}`);
                assert.equal(display.selectionStart, day.length, 'Typing moved the caret');
                assert.equal(display.selectionEnd, day.length);
                assert.equal(display.validationMessage, '');
                assert.equal(date.value, before.date);
                assert.equal(other.value, before.other);
                assert.equal(appliedYear.value, before.year);
            }
            display.emit('blur');
            assert.equal(display.value, `21/03/${targetYear}`);
            assert.equal(date.value, `${targetYear}-03-21`);
            assert.equal(appliedYear.value, '2032-2033');
            checks.push(`${mode}: typing in ${part.toLowerCase()} preserves text caret and the opposite date until blur`);
        }
    }
    const current = fixture('create', '2026-2027');
    assert.equal(current.fields.createBatchStartDisplay.value, '21/12/2026');
    checks.push('create: today is displayed day first');
    current.fields.createBatchStartDisplay.input('04/12/2026');
    await vm.runInContext('submitCreateBatch()', current.context);
    assert.equal(current.calls.length, 0);
    checks.push('create: manually entered past dates remain blocked');
    const existing = fixture('edit', '2026-2027');
    existing.fields.editBatchStart.value = '2026-12-21';
    existing.fields.editBatchEnd.value = '2027-05-04';
    existing.fields.modalEditBatch.emit('show.bs.modal');
    assert.equal(existing.fields.editBatchStartDisplay.value, '21/12/2026');
    assert.equal(existing.fields.editBatchEndDisplay.value, '04/05/2027');
    checks.push('edit: opening a stored batch formats its dates without changing them');
    return { checks, payloads };
}

run().catch(error => { console.error(error); process.exitCode = 1; });
