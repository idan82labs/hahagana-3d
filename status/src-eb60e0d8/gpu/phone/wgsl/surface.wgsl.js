// What a ray has hit: geometry and material with textures, large stains, tiling without repeats, plant colours, rain
// (engine/crates/rt-core/src/scene.rs: surface_at, params_look; src/render/glsl/uber_surface.glsl.js)
export const surface = /* wgsl */ `
struct Surf { p: vec3f, err: f32, ng: vec3f, ns: vec3f, uv: vec2f, dpdu: vec3f, dpdv: vec3f, density: f32, tint: vec3f, mat: u32, closed: bool, office: u32, variant: u32, pane: u32, lamp: u32, shadow_p: vec3f }
/// normals point to the outside of the surface, not to the viewer
fn surface_at(k: u32, inst: u32, org: vec3f, dir: vec3f) -> Surf {
  let I = S.at_insts + 7u * inst; let i0 = tf(I); let i1 = tf(I + 1u); let i2 = tf(I + 2u); let f0 = tf(I + 3u); let f1 = tf(I + 4u); let f2 = tf(I + 5u); let info = table[I + 6u];
  let o = vec3f(dot(i0.xyz, org) + i0.w, dot(i1.xyz, org) + i1.w, dot(i2.xyz, org) + i2.w); let d = vec3f(dot(i0.xyz, dir), dot(i1.xyz, dir), dot(i2.xyz, dir));
  let place = k >> 5u; let first = place - (k & 31u) - 1u; let e = tris[place]; let r = e.y & 0xffffffu; let q = records[2u * r]; let a = grid(first - (e.x & 127u)); let b = grid(first - ((e.x >> 7u) & 127u)); let c = grid(first - ((e.x >> 14u) & 127u));
  let e1 = b - a; let e2 = c - a; let ra = a - o; let rb = b - o; let rc = c - o;
  let eu = dot(cross(rc, rb), d); let ev = dot(cross(ra, rc), d); let ew = dot(cross(rb, ra), d); let sum = eu + ev + ew;
  let bary = select(vec2f(0.33333), clamp(vec2f(ev, ew) / sum, vec2f(0.0), vec2f(1.0)), sum != 0.0); let u = bary.x; let v = bary.y; let w = 1.0 - u - v;
  var s: Surf;
  let po = a + e1 * u + e2 * v; let n = unit(cross(e1, e2), vec3f(0.0, 1.0, 0.0)); // relative to the first corner: exact for flat, axis-aligned polygons
  let even = (q.z & FLAT) != 0u; let lamp = (e.x & LAMP_TRI) != 0u; let n0 = normal26(q.x); let n1 = select(normal26(q.y), n0, lamp); let n2 = normal26(q.z); let no = select(n0 * w + n1 * u + n2 * v, n, even);
  // start of shadow rays: on the smooth surface that the normals imply (Hanika 2021)
  var lift = vec3f(0.0);
  if (!even && (dot(n0, n1) < 0.9999 || dot(n0, n2) < 0.9999)) {
    let g = select(1.0, -1.0, dot(n, no) < 0.0); let m0 = n0 * g; let m1 = n1 * g; let m2 = n2 * g;
    lift = -(m0 * min(dot(po - a, m0), 0.0) * w + m1 * min(dot(po - b, m1), 0.0) * u + m2 * min(dot(po - c, m2), 0.0) * v);
  }
  let t = uvs_of(r); let d1 = t.a; let d2 = t.b; let det = d1.x * d2.y - d2.x * d1.y;
  var du = vec3f(0.0); var dv = vec3f(0.0);
  if (abs(det) > 1e-20) { du = (e1 * d2.y - e2 * d1.y) / det; dv = (e2 * d1.x - e1 * d2.x) / det; }
  s.uv = t.o + d1 * u + d2 * v;
  s.p = vec3f(dot(f0.xyz, po) + f0.w, dot(f1.xyz, po) + f1.w, dot(f2.xyz, po) + f2.w);
  s.ng = unit(i0.xyz * n.x + i1.xyz * n.y + i2.xyz * n.z, vec3f(0.0, 1.0, 0.0)); s.ns = unit(i0.xyz * no.x + i1.xyz * no.y + i2.xyz * no.z, s.ng);
  if (dot(s.ns, s.ng) < 0.0) { s.ns = -s.ns; } // authored normals disagree with the winding: trust the winding
  s.shadow_p = s.p + vec3f(dot(f0.xyz, lift), dot(f1.xyz, lift), dot(f2.xyz, lift));
  s.dpdu = vec3f(dot(f0.xyz, du), dot(f1.xyz, du), dot(f2.xyz, du)); s.dpdv = vec3f(dot(f0.xyz, dv), dot(f1.xyz, dv), dot(f2.xyz, dv));
  let area = length(cross(s.dpdu, s.dpdv)); s.density = select(1.0, 1.0 / sqrt(max(area, 1e-30)), area > 0.0);
  let big = max(max3(abs(a)), max(max3(abs(b)), max3(abs(c)))) * bitcast<f32>(info.w); s.err = max(max(big, max3(abs(vec3f(f0.w, f1.w, f2.w)))), max3(abs(s.p))) * 1.2e-6 + 1e-6;
  s.tint = tint_of(q.w, vec3f(w, u, v)); s.pane = q.w; // glass has a pane instead of a tint
  s.mat = mat_of(e); s.closed = (e.x & BOX) != 0u; s.variant = info.y >> 16u; s.office = select((q.x >> 26u) | ((q.y >> 26u) << 6u), info.y & 0xffffu, (info.y & 0xffffu) != 0u);
  s.lamp = 0u; if (lamp) { let j = info.z + (q.y & 0x3ffffffu) - 1u; s.lamp = table[S.at_lslots + (j >> 2u)][j & 3u]; }
  return s;
}

/// one point of a texture set: colour, slope of the relief along u and v, occlusion / roughness / height. v runs up in the picture
struct Texel { color: vec3f, slope: vec2f, arh: vec3f }
fn texel(m: Row, uv: vec2f, width: f32) -> Texel {
  var t = Texel(vec3f(1.0), vec2f(0.0), vec3f(1.0, 0.5, 0.5)); let st = vec2f(uv.x, -uv.y);
  if (m.albedo != 0u) { t.color = tex_a(m.albedo, st, width).rgb; } if (m.normals != 0u) { let n = tex_n(m.normals, st, width).xyz * 2.0 - 1.0; t.slope = n.xy / max(n.z, 0.12); } if (m.arh != 0u) { t.arh = tex_r(m.arh, st, width).xyz; }
  return t;
}
const ONE = 0u; const SHUFFLED = 1u; const SIDES = 2u;
/// one bit each. Loops over them have a length that is only known when they run: those over a fixed small number are written out by the compilers, with all look-ups
fn some(b: vec3<bool>) -> u32 { return select(0u, 1u, b.x) | select(0u, 2u, b.y) | select(0u, 4u, b.z); }
/// A point of a texture set, looked up in one place for all kinds, because every place costs its instructions once more. ONE: at st. SHUFFLED: tiling without repeats, three shifted and (up to turn / 2) turned copies, blended by height (after Mikkelsen 2022).
/// SIDES: from three sides, P in units of the set, a: normal without signs; slope is along the axes of the world then
struct Blend { color: vec3f, slope: vec3f, arh: vec3f }
fn texels(m: Row, st: vec2f, width: f32, kind: u32, turn: f32, P: vec3f, a: vec3f) -> Blend {
  let g0 = st * 3.4641016; let g = vec2f(g0.x - 0.57735027 * g0.y, 1.1547005 * g0.y); let b = floor(g); let f = g - b; let z = 1.0 - f.x - f.y; let i = select(0.0, 1.0, z <= 0.0); let s = 2.0 * i - 1.0;
  var w3 = vec3f(1.0, 0.0, 0.0); var least = 0.0;
  if (kind == SHUFFLED) { w3 = max(vec3f(-z * s, i - f.y * s, i - f.x * s), vec3f(0.0)); let q = w3 * w3; w3 *= q * q; least = 4e-4; /* the largest of the three is at least 0.004 */ } else if (kind == SIDES) { let q = a * a * a; w3 = q * q; w3 /= w3.x + w3.y + w3.z; least = 0.01; }
  var o = Blend(vec3f(0.0), vec3f(0.0), vec3f(0.0)); var sum = 0.0;
  for (var open = some(w3 > vec3f(least)); open != 0u; open &= open - 1u) {
    let k = firstTrailingBit(open); var w = w3[k]; var at = st; var sc = vec2f(0.0, 1.0);
    if (kind == SHUFFLED) { let v = b + select(select(vec2f(1.0 - i, i), vec2f(i, 1.0 - i), k == 1u), vec2f(i, i), k == 0u); sc = sincos_tau((hash22(v + 0.37).x - 0.5) * turn); let d = st - vec2f(v.x + 0.5 * v.y, v.y * 0.8660254) / 3.4641016; at = vec2f(sc.y * d.x - sc.x * d.y, sc.x * d.x + sc.y * d.y) + hash22(v); }
    else if (kind == SIDES) { at = select(select(P.xy, P.xz, k == 1u), P.zy, k == 0u); }
    let t = texel(m, at, width); if (kind == SHUFFLED) { w *= t.arh.z * 1.4 + 0.25; } var l = vec3f(sc.y * t.slope.x + sc.x * t.slope.y, sc.y * t.slope.y - sc.x * t.slope.x, 0.0);
    if (kind == SIDES) { l = select(select(l, l.xzy, k == 1u), l.zyx, k == 0u); }
    o.color += t.color * w; o.slope += l * w; o.arh += t.arh * w; sum += w;
  }
  return Blend(o.color / sum, o.slope / sum, o.arh / sum);
}
fn map_at(layer: u32, uv: vec2f, width: f32) -> vec4f { return textureSampleLevel(noise_map, tex_smp, uv, layer, log2(max(width * f32(textureDimensions(noise_map).x), 1.0))); }
fn noise_at(uv: vec2f, width: f32) -> vec4f { return map_at(STAINS, uv, width); }
/// every plant has its own green; seed = random number of the instance
fn plant_tint(seed: u32) -> vec3f { let r = f32(seed) / 255.0; return (1.0 + (r - 0.5) * vec3f(0.28, 0.16, 0.1)) * (1.0 + (fract(r * 7.13) - 0.5) * 0.22); }
const PAINT = array<vec4f, 8>(vec4f(0.80, 0.81, 0.80, 0.0), vec4f(0.0055, 0.006, 0.007, 0.0), vec4f(0.055, 0.062, 0.07, 0.55), vec4f(0.42, 0.44, 0.46, 0.55), vec4f(0.013, 0.042, 0.12, 0.55), vec4f(0.26, 0.012, 0.014, 0.0), vec4f(0.46, 0.40, 0.31, 0.55), vec4f(0.012, 0.05, 0.032, 0.55));

struct Shaded { look: Look, ns: vec3f }
/// textures, tints, relief. n = shading normal on the viewer's side, width = footprint of the ray in metres
fn look_at(s: Surf, m: Row, n: vec3f, width: f32) -> Shaded {
  var q = look_of(m.avg * s.tint, m.rough, m.metal, m.spec, m.coat, m.coat_rough, m.sheen, m.trans); var ns = n; var height = 0.5;
  if ((m.flags & CAR_PAINT) != 0u) { var paint = PAINT; let c = paint[s.variant & 7u]; q.base = c.rgb; q.metal = c.w; }
  let p = s.p; let a = abs(s.ng); let mp = select(vec2f(select(p.x, p.z, a.x > a.z), p.y), p.xz, a.y > 0.6);
  let mac = noise_at(mp * 0.0431, width * 0.0431); let mac2 = noise_at(mp.yx * 0.173 + 0.37, width * 0.173); let broad = (mac.x * 0.65 + mac2.y * 0.35) * 2.0 - 1.0;
  if ((m.albedo | m.normals | m.arh) != 0u) {
    let atlas = m.tile <= 0.0; let tri = (m.flags & TRIPLANAR) != 0u; let grain = (m.flags & GRAIN) != 0u;
    var uv = s.uv; var du = s.dpdu; var dv = s.dpdv; var density = s.density;
    if (tri) {
      density = 1.0; dv = vec3f(0.0, 1.0, 0.0); uv = p.xy; du = vec3f(1.0, 0.0, 0.0);
      if (a.y >= a.x && a.y >= a.z) { uv = p.xz; dv = vec3f(0.0, 0.0, 1.0); } else if (a.x >= a.z) { uv = p.zy; du = vec3f(0.0, 0.0, 1.0); }
    }
    let k = select(1.0 / m.tile, 1.0, atlas); let st = uv * k; let foot = width * density * k; let hex = !atlas && (m.flags & STOCHASTIC) != 0u && !tri;
    var t = texels(m, select(st, vec2f(st.x, -st.y), atlas), foot, select(ONE, SHUFFLED, hex), select(1.0, 0.0, grain), vec3f(0.0), vec3f(0.0));
    if (!atlas && !hex) {
      if (m.arh != 0u && grain && m.metal < 0.5) { t.arh.y += (m.mean_rough - tex_r(m.arh, vec2f(st.x, -st.y), 1.0 / 32.0).y) * 0.7; } // lacquer is evenly glossy: pores stay, clouds go
      if (m.albedo != 0u && m.macro_color > 0.0) { // brightness of a much larger copy breaks the repeat
        let r = lum(tex_a(m.albedo, vec2f(st.y * 0.1713 + 0.29, -(st.x * 0.1713 + 0.29)), foot * 0.1713).rgb) / max(m.mean_lum, 0.01);
        t.color *= mix(1.0, clamp(r, 0.6, 1.5), m.macro_color * 1.6);
      }
    }
    q.base = t.color * select(m.avg, m.color, m.albedo != 0u) * s.tint; q.rough *= mix(1.0, 2.0 * t.arh.y, m.rough_tex); height = t.arh.z;
    if (atlas) { q.trans *= select(1.0, t.arh.z, m.arh != 0u); height = 1.0; q.base *= plant_tint(s.variant); }
    if (m.normal != 0.0) { ns = unit(n + (unit(du, vec3f(0.0)) * t.slope.x + unit(select(dv, -dv, atlas), vec3f(0.0)) * t.slope.y) * m.normal, n); }
  } else { q.rough *= 1.0 + broad * 0.1; }
  q.base *= 1.0 + broad * 0.16 * m.macro_color; q.rough = clamp(q.rough * (1.0 + (mac2.x - 0.5) * 0.5 * m.macro_rough), 0.0, 1.0);
  if ((m.flags & WET) != 0u && S.wet > 0.0) { // damp film everywhere, puddles in the low spots of flat ground
    let flat_ = smoothstep(0.75, 0.97, s.ng.y); let w = S.wet;
    let field = noise_at(mp * vec2f(0.047, 0.061) + 0.11, width * 0.054).z * 0.62 + noise_at(mp * 0.21, width * 0.21).z * 0.2 + mac2.y * 0.18;
    let edge = mix(1.15, 0.68, w) + (1.0 - m.puddle) * 0.2; let pud = smoothstep(edge - 0.08, edge + 0.07, field + (0.5 - height) * 0.4) * flat_;
    let damp = w * mix(0.55, 1.0, flat_) * mix(0.8, 1.0, mac.y) * mix(0.6, 1.0, m.puddle); let porous = clamp((q.rough - 0.35) * 1.7, 0.0, 1.0);
    q.base *= mix(vec3f(1.0), mix(vec3f(0.8), vec3f(0.3, 0.31, 0.32), porous), damp);
    q.coat = max(q.coat, mix(damp * 0.7, 1.0, pud)); q.coat_rough = mix(mix(0.3, 0.42, clamp(height + mac2.x * 0.3, 0.0, 1.0)), 0.035, smoothstep(0.0, 0.85, pud));
    q.rough = mix(q.rough, q.rough * 0.75, damp); ns = unit(mix(ns, n, max(pud, damp * 0.35)), n);
  }
  return Shaded(q, ns);
}
`;
