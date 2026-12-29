// Phones (direct): two pictures of one view.
// full   while the view rests, and while it moves slowly as long as the phone keeps up (createPatience; where it does not, a slow movement gets the short programs and as many pixels as go with 44 pictures a second): four samples per pixel, the complete shaders. In a slow movement and in
//        the first .7 s of a rest it has 1.6 million pixels, like all full pictures of release 43 (a finger that comes back waits until the last one is through), and every pixel of the canvas after that
// quick  while it moves fast: the short text of the surface shader (glsl/lite.glsl.js), one sample per pixel with the edges smoothed afterwards, and as many pixels as the phone manages from one refresh of the screen to the next (createGovernor). Four samples were tried for release
//        44, too: thin rails keep together with them, but on the slower one of two phones only a third as many pixels were left at the same rate, and everybody sees that
// Every thing begins with its short program. That is made in a fraction of the time, so the model shows early, a storey that is opened fills up early, and nothing larger is ever made while the view moves. As long as something in the view has no full program yet, a view at rest is drawn
//        with the short ones, too, with every pixel of the canvas. Behind such pictures the full programs are made, one after the other, large things first, and each is drawn once into the corner of a single pixel: the first draw makes its code for the chip (Metal), once for every
//        number of samples, and that would be a jolt in the middle of a movement. When nothing in the view is without one any more, the full picture takes over
// When the view comes to rest, the full picture comes back at once and is faded in over the last quick one; where full pictures are slow, that waits for a quarter of a second. After a flick it glides on for a second; as soon as that is slow enough for the eye to follow, the full picture is back, too, without fading.
// All of them are drawn into memory of their own; one small pass brings them to the canvas, which has neither samples nor depth itself. So both together need little more than the canvas alone needed before.
// The canvas has every pixel of the screen (since release 44; before it had half of them, and the browser enlarged it). A quick picture with fewer of them is enlarged here, with a curve that keeps its lines sharp.
import * as THREE from 'three';
import { G } from './globals.js'; import { GLOW, LEAF, createGlare, glow } from './glare.js'; import { tight } from '../core/quality.js'; import { key } from '../core/version.js';

/** Share of the width of the screen that is drawn in motion, up to every pixel. A phone lowers the clock of its graphics chip when it gets warm, down to a third, and nothing tells a page about it before the pictures come late. (.6, .5, .42 and .36 are the .85, .72, .6 and .5 of the
 *  canvas of release 43.) A phone that is new here begins in the middle and climbs quickly, a step in a fifth of a second; the next visit begins where this one has ended */
export const STEPS = [1, .85, .72, .6, .5, .42, .36], FIRST = { in: 4, out: 3, floor: 4 };
/** from this step on the short programs look less often, too: one filtered tap for the shadow of the sun instead of four, no relief, and the mean of gloss and shade instead of their maps (uEase): what release 43 drew all moving pictures with, and .6 is the most pixels that it had */ const EASY = .6, /** up to this one a picture with four samples has buffers of exactly its own size, like all those with one: the chip empties, keeps and reads whole buffers, however small the picture in their corner is. .5 to 2 ms per picture */ OWN = .72;
const SLOW = 18.4 /* ms per picture from which on there are too many pixels: 60 a second are wanted, and more than three late ones in twelve are seen */, FIRM = 20 /* … for a step that has been fine for a while: a file or a new program makes some pictures late, whatever their size is */, VERY = 30, FINE = 17.7 /* … up to which there may be more of them */, GOOD = 24 /* pictures in a row that have to be fine before */, NEW = 7 /* … as long as nobody knows what this phone can do */, SHUT = 6e3 /* ms of movement for which a step that failed stays closed, twice as long every time */;

/** ms per picture without the two longest of them: a file, the garbage collector or another window make single long ones, the pixels make all of them longer */
const usual = win => { const s = [...win].sort((a, b) => a - b).slice(0, -2); return s.reduce((a, b) => a + b, 0) / s.length; };

/** A movement that never was sudden, on a phone whose full pictures are too slow for it: the eye follows it and sees every missing pixel, and it moves less than one of them from picture to picture. So it gets as many as go with 44 pictures a second, not 60 */ const EASILY = { first: { in: 3, out: 2, floor: 3 }, pace: [23, 36, 19] };
/** How many pixels a moving picture gets. One memory per kind of place: a lobby costs more than the house from outside. first: where it begins there; known: where the last visit has ended, { in, out, floor }; sure: that was just now; pace: ms per picture that are too many, far too many, and fine;
 *  capped(): does the browser call only 30 times a second? undefined: nobody knows, then thirteen pictures of 33 ms on the last step say so. A phone that is merely slow looks the same, and would stay at 30 */
export function createGovernor({ first = FIRST, steps = STEPS, known = null, sure: recent = false, pace = [SLOW, VERY, FINE], capped = () => undefined } = {}) {
  const at = { ...first }, sure = {} /* place: a step has failed there */, shut = {}, vain = {} /* place: { until, m }: fewer pixels do not help there */, held = {} /* place + step: fine for twelve pictures in this visit */, last = steps.length - 1; let place = 'out', win = [], skip = 2, good = 0, even = 0, half = false /* only every other refresh gets a picture, whatever it costs: low power mode */, clock = 0, down = null /* the step at which it became too slow, and how slow it was */, from = -1 /* the step from which it has just climbed */, was = false /* something was arriving */;
  for (const k in at) if (Number.isInteger(known?.[k]) && known[k] >= 0 && known[k] <= last) { at[k] = known[k]; sure[k] = held[k + known[k]] = recent; }
  const go = (i, wait = 2) => { at[place] = Math.min(last, Math.max(0, i)); win = []; skip = wait; good = 0; from = -1; }, open = i => !(shut[place + i]?.until > clock), close = (o, k, ms = SHUT) => { const s = o[k] ||= { n: 0, until: 0 }; s.until = clock + ms * 2 ** Math.min(5, s.n++); return s; };
  const g = {
    get step() { return at[place]; }, get scale() { return steps[at[place]]; }, get half() { return half; }, get place() { return place; }, /** there are no pixels left to give away */ get spent() { return !half && at[place] === last; }, /** for the next visit */ get all() { return { ...at }; },
    /** a movement begins, or goes on in another kind of place */ begin(p = place) { place = p in at ? p : 'out'; half = capped() ?? half; down = null; go(at[place]); },
    /** one picture of the movement. dt: ms since the last one, js: ms of our own code in it, busy: something new arrives, a step that fails meanwhile is not to blame → share of the width */
    take(dt, js = 0, busy = false) {
      clock += dt; if (skip > 0) { skip--; return g.scale; } if (!(dt < 250) || js > dt * .7) return g.scale; // the page was asleep, or it is not the pixels that it waits for
      if (was && !busy && Math.max(...win) > pace[0]) win = []; /* what was late because of files says nothing about the pixels */ was = busy; even = dt > 31 && dt < 36 ? even + 1 : 0; win.push(dt); if (win.length > 12) win.shift(); if (win.length < 5) return g.scale;
      const i = at[place], v = vain[place], m = usual(win), firm = !half && held[place + i], [slow, very, fine] = half ? [37, 48, 34.6] : [Math.max(firm ? pace[0] * FIRM / SLOW : pace[0], v?.until > clock ? v.m * 1.15 : 0), pace[1], pace[2]];
      if (half && m < 25) { half = false; down = null; go(i); }
      else if (m > slow && (!firm || win.length > 11 || m > very)) {
        good = 0; if (i < last) {
          if (!busy) { close(shut, place + i, firm ? SHUT / 4 : SHUT); sure[place] = true; held[place + i] = false; }
          if (from > i && !half) go(from, 5); // it had only just climbed: back to where all was well, and no further. What it has asked too much for is still under way for some pictures
          else { down ||= { i, m }; go(i + (m > very ? 2 : 1), 3); }
        }
        else if (!half && even > 12 && capped() !== false) { half = true; for (const k in shut) if (k.startsWith(place)) delete shut[k]; go(down ? down.i : last - 1); down = null; }
        else if (down && last - down.i > 1 && win.length > 9) { if (m > down.m * .9 && !busy) { close(vain, place).m = Math.max(m, down.m); delete shut[place + down.i]; go(down.i); } down = null; } // hardly faster than with several times as many pixels: they were not to blame, and come back
      }
      else { if (win.length > 7) down = null; if (m < fine) { if (++good > 11) { held[place + i] = true; from = -1; } if (good > (sure[place] ? GOOD : NEW)) { good = 0; if (i > 0 && open(i - 1)) { go(i - 1); from = i; } } } }
      return g.scale;
    },
  };
  return g;
}

/** Slow movements keep the full picture where the phone keeps up with it. The first pictures of every rest show that: they follow each other without a gap. Until they have shown it a slow movement is drawn quickly, too: finding out in the middle of one took half a second at
 *  14 pictures a second in the lobby. Where it was wrong after all, it is not tried for 20 seconds, twice as long every time. One memory per kind of place */
export function createPatience({ clock = () => performance.now(), most = 19.5, shut = 2e4 } = {}) {
  const at = {}; let win = [], skip = 2, was = false;
  return {
    /** a movement begins, or the full picture is back */ begin() { win = []; skip = 2; }, /** full pictures are too slow there for a movement: ms that one of them takes. 0: they are not, or it is time to try again. The first try failed: five seconds later, then ten … 80 */ slow(place) { const s = at[place]; return s && !s.fine && s.again > clock() ? s.ms : 0; }, /** may a slow movement there have full pictures? */ has: place => !!at[place]?.fine && !(at[place].until > clock()),
    /** one full picture. moves: of a slow movement, otherwise of the first moments of rest. dt: ms since the last one, js: ms of our own code in it, busy: something new arrives, half: only every other refresh gets a picture anyway. While something arrives a few late pictures say nothing
     *  about the phone, but fewer than 38 a second are too few whatever the reason is: quick for four seconds, and nothing is remembered. (The lobby had 18 to 27 pictures a second for as long as its files came.)
     *  In a movement our own code counts, too: a quick picture has fewer things in it, and Safari may let us wait for the card in the middle of our code */
    take(place, dt, js = 0, busy = false, half = false, moves = true) {
      if (skip > 0) { skip--; return; } if (!(dt < 250) || (js > dt * .7 && !moves)) return; if (was && !busy) win = []; /* what was late because of files says nothing about the phone */ was = busy; win.push(dt); if (win.length > 8) win.shift(); if (win.length < 6 && !(!moves && win.length > 2 && Math.min(...win) > 40) /* there are only five of them in half a second */) return;
      const s = at[place] ||= { n: 0, until: 0, fine: false, ms: 0, tried: 0, again: 0 }, m = usual(win), late = m > (half ? 37 : busy ? 26 : most); if (!moves) { s.ms = m; if (!busy) s.tried = late ? s.tried + 1 : 0; s.again = late ? clock() + (busy ? 3000 : 2500 * 2 ** Math.min(5, s.tried)) : 0; } if (!late) { if (!busy) s.fine = true; return; } win = []; if (busy) s.until = Math.max(s.until, clock() + 4000); else if (moves) s.until = clock() + shut * 2 ** Math.min(3, s.n++); else s.fine = false;
    },
  };
}

/** Does the picture move, and how fast? height: of the canvas in pixels; begins, ends: heights per second. A drag of the hour counts as well when the pictures of it come late */
export function createMotion({ clock = () => performance.now(), begins = .024, ends = .0065, sudden = .3, eases = .045, calm = 80 } = {}) {
  const pose = new Float64Array(10); let t0 = -1e9, last = 0 /* when it moved last at all */, slow = 0 /* since when it has been slow */, soft = 0 /* … and since when it only glides on after a sudden movement */, dragged = -1e9, late = 0, heavy = false, ride = false /* a flight is under way */, known = false, sum = 0, n = 0;
  const m = {
    /** it moves */ fast: false, /** … and was fast at some time since it began, or the hour is dragged and that is slow */ sudden: false, /** it was sudden, and only glides on slowly: about a pixel per picture, the eye can follow that */ eased: false, /** ms since the picture last moved */ rest: 1e9, /** heights per second */ speed: 0, /** ms between the last two pictures */ dt: 0, /** pictures a second in the last movements, 0 = there was none yet */ fps: 0, /** how much may be left out of the models: -1 nothing, the view rests and gets every pixel, 0 nothing that a slow movement shows, 1 it moves fast, 2 … and the phone has little to spare, 3 … and does not keep up */ thrift: 0,
    /** the hour is being moved */ drag() { dragged = clock(); }, get dragging() { return clock() - dragged < 200; },
    /** a flight begins: quick pictures from the first one on, also while it is still slow or slow again in between. false: it only glides to its end, or it is over */ ride(on) { ride = on; },
    /** once per picture, before it is drawn. far: metres to what is looked at */
    look(cam, far) {
      const t = clock(), M = cam.matrixWorld.elements, P = cam.projectionMatrix.elements, now = [M[8], M[9], M[10], M[12], M[13], M[14], P[5], P[0], P[8], P[9]], d = now.map((x, i) => x - pose[i]), dt = m.dt = Math.min(250, Math.max(4, t - t0)); pose.set(now); t0 = t;
      let px = known ? (Math.hypot(d[0], d[1], d[2]) + Math.hypot(d[3], d[4], d[5]) / Math.max(1, far) + Math.abs(d[6] / P[5]) + Math.abs(d[7] / P[0])) * P[5] * .5 + (Math.abs(d[8]) * P[5] / P[0] + Math.abs(d[9])) * .5 : 0; if (px > .6) px = 0; /* another view altogether: a cut */ known = true; const on = m.fast && m.speed > 0; m.speed = px * 1000 / dt; if (on && m.speed > 0) { sum += dt; n++; if (n >= 12) m.fps = n * 1000 / sum; if (n > 120) { sum *= .5; n *= .5; } }
      if (m.speed > .001 || m.dragging) last = t; m.rest = t - last; if (!m.dragging) { late = 0; heavy = false; } else if (!heavy) { late = dt > 24 ? late + 1 : Math.max(0, late - .25); heavy = late > 3; } // once it is too slow it stays quick until the hour is let go
      const off = heavy || ride; if (m.speed > begins || off) { m.fast = true; slow = 0; if (m.speed > sudden || off) { m.sudden = true; m.eased = false; } } else if (m.fast && m.speed < ends) { slow ||= t; if (t - slow >= calm) m.fast = m.sudden = m.eased = false; } else slow = 0;
      if (m.sudden && m.speed < eases && !off) { soft ||= t; if (t - soft >= 50) { m.sudden = false; m.eased = true; } } else soft = 0; return m;
    },
  };
  return m;
}

const FADE = 140 /* ms */, LINGER = 250 /* ms of rest before the full picture comes back on a phone that is slow with it. A finger that flicks again and again comes back earlier than that, and the first picture of its movement would have to wait until the full ones before it are drawn */;
/** The glow around lamps (glare.js) is two passes and a row of ever smaller pictures: 1 to 3 ms per picture on a virtual M1, and the slowest movements are those at dusk and in rooms, where lamps burn. So a quick picture has it only with more than 72 % of the width. It goes within four pictures and comes back softly when the view rests */ const FADES = 70, GLOWS = 200;
/** Every pixel with four samples takes as long as two or three quick pictures, and a finger that comes back would have to wait for that. So a full picture has as many pixels as in release 43 (MID) as long as the view moves slowly and in the first STILL ms of a rest, and every pixel after that */ const MID = 1.6e6, STILL = 700 /* ms */;
const CRISP = .4 /* 0: a picture with every pixel stays as it is, 1: as much contrast between neighbours as they allow */;
/** Brings a picture to the canvas, or fades from the one before (uQuick) to it (uFull). uPart, uPartF: share of its texture that is in use, size of one texel. uLess, uLessF: it has fewer pixels than the canvas; uEdges: and one sample in each */
const FINAL = /* glsl */`${GLOW} uniform sampler2D uFull, uQuick; uniform vec4 uPart, uPartF; uniform float uMix, uCrisp; uniform bool uLess, uLessF, uEdges; in vec2 vUv; layout(location=0) out vec4 o;
vec2 px, top; vec4 Q(sampler2D t, vec2 p) { return textureLod(t, clamp(p, px * .5, top - px * .5), 0.); } vec3 T(sampler2D t, vec2 p) { return Q(t, p).rgb; }
/** Enlarged with a cubic curve (Keys, 1981) that is a little steeper than usual, -.7 instead of -.5: that brings back what fewer pixels have blurred. Five filtered taps stand for its sixteen (Jimenez, 2016). Beside a hard edge such a curve
 *  goes too far and leaves a pale line: at most a tenth of the way is allowed */
vec3 enlarged(sampler2D t, vec2 p) {
  const float S = -.7; vec2 c = floor(p / px - .5) + .5, f = p / px - c, g = 1. - f, w0 = S * f * g * g, w3 = S * g * f * f, w1 = 1. + f * f * ((S + 2.) * f - S - 3.), w2 = 1. + g * g * ((S + 2.) * g - S - 3.), w = w1 + w2, m = (c + w2 / w) * px, a = (c - 1.) * px, b = (c + 2.) * px;
  vec3 M = T(t, m), N = T(t, vec2(m.x, a.y)), E = T(t, vec2(b.x, m.y)), U = T(t, vec2(m.x, b.y)), W = T(t, vec2(a.x, m.y)), lo = min(M, min(min(N, E), min(U, W))), hi = max(M, max(max(N, E), max(U, W))), room = (hi - lo) * .1; float kM = w.x * w.y, kN = w.x * w0.y, kE = w3.x * w.y, kU = w.x * w3.y, kW = w0.x * w.y;
  return clamp((M * kM + N * kN + E * kE + U * kU + W * kW) / (kM + kN + kE + kU + kW), max(lo - room, vec3(0.)), min(hi + room, vec3(1.)));
}
/** Every pixel is there: a little more contrast to the four beside it, as far as they allow (RCAS, AMD 2021). It never gets brighter or darker than the 8 bits hold, and where the neighbours differ much already it does nothing: no pale lines beside edges */
vec3 crisp(sampler2D t) {
  ivec2 p = ivec2(gl_FragCoord.xy), z = textureSize(t, 0) - 1; vec3 e = texelFetch(t, p, 0).rgb; if (uCrisp <= 0.) return e; vec3 a = texelFetch(t, ivec2(p.x, min(p.y + 1, z.y)), 0).rgb, b = texelFetch(t, ivec2(p.x, max(p.y - 1, 0)), 0).rgb, c = texelFetch(t, ivec2(min(p.x + 1, z.x), p.y), 0).rgb, d = texelFetch(t, ivec2(max(p.x - 1, 0), p.y), 0).rgb;
  vec3 lo = min(min(a, b), min(c, d)), hi = max(max(a, b), max(c, d)), k = max(-min(lo, e) / max(4. * hi, 1e-4), -(1. - max(hi, e)) / max(4. - 4. * lo, 1e-4)); float w = max(-.1875, min(max(k.r, max(k.g, k.b)), 0.)) * uCrisp; return ((a + b + c + d) * w + e) / (4. * w + 1.);
}
/** One sample per pixel: the steps of slanted edges are smoothed along them (FXAA, Timothy Lottes, NVIDIA, 2009), at the places of a smaller picture that is enlarged at the same time. Whatever is no edge comes from the two above, with all its contrast */
float L(vec3 c) { return dot(c, vec3(.299, .587, .114)); }
vec3 smoothed(sampler2D t, vec2 p, bool less) {
  vec4 a4 = Q(t, p - px), b4 = Q(t, p + vec2(px.x, -px.y)), c4 = Q(t, p + vec2(-px.x, px.y)), d4 = Q(t, p + px); vec3 m = T(t, p); float M = L(m), a = L(a4.rgb), b = L(b4.rgb), c = L(c4.rgb), d = L(d4.rgb), lo = min(M, min(min(a, b), min(c, d))), hi = max(M, max(max(a, b), max(c, d)));
  if (hi - lo < .016) return m; // sky, ceilings, plain walls, more than half of most views: nothing there to smooth or to sharpen
  vec4 e = abs(vec4(a4.a, b4.a, c4.a, d4.a) - ${(LEAF * .8).toFixed(5)}); if (hi - lo < max(.04, hi * .1) || min(min(e.x, e.y), min(e.z, e.w)) < ${(LEAF * .42).toFixed(5)}) return less ? enlarged(t, p) : crisp(t); // leaves are edges in all directions: smoothing makes thick lumps of them
  vec2 w = vec2(c + d - a - b, a + c - b - d); w = clamp(w / (min(abs(w.x), abs(w.y)) + max((a + b + c + d) * .03125, .0078125)), -8., 8.) * px;
  vec3 A = .5 * (T(t, p - w / 6.) + T(t, p + w / 6.)), B = A * .5 + .25 * (T(t, p - w * .5) + T(t, p + w * .5)); float l = L(B); return l < lo || l > hi ? A : B;
}
vec3 at(sampler2D t, vec4 part, bool less, bool edges) { px = part.zw; top = part.xy; vec2 p = vUv * top; return edges ? smoothed(t, p, less) : less ? enlarged(t, p) : crisp(t); }
void main() { vec3 c = uMix > 0. ? at(uFull, uPartF, uLessF, false) : vec3(0.); if (uMix < 1.) c = mix(at(uQuick, uPart, uLess, uEdges), c, uMix); if (uGlow > 0.) c = glowing(c, vUv); o = vec4(c, 1.); }`;

/** gfx: of the pipeline; gate: gate.js, it makes the programs; place(): 'in' a room, 'floor' an open storey, 'out'. params: ?quick=0 never; ?quick=scale[,kind] always so many pixels, always that kind */
export function createQuick({ renderer, gl, gfx, ctx, gate, params, place = () => 'out' }) {
  const state = renderer.state, props = renderer.properties, wish = params?.get('quick')?.split(',') || [], off = !gate || wish[0] === '0' || (ctx.deterministic && !wish.length), T = { /** for measurements: always this kind */ kind: isNaN(wish[1]) && wish[1] || '', /** … this share of the width */ scale: +wish[0] > 0 ? Math.min(1, +wish[0]) : 0 };
  const NOTE = key('steps'), note = (() => { try { const v = JSON.parse(localStorage.getItem(NOTE)); return v?.n === STEPS.length ? v : null; } catch { return null; } })(); let noted = JSON.stringify(note?.at); /** where the moving pictures have come to: the next visit begins there */ const keep = () => { const at = governor.all, t = JSON.stringify(at); if (t === noted || ctx.deterministic || T.scale || governor.half) return; noted = t; try { localStorage.setItem(NOTE, JSON.stringify({ n: STEPS.length, at, t: Date.now() })); } catch { /* storage is blocked */ } };
  const motion = createMotion(), capped = () => cap, easy = createGovernor({ ...EASILY, capped }), governor = createGovernor({ capped, known: note?.at, sure: Date.now() - note?.t < 6e5 /* ten minutes: it may be as warm as it was, or cold again */ }), patience = createPatience(), S = { /** what the last picture was */ kind: 'full', /** pictures of each kind */ full: 0, quick: 0, small: 0, /** programs that are ready for quick pictures, things that are not, what kept a picture from being quick */ ready: 0, cold: 0, lacks: {}, /** at the beginning of a visit: things in the view that still wait for their full programs; seconds after the page was opened when the full pictures took over */ left: 0, sharp: 0, w: 0, h: 0 }; ctx.motion = motion; ctx.store?.on?.('time', () => motion.drag());
  let part = '' /* what a rehearsal asks for */, W = 0, H = 0, w = 0, h = 0, A = null /* four samples, and the full picture they become */, B = null /* the quick picture they become */, C = null /* a full picture with fewer pixels than the canvas (MID) */, fast = false, some = false /* the full picture has fewer pixels than the canvas */, leads = null /* the ladder that chose the pixels of the last picture */, hurried = -1e9 /* when the last sudden movement was still under way */, kind = 'full', have = false /* a quick picture to fade from */, moving = false, hold = false /* this movement is too much for full pictures */, back = -1e9 /* when the full one came back */, came = -1e9 /* when something new last arrived */, cap /* the browser calls only 30 times a second (beat) */, beats = 0, gap = 0, shine = 1 /* share of the glow around lamps that is shown */, life = 0;
  const begins = !off && !wish.length && params?.get('first') !== '0' /* for comparisons: full programs first, and `small` pictures (the full shaders with fewer pixels) until there are short ones */, stays = params?.get('first') === '2' /* for tests: never a full picture */;
  let short = begins /* everything is drawn with the short programs */, idle = false /* … though the view rests, or only glides */, lacking = 1 /* things in the last such picture without a full program */, asking = 0 /* things in the view of a full picture that have no short one: they come with both */, todo = [], again = 0, since = 0 /* the model is on show */, tried = new WeakMap();

  // ---------------------------------------------------------------- memory
  const count = n => { const l = gl.getInternalformatParameter(gl.RENDERBUFFER, gl.RGBA8, gl.SAMPLES), ok = l ? [...l].filter(s => s <= n) : []; return ok.length ? Math.max(...ok) : 0; };
  const store = (format, s, a, b) => { const r = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, r); if (s > 1) gl.renderbufferStorageMultisample(gl.RENDERBUFFER, s, format, a, b); else gl.renderbufferStorage(gl.RENDERBUFFER, format, a, b); gl.bindRenderbuffer(gl.RENDERBUFFER, null); return r; };
  function picture(a, b) { const t = gl.createTexture(); state.activeTexture(gl.TEXTURE0); state.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, a, b); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t; }
  /** framebuffer as a target that three.js draws into without looking after it */
  function frame(color, depth, a, b) { const f = gl.createFramebuffer(); state.bindFramebuffer(gl.FRAMEBUFFER, f); if (color instanceof WebGLTexture) gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, color, 0); else gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, color); if (depth) gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depth); state.bindFramebuffer(gl.FRAMEBUFFER, null); const rt = new THREE.WebGLRenderTarget(a, b, { depthBuffer: !!depth }); renderer.setRenderTargetFramebuffer(rt, f); return { f, rt }; }
  function samples(a, b, n) { const s = count(n), color = store(gl.RGBA8, s, a, b), depth = store(gl.DEPTH_COMPONENT32F, s, a, b); return { w: a, h: b, color, depth, ...frame(color, depth, a, b) }; }
  function drop(o) { if (!o) return null; for (const k of ['color', 'depth']) if (o[k]) gl.deleteRenderbuffer(o[k]); for (const f of [o.f, o.to?.f]) if (f) { gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null); state.unbindTexture?.(); gl.deleteFramebuffer(f); } if (o.tex) { gl.deleteTexture(o.tex); for (const u of [U.uFull, U.uQuick]) if (u.value.sourceTexture === o.tex) u.value.sourceTexture = null; /* the pictures behind the loading screen do not go to the canvas: the first one after them would still ask for it */ } o.rt?.dispose(); o.to?.rt.dispose(); return null; }
  let D = null, on = null; /** one sample per pixel: drawn straight into the picture */ const plain = (a, b) => { const tex = picture(a, b), depth = store(gl.DEPTH_COMPONENT32F, 0, a, b); return { w: a, h: b, tex, depth, ...frame(tex, depth, a, b) }; };
  /** buffers of exactly this size, with n samples */ const own = (a, b, n) => { if (D && (D.w !== a || D.h !== b || D.n !== n)) D = drop(D); return D ||= Object.assign(n > 1 ? samples(a, b, n) : plain(a, b), { n }); };
  /** samples of a quick picture */ const many = () => T.n || 1; let tiny = null /* where things are drawn for the first time */;
  const largest = () => T.scale || 1, /** pixels of a side that has x of them on the screen. All of them means exactly these: 1179 on an iPhone 15 or 16, an odd number */ share = (x, s) => (s >= 1 ? x : Math.min(x, Math.max(8, Math.round(x * s / 2) * 2)));
  function full() { if (!A) { A = samples(W, H, 4); A.tex = picture(W, H); A.to = frame(A.tex, null, W, H); } return A; }
  function small() { if (!B) { const a = share(W, largest()), b = share(H, largest()); B = { w: a, h: b, tex: picture(a, b) }; Object.assign(B, frame(B.tex, null, a, b)); have = false; } return B; }
  /** share of the width that a full picture has while the view moves slowly or has only just come to rest */ const middle = () => (T.kind || T.scale ? 1 : Math.min(1, Math.sqrt(MID / Math.max(1, W * H))));
  function mid() { const a = share(W, middle()), b = share(H, middle()); if (C && (C.w !== a || C.h !== b)) C = drop(C); if (!C) { C = { w: a, h: b, tex: picture(a, b) }; Object.assign(C, frame(C.tex, null, a, b)); } return C; }
  function use(o, a, b, one = false) { const { rt } = o; rt.viewport.set(0, 0, a, b); rt.scissor.set(0, 0, one ? 1 : a, one ? 1 : b); rt.scissorTest = one; renderer.setRenderTarget(rt); }
  /** the samples become a picture. What is not needed afterwards never leaves the chip */
  function settle(from, to, a, b) { gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.DEPTH_ATTACHMENT]); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, from.f); state.bindFramebuffer(gl.DRAW_FRAMEBUFFER, to.f); gl.blitFramebuffer(0, 0, a, b, 0, 0, a, b, gl.COLOR_BUFFER_BIT, gl.NEAREST); gl.invalidateFramebuffer(gl.READ_FRAMEBUFFER, [gl.COLOR_ATTACHMENT0]); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null); }

  // ---------------------------------------------------------------- what has been drawn in the quick way
  const list = m => (Array.isArray(m) ? m : [m]), twin = m => m.userData.quick || m, done = new Set(), queue = []; let known = new WeakMap(), changed = true, looked = 0, sent = null /* a mark behind the last first draw */, busy = false;
  const isKnown = (m, f) => known.get(m)?.has(f), learn = (m, f) => { let s = known.get(m); if (!s) known.set(m, s = new Set()); s.add(f); }, programs = new Map() /* materials with the same text and switches share one program: known before three.js is asked for it */;
  const program = (m, mesh) => { const k = m.userData.kind && `${m.userData.kind}|${mesh.isInstancedMesh ? 1 : 0}${mesh.isBatchedMesh ? 1 : 0}`, p = props.get(m).currentProgram; if (p) { if (k) programs.set(k, p); return p; } const q = k ? programs.get(k) : undefined; return q?.program ? q : undefined /* it has gone with the last material that used it */; };
  const code = (m, f, mesh) => { const p = program(m, mesh); return p ? `${p.id}|${f}|${m.transparent ? 1 : 0}` : ''; };
  /** may this thing be drawn in the quick way without anybody waiting for it? note: keep in mind what it lacks */
  function knows(it, note = false) {
    const m = it.mesh, a = m.material; if (it.qA === a && it.qG === m.geometry && it.qL === life) return true; const f = gate.form(m.geometry);
    for (const q of list(a)) { if (!q.visible) continue; const t = twin(q); if (isKnown(t, f)) continue; if (!done.has(code(t, f, m) || '-')) { if (note) { changed = true; const n = `${t.name}|${f}|${program(t, m) ? 'program' : 'nothing'}`; S.lacks[n] = (S.lacks[n] || 0) + 1; } return false; } learn(t, f); } it.qA = a; it.qG = m.geometry; it.qL = life; return true;
  }
  /** large things in the view first, then the rest */ const near = it => (it.seen || it.asks ? 1e3 : 0) + (it.r >= 0 ? it.r / Math.max(1, it.d) : 1);
  /** what else is there? */
  function look(items) {
    changed = false; looked = motion.dt ? performance.now() : 0; queue.length = 0; const seen = new Set();
    for (const it of items) { const m = it.mesh, u = m.userData; if (!it.vis || it.top || u.fine === true || u.shadowOnly || u.unseen) continue; for (const g of shapesOf(m)) { if (!g) continue; const f = gate.form(g); for (const q of list(m.material)) { if (!q.visible) continue; const t = twin(q), k = `${t.id}|${f}`; if (seen.has(k) || isKnown(t, f)) continue; seen.add(k); queue.push({ it, g, t, f, near: near(it) }); } } it.asks = false; }
    // An open storey brings panes without a number, lit by its light map: the only kind that nothing in a closed house shows. A pane with the corners of such a wall makes its program ahead of time
    const flat = m => !m.isBatchedMesh && !m.isInstancedMesh && !Array.isArray(m.material), pane = items.find(it => it.vis && flat(it.mesh) && it.mesh.material.name === 'glass:lite'), wall = pane && items.find(it => it.vis && flat(it.mesh) && it.mesh.material.name === 'lite:main:in:lm'), extra = wall && { it: pane, g: wall.mesh.geometry, t: twin(pane.mesh.material), f: gate.form(wall.mesh.geometry), near: 0 }; if (extra && !isKnown(extra.t, extra.f)) queue.push(extra);
    queue.sort((a, b) => a.near - b.near); S.cold = queue.length; // taken from the end
  }
  /** every version of its geometry that a view may ask for */ const shapesOf = m => m.userData.versions?.() || [m.geometry], as = (m, g, material = m.material) => (g === m.geometry && material === m.material ? m : Object.create(m, { geometry: { value: g }, material: { value: material } }));
  const mark = () => { const f = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); if (f) { gl.flush(); sent = { f, n: 0, t: performance.now() }; } };
  /** has the card finished with what was drawn for the first time? */ const through = () => { if (!sent) return true; if (++sent.n < 2 || (gl.getSyncParameter(sent.f, gl.SYNC_STATUS) !== gl.SIGNALED && performance.now() - sent.t < 3000)) return false; gl.deleteSync(sent.f); sent = null; return true; };

  // ---------------------------------------------------------------- short programs first, full ones behind them
  /** has it a full program that was drawn already? What never gets one must not hold up the others */ const has = it => gate.has(it) || tried.get(it) > 12;
  /** may this thing be in the picture that is being made? Asked for everything in the view, once per picture */
  function lets(it) {
    if (!begins || T.kind || it.top) return gate.ok(it); const m = it.mesh, a = m.material, fine = m.userData.fine === true /* only in full pictures */;
    if (!short) { if (gate.has(it)) return true; if (fine || knows(it)) return gate.ok(it); asking++; it.asks = changed = true; return false; } // what came with a full program alone would vanish when the view begins to move
    if (fine || (!Array.isArray(a) && !a.visible) || knows(it)) return true;
    if (it.of !== a) { it.of = a; it.short = Object.create(it, { mesh: { value: Object.create(m, { material: { value: Array.isArray(a) ? a.map(twin) : twin(a) } }) }, depth: { value: null }, seen: { get: () => it.seen, set(v) { it.seen = v; } } }); } return gate.ok(it.short);
  }
  /** it is drawn with its short program now: known from here on */
  function meet(it) { const m = it.mesh, a = m.material; if (it.qA === a && it.qG === m.geometry && it.qL === life) return; const f = gate.form(m.geometry); for (const q of list(a)) if (q.visible) { const t = twin(q), c = code(t, f, m); if (c) done.add(c); learn(t, f); } it.qA = a; it.qG = m.geometry; it.qL = life; S.ready = done.size; }
  /** the view rests: the full programs of what is in it, then of what has been in it, three kinds at a time; and one first draw per picture */
  function fill(items, draw) {
    if (busy || !through()) return; const t = performance.now(), sort = m => list(m.material).map(q => twin(q).userData.kind || q.id).join();
    if (!todo.length) { if (t < again && !(short && lacking)) return; again = t + 500; todo = items.filter(it => { const u = it.mesh.userData; return it.vis && !it.top && !u.shadowOnly && !u.unseen && (it.seen || it.qL === life) && !has(it); }).sort((a, b) => near(a) - near(b)); }
    while (todo.length) { // from the end
      const it = todo[todo.length - 1], m = it.mesh; if (!it.vis || has(it)) { todo.pop(); continue; } tried.set(it, (tried.get(it) || 0) + 1);
      if (gate.free(it) === 0) { const mine = life, kinds = new Set(), go = []; for (let i = todo.length - 1; i >= 0; i--) { const e = todo[i].mesh, k = sort(e); if (!kinds.has(k)) { if (kinds.size > 2) continue; kinds.add(k); } go.push(e); } busy = true; gate.prepare(go).catch(() => {}).then(() => { if (mine === life) busy = false; }); return; }
      todo.pop(); const a = full(); use(a, a.w, a.h, true); draw(it, m.material); gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.COLOR_ATTACHMENT0, gl.DEPTH_ATTACHMENT]); use(a, a.w, a.h); gate.passed(it); mark(); return;
    }
  }
  /** While the view rests: programs, a few at a time, and one first draw per picture into the corner of a single pixel. draw(it, material). hurry: the view moves and something in it keeps the picture from being quick; what has its program already
   *  is worth one longer picture then, a new program is not */
  function warm(items, draw, hurry = false) {
    if (off || !gate || busy || !through()) return;
    if (!queue.length) { if (!changed || performance.now() - looked < 300) return; look(items); if (!queue.length) return; }
    if (hurry) { const i = queue.findLastIndex(e => e.it.seen && program(e.t, e.it.mesh)?.isReady()); if (i < 0) { queue.length = 0; changed = true; return; } queue.push(...queue.splice(i, 1)); }
    for (let n = 0; n < 12 && queue.length; n++) {
      const e = queue[queue.length - 1], c = code(e.t, e.f, e.it.mesh), p = program(e.t, e.it.mesh);
      if (!c || !p.isReady()) { const mesh = as(e.it.mesh, e.g, e.t), mine = life; busy = true; gate.prepare([mesh]).catch(() => {}).then(() => { if (mine === life) busy = false; }); return; } // one program at a time: whatever is asked for meanwhile waits behind it in the other process
      queue.pop(); S.cold = queue.length; if (done.has(c)) { learn(e.t, e.f); continue; } if (!e.it.vis || !list(e.it.mesh.material).some(q => twin(q) === e.t)) continue;
      { const a = many() > 1 ? full() : tiny ||= plain(8, 8); G.uCutAt.value = many() > 1 ? .05 : .5; use(a, a.w, a.h, true); draw(e.it, e.t, e.g); use(a, a.w, a.h); } done.add(c); learn(e.t, e.f); S.ready = done.size; mark(); return;
    }
  }

  // ---------------------------------------------------------------- one picture
  const pass = gfx.material('to the canvas', FINAL, { uFull: { value: new THREE.ExternalTexture(null) }, uQuick: { value: new THREE.ExternalTexture(null) }, uPart: { value: new THREE.Vector4() }, uPartF: { value: new THREE.Vector4() }, uMix: { value: 1 }, uLess: { value: false }, uLessF: { value: false }, uEdges: { value: false }, uCrisp: { value: CRISP }, uGlare: { value: null }, uGlow: { value: 0 } }), U = pass.uniforms, glare = off || tight || params?.get('glare') === '0' ? null : createGlare({ gfx, renderer, gl });
  const self = {
    stats: S, motion, governor, patience, twin, lets, /** something in the view has no full program yet, or the view moves quickly: everything is drawn with the short ones */ get short() { return short; }, /** things that a full picture leaves out because they have no short program */ get asking() { return asking; },
    get place() { return place(); }, /** the picture is drawn with short programs */ get fast() { return fast; }, /** … because it moves quickly: with fewer pixels, too */ get quick() { return fast && !idle; }, get kind() { return kind; }, /** ms of rest from which on pictures need not follow each other without a gap */ get calm() { return idle ? (governor.scale < .7 ? LINGER : 1 / 0 /* behind every picture something is made for the full ones */) : patience.slow(place()) ? LINGER : 600; }, /** … and ms from one to the next that leave the chip time to breathe: the first picture of a movement waits for all that are under way */ get pause() { return Math.max(idle && governor.scale < .7 ? 45 : 0, Math.min(80, patience.slow(place()) * 1.4 * (motion.rest < STILL ? 1 : .9 / middle() ** 2 /* it was measured with fewer pixels */))); }, /** share of the full picture while it comes back */ get mix() { return !have || fast ? 1 : Math.min(1, (performance.now() - back) / FADE); },
    /** for measurements: { kind: 'full' | 'small' | 'quick' | '' as usual, scale: 0 as usual, thrift, n (samples), ease: undefined as usual } */ set(o) { Object.assign(T, o); B = drop(B); C = drop(C); D = drop(D); have = false; U.uQuick.value.sourceTexture = null; }, /** things have come, gone or changed */ touch() { changed = true; },
    /** a picture that nobody sees (core/rehearsal.js): 'full', 'quick' if everything in it has its short program, '' = it is over */ set part(v) { part = v; if (!v) have = false; },
    /** a visit that never gets full pictures (tests) */ stays,
    /** How often does the browser call, however little a picture costs? 60 times a second, or 30 in low power mode and where iOS cools the phone down. In a movement a phone that is merely slow shows 33 ms as well; at rest it can be told apart. ms: between two calls the first of which drew nothing (main.js) */
    beat(ms) { if (!(ms < 250)) return; gap = beats++ ? Math.min(gap, ms) : ms; if (gap < 25) cap = false; else if (beats > 1 && performance.now() - came > 400 /* files keep the page busy as well */) cap = true; }, /** this rest has not shown it yet: the next call may do without a picture */ get beating() { return beats < 2 && !(beats && gap < 25); }, /** true, false, or undefined: not known yet */ get capped() { return cap; },
    resize(a, b) { if (a === W && b === H) return; W = a; H = b; glare?.resize(a, b); A = drop(A); B = drop(B); C = drop(C); D = drop(D); have = false; U.uQuick.value.sourceTexture = null; },
    /** before the camera is read for a picture: which one, with how many pixels? dt 0: a photo → [width, height] */
    begin(cam, dt, js, far) {
      const last = fast, was = fast && !idle, p = place(), now = performance.now(); if (ctx.assets?.pending > 0 || gate?.stats.waiting > 0 || (sent && now - sent.t < 250) /* something was drawn for the first time just now */) came = now; const new_ = now - came < 400; /* files come one after the other, with some pictures in between: still the same crowd */ cam.updateMatrixWorld(); if (dt > 0) motion.look(cam, far); else shine = 1;
      if (motion.fast && !moving) { patience.begin(); beats = 0; } else if (dt > 0 && kind === 'full' && (moving || motion.rest < Math.min(580, self.calm))) patience.take(p, motion.dt, js, new_, cap ?? governor.half, moving); moving = motion.fast; // the last picture was a full one: of a slow movement, or of the first .6 s of rest, when they still follow each other without a gap (main.js)
      hold = moving && (hold || !patience.has(p)); if (moving && todo.length) { todo.length = 0; again = 0; } // the full programs of what is in the view after this movement come first
      const quick = !off && dt > 0 && (T.kind ? T.kind !== 'full' : part ? part === 'quick' : moving && (motion.sudden || (was && !motion.eased) || hold)); // once it is quick it stays so until the view rests, or, where the phone can do it, glides on slowly after a sudden movement. No going back because some seconds are over: the first full picture is a late one
      if (begins) { if (quick || (moving && !last && (asking || gate.stats.waiting > 0)) /* something new comes into the view of a slow movement: it shows as soon as its short program is there */) short = true; else if (short && !lacking && !stays && globalThis.__READY && (!last || !(dt > 0) || motion.rest > LINGER || patience.has(p))) { short = false; S.sharp ||= +(performance.now() / 1000).toFixed(1); } asking = 0; }
      fast = quick || (short && !T.kind); idle = fast && !quick;
      if (motion.sudden) hurried = now; if (quick || (idle && dt > 0 && motion.rest <= LINGER)) { // as many pixels as this kind of movement can have, also in the quarter of a second after it: a finger that flicks again and again is back before it is over, and would have to wait for a larger one. Where nearly all go, all of them
        const g = now - hurried < 700 ? governor : easy, on = g === leads && p === g.place; if (!on) g.begin(p); leads = g; const n = T.scale || (part ? STEPS.at(-1) /* nobody sees it: what counts is that everything was drawn */ : on && (quick || moving) /* slowly, while something still lacks its full program. Up to release 47 nobody was asked here: the film of a warm phone shows every pixel, at 24 to 33 pictures a second */ ? g.take(motion.dt, js, new_) : g.scale), s = Math.min(largest(), idle && !moving && n > .8 ? 1 : n); w = share(W, s); h = share(H, s); if (quick || (moving && s < .8)) motion.thrift = T.thrift ?? (s > .7 ? 1 : s > .45 ? 2 : 3); else if (motion.rest > LINGER * .7) motion.thrift = 0; /* the lists of models are made before the picture is (instancer.js): the first full one has all of them */ return [w, h];
      }
      leads = null; const less = some, calm = !(dt > 0 && (moving || motion.rest < STILL)), s = part || calm ? 1 : middle(); motion.thrift = part || !calm ? 0 : -1; w = share(W, s); h = share(H, s); if (fast) { some = false; return [w, h]; } some = s < 1; if (last || (less && !some)) { back = now; if (last) { patience.begin(); keep(); } have = have || (less && !last); if (motion.speed > .002) have = false; /* no fading while it glides: two pictures of different moments would be a double one */ } if (!(dt > 0)) have = false; return [w, h];
    },
    /** after the camera and before the first draw: the target is bound and empty afterwards. lists: what may be in the view → true: with the short shaders */
    open(lists) {
      kind = fast ? 'quick' : 'full'; if (T.kind) kind = T.kind; else if (short) { lacking = 0; for (const l of lists) for (const it of l) if (it.seen) { if (it.mesh.userData.fine !== true) meet(it); if (!has(it)) lacking++; } S.left = lacking; } else if (fast) { search: for (const l of lists) for (const it of l) if (it.seen && it.mesh.userData.fine !== true && !knows(it, true)) { kind = 'small'; break search; } }
      const s = w / W, n = kind === 'quick' ? many() : 4, o = on = kind === 'full' ? full() : n < 2 || s < OWN + .01 ? own(w, h, n) : full(), { uMipBias: bias, uEase: ease } = ctx.materials?.uniforms || {}; if (ease) ease.value = T.ease ?? (s < EASY + .01 ? 1 : 0); if (bias) bias.value = kind === 'full' ? -.4 : -.1 + .35 * Math.log2(s); /* textures a little finer than the pixels ask for: nothing flickers in a picture that rests, and the eye follows a slow one */ if (kind !== 'full' ? n > 1 : some) kind !== 'full' ? small() : mid() /* made before the target is bound: afterwards nothing would be bound any more */; G.uCutAt.value = n > 1 ? .05 : .5; use(o, w, h); renderer.setClearColor(0x000000, 0); renderer.clear(true, true, false); S.kind = kind; S[kind]++; S.w = w; S.h = h; return kind === 'quick';
    },
    /** everything is drawn: to the canvas with it */
    close() {
      const one = on.n === 1, q = one ? on : B; if (kind === 'full') { if (some) { mid(); settle(A, C, w, h); } else settle(A, A.to, W, H); } else if (one) gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.DEPTH_ATTACHMENT]); else settle(on, B, w, h); if (fast) have = true; const now = fast ? { tex: q.tex, w: q.w, h: q.h } : some ? C : { tex: A.tex, w: W, h: H }, part_ = [w / now.w, h / now.h, 1 / now.w, 1 / now.h], less = w < W || h < H; if (part) return;
      const mix = fast ? 0 : self.mix; if (!fast && mix >= 1) have = false; U.uCrisp.value = T.crisp ?? CRISP; U.uMix.value = mix * mix * (3 - 2 * mix); if (fast || mix >= 1 /* the next one fades in over this one */) { U.uQuick.value.sourceTexture = now.tex; U.uPart.value.set(...part_); U.uLess.value = less; U.uEdges.value = fast && one; } U.uFull.value.sourceTexture = now.tex; U.uPartF.value.set(...part_); U.uLessF.value = less; if (glare) { const on = !fast || w > W * (OWN + .01) || (idle && motion.rest > LINGER), k = (T.glare ?? glow.strength) * (shine = on ? Math.min(1, shine + motion.dt / GLOWS) : Math.max(0, shine - motion.dt / FADES)); U.uGlare.value = glare.draw(now.tex, part_[0], part_[1], k, glow.inside); U.uGlow.value = k; }
      pass.uniformsNeedUpdate = true; gfx.draw(pass, null);
    },
    /** before the picture, may draw one thing for the first time */
    ahead(items, draw) {
      if (!begins) { if (fast) { if (S.kind === 'small' && !T.kind && governor.spent) warm(items, draw, true) /* a first draw takes 60 to 100 ms: only when the pictures are too slow without it */; } else if ((motion.rest > 150 || !globalThis.__READY) && self.mix >= 1) warm(items, draw); return; }
      if (part || (fast && !idle) || !globalThis.__READY /* behind the loading screen the gate does it */ || motion.rest < 150 || self.mix < 1 /* the fading comes first */) return; warm(items, draw); const t = performance.now(); since ||= t; if (motion.rest > 700 && t - since > 2000 /* each of these first draws takes 0.1 to 0.2 s: later than a finger that flicks again and again comes back, and than the first one after the loading screen */ && !queue.length && !stays) fill(items, draw);
    },
    lost() { life++; short = begins; idle = false; lacking = 1; asking = again = 0; todo.length = 0; tried = new WeakMap(); A = B = C = D = tiny = null; glare?.lost(); have = busy = some = false; sent = null; known = new WeakMap(); done.clear(); programs.clear(); queue.length = 0; changed = true; S.ready = 0; }, dispose() { self.resize(0, 0); tiny = drop(tiny); glare?.dispose(); pass.dispose(); },
  };
  return self;
}
