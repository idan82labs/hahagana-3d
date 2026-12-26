// Goes into the page before tour.js (measure.mjs --spy jpeg.js,start.js,tour.js): what happens until the first picture and 15 seconds longer. Five lists come back, times in seconds after the page was asked for:
//   missing     what the first picture still lacks: name, share of its height, metres (render/gate.js), and what it waited for last
//   pipelines   name, ms until it was there, when it was asked for; `!` = the page waited for it, `c` = compute
//   behind      an empty question to the graphics process every half second: ms until its answer, so how much work lies in front of it there
//   page        when the page itself stood still for more than 120 ms, and how long
//   card        bytes of zeros that the layer wrote itself [in the background, at once], the submissions that took longest until they were complete [ms, what was in it, when, the pipeline that was being made], and what core/gate.js let through (late: how often somebody's patience ended)
//   second      files still open, MB handed over to the card so far, pipelines asked for and there
(() => {
  const now = () => performance.now(), pipes = [], behind = [], still = [], rows = [], D = window.GPUDevice?.prototype, U = window.GPUQueue?.prototype; let bytes = 0, last = now(), device = null, waits = false, over = 0, line = 0;
  const post = (k, v) => fetch('/value', { method: 'POST', body: JSON.stringify({ [`start ${String(++line).padStart(2, '0')} ${k}`]: v }) }).catch(() => {}), tell = (k, l) => { for (let i = 0; i < l.length;) { let s = l[i++]; while (i < l.length && s.length + l[i].length < 860) s += ' | ' + l[i++]; post(k, s); } };
  if (D) {
    for (const n of ['createRenderPipelineAsync', 'createComputePipelineAsync', 'createRenderPipeline', 'createComputePipeline']) {
      const make = D[n]; D[n] = function (d) { device = this; const p = { name: d.label || '?', at: now(), ms: 0, kind: (/Compute/.test(n) ? 'c' : '') + (/Async/.test(n) ? '' : '!') }; pipes.push(p); const r = make.call(this, d); if (r?.then) r.then(() => { p.ms = now() - p.at; }, () => { p.ms = -1; }); else p.ms = now() - p.at; return r; };
    }
    const buffer = D.createBuffer; D.createBuffer = function (d) { if (d.mappedAtCreation) bytes += d.size; return buffer.call(this, d); };
    const wb = U.writeBuffer; U.writeBuffer = function (b, o, x, at, n) { bytes += (n === undefined ? x.byteLength : n * (x.BYTES_PER_ELEMENT || 1)); return wb.apply(this, arguments); }; const wt = U.writeTexture; U.writeTexture = function (to, x) { bytes += x.byteLength; return wt.apply(this, arguments); };
  }
  const beat = setInterval(() => { const t = now(); if (t - last > 120) still.push([last, t - last]); last = t; }, 20);
  const ask = setInterval(() => { if (!device || waits) return; waits = true; const t = now(); device.queue.onSubmittedWorkDone().then(() => { waits = false; behind.push([t, now() - t]); }, () => { waits = false; }); }, 500);
  let open = null, tick = 0; const lacks = S => { const g = S.pipeline.gate; return { near: g.stats.near, waiting: g.stats.waiting, light: S.materials?.lit, passes: S.wg?.base, list: g.missing || [] }; };
  const look = setInterval(() => { const S = window.__STATUS; if (!S?.pipeline?.gate) return; if (!window.__READY) { if (tick++ % 10 === 0) open = lacks(S); /* twice a second: the list costs time */ return; } clearInterval(look); const l = lacks(S);
    post('missing', JSON.stringify({ waiting: l.waiting, near: l.near, shortly_before: open && { ...open, list: open.list.slice(0, 6) } })); tell('missing', l.list.slice(0, 60).map(([n, s, d]) => `${n} ${(s * 100).toFixed(1)} %${d === null ? '' : ` ${d} m`}`)); }, 50);
  const clock = setInterval(() => { const S = window.__STATUS, n = pipes.filter(p => p.ms).length; rows.push(`${(now() / 1000).toFixed(0)}: ${S?.assets?.pending ?? '-'} open, ${(bytes / 1048576).toFixed(0)} MB, ${n}/${pipes.length}${window.__READY ? ', ready' : ''}`); if (window.__READY && !over) over = now(); if ((over && now() - over > 15e3) || now() > 15e4) done(); }, 1000);
  function done() {
    clearInterval(beat); clearInterval(ask); clearInterval(clock); const at = t => (t / 1000).toFixed(1), S = window.__START || {};
    post('marks', JSON.stringify(Object.fromEntries(Object.entries(S).map(([k, v]) => [k, typeof v === 'number' ? +v.toFixed(1) : v])))); const c = window.__STATUS; post('card', JSON.stringify({ zeros: c?.wg?.stats?.zeros, slow: c?.wg?.stats?.slow, room: c?.assets?.gate?.stats, by: S.by })); const all = pipes.filter(p => p.ms > 0), before = all.filter(p => p.at < (over || 1e9));
    post('sum', `${before.length} pipelines before the first picture, ${Math.round(before.reduce((a, p) => a + p.ms, 0))} ms one after the other; page still ${Math.round(still.filter(s => s[0] < (over || 1e9)).reduce((a, s) => a + s[1], 0))} ms`);
    tell('pipelines', pipes.map(p => `${p.name}${p.kind} ${Math.round(p.ms)}@${at(p.at)}`)); tell('behind', behind.map(([t, d]) => `${at(t)}: ${Math.round(d)}`)); tell('page', still.map(([t, d]) => `${at(t)}: ${Math.round(d)}`)); tell('second', rows);
  }
})();
