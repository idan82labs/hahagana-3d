// What the photo mode and the path tracers read from the running app.
//   collect(ctx) -> source         references to the meshes, instances and tables; vertex data that only lives on the graphics card is read back on demand (with ctx.wg without waiting: mesh() and range() then answer with promises)
//   plainSource(source)            the part of it that can be sent to a thread
// What becomes of it: photo_pack.js (pack and helpers, handed on here)
import * as THREE from 'three';
import { G, LAYER } from '../../render/globals.js';
import { houseOf } from '../../core/house.js';
import { createReader, layoutOf } from './photo_read.js';
export { pack, hash12, storeyOf, viewOf, dimmers, tints } from './photo_pack.js';

const NAMES = ['position', 'normal', 'uv', 'aMat', 'color', 'aPane'], SIZE = { position: [Float32Array, 3], normal: [Int16Array, 4], uv: [Float32Array, 2], aMat: [Uint16Array, 2], color: [Uint8Array, 4], aPane: [Float32Array, 4] };

// ================================================================ the running app
export function collect(ctx) {
  const house = houseOf(ctx), { scene, renderer, materials: M, instancer: I, building: B } = ctx, gl = renderer.getContext(), T = M.table, keys = new Map(), of = a => { const o = a.data || a, k = o.buffer && o.isGLBufferAttribute ? `${number(o.buffer)}+${o.first || 0}` : number(o); return k; }, number = o => { if (!keys.has(o)) keys.set(o, keys.size + 1); return keys.get(o); };
  const roof = new Set((B?.floors || []).flatMap(f => (f.roof || []).map(q => q.mesh))), objects = [], meshes = []; scene.updateMatrixWorld(true);
  scene.traverseVisible(o => {
    const g = o.geometry, u = o.userData; if (!o.isMesh || !g?.attributes.aMat || !g.index || u.instanced || u.shadowOnly || u.far || o.layers.mask & (1 << LAYER.PROXY | 1 << LAYER.OVERLAY)) return;
    const n = g.index.count, r = g.drawRange, whole = roof.has(o), start = whole ? 0 : r.start, end = whole ? n : Math.min(n, r.start + r.count); if (end <= start) return; // the roof is only drawn as far as it can be seen
    if (!g.boundingSphere) g.computeBoundingSphere(); const s = g.boundingSphere.clone().applyMatrix4(o.matrixWorld), cut = g.userData.cut, level = u.level ?? -1;
    objects.push(o); meshes.push({ name: o.name, level, inner: house.closed(level) && level !== house.at.ground && /\/(inner|fitout)/.test(o.name), add: o.material.uniforms?.uObj?.value.x ?? u.office ?? 0, matrix: Array.from(o.matrixWorld.elements), sphere: [s.center.x, s.center.y, s.center.z, s.radius], start, count: end - start,
      key: `${of(g.attributes.position)}|${of(g.attributes.aMat)}|${of(g.index)}|${start}|${end}`, hidden: cut && !start && end === cut.open && end < n ? [end, n - end] : null }); // hidden: ceiling and lamps of an open floor
  });
  const far = ctx.wg ? createReader(ctx.wg) : null, layouts = far && objects.map(o => layoutOf(o.geometry)), buffers = far ? null : probe(renderer, objects);
  function gpu(buffer, Type, size, first, count) { const out = new Type(size * count); gl.bindBuffer(gl.COPY_READ_BUFFER, buffer); gl.getBufferSubData(gl.COPY_READ_BUFFER, first * size * Type.BYTES_PER_ELEMENT, out); gl.bindBuffer(gl.COPY_READ_BUFFER, null); return out; }
  const extent = index => { let lo = Infinity, hi = -1; for (let i = 0; i < index.length; i++) { const v = index[i]; if (v < lo) lo = v; if (v > hi) hi = v; } return [lo, hi - lo + 1]; };
  const pages = [...(I?.pages.values() || [])], places = far && pages.map(p => layoutOf(p.geometry)), assets = [...(I?.assets.values() || [])], at = new Map(assets.map((a, i) => [a, i])), offices = G.uOfficeTex.value.image, pal = G.uPaletteTex.value.image, glass = ctx.glass, own = glassUniforms(scene);
  const table = T.texture.image, wide = table.width * 4, value = (i, k) => table.data[i * wide + k], W = M.uniforms.uWear.value, tones = M.uniforms.uOffData.value.image;
  return {
    /** material table of the shaders (32 numbers per row), wear (uWear), colour of the lamps of every office: 128 numbers per row, from 48 on */ table: { data: table.data, wide, wear: W.y, smudge: W.x > -.5, units: W.w > .5 }, tones: { data: tones.data, wide: tones.width * 4 },
    rows: [...T.ids], defs: T.defs, /** strength of the large stains in colour and roughness, share of the rain that stays, flags: as in the material table of the shaders */ macro: T.ids.map((_, i) => [value(i, 24), value(i, 25), value(i, 28), value(i, 17)]), palette: { data: pal.data, width: pal.width, count: pal.height }, offices: offices.data, lamps: [...G.uLampA.value.toArray(), ...G.uLampB.value.toArray()], levelY: Array.from(M.uniforms.uLevelY.value), /** joint lines of the clad walls */ seam: (M.uniforms.uSeam?.value || []).flatMap(v => v.toArray()), open: Array.from(M.uniforms.uLevelOpen.value), mask: Array.from(I?.levelMask || []),
    outlines: M.light.outlines, house: { air: house.air, ground: house.at.ground, storey: house.storeyH, ceiling: house.ceiling, grid: G.uHouseGrid.value.toArray() }, wet: G.uWet.value, foliage: ctx.quality.foliage ?? 1, glass: glass?.types || {}, blinds: own && { office: own.uBlindTex.value.image.data, plan: own.uPlanTex.value.image.data }, meshes,
    assets: assets.map(a => ({ path: a.path, ready: a.state === 'ready', hx: a.hx, hy: a.hy, hz: a.hz, cy: a.cy, r: a.r, border: a.border, stretch: a.stretch, plant: a.plant, emit: !!a.emit, lods: a.lods.map(l => l.ranges.map(r => ({ page: pages.indexOf(r.page), start: r.start / (r.page?.size || 4), count: r.count, ...(far && r.nv ? { v: r.v, nv: r.nv } : {}) }))) })),
    handles: [...(I?.handles || [])].filter(h => h.visible || h.light).map(h => ({ office: h.office, level: h.level, inside: h.inside, dynamic: !!h.dynamic, visible: h.visible, parts: [...h.parts].map(([a, list]) => [at.get(a), list]) })),
    /** vertex data of mesh i for the triangles start .. start + count; the arrays begin at vertex `lo`. WebGPU: a promise of bytes for decode() */
    mesh(i, start, count) {
      if (far) return far.vertices(layouts[i], start, count);
      const g = objects[i].geometry, b = buffers[i], index = g.index.array ? g.index.array.subarray(start, start + count) : gpu(b.index, g.index.gpuType === THREE.IntType || b.wide ? Uint32Array : Uint16Array, 1, start, count), [lo, n] = extent(index), out = { index, lo, count: n };
      for (const k of NAMES) { const a = g.attributes[k]; if (!a) continue; const [Type, size] = SIZE[k], arr = a.isInterleavedBufferAttribute ? a.data.array : a.array; out[k] = arr ? arr.subarray(lo * size, (lo + n) * size) : b[k] ? gpu(b[k], Type, size, lo, n) : null; } return out;
    },
    /** the same for a run of indices in one of the buffers of the instancer */
    range({ page, start, count, v, nv }) { if (far) return far.vertices(places[page], start, count, nv ? [v, nv] : null); const p = pages[page], index = gpu(p.buf.index, Uint32Array, 1, start, count), [lo, n] = extent(index), out = { index, lo, count: n }; for (const k of p.names) if (SIZE[k]) out[k] = gpu(p.buf[k], ...SIZE[k], lo, n); return out; },
    reader: far, dispose() { far?.dispose(); },
  };
}
/** the part of it that can be sent to a thread */ export const plainSource = S => Object.fromEntries(Object.entries(S).filter(([k, v]) => typeof v !== 'function' && k !== 'reader'));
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
