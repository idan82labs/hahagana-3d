// Office layouts without any rendering: ids, look-ups, item classes, index ranges of the partitions. Tested by ../test/logic.mjs.
export const LAYOUTS = ['plan', 'open', 'exec', 'clinic', 'studio', 'shell'];
/** 'L02-04' -> { level: 'L02', no: '4' } */
export const parseId = id => { const m = /^(L\d\d)-0*(\w+)$/.exec(id || ''); return m ? { level: m[1], no: m[2] } : null; };
/** node names of fitout_Lxx.glb: `<office>/<layout>` or `<office>/<layout>/<part>` ('L02-04/open/glass'); also accepts . : _ | as separator */
export function parseNode(name) { const m = /^(L\d\d)-0*([0-9A-Za-z]+)[\/.:|_ ]+(plan|open|exec|clinic|studio|shell)(?:[\/.:|_ ]+(.+))?$/.exec(name || ''); return m ? { level: m[1], no: m[2], layout: m[3], part: m[4] || '' } : null; }
/** all layouts of an office from data/layouts/<plan>.json; ids may be those of the plan's own floor and with or without leading zero */
export function layoutsOf(file, office, plan) {
  if (!file) return null; const p = parseId(office.id) || { no: String(office.no ?? '') }, pad = p.no.padStart(2, '0'); for (const k of [office.id, `${office.level}-${p.no}`, `${office.level}-${pad}`, `${plan}-${p.no}`, `${plan}-${pad}`]) if (file[k]) return file[k]; return null;
}
/** the layout that is really shown: wanted, else default, else plan; 'shell' = bare office */
export function resolve(all, wanted, fallback = 'plan') { for (const k of [wanted, fallback, 'plan']) if (k && (all?.[k] || k === 'shell')) return k; return 'shell'; }
const CEILING = /^(lamp_(linear|panel|downlight|pendant|track|globe|disc|cafe|spot)|chandelier|sprinkler|smoke_|diffuser_|cctv_dome|duct_|lobby_leaf_cloud)/;
/** hangs from the ceiling: vanishes together with it when a floor is opened */
export const hangs = (it, cat) => (cat ? cat.mount === 'ceiling' : CEILING.test(it.id)) || (it.z || 0) > 2.3;
/** items -> groups that can be shown and hidden together. deepOf(x, y) -> true = cannot be seen from outside */
export function groupItems(items, catalogue = {}, deepOf = () => false) {
  const g = new Map(); for (const it of items || []) { if (!it?.id || !it.p) continue; const high = hangs(it, catalogue[it.id]), deep = !high && deepOf(it.p[0], it.p[1]), k = +high * 2 + +deep; if (!g.has(k)) g.set(k, { high, deep, cast: !high, items: [] }); g.get(k).items.push(it); } return [...g.values()];
}
/** doors of a layout as instances, for files whose items do not contain them */
const DOOR = { single: 'door_office', wc: 'door_office', glass: 'door_glass', double: 'door_double', sliding: 'door_glass', shelter: 'door_shelter' };
/** catalogue entry of a door type that fits the wall best: `sizes` = [[w, h, wall, id] …], right-hand leaves have the suffix _r */
export function doorId(base, w, t, right, cat = {}) { let id = base, c = Infinity; for (const s of cat[base]?.sizes || []) { const q = Math.abs(s[2] - t) * 8 + Math.abs(s[0] - w); if (q < c - 1e-9) { c = q; id = s[3]; } } return right && (cat[id + '_r'] || !cat[base]) ? id + '_r' : id; }
/** width of the whole model for an opening of w metres: the lining fills the opening, the casing lies on the wall beside it */
export const outerWidth = (w, m) => w + (m?.bbox && m.opening ? Math.max(-m.bbox[0][0], m.bbox[1][0]) * 2 - m.opening[0] : 0);
export function doorItems(layout, cat = {}) {
  if (!layout?.doors?.length || layout.items?.some(i => /door/.test(i.id))) return [];
  return layout.doors.filter(d => d.c && DOOR[d.kind || 'single']).map(d => {
    const q = (layout.walls || []).find(q => q.id === d.wall), t = q ? Math.atan2(q.b[1] - q.a[1], q.b[0] - q.a[0]) : 0, n = [-Math.sin(t), Math.cos(t)], o = d.open_to; let rot = t * 180 / Math.PI; if (o && (o[0] - d.c[0]) * n[0] + (o[1] - d.c[1]) * n[1] < 0) rot += 180; // the leaf opens towards +y of the asset
    const u = [Math.cos(rot * Math.PI / 180), Math.sin(rot * Math.PI / 180)], base = DOOR[d.kind || 'single'], right = base !== 'door_double' && !!d.hinge && (d.hinge[0] - d.c[0]) * u[0] + (d.hinge[1] - d.c[1]) * u[1] > 0, w = d.w || .9, id = doorId(base, w, q?.t || .1, right, cat);
    return { id, p: d.c, rot, z: 0, wd: [outerWidth(w, cat[id]), q?.t || .1], ref: d.id };
  });
}
// ---------- extras (plants, monitors, rugs … that the brochure does not draw): never in the way of a door
const convex = (A, B) => { for (const P of [A, B]) for (let i = 0; i < P.length; i++) { const a = P[i], b = P[(i + 1) % P.length], x = b[1] - a[1], y = a[0] - b[0]; let a0 = Infinity, a1 = -Infinity, b0 = Infinity, b1 = -Infinity; for (const q of A) { const d = q[0] * x + q[1] * y; if (d < a0) a0 = d; if (d > a1) a1 = d; } for (const q of B) { const d = q[0] * x + q[1] * y; if (d < b0) b0 = d; if (d > b1) b1 = d; } if (a1 <= b0 + 1e-9 || b1 <= a0 + 1e-9) return false; } return true; };
/** floor area that has to stay clear, as convex polygons: the quarter circle of every leaf and a step of `step` metres on both sides of the opening. doors as in the plan: { c, w, hinge?, open_to?, hinge2?, open_to2? } */
export function doorZones(doors, step = .55) {
  const out = []; for (const d of doors || []) { if (!d?.c) continue; const w = d.w || .9; if (!d.hinge || !d.open_to) { out.push(Array.from({ length: 8 }, (_, i) => [d.c[0] + Math.cos(i * Math.PI / 4) * (w / 2 + .1), d.c[1] + Math.sin(i * Math.PI / 4) * (w / 2 + .1)])); continue; }
    for (const [h, to] of [[d.hinge, d.open_to], ...(d.hinge2 && d.open_to2 ? [[d.hinge2, d.open_to2]] : [])]) {
      const o = [to[0] - h[0], to[1] - h[1]], l = Math.hypot(...o) || 1; o[0] /= l; o[1] /= l; const s = (d.c[0] - h[0]) * -o[1] + (d.c[1] - h[1]) * o[0] < 0 ? -1 : 1, u = [-o[1] * s, o[0] * s], at = (a, b) => [h[0] + u[0] * a + o[0] * b, h[1] + u[1] * a + o[1] * b];
      out.push([h, ...Array.from({ length: 7 }, (_, i) => at(Math.cos(i * Math.PI / 12) * l, Math.sin(i * Math.PI / 12) * l))], [at(0, -step), at(l, -step), at(l, step), at(0, step)]);
    } } return out;
}
/** does something that stands on the floor reach into one of the zones? Flat things (rugs) and things on tables or walls never do */
export function inTheWay(it, zones, cat) {
  if (!it?.p || (it.z || 0) > .3) return false; const s = it.s || 1, size = cat?.size || [.4, .4, 1], b = cat?.bbox; if (size[2] * s < .03 || (b ? b[0][2] : 0) * s + (it.z || 0) > .3) return false;
  const x0 = it.wd ? -it.wd[0] / 2 : (b ? b[0][0] : -size[0] / 2) * s, x1 = it.wd ? it.wd[0] / 2 : (b ? b[1][0] : size[0] / 2) * s, y0 = it.wd?.[1] ? -it.wd[1] / 2 : (b ? b[0][1] : -size[1] / 2) * s, y1 = it.wd?.[1] ? it.wd[1] / 2 : (b ? b[1][1] : size[1] / 2) * s, t = (it.rot || 0) * Math.PI / 180, c = Math.cos(t), n = Math.sin(t);
  const box = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => [it.p[0] + x * c - y * n, it.p[1] + x * n + y * c]); return zones.some(z => convex(box, z));
}
/** counts for the interface */
export function summary(layout, catalogue = {}) {
  const it = layout?.items || [], n = re => it.filter(i => re.test(i.id)).length, zones = {}; for (const z of layout?.zones || []) zones[z.kind] = (zones[z.kind] || 0) + 1;
  return { items: it.length, extras: layout?.extras?.length || 0, desks: n(/^desk_(bench|exec|sitstand)/), task: n(/^chair_task/), meeting: n(/^chair_(meeting|visitor)/), lounge: n(/^(sofa|armchair|pouf)/), zones };
}
/** one index buffer from the chosen pieces: ranges = [[start, count] …] of the master index */
export function gather(master, ranges, out) { let n = 0; for (const r of ranges) { if (!r) continue; out.set(master.subarray(r[0], r[0] + r[1]), n); n += r[1]; } return n; }
