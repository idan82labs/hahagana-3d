// The measurement of bench.js on a recorded picture. Options: pack, only, least, seconds
import { openPack } from '../record.js'; import { measure } from '../bench.js'; import { picture } from './light.js';
export default async function speed({ pack = 'sw_facade_19.36.pack', only = '', least = 1, seconds = 100 }) {
  const P = openPack(await (await fetch(`/packs/${pack}`)).arrayBuffer()), { w, h } = P.head, { picture: { index, light }, ...r } = await measure(P, { only, least: +least, seconds: +seconds }), px = new Float32Array(w * h * 4); index.forEach((i, k) => px.set(light.subarray(k * 4, k * 4 + 4), i * 4)); return { ...r, files: { [pack.replace('.pack', '.speed.png')]: await picture(w, h, px, 12) } };
}
