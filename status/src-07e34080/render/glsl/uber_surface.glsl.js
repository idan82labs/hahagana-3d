// Material evaluation: table row -> textures (plain, hex-tiled, triplanar, parallax), macro variation, close-up detail, wetness, car paint.
// QUALITY 0 low … 3 ultra switches the expensive parts at compile time. Table layout: see README.md "Material table".
import { HOUSE } from './house.glsl.js';
/** joints of the clad walls; needs vW, vLoc, vIds, mt() and F_SEAMS */
export const SEAMS = /* glsl */`${HOUSE}
#if !defined(INSTANCED) && !defined(FOLIAGE)
uniform vec4 uSeam[6]; // two clad walls: direction (world xz), - first joint, pitch · heights of two joints in every storey, on the roof, step on the ground floor · plane of the outer face
/** The bevels beside the joints of a clad wall are 3 mm wide. Where they are smaller than the pixels they would show up as single bright and dark dots along every line: there they lie in the plane of the wall */
vec3 inWall(vec3 Ng) {
  float f = smoothstep(.006, .018, length(fwidth(vW))); if (f == 0. || (int(mt(4).y + .5) & F_SEAMS) == 0) return Ng;
  for (int i = 2; i < 6; i += 3) { vec4 p = uSeam[i]; vec3 w = vec3(p.x, 0., p.y); if (abs(dot(vLoc, w) + p.z) < .008 && dot(Ng, w) > .6) return normalize(mix(Ng, w, f)); }
  return Ng;
}
#ifndef PREPASS
/** share of a pixel of f metres, d metres beside the middle of a joint, that the joint with its two bevels covers. Bright walls lose most of their contrast on the way to the screen: from the street the line is a third of a pixel wide, up to 24 mm; close by the model itself shows it */
float seam(float d, float f) { float w = clamp(f * .36, .006, .024); return clamp((f + w) * .5 - d, 0., min(w, f)) / f * smoothstep(.008, .025, f); }
/** Panels of a facade. The joints are 6 mm wide in the model, from the street a tenth of a pixel, which frame by frame is hit or missed and lost by the resolve: this is the grey line that remains of them. Every panel has its own tone, by a hair */
float seams(vec3 Ng, vec3 px, vec3 py) {
  for (int i = 0; i < 6; i += 3) { vec4 a = uSeam[i], b = uSeam[i + 1], p = uSeam[i + 2]; if (abs(dot(vLoc.xz, p.xy) + p.z) > .008 || dot(Ng.xz, p.xy) < .95) continue;
    float s = (dot(vLoc.xz, a.xy) + a.z) / a.w, y = vLoc.y, dy, row; // row: number of the panel from the ground up
    if (vIds.z <= uHouseAt.x || vIds.z < 0) { row = floor(y / b.w); dy = abs(fract(y / b.w + .5) - .5) * b.w; } else if (vIds.z > uHouseAt.z) { row = 40. + step(b.z, y); dy = abs(y - b.z); }
    else { row = float(vIds.z * 2) + step(b.y, y) - step(y, b.x); dy = min(min(abs(y - b.x), abs(y - b.y)), abs(y - b.x - uHouseRise.y)); }
    float open = (1. - seam(abs(fract(s + .5) - .5) * a.w, abs(dot(px.xz, a.xy)) + abs(dot(py.xz, a.xy)))) * (1. - seam(dy, abs(px.y) + abs(py.y)));
    return mix(.15, 1., open) * (.987 + .026 * hash12(vec2(floor(s) + 64., row + float(i) * 50.))); }
  return 1.;
}
#endif
#else
#define inWall(n) (n)
#endif
`;

export const UBER_SURFACE = /* glsl */`
flat in int vMat; flat in ivec4 vIds; flat in vec4 vInst; in vec3 vW; in vec3 vN; in vec2 vUv; in vec4 vCol; in vec3 vLoc; in float vInside;
#if defined(INSTANCED) && QUALITY >= 1
in vec2 vGrip;
#endif
uniform float uMipBias; uniform vec4 uObj; // z 1: drawn without the prepass (far instances)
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
#define F_FLAT 256
#define F_PORES 512
#define F_SEAMS 1024
#ifdef PREPASS
#define LEAST .012       // for the rays: below .05 they make a true mirror image, only the lobes of the lamps need a width
#else
#define LEAST MIN_ROUGH
#endif
vec4 mt(int k) { return texelFetch(uMatTex, ivec2(k, vMat), 0); }

float gThin = 0.; // 1 on tubes and edges narrower than six pixels
struct Surf {
  vec3 alb; vec3 N; vec3 Ng; vec3 T; vec3 F0; vec3 coatN; vec3 emit;
  vec2 own; // roughness of the material without its map, base and coat (1 = none)
  float rough, metal, ao, micro, cavity, coat, coatRough, coatF0, sheen, aniso, trans, height, sigma, ssao; int channel;
};
struct Tex { vec3 alb; vec2 dh; vec3 arh; };

${SEAMS}
/** slope of a normal map: x, y, z, or x and y alone with blue 0 (smaller files) */
vec2 slopeOf(vec3 t) { vec2 n = t.xy * 2. - 1.; return n / max(t.z < .25 ? sqrt(max(1. - dot(n, n), 0.)) : t.z * 2. - 1., .12); }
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

Surf surface(vec3 V, float dist, float ssao) {
  vec4 m0 = mt(0), m1 = mt(1), m2 = mt(2), m3 = mt(3), m4 = mt(4), m6 = mt(6), m7 = mt(7); int fl = int(m4.y + .5); Surf s; s.ssao = ssao; // m6: macro albedo, macro roughness, parallax depth (m), anisotropy · m7: puddle share, code of the units, wear, edge radius (m)
  vec3 Ng = normalize(vN); if (!gl_FrontFacing) Ng = -Ng; Ng = inWall(Ng); vec3 px = dFdx(vW), py = dFdy(vW); vec2 dux = dFdx(vUv), duy = dFdy(vUv);
  s.Ng = Ng; s.N = Ng; s.metal = m1.x; s.coat = m1.y; s.coatRough = max(m1.z, min(LEAST, .03)); s.coatN = Ng; s.coatF0 = .04; s.sheen = m1.w; s.aniso = m6.w; s.trans = m4.w; s.height = .5; s.cavity = 1.; s.micro = 1.;
  s.emit = m2.rgb; s.channel = int(floor(m2.w + .5));
  bool laid = false; vec3 tint = m0.rgb * vCol.rgb, alb = vec3(1.), T, B; float rough = m0.a, ao = vCol.a; vec2 dh = vec2(0.); uvFrame(Ng, px, py, dux, duy, T, B);
  // world-space macro field, planar on the dominant axis (metres): large soft stains and sheen changes that no 1 m tile can have
  vec3 an = abs(Ng); vec2 mp = an.y > .6 ? vLoc.xz : vec2(an.x > an.z ? vLoc.z : vLoc.x, vLoc.y); if ((vIds.w & 512) != 0) mp = vUv; /* moving things take their stains along */ vec4 mac = texture(uMapArr, vec3(mp * .0431, 0.)); vec2 mac2 = texture(uMapArr, vec3(mp.yx * .173 + .37, 0.)).rg; float broad = (mac.r * .65 + mac2.g * .35) * 2. - 1.;
#ifdef FOLIAGE
  { vec4 a = texture(uAtlasAlb, vUv, uMipBias); alb = textureSize(uAtlasAlb, 0).x < 8 ? mt(5).rgb : a.rgb; /* atlas not loaded: mean colour */ dh = slopeOf(texture(uAtlasNrm, vUv, uMipBias).xyz) * m3.z; vec3 q = texture(uAtlasArh, vUv, uMipBias).rgb; ao *= q.r; rough *= mix(1., 2. * q.g, m3.w); s.trans *= q.b; s.height = 1.; }
  if (m4.z > -1.5) { float jit = vInst.y - .5; alb *= vec3(1. + jit * .28, 1. + jit * .16, 1. + jit * .1) * (1. + (fract(vInst.y * 7.13) - .5) * .22); } // no two plants have the same green; skin and hair keep theirs
#else
  if (m3.x > -.5) {
    vec2 uv0 = vUv * m3.y, uvm = uv0; float l = m3.x, k_ = m3.y * exp2(uMipBias), turn = 1.; vec2 dx = dux * k_, dy = duy * k_; arrived(l, dx, dy); Tex t;
    int code = int(m7.y + .5), units = uWear.w > .5 ? code & 32767 : 0; vec4 uh = vec4(.5); vec2 uf = vec2(0.); if (units > 0) { laid = true; uvm = unitUv(uv0, units, uh, uf, turn); dx *= turn; dy *= turn; }
    #if QUALITY >= 1
    float shift = m6.z / max(dist * uPixelAngle, 1e-6); // relief depth in pixels
    if (shift > 1.5) { // relief that a normal map cannot fake: slats, wide joints
      float hit, f = smoothstep(1.5, 4., shift); vec2 o = parallax(l, uvm, dx, dy, vec3(dot(V, T) * turn, dot(V, B) * turn, dot(V, Ng)), m6.z * m3.y * f, hit); uvm += o; t = texGrad(l, uvm, dx, dy); s.cavity = 1. - hit * .75 * f; }
    else
    #endif
    if ((fl & F_TRI) != 0) { // triplanar in metres
      vec3 w = pow(an, vec3(6.)); w /= w.x + w.y + w.z; float k = m3.y; vec3 P = vLoc * k, gx = dFdx(vLoc) * k_, gy = dFdy(vLoc) * k_; vec2 ax = gx.zy, ay = gy.zy, bx = gx.xz, by = gy.xz, cx = gx.xy, cy = gy.xy; arrived(l, ax, ay); arrived(l, bx, by); arrived(l, cx, cy); Tex a = texGrad(l, P.zy, ax, ay), b = texGrad(l, P.xz, bx, by), c = texGrad(l, P.xy, cx, cy);
      t = Tex(a.alb * w.x + b.alb * w.y + c.alb * w.z, vec2(0.), a.arh * w.x + b.arh * w.y + c.arh * w.z); vec3 g = vec3(0., a.dh.y, a.dh.x) * w.x + vec3(b.dh.x, 0., b.dh.y) * w.y + vec3(c.dh.xy, 0.) * w.z; s.N = normalize(Ng + (g - Ng * dot(g, Ng)) * m3.z); }
    #if QUALITY >= 1
    else if ((fl & F_STOCH) != 0) { t = texHex(l, uvm, dx, dy, (fl & F_GRAIN) != 0 ? 0. : 1.);
      if (m0.a < .45 && (fl & F_WET) == 0 && s.metal < .5) t.arh.g = mix(t.arh.g, textureLod(uArhArr, vec3(.5, .5, l), 12.).g, .5); } // polished floors are ground evenly: half of the clouds in their gloss
    #endif
    else {
      t = texGrad(l, uvm, dx, dy);
      #if QUALITY >= 1
      if ((fl & F_TWO) != 0 && uObj.z < .5 && mt(5).a > 0.) t.alb *= mix(1.43, 1., meshOpen(dx, dy)); // mesh cloth: the prepass leaves its holes open, so from afar too only the colour of the yarn counts, without the black of the holes
      if (((fl & F_GRAIN) != 0 || (m0.a < .45 && (fl & F_WET) == 0)) && s.metal < .5) { // lacquered wood, polished stone and concrete are evenly glossy: keep the pores of the roughness map, flatten its clouds (> 10 cm), which lamps would show as stains
        float lod = max(log2(float(textureSize(uArhArr, 0).x)) - 5., 0.); t.arh.g += (textureLod(uArhArr, vec3(.5, .5, l), 12.).g - textureLod(uArhArr, vec3(uvm, l), lod).g) * .7; }
      if (s.aniso > .05) { // brushed metal: the lobe holds the scratches; a ground sheet has no streaks wider than a few millimetres, they would tear every lamp into strips. Its scratches are ten times finer than the texels, so what a pixel sees of them averages out sooner than in the picture
        float mm = max(dist * uPixelAngle, 1e-6), keep = min(sqrt(.00004 / mm), .7) * (1. - smoothstep(.0002, .0006, mm)); // scratches .04 mm wide, side by side in a pixel: what is left of them falls with the root of their number; from half a millimetre per pixel on the face is even
        float size = float(textureSize(uNormalArr, 0).x), lod = log2(max(size * sqrt(max(dot(dx, dx), dot(dy, dy))), size / 128.)); t.dh = (t.dh - slopeOf(textureLod(uNormalArr, vec3(uvm, l), lod).xyz)) * .6 * keep; float mean = textureLod(uArhArr, vec3(.5, .5, l), 12.).g; t.arh.g = mean + (t.arh.g + (mean - textureLod(uArhArr, vec3(uvm, l), lod).g) * .8 - mean) * keep; t.arh.r = mix(1., t.arh.r, keep);
        const vec2 F1 = vec2(3.1, .07), F2 = vec2(17., .13); vec2 bx = dux * exp2(uMipBias), by = duy * exp2(uMipBias); // the belt that ground the sheet left bands of some millimetres to centimetres along the scratches: by them brushed steel is known from across the room
        float belt = textureGrad(uMapArr, vec3(vUv * F1 + .21, 0.), bx * F1, by * F1).r * .6 + textureGrad(uMapArr, vec3(vUv * F2 + vec2(.21, .6), 0.), bx * F2, by * F2).g * .4; t.alb *= 1. + (belt - .5) * .22; }
      #endif
      if (m6.x > 0. && units == 0) { // second frequency: only the soft part of a 5.8 times larger copy breaks the repeat; its grains would read as gravel in asphalt, as clouds in stone. Fibres and beds keep their direction
        float size = float(textureSize(uAlbedoArr, 0).x), lo = luma(textureLod(uAlbedoArr, vec3(((fl & (F_GRAIN | F_FLAT)) != 0 ? uv0.xy : uv0.yx) * .1713 + .29, l), log2(max(size * .1713 * sqrt(max(dot(dx, dx), dot(dy, dy))), size / 64.))).rgb), mean = luma(textureLod(uAlbedoArr, vec3(.5, .5, l), 12.).rgb); t.alb *= mix(1., clamp(lo / max(mean, .01), .6, 1.5), m6.x * 1.6); }
    }
    #if QUALITY >= 1
    const float NEAR = QUALITY >= 2 ? 3.5 : 2.;
    if ((fl & F_DETAIL) != 0 && units == 0 && dist < NEAR) { // the set again at 6.3x: micro relief for close-ups
      mat2 R = (fl & (F_GRAIN | F_FLAT)) != 0 ? mat2(1.) : mat2(.9553, .2955, -.2955, .9553); vec2 S = vec2(6.31, (fl & F_PORES) != 0 ? 1.71 : 6.31); // fibres and beds keep their direction, fibres are drawn out
      float k = 1. - smoothstep(NEAR * .3, NEAR, dist); vec2 q = R * uvm * S, qx = R * dx * S, qy = R * dy * S, e = slopeOf(textureGrad(uNormalArr, vec3(q, l), qx, qy).xyz) * R; t.dh += e * .45 * k;
      if ((fl & F_FLAT) != 0) { float m = luma(textureGrad(uAlbedoArr, vec3(q, l), qx, qy).rgb) / max(luma(textureLod(uAlbedoArr, vec3(.5, .5, l), 12.).rgb), .01); m = mix(1., clamp(m, .35, 1.4), .6 * k); t.alb *= m; t.arh.g += max(1. - m, 0.) * .35; } // fine lines and pin holes: what is dark is open and dull
      else { float hh = textureGrad(uArhArr, vec3(q, l), qx, qy).b - .5; t.alb *= 1. + hh * .22 * k; t.arh.g += hh * .1 * k; } }
    #endif
    if ((fl & F_FLAT) != 0) { bool filled = (code & 32767) > 0 && (fl & F_GRAIN) == 0; float d = t.arh.g - .5; t.arh.r = 1. - clamp((d - .04) * 1.7, 0., filled ? .1 : .75); t.arh.b = clamp(.5 - d * (filled ? .2 : 1.), 0., 1.); } // what is rough in a sawn, honed, glazed or varnished surface is a pore, a joint or a crease: it lies deep and in the shade; joints between tiles and slabs are filled with grout
    #if QUALITY >= 1 && !defined(PREPASS) // the rays see the surface without it: neighbours share what they gather only if their normals agree
    if (code > 32767 && dist < 6. && uWear.y > 0.) { // structure below the size of a texel: mineral grain, pores drawn out along the fibre of wood (.5 x 9 mm), or tufts of fibres in cloth (.7 mm); its mips are neutral, so it needs no fade
      bool wood = (fl & F_PORES) != 0; mat2 R = wood ? mat2(1.) : mat2(.9063, .4226, -.4226, .9063); vec2 S = wood ? vec2(7.8, .67) : vec2(2.0833, 3.125) * (s.sheen > 0. ? 2.6 : 1.); float k = float(code >> 15) / 255., b = exp2(uMipBias); vec4 g = textureGrad(uMapArr, vec3(R * vUv * S, 6.), R * dux * S * b, R * duy * S * b) * 2. - 1.;
      float fine = wood || s.sheen > 0. ? 0. : (1. - smoothstep(1., 2., dist)) * (1. - smoothstep(.36, .44, k)); // enlarged, the grains of 2 mm show as polygons: a second layer of .8 mm breaks them up into sand (the crystals of granite keep their facets)
      if (fine > 0.) { const mat2 F = mat2(-.2666, 2.355, -2.355, -.2666); g = mix(g, g * .55 + .75 * (textureGrad(uMapArr, vec3(F * (R * vUv * S) + .37, 6.), F * (R * dux * S) * b, F * (R * duy * S) * b) * 2. - 1.), fine); }
      if (wood) { g.r = g.r < 0. ? g.r * 1.2 : g.r * .4; g.b *= .06; } float deep = smoothstep(.25, .7, m0.a); /* what is polished has its grain in the colour only, pores under lacquer are almost closed */
      t.alb *= 1. + g.r * k; t.dh = t.dh + (g.gb * R) * (k * (wood ? .16 : .45) * deep * turn / max(m3.z, .1)); t.arh.g += g.a * k * .3 * deep; t.arh.r *= 1. - max(g.a - .6, 0.) * k * deep; }
    #endif
    alb = t.alb; dh = t.dh * (m3.z * turn);
    if (units > 0) { // every tile has its own tone and gloss, sits a little askew and is slightly bowed: fades out when a pixel sees several of them
      int mode = units >> 12; float k = 1. - smoothstep(.2, .7, max(max(abs(dx.x), abs(dy.x)) * float(units & 63), max(abs(dx.y), abs(dy.y)) * float((units >> 6) & 63)) / exp2(uMipBias)); if (mode == 2) k *= .6; alb *= 1. + (uh.w - .5) * .07 * k; rough *= 1. + (uh.z - .5) * .12 * k;
      if (mode == 3) { vec2 q = floor(uv0 * 2.); alb *= 1. + .05 * k * turn * dot(mod(q.x + q.y, 2.) < .5 ? T : B, V); } // pile leans: quarter-turned carpet tiles look lighter or darker with the direction of view
      else if (mode != 2) { vec2 tilt = ((uh.xw - .5) * .006 + uf * .004) * k; dh += tilt; s.coatN = normalize(Ng + T * tilt.x + B * tilt.y); } }
    s.micro = mix(1., t.arh.r, .9); ao *= s.micro; s.height = t.arh.b; rough *= mix(1., 2. * t.arh.g, m3.w);
    s.cavity *= mix(1., clamp(.62 + t.arh.b * .76, 0., 1.), m6.x); // dirt and contact darkening settle in the low parts of the relief
  } else rough *= 1. + broad * .1;
  #ifdef INSTANCED
  if (int(m4.z) == 7) { // car paint: the instance variant picks the colour, flakes glitter close by
    int k = vIds.w & 7; tint = k == 0 ? vec3(.80, .81, .80) : k == 1 ? vec3(.0055, .006, .007) : k == 2 ? vec3(.055, .062, .07) : k == 3 ? vec3(.42, .44, .46) : k == 4 ? vec3(.013, .042, .12) : k == 5 ? vec3(.26, .012, .014) : k == 6 ? vec3(.46, .40, .31) : vec3(.012, .05, .032);
    s.metal = k == 0 || k == 1 || k == 5 ? 0. : .55; if (dist < 12.) { float f = hash12(floor(vUv * 900.)); dh += (vec2(f, fract(f * 57.3)) - .5) * .22 * s.metal * (1. - smoothstep(3., 12., dist)); } }
  else { if (m4.z > 7.5) tint = texelFetch(uMatTex, ivec2(vIds.w & 7, int(m4.z) - 8), 0).rgb * vCol.rgb; /* clothes: one of eight colours */ alb *= 1. + (vInst.y - .5) * .07; }
  #endif
#endif
#if !defined(INSTANCED) && !defined(FOLIAGE) && !defined(PREPASS)
  if ((fl & F_SEAMS) != 0) alb *= seams(Ng, px, py);
#endif
  alb *= tint; alb *= 1. + broad * .16 * m6.x; rough *= 1. + (mac2.r - .5) * .5 * m6.y;
  if ((fl & F_TRI) == 0) s.N = normalize(Ng + T * dh.x + B * dh.y); s.T = T; float nv = dot(s.N, V); if (nv < .02) s.N = normalize(s.N + V * (.02 - nv));
#if QUALITY >= 1 && !defined(FOLIAGE)
  { float pixel = dist * uPixelAngle, wk = m7.z * uWear.y, edge = 0., crease = 0., er = m7.w * uWear.z;
    #ifndef PREPASS // the prepass writes the normals that this reads
    if (max(er * 4., .02) > pixel && m7.z + m7.w > 0. && uObj.z < .5) { vec3 b = edgeBend(px, py, Ng, er, pixel, edge, crease); s.N = normalize(s.N + b); s.coatN = normalize(s.coatN + b); }
    #endif
    #ifndef INSTANCED
    { float foot = pixel / max(abs(dot(V, Ng)), .15), soft = 1. - smoothstep(.44, .58, min((fl & F_WET) != 0 && uWet > .01 ? rough : m0.a, s.coat > .02 ? m1.z : 1.)); if (wk * soft > 0. && foot < .3) { // nothing poured, ground or rolled is a plane: the mirror images of lamps waver by tenths of a degree. The material decides, softly: a gloss map that crosses a limit would draw its contour
      vec2 g = (textureLod(uMapArr, vec3(mp * vec2(.2, .3), 7.), max(log2(foot * .2 * MAP.x), 0.)).rg - .5) * (laid ? .012 : an.y > .6 ? .03 : .02) * (wk * soft); vec3 w = an.y > .6 ? vec3(g.x, 0., g.y) : an.x > an.z ? vec3(0., g.y, g.x) : vec3(g, 0.); s.N = normalize(s.N - w); s.coatN = normalize(s.coatN - w); } }
    #endif
    #ifdef INSTANCED
    hand = 1. - smoothstep(.04, .17, length(vGrip * vec2(1., .6)));
    #endif
    polish = 1. - smoothstep(.52, .68, min(m0.a, s.coat > .02 ? m1.z : 1.));
    if (wk > 0.) wear(alb, rough, s.coatRough, s.coat, s.metal, Ng, vLoc, max(vInside > .5 ? vLoc.y : vW.y, 0.), vInside, vUv, dux * exp2(uMipBias), duy * exp2(uMipBias), mac, mac2, 1. - ssao, edge, crease, wk); }
#endif
  s.sigma = s.metal > .5 ? 0. : smoothstep(.55, .95, rough) * .8;
  // ---- rain: damp film everywhere (glossier where the relief is low), puddles in the low spots of flat ground
  if ((fl & F_WET) != 0 && uWet > 0.) {
    float hold = mt(7).x; // share of the rain that stays: asphalt 1, pavers drain through their joints
    float flat_ = smoothstep(.75, .97, Ng.y), low = .5 - s.height, field = texture(uMapArr, vec3(mp * vec2(.047, .061) + .11, 0.)).b * .62 + texture(uMapArr, vec3(mp * .21, 0.)).b * .2 + mac2.g * .18, lvl = mix(1.15, .68, uWet) + (1. - hold) * .2; // about one sixth of a wet road stands under water
    float pud = smoothstep(lvl - .08, lvl + .07, field + low * .4) * flat_, damp = uWet * mix(.55, 1., flat_) * mix(.8, 1., mac.g) * mix(.6, 1., hold), por = clamp((rough - .35) * 1.7, 0., 1.);
    alb *= mix(vec3(1.), mix(vec3(.8), vec3(.3, .31, .32), por), damp); s.coat = max(s.coat, mix(damp * .7, 1., pud)); s.coatF0 = .022; s.coatRough = mix(mix(.3, .42, clamp(s.height + mac2.r * .3, 0., 1.)), .035, smoothstep(0., .85, pud));
    s.coatN = normalize(mix(s.N, Ng + vec3(mac.a - .5, 0., mac2.r - .5) * .003, mix(.45, 1., pud))); s.N = normalize(mix(s.N, Ng, pud * .8)); rough = mix(rough, rough * .75, damp); ao = mix(ao, 1., pud * .7); s.cavity = mix(s.cavity, 1., pud); }
  s.own = (fl & F_WET) != 0 && uWet > .01 ? vec2(rough, s.coatRough) : vec2(m0.a, m1.z); if (s.coat <= .01) s.own.y = 1.;
#if QUALITY >= 1 && !defined(FOLIAGE)
  { vec3 a = dFdx(vN), b = dFdy(vN); float k = dot(a, a) + dot(b, b); if (k > .04) { gThin = smoothstep(.04, .13, k); s.own = max(s.own, vec2(.4 + .16 * gThin)); } } // tubes and rounded edges narrower than six to ten pixels: every ray meets another part of the room and no neighbour helps to average, so rods became dotted lines. They take the smooth light of the wide lobe
#endif
  s.alb = alb; s.ao = clamp(ao, 0., 1.); s.rough = clamp(rough, LEAST, 1.); s.F0 = mix(vec3(.08 * m4.x), alb, s.metal);
  return s;
}
`;
