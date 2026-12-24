// Phones and tablets: the system closes a page that needs too much memory, without a word to the page. Every visit therefore leaves a mark, and a normal goodbye takes it away again. A mark that is
// still there at the next start means that the visit before broke off: the page then begins with half the pixels and smaller textures (lighter() in quality.js) instead of breaking off again.
// The mark also says what the page was doing (step()), and the notice after such a visit shows it: "far, 41 s" is worth more than "it closed".
// A graphics context that was lost cannot be repaired there, because no copies of the models are kept (assets.js): the page starts again by itself.
import { lean, lighter } from './quality.js';

const KEY = 'status.visit', OLD = 15 * 60e3; let n = 0, beat = 0, doing = 'start';
const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch { /* storage is blocked */ } try { return history.state?.[KEY] || null; } catch { return null; } };
const write = v => { try { v ? localStorage.setItem(KEY, JSON.stringify(v)) : localStorage.removeItem(KEY); return; } catch { /* storage is blocked */ } try { const { [KEY]: _, ...rest } = history.state || {}; history.replaceState(v ? { ...rest, [KEY]: v } : rest, ''); } catch { /* nor this */ } };
const mark = () => write({ n, t: Date.now(), at: doing, s: Math.round(performance.now() / 1000) });
/** where the visit before broke off: { at: what the page was doing, s: seconds after its start }, else null */ export let ended = null;
/** what the page is doing now: a module that is being made, a storey that is visited */ export function step(what) { doing = what; if (beat && !document.hidden) mark(); }

/** to be called before anything is loaded → number of visits in a row that broke off */
export function begin() {
  if (!lean) return 0; const last = read(); n = last && Date.now() - last.t < OLD ? last.n + 1 : 0; if (n) { lighter(); ended = { at: last.at || '?', s: last.s || 0 }; } mark(); beat = setInterval(() => { if (!document.hidden) mark(); }, 20e3);
  addEventListener('pagehide', () => write(null)); addEventListener('pageshow', e => { if (e.persisted) mark(); }); document.addEventListener('visibilitychange', () => (document.hidden ? write(null) : mark())); return n;
}
/** canvas: starts the page again when the system has taken the graphics memory away */
export function watch(canvas) {
  if (!lean) return; let gone = false; const again = () => { if (gone && !document.hidden) { clearInterval(beat); location.reload(); } };
  canvas.addEventListener('webglcontextlost', () => { gone = true; mark(); setTimeout(again, 1200); }); document.addEventListener('visibilitychange', () => setTimeout(again, 300));
}
