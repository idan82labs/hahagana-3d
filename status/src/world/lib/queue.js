// Work in slices. A job is a function; when it returns an iterator (generator function), every `yield` is a place where the slice may end.
// Lower `prio` first, then in order of arrival. While the page is not drawing yet (`hurry()`), slices are long and follow each other directly; afterwards one short slice per frame.
export function createQueue({ budget = 7, rush = 40, hurry = () => false, track = null, report = (k, e) => console.error(k, e), clock = () => performance.now() } = {}) {
  const jobs = [], stats = { jobs: 0, slices: 0, longest: 0, slowest: '' }; let seq = 0, armed = false, drained = null, rounds = 0;
  const chan = typeof MessageChannel === 'undefined' ? null : new MessageChannel(); if (chan) { chan.port1.onmessage = () => slice(); chan.port1.unref?.(); }
  const soon = () => (chan ? chan.port2.postMessage(0) : setTimeout(slice, 0)), later = () => { if (hurry() || typeof requestAnimationFrame === 'undefined' || document.hidden) return hurry() ? soon() : setTimeout(slice, 8); requestAnimationFrame(() => setTimeout(slice, 0)); };
  function add(run, { prio = 5, name = run.name || '' } = {}) {
    return new Promise((ok, no) => {
      const j = { run, prio, name, seq: seq++, ok, no, it: null }; let i = jobs.length; while (i > 0 && (jobs[i - 1].prio > prio)) i--; jobs.splice(i, 0, j);
      if (!drained) { let end; const p = new Promise(r => { end = r; }); drained = end; if (track) track(`world:work#${rounds++}`, () => p); }
      if (!armed) { armed = true; later(); }
    });
  }
  function slice() {
    const t0 = clock(), limit = hurry() ? rush : budget; stats.slices++;
    while (jobs.length) {
      const j = jobs[0], t = clock(); let done = true, value;
      try { if (!j.it) { value = j.run(); if (value && typeof value.next === 'function') { j.it = value; done = false; } } else { const r = j.it.next(); done = !!r.done; value = r.value; } if (done) { jobs.splice(jobs.indexOf(j), 1); j.ok(value); stats.jobs++; } }
      catch (e) { jobs.splice(jobs.indexOf(j), 1); report(`world: ${j.name}`, e); j.no(e); }
      const d = clock() - t; if (d > stats.longest) { stats.longest = d; stats.slowest = j.name; } if (clock() - t0 >= limit) break;
    }
    if (jobs.length) later(); else { armed = false; const f = drained; drained = null; f?.(); }
  }
  return { add, stats, get busy() { return jobs.length > 0; }, get length() { return jobs.length; }, /** resolves when nothing is waiting any more */ async idle() { while (jobs.length) await add(() => {}, { prio: 1e9 }); } };
}
