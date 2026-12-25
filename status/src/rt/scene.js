// The scene in WebAssembly memory (RtScene) and its copy in the texture `uRtTex`: hierarchies arrive in slices, the top level is rewritten when something moved.
import * as THREE from 'three';
import init, { RtScene } from '../../assets/rt/rt_wasm.js';
import { rtUniforms as U } from './trace.glsl.js';

const HEAD = 16, ROW = 1024, WORDS = ROW * 8, SLICE = 12 * ROW; // cells per upload: 384 kB for each half of the texture

export async function createScene(renderer, module, { grid, rows }) {
  const wasm = await init({ module_or_path: module }), S = new RtScene(...grid, rows), gl = renderer.getContext(), st = renderer.state, ext = new THREE.ExternalTexture(null), queue = [];
  let tex = null, size = 0; const table = new Uint32Array(2 * WORDS); U.uRtGrid.value.fromArray(S.grid()); S.reserve_table();
  function bind() { st.activeTexture(gl.TEXTURE0); st.bindTexture(gl.TEXTURE_2D, tex); st.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); st.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); st.pixelStorei(gl.UNPACK_ALIGNMENT, 4); }
  function allocate() {
    size = S.rows(); tex = gl.createTexture(); bind(); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32UI, ROW * 2, size * 2);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    ext.sourceTexture = tex; ext.needsUpdate = true; U.uRtTex.value = ext; U.uRtPar.value.y = size;
  }
  /** copy whole rows that contain the cells first .. first + n from the memory of the module */
  function upload(first, n) {
    if (!n) return; const a = first >> 10, h = (first + n - 1 >> 10) - a + 1; bind();
    for (const [ptr, y] of [[S.cells_ptr(), a], [S.attr_ptr(), a + size]]) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, y, ROW * 2, h, gl.RGBA_INTEGER, gl.UNSIGNED_INT, new Uint32Array(wasm.memory.buffer, ptr + a * WORDS * 4, h * WORDS));
    stats.uploaded += h * WORDS * 8;
  }
  function writeTable() { bind(); for (const h of [0, 1]) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, h * size, ROW * 2, 1, gl.RGBA_INTEGER, gl.UNSIGNED_INT, table.subarray(h * WORDS, (h + 1) * WORDS)); }
  /** more room: the graphics card copies what it has, nothing is sent twice */
  function grow(cells) {
    const old = tex, n = size, was = gl.getParameter(gl.READ_FRAMEBUFFER_BINDING), f = gl.createFramebuffer(); S.grow(Math.min(1024, size + Math.max(size >> 1, Math.ceil(cells / ROW) + 4))); allocate();
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, f); gl.framebufferTexture2D(gl.READ_FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, old, 0); bind(); for (const h of [0, 1]) gl.copyTexSubImage2D(gl.TEXTURE_2D, 0, 0, h * size, 0, h * n, ROW * 2, n);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, was); gl.deleteFramebuffer(f); gl.deleteTexture(old);
  }
  function restore() { gl.deleteTexture(tex); allocate(); for (let r = 0; r < size; r += 16) upload(r * ROW, Math.min(16, size - r) * ROW); writeTable(); }
  const stats = { uploaded: 0, step: 0 };
  allocate(); writeTable();
  return {
    S, stats, table, writeTable, restore,
    get rows() { return size; }, get bytes() { return size * WORDS * 8; }, get busy() { return queue.length > 0; },
    /** finished hierarchy -> id once every slice is in the texture; null = empty */
    load(blob) { return new Promise(ok => { if (!blob?.length || !blob[0]) ok(null); else queue.push({ blob, from: 0, id: -1, ok }); }); },
    /** work off the queue for about `ms` milliseconds */
    step(ms) {
      const t = performance.now(); while (queue.length) {
        const q = queue[0], n = q.blob[0]; if (q.id < 0) { q.id = S.place(q.blob.subarray(0, HEAD)); if (q.id < 0) { if (size >= 1024) { queue.shift(); q.ok(null); continue; } grow(n); continue; } }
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
    dispose() { gl.deleteTexture(tex); S.free(); },
  };
}
