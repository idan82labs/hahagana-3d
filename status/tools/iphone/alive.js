// One line every 5 s: how long this page has been open, what it draws with, whether it is open, pictures since the last line, the view it stands at.
// ends=2&after=15: asks measure.mjs to end Safari's graphics process 15 s after the page has opened, twice in all; the page has to come back by itself each time (src/core/guard.js), first with WebGPU again, then with WebGL. 20 s after the last opening: END
(() => {
  const Q = new URLSearchParams(location.search), ends = +(Q.get('ends') || 0), after = +(Q.get('after') || 15), t0 = performance.now(), T = () => Math.round((performance.now() - t0) / 100) / 10; let pics = 0, open = 0, asked = false, done = false, lost = 0;
  const say = v => fetch('/value', { method: 'POST', body: JSON.stringify({ alive: v }) }).catch(() => {}), n = 1 + +(sessionStorage.getItem('alive.n') || 0); sessionStorage.setItem('alive.n', n); addEventListener('webglcontextlost', () => { lost = T(); }, true);
  const tick = () => { pics++; requestAnimationFrame(tick); }; requestAnimationFrame(tick); let code = ''; const shows = () => { const c = window.__STATUS; try { const e = c?.nav?.camera?.position || c?.camera?.position; return e ? [e.x, e.y, e.z].map(v => +v.toFixed(1)).join(' ') : ''; } catch { return ''; } };
  setInterval(() => { const c = window.__STATUS; code = shows(); say({ start: n, t: T(), way: c?.wg ? 'WebGPU' : c ? 'WebGL' : '-', open: window.__READY ? 1 : 0, pictures: pics, at: code, lost, problems: (window.__PROBLEMS || []).slice(0, 4).map(p => p.slice(0, 160)) }); pics = 0; }, 5000);
  setInterval(() => {
    if (!open && window.__READY && window.__STATUS?.nav) open = performance.now(); if (!open) return; const s = (performance.now() - open) / 1000, used = +(sessionStorage.getItem('alive.ends') || 0);
    if (used < ends) { if (s > after && !asked) { asked = true; sessionStorage.setItem('alive.ends', used + 1); say({ start: n, t: T(), asks: 'end the graphics process, number ' + (used + 1), at: shows() }); fetch('/end', { method: 'POST', body: '{}' }).catch(() => {}); } } else if (s > 20 && !done) { done = true; say({ start: n, t: T(), way: window.__STATUS.wg ? 'WebGPU' : 'WebGL', END: 1 }); }
  }, 500);
})();
