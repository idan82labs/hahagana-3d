// Material evaluation: table row -> textures (plain, hex-tiled, triplanar, parallax), macro variation, close-up detail, wetness, car paint.
// QUALITY 0 low … 3 ultra switches the expensive parts at compile time. Table layout: see README.md "Material table".
export const UBER_SURFACE = /* glsl */`
flat in int vMat; flat in ivec4 vIds; flat in vec4 vInst; in vec3 vW; in vec3 vN; in vec2 vUv; in vec4 vCol; in vec3 vLoc; in float vInside;
uniform highp sampler2DArray uMapArr; // auxiliary maps (mat_maps.js); layer 0 = tileable noise: r broad fbm, g finer fbm, b puddle field, a cell noise
uniform float uMipBias;
#ifdef FOLIAGE
uniform sampler2D uAtlasAlb, uAtlasNrm, uAtlasArh;
#endif
#define F_STOCH 1
#define F_TRI 2
#define F_TWO 4
#define F_FOLIAGE 8
#define F_WET 16
#define F_GLASS 32
#define F_DETAIL 64
#define F_GRAIN 128
vec4 mt(int k) { return texelFetch(uMatTex, ivec2(k, vMat), 0); }

struct Surf {
  vec3 alb; vec3 N; vec3 Ng; vec3 T; vec3 F0; vec3 coatN; vec3 emit;
  float rough, metal, ao, micro, cavity, coat, coatRough, coatF0, sheen, aniso, trans, height, sigma; int channel;
};
struct Tex { vec3 alb; vec2 dh; vec3 arh; };

vec2 slopeOf(vec3 t) { vec3 n = t * 2. - 1.; return n.xy / max(n.z, .12); }
Tex texGrad(float l, vec2 uv, vec2 dx, vec2 dy) { return Tex(textureGrad(uAlbedoArr, vec3(uv, l), dx, dy).rgb, slopeOf(textureGrad(uNormalArr, vec3(uv, l), dx, dy).xyz), textureGrad(uArhArr, vec3(uv, l), dx, dy).rgb); }

// ---- hex tiling (after Mikkelsen 2022): three randomly shifted (+ rotated) copies, blended by height so stones and blades stay crisp
mat2 hexRot(ivec2 v, float k) { float a = (hash12(vec2(v) + .37) * 2. - 1.) * PI * k, c = cos(a), s = sin(a); return mat2(c, s, -s, c); }
vec2 hexCentre(ivec2 v) { return vec2(float(v.x) + .5 * float(v.y), float(v.y) * .8660254) / 3.4641016; }
Tex texHex(float l, vec2 st, vec2 dx, vec2 dy, float rotK) {
  vec2 g = st * 3.4641016, sk = vec2(g.x - .57735027 * g.y, 1.15470054 * g.y); ivec2 b = ivec2(floor(sk)); vec3 t = vec3(fract(sk), 0.); t.z = 1. - t.x - t.y;
  float s = step(0., -t.z), s2 = 2. * s - 1.; vec3 w = vec3(-t.z * s2, s - t.y * s2, s - t.x * s2); int i = int(s); ivec2 v1 = b + ivec2(i, i), v2 = b + ivec2(i, 1 - i), v3 = b + ivec2(1 - i, i);
  mat2 r1 = hexRot(v1, rotK), r2 = hexRot(v2, rotK), r3 = hexRot(v3, rotK); vec2 c1 = hexCentre(v1), c2 = hexCentre(v2), c3 = hexCentre(v3);
  Tex a = texGrad(l, r1 * (st - c1) + hash22(vec2(v1)), r1 * dx, r1 * dy), d = texGrad(l, r2 * (st - c2) + hash22(vec2(v2)), r2 * dx, r2 * dy), e = texGrad(l, r3 * (st - c3) + hash22(vec2(v3)), r3 * dx, r3 * dy);
  w = pow(max(w, vec3(0.)), vec3(5.)) * (vec3(a.arh.b, d.arh.b, e.arh.b) * 1.4 + .25); w /= w.x + w.y + w.z;
  return Tex(a.alb * w.x + d.alb * w.y + e.alb * w.z, (a.dh * r1) * w.x + (d.dh * r2) * w.y + (e.dh * r3) * w.z, a.arh * w.x + d.arh * w.y + e.arh * w.z); // v * M = transpose(M) * v: slopes back into uv space
}

/** unit surface directions of increasing u and v from screen derivatives (no tangent attribute) */
void uvFrame(vec3 N, vec3 px, vec3 py, vec2 dux, vec2 duy, out vec3 T, out vec3 B) {
  vec3 r1 = cross(py, N), r2 = cross(N, px); float s = dot(px, r1) < 0. ? -1. : 1.; T = (r1 * dux.x + r2 * duy.x) * s; B = (r1 * dux.y + r2 * duy.y) * s;
  float a = dot(T, T), b = dot(B, B); if (a < 1e-24 || b < 1e-24) { mat3 m = basisFromNormal(N); T = m[0]; B = m[1]; } else { T *= inversesqrt(a); B *= inversesqrt(b); }
}
/** steep parallax with a secant step; depth in uv units, returns the uv offset. hit = 0 top … 1 bottom of the relief */
vec2 parallax(float l, vec2 uv, vec2 dx, vec2 dy, vec3 vt, float depth, out float hit) {
  float n = floor(mix(20., 9., clamp(vt.z, 0., 1.))); vec2 st = -vt.xy / max(vt.z, .15) * depth / n; float z = 0., h = 1. - textureGrad(uArhArr, vec3(uv, l), dx, dy).b, hp = h; vec2 o = vec2(0.);
  for (int i = 0; i < 20; i++) { if (z >= h) break; o += st; z += 1. / n; hp = h; h = 1. - textureGrad(uArhArr, vec3(uv + o, l), dx, dy).b; }
  if (z <= 0.) { hit = 0.; return vec2(0.); } float a = h - z, b = hp - z + 1. / n, t = clamp(a / min(a - b, -1e-4), 0., 1.); hit = z - t / n; return o - st * t;
}

Surf surface(vec3 V, float dist) {
  vec4 m0 = mt(0), m1 = mt(1), m2 = mt(2), m3 = mt(3), m4 = mt(4), m6 = mt(6); int fl = int(m4.y + .5); Surf s; // m6: macro albedo, macro roughness, parallax depth (m), anisotropy
  vec3 Ng = normalize(vN); if (!gl_FrontFacing) Ng = -Ng; vec3 px = dFdx(vW), py = dFdy(vW); vec2 dux = dFdx(vUv), duy = dFdy(vUv);
  s.Ng = Ng; s.N = Ng; s.metal = m1.x; s.coat = m1.y; s.coatRough = max(m1.z, .03); s.coatN = Ng; s.coatF0 = .04; s.sheen = m1.w; s.aniso = m6.w; s.trans = m4.w; s.height = .5; s.cavity = 1.; s.micro = 1.;
  s.emit = m2.rgb; s.channel = int(floor(m2.w + .5));
  vec3 tint = m0.rgb * vCol.rgb, alb = vec3(1.), T, B; float rough = m0.a, ao = vCol.a; vec2 dh = vec2(0.); uvFrame(Ng, px, py, dux, duy, T, B);
  // world-space macro field, planar on the dominant axis (metres): large soft stains and sheen changes that no 1 m tile can have
  vec3 an = abs(Ng); vec2 mp = an.y > .6 ? vLoc.xz : vec2(an.x > an.z ? vLoc.z : vLoc.x, vLoc.y); vec4 mac = texture(uMapArr, vec3(mp * .0431, 0.)); vec2 mac2 = texture(uMapArr, vec3(mp.yx * .173 + .37, 0.)).rg; float broad = (mac.r * .65 + mac2.g * .35) * 2. - 1.;
#ifdef FOLIAGE
  { vec4 a = texture(uAtlasAlb, vUv, uMipBias); alb = textureSize(uAtlasAlb, 0).x < 8 ? mt(5).rgb : a.rgb; /* atlas not loaded: mean colour */ dh = slopeOf(texture(uAtlasNrm, vUv, uMipBias).xyz) * m3.z; vec3 q = texture(uAtlasArh, vUv, uMipBias).rgb; ao *= q.r; rough *= mix(1., 2. * q.g, m3.w); s.trans *= q.b; s.height = 1.; }
  float jit = vInst.y - .5; alb *= vec3(1. + jit * .28, 1. + jit * .16, 1. + jit * .1) * (1. + (fract(vInst.y * 7.13) - .5) * .22);
#else
  if (m3.x > -.5) {
    vec2 uvm = vUv * m3.y; float l = m3.x, k_ = m3.y * exp2(uMipBias); vec2 dx = dux * k_, dy = duy * k_; Tex t;
    #if QUALITY >= 1
    float shift = m6.z / max(dist * uPixelAngle, 1e-6); // relief depth in pixels
    if (shift > 1.5) { // relief that a normal map cannot fake: slats, wide joints
      float hit, f = smoothstep(1.5, 4., shift); vec2 o = parallax(l, uvm, dx, dy, vec3(dot(V, T), dot(V, B), dot(V, Ng)), m6.z * m3.y * f, hit); uvm += o; t = texGrad(l, uvm, dx, dy); s.cavity = 1. - hit * .75 * f; }
    else
    #endif
    if ((fl & F_TRI) != 0) { // triplanar in metres
      vec3 w = pow(an, vec3(6.)); w /= w.x + w.y + w.z; float k = m3.y; vec3 P = vLoc * k, gx = dFdx(vLoc) * k_, gy = dFdy(vLoc) * k_; Tex a = texGrad(l, P.zy, gx.zy, gy.zy), b = texGrad(l, P.xz, gx.xz, gy.xz), c = texGrad(l, P.xy, gx.xy, gy.xy);
      t = Tex(a.alb * w.x + b.alb * w.y + c.alb * w.z, vec2(0.), a.arh * w.x + b.arh * w.y + c.arh * w.z); vec3 g = vec3(0., a.dh.y, a.dh.x) * w.x + vec3(b.dh.x, 0., b.dh.y) * w.y + vec3(c.dh.xy, 0.) * w.z; s.N = normalize(Ng + (g - Ng * dot(g, Ng)) * m3.z); }
    #if QUALITY >= 1
    else if ((fl & F_STOCH) != 0) t = texHex(l, uvm, dx, dy, (fl & F_GRAIN) != 0 ? 0. : 1.);
    #endif
    else {
      t = texGrad(l, uvm, dx, dy);
      #if QUALITY >= 1
      if ((fl & F_GRAIN) != 0 && s.metal < .5) { // lacquered wood is evenly glossy: keep the pores of the roughness map, flatten its clouds (> 10 cm), which lamps would show as stains
        float lod = max(log2(float(textureSize(uArhArr, 0).x)) - 5., 0.); t.arh.g += (textureLod(uArhArr, vec3(.5, .5, l), 12.).g - textureLod(uArhArr, vec3(uvm, l), lod).g) * .7; }
      #endif
      if (m6.x > 0.) { // second frequency: only the luminance of a much larger copy, breaks the repeat without blurring detail
        float lo = luma(textureGrad(uAlbedoArr, vec3(uvm.yx * .1713 + .29, l), dx.yx * .1713, dy.yx * .1713).rgb), mean = luma(textureLod(uAlbedoArr, vec3(.5, .5, l), 12.).rgb); t.alb *= mix(1., clamp(lo / max(mean, .01), .6, 1.5), m6.x * 1.6); }
    }
    #if QUALITY >= 2
    if ((fl & F_DETAIL) != 0 && dist < 3.5) { // the set again at 6.3x: micro relief for close-ups
      const mat2 R = mat2(.9553, .2955, -.2955, .9553); float k = 1. - smoothstep(1., 3.5, dist); vec2 q = R * uvm * 6.31, qx = R * dx * 6.31, qy = R * dy * 6.31, e = slopeOf(textureGrad(uNormalArr, vec3(q, l), qx, qy).xyz) * R; float hh = textureGrad(uArhArr, vec3(q, l), qx, qy).b - .5;
      t.dh += e * .45 * k; t.alb *= 1. + hh * .22 * k; t.arh.g += hh * .1 * k; }
    #endif
    alb = t.alb; dh = t.dh * m3.z; s.micro = mix(1., t.arh.r, .9); ao *= s.micro; s.height = t.arh.b; rough *= mix(1., 2. * t.arh.g, m3.w);
    s.cavity *= mix(1., clamp(.62 + t.arh.b * .76, 0., 1.), m6.x); // dirt and contact darkening settle in the low parts of the relief
  } else rough *= 1. + broad * .1;
  #ifdef INSTANCED
  if (int(m4.z) == 7) { // car paint: the instance variant picks the colour, flakes glitter close by
    int k = vIds.w & 7; tint = k == 0 ? vec3(.80, .81, .80) : k == 1 ? vec3(.0055, .006, .007) : k == 2 ? vec3(.055, .062, .07) : k == 3 ? vec3(.42, .44, .46) : k == 4 ? vec3(.013, .042, .12) : k == 5 ? vec3(.26, .012, .014) : k == 6 ? vec3(.46, .40, .31) : vec3(.012, .05, .032);
    s.metal = k == 0 || k == 1 || k == 5 ? 0. : .55; if (dist < 12.) { float f = hash12(floor(vUv * 900.)); dh += (vec2(f, fract(f * 57.3)) - .5) * .22 * s.metal * (1. - smoothstep(3., 12., dist)); } }
  else alb *= 1. + (vInst.y - .5) * .07;
  #endif
#endif
  alb *= tint; alb *= 1. + broad * .16 * m6.x; rough *= 1. + (mac2.r - .5) * .5 * m6.y;
  if ((fl & F_TRI) == 0) s.N = normalize(Ng + T * dh.x + B * dh.y); s.T = T; float nv = dot(s.N, V); if (nv < .02) s.N = normalize(s.N + V * (.02 - nv));
  s.sigma = s.metal > .5 ? 0. : smoothstep(.55, .95, rough) * .8;
  // ---- rain: damp film everywhere (glossier where the relief is low), puddles in the low spots of flat ground
  if ((fl & F_WET) != 0 && uWet > 0.) {
    float hold = mt(7).x; // share of the rain that stays: asphalt 1, pavers drain through their joints
    float flat_ = smoothstep(.75, .97, Ng.y), low = .5 - s.height, field = texture(uMapArr, vec3(mp * vec2(.047, .061) + .11, 0.)).b * .62 + texture(uMapArr, vec3(mp * .21, 0.)).b * .2 + mac2.g * .18, lvl = mix(1.15, .68, uWet) + (1. - hold) * .2; // about one sixth of a wet road stands under water
    float pud = smoothstep(lvl - .08, lvl + .07, field + low * .4) * flat_, damp = uWet * mix(.55, 1., flat_) * mix(.8, 1., mac.g) * mix(.6, 1., hold), por = clamp((rough - .35) * 1.7, 0., 1.);
    alb *= mix(vec3(1.), mix(vec3(.8), vec3(.3, .31, .32), por), damp); s.coat = max(s.coat, mix(damp * .7, 1., pud)); s.coatF0 = .022; s.coatRough = mix(mix(.3, .42, clamp(s.height + mac2.r * .3, 0., 1.)), .035, smoothstep(0., .85, pud));
    s.coatN = normalize(mix(s.N, Ng + vec3(mac.a - .5, 0., mac2.r - .5) * .003, mix(.45, 1., pud))); s.N = normalize(mix(s.N, Ng, pud * .8)); rough = mix(rough, rough * .75, damp); ao = mix(ao, 1., pud * .7); s.cavity = mix(s.cavity, 1., pud); }
  s.alb = alb; s.ao = clamp(ao, 0., 1.); s.rough = clamp(rough, MIN_ROUGH, 1.); s.F0 = mix(vec3(.08 * m4.x), alb, s.metal);
  return s;
}
`;
