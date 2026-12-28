// ctx.gpu on phones that draw with WebGPU, until a picture is really going to be traced: the terms on which that happens, and nothing else. The path tracer itself (phone/index.js with everything it needs, its module and its thread, about 600 KB) is
// loaded when the view rests for the first time where it may work, never before, and not at all when it is switched off.
//   Never: ON = false here (?paths=1 opens it all the same, for tests), ?paths=0 or ?gpu=0, no WebGPU, a phone on which a visit has ever broken off (core/guard.js, for months core/climb.js). ctx.gpu is an empty object then, and the menu shows no switch.
//   Not now: the visitor's switch is off (localStorage status.paths), rays switched off, a rung of the ladder below medium2 or one that has not held here yet, files or shaders still on their way, outside, the performance test.
//   As long as the visitor has not decided, the store's `paths` follows the ladder, as core/climb.js does it on computers. ?gpu=1: at once and everywhere, whatever the ladder and the switch say.
import { key } from '../core/version.js';

/** path tracing on phones: false = never, and nothing of it is loaded. It stays false until a round on a Mac in Safari has shown that it holds (test/mac.js) */ export const ON = false;
const GOOD = /^(medium[2-9]|high\d|ultra\d)$/, MONTHS = 90 * 864e5, CALM = 1200 /* ms without movement and without anything on its way before it is loaded */;
const inside = (p, x, y) => { let on = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < ((p[j][0] - p[i][0]) * (y - p[i][1])) / (p[j][1] - p[i][1]) + p[i][0]) on = !on; return on; };
/** storey that the eye [x, y, z] stands in, -1 = outside */ export function storeyAt(eye, levelY, outlines, air = [6.4, ...Array(10).fill(3.4)]) { let here = -1; for (let l = 0; l < air.length; l++) if (eye[1] > levelY[l] && eye[1] < levelY[l] + air[l] && outlines[l] && inside(outlines[l], eye[0], -eye[2])) here = l; return here; }
const saved = k => { try { return localStorage.getItem(k); } catch { return null; } }; // storage can be blocked
/** did a visit break off on this phone, the last one or one in the last months? */ const hurt = ctx => { let t = 0; try { t = JSON.parse(saved(key('ladder')))?.hurt || 0; } catch { /* unreadable */ } return ctx.broke > 0 || !!ctx.ended || Date.now() - t < MONTHS; };

/** -> { never: why it can never work here, '' = it can; forced; storey(eye); pause(eye): why not now, '' = go ahead; ready() } */
export function terms(ctx) {
  const { store, params: Q } = ctx, forced = Q?.get('gpu') === '1', L = () => (ctx.ladder?.on ? ctx.ladder : null); let hand = saved(key('paths')), own = false, mine = false;
  const never = !(ON || Q?.get('paths') === '1') || !ctx.wg ? 'not on this phone' : Q?.get('paths') === '0' || Q?.get('gpu') === '0' ? 'switched off' : ctx.deterministic || !ctx.pipeline?.far ? 'not here' : !forced && hurt(ctx) ? 'a visit broke off here' : '';
  if (!never) store.on('paths', v => { if (!mine) hand = v; }); const set = v => { mine = true; store.set({ paths: v }); mine = false; own = v === 'auto'; };
  /** a good rung has held at this kind of place */ const able = () => { const l = L(); return !l || (GOOD.test(l.rung?.id) && GOOD.test(l.state.settled[l.state.place] || '')); };
  const storey = eye => { const l = ctx.materials?.light?.outlines, y = ctx.materials?.uniforms?.uLevelY?.value; return l && y ? storeyAt(eye, y, l, ctx.house?.air) : -1; };
  return { forced, never, storey,
    pause(eye) {
      if (never) return never; const busy = ctx.ui?.bench?.running ? 'performance test' : ''; if (forced) return busy; const good = able(); if (!hand && good !== own) set(good ? 'auto' : 'off');
      return hand === 'off' ? 'switched off' : !good ? 'not on this rung' : store.get('rays') === 'off' ? 'rays are switched off' : busy || (storey(eye) < 0 ? 'only inside for now' : ''); },
    /** is everything there, on the screen as well? */ ready: () => !!globalThis.__READY && ctx.assets.pending === 0 && !(ctx.pipeline.waiting > 0) && !document.hidden };
}

export async function create(ctx, load = () => import('./phone/index.js')) {
  const T = terms(ctx); if (T.never) return {}; let was = '', since = performance.now(), n = 0, busy = false;
  const self = { state: 'waiting', reason: '', info: null, progress: { spp: 0, target: 0 }, stats: {}, enabled: true };
  async function open() { busy = true; try { const inner = await (await load()).create(ctx, T); if (ctx.gpu === self) { inner.enabled = self.enabled; ctx.modules.gpu = ctx.gpu = inner; } else inner.dispose(); } catch (e) { self.state = 'failed'; self.reason = String(e?.message || e).slice(0, 200); console.warn('path tracer:', self.reason); } }
  return Object.assign(self, { /** a few times a second: has the view been at rest for a while where a picture may be traced, with nothing else on its way? */
    update() {
      if (busy || ++n % 10) return; const M = ctx.camera.matrixWorld.elements, k = M.map(x => x.toFixed(3)).join(), t = performance.now(); if (k !== was || !T.ready()) { was = k; since = t; } self.reason = self.enabled ? T.pause(M.slice(12, 15)) : 'switched off';
      if (!self.reason && t - since > CALM) open(); } });
}
