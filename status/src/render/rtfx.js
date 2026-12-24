// Ray-traced light on everything that is not glass (glass.js traces its own). Runs between prepass and opaque pass (stage afterPrepass), so the uber shader finds the result of this frame in uRtfx: README "Ray-traced light".
// 1. mirror images on floors, wet asphalt, stone, lacquer, car paint: the prepass writes the mirroring layer (targets.gloss) -> tiles that mirror at all -> one ray per cell (short march in the depth buffer, then the
//    hierarchy of the Rust engine) -> average over time along the mirror image -> blur in the shape of the lobe
// 2. final gather while the view rests: diffuse rays + lamps with shadow rays -> true average -> blur -> ratio to the irradiance of the uber shader; it moves along with the camera and fades out
// 3. contact shadows of the sun: a march in the depth buffer over what the shadow map cannot resolve
import * as THREE from 'three';
import { G } from './globals.js';
import * as TRACE from './glsl/rtfx_trace.glsl.js';
import * as FILTER from './glsl/rtfx_filter.glsl.js';
import * as GATHER from './glsl/rtfx_gather.glsl.js';

/** rays per pixel by tier */
const RATE = { low: 0, medium: 0, high: .5, ultra: 1 }, GATHER_RATE = { low: 0, medium: 0, high: .5, ultra: 1 }, CONTACT = { low: 0, medium: 8, high: 10, ultra: 12 }; // rays per pixel and frame, steps
const VIEWS = ['', 'mirror', 'way', 'count', 'tiles', 'gather', 'contact', 'rough', 'normal', 'light', 'base', 'raw'];

export async function create(ctx) {
  const { pipeline, params, canvas } = ctx, gfx = pipeline?.gfx; if (!gfx) throw new Error('rtfx: no pipeline');
  const { renderer, gl } = gfx, rt = await import('../rt/trace.glsl.js'), { TYPES } = await import('./glsl/glass_optics.glsl.js'); let far = null; try { far = (await import('../world/far_pano.glsl.js')).FAR_PANO; } catch { /* no far view: the sky alone */ }
  const want = params?.get('rtfx'), forced = want === null || want === undefined || want === '' || Number.isNaN(+want) ? null : +want, able = !!gl.getExtension('EXT_color_buffer_float') || !!gl.getExtension('EXT_color_buffer_half_float');
  const V = v => ({ value: v }), HALF = { type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter };
  const own = {
    uGrid: V(new THREE.Vector4()), uTiles: V(null), uTileN: V(new THREE.Vector2()), uTileUv: V(new THREE.Vector2()), uRays: V(null), uRad: V(null), uLast: V(null), uH0: V(null), uH1: V(null), uS0: V(null), uS1: V(null),
    uPrevJ: V(new THREE.Matrix4()), uPrevJInv: V(new THREE.Matrix4()), uPrevCam: V(new THREE.Vector3()), uMarch: V(new THREE.Vector4()), uTrace: V(new THREE.Vector4()), uAcc: V(new THREE.Vector4()), uBlur: V(new THREE.Vector4()),
    uTintShop: V(new THREE.Vector3(...TYPES.retail.t0)), uTintFacade: V(new THREE.Vector3(...TYPES.facade.t0)), uWhat: V(0),
    uGather: V(new THREE.Vector4()), uPassK: V(new THREE.Vector4()), uMix: V(new THREE.Vector4()), uContact: V(new THREE.Vector4()), uBase: V(null), uBaseSky: V(null), uOldRatio: V(null), uPlace: V(1), uTop: V(null), uPlane: V(new THREE.Vector4()), uCeil: rt.rtUniforms.uCeil, uCeilXf: rt.rtUniforms.uCeilXf, uCeilTexel: rt.rtUniforms.uCeilTexel,
  };
  const settings = { /** steps of the march through the depth buffer */ steps: { medium: 8, high: 12, ultra: 16 }, /** its length: share of the distance, shortest, longest (m) */ reach: [.12, .35, 3], /** largest radius of the blur, share of the picture height */ blur: .11, taps: { medium: 8, high: 10, ultra: 12 }, /** rays averaged while the view rests */ rest: 192, /** brightest radiance one ray may bring home, in units of white */ cap: [150, 150], /** colours of the last picture for things the camera sees */ screen: true, /** luminaires of the ceiling from the lamp map, without noise */ steady: true,
    /** 0 = no final gather; samples averaged, frames until it has faded in, share lost per moving frame, length of the depth march (m) */ gather: 1, average: 512, fadeIn: 70, fadeOut: .03, near: .5, /** 0 = no contact shadows of the sun; shortest, longest (m) */ contact: 1, contactLength: [.03, .35] };
  const state = { on: false, rate: 0, view: 0, has: false, k: 0, w: 0, h: 0, prev: -1, /** frames gathered, 0..1 how much of a ratio is around */ g: 0, ratio: 0, gk: 0, rk: 0, clean: false }, R = { tiles: null, rays: null, rad: null, hist: [], out: null }, GT = {}, stats = { rate: 0, rays: 0, gathered: 0, contact: false, ready: false };

  // ---------------------------------------------------------------- passes
  const quads = new THREE.BufferGeometry(), quadMesh = new THREE.Mesh(quads, new THREE.MeshBasicMaterial()), full = new THREE.BufferGeometry(), fullMesh = new THREE.Mesh(full, quadMesh.material);
  full.setDrawRange(0, 3); const FULL = { vertexShader: 'out vec2 vUv; void main() { vUv = vec2(gl_VertexID == 1 ? 2. : 0., gl_VertexID == 2 ? 2. : 0.); gl_Position = vec4(vUv * 2. - 1., 0., 1.); }' }; // no vertex buffers: drawn outside of renderer.render() nobody would upload them
  let M = {}; const TILED = ['rays', 'trace', 'time', 'space'], SETS = { mirror: ['tiles', ...TILED, 'compose'], gather: ['gather', 'gtime', 'gblur', 'base', 'keep'] }, warm = { mirror: null, gather: null };
  /** src: replaced shader modules (test/rtfx: new texts without a page load) */
  function build(src = {}) {
    for (const m of Object.values(M)) m.dispose(); const t = { ...TRACE, ...FILTER, ...GATHER, ...src }, tiled = { vertexShader: t.TILE_VERT, side: THREE.DoubleSide };
    M = { tiles: gfx.material('rtfx:tiles', t.tilePass()), rays: gfx.material('rtfx:rays', t.rayPass(), own, tiled), trace: gfx.material('rtfx:trace', t.tracePass(rt.RT, far), { ...rt.rtUniforms, ...own }, tiled), time: gfx.material('rtfx:time', t.temporalPass(), own, tiled), space: gfx.material('rtfx:space', t.spatialPass(), own, tiled), view: gfx.material('rtfx:view', t.viewPass(), own),
      gather: gfx.material('rtfx:gather', t.gatherPass(rt.RT), { ...rt.rtUniforms, ...own }, FULL), gtime: gfx.material('rtfx:gather-time', t.gatherTime(), own, FULL), gblur: gfx.material('rtfx:gather-blur', t.gatherBlur(), own, FULL), base: gfx.material('rtfx:base', t.basePass(), own, { ...FULL, blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor, transparent: true }), compose: gfx.material('rtfx:compose', t.composePass(), own, FULL), keep: gfx.material('rtfx:keep', t.keepPass(), own, FULL) };
    state.has = false; state.g = state.ratio = 0; warm.mirror = warm.gather = null;
  }
  function draw(material, target, layer = 0) { renderer.setRenderTarget(target, layer); renderer.setClearColor(0x000000, 0); renderer.clear(true, false, false); material.uniformsNeedUpdate = true; renderer.renderBufferDirect(gfx.cam, null, quads, material, quadMesh, null); }

  build();
  /** programs are compiled in the background when they are needed for the first time; true = ready. Pictures for tests (ctx.deterministic) wait for them */
  function compiled(set) {
    if (ctx.deterministic) return true; if (warm[set] === null) {
      warm[set] = false; const s = new THREE.Scene(), P = pipeline.targets, D = renderer.state.buffers.depth, before = renderer.getRenderTarget(), mine = M; for (const k of SETS[set]) s.add(new THREE.Mesh(TILED.includes(k) ? quads : full, M[k]));
      renderer.setRenderTarget(P.hdr); if (gfx.reversed) D.setReversed(true); try { renderer.compileAsync(s, gfx.cam).then(() => { if (M === mine) warm[set] = true; }, e => ctx.report?.('rtfx.compile', e)); } finally { if (gfx.reversed) D.setReversed(false); renderer.setRenderTarget(before); } // same state as while drawing, otherwise three.js would build other programs
    } return warm[set]; }

  // ---------------------------------------------------------------- targets
  function free() { for (const t of [R.tiles, R.rays, R.rad, R.out, ...R.hist]) t?.dispose(); R.tiles = R.rays = R.rad = R.out = null; R.hist = []; state.w = 0; state.has = false; G.uRtfx.value = null; freeGather(); }
  function freeGather() { for (const k in GT) { for (const t of [GT[k]].flat()) t.dispose(); delete GT[k]; } state.g = state.ratio = 0; }
  function allocate(w, h, mode) {
    free(); state.w = w; state.h = h; state.mode = mode; const cw = mode ? w / 2 : w, ch = mode === 2 ? h / 2 : h, tw = Math.ceil(w / 16), th = Math.ceil(h / 16);
    R.tiles = gfx.target(tw, th, { type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, name: 'rtfx:tiles' }); R.rays = gfx.target(cw, ch, { ...HALF, name: 'rtfx:rays' }); R.rad = gfx.target(cw, ch, { ...HALF, count: 2, name: 'rtfx:rad' }); R.rad.textures[1].format = THREE.RedFormat;
    R.hist = [0, 1].map(i => gfx.target(w, h, { ...HALF, count: 2, name: 'rtfx:history' + i })); R.out = new THREE.WebGLArrayRenderTarget(w, h, 2, { ...HALF, format: THREE.RGBAFormat, depthBuffer: false, stencilBuffer: false, generateMipmaps: false }); R.out.texture.name = 'rtfx';
    quads.setDrawRange(0, tw * th * 6); own.uTiles.value = R.tiles.texture; own.uTileN.value.set(tw, th); own.uTileUv.value.set(16 / w, 16 / h); own.uRays.value = R.rays.texture; own.uRad.value = R.rad.texture; own.uTop.value = R.rad.textures[1]; G.uRtfx.value = R.out.texture;
    renderer.setRenderTarget(R.out, 1); renderer.setClearColor(0xffffff, 1); renderer.clear(true, false, false); state.clean = true; stats.rays = cw * ch;
  }
  function allocateGather(T) {
    const { w, h } = state, full = (name, o) => gfx.target(w, h, { ...HALF, name: 'rtfx:' + name, ...o }), mode = state.gmode; GT.rad = gfx.target(mode ? w / 2 : w, mode === 2 ? h / 2 : h, { ...HALF, name: 'rtfx:gather' }); GT.hist = [0, 1].map(i => full('gathered' + i, { count: 2 })); GT.blur = [0, 1].map(i => full('blur' + i)); GT.now = full('base', { depthBuffer: true, depthTexture: T.depth }); GT.base = full('bases'); GT.sky = full('bases:sky');
  }

  // ---------------------------------------------------------------- frame
  function render(a) {
    const T = a.targets, on = G.uRtfxOn.value; if (!state.on || !T.gloss) { on.x = 0; state.has = false; return; }
    const w = T.normal.width, h = T.normal.height, mode = state.rate > .75 ? 0 : state.rate > .3 ? 1 : 2; if (w !== state.w || h !== state.h || mode !== state.mode) allocate(w, h, mode);
    const name = ctx.quality.name, rest = a.still > 1, n = G.uFrame.value, s = settings, tier = o => o[name] ?? o.high; if (state.prev !== n - 1 && !rest) state.has = false; state.prev = n; if (!a.last) state.has = false;
    own.uGrid.value.set(mode ? 1 : 0, mode === 2 ? 1 : 0, mode === 1 ? n & 1 : n & 3, mode); own.uLast.value = a.last?.color || null; own.uMarch.value.set(a.last ? tier(s.steps) : 0, ...s.reach); own.uTrace.value.set((rest ? s.cap[1] : s.cap[0]) / Math.max(G.uExposure.value, 1e-9), a.last ? 1 : 0, s.screen ? 1 : 0, 0);
    const lv = on.w >= 0 ? rt.rtUniforms.uRtLevel.value[on.w] : null, H = lv && ctx.materials?.light?.rooms[G.uOfficeCount.value + on.w]?.H; own.uPlane.value.set(s.steady && H && lv.w > .5 && lv.y < .5 ? 1 : 0, lv && H ? lv.x + H : 0, Math.max(0, on.w), 0);
    own.uAcc.value.set(rest ? 1 : 0, s.rest, state.has ? 1 : 0, G.uExposure.value); own.uBlur.value.set(Math.max(2, s.blur * h), tier(s.taps), 1, 0);
    gfx.draw(M.tiles, R.tiles); draw(M.rays, R.rays); draw(M.trace, R.rad);
    const old = R.hist[state.k], now = R.hist[state.k ^= 1]; own.uH0.value = old.textures[0]; own.uH1.value = old.textures[1]; draw(M.time, now); own.uS0.value = now.textures[0]; own.uS1.value = now.textures[1]; draw(M.space, R.out, 0);
    light(a, T, rest, name);
    own.uPrevJ.value.copy(G.uViewProj.value); own.uPrevJInv.value.copy(G.uInvViewProj.value); own.uPrevCam.value.copy(G.uCamPos.value); state.has = true; stats.ready = true;
  }
  const pass = (m, target, layer = 0) => { m.uniformsNeedUpdate = true; renderer.setRenderTarget(target, layer); renderer.renderBufferDirect(gfx.cam, null, full, m, fullMesh, null); }, clear = (t, layer = 0, c = 0) => { renderer.setRenderTarget(t, layer); renderer.setClearColor(c ? 0xffffff : 0, c); renderer.clear(true, false, false); };
  const dark = [new THREE.Vector4(), new THREE.Vector4()]; /** draws with all lamps off if k = 0 */ function lamps(k, fn) { const { uLampA: A, uLampB: B } = G; if (k) return fn(); dark[0].copy(A.value); dark[1].copy(B.value); A.value.set(0, 0, 0, 0); B.value.set(0, 0, 0, 0); try { fn(); } finally { A.value.copy(dark[0]); B.value.copy(dark[1]); } }
  /** layer 1 of the result: ratio of the gather, contact shadows */
  function light(a, T, rest, name) {
    const s = settings, on = G.uRtfxOn.value, rate = s.gather ? (ctx.quality.gather ?? GATHER_RATE[name] ?? 0) : 0, steps = s.contact ? CONTACT[name] ?? 0 : 0, sun = G.uSunE.value.x + G.uSunE.value.y + G.uSunE.value.z > 1e-6, contact = steps > 0 && sun, n = G.uFrame.value; let fresh = 0;
    if (!rest) state.g = 0; if (!a.last) state.ratio = 0; if (!rate && GT.rad) freeGather();
    if (rest && rate > 0 && compiled('gather')) {
      const mode = rate > .75 ? 0 : rate > .3 ? 1 : 2; if (GT.rad && mode !== state.gmode) freeGather(); state.gmode = mode; if (!GT.rad) allocateGather(T);
      // light that the uber shader takes from its maps, for the plain surfaces of this picture: in turn everything, and without lamps. Later now and then again for what a passing car has hidden
      const lit = G.uLampA.value.lengthSq() + G.uLampB.value.lengthSq() > 0, turn = state.g < 8 ? state.g : state.g % 64; if (!state.g) { clear(GT.base); clear(GT.sky); }
      if (turn < (lit ? 8 : 4) && (state.g < 8 || turn < 2)) { const k = lit ? 1 - (turn & 1) : 1, w = on.w, y = on.y; on.w = -2; on.y = 0; clear(GT.now); lamps(k, () => a.drawOpaque()); on.w = w; on.y = y; own.uS0.value = GT.now.texture; pass(M.base, k ? GT.base : GT.sky); }
      const g = own.uGrid.value, keep = g.clone(); g.set(mode ? 1 : 0, mode === 2 ? 1 : 0, mode === 1 ? n & 1 : n & 3, mode); own.uGather.value.set(a.last ? 1 : 0, 40 / Math.max(G.uExposure.value, 1e-9), 8, s.near); own.uTrace.value.x = s.cap[1] / Math.max(G.uExposure.value, 1e-9); clear(GT.rad); own.uPlace.value = 1; lamps(0, () => pass(M.gather, GT.rad)); if (on.w >= 0) { own.uPlace.value = 2; pass(M.gather, GT.rad); }
      own.uRad.value = GT.rad.texture; const old = GT.hist[state.gk], now = GT.hist[state.gk ^= 1]; own.uH0.value = old.textures[0]; own.uH1.value = old.textures[1]; own.uAcc.value.set(state.g > 0 ? 1 : 0, s.average, 0, 0); pass(M.gtime, now); state.g++;
      own.uS0.value = now.textures[0]; own.uS1.value = now.textures[1]; const R0 = .045 * state.h; own.uPassK.value.set(R0, 12, 0, 0); pass(M.gblur, GT.blur[0]); own.uS0.value = GT.blur[0].texture; own.uPassK.value.set(R0 * .4, 8, 2, 0); pass(M.gblur, GT.blur[1]);
      own.uS0.value = GT.blur[1].texture; own.uBase.value = GT.base.texture; own.uBaseSky.value = (lit ? GT.sky : GT.base).texture; g.copy(keep); own.uRad.value = R.rad.texture; fresh = state.g < 3 ? 0 : Math.min(1, .03 + (state.g / s.fadeIn) ** 2);
    }
    const alive = fresh > 0 || state.ratio > .02; stats.gathered = state.g; stats.contact = contact; on.y = alive ? 1 : 0; on.z = contact ? 1 : 0; if (!alive && !contact) { if (!state.clean) { clear(R.out, 1, 1); state.clean = true; } return; }
    GT.ratio ??= alive ? [0, 1].map(i => gfx.target(state.w, state.h, { ...HALF, name: 'rtfx:ratio' + i })) : undefined; if (!GT.ratio) delete GT.ratio; own.uOldRatio.value = GT.ratio?.[state.rk].texture || null;
    own.uMix.value.set(fresh, rest ? 0 : s.fadeOut, state.ratio > 0 && GT.ratio ? 1 : 0, rest ? 1 : 0); own.uContact.value.set(contact ? 1 : 0, steps, ...s.contactLength); pass(M.compose, R.out, 1); state.clean = false;
    if (alive) { pass(M.keep, GT.ratio[state.rk ^= 1]); state.ratio = fresh > 0 ? 1 : state.ratio * (1 - s.fadeOut); } else state.ratio = 0;
  }
  const remove = pipeline.addPass('afterPrepass', render); let removeView = null;
  /** before every frame: what is switched on, whose interior may be traced */
  function update() {
    const q = ctx.quality, rate = !able || (ctx.store?.get('rays') === 'off' && forced === null) ? 0 : forced ?? q.rtfx ?? RATE[q.name] ?? 0, scene = rt.rtUniforms.uRtPar.value.x >= 1; state.rate = rate; state.on = self.enabled && rate > 0 && scene && compiled('mirror'); stats.rate = state.on ? rate : 0; pipeline.gloss = self.enabled && rate > 0;
    const room = ctx.rt?.stats?.room; G.uRtfxOn.value.set(state.on ? 1 : 0, 0, 0, state.on && room >= 0 ? room : -1); if (!state.on && R.out && !(self.enabled && rate > 0)) free();
  }
  function setView(name) { state.view = Math.max(0, VIEWS.indexOf(name || '')); if (!state.view) { removeView?.(); removeView = null; return; } removeView ??= pipeline.addPass('overlay', () => { if (!R.out) return; const v = VIEWS[state.view]; own.uS0.value = (v === 'light' ? GT.blur?.[1] : v === 'base' ? GT.base : v === 'raw' ? GT.rad : null)?.texture || R.hist[state.k].textures[0]; own.uWhat.value = state.view; M.view.uniformsNeedUpdate = true; gfx.draw(M.view, null); }); }
  if (want && Number.isNaN(+want)) setView(want);
  canvas.addEventListener('webglcontextlost', () => { free(); G.uRtfxOn.value.set(0, 0, 0, -1); });
  const self = { /** false = the analytic mirror images of before, frees the memory */ enabled: forced !== 0, settings, stats, views: VIEWS, setView, update, targets: R, gather: GT, /** average of the mirror image before the blur */ get latest() { return R.hist[state.k]; }, swap(src) { build(src); }, reset() { state.has = false; }, dispose() { remove(); removeView?.(); free(); pipeline.gloss = false; G.uRtfxOn.value.set(0, 0, 0, -1); } };
  return self;
}
