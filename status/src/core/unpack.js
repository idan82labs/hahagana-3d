// Reads the data packs of a release (tools/release.mjs): plain JSON files, one record per line, binary files inside as base64, deflated where that helps.
// Runs as a worker, so that the picture never waits for it. Where workers are refused the page calls read() itself.
const CODE = new Uint8Array(256); for (let i = 0; i < 64; i++) CODE['ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'.charCodeAt(i)] = i;
/** how a record is stored */ export const PLAIN = 0, BASE64 = 1, DEFLATED = 2;

/** base64 text, given as bytes, to bytes. own: do not use the browser's decoder (test) */
export function base64(t, own = false) {
  if (!own && Uint8Array.fromBase64) return Uint8Array.fromBase64(new TextDecoder('latin1').decode(t));
  let n = t.length, i = 0, o = 0; while (n && t[n - 1] === 61) n--; const out = new Uint8Array(Math.floor(n * 3 / 4)), full = n & ~3;
  for (; i < full; i += 4, o += 3) { const v = CODE[t[i]] << 18 | CODE[t[i + 1]] << 12 | CODE[t[i + 2]] << 6 | CODE[t[i + 3]]; out[o] = v >> 16; out[o + 1] = v >> 8; out[o + 2] = v; }
  if (n - i > 1) { const v = CODE[t[i]] << 18 | CODE[t[i + 1]] << 12 | (n - i > 2 ? CODE[t[i + 2]] << 6 : 0); out[o] = v >> 16; if (n - i > 2) out[o + 1] = v >> 8; }
  return out;
}
export const inflate = b => new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer();

// At most SLOTS packs are on the line at once, the most important first; BULK (distant view, fine textures) never takes more than half of them, so that something urgent does not wait behind them.
const SLOTS = 6, BULK = 4, line = []; let busy = 0, bulk = 0;
function next() {
  for (let k; busy < SLOTS && (k = line.reduce((m, j, i) => (j.prio >= BULK && bulk >= SLOTS / 2 ? m : m < 0 || j.prio < line[m].prio ? i : m), -1)) >= 0;) {
    const [j] = line.splice(k, 1), big = j.prio >= BULK; busy++; bulk += big; j.run().finally(() => { busy--; bulk -= big; next(); });
  }
}
const queued = (prio, run) => new Promise((ok, no) => { line.push({ prio, run: () => run().then(ok, no) }); next(); });
async function load(url, tries = 3) {
  for (let i = 1; ; i++) {
    try { const r = await fetch(url); if (!r.ok) throw Object.assign(new Error(`${r.status} ${url.replace(/.*\//, '')}`), { status: r.status }); return new Uint8Array(await r.arrayBuffer()); }
    catch (e) { if (i >= tries || e.status === 404) throw e; await new Promise(f => setTimeout(f, 400 * i)); }
  }
}
const packs = new Map();
/** one file out of a pack. q: { url of the pack, count: files in it, prio: 0 first … 4 last, at, len: where the record's value stands, kind } → ArrayBuffer */
export async function read({ url, count, prio = 3, at, len, kind }) {
  let k = packs.get(url); const drop = () => { if (packs.get(url) === k) packs.delete(url); };
  if (!k) { packs.set(url, k = { left: count, data: queued(prio, () => load(url)) }); k.data.then(() => setTimeout(drop, 30000), drop); }
  const b = await k.data; if (--k.left <= 0) drop(); const t = b.subarray(at, at + len); // every file read once, or 30 s later: let the pack go
  if (kind === PLAIN) return t.slice().buffer; const raw = base64(t); return kind === DEFLATED ? inflate(raw) : raw.buffer;
}

if (typeof document === 'undefined' && typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope)
  self.onmessage = async ({ data: q }) => { if (!q.url) return self.postMessage({ id: q.id }); try { const b = await read(q); self.postMessage({ id: q.id, b }, [b]); } catch (e) { self.postMessage({ id: q.id, error: String(e?.message || e), status: e?.status }); } };
