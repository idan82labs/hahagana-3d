// Work on a thread of its own: call(op, data, transfer) -> Promise<{ out, ms }>, answered in order. Falls back to a worker made from source text (pages in a sandboxed frame may not
// load worker files) and finally to this thread. The worker file exports OPS, its functions by name. Users: native.js, src/rt/builder.js
function spawn(url, name) {
  return new Promise((ok, no) => {
    let w; try { w = new Worker(url, { type: 'module', name }); } catch (e) { return no(e); }
    let left = 8, t = setTimeout(function tick() { if (--left) t = setTimeout(tick, 2000); else fail(new Error('worker does not answer')); }, 2000); const fail = e => { clearTimeout(t); w.terminate(); no(e); }; // steps: a page that was held up is not to take an answer that waits for a missing one
    w.onerror = e => fail(new Error(e.message || 'worker failed')); w.onmessage = () => { clearTimeout(t); ok(w); }; w.postMessage({ op: 'hello' });
  });
}
async function fromText(url, parts, name) {
  const text = f => fetch(f).then(r => { if (!r.ok) throw new Error(r.status + ' ' + f); return r.text(); }), blob = s => URL.createObjectURL(new Blob([s], { type: 'text/javascript' })), [main, ...rest] = await Promise.all([url, ...parts].map(text));
  return spawn(blob(rest.reduce((s, p, i) => s.replace(new RegExp(`(['"])[^'"]*/${parts[i].pathname.split('/').pop().replace('.', '\\.')}\\1`), `'${blob(p)}'`), main)), name);
}
/** url: the worker file, parts: files that it imports, both as `new URL('./x.js', import.meta.url)` (tools/release.mjs looks for these); here: () => import() of the worker file; only: 'worker' | 'blob' | 'main', for checks */
export async function link({ url, parts = [], here, name, only }) {
  let w = null, mode = 'main'; if (typeof Worker !== 'undefined') for (const [kind, make] of [['worker', () => spawn(url, name)], ['blob', () => fromText(url, parts, name)]]) if (!only || only === kind) try { w = await make(); mode = kind; break; } catch { /* next */ }
  const open = new Map(); let seq = 0, ops = null, chain = Promise.resolve();
  if (w) {
    w.onmessage = ({ data: m }) => { const p = open.get(m.id); if (!p) return; open.delete(m.id); if (m.error) p[1](new Error(m.error)); else p[0](m); };
    w.onerror = e => { for (const p of open.values()) p[1](new Error(e.message || 'worker failed')); open.clear(); };
  } else ops = (await here()).OPS;
  const call = (op, data = {}, transfer = []) => w ? new Promise((ok, no) => { open.set(++seq, [ok, no]); w.postMessage({ op, id: seq, ...data }, transfer); })
    : (chain = chain.catch(() => {}).then(async () => { await new Promise(r => setTimeout(r)); const t = performance.now(), out = await ops[op](data); return { out, ms: performance.now() - t }; }));
  return { call, mode, dispose() { w?.terminate(); } };
}
