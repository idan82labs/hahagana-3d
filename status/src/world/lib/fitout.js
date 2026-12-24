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
export function doorItems(layout, cat = {}) {
  if (!layout?.doors?.length || layout.items?.some(i => /door/.test(i.id))) return [];
  return layout.doors.filter(d => d.c && DOOR[d.kind || 'single']).map(d => {
    const q = (layout.walls || []).find(q => q.id === d.wall), t = q ? Math.atan2(q.b[1] - q.a[1], q.b[0] - q.a[0]) : 0, n = [-Math.sin(t), Math.cos(t)], o = d.open_to; let rot = t * 180 / Math.PI; if (o && (o[0] - d.c[0]) * n[0] + (o[1] - d.c[1]) * n[1] < 0) rot += 180; // the leaf opens towards +y of the asset
    const u = [Math.cos(rot * Math.PI / 180), Math.sin(rot * Math.PI / 180)], base = DOOR[d.kind || 'single'], right = base !== 'door_double' && !!d.hinge && (d.hinge[0] - d.c[0]) * u[0] + (d.hinge[1] - d.c[1]) * u[1] > 0, w = d.w || .9;
    return { id: doorId(base, w, q?.t || .1, right, cat), p: d.c, rot, z: 0, wd: [w, q?.t || .1], ref: d.id };
  });
}
/** counts for the interface */
export function summary(layout, catalogue = {}) {
  const it = layout?.items || [], n = re => it.filter(i => re.test(i.id)).length, zones = {}; for (const z of layout?.zones || []) zones[z.kind] = (zones[z.kind] || 0) + 1;
  return { items: it.length, desks: n(/^desk_(bench|exec|sitstand)/), task: n(/^chair_task/), meeting: n(/^chair_(meeting|visitor)/), lounge: n(/^(sofa|armchair|pouf)/), zones };
}
/** one index buffer from the chosen pieces: ranges = [[start, count] …] of the master index */
export function gather(master, ranges, out) { let n = 0; for (const r of ranges) { if (!r) continue; out.set(master.subarray(r[0], r[0] + r[1]), n); n += r[1]; } return n; }
