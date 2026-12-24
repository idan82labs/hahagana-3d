// Everything the interface reads: offices, plans, fit-outs, palettes, assumptions. Files that do not exist yet are replaced by the stand-in
// data of test/fixture.js (flagged with `sample`), so a missing file never breaks a panel.
import { heart, bounds, pip } from './plan.js';

const mod = b => ((b % 360) + 360) % 360, apart = (a, b) => Math.abs(mod(a - b + 180) - 180);
export const SIDE = { SW: 242.3, NW: 332.3, NE: 62.3, SE: 131.3, N: 42 }; // compass bearing of the outward normal of each façade
const LAYOUTS = ['plan', 'open', 'exec', 'clinic', 'studio', 'shell'];
const LIKE = { L03: 'L02', L05: 'L02' }; // floors 3 and 5 are printed with the plan of floor 2; used when they have no file of their own

/** contract: look_bearing_plan_deg is a plan angle (CCW from +x). Accept a compass bearing as well when that is what fits the façade. */
function bearingOf(v) { const a = +v.look_bearing_plan_deg, c = SIDE[v.side]; if (!Number.isFinite(a)) return c ?? 0; const b = mod(152.3 - a); return c !== undefined && apart(b, c) > 60 && apart(a, c) < 60 ? mod(a) : b; }
const list = x => (Array.isArray(x) ? x : Array.isArray(x?.offices) ? x.offices : []);

const PARTS = ['walls', 'solids', 'doors', 'facade', 'stairs', 'elevators', 'rooms', 'fixtures', 'symbols', 'dims'], idOf = k => (k === 'fixtures' || k === 'symbols' ? 'uid' : 'id');
/** The complete plan of a floor: what floors 2–10 share (common.json) + the differences of this floor + its own file, which wins. Same result as
 *  load_level() in pipeline/plan/plantools.py. `src` = floor whose plan is used (L06 for L07–L10). The files themselves stay untouched. */
export function mergePlan(level, src, common, own) {
  if (!common?.applies_to?.includes(level)) return own || null; const { differences, ...P } = common; for (const k of PARTS) if (P[k]) P[k] = [...P[k]];
  for (const d of differences?.[src] || []) {
    if (d.op === 'set') { P[d.key] = d.value; continue; } if (!d.op || !d.list) continue; const L = (P[d.list] ||= []), n = idOf(d.list), i = L.findIndex(e => e[n] === d.id);
    L.splice(i < 0 ? L.length : i, i < 0 ? 0 : 1, ...(d.op === 'remove' ? [] : [{ [n]: d.id, ...d.value }]));
  }
  P.rooms = (P.rooms || []).map(r => (r.area_printed_by_level && src in r.area_printed_by_level ? { ...r, area_printed: r.area_printed_by_level[src] } : r)); const drop = own?.remove || [];
  for (const k of PARTS) { const n = idOf(k), mine = own?.[k] || [], gone = new Set([...drop, ...mine.map(e => e[n]).filter(Boolean)]); if (P[k] || mine.length) P[k] = [...(P[k] || []).filter(e => !gone.has(e[n])), ...mine]; }
  for (const k of Object.keys(own || {})) if (!PARTS.includes(k) && k !== 'remove') P[k] = own[k]; P.level = level; return P;
}

export async function createData(ctx) {
  const assets = ctx.assets, opt = (p, d = null) => assets.jsonOpt(p, d).catch(() => d); let fix = null, fixP = null;
  const fixture = () => (fixP ||= import('./test/fixture.js').then(m => (fix = { ...m.makeFixture() })).catch(e => { ctx.report?.('ui.fixture', e); return (fix = { offices: [], plans: {}, layouts: {}, palettes: {} }); }));
  const levels = ctx.levels.levels, sound = l => l.filter(o => o && typeof o.id === 'string' && levels.some(q => q.id === o.level)); let raw = sound(list(ctx.offices)); const sample = !raw.length; if (sample) raw = sound((await fixture()).offices);
  const planId = Object.fromEntries(levels.map(l => [l.id, l.plan || l.id]));

  const offices = raw.map(o => {
    const facades = (Array.isArray(o.facades) ? o.facades : [o.facades]).filter(Boolean), views = (o.views || []).map((v, i) => ({ ...v, i, bearing: bearingOf(v) }));
    const sides = [...new Set([...facades, ...views.map(v => v.side)])].filter(k => k in SIDE), no = String(o.no ?? o.id.split('-').slice(1).join('-'));
    return { ...o, no, facades, sides, views, area: Number.isFinite(+o.area) ? +o.area : null, poly: Array.isArray(o.poly) && o.poly.length > 2 ? o.poly : null };
  });
  const byId = new Map(offices.map(o => [o.id, o])), collate = new Intl.Collator('en', { numeric: true }), byLevel = Object.create(null); // no prototype: ids also come out of links
  for (const l of levels) byLevel[l.id] = offices.filter(o => o.level === l.id).sort((a, b) => collate.compare(a.no, b.no));

  const file = async (dir, id) => await opt(`data/${dir}/${id}.json`) || (LIKE[id] ? opt(`data/${dir}/${LIKE[id]}.json`) : null);

  // --- plans: L06 serves floors 6–10
  const plans = new Map(), ready = new Map();
  function plan(level) {
    const id = planId[level] || level; if (!plans.has(id)) plans.set(id, (async () => { const r = (sample ? (await fixture()).plans[id] || fix.plans[LIKE[id]] : mergePlan(id, id, await opt('data/plan/common.json'), await file('plan', id))) || null; if (r) for (const room of r.rooms || []) if (room.poly && !Array.isArray(room.poly[0])) room.poly = null; ready.set(id, r); return r; })()); return plans.get(id);
  }
  /** plan if it has been loaded already (synchronous) */
  const planNow = level => ready.get(planId[level] || level) || null;

  // --- fit-outs
  const sets = new Map(), fitReady = new Map(); let stand = null;
  async function fitouts(level) {
    const id = planId[level] || level; if (!sets.has(id)) sets.set(id, (async () => {
      let d = sample ? null : await file('layouts', id); if (!d) { await fixture(); d = sample ? fix.layouts[id] || fix.layouts[LIKE[id]] : null; stand = await import('./test/fixture.js').catch(() => null); } fitReady.set(id, d || {}); return d || {};
    })()); return sets.get(id);
  }
  const base = o => planId[o.level] || o.level, key = o => o.id.replace(o.level, base(o)); // L07-1 -> L06-1
  /** the same office may be called L02-4 or L02-04, and carry the name of the floor its plan was printed for */
  const find = (d, o) => { for (const l of [o.level, base(o), LIKE[o.level]]) if (l) for (const k of [o.id.replace(o.level, l), `${l}-${o.no}`, `${l}-${o.no.padStart(2, '0')}`]) if (d[k]) return d[k]; return null; };
  const made = new Map();
  /** {plan:{walls,doors,items,zones}, open:…} of one office; null while loading */
  function fitsOf(o) {
    const d = fitReady.get(base(o)); if (!d) { fitouts(o.level); return null; } const got = find(d, o); if (got) return got;
    if (!stand?.standIn || !o.poly) return {}; const k = key(o); if (!made.has(k)) made.set(k, stand.standIn(o)); return made.get(k); // real offices without fit-out files yet
  }
  const fitOf = (o, id) => fitsOf(o)?.[id] || null;

  // --- palettes
  const usable = src => Object.entries(src?.palettes || src || {}).filter(([k, p]) => !k.startsWith('_') && p && typeof p === 'object'); let pal = usable(await opt('data/palettes.json')); if (!pal.length) pal = usable((await fixture()).palettes);
  const hex = v => { if (!v) return null; if (typeof v === 'string') return /^#[0-9a-f]{3,8}$/i.test(v) ? v : ctx.matDefs?.[v]?.color || null; if (Array.isArray(v)) return v.length < 3 || !v.every(Number.isFinite) ? null : `rgb(${v.slice(0, 3).map(x => Math.round(255 * Math.min(1, x <= .0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - .055))).join(' ')})`; return v.color || v.hex || hex(v.material); };
  const swatches = p => { const s = p.swatches || p.colors || Object.values(p.slots || p.materials || p).filter(v => typeof v !== 'number'), o = []; for (const v of Array.isArray(s) ? s : Object.values(s)) { const c = hex(v); if (c && !o.includes(c)) o.push(c); } return o.slice(0, 5); };
  const palettes = pal.map(([k, p]) => ({ id: p.id || k, name_he: p.name_he, name_en: p.name_en, swatches: swatches(p) }));

  // --- private balconies: matched to the office they touch
  const seg = (P, q) => { let d = 1e9; for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const [ax, ay] = P[j], bx = P[i][0] - ax, by = P[i][1] - ay, l = bx * bx + by * by, u = l ? Math.min(1, Math.max(0, ((q[0] - ax) * bx + (q[1] - ay) * by) / l)) : 0; d = Math.min(d, Math.hypot(ax + bx * u - q[0], ay + by * u - q[1])); } return d; };
  function balconyOf(o) {
    const p = planNow(o.level); if (!p || !o.poly) return null; let sum = 0;
    for (const r of p.rooms || []) { if (!(r.kind === 'balcony_assigned' || (r.kind === 'terrace' && byLevel[o.level].length === 1)) || !r.poly || !r.area_printed) continue; const c = heart(r.poly); let best = null, bd = 6; for (const q of byLevel[o.level]) if (q.poly) { const d = seg(q.poly, c); if (d < bd) { bd = d; best = q.id; } } if (best === o.id) sum += r.area_printed; }
    return sum || null;
  }

  const outline = () => planNow('L02')?.slab?.outer || planNow('L05')?.slab?.outer || planNow('L06')?.slab?.outer || [[0, 0], [71, 0], [60.5, 27.3], [32.5, 27.3], [32.55, 39.1], [0, 27.07]];
  return {
    offices, byId, byLevel, levels, planId, sample, plan, planNow, fitouts, fitsOf, fitOf, palettes, layoutIds: LAYOUTS, balconyOf, outline, bounds, pip, sizes: await opt('data/furniture.json', {}) || {},
    level: id => levels.find(l => l.id === id), gaps: () => opt('data/gaps.json'), credits: () => opt('data/credits.json'),
  };
}

/** what is in a fit-out: counted from its items and zones */
export function summary(o, fit) {
  if (!fit) return null; let desks = 0, seats = 0, treat = 0; const zones = {}, w = it => it.wd?.[0] || 1.6;
  for (const it of fit.items || []) { const id = it.id || ''; if (/^desk_(bench|exec|sitstand)/.test(id)) desks += Math.max(1, Math.round(w(it) / 1.7)); else if (/^(chair_meeting|bar_stool)/.test(id)) seats++; else if (/^(exam_bed|dental_chair)/.test(id)) treat++; }
  const A = P => Math.abs(P.reduce((a, p, i) => { const q = P[(i + 1) % P.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2; let rooms = 0, inner = 0;
  for (const z of fit.zones || []) { if (/^(private|meeting|clinic)$/.test(z.kind)) rooms++; const a = z.poly?.length > 2 ? A(z.poly) : 0; if (z.kind !== 'open') inner += a; zones[z.kind] = (zones[z.kind] || 0) + a; }
  if (!fit.zones?.length) rooms = (fit.doors || []).length; const total = o.poly ? A(o.poly) : o.area || 0; if (zones.open) zones.open = Math.min(zones.open, Math.max(0, total - inner));
  return { desks, seats, treat, rooms, zones, total, density: desks ? (o.area || total) / desks : null, empty: !(fit.items || []).length };
}
