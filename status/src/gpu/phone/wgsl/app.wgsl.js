// The surface of the real-time renderer (src/render/glsl/uber_surface.glsl.js, uber_wear.glsl.js), line by line: shuffled tiles and boards, relief, grain, wear, rain, paint.
// With it the traced picture shows the same floors, walls and things as the picture it takes over from. Not here: rounded edges and dirt in corners, which the other one finds in neighbouring pixels.
// Rows: the material table of the app (eight vec4 each, src/render/README.md), its third column says where the thing stands (rt/photo_scene.js).
export const app = /* wgsl */ `
const A_STOCH = 1u; const A_TRI = 2u; const A_TWO = 4u; const A_WET = 16u; const A_DETAIL = 64u; const A_GRAIN = 128u; const A_FLAT = 256u; const A_PORES = 512u; const A_SEAMS = 1024u;
const INDOORS = 1u; const STOREY = 2u; const PIECE = 4u; const MOVES = 8u; // third column: behind the façade, belongs to a storey, furniture and the like, moves
fn mt(mat: u32, k: u32) -> vec4f { return tf(S.at_app + 8u * mat + k); }
fn mod2(x: f32) -> f32 { return x - 2.0 * floor(x * 0.5); }
fn hash33(p: vec3f) -> vec3f {
  var v = bitcast<vec3u>(p) * 1664525u + 1013904223u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> vec3u(16u); v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return vec3f(v) * 2.3283064e-10;
}
/// height above the floor of the storey this point is in
fn above_floor(y: f32) -> f32 { var b = S.level_y[0].x; for (var i = 1u; i < 12u; i++) { let l = S.level_y[i >> 2u][i & 3u]; if (l <= y + 0.03) { b = max(b, l); } } return y - b; }

/// Panels of a facade: the real-time renderer draws their joints wider the farther they are, a third of a pixel, and gives every panel its own tone by a hair (seams). So does this, or the lines would fade when the view comes to rest.
/// y: height above the floor of that storey, v: towards the viewer, width: footprint of the ray
fn seams(p: vec3f, y: f32, level: i32, ng: vec3f, v: vec3f, width: f32) -> f32 {
  for (var i = 0u; i < 6u; i += 3u) {
    let a = S.seam[i]; let b = S.seam[i + 1u]; let w = S.seam[i + 2u]; if (a.w <= 0.0 || abs(dot(p.xz, w.xy) + w.z) > 0.008 || dot(ng.xz, w.xy) < 0.95) { continue; }
    let s = (dot(p.xz, a.xy) + a.z) / a.w; var row: f32; var dy: f32; // row: number of the panel from the ground up
    if (level < 1) { row = floor(y / b.w); dy = abs(fract(y / b.w + 0.5) - 0.5) * b.w; } else if (level > 10) { row = 40.0 + step(b.z, y); dy = abs(y - b.z); }
    else { row = f32(level * 2) + step(b.y, y) - step(y, b.x); dy = min(min(abs(y - b.x), abs(y - b.y)), abs(y - b.x - 3.8)); }
    // how long the footprint is along the wall and upwards; line: is this point in the joint? The paths of a pixel average it
    let hl = max(length(v.xz), 0.05); let c = clamp(dot(ng.xz, v.xz) / hl, 0.03, 1.0); let f = vec2f(1.0 / c, (1.0 + abs(v.y) * sqrt(1.0 - c * c) / c) / hl) * width;
    let line = smoothstep(vec2f(0.008), vec2f(0.025), f) * (vec2f(1.0) - step(clamp(f * 0.36, vec2f(0.006), vec2f(0.024)) * 0.5, vec2f(abs(fract(s + 0.5) - 0.5) * a.w, dy)));
    return mix(0.15, 1.0, (1.0 - line.x) * (1.0 - line.y)) * (0.987 + 0.026 * hash22(vec2f(floor(s) + 64.0, row + f32(i) * 50.0)).x);
  }
  return 1.0;
}
/// every tile, slab or board of the world picks another one of the picture, half of them turned round (unitUv)
struct Unit { uv: vec2f, turn: f32, h: vec4f, f: vec2f }
fn unit_uv(at: vec2f, code: u32) -> Unit {
  let mode = code >> 12u; let N = vec2f(f32(code & 63u), f32((code >> 6u) & 63u)); let uv = select(at, at.yx, mode == 4u);
  var q = uv * N; let j = floor(q.y); let odd = select(0.0, 1.0, mode == 5u); let bond = select(0.0, 0.5, mode == 1u || mode >= 4u); q.x += bond * mod2(j + odd);
  let id = vec2f(floor(q.x), select(j, 0.0, mode == 2u)); let h = vec4f(hash33(vec3f(id, 3.7)), hash22(id + 17.3).x); let turn = select(1.0, -1.0, h.x < 0.5); var f = fract(q) - 0.5;
  var s = floor(h.yz * N); let par = mod2(id.x + id.y); if (N.x > 1.0) { s.x = floor(h.y * N.x * 0.5) * 2.0 + par; } else { s.y = floor(h.z * N.y * 0.5) * 2.0 + par; }
  if (mode == 2u) { f.y = 0.0; return Unit(vec2f((s.x + 0.5 + f.x * turn) / N.x, uv.y * turn + h.z * 7.0), turn, h, f); }
  if (mode == 3u) { s.y = mod2(id.x + id.y + s.x); }
  let r = (s + 0.5 + f * turn - vec2f(bond * mod2(s.y + odd), 0.0)) / N; return Unit(select(r, r.yx, mode == 4u), turn, h, f);
}
fn relief_at(m: Row, uv: vec2f, width: f32) -> f32 { return 1.0 - tex_r(m.arh, vec2f(uv.x, -uv.y), width).z; }
/// shift in uv that a deep relief asks for, and how deep the point lies (z, 0 top .. 1 bottom)
fn parallax(m: Row, uv: vec2f, width: f32, v: vec3f, depth: f32) -> vec3f {
  let n = floor(mix(20.0, 9.0, clamp(v.z, 0.0, 1.0))); let st = -v.xy / max(v.z, 0.15) * depth / n; var z = 0.0; var h = relief_at(m, uv, width); var hp = h; var o = vec2f(0.0);
  for (var i = 0; i < 20; i++) { if (z >= h) { break; } o += st; z += 1.0 / n; hp = h; h = relief_at(m, uv + o, width); }
  if (z <= 0.0) { return vec3f(0.0); } let a = h - z; let b = hp - z + 1.0 / n; let t = clamp(a / min(a - b, -1e-4), 0.0, 1.0); return vec3f(o - st * t, z - t / n);
}
fn multi_bounce(ao: f32, c: vec3f) -> vec3f { let a = 2.0404 * c - 0.3324; let b = -4.7951 * c + 0.6417; let d = 2.7552 * c + 0.6903; return clamp(max(vec3f(ao), ((ao * a + b) * ao + d) * ao), vec3f(0.0), vec3f(1.0)); }

/// a building in use: uneven polish, wipe marks and hands on gloss, scuffs above the floor, run-off outside (wear). h: height above the floor, k: strength, polish: how far the material is glossy enough to show wipe marks
fn app_wear(m: ptr<function, Look>, s: Surf, ng: vec3f, loc: vec3f, h: f32, in_: f32, piece: bool, mac: vec4f, mac2: vec4f, width: f32, k: f32, polish: f32) {
  let up = smoothstep(0.5, 0.85, ng.y); let side = 1.0 - smoothstep(0.25, 0.6, abs(ng.y)); let ground = up > 0.5 && (in_ < 0.5 || h < 0.02); let dull = 1.0 - (*m).metal; var c = (*m).base; var rough = (*m).rough;
  if (S.smudge != 0u && polish > 0.0) {
    let z = select(1.0, 0.37, ground); let uv = mat2x2f(0.8829, 0.4695, -0.4695, 0.8829) * s.uv * z; let g = min(tex_r(S.smudge, vec2f(uv.x, -uv.y), width * s.density * z * select(1.0, 3.0, ground)).y * 2.0, 1.2);
    let a = k * polish * (1.0 - mix(1.0, 0.7, in_) * smoothstep(2.0, 2.6, h)) * select(mix(0.35, 0.8, smoothstep(0.6, 0.9, h) * (1.0 - smoothstep(1.4, 1.9, h))), mix(0.15, 0.3, in_), ground) * (1.0 - 0.75 * (*m).metal);
    rough *= mix(1.0, g, a); (*m).coat_rough = min((*m).coat_rough * mix(1.0, g * g, a), 1.0); c += (g - 1.0) * 0.012 * a * dull * (1.0 - smoothstep(0.02, 0.12, max3(c)));
  }
  rough *= 1.0 + ((mac.x - 0.5) * 0.26 + (mac2.x - 0.5) * 0.2) * k * (0.35 + 0.65 * up);
  if (!piece && side > 0.0) { // along the wall
    let e = vec2f(-ng.z, ng.x) + 1e-5; let l = dot(loc.xz, e / length(e)); var dirt = 0.0;
    if (in_ > 0.5) { dirt = side * 0.11 * (1.0 - smoothstep(0.01, 0.17, h)) * smoothstep(0.35, 0.8, map_at(STAINS, vec2f(l * 0.55, h * 9.0), width * 6.0).y); }
    else { // splashing rain, stripes of running water
      if (h < 0.52) { let low = map_at(STAINS, vec2f(l * 1.3, h * 1.3 + 0.4), width * 1.3).y; let mid = map_at(STAINS, vec2f(l * 4.7 + 0.3, h * 4.7), width * 4.7).y; let fall = 1.0 - smoothstep(0.0, 1.0, h / (0.22 + 0.3 * low)); dirt = side * 0.3 * fall * fall * (0.45 + 0.75 * mid * mid); }
      c *= 1.0 - 0.1 * k * side * smoothstep(0.45, 0.95, map_at(STAINS, vec2f(l * 0.9, h * 0.05 + 0.3), width * 0.9).y) * dull * (1.0 - 0.75 * polish);
    }
    dirt = min(dirt * k, 0.7);
    c = mix(c, mix(c * 0.35 + vec3f(0.0825, 0.0704, 0.05775), c * 0.6 + vec3f(0.04, 0.0368, 0.0328), in_), dirt); rough = mix(rough, 0.92, dirt * 0.8);
  }
  (*m).base = max(c, vec3f(0.0)); (*m).rough = rough;
}

/// ng = smooth normal on the viewer's side, v = towards the viewer, width = footprint of the ray in metres
fn app_look(s: Surf, m: Row, ng: vec3f, v: vec3f, width: f32) -> Shaded {
  let m0 = mt(s.mat, 0u); let m1 = mt(s.mat, 1u); let m2 = mt(s.mat, 2u); let m3 = mt(s.mat, 3u); let m4 = mt(s.mat, 4u); let m6 = mt(s.mat, 6u); let m7 = mt(s.mat, 7u); let fl = u32(m4.y + 0.5); let kind = u32(m2.x + 0.5);
  let in_ = f32(kind & INDOORS); let piece = (kind & PIECE) != 0u; let dist = width / max(S.cone, 1e-9); let a = abs(ng); let nov = clamp(dot(ng, v), 1e-3, 1.0);
  let tri = (fl & A_TRI) != 0u; let wet = (fl & A_WET) != 0u; let grain = (fl & A_GRAIN) != 0u; let pores = (fl & A_PORES) != 0u; let even = (fl & A_FLAT) != 0u; let atlas = m.tile <= 0.0; let seed = select(f32((s.variant >> 4u) ^ 8u), f32(s.variant) / 17.0, atlas) / 15.0; let any_ = (m.albedo | m.normals | m.arh) != 0u;
  var q = look_of(vec3f(1.0), m0.w, m1.x, m4.x, m1.y, max(m1.z, 0.03), m1.w, 0.0); q.aniso = m6.w; var tint = m0.xyz * s.tint; var trans = m4.w; var ao = 1.0; var micro = 1.0; var cavity = 1.0; var height = 0.5; var laid = false; var N = ng; var nc = ng; var dh = vec2f(0.0);
  var loc = s.p; if ((kind & STOREY) != 0u) { loc.y = above_floor(s.p.y); }
  // directions of increasing u and v
  let t0 = cross(s.dpdv, ng); let b0 = cross(ng, s.dpdu); let turned = select(1.0, -1.0, dot(s.dpdu, t0) < 0.0); let fr = frame(ng); let T = unit(t0 * turned, fr.t); let B = unit(b0 * turned, fr.b);
  // large soft stains
  let mp = select(select(vec2f(select(loc.x, loc.z, a.x > a.z), loc.y), loc.xz, a.y > 0.6), s.uv, (kind & MOVES) != 0u); let mac = map_at(STAINS, mp * 0.0431, width * 0.0431); let mac2 = map_at(STAINS, mp.yx * 0.173 + 0.37, width * 0.173); let broad = (mac.x * 0.65 + mac2.y * 0.35) * 2.0 - 1.0;
  if (atlas) {
    let w = width * s.density; if (m.albedo != 0u) { q.base = leaf(m.albedo, s.uv, w).rgb; } else { q.base = mt(s.mat, 5u).rgb; }
    if (m.normals != 0u) { let n = leaf(m.normals, s.uv, w).xyz * 2.0 - 1.0; dh = n.xy / max(n.z, 0.12) * m3.z; }
    if (m.arh != 0u) { let e = leaf(m.arh, s.uv, w).xyz; ao = e.x; q.rough *= mix(1.0, 2.0 * e.y, m3.w); trans *= e.z; } height = 1.0;
    if (m4.z > -1.5) { let j = seed - 0.5; q.base *= vec3f(1.0 + j * 0.28, 1.0 + j * 0.16, 1.0 + j * 0.1) * (1.0 + (fract(seed * 7.13) - 0.5) * 0.22); }
  } else if (any_) {
    let k = m3.y; let uv0 = s.uv * k; let foot = width * s.density * k; let code = u32(m7.y + 0.5); let units = code & 32767u; var uv = uv0; var u = Unit(uv0, 1.0, vec4f(0.5), vec2f(0.0)); if (units > 0u) { laid = true; u = unit_uv(uv0, units); uv = u.uv; }
    var t: Texel; let shift = m6.z / max(width, 1e-6);
    if (shift > 1.5 && m.arh != 0u) { let f = smoothstep(1.5, 4.0, shift); let o = parallax(m, uv, foot, vec3f(dot(v, T) * u.turn, dot(v, B) * u.turn, dot(v, ng)), m6.z * k * f); uv += o.xy; t = texel(m, uv, foot); cavity = 1.0 - o.z * 0.75 * f; }
    else if (tri) {
      var w = a * a * a; w = w * w; w /= w.x + w.y + w.z; let P = loc * k; var g = vec3f(0.0); var sum = 0.0; t = Texel(vec3f(0.0), vec2f(0.0), vec3f(0.0));
      for (var i = 0u; i < 3u; i++) {
        let wi = w[i]; if (wi < 0.01) { continue; } let e = texel(m, select(select(P.xy, P.xz, i == 1u), P.zy, i == 0u), width * k); t.color += e.color * wi; t.arh += e.arh * wi; sum += wi;
        g += wi * select(select(vec3f(e.slope, 0.0), vec3f(e.slope.x, 0.0, e.slope.y), i == 1u), vec3f(0.0, e.slope.y, e.slope.x), i == 0u);
      }
      t.color /= sum; t.arh /= sum; g /= sum; N = normalize(ng + (g - ng * dot(g, ng)) * m3.z);
    }
    else if ((fl & A_STOCH) != 0u) { t = texels(m, uv, foot, select(1.0, 0.0, grain)); if (m0.w < 0.45 && !wet && q.metal < 0.5) { t.arh.y = mix(t.arh.y, m.mean_rough, 0.5); } }
    else {
      t = texel(m, uv, foot); let st = vec2f(uv.x, -uv.y);
      if ((fl & A_TWO) != 0u && mt(s.mat, 5u).w > 0.0) { t.color *= mix(1.43, 1.0, smoothstep(2.5, 4.5, 0.05 / max(foot, 1e-6))); } // mesh cloth: its holes are cut out, so from afar too only the colour of the yarn counts
      if ((grain || (m0.w < 0.45 && !wet)) && q.metal < 0.5 && m.arh != 0u) { t.arh.y += (m.mean_rough - tex_r(m.arh, st, 1.0 / 32.0).y) * 0.7; } // evenly glossy: the pores stay, the clouds go
      if (q.aniso > 0.05) { // brushed metal: the lobe holds the scratches
        let keep = min(sqrt(0.00004 / max(width, 1e-6)), 0.7) * (1.0 - smoothstep(0.0002, 0.0006, width)); let w = max(foot, 1.0 / 128.0);
        if (m.normals != 0u) { let n = tex_n(m.normals, st, w).xyz * 2.0 - 1.0; t.slope = (t.slope - n.xy / max(n.z, 0.12)) * 0.6 * keep; }
        if (m.arh != 0u) { t.arh.y = m.mean_rough + (t.arh.y + (m.mean_rough - tex_r(m.arh, st, w).y) * 0.8 - m.mean_rough) * keep; } t.arh.x = mix(1.0, t.arh.x, keep);
        let belt = map_at(STAINS, s.uv * vec2f(3.1, 0.07) + 0.21, width * s.density * 0.47).x * 0.6 + map_at(STAINS, s.uv * vec2f(17.0, 0.13) + vec2f(0.21, 0.6), width * s.density * 1.49).y * 0.4; t.color *= 1.0 + (belt - 0.5) * 0.22; // the belt that ground it left bands along the scratches
      }
      if (m6.x > 0.0 && units == 0u && m.albedo != 0u) { let e = select(uv0.yx, uv0, grain || even) * 0.1713 + 0.29; t.color *= mix(1.0, clamp(lum(tex_a(m.albedo, vec2f(e.x, -e.y), max(foot * 0.1713, 1.0 / 64.0)).rgb) / max(m.mean_lum, 0.01), 0.6, 1.5), m6.x * 1.6); }
    }
    if ((fl & A_DETAIL) != 0u && units == 0u && dist < 3.5) { // the set again at 6.3 times the scale: micro relief for close-ups
      let R = select(vec2f(0.9553, 0.2955), vec2f(1.0, 0.0), grain || even); let S2 = vec2f(6.31, select(6.31, 1.71, pores)); let f = 1.0 - smoothstep(1.05, 3.5, dist); let p = vec2f(R.x * uv.x - R.y * uv.y, R.y * uv.x + R.x * uv.y) * S2; let st = vec2f(p.x, -p.y); let w = foot * sqrt(S2.x * S2.y);
      if (m.normals != 0u) { let n = tex_n(m.normals, st, w).xyz * 2.0 - 1.0; let e = n.xy / max(n.z, 0.12); t.slope += vec2f(R.x * e.x + R.y * e.y, R.x * e.y - R.y * e.x) * 0.45 * f; }
      if (even) { if (m.albedo != 0u) { let g = mix(1.0, clamp(lum(tex_a(m.albedo, st, w).rgb) / max(m.mean_lum, 0.01), 0.35, 1.4), 0.6 * f); t.color *= g; t.arh.y += max(1.0 - g, 0.0) * 0.35; } }
      else if (m.arh != 0u) { let g = tex_r(m.arh, st, w).z - 0.5; t.color *= 1.0 + g * 0.22 * f; t.arh.y += g * 0.1 * f; }
    }
    if (even) { let filled = units > 0u && !grain; let d = t.arh.y - 0.5; t.arh.x = 1.0 - clamp((d - 0.04) * 1.7, 0.0, select(0.75, 0.1, filled)); t.arh.z = clamp(0.5 - d * select(1.0, 0.2, filled), 0.0, 1.0); }
    if (code > 32767u && dist < 6.0 && S.wear > 0.0) { // finer than a texel: mineral grain, pores along the fibre of wood, tufts of cloth
      let R = select(vec2f(0.9063, 0.4226), vec2f(1.0, 0.0), pores); let S2 = select(vec2f(2.0833, 3.125) * select(1.0, 2.6, q.sheen > 0.0), vec2f(7.8, 0.67), pores); let f = f32(code >> 15u) / 255.0;
      var g = map_at(GRIT, vec2f(R.x * s.uv.x - R.y * s.uv.y, R.y * s.uv.x + R.x * s.uv.y) * S2, width * s.density * sqrt(S2.x * S2.y / 1.5)) * 2.0 - 1.0; if (pores) { g.x *= select(0.4, 1.2, g.x < 0.0); g.z *= 0.06; } let deep = smoothstep(0.25, 0.7, m0.w);
      t.color *= 1.0 + g.x * f; t.slope += vec2f(R.x * g.y + R.y * g.z, R.x * g.z - R.y * g.y) * (f * select(0.45, 0.16, pores) * deep * u.turn / max(m3.z, 0.1)); t.arh.y += g.w * f * 0.3 * deep; t.arh.x *= 1.0 - max(g.w - 0.6, 0.0) * f * deep;
    }
    q.base = t.color; dh = t.slope * (m3.z * u.turn);
    if (units > 0u) { // every tile has its own tone and gloss, sits a little askew and is slightly bowed
      let mode = units >> 12u; var f = 1.0 - smoothstep(0.2, 0.7, foot * f32(max(units & 63u, (units >> 6u) & 63u))); if (mode == 2u) { f *= 0.6; } q.base *= 1.0 + (u.h.w - 0.5) * 0.07 * f; q.rough *= 1.0 + (u.h.z - 0.5) * 0.12 * f;
      if (mode == 3u) { let p = floor(uv0 * 2.0); q.base *= 1.0 + 0.05 * f * u.turn * dot(select(B, T, mod2(p.x + p.y) < 0.5), v); }
      else if (mode != 2u) { let tilt = ((u.h.xw - 0.5) * 0.006 + u.f * 0.004) * f; dh += tilt; nc = normalize(ng + T * tilt.x + B * tilt.y); }
    }
    micro = mix(1.0, clamp(t.arh.x, 0.0, 1.0), 0.9); ao = micro; height = t.arh.z; q.rough *= mix(1.0, 2.0 * t.arh.y, m3.w); cavity *= mix(1.0, clamp(0.62 + t.arh.z * 0.76, 0.0, 1.0), m6.x);
  } else { q.rough *= 1.0 + broad * 0.1; if (m3.x > -0.5) { tint = mt(s.mat, 5u).rgb * s.tint; } } // pictures that did not find room: mean colour
  if (piece && !atlas) {
    if (u32(max(m4.z, 0.0)) == 7u) { // car paint, flakes glitter close by
      var paint = PAINT; let c = paint[s.variant & 7u]; tint = c.rgb; q.metal = c.w; if (dist < 12.0) { let f = hash22(floor(s.uv * 900.0)).x; dh += (vec2f(f, fract(f * 57.3)) - 0.5) * 0.22 * q.metal * (1.0 - smoothstep(3.0, 12.0, dist)); }
    } else { if (m4.z > 7.5) { tint = mt(u32(m4.z) - 8u, s.variant & 7u).rgb * s.tint; } q.base *= 1.0 + (seed - 0.5) * 0.07; }
  }
  if ((fl & A_SEAMS) != 0u) { var level = 0; for (var i = 1; i < 12; i++) { if (S.level_y[i >> 2u][i & 3] <= s.p.y + 0.03) { level = i; } } q.base *= seams(loc, loc.y, level, ng, v, width); }
  q.base *= tint * (1.0 + broad * 0.16 * m6.x); q.rough *= 1.0 + (mac2.x - 0.5) * 0.5 * m6.y; if (!tri) { N = normalize(ng + T * dh.x + B * dh.y); }
  if (!atlas) {
    let wk = m7.z * S.wear; let foot = width / max(nov, 0.15); let gloss = min(m0.w, select(1.0, m1.z, q.coat > 0.02)); let soft = 1.0 - smoothstep(0.44, 0.58, select(gloss, min(q.rough, select(1.0, m1.z, q.coat > 0.02)), wet && S.wet > 0.01));
    if (!piece && wk * soft > 0.0 && foot < 0.3) { // nothing poured, ground or rolled is a plane: mirror images waver by tenths of a degree
      let g = (map_at(WAVES, mp * vec2f(0.2, 0.3), foot * 0.2).xy - 0.5) * (select(select(0.02, 0.03, a.y > 0.6), 0.012, laid) * (wk * soft)); let w = select(select(vec3f(g, 0.0), vec3f(0.0, g.y, g.x), a.x > a.z), vec3f(g.x, 0.0, g.y), a.y > 0.6); N = normalize(N - w); nc = normalize(nc - w);
    }
    if (wk > 0.0 && width < 0.1) { app_wear(&q, s, ng, loc, max(select(s.p.y, loc.y, in_ > 0.5), 0.0), in_, piece, mac, mac2, width, wk, 1.0 - smoothstep(0.52, 0.68, gloss)); }
  }
  if (wet && S.wet > 0.0) { // rain: a film everywhere, puddles in the low spots of flat ground
    let hold = m7.x; let level = smoothstep(0.75, 0.97, ng.y); let low = 0.5 - height; let field = map_at(STAINS, mp * vec2f(0.047, 0.061) + 0.11, width * 0.054).z * 0.62 + map_at(STAINS, mp * 0.21, width * 0.21).z * 0.2 + mac2.y * 0.18; let lvl = mix(1.15, 0.68, S.wet) + (1.0 - hold) * 0.2;
    let pud = smoothstep(lvl - 0.08, lvl + 0.07, field + low * 0.4) * level; let damp = S.wet * mix(0.55, 1.0, level) * mix(0.8, 1.0, mac.y) * mix(0.6, 1.0, hold); let por = clamp((q.rough - 0.35) * 1.7, 0.0, 1.0);
    q.base *= mix(vec3f(1.0), mix(vec3f(0.8), vec3f(0.3, 0.31, 0.32), por), damp); q.coat = max(q.coat, mix(damp * 0.7, 1.0, pud)); q.ior = 1.35; q.coat_rough = mix(mix(0.3, 0.42, clamp(height + mac2.x * 0.3, 0.0, 1.0)), 0.035, smoothstep(0.0, 0.85, pud));
    nc = normalize(mix(N, ng + vec3f(mac.w - 0.5, 0.0, mac2.x - 0.5) * 0.003, mix(0.45, 1.0, pud))); N = normalize(mix(N, ng, pud * 0.8)); q.rough = mix(q.rough, q.rough * 0.75, damp); ao = mix(ao, 1.0, pud * 0.7); cavity = mix(cavity, 1.0, pud);
  }
  q.rough = clamp(q.rough, MIN_ROUGH, 1.0); q.base = min(q.base, vec3f(1.0)); q.tan = T; q.nc = nc; if (dot(nc, v) < 0.02) { q.nc = unit(nc + v * (0.02 - dot(nc, v)), ng); }
  // light that comes through leaves and cloth; what is reflected stays the colour of the picture
  if (trans > 0.0) { let c = max(q.base, vec3f(0.001)); q.glow = trans * select(c * sqrt(c), select(pow(c, vec3f(0.72)) * vec3f(1.05, 1.1, 0.55), c * vec3f(1.0, 0.45, 0.3), m4.z < -1.5), atlas); let over = max3(q.base + q.glow) / 0.95; if (over > 1.0) { q.base /= over; q.glow /= over; } }
  // light that the relief keeps to itself
  let c = mix(1.0, cavity, 0.8); q.micro = clamp(micro, 0.0, 1.0); q.dim = multi_bounce(clamp(ao, 0.0, 1.0), min(q.base, vec3f(mix(0.6, 0.3, smoothstep(0.3, 0.5, q.sheen))))) * c; q.dim_c = c; q.dim_s = c * clamp(pow(nov + micro, exp2(-16.0 * q.rough - 1.0)) - 1.0 + micro, 0.0, 1.0); return Shaded(q, N);
}

/// A surface the eye does not see in detail: means of its pictures, no relief (Material::avg of rt-core, which the baked light is computed with as well). n: normal on the viewer's side
fn mean_look(s: Surf, m: Row, n: vec3f) -> Look {
  var q = look_of(m.avg * s.tint, clamp(m.rough * mix(1.0, 2.0 * m.mean_rough, m.rough_tex), MIN_ROUGH, 1.0), m.metal, m.spec, m.coat, max(m.coat_rough, 0.03), m.sheen, m.trans); var car = (m.flags & CAR_PAINT) != 0u;
  if (S.at_app != 0u) {
    let m2 = mt(s.mat, 2u); let m4 = mt(s.mat, 4u); let atlas = m.tile <= 0.0; let k = u32(max(m4.z, 0.0)); if (m2.y > 0.5) {
      if ((u32(m2.x + 0.5) & PIECE) != 0u && !atlas) { car = k == 7u; if (k > 7u) { q.base *= mt(k - 8u, s.variant & 7u).rgb / max(m.color, vec3f(1e-3)); } }
      if (m4.w > 0.0) { // leaves and cloth (app_look)
        let c = max(q.base, vec3f(0.001)); q.trans = 0.0; q.glow = m4.w * select(c * sqrt(c), select(pow(c, vec3f(0.72)) * vec3f(1.05, 1.1, 0.55), c * vec3f(1.0, 0.45, 0.3), m4.z < -1.5), atlas); let over = max3(q.base + q.glow) / 0.95; if (over > 1.0) { q.base /= over; q.glow /= over; }
      }
    }
  }
  if (car) { var paint = PAINT; let c = paint[s.variant & 7u]; q.base = c.rgb * s.tint; q.metal = c.w; }
  if ((m.flags & WET) != 0u && S.wet > 0.0) {
    let level = smoothstep(0.75, 0.97, n.y); let edge = mix(1.15, 0.68, S.wet) + (1.0 - m.puddle) * 0.2; let pud = smoothstep(edge - 0.08, edge + 0.07, 0.5) * level; let damp = S.wet * mix(0.55, 1.0, level) * 0.9 * mix(0.6, 1.0, m.puddle);
    q.base *= mix(vec3f(1.0), mix(vec3f(0.8), vec3f(0.3, 0.31, 0.32), clamp((q.rough - 0.35) * 1.7, 0.0, 1.0)), damp); q.coat = max(q.coat, mix(damp * 0.7, 1.0, pud)); q.ior = 1.35; q.coat_rough = mix(0.38, 0.035, smoothstep(0.0, 0.85, pud)); q.rough = mix(q.rough, q.rough * 0.75, damp);
  }
  q.base = min(q.base, vec3f(1.0)); return q;
}
`;
