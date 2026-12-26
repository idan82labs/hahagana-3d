// Threads of the path tracer. thread(file, name, on, answers) -> { call(op, data, transfer) -> Promise, post(op, data), dispose() }; on(message): everything that comes unasked; answers[op](data) -> what the thread gets when it asks the page (may be a promise)
function spawn(url, name) {
  return new Promise((ok, no) => {
    let w; try { w = new Worker(url, { type: 'module', name: 'pt-' + name }); } catch (e) { return no(e); }
    const t = setTimeout(() => fail(new Error('thread does not answer')), 30000), fail = e => { clearTimeout(t); w.terminate(); no(e); };
    w.onerror = e => fail(new Error(e.message || 'thread failed')); w.onmessage = () => { clearTimeout(t); ok(w); }; w.postMessage({ op: 'hello' });
  });
}
/** what changes hands with a message: out.transfer lists it */
const parting = out => { const give = out?.transfer || []; if (out?.transfer) delete out.transfer; return give; };
/** file: URL of the thread's own module, written out with import.meta.url where this is called, because tools/release.mjs follows that */
export async function thread(file, name, on = () => {}, answers = {}) {
  let w; try { w = await spawn(file, name); } catch { w = await spawn(URL.createObjectURL(new Blob([`import ${JSON.stringify(file.href)};`], { type: 'text/javascript' })), name); } // some pages may not start threads from files, but load modules
  const open = new Map(); let seq = 0; const end = e => { self.dead = true; w.terminate(); for (const p of open.values()) p[1](e); open.clear(); };
  const self = { dead: false, call: (op, data = {}, transfer = []) => new Promise((ok, no) => { if (self.dead) return no(new Error('thread is gone')); open.set(++seq, [ok, no]); w.postMessage({ op, id: seq, ...data }, transfer); }), post(op, data = {}) { if (!self.dead) w.postMessage({ op, ...data }); }, dispose() { end(new Error('thread is gone')); } };
  const reply = async ({ ask, op, ...m }) => { let out, error; try { out = await answers[op](m); } catch (e) { error = String(e?.message || e); } if (!self.dead) w.postMessage({ answer: ask, out, error }, error ? [] : parting(out)); };
  w.onmessage = ({ data: m }) => { if (m.ask) { reply(m); return; } const p = open.get(m.id); if (!p) { on(m); return; } open.delete(m.id); if (m.error) p[1](new Error(m.error)); else p[0](m.out); }; w.onerror = e => { end(new Error(e.message || 'thread failed')); on({ op: 'broken', reason: e.message }); }; return self;
}
/** other side: a question to the page */
const asked = new Map(); let questions = 0; export const ask = (op, data = {}, transfer = []) => new Promise((ok, no) => { asked.set(++questions, [ok, no]); self.postMessage({ ask: questions, op, ...data }, transfer); });
/** other side: answers with what OPS[op] returns */
export function serve(OPS) {
  self.onmessage = async ({ data: { op, id, answer, ...m } }) => {
    if (answer) { const p = asked.get(answer); asked.delete(answer); if (m.error) p[1](new Error(m.error)); else p[0](m.out); return; }
    try { const out = await OPS[op]?.(m), give = parting(out); if (id !== undefined || op === 'hello') self.postMessage({ id, out }, give); } catch (e) { if (id !== undefined) self.postMessage({ id, error: String(e?.stack || e) }); else self.postMessage({ op: 'broken', reason: String(e?.stack || e) }); }
  };
}
