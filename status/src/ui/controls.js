// Small controls shared by the panels: segmented choice, thin range slider, icon button, section heading.
import { h, roving } from './dom.js';
import { icon } from './icons.js';

/** one-of-many choice. options: [{id, label, icon?}]; look: 'icons' (label as tooltip) | 'text' | 'both' */
export function segmented({ label, options, value, onpick, look = 'text', cls = '' }) {
  const el = h('div.seg', { class: `${look} ${cls}`, role: 'radiogroup', 'aria-label': label }), btn = new Map();
  for (const o of options) { const b = h('button.seg-b', { type: 'button', role: 'radio', 'aria-checked': 'false', 'aria-label': look === 'icons' ? o.label : null, 'data-tip': look === 'icons' ? `${label}: ${o.label}` : null, onclick: () => onpick(o.id) }, o.icon && look !== 'text' && icon(o.icon, 18), look !== 'icons' && h('span', null, o.label)); btn.set(o.id, b); el.append(b); }
  const sync = roving(el, '.seg-b', { onmove: b => b.click() }), set = v => { for (const [id, b] of btn) b.setAttribute('aria-checked', String(id === v)); if (!el.contains(document.activeElement)) sync(); }; set(value);
  return { el, set, /** takes one option away for a while */ show(id, on) { const b = btn.get(id); if (b.hidden === !on) return; b.hidden = !on; sync(); } };
}

/** thin native range slider with its value in words; native ranges mirror themselves in right-to-left pages */
export function range({ label, min, max, step, value, format = String, oninput, id, mid = false }) {
  const out = h('output.rg-v'), input = h('input.rg', { type: 'range', min, max, step, 'aria-label': label, id }), paint = () => { const v = +input.value, w = format(v); out.textContent = w; input.setAttribute('aria-valuetext', w); const f = 100 * (v - min) / (max - min); input.style.setProperty('--f', `${mid ? Math.max(50, f) : f}%`); input.style.setProperty('--g', `${mid ? Math.min(50, f) : 0}%`); };
  input.value = value; paint(); input.addEventListener('input', () => { paint(); oninput(+input.value); });
  return { el: h('div.rgw', null, h('div.rg-h', null, h('span.rg-l', null, label), out), input), set(v) { if (document.activeElement === input && +input.value === v) return; input.value = v; paint(); }, input };
}
export const iconBtn = (name, label, onclick, { cls = '', size = 20, tip = true, ...rest } = {}) => h('button.ib', { class: cls, type: 'button', 'aria-label': label, 'data-tip': tip ? label : null, onclick, ...rest }, icon(name, size));
export const eyebrow = text => h('p.eb', { lang: 'en', dir: 'ltr' }, text);
export const heading = (text, extra) => h('div.hd', null, h('h3', null, text), extra);
