// Plays the tours of tours.js: moves the camera, the time of day and the app state, announces captions (event 'tour'), and puts everything
// back when it ends or when the visitor takes over.
import { glide, lerp, sat, wrap } from './math.js';
import { buildTour, EASE, say, TOUR_LEVELS, TOURS } from './tours.js';

/** host: {view, travel(to, opts) → Promise<bool>, begin(), handover(), inside(view), lift(true) → close()} */
export function createPlayer({ ctx, world, host }) {
  const { store } = ctx, { view } = host; let c = null, seq = 0;
  const put = p => { if (p && Object.keys(p).length) store.set(p); }, step = () => c?.def.steps[c.i] || null;
  const info = (state, extra = {}) => { const s = step(), d = c.def; return { state, id: d.id, name_he: d.name_he, name_en: d.name_en, index: c.i, count: d.steps.length, step: s?.id, title_he: say(s?.title_he, world), title_en: say(s?.title_en, world), caption_he: say(s?.he, world), caption_en: say(s?.en, world), dur: s?.dur, playing: c.on, ...extra }; };
  function setTime(s, u) { if (s.time) { const t = Math.round(lerp(s.time[0], s.time[1], u) * 500) / 500; if (store.get('time') !== t) store.set({ time: t }); } }
  function cues(s, u) { while (s.layouts && c.cue < s.layouts.length && u >= s.layouts[c.cue][0]) { const [, l, p] = s.layouts[c.cue++]; c.fit = s.office; store.merge('layouts', { [s.office]: l }); store.merge('palettes', { [s.office]: p }); } }
  /** undo what the tour changed in the model; the time of day stays */
  function restore(k) { if (k.lift) setTimeout(k.lift, 2500); const b = k.before, p = { explode: b.explode, cutaway: null }; if (k.fit) for (const m of ['layouts', 'palettes']) { const q = { ...store.get(m) }; if (k.fit in b[m]) q[k.fit] = b[m][k.fit]; else delete q[k.fit]; p[m] = q; } put(p); }
  async function go(i) {
    const k = c; if (!k) return false; if (i >= k.def.steps.length) return end('end'); i = Math.max(0, i); const s = k.def.steps[i], a = s.track.at(0, {}), my = ++k.go; k.i = i; k.t = 0; k.cue = 0; k.moving = true;
    const far = Math.hypot(a.x - view.x, a.y - view.y, a.z - view.z), same = far < .35 && Math.abs(wrap(a.az - view.az)) < .06 && Math.abs(a.el - view.el) < .06, room = v => { const d = host.inside(v); return d && d.id !== 'L11'; }; ctx.emit('tour', info('step'));
    if (same) put(s.set); else { const hard = s.cut && (room(view) || room(a)), t0 = store.get('time'), t1 = s.time?.[0]; if (!hard) put(s.set); await host.travel({ ...a, focus: null }, { cut: hard, tour: true, mid: hard ? () => { put(s.set); if (t1) store.set({ time: t1 }); } : null, tick: !hard && t1 ? p => setTime({ time: [t0, t1] }, p) : null }); if (c !== k || k.go !== my) return false; }
    if (s.office) { k.fit = s.office; } k.moving = false; return true;
  }
  function end(state) { const k = c; if (!k) return false; const d = info(state); c = null; seq++; restore(k); ctx.emit('tour', d); host.handover({}, true); return true; }
  return {
    list: TOURS.map(({ id, name_he, name_en, about_he, about_en, icon, steps }) => ({ id, name_he, name_en, about_he, about_en, icon, steps: steps.map(({ id, title_he, title_en, he, en, dur }) => ({ id, title_he: say(title_he, world), title_en: say(title_en, world), caption_he: say(he, world), caption_en: say(en, world), dur })) })),
    get on() { return !!c; }, get now() { return c ? { ...info(c.on ? 'play' : 'pause'), progress: sat(c.t / (step()?.dur || 1)), moving: c.moving } : null; },
    async start(id, i = 0) {
      if (!TOURS.some(t => t.id === id)) return false; if (c) { const k = c; c = null; restore(k); } const my = ++seq; await Promise.all((TOUR_LEVELS[id] || []).map(l => world.level(l))); if (my !== seq) return false; const def = buildTour(world, id); if (!def) return false;
      const g = store.get(); c = { def, i: 0, t: 0, cue: 0, on: true, moving: true, go: 0, fit: null, lift: null, before: { layouts: g.layouts || {}, palettes: g.palettes || {}, explode: 0 } }; host.begin(def); put({ cutaway: null, explode: 0, office: null, level: null }); return go(i);
    },
    /** where the camera will be in `t` seconds */
    ahead(t, out) { const s = step(); if (!s) return Object.assign(out, view); return s.track.at(glide(sat((c.t + (c.on ? t : 0)) / s.dur), EASE), out); },
    stop() { return end('stop'); }, pause(on = c?.on) { if (!c) return; c.on = !on; ctx.emit('tour', info(c.on ? 'play' : 'pause')); }, next() { return c && go(c.i + 1); }, prev() { return c && go(c.t > 2.5 ? c.i : c.i - 1); }, go,
    update(dt) { if (!c || c.moving) return; const s = step(); if (c.on) c.t += dt; const u = sat(c.t / s.dur); s.track.at(glide(u, EASE), view); view.focus = null; setTime(s, u); cues(s, u); if (s.door === 'elevator' && u > .74 && !c.lift) c.lift = host.lift(true); if (s.endSet && s.under && view.z < world.byId[s.under].ffl + world.ceil - .2) put(s.endSet); if (u >= 1) { put(s.endSet); go(c.i + 1); } },
    /** put the camera (and the model) where a tour is after `t` seconds – for stills and tests */
    async pose(id, t) { await Promise.all((TOUR_LEVELS[id] || []).map(l => world.level(l))); const def = buildTour(world, id); if (!def) return null; let i = 0; while (i < def.steps.length - 1 && t > def.steps[i].dur) t -= def.steps[i++].dur; const s = def.steps[i], u = sat(t / s.dur), st = {}; for (let k = 0; k <= i; k++) Object.assign(st, def.steps[k].set, k < i ? def.steps[k].endSet : null); put({ ...st, ...(s.time ? { time: lerp(...s.time, u) } : {}) }); return { ...s.track.at(glide(u, EASE), {}), focus: null, step: s.id }; },
  };
}
