// Everything the interface reads: offices, plans, fit-outs, palettes, assumptions, and what the files of the building say about it (data/building.json, levels.json, shots.json; which storey is what: core/house.js).
// Every file may be missing: what it would have told is then not shown.
import { heart, bounds, orient, pip } from './plan.js';
import { getLang, nameOf, said } from './i18n.js'; import { numberOf, shortName } from '../nav/storeys.js'; import { houseOf } from '../core/house.js';

const mod = b => ((b % 360) + 360) % 360, apart = (a, b) => Math.abs(mod(a - b + 180) - 180);
const LAYOUTS = ['plan', 'open', 'exec', 'clinic', 'studio', 'shell'];
const BARE = { walls: [], doors: [], items: [], zones: [] };

/** contract: look_bearing_plan_deg is a plan angle (CCW from +x). Accept a compass bearing as well when that is what fits the façade. */
function bearingOf(v, house) { const a = +v.look_bearing_plan_deg, c = house.side(v.side); if (!Number.isFinite(a)) return c ?? 0; const b = house.toCompass(a); return c !== null && apart(b, c) > 60 && apart(a, c) < 60 ? mod(a) : b; }
const list = x => (Array.isArray(x) ? x : Array.isArray(x?.offices) ? x.offices : []);

const PARTS = ['walls', 'solids', 'doors', 'facade', 'stairs', 'elevators', 'rooms', 'fixtures', 'symbols', 'dims'], idOf = k => (k === 'fixtures' || k === 'symbols' ? 'uid' : 'id');
/** The complete plan of a floor: what several floors share (common.json, if there is one) + the differences of this floor + its own file, which wins. Same result as
 *  load_level() in pipeline/plan/plantools.py. `src` = floor whose plan is used (levels.json, plan). The files themselves stay untouched. */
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
  const assets = ctx.assets, opt = (p, d = null) => assets.jsonOpt(p, d).catch(() => d), house = houseOf(ctx), F = house.facts, { levels, at } = house; orient(house);
  const raw = list(ctx.offices).filter(o => o && typeof o.id === 'string' && house.byId[o.level]), planId = Object.fromEntries(levels.map(l => [l.id, l.plan || l.id]));
  // a floor where some office has no printed area of its own: the plans print one total for all of them, so only the total is shown
  const whole = {}; for (const l of levels) { const q = raw.filter(o => o.level === l.id), own = q.filter(o => o.area_source !== 'measured'); if (own.length && own.length < q.length) whole[l.id] = own.reduce((a, o) => a + (+o.area || 0), 0); }

  const offices = raw.map(o => {
    const facades = (Array.isArray(o.facades) ? o.facades : [o.facades]).filter(Boolean), views = (o.views || []).map((v, i) => ({ ...v, i, bearing: bearingOf(v, house) }));
    const sides = [...new Set([...facades, ...views.map(v => v.side)])].filter(k => house.side(k) !== null);
    return { ...o, no: String(F.numbers?.[o.id] /* what is printed and an id cannot carry */ ?? o.no ?? o.id.split('-').slice(1).join('-')), facades, sides, faces: sides.map(house.side), views, area: +o.area > 0 && !whole[o.level] ? +o.area : null, part: !!whole[o.level], poly: Array.isArray(o.poly) && o.poly.length > 2 ? o.poly : null };
  });
  const byId = new Map(offices.map(o => [o.id, o])), collate = new Intl.Collator('en', { numeric: true }), byLevel = Object.create(null); // no prototype: ids also come out of links
  for (const l of levels) byLevel[l.id] = offices.filter(o => o.level === l.id).sort((a, b) => collate.compare(a.no, b.no));

  // --- plans: one may serve several floors
  const plans = new Map(), ready = new Map();
  function plan(level) {
    const id = planId[level] || level; if (!plans.has(id)) plans.set(id, (async () => { const r = mergePlan(id, id, await opt('data/plan/common.json'), await opt(`data/plan/${id}.json`)); if (r) for (const room of r.rooms || []) if (room.poly && !Array.isArray(room.poly[0])) room.poly = null; ready.set(id, r); return r; })()); return plans.get(id);
  }
  /** plan if it has been loaded already (synchronous) */
  const planNow = level => ready.get(planId[level] || level) || null;

  // --- fit-outs
  const sets = new Map(), fitReady = new Map();
  async function fitouts(level) {
    const id = planId[level] || level; if (!sets.has(id)) sets.set(id, (async () => { const d = await opt(`data/layouts/${id}.json`) || {}; fitReady.set(id, d); return d; })()); return sets.get(id);
  }
  const base = o => planId[o.level] || o.level; // L07-1 -> L06-1
  /** the same office may be called L02-4 or L02-04, and carry the name of the floor its plan was printed for */
  const find = (d, o) => { for (const l of [o.level, base(o)]) for (const k of [o.id.replace(o.level, l), `${l}-${o.no}`, `${l}-${o.no.padStart(2, '0')}`]) if (d[k]) return d[k]; return null; };
  /** {plan:{walls,doors,items,zones}, open:…} of one office: what its file holds, {} when there is none, null while loading */
  function fitsOf(o) { const d = fitReady.get(base(o)); if (!d) { fitouts(o.level); return null; } return find(d, o) || {}; }
  /** one layout; the bare shell needs no file */
  const fitOf = (o, id) => { const f = fitsOf(o); return f?.[id] || (f && id === 'shell' ? BARE : null); };
  /** the layout that really stands in the model: the wanted one, else the usual one, else as drawn, else bare (rule of world/lib/fitout.js) */
  function shown(o, want) { const d = o && fitReady.get(base(o)); if (!d) return want; const f = find(d, o) || {}; return [want, o.layout_default, 'plan'].find(k => k && (f[k] || k === 'shell')) || 'shell'; }

  // --- palettes
  const usable = src => Object.entries(src?.palettes || src || {}).filter(([k, p]) => !k.startsWith('_') && p && typeof p === 'object'); const pal = usable(await opt('data/palettes.json'));
  const hex = v => { if (!v) return null; if (typeof v === 'string') return /^#[0-9a-f]{3,8}$/i.test(v) ? v : ctx.matDefs?.[v]?.color || null; if (Array.isArray(v)) return v.length < 3 || !v.every(Number.isFinite) ? null : `rgb(${v.slice(0, 3).map(x => Math.round(255 * Math.min(1, x <= .0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - .055))).join(' ')})`; return v.color || v.hex || hex(v.material); };
  const swatches = p => { const s = p.swatches || p.colors || Object.values(p.slots || p.materials || p).filter(v => typeof v !== 'number'), o = []; for (const v of Array.isArray(s) ? s : Object.values(s)) { const c = hex(v); if (c && !o.includes(c)) o.push(c); } return o.slice(0, 5); };
  const palettes = pal.map(([k, p]) => ({ id: p.id || k, name_he: p.name_he, name_en: p.name_en, swatches: swatches(p) }));

  // --- private balconies and terraces: named in the list or in the plan, otherwise matched to the office they touch
  const seg = (P, q) => { let d = 1e9; for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const [ax, ay] = P[j], bx = P[i][0] - ax, by = P[i][1] - ay, l = bx * bx + by * by, u = l ? Math.min(1, Math.max(0, ((q[0] - ax) * bx + (q[1] - ay) * by) / l)) : 0; d = Math.min(d, Math.hypot(ax + bx * u - q[0], ay + by * u - q[1])); } return d; };
  function balconyOf(o) {
    if (o.balcony?.area > 0) return o.balcony.area; const p = planNow(o.level); if (!p || !o.poly) return null; let sum = 0;
    for (const r of p.rooms || []) { if (r.office === o.id && /^(balcony_assigned|terrace)$/.test(r.kind)) { sum += r.area_printed || 0; continue; } if (r.office || !(r.kind === 'balcony_assigned' || (r.kind === 'terrace' && byLevel[o.level].length === 1)) || !r.poly || !r.area_printed) continue; const c = heart(r.poly); let best = null, bd = 6; for (const q of byLevel[o.level]) if (q.poly) { const d = seg(q.poly, c); if (d < bd) { bd = d; best = q.id; } } if (best === o.id) sum += r.area_printed; }
    return sum || null;
  }

  /** outline of the usual floor, for the small drawings; before its plan is there the rough one of navigation */
  const outline = () => [at.low, at.typical, at.last].map(i => planNow(levels[i]?.id)?.slab?.outer).find(P => P?.length > 2) || ctx.nav?.outline?.(null) || (([a, b, c, d]) => [[a, b], [c, b], [c, d], [a, d]])(house.extent.box);

  /** the front of a storey in pieces along x, [[from, to, metres behind the front]], for the strip: `bar` of levels.json (of the storey, or one for all closed ones), else read off its plan; null = not known (yet). A roof is only known from levels.json, there the third number is a height */
  const fronts = new Map(); function front(l) {
    const B = l.bar || (l.role === 'roof' ? null : ctx.levels.bar), k = planId[l.id]; if (B || l.role === 'roof') return B; if (fronts.has(k)) return fronts.get(k); const P = planNow(k)?.outline || planNow(k)?.slab?.outer; if (!(P?.length > 2)) return null;
    const [x0, , x1] = bounds(P), n = 100, w = (x1 - x0) / n, y = Array.from({ length: n }, (_, i) => { const x = x0 + (i + .5) * w; return P.reduce((m, a, j) => { const b = P[(j + 1) % P.length]; return a[0] > x !== b[0] > x ? Math.min(m, a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])) : m; }, 1e9); }), line = [...y].sort((a, b) => a - b)[n >> 1] /* most of it stands on this line */, out = [];
    y.forEach((v, i) => { const back = Math.max(0, v - line), last = out.at(-1), at = x0 + i * w; if (last && back > 1 === last[2] > 1) { last[1] = at + w; last[2] = Math.max(last[2], back); } else out.push([at, at + w, back]); });
    for (;;) { const i = out.reduce((m, p, j) => (p[1] - p[0] < out[m][1] - out[m][0] ? j : m), 0); if (out.length < 2 || (out.length < 8 && out[i][1] - out[i][0] > (x1 - x0) * .075)) break; const [p] = out.splice(i, 1), q = out[Math.max(0, i - 1)]; q[0] = Math.min(q[0], p[0]); q[1] = Math.max(q[1], p[1]); const r = out[i]; if (r && i && r[2] > 1 === q[2] > 1) { q[1] = r[1]; out.splice(i, 1); } } // slivers join their neighbour
    fronts.set(k, out); return out;
  }

  // --- what the building's own files say
  /** what one sees in a compass direction: { seen: a word or two, see: a line }, '' = nobody has written it down (then only the direction is named). `outlook` of building.json, else the side that looks there */
  function outlook(b) {
    b = mod(b); const o = (F.outlook || []).find(q => (q.from <= q.to ? b >= q.from && b < q.to : b >= q.from || b < q.to)) || (F.sides || []).filter(q => (q.see || q.seen) && apart(q.bearing, b) < 40).sort((p, q) => apart(p.bearing, b) - apart(q.bearing, b))[0]; return { seen: said(o?.seen), see: said(o?.see) };
  }
  const shots = ctx.shots || {}, shotNames = Object.keys(shots).filter(k => k[0] !== '_' && shots[k]?.eye);
  /** views that belong to a storey: those it names itself, else those that stand or look there without being about one office */
  const shotsAt = id => (house.byId[id]?.shots || shotNames.filter(k => shots[k].level === id && !shots[k].office)).filter(k => shotNames.includes(k));
  /** a text of a storey in levels.json: about, note */ const told = (id, k) => nameOf({ name_he: house.byId[id]?.[`${k}_he`], name_en: house.byId[id]?.[`${k}_en`] });
  const some = l => Array.isArray(l) && l.length > 0, link = k => { try { const u = new URL(F.links?.[k]); return /^https?:$/.test(u.protocol) ? u : null; } catch { return null; } };
  return {
    house, facts: F, offices, byId, byLevel, levels, planId, plan, planNow, fitouts, fitsOf, fitOf, shown, whole, palettes, layoutIds: LAYOUTS, balconyOf, outline, bounds, pip, sizes: await opt('data/furniture.json', {}) || {},
    level: id => house.byId[id], outlook, told, /** name of the building, in full or as short as in a file name */ name: () => said(F.name) || house.id, short: said(F.short) || said({ en: F.name?.en }) || house.id, /** in the place of a picture mark */ initials: ((said(F.short) || said({ en: F.name?.en }) || house.id).match(/[\p{L}\p{N}]+/gu) || []).slice(0, 2).map(w => (/^\d+$/.test(w) ? w.slice(0, 3) : w[0].toUpperCase())).join(''),
    /** names of views (shots.json) */ shots: shotNames, shotsAt, shotName: k => nameOf({ name_he: shots[k]?.title_he, name_en: shots[k]?.title_en }, k), /** the opening one */ first: shots[house.start]?.eye ? house.start : shotNames[0],
    /** 0 = ground floor, 1 … above, -1 … below */ number: l => numberOf(l, house), byNumber: n => levels.find(l => l.role !== 'roof' && numberOf(l, house) === n), /** its short name: strip, lift, chips */ no: l => shortName(l, getLang() === 'he', house), front,
    /** addresses that the building gives, as URL or null */ link, /** is there anything to say about where it is and how large? */ hasPlace: !!(said(F.address) || some(F.drive) || some(F.facts) || link('website') || link('maps') || F.links?.phone),
    gaps: () => opt('data/gaps.json'), credits: () => opt('data/credits.json'),
  };
}

/** what is in a fit-out: counted from its items and zones */
export function summary(o, fit) {
  if (!fit) return null; const it = (fit.items || []).filter(i => i?.id), all = re => it.filter(i => re.test(i.id)), near = (l, c) => l.reduce((d, q) => Math.min(d, Math.hypot(q.p[0] - c.p[0], q.p[1] - c.p[1])), 9), zones = {};
  const D = all(/^desk_(bench|exec|sitstand)/).filter(i => i.p), R = all(/^reception_desk/).filter(i => i.p), seats = all(/^(chair_meeting|bar_stool)/).length, treat = all(/^(exam_bed|dental_chair)/).length;
  const desks = Math.max(D.length, all(/^chair_task/).filter(c => { const d = c.p ? near(D, c) : 9; return d < 1.6 && d <= near(R, c); }).length); // one place per desk, more where the drawing shows more chairs at them
  const A = P => Math.abs(P.reduce((a, p, i) => { const q = P[(i + 1) % P.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2; let rooms = 0, inner = 0;
  for (const z of fit.zones || []) { if (/^(private|meeting|clinic)$/.test(z.kind)) rooms++; const a = z.poly?.length > 2 ? A(z.poly) : 0; if (z.kind !== 'open') inner += a; zones[z.kind] = (zones[z.kind] || 0) + a; }
  if (!fit.zones?.length) rooms = (fit.doors || []).length; const total = o.poly ? A(o.poly) : o.area || 0; if (zones.open) zones.open = Math.min(zones.open, Math.max(0, total - inner));
  return { desks, seats, treat, rooms, zones, total, density: desks > 2 ? (o.area || total) / desks : null, empty: !(fit.items || []).length };
}
