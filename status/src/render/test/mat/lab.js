// Material lab: ?scene=swatches&mats=a,b,c | office | street | room&list=wood_oak:desk,terrazzo:floor (real office, one sample at a time: ctx.show(id, kind); trays=a:floor,b:floor…;c:desk,d:cloth… up to sixteen side by side: ctx.show('tray0')) | glb&glb=path · cam, look (B frame), fov, time, q, w/h by the viewport, frames, wet=0..1, ev, view (pipeline debug), mat=albedo|normal|rough|ao|height, rt=1 ray-traced reflections
import * as THREE from 'three';
import { createStore, DEFAULTS } from '../../../core/store.js';
import { createAssets } from '../../../core/assets.js';
import { TIERS } from '../../../core/quality.js';
import * as frames from '../../../core/frames.js';
import { G } from '../../globals.js';
import * as S from './scenes.js';
import * as X from './lab_extra.js';
const Q = new URLSearchParams(location.search), num = s => s.split(',').map(Number), problems = window.__PROBLEMS = [], T0 = performance.now();
const report = (k, e) => { problems.push(k + ': ' + (e?.stack || e)); console.error(k, e?.stack || e); };
try {
  const canvas = document.getElementById('view'), renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, stencil: false, preserveDrawingBuffer: true }); renderer.autoClear = false; renderer.info.autoReset = false; renderer.setPixelRatio(1); renderer.setSize(innerWidth, innerHeight, false);
  const assets = createAssets(renderer), [levels, matDefs, offices] = await Promise.all([assets.json('data/levels.json'), assets.json('data/materials.json'), assets.jsonOpt('data/offices.json', [])]);
  if (Q.has('defs')) Object.assign(matDefs, JSON.parse(Q.get('defs')));
  if (!offices.length && !Q.has('nooffices')) offices.push(...[[1, 24.2, 32], [2, 32.1, 44], [3, 44.1, 60]].map(([index, a, b]) => ({ index, id: 'L05-' + index, level: 'L05', area: 0, poly: [[a, .15], [b, .15], [b, 8.5], [a, 8.5]] })));
  const kind = Q.get('scene') || 'swatches', glbs = kind === 'level' || kind === 'room' ? (Q.get('level') || 'L04').split(',').map(l => `assets/geo/bld_${l}.glb`) : kind === 'glb' ? Q.get('glb').split(',') : [];
  if (Q.has('lean')) { // only the texture sets these models (and the first palette, plus ?lean=set,set) need
    const S = new Set(['smudge', ...Q.get('lean').split(',')]), pal = await assets.jsonOpt('data/palettes.json', {}), first = Object.values(pal).find(v => v && typeof v === 'object' && !Array.isArray(v)) || {}, add = v => { const d = matDefs[typeof v === 'string' ? v : v?.base]; if (d?.set) S.add(d.set); };
    for (const g of glbs) (await assets.glb(g)).scene.traverse(o => { if (o.isMesh) add(o.material.name); }); for (const [k, v] of Object.entries(first)) if (k === 'by_id') Object.values(v).forEach(add); else add(v); for (const i of [...(Q.get('ids') || '').split(','), ...[...(Q.get('list') || '').split(','), ...(Q.get('trays') || '').split(/[;,]/)].map(q => q.split(':')[0])]) add(i); Q.set('texsets', [...S].join()); }
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(+(Q.get('fov') || 45), innerWidth / innerHeight, .1, 30000), q = Q.get('q') || 'high', store = createStore({ ...DEFAULTS, time: +(Q.get('time') || 10), ev: +(Q.get('ev') || 0), lights: Q.get('lights') || 'auto', weather: Q.has('wet') ? 'wet' : 'clear' });
  const events = new EventTarget(), ctx = window.__CTX = { THREE, renderer, canvas, scene, camera, store, assets, frames, levels, matDefs, offices, G, params: Q, deterministic: true, events, renderScale: +(Q.get('scale') || 1), ffl: Object.fromEntries(levels.levels.map(l => [l.id, l.ffl])), emit: (type, detail) => events.dispatchEvent(new CustomEvent(type, { detail })), modules: {}, report, get quality() { return { name: q, ...TIERS[q] }; } };
  if (Q.get('bake') === '0') assets.track('assets/bake/manifest.json', async () => null); else if (Q.has('bake')) S.fakeBake(assets, 'L05', ctx);
  const aim = (eye, look) => { camera.position.copy(frames.b2three(...eye)); camera.lookAt(frames.b2three(...look)); camera.updateProjectionMatrix(); };
  for (const [k, p] of [['pipeline', '../../pipeline.js'], ['materials', '../../materials.js'], ['sky', '../../sky.js'], ['instancer', '../../instancer.js'], ...(Q.has('rt') ? [['rt', '../../../rt/index.js'], ['rtfx', '../../rtfx.js']] : [])]) { try { const m = await import(p); ctx[k] = ctx.modules[k] = await m.create(ctx); if (ctx[k].group) scene.add(ctx[k].group); } catch (e) { report(k, e); } }
  let view = [[-1, -30, 2.2], [1, -20, .7]];
  if (kind === 'swatches') { const ids = (Q.get('mats') || 'wood_oak,concrete_polished,steel_brushed,carpet_grey,fabric_a,asphalt,plaster_white,marble_white').split(','); const p = ctx.materials.prepare(S.swatches(ids)); scene.add(p.object); view = [[-8 + ids.length * .75 - .15, -27, 1.7], [-8 + ids.length * .75 - .15, -21.6, .6]]; }
  if (kind === 'office') { const p = ctx.materials.prepare(S.officeFloor('L05')); const g = p.object; g.position.y = ctx.ffl.L05; scene.add(g); view = [[34, 7.5, ctx.ffl.L05 + 1.6], [40, 1, ctx.ffl.L05 + 1.2]]; }
  if (kind === 'street') { scene.add(ctx.materials.prepare(S.street()).object); view = [[-4, -22, .7], [20, -4, 1.5]]; ctx.materials.addStreetLamps([0, 18, 36, 54].map(x => ({ x, y: 7, z: 12.5, ground: -1.05 }))); }
  if (kind === 'glb') for (const g of glbs) { const r = await assets.glb(g); scene.add(ctx.materials.prepare(r.scene).object); }
  if (kind === 'level') for (const l of Q.get('level').split(',')) { // real floors at their height, with the fixtures of the building
    const r = await assets.glb(`assets/geo/bld_${l}.glb`), p = ctx.materials.prepare(r.scene, { level: l, lightmap: r.asset?.extras?.lightmap?.id }), j = Q.has('bare') ? null : await assets.jsonOpt(`data/instances/bld_${l}.json`); p.object.position.y = ctx.ffl[l]; scene.add(p.object); if (j?.items?.length) await ctx.instancer.add({ asset: j.asset || null, items: j.items, level: l }).ready; }
  if (kind === 'room') { const L = s => (s ? s.split(',').map(q => q.split(':')) : []); await X.room(ctx, L(Q.get('list')), { level: Q.get('level') || 'L04', furniture: !Q.get('trays'), trays: Object.fromEntries((Q.get('trays') || '').split(';').filter(Boolean).map((t, i) => ['tray' + i, L(t)])) }); view = [[43.9, 7.55, ctx.ffl.L04 + 1.6], [43, 3.9, ctx.ffl.L04]]; }
  if (kind === 'lookdev') { scene.add(ctx.materials.prepare(S.boards((Q.get('mats') || 'wood_oak').split(','))).object); view = [[3, -24, 1.7], [3, -16, 1.2]]; }
  if (kind === 'empty') scene.add(ctx.materials.prepare(S.swatches([])).object);
  if (kind === 'stress') { scene.add(ctx.materials.prepare(S.swatches(['concrete_light'])).object); await X.stress(ctx, +(Q.get('nf') || 6000), +(Q.get('np') || 4000)); view = [[-30, -50, 22], [30, 10, 14]]; }
  if (kind === 'lineup') { scene.add(ctx.materials.prepare(S.swatches([])).object); await X.lineup(ctx, (Q.get('ids') || 'chair_task,desk_bench,lobby_armchair,lobby_sofa,table_meeting,cafe_chair').split(',')); view = [[-1, -26.5, 1.7], [-1, -20, .5]]; }
  if (Q.has('tiles')) { const o = kind === 'office', g = ctx.materials.prepare(S.tiles(o ? 'L05/tiles' : 'site/tiles', Q.get('tiles').split(','), o ? { x: 35, y: 4.6, z: .55, office: 2 } : { x: 0, y: -20, z: .05 })).object; if (o) g.position.y = ctx.ffl.L05; scene.add(g); view = o ? [[36.24, 2.75, ctx.ffl.L05 + 1.2], [36.24, 4.6, ctx.ffl.L05 + 1.15]] : [[1.24, -21.9, .75], [1.24, -20, .65]]; }
  if (window.__setup) await window.__setup(ctx, S);
  aim(Q.has('cam') ? num(Q.get('cam')) : view[0], Q.has('look') ? num(Q.get('look')) : view[1]); ctx.pipeline.resize(innerWidth, innerHeight); if (Q.has('wet')) ctx.wet = +Q.get('wet');
  let n = 0; const frame = window.__frame = (dt = 1 / 60) => { G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset(); for (const k of ['materials', 'sky', 'instancer', 'rt', 'rtfx']) try { ctx[k]?.update?.(dt, ctx); } catch (e) { report(k + '.update', e); } if (ctx.wet !== undefined) G.uWet.value = ctx.wet; camera.updateMatrixWorld(); G.uCamPos.value.copy(camera.position); ctx.pipeline.render(dt, ctx); };
  const idle = async () => { for (let c = 0; c < 3;) { await new Promise(r => setTimeout(r, 50)); c = assets.pending === 0 ? c + 1 : 0; } };
  await idle(); const t1 = performance.now(); frame(); await idle(); const t2 = performance.now(), N = +(Q.get('frames') || 6); for (let i = 0; i < N; i++) { frame(); await new Promise(r => setTimeout(r)); }
  /** active samplers per program: [name, fragment samplers (limit 16), vertex samplers, varyings]; samplers known to be read by the vertex shader only are counted there */
  window.__samplers = () => { const g = renderer.getContext(), V = /^(uInstTex|uListTex|uDrawTex|uOfficeTex|uPaletteTex|uVol)/, T = new Set([g.SAMPLER_2D, g.SAMPLER_3D, g.SAMPLER_CUBE, g.SAMPLER_2D_ARRAY, g.SAMPLER_2D_SHADOW, g.SAMPLER_2D_ARRAY_SHADOW, g.UNSIGNED_INT_SAMPLER_2D, g.INT_SAMPLER_2D]);
    return renderer.info.programs.filter(p => /uber|glass/.test(p.name)).map(p => { let f = 0, v = 0; const names = []; for (let i = 0, n = g.getProgramParameter(p.program, g.ACTIVE_UNIFORMS); i < n; i++) { const u = g.getActiveUniform(p.program, i); if (!T.has(u.type)) continue; if (V.test(u.name)) v += u.size; else { f += u.size; names.push(u.name); } } return [p.name, f, v, names.join(' ')]; }); };
  /** another picture from the same page (shaders stay compiled): { cam, look, fov, time, wet, ev, frames, w, h, js } */
  window.__shot = async o => {
    if (o.w) { renderer.setSize(o.w, o.h, false); canvas.style.width = o.w + 'px'; canvas.style.height = o.h + 'px'; ctx.pipeline.resize(o.w, o.h); camera.aspect = o.w / o.h; } if (o.fov) camera.fov = o.fov; if (o.cam) aim(o.cam, o.look); const ch = {}; for (const k of ['time', 'ev', 'lights']) if (o[k] !== undefined) ch[k] = o[k]; store.set(ch); if (o.wet !== undefined) ctx.wet = o.wet; if (o.js) await (0, eval)(`(async (ctx, S, X, THREE) => { ${o.js} })`)(ctx, S, X, THREE);
    ctx.pipeline.invalidateShadows?.(); ctx.pipeline.history?.reset?.(); ctx.rtfx?.reset?.(); await idle(); const a = performance.now(), n = o.frames || 4; for (let i = 0; i < n; i++) { frame(); await new Promise(r => setTimeout(r)); } await idle(); frame(); const g = renderer.getContext().getError(); if (g) problems.push('gl error ' + g);
    return { ms: Math.round((performance.now() - a) / n), calls: renderer.info.render.calls, tris: renderer.info.render.triangles, exposure: +G.uExposure.value.toPrecision(3), inst: ctx.instancer?.stats, problems: problems.splice(0) };
  };
  const e = renderer.getContext().getError(); if (e) problems.push('gl error ' + e);
  window.__STATS = { problems, load: Math.round(t1 - T0), first: Math.round(t2 - t1), perFrame: Math.round((performance.now() - t2) / N), calls: renderer.info.render.calls, tris: renderer.info.render.triangles, exposure: G.uExposure.value, mat: ctx.materials?.stats, inst: ctx.instancer?.stats }; window.__READY = true;
} catch (e) { window.__FATAL = e.stack || String(e); console.error(e); }
