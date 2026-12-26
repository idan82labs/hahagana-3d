// Quality tiers. `auto` starts from a GPU guess. px: largest canvas in megapixels, start: megapixels drawn per frame when the first movement begins, css: fewest drawn pixels per CSS pixel while
// the view moves (core/resolution.js steers in between; at rest every pixel of the canvas is drawn)
export const TIERS = {
  low:    { px: 1.6, start: 0.7, css: 0.6, shadow: 1024, cascades: 2, gtao: 0,   rtGlass: 0,   taa: true, bloom: true, lod: 2.2, texSize: 512,  lmHi: 1024, foliage: .45, far: .5 },
  medium: { px: 4.2, start: 1.8, css: 0.8,  shadow: 1536, cascades: 4, gtao: .5,  rtGlass: .5,  taa: true, bloom: true, lod: 1.4, texSize: 1024, lmHi: 1024, foliage: .75, far: 1 },
  high:   { px: 9, start: 3.6, css: 0.9, shadow: 2048, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: 1.0, texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
  ultra:  { px: 15, start: 8, css: 1,  shadow: 4096, cascades: 4, gtao: 1,   rtGlass: 1,   taa: true, bloom: true, lod: .7,  texSize: 1024, lmHi: 2048, foliage: 1,   far: 1 },
};
const nav = typeof navigator === 'undefined' ? {} : navigator, Q = typeof location === 'undefined' ? null : new URLSearchParams(location.search);
/** phones and tablets: the system closes a page that needs too much memory, what lies on the graphics card included, so everything there has a budget. ?lean=1 | 0 for tests */
const phone = /Android|iPhone|iPad|iPod|Mobile/i.test(nav.userAgent || '') || (nav.maxTouchPoints > 2 && /Mac/.test(nav.platform || ''));
/** Safari and every other browser on an iPhone or iPad */ export const webkit = /AppleWebKit/.test(nav.userAgent || '') && !/Chrom|Edg|Android/.test(nav.userAgent);
/** Macs get the phone's version too, with more pixels. Seen on GitHub's M1 on 26 December 2026: the computer's took 11 GB in Safari 27.2 while its shaders were being built, and the system closed the page after a minute; in Chrome 159 it
 *  made 2 to 6 pictures a second on its lowest rung, and with `medium` whole surfaces showed the sky */ const mac = !phone && (webkit || /Macintosh/.test(nav.userAgent || ''));
export const lean = Q?.has('lean') ? Q.get('lean') !== '0' : phone || mac;
/** phones: the short renderer (one pass over the scene, render/glsl/lite.glsl.js). ?lite=0: the one of the computer, for comparisons */
export const lite = lean && Q?.get('lite') !== '0';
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
  if (mac) { Object.assign(TIERS.low, { px: 2.6, start: 2.2 }); Object.assign(TIERS.medium, { px: 5, start: 5 }); } // a Mac: larger windows, and memory for them
}
/** this visit has to do with less memory, because one before was broken off: SNUG and coarse models, everything else stays. Settled before the first module is loaded, so it counts as a constant in there, like the next one */ export let snug = false;
/** … with much less, after two of them: half-size maps, no people, no `medium` */ export let tight = false;
/** n: how many visits were broken off, 1 to 3 */
export function lighter(n) { if (!lean || !(n > 0)) return; snug = true; if (n < 2) { Object.assign(TIERS.medium, SNUG); return; } tight = true; delete TIERS.medium; if (n > 2) Object.assign(TIERS.low, LIGHTEST); }
/** models that this visit does not get in their finest version: all of them after a broken visit, on phones the ones that nobody comes near to (plants, street furniture, things in the neighbours' yards), about 45 MB */
export const coarse = path => snug || (lean && /^assets\/(plants|street)\/|\/(yard|mid|civic)_/.test(path));
/** Apple's shader compiler (iPhone, iPad and Mac, in Safari as in Chrome): with its fast arithmetic light-coloured surfaces came out white (seen in Apple's simulator, December 2026). Safari and Chrome turn it off for every program that asks
 *  "is this a number" (ANGLE, ProgramExecutableMtl.mm: hasIsnanOrIsinf), so the surface shader does (EXACT in render/glsl/uber.glsl.js). ?exact=1 | 0 for tests */
export function exactMath(gl) { return Q?.has('exact') ? Q.get('exact') !== '0' : apple(gl); }
/** iPhone, iPad or Mac, in every browser */
export function apple(gl) { const e = gl.getExtension('WEBGL_debug_renderer_info'); return /Apple|Metal/i.test(`${gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER)}`) || /iPhone|iPad|iPod|Macintosh/.test(nav.userAgent || ''); }
/** what the browser tells about the graphics card */
export function cardName(gl) { const e = gl.getExtension('WEBGL_debug_renderer_info'); return `${(e && gl.getParameter(e.UNMASKED_RENDERER_WEBGL)) || ''}`; }
/** Cost (core/ladder.js) that a first visit begins with at most, going by the name of the card: a strong one | one that people buy for games, or a Mac | the graphics inside a processor, or nobody knows | drawn without a card. What
 *  the machine can really do turns out within seconds (climb.js); rather too little at the start than a picture that stutters while the files arrive */
export function power(gl) {
  const n = cardName(gl); if (lean) return 99; if (/swiftshader|llvmpipe|software/i.test(n)) return 2.2;
  if (/RTX (20[78]0|30[6-9]0|40|50|A\d000)|RX (6[7-9]|7[6-9]|9\d)\d{2}|Apple M\d+ (Pro|Max|Ultra)/i.test(n)) return 16; return /RTX|GTX|Quadro|RX \d{3}|Apple|Arc\S* [AB]\d{3}/i.test(n) ? 8.2 : 5.2;
}
export function guessTier(gl) {
  const n = cardName(gl);
  if (lean) return tight ? 'low' : 'medium';
  if (/swiftshader|llvmpipe|software/i.test(n)) return 'low';
  if (/Apple GPU/i.test(n)) return 'high'; // Safari on a Mac does not tell which one
  if (/RTX|RX (6|7|8|9)\d{3}|Apple M\d+ (Pro|Max|Ultra)|Arc/i.test(n)) return 'high';
  if (/Apple M|GTX|Radeon|NVIDIA/i.test(n)) return 'high';
  return 'medium';
}
