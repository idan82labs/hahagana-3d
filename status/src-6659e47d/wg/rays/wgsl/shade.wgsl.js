// Light that arrives from the hit of a mirrored ray: rtShade() of src/rt/trace.glsl.js for phones, term by term where it can be seen, so that a surface looks the same in the mirror as beside it.
// No second ray: the sun is one look into the shadow map, everything else is stored light (lightmaps of the floor, light volume, the ground lit from above, lamp maps).
//   surface(f: Found, ro, rd) -> Hit · shade(h: Hit, ro, rd) -> vec3f (kilonits, haze on the way included) · miss(d, pane): what a ray finds that meets nothing · again(…): a hit from its triangle
// Needs CELLS, FRAME_WGSL, `F` (Frame), the storage buffers `cells`, `attr`, the textures of frame.wgsl.js and the samplers lin, rep, cmp
import { ATMO } from '../../../render/sky/model.js'; import { NU, NV, AERIAL } from '../../../render/sky/atmosphere.glsl.js'; import { TYPES } from '../../../render/glsl/glass_optics.glsl.js'; import { PANO } from '../../../world/far_pano.glsl.js';
const f = x => { const s = String(+(+x).toPrecision(8)); return /[.e]/.test(s) ? s : s + '.0'; }, v = a => `vec3f(${a.map(f).join(', ')})`, deg = d => f(Math.sin(d * Math.PI / 180));
const eff = c => ATMO.toRGB.map(r => r.reduce((s, x, i) => s + x * c[i], 0) / r.reduce((s, x) => s + x, 0)); // extinction of air and haze for daylight (1/km), as in sky.js

export const LIGHT = /* wgsl */`
const PI = 3.14159265; const INV_PI = 0.31830989; const MIN_ROUGH = 0.045; const NARROW = 0.02; var<private> spread: f32 = 0.0; // how much wider than a pixel the ray gets on its way (rough surfaces)
fn lum(c: vec3f) -> f32 { return dot(c, vec3f(0.2126, 0.7152, 0.0722)); }
fn p5(x: f32) -> f32 { let y = x * x; return y * y * x; }
fn sat(x: f32) -> f32 { return clamp(x, 0.0, 1.0); }
// ---- sky (sky.js, sky/atmosphere.glsl.js, sky/env.js)
fn skyIrr(n: vec3f) -> vec3f { return max(F.sh[0] + F.sh[1] * n.y + F.sh[2] * n.z + F.sh[3] * n.x + F.sh[4] * (n.x * n.y) + F.sh[5] * (n.y * n.z) + F.sh[6] * (3.0 * n.z * n.z - 1.0) + F.sh[7] * (n.x * n.z) + F.sh[8] * (n.x * n.x - n.y * n.y), vec3f(0.0)); }
fn envRad(d: vec3f, rough: f32) -> vec3f { return textureSampleLevel(env, lin, d, F.envMips * rough * (1.7 - 0.7 * rough)).rgb; }
fn hg(g: f32, nu: f32) -> f32 { let d = 1.0 + g * g - 2.0 * g * nu; return 0.0795775 * (1.0 - g * g) / (d * sqrt(d)); }
fn fullSky(d: vec3f) -> vec3f { // d.y > 0
  let a = d.xz / max(length(d.xz), 1e-5); let b = F.skySun.xz / max(length(F.skySun.xz), 1e-5); let u = sqrt(max(0.0, 0.5 - 0.5 * dot(a, b))); let s = sqrt(d.y);
  let uv = vec2f((u * ${f(NU - 1)} + 0.5) / ${f(NU)}, (${f(NV / 2)} + 0.5 + s * ${f(NV / 2 - 1)}) / ${f(NV)}); let nu = dot(d, F.skySun);
  let c = textureSampleLevel(lut, lin, uv, 0, 0.0).rgb + textureSampleLevel(lut, lin, uv, 1, 0.0).rgb * (${ATMO.phase.map(([w, g]) => `${f(w)} * hg(${f(g)}, nu)`).join(' + ')});
  let p = d.xz / (abs(d.x) + abs(d.z) + d.y); let k = textureSampleLevel(pano, lin, vec2f(p.x + p.y, p.x - p.y) * 0.5 + 0.5, 0.0);
  return (max(c, vec3f(0.0)) * F.skyPar.x + mix(F.nightHor, F.nightZen, s)) * k.a + k.rgb * F.skyPar.x;
}
fn skyHD(d: vec3f) -> vec3f { let e = textureSampleLevel(env, lin, d, 0.0); if (d.y <= 0.0 || e.a > 0.995) { return e.rgb; } return mix(fullSky(d), e.rgb, e.a); }
/// haze on t metres along d
fn haze(c: vec3f, d: vec3f, t: f32) -> vec3f {
  if (t < 20.0) { return c; } let k = d.y * t * 0.001 * vec2f(0.1205, ${f(1 / ATMO.mie.H)}); let m = select(1.0 - 0.5 * k, (1.0 - exp(-k)) / select(vec2f(1.0), k, k != vec2f(0.0)), abs(k) > vec2f(1e-3)) * exp(-max(F.cam.y, 0.0) * vec2f(0.0001205, ${f(.001 / ATMO.mie.H)}));
  let u = sqrt(max(0.0, 0.5 - 0.5 * dot(d.xz, F.skySun.xz) / max(length(d.xz) * length(F.skySun.xz), 1e-5))); let w = sqrt(min(1.0, t / F.range)); const N = vec3f(${f(AERIAL.nx)}, ${f(AERIAL.ny)}, ${f(AERIAL.nz)});
  return c * exp(-t * 0.001 * (${v(eff(ATMO.rayleigh))} * m.x + ${v(eff(ATMO.mieExt))} * m.y)) + textureSampleLevel(aerial, lin, (vec3f(u, 0.5 + 0.5 * sign(d.y) * sqrt(abs(d.y)), w) * (N - 1.0) + 0.5) / N, 0.0).rgb;
}
// ---- surfaces (brdf.glsl.js)
fn f90(f0: vec3f) -> f32 { return sat(50.0 * max3(f0)); }
fn schlick(f0: vec3f, c: f32) -> vec3f { return f0 + (f90(f0) - f0) * p5(sat(1.0 - c)); }
fn ggx(noh: f32, a: f32) -> f32 { let a2 = a * a; let d = (noh * a2 - noh) * noh + 1.0; return a2 / (PI * d * d); }
fn smith(nv: f32, nl: f32, a: f32) -> f32 { let a2 = a * a; return 0.5 / max(nl * sqrt(nv * nv * (1.0 - a2) + a2) + nv * sqrt(nl * nl * (1.0 - a2) + a2), 1e-5); }
fn envTerms(x: f32, rough: f32) -> vec2f {
  let a = rough * rough; let x2 = x * x; let a2 = a * a; let r3 = a * rough;
  let n = 0.945802 - 2.08773 * x - 90.3627 * a - 862.474 * x * a + 434.113 * x2 + 510.708 * r3 - 825.795 * x2 * a + 2406.25 * x * r3 - 295.084 * a2 - 1407.26 * x * a2 + 338.887 * x2 * a2;
  let d = 1.0 - 3.16406 * x - 92.6581 * a - 748.26 * x * a + 434.384 * x2 + 517.537 * r3 - 886.682 * x2 * a + 2154.95 * x * r3 - 295.398 * a2 - 873.289 * x * a2 + 485.231 * x2 * a2;
  let m = 0.931705 - 2.17168 * x + 4.78968 * a - 10.8761 * x * a + 1.24158 * x2 - 2.20575 * a2 + 6.2837 * x2 * a + 4.7335 * x * a2 - 2.68501 * x2 * a2;
  let e = 1.0 + 0.254455 * x + 19.0502 * a - 68.733 * x * a + 15.386 * x2 + 72.2423 * a2 + 83.4224 * x2 * a + 407.699 * x * a2 - 489.953 * x2 * a2;
  let E = clamp(n / d, 0.02, 1.0); let B = clamp(m / e, 0.0, 1.0); return vec2f(max(E - B, 0.0), B);
}
fn specAlbedo(f0: vec3f, ab: vec2f) -> vec3f { return (f0 * ab.x + f90(f0) * ab.y) * (1.0 + f0 * (1.0 / max(ab.x + ab.y, 0.05) - 1.0)); }
fn dominant(n: vec3f, r: vec3f, rough: f32) -> vec3f { let g = 1.0 - max(dot(n, r), 0.0); let r2 = rough * rough; let h = 1.0 - r2 * rough; return normalize(mix(n, r, h * sqrt(h) * (1.0 - 3.0 * r2 * (1.0 - rough) * g * g))); }
fn bounceAO(ao: f32, c: vec3f) -> vec3f { let a = 2.0404 * c - 0.3324; let b = -4.7951 * c + 0.6417; let d = 2.7552 * c + 0.6903; return max(vec3f(ao), ((ao * a + b) * ao + d) * ao); }
fn chalk(nv: f32, nl: f32, lv: f32, s: f32) -> f32 { let k = lv - nl * nv; let t = select(1.0, max(nl, nv), k > 0.0); let a = 1.0 / (1.0 + 0.287793 * s); return (a * (1.0 + s * k / max(t, 1e-3)) + 1.0 - a * (1.0 + 0.072488 * s)) * INV_PI; }
/// share of the sun that arrives: one filtered tap in the finest cascade that covers the point; bias in texels along n and towards the sun
fn sunAt(p: vec3f, n: vec3f, bias: vec2f) -> f32 {
  if (dot(n, F.sunDir) <= 0.0) { return 0.0; } if (F.shadowPar.y <= 0.0) { return 1.0; }
  for (var c = 0u; c < min(F.cascades, 4u); c++) {
    if (F.shadowBox[c].z < 0.5) { continue; } let q = (F.shadowMat[c] * vec4f(p + (n * bias.x + F.sunDir * bias.y) * F.shadowTexel[c], 1.0)).xyz; let a = abs(q.xy - 0.5);
    if (max(a.x, a.y) < 0.49 && q.z > 0.0 && q.z < 1.0) { return mix(1.0, textureSampleCompareLevel(shadow, cmp, q.xy, c, q.z), F.shadowPar.y); }
  }
  return 1.0;
}
// ---- light outside (uber_light.glsl.js). m = lamps(p): lamp map, a = how much of the sky is seen
fn lamps(p: vec3f) -> vec4f { return textureSampleLevel(lampMap, lin, p.xz * F.outXf.xy + F.outXf.zw, 0.0); }
/// radiance of the paving around p. yard: share of it in the sun, below 0: guessed
fn paving(m: vec4f, yard: f32) -> vec3f { return (F.irrUp * m.a + F.sunE * (max(F.sunDir.y, 0.0) * select(yard, mix(0.35, 0.85, m.a), yard < 0.0)) + F.outCol[0] * (m.r * F.lampB.x) + F.outCol[1] * (m.g * F.lampB.y) + F.outCol[2] * (m.b * F.lampA.z)) * vec3f(0.21, 0.2, 0.185) * INV_PI * mix(1.0, 0.45, F.wet); }
fn skyVis(p: vec3f, m: vec4f) -> f32 { return mix(m.a, 1.0, sat(max(p.y - 1.0, 0.0) * 0.02)); }
fn side(n: vec3f, k: vec2f, w: f32) -> f32 { let q = n.y + dot(n.xz, k); return (q + sqrt(q * q + w)) / (1.0 + sqrt(1.0 + w)) + 0.1 * (1.0 - n.y); }
/// lamps in the soffits of the balconies (balcony.glsl.js): rows of first lamp, step, how many, height
const BAL_ROW = array<vec4f, 5>(vec4f(16.1211, 0.96, 2.3163, 0.0), vec4f(31.502, 28.639, 0.0, 2.205), vec4f(25.322, 1.15, 2.7445, 0.0), vec4f(68.549, 4.096, -1.1276, 2.7751), vec4f(31.918, 25.851, 2.834, 0.0));
const BAL_NUM = array<vec2f, 5>(vec2f(4.0, 3.376), vec2f(5.0, 3.444), vec2f(16.0, 2.906), vec2f(8.0, 2.906), vec2f(9.0, 2.906));
fn balcony(at: vec3f, level: i32, n: vec3f) -> vec3f {
  var loc = at; var lv = level; if (loc.y < -0.05 && n.y < -0.5) { loc.y += 3.8; lv -= 1; } if (loc.y > 3.7 || loc.y < -0.05 || lv < 1 || lv > 10) { return vec3f(0.0); }
  let q = vec2f(loc.x, -loc.z); var s = vec2f(0.0, -1.0); var r = -1;
  if (q.x > 15.45 && q.x < 23.65 && q.y > -0.34 && q.y < 2.5) { r = 0; } else if (q.x > 30.2 && q.x < 32.7 && q.y > 27.2 && q.y < 39.1) { s = vec2f(1.0, 0.0); r = 1; }
  else if (lv == 1 && q.x > 23.4) { if (q.y < 3.4 && q.x < 68.0) { r = 2; } else if (abs(dot(q - vec2f(68.549, 4.096), vec2f(0.9265, 0.3765))) < 3.2) { s = vec2f(0.9265, 0.3765); r = 3; } else if (q.y > 23.4 && q.x < 58.0) { s = vec2f(0.0, 1.0); r = 4; } }
  if (r < 0) { return vec3f(0.0); } var rows = BAL_ROW; var nums = BAL_NUM; let w = rows[r]; let k = nums[r]; let m = vec3f(n.x, -n.z, n.y); let mid = floor(clamp(dot(q - w.xy, w.zw) / dot(w.zw, w.zw), 0.0, k.x - 1.0) + 0.5); let h = k.y - loc.y; var e = 0.0;
  let on = r > 1 || ((select(0x536u, 0x2dau, r == 0) >> u32(lv)) & 1u) == 1u;
  if (on && h > 0.02) { for (var i = -2; i <= 2; i++) { let j = mid + f32(i); if (j < 0.0 || j > k.x - 1.0) { continue; } var l = vec3f(w.xy + w.zw * j - q, h); let d = dot(l, l) + 0.004; l *= inverseSqrt(d); e += l.z * l.z * l.z * max(dot(m, l), 0.0) / d; } }
  return vec3f(1.473, 0.919, 0.405) * (0.471 * e + select(0.006, 0.022 + 0.03 * max(-m.z, 0.0), on) * (1.0 - smoothstep(0.2, 0.7, dot(m.xy, s))));
}
/// irradiance from sky and lamps outside
fn outside(p: vec3f, n: vec3f, m: vec4f, yard: f32) -> vec3f {
  var B = vec3f(0.0); if (F.lampA.z > 0.01 && p.y > F.level[1].x - 0.1) { let l = storey(p.y); B = balcony(vec3f(p.x, p.y - F.level[l].x, p.z), max(l, 1), n) * F.lampA.z; } // first, while there is little to keep
  let h = max(p.y - 1.0, 0.0); let low = 0.5 - 0.5 * n.y; let vis = skyVis(p, m); let b = 1.0 - vis; var E = max(skyIrr(n) - F.irrDown * low, vec3f(0.0)); var o = vec3f(max(0.45 + 0.55 * n.y, 0.25));
  if (n.y > 0.99) { E *= vis; } else { // on which side the building, the shop fronts and the lamps are: from the slope of their map
    let X = lamps(p + vec3f(2.5, 0.0, 0.0)) - m; let Z = lamps(p + vec3f(0.0, 0.0, 2.5)) - m; var a = -vec2f(X.a, Z.a); var s = vec2f(X.r, Z.r); a /= max(length(a), 1e-3); s *= 1.5 / max(length(s), 0.08 * m.r + 1e-5);
    var q = n.y * b + dot(a, n.xz) * sqrt(max(b * (1.0 - b), 0.0)) * (1.0 - sat(h * 0.02)); q = 0.5 * (q + sqrt(max(q * q + 0.64 * b * b * (1.0 - n.y * n.y), 0.0))); E = max(E - F.irrUp * q * 0.75, E * 0.1) * (vis / (1.0 - 0.75 * b));
    a *= 2.0 * smoothstep(0.01, 0.05, b); o = vec3f(side(n, s, 0.06), side(n, a, 1.4), side(n, a * 0.45, 0.28)); }
  E += B + paving(m, yard) * (PI * low);
  return E + F.outCol[0] * (m.r * F.lampB.x * exp(-h * 0.12) * o.r) + F.outCol[1] * (m.g * F.lampB.y * exp(-h * 0.3) * o.g) + F.outCol[2] * (m.b * F.lampA.z * exp(-h * 0.15) * o.b);
}
/// what a surface outside mirrors: sky, or lit paving below the horizon
fn mirrored(r: vec3f, rough: f32, m: vec4f, yard: f32) -> vec3f { let L = envRad(r, rough); if (r.y >= 0.25) { return L; } let w = rough * rough * 0.5; return mix(L, paving(m, yard), smoothstep(-0.02 - w, 0.02 + w, -r.y)); }
fn storey(y: f32) -> i32 { var l = 0; for (var i = 1; i < 11; i++) { if (y > F.level[i].x - 0.1) { l = i; } } return l; }
// ---- light inside
fn dimOf(row: u32, office: bool, level: i32) -> vec3f { let A = attr[2u * row]; let B = attr[2u * row + 1u]; let k = select(select(F.lampA.y, max(F.lampA.y, F.lampB.y), level == 0), select(F.lampA.x * unpack2x16float(A.y).y, F.lampB.y, level == 0), office); return vec3f((vec3u(B.w) >> vec3u(0u, 10u, 20u)) & vec3u(1023u)) * (k / 511.5); }
fn lampNow(c: i32) -> vec3f { if (c < 4) { return vec3f(F.lampA[c]); } let l = vec3f(F.lampB[c - 4]); if (c == 6) { return l * mix(vec3f(1.32, 0.93, 0.6), vec3f(1.0), sat(F.lampB.z * 1.34 - 0.34)); } return l; }
/// light volume of a floor at q, metres above the floor, for a surface that looks along n; day: share of the daylight that a thing in a furnished room gets
fn volume(q: vec3f, n: vec3f, level: i32, dim: vec3f, day: f32) -> vec3f {
  let z = F.volZ[level >> 1u]; let zz = select(z.xy, z.zw, (level & 1) == 1); let c = vec3f(q.xz * F.volXf.xy + F.volXf.zw, F.level[level].z + clamp((q.y - zz.x) * zz.y, 0.0, F.volH.z)); let m = vec4f(1.0, n);
  let k = vec3f(0.0, 0.0, F.volPart); let r = textureSampleLevel(vol, lin, c, 0.0); let g = textureSampleLevel(vol, lin, c + k, 0.0); let b = textureSampleLevel(vol, lin, c + 2.0 * k, 0.0); let a = textureSampleLevel(vol, lin, c + 3.0 * k, 0.0);
  return max(vec3f(dot(m, r), dot(m, g), dot(m, b)) * day + a.rgb * (dim * max(1.0 + select(a.a / max(lum(a.rgb), 1e-7), a.a, F.volShare > 0.5) * n.y, 0.15)), vec3f(0.0));
}
fn hasVolume(level: i32) -> i32 { if (F.level[level].z >= 0.0) { return level; } return 6; } // floors without one borrow the one of L06
fn lightmap(uv: vec2f, k: i32, dim: vec3f) -> vec3f {
  let l = i32(F.lmPar.y) + select(k, 0, F.lmPar.w < 0.0); var a = textureSampleLevel(lm, lin, uv, l, 0.0); var b = textureSampleLevel(lm, lin, uv, l + 1, 0.0); var c = textureSampleLevel(lm, lin, uv, l + 2, 0.0); var d = textureSampleLevel(lm, lin, uv, l + 3, 0.0);
  let tint = mix(F.lmTint[k >> 1u], F.lmTint[(k >> 1u) + 1], d.a); a *= a * F.lmScale[k]; b *= b * F.lmScale[k + 1]; c *= c * F.lmScale[k + 2]; d *= d * F.lmScale[k + 3]; let K = F.keys[0]; let K2 = F.keys[1];
  return tint * (F.low[0] * a.x + F.low[1] * a.y + F.low[2] * a.z + F.low[3] * a.w + F.zen * b.x + F.sunE * (dot(b.yzw, K.xyz) + dot(c, vec4f(K.w, K2.xyz)))) + d.rgb * dim;
}
/// behind a facade pane at p, n towards the eye: floor, ceiling or back wall of a room 6 m deep in the light that this floor has now. a 0: not known
fn behind(p: vec3f, n: vec3f, rd: vec3f) -> vec4f {
  let l = storey(p.y); let k = hasVolume(l); if (F.level[k].z < 0.0) { return vec4f(0.0); }
  let y = p.y - F.level[l].x; let H = select(2.96, 5.5, l == 0); if (y > H) { return vec4f(0.0, 0.0, 0.0, 1.0); } // the void above a ceiling
  var s = min(6.0 / max(-dot(rd, n), 0.05), 9.0); let t = select(y, H - y, rd.y > 0.0) / max(abs(rd.y), 1e-4); var a = 0.5; var m = n; if (t < s) { s = max(t, 0.3); m = vec3f(0.0, select(1.0, -1.0, rd.y > 0.0), 0.0); a = select(0.3, 0.75, rd.y > 0.0); }
  var q = p + rd * s; q.y = clamp(q.y - F.level[l].x, 0.05, H); return vec4f(volume(q + m * F.volH.w, m, k, vec3f(select(F.lampA.x, max(F.lampA.y, F.lampB.y), l == 0)), 1.0) * (a * select(0.42, 0.55, l == 0) * INV_PI), 1.0);
}
// ---- panes (glass_optics.glsl.js)
fn paneSky(d: vec3f, e: vec4f) -> vec3f { let y = max(d.y, 0.0); return e.rgb / mix(vec3f(1.0), mix(F.paneRim * exp(-F.paneGrad * y) + F.paneBand * exp(-20.0 * y), vec3f(1.0), e.a), smoothstep(${deg(3)}, ${deg(20)}, F.skySun.y)); }
/// what a ray finds that meets nothing: sky, the sharp band of the far view (far_pano.glsl.js). glass: as a pane mirrors it, with the disc of the sun (or moon) itself; anything else has its highlight already
fn miss(d: vec3f, glass: bool) -> vec3f {
  let e = textureSampleLevel(env, lin, d, 0.0); var c = e.rgb; if (d.y > 0.0 && e.a < 0.995) { c = mix(fullSky(d), e.rgb, e.a); } if (glass) { c = paneSky(d, vec4f(c, e.a)); }
  let v = (d.y / max(length(d.xz), 1e-5) - (${f(PANO.t0)})) * ${f(1 / (PANO.t1 - PANO.t0))}; var free = 1.0; if (v > 0.0 && v < 1.0) { let q = textureSampleLevel(skyline, rep, vec2f(atan2(d.z, d.x) * 0.1591549431 + 0.5, v), 0.0); free = 1.0 - q.a; c = c * free + q.rgb; }
  let x = length(d - F.sunDir); let w = max(F.angle * 1.3, 1e-4); if (glass && x < 0.00465 + w) { let s = F.sunE * ${f(1 / (Math.PI * .00465 ** 2))}; c += s * (min(1.0, 2e4 / max(lum(s), 1e-6)) * (1.0 - smoothstep(0.00465 - w, 0.00465 + w, x)) * free); } return c;
}
fn pane(p: vec3f, n: vec3f, rd: vec3f, kind: u32, seed: f32) -> vec3f {
  let clear = kind >= 2u; let c = clamp(-dot(rd, n), 0.02, 1.0); let r0 = select(select(${v(TYPES.facade.r0)}, ${v(TYPES.spandrel.r0)}, kind == 1u), ${v(TYPES.retail.r0)}, clear); let t0 = select(${v(TYPES.facade.t0)}, ${v(TYPES.retail.t0)}, clear);
  let g = sqrt(1.3104 + c * c); let a0 = (g - c) / (g + c); let b0 = (c * (g + c) - 1.0) / (c * (g - c) + 1.0); var s = max((0.5 * a0 * a0 * (1.0 + b0 * b0) - 0.04258) / 0.95742, 0.0); let j = select(0.6, 1.4, kind == 2u); s *= (1.0 + j) / (1.0 + j * s);
  let r = r0 + (1.0 - r0) * s; let t = (1.0 - r0) * (1.0 - s) * pow(t0 / (1.0 - r0), vec3f(inverseSqrt(1.0 - (1.0 - c * c) * 0.43283)));
  let m = reflect(rd, n); let q = vec3f(m.x, abs(m.y) + 0.01, m.z); var sky = paneSky(q, textureSampleLevel(env, lin, q, 0.0)); if (m.y < 0.0) { sky = mix(sky, F.irrUp * 0.065, smoothstep(0.0, 0.08, -m.y)); }
  let a = rd.xz - n.xz * dot(rd.xz, n.xz); let l = length(a); let fin = min(0.115 * l / max(-dot(rd, n), 0.05), 0.5); // the flanks of the bars beside it
  if (fin > 0.005) { let e = vec3f(-a.x, 0.0, -a.y) / l; sky = mix(sky, F.fin.a * sky + F.fin.rgb * INV_PI * (0.68 * skyIrr(e) + F.sunE * max(dot(e, F.sunDir), 0.0) * step(0.0, dot(n, F.sunDir))), fin / (1.0 - fin)); }
  let day = (skyIrr(n) + F.sunE * (0.7 * max(dot(n, F.sunDir), 0.0))) * t0; if (kind == 1u) { return r * sky + t * day * ${f(.047 / Math.PI)}; }
  let k = p.y * 0.26316 + 0.184; let up = fract(k); let h = fract(seed * 91.7 + floor(k) * 0.379); let w = fract(h * 7.31); let drop = select(select(0.0, (w - 0.74) * 1.5, w > 0.77), 1.0, w > 0.97); // storeys, blinds
  let some = 0.4 + 1.2 * fract(dot(floor(vec3f(p.xz * 0.147, k)), vec3f(0.618, 0.382, 0.754))); let lamp = select(F.lampA.x, F.lampB.y, kind == 2u) * some; let inner = behind(p, n, rd);
  var room = select(day * 0.035 + lamp * mix(0.009, 0.031, up * up) * vec3f(1.27, 0.80, 0.49), inner.rgb * some + select(day * 0.06, vec3f(0.0), clear), inner.a > 0.0); room = mix(room, day * 0.16 + lamp * 0.011 * vec3f(1.25, 0.79, 0.48), step(0.77 * (1.0 - drop), up) * step(0.001, drop));
  return r * sky + t * room;
}
`;

export const SURFACE = /* wgsl */`
/// mat: row of the material table, -1 ground · office: word of the vertex (bit 15 inside) · inst: cell of the instance, 0 none · seed: stable per quad, -1: uv is the place in the lightmap · lift: up to the round surface that the flat triangle stands for
struct Hit { t: f32, n: vec3f, tint: vec3f, ao: f32, uv: vec2f, mat: i32, office: u32, inst: u32, seed: f32, back: bool, lift: vec3f }
struct Corner { c: vec4f, n: vec3f }
fn corner(k: u32, g: vec3f) -> Corner {
  let b = (vec4u(k) >> vec4u(0u, 8u, 16u, 24u)) & vec4u(255u); if ((b.w >> 1u) != 126u) { return Corner(vec4f(b) / 255.0, g); } let e = vec2f(b.xy) / 127.0 - 1.0; let t = max(abs(e.x) + abs(e.y) - 1.0, 0.0);
  return Corner(vec4f(1.0, 1.0, 1.0, select(f32(b.z) / 255.0, 254.0 / 255.0, b.w == 252u)), normalize(vec3f(e.x + select(t, -t, e.x >= 0.0), 1.0 - abs(e.x) - abs(e.y), e.y + select(t, -t, e.y >= 0.0))));
}
fn turned(r: vec2f, v: vec3f) -> vec3f { return vec3f(r.x * v.x - r.y * v.z, length(r) * v.y, r.y * v.x + r.x * v.z); }
fn nibbles(v: vec4u) -> u32 { let k = v >> vec4u(28u); return k.x | (k.y << 4u) | (k.z << 8u) | (k.w << 12u); }
/// way and weights of a hit of which only the triangle is known: prim and word as trace.wgsl.js has written them (word: cell of the instance, for the ground its way; bit 31: left through a pane)
fn again(prim: u32, word: u32, ro: vec3f, rd: vec3f) -> Found {
  let w = word & 0x7fffffffu; if (prim == GROUND) { return Found(bitcast<f32>(w), GROUND, 0u, vec2f(0.0), 0.0); }
  var o = (ro - F.grid.xyz) * F.grid.w; var d = rd * F.grid.w; if (w != 0u) { let a = bitcast<vec4f>(cells[2u * w]); let y = bitcast<vec2f>(cells[2u * w + 1u].xy); o = vec3f(a.x * ro.x + a.y * ro.z + a.z, y.x * ro.y + y.y, a.x * ro.z - a.y * ro.x + a.w); d = vec3f(a.x * rd.x + a.y * rd.z, y.x * rd.y, a.x * rd.z - a.y * rd.x); }
  let c = prim & 0xfffffffeu; let two = (prim & 1u) != 0u; let A = cells[c]; let B = cells[c + 1u]; let r = local(o, d);
  let X = vec4f(A & vec4u(0xfffffu)) * 0.0625 - o.x; let Y = vec4f(B & vec4u(0xfffffu)) * 0.0625 - o.y; let Z = vec4f((A >> vec4u(20u)) | ((B >> vec4u(8u)) & vec4u(0xff000u))) * 0.0625 - o.z;
  let x = select(X.xyz, X.xzw, two); let y = select(Y.xyz, Y.xzw, two); let z = select(Z.xyz, Z.xzw, two); let u = x * r.u.x + y * r.u.y + z * r.u.z; let v = x * r.v.x + y * r.v.y + z * r.v.z; let t = x * r.w.x + y * r.w.y + z * r.w.z;
  let p = u.yzx * v.zxy - v.yzx * u.zxy; let s = p.x + p.y + p.z; let k = 1.0 / select(s, 1e-20, abs(s) < 1e-20); return Found(dot(p, t) * k, prim, w, clamp(p.yz * k, vec2f(0.0), vec2f(1.0)), 0.0);
}
fn surface(f: Found, ro: vec3f, rd: vec3f) -> Hit {
  if (f.prim == GROUND) { return Hit(f.t, vec3f(0.0, 1.0, 0.0), vec3f(1.0), 1.0, vec2f(0.0), -1, 0u, 0u, 0.0, false, vec3f(0.0)); }
  let c = f.prim & 0xfffffffeu; let A = cells[c]; let B = cells[c + 1u]; let C = attr[c]; let D = attr[c + 1u]; let two = (f.prim & 1u) != 0u; let meta_ = nibbles(B);
  let X = vec4f(A & vec4u(0xfffffu)); let Y = vec4f(B & vec4u(0xfffffu)); let Z = vec4f((A >> vec4u(20u)) | ((B >> vec4u(8u)) & vec4u(0xff000u)));
  let a = vec3f(X.x, Y.x, Z.x); let e = select(vec3f(X.y, Y.y, Z.y), vec3f(X.z, Y.z, Z.z), two) - a; let g2 = select(vec3f(X.z, Y.z, Z.z), vec3f(X.w, Y.w, Z.w), two) - a; var n = normalize(cross(e, g2)); var g = n;
  let k = select(C.xyz, C.xzw, two); let w = select(D.xyz, D.xzw, two); let q = vec3f(1.0 - f.wt.x - f.wt.y, f.wt); let c0 = corner(k.x, g); let c1 = corner(k.y, g); let c2 = corner(k.z, g);
  let tint = c0.c * q.x + c1.c * q.y + c2.c * q.z; n = c0.n * q.x + c1.n * q.y + c2.n * q.z; let v = e * q.y + g2 * q.z; var lift = (c0.n * (q.x * min(dot(v, c0.n), 0.0)) + c1.n * (q.y * min(dot(v - e, c1.n), 0.0)) + c2.n * (q.z * min(dot(v - g2, c2.n), 0.0))) * -0.0625;
  if (f.inst != 0u) { let r = bitcast<vec2f>(cells[2u * f.inst].xy); g = normalize(turned(r, g)); n = turned(r, n); lift = turned(r, lift) / dot(r, r); } else { lift /= F.grid.w; }
  let back = dot(g, rd) > 0.0; n = normalize(select(n, -n, (dot(n, rd) > 0.0) != back && dot(n, g) < 0.0)); if (back) { n = -n; g = -g; }
  let r = reflect(rd, n); let s = dot(r, g); if (s < 0.02) { n = normalize(r + g * (0.02 - s) - rd); } // at the rim of a round thing of few triangles: never away from the ray, and what it mirrors never inside of it
  let uv = vec2f(vec2u(w.x, w.x >> 14u) & vec2u(16383u)) * q.x + vec2f(vec2u(w.y, w.y >> 14u) & vec2u(16383u)) * q.y + vec2f(vec2u(w.z, w.z >> 14u) & vec2u(16383u)) * q.z; let mid = a + 0.5 * select(g2, e, two);
  return Hit(f.t, n, tint.rgb, tint.a, select(uv / 64.0 - 128.0, uv / 8192.0 - 0.5, (meta_ & 4096u) != 0u), i32((meta_ & 511u) | ((meta_ >> 15u) << 9u)), nibbles(D), f.inst, select(f32(pcg3(vec3u(mid)).x >> 8u) / 16777216.0, -1.0, (meta_ & 8192u) != 0u), back, lift);
}
/// radiance of the ground at q, averaged over the footprint a, b of the pixel (m)
fn groundLit(q: vec2f, a: vec2f, b: vec2f) -> vec3f {
  let u = q * F.groundNear.xy + F.groundNear.zw; let e = abs(u - 0.5); let far = smoothstep(0.45, 0.49, max(e.x, e.y)); var L = vec3f(0.0); if (far < 1.0) { L = textureSampleGrad(ground, wide, u, 1, a * F.groundNear.xy, b * F.groundNear.xy).rgb; }
  if (far > 0.0) { L = mix(L, textureSampleGrad(ground, wide, q * F.groundXf.xy + F.groundXf.zw, 0, a * F.groundXf.xy, b * F.groundXf.xy).rgb, far); } return L;
}
fn shadeGround(h: Hit, ro: vec3f, rd: vec3f) -> vec3f { // lit once from above (ground.js), as if it were paper; from this side it is darker against the sun and shines at low angles, the more so when it is wet
  let p = ro + rd * h.t; let V = -rd; let n = h.n; let nv = clamp(V.y, 0.02, 1.0); let up = max(F.sunDir.y, 0.0); let w = F.angle * (length(ro - F.cam) + h.t) + spread * h.t; let d = rd.xz / max(length(rd.xz), 1e-4); var L = groundLit(p.xz, vec2f(-d.y, d.x) * w, d * (w / max(-rd.y, 0.02)));
  let rough = mix(0.86, 0.35, F.wet); let r = rough * rough; let sun = up * sunAt(p, n, vec2f(1.6, 0.6)); let f0 = vec3f(0.04); let Fr = specAlbedo(f0, envTerms(nv, rough)); let H = normalize(V + F.sunDir);
  if (F.groundPar.w < 0.5) { L = vec3f(0.12, 0.12, 0.125) * INV_PI * (F.sunE * sun + outside(p, n, lamps(p), -1.0)); }
  return L * (1.0 - Fr) * mix(1.0, PI * chalk(nv, up, dot(V, F.sunDir), 0.7), sun / (sun + lum(F.irrUp) / max(lum(F.sunE), 1e-6) + 1e-6)) + Fr * 0.8 * envRad(dominant(n, reflect(rd, n), rough), rough)
    + F.sunE * (sun * ggx(max(dot(n, H), 0.0), r) * smith(nv, up, r)) * schlick(f0, max(dot(V, H), 0.0));
}
/// in this order because the M1 has few registers: first the light that arrives, for which there is a lot to look up, then what the surface makes of it
fn shade(h: Hit, ro: vec3f, rd: vec3f) -> vec3f {
  if (h.mat < 0) { return haze(shadeGround(h, ro, rd), rd, h.t); }
  let p = ro + rd * h.t; var n = h.n; let row = 2u * u32(h.mat); let fl = cells[row].w; let in_ = (h.office & 32768u) != 0u; let leaf = (fl & 8u) != 0u;
  if (h.back && in_ && h.t < 0.25 && (fl & 44u) == 0u) { return vec3f(0.0); } // the inner side of a solid: the ray has slipped through the gap behind a lining, no light gets there
  var level = 0; var office = h.office & 32767u; var jit = 0.5; if (h.inst != 0u) { let w = attr[2u * h.inst].zw; level = i32(w.x & 15u); jit = f32((w.x >> 8u) & 255u) / 255.0; if (office > 0u) { office = u32(i32(office) + bitcast<i32>(w.y)); } } // words of the instance: paint, level, random number, shift of the office numbers
  let q = vec3f(p.x, p.y - F.level[level].x, p.z); var open = 0.0; if (in_) { open = F.level[level].y; if (open > 0.5 && n.y < -0.5 && q.y > 2.2) { return skyHD(rd); } } // the ceiling is not there while one looks into the floor from above
  let width = F.angle * (length(ro - F.cam) + h.t) + spread * h.t; var some = 1.0;
  if ((fl & 4096u) != 0u) { // a plant: one leaf is light, the next one dark, and each is turned its own way. Where they are smaller than a pixel only their mean counts
    let size = leafSize(h.t); let k = 1.0 - smoothstep(0.5, 1.5, width / size); let u = vec3f(pcg3(vec3u(vec3i(floor(leafAt(p) / size)) + 65536)) >> vec3u(24u)) / 255.0; some = mix(1.0, (0.2 + 1.3 * sqrt(u.x)) * 0.9375, k); n = normalize(n + (vec3f(u.yz, fract(u.x * 7.3)) - 0.5) * (1.2 * k)); }
  var paint = vec3f(some); let ink = cells[row + 1u].w; if ((ink >> 16u) != 0u && (fl & 264u) == 0u) { // texture around the mean colour, in metres: by uv, large surfaces without one by position as they are drawn
    let scale = unpack2x16float(ink).x; let layer = (ink >> 16u) - 1u; let s = abs(n); let u = select(h.uv, select(select(q.xy, q.zy, s.x > s.z), q.xz, s.y > 0.6), h.seed < 0.0 || all(h.uv == vec2f(0.0))); let w = width * scale * f32(textureDimensions(albedo, 0).x) * inverseSqrt(clamp(-dot(n, rd), 0.02, 1.0));
    paint *= min(textureSampleLevel(albedo, rep, u * scale, layer, log2(max(w, 1.0))).rgb / max(textureSampleLevel(albedo, rep, vec2f(0.5), layer, 12.0).rgb, vec3f(0.002)), vec3f(4.0)); }
  var L = vec3f(0.0); if ((fl & 32u) != 0u) { L = pane(p, n, rd, (fl >> 9u) & 3u, h.seed); }
  else {
    // light: E irradiance, Lr radiance of the room around, s share of the sun
    var E: vec3f; var Lr = vec3f(0.0); var dim = vec3f(1.0); var baked = false; var m = vec4f(0.0); var yard = -1.0; var s = 0.0; if (max3(F.sunE) > 0.0) { s = sunAt(p + select(h.lift, F.sunDir * 0.06, leaf), select(n, F.sunDir, leaf), vec2f(select(1.6, 0.0, leaf), 0.6)); }
    if (in_) { // baked light contains the occlusion by large things already
      let of_ = select(F.offices + u32(level), office, office > 0u); dim = dimOf(of_, office > 0u, level);
      if (h.seed < 0.0 && h.uv.x < 0.9999 && F.lmPar.x > 0.5 && level == i32(F.lmPar.z)) { baked = true; E = lightmap(h.uv, select(0, 4, attr[2u * of_ + 1u].z > 0u), dim); }
      else { let k = hasVolume(level); baked = F.level[k].z >= 0.0; if (baked) { E = volume(q + n * F.volH.w, n, k, dim, select(1.0 - 0.18 * smoothstep(-0.6, -0.1, n.y), 1.0, h.seed < 0.0 || f32(level) != F.inside)); } else { E = unpack2x16float(attr[2u * of_].z).x * dim; } }
      Lr = E * (0.5 * INV_PI); if (open > 0.0) { E += (skyIrr(n) + F.sunE * (max(F.sunDir.y, 0.0) * 0.07)) * (open * mix(0.4, 1.0, smoothstep(0.0, 3.1, q.y))); }
    } else {
      m = lamps(p); if (F.sunDir.y > 0.0 && n.y < 0.97 && p.y < 6.0 && max3(F.sunE) > 0.0) { // does the paving in front of it lie in the sun? Beside its own shadow, two metres away
        var d = n.xz + vec2f(-n.z, n.x) * 0.7; d *= 2.0 / max(length(d), 0.1); yard = mix(0.85 * sunAt(vec3f(p.x + d.x, min(p.y, 1.0), p.z + d.y), vec3f(0.0, 1.0, 0.0), vec2f(1.6, 0.6)), mix(0.35, 0.85, m.a), smoothstep(2.0, 6.0, p.y)); }
      E = outside(p, n, m, yard);
    }
    // surface
    let A = cells[row].xyz; let a = unpack2x16float(A.y); let b = unpack2x16float(A.z); var alb = vec3f(unpack2x16float(A.x), a.x); let rough = max(a.y, MIN_ROUGH); var metal = b.x; if (h.inst != 0u && (fl & 256u) != 0u) { let I = attr[2u * h.inst].xy; let y = unpack2x16float(I.y); alb = vec3f(unpack2x16float(I.x), y.x); metal = y.y; }
    alb *= h.tint; if (leaf) { alb *= (vec3f(1.0) + (jit - 0.5) * vec3f(0.28, 0.16, 0.1)); } alb *= paint; let nv = clamp(-dot(n, rd), 0.02, 1.0);
    let R0 = reflect(rd, n); let coat = f32(fl >> 24u) / 255.0; { let R = dominant(n, R0, rough); let hz = sat(1.0 + dot(R, n)); 
      if (in_) { if (open > 0.0) { Lr = mix(Lr, envRad(R, rough), open * mix(0.4, 1.0, smoothstep(0.0, 3.1, q.y)) * smoothstep(-0.1, 0.4, R.y)); } } else if (rough < 0.7 || metal > 0.3) { Lr = mirrored(R, rough, m, yard); } else { Lr = envRad(R, rough) * mix(0.35, 1.0, skyVis(p, m)); }
      let micro = unpack2x16float(cells[row + 1u].z).x; // light that the relief of the material leaves over
      let ao = h.ao * micro; let f0 = mix(vec3f(f32((fl >> 16u) & 255u) * (0.08 / 255.0)), alb, metal); let Fr = specAlbedo(f0, envTerms(nv, rough)); let diff = alb * (1.0 - metal) * (1.0 - max3(Fr)); L = diff * E * bounceAO(select(ao, micro, baked), alb) * INV_PI + Fr * Lr * (clamp(pow(nv + ao, exp2(-16.0 * rough - 1.0)) - 1.0 + ao, 0.0, 1.0) * hz * hz);
      if (max3(F.sunE) > 0.0) {
        let nl = dot(n, F.sunDir); let lv = -dot(rd, F.sunDir); var sun = F.sunE * s; if (in_) { sun *= mix(F.glassT, vec3f(1.0), open * smoothstep(0.1, 0.4, F.sunDir.y)); }
        if (leaf) { L += pow(max(alb, vec3f(0.001)), vec3f(0.72)) * vec3f(1.05, 1.1, 0.55) * (b.y * INV_PI) * (sun * (sat(-nl * 0.75 + 0.25) + 0.9 * pow(max(-lv, 0.0), 6.0)) + select(skyIrr(-n) * (ao * 0.7), vec3f(0.0), in_)); }
        if (nl > 0.0 && s > 0.0) { let H = normalize(F.sunDir - rd); let r = max(rough * rough, 0.09); sun *= nl * sat(nl + 2.0 * micro * micro - 1.0); L += sun * diff * chalk(nv, nl, lv, select(smoothstep(0.55, 0.95, rough) * 0.8, 0.0, metal > 0.5)) + sun * (ggx(max(dot(n, H), 0.0), r) * smith(nv, nl, r)) * schlick(f0, max(-dot(rd, H), 0.0)); } } }
    if (coat > 0.01) { let k = coat * (0.04 + 0.96 * p5(1.0 - nv)); if (!in_) { Lr = mirrored(R0, 0.06, m, yard); } L = L * (1.0 - k) + k * Lr; }
  }
  let e = unpack2x16float(cells[row + 1u].y); if (e.y >= 0.0) { // light that it sends out itself, as in uber_light.glsl.js
    let B = cells[row + 1u].xz; let c = i32(e.y + 0.5); let g = vec3f(unpack2x16float(B.x), e.x); let nv = clamp(-dot(n, rd), 0.02, 1.0); var k = lampNow(c); var beam = unpack2x16float(B.y).y; if (beam > 0.0) { beam = max(beam, 1.0); } // wider than even: a ball, not a ring of light
    if (c == 0 && in_) { let of_ = 2u * select(F.offices + u32(level), office, office > 0u); let d = unpack2x16float(attr[of_].y).y; k *= vec3f((vec3u(attr[of_ + 1u].w) >> vec3u(0u, 10u, 20u)) & vec3u(1023u)) * (select(d, step(max3(g) + 1e3 * beam, 8.0), d > 0.0 && d < 0.2) / 511.5); }
    if (c < 2 || c == 5) { let o = 0.51 + 0.85 * nv * sqrt(nv); k *= select(o, 0.47 * (beam + 1.0) * pow(nv, beam - 1.0) + 0.06 * o, beam > 0.0); } // opal glass gets darker towards the rim, a lamp with a beam dazzles only inside of it
    L += g * k; }
  return haze(L, rd, h.t);
}
/// what the glass lets through when the ray has left the building through a pane, by the height it started at: shop windows below, the facade above
fn paneTint(shop: bool) -> vec3f { return select(${v(TYPES.facade.t0)}, ${v(TYPES.retail.t0)}, shop); }
fn shopAt(y: f32) -> bool { return y < 6.9; }
`;
