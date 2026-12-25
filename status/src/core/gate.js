// Phones: what is under way is limited in bytes, not in files. A model leaves its pack only when there is room for everything it needs on the way (the file, its arrays, the merged ones); the room is free again as soon
// as its data is on the graphics card. So nothing piles up in memory, however many files the modules ask for at the same time.
/** most: bytes on the way at the same time (a single larger file goes alone); patience: ms after which the room of somebody who does not say that he is done is given to others (he keeps what he has) */
export function createGate(most, { patience = 9000, after = (f, ms) => setTimeout(f, ms), stop = t => clearTimeout(t) } = {}) {
  const line = [], way = [] /* tickets, the oldest first */, held = [] /* their files are here and larger than expected */, stats = { used: 0, highest: 0, passed: 0, late: 0 }; let last = null, planned = false;
  const value = j => { const r = typeof j.rank === 'function' ? j.rank() : j.rank; return Number.isFinite(r) ? r : 1e9; }, kind = v => Math.floor(v * 2);
  /** the best one: files of one pack (`tag`) follow each other, so that the pack can go. Another pack is only opened when nothing of the present one waits, or for something of a more important class (half steps of the rank) */
  function best() { let k = -1, top = Infinity, own = -1, mine = Infinity; for (let i = 0; i < line.length; i++) { const v = value(line[i]); if (v < top) { top = v; k = i; } if (last !== null && line[i].tag === last && v < mine) { mine = v; own = i; } } return own >= 0 && kind(mine) <= kind(top) ? own : k; }
  function next() {
    planned = false; for (let i = 0; i < held.length;) { const h = held[i]; if (stats.used <= most || way[0] === h.t || !h.t.held) { held.splice(i, 1); h.ok(); } else i++; } // the oldest one goes on in any case: nobody waits for ever
    while (line.length) { const k = best(), j = line[k]; if (way.length && stats.used + j.size > most) return; line.splice(k, 1); last = j.tag ?? null; j.ok(ticket(j.size)); }
  }
  /** all who ask in the same moment are compared with each other */
  const soon = () => { if (!planned) { planned = true; Promise.resolve().then(next); } }, count = n => { stats.used += n; stats.highest = Math.max(stats.highest, stats.used); };
  function ticket(size) {
    let here = true, clock = null; stats.passed++; count(size); const t = {
      get size() { return size; }, get held() { return here; }, resize(n) { if (here) { count(n - size); size = n; soon(); } },
      /** the real size, as soon as it is known. Goes on when there is room for it too */ settle(n) { t.resize(n); return new Promise(ok => { held.push({ t, ok }); soon(); }); },
      /** from now on somebody else has it in his hands */ given() { if (here && clock === null) clock = after(() => { if (here) { stats.late++; t.done(); } }, patience); },
      done() { if (!here) return; here = false; if (clock !== null) stop(clock); count(-size); way.splice(way.indexOf(t), 1); soon(); },
    }; way.push(t); return t;
  }
  return { /** size: bytes, rank: number or function (lowest first, half steps are classes), tag: the pack. Resolves with a ticket: { resize(bytes), settle(bytes), given(), done() } */ enter: (size, rank = 3, tag) => new Promise(ok => { line.push({ size, rank, tag, ok }); soon(); }), stats, get waiting() { return line.length; }, get open() { return way.length; }, /** still waiting for files of this pack */ wants: tag => line.some(j => j.tag === tag) };
}
