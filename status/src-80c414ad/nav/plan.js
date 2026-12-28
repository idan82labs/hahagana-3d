// One storey's complete plan: data/plan/common.json (floors 2-10) + its differences[level] + Lxx.json. Same result as plantools.load_level();
// test/plan.mjs compares both for every level. Usable by everybody who reads plans: `await loadPlan(path => json or null, 'L07', 'L06')`.
const LISTS = ['walls', 'solids', 'doors', 'facade', 'stairs', 'elevators', 'rooms', 'fixtures', 'symbols', 'dims'], byUid = k => k === 'fixtures' || k === 'symbols', key = (k, e) => (byUid(k) ? e.uid : e.id); // the "id" of a fixture is its catalogue id
/** src = level whose plan is used (L06 for L07-L10); own / common = parsed files or null → plan, or null when there is none */
export function mergePlan(level, src, common, own) {
  const on = (common?.applies_to || []).includes(level); if (!on && !own) return null; let P = {};
  if (on) {
    const { differences = {}, ...base } = common, diff = differences[src] || []; P = { ...base }; for (const k of LISTS) if (P[k]) P[k] = P[k].map(e => ({ ...e, src: 'common' }));
    for (const d of diff) {
      if (d.op === 'set') { P[d.key] = d.value; continue; }
      if (!d.op) continue; // a note
      if (!LISTS.includes(d.list)) { console.warn(`plan ${src}: difference "${d.op}" without a known list is ignored`); continue; }
      const L = (P[d.list] ||= []), i = L.findIndex(e => key(d.list, e) === d.id), v = d.op === 'remove' ? [] : [{ [byUid(d.list) ? 'uid' : 'id']: d.id, ...d.value, src: 'common' }]; L.splice(i < 0 ? L.length : i, 1, ...v);
    }
    P.notes_level = diff.filter(d => d.note).map(d => d.note); if (P.rooms) P.rooms = P.rooms.map(r => ({ ...r, area_printed: (src in (r.area_printed_by_level || {}) ? r.area_printed_by_level[src] : r.area_printed) ?? null })); // labels of shared rooms differ by a square metre from floor to floor
  }
  const drop = new Set(own?.remove || []); for (const k of LISTS) { const mine = (own?.[k] || []).map(e => ({ ...e, src: 'own' })), ids = new Set([...mine.map(e => key(k, e)).filter(Boolean), ...drop]); if (P[k] || mine.length) P[k] = [...(P[k] || []).filter(e => !ids.has(key(k, e))), ...mine]; }
  for (const k in own || {}) if (!LISTS.includes(k) && k !== 'remove') P[k] = own[k];
  P.level = level; P.shell = !own; return P; // shell = only what all floors share: offices and their doors are still missing
}
const has = Number.isFinite; /** rise: { sill, head } for windows whose height no drawing says (house.window), and `shut` on a front without windows where the drawing shows those of other fronts. Without it all come as they are written, and nobody may reckon with their heights */
export async function loadPlan(load, level, src = level, rise = null) {
  const [own, common] = await Promise.all([load(`data/plan/${src}.json`), load('data/plan/common.json')]), P = mergePlan(level, src, common, own);
  if (P && rise) { const list = P.facade || [], drawn = list.some(f => f.windows?.length || f.kind === 'curtain' || f.kind === 'recessed'); // as in pipeline/shell/openings.py
    for (const f of list) { if (f.windows?.some(w => !has(w.sill) || !has(w.head))) f.windows = f.windows.map(w => ({ ...w, sill: has(w.sill) ? w.sill : rise.sill, head: has(w.head) ? w.head : rise.head })); if (drawn && !f.windows?.length && (f.kind === 'punched' || f.kind === 'solid')) f.shut = true; } }
  return P;
}
