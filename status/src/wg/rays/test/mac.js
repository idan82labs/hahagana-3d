// Measures our rays in WebGPU (../bench.js) for some views of the page and reports by itself (tools/iphone/measure.mjs --spy ../../src/wg/rays/test/mac.js --walk walk_none.json). Safari: in the page of phones, parameters wg=2&lean=1&q=low&ladder=0,
// with the scene that phones have. Chrome: also in the page of the computer version, rt=1&q=medium
// before.js in front of it (window.__BEFORE = { name: { texts: { shade: … } } }, options of createPasses with the kernels of earlier versions, made for one round and not kept here) and benchbefore=1: only whole frames, this version and the earlier ones by turns, all of them twice
// Parameters: benchviews=facade,lobby,dusk   benchsecs=45: for the walks, and again as much for whole frames   benchsize=1206x2142: picture that a whole frame is measured with, benchlist=603x1071: the one whose rays the walks trace; both lying if the window lies
(() => {
  const Q = new URLSearchParams(location.search), nap = ms => new Promise(r => setTimeout(r, ms)), errors = []; let step = 'start'; addEventListener('error', e => errors.push(String(e.message).slice(0, 300))); addEventListener('unhandledrejection', e => errors.push(String(e.reason?.stack || e.reason).slice(0, 600)));
  const post = (to, o) => fetch(to, { method: 'POST', body: JSON.stringify(o) }).catch(() => {}); setInterval(() => { const S = window.__STATUS; post('/log', { t: Math.round(performance.now() / 100) / 10, tier: S?.quality?.name, canvas: S ? S.canvas.width + 'x' + S.canvas.height : '', wg: !!S?.wg, ready: !!window.__READY, still: S?.pipeline?.stats?.still, open: S?.assets?.pending, step, errors: errors.splice(0), problems: (window.__PROBLEMS || []).map(s => s.slice(0, 500)) }); }, 2000);
  const VIEWS = { facade: ['sw_facade', 19.36], lobby: ['lobby', 17, true], dusk: ['dusk_corner', 19.45] }, size = (k, d) => { const [w, h] = (Q.get(k) || d).split('x').map(Number); return { w, h }; }, seconds = +(Q.get('benchsecs') || 45), old = Q.get('benchbefore') ? Object.entries({ now: {}, ...window.__BEFORE }) : null, versions = old && [...old.map(([k, o]) => [k, o, 'rmeps']), ...old.map(([k, o]) => [k + ' again', o, 'rms'])];
  addEventListener('DOMContentLoaded', async () => {
    while (!window.__READY) await nap(500); const c = window.__STATUS;
    try { const a = await navigator.gpu?.requestAdapter({ powerPreference: 'high-performance' }); await post('/value', { adapter: a ? { card: [a.info?.vendor, a.info?.architecture, a.info?.description].join(' '), features: [...a.features].sort().join(' '), storage: a.limits.maxStorageBuffersPerShaderStage } : 'none' }); } catch (e) { errors.push('adapter ' + e); }
    for (const name of (Q.get('benchviews') || 'facade,lobby,dusk').split(',')) try {
      const [shot, time, room] = VIEWS[name]; step = name; document.querySelector('#rays-bench')?.remove(); c.store.set({ level: null, cutaway: null, time }); c.nav.goShot(shot);
      for (let k = 0, i = 0; k < 8 && i < 800; i++) { await nap(250); const r = c.rt.stats; k = c.assets.pending === 0 && !(c.pipeline.waiting > 0) && !c.nav.moving && r.triangles.static > 0 && r.ground?.lit > 0 && (!room || (c.wg ? c.rt.inside >= 0 : r.room >= 0)) ? k + 1 : 0; }
      step = name + ' measures'; await post('/value', { [name]: await c.rt.bench({ name, seconds, ...size('benchlist', '603x1071'), single: !versions, frame: { ...size('benchsize', '1206x2142'), ...(versions && { variants: versions }) } }) });
    } catch (e) { errors.push(`${name}: ${e?.stack || e}`.slice(0, 900)); await nap(2500); }
    step = 'done'; await nap(2500); post('/value', { 'rays END': 1 });
  });
})();
