// Tiny DOM helpers – no framework. h('button.icon', { 'aria-label': 'x', onclick: fn }, child, 'text', [more], null)
const NS = 'http://www.w3.org/2000/svg';
function fill(el, props, kids) {
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.setAttribute('class', `${el.getAttribute('class') || ''} ${v}`.trim());
    else if (k === 'style' && typeof v === 'object') { for (const [a, b] of Object.entries(v)) if (b !== null && b !== undefined) el.style.setProperty(a, b); }
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(9).filter(k => k !== null && k !== undefined && k !== false));
  return el;
}
const make = ns => (sel, props, ...kids) => {
  if (props === null || props === undefined || typeof props !== 'object' || props.nodeType || Array.isArray(props)) { kids.unshift(props); props = null; }
  const [tag, ...cls] = sel.split('.'), el = ns ? document.createElementNS(ns, tag || 'g') : document.createElement(tag || 'div'); if (cls.length) el.setAttribute('class', cls.join(' '));
  return fill(el, props, kids);
};
export const h = make(null), s = make(NS);
/** what this device remembers about this building (its names: index.html, __HOUSE.key); storage can be blocked (embedded page, private window) */
const key = k => globalThis.__HOUSE?.key?.(k) ?? `status.${k}`;
export const mem = { get: k => { try { return localStorage.getItem(key(k)); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(key(k), v); } catch { /* blocked */ } } };

/** list where one element is in the tab order and the arrow keys move between them; `rtl()` flips left/right */
export function roving(root, selector, { rtl = () => document.documentElement.dir === 'rtl', loop = true, onmove } = {}) {
  const all = () => [...root.querySelectorAll(selector)].filter(e => !e.disabled && !e.hidden && e.getAttribute('aria-disabled') !== 'true');
  const sync = cur => { const l = all(); if (!l.length) return; const on = cur || l.find(e => e.matches('[aria-current="true"],[aria-pressed="true"],[aria-checked="true"],[aria-selected="true"]')) || l[0]; for (const e of l) e.setAttribute('tabindex', e === on ? '0' : '-1'); };
  root.addEventListener('focusin', e => { const c = e.target.closest?.(selector); if (c && root.contains(c)) sync(c); });
  root.addEventListener('keydown', e => {
    const l = all(), i = l.indexOf(e.target.closest?.(selector)); if (i < 0 || e.ctrlKey || e.metaKey || e.altKey) return; const f = rtl() ? -1 : 1;
    const d = { ArrowRight: f, ArrowLeft: -f, ArrowDown: 1, ArrowUp: -1 }[e.key]; let j = null;
    if (d) j = loop ? (i + d + l.length) % l.length : Math.max(0, Math.min(l.length - 1, i + d)); else if (e.key === 'Home') j = 0; else if (e.key === 'End') j = l.length - 1; else return;
    e.preventDefault(); e.stopPropagation(); l[j].focus(); onmove?.(l[j]);
  });
  sync(); return sync;
}

/** keeps the focus inside a modal while it is open */
export function trap(root) {
  const f = e => { if (e.key !== 'Tab') return; const l = [...root.querySelectorAll('button,a[href],input,select,textarea,[tabindex]:not([tabindex="-1"])')].filter(x => !x.disabled && x.offsetParent !== null); if (!l.length) return; const a = l[0], b = l.at(-1); if (e.shiftKey && document.activeElement === a) { e.preventDefault(); b.focus(); } else if (!e.shiftKey && document.activeElement === b) { e.preventDefault(); a.focus(); } };
  root.addEventListener('keydown', f); return () => root.removeEventListener('keydown', f);
}
/** embedded in another page. Such a frame is often sandboxed: downloads, new windows and storage do nothing or throw, and it has no address of its own */
export const framed = globalThis.top !== globalThis.self;
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/** collects subscriptions and listeners of a component so that they can be dropped together */
export function scope() {
  const l = []; const S = {
    dead: false, add(f) { l.push(f); return f; }, on(store, key, f, now) { l.push(store.on(key, f, now)); }, listen(el, type, f, o) { el.addEventListener(type, f, o); l.push(() => el.removeEventListener(type, f, o)); },
    child() { const c = scope(); l.push(() => c.end()); return c; }, end() { S.dead = true; for (const f of l.splice(0)) f(); },
  }; return S;
}
/** keeps an element filled with the result of make(scope); refresh() rebuilds it and keeps the keyboard focus on the same control (data-k) */
export function slot(el, S, make) {
  let inner = null; return function refresh(...args) { const a = document.activeElement, k = el.contains(a) ? a.closest('[data-k]')?.dataset.k : null; inner?.end(); inner = S.child(); const kids = make(inner, ...args); el.replaceChildren(...[kids].flat(4).filter(Boolean)); if (k) el.querySelector(`[data-k="${CSS.escape(k)}"]`)?.focus({ preventScroll: true }); };
}
