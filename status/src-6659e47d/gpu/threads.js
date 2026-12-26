// Threads of the path tracer. thread(name) -> { call(op, data, transfer) -> Promise, on(message) for everything that comes unasked, dispose() }
const FILES = { gpu: new URL('./worker.js', import.meta.url), build: new URL('./builder.js', import.meta.url) }; // written out: tools/release.mjs follows these
function spawn(url, name) {
  return new Promise((ok, no) => {
    let w; try { w = new Worker(url, { type: 'module', name: 'pt-' + name }); } catch (e) { return no(e); }
    const t = setTimeout(() => fail(new Error('thread does not answer')), 30000), fail = e => { clearTimeout(t); w.terminate(); no(e); };
    w.onerror = e => fail(new Error(e.message || 'thread failed')); w.onmessage = () => { clearTimeout(t); ok(w); }; w.postMessage({ op: 'hello' });
  });
}
export async function thread(name, on = () => {}) {
  let w; try { w = await spawn(FILES[name], name); } catch { w = await spawn(URL.createObjectURL(new Blob([`import ${JSON.stringify(FILES[name].href)};`], { type: 'text/javascript' })), name); } // some pages may not start threads from files, but load modules
  const open = new Map(); let seq = 0; const end = e => { self.dead = true; w.terminate(); for (const p of open.values()) p[1](e); open.clear(); };
  const self = { dead: false, call: (op, data = {}, transfer = []) => new Promise((ok, no) => { if (self.dead) return no(new Error('thread is gone')); open.set(++seq, [ok, no]); w.postMessage({ op, id: seq, ...data }, transfer); }), post(op, data = {}) { if (!self.dead) w.postMessage({ op, ...data }); }, dispose() { end(new Error('thread is gone')); } };
  w.onmessage = ({ data: m }) => { const p = open.get(m.id); if (!p) { on(m); return; } open.delete(m.id); if (m.error) p[1](new Error(m.error)); else p[0](m.out); }; w.onerror = e => { end(new Error(e.message || 'thread failed')); on({ op: 'broken', reason: e.message }); }; return self;
}
/** other side: answers with what OPS[op] returns; out.transfer lists what may change hands */
export function serve(OPS) {
  self.onmessage = async ({ data: { op, id, ...m } }) => { try { const out = await OPS[op]?.(m), give = out?.transfer || []; if (out?.transfer) delete out.transfer; if (id !== undefined || op === 'hello') self.postMessage({ id, out }, give); } catch (e) { if (id !== undefined) self.postMessage({ id, error: String(e?.stack || e) }); else self.postMessage({ op: 'broken', reason: String(e?.stack || e) }); } };
}
