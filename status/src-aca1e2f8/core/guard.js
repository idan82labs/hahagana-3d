// Phones and tablets: the system closes a page that needs too much memory, without a word to the page (iPhones: at 2048 MB, what lies on the graphics card included). Every visit therefore leaves a mark, and a normal goodbye takes it away again.
// A mark that is still there at the next start means that the visit before broke off. One rule for all that follows: **every start after a fault is lighter than the one before**, whether the page was closed or only lost its 3D view, and whatever
// the reason was; nothing goes back up by itself for a month, unless a new version of the page needs less (MADE).
// On a phone the start right after such a visit gets level 3 at once: the browser opens a closed page again by itself only once, and if that breaks off, too, the visitor gets the browser's own page about a problem that keeps coming back (a real
// iPhone 17 Pro, 24 and 26 December 2026). So that start has to hold for certain. It also waits for a second and a half first (main.js), until the system has taken back what the closed page had. Later visits get level 2, unless it was that one that broke off.
//   0  every pixel of the screen, textures of 1024 px
//   1  textures of 512 px, coarser models, 1.9 million pixels (SNUG in quality.js)
//   2  textures of 256 px, 1.3 million pixels, no people. Even with 512 px this has held on a real iPhone 17 Pro (25 December 2026)
//   3  0.8 million pixels, without the distance
//   4  nothing is loaded: the still picture, what happened, and a button that tries level 3 once more. So nobody ends at the browser's own page about a problem that keeps coming back
// Phones begin with BASE. (?less=0 … 3, for tests, begins with that level, whatever has happened.) All of them draw with WebGL. With WebGPU and live rays only somebody who has asked for them (`live` in version.js), always at level 0; when such a visit
// breaks off, or WebGPU cannot draw everything, the wish is taken back and the next one begins at the level that WebGL had before: nothing has been said about that one.
// The mark counts for two days: somebody whose phone closed the page comes back hours later, and must not get what it could not hold. It also says what the page was doing (step()), and the notice after such a visit shows it: "far, 41 s" is worth
// more than "it closed". Where nothing can be remembered (storage blocked, inside another page) a phone begins at level 2 at once, because it could never learn from a fault.
// A graphics context that was lost cannot be repaired in place, because no copies of the models are kept (mat_geometry.js, freeAfterUpload): the page starts again by itself. In the background that is no fault, the system takes the memory of
// pages nobody looks at; on the screen it counts like a page that was closed.
// Computers with the fast version of the page (version.js, `desk`) have no such limit. What broke off in the last quarter of an hour counts, level by level; the mark belongs to its tab, because the page may well be open in two windows. If a visit
// breaks off with WebGPU, the next ones draw with WebGL for some days, with everything that they had before. If it only loses its 3D view (Safari ends its graphics process when a piece of work takes longer than three seconds, and takes the context
// away when one call has to wait for more than 15 seconds), it starts again at once at the same level: most of the shaders are kept, so that takes a third of the time, and it says nothing about memory. The second loss counts.
// Computers with the full one: if the context goes while the first picture is being made or within a minute after it, that version is too much for the graphics card (a picture that takes seconds ends the view, before any clock has counted one).
// The page then starts as the fast version and keeps to it for a month. Later on they leave no mark, but they lose the context too: the driver is replaced or fails, the machine wakes up. They start again in the same way, on the screen twice within a quarter of an hour, the second time with quality `medium` (weak());
// after that the page asks. Where nobody is to blame the visitor comes back to the view that was left (back()).
import { desk, lean, lighter } from './quality.js'; import { keep as noteVersion, live, phone, version } from './version.js';

const KEY = 'status.visit', LIGHT = 'status.light', LOST = 'status.lost', BACK = 'status.back', NOGPU = 'status.nogpu', OLD = 15 * 60e3, MADE = 36 /* to be raised with every change of what a phone loads */; let n = 0, beat = 0, doing = 'start', broken = false, tried = 0, gpu = false; // n: how much is left out: 0 nothing, 1 a little, 2 much, 3 as much as possible
/** phones, also when a computer pretends to be one (?lean=1): the rules above without exceptions */ const strict = lean && !desk, FRESH = strict ? 2 * 864e5 : OLD, DAYS = (strict ? 30 : 3) * 864e5;
const box = k => (desk && k === KEY ? sessionStorage : localStorage), mine = v => (v && v.v === MADE ? v : null), read = (k = KEY) => { try { return mine(JSON.parse(box(k).getItem(k))); } catch { /* storage is blocked */ } try { return mine(history.state?.[k]); } catch { return null; } };
const inTab = (k, v) => { try { const { [k]: _, ...rest } = history.state || {}; history.replaceState(v ? { ...rest, [k]: v } : rest, ''); return true; } catch { return false; } }, write = (v, k = KEY) => { try { v ? box(k).setItem(k, JSON.stringify(v)) : box(k).removeItem(k); return true; } catch { /* storage is blocked */ } return inTab(k, v); };
const bye = () => { if (!broken) write(null); }, mark = slow => (broken && slow === undefined) || write({ v: MADE, n, t: Date.now(), at: doing, s: Math.round(performance.now() / 1000), ...(tried ? { tried } : {}), ...(gpu ? { wg: 1 } : {}), ...(slow === true ? { slow: 1 } : {}) });
const kept = () => { try { const v = mine(JSON.parse(localStorage.getItem(LIGHT))); return v && Date.now() - v.t < DAYS ? v.n | 0 : 0; } catch { return 0; } }, keep = v => { try { v ? localStorage.setItem(LIGHT, JSON.stringify({ v: MADE, n: v, t: Date.now() })) : localStorage.removeItem(LIGHT); } catch { /* storage is blocked */ } };
/** the level that real phones and tablets begin with; the one that has held on a real iPhone */ export const BASE = phone ? 1 : 0, SAFE = 2;
/** the level of the start right after a visit of level `was` that broke off on a phone: the lightest at once, because the browser opens a closed page by itself only once; 4 only after the lightest */ const after = was => (was > 2 ? 4 : 3);
/** where the visit before broke off: { at: what the page was doing, s: seconds after its start, rays: only the live rays were taken back }, else null */ export let ended = null;
/** what the page is doing now: a module that is being made, a storey that is visited */ export function step(what) { doing = what; if (beat && !document.hidden) mark(); }

/** did the last visits hold with WebGPU? */ let held = true; const dropped = () => { const v = read(NOGPU); return !!v && Date.now() - v.t < DAYS; }; export const gpuHeld = () => held && !dropped() && !(strict && n >= SAFE);
/** can a note be left that is still there when the system has closed the page? In a frame the history of the tab is no help, the frame is made anew */ const keeps = () => { try { localStorage.setItem(KEY + '?', '1'); localStorage.removeItem(KEY + '?'); return true; } catch { try { return globalThis.top === globalThis && inTab(KEY + '?', null); } catch { return false; } } };
let remember = () => {}; /** WebGPU cannot draw everything on this device (a shader or a pipeline is missing, faults without end): the page starts again with WebGL and stays with it for some days. false = nothing can be noted here, so it would only start again for ever */
export function dropGpu(at) { if (!gpu) return false; if (strict) { doing = at; if (!mark(false)) return false; broken = true; /* like a visit that broke off with the live rays */ } gpu = false; if (!strict && !write({ v: MADE, t: Date.now(), at, s: Math.round(performance.now() / 1000) }, NOGPU)) return false; bye(); remember(); setTimeout(() => location.reload(), 50); return true; }
/** phones: with live rays from now on, or without; the page starts again with the same view. false = that cannot be noted here, so nothing happens */ export function rays(on) { if (!live.set(on)) return false; bye(); remember(); setTimeout(() => location.reload(), 50); return true; }
/** the other version of the page from now on (version.js), with the same view and settings. why: hand | slow | lost. false = that cannot be noted here, so nothing happens */
export function change(fast, why, wait = 50) { if (!noteVersion(fast, why)) return false; bye(); remember(); setTimeout(() => location.reload(), wait); return true; }
/** the first picture is not there yet, or it came less than a minute ago */ const early = () => { const s = globalThis.__START?.picture; return !(s > 0) || performance.now() / 1000 - s < 60; };
/** this visit draws through WebGPU. leave(): gives all memory of the graphics card back; it is called when the page is left, also when the browser means to keep the page for the way back: then the page starts again there, with the view that was left */
export function withGpu(leave) { gpu = true; if (beat && !document.hidden) mark(); if (!leave) return; let left = false; addEventListener('pagehide', () => { left = true; leave(); }); addEventListener('pageshow', e => { if (e.persisted && left) { remember(); location.reload(); } }); }
/** to be called before anything is loaded → 0 everything, 1 smaller textures and coarser models, 2 also fewer pixels and no people, 3 also without the distance, 4 (phones) nothing at all until somebody asks for it */
export function begin() {
  if (!lean) return 0; const Q = new URLSearchParams(typeof location === 'undefined' ? '' : location.search), less = Q.get('less'); if (less) { n = Math.min(3, less | 0); if (n) lighter(n); return n; } // tests: ?less=0 … 3, this level whatever has happened before
  const last = read(), fault = !!last && Date.now() - last.t < FRESH, end = `${last?.at || '?'}${last?.wg ? ' / WebGPU' : ''}`, s = last?.s || 0; n = Math.max(BASE, kept());
  if (strict) {
    if (!keeps()) n = Math.max(n, SAFE); if (fault && last.wg) { live.set(false); held = false; ended = { at: end, s, rays: true }; } else if (fault) { n = Math.max(n, after(last.n | 0)); ended = { at: end, s }; keep((last.n | 0) < SAFE ? SAFE : 3); /* later visits: the distance comes back, as long as it was not that level which broke off */ } if (n > 3) { write(null); return n = 4; }
    if (n >= SAFE) live.can = false; /* what is too much for WebGL is for WebGPU, too */ else if (held && (live.on || +Q.get('wg'))) n = 0; }
  else if (fault && last.slow) { n = Math.max(n, last.n | 0); tried = 1; } else if (fault && last.wg) { write({ v: MADE, t: Date.now(), at: last.at || '?', s }, NOGPU); n = Math.max(n, last.n | 0); ended = { at: end, s }; held = false; } else if (fault) { n = Math.min(3, Math.max(n, (last.n | 0) + 1)); ended = { at: end, s }; keep(n); }
  if (n) lighter(n); if (!strict || !document.hidden) mark(); beat = setInterval(() => { if (!document.hidden) mark(); }, 20e3);
  addEventListener('pagehide', bye); addEventListener('pageshow', e => { if (e.persisted) mark(); }); document.addEventListener('visibilitychange', () => (document.hidden ? bye() : mark())); return n;
}
/** the visitor wants everything again. Phones: first the distance (level 2), then the rest */ export function full() { keep(strict && n > SAFE ? SAFE : 0); write(null); write(null, NOGPU); location.reload(); }
/** the visitor wants the same once more */ export function again() { write(null); location.reload(); }
/** how often a computer lost its 3D view on the screen in the last quarter of an hour */ const times = () => { const v = read(LOST); return v && Date.now() - v.t < OLD ? v.n | 0 : 0; };
/** computers: twice, so this visit begins with less */ export const weak = () => !lean && times() > 1;
/** this visit began with a view that was left */ let came = false; /** the view that watch() has noted before the page started again, once */ export function back() { let v = null; try { v = mine(history.state?.[BACK]); } catch { /* not there */ } if (v) inTab(BACK, null); came = !!v && Date.now() - v.t < OLD; return came ? v.view : null; }
/** canvas: starts the page again after a lost context; stop(): nothing may be drawn until then; view(): the view as a text, for back(); ask(): shown instead when it was the last level already */
export function watch(canvas, { stop, ask, view } = {}) {
  let gone = false, seen = false, first = false, woke = -1e9; remember = () => { let v = null; try { v = view?.(); } catch { /* nothing to come back to */ } if (v && (globalThis.__READY || came)) inTab(BACK, { v: MADE, t: Date.now(), view: v }); /* before the first picture there is only the opening view, and that has its poster */ };
  function restart() {
    if (!gone || document.hidden) return; gone = false; clearInterval(beat); if (lean) { if (broken && n > 2) { /* the lightest level: on phones it starts again twice in a quarter of an hour, then the visitor is asked. Only the 3D view was lost, the page itself has held, so level 3 once more */ const k = strict ? times() + 1 : 9; if (k > 2 || !write({ v: MADE, n: k, t: Date.now() }, LOST)) { ask?.(); return; } write({ v: MADE, n: SAFE, t: Date.now(), at: doing, s: Math.round(performance.now() / 1000) }); } if (!broken || first || (gpu && !strict)) remember(); location.reload(); return; }
    const k = seen ? times() + 1 : 0; if (k > 2 || (k && !write({ v: MADE, n: k, t: Date.now() }, LOST))) { ask?.(); return; } if (k < 2) remember(); location.reload(); // without a note it could go on for ever
  }
  canvas.addEventListener('webglcontextlost', e => {
    e.stopImmediatePropagation?.(); /* nobody else has to prepare for a context that comes back */ gone = true; stop?.(); const t = performance.now(); first = !strict && !(tried && t < OLD); const slow = first && lean; seen = !document.hidden && t - woke > 5e3; // a page that has just come back to the screen hears only now what happened in the background
    if (seen) { broken = true; if (!gpu) doing += ' / WebGL'; if (lean) mark(slow); if (!lean && version.own && version.why !== 'hand' && early() && change(true, 'lost', 1200)) { gone = false; return; } } setTimeout(restart, 1200);
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) woke = performance.now(); setTimeout(restart, 300); });
}
