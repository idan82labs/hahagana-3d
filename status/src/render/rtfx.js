// Ray-traced light on everything that is not glass (glass.js traces its own). Runs between prepass and opaque pass (stage afterPrepass), so the uber shader finds the result of this frame in uRtfx: README "Ray-traced light".
// 1. mirror images on floors, wet asphalt, stone, lacquer, car paint: the prepass writes the mirroring layer (targets.gloss) -> tiles that mirror at all -> rays (short march in the depth buffer, then the hierarchy of the
//    Rust engine) -> average over time along the mirror image -> blur in the shape of the lobe
// 2. final gather, in every frame: diffuse rays + lamps with shadow rays -> average over time along the surfaces -> blur that shrinks as the average grows -> irradiance for the uber shader, in place of its maps and guesses
// 3. contact shadows of the sun: a march in the depth buffer over what the shadow map cannot resolve
import * as THREE from 'three';
import { G } from './globals.js';
import * as TRACE from './glsl/rtfx_trace.glsl.js';
import * as FILTER from './glsl/rtfx_filter.glsl.js';
import * as GATHER from './glsl/rtfx_gather.glsl.js';
import { LADDER, TIER, GOAL, createGovernor } from './rtfx_density.js';

/** one ray for a cell of 1, 2, 4, 8 or 16 pixels: size of the cell as shifts */
const CELL = [[0, 0], [1, 0], [1, 1], [2, 1], [2, 2]], modeOf = r => (r > .75 ? 0 : r > .37 ? 1 : r > .18 ? 2 : r > .09 ? 3 : 4), raysOf = r => Math.max(1, Math.round(r));
const VIEWS = ['', 'mirror', 'way', 'count', 'tiles', 'gather', 'contact', 'rough', 'normal', 'collected', 'from', 'raw'];

export async function create(ctx) {
  const { pipeline, params, canvas } = ctx, gfx = pipeline?.gfx; if (!gfx) throw new Error('rtfx: no pipeline');
  const { renderer, gl } = gfx, rt = await import('../rt/trace.glsl.js'), { TYPES } = await import('./glsl/glass_optics.glsl.js'); let far = null; try { far = (await import('../world/far_pano.glsl.js')).FAR_PANO; } catch { /* no far view: the sky alone */ }
  const want = params?.get('rtfx'), forced = want === null || want === undefined || want === '' || Number.isNaN(+want) ? null : +want, able = !!gl.getExtension('EXT_color_buffer_float') || !!gl.getExtension('EXT_color_buffer_half_float');
  const V = v => ({ value: v }), HALF = { type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter };
  const own = {
    uGrid: V(new THREE.Vector4()), uTiles: V(null), uTileN: V(new THREE.Vector2()), uTileUv: V(new THREE.Vector2()), uRays: V(null), uRad: V(null), uLast: V(null), uH0: V(null), uH1: V(null), uS0: V(null), uS1: V(null),
    uPrevJ: V(new THREE.Matrix4()), uPrevJInv: V(new THREE.Matrix4()), uPrevCam: V(new THREE.Vector3()), uMarch: V(new THREE.Vector4()), uTrace: V(new THREE.Vector4()), uAcc: V(new THREE.Vector4()), uBlur: V(new THREE.Vector4()),
    uTintShop: V(new THREE.Vector3(...TYPES.retail.t0)), uTintFacade: V(new THREE.Vector3(...TYPES.facade.t0)), uWhat: V(0),
    uGather: V(new THREE.Vector4()), uTurn: V(new THREE.Vector4()), uPassK: V(new THREE.Vector4()), uMix: V(new THREE.Vector4()), uContact: V(new THREE.Vector4()), uGeo: V(null), uGeoOld: V(null), uWhite: V(1), uTop: V(null), uPlane: V(new THREE.Vector4()), uCeil: rt.rtUniforms.uCeil, uCeilXf: rt.rtUniforms.uCeilXf, uCeilTexel: rt.rtUniforms.uCeilTexel,
  };
  const settings = { /** steps of the march through the depth buffer */ steps: { medium: 8, high: 12, ultra: 16 }, /** its length: share of the distance, shortest, longest (m) */ reach: [.12, .35, 3], /** largest radius of the blur, share of the picture height */ blur: .11, taps: { medium: 8, high: 10, ultra: 12 }, /** rays averaged while the view rests */ rest: 192, /** brightest radiance one ray may bring home, in units of white */ cap: [150, 150], /** colours of the last picture for things the camera sees */ screen: true, /** luminaires of the ceiling from the lamp map, without noise */ steady: true,
    /** 0 = no final gather; longest average in rays while the view moves, while it rests, after the light has changed; largest radius of the blur, share of the picture height; its taps per pass; length of the depth march (m) */ gather: 1, average: [48, 1024, 8], soft: .06, gatherTaps: { medium: 6, high: 8, ultra: 10 }, near: .5, /** 0 = no contact shadows of the sun; shortest, longest (m) */ contact: 1, contactLength: [.03, .35] };
  const state = { on: false, rate: 0, view: 0, has: false, k: 0, w: 0, h: 0, n: 0, prev: -1, /** gather: frames since it began, rays per pixel at rest, history in use, frames for which the old average counts less */ run: 0, g: 0, gk: 0, hurry: 0, gather: 0 }, R = { tiles: null, rays: null, rad: null, hist: [], out: null }, GT = {};
  const stats = { /** rays per pixel and frame, mirror images and gather */ rate: 0, gatherRate: 0, /** all rays of this frame, shadow rays included */ raysPerFrame: 0, /** the same per pixel of the picture */ perPixel: 0, /** diffuse rays per pixel gathered since the view rests */ collected: 0, mraysPerSecond: 0, /** ms of the graphics card for the rays and their filters, 0 = unknown */ gpu: 0, /** the same for the whole picture */ frame: 0, /** step on the ladder of rtfx_density.js */ step: -1, contact: false, ready: false };

  // ---------------------------------------------------------------- passes
  const quads = new THREE.BufferGeometry(), quadMesh = new THREE.Mesh(quads, new THREE.MeshBasicMaterial()), full = new THREE.BufferGeometry(), fullMesh = new THREE.Mesh(full, quadMesh.material);
  full.setDrawRange(0, 3); const FULL = { vertexShader: 'out vec2 vUv; void main() { vUv = vec2(gl_VertexID == 1 ? 2. : 0., gl_VertexID == 2 ? 2. : 0.); gl_Position = vec4(vUv * 2. - 1., 0., 1.); }' }; // no vertex buffers: drawn outside of renderer.render() nobody would upload them
  let M = {}; const TILED = ['rays', 'trace', 'time', 'space'], SETS = { mirror: ['tiles', ...TILED, 'geo', 'compose'], gather: ['gather', 'gtime', 'gblur', 'gout'] }, warm = { mirror: null, gather: null };
  /** src: replaced shader modules (test/rtfx: new texts without a page load) */
  function build(src = {}) {
    for (const m of Object.values(M)) m.dispose(); const t = { ...TRACE, ...FILTER, ...GATHER, ...src }, tiled = { vertexShader: t.TILE_VERT, side: THREE.DoubleSide };
    M = { tiles: gfx.material('rtfx:tiles', t.tilePass()), rays: gfx.material('rtfx:rays', t.rayPass(), own, tiled), trace: gfx.material('rtfx:trace', t.tracePass(rt.RT, far), { ...rt.rtUniforms, ...own }, tiled), time: gfx.material('rtfx:time', t.temporalPass(), own, tiled), space: gfx.material('rtfx:space', t.spatialPass(), own, tiled), view: gfx.material('rtfx:view', t.viewPass(), own),
      geo: gfx.material('rtfx:geo', t.geoPass(), own, FULL), gather: gfx.material('rtfx:gather', t.gatherPass(rt.RT), { ...rt.rtUniforms, ...own }, { ...FULL, blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor, transparent: true }),
      gtime: gfx.material('rtfx:gather-time', t.gatherTime(), own, FULL), gblur: gfx.material('rtfx:gather-blur', t.gatherBlur(), own, FULL), gout: gfx.material('rtfx:gather-out', t.gatherBlur(true), own, FULL), compose: gfx.material('rtfx:compose', t.composePass(), own, FULL) };
    state.has = false; state.run = state.g = 0; warm.mirror = warm.gather = null;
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
  function freeGather() { for (const k in GT) { for (const t of [GT[k]].flat()) t.dispose(); delete GT[k]; } state.run = state.g = 0; }
  /** the targets that hold one texel per ray: another density replaces them, the averages stay */
  const cells = (old, mode, o, format) => { old?.dispose(); const [x, y] = CELL[mode], t = gfx.target(Math.ceil(state.w / (1 << x)), Math.ceil(state.h / (1 << y)), { ...HALF, ...o }); if (format) t.textures[1].format = format; return t; };
  function allocate(w, h) {
    free(); state.w = w; state.h = h; state.mode = -1; const tw = Math.ceil(w / 16), th = Math.ceil(h / 16); R.tiles = gfx.target(tw, th, { type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, name: 'rtfx:tiles' });
    R.hist = [0, 1].map(i => gfx.target(w, h, { ...HALF, count: 2, name: 'rtfx:history' + i })); R.out = new THREE.WebGLArrayRenderTarget(w, h, 3, { ...HALF, format: THREE.RGBAFormat, depthBuffer: false, stencilBuffer: false, generateMipmaps: false }); R.out.texture.name = 'rtfx';
    quads.setDrawRange(0, tw * th * 6); own.uTiles.value = R.tiles.texture; own.uTileN.value.set(tw, th); own.uTileUv.value.set(16 / w, 16 / h); G.uRtfx.value = R.out.texture;
  }
  function allocateGather() { const { w, h } = state, full = (name, o) => gfx.target(w, h, { ...HALF, name: 'rtfx:' + name, ...o }); freeGather(); state.gmode = -1; GT.hist = [0, 1].map(i => full('gathered' + i, { count: 2 })); GT.blur = [0, 1].map(i => full('blur' + i, { count: 2 })); GT.geo = [0, 1].map(i => full('geo' + i)); }

  // ---------------------------------------------------------------- density: as many rays as the graphics card has time for
  const tq = gl.getExtension('EXT_disjoint_timer_query_webgl2'), clock = { free: [], busy: [], open: null }, cover = { mirror: .5, gather: .9, next: 0, sync: null, pbo: null, px: null }, time = { /** ms of the graphics card for the rays and their filters, for the whole picture; 0 = unknown */ gpu: 0, frame: 0 }, gov = createGovernor(cover, time);
  /** time of the graphics card: in most frames of the passes here, in some of the whole picture. Queries of one kind cannot be nested, so the profile of the pipeline goes first */
  function tick(kind) { if (!tq || clock.open || ctx.deterministic || pipeline.stats.profile || clock.busy.length > 12) return; const q = clock.free.pop() || { q: gl.createQuery() }; q.kind = kind; q.step = gov.state.step; gl.beginQuery(tq.TIME_ELAPSED_EXT, q.q); clock.open = q; }
  function tock() { if (!clock.open) return; gl.endQuery(tq.TIME_ELAPSED_EXT); clock.busy.push(clock.open); clock.open = null; }
  function readClock() {
    if (!clock.busy.length) return; const bad = gl.getParameter(tq.GPU_DISJOINT_EXT);
    while (clock.busy.length && gl.getQueryParameter(clock.busy[0].q, gl.QUERY_RESULT_AVAILABLE)) { const q = clock.busy.shift(), ms = gl.getQueryParameter(q.q, gl.QUERY_RESULT) / 1e6; clock.free.push(q); if (!bad && q.step === gov.state.step && ms < 400) time[q.kind] = time[q.kind] ? time[q.kind] + (ms - time[q.kind]) * .25 : ms; }
  }
  /** share of the picture that mirrors and that gathers, from the tiles, without waiting for the graphics card */
  function readCover() {
    const c = cover, T = R.tiles; if (!T) return; const bytes = T.width * T.height * 4;
    if (c.sync) { const s = gl.clientWaitSync(c.sync, 0, 0); if (s === gl.TIMEOUT_EXPIRED) return; gl.deleteSync(c.sync); c.sync = null; if (c.px?.length !== bytes) return; gl.bindBuffer(gl.PIXEL_PACK_BUFFER, c.pbo); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, c.px); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); let m = 0, g = 0; for (let i = 0; i < bytes; i += 4) { m += c.px[i + 1]; g += c.px[i + 2]; } c.mirror = m / bytes * 4 / 255; c.gather = g / bytes * 4 / 255; }
    else if (--c.next < 0) { c.next = 20; c.pbo ??= gl.createBuffer(); if (c.px?.length !== bytes) c.px = new Uint8Array(bytes); const old = renderer.getRenderTarget(); renderer.setRenderTarget(T); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, c.pbo); gl.bufferData(gl.PIXEL_PACK_BUFFER, bytes, gl.STREAM_READ); gl.readPixels(0, 0, T.width, T.height, gl.RGBA, gl.UNSIGNED_BYTE, 0); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); c.sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); renderer.setRenderTarget(old); }
  }

  // ---------------------------------------------------------------- frame
  /** sets which pixel of its cell a ray starts from, and counts the rays of that pixel: the noise of common.glsl.js is a sequence per pixel, every second or fourth member of it alone would be a poor one. ray k of `of` in this frame */
  function turn(mode, k, of) { const [x, y] = CELL[mode], n = state.n; own.uGrid.value.set(x, y, n & ((1 << (x + y)) - 1), mode); G.uFrame.value = (n >> (x + y)) * of + k; }
  function render(a) {
    const T = a.targets, on = G.uRtfxOn.value; if (!state.on || !T.gloss) { on.x = on.y = on.z = 0; state.has = false; state.run = 0; return; }
    const w = T.normal.width, h = T.normal.height, mode = modeOf(state.rate); if (w !== state.w || h !== state.h) allocate(w, h); if (mode !== state.mode) { state.mode = mode; R.rays = cells(R.rays, mode, { name: 'rtfx:rays' }); R.rad = cells(R.rad, mode, { count: 2, name: 'rtfx:rad' }, THREE.RedFormat); own.uRays.value = R.rays.texture; } if (state.n % 8) tick('gpu');
    const n = state.n = G.uFrame.value, rest = a.still > 1; if ((state.prev !== n - 1 && !rest) || !a.last) state.has = false; state.prev = n;
    try { mirror(a, rest, mode); light(a, rest); } finally { G.uFrame.value = n; if (clock.open?.kind === 'gpu') tock(); }
    own.uPrevJ.value.copy(G.uViewProj.value); own.uPrevJInv.value.copy(G.uInvViewProj.value); own.uPrevCam.value.copy(G.uCamPos.value); state.has = true; stats.ready = true;
  }
  /** layer 0 of the result: what glossy things mirror */
  function mirror(a, rest, mode) {
    const on = G.uRtfxOn.value, name = ctx.quality.name, s = settings, tier = o => o[name] ?? o.high, count = raysOf(state.rate), white = 1 / Math.max(G.uExposure.value, 1e-9);
    own.uLast.value = a.last?.color || null; own.uMarch.value.set(a.last ? tier(s.steps) : 0, ...s.reach); own.uTrace.value.set((rest ? s.cap[1] : s.cap[0]) * white, a.last ? 1 : 0, s.screen ? 1 : 0, 0); own.uBlur.value.set(Math.max(2, s.blur * state.h), tier(s.taps), 1, 0);
    const lv = on.w >= 0 ? rt.rtUniforms.uRtLevel.value[on.w] : null, H = lv && ctx.materials?.light?.rooms[G.uOfficeCount.value + on.w]?.H; own.uPlane.value.set(s.steady && H && lv.w > .5 && lv.y < .5 ? 1 : 0, lv && H ? lv.x + H : 0, Math.max(0, on.w), 0);
    gfx.draw(M.tiles, R.tiles); own.uRad.value = R.rad.texture; own.uTop.value = R.rad.textures[1];
    for (let k = 0; k < count; k++) { // the second ray of a frame goes on where the first has stopped, like a view that rests
      turn(mode, k, count); draw(M.rays, R.rays); draw(M.trace, R.rad); own.uAcc.value.set(rest || k ? 1 : 0, rest ? s.rest : 24 + k, state.has || k ? 1 : 0, G.uExposure.value);
      const old = R.hist[state.k], now = R.hist[state.k ^= 1]; own.uH0.value = old.textures[0]; own.uH1.value = old.textures[1]; draw(M.time, now); }
    G.uFrame.value = state.n; own.uS0.value = R.hist[state.k].textures[0]; own.uS1.value = R.hist[state.k].textures[1]; draw(M.space, R.out, 0);
  }
  const pass = (m, target, layer = 0) => { m.uniformsNeedUpdate = true; renderer.setRenderTarget(target, layer); renderer.renderBufferDirect(gfx.cam, null, full, m, fullMesh, null); }, clear = (t, layer = 0) => { renderer.setRenderTarget(t, layer); renderer.setClearColor(0, 0); renderer.clear(true, false, false); };
  const dark = [new THREE.Vector4(), new THREE.Vector4()]; /** draws with all lamps off */ function unlit(fn) { const { uLampA: A, uLampB: B } = G; dark[0].copy(A.value); dark[1].copy(B.value); A.value.set(0, 0, 0, 0); B.value.set(0, 0, 0, 0); try { fn(); } finally { A.value.copy(dark[0]); B.value.copy(dark[1]); } }
  const sun = new Float64Array(18), was = new Float64Array(18); /** has the light changed since the last frame, as a share of what it is */
  function change() { const g = G, d = g.uSunDir.value, e = g.uSunE.value, z = g.uSkyZen.value, l = g.uSkyLow.value, A = g.uLampA.value, B = g.uLampB.value, y = e.x + e.y + e.z; let c = 0; sun.set([d.x * y, d.y * y, d.z * y, e.x, e.z, z.x, z.y, z.z, l[0].y, l[2].y, A.x, A.y, A.z, A.w, B.x, B.y, B.z, B.w]); for (let i = 0; i < 18; i++) { const top = i < 5 ? y : i < 10 ? z.y + l[0].y + l[2].y : 1; c = Math.max(c, Math.abs(sun[i] - was[i]) / Math.max(top, 1e-4)); } was.set(sun); return c; }
  /** layers 1 and 2: gathered light, contact shadows of the sun */
  function light(a, rest) {
    const s = settings, on = G.uRtfxOn.value, name = ctx.quality.name, tier = o => o[name] ?? o.high, rate = state.gather, steps = s.contact ? TIER[name]?.contact ?? 0 : 0, contact = steps > 0 && G.uSunE.value.x + G.uSunE.value.y + G.uSunE.value.z > 1e-6, go = rate > 0 && compiled('gather'), moved = change(); stats.contact = contact; on.y = go ? 1 : 0; on.z = contact ? 1 : 0; if (!rate && GT.hist) freeGather(); if (!rest) state.g = 0; if (!go && !contact) return;
    if (go) { const mode = modeOf(rate); if (!GT.hist) allocateGather(); if (state.gmode !== mode) { state.gmode = mode; GT.rad = cells(GT.rad, mode, { count: 2, name: 'rtfx:gather' }, THREE.RGFormat); } } GT.geo ??= [0, 1].map(i => gfx.target(state.w, state.h, { ...HALF, name: 'rtfx:geo' + i })); state.gk ^= 1; const k = state.gk; pass(M.geo, GT.geo[k]); own.uGeo.value = GT.geo[k].texture; own.uGeoOld.value = GT.geo[k ^ 1].texture;
    if (go) {
      const count = raysOf(rate), white = 1 / Math.max(G.uExposure.value, 1e-9), top = moved > .02 ? s.average[2] : rest ? s.average[1] : s.average[0] * Math.max(1, count * .7), P = own.uPassK.value; own.uWhite.value = white; own.uGather.value.set(a.last ? 1 : 0, 400 * white, tier(s.steps) * .7 | 0, s.near); state.hurry = state.has ? Math.max(0, state.hurry - 1) : 0; clear(GT.rad);
      for (let i = 0; i < count; i++) { turn(state.gmode, i, count); own.uTurn.value.set(1, 0, 1, 0); unlit(() => pass(M.gather, GT.rad)); if (on.w >= 0) { own.uTurn.value.x = 2; pass(M.gather, GT.rad); } } G.uFrame.value = state.n;
      const old = GT.hist[k ^ 1], now = GT.hist[k]; own.uRad.value = GT.rad.textures[0]; own.uTop.value = GT.rad.textures[1]; own.uH0.value = old.textures[0]; own.uH1.value = old.textures[1]; own.uAcc.value.set(state.has && state.run > 0 ? 1 : 0, state.hurry > 0 ? Math.min(top, s.average[2]) : top, count, rest ? 1 : 0); pass(M.gtime, now);
      const from = t => { own.uS0.value = t.textures[0]; own.uS1.value = t.textures[1]; }, taps = tier(s.gatherTaps); from(now); P.set(s.soft * state.h, taps, 0, 1); pass(M.gblur, GT.blur[0]); from(GT.blur[0]); P.set(s.soft * state.h, taps, 1, .55); pass(M.gblur, GT.blur[1]); from(GT.blur[1]); P.set(s.soft * state.h, taps, 2, .3);
      state.run = state.has ? state.run + 1 : 1; state.g += rate; own.uMix.value.set(ctx.deterministic ? 1 : Math.min(1, state.run / 8), 0, 0, 0); pass(M.gout, R.out, 1);
    } else own.uMix.value.set(0, 0, 0, 0);
    own.uContact.value.set(contact ? 1 : 0, steps, ...s.contactLength); pass(M.compose, R.out, 2);
  }
  const remove = pipeline.addPass('afterPrepass', render); let removeView = null;
  /** before every frame: what is switched on, how dense, whose interior may be traced */
  function update(dt = 0) {
    tock(); const q = ctx.quality, name = q.name, rays = ctx.store?.get('rays') ?? 'auto', wish = able && self.enabled && !!TIER[name] && (rays !== 'off' || forced !== null) && (forced ?? 1) > 0, scene = rt.rtUniforms.uRtPar.value.x >= 1; state.on = wish && scene && compiled('mirror'); pipeline.gloss = wish; let rate = 0, gather = 0;
    if (state.on) { if (tq) readClock(); if (!ctx.deterministic) { readCover(); gov.step(dt, name, rays === 'dense', ctx.resolution?.enough ?? true); } [rate, gather] = LADDER[ctx.deterministic ? TIER[name].fixed : gov.state.step]; rate = settings.rate ?? forced ?? rate; gather = settings.gather ? settings.gatherRate ?? gather : 0; }
    state.rate = rate; state.gather = gather; const room = ctx.rt?.stats?.room; G.uRtfxOn.value.set(state.on ? 1 : 0, 0, 0, state.on && room >= 0 ? room : -1); if (!wish && R.out) free();
    const px = state.w * state.h, s = stats; s.rate = rate; s.gatherRate = gather; s.step = state.on ? gov.state.step : -1; s.gpu = time.gpu; s.frame = time.frame; s.raysPerFrame = state.on ? Math.round(px * (rate * cover.mirror + 2 * gather * cover.gather)) : 0; s.perPixel = px ? s.raysPerFrame / px : 0; s.collected = Math.round(state.g); s.mraysPerSecond = s.raysPerFrame / Math.max(gov.state.ms, 1) / 1000; if (state.on && state.n % 8 === 7) tick('frame');
  }
  const removeClock = pipeline.addPass('overlay', () => { if (clock.open?.kind === 'frame') tock(); });
  function setView(name) { state.view = Math.max(0, VIEWS.indexOf(name || '')); if (!state.view) { removeView?.(); removeView = null; return; } removeView ??= pipeline.addPass('overlay', () => { if (!R.out) return; const v = VIEWS[state.view]; own.uS0.value = (v === 'collected' ? GT.hist?.[state.gk] : v === 'raw' ? GT.rad : null)?.textures[0] || R.hist[state.k].textures[0]; own.uWhat.value = state.view; M.view.uniformsNeedUpdate = true; gfx.draw(M.view, null); }); }
  if (want && Number.isNaN(+want)) setView(want);
  ctx.store?.on?.('*', k => { if (['time', 'lights', 'weather', 'level', 'office', 'state', 'cutaway', 'explode'].includes(k)) state.hurry = 12; }); // the old average is of another light
  canvas.addEventListener('webglcontextlost', () => { Object.assign(clock, { free: [], busy: [], open: null }); cover.sync = cover.pbo = null; free(); G.uRtfxOn.value.set(0, 0, 0, -1); });
  const self = { /** false = the analytic mirror images of before, frees the memory */ enabled: forced !== 0, settings, stats, views: VIEWS, setView, update, targets: R, gather: GT, /** average of the mirror image before the blur */ get latest() { return R.hist[state.k]; }, swap(src) { build(src); }, reset() { state.has = false; }, /** for the governor of the picture size in main.js: length of a frame that is aimed at (ms), can the density still give time back */ get goal() { return state.on ? gov.state.goal : GOAL.auto; }, get spare() { return state.on && gov.spare; }, dispose() { remove(); removeClock(); removeView?.(); free(); pipeline.gloss = false; G.uRtfxOn.value.set(0, 0, 0, -1); } };
  return self;
}
