// Phones (direct): two pictures of one view.
// full   while the view rests, and while it moves slowly as long as the phone keeps up (createPatience): every pixel of the canvas, four samples per pixel, the complete shaders
// quick  while it moves fast: the short text of the surface shader (glsl/lite.glsl.js), one sample per pixel with the edges smoothed afterwards, and as many pixels as the phone manages from one refresh of the screen to the next (createGovernor)
// small  stands in for quick as long as something in the view has never been drawn that way: the full shaders with fewer pixels. The first draw of a program with another number of samples makes its code for the chip once more (Metal), and
//        that would be a jolt in the middle of a movement. So everything is drawn once into the corner of a single pixel while the view rests, one thing after the other (warm)
// When the view comes to rest, the full picture comes back at once and is faded in over the last quick one. After a flick it glides on for a second; as soon as that is slow enough for the eye to follow, the full picture is back, too, without fading.
// All of them are drawn into memory of their own; one small pass brings them to the canvas, which has neither samples nor depth itself. So both together need what the canvas alone needed before, plus about 15 MB.
import * as THREE from 'three';
import { G } from './globals.js';
import { flow } from '../core/brake.js';

/** share of the width of the canvas that is drawn in motion. Never all of it: a phone lowers the clock of its graphics chip when it gets warm, down to a third, and nothing tells a page about it before the pictures come late */
export const STEPS = [.85, .72, .6, .5];
const SLOW = 20 /* ms per picture from which on there are too many pixels: 60 a second are wanted, 30 are the least */, VERY = 30, FINE = 17.9 /* … up to which there may be more of them */, GOOD = 40 /* pictures in a row that have to be fine before */, SHUT = 1e4 /* ms of movement for which a step that failed stays closed, twice as long every time */;

/** ms per picture without the two longest of them: a file, the garbage collector or another window make single long ones, the pixels make all of them longer */
const usual = win => { const s = [...win].sort((a, b) => a - b).slice(0, -2); return s.reduce((a, b) => a + b, 0) / s.length; };

/** How many pixels a moving picture gets. One memory per kind of place: a lobby costs more than the house from outside. first: where it begins there */
export function createGovernor({ first = { in: 1, out: 0, floor: 1 }, steps = STEPS } = {}) {
  const at = { ...first }, shut = {}; let place = 'out', win = [], skip = 2, good = 0, even = 0, half = false /* only every other refresh gets a picture, whatever it costs: low power mode */, clock = 0;
  const turn = () => { win = []; skip = 2; good = 0; }, open = i => !(shut[place + i]?.until > clock), fail = i => { const s = shut[place + i] ||= { n: 0, until: 0 }; s.until = clock + SHUT * 2 ** Math.min(5, s.n++); };
  const g = {
    get step() { return at[place]; }, get scale() { return steps[at[place]]; }, get half() { return half; }, get place() { return place; }, /** there are no pixels left to give away */ get spent() { return !half && at[place] === steps.length - 1; },
    /** a movement begins, or goes on in another kind of place */ begin(p = place) { place = p in at ? p : 'out'; turn(); },
    /** one picture of the movement. dt: ms since the last one, js: ms of our own code in it, busy: something new arrives, a step that fails meanwhile is not to blame → share of the width */
    take(dt, js = 0, busy = false) {
      clock += dt; if (skip > 0) { skip--; return g.scale; } if (!(dt < 250) || js > dt * .7) return g.scale; // the page was asleep, or it is not the pixels that it waits for
      even = dt > 31 && dt < 36 ? even + 1 : 0; win.push(dt); if (win.length > 8) win.shift(); if (win.length < 5) return g.scale;
      const m = usual(win), [slow, very, fine] = half ? [37, 48, 34.6] : [SLOW, VERY, FINE], i = at[place], last = steps.length - 1;
      if (half && m < 25) { half = false; turn(); }
      else if (m > slow) { good = 0; if (i < last) { if (!busy) fail(i); at[place] = Math.min(last, i + (m > very ? 2 : 1)); turn(); } else if (!half && even > 12) { half = true; at[place] = last - 1; for (const k in shut) if (k.startsWith(place)) delete shut[k]; turn(); } }
      else if (m < fine && ++good > GOOD) { good = 0; if (i > 0 && open(i - 1)) { at[place] = i - 1; turn(); } }
      return g.scale;
    },
  };
  return g;
}

/** Slow movements keep the full picture as long as the phone keeps up with it. Where it did not, they are drawn quickly for the next 20 seconds, twice as long every time. One memory per kind of place */
export function createPatience({ clock = () => performance.now(), most = 19.5, shut = 2e4 } = {}) {
  const at = {}; let win = [], skip = 2;
  return {
    /** a movement begins */ begin() { win = []; skip = 2; }, /** may a slow movement there have full pictures? */ has: place => !(at[place]?.until > clock()),
    /** one full picture of a slow movement. dt: ms since the last one, js: ms of our own code in it, busy: something new arrives, half: only every other refresh gets a picture anyway */
    take(place, dt, js = 0, busy = false, half = false) {
      if (skip > 0) { skip--; return; } if (!(dt < 250) || js > dt * .7 || busy) return; win.push(dt); if (win.length > 8) win.shift(); if (win.length < 6) return;
      if (usual(win) > (half ? 37 : most)) { const s = at[place] ||= { n: 0, until: 0 }; s.until = clock() + shut * 2 ** Math.min(3, s.n++); win = []; }
    },
  };
}

/** Does the picture move, and how fast? height: of the canvas in pixels; begins, ends: heights per second. A drag of the hour counts as well when the pictures of it come late */
export function createMotion({ clock = () => performance.now(), begins = .024, ends = .0065, sudden = .3, eases = .045, calm = 80 } = {}) {
  const pose = new Float64Array(10); let t0 = -1e9, last = 0 /* when it moved last at all */, slow = 0 /* since when it has been slow */, soft = 0 /* … and since when it only glides on after a sudden movement */, dragged = -1e9, late = 0, heavy = false, ride = 0 /* a flight: 1 it has only just begun and is still slow, 2 it has been fast */, known = false, sum = 0, n = 0;
  const m = {
    /** it moves */ fast: false, /** … and was fast at some time since it began, or the hour is dragged and that is slow */ sudden: false, /** it was sudden, and only glides on slowly: about a pixel per picture, the eye can follow that */ eased: false, /** ms since the picture last moved */ rest: 1e9, /** heights per second */ speed: 0, /** ms between the last two pictures */ dt: 0, /** pictures a second in the last movements, 0 = there was none yet */ fps: 0, /** how much may be left out of the picture: 0 nothing, 1 it moves fast, 2 … and the phone does not keep up */ thrift: 0,
    /** the hour is being moved */ drag() { dragged = clock(); }, get dragging() { return clock() - dragged < 200; },
    /** a flight begins (it will be fast in a moment: quick pictures from the first one on) or is over */ ride(on) { ride = on ? 1 : 0; },
    /** once per picture, before it is drawn. far: metres to what is looked at */
    look(cam, far) {
      const t = clock(), M = cam.matrixWorld.elements, P = cam.projectionMatrix.elements, now = [M[8], M[9], M[10], M[12], M[13], M[14], P[5], P[0], P[8], P[9]], d = now.map((x, i) => x - pose[i]), dt = m.dt = Math.min(250, Math.max(4, t - t0)); pose.set(now); t0 = t;
      let px = known ? (Math.hypot(d[0], d[1], d[2]) + Math.hypot(d[3], d[4], d[5]) / Math.max(1, far) + Math.abs(d[6] / P[5]) + Math.abs(d[7] / P[0])) * P[5] * .5 + (Math.abs(d[8]) * P[5] / P[0] + Math.abs(d[9])) * .5 : 0; if (px > .6) px = 0; /* another view altogether: a cut */ known = true; const on = m.fast && m.speed > 0; m.speed = px * 1000 / dt; if (on && m.speed > 0) { sum += dt; n++; if (n >= 12) m.fps = n * 1000 / sum; if (n > 120) { sum *= .5; n *= .5; } }
      if (m.speed > .001 || m.dragging) last = t; m.rest = t - last; if (!m.dragging) { late = 0; heavy = false; } else if (!heavy) { late = dt > 24 ? late + 1 : Math.max(0, late - .25); heavy = late > 3; } // once it is too slow it stays quick until the hour is let go
      if (ride === 1 && m.speed > eases) ride = 2; const off = heavy || ride === 1; if (m.speed > begins || off) { m.fast = true; slow = 0; if (m.speed > sudden || off) { m.sudden = true; m.eased = false; } } else if (m.fast && m.speed < ends) { slow ||= t; if (t - slow >= calm) m.fast = m.sudden = m.eased = false; } else slow = 0;
      if (m.sudden && m.speed < eases && !off) { soft ||= t; if (t - soft >= 50) { m.sudden = false; m.eased = true; } } else soft = 0; return m;
    },
  };
  return m;
}

const FADE = 140 /* ms */;
/** FXAA (Timothy Lottes, NVIDIA, 2009) at the places of a smaller picture that is enlarged at the same time */
const FINAL = /* glsl */`uniform sampler2D uFull, uQuick; uniform vec4 uPart; uniform float uMix; uniform bool uEdges; in vec2 vUv; layout(location=0) out vec4 o;
vec2 px; vec4 Q(vec2 p) { return textureLod(uQuick, clamp(p, px * .5, uPart.xy - px * .5), 0.); } vec3 T(vec2 p) { return Q(p).rgb; } float L(vec3 c) { return dot(c, vec3(.299, .587, .114)); }
vec3 quick() {
  px = uPart.zw; vec2 p = vUv * uPart.xy; vec4 m4 = Q(p); vec3 m = m4.rgb; if (!uEdges) return m; vec4 a4 = Q(p - px), b4 = Q(p + vec2(px.x, -px.y)), c4 = Q(p + vec2(-px.x, px.y)), d4 = Q(p + px);
  if (min(m4.a, min(min(a4.a, b4.a), min(c4.a, d4.a))) < .95) return m; // leaves are edges in all directions: smoothing makes thick lumps of them
  float M = L(m), a = L(a4.rgb), b = L(b4.rgb), c = L(c4.rgb), d = L(d4.rgb), lo = min(M, min(min(a, b), min(c, d))), hi = max(M, max(max(a, b), max(c, d)));
  if (hi - lo < max(.04, hi * .1)) return m; vec2 w = vec2(c + d - a - b, a + c - b - d); w = clamp(w / (min(abs(w.x), abs(w.y)) + max((a + b + c + d) * .03125, .0078125)), -8., 8.) * px;
  vec3 A = .5 * (T(p - w / 6.) + T(p + w / 6.)), B = A * .5 + .25 * (T(p - w * .5) + T(p + w * .5)); float l = L(B); return l < lo || l > hi ? A : B;
}
void main() { vec3 c = uMix > 0. ? texelFetch(uFull, ivec2(gl_FragCoord.xy), 0).rgb : vec3(0.); if (uMix < 1.) c = mix(quick(), c, uMix); o = vec4(c, 1.); }`;

/** gfx: of the pipeline; gate: gate.js, it makes the programs; place(): 'in' a room, 'floor' an open storey, 'out'. params: ?quick=0 never; ?quick=scale[,samples[,kind]] always so many pixels and samples, always that kind */
export function createQuick({ renderer, gl, gfx, ctx, gate, params, place = () => 'out' }) {
  const state = renderer.state, props = renderer.properties, wish = params?.get('quick')?.split(',') || [], off = !gate || wish[0] === '0' || (ctx.deterministic && !wish.length), T = { /** for measurements: always this kind */ kind: wish[2] || '', /** … this share of the width */ scale: +wish[0] > 0 ? Math.min(1, +wish[0]) : 0, /** … so many samples */ samples: +wish[1] > 1 ? +wish[1] : 1 };
  const motion = createMotion(), governor = createGovernor(), patience = createPatience(), S = { /** what the last picture was */ kind: 'full', /** pictures of each kind */ full: 0, quick: 0, small: 0, /** programs that are ready for quick pictures, things that are not, what kept a picture from being quick */ ready: 0, cold: 0, lacks: {}, /** things that were drawn once, out of sight; that still have to be */ met: 0, unseen: 0, w: 0, h: 0 }; ctx.motion = motion; ctx.store?.on?.('time', () => motion.drag());
  let W = 0, H = 0, w = 0, h = 0, A = null /* four samples, and the picture they become */, B = null /* the quick one */, C = null /* … with samples, for comparisons */, fast = false, kind = 'full', have = false /* a quick picture to fade from */, moving = false, back = -1e9 /* when the full one came back */, life = 0;

  // ---------------------------------------------------------------- memory
  const count = n => { const l = gl.getInternalformatParameter(gl.RENDERBUFFER, gl.RGBA8, gl.SAMPLES), ok = l ? [...l].filter(s => s <= n) : []; return ok.length ? Math.max(...ok) : 0; };
  const store = (format, s, a, b) => { const r = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, r); if (s > 1) gl.renderbufferStorageMultisample(gl.RENDERBUFFER, s, format, a, b); else gl.renderbufferStorage(gl.RENDERBUFFER, format, a, b); gl.bindRenderbuffer(gl.RENDERBUFFER, null); return r; };
  function picture(a, b) { const t = gl.createTexture(); state.activeTexture(gl.TEXTURE0); state.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, a, b); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t; }
  /** framebuffer as a target that three.js draws into without looking after it */
  function frame(color, depth, a, b) { const f = gl.createFramebuffer(); state.bindFramebuffer(gl.FRAMEBUFFER, f); if (color instanceof WebGLTexture) gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, color, 0); else gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, color); if (depth) gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depth); state.bindFramebuffer(gl.FRAMEBUFFER, null); const rt = new THREE.WebGLRenderTarget(a, b, { depthBuffer: !!depth }); renderer.setRenderTargetFramebuffer(rt, f); return { f, rt }; }
  function samples(a, b, n) { const s = count(n), color = store(gl.RGBA8, s, a, b), depth = store(gl.DEPTH_COMPONENT32F, s, a, b); return { w: a, h: b, color, depth, ...frame(color, depth, a, b) }; }
  function drop(o) { if (!o) return null; for (const k of ['color', 'depth']) if (o[k]) gl.deleteRenderbuffer(o[k]); for (const f of [o.f, o.to?.f]) if (f) { gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null); state.unbindTexture?.(); gl.deleteFramebuffer(f); } if (o.tex) gl.deleteTexture(o.tex); o.rt?.dispose(); o.to?.rt.dispose(); return null; }
  const largest = () => (T.scale || STEPS[0]), even = x => Math.max(8, Math.round(x / 2) * 2);
  function full() { if (!A) { A = samples(W, H, 4); A.tex = picture(W, H); A.to = frame(A.tex, null, W, H); } return A; }
  function small() { if (!B) { const a = even(W * largest()), b = even(H * largest()); B = { w: a, h: b, tex: picture(a, b), depth: T.samples > 1 ? null : store(gl.DEPTH_COMPONENT32F, 0, a, b) }; Object.assign(B, frame(B.tex, B.depth, a, b)); if (T.samples > 1) C = samples(a, b, T.samples); have = false; } return B; }
  function use(o, a, b, one = false) { const { rt } = o; rt.viewport.set(0, 0, a, b); rt.scissor.set(0, 0, one ? 1 : a, one ? 1 : b); rt.scissorTest = one; renderer.setRenderTarget(rt); }
  /** the samples become a picture. What is not needed afterwards never leaves the chip */
  function settle(from, to, a, b) { gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.DEPTH_ATTACHMENT]); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, from.f); state.bindFramebuffer(gl.DRAW_FRAMEBUFFER, to.f); gl.blitFramebuffer(0, 0, a, b, 0, 0, a, b, gl.COLOR_BUFFER_BIT, gl.NEAREST); gl.invalidateFramebuffer(gl.READ_FRAMEBUFFER, [gl.COLOR_ATTACHMENT0]); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null); }

  // ---------------------------------------------------------------- what has been drawn in the quick way
  const list = m => (Array.isArray(m) ? m : [m]), twin = m => m.userData.quick || m, done = new Set(), queue = [], unseen = [] /* what no picture has had in it yet, the most important at the end */, once = params?.get('once') !== '0'; let known = new WeakMap(), met = new WeakMap() /* geometry → materials that it was drawn with */, changed = true, looked = 0, sent = null /* a mark behind the last first draw */, busy = false;
  const isMet = (g, m, now) => { const k = list(m)[0].id; let s = met.get(g); if (!now) return !!s?.has(k); if (!s) met.set(g, s = new Set()); s.add(k); };
  const isKnown = (m, f) => known.get(m)?.has(f), learn = (m, f) => { let s = known.get(m); if (!s) known.set(m, s = new Set()); s.add(f); }, programs = new Map() /* materials with the same text and switches share one program: known before three.js is asked for it */;
  const program = (m, mesh) => { const k = m.userData.kind && `${m.userData.kind}|${mesh.isInstancedMesh ? 1 : 0}${mesh.isBatchedMesh ? 1 : 0}`, p = props.get(m).currentProgram; if (p) { if (k) programs.set(k, p); return p; } const q = k ? programs.get(k) : undefined; return q?.program ? q : undefined /* it has gone with the last material that used it */; };
  const code = (m, f, mesh) => { const p = program(m, mesh); return p ? `${p.id}|${f}|${m.transparent ? 1 : 0}` : ''; };
  /** may this thing be drawn in the quick way without anybody waiting for it? */
  function ok(it) {
    const m = it.mesh, a = m.material; if (it.qA === a && it.qG === m.geometry && it.qL === life) return true; const f = gate.form(m.geometry);
    for (const q of list(a)) { if (!q.visible) continue; const t = twin(q); if (isKnown(t, f)) continue; if (!done.has(code(t, f, m) || '-')) { changed = true; const n = `${t.name}|${f}|${program(t, m) ? 'program' : 'nothing'}`; S.lacks[n] = (S.lacks[n] || 0) + 1; return false; } learn(t, f); } it.qA = a; it.qG = m.geometry; it.qL = life; return true;
  }
  /** what else is there? The view first, then the rest, large things first */
  function look(items) {
    changed = false; looked = motion.dt ? performance.now() : 0; queue.length = 0; const seen = new Set();
    for (const it of items) { const m = it.mesh, u = m.userData; if (!it.vis || it.top || u.fine === true || u.shadowOnly || u.unseen) continue; for (const g of shapesOf(m)) { if (!g) continue; const f = gate.form(g); for (const q of list(m.material)) { if (!q.visible) continue; const t = twin(q), k = `${t.id}|${f}`; if (seen.has(k) || isKnown(t, f)) continue; seen.add(k); queue.push({ it, g, t, f, near: (it.seen ? 1e3 : 0) + (it.r >= 0 ? it.r / Math.max(1, it.d) : 1) }); } } }
    // An open storey brings panes without a number, lit by its light map: the only kind that nothing in a closed house shows. A pane with the corners of such a wall makes its program ahead of time
    const flat = m => !m.isBatchedMesh && !m.isInstancedMesh && !Array.isArray(m.material), pane = items.find(it => it.vis && flat(it.mesh) && it.mesh.material.name === 'glass:lite'), wall = pane && items.find(it => it.vis && flat(it.mesh) && it.mesh.material.name === 'lite:main:in:lm'), extra = wall && { it: pane, g: wall.mesh.geometry, t: twin(pane.mesh.material), f: gate.form(wall.mesh.geometry), near: 0 }; if (extra && !isKnown(extra.t, extra.f)) queue.push(extra);
    queue.sort((a, b) => a.near - b.near); S.cold = queue.length; // taken from the end
    unseen.length = 0; if (once) { const had = new Set(); for (const it of items) { const m = it.mesh, u = m.userData; if (!it.vis || it.top || u.shadowOnly || u.unseen) continue; const near = it.r >= 0 ? it.r / Math.max(1, far_(it)) : 1; for (const g of shapesOf(m)) { if (!g || isMet(g, m.material)) continue; const k = `${g.id}|${list(m.material)[0].id}`; if (had.has(k)) continue; had.add(k); unseen.push({ it, g, near: g === m.geometry ? near : near * .3 }); } } if (extra && !isMet(extra.g, pane.mesh.material)) unseen.push(extra); unseen.sort((a, b) => a.near - b.near); } S.unseen = unseen.length;
  }
  /** every version of its geometry that a view may ask for */ const shapesOf = m => m.userData.versions?.() || [m.geometry], as = (m, g, material = m.material) => (g === m.geometry && material === m.material ? m : Object.create(m, { geometry: { value: g }, material: { value: material } }));
  const far_ = it => { const e = ctx.camera.matrixWorld.elements; return Math.hypot(it.x - e[12], it.y - e[13], it.z - e[14]); };
  /** What has come but was never in a picture is drawn once while the view rests, both ways and in every version that a view may ask for (world/building.js, world/lib/afar.js: far, near, from which part of the street), into the corner of a single pixel. The first time costs
   *  more than all others: three.js sends the corners over and makes an object for them, and Safari's other process fetches the memory for the card and looks through all indices. A flick towards eighty such things at once stood still for 170 to 280 ms */
  let many = 4; /* so many at once: more as long as the card has them done within two pictures */ function meet(draw) {
    const now_ = []; let fresh = false; while (now_.length < many && unseen.length && flow.left > 0 && !fresh) {
      const e = unseen[unseen.length - 1], { it, g } = e, m = it.mesh; if (!it.vis || isMet(g, m.material)) { unseen.pop(); continue; }
      const o = as(m, g), k = gate.free({ mesh: o }); if (k === 0) { if (now_.length) break; const mine = life; busy = true; gate.prepare([o]).catch(() => {}).then(() => { if (mine === life) busy = false; }); return; }
      unseen.pop(); isMet(g, m.material, true); now_.push(e); if (k === 1) { gate.passed({ mesh: o }); fresh = true; /* a first draw of a program as well: nothing else with it */ }
      let n = g.index?.array?.byteLength || 0; for (const k in g.attributes) n += (g.attributes[k].data || g.attributes[k]).array?.byteLength || 0; flow.spend(n);
    }
    S.unseen = unseen.length; if (!now_.length) return; S.met += now_.length;
    const a = full(); use(a, a.w, a.h, true); for (const { it, g } of now_) draw(it, it.mesh.material, g); gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.COLOR_ATTACHMENT0, gl.DEPTH_ATTACHMENT]); use(a, a.w, a.h);
    const l = now_.filter(({ it: { mesh: m }, g }) => m.userData.fine !== true && list(m.material).every(q => !q.visible || isKnown(twin(q), gate.form(g)))); if (l.length) { small(); const o = C || B; use(o, o.w, o.h, true); for (const { it, g } of l) { const m = it.mesh.material; draw(it, Array.isArray(m) ? m.map(twin) : twin(m), g); } use(o, o.w, o.h); have = false; }
    mark();
  }
  const mark = () => { const f = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); if (f) { gl.flush(); sent = { f, n: 0, t: performance.now() }; } };
  /** While the view rests: programs, a few at a time, and one first draw per picture into the corner of a single pixel. draw(it, material). hurry: the view moves and something in it keeps the picture from being quick; what has its program already
   *  is worth one longer picture then, a new program is not */
  function warm(items, draw, hurry = false) {
    if (off || !gate || busy) return; if (sent) { if (++sent.n < 2) return; if (gl.getSyncParameter(sent.f, gl.SYNC_STATUS) !== gl.SIGNALED && performance.now() - sent.t < 3000) return; many = sent.n < 3 ? Math.min(16, many + 2) : Math.max(2, many >> 1); gl.deleteSync(sent.f); sent = null; }
    if (!queue.length) { if (changed && performance.now() - looked >= 300) look(items); if (!queue.length) { if (!hurry && unseen.length) meet(draw); return; } }
    if (hurry) { const i = queue.findLastIndex(e => e.it.seen && program(e.t, e.it.mesh)?.isReady()); if (i < 0) { queue.length = 0; changed = true; return; } queue.push(...queue.splice(i, 1)); }
    for (let n = 0; n < 12 && queue.length; n++) {
      const e = queue[queue.length - 1], c = code(e.t, e.f, e.it.mesh), p = program(e.t, e.it.mesh);
      if (!c || !p.isReady()) { const mesh = as(e.it.mesh, e.g, e.t), mine = life; busy = true; gate.prepare([mesh]).catch(() => {}).then(() => { if (mine === life) busy = false; }); return; } // one program at a time: whatever is asked for meanwhile waits behind it in the other process
      queue.pop(); S.cold = queue.length; if (done.has(c)) { learn(e.t, e.f); continue; } if (!e.it.vis || !list(e.it.mesh.material).some(q => twin(q) === e.t)) continue;
      small(); use(C || B, B.w, B.h, true); draw(e.it, e.t, e.g); use(C || B, B.w, B.h); have = false; done.add(c); learn(e.t, e.f); S.ready = done.size; mark(); return;
    }
  }

  // ---------------------------------------------------------------- one picture
  const pass = gfx.material('to the canvas', FINAL, { uFull: { value: new THREE.ExternalTexture(null) }, uQuick: { value: new THREE.ExternalTexture(null) }, uPart: { value: new THREE.Vector4() }, uMix: { value: 1 }, uEdges: { value: true } }), U = pass.uniforms;
  const self = {
    stats: S, motion, governor, patience, twin, get place() { return place(); }, get fast() { return fast; }, get kind() { return kind; }, /** share of the full picture while it comes back */ get mix() { return !have || fast ? 1 : Math.min(1, (performance.now() - back) / FADE); },
    /** for measurements: { kind: 'full' | 'small' | 'quick' | '' as usual, scale: 0 as usual, samples, thrift: undefined as usual } */ set(o) { Object.assign(T, o); B = drop(B); C = drop(C); have = false; }, /** things have come, gone or changed */ touch() { changed = true; },
    resize(a, b) { if (a === W && b === H) return; W = a; H = b; A = drop(A); B = drop(B); C = drop(C); have = false; },
    /** before the camera is read for a picture: which one, with how many pixels? dt 0: a photo → [width, height] */
    begin(cam, dt, js, far) {
      const was = fast, p = place(), new_ = ctx.assets?.pending > 0 || gate?.stats.waiting > 0 || (sent && performance.now() - sent.t < 250) /* something was drawn for the first time just now */; cam.updateMatrixWorld(); if (dt > 0) motion.look(cam, far);
      if (motion.fast && !moving) patience.begin(); else if (!was && dt > 0 && (moving || motion.rest < 500)) patience.take(p, motion.dt, js, new_, governor.half); moving = motion.fast; // the last picture was a full one: of a slow movement, or of the first half second of rest, when they still follow each other without a gap (main.js)
      fast = !off && dt > 0 && (T.kind ? T.kind !== 'full' : moving && (motion.sudden || (was && !motion.eased) || !patience.has(p))); // once it is quick it stays so until the view rests, or glides on slowly after a sudden movement
      if (fast) { if (!was || p !== governor.place) governor.begin(p); const s = T.scale || (was ? governor.take(motion.dt, js, new_) : governor.scale); w = Math.min(even(W * largest()), even(W * s)); h = Math.min(even(H * largest()), even(H * s)); motion.thrift = T.thrift ?? (governor.step < 2 ? 1 : 2); } else { motion.thrift = 0; if (was) { back = performance.now(); patience.begin(); if (motion.speed > .002) have = false; /* no fading while it glides: two pictures of different moments would be a double one */ } if (!(dt > 0)) have = false; w = W; h = H; } return [w, h];
    },
    /** after the camera and before the first draw: the target is bound and empty afterwards. lists: what may be in the view → true: with the short shaders */
    open(lists) {
      kind = fast ? 'quick' : 'full'; if (T.kind) { kind = T.kind; if (fast) small(); } else if (fast) { small(); search: for (const l of lists) for (const it of l) if (it.seen && it.mesh.userData.fine !== true && !ok(it)) { kind = 'small'; break search; } }
      const o = kind === 'quick' ? C || B : full(); G.uCutAt.value = o === B ? .5 : .05; use(o, w, h); renderer.setClearColor(0x000000, 1); renderer.clear(true, true, false); S.kind = kind; S[kind]++; S.w = w; S.h = h; return kind === 'quick';
    },
    /** everything is drawn: to the canvas with it */
    close() {
      if (kind === 'full') settle(A, A.to, W, H); else if (kind === 'small') settle(A, B, w, h); else if (C) settle(C, B, w, h); else gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.DEPTH_ATTACHMENT]); if (fast) have = true;
      const mix = fast ? 0 : self.mix; if (!fast && mix >= 1) have = false; U.uFull.value.sourceTexture = A?.tex || null; U.uQuick.value.sourceTexture = B?.tex || A?.tex || null; U.uMix.value = mix * mix * (3 - 2 * mix); if (fast) { U.uPart.value.set(w / B.w, h / B.h, 1 / B.w, 1 / B.h); U.uEdges.value = kind === 'quick' && !C; }
      pass.uniformsNeedUpdate = true; gfx.draw(pass, null);
    },
    /** before the picture, may draw one thing for the first time */ ahead(items, draw) { if (fast) { if (S.kind === 'small' && !T.kind && governor.spent) warm(items, draw, true) /* a first draw takes 60 to 100 ms: only when the pictures are too slow without it */; } else if (dtOk() && self.mix >= 1) warm(items, draw); },
    lost() { life++; A = B = C = null; have = busy = false; sent = null; known = new WeakMap(); met = new WeakMap(); done.clear(); programs.clear(); queue.length = 0; changed = true; S.ready = 0; }, dispose() { self.resize(0, 0); pass.dispose(); },
  };
  const dtOk = () => motion.rest > 150 /* the fading is over by then */ || !globalThis.__READY;
  return self;
}
