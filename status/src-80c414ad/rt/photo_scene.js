// What the photo mode hands to the path tracer: everything the app shows right now, as plain arrays.
//   collect(ctx) -> source         references to the meshes, instances and tables of the running app; vertex data that only lives on the GPU is read back on demand
//   pack(source, view, options)    generator (yields often, so that the page stays alive) -> { head, parts }: a small description and binary chunks, the same for every worker
// pack() knows neither three.js nor the page: tests run it in node on a stored source (test/photo.mjs).
// Rules of what is visible are those of render/instancer.js and world/building.js; models are finer than in real time, things outside the picture coarser (they still light it and are mirrored).
import * as THREE from 'three';
import { G, LAYER } from '../render/globals.js';
import { houseOf } from '../core/house.js';

const NAMES = ['position', 'normal', 'uv', 'aMat', 'color', 'aPane'], SIZE = { position: [Float32Array, 3], normal: [Int16Array, 4], uv: [Float32Array, 2], aMat: [Uint16Array, 2], color: [Uint8Array, 4], aPane: [Float32Array, 4] };

// ================================================================ the running app
export function collect(ctx) {
  const house = houseOf(ctx), { scene, renderer, materials: M, instancer: I, building: B } = ctx, gl = renderer.getContext(), T = M.table, keys = new Map(), keyOf = o => { if (!keys.has(o)) keys.set(o, keys.size + 1); return keys.get(o); };
  const roof = new Set((B?.floors || []).flatMap(f => (f.roof || []).map(q => q.mesh))), objects = [], meshes = []; scene.updateMatrixWorld(true);
  scene.traverseVisible(o => {
    const g = o.geometry, u = o.userData; if (!o.isMesh || !g?.attributes.aMat || !g.index || u.instanced || u.shadowOnly || u.far || o.layers.mask & (1 << LAYER.PROXY | 1 << LAYER.OVERLAY)) return;
    const n = g.index.count, r = g.drawRange, whole = roof.has(o), start = whole ? 0 : r.start, end = whole ? n : Math.min(n, r.start + r.count); if (end <= start) return; // the roof is only drawn as far as it can be seen
    if (!g.boundingSphere) g.computeBoundingSphere(); const s = g.boundingSphere.clone().applyMatrix4(o.matrixWorld), cut = g.userData.cut, level = u.level ?? -1;
    objects.push(o); meshes.push({ name: o.name, level, inner: house.closed(level) && level !== house.at.ground && /\/(inner|fitout)/.test(o.name), add: o.material.uniforms?.uObj?.value.x ?? u.office ?? 0, matrix: Array.from(o.matrixWorld.elements), sphere: [s.center.x, s.center.y, s.center.z, s.radius], start, count: end - start,
      key: `${keyOf(g.attributes.position)}|${keyOf(g.attributes.aMat.data || g.attributes.aMat)}|${keyOf(g.index)}|${start}|${end}`, hidden: cut && !start && end === cut.open && end < n ? [end, n - end] : null }); // hidden: ceiling and lamps of an open floor
  });
  const buffers = probe(renderer, objects);
  function gpu(buffer, Type, size, first, count) { const out = new Type(size * count); gl.bindBuffer(gl.COPY_READ_BUFFER, buffer); gl.getBufferSubData(gl.COPY_READ_BUFFER, first * size * Type.BYTES_PER_ELEMENT, out); gl.bindBuffer(gl.COPY_READ_BUFFER, null); return out; }
  const extent = index => { let lo = Infinity, hi = -1; for (let i = 0; i < index.length; i++) { const v = index[i]; if (v < lo) lo = v; if (v > hi) hi = v; } return [lo, hi - lo + 1]; };
  const pages = [...(I?.pages.values() || [])], assets = [...(I?.assets.values() || [])], at = new Map(assets.map((a, i) => [a, i])), offices = G.uOfficeTex.value.image, pal = G.uPaletteTex.value.image, glass = ctx.glass, own = glassUniforms(scene);
  const table = T.texture.image, wide = table.width * 4, value = (i, k) => table.data[i * wide + k], W = M.uniforms.uWear.value, tones = M.uniforms.uOffData.value.image;
  return {
    /** material table of the shaders (32 numbers per row), wear (uWear), colour of the lamps of every office: 128 numbers per row, from 48 on */ table: { data: table.data, wide, wear: W.y, smudge: W.x > -.5, units: W.w > .5 }, tones: { data: tones.data, wide: tones.width * 4 },
    rows: [...T.ids], defs: T.defs, /** strength of the large stains in colour and roughness, share of the rain that stays, flags: as in the material table of the shaders */ macro: T.ids.map((_, i) => [value(i, 24), value(i, 25), value(i, 28), value(i, 17)]), palette: { data: pal.data, width: pal.width, count: pal.height }, offices: offices.data, lamps: [...G.uLampA.value.toArray(), ...G.uLampB.value.toArray()], levelY: Array.from(M.uniforms.uLevelY.value), /** joint lines of the clad walls */ seam: (M.uniforms.uSeam?.value || []).flatMap(v => v.toArray()), open: Array.from(M.uniforms.uLevelOpen.value), mask: Array.from(I?.levelMask || []),
    outlines: M.light.outlines, house: { air: house.air, ground: house.at.ground, storey: house.storeyH, ceiling: house.ceiling, grid: G.uHouseGrid.value.toArray() }, wet: G.uWet.value, foliage: ctx.quality.foliage ?? 1, glass: glass?.types || {}, blinds: own && { office: own.uBlindTex.value.image.data, plan: own.uPlanTex.value.image.data }, meshes,
    assets: assets.map(a => ({ path: a.path, ready: a.state === 'ready', hx: a.hx, hy: a.hy, hz: a.hz, cy: a.cy, r: a.r, border: a.border, stretch: a.stretch, plant: a.plant, emit: !!a.emit, lods: a.lods.map(l => l.ranges.map(r => ({ page: pages.indexOf(r.page), start: r.start / 4, count: r.count }))) })),
    handles: [...(I?.handles || [])].filter(h => h.visible || h.light).map(h => ({ office: h.office, level: h.level, inside: h.inside, dynamic: !!h.dynamic, visible: h.visible, parts: [...h.parts].map(([a, list]) => [at.get(a), list]) })),
    /** vertex data of mesh i for the triangles start .. start + count; the arrays begin at vertex `lo` */
    mesh(i, start, count) {
      const g = objects[i].geometry, b = buffers[i], index = g.index.array ? g.index.array.subarray(start, start + count) : gpu(b.index, g.index.gpuType === THREE.IntType || b.wide ? Uint32Array : Uint16Array, 1, start, count), [lo, n] = extent(index), out = { index, lo, count: n };
      for (const k of NAMES) { const a = g.attributes[k]; if (!a) continue; const [Type, size] = SIZE[k], arr = a.isInterleavedBufferAttribute ? a.data.array : a.array; out[k] = arr ? arr.subarray(lo * size, (lo + n) * size) : b[k] ? gpu(b[k], Type, size, lo, n) : null; } return out;
    },
    /** the same for a run of indices in one of the buffers of the instancer */
    range({ page, start, count }) { const p = pages[page], index = gpu(p.buf.index, Uint32Array, 1, start, count), [lo, n] = extent(index), out = { index, lo, count: n }; for (const k of p.names) if (SIZE[k]) out[k] = gpu(p.buf[k], ...SIZE[k], lo, n); return out; },
  };
}
const glassUniforms = scene => { let u = null; scene.traverse(o => { const m = o.material?.uniforms; if (!u && m?.uBlindTex && m.uPlanTex) u = m; }); return u; };
/** three.js keeps the buffer of an attribute to itself: bind every geometry to a shader that uses all attributes and ask WebGL what it is reading from */
function probe(renderer, objects) {
  const gl = renderer.getContext(), driver = new THREE.Scene(), cam = new THREE.Camera(), out = objects.map(() => ({})), was = renderer.getRenderTarget(), spot = new THREE.WebGLRenderTarget(1, 1, { depthBuffer: false });
  const m = new THREE.RawShaderMaterial({ name: 'photo:probe', glslVersion: THREE.GLSL3, side: THREE.DoubleSide, depthTest: false, depthWrite: false, vertexShader: 'in vec3 position; in vec4 normal, color, aPane; in vec2 uv; in float aMat; void main() { gl_Position = vec4(position, 1.) + normal + color + aPane + vec4(uv, aMat, 0.); }', fragmentShader: 'precision highp float; out vec4 o; void main() { o = vec4(1.); }' });
  driver.matrixWorldAutoUpdate = false; let at = null;
  driver.onAfterRender = () => objects.forEach((o, i) => {
    const g = o.geometry, { start, count } = g.drawRange; g.setDrawRange(0, 0); try { renderer.renderBufferDirect(cam, driver, g, m, o, null); } finally { g.setDrawRange(start, count); }
    if (!at) { const p = gl.getParameter(gl.CURRENT_PROGRAM); at = NAMES.map(n => [n, gl.getAttribLocation(p, n)]); }
    for (const [n, l] of at) if (g.attributes[n] && l >= 0) out[i][n] = gl.getVertexAttrib(l, gl.VERTEX_ATTRIB_ARRAY_BUFFER_BINDING); out[i].index = gl.getParameter(gl.ELEMENT_ARRAY_BUFFER_BINDING);
  });
  try { renderer.setRenderTarget(spot); renderer.render(driver, cam); } finally { renderer.setRenderTarget(was); m.dispose(); spot.dispose(); } return out;
}

// ================================================================ small helpers without three.js
const F1 = new Float32Array(1), U1 = new Uint32Array(F1.buffer), fr = Math.fround, bits = x => { F1[0] = x; return U1[0]; }, fract = x => fr(x - Math.floor(x)), clamp = (x, a, b) => Math.min(b, Math.max(a, x)), mix = (a, b, t) => a + (b - a) * t;
/** hash12() of glsl/common.glsl.js, bit for bit */
export function hash12(a, b) {
  const K = 1664525, C = 1013904223; let x = Math.imul(bits(a), K) + C | 0, y = Math.imul(bits(b), K) + C | 0; x = x + Math.imul(y, K) | 0; y = y + Math.imul(x, K) | 0; x ^= x >>> 16; y ^= y >>> 16; x = x + Math.imul(y, K) | 0; y = y + Math.imul(x, K) | 0; return fr(fr((x ^ x >>> 16) >>> 0) * fr(2.3283064365e-10));
}
const toHex = c => '#' + c.map(v => Math.round(255 * clamp(v <= .0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - .055, 0, 1)).toString(16).padStart(2, '0')).join(''), lum = c => .2126 * c[0] + .7152 * c[1] + .0722 * c[2];
/** unit vector (any length) -> two 16 bit numbers, as oct_encode of the engine */
function oct(x, y, z) { const s = Math.abs(x) + Math.abs(y) + Math.abs(z) || 1; x /= s; y /= s; if (z < 0) { const t = (1 - Math.abs(y)) * (x < 0 ? -1 : 1); y = (1 - Math.abs(x)) * (y < 0 ? -1 : 1); x = t; } return (Math.round(clamp(x, -1, 1) * 32767) & 65535 | Math.round(clamp(y, -1, 1) * 32767) << 16) >>> 0; }
function inPoly(p, x, y) { let a = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if (p[i][1] > y !== p[j][1] > y && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) a = !a; return a; }
/** what a source without `house` was made of (stored ones of the tests): air = free height over the floor of every storey with rooms, grid = places in blinds.plan */
const HOUSE = { air: [6.4, ...Array(10).fill(3.4)], ground: 0, storey: 3.8, ceiling: 2.95, grid: [4, 4, 2] };
/** number of the storey the eye is in (point of the page's world), -1: outside */
export function storeyOf(eye, levelY, outlines, air = HOUSE.air) { let here = -1; for (let l = 0; l < air.length; l++) if (eye[1] > levelY[l] && eye[1] < levelY[l] + air[l] && outlines[l] && inPoly(outlines[l], eye[0], -eye[2])) here = l; return here; }
function toEdge(p, x, y) { let d = 1e9; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const ax = p[j][0] - x, ay = p[j][1] - y, ux = p[i][0] - p[j][0], uy = p[i][1] - p[j][1], t = clamp(-(ax * ux + ay * uy) / Math.max(ux * ux + uy * uy, 1e-9), 0, 1); d = Math.min(d, Math.hypot(ax + ux * t, ay + uy * t)); } return d; }
/** 9-slice stretching of the instancer: the rigid border moves, the middle scales */
const stretch = (x, h, d, b) => { const a = Math.abs(x), i = Math.max(h - b, .3 * h); return Math.sign(x) * (a > i ? a + d : a * (i + d) / i); };
const seedOf = (x, y, i) => { let h = Math.imul((x * 1000) | 0, 73856093) ^ Math.imul((y * 1000) | 0, 19349663) ^ Math.imul(i + 1, 83492791); h ^= h >>> 13; h = Math.imul(h, 1540483477); h ^= h >>> 15; return (h >>> 0) / 4294967296; };
/** planes (inward) of the four sides of the picture, eye, view axis, tangent of half the height */
export function viewOf({ world: m, proj: p }) {
  const eye = [m[12], m[13], m[14]], X = [m[0], m[1], m[2]], Y = [m[4], m[5], m[6]], Z = [m[8], m[9], m[10]], side = (s, k, axis) => { const a = p[k * 5], c = p[8 + k], n = axis.map((v, i) => s * a * v - (1 + s * c) * Z[i]), l = Math.hypot(...n); return n.map(v => v / l); };
  return { eye, axis: Z.map(v => -v), tan: 1 / p[5], planes: [side(1, 0, X), side(-1, 0, X), side(1, 1, Y), side(-1, 1, Y)] };
}
/** Dimmers of the offices from the state texture (4 bytes each): all rooms with their ceiling lamps, then the same rooms with their desk lamps. Below .2 only those are on (uber_light.glsl.js, "emission") */
export function dimmers(state) { const n = state.length / 4, o = new Array(2 * n); for (let i = 0; i < n; i++) { const k = state[i * 4 + 1] / 255, late = k > 0 && k < .2; o[i] = late ? 0 : k; o[n + i] = late ? 1 : k; } return o; }
/** colour of the lamps for the same list, three numbers each (rows without one: 1) */
export function tints({ data, wide }, n) { const o = new Float32Array(6 * n).fill(1); for (let i = 1; i < n; i++) if (data[i * wide + 49] > 0) for (let c = 0; c < 3; c++) o[i * 3 + c] = o[(n + i) * 3 + c] = data[i * wide + 48 + c]; return o; }
// second number of aMat: office (14 bits), above it 2 = inside the enclosed floor, 3 = in the line of the glass (render/glsl/uber_vertex.glsl.js); a leaf in that line counts as outside here
/** where a thing stands, as the third column of the rows for src/gpu/wgsl/app.wgsl.js has it; PARKED: a car whose lights are off */
const INDOORS = 1, STOREY = 2, PIECE = 4, MOVES = 8, PARKED = 16, NAME = i => 'm' + String(i).padStart(5, '0'); // rt-core sorts its table by name: with these the number of a material is that of its row
const LOD = [.05, .012, .0015], BEHIND_GLASS = 1 / .45, BACKING = [.03, .052, .085];

// ================================================================ scene of the photo
/**
 * app: also the rows of the real-time renderer, for a tracer with its surface model (src/gpu/wgsl/app.wgsl.js)
 * view: { world, proj (matrices of the camera, 16 numbers each), height (pixels) }; options: { triangles: limit of different triangles, coarser: fixed factor for the detail of the furniture instead (tests), around: as fine in all directions, for a camera that will turn }
 * head: { materials (text), rows (text), glass, meshes, chunks: [[from, to]], sets, stats }; a mesh = { c: chunk, v, t, m, p, x: [offset, elements] in it } with the arrays of Tracer.add_mesh / add_instances
 */
export function* pack(S, view, { triangles = 1.2e6, coarser = 0, around = false, app = false, /** false: cars that drive stay out */ moving = true } = {}) {
  const V = viewOf(view), { eye } = V, pixel = 2 * V.tan / view.height, stats = { meshes: 0, instances: 0, unique: 0, total: 0, blinds: 0, lamps: 0, coarse: 1 };
  const { air, ground, storey, ceiling, grid: [gx0, gy0, gk] } = S.house || HOUSE, isIn = (l, x, y) => l >= 0 && l < air.length && !!S.outlines[l] && inPoly(S.outlines[l], x, y);
  const here = storeyOf(eye, S.levelY, S.outlines, air);
  /** < 0: outside of the picture (distance in metres beyond its edge) */
  const inside = around ? () => 1 : (x, y, z, r) => { let d = r; for (const p of V.planes) d = Math.min(d, p[0] * (x - eye[0]) + p[1] * (y - eye[1]) + p[2] * (z - eye[2]) + r); return d; };

  // ---------------------------------------------------------------- materials: rows of the page, rows of this scene
  const rows = [], byKey = new Map(), plainRow = new Map(), define = (key, def, glass = null) => { let i = byKey.get(key); if (i === undefined) { byKey.set(key, i = rows.length); rows.push({ def, glass, near: 1e9 }); } return i; };
  const swap = (pal, r) => { if (pal >= S.palette.count || r >= S.palette.width) return r; const v = S.palette.data[(pal * S.palette.width + r) * 4]; return v >= 0 ? v : r; };
  const where = app ? k => k : k => k & PARKED, nOff = S.offices.length / 4, desk = Uint8Array.from(S.rows, id => { const e = S.defs[id]?.emit; return e?.channel === 'office' && !(e.beam && !S.defs[id].set) && e.knits <= 8 ? 1 : 0; }); // desk: lamps that stay on when the ceiling lamps are off
  const many = r => S.defs[S.rows[r]]?.variants, lin = h => [1, 3, 5].map(i => { const v = parseInt(h.slice(i, i + 2), 16) / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
  function plain(r, at = 0, tone = 0) { // tone: which of its colours a copy wears (clothes)
    if (tone && !many(r)) tone = 0; const own = (r * 8 + tone) * 32 + where(at); let i = plainRow.get(own); if (i !== undefined) return i; const id = S.rows[r] + (tone ? ' tone ' + tone : ''), t = S.glass[S.rows[r]]; let d = S.defs[S.rows[r]] || { color: '#8f8c87', rough: .7 }, glass = null;
    if (tone) { const color = d.variants[tone % d.variants.length], a = lin(d.color), b = lin(color); d = { ...d, color, ...(d.avg ? { avg: d.avg.map((v, k) => v * b[k] / Math.max(a[k], .002)) } : {}) }; } let def = d;
    if (t) { if (t.kind === 4 && t.frost > .5) def = { color: '#e4ebe8', rough: 1, spec: .5, translucency: .55, flags: ['two_sided'] }; // etched on both sides
      else { def = { color: '#808080' }; glass = [...t.r0, ...t.b0, ...t.t0, ...(t.kind === 1 ? BACKING : t.kind === 7 ? [1e-4, 1e-4, 1e-4] : [0, 0, 0]), t.ghost, t.kind < 2 ? 1 : 0, t.tilt, t.bow, t.wave, Math.max(0, ['none', 'dots', 'lines', 'band'].indexOf(t.mark))]; } }
    else if (d.flags?.includes('foliage') && d.translucency === undefined) def = { ...d, translucency: .5 };
    else if (/^car_paint/.test(id)) def = { ...d, slot: 'paint' };
    const q = S.macro?.[r]; if (q && !glass) def = { ...def, macro: q[0], macroRough: q[1], puddle: q[2], grain: (q[3] & 128) > 0, flags: [...(def.flags || []), ...(q[3] & 16 ? ['wet'] : [])] };
    if (at & PARKED && def.emit?.channel === 'vehicle') def = { ...def, emit: undefined }; const real = app && !t && !!S.table; if (real && (def.colours || def.variants || (def.atlas && !def.flags?.includes('skin')))) def = { ...def, slot: 'paint' }; // copies with colours of their own must stay copies
    plainRow.set(own, i = define(where(at) ? `${id} ${where(at)}` : id, def, glass)); if (real) rows[i].app = [r, at & 15]; return i;
  }
  const fast = Uint8Array.from(S.rows, id => (S.glass[id] || S.defs[id]?.emit ? 1 : 0)), emits = r => !!S.defs[S.rows[r]]?.emit, hiddenRow = r => define(S.rows[r] + ' hidden', { color: '#000000', alphaTest: .5, set: 'hidden', emit: S.defs[S.rows[r]].emit, flags: S.defs[S.rows[r]].flags }); // gives light, but neither eye nor mirror sees it

  // ---------------------------------------------------------------- output: whole meshes in chunks of about 8 MB
  const parts = [], chunks = [], meshes = []; let bytes = 0, from = 0;
  const put = a => { const at = [(bytes - from) / 4, a.length]; parts.push(a); bytes += a.byteLength; if (bytes & 2) { parts.push(new Uint16Array(1)); bytes += 2; } return at; }, flush = () => { if (bytes > from) chunks.push([from, bytes]); from = bytes; };
  function emitMesh(b) { if (!b.nt) return null; const q = { c: chunks.length, v: put(b.verts.slice(0, b.nv * 8)), t: put(b.tris.slice(0, b.nt * 3)), m: put(b.mats.slice(0, b.nt)), p: put(new Float32Array(b.panes)), items: [], x: null, tris: b.nt }; meshes.push(q); stats.unique += b.nt; if (bytes - from > 8e6) flush(); return q; }

  /** collects triangles in the vertex layout of the engine (8 words per vertex) */
  class Bag {
    constructor(nv, nt) { this.verts = new Uint32Array(nv * 8); this.f = new Float32Array(this.verts.buffer); this.tris = new Uint32Array(nt * 3); this.mats = new Uint16Array(nt); this.panes = []; this.nv = 0; this.nt = 0; }
    vertex(P, N, T, C, i, ext) { const o = this.nv * 8, f = this.f, u = this.verts; f[o] = P[i * 3]; f[o + 1] = P[i * 3 + 1]; f[o + 2] = P[i * 3 + 2]; u[o + 3] = N ? oct(N[i * 4], N[i * 4 + 1], N[i * 4 + 2]) : 0; if (T) { f[o + 4] = T[i * 2]; f[o + 5] = T[i * 2 + 1]; } u[o + 6] = C ? (C[i * 4] | C[i * 4 + 1] << 8 | C[i * 4 + 2] << 16 | 0xff000000) >>> 0 : 0xffffffff; u[o + 7] = ext; return this.nv++; }
    corner(p, n, uv) { const o = this.nv * 8; this.f.set(p, o); this.verts[o + 3] = oct(...n); this.f[o + 4] = uv[0]; this.f[o + 5] = uv[1]; this.verts[o + 6] = 0xffffffff; return this.nv++; }
    tri(a, b, c, m) { const t = this.nt * 3; this.tris[t] = a; this.tris[t + 1] = b; this.tris[t + 2] = c; this.mats[this.nt++] = m; }
  }

  // ---------------------------------------------------------------- as fine as the view needs it
  const FINE = (.4 * pixel) ** 2, COARSE = .0025, STEP = Float64Array.from({ length: 128 }, (_, i) => 2 ** ((i - 64) / 2)); // smallest detail as an angle: in the picture, and outside of it (seen in mirrors, lights the rest)
  const slots = n => { const size = 2 ** Math.ceil(Math.log2(n * 1.6 + 8)), K = new Int32Array(size * 2), at = new Int32Array(size).fill(-1); return (a, b, v) => { for (let i = (a ^ a >>> 15) & size - 1; ; i = i + 1 & size - 1) { if (at[i] < 0) { K[i * 2] = a; K[i * 2 + 1] = b; return at[i] = v; } if (K[i * 2] === a && K[i * 2 + 1] === b) return at[i]; } }; };
  /** Vertices of one material that share a cell of that size become one: small triangles vanish, surfaces stay closed. -> place, same: the vertex that lends its position / everything else */
  function weld(M, q, keep) {
    const { count: n, position: P, normal: N, uv: T, aMat: A } = q, place = new Int32Array(n), same = new Int32Array(n), cell = slots(n), look = slots(n), side = v => (v > 16000 ? 2 : v < -16000 ? 0 : 1); for (let v = 0; v < n; v++) {
      const px = P[v * 3], py = P[v * 3 + 1], pz = P[v * 3 + 2], x = M[0] * px + M[4] * py + M[8] * pz + M[12], y = M[1] * px + M[5] * py + M[9] * pz + M[13], z = M[2] * px + M[6] * py + M[10] * pz + M[14], row = A[v * 2], dx = x - eye[0], dy = y - eye[1], dz = z - eye[2], c2 = (dx * dx + dy * dy + dz * dz) * (inside(x, y, z, 2) > 0 ? FINE : COARSE * COARSE); if (c2 < 9e-6 || keep(row)) { place[v] = same[v] = v; continue; }
      const e = (bits(c2) >>> 23) - 127, s = STEP[e + 64], i = Math.floor(px / s), j = Math.floor(py / s), k = Math.floor(pz / s), a = Math.imul(i, 73856093) ^ Math.imul(j, 19349663) ^ Math.imul(k, 83492791) ^ Math.imul(row * 97 + e, 1640531527), b = Math.imul(i, 1664525) + Math.imul(j, 1013904223) + Math.imul(k, 1540483477) + Math.imul(row * 89 + e, 668265263) | 0; place[v] = cell(a, b, v);
      const f = (side(N[v * 4]) * 3 + side(N[v * 4 + 1])) * 3 + side(N[v * 4 + 2]) + 27 * A[v * 2 + 1], g = Math.floor(T[v * 2] / (s * 4)), h = Math.floor(T[v * 2 + 1] / (s * 4)); same[v] = look(a ^ Math.imul(f, 374761393) ^ Math.imul(g, 1103515245) ^ Math.imul(h, 1299709), b + Math.imul(f, 1181783497) + Math.imul(g, 69069) + Math.imul(h, 1597334677) | 0, v);
    } return { place, same };
  }
  /** Lamps of a few pixels: closed shapes (bulbs) become octahedra, flat ones (spots) squares, with the same surface and so the same light. at(x, y, z) -> distance in lengths of the mesh, negative outside of the picture */
  function plainLamps(bag, at) {
    const f = bag.f, u = bag.verts, list = []; for (let t = 0; t < bag.nt; t++) if (rows[bag.mats[t]].def.emit) list.push(t); if (list.length < 12) return bag;
    const point = slots(list.length * 3), up = new Int32Array(bag.nv).fill(-1), root = v => { while (up[v] !== v) v = up[v] = up[up[v]]; return v; }, own = v => { const o = v * 8, x = u[o] ^ u[o] >>> 15, y = u[o + 1] ^ u[o + 1] >>> 15, z = u[o + 2] ^ u[o + 2] >>> 15, /* shifted: two signs that change together must not cancel out */ r = point(Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791), Math.imul(x, 1664525) + Math.imul(y, 1013904223) + Math.imul(z, 1540483477) | 0, v); if (up[r] < 0) up[r] = r; if (up[v] < 0) up[v] = r; return r; }; // corners at the same point belong together
    for (const t of list) { const a = root(own(bag.tris[t * 3])), b = root(own(bag.tris[t * 3 + 1])), c = root(own(bag.tris[t * 3 + 2])); up[b] = a; up[root(c)] = a; }
    const groups = new Map(); for (const t of list) { const r = root(bag.tris[t * 3]); let g = groups.get(r); if (!g) groups.set(r, g = { t: [], lo: [1e9, 1e9, 1e9], hi: [-1e9, -1e9, -1e9], n: [0, 0, 0], area: 0 }); g.t.push(t); const [A, B, C] = [0, 1, 2].map(i => bag.tris[t * 3 + i] * 8), e = [0, 1, 2].map(i => f[B + i] - f[A + i]), d = [0, 1, 2].map(i => f[C + i] - f[A + i]), n = [e[1] * d[2] - e[2] * d[1], e[2] * d[0] - e[0] * d[2], e[0] * d[1] - e[1] * d[0]]; g.area += Math.hypot(...n) / 2; for (let i = 0; i < 3; i++) { g.n[i] += n[i] / 2; for (const o of [A, B, C]) { g.lo[i] = Math.min(g.lo[i], f[o + i]); g.hi[i] = Math.max(g.hi[i], f[o + i]); } } }
    const gone = new Uint8Array(bag.nt), fresh = []; for (const g of groups.values()) {
      const c = [0, 1, 2].map(i => (g.lo[i] + g.hi[i]) / 2), size = Math.hypot(...[0, 1, 2].map(i => g.hi[i] - g.lo[i])), d = at(...c), way = Math.hypot(...g.n) / g.area, closed = way < .1 && g.t.length > 8 && g.area > .25 * size * size, flat = way > .97 && g.t.length > 2 && g.area > .3 * size * size; if ((!closed && !flat) || size > (d < 0 ? -d * 4 * COARSE : d * 3 * pixel)) continue;
      const m = bag.mats[g.t[0]], v0 = bag.tris[g.t[0] * 3] * 8, look = [u[v0 + 6], u[v0 + 7]]; for (const t of g.t) gone[t] = 1; if (closed) fresh.push({ c, m, look, r: Math.sqrt(g.area / 6.9282) }); else { const n = g.n.map(v => v / (way * g.area)); fresh.push({ c, m, look, n, r: Math.sqrt(g.area / 2) }); }
    } if (!fresh.length) return bag;
    let left = 0; for (let t = 0; t < bag.nt; t++) if (!gone[t]) left++; const to = new Bag(bag.nv + fresh.length * 24, left + fresh.length * 8), map = new Int32Array(bag.nv).fill(-1), take = v => { if (map[v] < 0) { to.verts.set(u.subarray(v * 8, v * 8 + 8), to.nv * 8); map[v] = to.nv++; } return map[v]; }; to.panes = bag.panes;
    for (let t = 0; t < bag.nt; t++) if (!gone[t]) to.tri(take(bag.tris[t * 3]), take(bag.tris[t * 3 + 1]), take(bag.tris[t * 3 + 2]), bag.mats[t]);
    for (const { c, m, look, n, r } of fresh) { const corner = (p, d) => { const v = to.corner(p, d, [0, 0]); to.verts[v * 8 + 6] = look[0]; to.verts[v * 8 + 7] = look[1]; return v; }; if (n) { const e = Math.abs(n[1]) > .9 ? [1, 0, 0] : [0, 1, 0], a = [e[1] * n[2] - e[2] * n[1], e[2] * n[0] - e[0] * n[2], e[0] * n[1] - e[1] * n[0]], l = Math.hypot(...a), U = a.map(v => v / l * r), W = [n[1] * U[2] - n[2] * U[1], n[2] * U[0] - n[0] * U[2], n[0] * U[1] - n[1] * U[0]], v = [U, W, U.map(v => -v), W.map(v => -v)].map(o => corner(c.map((q, i) => q + o[i]), n)); to.tri(v[0], v[1], v[2], m); to.tri(v[0], v[2], v[3], m); }
      else for (let k = 0; k < 8; k++) { const s = [k & 1 ? -1 : 1, k & 2 ? -1 : 1, k & 4 ? -1 : 1], d = s.map(v => v * .57735), v = [0, 1, 2].map(i => corner(c.map((q, j) => (i === j ? q + s[i] * r : q)), d)); if (s[0] * s[1] * s[2] > 0) to.tri(v[0], v[1], v[2], m); else to.tri(v[0], v[2], v[1], m); } } return to;
  }

  // ---------------------------------------------------------------- what stands where: choice of the models
  const picks = new Map(), coarse = { k: 1 }; // `asset|lod|dx|dz|rows` -> { a, l, dx, dz, map, hidden, items }
  const lodRows = new Map(), rowsOf = (a, l) => lodRows.get(`${a}|${l}`);
  function choose(count) { // count: only add up the triangles
    const used = new Set(); let sum = 0; for (const h of S.handles) {
      const lv = h.level; if (h.dynamic && !moving || lv >= 0 && S.mask.length && !S.mask[lv]) continue; const base = lv >= 0 ? S.levelY[lv] : 0, flags = S.offices[h.office * 4 + 2]; if (h.office && flags & 2) continue;
      for (const [ai, list] of h.parts) {
        const a = S.assets[ai]; if (!a?.ready || !a.lods.length || (!h.visible && !a.emit)) continue;
        for (const it of list) {
          const [x, y, z, rot, s, variant, wd, k] = it, room = h.inside ?? it[8] ?? isIn(lv, x, y); if (here >= 0 && lv >= 0 && lv !== here && room) continue; let sc = s, dx = 0, dz = 0;
          if (wd) { const w = wd[0] / s, d = wd[1] / s, W = a.hx * 2, D = a.hz * 2; if (a.stretch) { dx = (w - W) / 2; if (a.stretch === 'wd') dz = (d - D) / 2; if (Math.abs(dx) < .004) dx = 0; if (Math.abs(dz) < .004) dz = 0; } else if (Math.abs(w / W - 1) > .06) sc *= Math.sqrt(Math.max(.4, (w / W) * (d / D))); }
          const r = (a.r + Math.max(dx, 0) + Math.max(dz, 0)) * sc, wy = base + z, ex = x - eye[0], ey = wy - eye[1], ez = -y - eye[2], d = Math.max(Math.hypot(ex, ey, ez), .05), behind = here < 0 && room && lv >= 0 && lv !== ground && lv < air.length && !(S.open[lv] > .01);
          if (a.plant && r < 1.2 && S.foliage < 1 && seedOf(x, y, k) > S.foliage) continue;
          if (behind) { const rh = Math.hypot(a.hx + Math.max(dx, 0), a.hz + Math.max(dz, 0)) * sc, edge = it[9] ?? Math.max(toEdge(S.outlines[lv], x, y) - .2, 0), e = Math.max(edge - rh, 0) / (Math.hypot(ex, ez) + rh), t = wy + (a.cy + a.hy) * sc, b = wy + (a.cy - a.hy) * sc; if (!a.emit && (eye[1] < base ? t - (t - eye[1]) * e < base + .05 : b + (eye[1] - b) * e > base + ceiling + .05)) continue; } // hidden by the edge of the floor
          const seen = inside(x, wy + a.cy * sc, -y, r * 1.1) > 0, rel = r / (d * V.tan) * (behind ? 1 / BEHIND_GLASS : 1) * (seen ? 1 : .3) / coarse.k; if (rel < LOD[2] && !(a.emit && rel > LOD[2] * .2)) continue;
          let l = rel > LOD[0] ? 0 : rel > LOD[1] ? 1 : 2; if (!h.visible) l = 2; l = Math.min(l, a.lods.length - 1);
          const pal = h.office ? S.offices[h.office * 4] : 255, id = `${ai}|${l}|${dx.toFixed(3)}|${dz.toFixed(3)}|${h.visible ? '' : 'h'}`; if (count) { if (!used.has(id)) { used.add(id); for (const q of a.lods[l]) sum += q.count / 3; } continue; }
          let p = picks.get(id); if (!p) picks.set(id, p = { a: ai, l, dx, dz, hidden: !h.visible, seen: false, by: new Map() }); p.seen ||= seen; const at = PIECE | (room ? INDOORS : 0) | (lv >= 0 ? STOREY : 0) | (h.dynamic ? MOVES : 0) | (variant & 8 ? PARKED : 0), sort = (pal * 8 + (app ? 0 : variant & 7)) * 32 + where(at), seed = a.plant || app ? seedOf(h.dynamic ? 0 : x, h.dynamic ? 0 : y, k) : 0; let g = p.by.get(sort); if (!g) p.by.set(sort, g = []);
          const w = rot * Math.PI / 180, c = Math.cos(w) * sc, n = Math.sin(w) * sc; g.push([c, 0, -n, 0, sc, 0, n, 0, c, x, wy, -y, a.plant ? Math.round(seed * 255) : app ? variant & 15 | (Math.round(seed * 15) ^ 8) << 4 : variant & 255, h.office], seen ? d - r : (d - r) * 4);
        }
      } }
    return sum;
  }
  // ---------------------------------------------------------------- the building: which meshes
  const list = S.meshes.map((m, i) => ({ m, i, d: Math.hypot(m.sphere[0] - eye[0], m.sphere[1] - eye[1], m.sphere[2] - eye[2]) - m.sphere[3], seen: inside(...m.sphere) > 0 })).filter(({ m, d, seen }) => !(here >= 0 && m.inner && m.level !== here) && !(!seen && /~fine/.test(m.name) && d > 4));
  // ---------------------------------------------------------------- the building: triangles
  const shared = new Map(), panes = [];
  function convert(m, i, start, count, hidden, whole) { // whole: every triangle as it is, for meshes that stand in several places
    const q = S.mesh(i, start, count), { index, lo } = q, n = q.count, P = q.position, N = q.normal, T = q.uv, A = q.aMat, C = q.color, W = q.aPane, M = m.matrix, bag = new Bag(n, count / 3), map = new Int32Array(n).fill(-1), last = [0, 0, 0, 0, -1]; let offices = false;
    const w = whole ? null : weld(M, q, r => fast[r] === 1), place = w?.place, same = w?.same;
    const near = (v, row) => { const x = M[0] * P[v * 3] + M[4] * P[v * 3 + 1] + M[8] * P[v * 3 + 2] + M[12], y = M[1] * P[v * 3] + M[5] * P[v * 3 + 1] + M[9] * P[v * 3 + 2] + M[13], z = M[2] * P[v * 3] + M[6] * P[v * 3 + 1] + M[10] * P[v * 3 + 2] + M[14], d = Math.hypot(x - eye[0], y - eye[1], z - eye[2]) * (inside(x, y, z, 1) > 0 ? 1 : 4); if (d < rows[row].near) rows[row].near = d; };
    const put_ = (v, office, facade) => {
      if (map[v] >= 0) return map[v]; let ext = office; if (W && W[v * 4] > 0 && W[v * 4 + 1] > 0) { const o = v * 4; if (last[4] < 0 || W[o] !== last[0] || W[o + 1] !== last[1] || W[o + 2] !== last[2] || W[o + 3] !== last[3]) { last[0] = W[o]; last[1] = W[o + 1]; last[2] = W[o + 2]; last[3] = W[o + 3]; last[4] = bag.panes.length / 4; bag.panes.push(W[o], W[o + 1], W[o + 2], W[o + 3]); if (facade && W[o + 1] > 1.2) panes.push({ m, w: W[o], h: W[o + 1], rnd: W[o + 2], office, uv: [T[v * 2], T[v * 2 + 1]], p: [P[v * 3], P[v * 3 + 1], P[v * 3 + 2]], n: [N[o], N[o + 1], N[o + 2]] }); } ext |= last[4] + 1 << 12; }
      map[v] = bag.vertex(P, N, T, C, v, ext); if (w && place[v] !== v) { const o = map[v] * 8, k = place[v] * 3; bag.f[o] = P[k]; bag.f[o + 1] = P[k + 1]; bag.f[o + 2] = P[k + 2]; } return map[v];
    };
    for (let t = 0; t < count; t += 3) {
      let a = index[t] - lo, b = index[t + 1] - lo, c = index[t + 2] - lo; if (w) { if (place[a] === place[b] || place[b] === place[c] || place[a] === place[c]) continue; a = same[a]; b = same[b]; c = same[c]; } else if (a === b || b === c || a === c) continue; let r = A[a * 2], o = A[a * 2 + 1] & 16383; const at = (A[a * 2 + 1] >> 14 === 2 ? INDOORS : 0) | (m.level >= 0 ? STOREY : 0); if (hidden && !emits(r)) continue;
      if (o) { offices = true; o = Math.max(o + m.add, 0); if (S.offices[o * 4 + 2] & 2) continue; r = swap(S.offices[o * 4], r); }
      if (o && desk[r]) o += nOff; const id = S.rows[r], row = hidden ? hiddenRow(r) : plain(r, at), facade = S.glass[id]?.kind === 0; if (t % 9 === 0 || rows[row].near > 1e8) near(a, row); bag.tri(put_(a, o, facade), put_(b, o, facade), put_(c, o, facade), row);
    }
    const out = whole ? bag : plainLamps(bag, (x, y, z) => { const X = M[0] * x + M[4] * y + M[8] * z + M[12], Y = M[1] * x + M[5] * y + M[9] * z + M[13], Z = M[2] * x + M[6] * y + M[10] * z + M[14], d = Math.hypot(X - eye[0], Y - eye[1], Z - eye[2]); return inside(X, Y, Z, 1) > 0 ? d : -d; });
    return { bag: out, offices };
  }
  const uses = new Map(); for (const { m } of list) uses.set(m.key, (uses.get(m.key) || 0) + 1);
  for (const { m, i } of list) {
    const M = m.matrix, item = [M[0], M[1], M[2], M[4], M[5], M[6], M[8], M[9], M[10], M[12], M[13], M[14], 0, 0]; let q = shared.get(m.key); if (!q) { let c = uses.get(m.key) > 1 ? convert(m, i, m.start, m.count, false, true) : null; const alike = c && !c.offices && !c.bag.panes.length; if (!alike) c = convert(m, i, m.start, m.count, false); q = emitMesh(c.bag); if (q && alike) shared.set(m.key, q); } if (q) { q.items.push(...item); stats.meshes++; stats.total += q.tris; }
    if (m.hidden) { const h = emitMesh(convert(m, i, m.hidden[0], m.hidden[1], true).bag); if (h) { h.items.push(...item); stats.lamps++; } } yield 'building';
  }

  stats.fixed = stats.unique; if (coarser) coarse.k = coarser; else while (stats.fixed + choose(true) > triangles && coarse.k < 40) { coarse.k *= 1.35; yield 'choice'; } stats.coarse = +coarse.k.toFixed(2); choose(false); yield 'choice';

  // ---------------------------------------------------------------- blinds and curtains: the shader of the façade draws them, here they hang behind the glass (glass_shade.glsl.js)
  if (S.blinds && panes.length) {
    const tones = new Map(), cloth = (key, back, thin) => { let i = tones.get(key); if (i === undefined) { const c = back.map((v, k) => v + thin[k]); tones.set(key, i = define('blind ' + key, { color: toHex(c), rough: .95, spec: .2, translucency: lum(thin) / lum(c), flags: ['two_sided'] })); } return i; }, fresh = () => new Bag(40000, 40000), done = b => { const q = emitMesh(b); if (q) q.items.push(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0); }; let bag = fresh();
    for (const { m, w, h, rnd, office, uv, p, n } of panes) {
      const M = m.matrix, l = Math.hypot(...n), N = [0, 1, 2].map(k => (M[k] * n[0] + M[k + 4] * n[1] + M[k + 8] * n[2]) / l), e = Math.abs(N[1]) > .99 ? [0, 0, -1] : [0, 1, 0]; let U = [e[1] * N[2] - e[2] * N[1], e[2] * N[0] - e[0] * N[2], e[0] * N[1] - e[1] * N[0]]; const lu = Math.hypot(...U); U = U.map(v => v / lu); const Y = [N[1] * U[2] - N[2] * U[1], N[2] * U[0] - N[0] * U[2], N[0] * U[1] - N[1] * U[0]];
      const c = [0, 1, 2].map(k => M[k] * p[0] + M[k + 4] * p[1] + M[k + 8] * p[2] + M[k + 12] - U[k] * (uv[0] - .5) * w - Y[k] * (uv[1] - .5) * h), lv = m.level >= 0 ? m.level : Math.floor(c[1] / storey), gx = Math.floor((c[0] - N[0] * 1.2) * gk) + gx0, gy = Math.floor((-c[2] + N[2] * 1.2) * gk) + gy0;
      let id = office; if (!id && m.level >= 0 && gx >= 0 && gx < 160 && gy >= 0 && gy < 88) id = S.blinds.plan[(gy + 88 * m.level) * 160 + gx]; const o = Math.min(id, 255) * 4, O = [0, 1, 2, 3].map(k => S.blinds.office[o + k] / 255), room = id > 0 ? id : Math.floor((c[0] * U[0] + c[1] * U[1] + c[2] * U[2]) / 5.42 + 60) + 131 * lv, q = hash12(room, fr(fr(rnd) + 1.5)); if (!(q < O[0])) continue;
      const k = fract(fr(q * fr(97.3))), shut = q < .26 * O[0] && ((lv + Math.floor(rnd * 64)) & 1) === 0, drop0 = shut ? 1 : clamp(O[1] * mix(.25, 1.75, mix(k, hash12(room, fr(9.1)), .6)), .05, 1), curtain = !shut && S.blinds.office[o + 2] === 1, tone = Math.round(O[3] * 12) / 12, side = fract(fr(q * fr(531.7))), room_ = here >= 0 && m.level === here, D = room_ ? .02 : .115;
      const at = (x, y, z) => [0, 1, 2].map(j => c[j] + U[j] * (x - w / 2) + Y[j] * (y - h / 2) - N[j] * z), far = Math.hypot(c[0] - eye[0], c[1] - eye[1], c[2] - eye[2]), strip = (xs, y0, y1, zs, row, dir) => { let a = -1, b = -1; xs.forEach((x, j) => { const v = bag.corner(at(x, y0, zs[j]), dir[j], [x, y0]), u = bag.corner(at(x, y1, zs[j]), dir[j], [x, y1]); if (j) { bag.tri(a, v, u, row); bag.tri(a, u, b, row); } a = v; b = u; }); }; if (bag.nv > bag.verts.length / 8 - 600) { done(bag); bag = fresh(); }
      if (!curtain) { const drop = room_ ? Math.min(drop0, .22) : drop0, y0 = h * (1 - drop), f = .28 + .62 * tone, body = (fract(tone * 7.3) < .5 ? [.80, .78, .74] : [.56, .57, .58]).map(v => v * f), thin = [1, .94, .83].map(v => v * mix(.07, .22, tone)), dark = body.map(v => v * .55), row = cloth(`${tone.toFixed(2)}`, body, thin), bar = cloth(`${tone.toFixed(2)} bar`, dark, [1e-3, 1e-3, 1e-3]);
        strip([.022, w - .022], y0 + .028, h, [D, D], row, [N, N]); strip([.022, w - .022], y0, Math.min(y0 + .028, h), [D, D], bar, [N, N]); }
      else { const W = w * (room_ ? .24 : .35 + .65 * drop0), row = cloth('curtain', [.80, .77, .71], [.30, .27, .22]), steps = far < 25 ? 8 : far < 80 ? 4 : 2, folds = W / .105, xs = [], zs = [], dir = [], n_ = Math.min(140, Math.max(2, Math.round(folds * steps)));
        for (let j = 0; j <= n_; j++) { const t = j / n_ * W, a = t / .105 * 6.2832 + .35 * 6.2832 * Math.sin(t * 17 + side * 9), z = far < 160 ? .021 * Math.cos(a) : 0, g = far < 160 ? -.021 * Math.sin(a) * 6.2832 / .105 * (1 + .35 * .105 * 17 * Math.cos(t * 17 + side * 9)) : 0, s = side > .5 ? 1 : -1, l_ = Math.hypot(1, g); xs.push(side > .5 ? t : w - t); zs.push(D + z); dir.push([0, 1, 2].map(i => (N[i] + U[i] * g * s) / l_)); } strip(xs, .01, h, zs, row, dir); }
      stats.blinds++;
    }
    for (const i of tones.values()) rows[i].near = 5; done(bag); yield 'blinds';
  }

  // ---------------------------------------------------------------- furniture, lamps, plants, cars
  const raw = new Map();
  for (const p of picks.values()) {
    const a = S.assets[p.a], key = `${p.a}|${p.l}`; let src = raw.get(key); if (!src) { src = a.lods[p.l].map(r => S.range(r)); const u = new Set(); for (const q of src) for (let i = 0; i < q.count; i++) u.add(q.aMat[i * 2]); lodRows.set(key, [...u]); raw.set(key, src); }
    const kinds = new Map(); for (const [sort, items] of p.by) { const pal = sort >> 8, at = sort & 31, used = rowsOf(p.a, p.l).map(r => swap(pal, r)), tone = used.some(many) ? sort >> 5 & 7 : 0, sig = `${at}|${tone}|${used}`, k = kinds.get(sig); if (k) k.items.push(...items); else kinds.set(sig, { pal, at, tone, items: [...items], late: used.some(r => desk[r]) }); }
    for (const { pal, at, tone, items, late } of kinds.values()) {
      const nv = src.reduce((s, q) => s + q.count, 0), nt = src.reduce((s, q) => s + q.index.length / 3, 0), bag = new Bag(nv, nt); let near = 1e9; for (let i = 1; i < items.length; i += 2) near = Math.min(near, items[i]);
      for (const q of src) {
        let P = q.position; if (p.dx || p.dz) { P = P.slice(); for (let i = 0; i < q.count; i++) { if (p.dx) P[i * 3] = stretch(P[i * 3], a.hx, p.dx, a.border); if (p.dz) P[i * 3 + 2] = stretch(P[i * 3 + 2], a.hz, p.dz, a.border); } } const map = new Int32Array(q.count).fill(-1), v = i => (map[i] < 0 ? map[i] = bag.vertex(P, q.normal, q.uv, q.color, i, 0) : map[i]);
        for (let t = 0; t < q.index.length; t += 3) { const x = q.index[t] - q.lo, y = q.index[t + 1] - q.lo, z = q.index[t + 2] - q.lo; let r = q.aMat[x * 2]; if (p.hidden && !emits(r)) continue; r = swap(pal, r); const row = p.hidden ? hiddenRow(r) : plain(r, at, tone); if (near < rows[row].near) rows[row].near = near; bag.tri(v(x), v(y), v(z), row); }
      }
      const big = items.reduce((s, q, i) => (i & 1 ? s : Math.max(s, Math.hypot(q[0], q[2]))), .01), g = emitMesh(p.seen ? plainLamps(bag, () => Math.max(near, .1) / big) : plainLamps(bag, () => -Math.max(near / 4, .1) / big)); if (!g) continue; for (let i = 0; i < items.length; i += 2) { if (late && items[i][13]) items[i][13] += nOff; g.items.push(...items[i]); } stats.instances += items.length / 2; stats.total += g.tris * items.length / 2;
    }
    yield 'furniture';
  }

  /** rows of the shaders for this scene: third column = where the thing stands, then the rows with the colours of the copies behind all others */
  function realRows() {
    const T = S.table, more = new Map(), of = r => T.data.subarray(r * T.wide, r * T.wide + 32); for (const q of rows) if (q.app) { const v = of(q.app[0])[18]; if (v > 7.5 && !more.has(v)) more.set(v, rows.length + more.size); }
    const o = new Float32Array((rows.length + more.size) * 32); rows.forEach((q, i) => { if (!q.app) return; const [r, at] = q.app, d = i * 32, s = of(r); o.set(s, d); o.set([at, 1, 0, 0], d + 8); if (s[18] > 7.5) o[d + 18] = 8 + more.get(s[18]); if (!T.units) o[d + 29] = Math.floor(s[29] / 32768) * 32768; }); for (const [v, i] of more) o.set(of(Math.round(v) - 8), i * 32); return { app: o, wear: T.wear, levels: [...S.levelY], seam: S.seam, house: [ground, air.length - 1, storey, 0] };
  }
  // ---------------------------------------------------------------- description
  flush(); from = bytes; for (const q of meshes) { q.x = put(new Float32Array(q.items)); delete q.items; } if (bytes > from) chunks.push([from, bytes]); // the last chunk: where everything stands
  const sets = new Map(); for (const { def, near, glass } of rows) { const set = !glass && (def.atlas || def.set); if (!set || set === 'hidden') continue; const e = sets.get(set) || sets.set(set, { set, atlas: !!def.atlas, cut: false, texels: 0 }).get(set); e.cut ||= def.alphaTest > 0; e.texels = Math.max(e.texels, (def.atlas ? 1.2 : def.tile || 1) / (Math.max(near, .35) * pixel)); }
  stats.here = here; stats.bytes = bytes; stats.rows = rows.length; const look = app && S.table ? realRows() : {}; if (look.app && S.table.smudge) sets.set('smudge', { set: 'smudge', atlas: false, cut: false, texels: 512, only: 'arh' });
  return { head: { materials: JSON.stringify(Object.fromEntries(rows.map((r, i) => [NAME(i), r.def]))), rows: rows.map((r, i) => NAME(i)).join('\n'), glass: rows.flatMap((r, i) => (r.glass ? [[i, r.glass]] : [])), meshes, chunks, sets: [...sets.values()], hidden: [...byKey.keys()].some(k => k.endsWith(' hidden')), lamps: S.lamps, wet: S.wet || 0, dim: dimmers(S.offices), tint: S.tones && app ? tints(S.tones, nOff) : [], ...look, stats }, parts };
}
