// One view on every rung of the ladder (core/climb.js), each with a picture, on some also what the passes hand to each other: which of them goes wrong on this graphics card? (measure.mjs --spy jpeg.js,programs.js,rungs.js --walk walk_none.json)
// Parameters: rungs=medium1,medium4: these, in this order (all if left out)   looks=medium1,medium4: on these also the views of the pipeline (debug=raw,normal,…) and the trials (TRIALS)   shot=dusk_corner&time=19.45: another place
(() => {
  const Q = new URLSearchParams(location.search), nap = ms => new Promise(r => setTimeout(r, ms)), post = (to, o) => fetch(to, { method: 'POST', body: JSON.stringify(o) }).catch(() => {}); let n = 0; const say = (k, v) => post('/value', { [`${String(++n).padStart(3, '0')} ${k}`]: typeof v === 'object' ? JSON.stringify(v).slice(0, 880) : v });
  const LOOKS = (Q.get('debug') || 'raw,normal,depth,ao,rough,flags,hdr').split(',');
  addEventListener('webglcontextlost', () => say('3D VIEW LOST', 1), true); setInterval(() => post('/log', { t: Math.round(performance.now() / 100) / 10, ready: !!window.__READY, problems: (window.__PROBLEMS || []).map(s => s.slice(0, 500)) }), 2000);
  addEventListener('load', async () => { try {
    while (!window.__READY) await nap(300); const c = window.__STATUS, P = c.pipeline, L = c.ladder, T = c.THREE; say('ready', { seconds: +(performance.now() / 1000).toFixed(1), canvas: `${c.canvas.width}x${c.canvas.height}`, rungs: L?.list?.map(r => r.id).join(' '), agent: navigator.userAgent, card: (() => { const gl = c.renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER); })() });
    if (Q.has('shot')) { c.store.set({ time: +(Q.get('time') || 19.45) }); c.nav.goShot(Q.get('shot'), { instant: true }); }
    /** until everything is there and the view has rested for some pictures */ const calm = async (most = 60e3, rest = 10) => { const t = performance.now(); let k = 0; while (performance.now() - t < most) { await nap(200); k = c.assets.pending === 0 && !(P.gate?.stats.waiting > 0) && !(L?.waiting) && !c.nav.moving ? k + 1 : 0; if (k > 8 && P.stats.still >= rest) return true; } return false; };
    const rung = async id => { const S = L.state, i = L.list.findIndex(r => r.id === id); if (i < 0) return false; for (const t = performance.now(); L.n - 1 !== i && performance.now() - t < 24e4;) { S.fixed = false; S.whole = true; S.want = i; await nap(60); } S.fixed = true; return L.n - 1 === i; };
    const take = async name => { const s = await shot(c, name, 620); say(name, { size: `${s.w}x${s.h}`, drawn: `${P.targets.hdr?.width}x${P.targets.hdr?.height}`, still: P.stats.still, rung: L.rung?.id, rays: c.rtfx?.stats?.step, on: c.G.uRtfxOn.value.toArray(), gloss: !!P.targets.gloss, first: P.gate?.stats.first, waiting: P.gate?.stats.waiting, programs: c.renderer.info.programs.length, exposure: +(+c.G.uExposure.value).toPrecision(3) }); };
    const surfaces = f => c.scene.traverse(o => { for (const m of [o.material].flat()) if (m?.isShaderMaterial && /^uber:main/.test(m.name)) f(m); });
    /** what could be behind it, switched on and off again */ const TRIALS = {
      'traced images off': [() => { c.rtfx && (c.rtfx.enabled = false); }, () => { c.rtfx && (c.rtfx.enabled = true); }],
      'main pass draws what is as near or nearer': [() => surfaces(m => { m.userData.keepDepthState = true; m.depthFunc = T.LessEqualDepth; }), () => surfaces(m => { delete m.userData.keepDepthState; m.depthFunc = T.EqualDepth; })],
      'no occlusion': [() => { const q = c.quality; q.was = q.gtao; q.gtao = 0; }, () => { const q = c.quality; q.gtao = q.was; }],
      'no depth pass': [() => { c.scene.traverse(o => { const u = o.userData; if (o.isMesh && u.depthMaterial !== null && !u.sky) { u.had = [u.depthMaterial]; u.depthMaterial = null; for (const m of [o.material].flat()) if (!m.userData.keepDepthState) { m.depthFunc = T.LessEqualDepth; m.depthWrite = true; } } }); P.collect(); }, () => { c.scene.traverse(o => { const u = o.userData; if (u.had) { if (u.had[0] === undefined) delete u.depthMaterial; else u.depthMaterial = u.had[0]; delete u.had; } }); P.collect(); }],
      'no average over time': [() => { P.taa.enabled = false; }, () => { P.taa.enabled = true; }],
      'fast arithmetic': [() => surfaces(m => { if (m.defines.EXACT) { delete m.defines.EXACT; m.userData.was = 1; m.needsUpdate = true; } }), () => surfaces(m => { if (m.userData.was) { m.defines.EXACT = 1; m.needsUpdate = true; } })],
    };
    say('calm at first', await calm()); await take('start');
    for (const id of (Q.get('rungs') || L.list.map(r => r.id).join()).split(',')) {
      const there = await rung(id), ok = await calm(9e4); if (!there || !ok) say(id, `not there: rung ${there}, calm ${ok}`); await take(id); if (!(Q.get('looks') || '').split(',').includes(id)) continue;
      for (const v of LOOKS) { P.setView(v); await nap(700); await take(`${id} ${v}`); } P.setView(''); await nap(500);
      for (const [name, [on, off]] of Object.entries(TRIALS)) { on(); P.history.reset(); await nap(800); await calm(9e4, 6); await take(`${id} ${name}`); off(); await nap(500); }
    }
    const l = self.programs?.() || []; say('programs', { made: l.length, open: l.filter(e => e.open).length, all: `${Math.round(l.reduce((a, e) => a + e.ms, 0) / 1000)} s from link to there, one beside the other`, waited: `${Math.round(l.reduce((a, e) => a + e.wait, 0))} ms`, 'first draws': `${Math.round(l.reduce((a, e) => a + Math.max(0, e.draw), 0))} ms` }); for (let i = 0; i < Math.min(40, l.length); i += 8) say('slowest programs', l.slice(i, i + 8).map(e => `${e.name} ${e.ms} ms (waited ${e.wait}, first draw ${e.draw}, begun ${e.at}, ${Math.round(e.long / 1000)} KB)`).join(' · '));
    say('problems', (window.__PROBLEMS || []).slice(0, 8).map(p => p.slice(0, 300))); await nap(300); say('END', 1);
  } catch (e) { say('FAILED', String(e.stack || e).slice(0, 900)); say('END', 1); } });
})();
