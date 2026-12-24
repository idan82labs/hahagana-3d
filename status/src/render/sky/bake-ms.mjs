// Solves the multiple-scattering table used by model.js and by the GPU sky. usage: node status/src/render/sky/bake-ms.mjs [--iter 12] [--threads 3] [--cold 1]
// Starts from the table on disk (--cold 1: from zero). Afterwards run pipeline/bake/sync_sky.mjs so that the Rust engine gets the same atmosphere.
// Unknown: J(h, mu_sun) = mean radiance over the sphere of ALL scattering orders, for unit solar irradiance. Fixed point of
//   L(x, w) = int T [ (sr PR + sm PM) Tsun + (sr + sm) J ] ds + T_ground * albedo / pi * (Esun + Esky),   J = 1/4pi int L dw,  Esky = int L cos dw at the ground
// which is exact for isotropic re-scattering and keeps the spherical geometry (Earth shadow) at every order.
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads'; import fs from 'node:fs'; import { fileURLToPath } from 'node:url';
import * as M from './model.js';
const { ATMO: A, MH, MM } = M, NB = 4, arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : +process.argv[i + 1]; };
function gauss(n) { const x = [], w = []; for (let i = 0; i < n; i++) { let z = Math.cos(Math.PI * (i + .75) / (n + .5)), p, q; for (let k = 0; k < 60; k++) { let a = 1, b = 0; for (let j = 0; j < n; j++) { const c = b; b = a; a = ((2 * j + 1) * z * b - j * c) / (j + 1); } p = a; q = n * (z * a - b) / (z * z - 1); const d = p / q; z -= d; if (Math.abs(d) < 1e-14) break; } x.push(z); w.push(2 / ((1 - z * z) * q * q)); } return [x, w]; }
const pm = nu => { const g = .7, d = 1 + g * g - 2 * g * nu; return .0795775 * (1 - g * g) / (d * Math.sqrt(d)); }; // the angular mean needs no sharp aureole
const NP = 14, NS = 30, [gu, wu] = gauss(18), [gd, wd] = gauss(12);

/** one Jacobi sweep for altitude row j (j = MH: irradiance at the ground); T = current table (log2) */
function sweep(j, T) {
  const out = new Float64Array(MM * NB), isE = j === MH, h = isE ? 0 : 100 * (j / (MH - 1)) ** 2, r = A.Rg + Math.max(h, 1e-3), s = Math.min(1, A.Rg / r), cH = -Math.sqrt(1 - s * s), muS = Array.from({ length: MM }, (_, i) => M.msMu(i / (MM - 1)));
  const rays = []; for (const [lo, hi, g, w] of isE ? [[0, 1, gu, wu]] : [[cH, 1, gu, wu], [-1, cH, gd, wd]]) for (let k = 0; k < g.length; k++) { // nodes crowd at the horizon
    const x = (g[k] + 1) / 2, up = lo === cH || isE, mu = up ? lo + (hi - lo) * x * x : hi - (hi - lo) * x * x; rays.push([mu, w[k] / 2 * (hi - lo) * 2 * x]); }
  const t4 = [0, 0, 0, 0], j4 = [0, 0, 0, 0], T1 = [1, 1, 1, 1];
  for (const [mu, wm] of rays) {
    const tg = M.toGround(r, mu), hit = tg >= 0, D = hit ? tg : M.toTop(r, mu), low = !hit && mu < 0 ? -r * mu : hit ? D : 0, segs = [];
    // sample points: quadratic crowding at the densest point of the path
    const add = (a, b, n, rev) => { for (let i = 0; i < n; i++) { const e0 = i / n, e1 = (i + 1) / n, q0 = rev ? 1 - (1 - e0) ** 2 : e0 * e0, q1 = rev ? 1 - (1 - e1) ** 2 : e1 * e1; segs.push([a + (b - a) * q0, a + (b - a) * q1]); } };
    if (hit) add(0, D, NS, true); else if (low > 0) { add(0, low, NS >> 1, true); add(low, D, NS, false); } else add(0, D, NS, false);
    T1.fill(1); const P = segs.map(([a, b]) => { const t = (a + b) / 2, dt = b - a, ri = Math.sqrt(r * r + t * t + 2 * r * mu * t), hi = Math.max(0, ri - A.Rg), ra = M.rhoAir(hi), rm = M.rhoMie(hi), ro = M.rhoOzone(hi), wr = [], wmie = [];
      for (let b4 = 0; b4 < NB; b4++) { const sr = A.rayleigh[b4] * ra, sm = A.mieSca[b4] * rm, ex = sr + A.mieExt[b4] * rm + A.ozoneAbs[b4] * ro, tr = Math.exp(-ex * dt), w = T1[b4] * (ex > 1e-9 ? (1 - tr) / ex : dt); wr.push(w * sr); wmie.push(w * sm); T1[b4] *= tr; }
      return { t, ri, hi, wr, wm: wmie }; });
    const sinT = Math.sqrt(Math.max(0, 1 - mu * mu)), cosW = isE ? mu * 2 * Math.PI : .5;
    for (let i = 0; i < MM; i++) { const mus = muS[i], sinS = Math.sqrt(Math.max(0, 1 - mus * mus));
      for (let k = 0; k < NP; k++) { const nu = mu * mus + sinT * sinS * Math.cos(Math.PI * (k + .5) / NP), pr = M.phaseR(nu), pa = pm(nu), W = wm / NP * cosW, o = i * NB;
        for (const p of P) { const ms = (r * mus + p.t * nu) / p.ri, vis = M.sunVisible(p.ri, ms); M.lookupMS(T, p.hi, ms, j4); if (vis > 0) M.transmittance(p.ri, ms, t4);
          for (let b4 = 0; b4 < NB; b4++) { let S = (p.wr[b4] + p.wm[b4]) * j4[b4]; if (vis > 0) S += t4[b4] * vis * (p.wr[b4] * pr + p.wm[b4] * pa); out[o + b4] += W * S; } }
        if (hit) { const ms = (r * mus + D * nu) / A.Rg, vis = M.sunVisible(A.Rg, ms) * Math.max(0, ms); M.lookupMS(T, -1, ms, j4); if (vis > 0) M.transmittance(A.Rg, ms, t4); for (let b4 = 0; b4 < NB; b4++) out[o + b4] += W * T1[b4] * A.albedo[b4] / Math.PI * ((vis > 0 ? t4[b4] * vis : 0) + j4[b4]); }
      } }
  }
  return out;
}
if (!isMainThread) { parentPort.on('message', ({ j, T }) => parentPort.postMessage({ j, out: sweep(j, T) })); }
else {
  const N = arg('iter', 9), NT = arg('threads', 3), W = Array.from({ length: NT }, () => new Worker(fileURLToPath(import.meta.url))), T = new Float32Array((MH + 1) * MM * NB).fill(-60), t0 = Date.now(); if (!arg('cold', 0)) try { const { MS } = await import('./ms-table.js'); if (MS.length === T.length) T.set(MS); } catch {} M.transmittanceTable();
  for (let it = 0; it < N; it++) { const next = new Float32Array(T.length); let q = 0, left = MH + 1;
    await new Promise(ok => { const give = w => { if (q <= MH) w.postMessage({ j: q++, T }); }; for (const w of W) { w.removeAllListeners('message'); w.on('message', ({ j, out }) => { for (let i = 0; i < out.length; i++) next[j * MM * NB + i] = Math.log2(Math.max(out[i], 1e-18)); if (--left === 0) ok(); else give(w); }); give(w); } });
    let d = 0; for (let i = 0; i < T.length; i++) if (next[i] > -45) d = Math.max(d, Math.abs(next[i] - T[i])); T.set(next); console.log(`iteration ${it + 1}: max change ${(d * 69.3).toFixed(2)} %  ${((Date.now() - t0) / 1000).toFixed(1)} s`); if (d < .003) break; }
  W.forEach(w => w.terminate());
  const u16 = new Uint16Array(T.length); let lo = -48, hi = 4; for (let i = 0; i < T.length; i++) u16[i] = Math.round((Math.min(hi, Math.max(lo, T[i])) - lo) / (hi - lo) * 65535); // 0.055 % steps
  fs.writeFileSync(fileURLToPath(new URL('./ms-table.js', import.meta.url)), `// Generated by bake-ms.mjs from the coefficients in model.js – do not edit. log2 of J(h, mu_sun) [${MH} rows x ${MM}] + E_sky(mu_sun) [1 row], 4 bands, 16-bit over [${lo}, ${hi}].\nconst b = atob('${Buffer.from(u16.buffer).toString('base64')}');\nexport const MS = new Float32Array(${T.length}); for (let i = 0; i < MS.length; i++) MS[i] = (b.charCodeAt(2 * i) + 256 * b.charCodeAt(2 * i + 1)) * ${(hi - lo) / 65535} + ${lo};\n`);
  console.log('written');
}
