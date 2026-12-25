// How fast is this graphics card? Every pass of a round by itself on the same paths, rays per second, paths per second of whole rounds. Runs on the scene and view that are there.
const sort = a => a.slice().sort((x, y) => x - y), median = a => sort(a)[a.length >> 1], round = (x, n = 1) => Math.round(x * 10 ** n) / 10 ** n;
/** T: tracer with a view set -> { slots, passes: { name: { ms, slots in the list, ns per slot } }, rays: { primary, all } in millions per second, round: ms, paths: per second, what: passes with parts of the light left out }.
 *  A pass is repeated on the same paths: before each run the paths, light samples and lists are put back; what the copying costs is measured alone and taken off. Nothing here needs time stamps. */
export async function bench({ device, T, scene, repeat = 8, options = {}, warm = 24, tries = 5 }) {
  const { slots } = T, B = T.buffers, U = GPUBufferUsage, names = ['path', 'queue', 'ctl'], bytes = { path: B.path.size, queue: B.queue.size, ctl: B.ctl.size }, lists = T.listBytes, copy = Object.fromEntries(names.map(k => [k, device.createBuffer({ label: 'copy of ' + k, size: bytes[k] <= 0 ? 4 : k === 'ctl' ? T.counterBytes + lists.size : bytes[k], usage: U.COPY_DST | U.COPY_SRC })]));
  const done = async e => { const t = performance.now(); device.queue.submit([e.finish()]); await device.queue.onSubmittedWorkDone(); return performance.now() - t; };
  /** paths, samples, counters and lists, there and back; the memory of light stays as it is */
  const move = (e, back) => { for (const k of ['path', 'queue']) back ? e.copyBufferToBuffer(copy[k], 0, B[k], 0, bytes[k]) : e.copyBufferToBuffer(B[k], 0, copy[k], 0, bytes[k]); for (const [at, own, n] of [[0, 0, T.counterBytes], [lists.at, T.counterBytes, lists.size]]) back ? e.copyBufferToBuffer(copy.ctl, own, B.ctl, at, n) : e.copyBufferToBuffer(B.ctl, at, copy.ctl, own, n); };
  const time = async k => { const a = []; for (let j = 0; j < tries; j++) { const e = device.createCommandEncoder(); for (let i = 0; i < repeat; i++) { move(e, true); if (k) T.only(e, [k]); else T.only(e, []); } a.push(await done(e) / repeat); } return median(a); }, one = async f => { const e = device.createCommandEncoder(); f(e); return done(e); };
  T.options({ until: 2 ** 31, sweeps: [65535, 0, 65535, 0], learn: 0, ...options }).reset(); const out = { slots, passes: {}, rays: {}, what: {} };
  // rays from the eye: the first two rounds of an empty pool
  await one(e => T.encode(e, 1)); await one(e => T.only(e, ['begin'])); await one(e => move(e, false)); let base = await time(null); { const t = await time('extend') - base; out.rays.primary = +(slots / 1e3 / Math.max(t, 1e-3)).toPrecision(3); }
  for (let i = 0; i < warm; i += 4) await one(e => T.encode(e, 4)); out.copying = round(base, 3);
  const length = { events: c => c.events, seen: c => c.seen, unseen: c => c.unseen, onward: c => c.front + c.back, shadows: c => c.samples, mirrors: c => c.walls };
  for (const [k] of T.steps()) { await one(e => move(e, false)); const c = await T.progress(); base = await time(null); const t = Math.max(await time(k) - base, 0), n = k === 'extend' ? slots : length[k]?.(c), p = out.passes[k] || { ms: 0 }; p.ms = round(p.ms + t, 3); if (n) Object.assign(p, { slots: n, 'ns each': round(t * 1e6 / n, 1) }); out.passes[k] = p;
    if (k === 'onward') for (const [name, o] of [['no lamps', { lights: 0 }], ['no sky', { sky_on: 0 }], ['no lamps, no sky, no sun', { lights: 0, sky_on: 0, sun_on: 0 }]]) { const was = Object.fromEntries(Object.keys(o).map(q => [q, scene.params.get(q)])); T.options(o); scene.flush(); out.what[`onward, ${name}`] = round(Math.max(await time(k) - base, 0), 3); T.options(was); scene.flush(); }
    await one(e => { move(e, true); T.only(e, [k]); }); }
  if (T.memory.cells) { const e = device.createCommandEncoder(), c = e.beginComputePass(); for (let i = 0; i < 16; i++) T.settle(c); c.end(); out.passes.settle = { ms: round(await done(e) / 16, 3), 'every fourth round': true }; }
  // whole rounds, several per submission
  const a = await T.progress(), t = []; for (let i = 0; i < 8; i++) t.push(await one(e => T.encode(e, repeat)) / repeat); const b = await T.progress(), rounds = 8 * repeat; out.round = round(median(t), 2); out['paths per round'] = Math.round((b.done - a.done) / rounds); out.paths = Math.round((b.done - a.done) / rounds / median(t) * 1000);
  Object.values(copy).forEach(x => x.destroy()); return out;
}
