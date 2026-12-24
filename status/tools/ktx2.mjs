// KTX2 files without decoding them: cut(file, from, to) keeps the mip levels from .. to - 1, block for block the same. For ETC1S (BasisLZ, scheme 1) and UASTC / plain blocks (none, zstd).
// usage: node tools/ktx2.mjs --test FILE.ktx2 …     cuts every file in two and compares all levels with the original
import fs from 'node:fs'; import { fileURLToPath } from 'node:url';
const ID = Buffer.from([0xAB, 0x4B, 0x54, 0x58, 0x20, 0x32, 0x30, 0xBB, 0x0D, 0x0A, 0x1A, 0x0A]);
export function read(b) {
  if (!b.subarray(0, 12).equals(ID)) throw new Error('not a KTX2 file'); const u = i => b.readUInt32LE(i), U = i => Number(b.readBigUInt64LE(i)), n = Math.max(1, u(40));
  return { format: u(12), typeSize: u(16), width: u(20), height: u(24), depth: u(28), layers: u(32), faces: u(36), levels: n, scheme: u(44), dfd: b.subarray(u(48), u(48) + u(52)), kvd: b.subarray(u(56), u(56) + u(60)), sgd: b.subarray(U(64), U(64) + U(72)), level: Array.from({ length: n }, (_, i) => ({ data: b.subarray(U(80 + 24 * i), U(80 + 24 * i) + U(88 + 24 * i)), raw: U(96 + 24 * i) })) };
}
/** Buffer with the levels from .. to - 1 of a file */
export function cut(b, from, to = Infinity) {
  const k = read(b), L = k.level.slice(from, to), n = L.length, px = v => Math.max(1, v >> from); if (!n) throw new Error('no level left'); let sgd = k.sgd;
  if (k.scheme === 1) { // header (20 bytes), one description of 20 bytes per image from the largest level down, then the code books, which all levels share
    const per = Math.max(1, k.layers) * k.faces * Math.max(1, k.depth), D = 20, S = 20; if (k.depth) throw new Error('volumes are not supported'); sgd = Buffer.concat([k.sgd.subarray(0, S), k.sgd.subarray(S + from * per * D, S + (from + n) * per * D), k.sgd.subarray(S + k.levels * per * D)]);
  }
  const pad = (at, a) => (a - at % a) % a, head = Buffer.alloc(80 + 24 * n); ID.copy(head); [k.format, k.typeSize, px(k.width), k.height ? px(k.height) : 0, k.depth, k.layers, k.faces, n, k.scheme].forEach((v, i) => head.writeUInt32LE(v, 12 + 4 * i));
  const out = [head]; let at = head.length; const put = (d, a = 4) => { const p = pad(at, a); if (p) { out.push(Buffer.alloc(p)); at += p; } const o = at; out.push(d); at += d.length; return o; };
  head.writeUInt32LE(put(k.dfd), 48); head.writeUInt32LE(k.dfd.length, 52); if (k.kvd.length) { head.writeUInt32LE(put(k.kvd), 56); head.writeUInt32LE(k.kvd.length, 60); } if (sgd.length) { head.writeBigUInt64LE(BigInt(put(sgd, 8)), 64); head.writeBigUInt64LE(BigInt(sgd.length), 72); }
  for (let i = n - 1; i >= 0; i--) { const o = put(L[i].data, k.scheme ? 1 : 16); head.writeBigUInt64LE(BigInt(o), 80 + 24 * i); head.writeBigUInt64LE(BigInt(L[i].data.length), 88 + 24 * i); head.writeBigUInt64LE(BigInt(L[i].raw), 96 + 24 * i); } // small levels first
  return Buffer.concat(out);
}
if (process.argv[1] === fileURLToPath(import.meta.url) && process.argv[2] === '--test') {
  let bad = 0; for (const f of process.argv.slice(3)) { const b = fs.readFileSync(f), k = read(b), a = read(cut(b, 1)), h = read(cut(b, 0, 1)); const same = k.levels === a.levels + 1 && h.levels === 1 && a.width === k.width >> 1 && h.width === k.width && h.level[0].data.equals(k.level[0].data) && a.level.every((l, i) => l.data.equals(k.level[i + 1].data) && l.raw === k.level[i + 1].raw); bad += !same; console.log(same ? 'ok  ' : 'BAD ', f, b.length, '->', cut(b, 1).length, '+', cut(b, 0, 1).length); }
  process.exit(bad ? 1 : 0);
}
