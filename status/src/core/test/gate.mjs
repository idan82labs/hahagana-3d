// node src/core/test/gate.mjs : order and limit of what is under way on phones
import { createGate } from '../gate.js';
let bad = 0, n = 0; const ok = (v, t) => { n++; if (!v) { bad++; console.log('WRONG', t); } }, tick = () => new Promise(r => setTimeout(r, 0));
{ // never more than allowed, everybody comes through
  const g = createGate(100), sizes = Array.from({ length: 200 }, (_, i) => 1 + (i * 37) % 60); let now = 0, top = 0, done = 0;
  await Promise.all(sizes.map(async (s, i) => { const t = await g.enter(s, i % 5, i % 7); now += s; top = Math.max(top, now); await new Promise(r => setTimeout(r, i % 3)); now -= s; t.done(); t.done(); done++; })); ok(top <= 100, `highest ${top}`); ok(done === 200, 'all'); ok(g.stats.used === 0, `left ${g.stats.used}`);
}
{ // something larger than the limit goes alone
  const g = createGate(10), log = []; const a = await g.enter(50, 0); g.enter(1, 1).then(t => { log.push('small'); t.done(); }); await tick(); ok(!log.length, 'waits for the large one'); a.done(); await tick(); ok(log.length === 1, 'then the small one');
}
{ // class first, then the pack that is open, then the nearest
  const g = createGate(1), out = [], hold = await g.enter(1, 0, 'x'), go = (name, rank, tag) => g.enter(1, rank, tag).then(async t => { out.push(name); await tick(); t.done(); });
  const all = [go('b2', 3.2, 'b'), go('a1', 3.1, 'a'), go('b1', 3.05, 'b'), go('a2', 3.9, 'a'), go('first', 1, 'c')]; hold.done(); await Promise.all(all); ok(out.join() === 'first,b1,b2,a1,a2', out.join());
}
{ // the rank is asked again; the real size counts
  const g = createGate(10); let r = 5; const out = [], hold = await g.enter(4, 0), a = g.enter(8, () => r, 'p').then(t => { out.push('a'); return t; }), b = g.enter(8, 2, 'q').then(t => { out.push('b'); return t; }); await tick(); ok(!out.length, 'no room'); r = 1; hold.done(); await tick(); ok(out.join() === 'a', out.join()); (await a).resize(2); await tick(); ok(out.join() === 'a,b', 'room again'); (await a).done(); (await b).done(); ok(g.stats.used === 0, 'nothing left');
}
{ // somebody forgets to say that he is done
  const g = createGate(1, { patience: 20 }), a = await g.enter(1, 0); a.given(); const t = Date.now(); (await g.enter(1, 0)).done(); ok(Date.now() - t >= 15 && g.stats.late === 1, 'patience'); a.done(); ok(g.stats.used === 0, 'counted once');
}
{ // files that turn out larger than expected: together they do not fit, so one after the other, the oldest first, and nobody waits for ever
  const g = createGate(100), log = []; let now = 0, top = 0; await Promise.all(Array.from({ length: 12 }, async (_, i) => { const t = await g.enter(10, 0); await tick(); await t.settle(60 + i); now++; top = Math.max(top, now); log.push(i); await tick(); now--; t.done(); })); ok(top === 1 && log.join() === [...Array(12).keys()].join(), `${top} at once, ${log}`); ok(g.stats.used === 0 && !g.open, 'nothing left');
}
{ // half steps: the distance after the building, before the rooms
  const g = createGate(1), out = [], hold = await g.enter(1, 0, 'x'), go = (name, rank, tag) => g.enter(1, rank, tag).then(async t => { out.push(name); await tick(); t.done(); }); const all = [go('room', 2, 'r'), go('far', 1.5, 'f'), go('house', 1.4, 'h'), go('far2', 1.6, 'f')]; hold.done(); await Promise.all(all); ok(out.join() === 'house,far,far2,room', out.join());
}
{ // what waits for a picture stands in nobody's way but its own; there are none before the first picture, and the first picture waits for the house
  const g = createGate(100, { patience: 1e6 }), out = [], a = await g.enter(60, 1, 'plants', true), b = await g.enter(30, 1, 'plants', true); a.given(); b.given(); g.enter(40, 1, 'plants', true).then(t => { out.push('plant'); t.done(); });
  const house = g.enter(90, 1, 'house').then(async t => { await t.settle(120); out.push('house'); t.given(); return t; }), roof = g.enter(50, 1, 'roof').then(t => { out.push('roof'); t.done(); }); const h = await house; await tick(); ok(out.join() === 'house', `the house comes in, larger than expected, the roof after it: ${out}`); h.done(); await roof; ok(out.join() === 'house,roof', out.join()); await tick(); ok(out.length === 2, 'the third plant still waits for a picture'); a.done(); await tick(); ok(out.length === 3, 'then it comes'); b.done(); ok(g.stats.used === 0 && g.stats.after === 0, `left ${g.stats.used} ${g.stats.after}`);
}
{ // files that are here and find no room: whoever fills the buffers has to send what he has, or everybody waits for everybody
  const g = createGate(100), a = await g.enter(20, 1, 'x', true), b = await g.enter(20, 1, 'x', true), h = await g.enter(20, 1); let in_ = 0; a.resize(70); b.settle(50).then(() => { in_ = 1; }); h.settle(60); await tick(); ok(g.blocked === 1 && !in_, `blocked ${g.blocked}`); a.done(); await tick(); ok(g.blocked === 0 && in_ === 1, 'as soon as the first one is on the card'); b.done(); h.done();
}
{ // and they do not go past each other's limit
  const g = createGate(100), out = []; let now = 0, top = 0; await Promise.all(Array.from({ length: 80 }, async (_, i) => { const t = await g.enter(10 + i % 30, 1 + i % 3, i % 5, i % 2 === 1); if (i % 2) { now += t.size; top = Math.max(top, now); } await tick(); if (i % 2) now -= t.size; t.done(); out.push(i); })); ok(top <= 100 && out.length === 80, `highest ${top}, ${out.length} came through`);
}
console.log(bad ? `${bad} of ${n} wrong` : `gate: all ${n} right`); process.exit(bad ? 1 : 0);
