// Connection to worker.js: `call(op, data, transfer)` -> Promise<{ out, ms }>, answered in order. Falls back to a worker made from source text (pages in a
// sandboxed frame may not load worker files) and finally to the main thread.
const FILES = ['./worker.js', '../../assets/rt/rt_wasm.js'].map(f => new URL(f, import.meta.url));

function spawn(url) {
  return new Promise((ok, no) => {
    let w; try { w = new Worker(url, { type: 'module', name: 'rt' }); } catch (e) { return no(e); }
    const t = setTimeout(() => fail(new Error('worker does not answer')), 15000), fail = e => { clearTimeout(t); w.terminate(); no(e); };
    w.onerror = e => fail(new Error(e.message || 'worker failed')); w.onmessage = () => { clearTimeout(t); ok(w); }; w.postMessage({ op: 'hello' });
  });
}
async function spawnFromText() {
  const [src, glue] = await Promise.all(FILES.map(f => fetch(f).then(r => { if (!r.ok) throw new Error(r.status + ' ' + f); return r.text(); }))), blob = s => URL.createObjectURL(new Blob([s], { type: 'text/javascript' }));
  return spawn(blob(src.replace(/(['"])[^'"]*rt_wasm\.js\1/, `'${blob(glue)}'`)));
}

export async function createBuilder(module, { worker = true } = {}) {
  let w = null, mode = 'main'; if (worker) for (const [name, make] of [['worker', () => spawn(FILES[0])], ['blob', spawnFromText]]) try { w = await make(); mode = name; break; } catch { /* next */ }
  const open = new Map(); let seq = 0, ops = null, chain = Promise.resolve();
  if (w) {
    w.onmessage = ({ data: m }) => { const p = open.get(m.id); if (!p) return; open.delete(m.id); if (m.error) p[1](new Error(m.error)); else p[0](m); };
    w.onerror = e => { for (const p of open.values()) p[1](new Error(e.message || 'worker failed')); open.clear(); };
  } else ops = (await import('./worker.js')).OPS;
  const call = (op, data = {}, transfer = []) => w ? new Promise((ok, no) => { open.set(++seq, [ok, no]); w.postMessage({ op, id: seq, ...data }, transfer); })
    : (chain = chain.catch(() => {}).then(async () => { await new Promise(r => setTimeout(r)); const t = performance.now(), out = await ops[op](data); return { out, ms: performance.now() - t }; }));
  await call('init', { module });
  return { call, mode, dispose() { w?.terminate(); } };
}
