// The ctx that src/main.js would pass, for the test bench in the browser (harness.js) and for the DOM stand-in in node (headless.mjs).
import { createStore, DEFAULTS } from '../../core/store.js'; import * as frames from '../../core/frames.js'; import { fixtureLoader, makeFixture } from './fixture.mjs';
export async function makeCtx({ THREE, get, canvas, Q, renderer = null }) {
  const [levels, shots, offReal, L06] = await Promise.all([get('data/levels.json'), get('data/shots.json'), get('data/offices.json'), get('data/plan/L06.json')]), useFx = Q.get('data') === 'fixture' || (Q.get('data') !== 'real' && (!offReal?.length || !L06)), fx = useFx ? makeFixture() : null, load = fx ? fixtureLoader(fx, p => get(p)) : p => get(p);
  const store = createStore({ ...DEFAULTS, layouts: {}, palettes: {} }), events = new EventTarget(), camera = new THREE.PerspectiveCamera(50, (canvas.clientWidth || 1280) / (canvas.clientHeight || 720), .1, 30000), log = [];
  const ctx = { THREE, renderer, canvas, scene: new THREE.Scene(), camera, store, events, frames, levels, shots, offices: fx ? fx.offices : offReal || [], params: Q, ui: true, deterministic: Q.has('frames'), modules: {}, assets: { pending: 0, json: p => get(p), jsonOpt: async (p, f) => (await load(p)) ?? f }, emit: (type, detail) => { log.push([performance.now() | 0, type, detail]); events.dispatchEvent(new CustomEvent(type, { detail })); } };
  const setCam = (e, l, f) => { camera.position.copy(frames.b2three(...e)); camera.lookAt(frames.b2three(...l)); if (f) camera.fov = f; camera.userData.target = frames.b2three(...l); camera.updateProjectionMatrix(); camera.updateMatrixWorld(); }, num = s => s.split(',').map(Number), shot = shots[Q.get('shot')] || shots.dusk_corner; ctx.setCam = setCam; setCam(Q.has('cam') ? num(Q.get('cam')) : shot.eye, Q.has('look') ? num(Q.get('look')) : shot.look, +(Q.get('fov') || shot.fov));
  for (const k of ['level', 'office', 'mode', 'cutaway']) if (Q.has(k)) store.set({ [k]: Q.get(k) }); if (Q.has('explode')) store.set({ explode: +Q.get('explode') }); return { ctx, store, events, log, fx };
}
/** what a test sees as window.T */
export function makeT({ ctx, nav, log, fx, THREE, manual, draw = () => {} }) {
  const T = { ctx, nav, world: nav.debug.world, store: ctx.store, log, THREE, fixture: !!fx, manual, rows: [], shoot: true, draw,
    frame(dt) { nav.update(dt, ctx); const v = nav.debug.view; T.rows.push([v.x, v.y, v.z, v.az, v.el, ctx.camera.fov, nav.mode]); },
    async run(s, dt = 1 / 60) { for (let t = 0; t < s - 1e-9; t += dt) { T.frame(dt); await null; while (Object.keys(nav.debug.world.pending).length) await new Promise(r => setTimeout(r, 4)); if (nav.debug.riding) await new Promise(r => setTimeout(r, 6)); } await new Promise(r => setTimeout(r)); }, bad() { return T.rows.filter(r => !r.slice(0, 6).every(Number.isFinite)).length; } }; return T;
}
