// Glass of the building: optics and pane shapes in glsl/glass_optics.glsl.js, shaders in glsl/glass_shade.glsl.js, light patches on the ground in glsl/glass_caustics.glsl.js.
// Passes of a frame (hooks of pipeline.js):
//   afterOpaque  1. G-buffer: bent normal + distance of the main pane of every pixel (coated and shop glass wins over balustrades and partitions, then the nearest)
//                2. one ray per glass pixel against the hierarchy of ../rt (tiers: high, ultra 1 · medium 1/2 · low none, environment only)
//                3. panes behind the main one: tint + mirrored environment, blended onto the scene
//   (copy)       the pipeline copies the scene, glass materials read it as "what is behind the pane"
//   glass list   4. the main pane: mirror image, ghost of the inner sheet, shifted view, blinds, dust, markings
//   afterGlass   5. panes in front of the main one, blended
import * as THREE from 'three';
import { G } from './globals.js';
import { TYPES, TYPE_OF } from './glsl/glass_optics.glsl.js';
import './glsl/glass_caustics.glsl.js';
import { glassVertex, glassGbuffer, glassTrace, glassMain, glassLayer, glassLite } from './glsl/glass_shade.glsl.js';
import { lean, lite } from '../core/quality.js'; import { shown } from './direct.js'; import { houseOf } from '../core/house.js';

const TEXELS = 6, ROWS = 1024, OFFICES = 256, MARK = { none: 0, dots: 1, lines: 2, band: 3 }, BLIND = { roller: 0, curtain: 1 }, QN = { low: 0, medium: lean ? 1 : 2 /* computers: a change of quality compiles nothing */, high: 2, ultra: 2 }, VIEWS = ['', 'mirror', 'through', 'normal', 'reflectance', 'slopes'];
const _c = new THREE.Color();

export async function create(ctx, { U, chunks, matIndex, uberVertex }) {
  const { renderer, params } = ctx, house = houseOf(ctx); let rt = null, far = null; try { rt = await import('../rt/trace.glsl.js'); } catch (e) { ctx.report?.('glass: no ray tracing', e); }
  try { far = (await import('../world/far_pano.glsl.js')).FAR_PANO; } catch { /* the far view brings its sharp panorama later */ }

  // ---------------------------------------------------------------- table: one line per material row
  const tab = new Float32Array(TEXELS * ROWS * 4), tabTex = new THREE.DataTexture(tab, TEXELS, ROWS, THREE.RGBAFormat, THREE.FloatType), types = {};
  function row(id, t) {
    types[id] = t; const i = matIndex(id); if (i >= ROWS) return;
    tab.set([...t.r0, t.ghost, ...t.b0, t.thick, ...t.t0, t.strong, t.kind, t.dirt, t.smudge, MARK[t.mark] ?? 0, t.tilt, t.bow, t.wave, t.frost || 0, ...(t.edge || [0, 0, 0]), t.edge ? 1 : 0], i * TEXELS * 4); tabTex.needsUpdate = true;
  }
  for (const [id, d] of Object.entries(ctx.matDefs || {})) if (TYPE_OF[id] || d.flags?.includes('glass')) {
    const t = { ...TYPES[TYPE_OF[id] || 'partition'], ...(typeof d.glass === 'object' ? d.glass : {}) }; if (!TYPE_OF[id]) { _c.set(d.color || '#ffffff'); t.t0 = [_c.r, _c.g, _c.b].map(v => .9 * v ** .6); t.edge = null; } row(id, t);
  }
  { const d = ctx.matDefs?.alu_fin_side, m = d?.metal || 0, a = d?.avg || (d && _c.set(d.color).toArray()); if (a) G.uGlassFin.value.set(...a.map(v => v * (1 - m)), .04 * (1 - m) + m * a[1]); } // far panes mirror the flanks of the bars beside them (GLASS_FAR)
  U.uGlassT.value.set(...TYPES.facade.t0.map(v => v * .93), 1); // daylight arrives from all directions: 7 % less than at normal incidence

  // ---------------------------------------------------------------- facades that throw sunlight back, for facadeGlints(): [{ a, b (plan, outside on the right), y0, y1, first (m to the first mullion) }]
  function setGlints(list) { G.uGlintN.value = Math.min(6, list.length); list.slice(0, 6).forEach(({ a, b, y0, y1, first = 0 }, i) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]), nx = (b[1] - a[1]) / l * -.15, ny = (a[0] - b[0]) / l * -.15; G.uGlint.value[i].set(a[0] + nx, -a[1] - ny, b[0] + nx, -b[1] - ny); G.uGlintY.value[i].set(y0, y1, first); }); }
  { const { typical, low } = house.at, y1 = ctx.levels?.facade?.roof_band?.[0] ?? house.roofAt - .5, y0 = house.levels[low]?.ffl ?? 0, long = w => Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]); // the glazed fronts of the typical storey; the outline that all storeys share, where the plans have one
    ctx.assets?.jsonOpt('data/plan/common.json', null).then(p => p || (house.levels[typical] && ctx.assets.jsonOpt(`data/plan/${house.levels[typical].plan}.json`, null).then(p => p && { facade: (p.facade || []).filter(w => !w.screen).sort((a, b) => long(b) - long(a)) }))).then(p => { if (p && !G.uGlintN.value) setGlints(p.facade.filter(w => w.kind === 'curtain').map(w => ({ a: w.a, b: w.b, y0, y1, first: w.stations?.[1] }))); }); }

  // ---------------------------------------------------------------- blinds and curtains per office: r closed share, g mean drop, b kind, a tone. Office 0 = everything without a number
  const bl = new Uint8Array(OFFICES * 4), blTex = new THREE.DataTexture(bl, OFFICES, 1, THREE.RGBAFormat), byte = x => Math.round(255 * Math.min(1, Math.max(0, x)));
  /** office: index or 'all'. closed 0..1 = share of the windows with something in front (one in eight of them shut), drop 0..1 = how far down the others are on average (curtain: how far across), kind 'roller' | 'curtain', tone 0..1 dark to white */
  function setBlinds(office, { closed, drop, kind, tone } = {}) {
    for (let i = office === 'all' ? 0 : office, e = office === 'all' ? OFFICES : office + 1; i < e; i++) { if (closed !== undefined) bl[i * 4] = byte(closed); if (drop !== undefined) bl[i * 4 + 1] = byte(drop); if (kind !== undefined) bl[i * 4 + 2] = BLIND[kind] ?? 0; if (tone !== undefined) bl[i * 4 + 3] = byte(tone); }
    blTex.needsUpdate = true; ctx.pipeline?.history?.soften?.();
  }
  for (let i = 0; i < OFFICES; i++) { const h = k => (Math.sin(i * 12.9898 + k * 78.233) * 43758.5453) % 1 * .5 + .5, half = i && h(700) < 1 / 6; // one tenant in six has light screens half down in most windows (700: spread over the floors, not in the corner office of the indoor picture)
    bl.set(half ? [byte(.8), byte(.4 + .15 * h(5)), 0, byte(.825 + .045 * h(4))] : [byte(.23 * (i ? .4 + 1.2 * h(1) : 1)), byte(.2), i && h(3) > .78 ? 1 : 0, byte(.35 + .6 * h(4))], i * 4); } // the others: 3 % of the panes closed, 20 % between 5 and 35 % down
  const plan = new Uint8Array(160 * 88 * 12), planTex = new THREE.DataTexture(plan, 160, 88 * 12, THREE.RedFormat), { x: gx, y: gy, z: gk } = G.uHouseGrid.value; // office behind every half metre of the plan (house.glsl.js, GRID), for panes without a number of their own
  for (const o of ctx.offices || []) { const l = ctx.levels?.levels.findIndex(v => v.id === o.level) ?? -1, P = o.poly; if (l < 0 || !(P?.length > 2)) continue; const X = P.map(p => p[0]), Y = P.map(p => p[1]);
    for (let j = Math.max(0, Math.floor(Math.min(...Y) * gk) + gy), je = Math.min(87, Math.ceil(Math.max(...Y) * gk) + gy); j <= je; j++) for (let i = Math.max(0, Math.floor(Math.min(...X) * gk) + gx), ie = Math.min(159, Math.ceil(Math.max(...X) * gk) + gx); i <= ie; i++) {
      const x = (i + .5 - gx) / gk, y = (j + .5 - gy) / gk; let a = false; for (let k = 0, m = P.length - 1; k < P.length; m = k++) if (P[k][1] > y !== P[m][1] > y && x < (P[m][0] - P[k][0]) * (y - P[k][1]) / (P[m][1] - P[k][1]) + P[k][0]) a = !a; if (a) plan[(l * 88 + j) * 160 + i] = o.index; } }
  for (const t of [tabTex, blTex, planTex]) { t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; }

  // ---------------------------------------------------------------- materials
  const own = { uGlassTab: { value: tabTex }, uBlindTex: { value: blTex }, uPlanTex: { value: planTex }, uGlassPar: { value: new THREE.Vector4(0, 1, -1, Math.max(0, VIEWS.indexOf(params?.get('glass') || ''))) }, uGlassG: { value: null }, uGlassL: { value: null }, uGlassSign: { value: matIndex('fac_halo') }, /** sub-pixel offset of the last picture */ uGlassJit: { value: new THREE.Vector2() } }, P = own.uGlassPar.value;
  // panes in rooms ask the baked light volume (roomMirror). Until it has arrived the samplers need something to hold
  if (!U.uVol.value.length) { const e = new THREE.Data3DTexture(new Uint8Array(4), 1, 1, 1); e.needsUpdate = true; U.uVol.value = [e, e, e, e]; U.uVolDir.value ??= e; } const VOL = { VOLUME: 1, ...(lite && { ONE_VOLUME: 1 }), OFF_ROW: G.uPaletteTex.value.image.width };
  const vertex = glassVertex(uberVertex), text = lite ? { main: glassLite(chunks) } : { main: glassMain(chunks), layer: glassLayer(chunks) }, cache = new Map(), quality = () => QN[ctx.quality.name] ?? 2;
  function material(v = {}) {
    const key = [v.instanced ? 1 : 0, v.multiDraw ? 1 : 0, v.level ?? -1, v.office || 0, v.key || ''].join('|'); if (cache.has(key)) return cache.get(key); attach();
    const uniforms = { ...G, ...U, ...own, uObj: { value: new THREE.Vector4(v.office || 0, v.level ?? -1, 0, 0) }, ...v.uniforms };
    const make = (name, fragmentShader, o = {}, defines = {}, extra = {}) => { const m = new THREE.ShaderMaterial({ name: `glass:${name}${v.instanced ? ':inst' : ''}`, glslVersion: THREE.GLSL3, defines: { QUALITY: quality(), ...(v.instanced && { INSTANCED: 1 }), ...(v.multiDraw && { MULTI_DRAW: 1 }), ...defines }, vertexShader: vertex, fragmentShader, uniforms: { ...uniforms, ...extra }, side: THREE.DoubleSide, depthWrite: false, blending: THREE.NoBlending, toneMapped: false, ...o }); if (v.multiDraw) m.extensions = { clipCullDistance: false, multiDraw: true }; return m; };
    const mix = { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.SrcAlphaFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor };
    if (lite) { const m = shown(make('lite', text.main, mix, { ...VOL, QUALITY: 0, ...(ctx.wg && { MIRROR: 1 }) })); m.userData.glass = { main: m }; cache.set(key, m); return m; } // phones: one draw per pane, blended
    const m = make('main', text.main, {}, VOL); m.userData.glass = { main: m, gbuffer: make('gbuffer', glassGbuffer, { depthWrite: true }, { GBUFFER: 1 }), behind: make('layer', text.layer, mix, VOL, { uGlassLayer: { value: -1 } }), front: make('layer', text.layer, mix, VOL, { uGlassLayer: { value: 1 } }) }; cache.set(key, m); return m;
  }
  ctx.store?.on?.('quality', () => { for (const m of cache.values()) for (const k of Object.values(m.userData.glass)) if (!lite && k.defines.QUALITY !== quality()) { k.defines.QUALITY = quality(); k.needsUpdate = true; } });

  // ---------------------------------------------------------------- passes
  let sizes = null, now = null, trace = null, swapTrace = null, attached = false, seen = 0; const stats = { meshes: 0, rate: 0, bytes: 0 }, pick = k => m => m.material.userData.glass?.[k] || null;
  const near = { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }, allocate = gfx => gfx.sizes((w, h) => ({
    gbuffer: new THREE.WebGLRenderTarget(w, h, { ...near, format: THREE.RGIntegerFormat, type: THREE.UnsignedIntType, internalFormat: 'RG32UI', depthBuffer: true, stencilBuffer: false, generateMipmaps: false }),
    image: gfx.target(w, h, { ...near, name: 'glass-image' }) }), s => { s.gbuffer.dispose(); s.image.dispose(); });
  ctx.canvas?.addEventListener('webglcontextlost', () => { sizes?.clear(); now = null; });
  const offset = new THREE.Vector2(); let made = null;
  /** The ray program is a long one: it is made in the background, until then the panes mirror what the shader knows without rays. Pictures for tests wait for it */
  function rays(gfx) {
    trace ??= gfx.material('glass:trace', (swapTrace || glassTrace)(rt.RT, far || undefined), { ...rt.rtUniforms, ...own }); if (made || ctx.deterministic) return true;
    if (made === null) { const mine = trace; made = false; gfx.compile([mine], now.image).then(() => { if (trace === mine) { made = true; ctx.pipeline.history?.soften?.(2); } }, e => ctx.report?.('glass.compile', e)); }
    return false;
  }
  function before({ targets: T, gfx, drawGlass, still }) {
    own.uGlassJit.value.copy(offset); offset.copy(G.uJitter.value);
    now = (sizes ??= allocate(gfx)).get(T.hdr.width, T.hdr.height); const { gbuffer, image } = now; own.uGlassG.value = gbuffer.texture; own.uGlassL.value = image.texture; stats.bytes = now.w * now.h * 20;
    const forced = params?.get('rt'), want = +(forced ?? ctx.quality.rtGlass ?? 1), tex = ctx.materials?.textures; P.x = !rt ? 0 : want > 0 && still > 0 ? (still > 30 ? 2 : 1) : want; /* the view rests: every pixel gets its ray; 2: for half a second already */ P.z = tex?.isReady?.('smudge') ? tex.layer.get('smudge') : -1; if (tex && P.z < 0) tex.request('smudge'); if (P.x > 0 && !rays(gfx)) P.x = 0;
    renderer.setRenderTarget(gbuffer); renderer.setClearColor(0x000000, 0); renderer.clear(true, true, false); seen = 0; drawGlass(m => { const g = m.material.userData.glass; if (g) seen++; return g?.gbuffer || null; }); stats.meshes = seen; stats.rate = P.x;
    if (seen && P.x > 0) { trace.uniformsNeedUpdate = true; gfx.draw(trace, image); }
    if (seen) { renderer.setRenderTarget(T.hdr); drawGlass(pick('behind')); }
  }
  function after({ targets: T, drawGlass }) { if (seen) { renderer.setRenderTarget(T.hdr); drawGlass(pick('front')); } sizes?.trim(); }
  function attach() { if (lite || attached || !ctx.pipeline?.addPass) return; attached = true; ctx.pipeline.addPass('afterOpaque', before); ctx.pipeline.addPass('afterGlass', after); }
  attach();

  return ctx.glass = {
    material, types, setBlinds, setGlints, stats, /** office behind every half metre of the plans */ planTex,
    /** change a glass material at runtime, e.g. setType('glass_partition', { mark: 'dots' }) or { frost: 1 } or { bow: 0 }; fields as in TYPES */
    setType(id, changes) { row(id, { ...(types[id] || TYPES.partition), ...changes }); ctx.pipeline?.history?.soften?.(); },
    /** 0 = freshly cleaned, 1 = normal, 3 = neglected */
    set dirt(v) { P.y = v; }, get dirt() { return P.y; },
    /** debug: '', mirror, through, normal, reflectance, slopes */
    setView(name) { P.w = Math.max(0, VIEWS.indexOf(name || '')); },
    get targets() { return { gbuffer: now?.gbuffer || null, image: now?.image || null }; },
    /** buffers for another internal size, made before a movement needs them */
    ahead(w, h) { sizes?.ahead(w, h, s => [s.gbuffer, s.image]); },
    /** development: other shader texts and types without a page load (test/glass) */
    swap(s, newTypes, typeOf) {
      for (const id in types) if (typeOf[id]) row(id, { ...newTypes[typeOf[id]] }); trace = made = null; swapTrace = s.glassTrace;
      for (const m of cache.values()) { const g = m.userData.glass, t = { main: s.glassMain(chunks), gbuffer: s.glassGbuffer, behind: s.glassLayer(chunks), front: s.glassLayer(chunks) }; for (const k in t) { g[k].vertexShader = s.glassVertex(uberVertex); g[k].fragmentShader = t[k]; g[k].needsUpdate = true; } }
    },
  };
}
