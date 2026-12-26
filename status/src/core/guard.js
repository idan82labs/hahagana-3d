// Phones and tablets: the system closes a page that needs too much memory, without a word to the page. Every visit therefore leaves a mark, and a normal goodbye takes it away again. A mark that is
// still there at the next start means that the visit before broke off: the page then begins with smaller textures and coarser models (lighter() in quality.js) instead of breaking off again. If that breaks off as well, with
// half the pixels and without people, and in the end with still smaller textures and without the distance (main.js). What held is kept for some days, so that the next visit does not break off first; the notice offers the full version again.
// Marks of an older version count for nothing (MADE): what that one could not hold says nothing about this one, and the visitor would get the small textures for days.
// The mark also says what the page was doing (step()), and the notice after such a visit shows it: "far, 41 s" is worth more than "it closed".
// Phones that draw through WebGPU (src/wg): if such a visit breaks off, the next ones draw with WebGL for some days, with everything that they had before; only what breaks off after that costs textures and models.
// If it only loses its 3D view (Safari ends its graphics process when a piece of work takes longer than three seconds), it starts again at once with WebGPU: most of the shaders are kept, so that takes a third of the time. The second loss leads to WebGL as well.
// A graphics context that was lost cannot be repaired in place, because no copies of the models are kept (mat_geometry.js, freeAfterUpload): the page starts again by itself. In the background that is no fault, the system takes the memory of
// pages nobody looks at; on the screen it counts like a page that was closed, or the page would start again and again at a level that the phone cannot hold.
// One exception: Safari also takes the context away when one call has to wait for more than 15 seconds (render/gate.js keeps the shaders from doing that). That says nothing about memory, and most of the shaders are kept for the next start:
// the page comes back once at the same level.
// Computers with the fast version of the page (version.js, `desk`): the same, but the mark belongs to its tab, because the page may well be open in two windows, and the first lost context says nothing about memory either.
// Computers with the full one: if the context goes while the first picture is being made or within a minute after it, that version is too much for the graphics card (a picture that takes seconds ends the view, before any clock has counted one).
// The page then starts as the fast version and keeps to it for a month. Later on they leave no mark, but they lose the context too: the driver is replaced or fails, the machine wakes up. They start again in the same way, on the screen twice within a quarter of an hour, the second time with quality `medium` (weak());
// after that the page asks. Where nobody is to blame the visitor comes back to the view that was left (back()).
import { desk, lean, lighter } from './quality.js'; import { keep as noteVersion, phone, version } from './version.js';

const KEY = 'status.visit', LIGHT = 'status.light', LOST = 'status.lost', BACK = 'status.back', NOGPU = 'status.nogpu', OLD = 15 * 60e3, DAYS = 3 * 864e5, MADE = 33 /* to be raised with every change of what a phone loads */; let n = 0, beat = 0, doing = 'start', broken = false, tried = 0, tick = 0, stuck = -1e9, gpu = false; // n: how much is left out: 0 nothing, 1 a little, 2 much, 3 as much as possible
const box = k => (desk && k === KEY ? sessionStorage : localStorage), mine = v => (v && v.v === MADE ? v : null), read = (k = KEY) => { try { return mine(JSON.parse(box(k).getItem(k))); } catch { /* storage is blocked */ } try { return mine(history.state?.[k]); } catch { return null; } };
const inTab = (k, v) => { try { const { [k]: _, ...rest } = history.state || {}; history.replaceState(v ? { ...rest, [k]: v } : rest, ''); return true; } catch { return false; } }, write = (v, k = KEY) => { try { v ? box(k).setItem(k, JSON.stringify(v)) : box(k).removeItem(k); return true; } catch { /* storage is blocked */ } return inTab(k, v); };
const bye = () => { if (!broken) write(null); }, mark = slow => (broken && slow === undefined) || write({ v: MADE, n, t: Date.now(), at: doing, s: Math.round(performance.now() / 1000), ...(tried ? { tried } : {}), ...(gpu ? { wg: 1 } : {}), ...(slow === true ? { slow: 1 } : {}) });
const kept = () => { try { const v = mine(JSON.parse(localStorage.getItem(LIGHT))); return v && Date.now() - v.t < DAYS ? v.n | 0 : 0; } catch { return 0; } }, keep = v => { try { v ? localStorage.setItem(LIGHT, JSON.stringify({ v: MADE, n: v, t: Date.now() })) : localStorage.removeItem(LIGHT); } catch { /* storage is blocked */ } };
/** real phones and tablets begin with a little less: at the level that has held on a real iPhone */ export const BASE = phone ? 1 : 0;
/** where the visit before broke off: { at: what the page was doing, s: seconds after its start }, else null */ export let ended = null;
/** what the page is doing now: a module that is being made, a storey that is visited */ export function step(what) { doing = what; if (beat && !document.hidden) mark(); }

/** did the last visits hold with WebGPU? */ let held = true; export const gpuHeld = () => { const v = held && read(NOGPU); return held && !(v && Date.now() - v.t < DAYS); };
let remember = () => {}; /** WebGPU cannot draw everything on this device (a shader or a pipeline is missing, faults without end): the page starts again with WebGL and stays with it for some days. false = nothing can be noted here, so it would only start again for ever */
export function dropGpu(at) { if (!gpu) return false; gpu = false; if (!write({ v: MADE, t: Date.now(), at, s: Math.round(performance.now() / 1000) }, NOGPU)) return false; bye(); remember(); setTimeout(() => location.reload(), 50); return true; }
/** the other version of the page from now on (version.js), with the same view and settings. why: hand | slow | lost. false = that cannot be noted here, so nothing happens */
export function change(fast, why, wait = 50) { if (!noteVersion(fast, why)) return false; bye(); remember(); setTimeout(() => location.reload(), wait); return true; }
/** the first picture is not there yet, or it came less than a minute ago */ const early = () => { const s = globalThis.__START?.picture; return !(s > 0) || performance.now() / 1000 - s < 60; };
/** this visit draws through WebGPU. leave(): gives all memory of the graphics card back; it is called when the page is left, also when the browser means to keep the page for the way back: then the page starts again there, with the view that was left */
export function withGpu(leave) { gpu = true; if (beat && !document.hidden) mark(); if (!leave) return; let left = false; addEventListener('pagehide', () => { left = true; leave(); }); addEventListener('pageshow', e => { if (e.persisted && left) { remember(); location.reload(); } }); }
/** to be called before anything is loaded → 0 everything, 1 smaller textures and coarser models, 2 also fewer pixels and no people, 3 also without the distance */
export function begin() {
  if (!lean) return 0; const less = typeof location === 'undefined' ? null : new URLSearchParams(location.search).get('less'); if (less) { n = Math.min(3, less | 0); if (n) lighter(n); return n; } // tests: ?less=0 … 3, this level whatever has happened before
  const last = read(); n = Math.max(BASE, kept()); if (last?.wg && !last.slow && Date.now() - last.t < OLD) { write({ v: MADE, t: Date.now(), at: last.at || '?', s: last.s || 0 }, NOGPU); n = Math.max(n, last.n | 0); ended = { at: `${last.at || '?'} / WebGPU`, s: last.s || 0 }; held = false; } else if (last?.slow && Date.now() - last.t < OLD) { n = Math.max(n, last.n | 0); tried = 1; } else if (last && Date.now() - last.t < OLD) { n = Math.min(3, Math.max(n, (last.n | 0) + 1)); ended = { at: last.at || '?', s: last.s || 0 }; keep(n); } if (n) lighter(n); mark(); beat = setInterval(() => { if (!document.hidden) mark(); }, 20e3);
  tick = performance.now(); setInterval(() => { const t = performance.now(); if (t - tick > 14e3) stuck = t; tick = t; }, 1000);
  addEventListener('pagehide', bye); addEventListener('pageshow', e => { if (e.persisted) mark(); }); document.addEventListener('visibilitychange', () => (document.hidden ? bye() : mark())); return n;
}
/** the visitor wants everything again */ export function full() { keep(0); write(null); write(null, NOGPU); location.reload(); }
/** the visitor wants the same once more */ export function again() { write(null); location.reload(); }
/** how often a computer lost its 3D view on the screen in the last quarter of an hour */ const times = () => { const v = read(LOST); return v && Date.now() - v.t < OLD ? v.n | 0 : 0; };
/** computers: twice, so this visit begins with less */ export const weak = () => !lean && times() > 1;
/** this visit began with a view that was left */ let came = false; /** the view that watch() has noted before the page started again, once */ export function back() { let v = null; try { v = mine(history.state?.[BACK]); } catch { /* not there */ } if (v) inTab(BACK, null); came = !!v && Date.now() - v.t < OLD; return came ? v.view : null; }
/** canvas: starts the page again after a lost context; stop(): nothing may be drawn until then; view(): the view as a text, for back(); ask(): shown instead when it was the last level already */
export function watch(canvas, { stop, ask, view } = {}) {
  let gone = false, seen = false, first = false, woke = -1e9; remember = () => { let v = null; try { v = view?.(); } catch { /* nothing to come back to */ } if (v && (globalThis.__READY || came)) inTab(BACK, { v: MADE, t: Date.now(), view: v }); /* before the first picture there is only the opening view, and that has its poster */ };
  function restart() {
    if (!gone || document.hidden) return; gone = false; clearInterval(beat); if (lean) { if (broken && n > 2) { ask?.(); return; } if (!broken || first || gpu) remember(); location.reload(); return; }
    const k = seen ? times() + 1 : 0; if (k > 2 || (k && !write({ v: MADE, n: k, t: Date.now() }, LOST))) { ask?.(); return; } if (k < 2) remember(); location.reload(); // without a note it could go on for ever
  }
  canvas.addEventListener('webglcontextlost', e => {
    e.stopImmediatePropagation?.(); /* nobody else has to prepare for a context that comes back */ gone = true; stop?.(); const t = performance.now(); first = (desk || gpu) && !(tried && t < OLD); const slow = first || (!tried && (t - tick > 14e3 || t - stuck < 5e3)); seen = !document.hidden && t - woke > 5e3; // a page that has just come back to the screen hears only now what happened in the background
    if (seen) { broken = true; if (!gpu) doing += ' / WebGL'; if (lean) mark(slow); if (!lean && version.own && version.why !== 'hand' && early() && change(true, 'lost', 1200)) { gone = false; return; } } setTimeout(restart, 1200);
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) woke = performance.now(); setTimeout(restart, 300); });
}
