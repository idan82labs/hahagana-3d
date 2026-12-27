// Phones: where the models of instancer.js lie on the graphics card. On computers all models of a shading class share one buffer that grows. Here they are gathered in memory first and go over together, as one chunk that is
// exactly as large as they are, before anybody draws from it: a buffer that is written while the graphics card still reads it exists twice for a while (Metal behind WebGL), and one that grows is copied each time.
// A chunk never changes afterwards and goes as a whole when none of its models is used any more. So models that come and go together lie together: `life` is part of what separates the chunks
//   'stay'   building and surroundings     'visit'  the storey that somebody visits     'fine'  finest levels, only while somebody is near
import { fill, give } from './card.js'; import { direct } from '../core/quality.js'; import { PIECE, flow } from '../core/brake.js';

/** vertices of a chunk that goes over at once, and at most: indices have 2 bytes */ const FULL = 44000, MOST = 65535;

/**
 * layout: name -> [type, components, bytes of one, normalized, bytes of all]; convert: name -> function for arrays that get smaller on the way
 * page(kind, two, nv, ni, life) -> { names, size: bytes per index, place(vertex buffer, index buffer, first byte of every attribute), … }, its meshes hang in the scene already; gone(page): takes them out again
 */
export function createStore({ gl, layout, convert, page, gone, clock = () => performance.now() }) {
  const trays = new Map(), stats = { chunks: 0, sent: 0, bytes: 0 };
  /** one merged geometry of a model → its place: { page, start, count }. `page` is null until it lies on the graphics card; done: resolves then */
  function add(kind, two, g, life, free = true) {
    const nv = g.attributes.position.count, ni = g.index.count, key = `${life}|${kind}|${two ? 2 : 1}`; let t = trays.get(key); if (t && t.nv + nv > MOST) { t.full = true; trays.delete(key); full.push(t); t = null; } if (!t) trays.set(key, t = { key, kind, two, life, nv: 0, ni: 0, list: [], since: clock(), last: 0, full: false });
    const r = { page: null, start: 0, count: ni, nv, ni, v: 0, i: 0, data: {}, idx: g.index.array, free, ok: null, done: null }; r.done = new Promise(ok => { r.ok = ok; });
    for (const n of Object.keys(layout)) { const a = g.attributes[n], A = a && (a.data || a).array; if (!A) continue; if (convert[n]) { r.data[n] = convert[n](A); give(A); } else r.data[n] = A; }
    t.list.push(r); t.nv += nv; t.ni += ni; t.last = clock(); return r;
  }
  const full = [], bytesOf = t => t.nv * 30 + t.ni * 2;
  function send(t) {
    const p = page(t.kind, t.two, t.nv, t.ni, t.life), pieces = [], at = {}; let bytes = 0, v = 0, i = 0; p.live = new Set(); const idx = new (p.size > 2 ? Uint32Array : Uint16Array)(t.ni);
    for (const r of t.list) { for (let k = 0; k < r.ni; k++) idx[i + k] = r.idx[k] + v; r.v = v; r.i = i; v += r.nv; i += r.ni; }
    for (const n of p.names) { const stride = layout[n][4]; at[n] = bytes; for (const r of t.list) if (r.data[n]) pieces.push([r.data[n], bytes + r.v * stride]); bytes += t.nv * stride; }
    const b = fill(gl, gl.ARRAY_BUFFER, bytes, pieces), e = fill(gl, gl.ELEMENT_ARRAY_BUFFER, idx.byteLength, [[idx, 0]]); give(idx); p.buffers = [b, e]; p.place(b, e, at); p.nv = t.nv; p.ni = t.ni; stats.chunks++; stats.sent++; stats.bytes += p.bytes = bytes + t.ni * p.size;
    for (const r of t.list) { for (const A of Object.values(r.data)) if (r.free) give(A); if (r.free) give(r.idx); r.data = r.idx = null; r.page = p; r.start = r.i * p.size; p.live.add(r); r.ok(r); } return p.bytes;
  }
  /** phones, while the model is on show: the same in pieces, as many per picture as core/brake.js lets through. Its meshes are only made when all of it is there */
  async function ship(t) {
    const names = Object.keys(layout).filter(n => n !== 'aWind' || t.kind === 'plant' || t.kind.startsWith('leaf:')), at = {}, size = t.nv < 65536 ? 2 : 4; let bytes = 0, v = 0, i = 0; for (const n of names) { at[n] = bytes; bytes += t.nv * layout[n][4]; }
    const pour = async (target, b, o, A) => { for (let k = 0, n = Math.floor(PIECE / A.BYTES_PER_ELEMENT); k < A.length; k += n) { const q = A.length > n ? A.subarray(k, k + n) : A, w = flow.room(q.byteLength); if (w) await w; const vao = gl.getParameter(gl.VERTEX_ARRAY_BINDING); if (vao) gl.bindVertexArray(null); gl.bindBuffer(target, b); gl.bufferSubData(target, o + k * A.BYTES_PER_ELEMENT, q); gl.bindBuffer(target, null); if (vao) gl.bindVertexArray(vao); } };
    const b = fill(gl, gl.ARRAY_BUFFER, bytes, []), e = fill(gl, gl.ELEMENT_ARRAY_BUFFER, t.ni * size, []);
    for (const r of t.list) { const idx = new (size > 2 ? Uint32Array : Uint16Array)(r.ni); for (let k = 0; k < r.ni; k++) idx[k] = r.idx[k] + v; r.v = v; r.i = i; v += r.nv; i += r.ni; for (const n of names) if (r.data[n]) await pour(gl.ARRAY_BUFFER, b, at[n] + r.v * layout[n][4], r.data[n]); await pour(gl.ELEMENT_ARRAY_BUFFER, e, r.i * size, idx); give(idx); if (r.free) { for (const A of Object.values(r.data)) give(A); give(r.idx); } r.data = r.idx = null; }
    const p = page(t.kind, t.two, t.nv, t.ni, t.life); p.live = new Set(t.list); p.buffers = [b, e]; p.place(b, e, at); p.nv = t.nv; p.ni = t.ni; stats.chunks++; stats.sent++; stats.bytes += p.bytes = bytes + t.ni * size; for (const r of t.list) { r.page = p; r.start = r.i * size; r.ok(r); }
  }
  const go = t => { if (!direct || flow.left === Infinity) return send(t); ship(t).catch(e => console.warn('models', e)); return bytesOf(t); };
  return {
    add, stats, get waiting() { return trays.size + full.length; },
    /** sends what is full, what has waited long enough, and everything when nothing else is on its way (`idle`). most: bytes in this frame. Returns the bytes */
    pump(most, idle = false, patience = 900) {
      let sent = 0; const now = clock(); while (full.length && sent < most) sent += go(full.shift());
      for (const t of [...trays.values()].sort((a, b) => b.nv - a.nv)) if (idle && now - t.last > 30 || t.nv >= FULL || now - t.since > patience) { if (sent && sent + bytesOf(t) > most) continue; trays.delete(t.key); sent += go(t); if (sent >= most) break; }
      return sent;
    },
    /** a model is not used any more */
    drop(r) { const p = r.page; if (!p?.live.delete(r) || p.live.size) return; gone(p); for (const b of p.buffers) gl.deleteBuffer(b); p.buffers = null; stats.chunks--; stats.bytes -= p.bytes; },
  };
}
