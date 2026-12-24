// Quality tiers. `auto` starts from a GPU guess. px: largest canvas in megapixels, start: megapixels drawn per frame when the first movement begins, css: fewest drawn pixels per CSS pixel while
// the view moves (core/resolution.js steers in between; at rest every pixel of the canvas is drawn)
export const TIERS = {
  low:    { px: 1.6, start: 0.7, css: 0.6, shadow: 1024, cascades: 2, gtao: 0,   rtGlass: 0,   taa: true, bloom: true, lod: 2.2, texSize: 512,  lmHi: 1024, foliage: .45, far: .5 },
  medium: { px: 4.2, start: 1.8, css: 0.8,  shadow: 1536, cascades: 4, gtao: .5,  rtGlass: .5,  taa: true, bloom: true, lod: 1.4, texSize: 1024, lmHi: 1024, foliage: .75, far: 1 },
  high:   { px: 9, start: 3.6, css: 0.9, shadow: 2048, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: 1.0, texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
  ultra:  { px: 15, start: 8, css: 1,  shadow: 4096, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: .7,  texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
};
const nav = typeof navigator === 'undefined' ? {} : navigator, Q = typeof location === 'undefined' ? null : new URLSearchParams(location.search);
/** phones and tablets: the system closes a page that needs too much memory (an iPhone at roughly one gigabyte, everything counted), so memory comes first there. ?lean=1 | 0 for tests */
export const lean = Q?.has('lean') ? Q.get('lean') !== '0' : /Android|iPhone|iPad|iPod|Mobile/i.test(nav.userAgent || '') || (nav.maxTouchPoints > 2 && /Mac/.test(nav.platform || ''));
// single: the picture is drawn with the same number of pixels at rest and in motion, so that one set of targets is enough (the resolve gathers the rest); no ray hierarchy, smaller pictures and light maps, and only the
// rooms of the storey that is visited (world/interiors.js). LEAN_AGAIN: the last visit ended without a goodbye, probably because the system closed the page (core/guard.js)
const LEAN = { lean: true, single: true, px: 1.3, start: .75, css: .6, shadow: 1024, cascades: 2, gtao: 0, rtGlass: 0, texSize: 512, lmHi: 512, foliage: .45, far: .5, lod: 2.2 }, LEAN_AGAIN = { px: .8, start: .5, texSize: 256 };
if (lean) { for (const n of ['high', 'ultra']) delete TIERS[n]; Object.assign(TIERS.low, LEAN); Object.assign(TIERS.medium, LEAN, { px: 2, start: 1.1, shadow: 1536 }); }
/** even less memory: after a visit that broke off */
export function lighter() { if (lean) for (const t of Object.values(TIERS)) Object.assign(t, LEAN_AGAIN); }
export function guessTier(gl) {
  const e = gl.getExtension('WEBGL_debug_renderer_info'), n = (e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : '') + '';
  if (/swiftshader|llvmpipe|software/i.test(n)) return 'low';
  if (lean) return 'low';
  if (/Apple GPU/i.test(n)) return 'high'; // Safari on a Mac does not tell which one
  if (/RTX|RX (6|7|8|9)\d{3}|Apple M\d+ (Pro|Max|Ultra)|Arc/i.test(n)) return 'high';
  if (/Apple M|GTX|Radeon|NVIDIA/i.test(n)) return 'high';
  return 'medium';
}
