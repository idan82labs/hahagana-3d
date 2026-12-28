// Full sheets: help with the controls, "About this model" – what comes from the plans, what was measured, what was assumed – and a finished picture.
import { h } from './dom.js';
import { icon } from './icons.js';
import { t, num, clock, getLang, nameOf, said } from './i18n.js';
import { SUN } from './sun.js';

const kbd = k => h('kbd', { dir: 'ltr' }, k), row = (keys, text) => h('div.kr', null, h('dt', null, ...[keys].flat().map(k => (/^[\w?+\-–[\]↑↓←→ ]{1,5}$/.test(k) && !/[א-ת]/.test(k) ? kbd(k) : h('span', null, k)))), h('dd', null, text));
const col = (title, ...rows) => h('section.col', null, h('h3', null, title), h('dl', null, ...rows));
/** the keys of the storeys: those that this building has */
function floorKeys({ house, levels, number }) {
  const n = levels.filter(l => l.role !== 'roof').map(number).filter(k => k > 0 && k < 11).sort((a, b) => a - b), [a, b] = [n[0], n.at(-1)], key = k => String(k % 10), { ground, roof } = house;
  return [n.length > 0 && (a === b ? row([key(a)], nameOf(levels.find(l => number(l) === a))) : row([key(a), '–', key(b)], t('a.floors', { a, b }))), ground && roof ? row(['G', 'R'], t('a.ground')) : ground ? row(['G'], nameOf(ground)) : roof && row(['R'], nameOf(roof))];
}
export function helpSheet(app) {
  const touch = app.touch(), moves = [['a.orbit', 'c.drag', 'c.one'], ['a.zoom', 'c.wheel', 'c.pinch'], ['a.pan', 'c.right', 'c.two'], ['a.pick', 'c.click', 'c.tap'], ['a.enter', 'c.dbl', 'c.dtap'], ['a.stroll', 'c.floor', 'c.thumb']]; // a finger needs neither the mouse column nor the keys
  return { title: t('help.title'), eb: 'HOW TO', body: [
    h('ol.steps', null, ...['help.s1', 'help.s2', 'help.s3'].map((k, i) => h('li', null, h('b', { dir: 'ltr' }, `0${i + 1}`), h('p', null, t(k))))),
    h('div.helpc', { class: touch ? 'one' : null },
      h('section.col', null, h('h3', null, t('help.move')), h('table.mt', null, !touch && h('thead', null, h('tr', null, h('td'), h('th', { scope: 'col' }, t('help.mouse')), h('th', { scope: 'col' }, t('help.touch')))), h('tbody', null, ...moves.map(([a, m, f]) => h('tr', null, h('th', { scope: 'row' }, t(a)), !touch && h('td', null, t(m)), h('td', null, t(f))))))),
      !touch && col(t('help.keys'), ...floorKeys(app.data), row(['V'], t('a.views')), row(['X'], t('a.section')), row(['P'], t('a.photo')), row(['[', ']'], t('a.time')), row(['W', 'A', 'S', 'D'], t('a.walk')), row(['O'], t('a.other')), row(['Space'], t('a.tour')), row(['H'], t('a.hide')), row(['L'], t('a.lang')), row(['Esc'], t('a.esc')), row(['?'], t('a.help')))),
  ] };
}

/** the picture itself, where a page may not start downloads: to copy, or to save from the browser's own menu */
export function pictureSheet(app, S) {
  const blob = app.picture, url = URL.createObjectURL(blob), img = h('img', { src: url, alt: t('pic.alt') }), by = t(app.touch() ? 'pic.touch' : 'pic.mouse'), note = h('p.hint', { role: 'status' }, by); S.add(() => URL.revokeObjectURL(url));
  img.addEventListener('error', () => { const f = new FileReader(); f.onload = () => { img.src = f.result; }; f.readAsDataURL(blob); }, { once: true }); // blob: addresses may be forbidden as well
  const copy = async () => { try { await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]); note.textContent = t('pic.copied'); } catch { note.textContent = `${t('pic.blocked')} ${by}`; } };
  return { eb: 'PICTURE', title: t('photo.done'), body: [h('figure.pic', null, img), h('div.acts', null, typeof ClipboardItem === 'function' && navigator.clipboard?.write && h('button.btn', { type: 'button', 'data-k': 'piccopy', onclick: copy }, icon('copy', 18), t('pic.copy')), note)] };
}

const list = v => (Array.isArray(v) ? v : v && typeof v === 'object' ? Object.values(v).flat() : []).filter(x => x && typeof x === 'object');
// The log names files, scripts and who decided something here and there. In brackets they are cut out; a note that still speaks of files, teams or the contract is work in progress and not for the reader.
const FILE = String.raw`[\w/*~.-]+\.(?:json|py|m?js|md|glb)\b`, BRACKET = new RegExp(String.raw`\s*\([^()]*(?:${FILE}|\bthe lead\b)[^()]*\)`, 'gi'), INTERNAL = new RegExp(String.raw`${FILE}|\bteams?\b(?! (?:room|area|desk|table|space|zone))|\bcontract\b|\bthe lead\b`, 'i'), NOTE = ['item', 'what_is_missing', 'what_we_assumed'];
const readable = l => l.map(x => ({ ...x, ...Object.fromEntries(NOTE.map(k => [k, String(x[k] ?? '').replace(BRACKET, '')])) })).filter(x => !NOTE.some(k => INTERNAL.test(x[k])));
const safe = u => { try { const q = new URL(u); return /^https?:$/.test(q.protocol) ? q.href : null; } catch { return null; } };
export function aboutSheet(app, S) {
  const { data } = app, { house } = data, A = data.facts.about || {};
  // what can be told in numbers stands in braces in the texts, so that it follows the model
  const v = { floors: house.offices.length, storey: num(house.storeyH, 2), ground: num(house.ground?.h, 2), roof: num(house.roofAt, 1), rise: clock(SUN.rise), set: clock(SUN.set) }, part = k => { const l = (A[k] || []).map(x => said(x, v)).filter(Boolean); return l.length > 0 && h('section.col', null, h('h3', null, t(`about.${k}`)), h('ul', null, ...l.map(x => h('li', null, x)))); }, gaps = h('div.gaps'), cred = h('div.creds', null, h('p', null, t('about.fonts')));
  data.gaps().then(g => { const l = readable(list(g)); if (S.dead) return; if (!l.length) return;
    gaps.replaceChildren(h('details', null, h('summary', null, t('about.list'), h('span.cnt', null, num(l.length))), h('p.hint', null, t('about.listNote')), h('div.glist', { dir: 'auto' }, ...l.map(x => h('dl.gap', null, h('dt', { dir: 'auto' }, x[`item_${getLang()}`] || x.item || '', Number.isFinite(+x.confidence) && h('span.conf', { dir: getLang() === 'he' ? 'rtl' : 'ltr' }, t('about.conf', { n: Math.round(+x.confidence * (x.confidence > 1 ? 1 : 100)) }))), x.what_is_missing && h('dd', { dir: 'auto' }, h('b', null, `${t('about.missing')}: `), String(x.what_is_missing)), x.what_we_assumed && h('dd', { dir: 'auto' }, h('b', null, `${t('about.used')}: `), String(x.what_we_assumed))))))); });
  data.credits().then(c => { const l = list(c); if (S.dead || !l.length) return; const seen = new Set(), u = l.filter(x => { const k = `${x.name}|${x.author}`; if (seen.has(k)) return false; seen.add(k); return true; }); cred.append(h('details', null, h('summary', null, t('about.credits'), h('span.cnt', null, num(u.length))), h('ul.clist', { dir: 'ltr' }, ...u.map(x => h('li', null, safe(x.url) ? h('a', { href: safe(x.url), target: '_blank', rel: 'noopener noreferrer' }, x.name || x.url) : x.name || '', ` ${[x.author, x.license].filter(Boolean).join(' · ')}`))))); });
  return { title: t('about.title'), eb: 'ABOUT THIS MODEL', body: [said(A.lead, v) && h('p.lead', null, said(A.lead, v)), h('div.cols', null, part('plans'), part('survey'), part('assumed')), gaps, cred, h('p.note', null, said(A.legal, v) || t('illustration'))].filter(Boolean) };
}
