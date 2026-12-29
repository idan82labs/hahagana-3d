// The building in the shaders: which storey is what, heights, the grid of its facade, stairwells, the lamps of its balconies. Uniforms, never constants or #defines: one pack of translated programs (assets/wg) serves every building.
// The values stand in G and come from src/core/house.js and the plans (furnish()). A shader that wants them puts HOUSE in front of its own text; COMMON does not hold them, so the programs that need none keep their text.
import * as THREE from 'three';
import { G } from '../globals.js';
const v4 = (...a) => new THREE.Vector4(...a), list = (n, f) => Array.from({ length: n }, f), r3 = x => Math.round(x * 1000) / 1000;
/** rows of lamps in soffits of balconies, boxes of stairwells that the uniforms have room for */
export const ROWS = 6, WELLS = 4; const NONE = [1e6, 1e6, -1e6, -1e6], fill = (u, rows, none) => u.value.forEach((v, i) => v.set(...(rows[i] || none)));
G.uHouseAt = { value: v4(0, 1, 10, 11) }; G.uHouseRise = { value: v4(6.9, 3.8, .26316, .184) }; G.uHouseBay = { value: v4(1.36, 1.334, 2.95, .157) }; G.uHousePane = { value: v4(1.483, 2.915, 3.366, .815) };
G.uHouseTown = { value: v4(.35, .35, .35, .35) }; G.uHouseTop = { value: 12 }; /* only the glass wants to know them (glass_shade.glsl.js, mirrorEnv) */ G.uHouseGrid = { value: v4(4, 4, 2, 0) }; G.uHouseWell = { value: list(WELLS, () => v4(...NONE)) }; G.uHouseStairs = { value: list(WELLS, () => v4(...NONE)) };
G.uDeckRow = { value: list(ROWS, () => v4()) }; G.uDeckOut = { value: list(ROWS, () => v4(0, -1, 0, 0)) }; G.uDeckBox = { value: list(ROWS, () => v4()) }; G.uDeckOn = { value: list(ROWS, () => v4()) };

export const HOUSE = /* glsl */`
#ifndef HOUSE_GLSL
#define HOUSE_GLSL
uniform ivec4 uHouseAt;    // places in the list of storeys: ground floor, lowest office floor, highest storey with rooms, roof; -9: there is none
uniform vec4 uHouseRise;   // floor of the first storey above the ground (up to there the glass is that of the shops), from floor to floor, y * z + w = storeys, whole numbers at the floors
uniform vec4 uHouseBay;    // facade: from post to post, width of the pane between them, free height of the rooms, how far the glass stands behind the outline: fins and frames in front of it belong to the outside (STATUS .157; measured: tower .150, gaskets to .164, punched windows .225)
#endif
`;
/** places of the table of offices on the plan, cells of half a metre (glass.js, uPlanTex): cell = floor(p * z) + xy */
export const GRID = `
#ifndef HOUSE_GRID
#define HOUSE_GRID
uniform vec4 uHouseGrid;
#endif
`;

/** everything that the shaders have to know about this building. light: `light` of building.json: what no plan says */
export function furnish(house, plans = {}) {
  const { at } = house, none = i => (i < 0 ? -9 : i), c = house.ceiling, S = house.storeyH, bay = house.bay(plans);
  G.uHouseAt.value.set(none(at.ground), at.first, at.last, none(at.roof)); G.uHouseRise.value.set(house.edge, S, +(1 / S).toFixed(5), r3(Math.max(at.ground, 0) + 2 - house.edge / S)); G.uHouseBay.value.set(bay.module, r3(bay.module - .026), c, bay.glass);
  G.uHousePane.value.set(r3(c / 2 + .008), r3(c - .035), r3((c + S) / 2 - .009), r3(S - c - .035)); // the two panes of a storey between their gaskets: middle and height of the window, the same of the one before the slab
  const T = house.facts.place?.town || {}; G.uHouseTown.value.set(...(T.share || [.35, .35, .35, .35])); G.uHouseTop.value = T.top || 12;
  const t = house.fit({ x: -2, y: -2, cell: .5, w: 160, h: 88 }, 1.5, true); G.uHouseGrid.value.set(Math.round(-t.x / t.cell), Math.round(-t.y / t.cell), 1 / t.cell, 0); // glass.js fills the table with the same numbers
  const W = house.wells(plans), by = {}; for (const w of W) { const b = by[w.id] ||= [...w.box]; w.box.forEach((v, i) => { b[i] = i < 2 ? Math.min(b[i], v) : Math.max(b[i], v); }); } fill(G.uHouseWell, Object.values(by), NONE); climb(house, plans, -1);
  const R = (house.facts.light?.balconies || []).slice(0, ROWS), mask = l => (l || []).reduce((m, id) => { const i = house.byId[id]?.i; return i === undefined ? m : m | 1 << i; }, 0), span = (q, x, y) => { const d = q.map(p => p[0] * x + p[1] * y); return [Math.min(...d), Math.max(...d)]; };
  fill(G.uDeckRow, R.map(r => [...r.at, ...r.step]), [0, 0, 1, 0]); fill(G.uDeckOut, R.map(r => [...r.out, ...span(r.deck, ...r.out)]), [0, -1, 1, 0]); fill(G.uDeckBox, R.map(r => [...span(r.deck, -r.out[1], r.out[0]), r.n, r.z]), [1, 0, 1, 1]); fill(G.uDeckOn, R.map(r => [mask(r.levels), r.lit ? mask(r.lit) : mask(r.levels), 0, 0]), [0, 0, 0, 0]);
}
/** stairwells of the storey that the eye is on: the rays leave what they meet there without a window */
export function climb(house, plans, level) { const id = house.levels[Math.max(level, 0)]?.id; fill(G.uHouseStairs, house.wells(plans).filter(w => !w.levels || w.levels.includes(id)).map(w => w.box), NONE); }
