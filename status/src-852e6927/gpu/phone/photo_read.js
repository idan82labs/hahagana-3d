// Vertex data that lies on the graphics card -> arrays for photo_pack.js.
//   layoutOf(geometry)                      where every attribute lies: { name: { buffer | array, type, stride, at } } (bytes), index likewise
//   createReader(wg) -> { vertices(…), … }  WebGPU, the page: nothing waits. Requests are copied into one staging buffer after the other and answered with bytes, as they lie on the card
//   decode(raw)                             the thread that packs: bytes -> { index, lo, count, position, normal, uv, aMat, color, aPane }
const TYPES = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array, 5131: Uint16Array /* half floats */ }, MB = 1048576;
/** name -> numbers per vertex, array that pack() expects */
export const WANTED = { position: [3, Float32Array], normal: [4, Int16Array], uv: [2, Float32Array], aMat: [2, Uint16Array], color: [4, Uint8Array], aPane: [4, Float32Array] };
const typeOf = a => +Object.keys(TYPES).find(k => a instanceof TYPES[k]) || (a instanceof Uint8ClampedArray ? 5121 : 0);

export function layoutOf(g) {
  const parts = {}; for (const k in WANTED) {
    const a = g.attributes[k]; if (!a) continue; const s = a.isInterleavedBufferAttribute ? a.data : a, own = a.isInterleavedBufferAttribute ? a.offset - (s.first || 0) : 0;
    if (s.isGLBufferAttribute) parts[k] = { buffer: s.buffer, type: s.type, stride: s.itemSize * s.elementSize, at: ((s.first || 0) + own) * s.elementSize }; else if (s.array) { const n = s.array.BYTES_PER_ELEMENT; parts[k] = { array: s.array, type: typeOf(s.array), stride: (s.stride || s.itemSize) * n, at: own * n }; }
  }
  const i = g.index; return { parts, count: g.attributes.position.count, index: i.isGLBufferAttribute ? { buffer: i.buffer, wide: i.elementSize > 2 } : i.array ? { array: i.array, wide: i.array.BYTES_PER_ELEMENT > 2 } : null };
}

/** wg: ctx.wg. most: bytes that are under way at the same time */
export function createReader(wg, { piece = 2 * MB, most = 8 * MB } = {}) {
  const { device } = wg, U = GPUBufferUsage, pool = [], wait = []; let out = 0, timer = 0, dead = false; const stats = { bytes: 0, trips: 0, asked: 0 };
  const staging = n => { const size = Math.max(piece, 2 ** Math.ceil(Math.log2(n))), i = pool.findIndex(b => b.size >= n && b.size <= size * 2); return i >= 0 ? pool.splice(i, 1)[0] : device.createBuffer({ label: 'way back', size, usage: U.MAP_READ | U.COPY_DST }); };
  async function trip() {
    timer = 0; while (wait.length && out < most && !dead) {
      const list = []; let n = 0; while (wait.length && (!list.length || n + wait[0].bytes <= piece)) { const q = wait.shift(); q.from = n; n += q.bytes; list.push(q); } const b = staging(n), e = device.createCommandEncoder({ label: 'way back' });
      try { for (const q of list) { let at = q.from; for (const p of q.parts) { e.copyBufferToBuffer(p.gpu, p.at, b, at, p.size); at += p.size; } } device.queue.submit([e.finish()]); } catch (err) { b.destroy(); for (const q of list) q.no(err); continue; }
      out += n; stats.trips++; stats.bytes += n; b.mapAsync(GPUMapMode.READ, 0, n).then(() => { const all = b.getMappedRange(0, n); for (const q of list) q.ok(new Uint8Array(all, q.from, q.bytes).slice()); b.unmap(); if (dead || b.size > 2 * piece || pool.length > 3) b.destroy(); else pool.push(b); }, err => { for (const q of list) q.no(err); }).finally(() => { out -= n; if (wait.length && !timer) timer = setTimeout(trip); });
    }
  }
  /** parts: [{ gpu, at, size }], at and size multiples of 4 -> Promise of the bytes, one part behind the other */
  const bytes = parts => { stats.asked++; return new Promise((ok, no) => { wait.push({ parts, bytes: parts.reduce((s, p) => s + p.size, 0), ok, no }); timer ||= setTimeout(trip); }); };
  const gpu = b => { const g = wg.buffer(b); if (!g) throw new Error('a buffer is not on the graphics card'); return g; };
  /** a run of the list of corners -> { gpu, at, size, skip } */ const run = (ix, start, count) => { const n = ix.wide ? 4 : 2, from = start * n, at = from & ~3, size = (from + count * n - at + 3) & ~3; return { gpu: gpu(ix.buffer), at, size, skip: from - at }; };
  const self = { stats, bytes,
    /** L: layoutOf(), triangles start .. start + count, range: [first vertex, number] if it is known, else all vertices that the mesh has -> Promise<raw> for decode(). An index array that is still in the page tells the range */
    async vertices(L, start, count, range) {
      const ix = L.index; let index = null, skip = 0; if (ix.array) { index = ix.array.slice(start, start + count); if (!range) { let lo = Infinity, hi = -1; for (const v of index) { if (v < lo) lo = v; if (v > hi) hi = v; } range = [lo, hi - lo + 1]; } }
      const [lo, n] = range || [0, L.count], parts = [], at = {}; let o = 0; if (!index) { const r = run(ix, start, count); parts.push(r); skip = r.skip; o = r.size; }
      const own = {}; for (const k in L.parts) { const p = L.parts[k], first = p.at + lo * p.stride, a = first & ~3, size = (first + n * p.stride - a + 3) & ~3; if (p.array) { const A = p.array, e = A.BYTES_PER_ELEMENT; own[k] = { bytes: new Uint8Array(A.buffer, A.byteOffset + first, Math.min(n * p.stride, A.byteLength - first)).slice(), type: p.type, stride: p.stride, at: 0 }; continue; } parts.push({ gpu: gpu(p.buffer), at: a, size: Math.min(size, gpu(p.buffer).size - a) }); at[k] = { type: p.type, stride: p.stride, at: o + first - a }; o += parts[parts.length - 1].size; }
      const b = parts.length ? await bytes(parts) : new Uint8Array(0), raw = { index, skip, wide: ix.wide, corners: count, lo, count: n, at, own, bytes: b }; raw.transfer = [b.buffer, ...(index ? [index.buffer] : []), ...Object.values(own).map(q => q.bytes.buffer)]; return raw;
    },
    dispose() { dead = true; for (const b of pool.splice(0)) b.destroy(); for (const q of wait.splice(0)) q.no(new Error('no longer wanted')); } };
  return self;
}

const half = h => { const s = h & 32768 ? -1 : 1, e = h >> 10 & 31, m = h & 1023; return s * (e ? 2 ** (e - 15) * (1 + m / 1024) : m * 2 ** -24); };
/** n vertices of an attribute -> a plain array of the wanted kind */
function plain(k, bytes, { type, stride, at }, n) {
  const [size, Want] = WANTED[k], T = TYPES[type], e = T.BYTES_PER_ELEMENT, base = bytes.byteOffset + at; if (T === Want && type !== 5131 && stride === size * e && base % e === 0 && base + n * size * e <= bytes.buffer.byteLength) return new Want(bytes.buffer, base, n * size);
  const src = base % e ? new T(bytes.slice(at).buffer) : new T(bytes.buffer, base, Math.floor((bytes.byteLength - at) / e)), o = new Want(n * size), step = stride / e, have = Math.min(size, step), k8 = k === 'normal' && type === 5120 ? 258 : 1; for (let i = 0, d = 0; i < n; i++, d += size) for (let j = 0; j < have; j++) { const v = src[i * step + j]; o[d + j] = type === 5131 ? half(v) : v * k8; } return o;
}
export function decode(raw) {
  const { bytes, lo, count, at, own } = raw, out = { index: raw.index || (raw.wide ? new Uint32Array(bytes.buffer, bytes.byteOffset + raw.skip, raw.corners) : new Uint16Array(bytes.buffer, bytes.byteOffset + raw.skip, raw.corners)), lo, count }; for (const k in at) out[k] = plain(k, bytes, at[k], count); for (const k in own) out[k] = plain(k, own[k].bytes, own[k], count); return out;
}
