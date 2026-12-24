// What the hierarchy has to know about a material (RtBuilder in engine/crates/rt-wasm/src/bind.rs)
export const TWO_SIDED = 1, FOLIAGE = 2, GLASS = 4, UNIT_UV = 8, PAINT = 16, SKIP = 128; // PAINT is for worker.js only: the colour comes from the variant of the instance
/** rows of the first texture row that hold the car colours, one per variant; material ids stay below */
export const PAINT_ROW = 504, PAINTS = [[.80, .81, .80], [.0055, .006, .007], [.055, .062, .07], [.42, .44, .46], [.013, .042, .12], [.26, .012, .014], [.46, .40, .31], [.012, .05, .032]], FLAT_PAINT = [0, 1, 5]; // as in glsl/uber_surface.glsl.js
/** panes that stop a reflection ray: they mirror or are dark behind. Balustrades, partitions, doors and glass objects are left out, a ray goes straight through */
const SOLID_GLASS = /^glass_(facade|spandrel|retail|car)$/;
export const glassKind = id => (id === 'glass_spandrel' || id === 'glass_car' ? 1 : id === 'glass_retail' ? 2 : 0); // argument of glassFar()
/** id and entry of data/materials.json -> byte */
export function rowFlags(id, d) {
  const f = d?.flags || [], leaf = f.includes('foliage'), glass = f.includes('glass') || /^glass_|_glass_/.test(id); let r = 0;
  if (leaf || f.includes('two_sided')) r |= TWO_SIDED; if (leaf) r |= FOLIAGE; if (glass) r |= SOLID_GLASS.test(id) ? GLASS : SKIP; if (d?.atlas) r |= UNIT_UV; if (d?.slot === 'paint' || id === 'car_paint') r |= PAINT; return r;
}
