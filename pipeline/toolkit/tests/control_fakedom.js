// Minimal fake DOM for core.CONTROL_JS (the shared classifier's page reader). Usage: node control_fakedom.js PAGE,
// with the CONTROL_JS source (its %s already replaced by `window.__target`) on stdin; prints the JSON it returns.
// test_submit_hold.py runs it when node is on PATH. It is not a real browser: innerText is textContent, every element
// is visible unless built with {$: {vis: false}}, and the selector parser knows tags, [attr], [attr=v] and [attr^=v].
const fs = require('fs');
const src = fs.readFileSync(0, 'utf8');
const page = process.argv[2];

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
    const a = k === 'type' && e.tagName === 'INPUT' ? e.type : e.getAttribute(k);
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
  get textContent() { return this.childNodes.map(c => c.nodeType === 3 ? c.nodeValue : c.textContent).join(''); }
  get innerText() { return this.textContent; }
}
class Txt extends N { constructor(t) { super(); this.nodeType = 3; this.nodeValue = t; } }
class SR extends N { constructor(host) { super(); this.nodeType = 11; this.host = host; } }
let DOC = null;
class El extends N {
  constructor(tag, attrs = {}, props = {}) {
    super(); this.nodeType = 1; this.tagName = tag.toUpperCase(); this.attrs = {}; this.shadowRoot = null; this.vis = true;
    for (const [k, v] of Object.entries(attrs)) this.attrs[k] = String(v);
    Object.assign(this, props);
    if (this.tagName === 'INPUT' && this.type === undefined) this.type = attrs.type || 'text';
    if (this.tagName === 'TEXTAREA') this.type = 'textarea';
    if (this.value === undefined && 'value' in attrs) this.value = attrs.value;
  }
  get id() { return this.attrs.id || ''; }
  get name() { return this.attrs.name || ''; }
  get ownerDocument() { return DOC; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  get form() {
    if (!['BUTTON', 'INPUT', 'SELECT', 'TEXTAREA'].includes(this.tagName)) return undefined;
    let n = this.parentNode; while (n) { if (n.tagName === 'FORM') return n; n = n.parentNode; } return null;
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  closest(sel) { let n = this; while (n && n.nodeType === 1) { if (matches(n, sel)) return n; n = n.parentElement; } return null; }
  getBoundingClientRect() { return this.vis ? { width: 10, height: 10 } : { width: 0, height: 0 }; }
  shadow(...cs) { this.shadowRoot = new SR(this); this.shadowRoot.append(...cs); return this; }
}
const h = (tag, attrs, ...cs) => {
  const props = (attrs && attrs.$) || {}; if (attrs) delete attrs.$;
  const e = new El(tag, attrs || {}, props); e.append(...cs.map(c => typeof c === 'string' ? new Txt(c) : c)); return e;
};
class Doc extends N {
  constructor(host, ...cs) { super(); this.nodeType = 9; this.body = h('body', {}, ...cs); this.append(this.body); this.defaultView = { location: { hostname: host } }; }
  getElementById(id) { return this.querySelector('[id=' + id + ']'); }
}

let target = null;
const T = (e) => { target = e; return e; };
function verify(initial) {
  const doc = new Doc('northwind.oraclecloud.com', h('h1', {}, 'Confirm Your Identity'),
    h('input', {id: 'pin-code-1'}), T(h('button', {}, 'VERIFY')));
  doc.defaultView.location.pathname = '/job/12345/apply/' + (initial ? 'email' : 'section/4');
  return doc;
}
function reviewField(name, id, form = {}) {
  return new Doc('jobs.northwind.example', h('h1', {}, 'Review your application'),
    h('form', form, h('input', {name, id, value: 'Yes'}), T(h('button', {type: 'submit'}, 'Apply'))));
}
const PAGES = {
  verify: () => verify(false),
  initial: () => verify(true),
  research: () => reviewField('research'),
  postal: () => reviewField('postalCode'),
  q_1: () => reviewField('q_1'),
  qAnswer: () => reviewField('', 'qAnswer'),
  q_form: () => new Doc('jobs.northwind.example', h('form', {id: 'q_form'},
    h('p', {}, 'Review your application'), T(h('button', {type: 'submit'}, 'Apply')))),
  query_answer: () => reviewField('query_answer'),
  keywordAnswer: () => reviewField('keywordAnswer'),
  search_answer: () => reviewField('search_answer'),
  empty_search: () => new Doc('jobs.northwind.example', h('form', {id: 'search'},
    T(h('button', {type: 'submit'}, 'Apply')))),
  search_form: () => reviewField('location', '', {id: 'search'}),
  exact_q: () => reviewField('q'),
  exact_query: () => reviewField('', 'QUERY'),
  exact_keyword: () => reviewField('keyword'),
  exact_search: () => reviewField('search'),
  type_search: () => new Doc('jobs.northwind.example', h('form', {}, h('input', {type: 'search'}),
    T(h('button', {type: 'submit'}, 'Apply')))),
  unrelated_step: () => new Doc('jobs.northwind.example', h('div', {}, 'Step 3 of 3'),
    h('button', {}, 'Submit application'), T(h('button', {type: 'button'}, 'Continue'))),
  active_step: () => new Doc('jobs.northwind.example', h('div', {'aria-current': 'step'}, 'STEP 3 OF 3'),
    T(h('button', {}, 'Continue'))),
  anchor: () => new Doc('jobs.northwind.example', h('input', {name: 'email', value: 'applicant@example.com'}),
    T(h('a', {href: '#application'}, 'Apply'))),
  locale: () => new Doc('jobs.northwind.example', h('select', {name: 'language', $: {value: 'en-US'}},
    h('option', {value: 'en-US'}, 'English')), T(h('button', {type: 'button'}, 'Apply Now'))),
  review: () => new Doc('jobs.northwind.example', h('h1', {}, 'Review your application'),
    h('form', {}, h('p', {}, 'Name: Alex Rivera'), T(h('button', { type: 'submit' }, 'Apply')))),
  search: () => new Doc('careers.northwind.example', h('form', {},
    h('input', { name: 'keywords', value: 'engineer' }), h('input', { name: 'location', value: 'Remote' }),
    T(h('button', { type: 'submit' }, 'Apply')))),
  searchrole: () => new Doc('careers.northwind.example', h('div', { role: 'search' }, T(h('button', {}, 'Apply now')))),
  link: () => new Doc('careers.northwind.example', T(h('a', { href: '/jobs/4012345/apply' }, 'Apply'))),
  jsapply: () => new Doc('apply.northwind.example', h('input', { name: 'email', type: 'email', value: 'a@example.com' }),
    T(h('button', { type: 'button' }, 'Apply now'))),
  listing: () => new Doc('careers.northwind.example', h('header', {}, h('input', { name: 'q', value: 'backend' })),
    h('input', { name: 'location', value: 'Remote' }), T(h('button', { type: 'button' }, 'Apply now'))),
  textarea: () => new Doc('jobs.northwind.example', h('form', {},
    T(h('textarea', { 'aria-label': 'Anything you want to submit?', $: { value: 'I helped submit the RFC' } })))),
  textinput: () => new Doc('jobs.northwind.example', h('form', {},
    T(h('input', { 'aria-label': 'Portfolio URL you want to submit', value: 'https://example.com' })))),
  label: () => new Doc('jobs.northwind.example', h('form', {}, h('input', { type: 'checkbox', id: 'c1' }),
    T(h('label', { for: 'c1' }, 'Yes, I agree to submit my info for consideration')))),
  option: () => new Doc('jobs.northwind.example', h('ul', { role: 'listbox' }, T(h('li', { role: 'option' }, 'Quick Apply')))),
  inner_span: () => new Doc('jobs.northwind.example', h('form', {}, h('input', { name: 'first', value: 'Alex' }),
    h('button', { type: 'submit' }, T(h('span', {}, 'Submit application'))))),
  adp_design: () => new Doc('myjobs.adp.com', h('h1', {}, 'Product Design Engineer - Employment History'),
    T(h('sdf-button', {}, 'Next'))),
  adp_esign: () => new Doc('myjobs.adp.com', h('h2', {}, 'Electronic Signature'), T(h('sdf-button', {}, 'Next'))),
  adp_progress: () => new Doc('myjobs.adp.com', h('ol', {}, h('li', {}, h('h3', {}, 'Employment History')),
    h('li', {}, h('h3', {}, 'Electronic Signature'))), h('h1', {}, 'Employment History'), T(h('sdf-button', {}, 'Next'))),
  adp_current: () => new Doc('myjobs.adp.com', h('ol', {}, h('li', {}, 'Employment History'),
    h('li', { 'aria-current': 'step' }, 'Electronic Signature')), T(h('sdf-button', {}, 'Next'))),
  adp_sigfield: () => new Doc('myjobs.adp.com', h('adp-form', {}).shadow(h('sdf-input', { label: 'Signature' })),
    T(h('sdf-button', {}, 'Next'))),
  tm_last: () => new Doc('apply.talemetry.com', h('div', {}, 'STEP 4 OF 4'), T(h('button', {}, 'NEXT'))),
  tm_mid: () => new Doc('apply.talemetry.com', h('div', {}, 'STEP 2 OF 4'), T(h('button', {}, 'NEXT'))),
  missing: () => new Doc('jobs.northwind.example', h('p', {}, 'nothing here')),
};
DOC = PAGES[page]();
global.document = DOC;
global.location = DOC.defaultView.location;
global.window = { __target: target };
const out = new Function('return ' + src)();
process.stdout.write(JSON.stringify(out));
