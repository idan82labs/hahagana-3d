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
/** gives the memory of a buffer back now instead of at some later clean-up: phones close a page for what it holds, used or not. Nobody may read it afterwards */
export const free = b => { try { b?.transfer?.(0); } catch { /* handed over already */ } };
export const inflate = b => new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer();

// At most SLOTS packs are on the line at once, the most important first; BULK (distant view, fine textures) never takes more than half of them, so that something urgent does not wait behind them.
// Phones: what nobody has asked for yet (ahead) also waits until there is ROOM for it next to the packs that are here or on their way (`held` bytes).
const BULK = 4, line = []; let SLOTS = 6, ROOM = Infinity, SMALL = false, busy = 0, bulk = 0, held = 0, near = null;
function next() {
  for (let k; busy < SLOTS && (k = line.reduce((m, j, i) => (j.prio >= BULK && bulk >= SLOTS / 2 || !j.pack.wanted && held + j.bytes > ROOM ? m : m < 0 || j.prio < line[m].prio ? i : m), -1)) >= 0;) {
    const [j] = line.splice(k, 1), big = j.prio >= BULK; busy++; bulk += big; held += j.bytes; j.pack.held = j.bytes; j.run().finally(() => { busy--; bulk -= big; next(); });
  }
}
/** f(bytes, prio): hears of every piece that arrives (negative: a broken download starts again) */ let told = null; export const onBytes = f => { told = f; };
const queued = (url, prio, run, bytes, pack) => new Promise((ok, no) => { line.push({ url, prio: near?.test(url) ? Math.min(prio, 1) : prio, bytes, pack, run: () => run().then(ok, no) }); next(); });
/** the visitor goes somewhere: packs whose name fits the pattern come before everything that is still waiting */
export function focus(pattern) { near = pattern ? new RegExp(pattern) : null; for (const j of line) if (near?.test(j.url)) j.prio = Math.min(j.prio, 1); }
/** six attempts within twelve seconds: phones lose their connection for moments */ async function load(url, prio, bytes, tries = 6) {
  for (let i = 1; ; i++) {
    let n = 0; const heard = k => { n += k; told?.(k, prio); };
    try {
      const r = await fetch(url), parts = []; if (!r.ok) throw Object.assign(new Error(`${r.status} ${url.replace(/.*\//, '')}`), { status: r.status });
      if (!r.body?.getReader) { const b = new Uint8Array(await r.arrayBuffer()); heard(b.length); return b; }
      if (SMALL && bytes) return await exact(r.body.getReader(), bytes, heard);
      for (const R = r.body.getReader(); ;) { const { done, value } = await R.read(); if (done) break; parts.push(value); heard(value.length); }
      const out = new Uint8Array(n); let o = 0; for (const p of parts) { out.set(p, o); o += p.length; } for (const p of parts) free(p.buffer); return out;
    } catch (e) { heard(-n); if (i >= tries || e.status === 404) throw e; await new Promise(f => setTimeout(f, 200 * 2 ** i)); }
  }
}
/** phones: every piece goes to its place at once, so that a pack is never there twice */
async function exact(R, bytes, heard) {
  let out = new Uint8Array(bytes), n = 0; for (;;) { const { done, value } = await R.read(); if (done) break; if (n + value.length > out.length) { const more = new Uint8Array(Math.max(n + value.length, out.length * 1.5 | 0)); more.set(out.subarray(0, n)); free(out.buffer); out = more; } out.set(value, n); n += value.length; heard(value.length); free(value.buffer); }
  if (n === out.length) return out; const b = out.slice(0, n); free(out.buffer); return b;
}
// A pack stays in memory until every file in it was read, so that nothing is downloaded twice; of the others the ones used last, up to KEEP bytes (more on computers with much memory).
const packs = new Map(); let KEEP = globalThis.navigator?.deviceMemory >= 8 ? 1.2e8 : 4e7;
/** phones: fewer packs at the same time, and less of them kept */
export function lean() { SLOTS = 2; ROOM = 1.2e7; KEEP = 2e7; SMALL = true; }
const gone = k => { held -= k.held; k.held = 0; if (SMALL) next(); }; // its place is free
function tidy() { let n = 0; for (const [url, k] of [...packs].reverse()) if (k.size && (n += k.size) > KEEP) { packs.delete(url); gone(k); setTimeout(() => k.data.then(b => free(b.buffer))); } } // whoever has just asked for it has read it by then
function pack(url, count, prio, bytes = 0, wanted = true) {
  let k = packs.get(url); if (k) { if (wanted && !k.wanted) { k.wanted = true; next(); } return k; } const drop = () => { if (packs.get(url) === k) packs.delete(url); gone(k); };
  k = { left: count, size: 0, held: 0, wanted, drop, data: null }; packs.set(url, k); k.data = queued(url, prio, () => load(url, prio, bytes), bytes, k); k.data.then(b => { k.size = b.length; tidy(); }, drop); return k;
}
/** nothing is asked for any more: whatever is still kept goes (a pack that is wanted again comes from the browser's own store of files). url: only this pack */
export function rest(url = null) { for (const [u, k] of [...packs]) if (k.size && (!url || u === url)) { packs.delete(u); gone(k); k.data.then(b => free(b.buffer)); } }
/** packs that will be needed for certain are asked for before anybody reads them. list: [{ url, count, prio, bytes }] */
export function ahead(list) { for (const { url, count, prio, bytes } of list) pack(url, count, prio, bytes, false); }
/** one file out of a pack. q: { url of the pack, count: files in it, prio: 0 first … 4 last, bytes: its size, at, len: where the record's value stands, kind } → ArrayBuffer */
export async function read({ url, count, prio = 3, bytes, at, len, kind }) {
  const k = pack(url, count, prio, bytes); packs.delete(url); packs.set(url, k); const b = await k.data; if (--k.left <= 0) k.drop(); const t = b.subarray(at, at + len); // used last = last in the map
  const raw = kind === PLAIN ? t.slice() : base64(t, SMALL /* no text as large as the file */); if (k.left <= 0) free(b.buffer); if (kind !== DEFLATED) return raw.buffer; const out = await inflate(raw); free(raw.buffer); return out;
}

if (typeof document === 'undefined' && typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  const got = [0, 0, 0, 0, 0]; let due = 0; onBytes((n, prio) => { got[Math.round(prio)] += n; due ||= setTimeout(() => { due = 0; self.postMessage({ got }); }, 100); }); // the page hears of it ten times a second
  self.onmessage = async ({ data: q }) => { if ('focus' in q) return focus(q.focus); if (q.ahead) return ahead(q.ahead); if (q.rest) return rest(q.rest === 1 ? null : q.rest); if (!q.url) { if (q.lean) lean(); return self.postMessage({ id: q.id }); } try { const b = await read(q); self.postMessage({ id: q.id, b }, [b]); } catch (e) { self.postMessage({ id: q.id, error: String(e?.message || e), status: e?.status }); } };
}
