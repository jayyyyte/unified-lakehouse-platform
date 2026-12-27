/* render.js: draws view.html from plain values. No dependencies, about 100 lines.
   In view.html:  {{ path }} reads a value;  <sc-for list as> repeats (table rows use data-for and data-as);  <sc-if value> shows or hides;
   onClick="{{ fn }}" attaches a handler. Values come from renderVals() in app.js. */
'use strict';
class View {
  constructor(props) { this.props = props || {}; this.state = {}; }
  setState(patch, done) { this.state = { ...this.state, ...patch }; if (done) (this._done = this._done || []).push(done); this._ask(); }
  _ask() { if (this._queued || !this._draw) return; this._queued = true; Promise.resolve().then(() => { this._queued = false; this._draw(); const d = this._done || []; this._done = []; d.forEach((f) => f()); }); }
}
const DCLogic = View; // app.js uses this name
const HOLE = /\{\{\s*([^}]+?)\s*\}\}/g, WHOLE = /^\{\{\s*([^}]+?)\s*\}\}$/;
const read = (path, scope) => (path === 'true' ? true : path === 'false' ? false : path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), scope));
const fill = (text, scope) => { const m = text.match(WHOLE); return m ? read(m[1], scope) : text.replace(HOLE, (_, p) => { const v = read(p, scope); return v == null ? '' : v; }); };

function plan(nodes, scope, out) { // template + values -> flat list of nodes to show
  for (const n of nodes) {
    if (n.nodeType === 3) { if (/\S/.test(n.data)) { const v = fill(n.data, scope); out.push({ t: n, text: v == null || v === false ? '' : String(v) }); } else if (!/\n/.test(n.data)) out.push({ t: n, text: n.data }); continue; }
    if (n.nodeType !== 1) continue;
    if (n.localName === 'sc-if') { if (fill(n.getAttribute('value'), scope)) plan(n.childNodes, scope, out); continue; }
    if (n.localName === 'sc-for') { (fill(n.getAttribute('list'), scope) || []).forEach((item) => plan(n.childNodes, { ...scope, [n.getAttribute('as')]: item }, out)); continue; }
    if (n.dataset && n.dataset.for) { (fill(n.dataset.for, scope) || []).forEach((item) => out.push({ t: n, scope: { ...scope, [n.dataset.as]: item } })); continue; }
    out.push({ t: n, scope });
  }
  return out;
}
function setAttrs(el, tpl, scope) {
  el._on = el._on || {};
  for (const { name, value } of tpl.attributes) {
    if (name === 'data-for' || name === 'data-as') continue;
    const v = fill(value, scope);
    if (name === 'ref') { if (v && !el._ref) { el._ref = true; v(el); } }
    else if (/^on/.test(name) && WHOLE.test(value)) {
      const type = name === 'onchange' ? 'input' : name.slice(2);
      if (!el._on[type]) el.addEventListener(type, (e) => el._on[type] && el._on[type](e));
      el._on[type] = v;
    }
    else if (name === 'value' && el.localName === 'input') { if (el.value !== String(v)) el.value = v; }
    else if (typeof v === 'boolean' && !/^aria-/.test(name)) el.toggleAttribute(name, v);
    else if (v == null) el.removeAttribute(name);
    else if (el.getAttribute(name) !== String(v)) el.setAttribute(name, v);
  }
}
function morph(parent, list) { // reuse nodes made from the same template node, so focus and transitions survive
  let cur = parent.firstChild;
  for (const p of list) {
    let hit = cur; while (hit && hit._t !== p.t) hit = hit.nextSibling;
    if (hit) { while (cur !== hit) { const n = cur.nextSibling; cur.remove(); cur = n; } cur = hit.nextSibling; }
    else { hit = p.t.cloneNode(false); hit._t = p.t; if (p.t.nodeType === 1) for (const a of [...hit.attributes]) if (/\{\{/.test(a.value)) hit.removeAttribute(a.name); parent.insertBefore(hit, cur); }
    if (p.t.nodeType === 3) { if (hit.data !== p.text) hit.data = p.text; }
    else { setAttrs(hit, p.t, p.scope); morph(hit, plan(p.t.childNodes, p.scope, [])); }
  }
  while (cur) { const n = cur.nextSibling; cur.remove(); cur = n; }
}
function mount(Screen, template, target, props) {
  const view = new Screen(props); let last = null;
  view._draw = () => { morph(target, plan(template.content.childNodes, view.renderVals(), [])); const was = last; last = view.state; if (was) view.componentDidUpdate({}, was); };
  view._draw(); view.componentDidMount(); return view;
}
