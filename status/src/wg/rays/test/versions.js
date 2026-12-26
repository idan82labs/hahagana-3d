// two versions of the kernels on one recorded picture, as test/mac.js compares them on a Mac
import { openPack } from '../record.js'; import { measure } from '../bench.js';
export default async function versions({ pack = 'lobby_19.36.pack', least = 1, seconds = 300, w = 240, h = 426 }) {
  const P = openPack(await (await fetch(`/packs/${pack}`)).arrayBuffer()); globalThis.window ??= globalThis; (0, eval)(new TextDecoder().decode(await (await fetch('/packs/before.js')).arrayBuffer())); const old = { lists: true, texts: window.__BEFORE };
  const { picture: _, ...r } = await measure(P, { single: false, seconds: +seconds, least: +least, frame: { w: +w, h: +h, least: +least, variants: [['now', {}, 'rmeps'], ['before', old, 'rmeps'], ['now again', {}, 'rms'], ['before again', old, 'rms']] } }); return r;
}
