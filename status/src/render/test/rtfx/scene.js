// Two small places for judging ray-traced light: a wet street in front of lit shops, and a hall on level 5 with polished floors behind a window wall. Building frame (z up), names decide what the ray tracer does with a node.
import * as THREE from 'three';
import { Builder, root } from '../mat/scenes.js';
export const VIEWS = {
  street: [[30, -30, .55], [30.5, 0, 1.1], 46], low: [[24, -22, -.45], [31, -2, 1.2], 50], kerb: [[22, -17.5, .1], [27, -9, -.6], 48], car: [[17.4, -24.6, .3], [20.8, -19.4, -.5], 48], above: [[30, -34, 7], [30, -8, -1], 44],
  // level 5, floor at z = 22.1
  hall: [[27, 9.6, 23.9], [36, 1.2, 22.8], 58], floor: [[31, 7, 23.1], [34, .6, 22.45], 50], mullions: [[34, 5.2, 22.95], [34, .2, 22.3], 46], desks: [[38.5, 8.6, 23.8], [42.4, 4.4, 22.7], 50], lift: [[30.2, 6.2, 23.8], [27.6, 10.9, 23.5], 50],
};
/** ?film=1: the wet street as one closed, even film of water. For comparisons with the path tracer, which knows no puddles */
export const FILM = { asphalt: { coat: .9, coatRough: .06, flags: ['stochastic'] }, paver_plaza: { coat: .6, coatRough: .12, flags: [] }, paver_grey: { coat: .6, coatRough: .12, flags: [] } };
/** a plain car, s = 1: drives towards +x */
function car(b, x, y, s, paint) {
  const z = -1.05, blob = (id, cx, cz, rx, ry, rz) => { const g = new THREE.SphereGeometry(1, 48, 24), P = g.attributes.position, N = g.attributes.normal; for (let i = 0; i < P.count; i++) { const v = [P.getX(i), P.getY(i), P.getZ(i)].map(q => Math.sign(q) * Math.abs(q) ** .45), n = [Math.sign(v[0]) * Math.abs(v[0]) ** 3.4 / rx, Math.sign(v[1]) * Math.abs(v[1]) ** 3.4 / rz, Math.sign(v[2]) * Math.abs(v[2]) ** 3.4 / ry], l = Math.hypot(...n) || 1; P.setXYZ(i, v[0] * rx, v[1] * rz, v[2] * ry); N.setXYZ(i, n[0] / l, n[1] / l, n[2] / l); } b.geometry(id, g, [x + cx * s, y, z + cz]); };
  blob(paint, 0, .62, 2.2, .88, .36); blob('window_dark', -.2, 1.08, 1.25, .74, .32); blob(paint, -.25, 1.36, .85, .66, .06);
  for (const [wx, wy] of [[1.35, .8], [1.35, -.8], [-1.35, .8], [-1.35, -.8]]) { const g = new THREE.CylinderGeometry(.33, .33, .2, 32); g.rotateX(Math.PI / 2); b.geometry('car_trim', g, [x + wx, y + wy, z + .33]); }
  for (const wy of [.6, -.6]) { b.box('headlight', x + s * 2.16 - .05, y + wy - .16, z + .62, x + s * 2.16 + .05, y + wy + .16, z + .74); b.box('taillight', x - s * 2.16 - .05, y + wy - .18, z + .66, x - s * 2.16 + .05, y + wy + .18, z + .76); }
}
export function street(ctx) {
  const g = new Builder('site/ground'), b = new Builder('shops/walls'), l = new Builder('shops/lights'), gl = new Builder('shops/glass'), t = new Builder('shops/trim'), p = new Builder('shops/posts'), R = { rt: 'self' };
  g.flat('asphalt', -40, -40, 100, -13.5, -1.05, 1, { cell: 8 }); g.box('curb_stone', -40, -13.5, -1.2, 100, -13.25, -.9); g.flat('paver_grey', -40, -13.25, 100, -6, -.9, 1, { cell: 8 }); g.box('granite_steps', -40, -6, -.9, 100, -5.6, -.45); g.box('granite_steps', -40, -5.6, -.9, 100, -5.2, 0); g.flat('paver_plaza', -40, -5.2, 100, 0, 0, 1, { cell: 8 }); g.flat('grass_lawn', -40, -60, 100, -40, -1.1, 1, { cell: 8 });
  for (let x = -.8; x < 80; x += 8) g.box('marking_white', x, -26.6, -1.05, x + 3, -26.45, -1.044);
  for (let x = 0, i = 0; x < 68; x += 6, i++) { b.wall(['window_lit', 'plaster_white', 'window_lit', 'paint_accent'][i % 4], [x + 6, 5], [x, 5], .9, 3.2); b.wall('plaster_white', [x + 6, 5.01], [x, 5.01], 0, 4); l.flat('lamp_retail', x + .6, 1.2, x + 5.4, 2.4, 3.9, -1); gl.wall('glass_retail', [x + .1, 0], [x + 5.9, 0], .05, 3.9, { pane: [5.8, 3.9, .3 + i * .05, 2] }); b.box('steel_clad_column', x - .25, .4, 0, x + .25, .9, 5); }
  b.flat('porcelain_corridor', 0, 0, 68, 5, .01, 1, { cell: 4 }); b.flat('ceiling_gypsum', 0, .2, 68, 5, 4, -1); b.box('alu_dark', -.1, -.2, 4.7, 68.1, .1, 5.8); t.box('led_warm', -.1, -.24, 5.82, 68.1, -.2, 5.86); b.box('clad_rear', 0, 0, 6, 68, 20, 44); b.box('spandrel_navy', 0, -.05, 6.1, 68, .02, 44);
  for (let x = 4, i = 0; x < 60; x += 14, i++) t.box(['sign_white', 'sign_exit_green', 'sign_white', 'taillight'][i % 4], x, -.26, 5, x + 3, -.21, 5.5);
  for (let x = 14; x < 50; x += 2) p.box('metal_black', x, -12.9, -.9, x + .09, -12.81, .05);
  for (const x of [12, 30, 48]) { p.box('steel_painted_dark', x, -14, -1.05, x + .14, -13.86, 7); p.box('steel_painted_dark', x, -17, 6.9, x + .14, -13.86, 7.02); t.box('streetlamp_lens', x - .12, -17.4, 6.86, x + .26, -16.7, 6.9); }
  const k = new Builder('shops/cars'); car(k, 21, -19.4, 1, 'car_paint_red'); car(k, 34, -22.6, -1, 'car_paint_silver'); car(k, 45, -19.3, 1, 'car_paint_black');
  ctx.materials.addStreetLamps?.([12, 30, 48].map(x => ({ x: x + .07, y: 6.88, z: 17.05, ground: -1.05, cd: 6 })));
  return [root(g.node(), b.node(R), l.node(R), gl.node(R), t.node(R), p.node(R), k.node(R))];
}
/** the lamps of the hall fill only a part of level 5: the average bounce light is worked out for this room and not for the whole floor. Call it when the lamp maps are ready */
export function hallRoom(light, row, H = 3.25) { const m = light.rooms[row], A = 35.8 * 10.85; if (!m || m.area < A * 1.01) return; m.lamp *= m.area / A; m.area = A; m.wall = 2 * (35.8 + 10.85) * H; light.invalidate(); }
export function hall(ctx) {
  const L = 'L05', H = 3.25, f = new Builder(L + '/floor'), w = new Builder(L + '/walls'), c = new Builder(L + '/ceiling'), l = new Builder(L + '/lights'), gl = new Builder(L + '/glass'), fr = new Builder(L + '/frames');
  f.flat('bld_floor_polished', 24.2, .15, 36, 11, 0, 1, { cell: 2 }); f.flat('lobby_marble', 36, .15, 48, 11, 0, 1, { cell: 2 }); f.flat('floor_office', 48, .15, 60, 11, 0, 1, { cell: 2 }); c.flat('ceiling_acoustic', 24.2, .15, 60, 11, H, -1);
  w.wall('plaster_white', [24.2, 11], [60, 11], 0, H); w.wall('wood_walnut', [24.2, .15], [24.2, 11], 0, H); w.wall('plaster_white', [60, 11], [60, .15], 0, H); w.box('steel_brushed', 26.4, 10.94, 0, 28.6, 10.99, 2.3); w.box('sign_blue', 31, 10.94, 1, 33, 10.99, 2.2);
  for (const x of [32, 40]) w.box('concrete_light', x - .3, 4.7, 0, x + .3, 5.3, H); w.box('metal_black', 29, 3, 0, 29.05, 3.05, 1.1); w.box('metal_black', 29.4, 3, 0, 29.43, 3.03, 1.1); w.box('metal_black', 29.7, 3, 0, 29.71, 3.01, 1.1); w.box('laminate_white', 28.8, 2.8, 1.1, 30, 3.4, 1.13);
  for (let y = 1.7; y < 10.5; y += 2.6) for (let x = 25.6; x < 59; x += 2.8) l.flat('lamp_common', x - .6, y - .08, x + .6, y + .08, H - .012, -1);
  for (let x = 24; x < 60; x += 1.355) { gl.wall('glass_facade', [x, 0], [x + 1.3, 0], .03, H, { pane: [1.3, H, .5, 0] }); fr.box('alu_dark', x - .025, -.06, -.1, x + .025, .12, H + .5); }
  fr.box('alu_dark', 24, -.06, 1.05, 60, .1, 1.1);
  const at = (asset, items) => ctx.instancer?.add({ asset, items, level: 5 }); at('desk_bench', [[42, 3, 0, 0], [42, 5.2, 0, 180]]); at('chair_task', [[41.6, 2.1, 0, 20], [42.7, 6.1, 0, 170], [44, 2.2, 0, -30]]); at('lobby_armchair', [[34, 8.6, 0, 200]]); at('coffee_table_organic', [[33.2, 7.4, 0, 0]]); at('plant_ficus', [[30.6, 9.8, 0, 0]]);
  return [root(f.node(), w.node(), c.node(), l.node(), gl.node(), fr.node())];
}
