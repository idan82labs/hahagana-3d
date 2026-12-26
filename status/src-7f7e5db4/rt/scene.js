// The scene in WebAssembly memory (RtScene) and its copy on the graphics card: hierarchies arrive in slices, the top level is rewritten when something moved.
// The copy: the texture `uRtTex` for the shaders of WebGL, two buffers (cells, what the light needs) for WebGPU (wg, src/wg/rays). Phones only have the buffers; their texture holds nothing but the two rows of tables, for the picture of the ground.
import * as THREE from 'three';
import init, { RtScene } from '../../assets/rt-a1c738ce/rt_wasm.js';
import { rtUniforms as U } from './trace.glsl.js';

const HEAD = 16, ROW = 1024, WORDS = ROW * 8, SLICE = 12 * ROW; // cells per upload: 384 kB for each half of the texture

/** wg: ctx.wg or null; small: no cells in the texture; wide: nodes of two cells, only for WebGPU (cells.rs of the engine) */
export async function createScene(renderer, module, { grid, rows, wg = null, small = false, wide = false }) {
  const wasm = await init({ module_or_path: module }), S = new RtScene(...grid, rows), gl = renderer.getContext(), st = renderer.state, ext = new THREE.ExternalTexture(null), queue = [];
  let tex = null, size = 0; const table = new Uint32Array(2 * WORDS); U.uRtGrid.value.fromArray(S.grid()); if (wide) S.set_wide(true); S.reserve_table();
  function bind() { st.activeTexture(gl.TEXTURE0); st.bindTexture(gl.TEXTURE_2D, tex); st.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); st.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); st.pixelStorei(gl.UNPACK_ALIGNMENT, 4); }
  /** the same in WebGPU */
  const cards = { cells: null, attr: null }, halves = () => [[cards.cells, S.cells_ptr()], [cards.attr, S.attr_ptr()]];
  function allocate() {
    size = S.rows(); if (wg) for (const k in cards) cards[k] = wg.device.createBuffer({ label: 'rays ' + k, size: size * WORDS * 4, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST | GPUBufferUsage.COPY_SRC });
    if (tex && small) { U.uRtPar.value.y = size; return; } tex = gl.createTexture(); bind(); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32UI, ROW * 2, (small ? 1 : size) * 2);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    ext.sourceTexture = tex; ext.needsUpdate = true; U.uRtTex.value = ext; U.uRtPar.value.y = size;
  }
  /** copy whole rows that contain the cells first .. first + n from the memory of the module */
  function upload(first, n) {
    if (!n) return; if (wg) { for (const [b, ptr] of halves()) wg.device.queue.writeBuffer(b, first * 32, wasm.memory.buffer, ptr + first * 32, n * 32); if (small) { stats.uploaded += n * 64; return; } }
    const a = first >> 10, h = (first + n - 1 >> 10) - a + 1; bind();
    for (const [ptr, y] of [[S.cells_ptr(), a], [S.attr_ptr(), a + size]]) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, y, ROW * 2, h, gl.RGBA_INTEGER, gl.UNSIGNED_INT, new Uint32Array(wasm.memory.buffer, ptr + a * WORDS * 4, h * WORDS));
    stats.uploaded += h * WORDS * 8;
  }
  function writeTable() { bind(); if (wg) [cards.cells, cards.attr].forEach((b, h) => wg.device.queue.writeBuffer(b, 0, table, h * WORDS, WORDS)); for (const h of [0, 1]) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, h * (small ? 1 : size), ROW * 2, 1, gl.RGBA_INTEGER, gl.UNSIGNED_INT, table.subarray(h * WORDS, (h + 1) * WORDS)); }
  /** more room: the graphics card copies what it has, nothing is sent twice */
  function grow(cells) {
    const old = tex, n = size, before = { ...cards }; S.grow(Math.min(1024, size + (small ? Math.max(size >> 2, Math.ceil(cells / ROW) + 4) : Math.max(size >> 1, Math.ceil(cells / ROW) + 4)))); allocate();
    if (wg) { const e = wg.device.createCommandEncoder({ label: 'rays grow' }); for (const k in cards) e.copyBufferToBuffer(before[k], 0, cards[k], 0, n * WORDS * 4); wg.device.queue.submit([e.finish()]); for (const k in before) before[k].destroy(); if (small) return; }
    const was = gl.getParameter(gl.READ_FRAMEBUFFER_BINDING), f = gl.createFramebuffer();
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, f); gl.framebufferTexture2D(gl.READ_FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, old, 0); bind(); for (const h of [0, 1]) gl.copyTexSubImage2D(gl.TEXTURE_2D, 0, 0, h * size, 0, h * n, ROW * 2, n);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, was); gl.deleteFramebuffer(f); gl.deleteTexture(old);
  }
  function restore() { gl.deleteTexture(tex); tex = null; allocate(); for (let r = 0; r < size; r += 16) upload(r * ROW, Math.min(16, size - r) * ROW); writeTable(); }
  const stats = { uploaded: 0, step: 0 };
  allocate(); writeTable();
  return {
    S, stats, table, writeTable, restore, /** GPUBuffers { cells, attr }, both null without WebGPU; others after the scene has grown */ cards,
    get rows() { return size; }, get bytes() { return size * WORDS * 8 * (wg && !small ? 2 : 1); }, get busy() { return queue.length > 0; },
    /** finished hierarchy -> id once every slice is in the texture; null = empty. clear(): called once when there is no room for it, may drop something */
    load(blob, clear = null) { return new Promise(ok => { if (!blob?.length || !blob[0]) ok(null); else queue.push({ blob, from: 0, id: -1, ok, clear }); }); },
    /** work off the queue for about `ms` milliseconds */
    step(ms) {
      const t = performance.now(); while (queue.length) {
        const q = queue[0], n = q.blob[0]; if (q.id < 0) { q.id = S.place(q.blob.subarray(0, HEAD)); if (q.id < 0) { if (q.clear) { const f = q.clear; q.clear = null; f(); continue; } if (size >= 1024) { queue.shift(); q.ok(null); continue; } grow(n); continue; } }
        const k = Math.min(SLICE, n - q.from), at = (o, w) => q.blob.subarray(HEAD + o * n + q.from * w, HEAD + o * n + (q.from + k) * w);
        S.fill(q.id, q.from, at(0, 8), at(8, 8), at(16, 2)); upload(S.first(q.id) + q.from, k); q.from += k; if (q.from >= n) { queue.shift(); q.ok(q.id); }
        if (performance.now() - t > ms) break;
      } stats.step = performance.now() - t;
    },
    /** new top level; the uniforms point to it afterwards. room: item that shadow rays of lamps ask alone */
    commit(room = -1) {
      if (!S.commit()) { grow(8 * ROW); S.commit(); } const [first, n] = S.fresh(); upload(first, n); U.uRtPar.value.z = S.root(0); U.uRtPar.value.w = S.root(1); let at = 0;
      if (room >= 0) for (let i = first, w = new Uint32Array(wasm.memory.buffer, S.cells_ptr(), (first + n) * 8); i < first + n && !at; i++) if (w[i * 8 + 7] === room && w[i * 8 + 6] >>> 20) at = 6 << 20 | i; U.uRtRoom.value.x = at; // instances end with their number, nodes with an address beyond the first row
    },
    dispose() { gl.deleteTexture(tex); for (const k in cards) cards[k]?.destroy(); S.free(); },
  };
}
