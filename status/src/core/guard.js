// Phones and tablets: the system closes a page that needs too much memory, without a word to the page. Every visit therefore leaves a mark, and a normal goodbye takes it away again. A mark that is
// still there at the next start means that the visit before broke off: the page then begins with smaller textures and coarser models (lighter() in quality.js) instead of breaking off again. If that breaks off as well, with
// half the pixels and without people, and in the end with still smaller textures and without the distance (main.js). What held is kept for some days, so that the next visit does not break off first; the notice offers the full version again.
// Marks of an older version count for nothing (MADE): what that one could not hold says nothing about this one, and the visitor would get the small textures for days.
// The mark also says what the page was doing (step()), and the notice after such a visit shows it: "far, 41 s" is worth more than "it closed".
// A graphics context that was lost cannot be repaired there, because no copies of the models are kept (assets.js): the page starts again by itself. In the background that is no fault, the system takes the memory of pages nobody looks at;
// on the screen it counts like a page that was closed, or the page would start again and again at a level that the phone cannot hold.
// One exception: Safari also takes the context away when one call has to wait for more than 15 seconds (render/gate.js keeps the shaders from doing that). That says nothing about memory, and most of the shaders are kept for the next start:
// the page comes back once at the same level.
import { lean, lighter } from './quality.js';

const KEY = 'status.visit', LIGHT = 'status.light', OLD = 15 * 60e3, DAYS = 3 * 864e5, MADE = 28 /* to be raised with every change of what a phone loads */; let n = 0, beat = 0, doing = 'start', broken = false, tried = 0, tick = 0, stuck = -1e9; // n: how much is left out: 0 nothing, 1 a little, 2 much, 3 as much as possible
const mine = v => (v && v.v === MADE ? v : null), read = () => { try { return mine(JSON.parse(localStorage.getItem(KEY))); } catch { /* storage is blocked */ } try { return mine(history.state?.[KEY]); } catch { return null; } };
const write = v => { try { v ? localStorage.setItem(KEY, JSON.stringify(v)) : localStorage.removeItem(KEY); return; } catch { /* storage is blocked */ } try { const { [KEY]: _, ...rest } = history.state || {}; history.replaceState(v ? { ...rest, [KEY]: v } : rest, ''); } catch { /* nor this */ } };
const bye = () => { if (!broken) write(null); }, mark = slow => write({ v: MADE, n, t: Date.now(), at: doing, s: Math.round(performance.now() / 1000), ...(tried ? { tried } : {}), ...(slow === true ? { slow: 1 } : {}) });
const kept = () => { try { const v = mine(JSON.parse(localStorage.getItem(LIGHT))); return v && Date.now() - v.t < DAYS ? v.n | 0 : 0; } catch { return 0; } }, keep = v => { try { v ? localStorage.setItem(LIGHT, JSON.stringify({ v: MADE, n: v, t: Date.now() })) : localStorage.removeItem(LIGHT); } catch { /* storage is blocked */ } };
/** where the visit before broke off: { at: what the page was doing, s: seconds after its start }, else null */ export let ended = null;
/** what the page is doing now: a module that is being made, a storey that is visited */ export function step(what) { doing = what; if (beat && !document.hidden) mark(); }

/** to be called before anything is loaded → 0 everything, 1 smaller textures and coarser models, 2 also fewer pixels and no people, 3 also without the distance */
export function begin() {
  if (!lean) return 0; const last = read(); n = kept(); if (last?.slow && Date.now() - last.t < OLD) { n = Math.max(n, last.n | 0); tried = 1; } else if (last && Date.now() - last.t < OLD) { n = Math.min(3, Math.max(n, (last.n | 0) + 1)); ended = { at: last.at || '?', s: last.s || 0 }; keep(n); } if (n) lighter(n); mark(); beat = setInterval(() => { if (!document.hidden) mark(); }, 20e3);
  tick = performance.now(); setInterval(() => { const t = performance.now(); if (t - tick > 14e3) stuck = t; tick = t; }, 1000);
  addEventListener('pagehide', bye); addEventListener('pageshow', e => { if (e.persisted) mark(); }); document.addEventListener('visibilitychange', () => (document.hidden ? bye() : mark())); return n;
}
/** the visitor wants everything again */ export function full() { keep(0); write(null); location.reload(); }
/** the visitor wants the same once more */ export function again() { write(null); location.reload(); }
/** canvas: starts the page again after a lost context; stop(): nothing may be drawn until then; ask(): shown instead when it was the last level already */
export function watch(canvas, { stop, ask } = {}) {
  if (!lean) return; let gone = false; const restart = () => { if (!gone || document.hidden) return; gone = false; clearInterval(beat); if (broken && n > 2) ask?.(); else location.reload(); };
  canvas.addEventListener('webglcontextlost', e => { e.stopImmediatePropagation?.(); /* nobody else has to prepare for a context that comes back */ gone = true; stop?.(); const t = performance.now(), slow = !tried && (t - tick > 14e3 || t - stuck < 5e3); if (!document.hidden) { broken = true; doing += ' / WebGL'; mark(slow); } setTimeout(restart, 1200); }); document.addEventListener('visibilitychange', () => setTimeout(restart, 300));
}
