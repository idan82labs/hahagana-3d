// How fast is this graphics card? Rays per second of the three kinds, time of every pass, time to the first pictures. Runs in worker.js on the scene and view that are there.
const median = a => a.slice().sort((x, y) => x - y)[a.length >> 1], round = (x, n = 1) => Math.round(x * 10 ** n) / 10 ** n;
/** T: tracer with a view set, stamps: does the card measure time itself? -> { rays: { primary, diffuse, shadow } in millions per second, passes: ms per round, … } */
export async function bench({ device, T, timestamps, repeat = 8 }) {
  const set = timestamps ? device.createQuerySet({ type: 'timestamp', count: 2 }) : null, U = GPUBufferUsage, q = set && device.createBuffer({ size: 16, usage: U.QUERY_RESOLVE | U.COPY_SRC }), r = set && device.createBuffer({ size: 16, usage: U.MAP_READ | U.COPY_DST });
  /** milliseconds that these passes take, one after the other */
  async function time(names) {
    const e = device.createCommandEncoder(); T.only(e, names, set ? { timestampWrites: { querySet: set, beginningOfPassWriteIndex: 0, endOfPassWriteIndex: 1 } } : undefined); if (set) { e.resolveQuerySet(set, 0, 2, q, 0); e.copyBufferToBuffer(q, 0, r, 0, 16); }
    const t0 = performance.now(); device.queue.submit([e.finish()]); if (!set) { await device.queue.onSubmittedWorkDone(); return performance.now() - t0; } await r.mapAsync(GPUMapMode.READ); const t = new BigUint64Array(r.getMappedRange()), ms = Number(t[1] - t[0]) / 1e6; r.unmap(); return ms > 0 ? ms : performance.now() - t0;
  }
  const { slots, extra } = T, many = Array(repeat).fill('extend'), rate = (n, ms) => round(n / 1e3 / Math.max(ms, 1e-4)), under = async () => { const f = new Uint32Array(await T.read('path', 4 * slots * 16, slots * 16)); let n = 0; for (let i = 0; i < f.length; i += 4) if ((f[i] & 3) === 1) n++; return n; };
  T.options({ spp: 1 << 16, learn: 0 }).reset(); const out = { slots, rays: {}, passes: {} }; await time(['begin', 'shade']); let n = await under(); await time(many); out.rays.primary = rate(n * repeat, median([await time(many), await time(many), await time(many)]));
  const names = T.steps().map(s => s[0]), sum = {}; for (let i = 0; i < 6; i++) for (const k of names) { const ms = await time([k]); if (i > 1) sum[k] = (sum[k] || 0) + ms / 4; } for (const k of names) out.passes[k] = round(sum[k], 3);
  await time(['begin', 'shade']); const Q = slots + 2 * extra, info = new Uint32Array(await T.read('queue', Q * 16, Q * 16)); let shadow = 0; for (let i = 3; i < info.length; i += 4) if ((info[i] >>> 27 & 3) === 1) shadow++; out.rays.shadow = rate(shadow, await time(['shadows'])); // some of last round's samples beyond the slots are counted too
  n = await under(); out.rays.diffuse = rate(n * repeat, median([await time(many), await time(many), await time(many)])); out.stamps = !!set; set?.destroy(); q?.destroy(); r?.destroy(); return out;
}
