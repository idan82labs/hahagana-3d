// SVG drawings generated from the plan data: floor plan, fit-out thumbnails, key plans of the views, small glyphs.
// Input is the building frame B in metres (x along the main front, y away from it); drawings always lie as the plans do: the main front at the bottom, never mirrored, whatever the interface language.
import { s } from './dom.js';
import { t, num, rtl, said } from './i18n.js';

const f2 = v => +v.toFixed(2), XY = p => `${f2(p[0])} ${f2(-p[1])}`;
export const ring = P => (P?.length ? `M${P.map(XY).join('L')}Z` : '');
export const bounds = (...polys) => { const b = [1e9, 1e9, -1e9, -1e9]; for (const P of polys) for (const [x, y] of P || []) { b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y); } return b; };
export const pip = (P, x, y) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i][1] > y) !== (P[j][1] > y) && x < (P[j][0] - P[i][0]) * (y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) c = !c; return c; };
export const area = P => Math.abs(P.reduce((a, p, i) => { const q = P[(i + 1) % P.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2;
const edgeDist = (P, x, y, ky = 1) => { let d = 1e9; for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const ax = P[j][0], ay = P[j][1] * ky, bx = P[i][0] - ax, by = P[i][1] * ky - ay, l = bx * bx + by * by, u = l ? Math.min(1, Math.max(0, ((x - ax) * bx + (y * ky - ay) * by) / l)) : 0; d = Math.min(d, Math.hypot(ax + bx * u - x, ay + by * u - y * ky)); } return d; };
/** centre of the roomiest spot of a polygon (labels are wider than tall, so vertical distances count more) */
export function heart(P, ky = 1.35) {
  const [x0, y0, x1, y1] = bounds(P); let best = [(x0 + x1) / 2, (y0 + y1) / 2], bd = -1, cx = best[0], cy = best[1], sx = (x1 - x0) / 2, sy = (y1 - y0) / 2;
  for (let k = 0; k < 3; k++) { for (let i = -7; i <= 7; i++) for (let j = -7; j <= 7; j++) { const x = cx + sx * i / 7, y = cy + sy * j / 7; if (!pip(P, x, y)) continue; const d = edgeDist(P, x, y, ky); if (d > bd) { bd = d; best = [x, y]; } } [cx, cy] = best; sx /= 5; sy /= 5; }
  return best;
}
/** interior points of a polygon, roomiest first – candidates for its label */
function spots(P) { const [x0, y0, x1, y1] = bounds(P), l = [], n = 13; for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { const x = x0 + (x1 - x0) * (i + .5) / n, y = y0 + (y1 - y0) * (j + .5) / n; if (pip(P, x, y)) l.push([x, y, edgeDist(P, x, y, 1.35)]); } return [heart(P), ...l.sort((a, b) => b[2] - a[2])]; }
const fits = (P, x, y, w, h) => [[-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0]].every(([a, b]) => pip(P, x + a * w / 2, y + b * h / 2));

// --- furniture symbols ----------------------------------------------------------------------------------------------------------------
const SKIP = /^(pc_|laptop|desk_clutter|desk_lamp|desk_divider|pedestal|waste|coffee_machine|water_bar|books|shelf_decor|lamp_|diffuser|duct|vase|door_|kitchen_wall|mirror|basin_counter|hand_dryer|mamad_|fire_cab)/;
const KIND = [['chair', /^(chair_|armchair|cafe_chair|roof_rope|lobby_armchair)/], ['sofa', /(sofa|waiting_bench)/], ['desk', /^desk_/], ['front', /(reception_desk|lobby_desk|cafe_counter)/], ['plant', /(plant_|olive|planter|_palm)/], ['med', /^(exam_bed|dental|med_trolley|basin_clinic|scale)/], ['line', /^(tv_wall|whiteboard|acoustic|wall_art|gallery_painting|lobby_screen)/], ['rug', /^rug_/], ['round', /(round|pouf|stool|floor_lamp|exam_lamp|side_|parasol|coat_stand)/], ['table', /table|dining/], ['store', /./]];
const SIZE = { desk_bench: [1.6, .8], desk_exec: [1.6, .8], desk_sitstand: [1.6, .8], chair_task: [.64, .64], chair_meeting: [.6, .6], chair_visitor: [.56, .56] };
/** items of a fit-out -> one path string per drawing class */
export function furniture(items, sizes = {}) {
  const o = { rug: '', desk: '', table: '', store: '', seat: '', soft: '', med: '', plant: '', thin: '' };
  for (const it of items || []) {
    const id = it.id || '', p = it.p; if (!p || SKIP.test(id)) continue; const [w, d] = it.wd || sizes[id]?.size || SIZE[id] || [.6, .6], k = KIND.find(([, re]) => re.test(id))[0];
    const a = (it.rot || 0) * Math.PI / 180, c = Math.cos(a), n = Math.sin(a), at = (u, v) => `${f2(p[0] + u * c - v * n)} ${f2(-(p[1] + u * n + v * c))}`, box = (x0, y0, x1, y1) => `M${at(x0, y0)}L${at(x1, y0)}L${at(x1, y1)}L${at(x0, y1)}Z`, disc = r => `M${f2(p[0] - r)} ${f2(-p[1])}a${f2(r)} ${f2(r)} 0 1 0 ${f2(2 * r)} 0a${f2(r)} ${f2(r)} 0 1 0 ${f2(-2 * r)} 0Z`, hw = w / 2, hd = d / 2;
    if (k === 'chair') { const big = w > .66, e = big ? 'soft' : 'seat'; o[e] += box(-hw * .92, -hd * .92, hw * .92, hd * .92); if (big) o.thin += `M${at(-hw * .9, -hd * .55)}L${at(hw * .9, -hd * .55)}`; }
    else if (k === 'sofa') { o.soft += box(-hw, -hd, hw, hd); o.thin += `M${at(-hw, -hd * .45)}L${at(hw, -hd * .45)}`; } else if (k === 'desk') { o.desk += box(-hw, -hd, hw, hd); if (w > 1.2) o.thin += `M${at(-.26, hd * .45)}L${at(.26, hd * .45)}`; }
    else if (k === 'round') o[/table/.test(id) ? 'table' : 'seat'] += disc(hw); else if (k === 'plant') o.plant += /trough|planter/.test(id) ? box(-hw, -hd, hw, hd) : disc(hw * .8); else if (k === 'table') o.table += box(-hw, -hd, hw, hd); else if (k === 'front') o.table += box(-hw, -hd, hw, hd);
    else if (k === 'med') { o.med += box(-hw, -hd, hw, hd); if (d > 1.5) o.thin += `M${at(-hw, hd * .6)}L${at(hw, hd * .6)}`; } else if (k === 'line') o.thin += `M${at(-hw, 0)}L${at(hw, 0)}`; else if (k === 'rug') o.rug += /round/.test(id) ? disc(hw) : box(-hw, -hd, hw, hd); else o.store += box(-hw, -hd, hw, hd);
  }
  return o;
}
/** boxes [x0, y0, x1, y1] of furniture and partitions, so that office tags can keep clear of them */
const blocks = (l, sizes = {}) => (l ? [...(l.items || []).filter(it => it.p && !SKIP.test(it.id) && !/^rug_/.test(it.id)).map(it => { const [w, d] = it.wd || sizes[it.id]?.size || SIZE[it.id] || [.6, .6], a = (it.rot || 0) * Math.PI / 180, c = Math.abs(Math.cos(a)), n = Math.abs(Math.sin(a)), hw = (w * c + d * n) / 2, hh = (w * n + d * c) / 2; return [it.p[0] - hw, it.p[1] - hh, it.p[0] + hw, it.p[1] + hh]; }), ...(l.walls || []).filter(w => w.a && w.b).map(({ a, b }) => [Math.min(a[0], b[0]) - .06, Math.min(a[1], b[1]) - .06, Math.max(a[0], b[0]) + .06, Math.max(a[1], b[1]) + .06])] : []);
const clash = (B, x, y, w, h) => { let sum = 0; for (const b of B) { const u = Math.min(b[2], x + w / 2) - Math.max(b[0], x - w / 2), v = Math.min(b[3], y + h / 2) - Math.max(b[1], y - h / 2); if (u > 0 && v > 0) sum += u * v + .1; } return sum; };
const furnLayer = o => ['rug', 'desk', 'table', 'store', 'soft', 'seat', 'med', 'plant', 'thin'].filter(k => o[k]).map(k => s(`path.f-${k}`, { d: o[k] }));

/** walls as thick lines, cut where doors are: [{kind, t, d}] */
function wallPaths(walls, doors) {
  const by = new Map(), cut = new Map(); for (const d of doors || []) if (d.wall && d.c) (cut.get(d.wall) || cut.set(d.wall, []).get(d.wall)).push(d);
  for (const w of walls || []) {
    const [ax, ay] = w.a, dx = w.b[0] - ax, dy = w.b[1] - ay, L = Math.hypot(dx, dy); if (L < .02) continue; const at = q => XY([ax + dx * q / L, ay + dy * q / L]);
    let seg = [[0, L]]; for (const d of cut.get(w.id) || []) { const c = ((d.c[0] - ax) * dx + (d.c[1] - ay) * dy) / L, a = c - (d.w || .9) / 2, b = c + (d.w || .9) / 2; seg = seg.flatMap(([p, q]) => (b <= p || a >= q ? [[p, q]] : [[p, a], [b, q]].filter(r => r[1] - r[0] > .04))); }
    const k = `${/glass/.test(w.kind) ? 'glass' : /core|mamad|ext|shaft/.test(w.kind) ? 'core' : /wc|partition/.test(w.kind) ? 'part' : /parapet/.test(w.kind) ? 'rail' : 'demise'}|${w.t || .1}`; by.set(k, (by.get(k) || '') + seg.map(([p, q]) => `M${at(p)}L${at(q)}`).join(''));
  }
  return [...by].map(([k, d]) => { const [kind, th] = k.split('|'); return s(`path.w-${kind}`, { d, style: { '--t': th } }); });
}
function doorArcs(doors) {
  let d = ''; for (const q of doors || []) { if (!q.hinge || !q.open_to) continue; const end = [2 * q.c[0] - q.hinge[0], 2 * q.c[1] - q.hinge[1]], r = f2(Math.hypot(q.open_to[0] - q.hinge[0], q.open_to[1] - q.hinge[1])), k = (q.open_to[0] - q.hinge[0]) * (end[1] - q.hinge[1]) - (q.open_to[1] - q.hinge[1]) * (end[0] - q.hinge[0]) > 0 ? 0 : 1; d += `M${XY(q.hinge)}L${XY(q.open_to)}A${r} ${r} 0 0 ${k} ${XY(end)}`; }
  return d && s('path.p-door', { d });
}
const solidPath = list => (list || []).map(o => (o.poly ? ring(o.poly) : o.c ? `M${f2(o.c[0] - o.r)} ${f2(-o.c[1])}a${o.r} ${o.r} 0 1 0 ${2 * o.r} 0a${o.r} ${o.r} 0 1 0 ${-2 * o.r} 0Z` : '')).join('');
function stairPath(list) {
  let d = ''; for (const q of list || []) { if (!q.poly) continue; const [x0, y0, x1, y1] = bounds(q.poly), v = Math.abs(q.direction_up?.[1] ?? 1) >= Math.abs(q.direction_up?.[0] ?? 0); d += ring(q.poly); if (v) for (let y = y0 + .3; y < y1; y += .3) d += `M${XY([x0, y])}L${XY([x1, y])}`; else for (let x = x0 + .3; x < x1; x += .3) d += `M${XY([x, y0])}L${XY([x, y1])}`; }
  return d;
}
const liftPath = list => (list || []).map(e => { const P = e.shaft || e.car; if (!P?.length) return ''; const [x0, y0, x1, y1] = bounds(P); return `${ring(P)}M${XY([x0, y0])}L${XY([x1, y1])}M${XY([x0, y1])}L${XY([x1, y0])}`; }).join('');

/** what lies around the building and belongs into its drawings: angle in the plan of a compass direction, north, the streets beside it (one per side, where data/building.json puts their names), their kerbs, the main door, and how much larger or smaller than a house of 60 to 90 m the marks are */
const G = { toPlan: b => 90 - b, north: [0, 1], street: {}, kerbs: [], door: null, u: 1 };
export function orient(house) {
  const F = house.facts, [x0, y0, x1, y1] = house.extent.box, a = house.toPlan(0) * Math.PI / 180, W = x1 - x0, far = {}; G.toPlan = house.toPlan; G.north = [Math.cos(a), Math.sin(a)]; G.u = W < 60 ? W / 60 : W > 90 ? W / 90 : 1; G.street = {};
  for (const q of F.road?.labels || []) { if (!Array.isArray(q.at)) continue; const [x, y] = q.at, [k, d] = [['s', y0 - y], ['n', y - y1], ['w', x0 - x], ['e', x - x1]].sort((p, r) => r[1] - p[1])[0]; if (d > 0 && !(far[k] <= d)) { far[k] = d; G.street[k] = q; } }
  G.kerbs = (F.road?.lines || []).filter(l => l.pts?.length > 1); const e = F.entrance, at = e?.label || e?.at; G.door = at && e.n ? { at, n: e.n } : null;
}
export function northArrow(x, y, r) {
  const [nx, ny] = G.north, tip = [x + nx * r, y + ny * r], w = r * .2, b = [x - nx * r * .62, y - ny * r * .62], l = [b[0] - ny * w, b[1] + nx * w], q = [b[0] + ny * w, b[1] - nx * w], m = [x - nx * r * .4, y - ny * r * .4], T = [x + nx * r * 1.62, y + ny * r * 1.62];
  return s('g.north', { role: 'img', 'aria-label': t('north') }, s('path.n-half', { d: `M${XY(tip)}L${XY(l)}L${XY(m)}Z` }), s('path.n-line', { d: `M${XY(tip)}L${XY(l)}L${XY(m)}L${XY(q)}Z` }), s('text.n-text', { x: f2(T[0]), y: f2(-T[1]) }, t('N')));
}

/** a corner of the drawing with room for the arrow, [x, y] of its middle, or null */
function corner(polys, x0, y0, x1, y1) {
  const { u, north: [nx, ny] } = G, out = (x, y, r) => polys.every(P => !pip(P, x, y) && edgeDist(P, x, y) > r);
  return [[x1 - 5.2 * u, y1 - 4.2 * u], [x0 + 5.2 * u, y1 - 4.2 * u], [x1 - 5.2 * u, y0 + 4.2 * u], [x0 + 5.2 * u, y0 + 4.2 * u]].find(([x, y]) => out(x, y, 3 * u) && out(x + nx * 4.2 * u, y + ny * 4.2 * u, 1.1 * u)) || null;
}
/** two kerbs, the name between them and, where buses have a lane of their own, that lane; `less`: metres that the strip below the house leaves for the arrow */
const streets = (street, x0, y0, x1, y1, less) => Object.entries(street).map(([k, q]) => {
  const { u } = G, flat = k === 's' || k === 'n', a = flat ? x0 : -y1, b = flat ? x1 - (k === 's' ? less : 0) : -y0, c = { s: -y0 + 3.6 * u, n: -y1 - 3.6 * u, w: x0 - 3.6 * u, e: x1 + 3.6 * u }[k], line = (from, to, at) => (flat ? `M${f2(from)} ${f2(at)}H${f2(to)}` : `M${f2(at)} ${f2(from)}V${f2(to)}`), m = f2((a + b) / 2), dir = rtl() ? 'rtl' : 'ltr';
  return s('g.road', null, s('path.r-line', { d: line(a, b, c - u) + line(a, b, c + u) }), q.lane === 'bus' && s('path.r-bus', { d: line(a + .6, b - .6, c) }), s('text.r-text', flat ? { x: m, y: f2(c), direction: dir } : { transform: `translate(${f2(c)} ${m}) rotate(${k === 'w' ? -90 : 90})`, direction: dir }, said(q)));
});

/**
 * Interactive floor plan. opts: { offices, pick(id), hover(id|null), state(id) -> {tint, mod, status}, items(id) -> fit-out | null, sizes, label(office) }
 * returns { el, refresh(), select(id), hot(id), destroy() }
 */
export function floorPlan(plan, opts) {
  const { offices = [] } = opts, rooms = plan?.rooms || [], polys = offices.map(o => o.poly).filter(Boolean), slab = plan?.slab?.outer?.length ? plan.slab.outer : null, outline = plan?.outline?.length ? plan.outline : null;
  const [x0, yl, x1, y1] = bounds(slab, outline, ...polys), y0 = Math.abs(yl) < .5 ? 0 : yl /* sills and pilasters stand in front of the line of the house */, { u, street } = G, pad = 1.2, foot = 6.1 * u, free = corner([slab, outline, ...polys].filter(Boolean), x0, y0, x1, y1), side = k => (street[k] || (k === 's' && !free) ? foot : pad);
  const W = x1 - x0 + side('w') + side('e'), H = y1 - y0 + side('n') + side('s'), vb = [x0 - side('w'), -(y1 + side('n')), W, H].map(f2);
  const svg = s('svg.plan', { viewBox: vb.join(' '), role: 'group', 'aria-label': opts.title || '', style: { '--ar': f2(W / H) } }), nodes = new Map(), marks = new Map(), top = s('g.p-top'), furn = s('g.p-furn'), text = s('g.p-text');
  if (slab) svg.append(s('path.p-slab', { d: ring(slab) + (plan.slab.holes || []).map(ring).join(''), 'fill-rule': 'evenodd' })); if (outline) svg.append(s('path.p-floor', { d: ring(outline) }));
  for (const r of rooms) if (r.kind !== 'office' && r.poly) svg.append(s(`path.p-room.k-${r.kind}`, { d: ring(r.poly) }));
  const shop = s('g.p-offices'); svg.append(shop);
  for (const o of offices) {
    if (!o.poly) continue; const e = s('path.of', { d: ring(o.poly), 'data-id': o.id, role: 'button', tabindex: '-1', 'aria-label': opts.label?.(o) || o.no }); nodes.set(o.id, e); shop.append(e);
    e.addEventListener('pointerenter', ev => { if (ev.pointerType !== 'touch') opts.hover?.(o.id); }); e.addEventListener('pointerleave', () => opts.hover?.(null)); e.addEventListener('focus', () => opts.hover?.(o.id)); e.addEventListener('blur', () => opts.hover?.(null));
  }
  svg.addEventListener('click', ev => { // small offices on a phone: take the nearest one within a finger's width
    let id = ev.target.closest?.('.of')?.dataset.id; if (!id) { const m = svg.getScreenCTM(); if (!m) return; const x = (ev.clientX - m.e) / m.a, y = -(ev.clientY - m.f) / m.d; let bd = 18 / m.a; for (const o of offices) if (o.poly) { const d = edgeDist(o.poly, x, y); if (d < bd) { bd = d; id = o.id; } } } if (id) opts.pick?.(id);
  });
  svg.addEventListener('keydown', ev => { const id = ev.target.closest?.('.of')?.dataset.id; if (id && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); opts.pick?.(id); } });
  svg.append(furn);
  if (plan) {
    const fac = (plan.facade || []).filter(f => f.a && f.b && f.kind !== 'punched').map(f => `M${XY(f.a)}L${XY(f.b)}`).join(''), win = (plan.facade || []).filter(f => f.a && f.b && f.kind === 'punched').map(f => { const L = Math.hypot(f.b[0] - f.a[0], f.b[1] - f.a[1]) || 1, at = q => XY([f.a[0] + (f.b[0] - f.a[0]) * q / L, f.a[1] + (f.b[1] - f.a[1]) * q / L]); return (f.windows || []).map(w => `M${at(w.s0)}L${at(w.s1)}`).join(''); }).join('');
    svg.append(...wallPaths(plan.walls, plan.doors)); const green = o => o.kind === 'planter', sol = solidPath((plan.solids || []).filter(o => !green(o))), beds = solidPath((plan.solids || []).filter(green)), st = stairPath(plan.stairs), li = liftPath(plan.elevators), arcs = doorArcs(plan.doors);
    if (st) svg.append(s('path.p-thin', { d: st })); if (li) svg.append(s('path.p-thin', { d: li })); if (beds) svg.append(s('path.p-bed', { d: beds })); if (sol) svg.append(s('path.p-solid', { d: sol })); if (fac) svg.append(s('path.p-glass', { d: fac })); if (win) svg.append(s('path.p-glass', { d: win })); if (arcs) svg.append(arcs);
  }
  svg.append(top, text);
  // the streets, each on its side of the house, as on printed plans; north where the drawing leaves a corner free, else at the end of the strip below it
  svg.append(...streets(street, x0, y0, x1, y1, free ? 0 : 7.4 * u), free ? northArrow(...free, 2.6 * u) : northArrow(x1 - 2.6 * u, y0 - 3.4 * u, 1.7 * u));

  let mpp = .17; const names = offices.map(o => ({ o, at: o.poly ? spots(o.poly) : [] }));
  const zones = [], size = P => Math.abs(P.reduce((v, p, i) => { const q = P[(i + 1) % P.length]; return v + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2; // a lobby consists of many small rooms: its largest one is named, once per core
  for (const r of rooms.filter(r => /lobby|retail|terrace|balcony|mamad/.test(r.kind) && r.poly).sort((a, b) => size(b.poly) - size(a.poly))) { const c = heart(r.poly); if (r.kind !== 'lobby' || !zones.some(z => z.r.kind === 'lobby' && Math.hypot(z.at[0][0] - c[0], z.at[0][1] - c[1]) < 22)) zones.push({ r, at: spots(r.poly) }); }
  const posts = (plan?.solids || []).map(q => (q.poly ? bounds(q.poly) : q.c ? [q.c[0] - q.r, q.c[1] - q.r, q.c[0] + q.r, q.c[1] + q.r] : null)).filter(Boolean); // columns: no text on top of them
  const place = (at, P, w, h) => { const l = at.filter(p => fits(P, p[0], p[1], w, h)); return l.find(p => !clash(posts, p[0], p[1], w, h)) || l[0]; };
  function labels() {
    text.replaceChildren(); const L = px => px * mpp, big = mpp < .1, unit = big && names.every(({ o, at }) => !o.area || at.some(p => fits(o.poly, p[0], p[1], L(plate(o, true) + 8), L(29)))); svg.classList.toggle('big', big); // "m²" on every plate or on none
    for (const { o, at } of names) {
      if (!at.length) continue; const st = opts.state?.(o.id) || {}; if (big) { const g = tag(o, at, st, unit); text.append(g); marks.set(o.id, g); continue; }
      const a = num(o.area), sz = [12.5, 11], find = (w, h) => place(at, o.poly, L(w), L(h)), wn = String(o.no).length * sz[0] * .6, two = o.area ? find(Math.max(a.length * sz[1] * .6, wn) + 5, sz[0] + sz[1] + 4) : null, p = two || find(wn + 3, sz[0]) || at[0], g = s('g.lb', { 'data-id': o.id, class: `t${st.tint ?? offices.indexOf(o) % 3}`, transform: `translate(${f2(p[0])} ${f2(-p[1])})` });
      g.append(s('text.lb-no', { y: f2(L(two ? -sz[1] * .54 : 0)), style: { '--px': sz[0] } }, o.no)); if (two) g.append(s('text.lb-area', { y: f2(L(sz[0] * .6)), style: { '--px': sz[1] }, direction: 'ltr' }, a));
      if (st.mod) g.append(s('circle.lb-mod', { cx: f2(L(sz[0] * .62 * String(o.no).length * .62 + 6)), cy: f2(L(two ? -sz[1] * .52 - 3.5 : -3.5)), r: f2(L(2.4)) })); text.append(g); marks.set(o.id, g);
    }
    for (const { r, at } of zones) { const k = t(`room.${r.kind}`), name = (r.kind === 'terrace' && r.name_en && r[rtl() ? 'name_he' : 'name_en']) || (k.startsWith('room.') ? r.name_he || '' : k), w = L(name.length * 6.2 + 8); const p = place(at, r.poly, w, L(15)), q = !p && big && place(at, r.poly, L(15), w); if (p && r.kind === 'terrace' && clash(posts, p[0], p[1], w, L(15))) continue; if (p) text.append(s('text.lb-room', { x: f2(p[0]), y: f2(-p[1]), direction: rtl() ? 'rtl' : 'ltr' }, name)); else if (q) text.append(s('text.lb-room', { transform: `translate(${f2(q[0])} ${f2(-q[1])}) rotate(-90)`, direction: rtl() ? 'rtl' : 'ltr' }, name)); }
    if (big && G.door) { const { at: [x, y], n: [a, b] } = G.door, w = Math.abs(a) >= Math.abs(b), p = w ? [a < 0 ? x0 - L(11) : x1 + L(11), y] : [x, b < 0 ? y0 - L(11) : y1 + L(11)]; text.append(s('text.lb-room.side', { transform: `translate(${f2(p[0])} ${f2(-p[1])})${w ? ` rotate(${a < 0 ? -90 : 90})` : ''}`, direction: rtl() ? 'rtl' : 'ltr' }, t('lobbyEntrance'))); }
  }
  /** enlarged plan: a room tag – number box and area on a plate – where it hides the least furniture */
  const wide = o => 11 + String(o.no).length * 8.4, areaText = (o, unit) => (unit ? `${num(o.area)} ${t('m2')}` : num(o.area)), areaWide = (o, unit) => (o.area ? 12.5 + areaText(o, unit).length * (unit ? 6.5 : 7) : 0), plate = (o, unit) => wide(o) + areaWide(o, unit);
  function tag(o, at, st, unit) {
    const L = px => px * mpp, no = String(o.no), wn = wide(o), txt = o.area ? areaText(o, unit) : '', B = [...posts, ...blocks(opts.items?.(o.id), opts.sizes)], hh = 21, best = (w, m = 8) => { let b = null, bc = 1e9; at.forEach(([x, y], i) => { if (!fits(o.poly, x, y, L(w + m), L(hh + m))) return; const c = clash(B, x, y, L(w + 4), L(hh + 4)) + i * .002; if (c < bc) { bc = c; b = [x, y]; } }); return b; };
    let wa = areaWide(o, unit), p = best(wn + wa) || best(wn + wa, 1); if (!p) { wa = 0; p = best(wn) || at[0]; } const W2 = (wn + wa) / 2, r = rtl(), n0 = r ? W2 - wn : -W2, a0 = r ? -W2 : -W2 + wn, box = (x, w, cls) => s(`rect.${cls}`, { x: f2(L(x)), y: f2(L(-hh / 2)), width: f2(L(w)), height: f2(L(hh)) });
    return s('g.lb', { 'data-id': o.id, transform: `translate(${f2(p[0])} ${f2(-p[1])})` }, wa && box(a0, wa, 'tg-a'), box(n0, wn, 'tg-n'), s('text.lb-no', { x: f2(L(n0 + wn / 2)), y: f2(L(.8)), style: { '--px': 13.5 } }, no), wa && s('text.lb-area', { x: f2(L(a0 + wa / 2)), y: f2(L(.8)), style: { '--px': 12.5 }, direction: r ? 'rtl' : 'ltr' }, txt), st.mod && s('circle.lb-mod', { cx: f2(L(r ? -W2 : W2)), cy: f2(L(-hh / 2)), r: f2(L(4)) }));
  }
  function furnish() { furn.replaceChildren(); if (mpp >= .1) return; for (const o of offices) { const l = opts.items?.(o.id); if (l) furn.append(...wallPaths(l.walls, l.doors), ...furnLayer(furniture(l.items, opts.sizes))); } }
  function tint() { offices.forEach((o, i) => { const e = nodes.get(o.id); if (!e) return; const st = opts.state?.(o.id) || {}; e.setAttribute('class', `of t${st.tint ?? i % 3}${st.mod ? ' mod' : ''}${st.status ? ` s-${st.status}` : ''}${e.classList.contains('hot') ? ' hot' : ''}${e.classList.contains('sel') ? ' sel' : ''}`); }); }
  const fit = () => { const w = svg.clientWidth || svg.getBoundingClientRect().width; if (!w) return; const m = W / w; svg.style.setProperty('--mpp', m); if (Math.abs(m - mpp) / mpp > .02) { mpp = m; labels(); furnish(); paint(); } };
  let sel = null, hot = null; const paint = () => { for (const [id, e] of nodes) { e.classList.toggle('sel', id === sel); e.classList.toggle('hot', id === hot); e.setAttribute('aria-pressed', id === sel); } for (const [id, g] of marks) { g.classList.toggle('on', id === sel); } top.replaceChildren(...[sel, hot].filter((id, i, l) => id && nodes.has(id) && l.indexOf(id) === i).map(id => s(`path.${id === sel ? 'o-sel' : 'o-hot'}`, { d: nodes.get(id).getAttribute('d') }))); };
  const ro = new ResizeObserver(fit); ro.observe(svg); mpp = .172; svg.style.setProperty('--mpp', mpp); tint(); labels(); furnish();
  return { el: svg, nodes, ratio: W / H, refresh() { tint(); labels(); furnish(); paint(); }, select(id) { sel = id; paint(); }, hot(id) { if (hot === id) return; hot = id; paint(); }, destroy() { ro.disconnect(); } };
}

/** small drawing of one office with a fit-out */
export function fitThumb(office, layout, sizes, { w = 124, h = 98, pad = 6 } = {}) {
  const [x0, y0, x1, y1] = bounds(office.poly), m = Math.max((x1 - x0) / (w - 2 * pad), (y1 - y0) / (h - 2 * pad)), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  return s('svg.thumb', { viewBox: [cx - w * m / 2, -cy - h * m / 2, w * m, h * m].map(f2).join(' '), 'aria-hidden': 'true', style: { '--mpp': f2(m * 100) / 100 }, preserveAspectRatio: 'xMidYMid meet' }, s('path.th-floor', { d: ring(office.poly) }), ...(layout ? [...furnLayer(furniture(layout.items, sizes)), ...wallPaths(layout.walls, layout.doors)] : []), s('path.th-line', { d: ring(office.poly) }));
}

/** outline of a floor, optionally with its offices – strip preview */
export function miniPlan(plan, offices, hot) {
  const P = plan?.slab?.outer?.length ? plan.slab.outer : null, [x0, y0, x1, y1] = bounds(P, ...offices.map(o => o.poly)); if (x1 < x0) return null;
  return s('svg.mini', { viewBox: [x0 - .5, -y1 - .5, x1 - x0 + 1, y1 - y0 + 1].map(f2).join(' '), 'aria-hidden': 'true' }, P && s('path.m-slab', { d: ring(P) }), ...offices.map((o, i) => s(`path.m-of.t${i % 3}`, { d: ring(o.poly), class: o.id === hot ? 'on' : null })));
}

/** the small drawings show a house of about 70 × 47 m; others are drawn smaller or larger, in steps so that the usual size stays exactly as it is */
export const scaleOf = (w, h) => Math.max(.35, Math.round(Math.max(w / 71, h / 47) * 20) / 20);
/** the part of a line that lies in the picture 0 … w, 0 … h */
function clip([x0, y0], [x1, y1], w, h) { let a = 0, b = 1; for (const [p, d, m] of [[x0, x1 - x0, w], [y0, y1 - y0, h]]) { if (!d) { if (p < 0 || p > m) return ''; continue; } const q = -p / d, r = (m - p) / d; a = Math.max(a, Math.min(q, r)); b = Math.min(b, Math.max(q, r)); } return a < b ? `M${f2(x0 + (x1 - x0) * a)} ${f2(y0 + (y1 - y0) * a)}L${f2(x0 + (x1 - x0) * b)} ${f2(y0 + (y1 - y0) * b)}` : ''; }
/** where the camera stands and what it takes in, for the views menu */
export function keyPlan(shot, outline, inside) {
  const w = 96, h = 64, [bx0, by0, bx1, by1] = bounds(outline), k = scaleOf(bx1 - bx0, by1 - by0), off = inside ? 0 : 16 * k, { s: S, n: N, w: WW, e: E } = G.street, cx = (bx0 + bx1) / 2 + (S || N ? 0 : WW ? -off : E ? off : 0), cy = (by0 + by1) / 2 + (S ? -off : N ? off : 0), m = (inside ? .92 : 2.35) * k, X = (x, y) => [w / 2 + (x - cx) / m, h / 2 - (y - cy) / m];
  let e = X(shot.eye[0], shot.eye[1]); const l = X(shot.look[0], shot.look[1]), flat = Math.hypot(l[0] - e[0], l[1] - e[1]) < 2, a = Math.atan2(l[1] - e[1], l[0] - e[0]), half = Math.min(1.1, Math.atan(Math.tan((shot.fov || 50) * Math.PI / 360) * 1.6)), R = inside ? 30 : 46; e = [Math.min(w - 5, Math.max(5, e[0])), Math.min(h - 5, Math.max(5, e[1]))];
  const at = q => `${f2(e[0] + Math.cos(q) * R)} ${f2(e[1] + Math.sin(q) * R)}`, path = P => `M${P.map(p => X(...p).map(f2).join(' ')).join('L')}Z`, road = inside ? '' : G.kerbs.map(l => l.pts.slice(1).map((q, i) => clip(X(...l.pts[i]), X(...q), w, h)).join('')).join('');
  return s('svg.key', { viewBox: `0 0 ${w} ${h}`, 'aria-hidden': 'true' }, road && s('path.k-road', { d: road }), inside && s('path.k-bld', { d: path(outline) }), flat ? s('circle.k-cone', { cx: f2(e[0]), cy: f2(e[1]), r: 15 }) : s('path.k-cone', { d: `M${f2(e[0])} ${f2(e[1])}L${at(a - half)}A${R} ${R} 0 0 1 ${at(a + half)}Z` }), !inside && s('path.k-bld', { d: path(outline) }), shot.eye[2] > 40 * k && s('circle.k-air', { cx: f2(e[0]), cy: f2(e[1]), r: 5.4 }), s('circle.k-eye', { cx: f2(e[0]), cy: f2(e[1]), r: 2.4 }));
}

/** the office on its floor with the direction of one view */
export function viewGlyph(outline, office, view) {
  const [x0, y0, x1, y1] = bounds(outline), k = scaleOf(x1 - x0, y1 - y0), pad = 9 * k, a = G.toPlan(view.bearing) * Math.PI / 180, o = [view.eye?.[0], view.eye?.[1]].every(Number.isFinite) ? view.eye : heart(office.poly), R = 30 * k, at = q => XY([o[0] + Math.cos(q) * R, o[1] + Math.sin(q) * R]);
  return s('svg.vg', { viewBox: [x0 - pad, -y1 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad].map(f2).join(' '), 'aria-hidden': 'true' }, s('path.g-slab', { d: ring(outline) }), s('path.g-of', { d: ring(office.poly) }), s('path.g-cone', { d: `M${XY(o)}L${at(a + .55)}A${R} ${R} 0 0 1 ${at(a - .55)}Z` }));
}

/** ring with the glazed sides of an office marked, turned like the plan (the main front at the bottom) */
export function facesGlyph(bearings) {
  const r = 7.5, arc = b => { const a = G.toPlan(b) * Math.PI / 180, p = q => `${f2(10 + Math.cos(q) * r)} ${f2(10 - Math.sin(q) * r)}`; return `M${p(a + .62)}A${r} ${r} 0 0 1 ${p(a - .62)}`; };
  return s('svg.fg', { viewBox: '0 0 20 20', width: 20, height: 20, 'aria-hidden': 'true' }, s('circle.fg-ring', { cx: 10, cy: 10, r }), ...bearings.map(b => s('path.fg-on', { d: arc(b) })));
}
