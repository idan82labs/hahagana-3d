// What the hierarchy has to know about a material (RtBuilder in engine/crates/rt-wasm/src/bind.rs)
export const TWO_SIDED = 1, FOLIAGE = 2, GLASS = 4, UNIT_UV = 8, PAINT = 16, LAMP = 32, BLADES = 64, SKIP = 128; // for worker.js only: PAINT, the colour comes from the variant of the instance; BLADES, leaves modelled one by one, not cards that need holes. Skin and hair come from an atlas like leaves, but they are none
/** lamps do not stop shadow rays, so that these can aim at the middle of a luminaire; screens and signs do */
const LAMPS = ['office', 'common', 'retail', 'facade', 'street'];
/** size of the material table: 10 bits per triangle pair, the last 8 rows are the car colours, one per variant. Later materials borrow the most similar row (aliases in tables.js) */
export const PAINT_ROW = 1024 - 8, PAINTS = [[.80, .81, .80], [.0055, .006, .007], [.055, .062, .07], [.42, .44, .46], [.013, .042, .12], [.26, .012, .014], [.46, .40, .31], [.012, .05, .032]], FLAT_PAINT = [0, 1, 5]; // as in glsl/uber_surface.glsl.js
/** Leaves: their rows in the table are LEAF times as bright as the material and the tints of their corners that much darker, because a tint cannot be brighter than white, and a lavender is more purple than the mean of its atlas (dye() in worker.js) */
export const LEAF = 4;
/** table of the lamps of a floor: squares of 2 m from the corner of the building (B 0, 0), as many as cover it: index.js puts the numbers of the house on show in here (the worker gets them with every floor) */
export const SQUARES = [36, 20];
/** panes that stop a reflection ray: they mirror or are dark behind. Balustrades, partitions, doors and glass objects are left out, a ray goes straight through */
const SOLID_GLASS = /^glass_(facade|spandrel|retail|car)$/;
export const glassKind = id => (id === 'glass_spandrel' || id === 'glass_car' ? 1 : id === 'glass_retail' ? 2 : 0); // argument of glassFar()
/** drawn by the glass pass; everything else with glass in its name (bottles, windows of neighbours) is an opaque material */
export const isPane = (id, d) => /^glass_/.test(id) || !!d?.flags?.includes('glass');
/** id and entry of data/materials.json -> byte */
export function rowFlags(id, d) {
  const f = d?.flags || [], leaf = f.includes('foliage') && !f.includes('skin'), glass = isPane(id, d); let r = 0;
  if (leaf || f.includes('two_sided')) r |= TWO_SIDED; if (leaf) r |= id === 'fol_indoor' ? FOLIAGE | BLADES : FOLIAGE; if (glass) r |= SOLID_GLASS.test(id) ? GLASS : SKIP; if (d?.atlas) r |= UNIT_UV; if (d?.slot === 'paint' || id === 'car_paint') r |= PAINT; if (LAMPS.includes(d?.emit?.channel)) r |= LAMP; return r;
}
/** when the passes of this folder draw: phones have one pass for the whole scene, so nothing may come between its parts */ export const stageOf = ctx => (ctx.quality?.lean ? 'afterTAA' : 'afterOpaque');
