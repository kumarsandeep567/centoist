// Minimal fake DOM with open shadow roots: runs the JS read from stdin (JSON.stringify of smartrecruiters.SR_FORM_JS()) on a SmartRecruiters-like page
// (spl-* hosts, nested shadow roots, the screening definition JSON). test_smartrecruiters_gate.py runs it when node is on PATH.
const fs = require('fs');
const src = 'return ' + fs.readFileSync(0, 'utf8');

function parseSel(sel) {
  return sel.split(',').map(s => s.trim()).map(s => {
    const m = s.match(/^([a-zA-Z0-9-]*|\*)((?:\[[^\]]+\])*)$/);
    if (!m) throw new Error('unsupported selector ' + s);
    const attrs = [...m[2].matchAll(/\[([a-zA-Z-]+)(?:([\^]?=)"?([^"\]]*)"?)?\]/g)].map(a => [a[1], a[2], a[3]]);
    return { tag: m[1] && m[1] !== '*' ? m[1].toUpperCase() : null, attrs };
  });
}
function matches(e, sel) {
  return parseSel(sel).some(p => (!p.tag || e.tagName === p.tag) && p.attrs.every(([k, op, v]) => {
    const a = k === 'type' ? e.type : e.getAttribute(k);
    if (!op) return a != null;
    if (op === '^=') return a != null && String(a).startsWith(v);
    return a != null && String(a) === v;
  }));
}
class N {
  constructor() { this.childNodes = []; this.parentNode = null; }
  append(...cs) { for (const c of cs) { c.parentNode = this; this.childNodes.push(c); } return this; }
  get children() { return this.childNodes.filter(c => c.nodeType === 1); }
  *desc() { for (const c of this.children) { yield c; yield* c.desc(); } }
  querySelectorAll(sel) { return [...this.desc()].filter(e => matches(e, sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  getRootNode() { let n = this; while (n.parentNode) n = n.parentNode; return n; }
  get textContent() { return this.childNodes.map(c => c.nodeType === 3 ? c.nodeValue : c.textContent).join(''); }
}
class Txt extends N { constructor(t) { super(); this.nodeType = 3; this.nodeValue = t; } }
class SR extends N { constructor(host) { super(); this.nodeType = 11; this.host = host; } }
class El extends N {
  constructor(tag, attrs = {}, props = {}) {
    super(); this.nodeType = 1; this.tagName = tag.toUpperCase(); this.attrs = {}; this.shadowRoot = null;
    for (const [k, v] of Object.entries(attrs)) this.attrs[k] = String(v);
    Object.assign(this, { vis: true, display: ['SPAN', 'B', 'A', 'SLOT'].includes(this.tagName) ? 'inline' : 'block' }, props);
    if (this.type === undefined) this.type = this.tagName === 'INPUT' ? (attrs.type || 'text') : (this.tagName === 'TEXTAREA' ? 'textarea' : undefined);
  }
  get id() { return this.attrs.id || ''; }
  get name() { return this.attrs.name || ''; }
  get placeholder() { return this.attrs.placeholder || ''; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  closest(sel) { let n = this; while (n && n.nodeType === 1) { if (matches(n, sel)) return n; n = n.parentElement; } return null; }
  getBoundingClientRect() { return this.vis ? { width: 10, height: 10 } : { width: 0, height: 0 }; }
  checkVisibility() { return this.vis; }
  shadow(...cs) { this.shadowRoot = new SR(this); this.shadowRoot.append(...cs); return this; }
  assignedNodes() { return []; }
}
const h = (tag, attrs, ...cs) => { const props = (attrs && attrs.$) || {}; if (attrs) delete attrs.$; const e = new El(tag, attrs || {}, props); e.append(...cs.map(c => typeof c === 'string' ? new Txt(c) : c)); return e; };

const DEF = JSON.stringify({ questions: [
  { id: 'cert-0001', label: 'I certify that all information provided is truthful, complete, and accurate.', fields: [{ id: 'f0', type: 'RADIO', required: true, values: [{ id: 'y', label: 'Yes' }, { id: 'n', label: 'No' }] }] },
  { id: 'auth-0002', label: 'Are you legally authorized to work in the United States?', fields: [{ id: 'f1', type: 'RADIO', required: true, values: [{ id: 'y', label: 'Yes' }, { id: 'n', label: 'No' }] }] },
  { id: 'spon-0003', label: 'Will you now or in the future require visa sponsorship?', fields: [{ id: 'f2', type: 'RADIO', required: true, values: [{ id: 'y', label: 'Yes' }, { id: 'n', label: 'No' }] }] },
  { id: 'why-0004', label: 'Why do you want to work at Example Corp?', fields: [{ id: 'f3', type: 'TEXTAREA', required: true }] },
  { id: 'src-0005', label: 'How did you hear about us?', fields: [{ id: 'f4', type: 'SINGLE_SELECT', required: true, values: [{ id: 's1', label: 'LinkedIn' }, { id: 's2', label: 'Other' }] }] },
  { id: 'race-0006', label: 'Race', fields: [{ id: 'f5', type: 'MULTI_SELECT', required: false, values: [{ id: 'r1', label: 'Group A' }, { id: 'r2', label: 'Group B' }] }] },
  { id: 'zip-0007', label: 'Postal code', fields: [{ id: 'f6', type: 'INPUT_TEXT', required: true }] },
  { id: 'info-0008', label: 'Privacy', fields: [{ id: 'f7', type: 'INFORMATION' }] },
] });
const radio = (lab, on) => h('spl-radio', on ? { label: lab, checked: '' } : { label: lab }, ...[]);
const r1 = radio('Yes', true); r1.checked = true; const r2 = radio('No'); r2.checked = false;
const r3 = radio('Yes', true); r3.checked = true; const r4 = radio('No'); r4.checked = false;
const r5 = radio('Yes'); r5.checked = false; const r6 = radio('No', true); r6.checked = true;
const essay = h('textarea', { id: 'question_why-0004' }); essay.value = 'I want to build clinical software at Example Corp because...\n\nSecond paragraph about the agents I shipped.';
const zip = h('input', { id: 'question_zip-0007' }); zip.value = '';
const single = h('spl-autocomplete', { id: 'question_src-0005' }); single.value = 'Other';
single.shadow(h('input', { id: 'spl-form-element_9', role: 'combobox' }, ));
single.shadowRoot.children[0].value = 'Oth';
const multi = h('spl-multiselect-autocomplete', { id: 'question_race-0006' }); multi.value = '["r1"]';
const first = h('input', { id: 'first-name-input' }); first.value = 'Alex';
const email = h('input', { id: 'email-input' }); email.value = 'alex.rivera@example.com';
const file = h('input', { id: 'spl-dz-1', type: 'file' }); file.files = [{ name: 'Resume-Backend.pdf' }];
const consent = h('spl-checkbox', { label: 'I have read the privacy declaration', required: '' }); consent.checked = false;
const hiddenCopy = h('input', { id: 'question_zip-0007', $: { vis: false } }); hiddenCopy.value = 'stale';

const form = h('sr-screening-questions-form', { definition: DEF });
form.shadow(
  h('p', null, 'I certify that all information provided is truthful, complete, and accurate. *'),
  h('spl-radio-group', null).shadow(r1, r2),
  h('p', null, 'Are you legally authorized to work in the United States? *'),
  h('spl-radio-group', null).shadow(r3, r4),
  h('p', null, 'Will you now or in the future require visa sponsorship? *'),
  h('spl-radio-group', null).shadow(r5, r6),
  h('spl-textarea', { label: 'Why do you want to work at Example Corp?' }).shadow(essay),
  h('div', null, 'How did you hear about us?'), single,
  multi,
  h('spl-input', { label: 'Postal code' }).shadow(zip),
  hiddenCopy,
  consent,
);
const body = h('body', null,
  h('spl-input', { label: 'First name' }).shadow(first),
  h('spl-input', { label: 'Email' }).shadow(email),
  h('spl-dropzone', null).shadow(file, h('span', null, 'Resume-Backend.pdf')),
  form,
  h('spl-button', null, 'Submit'));
const document = new N(); document.nodeType = 9; document.body = body; document.append(body);
const getComputedStyle = e => ({ display: e.display });
const CSS = { escape: s => s };
const out = new Function('document', 'getComputedStyle', 'CSS', src)(document, getComputedStyle, CSS);
process.stdout.write(out);
