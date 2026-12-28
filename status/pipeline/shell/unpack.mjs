// Packed models (tools/pack.mjs) back to plain buffers: float positions, normals and texture coordinates, 8-bit colours. stdin: [[from, to], …]; used by plain.py
import fs from 'node:fs'; import path from 'node:path'; import { MeshoptDecoder as D } from '../../../vendor/three/examples/jsm/libs/meshopt_decoder.module.js';
await D.ready; const X = 'KHR_meshopt_compression', CT = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array }, NC = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
for (const [from, to] of JSON.parse(fs.readFileSync(0, 'utf8'))) {
  const src = fs.readFileSync(from), jl = src.readUInt32LE(12), j = JSON.parse(src.subarray(20, 20 + jl)), bin = src.subarray(28 + jl, 28 + jl + src.readUInt32LE(20 + jl)), views = [], parts = []; let len = 0;
  const put = (b, target) => { views.push({ buffer: 0, byteOffset: len, byteLength: b.length, ...(target && { target }) }); parts.push(b, Buffer.alloc(-b.length & 3)); len += (b.length + 3) & ~3; return views.length - 1; };
  const raw = v => { const x = v.extensions?.[X]; if (!x) return [Buffer.from(bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength)), v.byteStride]; const b = new Uint8Array(x.count * x.byteStride); D.decodeGltfBuffer(b, x.count, x.byteStride, bin.subarray(x.byteOffset || 0, (x.byteOffset || 0) + x.byteLength), x.mode, x.filter || 'NONE'); return [Buffer.from(b.buffer), x.byteStride]; };
  const normals = new Set((j.meshes || []).flatMap(m => m.primitives.map(p => p.attributes.NORMAL))), old = j.bufferViews;
  j.accessors = j.accessors.map((a, i) => {
    const v = old[a.bufferView], [b, st] = raw(v), T = CT[a.componentType], n = NC[a.type], s = (a.type === 'SCALAR' && v.extensions?.[X]?.mode !== 'ATTRIBUTES' ? 0 : st) || n * T.BYTES_PER_ELEMENT, at = a.byteOffset || 0, o = new (normals.has(i) ? Float32Array : T)(a.count * n), w = new DataView(b.buffer, b.byteOffset, b.byteLength), g = { 5120: 'getInt8', 5121: 'getUint8', 5122: 'getInt16', 5123: 'getUint16', 5125: 'getUint32', 5126: 'getFloat32' }[a.componentType];
    for (let k = 0; k < a.count; k++) for (let c = 0; c < n; c++) o[k * n + c] = w[g](at + k * s + c * T.BYTES_PER_ELEMENT, true);
    const q = { ...a }; delete q.byteOffset;
    if (normals.has(i) && a.componentType !== 5126) { const d = a.componentType === 5122 ? 32767 : 127; for (let k = 0; k < a.count; k++) { const l = Math.hypot(o[k * n], o[k * n + 1], o[k * n + 2]) || d; for (let c = 0; c < n; c++) o[k * n + c] /= l; } q.componentType = 5126; delete q.normalized; }
    q.bufferView = put(Buffer.from(o.buffer, o.byteOffset, o.byteLength), v.target); return q;
  });
  for (const im of j.images || []) if (im.bufferView !== undefined) im.bufferView = put(raw(old[im.bufferView])[0]);
  j.bufferViews = views; j.buffers = [{ byteLength: len }]; for (const k of ['extensionsUsed', 'extensionsRequired']) if (j[k]) { j[k] = j[k].filter(e => e !== X && e !== 'KHR_mesh_quantization'); if (!j[k].length) delete j[k]; }
  let t = Buffer.from(JSON.stringify(j)); t = Buffer.concat([t, Buffer.alloc(-t.length & 3, 32)]); const h = Buffer.alloc(20), c = Buffer.alloc(8), body = Buffer.concat(parts);
  h.writeUInt32LE(0x46546c67, 0); h.writeUInt32LE(2, 4); h.writeUInt32LE(28 + t.length + body.length, 8); h.writeUInt32LE(t.length, 12); h.writeUInt32LE(0x4e4f534a, 16); c.writeUInt32LE(body.length, 0); c.writeUInt32LE(0x004e4942, 4);
  fs.mkdirSync(path.dirname(to), { recursive: true }); const tmp = `${to}.${process.pid}.tmp`; fs.writeFileSync(tmp, Buffer.concat([h, t, c, body])); fs.renameSync(tmp, to);
}
