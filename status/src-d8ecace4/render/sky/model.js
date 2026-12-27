// Atmosphere model, plain JS (browser + node, no three.js). Single source of truth: the GLSL in atmosphere.glsl.js is generated from ATMO
// and mirrors the functions below step by step.
// - 4 spectral bands (630, 570, 510, 440 nm). The 3x4 matrix to linear sRGB (D65) in kilonits / kilolux was least-squares fitted against
//   10 nm spectral integration (solar spectrum, CIE 1931, 6000 atmospheric paths): 0.5 % rms, versus 8 % for the usual 3 wavelengths.
// - US Standard Atmosphere 1976 air density (polynomial fit, +-5 % up to 60 km), 330 DU ozone, coastal haze + thin stratospheric aerosol.
// - single scattering with the real phase functions; all higher orders through J(h, mu_sun), the mean radiance solved iteratively on the
//   sphere (terminator, ground bounce included) by sky/bake-ms.mjs. Everything is computed for unit solar irradiance per band.
// Units: km, sr; radiance after toRGB() = kilonits.
import { MS } from './ms-table.js';

export const ATMO = {
  Rg: 6371, Rt: 6471, hView: .03,                                    // ground / top radius, altitude of the observer
  bands: [630, 570, 510, 440],
  toRGB: [[113.0604, 85.7135, -66.3270, 10.7160], [-5.7263, 72.0770, 74.4346, -12.3411], [-1.5715, -18.0393, 35.5930, 109.6218]], // solar spectrum on 21 April (1.005 AU) folded in
  rayleigh: [.007875, .011753, .018338, .033100],                    // 1/km at sea level
  air: [.0829851, .00355716, -6.66414e-5, 3.80592e-7],               // rho = exp(-(a h + b h2 + c h3 + d h4))
  mie: { sigma: .072, angstrom: 1.1, ssa: [.95, .945, .94, .925], H: 1.3, free: [.030, 7], strat: [.014, 19, 4.5] }, // extinction 1/km at 550 nm at the ground: AOD(550) = 0.117 (clean spring day at the coast), visibility ~ 45 km
  phase: [[.16, .93], [.74, .78], [.10, -.2]],                       // [weight, g] Henyey-Greenstein lobes (aureole, main, back)
  ozone: { tau: [.028508, .041427, .014205, .001403], h: 22.5, w: [7.5, 10.5] }, // vertical optical depth of 330 DU, two-sided Gaussian profile
  albedo: [.185, .175, .145, .105],                                  // far ground around the site
  sunR: .00465, steps: 48,
};
const A = ATMO, NB = 4;
A.mieExt = A.bands.map(l => A.mie.sigma * (l / 550) ** -A.mie.angstrom); A.mieSca = A.mieExt.map((v, i) => v * A.mie.ssa[i]);
{ const { h, w, tau } = A.ozone, col = Math.sqrt(Math.PI) / 2 * (w[0] * (1 + 0) + w[1]); A.ozoneAbs = tau.map(t => t / col); }

export const rhoAir = h => Math.exp(-h * (A.air[0] + h * (A.air[1] + h * (A.air[2] + h * A.air[3]))));
export const rhoMie = h => Math.exp(-h / A.mie.H) + A.mie.free[0] * Math.exp(-h / A.mie.free[1]) + A.mie.strat[0] * Math.exp(-(((h - A.mie.strat[1]) / A.mie.strat[2]) ** 2));
export const rhoOzone = h => { const d = h - A.ozone.h; return Math.exp(-((d / (d < 0 ? A.ozone.w[0] : A.ozone.w[1])) ** 2)); };
export const phaseR = nu => .0596831 * (1 + nu * nu);
const hg = (g, nu) => { const d = 1 + g * g - 2 * g * nu; return .0795775 * (1 - g * g) / (d * Math.sqrt(d)); };
export const phaseM = nu => A.phase.reduce((s, [w, g]) => s + w * hg(g, nu), 0);
export const toRGB = b => A.toRGB.map(r => r[0] * b[0] + r[1] * b[1] + r[2] * b[2] + r[3] * b[3]);
/** distance from radius r along mu to a sphere (R >= r: outer, else the near ground intersection or -1) */
export const toTop = (r, mu) => Math.max(0, -r * mu + Math.sqrt(Math.max(0, r * r * (mu * mu - 1) + A.Rt * A.Rt)));
export const toGround = (r, mu) => { const q = r * r * (mu * mu - 1) + A.Rg * A.Rg; return mu < 0 && q >= 0 ? Math.max(0, -r * mu - Math.sqrt(q)) : -1; };

/** optical depth of the 4 bands from (r, mu) over distance D */
export function opticalDepth(r, mu, D, n = 64, out = [0, 0, 0, 0]) {
  let a = 0, m = 0, o = 0; const low = mu < 0 ? Math.min(1, Math.max(0, -r * mu / D)) : 0; // split at the lowest point of the path, quadratic spacing away from it
  for (const [t0, len] of low > 0 ? [[low * D, -low * D], [low * D, (1 - low) * D]] : [[0, D]]) for (let i = 0; i < n; i++) {
    const x = (i + .5) / n, t = t0 + len * x * x, w = Math.abs(len) * 2 * x / n, h = Math.sqrt(r * r + t * t + 2 * r * mu * t) - A.Rg; a += rhoAir(h) * w; m += rhoMie(h) * w; o += rhoOzone(h) * w;
  }
  for (let b = 0; b < NB; b++) out[b] = A.rayleigh[b] * a + A.mieExt[b] * m + A.ozoneAbs[b] * o; return out;
}
/** visible fraction of the sun disc above the geometric horizon of radius r */
export const sunVisible = (r, mu) => { const s = Math.min(1, A.Rg / r), c = -Math.sqrt(1 - s * s), e = A.sunR * s, t = Math.min(1, Math.max(0, (mu - c + e) / (2 * e))); return t * t * (3 - 2 * t); };

// ---------------------------------------------------------------- transmittance table (Bruneton mapping)
export const TW = 256, TH = 64; let TT = null;
const HT = Math.sqrt(A.Rt ** 2 - A.Rg ** 2);
export function transmittanceTable() {
  if (TT) return TT; TT = new Float64Array(TW * TH * NB); const od = [0, 0, 0, 0];
  for (let j = 0; j < TH; j++) { const rho = HT * j / (TH - 1), r = Math.sqrt(rho * rho + A.Rg ** 2), dmin = A.Rt - r, dmax = rho + HT;
    for (let i = 0; i < TW; i++) { const d = dmin + (dmax - dmin) * i / (TW - 1), mu = d <= 0 ? 1 : Math.min(1, Math.max(-1, (HT * HT - rho * rho - d * d) / (2 * r * d))); opticalDepth(r, mu, d, 40, od); for (let b = 0; b < NB; b++) TT[(j * TW + i) * NB + b] = od[b]; } }
  return TT;
}
/** transmittance to space from (r, mu); valid for directions that do not hit the ground */
export function transmittance(r, mu, out = [0, 0, 0, 0]) {
  const T = transmittanceTable(), rho = Math.sqrt(Math.max(0, r * r - A.Rg ** 2)), d = toTop(r, mu), dmin = A.Rt - r, dmax = rho + HT;
  const x = Math.min(1, Math.max(0, (d - dmin) / (dmax - dmin))) * (TW - 1), y = Math.min(1, rho / HT) * (TH - 1), i = Math.min(TW - 2, x | 0), j = Math.min(TH - 2, y | 0), fx = x - i, fy = y - j, o = (j * TW + i) * NB;
  for (let b = 0; b < NB; b++) out[b] = Math.exp(-((T[o + b] * (1 - fx) + T[o + NB + b] * fx) * (1 - fy) + (T[o + TW * NB + b] * (1 - fx) + T[o + TW * NB + NB + b] * fx) * fy)); return out;
}

// ---------------------------------------------------------------- multiple scattering table: log2 J(h, mu_sun) and log2 E_sky(mu_sun) at the ground
export const MH = 32, MM = 96, MU0 = -.35, K = 6; // rows: sqrt(h / 100 km); columns: rational mapping, dense around the horizon
const f = x => x * (1 + K) / (1 + K * Math.abs(x)), F0 = f(MU0), F1 = 1 - F0;
export const msU = mu => Math.min(1, Math.max(0, (f(mu) - F0) / F1));
export const msMu = u => { const y = u * F1 + F0; return y / (1 + K - K * Math.abs(y)); };
/** table layout: MH rows of J, then one row of E; Float32Array((MH + 1) * MM * 4) of log2 values */
export function lookupMS(T, h, mu, out) {
  const x = msU(mu) * (MM - 1), i = Math.min(MM - 2, x | 0), fx = x - i;
  if (h < 0) { const o = (MH * MM + i) * NB; for (let b = 0; b < NB; b++) out[b] = 2 ** (T[o + b] * (1 - fx) + T[o + NB + b] * fx); return out; }
  const y = Math.min(1, Math.sqrt(h / 100)) * (MH - 1), j = Math.min(MH - 2, y | 0), fy = y - j, o = (j * MM + i) * NB, s = MM * NB;
  for (let b = 0; b < NB; b++) out[b] = 2 ** ((T[o + b] * (1 - fx) + T[o + NB + b] * fx) * (1 - fy) + (T[o + s + b] * (1 - fx) + T[o + s + NB + b] * fx) * fy); return out;
}
export const meanRadiance = (h, mu, out = [0, 0, 0, 0]) => lookupMS(MS, Math.max(0, h), mu, out);  // J, isotropic source of scattering orders >= 2
export const skyIrradianceGround = (mu, out = [0, 0, 0, 0]) => lookupMS(MS, -1, mu, out);          // horizontal, per unit solar irradiance

// ---------------------------------------------------------------- radiance along a view ray
const t4 = [0, 0, 0, 0], j4 = [0, 0, 0, 0];
/**
 * dir / sunDir: unit vectors with y up. Returns { ray, mie, T, ground }: ray = everything except single aerosol scattering, mie = single aerosol
 * scattering WITHOUT its phase function, T = transmittance to the end of the ray. `far` limits the ray (km).
 */
export function march(dir, sunDir, { h = A.hView, steps = A.steps, far = Infinity, ground = true } = {}) {
  const r = A.Rg + h, mu = dir[1], mus = sunDir[1], nu = dir[0] * sunDir[0] + dir[1] * sunDir[1] + dir[2] * sunDir[2], tg = toGround(r, mu), hit = tg >= 0 && tg <= far, D = Math.min(far, tg >= 0 ? tg : toTop(r, mu));
  const ray = [0, 0, 0, 0], mie = [0, 0, 0, 0], T = [1, 1, 1, 1], pr = phaseR(nu); let t0 = 0;
  for (let i = 0; i < steps; i++) {
    const e = (i + 1) / steps, t1 = D * e * e, dt = t1 - t0, t = t0 + dt * .5; t0 = t1;
    const ri = Math.sqrt(r * r + t * t + 2 * r * mu * t), hi = Math.max(0, ri - A.Rg), ms = (r * mus + t * nu) / ri, a = rhoAir(hi), m = rhoMie(hi), o = rhoOzone(hi), vis = sunVisible(ri, ms);
    if (vis > 0) transmittance(ri, ms, t4); else t4.fill(0); lookupMS(MS, hi, ms, j4);
    for (let b = 0; b < NB; b++) {
      const sr = A.rayleigh[b] * a, sm = A.mieSca[b] * m, ex = sr + A.mieExt[b] * m + A.ozoneAbs[b] * o, tr = Math.exp(-ex * dt), w = T[b] * (ex > 1e-9 ? (1 - tr) / ex : dt), S = t4[b] * vis;
      ray[b] += w * (sr * pr * S + (sr + sm) * j4[b]); mie[b] += w * sm * S; T[b] *= tr;
    }
  }
  if (hit && ground) { const rg = A.Rg, ms = (r * mus + D * nu) / rg, vis = sunVisible(rg, ms) * Math.max(0, ms); if (vis > 0) transmittance(rg, ms, t4); else t4.fill(0); skyIrradianceGround(ms, j4); for (let b = 0; b < NB; b++) ray[b] += T[b] * A.albedo[b] / Math.PI * (t4[b] * vis + j4[b]); }
  return { ray, mie, T, nu, hit, D };
}
/** spectral radiance (per unit solar irradiance) of the sky without the sun disc */
export function skyBands(dir, sunDir, opt) { const q = march(dir, sunDir, opt), p = phaseM(q.nu); return q.ray.map((v, b) => v + q.mie[b] * p); }
/** RGB kilonits */
export const skyRGB = (dir, sunDir, opt) => toRGB(skyBands(dir, sunDir, opt)).map(v => Math.max(0, v));

/** direct sunlight on a plane facing the sun (kilolux rgb) at altitude h (km), averaged over the disc; el = apparent elevation in degrees */
export function sunIlluminance(el, h = A.hView, raw = false) {
  const r = A.Rg + h, od = [0, 0, 0, 0], sum = [0, 0, 0, 0], n = 9; let W = 0, up = -Math.sqrt(Math.max(0, 1 - (A.Rg / r) ** 2));
  for (let i = 0; i < n; i++) { const y = (i + .5) / n * 2 - 1, w = Math.sqrt(1 - y * y), mu = Math.sin(el * Math.PI / 180 + y * A.sunR); W += w; if (mu < up) continue; opticalDepth(r, mu, toTop(r, mu), 48, od); for (let b = 0; b < NB; b++) sum[b] += w * Math.exp(-od[b]); }
  const q = sum.map(v => v / W); return raw ? q : toRGB(q).map(v => Math.max(0, v));
}
