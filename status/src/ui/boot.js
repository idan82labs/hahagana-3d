// Loading screen. Runs before the model code, settles which version of the page the graphics card gets (core/version.js), and reports what really happens: which part is being built, how many files have arrived, how much data.
// main.js owns the end of the loading phase (class `done` on #boot) and writes into the hidden <i>; everything visible is painted here.
import { t, setLang, num } from './i18n.js'; import { look, phone, release } from '../core/version.js';

const drawn = look() /* before main.js asks */, boot = document.getElementById('boot'), Q = new URLSearchParams(location.search), saved = (() => { try { return localStorage.getItem('status.lang'); } catch { return null; } })(); setLang(Q.get('lang') || saved || 'he');
// share of each step in the bar, from the amount of work it does
const STEPS = [['pipeline', 'engine', 5], ['materials', 'materials', 14], ['sky', 'sky', 5], ['instancer', 'sky', 1], ['rt', 'rt', 7], ['building', 'building', 24], ['interiors', 'interiors', 20], ['site', 'site', 14], ['far', 'far', 5], ['nav', 'ui', 1], ['photo', 'ui', 1], ['ui', 'ui', 3]], sum = STEPS.reduce((a, q) => a + q[2], 0);
if (boot) {
  const $ = q => boot.querySelector(q), bar = $('.boot-line b'), step = $('.boot-step'), count = $('.boot-count'), err = $('.boot-text'), box = $('.boot-line'), mb = () => performance.getEntriesByType('resource').reduce((a, r) => a + (r.encodedBodySize || r.transferSize || 0), 0) / 1048576;
  let top = 0, timer = 0; const fail = (text, name, run) => { clearInterval(timer); boot.classList.add('failed'); err.textContent = text; if (run) { const b = document.createElement('button'); b.type = 'button'; b.textContent = name; b.onclick = run; err.append(b); } for (const s of window.__STORY || []) { const e = document.createElement('small'); e.dir = 'ltr'; e.textContent = s; err.append(e); } /* what the last visits were doing (core/guard.js): a picture of this screen is a complete report */ };
  try { performance.setResourceTimingBufferSize(3000); } catch { /* not supported */ }
  function paint() {
    if (!boot.isConnected || boot.classList.contains('done')) { clearInterval(timer); return; } if (window.__FATAL) { if (window.__FATAL === 'closed') fail(`${t('boot.closed')}${release ? ` (${release})` : ''}`, t('boot.again'), () => window.__AGAIN()); /* core/guard.js, level 4 */ else fail(t('boot.fail'), t('boot.again'), () => (window.__AGAIN ? window.__AGAIN() : location.reload())); return; }
    const ctx = window.__STATUS, a = ctx?.assets, mods = ctx?.modules || {}, only = Q.get('only')?.split(','), list = STEPS.filter(([k]) => !only || only.includes(k) || ['pipeline', 'materials', 'sky', 'instancer'].includes(k)), whole = list.reduce((s, q) => s + q[2], 0) || sum;
    const [got, need] = a?.bytes?.(true) || [0, 0]; // of a release: bytes of what the first picture shows
    let f = .02, now = 'data'; if (ctx) { const lastDone = list.reduce((m, [k], i) => (mods[k] ? i : m), -1), next = list[Math.min(list.length - 1, lastDone + 1)], done = list.slice(0, lastDone + 1).reduce((s, q) => s + q[2], 0); now = next[1]; const part = (done + next[2] * (a?.pending ? .9 * a.progress : .1)) / whole; f = .04 + .96 * (need ? .3 * part + .7 * Math.min(1, got / need) : part); if (need && lastDone === list.length - 1) now = 'building'; }
    top = Math.max(top, Math.min(1, f)); bar.style.transform = `scaleX(${top.toFixed(4)})`; box.setAttribute('aria-valuenow', Math.round(top * 100)); const label = t(`boot.${now}`); if (step.textContent !== label) step.textContent = label;
    if (need) { count.textContent = t('boot.of', { mb: num(Math.min(got, need) / 1048576, 0), total: num(need / 1048576, 0) }); return; }
    const m = mb(); let files = ''; if (a?.onProgress && !paint.sub) { paint.sub = a.onProgress((d, total) => { paint.files = [d, total]; }); } if (paint.files) files = t('boot.files', { done: num(paint.files[0]), total: num(paint.files[1]) }); count.textContent = [files, m > .1 ? t('boot.mb', { mb: num(m, m < 10 ? 1 : 0) }) : ''].filter(Boolean).join(' · ');
  }
  if (!drawn && phone && window.__LOST && !/again/.test(Q.get('card') || '')) window.__LOST('no WebGL', true); /* every iPhone and iPad can: its graphics process has just ended */ else if (!drawn) fail(t('boot.webgl')); else { timer = setInterval(paint, 120); paint(); }
}
