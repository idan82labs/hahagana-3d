// Work in slices. A job is a function; when it returns an iterator (generator function), every `yield` is a place where the slice may end.
// Lower `prio` first, then in order of arrival; what belongs to the place somebody looks at (focus) before everything else. While the page is not drawing yet (`hurry()`), slices are long and follow each other directly.
// Afterwards one short slice after each picture, and further ones while the main thread would only wait for a slow graphics card: from 25 pictures a second upwards one of 7 ms, at 10 up to seven. They stay short, so a picture or a click never waits longer than for one of them.
// While the view is moved (`moving()`) it is one slice per picture, however late the pictures are: more work would make the next one even later.
export function createQueue({ budget = 7, rush = 40, hurry = () => false, moving = () => false, track = null, report = (k, e) => console.error(k, e), clock = () => performance.now(), raf = typeof requestAnimationFrame === 'undefined' ? null : f => requestAnimationFrame(f) } = {}) {
  const jobs = [], stats = { jobs: 0, slices: 0, longest: 0, slowest: '' }; let seq = 0, drained = null, rounds = 0, front = [], /* a slice is on its way */ coming = false, /* the next picture will be noticed */ waiting = false, /* start of the last one, 0 = nobody counted */ last = 0, gap = 0, /* ms for this picture: used up, allowed (-1 = still to be worked out) */ spent = 0, room = 0;
  const chan = typeof MessageChannel === 'undefined' ? null : new MessageChannel(); if (chan) { chan.port1.onmessage = () => slice(); chan.port1.unref?.(); }
  const soon = () => { if (coming) return; coming = true; if (chan) chan.port2.postMessage(0); else setTimeout(slice, 0); }, later = ms => { if (coming) return; coming = true; setTimeout(slice, ms); };
  const rank = j => { let r = j.prio; for (const a of j.at) { const k = front.indexOf(a); if (k >= 0) r = Math.min(r, j.prio - 100 * (front.length - k)); } return r; }, order = (a, b) => a.rank - b.rank || a.seq - b.seq;
  function tick(t) { // at the start of a picture
    waiting = false; if (!jobs.length) { last = 0; return; } gap = last ? Math.min(t - last, 2000) : 0; last = t; spent = 0; room = -1; waiting = true; raf(tick); later(0);
  }
  function next() {
    if (hurry()) return soon(); if (!raf || globalThis.document?.hidden) return later(8); if (!waiting) { waiting = true; raf(tick); } if (room > 0 && spent + budget <= room) soon();
  }
  /** at: names of the places a job belongs to (storey, office) */
  function add(run, { prio = 5, name = run.name || '', at = [] } = {}) {
    return new Promise((ok, no) => {
      const j = { run, prio, name, at: [].concat(at), seq: seq++, ok, no, it: null, rank: 0 }; j.rank = rank(j); let i = jobs.length; while (i > 0 && jobs[i - 1].rank > j.rank) i--; jobs.splice(i, 0, j);
      if (!drained) { let end; const p = new Promise(r => { end = r; }); drained = end; if (track) track(`world:work#${rounds++}`, () => p); }
      next();
    });
  }
  function slice() {
    coming = false; const t0 = clock(), fast = hurry(); if (room < 0) room = gap < 40 || moving() ? budget : Math.max(budget, .25 * gap, .6 * (gap - (t0 - last))); /* t0 - last: what the picture itself cost. Above 25 pictures a second only one slice: more could be the very reason why it is not 60 */ const limit = fast ? rush : budget; stats.slices++;
    while (jobs.length) {
      const j = jobs[0], t = clock(); let done = true, value;
      try { if (!j.it) { value = j.run(); if (value && typeof value.next === 'function') { j.it = value; done = false; } } else { const r = j.it.next(); done = !!r.done; value = r.value; } if (done) { jobs.splice(jobs.indexOf(j), 1); j.ok(value); stats.jobs++; } }
      catch (e) { jobs.splice(jobs.indexOf(j), 1); report(`world: ${j.name}`, e); j.no(e); }
      const d = clock() - t; if (d > stats.longest) { stats.longest = d; stats.slowest = j.name; } if (clock() - t0 >= limit) break;
    }
    spent += clock() - t0; if (jobs.length) next(); else { const f = drained; drained = null; f?.(); }
  }
  return {
    add, stats, get busy() { return jobs.length > 0; }, get length() { return jobs.length; }, /** resolves when nothing is waiting any more */ async idle() { while (jobs.length) await add(() => {}, { prio: 1e9 }); },
    /** jobs of these places come before all others, the first name before the second … */ focus(names) { front = names.filter(Boolean); for (const j of jobs) j.rank = rank(j); jobs.sort(order); }, /** for tests */ get names() { return jobs.map(j => j.name); },
  };
}
