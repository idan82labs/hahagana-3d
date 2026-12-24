// A piece of the south-west facade (true position and relief of the building) with rooms behind it, a balcony slot, a shop front, a terrace balustrade
// and the street it mirrors. GLB conventions of CONTRACT.md section 4; nodes with rt = 'proxy' are what the ray tracer sees.
import { Builder, root } from '../mat/scenes.js';
export const X0 = 23.95, MOD = 1.36, N = 12, STOREYS = 5, XE = X0 + MOD * N, FFL = i => 6.9 + 3.8 * (i - 1), H = 2.95, HS = 3.8, FRONT = .225, BACK = 8.6;
const L = i => 'L0' + i, ROOMS = [[15.62, X0 - .15], [X0, X0 + 4 * MOD], [X0 + 4 * MOD, X0 + 7 * MOD], [X0 + 7 * MOD, XE]];
let seed = 11; const rnd = () => ((seed = (Math.imul(seed, 1103515245) + 12345) >>> 0) / 4294967296);
/** glass pane from a to b (outside on the right), uv 0..1 */
export function pane(B, id, a, b, z0, z1, kind, office = 0, r = rnd()) { const w = Math.hypot(b[0] - a[0], b[1] - a[1]); B.quad(id, [...a, z0], [...b, z0], [...b, z1], [...a, z1], [[0, 0], [1, 0], [1, 1], [0, 1]], { pane: [w, z1 - z0, r, kind], office }); }
export const offices = () => { const o = []; for (let i = 1; i <= STOREYS; i++) ROOMS.forEach(([a, b], r) => o.push({ index: (i - 1) * 4 + r + 1, id: `${L(i)}-${r}`, level: L(i), area: (b - a) * 8, poly: [[a, r ? FRONT : 2.45], [b, r ? FRONT : 2.45], [b, BACK], [a, BACK]] })); return o; };

function furniture(f, x0, x1, y0, y1, o) {
  for (let x = x0 + .6; x + 1.6 < x1; x += 2.3) for (const y of [y0 + 1.1, y0 + 4.1]) {
    if (y + 1.6 > y1 || rnd() < .12) continue; const wood = rnd() < .55 ? 'wood_oak' : 'metal_white', k = { office: o }; f.box(wood, x, y, .72, x + 1.6, y + .8, .75, k); for (const [a, b] of [[.05, .05], [1.5, .05], [.05, .7], [1.5, .7]]) f.box('metal_black', x + a, y + b, 0, x + a + .05, y + b + .05, .72, k);
    f.box('metal_black', x + .5, y + .5, .92, x + 1.1, y + .53, 1.28, k); f.quad('screen_ui_white', [x + 1.09, y + .495, .93], [x + .51, y + .495, .93], [x + .51, y + .495, 1.27], [x + 1.09, y + .495, 1.27], [[0, 0], [1, 0], [1, 1], [0, 1]], k); f.box('metal_black', x + .78, y + .5, .75, x + .82, y + .54, .95, k);
    f.box('fabric_a', x + .55, y - .55, .42, x + 1.05, y - .08, .50, k); f.box('fabric_a', x + .57, y - .6, .52, x + 1.03, y - .54, .98, k); f.box('metal_black', x + .77, y - .34, .04, x + .83, y - .28, .42, k); f.box('metal_black', x + .5, y - .6, .04, x + 1.1, y - .02, .07, k);
  }
  if (x1 - x0 > 4) { f.box('wood_oak', x0 + .1, y1 - .5, 0, x0 + 2.2, y1 - .1, 2.1, { office: o }); for (let s = 0; s < 4; s++) f.box(['fabric_mustard', 'fabric_moss', 'plaster_white', 'fabric_terracotta'][s], x0 + .3 + s * .45, y1 - .56, .5 + .42 * (s % 3), x0 + .6 + s * .45, y1 - .5, .78 + .42 * (s % 3), { office: o }); }
  f.box('planter_concrete', x1 - .7, y0 + .5, 0, x1 - .35, y0 + .85, .5, { office: o }); f.sphere('grass_lawn', [x1 - .52, y0 + .68, .95], .42, 12, { office: o, tint: [.45, .7, .4] });
}
function storey(i) {
  const n = L(i), part = k => new Builder(`${n}/${k}`), f = part('floor'), w = part('walls'), c = part('ceiling'), l = part('lights'), u = part('furniture'), g = part('glass'), fr = part('frames'), sl = part('slab'), bal = part('balcony'), px = part('proxy');
  ROOMS.forEach(([x0, x1], r) => {
    const o = { office: (i - 1) * 4 + r + 1 }, y0 = r ? FRONT : 2.45, accent = ['wood_slats_panel', 'paint_accent', 'plaster_white', 'plaster_white'][(i + r) % 4]; f.flat(r === 2 ? 'carpet_grey' : 'floor_office', x0, y0, x1, BACK, 0, 1, { ...o, cell: 2 }); c.flat('ceiling_acoustic', x0, y0, x1, BACK, H, -1, { ...o, cell: 3 });
    w.wall(accent, [x1, BACK], [x0, BACK], 0, H, o); w.wall('plaster_white', [x0 + .05, BACK], [x0 + .05, y0], 0, H, o); w.wall('plaster_white', [x1 - .05, y0], [x1 - .05, BACK], 0, H, o);
    for (let y = y0 + 1.3; y < BACK - .8; y += 2.4) for (let x = x0 + 1.05; x < x1 - .9; x += 1.95) l.flat('lamp_office', x - .6, y - .14, x + .6, y + .14, H - .012, -1, o); furniture(u, x0 + .1, x1 - .1, y0, BACK, o.office);
  });
  f.flat('porcelain_corridor', 15.5, BACK + .1, XE, 11, 0, 1, { cell: 2 }); c.flat('ceiling_gypsum', 15.5, BACK + .1, XE, 11, H - .2, -1); w.wall('plaster_white', [XE, 11], [15.5, 11], 0, H); for (let x = 16; x < XE; x += 2.6) l.flat('lamp_common', x, 9.8, x + 1.2, 9.88, H - .21, -1);
  // curtain wall: fins 50 mm wide, 150 mm in front of the glass, interior frame 60 x 60 mm, spandrel 2.95 .. 3.80 as a shadow box
  for (let k = 0; k <= N; k++) {
    const x = X0 + k * MOD; fr.box('alu_white', x - .025, 0, .005, x + .025, .114, HS - .005); fr.box('alu_dark', x - .017, .114, .005, x + .017, .15, HS - .005); fr.box('alu_white', x - .03, .164, 0, x + .03, FRONT, H); px.box('alu_white', x - .025, 0, 0, x + .025, .15, HS);
    if (k === N) break; const r = ROOMS.findIndex(([a, b], q) => q && x + .5 > a && x + .5 < b), o = (i - 1) * 4 + r + 1, a = x + .013, b = x + MOD - .013;
    pane(g, 'glass_facade', [a, .15], [b, .15], .026, H - .009, 0, o); pane(g, 'glass_spandrel', [a, .15], [b, .15], H + .009, HS - .026, 1); pane(px, 'glass_facade', [x, .15], [x + MOD, .15], 0, H, 0, o); pane(px, 'glass_spandrel', [x, .15], [x + MOD, .15], H, HS, 1);
    fr.wall('spandrel_navy', [x, .217], [x + MOD, .217], H, HS); fr.wall('spandrel_navy', [x + .03, .217], [x + .03, .155], H, HS); fr.wall('spandrel_navy', [x + MOD - .03, .155], [x + MOD - .03, .217], H, HS); fr.flat('spandrel_navy', x + .03, .155, x + MOD - .03, .217, HS - .012, -1); fr.flat('spandrel_navy', x + .03, .155, x + MOD - .03, .217, H + .012, 1);
    for (const [z0, z1] of [[.005, .03], [HS - .03, HS - .005]]) fr.box('alu_white', x + .025, .04, z0, x + MOD - .025, .114, z1); fr.box('alu_dark', x + .017, .114, HS - .026, x + MOD - .017, .15, HS); fr.box('alu_dark', x + .017, .148, H - .01, x + MOD - .017, .165, H + .01); fr.box('alu_white', x + .03, .164, 0, x + MOD - .03, FRONT, .07); fr.box('alu_white', x + .03, .164, H - .062, x + MOD - .03, FRONT, H);
  }
  w.wall('plaster_white', [XE, FRONT], [X0, FRONT], H, HS - .35); sl.box('concrete_light', 15.3, 2.37, -.35, X0, 11.2, -.02); sl.box('concrete_light', X0, .23, -.35, XE, 11.2, -.02);
  // slot: glazing 2.35 m back, white piers, balcony slab with glass balustrade and downlights
  for (let k = 0; k < 6; k++) { const a = 15.62 + k * 1.355, o = (i - 1) * 4 + 1; pane(g, k === 3 ? 'glass_door' : 'glass_facade', [a + .03, 2.37], [a + 1.32, 2.37], .03, 2.35, k === 3 ? 5 : 0, o); pane(g, 'glass_facade', [a + .03, 2.37], [a + 1.32, 2.37], 2.4, H + .4, 0, o); fr.box('alu_white', a - .025, 2.35, 0, a + .025, 2.45, 3.4); fr.box('alu_white', a, 2.35, 2.35, a + 1.355, 2.45, 2.4); pane(px, 'glass_facade', [a, 2.37], [a + 1.355, 2.37], 0, 3.4, 0, o); }
  bal.box('fac_render', 15.3, -.02, -.35, 15.56, 2.5, HS - .35); bal.box('fac_render', 23.75, -.02, -.35, 23.93, 2.5, HS - .35); bal.box('plaster_white', 15.56, .12, -.35, 23.75, 2.36, -.02); bal.flat('deck_porcelain', 15.56, .12, 23.75, 2.36, -.012, 1, { cell: 2 }); px.box('fac_render', 15.3, -.02, -.35, 15.56, 2.5, HS - .35); px.box('fac_render', 23.75, -.02, -.35, 23.93, 2.5, HS - .35); px.box('plaster_white', 15.56, .12, -.35, 23.75, 2.36, -.02);
  for (let x = 16.6; x < 23.5; x += 1.6) { bal.flat('spot_warm', x - .035, 1.1, x + .035, 1.17, -.352, -1); px.flat('spot_warm', x - .035, 1.1, x + .035, 1.17, -.352, -1); }
  for (let k = 0; k < 4; k++) pane(g, 'glass_balustrade', [15.6 + k * 2.04, .2], [15.6 + k * 2.04 + 2.02, .2], -.1, 1.06, 3); bal.box('alu_dark', 15.56, .18, 1.06, 23.75, .22, 1.1); bal.box('alu_dark', 15.56, .16, -.02, 23.75, .24, .05);
  if (i === 1) { // terrace in front of the first floor
    bal.box('fac_render', X0 - .02, -1.7, -.42, XE + 1, -.001, -.02); bal.flat('deck_porcelain', X0, -1.68, XE + 1, 0, -.012, 1, { cell: 2 }); px.box('fac_render', X0 - .02, -1.7, -.42, XE + 1, -.001, -.02); for (let k = 0; k < 9; k++) pane(g, 'glass_balustrade', [X0 + k * 2, -1.6], [X0 + k * 2 + 1.985, -1.6], .03, 1.04, 3); bal.box('alu_dark', X0, -1.62, 1.04, XE + 1, -1.58, 1.08); }
  for (const x of [15.42, 23.84]) { fr.box('led_white', x - .015, -.045, -.35, x + .015, -.02, HS - .35); px.box('led_white', x - .015, -.045, -.35, x + .015, -.02, HS - .35); }
  return root(f.node(), w.node(), c.node(), l.node(), u.node(), g.node(), fr.node(), sl.node(), bal.node(), px.node({ rt: 'proxy' }));
}
function groundFloor() { // shops: clear glass 4 mullions wide, transom, sign band
  const part = k => new Builder(`L00/${k}`), f = part('floor'), w = part('walls'), c = part('ceiling'), l = part('lights'), u = part('furniture'), g = part('glass'), fr = part('frames'), px = part('proxy');
  f.flat('bld_stone_floor', 15.3, .1, XE + 1, 9, 0, 1, { cell: 2 }); c.flat('ceiling_gypsum', 15.3, .25, XE + 1, 9, 4.6, -1, { cell: 3 }); w.wall('wood_slats_panel', [XE + 1, 9], [15.3, 9], 0, 4.6); w.wall('plaster_white', [15.35, 9], [15.35, .2], 0, 4.6); w.wall('plaster_white', [XE + .95, .2], [XE + .95, 9], 0, 4.6);
  for (let x = 16.5; x < XE; x += 2.2) for (const y of [1.6, 4, 6.5]) l.flat('lamp_retail', x - .09, y - .09, x + .09, y + .09, 4.585, -1); for (let x = 17; x < XE; x += 5.5) { l.flat('led_warm', x, 8.6, x + 3.6, 8.68, 4.3, -1); u.box('wood_oak', x, 3.2, 0, x + 2.2, 4, .95); u.box('metal_black', x + .1, 1.4, 0, x + .8, 2.1, .74); u.box('fabric_mustard', x + 1.3, 1.5, .4, x + 1.8, 2, .5); u.box('plaster_white', x + 2.8, 7.4, 0, x + 4.6, 8, 2.2); for (let s = 0; s < 3; s++) u.box(['fabric_terracotta', 'fabric_moss', 'wood_oak'][s], x + 2.9 + s * .55, 7.3, .5 + s * .5, x + 3.3 + s * .55, 7.42, .8 + s * .5); }
  for (let k = 0; k < 7; k++) { const a = 15.62 + k * 3.55, b = a + 3.55; for (let q = 0; q < 2; q++) { const x = a + q * 1.775; pane(g, 'glass_retail', [x + .025, .14], [x + 1.75, .14], .06, 3.88, 2); pane(px, 'glass_retail', [x, .14], [x + 1.775, .14], 0, 4.8, 2); fr.box('alu_dark', x - .02, .06, 0, x + .02, .2, 4.8); } pane(g, 'glass_retail', [a + .025, .14], [b - .025, .14], 3.95, 4.78, 2); fr.box('alu_dark', a, .06, 3.88, b, .2, 3.95); fr.box('alu_dark', a, .06, 0, b, .2, .06); }
  fr.box('fac_render', 15.3, -.06, 4.81, XE + 1, .3, 5.88); px.box('fac_render', 15.3, -.06, 4.81, XE + 1, .3, 5.88); fr.box('sign_white', 26, -.09, 5.1, 29.5, -.06, 5.55); px.box('sign_white', 26, -.09, 5.1, 29.5, -.06, 5.55); fr.box('led_warm', 15.3, -.08, 5.9, XE + 1, -.05, 5.93); px.box('led_warm', 15.3, -.08, 5.9, XE + 1, -.05, 5.93); fr.box('alu_dark', 15.3, .05, 5.88, XE + 1, .3, 6.5);
  return root(f.node(), w.node(), c.node(), l.node(), u.node(), g.node(), fr.node(), px.node({ rt: 'proxy' }));
}
/** everything the facade mirrors. The same boxes serve as picture and as proxies */
function street() {
  const g = new Builder('site/ground'), b = new Builder('site/city'), l = new Builder('site/lamps'), gl = new Builder('site/glass'), px = new Builder('site/proxy'), box = (id, ...a) => { b.box(id, ...a); px.box(id, ...a); };
  g.flat('paver_plaza', -30, -12, 100, 0, -.01, 1, { cell: 6 }); g.box('granite_steps', -30, -12.7, -.9, 100, -12, -.45); g.box('curb_stone', -30, -16, -1.05, 100, -15.8, -.9); g.flat('paver_grey', -30, -15.8, 100, -12.7, -.9, 1, { cell: 6 }); g.flat('asphalt', -160, -32, 260, -16, -1.05, 1, { cell: 10 }); g.flat('paver_grey', -160, -36, 260, -32, -.92, 1, { cell: 8 }); g.flat('grass_lawn', -160, -200, 260, -36, -1, 1, { cell: 20 });
  for (let x = -60; x < 140; x += 6) g.flat('paint_white', x, -24.08, x + 3, -23.92, -1.045, 1);
  const wall = ['concrete_light', 'fac_render', 'plaster_white', 'clad_rear'], windows = (x0, x1, y, z0, z1) => { for (let z = z0; z < z1; z += 3.1) for (let x = x0 + 1; x < x1 - 1.6; x += 2.9) { const id = rnd() < .28 ? 'window_lit' : 'spandrel_navy'; b.wall(id, [x + 1.4, y], [x, y], z, z + 1.35); px.wall(id, [x + 1.4, y], [x, y], z, z + 1.35); } };
  [[-34, -14, 10.5], [-10, 8, 13.6], [13, 25, 7.4], [30, 52, 16.7], [57, 73, 10.4], [78, 99, 19.8]].forEach(([x0, x1, h], i) => { const y = -44 - 7 * ((i * 5) % 3); box(wall[i % 4], x0, y - 13, -1, x1, y, h); box('concrete_light', x0 - .3, y - 13.3, h, x1 + .3, y + .3, h + .35); windows(x0, x1, y + .02, .6, h - 1.6); box('concrete_light', x0 + 3, y - 8, h, x0 + 6, y - 5, h + 2.6); });
  const tree = (x, y, h, r) => { box('wood_oak', x - .12, y - .12, -1, x + .12, y + .12, h - r); for (let i = 0; i < 6; i++) { const a = i * 2.4 + x, d = i ? r * .55 : 0, s = r * (i ? .62 : .8), c = [x + Math.cos(a) * d, y + Math.sin(a) * d, h - r * .3 + (i % 3) * r * .3], o = { tint: [.55 + .1 * (i % 3), .75, .45] }; b.sphere('grass_lawn', c, s, 14, o); px.sphere('grass_lawn', c, s, 8, o); } };
  for (const [x, y, h, r] of [[-6, -14, 7, 2.2], [9, -34, 9, 3], [20, -14, 6.4, 2], [27, -34, 8, 2.8], [37, -14.2, 7.2, 2.3], [45, -34.4, 10, 3.2], [55, -14, 6.6, 2.1], [66, -34, 9, 3]]) tree(x, y, h, r);
  const lamps = []; for (let x = -16; x < 90; x += 21) for (const [y, s] of [[-15.4, -1], [-32.6, 1]]) { const q = x + (s > 0 ? 10.5 : 0); box('metal_black', q - .06, y - .06, -.9, q + .06, y + .06, 8); box('metal_black', q - .05, Math.min(y, y + s * 1.8), 7.92, q + .05, Math.max(y, y + s * 1.8), 8); l.flat('streetlamp_lens', q - .14, y + s * 1.5 - .28, q + .14, y + s * 1.5 + .28, 7.9, -1); px.flat('streetlamp_lens', q - .14, y + s * 1.5 - .28, q + .14, y + s * 1.5 + .28, 7.9, -1); lamps.push({ x: q, y: 7.9, z: -(y + s * 1.5), ground: -1.05 }); }
  const car = (x, y, id, dir) => { const s = dir, a = Math.min(x, x + s * 4.4), e = Math.max(x, x + s * 4.4), z = -1.05; box(id, a, y, z + .28, e, y + 1.78, z + .82); box('metal_black', a + .1, y + .1, z, e - .1, y + 1.68, z + .3); box(id, Math.min(x + s * 1.1, x + s * 3.5), y + .16, z + 1.36, Math.max(x + s * 1.1, x + s * 3.5), y + 1.62, z + 1.42); const c0 = Math.min(x + s * .8, x + s * 3.8), c1 = Math.max(x + s * .8, x + s * 3.8);
    for (const [p, q] of [[[c0, y + .12], [c1, y + .12]], [[c1, y + 1.66], [c0, y + 1.66]], [[c1, y + .12], [c1, y + 1.66]], [[c0, y + 1.66], [c0, y + .12]]]) { pane(gl, 'glass_car', p, q, z + .82, z + 1.38, 6); px.wall('metal_black', p, q, z + .82, z + 1.38); }
    for (const w of [y + .14, y + 1.34]) { const f = s > 0 ? [[e + .005, w], [e + .005, w + .3]] : [[a - .005, w + .3], [a - .005, w]], r = s > 0 ? [[a - .005, w + .3], [a - .005, w]] : [[e + .005, w], [e + .005, w + .3]]; for (const B of [b, px]) { B.wall('headlight', ...f, z + .52, z + .66); B.wall('taillight', ...r, z + .55, z + .72); } } };
  [[-8, -19.5, 'car_paint_white', 1], [4, -19.5, 'car_paint_grey', 1], [18, -19.4, 'car_paint_red', 1], [31, -19.6, 'car_paint_silver', 1], [48, -19.5, 'car_paint_blue', 1], [2, -28.6, 'car_paint_black', -1], [22, -28.5, 'car_paint_white', -1], [40, -28.6, 'car_paint_red', -1], [62, -28.5, 'car_paint_grey', -1]].forEach(a => car(...a));
  px.flat('paver_plaza', -30, -12, 100, 0, 0, 1); px.flat('asphalt', -160, -32, 260, -12, -1, 1); px.flat('grass_lawn', -160, -200, 260, -32, -1, 1);
  return { object: root(g.node(), b.node(), l.node(), gl.node(), px.node({ rt: 'proxy' })), lamps };
}
/** wall behind and above the section, so that nobody looks through the building */
function rest() { const b = new Builder('site/mass'), px = new Builder('site/massproxy'); for (const B of [b, px]) { B.box('clad_rear', 15.3, 11.2, 0, XE, 11.5, FFL(STOREYS + 1)); B.box('concrete_light', 15.3, .1, FFL(STOREYS + 1) - .35, XE, 11.5, FFL(STOREYS + 1) + .1); B.box('clad_rear', XE, .23, 6.5, XE + .3, 11.5, FFL(STOREYS + 1)); } return root(b.node(), px.node({ rt: 'proxy' })); }

/** opts: real = true: no synthetic facade (the caller adds the GLB files), rooms = false: empty floors */
export function build(ctx, opts = {}) {
  const out = [], add = (o, y = 0, p = {}) => { const r = ctx.materials.prepare(o, p); r.object.position.y = y; r.object.updateMatrixWorld(true); ctx.scene.add(r.object); out.push(r); return r; };
  if (!opts.real) { for (let i = 1; i <= STOREYS; i++) add(storey(i), FFL(i)); add(groundFloor()); add(rest()); }
  const s = street(); add(s.object); ctx.materials.addStreetLamps(s.lamps);
  return { parts: out, proxies: out.flatMap(r => r.proxies) };
}
