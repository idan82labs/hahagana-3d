// Quality tiers. `auto` starts from a GPU guess. px: largest canvas in megapixels, start: megapixels drawn per frame when the first movement begins, css: fewest drawn pixels per CSS pixel while
// the view moves (core/resolution.js steers in between; at rest every pixel of the canvas is drawn)
export const TIERS = {
  low:    { px: 1.6, start: 0.7, css: 0.6, shadow: 1024, cascades: 2, gtao: 0,   rtGlass: 0,   taa: true, bloom: true, lod: 2.2, texSize: 512,  lmHi: 1024, foliage: .45, far: .5 },
  medium: { px: 4.2, start: 1.8, css: 0.8,  shadow: 1536, cascades: 3, gtao: .5,  rtGlass: .5,  taa: true, bloom: true, lod: 1.4, texSize: 1024, lmHi: 1024, foliage: .75, far: 1 },
  high:   { px: 9, start: 3.6, css: 0.9, shadow: 2048, cascades: 3, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: 1.0, texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
  ultra:  { px: 15, start: 8, css: 1,  shadow: 4096, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: .7,  texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
};
const nav = typeof navigator === 'undefined' ? {} : navigator, mobile = /Android|iPhone|iPad|Mobile/i.test(nav.userAgent || '') || (nav.maxTouchPoints > 2 && /Mac/.test(nav.platform || ''));
if (mobile) for (const t of Object.values(TIERS)) t.px = Math.min(t.px, 2.2); // phones and tablets share their memory with everything else
export function guessTier(gl) {
  const e = gl.getExtension('WEBGL_debug_renderer_info'), n = (e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : '') + '';
  if (/swiftshader|llvmpipe|software/i.test(n)) return 'low';
  if (mobile) return /Apple/i.test(n) ? 'medium' : 'low';
  if (/Apple GPU/i.test(n)) return 'high'; // Safari on a Mac does not tell which one
  if (/RTX|RX (6|7|8|9)\d{3}|Apple M\d+ (Pro|Max|Ultra)|Arc/i.test(n)) return 'high';
  if (/Apple M|GTX|Radeon|NVIDIA/i.test(n)) return 'high';
  return 'medium';
}
