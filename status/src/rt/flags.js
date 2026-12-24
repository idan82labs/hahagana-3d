// What the hierarchy has to know about a material (RtBuilder in engine/crates/rt-wasm/src/bind.rs)
export const TWO_SIDED = 1, FOLIAGE = 2, GLASS = 4, UNIT_UV = 8, SKIP = 128;
/** panes that stop a reflection ray: they mirror or are dark behind. Balustrades, partitions, doors and glass objects are left out, a ray goes straight through */
const SOLID_GLASS = /^glass_(facade|spandrel|retail|car)$/;
/** id and entry of data/materials.json -> byte */
export function rowFlags(id, d) {
  const f = d?.flags || [], leaf = f.includes('foliage'), glass = f.includes('glass') || /^glass_|_glass_/.test(id); let r = 0;
  if (leaf || f.includes('two_sided')) r |= TWO_SIDED; if (leaf) r |= FOLIAGE; if (glass) r |= SOLID_GLASS.test(id) ? GLASS : SKIP; if (d?.atlas) r |= UNIT_UV; return r;
}
