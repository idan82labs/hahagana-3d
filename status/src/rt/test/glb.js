// Smallest possible GLB reader for the checks (no loader, no renderer, runs in node too): list of { name, extras, material, position, index, uv, color } in the frame of the file
const N = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 }, C = { 5120: [Int8Array, 127], 5121: [Uint8Array, 255], 5122: [Int16Array, 32767], 5123: [Uint16Array, 65535], 5125: [Uint32Array, 1], 5126: [Float32Array, 1] };
const mul = (a, b) => { const o = new Float64Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
const local = n => { if (n.matrix) return n.matrix; const [x, y, z, w] = n.rotation || [0, 0, 0, 1], s = n.scale || [1, 1, 1], t = n.translation || [0, 0, 0];
  return [(1 - 2 * (y * y + z * z)) * s[0], 2 * (x * y + z * w) * s[0], 2 * (x * z - y * w) * s[0], 0, 2 * (x * y - z * w) * s[1], (1 - 2 * (x * x + z * z)) * s[1], 2 * (y * z + x * w) * s[1], 0, 2 * (x * z + y * w) * s[2], 2 * (y * z - x * w) * s[2], (1 - 2 * (x * x + y * y)) * s[2], 0, t[0], t[1], t[2], 1]; };
export function parseGlb(buf) {
  const dv = new DataView(buf), n = dv.getUint32(12, true), j = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, n))), bin = 28 + n, out = [];
  const read = id => { const a = j.accessors[id], v = j.bufferViews[a.bufferView], [T, max] = C[a.componentType], k = N[a.type], step = (v.byteStride || k * T.BYTES_PER_ELEMENT) / T.BYTES_PER_ELEMENT, at = bin + (v.byteOffset || 0) + (a.byteOffset || 0), src = new T(buf.slice(at, at + ((a.count - 1) * step + k) * T.BYTES_PER_ELEMENT)); if (T === Uint32Array || T === Uint16Array && k === 1) return Uint32Array.from(src);
    const f = new Float32Array(a.count * k); for (let i = 0; i < a.count; i++) for (let c = 0; c < k; c++) f[i * k + c] = src[i * step + c] / (a.normalized ? max : 1); return f; };
  const walk = (i, m) => { const nd = j.nodes[i], w = mul(m, local(nd)); if (nd.mesh !== undefined) for (const p of j.meshes[nd.mesh].primitives) {
      const pos = read(p.attributes.POSITION), q = new Float32Array(pos.length), c = p.attributes.COLOR_0 !== undefined && read(p.attributes.COLOR_0), k = pos.length / 3; for (let v = 0; v < pos.length; v += 3) for (let r = 0; r < 3; r++) q[v + r] = w[r] * pos[v] + w[4 + r] * pos[v + 1] + w[8 + r] * pos[v + 2] + w[12 + r];
      out.push({ name: nd.name || '', extras: nd.extras || {}, material: j.materials?.[p.material]?.name || 'default', position: q, index: p.indices !== undefined ? read(p.indices) : Uint32Array.from({ length: k }, (_, i) => i), uv: p.attributes.TEXCOORD_0 !== undefined ? read(p.attributes.TEXCOORD_0) : null, color: c ? Uint8Array.from({ length: k * 4 }, (_, i) => Math.round(255 * (c.length === k * 4 ? c[i] : i % 4 === 3 ? 1 : c[(i >> 2) * 3 + i % 4]))) : null }); }
    for (const c of nd.children || []) walk(c, w); };
  for (const r of j.scenes[j.scene || 0].nodes) walk(r, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]); return out;
}
