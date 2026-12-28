import { SOFT, cardOf, judge, metal, phone, version, webkit } from './version.js'; export { webkit };
// Quality tiers. `auto` starts from a GPU guess. px: largest canvas in megapixels, start: megapixels drawn per frame when the first movement begins, css: fewest drawn pixels per CSS pixel while
// the view moves (core/resolution.js steers in between; at rest every pixel of the canvas is drawn)
export const TIERS = {
  low:    { px: 1.6, start: 0.7, css: 0.6, shadow: 1024, cascades: 2, gtao: 0,   rtGlass: 0,   taa: true, bloom: true, lod: 2.2, texSize: 512,  lmHi: 1024, foliage: .45, far: .5 },
  medium: { px: 4.2, start: 1.8, css: 0.8,  shadow: 1536, cascades: 4, gtao: .5,  rtGlass: .5,  taa: true, bloom: true, lod: 1.4, texSize: 1024, lmHi: 1024, foliage: .75, far: 1 },
  high:   { px: 9, start: 3.6, css: 0.9, shadow: 2048, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: 1.0, texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
  ultra:  { px: 15, start: 8, css: 1,  shadow: 4096, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: .7,  texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
};
const nav = typeof navigator === 'undefined' ? {} : navigator, Q = typeof location === 'undefined' ? null : new URLSearchParams(location.search);
/** The fast version of the page, which was made for phones, where everything has a budget: they get it always, computers when their graphics card is too weak for the full one, and Macs (version.js).
 *  For tests, on any machine: ?lean=1 as on a phone, 2 as on a computer, 0 the full one */
export const lean = version.fast;
/** … on a computer: larger windows, and memory for them */ export const desk = lean && !phone && Q?.get('lean') !== '1';
/** the short renderer of the fast version (one pass over the scene, render/glsl/lite.glsl.js). ?lite=0: the one of the full version, for comparisons */
export const lite = lean && Q?.get('lite') !== '0';
/** phones with WebGL: that renderer draws straight into the canvas, without any picture in between (render/direct.js). ?direct=0: with them, as until release 38 */
export const direct = lite && !desk && !(Q?.has('wg') ? Q.get('wg') !== '0' : metal) && Q?.get('direct') !== '0';
// Phones have two tiers. `medium` is where every visit begins: made for an iPhone 15 and later (6 GB and more), where a page may take 1.5 to 2 GB. Colours in 1024 px, the pixels of the screen and the shaders of the computer;
// measured numbers and sources in README.md, "Phones". After a visit that the system broke off (core/guard.js) it comes back with smaller textures and coarser models (SNUG); only after another one `low` takes over, which can
// also be picked in the menu.
// single: the picture is drawn with the same number of pixels at rest and in motion, so that one set of targets is enough (the resolve gathers the rest). On both: no ray hierarchy, one variant of the light maps,
// and only the rooms of the storey that is visited (world/interiors.js)
const LEAN = { lean: true, single: true, rtGlass: 0 }, SNUG = { px: 1.9, start: 1, shadow: 1024, texSize: 512, lmHi: 512, lod: 1.8 }, LIGHTEST = { px: .8, start: .5, texSize: 256 };
if (lean) {
  for (const n of ['high', 'ultra']) delete TIERS[n]; Object.assign(TIERS.low, LEAN, { px: 1.3, start: .75, css: .6, shadow: 1024, cascades: 2, texSize: 512, lmHi: 512 });
  Object.assign(TIERS.medium, LEAN, { px: 2.6, start: 1.2, css: 1.2, shadow: 1536, cascades: 4, gtao: .5, texSize: 1024, lmHi: 1024, foliage: .75, far: .75, lod: 1.4 });
  if (lite) { Object.assign(TIERS.low, { start: 1.3, css: 1 }); Object.assign(TIERS.medium, { start: 2.6, css: 1.5, gtao: 0 }); SNUG.start = 1.9; LIGHTEST.start = .8; } // the short renderer: every pixel of the screen from the start, and no pass for the occlusion
  // Every pixel of the screen, on the largest iPhone, too (1320 x 2868 without any bars; an iPhone Pro has 1206 x 2142 between the bars of Safari). A budget that is a little too small would be the worst: the browser enlarges the picture by a few per cent, and every line gets soft.
  // Both pictures of quick.js together take 56 bytes per pixel, 145 MB on the Pro. SNUG is what release 43 gave to every phone: half of the pixels, and it held on a real iPhone 17 Pro
  if (direct) { for (const t of [TIERS.low, TIERS.medium]) Object.assign(t, { taa: false, bloom: false }); TIERS.medium.px = TIERS.medium.start = 3.8; SNUG.px = SNUG.start = 1.6; if (Q?.get('dots')) for (const t of [TIERS.medium, SNUG]) t.px = t.start = Q.get('dots') / 10; /* for measurements: ?dots=16, a canvas of 1.6 megapixels */ }
  if (desk) { Object.assign(TIERS.low, { px: 9, start: 2.2 }); Object.assign(TIERS.medium, { px: 9, start: 5 }); Object.assign(SNUG, { px: 4, start: 3 }); LIGHTEST.px = 2; } // the real pixels of the screen, up to 4K; how many of them a weak card gets: ladder.js
}
/** this visit has to do with less memory, because one before was broken off: SNUG and coarse models, everything else stays. Settled before the first module is loaded, so it counts as a constant in there, like the next one */ export let snug = false;
/** … with much less, after two of them or after one that broke off soon: half-size maps, no people, no `medium`; on phones also textures of 256 px, a quarter of the memory of 512 */ export let tight = false;
/** … with the least there is, after three */ export let lightest = false;
/** n: how many visits were broken off, 1 to 3 */
export function lighter(n) { if (!lean || !(n > 0)) return; snug = true; if (n < 2) { Object.assign(TIERS.medium, SNUG); return; } tight = true; delete TIERS.medium; if (!desk) TIERS.low.texSize = 256; if (n > 2) { lightest = true; Object.assign(TIERS.low, LIGHTEST); } }
/** models that this visit does not get in their finest version: all of them after a broken visit, on phones the ones that nobody comes near to (plants, street furniture, things in the neighbours' yards), about 45 MB */
export const coarse = path => snug || (lean && /^assets\/(plants|street)\/|\/(yard|mid|civic)_/.test(path));
/** Apple's shader compiler (iPhone, iPad and Mac, in Safari as in Chrome): with its fast arithmetic light-coloured surfaces came out white (seen in Apple's simulator, December 2026). Safari and Chrome turn it off for every program that asks
 *  "is this a number" (ANGLE, ProgramExecutableMtl.mm: hasIsnanOrIsinf), so the surface shader does (EXACT in render/glsl/uber.glsl.js). ?exact=1 | 0 for tests */
export function exactMath(gl) { return Q?.has('exact') ? Q.get('exact') !== '0' : apple(gl); }
/** iPhone, iPad or Mac, in every browser */
export function apple(gl) { const e = gl.getExtension('WEBGL_debug_renderer_info'); return /Apple|Metal/i.test(`${gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER)}`) || /iPhone|iPad|iPod|Macintosh/.test(nav.userAgent || ''); }
/** what the browser tells about the graphics card, or what ?card= pretends */
export const cardName = gl => version.card || cardOf(gl);
/** Cost (core/ladder.js) that a first visit begins with at most, going by the speed that was measured (version.js) or by the name of the card. What the machine can really do turns out within seconds (climb.js); rather too little at the start
 *  than a picture that stutters while the files arrive. On an M1 (2.6 TFLOPS) a unit takes about 40 ms in the full version, 10 in the fast one on a computer and 6.7 there with WebGPU (live). Phones begin with all they have */
export function power(gl, live = false) {
  if (lean && !desk) return 99; const n = cardName(gl), v = version.speed, soft = SOFT.test(n);
  if (desk) return (live ? 1.5 : 1) * (soft ? .3 : v ? Math.min(8, v * 1.1) : /Apple.*(Pro|Max|Ultra)|RTX|RX [5-9]\d{3}|Arc\S* (Pro )?[AB]\d/i.test(n) ? 8 : /Apple/i.test(n) ? 3 : /Arc|Radeon\S* \d{3}M|GTX 1|RX ?\d|MX[45]|NVIDIA T\d|Quadro [PT]|X\d-\d/i.test(n) ? 2.4 : /Iris|Radeon|Vega|GeForce|Quadro|Adreno|Intel\S* Graphics/i.test(n) ? 1.5 : .5);
  return soft ? 2.2 : v ? Math.min(8.2, Math.max(1.3, v * .35)) : /RTX ([23]080|3090|[4-9]0[789]0|PRO [4-6]|[56]000)|RX (6[89]|7[89]|9\d)\d0/i.test(n) ? 8.2 : /RTX (20[67]|30[67]|[4-9]06)0|RTX A?[2-4][05]00|RX (57|6[67]|7[67])\d0|Arc\S* (A7|B)|80[56]0S|Apple.*(Max|Ultra)/i.test(n) ? 4.5 : judge(n) === 'strong' ? 2.6 : 1.3;
}
/** the quality that belongs to the card: what is only made once at the start is made for it (ctx.quality.once) */
export function guessTier(gl) {
  if (lean) return tight ? 'low' : 'medium'; const n = cardName(gl); if (SOFT.test(n)) return 'low';
  return /RTX|RX \d{3}|Arc|GTX|Radeon|NVIDIA|Apple/i.test(n) || version.speed > 5 ? 'high' : 'medium';
}
