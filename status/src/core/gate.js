// Phones: what is under way is limited in bytes, not in files. A model leaves its pack only when there is room for everything it needs on the way (the file, its arrays, the merged ones); the room is free again as soon
// as its data is on the graphics card. So nothing piles up in memory, however many files the modules ask for at the same time.
// Models of the instancer are done only when a picture was drawn (`after`). Before the first picture nobody waits for their room: the house itself would stand in line behind them, the first picture would wait for the house, and the page for the patience of one after the other.
/** most: bytes on the way at the same time (a single larger file goes alone); patience: ms after which the room of somebody who does not say that he is done is given to others (he keeps what he has) */
export function createGate(most, { patience = 9000, later = (f, ms) => setTimeout(f, ms), stop = t => clearTimeout(t) } = {}) {
  const line = [], way = [] /* tickets, the oldest first */, held = [] /* their files are here and larger than expected */, stats = { used: 0, /** part of it that waits for a picture */ after: 0, highest: 0, passed: 0, late: 0 }; let last = null, planned = false;
  const value = j => { const r = typeof j.rank === 'function' ? j.rank() : j.rank; return Number.isFinite(r) ? r : 1e9; }, kind = v => Math.floor(v * 2);
  /** the best one: files of one pack (`tag`) follow each other, so that the pack can go. Another pack is only opened when nothing of the present one waits, or for something of a more important class (half steps of the rank) */
  function best(all = true) { let k = -1, top = Infinity, own = -1, mine = Infinity; for (let i = 0; i < line.length; i++) { if (!all && line[i].after) continue; const v = value(line[i]); if (v < top) { top = v; k = i; } if (last !== null && line[i].tag === last && v < mine) { mine = v; own = i; } } return own >= 0 && kind(mine) <= kind(top) ? own : k; }
  /** what stands in the way of somebody: everything, or everything but what waits for a picture */ const taken = after => (after ? stats.used : stats.used - stats.after), first = after => (after ? way[0] : way.find(t => !t.after)), fits = j => !first(j.after) || taken(j.after) + j.size <= most;
  function next() {
    planned = false; for (let i = 0; i < held.length;) { const h = held[i]; if (taken(h.t.after) <= most || first(h.t.after) === h.t || !h.t.held) { held.splice(i, 1); h.ok(); } else i++; } // the oldest one goes on in any case: nobody waits for ever
    while (line.length) { let k = best(); if (!fits(line[k])) { k = line[k].after ? best(false) : -1; if (k < 0 || !fits(line[k])) return; } const [j] = line.splice(k, 1); last = j.tag ?? null; j.ok(ticket(j.size, j.after)); }
  }
  /** all who ask in the same moment are compared with each other */
  const soon = () => { if (!planned) { planned = true; Promise.resolve().then(next); } }, count = (n, after) => { stats.used += n; if (after) stats.after += n; stats.highest = Math.max(stats.highest, stats.used); };
  function ticket(size, after) {
    let here = true, clock = null; stats.passed++; count(size, after); const t = {
      after, get size() { return size; }, get held() { return here; }, resize(n) { if (here) { count(n - size, after); size = n; soon(); } },
      /** the real size, as soon as it is known. Goes on when there is room for it too */ settle(n) { t.resize(n); return new Promise(ok => { held.push({ t, ok }); soon(); }); },
      /** from now on somebody else has it in his hands */ given() { if (here && clock === null) clock = later(() => { if (here) { stats.late++; t.done(); } }, patience); },
      done() { if (!here) return; here = false; if (clock !== null) stop(clock); count(-size, after); way.splice(way.indexOf(t), 1); soon(); },
    }; way.push(t); return t;
  }
  return { /** size: bytes, rank: number or function (lowest first, half steps are classes), tag: the pack, after: done() comes only after a picture. Resolves with a ticket: { resize(bytes), settle(bytes), given(), done() } */ enter: (size, rank = 3, tag, after = false) => new Promise(ok => { line.push({ size, rank, tag, after, ok }); soon(); }), stats, /** files that are here, wait for a picture afterwards, and find no room: only what goes makes any */ get blocked() { let n = 0; for (const h of held) if (h.t.after) n++; return n; }, get waiting() { return line.length; }, get open() { return way.length; }, /** still waiting for files of this pack */ wants: tag => line.some(j => j.tag === tag) };
}
