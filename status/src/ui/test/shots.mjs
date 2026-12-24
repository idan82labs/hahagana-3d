// Pictures of every state of the interface. usage: status/tools/heavy node status/src/ui/test/shots.mjs --out DIR [--form desk,tablet,port,land] [--lang he,en] [--state floor,office] [--bg day|dusk|night|FILE] [--real 1]
import fs from 'node:fs';
import path from 'node:path';
import { args } from '../../../tools/browser.mjs';
import { session, SIZES } from './harness.mjs';

const a = args(), out = path.resolve(a.out || 'ui-shots'), pick = (v, all) => (v && v !== true ? String(v).split(',') : all), forms = pick(a.form, Object.keys(SIZES)), langs = pick(a.lang, ['he', 'en']); fs.mkdirSync(out, { recursive: true });
const phone = p => p.viewportSize().width < 900, S = {
  home: null,
  strip: async p => { if (phone(p)) return p.app(() => __STATUS.ui.act.tab('floors')); await p.hover('[data-k=flL06]'); await p.app(() => {}); },
  floor: p => p.app(() => __STATUS.ui.act.floor('L05')), floor4: p => p.app(() => __STATUS.ui.act.floor('L04')), floor4big: p => p.app(() => { const u = __STATUS.ui; u.act.floor('L04'); u.state.set(u.state.get('form') === 'desk' ? { big: true } : { snap: 'full' }); }), floor6: p => p.app(() => __STATUS.ui.act.floor('L08')), ground: p => p.app(() => __STATUS.ui.act.floor('L00')), roof: p => p.app(() => __STATUS.ui.act.floor('L11')),
  floorhot: async p => { await p.app(() => __STATUS.ui.act.floor('L05')); await p.app(() => __STATUS.ui.state.set({ hoverOffice: 'L05-10' })); },
  floorbig: async p => { await p.app(() => { const u = __STATUS.ui; u.act.floor('L05'); u.state.set(u.state.get('form') === 'desk' ? { big: true } : { snap: 'full' }); }); },
  office: p => p.app(() => __STATUS.ui.act.office('L05-10')), office2: p => p.app(() => __STATUS.ui.act.office('L08-3')),
  fit: async p => { await p.app(() => { const { act } = __STATUS.ui; act.office('L05-10'); act.setFit('L05-10', { layout: 'exec' }); act.setFit('L05-10', { palette: 'graphite' }); }); await p.app(() => { const e = document.querySelector('.start.on, .sh-b'); e.scrollTop = 1e5; }); },
  fitfull: async p => { await p.app(() => { const { act, state } = __STATUS.ui; act.office('L05-10'); act.setFit('L05-10', { layout: 'open' }); if (state.get('form') === 'port') state.set({ snap: 'full' }); const e = document.querySelector('.start.on, .sh-b'); e.scrollTop = 330; }); },
  toast: async p => { await p.app(() => { const { act } = __STATUS.ui; act.office('L05-10'); act.setFit('L05-10', { layout: 'studio', palette: 'olive' }); act.fitFloor('L05-10'); }); },
  views: p => p.app(() => __STATUS.ui.act.tool('views')), section: p => p.app(() => { __STATUS.ui.act.tool('section'); __STATUS.store.set({ cutaway: 'L06', explode: .45 }); }), photo: p => p.app(() => __STATUS.ui.act.tool('photo')),
  photorun: p => p.app(() => { const c = __STATUS; c.photo = { start: () => {}, stop() {}, save() {}, progress: { spp: 96, total: 256 } }; c.ui.act.tool('photo'); c.ui.state.set({ photo: 'running', photoAt: performance.now() - 31000 }); }), photoidle: p => p.app(() => { __STATUS.photo = { start() {}, stop() {}, save() {}, progress: 0 }; __STATUS.ui.act.tool('photo'); }), photodone: p => p.app(() => { __STATUS.photo = { start() {}, stop() {}, save() {}, progress: 1 }; __STATUS.ui.act.tool('photo'); __STATUS.ui.state.set({ photo: 'done' }); }),
  share: p => p.app(() => { __STATUS.ui.act.office('L05-10'); __STATUS.ui.act.setFit('L05-10', { layout: 'open' }); __STATUS.ui.act.tool('share'); }), quality: async p => { await p.app(() => { window.__STATS = { ms: 14.8, scale: .92, tris: 2130000, calls: 412 }; __STATUS.ui.act.tool('quality'); }); }, place: p => p.app(() => __STATUS.ui.act.tool('place')),
  light: p => p.app(() => { if (__STATUS.ui.state.get('form') !== 'desk') __STATUS.ui.act.tab('light'); __STATUS.store.set({ time: 15.5, weather: 'clouds', lights: 'on' }); }), more: p => p.app(() => { if (__STATUS.ui.state.get('form') !== 'desk') __STATUS.ui.act.tab('more'); }),
  inside: p => p.app(() => __STATUS.ui.act.enter('L05-10', 0)), insidefit: p => p.app(() => { const u = __STATUS.ui; u.act.enter('L05-10', 0); u.state.get('form') === 'desk' ? u.state.set({ start: true }) : u.act.tab('floors'); }), walk: p => p.app(() => __STATUS.ui.act.walk()),
  tour: async p => { await p.app(async () => { const c = __STATUS; c.ui.act.tour('arrival'); for (let i = 0; i < 50 && !c.nav.tour; i++) await new Promise(r => setTimeout(r, 100)); await c.nav.nextStep(); }); },
  lift: async p => { await p.app(async () => { const c = __STATUS; c.ui.act.walk('L00'); await new Promise(r => setTimeout(r, 400)); c.ui.state.set({ place: { level: 'L00', office: null, room: { kind: 'lobby' } }, lift: { level: 'L00', levels: c.levels.levels.map(l => l.id) } }); }); },
  hover: async p => { const { width: w, height: h } = p.viewportSize(); await p.mouse.move(w * .55, h * .4); await p.app(() => __STATUS.emit('hover', { level: 'L07', office: null, point: [30, 0, 32] })); },
  help: p => p.app(() => __STATUS.ui.act.sheet('help')), about: p => p.app(() => __STATUS.ui.act.sheet('about')), hint: p => p.app(() => __STATUS.ui.state.set({ hint: true })), hidden: p => p.app(() => __STATUS.ui.act.hide(true)), idle: p => p.app(() => { document.getElementById('ui').dataset.idle = 'soft'; }),
};
/** back to the state of a fresh page */
const RESET = () => {
  const c = window.__STATUS, u = c.ui.state; u.set({ start: false, end: null, tab: null, snap: 'half', sheet: null, hidden: false, big: false, viewIndex: 0, hoverLevel: null, hoverOffice: null, compare: {}, home: null, before: null, place: null, lift: null, shot: null, photo: 'idle', spp: 256, hint: false }); c.nav?.stopTour?.();
  c.store.set({ mode: 'orbit' }); c.store.set({ time: 19.35, level: null, office: null, layouts: {}, palettes: {}, cutaway: null, explode: 0, lights: 'auto', weather: 'clear', ev: 0 }); delete c.photo; delete document.getElementById('ui').dataset.idle; document.querySelector('.toasts').replaceChildren(); c.emit('hover', {}); document.activeElement?.blur?.();
};
const states = pick(a.state, Object.keys(S)), ses = await session({ real: !!a.real }); let n = 0;
try {
  for (const f of forms) for (const l of langs) {
    const [w, h] = SIZES[f], p = await ses.open({ w, h, lang: l, touch: f === 'port' || f === 'land', bg: a.bg || 'dusk', dpr: +(a.dpr || 1), params: a.params || '' });
    for (const st of states) try { await p.mouse.move(w * .5, h * .45); await p.app(RESET); await S[st]?.(p); await p.screenshot({ path: path.join(out, `${st}_${f}_${l}.png`) }); n++; } catch (e) { console.error(`${st}_${f}_${l}: ${String(e).slice(0, 600)}`); }
    await p.done();
  }
} finally { await ses.close(); }
console.log(`${n} pictures in ${out}`); if (ses.errors.length) { console.log([...new Set(ses.errors)].slice(0, 12).join('\n')); process.exitCode = 1; }
