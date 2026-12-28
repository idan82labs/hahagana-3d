// Ground-truth ambient occlusion with a visibility bitmask. Every slice integrates the cosine-weighted visible arc exactly (sectors are uniform in
// the CDF of cos(theta - n)|sin theta|, so a popcount IS the integral), samples have a finite thickness (mullions and chair legs do not smear dark
// halos), and consecutive samples on one continuous surface are joined so walls stay closed with few steps.
// Passes: 4 depth mips (rotated grid) -> bitmask AO (full or half res) -> reprojected accumulation -> joint bilateral filter to full-res RG8 (G.uAOTex): r = AO,
// g = 1, free for the sun shadow of moving things (stage afterPrepass, README). Where something drives past (uWays, taa.js) few frames count, and once it is gone the average starts anew: no dark trail on the road.
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON } from './glsl/common.glsl.js';

const VIEWPOS = /* glsl */`uniform vec4 uProj; uniform sampler2D uZ1, uZ2, uZ3, uZ4;
vec3 viewPos(vec2 px, float z) { return vec3((px * uProj.xy + uProj.zw) * z, -z); } // px in internal pixels, z = distance along the view axis
float zAt(vec2 px, int lod) { ivec2 q = clamp(ivec2(px) >> lod, ivec2(0), max((ivec2(uResolution) >> lod) - 1, ivec2(0)));
  if (lod == 0) return linearDepth(texelFetch(uSceneDepth, q, 0).r); if (lod == 1) return texelFetch(uZ1, q, 0).r; if (lod == 2) return texelFetch(uZ2, q, 0).r; if (lod == 3) return texelFetch(uZ3, q, 0).r; return texelFetch(uZ4, q, 0).r; }
vec3 normalAt(ivec2 p) { return octDecode(texelFetch(uSceneNormal, p, 0).rg); }
`;
const MIP = /* glsl */`${COMMON} uniform highp sampler2D uSrc; uniform int uRaw; layout(location=0) out vec4 o;
void main() { ivec2 p = ivec2(gl_FragCoord.xy); ivec2 q = min(p * 2 + (p.yx & 1), textureSize(uSrc, 0) - 1); float d = texelFetch(uSrc, q, 0).r; o = vec4(uRaw == 1 ? linearDepth(d) : d, 0., 0., 1.); }`;

const MAIN = /* glsl */`${COMMON} ${VIEWPOS}
uniform int uSlices, uSteps, uHalf; uniform vec2 uDist; // sample distribution: exponent, reach beyond the radius (crossing points are clipped exactly)
 uniform vec4 uAO; // x radius near, y radius far (metres), z thickness, w max radius in pixels
uniform highp sampler2D uWays; layout(location=0) out vec4 o; // r = AO, g = distance, negative: something that drives is seen from here
bool drives(ivec2 p) { int k = int(texelFetch(uSceneNormal, p, 0).a * 255. + .5); return k > 0 && k < 255 && texelFetch(uWays, ivec2(3, k), 0).x > 0.; }
float acosFast(float x) { float a = abs(x), r = (1.5707288 + a * (-.2121144 + a * (.0742610 - .0187293 * a))) * sqrt(max(0., 1. - a)); return x < 0. ? PI - r : r; }
uint popcount(uint v) { v = v - ((v >> 1u) & 0x55555555u); v = (v & 0x33333333u) + ((v >> 2u) & 0x33333333u); return (((v + (v >> 4u)) & 0x0F0F0F0Fu) * 0x01010101u) >> 24u; }
void main() {
  vec2 px = uHalf == 1 ? floor(gl_FragCoord.xy) * 2. + .5 + vec2(uFrame & 1, (uFrame >> 1) & 1) : gl_FragCoord.xy; ivec2 ip = ivec2(px); float d = texelFetch(uSceneDepth, ip, 0).r;
  if (isSkyDepth(d)) { o = vec4(1., 6e4, 0., 0.); return; }
  float z = linearDepth(d); vec3 P = viewPos(px, z), N = normalAt(ip), V = normalize(-P); P += N * z * 6e-4;
  vec2 rnd = blueNoise2(gl_FragCoord.xy); float rs = blueNoise(gl_FragCoord.xy, 3), xi = blueNoise(gl_FragCoord.xy, 5);
  float radius = mix(uAO.x, uAO.y, smoothstep(6., 90., z)), rpx = min(radius / (uProj.x * z), uAO.w);
  if (rpx < 1.2) { o = vec4(1., z, 0., 0.); return; }
  float sumV = 0., sumW = 0.; bool near = drives(ip);
  for (int s = 0; s < uSlices; s++) {
    float phi = (float(s) + rnd.x) * PI / float(uSlices); vec2 om = vec2(cos(phi), sin(phi));
    vec3 D = vec3(om, 0.), oD = D - dot(D, V) * V, ax = normalize(cross(oD, V)), pN = N - ax * dot(N, ax); float pl = max(length(pN), 1e-4), cn = clamp(dot(pN, V) / pl, -1., 1.), n = (dot(oD, pN) < 0. ? -1. : 1.) * acosFast(cn), sn = sin(n); cn = cos(n);
    float hL = n - .5 * PI, hR = n + .5 * PI, aL = .25 * (-cos(2. * hL - n) + cn + 2. * hL * sn), tot = max(cn + n * sn, 1e-4); uint mask = 0u;
    for (int side = 0; side < 2; side++) {
      float sg = side == 0 ? 1. : -1., prevF = side == 0 ? 1. : 0., prevR = 0., lim = radius * mix(.55, 1., xi), prevW = 1. / z; vec3 prevS = vec3(0.); vec2 dir = om * sg; vec3 dr = vec3(dir * uProj.xy, 0.);
      float prevM = dot(N, dr) / min(dot(N, P), -1e-4);                                         // slope of 1/z along the march for the plane we are on (exact, from the normal)
      for (int k = 0; k < uSteps; k++) {
        float t = pow((float(k) + fract(rs + float(s * 2 + side) * .618034)) / float(uSteps), uDist.x) * uDist.y; vec2 q = floor(px + dir * max(t * rpx, 1.3 + float(k))) + .5;
        if (any(lessThan(q, vec2(0.))) || any(greaterThanEqual(q, uResolution))) break;
        float rp = length(q - px); int lod = clamp(int(log2(rp) - 2.7), 0, 4); float sz = zAt(q, lod); vec3 X = viewPos(q, sz), S = X - P, E = S - prevS, M = normalAt(ivec2(q)); float len2 = dot(S, S);
        // same surface as the previous sample? Compare the two tangent planes in (pixel, 1/z) space, where planes are straight lines: equal, or meeting between the samples
        float w1 = 1. / sz, m1 = dot(M, dr) / min(dot(M, X), -1e-4), D0 = prevW - (w1 + m1 * (prevR - rp)), D1 = prevW + prevM * (rp - prevR) - w1, eps = .004 * w1; bool joined = abs(D0) < eps || abs(D1) < eps;
        if (!joined && D0 * D1 < 0.) { // the planes meet between the samples: a real corner if the new surface is still there half way back to it
          float r = mix(prevR, rp, D0 / (D0 - D1)), rm = .5 * (r + rp), wm = w1 + m1 * (rm - rp); joined = abs(1. / zAt(px + dir * rm, max(lod - 1, 0)) - wm) < .012 * w1;
          if (joined) { vec3 C = viewPos(px + dir * r, 1. / (w1 + m1 * (r - rp))) - P; if (dot(C, C) < lim * lim && dot(prevS, prevS) < lim * lim) { prevS = C; E = S - C; } }
        }
        prevR = rp; prevW = w1; prevM = m1;
        if (len2 > lim * lim) { // leaves the radius: use the point where the surface crosses it, or skip an unrelated surface
          if (!joined || dot(prevS, prevS) >= lim * lim) { prevS = S; prevF = -1.; continue; }
          float A = dot(E, E), B_ = dot(prevS, E), C_ = dot(prevS, prevS) - lim * lim; vec3 S2 = prevS + E * clamp((-B_ + sqrt(max(B_ * B_ - A * C_, 0.))) / max(A, 1e-8), 0., 1.); prevS = S; S = S2; len2 = dot(S, S);
        } else { if (prevF < 0.) joined = false; prevS = S; }
        float cF = clamp(dot(S, V) / sqrt(max(len2, 1e-10)), -1., 1.); vec3 B = S - V * uAO.z; float cB = clamp(dot(B, V) / max(length(B), 1e-5), -1., 1.);
        // angles -> position in the cosine-weighted CDF of this slice
        vec2 th = clamp(sg * vec2(acosFast(cF), acosFast(cB)), hL, hR), a = .25 * (-cos(2. * th - n) + cn + 2. * th * sn), F = saturate((aL + sign(th) * a) / tot);
        float lo = min(F.x, F.y), hi = max(F.x, F.y); if (joined) { lo = min(lo, prevF); hi = max(hi, prevF); }
        prevF = len2 >= lim * lim * .999 ? -1. : F.x;
        int b0 = int(ceil(clamp(lo * 32. - xi, 0., 32.))), b1 = int(ceil(clamp(hi * 32. - xi, 0., 32.))), c = b1 - b0;
        if (c >= 32) mask = 0xFFFFFFFFu; else if (c > 0) mask |= ((1u << uint(c)) - 1u) << uint(b0); if (c > 0 && !near) near = drives(ivec2(q));
      }
    }
    float w = pl * tot; sumV += w * (1. - float(popcount(mask)) / 32.); sumW += w;
  }
  float ao = sumV / max(sumW, 1e-4); ao = mix(1., ao, smoothstep(1.2, 4., rpx)); o = vec4(ao, near ? -z : z, 0., 0.);
}`;

const TEMPORAL = /* glsl */`${COMMON} uniform sampler2D uCur, uHist; uniform int uHalf; uniform vec3 uTemp; layout(location=0) out vec4 o; // uTemp: x max samples, y reset, z samples that the history may count for (it comes from another internal size)
void main() {
  ivec2 ip = ivec2(gl_FragCoord.xy); vec2 cur = texelFetch(uCur, ip, 0).rg; float near = step(cur.y, 0.); cur.y = abs(cur.y); vec2 px = uHalf == 1 ? floor(gl_FragCoord.xy) * 2. + .5 + vec2(uFrame & 1, (uFrame >> 1) & 1) : gl_FragCoord.xy;
  if (cur.y > 5e4 || uTemp.y > .5) { o = vec4(cur.x, cur.y, 1., near); return; }
  float d = texelFetch(uSceneDepth, ivec2(px), 0).r; vec4 pc = uPrevViewProj * vec4(worldFromDepth(px / uResolution, d), 1.); vec2 sz = vec2(textureSize(uHist, 0)), h = (pc.xy / pc.w * .5 + .5) * sz - .5; ivec2 b = ivec2(floor(h)); vec2 f = h - vec2(b);
  float w = 0., was = 0.; vec3 s = vec3(0.); for (int i = 0; i < 4; i++) { ivec2 c = ivec2(i & 1, i >> 1), q = b + c; if (any(lessThan(q, ivec2(0))) || any(greaterThanEqual(q, ivec2(sz)))) continue; vec4 v = texelFetch(uHist, q, 0); float k = (c.x == 1 ? f.x : 1. - f.x) * (c.y == 1 ? f.y : 1. - f.y) * step(abs(v.g - pc.w), .03 * pc.w + .02); s += v.rgb * k; w += k; was = max(was, v.a * step(1e-3, k)); }
  if (w < .05 || pc.w <= 0. || was > near) { o = vec4(cur.x, cur.y, 1., near); return; }
  s /= w; float n = min(min(s.b, uTemp.z) + 1., near > 0. ? 3. : uTemp.x); o = vec4(mix(s.r, cur.x, 1. / n), cur.y, n, near);
}`;

const FILTER = /* glsl */`${COMMON} ${VIEWPOS} uniform sampler2D uCur; uniform int uHalf, uRad; uniform float uPower; layout(location=0) out vec4 o;
void main() {
  ivec2 ip = ivec2(gl_FragCoord.xy); float d = texelFetch(uSceneDepth, ip, 0).r; if (isSkyDepth(d)) { o = vec4(1.); return; }
  float z = linearDepth(d); vec3 P = viewPos(gl_FragCoord.xy, z), N = normalAt(ip); ivec2 lim = textureSize(uCur, 0) - 1; float k = uHalf == 1 ? .5 : 1.; ivec2 c0 = ivec2(gl_FragCoord.xy * k);
  vec4 c = texelFetch(uCur, min(c0, lim), 0); float n = c.b; int R = uHalf == 1 ? (n > 8. ? 1 : 2) : (n > 40. ? 0 : n > 14. ? 1 : 2); float sum = 0., wsum = 0., sig = 1. / (z * uProj.x * 2.5 + .004); vec2 ctr = gl_FragCoord.xy * k - .5;
  for (int y = -R; y <= R; y++) for (int x = -R; x <= R; x++) { ivec2 q = c0 + ivec2(x, y); if (any(lessThan(q, ivec2(0))) || any(greaterThan(q, lim))) continue; vec4 v = texelFetch(uCur, q, 0);
    vec2 qp = uHalf == 1 ? vec2(q) * 2. + 1. : vec2(q) + .5; vec3 Q = viewPos(qp, v.g) - P; vec2 dd = vec2(q) - ctr; float w = exp(-.28 * dot(dd, dd)) * exp(-abs(dot(Q, N)) * sig * .5); vec3 M = normalAt(min(ivec2(qp), ivec2(uResolution) - 1)); w *= pow(saturate(dot(M, N)), 12.) + 1e-5; sum += v.r * w; wsum += w; }
  float ao = wsum > 1e-6 ? sum / wsum : c.r; ao = pow(saturate(ao), uPower); o = vec4(saturate(ao + (texelFetch(uBlueNoise, ip & 63, 0).r - .5) / 255.), 1., 1., 1.);
}`;

export function createGTAO(gfx) {
  const U = () => ({ uProj: { value: new THREE.Vector4() }, uZ1: { value: null }, uZ2: { value: null }, uZ3: { value: null }, uZ4: { value: null }, uHalf: { value: 0 } });
  const mip = gfx.material('gtao-mip', MIP, { uSrc: { value: null }, uRaw: { value: 1 } }), sh = U();
  const main = gfx.material('gtao', MAIN, { ...sh, uSlices: { value: 2 }, uSteps: { value: 4 }, uDist: { value: new THREE.Vector2(2, 1) }, uAO: { value: new THREE.Vector4(.8, 2.6, .2, 300) }, uWays: gfx.ways });
  const temp = gfx.material('gtao-temporal', TEMPORAL, { uCur: { value: null }, uHist: { value: null }, uHalf: sh.uHalf, uTemp: { value: new THREE.Vector3(10, 1, 0) } });
  const filt = gfx.material('gtao-filter', FILTER, { ...sh, uCur: { value: null }, uRad: { value: 2 }, uPower: { value: 1.0 } });
  const white = G.uAOTex.value, F32 = !!gfx.gl.getExtension('EXT_color_buffer_float'), type = F32 ? THREE.FloatType : THREE.HalfFloatType, NN = { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter };
  let T, W = 0, H = 0, S = null; const sizes = gfx.sizes((W, H, half) => {
    const w = half ? W >> 1 : W, h = half ? H >> 1 : H, t = (name, o) => gfx.target(w, h, { name, ...NN, ...o }); return { Z: [1, 2, 3, 4].map(i => gfx.target(W >> i, H >> i, { type, format: THREE.RedFormat, name: 'z' + i, ...NN })), raw: t('aoRaw', { format: THREE.RGFormat }), a: t('aoA'), b: t('aoB'), out: gfx.target(W, H, { type: THREE.UnsignedByteType, format: THREE.RGFormat, name: 'ao' }) };
  }, s => { for (const t of [...s.Z, s.raw, s.a, s.b, s.out]) t.dispose(); });
  const drop = () => { sizes.clear(); S = null; };
  const run = (m, t) => { m.uniformsNeedUpdate = true; gfx.draw(m, t); };
  const arg = k => gfx.ctx.params?.get(k)?.split(',').map(Number), off = arg('ao')?.[0] === 0, tune = arg('aoq'), thick = arg('aoz'); if (thick) main.uniforms.uAO.value.z = thick[0]; // tuning: ?aoq=slices,steps &aoz=thickness
  return {
    settings: main.uniforms, filter: filt.uniforms,
    resize(w, h, targets) { T = targets; W = w; H = h; }, lost: drop, trim() { if (S) sizes.trim(); }, ahead(w, h) { if (S) sizes.ahead(w, h, s => [...s.Z, s.raw, s.a, s.b, s.out]); },
    render(q, still, first) {
      const level = off ? 0 : q.gtao ?? 1; if (!level) { drop(); G.uAOTex.value = white; T.ao = null; return; }
      const h = level < 1 ? 1 : 0, was = S; S = sizes.get(W, H, h); const other = was && was !== S ? was.a : null; // the history of the size before
      const e = gfx.cam.projectionMatrix.elements; sh.uProj.value.set(2 / (e[0] * W), 2 / (e[5] * H), (e[8] - 1) / e[0], (e[9] - 1) / e[5]); sh.uHalf.value = h; ['uZ1', 'uZ2', 'uZ3', 'uZ4'].forEach((k, i) => { sh[k].value = S.Z[i].texture; });
      const u = main.uniforms; u.uSlices.value = tune ? tune[0] : q.name === 'ultra' ? 3 : 2; u.uSteps.value = tune ? tune[1] : h ? 4 : 5; u.uAO.value.w = H * .38;
      let src = T.depth; for (let i = 0; i < 4; i++) { mip.uniforms.uSrc.value = src; mip.uniforms.uRaw.value = i ? 0 : 1; run(mip, S.Z[i]); src = S.Z[i].texture; }
      run(main, S.raw); [S.a, S.b] = [S.b, S.a]; temp.uniforms.uCur.value = S.raw.texture; temp.uniforms.uHist.value = (other || S.b).texture; temp.uniforms.uTemp.value.set(still > 0 ? 64 : 12, first || !was ? 1 : 0, other ? 8 : 1e3); run(temp, S.a); filt.uniforms.uCur.value = S.a.texture; run(filt, S.out); T.ao = S.out; G.uAOTex.value = S.out.texture;
    },
  };
}
