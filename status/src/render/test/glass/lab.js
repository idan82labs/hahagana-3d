// Glass lab: ?scene=section (synthetic facade, default) | real (world/building.js; drafts: STATUS_OVERLAY, see tools/serve.mjs) | &glb=path@level,… more files · time, cam, look (B frame), fov, q, frames, wet, ev, view (pipeline), glass (view of glass.js), rt=0|.5|1, dark=share of offices without light, tex=512 smaller textures, rooms=0 real building without furniture
import * as THREE from 'three';
import { createStore, DEFAULTS } from '../../../core/store.js';
import { createAssets } from '../../../core/assets.js';
import { TIERS } from '../../../core/quality.js';
import * as frames from '../../../core/frames.js';
import { G } from '../../globals.js';
import * as S from './scene.js';
const Q = new URLSearchParams(location.search), num = s => s.split(',').map(Number), problems = window.__PROBLEMS = [], T0 = performance.now();
const report = (k, e) => { problems.push(k + ': ' + (e?.stack || e)); console.error(k, e?.stack || e); };
/** standing points in the building frame: [eye, look, fov] */
export const VIEWS = {
  l5: [[36, -2.2, 24.2], [38.4, .15, 23.8], 60], l5in: [[38, 5.5, 23.8], [39, 0, 23.2], 70], street2: [[52, -34, .75], [40, 0, 15], 60],
  street: [[14, -38, .75], [33, 0, 12.5], 52], near: [[30, -13, .75], [32.5, 0, 11.5], 62], corner: [[8, -27, 1.0], [31, 0, 10.5], 50], air: [[-6, -52, 41], [31, 0, 13], 30], graze: [[13.5, -1.4, 16.1], [40, .4, 16.4], 48], close: [[31.2, -1.0, 16.2], [31.9, .15, 16.0], 60], bay: [[31.4, -4.2, 16.3], [31.9, .15, 16.2], 50],
  slot: [[20, -7, 15.6], [19.6, 2, 16], 62], shop: [[29, -5.5, .8], [31, .2, 2.4], 62], inside: [[30.4, 6.4, 16.1], [31.4, 0, 15.4], 70], insidenear: [[31.4, 2.4, 16.1], [31.7, 0, 15.6], 66], terrace: [[29, -8, 6.2], [31, -1, 8.2], 46], down: [[34, -30, 24], [31, 0, 13], 34],
};
try {
  const canvas = document.getElementById('view'), renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, stencil: false, preserveDrawingBuffer: true }); renderer.autoClear = false; renderer.info.autoReset = false; renderer.setPixelRatio(1); renderer.setSize(innerWidth, innerHeight, false);
  const assets = createAssets(renderer), [levels, matDefs, shots] = await Promise.all([assets.json('data/levels.json'), assets.json('data/materials.json'), assets.json('data/shots.json')]), offices = Q.get('scene') === 'real' ? await assets.jsonOpt('data/offices.json', []) : S.offices();
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, .1, 30000), q = Q.get('q') || 'high', store = createStore({ ...DEFAULTS, time: +(Q.get('time') || 12), ev: +(Q.get('ev') || 0), lights: Q.get('lights') || 'auto', weather: Q.has('wet') ? 'wet' : 'clear' });
  const ctx = window.__CTX = { THREE, renderer, canvas, scene, camera, store, assets, frames, levels, matDefs, offices, G, params: Q, deterministic: true, events: new EventTarget(), renderScale: +(Q.get('scale') || 1), ffl: Object.fromEntries(levels.levels.map(l => [l.id, l.ffl])), emit(type, detail) { ctx.events.dispatchEvent(new CustomEvent(type, { detail })); }, modules: {}, report, tier: q, get quality() { return { name: ctx.tier, ...TIERS[ctx.tier], ...(Q.has('tex') && { texSize: +Q.get('tex') }) }; } };
  const aim = (eye, look) => { camera.position.copy(frames.b2three(...eye)); camera.lookAt(frames.b2three(...look)); camera.updateProjectionMatrix(); }, view = n => { camera.clearViewOffset(); if (VIEWS[n]) { const v = VIEWS[n]; camera.fov = v[2]; return aim(v[0], v[1]); }
    const v = shots[n], [x, y] = v.pp || [.5, .5]; camera.fov = v.fov; camera.setViewOffset(1000, 1000, (.5 - x) * 1000, (.5 - y) * 1000, 1000, 1000); camera.aspect = canvas.width / canvas.height; aim(v.eye, v.look); }; // data/shots.json: shifted lens
  for (const [k, p] of [['pipeline', '../../pipeline.js'], ['materials', '../../materials.js'], ['sky', '../../sky.js'], ['instancer', '../../instancer.js'], ['rt', '../../../rt/index.js']]) { try { const m = await import(p); ctx[k] = ctx.modules[k] = await m.create(ctx); if (ctx[k]?.group) scene.add(ctx[k].group); } catch (e) { if (k !== 'rt') report(k, e); else console.log('no ray tracing scene:', e.message); } }
  const built = S.build(ctx, { real: Q.get('scene') === 'real' });
  if (Q.get('scene') === 'real') { ctx.building = ctx.modules.building = await (await import('../../../world/building.js')).create(ctx); scene.add(ctx.building.group); await ctx.building.complete; built.proxies.push(...ctx.building.proxies()); if (Q.get('rooms') !== '0') try { ctx.interiors = ctx.modules.interiors = await (await import('../../../world/interiors.js')).create(ctx); if (ctx.interiors?.group) scene.add(ctx.interiors.group); } catch (e) { report('interiors', e); } }
  if (Q.has('glb')) for (const g of Q.get('glb').split(',')) { const [path, level] = g.split('@'), r = await assets.glb(path), p = ctx.materials.prepare(r.scene, level ? { level } : {}); if (level) p.object.position.y = ctx.ffl[level]; p.object.updateMatrixWorld(true); scene.add(p.object); built.proxies.push(...p.proxies); }
  for (const p of built.proxies) ctx.rt?.addProxy?.(p); if (!ctx.interiors) { const share = +(Q.get('dark') ?? .3), h = i => (Math.sin(i * 91.7) * 4375.85) % 1 * .5 + .5; for (const o of ctx.offices) ctx.materials.setOffice(o.index, { lamp: h(o.index) < share ? 0 : .7 + .3 * h(o.index + 60) }); }
  if (window.__setup) await window.__setup(ctx, S, built); view('near');
  if (Q.has('cam')) { camera.fov = +(Q.get('fov') || 50); aim(num(Q.get('cam')), num(Q.get('look'))); } ctx.pipeline.resize(innerWidth, innerHeight); if (Q.has('wet')) ctx.wet = +Q.get('wet');
  let n = 0; const frame = window.__frame = (dt = 1 / 60) => { G.uTime.value += dt; G.uDt.value = dt; G.uFrame.value = n++; renderer.info.reset(); for (const k of ['building', 'interiors', 'materials', 'sky', 'instancer', 'rt']) try { ctx[k]?.update?.(dt, ctx); } catch (e) { report(k + '.update', e); } if (ctx.wet !== undefined) G.uWet.value = ctx.wet; camera.updateMatrixWorld(); G.uCamPos.value.copy(camera.position); ctx.pipeline.render(dt, ctx); };
  const idle = async () => { for (let c = 0; c < 3;) { await new Promise(r => setTimeout(r, 40)); c = assets.pending === 0 ? c + 1 : 0; } }, gl = renderer.getContext();
  const finish = () => { const p = new Uint8Array(4); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p); };
  await idle(); const t1 = performance.now(); frame(); await idle(); const t2 = performance.now(), N = +(Q.get('frames') || 3); for (let i = 0; i < N; i++) { frame(); await new Promise(r => setTimeout(r)); }
  /** the tracer builds the floor around the camera in a worker: without waiting, the panes would mirror the coarse interior only */
  const roomReady = async () => { const p = camera.position, l = levels.levels.findIndex((v, i) => p.y > v.ffl && p.y < v.ffl + (i ? 3.4 : 6.4) && ctx.materials.light.inside(i, p.x, -p.z)); for (let i = 0; l >= 0 && l < 11 && i < 400 && ctx.rt?.uniforms && ctx.rt.uniforms.uRtRoom.value.w !== l; i++) { ctx.rt.update(0, ctx); await new Promise(r => setTimeout(r, 50)); } return l; };
  /** another picture from the same page: { view (VIEWS or a name from data/shots.json) | cam, look, fov, time, wet, ev, lights, q, frames, glass, w, h, js, move: [dx, dy, dz] per frame } */
  window.__shot = async o => {
    if (o.q && o.q !== ctx.tier) { ctx.tier = o.q; store.set({ quality: o.q }); } if (o.w) { renderer.setSize(o.w, o.h, false); canvas.style.width = o.w + 'px'; canvas.style.height = o.h + 'px'; ctx.pipeline.resize(o.w, o.h); camera.aspect = o.w / o.h; camera.updateProjectionMatrix(); } if (o.view) view(o.view); if (o.fov) { camera.fov = o.fov; camera.updateProjectionMatrix(); } if (o.cam) { camera.clearViewOffset(); aim(o.cam, o.look); }
    const ch = {}; for (const k of ['time', 'ev', 'lights']) if (o[k] !== undefined) ch[k] = o[k]; store.set(ch); if (o.wet !== undefined) ctx.wet = o.wet; if (o.glass !== undefined) ctx.glass?.setView(o.glass); if (o.debug !== undefined) ctx.pipeline.setView(o.debug); if (o.js) await (0, eval)(`(async (ctx, S, THREE) => { ${o.js} })`)(ctx, S, THREE);
    ctx.pipeline.invalidateShadows?.(); if (!o.keep) ctx.pipeline.history?.reset?.(); await idle(); await roomReady(); const a = performance.now(), n = o.frames || 4; for (let i = 0; i < n; i++) { if (o.move) { camera.position.x += o.move[0]; camera.position.y += o.move[2]; camera.position.z -= o.move[1]; } frame(); if (i % 4 === 3) { finish(); await new Promise(r => setTimeout(r)); } } await idle(); finish(); const g = gl.getError(); if (g) problems.push('gl error ' + g);
    return { ms: Math.round((performance.now() - a) / n), exposure: +G.uExposure.value.toPrecision(3), rate: ctx.glass?.stats.rate, rt: ctx.rt?.stats?.triangles, problems: problems.splice(0) };
  };
  /** new shader texts without a page load: v = any new number */
  window.__reload = async v => {
    const [s, o] = await Promise.all([import(`../../glsl/glass_shade.glsl.js?v=${v}`), import(`../../glsl/glass_optics.glsl.js?v=${v}`)]); ctx.glass.swap(s, o.TYPES, o.TYPE_OF); ctx.pipeline.history.reset(); return 'reloaded ' + v;
  };
  /** active samplers per glass program: [name, fragment samplers (limit 16), vertex samplers] */
  window.__samplers = () => { const V = /^(uInstTex|uListTex|uDrawTex|uOfficeTex|uPaletteTex|uVol|uGlassTab|uBlindTex|uPlanTex)/, T = new Set([gl.SAMPLER_2D, gl.SAMPLER_3D, gl.SAMPLER_CUBE, gl.SAMPLER_2D_ARRAY, gl.SAMPLER_2D_SHADOW, gl.SAMPLER_2D_ARRAY_SHADOW, gl.UNSIGNED_INT_SAMPLER_2D, gl.INT_SAMPLER_2D]);
    return renderer.info.programs.filter(p => /glass/.test(p.name)).map(p => { let f = 0, v = 0; const names = []; for (let i = 0, n = gl.getProgramParameter(p.program, gl.ACTIVE_UNIFORMS); i < n; i++) { const u = gl.getActiveUniform(p.program, i); if (!T.has(u.type)) continue; if (V.test(u.name)) v += u.size; else { f += u.size; names.push(u.name); } } return [p.name, f, v, names.join(' ')]; }); };
  const e = gl.getError(); if (e) problems.push('gl error ' + e);
  window.__STATS = { problems, load: Math.round(t1 - T0), first: Math.round(t2 - t1), perFrame: Math.round((performance.now() - t2) / N), calls: renderer.info.render.calls, tris: renderer.info.render.triangles, exposure: G.uExposure.value, glass: ctx.glass?.stats, rt: ctx.rt?.stats }; window.__READY = true;
} catch (e) { window.__FATAL = e.stack || String(e); console.error(e); }
