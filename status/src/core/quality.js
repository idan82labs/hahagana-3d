// Quality tiers. `auto` starts from a GPU guess and is then steered by the frame-time governor in main.js.
export const TIERS = {
  low:    { dpr: 1.0, minScale: .55, shadow: 1024, cascades: 2, gtao: 0,   rtGlass: 0,   taa: true, bloom: true, lod: 2.2, texSize: 512,  lmHi: 1024, foliage: .45, far: .5 },
  medium: { dpr: 1.0, minScale: .6,  shadow: 1536, cascades: 3, gtao: .5,  rtGlass: .5,  taa: true, bloom: true, lod: 1.4, texSize: 1024, lmHi: 1024, foliage: .75, far: 1 },
  high:   { dpr: 1.5, minScale: .65, shadow: 2048, cascades: 3, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: 1.0, texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
  ultra:  { dpr: 2.0, minScale: .8,  shadow: 4096, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: .7,  texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
};
export function guessTier(gl) {
  const e = gl.getExtension('WEBGL_debug_renderer_info'), n = (e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : '') + '';
  const mobile = /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 2 && /Mac/.test(navigator.platform));
  if (/swiftshader|llvmpipe|software/i.test(n)) return 'low';
  if (mobile) return /Apple/i.test(n) ? 'medium' : 'low';
  if (/RTX|RX (6|7|8|9)\d{3}|Apple M\d+ (Pro|Max|Ultra)|Arc/i.test(n)) return 'high';
  if (/Apple M|GTX|Radeon|NVIDIA/i.test(n)) return 'high';
  return 'medium';
}
