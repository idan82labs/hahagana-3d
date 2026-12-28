// Two versions of the page. The full one needs a strong graphics card: every storey is furnished, rays are traced, and the path tracer works while the view rests. The fast one was made for phones (`lean` in quality.js): the short renderer, and
// only the storey that is visited is furnished. Most modules are built differently for it, so it is settled here, once, before the first of them is loaded: look(), called by the loading screen (ui/boot.js). Pages without it (tests of
// single modules) and reproducible pictures (?frames=) get the full one on every computer that is no Mac.
// 1. ?lean=1 | 0, for tests   2. phones and Macs: the fast one   3. what the visitor has picked in the panel, for half a year, or what an earlier visit has found out, for 30 days, both only as long as the card is the same
// 4. the name of the graphics card, where it is certain   5. a measurement, where the browser hides the name or has one name for many cards (Firefox)
// A card that turns out to be too slow after all: climb.js notices it, and the page starts once more as the fast version; the same when the 3D view is lost in the first minute of the full one (guard.js). Nothing goes back by itself.
// Test: test/version.mjs   ?card=NAME: pretends that card, also on a Mac (NVIDIA: is measured)
/** what this device remembers has a name for every building: index.html, __HOUSE.key */ export const key = k => globalThis.__HOUSE?.key?.(k) ?? `status.${k}`;
const KEY = key('version'), FOUND = 30 * 864e5, PICKED = 180 * 864e5, nav = typeof navigator === 'undefined' ? {} : navigator, Q = typeof location === 'undefined' ? null : new URLSearchParams(location.search), agent = nav.userAgent || '';
/** name of the release (tools/release.mjs --name), '' during development: shown wherever a visitor reports a fault from */ export const release = globalThis.document?.documentElement?.dataset?.release || '';
/** phones and tablets, also when they ask for the page of a computer: the system closes a page that needs too much memory, what lies on the graphics card included */
export const phone = /Android|iPhone|iPad|iPod|Mobile/i.test(agent) || (nav.maxTouchPoints > 2 && /Mac|Linux (arm|aarch)/.test(nav.platform || ''));
/** Safari and every other browser on an iPhone or iPad */ export const webkit = /AppleWebKit/.test(agent) && !/Chrom|Edg|Android/.test(agent);
/** Seen on GitHub's M1 on 26 December 2026: the full version took 11 GB in Safari 27.2 while its shaders were being built, and the system closed the page after a minute; in Chrome 159 it made 2 to 6 pictures a second on its lowest rung, and with
 *  `medium` whole surfaces showed the sky. Pro, Max and Ultra are strong enough: they get it again when those surfaces are repaired */
export const mac = !phone && (webkit || /Macintosh/.test(agent)) && !Q?.has('card');
/** WebGPU has been seen to work here (src/wg/README.md): Apple's graphics in Safari from 26.4 on (in the ones before a canvas flickers: bugs.webkit.org/show_bug.cgi?id=301627) and in Chrome on a Mac */
const able = !!nav.gpu && (webkit ? (v => !!v && v[1] * 100 + +v[2] >= 2604)(/Version\/(\d+)\.(\d+)/.exec(agent)) : mac), LIVE = key('live');
/** Live rays (src/wg/rays) on a phone. They need WebGPU, and with it the page takes 1.0 to 1.4 GB where WebGL takes .7 to .8 (Safari 27.2 on an M1); an iPhone closes it at 2, and a real iPhone 17 Pro has done so again and again with release 32
 *  (26 December 2026). So there somebody has to ask for them, in the quality panel, and the first visit that breaks off with them takes the wish back (guard.js).
 *  can: there is a choice, on: they are wanted, old: only because of the version of Safari there is none */
export const live = { can: phone && able, on: false, old: phone && webkit && !able, set(on) { try { on ? localStorage.setItem(LIVE, '1') : localStorage.removeItem(LIVE); live.on = on; return true; } catch { return false; /* storage is blocked */ } } };
if (live.can) try { live.on = localStorage.getItem(LIVE) === '1'; } catch { live.can = false; }
/** draws with WebGPU by itself. ?wg=1 asks for it elsewhere, ?wg=0 for WebGL */ export const metal = able && (!phone || live.on);

/** With Direct3D a first visit has to wait until Microsoft's compiler has built the programs of the full version: 95 s on GitHub's Windows machine, perhaps 45 to 70 on a usual one (an estimate, 26 December 2026). Then the browser keeps them.
 *  true: a computer that has never got to the end of that starts with the fast version, however strong its card is; the panel and a notice offer the full one, and the next visit gets it. Off for now: the building is being made shorter first.
 *  For tests: ?short=1 | 0 */
const START_SHORT_ON_WINDOWS = false, BUILT = key('built'), MADE = 32 /* to be raised when the programs of the full version change */;

/** fast: which one this visit gets, why: test | phone | mac | hand | slow, lost (an earlier visit) | first (see above) | measured | name | '' (nobody has looked), own: the visitor may pick the other one, card: its name, speed: measured, in TFLOPS, 0 = not measured, took: ms */
export const version = { fast: Q?.has('lean') ? Q.get('lean') !== '0' : phone || mac, why: Q?.has('lean') ? 'test' : phone ? 'phone' : mac ? 'mac' : '', own: false, card: '', speed: 0, took: 0 };

// ---------------------------------------------------------------- the name of the card
const any = (...l) => new RegExp(l.join('|'), 'i');
/** no graphics card at work: drawn by the processor, or in a virtual machine */ export const SOFT = any('swiftshader', 'llvmpipe', 'softpipe', 'software', 'basic render', 'svga', 'virtualbox', 'parallels', 'virgl', 'citrix', 'remote display');
/** inside a processor, or below the border */
const WEAK = any('Intel(?!.*Arc)', 'Arc(\\(TM\\))? (Graphics|1[34]0[TV]|A3[15]0)', 'Radeon( ?\\(TM\\))? (Graphics|\\d{3}[MX]?\\b|R[2-7]\\b|HD\\b)', 'Vega ([36-9]|1[01])\\b', 'RX ?(4[56]|5[3-6]|6[1-4])0X?\\b', 'GeForce (GT |MX|\\d{3,4}(MX?)?\\b|GTX ([4-8]\\d\\d|9[56]|10[35]0|1630|1650(?! (SUPER|Ti))))',
  'Quadro ([KT]\\d|M([1-4]\\d{3}|\\d{3})M?\\b|P([4-6][02]|[1-3]00)0\\b)', 'NVS ', 'NVIDIA T\\d{3,4}\\b', 'Apple', 'Adreno|Qualcomm|Mali|Immortalis|PowerVR|Xclipse|Tegra|VideoCore|V3D|Vivante');
/** The border. On an M1 (2.6 TFLOPS) the full version is far too slow, see above. So the weakest that start with it are the RTX 3050 of a laptop, the Radeon RX 6500M and the Arc A370M: about 4 TFLOPS, and a memory of their own */
const STRONG = any('RTX (20[678]0|[3-9]0[5-9]0)(?!\\d)', 'Quadro RTX', 'TITAN (X|V|RTX)', 'RTX A[1-6][05]00', 'RTX (PRO )?\\d{3,4}( SFF)? (Ada|Blackwell)', 'GTX (10[678]0|1660|1650 SUPER|980(?!M))', 'Quadro (G[PV]100|P[456]\\d00)',
  'RX (5[5-9]|6[5-9]|7[4-9]|9\\d)\\d0', 'RX (480|5[89]0)(?!\\d)', 'RX Vega( [56]\\d)?(?! \\w)', 'Radeon VII', '80[56]0S', 'Pro W(5[57]|6[68]|7[5-9])00', 'Pro WX [789]\\d00', 'Arc(\\(TM\\))? (Pro )?(A(3[78]0|[57]\\d0|[5-9]0)|B\\d{2,3})');
/** 'strong' | 'weak' | '' = the name does not tell. "or similar": Firefox has one name for many cards. Everything from NVIDIA since 2014 is a GTX 980 there, everything from AMD an R9 200, also what sits inside a processor */
export const judge = (name = '') => (SOFT.test(name) || WEAK.test(name) ? 'weak' : !/or similar/i.test(name) && STRONG.test(name) ? 'strong' : '');
/** TFLOPS that a card without a certain name has to show. The newest graphics inside a processor reach 4 to 6, but have to share the memory with it; there are none from NVIDIA */ export const border = name => (/NVIDIA|GeForce/i.test(name) ? 3.8 : 6.5);
export const cardOf = gl => { const e = gl.getExtension('WEBGL_debug_renderer_info'); return `${gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || ''}`; };

// ---------------------------------------------------------------- the measurement
const SIDE = 256, FLOPS = SIDE * SIDE * 64 /* per turn of the loop */, AIM = 10 /* ms of a round */, SURE = 4 /* ms: a shorter one says nothing */, COARSE = 5 /* ms: with such a clock nothing can be measured */;
const CORNERS = '#version 300 es\nvoid main() { gl_Position = vec4(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1., 0., 1.); }';
/** a point that turns round the origin. Every line needs the one before, so that no card does two of them at once: that would look like twice the speed and helps no picture */
const TURN = 'a += b * k.x; b += a * k.y; ', WORK = `#version 300 es\nprecision highp float; precision highp int; uniform int n; uniform vec2 k; out vec4 o; void main() { float a = gl_FragCoord.x * .004, b = gl_FragCoord.y * .004; for (int i = 0; i < n; i++) { ${TURN.repeat(16)}} o = vec4(abs(a + b) * .1); }`;
/** Speed of the card in TFLOPS: rounds of plain arithmetic, about ten milliseconds each. The best one counts, because a card that has slept needs a moment to wake up. So one that is fast enough is done after three or four rounds, and one that
 *  is not gets the whole time. 0 = could not be measured. most: ms for all rounds; meanwhile the files are on their way */
export function probe(gl, { enough = Infinity, most = 200, now = () => performance.now() } = {}) {
  let tick = 0; for (let i = 0, t = now(); i < 1e5 && !tick; i++) tick = now() - t; if (!tick || tick > COARSE) return 0;
  const p = gl.createProgram(); for (const [type, text] of [[gl.VERTEX_SHADER, CORNERS], [gl.FRAGMENT_SHADER, WORK]]) { const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(p, s); } gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return 0;
  gl.useProgram(p); gl.viewport(0, 0, SIDE, SIDE); gl.uniform2f(gl.getUniformLocation(p, 'k'), .01, -.01); const turns = gl.getUniformLocation(p, 'n'), px = new Uint8Array(4), round = n => { const t = now(); gl.uniform1i(turns, n); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); return now() - t; };
  const way = Math.min(round(1), round(1), round(1)) /* to the card and back */, from = now(), sure = Math.max(SURE, tick * 5); let n = 64, best = 0;
  while (best < enough) { const ms = round(n) - way; if (ms >= sure) best = Math.max(best, FLOPS * n / ms / 1e9); const more = Math.min(4, Math.max(.25, AIM / Math.max(ms, .1))); if (now() - from + Math.max(ms, 0) * more > most) break; n = Math.max(1, Math.round(n * more)); }
  return best;
}

// ---------------------------------------------------------------- what is remembered
const read = () => { try { const v = JSON.parse(localStorage.getItem(KEY)); if (v) return v; } catch { /* storage is blocked */ } try { return history.state?.[KEY] || null; } catch { return null; } };
const write = v => { try { localStorage.setItem(KEY, JSON.stringify(v)); return true; } catch { /* storage is blocked: in the history of the tab */ } try { history.replaceState({ ...history.state, [KEY]: v }, ''); return true; } catch { return false; } };
/** From the next start on: fast or full, why: hand | slow | lost | first | measured. false = it cannot be noted here */
export const keep = (fast, why) => write({ fast, why, card: version.card, t: Date.now(), made: MADE, ...(version.speed ? { speed: +version.speed.toFixed(2) } : {}) });
/** slow | lost | first, once: the page has taken the fast version by itself, although the card is a strong one, and the visitor is told. Otherwise '' */
export const news = () => { const v = /slow|lost|first/.test(version.why) && read(); return v && !v.told && write({ ...v, told: 1 }) ? version.why : ''; };
/** the full version is ready with all its programs: from now on the browser has them */
export const finished = () => { if (!version.fast) try { localStorage.setItem(BUILT, JSON.stringify({ v: MADE, card: version.card, t: Date.now() })); } catch { /* storage is blocked */ } };
const built = card => { try { const v = JSON.parse(localStorage.getItem(BUILT)); return v?.v === MADE && v.card === card; } catch { return false; } }, short = () => (Q?.has('short') ? Q.get('short') !== '0' : START_SHORT_ON_WINDOWS);

/** before anything is loaded → false = there is no WebGL 2 here */
export function look() {
  if (phone && !Q?.has('card') && !Q?.has('lean')) return true; // phones have one version, so there is nothing to look at, and a second 3D view beside the real one would only cost memory. Where there is none main.js notices it
  const V = version, canvas = document.createElement('canvas'); canvas.width = canvas.height = SIDE; const gl = canvas.getContext('webgl2', { powerPreference: 'high-performance' /* as in main.js, or it could be another card */, antialias: false, depth: false }); if (!gl) return false;
  if (!V.why && !Q?.has('frames')) try {
    V.card = Q?.has('card') ? Q.get('card') : cardOf(gl); V.own = true; const said = judge(V.card), note = read(), v = note?.card === V.card && Date.now() - note.t < (note.why === 'hand' ? PICKED : FOUND) ? note : null, again = v?.why === 'first' && v.made === MADE;
    if (v && v.why !== 'first') { V.fast = !!v.fast; V.why = v.why; V.speed = v.speed || 0; } else if (said) { V.fast = said === 'weak'; V.why = 'name'; }
    else { const t = performance.now(), least = border(V.card); V.speed = probe(gl, { enough: least }); V.took = Math.round(performance.now() - t); V.fast = V.speed < least; V.why = 'measured'; keep(V.fast, V.why); }
    if (!V.fast && V.why !== 'hand' && !again && short() && /Direct3D/.test(V.card) && !built(V.card)) { V.fast = true; V.why = 'first'; keep(true, 'first'); }
  } catch { V.fast = true; V.why ||= 'measured'; /* a card that cannot even do that */ }
  gl.getExtension('WEBGL_lose_context')?.loseContext(); return true;
}
