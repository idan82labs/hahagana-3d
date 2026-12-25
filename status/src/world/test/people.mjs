// Checks of the people without a browser: data/instances/people.json against plans, layouts, furniture and cameras, the figures against their budgets, and the rules of world/people.js.
// usage: node status/src/world/test/people.mjs      Own geometry on purpose, nothing is taken from pipeline/people/place.py.
import assert from 'node:assert/strict'; import fs from 'node:fs';
import { setsOf, stands } from '../people.js';
const ROOT = new URL('../../../', import.meta.url), file = p => new URL(p, ROOT), J = p => JSON.parse(fs.readFileSync(file(`data/${p}`), 'utf8')), has = p => fs.existsSync(file(p));
let n = 0, bad = 0; const test = (name, f) => { try { const r = f(); n++; console.log('ok  ', name, r ?? ''); } catch (e) { bad++; console.log('FAIL', name, '\n     ', e.message.split('\n').slice(0, 14).join('\n      ')); } };
const none = (list, what) => assert.ok(!list.length, `${list.length} ${what}:\n${list.join('\n')}`), nameOf = i => i.id.split('/').pop().replace('.glb', ''), PLAN = l => (/L0[789]|L10/.test(l) ? 'L06' : l), r2 = v => v.toFixed(2);

const list = J('instances/people.json'), people = list.items, figures = J('people.json'), furniture = J('furniture.json'), street = J('street.json'), offices = J('offices.json'), levels = Object.fromEntries(J('levels.json').levels.map(l => [l.id, l.ffl]));
const SEAT = { chair_task: .47, chair_meeting: .46, chair_visitor: .47, cafe_chair: .45 }; // height of the seats under load, m
const RADIUS = .25, WAY = .9, label = i => `${nameOf(i)} ${i.office || i.level || 'site'} (${i.p.map(r2)})`, sitting = i => figures[nameOf(i)]?.seat_h, standing = people.filter(i => !sitting(i));

// ---------------------------------------------------------------- rectangles on the floor: { x, y, c, s, hx, hy }
const rect = (what, x, y, deg, hx, hy) => ({ what, x, y, c: Math.cos(deg * Math.PI / 180), s: Math.sin(deg * Math.PI / 180), hx, hy });
const beam = (what, a, b, t) => rect(what, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, Math.hypot(b[0] - a[0], b[1] - a[1]) / 2, t / 2);
/** how far the point is outside the rectangle, 0 inside */
const away = (q, x, y) => { const dx = x - q.x, dy = y - q.y, u = Math.abs(dx * q.c + dy * q.s) - q.hx, v = Math.abs(dy * q.c - dx * q.s) - q.hy; return Math.hypot(Math.max(u, 0), Math.max(v, 0)); };
const inside = (poly, [x, y]) => { let c = false; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const [ax, ay] = poly[i], [bx, by] = poly[j]; if (ay > y !== by > y && x < (bx - ax) * (y - ay) / (by - ay) + ax) c = !c; } return c; };
const toLine = (p, a, b) => away(beam('', a, b, 0), ...p);
/** what of a list stands on the floor at the height of a body. Lamps, signs and rugs do not, of parasols and trees only the foot */
function footprints(items, floor = null) {
  const out = []; for (const i of items) {
    if (!i?.id || !i.p) continue; const k = nameOf(i), d = furniture[k] || street[k]; if (!d?.size || i.id.includes('/plants/')) continue; const s = i.s || 1, z = floor ? 0 : i.z || 0, [w, l, h] = d.size;
    if (z > 1.9 || z + h * s < .1 || h < .06) continue; const thin = /parasol|umbrella|lamp|tree|signal|sign|mast|pole|bollard|lantern|spot|uplight/.test(k) && !/table|chair/.test(k); out.push(rect(k, i.p[0], i.p[1], i.rot || 0, thin ? .15 : (i.wd?.[0] || w * s) / 2, thin ? .15 : (i.wd?.[1] || l * s) / 2));
  } return out;
}
const cache = new Map(), once = (k, f) => cache.get(k) ?? cache.set(k, f()).get(k);
const layoutOf = i => once(`lay ${i.office}/${i.layout}`, () => { const all = J(`layouts/${PLAN(i.level)}.json`), no = i.office.split('-').slice(1).join('-').replace(/^0/, ''), k = Object.keys(all).find(q => q.split('-').slice(1).join('-').replace(/^0/, '') === no); return all[k]?.[i.layout]; });
const wallsAt = l => once(`walls ${l}`, () => { const p = J(`plan/${PLAN(l || 'L00')}.json`); return [...p.walls.map(w => beam(w.id, w.a, w.b, w.t)), ...(p.facade || []).map(f => beam(f.id, f.a, f.b, .2)), ...(p.solids || []).flatMap(s => (s.poly ? s.poly.map((a, i) => beam(s.id, a, s.poly[(i + 1) % s.poly.length], .02)) : [rect(s.id, ...s.c, 0, s.r * .9, s.r * .9)])), ...(l ? [] : J('site/ground.json').walls.flatMap(w => w.path.slice(1).map((b, i) => beam(w.id, w.path[i], b, w.w || .2))))]; });
const thingsAt = l => once(`things ${l}`, () => footprints(l ? J(`instances/bld_${l}.json`).items : ['plaza_furniture', 'plaza_lights', 'site_street', 'site_parked'].flatMap(f => J(`instances/${f}.json`).items), l ? null : true));

test('list: files, floors, offices with the layout they open with', () => {
  const byId = new Map(offices.map(o => [o.id, o])), wrong = []; for (const i of people) {
    if (!has(i.id)) wrong.push(`${i.id} is missing`); if (!figures[nameOf(i)]) wrong.push(`${nameOf(i)} is not in data/people.json`); if (i.level && !(i.level in levels)) wrong.push(`${label(i)}: no such floor`); if (!(i.v >= 0 && i.v < 8)) wrong.push(`${label(i)}: variant ${i.v}`);
    if (i.office) { const o = byId.get(i.office); if (!o || o.level !== i.level) wrong.push(`${label(i)}: office and floor do not belong together`); else if (i.layout !== (o.layout_default || 'plan')) wrong.push(`${label(i)}: opens with ${o.layout_default}, not ${i.layout}`); else if (!inside(o.poly, i.p)) wrong.push(`${label(i)}: outside its office`); }
  } none(wrong, 'faults'); const c = {}; people.forEach(i => { c[i.zone] = (c[i.zone] || 0) + 1; }); return `${people.length} people, ${new Set(people.map(i => i.id)).size} figures ${JSON.stringify(c)}`;
});
test('nobody stands in a wall or in furniture', () => {
  const hit = []; let least = 9; for (const i of standing) for (const q of [...wallsAt(i.level), ...thingsAt(i.level)]) { const d = away(q, ...i.p); if (d < 9) least = Math.min(least, d); if (d < (nameOf(i) === 'reception' ? .16 : RADIUS)) hit.push(`${label(i)}: ${r2(d)} m from ${q.what}`); } none(hit, 'collisions'); return `nearest ${r2(least)} m`;
});
test('outdoors .6 m to furniture and doors, never in the roadway', () => {
  const near = [], doors = (J('plan/L00.json').facade || []).flatMap(f => f.doors || []), paths = J('site/traffic.json').paths; let way = 99; for (const i of standing.filter(i => !i.level)) {
    for (const q of thingsAt(null)) { const d = away(q, ...i.p); if (d < .6) near.push(`${label(i)}: ${r2(d)} m from ${q.what}`); } for (const d of doors) if (Math.hypot(d.c[0] - i.p[0], d.c[1] - i.p[1]) < .6 + d.w / 2) near.push(`${label(i)}: in the door ${d.id}`);
  } for (const i of people.filter(i => !i.level)) for (const p of paths) for (let k = 1; k < p.pts.length; k++) { const d = toLine(i.p, p.pts[k - 1], p.pts[k]); way = Math.min(way, d); if (d < 1.3) near.push(`${label(i)}: ${r2(d)} m from the vehicles of ${p.id}`); } none(near, 'faults'); return `nearest vehicle path ${r2(way)} m`;
});
test('a way of .9 m stays free beside everybody who stands', () => {
  const tight = []; for (const i of standing.filter(i => nameOf(i) !== 'reception')) { const near = [...wallsAt(i.level), ...thingsAt(i.level)].filter(q => away(q, ...i.p) < 2), free = a => { for (let t = RADIUS; t < 2; t += .02) { const x = i.p[0] + Math.cos(a) * t, y = i.p[1] + Math.sin(a) * t; if (near.some(q => away(q, x, y) < .005)) return t - RADIUS; } return 2; };
    for (let k = 0; k < 18; k++) { const a = k * Math.PI / 18, u = free(a), v = free(a + Math.PI); if (Math.max(u, v) < WAY - .03) tight.push(`${label(i)}: ${r2(u)} and ${r2(v)} m across ${k * 10}°`); } } none(tight, 'narrow places');
});
test('whoever sits: on a chair, turned like it, seat height within 1 cm, table under the hands', () => {
  const wrong = []; let e0 = 9, e1 = 0; for (const i of people.filter(sitting)) {
    const items = i.office ? [...layoutOf(i).items, ...(layoutOf(i).extras || [])] : i.level ? J(`instances/bld_${i.level}.json`).items : J('instances/plaza_furniture.json').items, c = items.find(q => nameOf(q) in SEAT && Math.hypot(q.p[0] - i.p[0], q.p[1] - i.p[1]) < .01);
    if (!c) { wrong.push(`${label(i)}: no chair`); continue; } if (Math.abs(((c.rot || 0) - i.rot + 540) % 360 - 180) > .2) wrong.push(`${label(i)}: turned away from the chair`); if (Math.abs(SEAT[nameOf(c)] - sitting(i)) > .0101) wrong.push(`${label(i)}: seat ${SEAT[nameOf(c)]}, built for ${sitting(i)}`); if (Math.abs((c.z || 0) - i.z) > .002) wrong.push(`${label(i)}: height ${i.z}, chair ${c.z}`);
    const a = i.rot * Math.PI / 180, tables = footprints(items.filter(q => /desk|table/.test(nameOf(q)) && !/coffee|side|low|clutter|lamp/.test(nameOf(q)) && Math.abs(q.p[0] - i.p[0]) + Math.abs(q.p[1] - i.p[1]) < 4).map(q => ({ ...q, z: 0 }))); let edge = 9; for (let t = 0; t < 1; t += .005) if (tables.some(q => away(q, i.p[0] - Math.sin(a) * t, i.p[1] + Math.cos(a) * t) === 0)) { edge = t; break; }
    if (i.zone === 'office') { e0 = Math.min(e0, edge); e1 = Math.max(e1, edge); } if (edge < (i.zone === 'office' ? .13 : .1) || edge > (i.zone === 'office' ? .3 : .47)) wrong.push(`${label(i)}: table edge at ${r2(edge)} m`);
  } none(wrong, 'faults'); return `${people.filter(sitting).length} on chairs, desk edges ${r2(e0)} to ${r2(e1)} m`;
});
test('offices: at most every third seat, no partition through anybody', () => {
  const by = new Map(), wrong = []; for (const i of people.filter(i => i.office)) { by.set(i.office, [...(by.get(i.office) || []), i]); for (const w of layoutOf(i).walls || []) if (away(beam(w.id, w.a, w.b, w.t || .1), ...i.p) < RADIUS) wrong.push(`${label(i)}: in ${w.id}`); }
  for (const [o, l] of by) { const seats = [...layoutOf(l[0]).items, ...(layoutOf(l[0]).extras || [])].filter(q => /^chair_|_chair|sofa/.test(nameOf(q))).length; if (l.length * 3 > seats) wrong.push(`${o}: ${l.length} people on ${seats} seats`); } none(wrong, 'faults'); return `${by.size} offices`;
});
test('cameras: nobody within 3 m, nor within 1.2 m of the first view of an office', () => {
  const near = [], shots = Object.entries(J('shots.json')).filter(([, v]) => v?.eye); for (const i of people) { const z = (i.level ? levels[i.level] : 0) + i.z + 1.2; for (const [k, v] of shots) { const d = Math.hypot(v.eye[0] - i.p[0], v.eye[1] - i.p[1], v.eye[2] - z); if (d < 3) near.push(`${label(i)}: ${r2(d)} m from ${k}`); } for (const v of offices.find(o => o.id === i.office)?.views || []) if (Math.hypot(v.eye[0] - i.p[0], v.eye[1] - i.p[1]) < 1.2) near.push(`${label(i)}: before ${v.id}`); } none(near, 'too near');
});
test('no figure twice in one place', () => {
  const twin = []; people.forEach((a, k) => people.slice(k + 1).forEach(b => { if ((a.level || '') === (b.level || '') && Math.hypot(a.p[0] - b.p[0], a.p[1] - b.p[1]) < (a.id === b.id ? 15 : .45)) twin.push(`${label(a)} and ${label(b)}`); })); none(twin, 'pairs'); return `${people.length} apart`;
});
test('figures: at most 9000, 1700 and 300 triangles, 380 kB, known materials', () => {
  const known = J('materials.json'), ids = new Set(Object.keys(known.materials || known)), wrong = []; let sum = 0, gpu = 0; for (const [k, d] of Object.entries(figures)) {
    if (!has(d.glb)) { wrong.push(`${k}: no file`); continue; } const b = fs.readFileSync(file(d.glb)), g = JSON.parse(b.subarray(20, 20 + b.readUInt32LE(12)).toString()); sum += b.length; if (b.length > 380 * 1024) wrong.push(`${k}: ${Math.round(b.length / 1024)} kB`); if (g.nodes.map(q => q.name).join() !== 'LOD0,LOD1,LOD2') wrong.push(`${k}: nodes ${g.nodes.map(q => q.name)}`);
    g.nodes.forEach((q, l) => { const pr = g.meshes[q.mesh].primitives, t = pr.reduce((s, p) => s + g.accessors[p.indices].count / 3, 0); gpu += pr.reduce((s, p) => s + g.accessors[p.attributes.POSITION].count * 36, 0) + t * 12; if (t > [9000, 1700, 300][l]) wrong.push(`${k}: ${t} triangles in LOD${l}`); }); for (const m of g.materials) if (!ids.has(m.name)) wrong.push(`${k}: material ${m.name}`);
    const low = Math.min(...g.meshes[0].primitives.map(p => g.accessors[p.attributes.POSITION].min[1])); if (Math.abs(low - (d.pose === 'ride' ? .155 : 0)) > .012) wrong.push(`${k}: soles at ${low.toFixed(3)} m`); // the rider stands on the deck
  } none(wrong, 'faults'); return `${Object.keys(figures).length} figures, ${(sum / 1048576).toFixed(1)} MB of files, ${(gpu / 1048576).toFixed(1)} MB on the graphics card`;
});
test('rules of world/people.js: switch, quality, another layout', () => {
  const sets = setsOf(people), w = { on: true, tier: 3, layoutOf: () => 'plan' }, s = sets.find(q => q.office), plan = sets.find(q => q.layout === 'plan'); assert.equal(sets.reduce((a, q) => a + q.items.length, 0), people.length); assert.ok(sets.every(q => q.items.every(i => (i.office || null) === q.office && (i.level || null) === q.level && (i.t || 0) === q.t)));
  assert.ok(sets.filter(q => !q.office).every(q => stands(q, w))); assert.ok(sets.every(q => !stands(q, { ...w, on: false }))); assert.ok(stands(plan, w)); assert.ok(!stands(plan, { ...w, layoutOf: () => 'open' })); assert.ok(!stands(s, { ...w, layoutOf: () => null })); assert.equal(sets[0].zone, 'site'); assert.ok(sets.filter(q => q.t > 0).every(q => !stands(q, { ...w, tier: 0 }))); return `${sets.length} sets`;
});
console.log(`${n} checks passed${bad ? `, ${bad} FAILED` : ''}`); process.exitCode = bad ? 1 : 0;
