// Performance test inside the viewer. The visitor's own machine follows three fixed ways in the light of the opening view (round the building, through the lobby, a turn in an
// office), then the view rests; the times between the pictures tell how it copes. Everything stays on the device: it is shown, copied by hand, or read by
// tests from window.__BENCH. ?bench=0.2 shortens every part. Below: 1. arithmetic without a page (test/benchmark.mjs)  2. the run  3. what is shown
import { h, clamp, mem } from './dom.js';
import { icon } from './icons.js';
import { heading } from './controls.js';
import { t, num, ltr } from './i18n.js';
import { cardOf } from './rays.js';
import { DEFAULTS } from '../core/store.js'; import { lean, snug, tight } from '../core/quality.js'; import { FAST, HOLD } from '../core/ladder.js';

// --- 1. arithmetic ------------------------------------------------------------------------------------------------------------------------------
/** seconds of a part: warm-up (already moving, not counted), movement; rest at the end */
export const LAST = { one: [1, 5, 2], all: [1, 3, 2] };
export const STEPS = ['low', 'medium', 'high', 'ultra'].slice(0, tight ? 1 : snug ? 2 : 4);
const RATES = [24, 25, 30, 48, 50, 60, 72, 75, 85, 90, 100, 120, 144, 165, 175, 180, 200, 240, 280, 300, 360, 480, 500], add = l => l.reduce((a, b) => a + b, 0);

/** refresh rate of the screen (Hz) out of the times between frames in which next to nothing was drawn; null = cannot be told */
export function refreshOf(gaps) {
  const l = gaps.filter(g => g > 1).sort((a, b) => a - b); if (l.length < 6) return null; const base = l[Math.floor(l.length / 10)], near = l.filter(g => g < base * 1.4), hz = 1000 * near.length / add(near); // a late frame takes two refreshes
  const known = RATES.reduce((a, b) => (Math.abs(b - hz) < Math.abs(a - hz) ? b : a)), r = Math.abs(known / hz - 1) < .016 ? known : Math.round(hz); return r >= 20 && r <= 1000 ? r : null;
}

/** what one part comes to. frames: [{ gap: ms since the frame before, gpu, rayGpu: ms of the graphics card (0 = unknown), rays: of this frame, perPixel, drawn: [w, h], canvas: [w, h],
 *  open: files were arriving, rung: [number from below, how many there are, its quality] of the automatic quality }], goal: frames a second to aim at, hz: refresh rate of the screen.  fps = frames / time, low = the slowest hundredth of the frames as frames a second,
 *  late = share that took longer than one and a half times what a frame may take, long = the same for one and a half refreshes; up to 60 Hz the two are the same */
export function tally(frames, goal = 60, hz = null) {
  const n = frames.length; if (!n) return null; const gaps = frames.map(f => f.gap), ms = add(gaps), down = [...gaps].sort((a, b) => b - a), few = Math.max(1, Math.round(n / 100)), share = f => frames.filter(f).length / n;
  const mean = k => { const l = frames.map(f => f[k]).filter(v => v > 0); return l.length ? add(l) / l.length : 0; }, usual = k => { const c = new Map(); let best = null, m = 0; for (const f of frames) { const v = f[k]; if (!v) continue; const q = (c.get(`${v}`) || 0) + 1; c.set(`${v}`, q); if (q > m) { m = q; best = [...v]; } } return best; };
  return { frames: n, seconds: ms / 1000, fps: 1000 * n / ms, low: 1000 * few / add(down.slice(0, few)), worst: down[0], late: share(f => f.gap > 1500 / goal), long: share(f => f.gap > 1500 / (hz || 60)), gpu: mean('gpu'), rayGpu: mean('rayGpu'),
    perPixel: add(frames.map(f => f.perPixel || 0)) / n, rays: 1000 * add(frames.map(f => f.rays || 0)) / ms, drawn: usual('drawn'), canvas: usual('canvas'), rung: usual('rung'), open: share(f => f.open) };
}

/** plain name and version of the browser */
export function browserOf(n = globalThis.navigator) {
  const b = n?.userAgentData?.brands?.find(q => !/not.a.brand|chromium/i.test(q.brand)); if (b) return `${b.brand} ${b.version}`;
  for (const [r, name] of [[/Edg(?:e|A|iOS)?\/(\d+)/, 'Microsoft Edge'], [/OPR\/(\d+)/, 'Opera'], [/SamsungBrowser\/(\d+)/, 'Samsung Internet'], [/(?:Firefox|FxiOS)\/(\d+)/, 'Firefox'], [/(?:Chrome|CriOS)\/(\d+)/, 'Chrome'], [/Version\/([\d.]+).*Safari/, 'Safari']]) { const m = r.exec(n?.userAgent || ''); if (m) return `${name} ${m[1]}`; } return '';
}
/** frames a second that the automatic quality holds, never more than the screen can show */ export const goalOf = hz => Math.min(hz || 60, HOLD);
/** what follows from the parts in motion. rows: [{ id, ...tally() }], quality: the one in use, auto: nobody has picked it. suggest: { quality: 'auto' } or { rays: 'auto' } or null, because the automatic quality finds by itself what fits; why: room | slow | dense |
 *  lightest | auto; brake: 'other' = the graphics card is not what the frames wait for */
export function verdict({ rows, quality, goal, auto = false, dense = false }) {
  const slow = rows.reduce((a, b) => (b.fps < a.fps ? b : a)), i = STEPS.indexOf(quality), card = rows.every(r => r.gpu > 0) ? Math.max(...rows.map(r => r.gpu)) : 0, v = { ok: slow.fps >= goal * .95, worst: slow.id, fps: slow.fps, even: rows.every(r => Math.round(r.fps) === Math.round(slow.fps)), suggest: null, why: '', brake: '' };
  if (v.ok) { if (!auto && i >= 0 && i < STEPS.length - 1 && (card ? card < 500 / goal : slow.fps >= FAST)) { v.suggest = { quality: 'auto' }; v.why = 'room'; } return v; }
  if (slow.gpu > 0 && slow.gpu < 700 / goal) v.brake = 'other'; // measured against the time a frame may take: one that just misses a refresh waits for the next
  if (dense && !auto) { v.suggest = { rays: 'auto' }; v.why = 'dense'; } else if (auto ? slow.rung?.[0] > 1 : i > 0) { v.why = auto ? 'auto' : 'slow'; if (!auto) v.suggest = { quality: 'auto' }; } else v.why = 'lightest'; return v;
}
/** all qualities were measured: the best one that reaches the goal everywhere, else the fastest. sets: [{ quality, rows }] from low to ultra, now: the one that is picked */
export function choose(sets, now, goal) {
  const l = sets.map(s => ({ ...verdict({ rows: s.rows, quality: s.quality, goal }), quality: s.quality })), good = l.filter(v => v.ok).at(-1), pick = good || l.reduce((a, b) => (b.fps > a.fps ? b : a));
  return { ok: !!good, best: pick.quality, worst: pick.worst, fps: pick.fps, even: pick.even, suggest: pick.quality === now || now === 'auto' ? null : { quality: 'auto' }, why: good ? 'best' : 'none', brake: good ? '' : pick.brake };
}

// --- 2. the run ---------------------------------------------------------------------------------------------------------------------------------
const STOP = Symbol('stopped'), D = Math.PI / 180, MODEL = ['time', 'weather', 'lights', 'ev', 'quality', 'cutaway', 'explode', 'level', 'office'], SHOWN = ['start', 'end', 'tab', 'snap', 'big', 'home', 'before', 'viewIndex', 'shot'];
const ease = u => u * u * (3 - 2 * u), mix = (a, b, u) => a + (b - a) * u, dirOf = v => [Math.cos(v.az) * Math.cos(v.el), Math.sin(v.az) * Math.cos(v.el), Math.sin(v.el)], pick = (o, keys) => Object.fromEntries(keys.map(k => [k, o[k]]));
const toward = (e, l, fov) => ({ x: e[0], y: e[1], z: e[2], az: Math.atan2(l[1] - e[1], l[0] - e[0]), el: Math.atan2(l[2] - e[2], Math.hypot(l[0] - e[0], l[1] - e[1])), fov });

/** a quarter round the front of the building, u 0..1: from the air down to the street, over what stands around it. world: { house, midZ, ground, rise }. The distances are those of a house that is 45 m high and as far from its middle to its farthest corner; others are seen from as near as their size allows */
export function round(u, world) {
  const { extent: { c, r: far }, roofAt } = world.house, mid = world.midZ ?? roofAt * .46, step = v => Math.max(.4, Math.round(v / 45 * 20) / 20), k = step(far), up = step(roofAt), a = mix(290, 214, u) * D, r = mix(106, 93, ease(u)) * k, x = c[0] + Math.cos(a) * r, y = c[1] + Math.sin(a) * r, free = world.rise ? world.ground(x, y) + world.rise(x, y) : 0;
  return toward([x, y, Math.max(mix(46, 8, ease(u)) * up, 5, free)], [c[0] + mix(1, -13, u) * k, c[1] + mix(-2, -5, u) * k, mid + mix(3, 1, u)], 46);
}
/** the three ways [{ id, view(u) }] with u 0..1 and view = { x, y, z, az, el, fov } as navigation counts them. Through the lobby on the checked track of the tour that takes a lift there, without one a turn where one comes in; in the office
 *  that data/building.json names (`bench`), else in one of the usual storey. What the building does not have is left out */
export async function ways(ctx) {
  const world = ctx.nav?.debug?.world, house = world?.house || ctx.house, S = Object.values(ctx.shots || {}).filter(s => s?.eye && s.group === 'inside'), { buildTour, entrance, levelsOf, lobbyView, roomView } = await import('../nav/tours.js').catch(() => ({})), pan = (v, by) => u => ({ ...v, az: v.az + by * (1 - u) }), still = (s, by) => (s ? pan(toward(s.eye, s.look, s.fov), by) : null), G = house.ground?.id; let hall = null, room = null;
  try {
    const l = world.offices.filter(o => o.views?.length && o.poly), own = l.find(o => o.id === house.facts.bench), usual = l.filter(o => o.level === house.levels[house.at.typical]?.id), id = (own || usual[usual.length >> 1] || l[0])?.id, lift = s => s.door === 'elevator' && [s.track].flat().some(t => t?.level === G), def = ctx.nav.tours?.find(t => t.steps?.some(lift));
    await Promise.all([...new Set([G, id && world.office(id).level, ...(def ? levelsOf(world, def) : [])])].filter(Boolean).map(v => world.level(v))); const track = def && buildTour(world, def)?.steps.find(s => s.id === def.steps.find(lift).id)?.track; if (track) hall = u => track.at(u, {}); const a = !hall && G && entrance(world), v = a && lobbyView(world, a), z = world.street?.ffl || 0; if (v) hall = pan(toward([...v.p, z + 1.65], [v.look[0], v.look[1], z + v.look[2]], 62), 60 * D);
    const q = id && roomView(world, id), out = q?.office.views?.[0]; if (q) room = { x: q.x, y: q.y, z: q.z, az: (out?.look_bearing_plan_deg ?? -90) * D, el: -.03, fov: 66 };
  } catch { /* no plan data: the fixed views do */ }
  return [{ id: 'outside', view: u => round(u, world || { house }) }, { id: 'lobby', view: hall || still(S.find(s => s.level === G && !s.office), 60 * D) }, { id: 'office', view: room ? pan(room, 270 * D) : still(S.find(s => s.office), 60 * D) }].filter(w => w.view); // the turn ends at the window
}

export function createBenchmark(app) {
  const { ctx, store, ui, cam } = app, speed = clamp(+ctx.params?.get?.('bench') || 1, .01, 10), brief = Math.min(1, speed); let run = null, home = Promise.resolve(), asked = false;
  /** seconds since the page was called: first picture, and everything that the first view needs */ const load = { first: 0, all: 0 }; let still = 0; ctx.events?.addEventListener?.('ready', () => { load.first = performance.now() / 1000; }, { once: true });
  const loading = () => { if (load.all || !load.first) return; const now = performance.now() / 1000; if (ctx.assets?.pending > 0) still = 0; else if (!still) still = now; else if (now - still > 1) load.all = still; };
  const nav = () => ctx.nav?.debug || {}, rays = () => ctx.rtfx?.stats || {}, passes = () => ctx.pipeline?.stats, show = patch => ui.set({ bench: { ...ui.get('bench'), ...patch } });

  /** once per frame, with the time that the browser gives to every callback of a frame */
  function tick(ts) {
    const r = run, n = ctx.pace?.count; if (!r) return; r.raf = requestAnimationFrame(tick); if (n !== undefined && n === r.count) return; r.count = n; /* phones: no picture was drawn, the card was busy (core/pace.js) */ const gap = r.at === null ? 0 : ts - r.at; r.at = ts;
    const p = passes(); if (p) { const on = r.clock === 'passes' || (r.clock && !(rays().step >= 0)); if (on && !p.profile) for (const k in p.gpu) delete p.gpu[k]; p.profile = on || r.profile; } // see card()
    r.each?.(ts, gap);
  }
  /** ms of the graphics card for a picture. The clock of the ray module goes first: density and resolution are steered by it, and it stands still while the passes are timed. Those are only used where no rays run */
  const card = () => { const q = rays(), p = passes(); return p?.profile ? { gpu: add(Object.values(p.gpu)), rayGpu: 0 } : q.step >= 0 ? { gpu: q.frame || 0, rayGpu: q.gpu || 0 } : { gpu: 0, rayGpu: 0 }; };
  const note = gap => { const q = rays(), s = window.__STATS || {}; return { gap, ...card(), rays: q.raysPerFrame || 0, perPixel: q.perPixel || 0, drawn: s.drawn, canvas: s.canvas, rung: ctx.ladder?.on ? [ctx.ladder.n, ctx.ladder.of, ctx.ladder.rung.group] : null, open: ctx.assets?.pending > 0 }; };
  /** lets frames go by until each(ms since the first, gap) is content */
  const until = (r, each) => Promise.race([r.halt, new Promise(ok => { let from = null; r.each = (ts, gap) => { if (from === null) from = ts; else if (each(ts - from, gap)) { r.each = null; ok(); } }; })]);

  /** the screen alone: for half a second the last picture is shown again and again and the scene is not drawn. While it is, a slow machine looks like a slow screen */
  async function refresh(r) {
    const p = ctx.pipeline || {}, was = p.source, own = !was && p.targets?.output, gaps = []; if (own) p.source = own;
    try { await until(r, (ms, gap) => { gaps.push(gap); return (ms > 500 && gaps.length > 24) || ms > 1500 * brief + 200; }); } finally { if (own && p.source === own) p.source = was; } return refreshOf(gaps.slice(3));
  }
  /** until the files of the place have arrived and nothing is being put together (ctx.assets counts both); the ray tracer asks for a new room a moment later */
  async function ready(r) { let from = 0, n = 0; await until(r, ms => { if (ctx.assets?.pending > 0 || ctx.ladder?.waiting /* for the shaders of another quality */) { from = n = 0; if (ui.get('bench').state !== 'load') show({ state: 'load' }); } else { n++; from ||= ms; } return (n > (speed < 1 ? 2 : 8) && ms - from > 600 * brief) || ms > 60000; }); }

  /** a view for this frame, through the lens of navigation */
  function aim(v) {
    const { rig, world: w } = nav(); if (!rig?.apply) { const n = dirOf(v), e = [v.x, v.y, v.z]; ctx.setCam?.(e, e.map((c, i) => c + n[i] * 10), v.fov); return; }
    const d = w?.inside?.(v.x, v.y, v.z), low = d ? d.ffl : w?.ground?.(v.x, v.y) ?? 0; rig.apply({ ...v, focus: null }, { firstPerson: ctx.nav.mode === 'walk', ground: Math.max(0, v.z - low), near: d ? .1 : 1 }, 1e-9);
  }
  const place = () => { const v = nav().view; return v ? { x: v.x, y: v.y, z: v.z, az: v.az } : null; }, gone = (a, b) => !a || Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z) > .3 || Math.abs(Math.sin((a.az - b.az) / 2)) > .02;
  /** another place, behind the dark veil of navigation: mode, floor and lamps follow as on a visit. Until it is dark the view before stays */
  async function go(r, way) {
    const v = way.view(0), n = dirOf(v), eye = [v.x, v.y, v.z]; r.u = 0; r.next = way; r.leave = place(); await Promise.race([r.halt, ctx.nav?.setPose?.({ eye, look: eye.map((c, i) => c + n[i] * 10), fov: app.fitFov?.(v.fov, innerWidth / innerHeight) ?? v.fov })]); r.leave = null; r.way = way;
  }
  /** ms of the graphics card for every pass. Only the pipeline can time them, and the clock of the rays stands still meanwhile: so after the counted part, with the camera moving on (back a little) or resting on */
  async function split(r, moving) { const u = r.u, most = 600 * brief; let n = 0; r.clock = 'passes'; await until(r, ms => { if (moving) r.u = u - .1 * Math.min(1, ms / most); return ++n > 3 && ms > most; }); r.clock = false; return Object.fromEntries(Object.entries(passes()?.gpu || {}).filter(q => q[1] > 0)); }
  const row = (id, l, split, goal, hz) => { const o = { id, ...tally(l, goal, hz), passes: split }; o.gpu ||= add(Object.values(split)); return o; };
  /** one part in motion. Machines that need seconds for a frame still see the whole way */
  async function ride(r) {
    const [warm, move] = LAST[r.kind].map(s => s * speed * 1000), all = warm + move, l = []; let n = 0; r.clock = true; show({ state: 'run', sec: all / 1000 });
    await until(r, (ms, gap) => { r.u = Math.min(1, ms / all, ++n / 5); if (ms - gap >= warm - 1) l.push(note(gap)); return ms >= all && l.length > 2; }); return [l, await split(r, true)];
  }
  async function calm(r) {
    const wait = 400 * brief, all = wait + LAST[r.kind][2] * speed * 1000, l = []; r.u = 1; r.clock = true; show({ part: 'rest', state: 'run', sec: all / 1000 }); await until(r, (ms, gap) => { if (ms - gap >= wait - 1) l.push(note(gap)); return ms >= all && l.length > 2; }); return [l, await split(r, false)];
  }

  /** hours, floor, office, camera and panels as they were */
  function back(r, keep) {
    const { level, office, ...model } = keep.model, home = () => ctx.nav?.setPose?.(keep.pose); store.set(model); r.leave = place(); r.next = null; home(); store.set({ level, office }); const there = home(); // asked twice: a floor that is chosen again would start a flight to its usual view
    if (!ctx.nav?.setPose && keep.pose) { r.way = null; ctx.setCam?.(keep.pose.eye, keep.pose.look, keep.pose.fov); } ui.set({ bench: null, ...keep.shown }); cam.spin = keep.spin;
    return Promise.race([Promise.resolve(there).then(() => { if (keep.mode === 'walk' && store.get('mode') === 'office') { ctx.nav.enterWalk?.(); store.set({ office }); ui.set(keep.shown); } }), new Promise(f => setTimeout(f, 6000))]);
  }

  const self = {
    /** the last result, and what `kind` of test runs now */ result: null, get running() { return run ? run.kind : null; },
    /** kind: one | all → the result, null when it was stopped or cannot run */
    async start(kind = 'one') {
      if (asked || ctx.deterministic || (run && !run.over)) return null; if (ui.get('photo') === 'running') { app.toast(t('bench.photo')); return null; } ui.set({ sheet: null }); asked = true; await home; asked = false; // the camera may still be on its way back
      let no = null; const r = run = { kind, at: null, raf: 0, each: null, way: null, next: null, leave: null, u: 0, clock: false, profile: !!passes()?.profile, over: '', halt: new Promise((_, f) => { no = f; }) }, s = store.get(), quality = (ctx.ladder?.on && ctx.ladder.rung.group) || ctx.quality?.name || 'high', dense = s.rays === 'dense' && !!ctx.rtfx?.stats;
      const keep = { pose: cam.pose(), mode: s.mode, spin: cam.spin, model: pick(s, MODEL), shown: pick(ui.get(), SHOWN) }, away = () => document.hidden && r.stop('away'), lost = () => r.stop('fail'); r.halt.catch(() => {}); r.stop = why => { if (!r.over) { r.over = why; r.each = null; no(STOP); } };
      document.addEventListener('visibilitychange', away); ctx.canvas?.addEventListener('webglcontextlost', lost); window.__BENCH = null; ui.set({ bench: { kind, part: '', state: 'screen', quality: '', done: 0, of: 1, sec: 0 } }); app.clock.stop(); if (s.mode === 'tour') cam.stopTour(); cam.spin = false; if (kind === 'all') ctx.ladder?.hold(true, true); /* the best rung of every quality; otherwise the automatic quality works on, as on a visit */ r.raf = requestAnimationFrame(tick); let out = null;
      try {
        const hz = await refresh(r), list = await Promise.race([r.halt, ways(ctx)]), goal = goalOf(hz), sets = (kind === 'all' ? STEPS : [quality]).map(q => ({ quality: q, rows: [], rest: null }));
        store.set({ time: ctx.shots?.[app.data?.first]?.time ?? DEFAULTS.time, weather: 'clear', lights: 'auto', ev: 0, level: null, office: null, cutaway: null, explode: 0 });
        for (const [i, way] of list.entries()) {
          show({ part: way.id, state: 'go', done: 0, of: sets.length, sec: 0 }); await go(r, way);
          for (const [k, set] of sets.entries()) {
            if (kind === 'all') { r.u = 0; store.set({ quality: set.quality }); ctx.pipeline?.history?.reset?.(); } show({ part: way.id, state: 'go', quality: kind === 'all' ? set.quality : '', done: k }); await ready(r); set.rows.push(row(way.id, ...await ride(r), goal, hz));
            if (i === list.length - 1) set.rest = row('rest', ...await calm(r), goal, hz);
          }
        }
        const auto = keep.model.quality === 'auto', facts = { name: app.data?.name() || '', kind, speed, card: cardOf(ctx.renderer), browser: browserOf(), screen: globalThis.screen?.width > 0 ? [globalThis.screen.width, globalThis.screen.height] : null, ratio: globalThis.devicePixelRatio || 1, load: { ...load, start: globalThis.__START ? { ...globalThis.__START } : null }, quality, auto, rays: ctx.rtfx?.stats ? s.rays : 'none', version: ctx.version && ctx.version.why !== 'phone' ? { fast: ctx.version.fast, speed: ctx.version.speed } : null, hz, goal, canvas: kind === 'one' ? sets[0].rows[0].canvas : null };
        out = kind === 'all' ? { ...facts, sets, ...choose(sets, keep.model.quality, goal) } : { ...facts, parts: [...sets[0].rows, sets[0].rest], ...verdict({ rows: sets[0].rows, quality, goal, auto, dense }) }; self.result = out; window.__BENCH = { ...plain(out), sentence: sentence(out) };
        r.over = 'done';
      } catch (e) { if (e !== STOP) { r.over = 'fail'; ctx.report?.('ui.benchmark', e); } }
      cancelAnimationFrame(r.raf); r.each = null; if (passes()) passes().profile = r.profile; document.removeEventListener('visibilitychange', away); ctx.canvas?.removeEventListener('webglcontextlost', lost);
      ctx.ladder?.hold(false); home = back(r, keep).then(() => { if (run === r) run = null; }); document.querySelector('#ui [data-k=bench]')?.focus({ preventScroll: true }); if (out) app.act.sheet('bench'); else app.toast(t(r.over === 'away' ? 'bench.away' : r.over === 'fail' ? 'bench.fail' : 'bench.ended')); return out;
    },
    stop(why = 'user') { run?.stop(why); },
    /** every frame, after navigation has placed its own camera */
    update() { loading(); const r = run; if (!r) return; if (r.leave && gone(place(), r.leave)) { r.leave = null; r.way = r.next; } if (r.way) aim(r.way.view(r.u)); },
  };
  return self;
}
/** as JSON, with a sensible number of digits */
const plain = o => JSON.parse(JSON.stringify(o, (_, v) => (typeof v === 'number' ? +v.toFixed(3) : v)));

// --- 3. what is shown ---------------------------------------------------------------------------------------------------------------------------
const size = s => (s ? ltr(`${s[0]} × ${s[1]}`) : '–'), q = name => t(`q.${name}`), rate = v => num(v, v < 10 ? 1 : 0); // frames a second
/** the result in one plain sentence */
export function sentence(R) {
  const n = rate(R.fps), part = t(`bench.${R.worst}`), next = R.suggest && (R.suggest.rays ? t('bench.tryRays') : t('bench.try', { q: q(R.suggest.quality) }));
  if (R.kind === 'all') return R.ok ? t('bench.best', { q: q(R.best), n: num(R.goal) }) : `${t('bench.none', { q: q(R.best), n: num(R.goal) })} ${t('bench.slow', { part, n })}`;
  if (R.ok) return `${t(R.even ? 'bench.same' : 'bench.least', { n })}${next ? `. ${t('bench.room', { q: q(R.suggest.quality) })}` : ''}`; return `${t('bench.slow', { part, n })}${next || ''}`;
}
/** [label, value] of everything that is known about a part, beside the frames a second. At rest frames are meant to take longer, so none is late */
function details(p, R) {
  return [p.rung && [t('quality'), t('q.step', { q: q(p.rung[2]), n: p.rung[0], of: p.rung[1] })], [t('bench.low'), rate(p.low)], p.id !== 'rest' && [t('bench.late'), `${num(p.late * 100, 1)}%`], p.id !== 'rest' && R.hz > R.goal * 1.1 && [t('bench.long'), `${num(p.long * 100, 1)}%`], p.gpu > 0 && [t('bench.gpu'), t(p.rayGpu > 0 ? 'bench.msRays' : 'bench.ms', { a: num(p.gpu, 1), b: num(p.rayGpu, 1) })], p.drawn && [t('bench.drawn'), t('bench.of', { a: size(p.drawn), b: size(p.canvas) })],
    p.perPixel > 0 && [t('bench.perPixel'), num(p.perPixel, 2)], p.rays > 0 && [t('bench.mrays'), num(p.rays / 1e6, p.rays < 1e7 ? 1 : 0)]].filter(Boolean);
}
/** how long the start took, in seconds after the page was opened. main.js keeps the steps in window.__START; one that is missing was not finished when the test ended */
const begin = l => {
  const first = l?.start?.picture || l?.first, sec = a => t('bench.sec', { a: num(a, 1) }); if (!(first > 0)) return ''; const steps = l.start ? ['modules', 'files', 'shaders'].map(k => `${t(`bench.step.${k}`)} ${l.start[k] > 0 ? sec(l.start[k]) : t('bench.step.open')}`).join(', ') : '';
  return `${sec(first)}${steps && ` (${steps})`}${l.all > 0 ? `, ${t('bench.step.all', { a: num(l.all, 1) })}` : ''}`;
};
const facts = R => [R.card && [t('q.card'), R.card === 'soft' ? t('q.soft') : ltr(R.card)], R.version && [t('version'), [t(R.version.fast ? 'version.fast' : 'version.full'), R.version.speed > 0 && ltr(`${num(R.version.speed, 1)} TFLOPS`)].filter(Boolean).join(', ')], R.browser && [t('bench.browser'), ltr(R.browser)], R.kind === 'one' && [t('quality'), R.auto ? q('auto') : q(R.quality)], R.kind === 'one' && R.rays !== 'none' && [t('rays'), t(`rays.${R.rays}`)], [t('bench.screen'), [R.screen && size(R.screen), R.ratio && t('bench.ratio', { n: num(R.ratio, 2) }), R.hz && ltr(`${R.hz} Hz`)].filter(Boolean).join(', ') || t('bench.unknown')], R.canvas && [t('bench.canvas'), size(R.canvas)], begin(R.load) && [t('bench.start.time'), begin(R.load)]].filter(Boolean).map(([k, v]) => [k[0].toUpperCase() + k.slice(1), v]);
/** the result as text for a chat */
export function report(R) {
  const line = p => `${t(`bench.${p.id}`)}: ${t('bench.fps', { n: rate(p.fps) })} | ${[...details(p, R), ...split(p)].map(([k, v]) => `${k}: ${v}`).join(' | ')}`, split = p => { const l = Object.entries(p.passes || {}).filter(q => q[1] >= .05); return l.length ? [[t('bench.passes'), ltr(l.map(([k, v]) => `${k === 'afterPrepass' ? 'rays' : k} ${num(v, 1)}`).join(', '))]] : []; }; // the passes keep the names of the renderer; the rays run after the prepass
  return [[R.name, t('bench')].filter(Boolean).join(' – '), ...facts(R).map(([k, v]) => `${k}: ${v}`), ...(R.kind === 'all' ? R.sets.flatMap(s => ['', `${t('quality')}: ${q(s.quality)}`, ...[...s.rows, s.rest].filter(Boolean).map(line)]) : ['', ...R.parts.map(line)]), '', sentence(R)].join('\n');
}
/** what else one should know about the result, the most important first */
function hints(R) {
  const rows = R.kind === 'all' ? R.sets.flatMap(s => s.rows) : R.parts.filter(p => p.id !== 'rest'), slow = rows.find(p => p.id === R.worst && p.fps === R.fps);
  return [R.card === 'soft' && t('bench.soft'), R.brake && slow && t('bench.brake', { a: num(slow.gpu, 1), b: num(1000 / slow.fps, 1) }), R.why === 'lightest' && t('bench.lightest'), R.why === 'auto' && !R.brake && t('bench.auto'), rows.some(p => p.open > .1) && t('bench.files'),
    R.card !== 'soft' && !rows.some(p => p.gpu > 0) && t('bench.nocard'), rows.some(p => p.late > 0) && t('bench.lateNote', { ms: num(1500 / R.goal, 1) })].filter(Boolean).slice(0, 4);
}

/** while the test runs: a card at the lower edge, the rest of the window ends the test. No glass and no script per frame, so that the card costs nothing */
export function benchLayer(app, S) {
  const { ui } = app, from = performance.now(), segs = new Map(['outside', 'lobby', 'office', 'rest'].map(id => [id, h('li', null, h('i', null, h('b')), h('span', null, t(`bench.${id}`)))])), line = h('p.bl-s'), box = h('div.bl-card', { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'blt', 'aria-describedby': 'blh' },
    h('div.bl-h', null, h('div', null, h('h2', { id: 'blt' }, t('bench')), line), h('button.btn.line.sm', { type: 'button', 'data-k': 'benchstop' }, icon('stop', 16), t('photo.stop'))), h('ol.bl-p', { 'aria-hidden': 'true' }, ...segs.values()), h('p.hint', { id: 'blh' }, t(app.touch() ? 'bench.tap' : 'bench.esc')));
  let said = '', now = null, last = 0; const full = {}, paint = () => {
    const b = ui.get('bench'); if (!b) return; const part = b.part ? t(`bench.${b.part}`) : '', what = b.state === 'screen' ? t('bench.checking') : t(b.state === 'load' ? 'bench.load' : b.state === 'go' ? 'bench.go' : 'bench.run', { part }), x = b.quality ? `${q(b.quality)} · ${what}` : what; if (line.textContent !== x) line.textContent = x;
    if (b.state !== 'go' && x !== said) { said = x; app.say(x); }
    if (now) { full[now] = (last + 1) / b.of; now = null; }
    for (const [id, li] of segs) { const bar = li.querySelector('b'), on = id === b.part; li.classList.toggle('on', on); bar.style.transition = 'none'; bar.style.transform = `scaleX(${full[id] || 0})`; if (on && b.state === 'run') { now = id; last = b.done; bar.getBoundingClientRect(); bar.style.transition = `transform ${b.sec}s linear`; bar.style.transform = `scaleX(${(b.done + 1) / b.of})`; } }
  };
  S.on(ui, 'bench', paint); paint(); const el = h('div.bl', { onclick: () => { if (performance.now() - from > 500) app.bench.stop(); } }, box); return el; // the second half of a double click on the start button does not count
}

/** the result */
export function benchSheet(app) {
  const { store, act } = app, R = app.bench.result, all = R.kind === 'all', told = h('p.hint.one', { role: 'status' }), text = report(R), box = h('textarea.bt', { readonly: true, dir: 'auto', rows: Math.min(12, text.split('\n').length + 1), 'aria-label': t('bench.text'), 'data-k': 'benchtext', hidden: true }), s = R.suggest; box.value = text;
  const copy = async () => { try { await navigator.clipboard.writeText(text); told.textContent = t('bench.copied'); } catch { box.hidden = false; box.focus(); box.select(); told.textContent = document.execCommand?.('copy') ? t('bench.copied') : t(app.touch() ? 'bench.hold' : 'bench.manual'); } };
  const set = s && h('button.btn', { type: 'button', 'data-k': 'benchset', onclick: () => { const [k, v] = Object.entries(s)[0]; store.set({ [k]: v }); mem.set(k, v); set.disabled = true; told.textContent = t(k === 'rays' ? 'bench.isRays' : 'bench.isSet', { q: q(v) }); } }, icon('check', 18), t(s.rays ? 'bench.setRays' : 'bench.set', { q: q(s.quality) }));
  const block = p => h('section.bp', { class: !R.ok && p.id === R.worst ? 'slow' : p.id === 'rest' ? 'calm' : null }, h('h3', null, t(`bench.${p.id}`)), h('p.bp-n', null, h('b', { dir: 'ltr' }, rate(p.fps)), h('span', null, t('q.fps'))), h('dl.kv', null, ...details(p, R).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v)))));
  const table = () => h('table.bq', null, h('caption.sr', null, t('bench.table')), h('thead', null, h('tr', null, h('th', { scope: 'col' }, t('quality')), ...R.sets[0].rows.map(p => h('th', { scope: 'col' }, t(`bench.${p.id}`))))), h('tbody', null, ...R.sets.map(l => h('tr', { class: l.quality === R.best ? 'best' : null }, h('th', { scope: 'row' }, q(l.quality), R.ok && l.quality === R.best && icon('check', 16)), ...l.rows.map(p => h('td', null, h('b', { dir: 'ltr' }, rate(p.fps)), h('small', null, t('bench.lowShort', { n: rate(p.low) }))))))));
  return { eb: 'PERFORMANCE', title: t('bench'), body: [h('p.verdict', null, sentence(R)), h('div.acts', null, set, h('button.btn', { class: set ? 'line' : null, type: 'button', 'data-k': 'benchcopy', onclick: copy }, icon('copy', 18), t('bench.copy')), h('button.btn.line', { type: 'button', 'data-k': 'benchagain', onclick: () => act.bench(R.kind) }, t('bench.again')), !all && h('button.txt', { type: 'button', 'data-k': 'benchmore', onclick: () => act.bench('all') }, t('bench.all'))), told, box,
    h('dl.bf', null, ...facts(R).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v)))), all ? table() : h('div.bps', null, ...R.parts.filter(Boolean).map(block)), h('ul.bn', null, ...hints(R).map(x => h('li', null, x)), h('li', null, t('bench.local')))] };
}

/** the group in the quality panel */
export function benchGroup(app, S) {
  const { act, ui } = app; if (app.ctx.deterministic) return []; const last = h('button.txt', { type: 'button', 'data-k': 'benchlast', onclick: () => act.sheet('bench') }, t('bench.last')), sync = () => { last.hidden = !app.bench.result; }; S.on(ui, 'bench', sync); sync();
  return [heading(t('bench')), h('p.hint', null, t(app.touch() ? 'bench.aboutTouch' : 'bench.about')), h('div.acts.bg', null, h('button.btn.line', { type: 'button', 'data-k': 'bench', onclick: () => act.bench('one') }, icon('play', 18), t('bench.start')), h('button.txt', { type: 'button', 'data-k': 'benchall', onclick: () => act.bench('all') }, t('bench.all')), last)];
}
