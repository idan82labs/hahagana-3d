// The part of instancer.js that runs in Rust (engine/crates/status-core/src/instances.rs): culling, choice of the level of detail, draw lists. The arrays of the instances lie in the
// memory of the module; instancer.js writes them as it always did, and the graphics card reads ids, tables and draw calls from there without another copy.
const F = Float32Array, COLUMNS = { X: [0, F], Y: [1, F], Z: [2, F], R: [3, F], S: [4, F], EG: [5, F], RH: [6, F], TOP: [7, F], BOT: [8, F], DATA: [9, F, 12], AS: [10, Uint16Array], LV: [11, Int8Array], FL: [12, Uint8Array], LODV: [13, Uint8Array], LODM: [14, Uint8Array] }, NUMBERS = 72; // of `View`

/** kernel: core/native.js. moved(self): the views in self.arrays and self.limits are new ones, the old ones are dead */
export function createCull({ fn, view }, moved) {
  const s = fn.inst_new(), args = fn.room(NUMBERS * 8), LISTS = [32, 64] /* view, cascade */, self = { arrays: null, args: null, limits: null, lists: [], sets: [[], []] }, last = [null, 0, 0, 0]; let assets = 0;
  const at = (k, T, n = fn.inst_len(s, k)) => view(T, fn.inst_at(s, k), n);
  /** after every call that can take more memory: it may have grown, a longer list may have moved to another place, or it grew where it was: same place, but the old view ends too early and the graphics card refuses the upload */
  function check() {
    const now = [fn.memory.buffer, fn.inst_at(s, 0), ...LISTS.flatMap(o => [fn.inst_at(s, o + 4), fn.inst_len(s, o + 4)])]; if (now.every((v, i) => v === last[i])) return; now.forEach((v, i) => { last[i] = v; });
    self.args = view(Float64Array, args, NUMBERS); self.limits = at(16, F, assets * 4); self.arrays = Object.fromEntries(Object.entries(COLUMNS).map(([k, [i, T, n = 1]]) => [k, at(i, T, fn.inst_len(s, i) * n)])); LISTS.forEach(calls); moved(self);
  }
  function calls(o, i) {
    self.lists[i] = { ids: at(o + 4, Uint32Array), table: at(o + 5, F), used: at(o + 3, Uint32Array), out: at(o + 6, Float64Array, 8) }; const all = [0, 1, 2].map(k => at(o + k, Int32Array));
    for (const { set, first, n } of self.sets[i]) { [set.starts, set.counts, set.inst] = all.map(a => a.subarray(first, first + n)); set.counts.__instances = set.inst; if (set.mesh) { set.mesh._multiDrawStarts = set.starts; set.mesh._multiDrawCounts = set.counts; } }
  }
  const lend = (list, f) => { const p = fn.room(list.length * 4); view(Uint32Array, p, list.length).set(list); f(p); fn.drop_room(p, list.length * 4); };
  return Object.assign(self, {
    /** room for n instances and so many models */
    reserve(n, models) { assets = models; fn.inst_reserve(s, n, models); last[0] = null; check(); },
    /** sets: meshes in the order in which they are drawn; far: 1 = without prepass; list: [set, bucket, start, count, level of detail …] */
    plan(shadow, sets, far, list) {
      let first = 0, k = 0; self.sets[+shadow] = sets.map((set, i) => { let n = 0; for (; list[k] === i; k += 5) n++; first += n; return { set, first: first - n, n }; });
      lend(far, a => lend(list, b => fn.inst_plan(s, +shadow, a, far.length, b, list.length / 5))); last[0] = null; check();
    },
    /** [[number, levels of detail, half width, half depth, border] …] */
    models(list) { const lods = at(15, Uint8Array, assets), size = at(17, F, assets * 3); for (const [i, n, ...q] of list) { lods[i] = n; size.set(q, i * 3); } },
    /** where the tables of the slabs lie (corner in the plan, cells per metre), positions of the ground floor and of the highest storey with rooms, height above a floor at which its windows end. A module from before that knows STATUS only */
    place(...house) { fn.inst_place?.(s, ...house); },
    slab(l, cells) { fn.inst_at(s, 96 + l); at(96 + l, Uint8Array, cells.length).set(cells); check(); },
    settle(n, moving) { fn.inst_settle(s, n, moving); check(); },
    view(onlyMoving) { const n = fn.inst_view(s, args, +onlyMoving); check(); return n; },
    cascade() { fn.inst_cascade(s, args); check(); },
  });
}
