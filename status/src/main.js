// Boot + frame loop. Every feature lives in a module with `create(ctx)`; a missing or failing module is reported, never fatal.
import * as THREE from 'three';
import { createStore, DEFAULTS } from './core/store.js';
import { createAssets } from './core/assets.js';
import { direct, lean, tight, webkit } from './core/quality.js';
import * as guard from './core/guard.js'; import { brake } from './core/brake.js'; import { same } from './core/same.js'; import { placed } from './core/placed.js'; import { live, metal, phone, version, news } from './core/version.js';
import { createResolution, canvasSize } from './core/resolution.js'; import { createClimb } from './core/climb.js'; import { createPace } from './core/pace.js'; import { rehearsal } from './core/rehearsal.js';
import * as frames from './core/frames.js'; import { makeHouse, LIMITS } from './core/house.js';
import { G } from './render/globals.js';

const MODULES = [ // [key, path] – created in this order; `pipeline`, `materials`, `sky` must exist before the world
  ['pipeline', './render/pipeline.js'], ['materials', './render/materials.js'], ['sky', './render/sky.js'], ['instancer', './render/instancer.js'],
  ['rt', './rt/index.js'], ['rtfx', './render/rtfx.js'], ['building', './world/building.js'], ['interiors', './world/interiors.js'], ['site', './world/site.js'], ['people', './world/people.js'],
  ['nav', './nav/index.js'], ['photo', './rt/photo.js'], ['gpu', './gpu/index.js'], ['ui', './ui/index.js'], ['far', './world/far.js', true], // true: nobody waits for it; 20 MB of pictures must not hold up the controls
];
const without = k => MODULES.splice(MODULES.findIndex(m => m[0] === k), 1);
// The fast version (core/version.js) has no room for the ray hierarchy and what is built on it (with WebGPU it does: src/wg/rays); there the distance comes before the rooms, which are only opened when somebody goes in (quality.js)
if (lean) { for (const k of ['rtfx', 'photo', 'gpu']) without(k); const far = MODULES.pop(); MODULES.splice(MODULES.findIndex(m => m[0] === 'interiors'), 0, far); }
const Q = new URLSearchParams(location.search), num = s => s.split(',').map(Number);
for (const k of (Q.get('without') || '').split(',')) if (MODULES.some(m => m[0] === k)) without(k); // ?without=people,far: what does a part cost? (tools/iphone/triage.js)
const saved = k => { try { return localStorage.getItem(k); } catch { return null; } }; // storage can be blocked (embedded page, private window)
const boot = document.getElementById('boot'), problems = (window.__PROBLEMS = []);
const report = (k, e) => { problems.push(`${k}: ${e?.stack || e}`); console.error(`[${k}]`, e?.stack || e); };

/** a file that the start needs has not arrived, after all attempts: the page waits for the connection and starts again (index.html). soft: one part of the page, which opens without it if it never comes */
const cutOff = (e, soft) => !window.__READY && (e?.status >= 500 || e?.status === 429 || /load failed|failed to fetch|networkerror|network connection|importing a module script|dynamically imported module/i.test(e?.message || '')) && !!window.__LOST?.(`${e.message}`.slice(0, 90), false, soft);

/** a part of the program is under way: when nothing comes any more, the page starts again (index.html) */
const waits = p => { window.__WAITS = (window.__WAITS || 0) + 1; return p.finally(() => { window.__WAITS--; }); };

async function main() {
  window.__BEGAN = true;
  const canvas = document.getElementById('view'), broke = guard.begin(); guard.watch(canvas, { stop() { try { renderer.setAnimationLoop(null); } catch { /* lost before there was one */ } }, view: () => window.__STATUS?.modules.ui?.code?.(), ask() { const c = window.__STATUS, t = boot?.querySelector('.boot-text'); if (c?.modules.ui && window.__READY) c.emit('lost'); else { window.__FATAL = 'lost'; window.__AGAIN = guard.again; if (t) t.textContent = 'התצוגה התלת־ממדית נעצרה, טענו את הדף מחדש · the 3D view stopped, please reload'; } } }); if (broke > 3) { window.__FATAL = 'closed'; window.__AGAIN = guard.again; window.__STORY = guard.stories(); return; } /* even the lightest version was too much for this phone: ui/boot.js says so and offers another try */ if (phone && guard.ended && !guard.ended.rays) await new Promise(r => setTimeout(r, 1500)); /* the system takes back first what the closed page had */ if (tight) without('people'); if (broke > 2) without('far');
  const way = Q.get('wg') || (lean && metal ? '1' : '0'), wg = way === '2' || (way === '1' && guard.gpuHeld()) ? await (await waits(import('./wg/index.js'))).open(canvas, { report, why: t => (Q.has('wg') ? report('webgpu', t) : console.info('WebGPU:', t)) /* then WebGL draws */, fail: at => Q.get('wg') !== '2' && !Q.has('wgrec') && guard.dropGpu(at) }) : null; if (wg) guard.withGpu(wg.leave); else if (live.on && !Q.has('wg') && guard.gpuHeld()) { guard.withGpu(); if (guard.dropGpu('start')) return; } // the whole frame in WebGPU (src/wg/README.md); a phone that has asked for live rays and cannot open it starts again without them
  const renderer = new THREE.WebGLRenderer({ canvas, ...(wg ? { context: wg.gl } : {}), antialias: false, alpha: false, stencil: false, depth: false /* only finished pictures get here, the scene has its own depth and samples: Safari would keep 4 bytes a pixel for it and clear them for every picture */, powerPreference: 'high-performance', preserveDrawingBuffer: Q.has('shot') || Q.has('cam') });
  // Metal and Direct3D take what is `flat` in a triangle from its first corner, WebGL from the last one. So for every draw with such a value Safari writes the list of corners anew into a buffer of its own, as large as the largest list that was ever drawn,
  // and keeps them all (ANGLE, ProvokingVertexHelper.mm). With our 460 draws a picture the page took 1915 MB after three views in Safari 27.2; since it asks for the first corner, 791 after eleven (26 December 2026), and an iPhone closes a page
  // at 2048. Our values are those of a material, a room or a thing, so any corner will do, and WebGPU takes the first one, too. ?corner=last for comparisons
  if (!wg && Q.get('corner') !== 'last') { const e = renderer.getContext().getExtension('WEBGL_provoking_vertex'); e?.provokingVertexWEBGL(e.FIRST_VERTEX_CONVENTION_WEBGL); }
  if (!wg && Q.get('same') !== '0') same(renderer.getContext()); const sent = lean && Q.get('brake') !== '0' ? brake(renderer.getContext()) : null; renderer.debug.onShaderError = (g, p, vs, fs) => report('shader', [g.getProgramInfoLog(p), g.getShaderInfoLog(vs), g.getShaderInfoLog(fs)].filter(Boolean).join(' | ').slice(0, 900) || 'not linked'); renderer.debug.checkShaderErrors = !direct || Q.has('check'); /* four questions per program that wait for everything sent so far */ renderer.info.autoReset = false; renderer.autoClear = false; renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.NoToneMapping;
  wg?.join(renderer); if (lean && !wg) without('rt'); if (lean && wg && Q.get('paths') !== '0') MODULES.splice(MODULES.findIndex(m => m[0] === 'ui'), 0, ['gpu', './gpu/gate.js']); /* paths at rest: only the terms, the rest is loaded when it is wanted */ const assets = createAssets(renderer);
  const [file, shots, matDefs, offices, frameDef, facts] = await Promise.all([assets.json('data/levels.json'), assets.jsonOpt('data/shots.json', {}), assets.json('data/materials.json'), assets.jsonOpt('data/offices.json', []), assets.jsonOpt('data/frames.json', {}), assets.jsonOpt('data/building.json', null)]);
  const house = makeHouse({ levels: file, frames: frameDef, building: facts, offices }), levels = { ...file, levels: house.levels }; frames.face(house.bearing); if (house.n > LIMITS.levels) throw Object.assign(new Error(`This building has ${house.too[0]}.`), { plain: true }); if (house.too.length) report('house', house.too.join('; '));
  const hand = saved(house.key('quality')), chosen = hand === 'low' ? hand : broke <= guard.BASE && (phone && /high|ultra/.test(hand) ? 'medium' /* there is nothing above it on phones */ : hand), tier = Q.get('q') || (guard.weak() && chosen !== 'low' ? 'medium' : chosen) || 'auto';
  const store = createStore({ ...DEFAULTS, lang: Q.get('lang') || saved(house.key('lang')) || house.facts.lang || DEFAULTS.lang, quality: tier });
  const climb = createClimb({ store, renderer, wg, broke: Math.max(0, broke - guard.BASE), params: Q, still: Q.has('frames') }); // how much every picture may cost: core/climb.js
  const events = new EventTarget(), scene = new THREE.Scene(); scene.matrixWorldAutoUpdate = true; if (Q.get('placed') !== '0') placed(scene);
  const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, .1, 30000); // real aspect from the start: navigation converts the fov of a shared link while it is created
  const ctx = {
    THREE, renderer, wg, canvas, scene, camera, store, assets, events, frames, frameDef, /** what is what in this building, its size and its place (core/house.js); facts: its building.json, {} without one */ house, facts: house.facts, levels, shots, matDefs, offices, G, params: Q, ui: Q.get('ui') !== '0', deterministic: Q.has('frames'),
    ffl: Object.fromEntries(levels.levels.map(l => [l.id, l.ffl])), get quality() { return climb.quality; }, ladder: climb, renderScale: 1, /** phones, core/guard.js: how much is left out after visits that the system broke off (1 smaller textures, 2 also fewer pixels and no people, 3 also without the distance), where the last one ended if it was broken off, and the way back */ broke: Math.max(0, broke - guard.BASE), ended: guard.ended, /** the distance is missing */ bare: broke > 2, full: guard.full, again: guard.again, /** the view that was left when the page had to start again by itself (a code of ui/share.js), else null */ back: guard.back(), /** which version of the page this is (core/version.js); pick(fast): the other one, false = that cannot be kept here */ version: Object.assign(version, { pick: fast => guard.change(fast, 'hand'), news, /** live rays on phones: can: the visitor may choose, on: this visit has them, old: only Safari is too old for them; pick(on): the page starts again */ live: { can: live.can, on: !!wg, old: live.old, pick: guard.rays } }),
    emit: (type, detail) => events.dispatchEvent(new CustomEvent(type, { detail })), modules: {}, report,
  };
  window.__STATUS = ctx; climb.join(ctx); guard.tell(() => `${climb.rung?.id || ''} ${canvas.width}x${canvas.height} ${renderer.info.programs?.length || 0}p${ctx.pipeline?.waiting ? `/${ctx.pipeline.waiting}` : ''} ${Math.round(ctx.motion?.fps || climb.fps || 0)}/s ${sent ? Math.round(sent.sent / 1e6) : '?'}M`); // what a report about a broken visit says (core/guard.js)
  /** CSS pixels of the canvas. Phones ask the canvas itself: were the window a few pixels higher or lower than it (the bars of the browser), every line would be drawn beside the pixels of the screen */ const area = () => { const like = (a, b) => a > b * .7 && a < b * 1.4, w = canvas.clientWidth, h = canvas.clientHeight; return direct && like(w, innerWidth) && like(h, innerHeight) /* a page that is told another window than it has (tools/iphone) believes the window */ ? [w, h] : [innerWidth, innerHeight]; };
  if (!ctx.deterministic) { climb.fit(); const [W, H] = canvasSize(...area(), devicePixelRatio || 1, ctx.quality); renderer.setSize(W, H, false); } wg?.start(); // the canvas has its size before the first shader is compiled: with WebGPU in Safari every change of it waits for the compiler
  // --- initial view from the URL
  const shot = shots[Q.get('shot')] || shots[house.start] || Object.values(shots).find(s => s?.eye) || { eye: [house.extent.c[0] - 60, house.extent.c[1] - 60, 2], look: [...house.extent.c, 12], fov: 55, time: 18.9 };
  const setCam = (eye, look, fov) => { camera.position.copy(frames.b2three(...eye)); camera.lookAt(frames.b2three(...look)); if (fov) camera.fov = fov; camera.userData.target = frames.b2three(...look); camera.updateProjectionMatrix(); };
  ctx.setCam = setCam; setCam(Q.has('cam') ? num(Q.get('cam')) : shot.eye, Q.has('look') ? num(Q.get('look')) : shot.look, +(Q.get('fov') || shot.fov));
  const init = { time: +(Q.get('time') || shot.time) }; for (const k of ['level', 'office', 'mode', 'cutaway', 'weather', 'lights']) if (Q.has(k)) init[k] = Q.get(k); for (const k of ['explode', 'ev']) if (Q.has(k)) init[k] = +Q.get(k); store.set(init);
  // what belongs to the storey the visitor goes to is loaded first
  const plan = Object.fromEntries(levels.levels.map(l => [l.id, l.plan || l.id])), storey = id => assets.focus(!id ? '' : house.role(id) === 'ground' ? `${plan[id]}|lobby|doors|furniture-(plant|decor|other)` : house.role(id) === 'roof' ? `${plan[id]}|atlas_|plants|furniture-outdoor` : `${plan[id]}|floors|doors|atlas_lobby|furniture-(work|meet|service|clinic|other|plant|decor)`);
  store.on('level', storey); storey(store.get('level')); store.on('level', id => guard.step(id || 'outside')); store.on('office', id => { if (id) guard.step(id); }); store.on('quality', q => guard.note(`q ${q}`)); events.addEventListener('rung', e => guard.note(e.detail.rung.id)); events.addEventListener('ready', () => guard.note('shown'));
  assets.onProgress((d, t) => { boot.querySelector('i').style.width = `${Math.round(100 * d / t)}%`; });
  // --- modules
  const only = Q.get('only')?.split(','), late = []; let landed = true /* the country around is there, or nobody has asked for it */, whole = 0 /* ms after which everything else was */;
  for (const [key, path, alone] of MODULES) {
    if (only && !only.includes(key) && !['pipeline', 'materials', 'sky', 'instancer'].includes(key)) continue;
    if (!ctx.ui && key === 'ui') continue;
    const make = async () => { guard.step(key); try { const m = await waits(import(path)); const inst = await m.create(ctx); ctx.modules[key] = ctx[key] = inst || {}; if (inst?.group && !inst.group.parent) scene.add(inst.group); ctx.pipeline?.collect?.(); /* the lists of the pipeline: what comes last would never be drawn otherwise */ if (alone) inst?.resize?.(innerWidth, innerHeight); } catch (e) { report(key, e); cutOff(e, true); } };
    if (alone) { if (key === 'far') landed = false; late.push(make().then(() => { if (key === 'far') landed = true; })); /* make() never fails */ } else await make();
    if (key === 'sky') ctx.materials?.warm?.(); // the shaders of the house: in the background, while the files arrive
  }
  // --- size: the canvas has the real pixels of the screen
  let ratio = 1; const resize = () => { climb.fit(); const [w, h] = area(), d = devicePixelRatio || 1; let W, H; [W, H, ratio] = ctx.deterministic ? [Math.round(w * d), Math.round(h * d), d] : canvasSize(w, h, d, ctx.quality); if (canvas.width !== W || canvas.height !== H) renderer.setSize(W, H, false); /* the same size once more would only empty the canvas */ camera.aspect = w / h; camera.updateProjectionMatrix(); ctx.pipeline?.resize?.(W, H); for (const m of Object.values(ctx.modules)) if (m !== ctx.pipeline) m.resize?.(w, h); };
  const otherScreen = () => matchMedia(`(resolution: ${devicePixelRatio}dppx)`).addEventListener('change', () => { resize(); otherScreen(); }, { once: true }); // browser zoom, window moved to another screen
  let settle = 0; addEventListener('resize', () => { if (!phone) return resize(); clearTimeout(settle); settle = setTimeout(resize, 200); }); /* phones: the bars of the browser slide in and out, and every size in between would make all images anew */ store.on('quality', resize); resize(); otherScreen();
  // --- loop
  const order = () => Object.entries(ctx.modules).filter(([k]) => k !== 'pipeline'); let last = 0, n = 0, ema = 16, eye = null; // eye: [where, looking at], a rehearsal draws from there
  const frame = (dt) => {
    G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset();
    for (const [k, m] of order()) try { m.update?.(dt, ctx); } catch (e) { if (!m.__failed) { m.__failed = true; report(k + '.update', e); } }
    if (eye) { camera.position.set(...eye[0]); camera.lookAt(...eye[1]); } camera.updateMatrixWorld(); G.uCamPos.value.copy(camera.position);
    if (ctx.pipeline?.render) ctx.pipeline.render(dt, ctx); else renderer.render(scene, camera);
  };
  if (ctx.deterministic) { // reproducible screenshots: wait for assets, then a fixed number of fixed steps
    const N = +Q.get('frames') || 8; const idle = async () => { for (let c = 0; c < 3;) { await new Promise(r => setTimeout(r, 60)); c = assets.pending === 0 ? c + 1 : 0; } };
    await Promise.all(late); await idle(); frame(1 / 60); await idle(); for (let i = 0; i < N; i++) { frame(1 / 60); await new Promise(r => setTimeout(r)); }
    boot.remove(); window.__STATS = { frames: N, problems, tris: renderer.info.render.triangles, calls: renderer.info.render.calls, textures: renderer.info.memory.textures, geometries: renderer.info.memory.geometries, tier: ctx.quality.name }; window.__READY = true; return;
  }
  // behind the loading screen: shaders are compiled, and what the first picture shows has arrived (building, ground, basic light). Nobody waits longer than 45 s for it. Only for the shaders of the full version that is not enough on Windows, up to
  // three minutes there: a picture would have to wait for them just as long, but with the page standing still
  const began = window.__START = {}, mark = k => { began[k] = +(performance.now() / 1000).toFixed(1); }; mark('modules'); // seconds after the page was opened: the performance test shows them
  const nap = ms => new Promise(r => setTimeout(r, ms)), calm = async () => { for (let k = 0; k < 4; k = assets.urgent ? 0 : k + 1) await nap(50); };
  const P = ctx.pipeline, shaders = async () => { P?.go?.(); await ctx.materials?.ready; while (P?.making) await nap(20); mark('shaders'); };
  await Promise.all([Promise.race([shaders(), nap(P?.gate ? 45000 : 180000)]), Promise.race([Promise.all([calm().then(() => mark('files')), Promise.race([Promise.all(late), nap(4000)]), Promise.race([ctx.building?.pictured /* phones: nobody looks through an empty house */, nap(20000)])]), nap(45000)])]);
  // the loading screen itself goes when two pictures are drawn: the first ones may still wait for the graphics driver
  const open = () => { mark('shown'); boot.classList.add('done'); setTimeout(() => boot.remove(), 1300); };
  // how many of the pixels are drawn per frame: core/climb.js, and with ?ladder=0 core/resolution.js: there the density of the rays gives way first (down to step 3 of its ladder), then the resolution
  const size = climb.size || createResolution(), pose = new Float64Array(8); let js = 0;
  function speed() { // of the picture, in pixels per frame
    const M = camera.matrixWorld.elements, P = camera.projectionMatrix.elements, far = Math.max(1, ctx.pipeline?.exposure?.range?.valid ? ctx.pipeline.exposure.range.centre : 10), now = [M[8], M[9], M[10], M[12], M[13], M[14], P[5], P[0]], d = now.map((x, i) => x - pose[i]); pose.set(now);
    return (Math.hypot(d[0], d[1], d[2]) + Math.hypot(d[3], d[4], d[5]) / far + Math.abs(d[6] / P[5]) + Math.abs(d[7] / P[0])) * P[5] * .5 * canvas.height;
  }
  ctx.resolution = { state: size.state, get ratio() { return ratio; }, /** the picture is sharp enough for more rays */ get enough() { return size.state.calm > 7 || size.state.scale > .99 || size.state.scale * ratio > 1.2; } };
  // The screen goes when the picture is right: the rooms have the light of the hour, and everything in the view has its shaders (phones, render/gate.js), after 20 s at the latest. With WebGPU, where the browser makes them one after the
  // other, small and distant things may still be missing, but nothing near and large; there it waits up to 45 s
  if (ctx.uiInsets) ctx.nav?.setInsets?.(ctx.uiInsets, true); // at once, not sliding into place: the picture behind the loading line (index.html) lies where the model will be
  let shown = false, acts = null /* phones: the pictures behind the loading screen, core/rehearsal.js */; const from = performance.now(), bare = () => ctx.site?.ground === false /* the house would stand on nothing */, holes = () => bare() || ctx.materials?.lit === false || (wg ? !wg.base || ctx.pipeline?.gate?.stats.near > 0 : ctx.pipeline?.waiting > 0),
    /** phones: the country around comes a second after the house, 35 MB for the graphics card and five programs. It all fell into the first movement of a visit, so it has three seconds to be there as well; after that it comes in pieces (render/card.js, carry) */
    land = t => !direct || landed || t - (whole ||= t) > 3000,
    /** may the model be shown, and why? '': not yet. Things that take too long come later, but as long as the house itself or its ground is missing its picture stays in front */ why = t => (!holes() && land(t) ? 'whole' : t > 12e4 ? 'last limit' : t > (wg ? 4.5e4 : 2e4) && !bare() && !(ctx.pipeline?.gate?.stats.hole > .25) ? 'limit' : '');
  const pace = ctx.pace = !wg && (Q.has('pace') ? Q.get('pace') !== '0' : (lean || webkit) && !direct /* there the canvas itself makes the browser wait for the card */) ? createPace(renderer.getContext()) : null; // phones and Safari: only a few pictures under way
  // Phones: a view that nobody has touched for half a second (a quarter, where a full picture takes long) gets 30 pictures a second (cars still drive), after four seconds 20; in rooms 20, and then 15 (nothing moves there but what drives past the windows). A full picture has every pixel of the
  // screen since release 44, and a chip that has become warm is slowed down to a third by iOS: this keeps the work at rest where it was with half of the pixels.
  // It has to be cool when the next movement begins. A finger that moves, a key or a change of anything wakes it at once
  let awake = 0, pressed = 0, passed = 0 /* the last call, if it had no picture */; const breath = () => { const long = ctx.motion.rest > 4000, pair = ctx.pipeline?.pair; return Math.max(pair?.pause || 0, assets.pending > 0 || ctx.pipeline?.waiting > 0 ? 28 : pair?.place === 'in' ? (long ? 62 : 45) : long ? 45 : 28); } /* ms from picture to picture; the screen shows them every 16.7, in low power mode every 33.3 */; const wake = () => { awake = performance.now(); }; if (direct) { for (const k of ['pointermove', 'wheel', 'keydown', 'resize']) addEventListener(k, wake, { capture: true, passive: true }); store.on('*', wake);
    // A finger lands on a view at rest: no picture until it moves, for 80 ms at most, and then no more of them than before. The first one of the movement would have to wait for the full ones that the card still works on
    addEventListener('pointerdown', () => { pressed = performance.now(); }, { capture: true, passive: true }); for (const k of ['pointermove', 'pointerup', 'pointercancel']) addEventListener(k, () => { pressed = 0; }, { capture: true, passive: true }); }
  // ?meter=1: a line in the corner for films of a real phone, twice a second
  const said = { t: 0, n: 0, long: 0, js: 0 }, meter = Q.has('meter') ? document.body.appendChild(document.createElement('output')) : null; if (meter) meter.style.cssText = 'position:fixed;left:8px;top:calc(env(safe-area-inset-top) + 58px);z-index:99;padding:3px 7px;font:11px ui-monospace,monospace;direction:ltr;color:#fff;background:#000b;pointer-events:none';
  renderer.setAnimationLoop(t => {
    if (pace && !pace.free(ema > 25)) return; if (direct && shown && !Q.has('fps')) { const now = performance.now(), q = ctx.pipeline?.pair, calm = q?.calm ?? 600; if (passed) q?.beat(t - passed); passed = 0; if (ctx.motion?.rest > calm && (now - pressed < 80 || (now - awake > calm && (t - last < breath() || q?.beating)))) { passed = t; return; } }
    const ms = t - (last || t), T = ctx.pipeline?.targets?.hdr; last = t; ema += (Math.min(100, ms) - ema) * .05;
    const mine = !document.hidden && !ctx.photo?.busy && !ctx.pipeline?.source && !/tracing|shown/.test(ctx.gpu?.state), moving = mine && speed() > .2, pair = direct ? ctx.pipeline?.pair : null, way = { dt: pair && !(moving && pair.quick && pair.governor.spent) ? Math.min(ms, 1000 / 60) /* phones: a view at rest may take its time, above all while files arrive, and in motion fewer pixels are the first remedy (render/quick.js). A smaller canvas makes everything less sharp until the end of the visit: only when that is not enough */ : ms, js, moving, loading: (assets.pending > 0 && t < 9e4) || ctx.pipeline?.waiting > 0 || (climb.on && !shown) };
    if (mine) ctx.renderScale = climb.on ? climb.step(way) : size.step({ ...way, tier: ctx.quality, name: ctx.quality.name, ratio, pixels: canvas.width * canvas.height / 1e6, goal: ctx.rtfx?.goal, spare: !!ctx.rtfx?.spare && ctx.rtfx.stats.step > 3, gpu: ctx.rtfx?.stats?.frame || 0 });
    window.__STATS = { ms: +ema.toFixed(1), scale: +ctx.renderScale.toFixed(2), drawn: T ? [T.width, T.height] : null, canvas: [canvas.width, canvas.height], ratio, tris: renderer.info.render.triangles, calls: renderer.info.render.calls, problems, ...(climb.on ? { rung: climb.rung.id, step: climb.n, of: climb.of, fps: +climb.fps.toFixed(1) } : {}) };
    if (meter) { const m = said, q = ctx.pipeline?.pair; m.n++; m.long = Math.max(m.long, ms); m.js += js; if (t - m.t > 500) { meter.value = `${Math.round(m.n * 1000 / (t - m.t))}/s, longest ${Math.round(m.long)} ms, code ${(m.js / m.n).toFixed(1)} ms, ${q ? `${q.kind} ${Math.round(q.stats.w / canvas.width * 100)}` : Math.round(ctx.renderScale * 100)} %${assets.pending > 0 ? ', files' : ''}${q?.capped ? ', 30 Hz' : ''}`; Object.assign(m, { t, n: 0, long: 0, js: 0 }); } }
    const t0 = performance.now(); frame(Math.min(.1, Math.max(.001, ms / 1000))); js = performance.now() - t0; pace?.sent(); if (mine) climb.after(); if (!shown && n > 1 && !window.__LOST?.on && (acts || (began.by = why(performance.now() - from))) && (!wg || wg.show() /* there is a picture on the canvas */)) {
      acts || mark('whole'); acts ??= direct && pair && ctx.nav?.mode === 'orbit' && Q.get('rehearse') !== '0' ? rehearsal({ from: camera.position, home: [house.extent.c[0], -house.extent.c[1]], pair, waiting: () => ctx.pipeline.waiting, stand: (...o) => { if (eye && !o[0]) mark('around'); eye = o[0] && o; } }) : [][Symbol.iterator](); if (eye) (began.acts ||= []).push(`${pair.kind} ${Math.round(ms)}`); if (!acts.next().done) return;
      shown = true; began.lacks = ctx.pipeline?.gate?.missing.slice(0, 3); mark('picture'); open(); window.__READY = true; ctx.emit('ready'); }
  });
}
main().catch(e => { report('boot', e); if (cutOff(e) || window.__LOST?.on || (phone && /WebGL context/i.test(e?.message) && window.__LOST?.('no WebGL', true)) /* right after a crash the phone may refuse a new 3D view: tried again, like in ui/boot.js */) return; window.__FATAL = e?.stack || String(e); const t = boot?.querySelector('.boot-text'); if (t) t.textContent = `טעינת המודל נכשלה · failed to load${e?.plain ? `. ${e.message}` : ''}`; });
