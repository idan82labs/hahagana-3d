// Helpers of the vehicle generators: bounding volume hierarchy, ambient occlusion per vertex, and a small software renderer for checking models.
// Built on first use by veh_kit.native() (cc -O2 -shared). Frame: metres, z up.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <float.h>
typedef struct { float x, y, z; } v3;
static inline v3 V(float x, float y, float z) { v3 r = {x, y, z}; return r; }
static inline v3 add(v3 a, v3 b) { return V(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline v3 sub(v3 a, v3 b) { return V(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline v3 mul(v3 a, float s) { return V(a.x * s, a.y * s, a.z * s); }
static inline v3 had(v3 a, v3 b) { return V(a.x * b.x, a.y * b.y, a.z * b.z); }
static inline float dot(v3 a, v3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline v3 cross(v3 a, v3 b) { return V(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static inline v3 nrm(v3 a) { float l = sqrtf(dot(a, a)); return l > 1e-20f ? mul(a, 1 / l) : V(0, 0, 1); }
static inline float clampf(float x, float a, float b) { return x < a ? a : x > b ? b : x; }
static inline v3 mixv(v3 a, v3 b, float t) { return add(mul(a, 1 - t), mul(b, t)); }

// ------------------------------------------------------------------ hierarchy
typedef struct { float lo[3], hi[3]; int a, n; } Node; // n > 0: leaf with tris a..a+n, else children a, a+1
typedef struct { Node *nd; int nn; int *id; const float *P; const int *I; } Bvh;
static float *cen_; static int ax_;
static int cmp(const void *a, const void *b) { float d = cen_[*(const int *)a * 3 + ax_] - cen_[*(const int *)b * 3 + ax_]; return d < 0 ? -1 : d > 0; }
static void build(Bvh *b, int k, int s, int n) {
  Node *q = &b->nd[k]; for (int c = 0; c < 3; c++) { q->lo[c] = 1e30f; q->hi[c] = -1e30f; }
  float cl[3] = {1e30f, 1e30f, 1e30f}, ch[3] = {-1e30f, -1e30f, -1e30f};
  for (int i = s; i < s + n; i++) { int t = b->id[i]; for (int v = 0; v < 3; v++) for (int c = 0; c < 3; c++) { float x = b->P[b->I[t * 3 + v] * 3 + c]; if (x < q->lo[c]) q->lo[c] = x; if (x > q->hi[c]) q->hi[c] = x; } for (int c = 0; c < 3; c++) { float x = cen_[t * 3 + c]; if (x < cl[c]) cl[c] = x; if (x > ch[c]) ch[c] = x; } }
  if (n <= 4) { q->a = s; q->n = n; return; }
  ax_ = 0; for (int c = 1; c < 3; c++) if (ch[c] - cl[c] > ch[ax_] - cl[ax_]) ax_ = c;
  qsort(b->id + s, n, sizeof(int), cmp); int m = n / 2, l = b->nn; b->nn += 2; q->a = l; q->n = 0; build(b, l, s, m); build(b, l + 1, s + m, n - m);
}
static Bvh *mk(const float *P, const int *I, int nt) {
  Bvh *b = malloc(sizeof *b); b->nd = malloc(sizeof(Node) * (2 * nt + 2)); b->nn = 1; b->id = malloc(sizeof(int) * (nt + 1)); b->P = P; b->I = I; cen_ = malloc(sizeof(float) * 3 * (nt + 1));
  for (int t = 0; t < nt; t++) { b->id[t] = t; for (int c = 0; c < 3; c++) cen_[t * 3 + c] = (P[I[t * 3] * 3 + c] + P[I[t * 3 + 1] * 3 + c] + P[I[t * 3 + 2] * 3 + c]) / 3; }
  build(b, 0, 0, nt); free(cen_); return b;
}
static void rm(Bvh *b) { free(b->nd); free(b->id); free(b); }
/** first hit distance, or tmax. any = stop at the first one found */
static float hit(const Bvh *b, v3 o, v3 d, float tmax, int any, int *tri) {
  int st[64], sp = 0; st[sp++] = 0; float ox[3] = {o.x, o.y, o.z}, inv[3] = {1 / (fabsf(d.x) < 1e-12f ? 1e-12f : d.x), 1 / (fabsf(d.y) < 1e-12f ? 1e-12f : d.y), 1 / (fabsf(d.z) < 1e-12f ? 1e-12f : d.z)};
  while (sp) { const Node *q = &b->nd[st[--sp]]; float t0 = 0, t1 = tmax; for (int c = 0; c < 3; c++) { float a = (q->lo[c] - ox[c]) * inv[c], e = (q->hi[c] - ox[c]) * inv[c]; if (a > e) { float w = a; a = e; e = w; } if (a > t0) t0 = a; if (e < t1) t1 = e; } if (t0 > t1) continue;
    if (!q->n) { st[sp++] = q->a; st[sp++] = q->a + 1; continue; }
    for (int i = q->a; i < q->a + q->n; i++) { int t = b->id[i]; const float *A = b->P + b->I[t * 3] * 3, *B = b->P + b->I[t * 3 + 1] * 3, *C = b->P + b->I[t * 3 + 2] * 3; v3 e1 = V(B[0] - A[0], B[1] - A[1], B[2] - A[2]), e2 = V(C[0] - A[0], C[1] - A[1], C[2] - A[2]), p = cross(d, e2); float det = dot(e1, p); if (fabsf(det) < 1e-14f) continue; float f = 1 / det; v3 s = V(o.x - A[0], o.y - A[1], o.z - A[2]); float u = dot(s, p) * f; if (u < 0 || u > 1) continue; v3 r = cross(s, e1); float w = dot(d, r) * f; if (w < 0 || u + w > 1) continue; float h = dot(e2, r) * f; if (h > 1e-5f && h < tmax) { tmax = h; if (tri) *tri = t; if (any) return h; } } }
  return tmax;
}
static inline void basis(v3 n, v3 *t, v3 *b) { *t = nrm(fabsf(n.z) < .9f ? cross(V(0, 0, 1), n) : cross(V(1, 0, 0), n)); *b = cross(n, *t); }
static inline float rnd(unsigned *s) { *s = *s * 1664525u + 1013904223u; return (*s >> 8) / 16777216.f; }

/** out[i] = share of the hemisphere above point i that is free (cosine weighted). Occluders further than maxd fade out. foot = half width, y0, y1 of the shaded ground (z = 0) below the thing */
void ao(const float *P, const float *N, int n, const float *Q, const int *I, int nt, int rays, float maxd, const float *foot, float *out) {
  Bvh *b = mk(Q, I, nt);
  for (int i = 0; i < n; i++) { v3 nn = nrm(V(N[i * 3], N[i * 3 + 1], N[i * 3 + 2])), o = add(V(P[i * 3], P[i * 3 + 1], P[i * 3 + 2]), mul(nn, .003f)), t, u; basis(nn, &t, &u); float s = 0; unsigned r = 77;
    for (int k = 0; k < rays; k++) { float a = (k + rnd(&r)) / rays, ph = 6.2831853f * (k * .61803399f + .17f), c = sqrtf(1 - a), q = sqrtf(a); v3 d = add(add(mul(t, q * cosf(ph)), mul(u, q * sinf(ph))), mul(nn, c)); float h = hit(b, o, d, maxd, 1, 0), v = h < maxd ? sqrtf(h / maxd) * .35f : 1;
      if (foot && d.z < -.02f) { float g = -o.z / d.z; if (g < h || h >= maxd) { float x = o.x + d.x * g, y = o.y + d.y * g, e = fmaxf(fabsf(x) - foot[0], fmaxf(foot[1] - y, y - foot[2])); v = fminf(v, clampf(.25f + e * 2.2f, .12f, 1)); } } s += v; }
    out[i] = s / rays; }
  rm(b);
}

// ------------------------------------------------------------------ renderer
// materials: 16 floats each: r g b rough | metal coat glass(1) opacity | emission r g b | flags: 1 = checker print not used
static v3 SUN; static int dusk_, mode_, flat_;
static float bandh(float a) { return flat_ ? .08f : .05f + .035f * sinf(a * 3.1f + 1) + .03f * sinf(a * 7.7f) + .018f * sinf(a * 19.f + 2) + .012f * (sinf(a * 53) > .2f); }
static v3 env(v3 d, float rough) {
  if (mode_ == 2) { float a = atan2f(d.y, d.x), e = asinf(clampf(d.z, -1, 1)); (void)a; float s = sinf(e * 40); return s > 0 ? V(1, 1, 1) : V(.02f, .02f, .02f); }
  float w = .02f + rough * .35f; v3 c;
  v3 zen = dusk_ ? V(.10f, .17f, .36f) : V(.27f, .45f, .80f), hor = dusk_ ? V(.62f, .40f, .30f) : V(.86f, .92f, 1.0f); float z = d.z; float t = powf(clampf(z, 0, 1), .55f);
  v3 sky = mixv(hor, zen, t); if (dusk_) sky = mul(sky, .8f + .5f * clampf(-d.y * .7f - d.x * .5f, 0, 1));
  float az = atan2f(d.y, d.x), h = bandh(az), g = clampf((z - h) / w + .5f, 0, 1); v3 land = mul(dusk_ ? V(.035f, .035f, .045f) : V(.13f, .15f, .12f), 1.f);
  c = mixv(land, sky, g); float gr = clampf(-z / (w * .7f) + .3f, 0, 1); v3 road = dusk_ ? V(.055f, .055f, .06f) : V(.24f, .235f, .225f); road = mul(road, 1 - .45f * clampf(-z, 0, 1)); c = mixv(c, road, gr);
  if (!dusk_) { float s = clampf(dot(d, SUN), 0, 1), e = 2 / (rough * rough * 60 + .0012f); c = add(c, mul(V(1, .93f, .82f), 14 * powf(s, e) * clampf(.25f / (rough * 8 + .1f), 0, 1))); }
  return c;
}
static v3 irr(v3 n) { float u = n.z * .5f + .5f; v3 s = dusk_ ? V(.30f, .30f, .40f) : V(.55f, .68f, .92f), g = dusk_ ? V(.045f, .045f, .05f) : V(.20f, .195f, .185f); return mixv(g, s, u * u * (3 - 2 * u) * .75f + u * .25f); }

typedef struct { int W, H; float m[16]; v3 eye; } Cam;
static void look(Cam *c, const float *eye, const float *at, float fov, int W, int H, float ortho) {
  v3 e = V(eye[0], eye[1], eye[2]), f = nrm(sub(V(at[0], at[1], at[2]), e)), up = fabsf(f.z) > .999f ? V(0, 1, 0) : V(0, 0, 1), r = nrm(cross(f, up)), u = cross(r, f); c->eye = e; c->W = W; c->H = H; float s = ortho > 0 ? H / ortho : H * .5f / tanf(fov * .00872664626f);
  float M[16] = {r.x, r.y, r.z, -dot(r, e), u.x, u.y, u.z, -dot(u, e), f.x, f.y, f.z, -dot(f, e), s, ortho, 0, 0}; memcpy(c->m, M, sizeof M);
}
static inline v3 proj(const Cam *c, v3 p) { const float *m = c->m; float x = m[0] * p.x + m[1] * p.y + m[2] * p.z + m[3], y = m[4] * p.x + m[5] * p.y + m[6] * p.z + m[7], z = m[8] * p.x + m[9] * p.y + m[10] * p.z + m[11]; if (m[13] > 0) return V(c->W * .5f + x * m[12], c->H * .5f - y * m[12], z); return V(c->W * .5f + x / z * m[12], c->H * .5f - y / z * m[12], z); }

#define LAY 5
typedef struct { float z; int t; float u, v; } Frag;
/** P N (nv x 3), C (nv x 4: tint, ao), I (nt x 3), M (nt material), T (material table). view: eye, target, fov, ortho height (0 = perspective). opts: 0 dusk, 1 mode (0 lit, 1 normals, 2 stripes, 3 clay, 4 ao), 2 exposure, 3 ground on, 4 sample grid, 5 lights on, 6 cull back faces */
void render(const float *P, const float *N, const float *C, const int *I, const int *M, int nt, const float *T, const float *view, int W, int H, const float *opts, const float *sun, unsigned char *out) {
  dusk_ = opts[0] > .5f; mode_ = (int)opts[1]; flat_ = opts[7] > .5f; int ss = (int)opts[4], w = W * ss, h = H * ss, ground = opts[3] > .5f, cull = opts[6] > .5f; float lights = opts[5]; SUN = nrm(V(sun[0], sun[1], sun[2])); Cam cam; look(&cam, view, view + 3, view[6], w, h, view[7]); int ortho = view[7] > 0; v3 fwd = V(cam.m[8], cam.m[9], cam.m[10]);
  // sun shadow map
  int SM = 1536; float *sm = malloc(sizeof(float) * SM * SM); for (int i = 0; i < SM * SM; i++) sm[i] = 1e9f; float lo[3] = {1e9f, 1e9f, 1e9f}, hi[3] = {-1e9f, -1e9f, -1e9f}; for (int t = 0; t < nt * 3; t++) for (int c = 0; c < 3; c++) { float x = P[I[t] * 3 + c]; if (x < lo[c]) lo[c] = x; if (x > hi[c]) hi[c] = x; }
  v3 ce = V((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2); float R = .5f * sqrtf((hi[0] - lo[0]) * (hi[0] - lo[0]) + (hi[1] - lo[1]) * (hi[1] - lo[1]) + (hi[2] - lo[2]) * (hi[2] - lo[2])) + .05f; v3 le = add(ce, mul(SUN, R * 2)); Cam sc; look(&sc, &le.x, &ce.x, 0, SM, SM, R * 2);
  for (int t = 0; t < nt; t++) { if (T[M[t] * 16 + 6] > .5f) continue; v3 a[3]; for (int k = 0; k < 3; k++) { const float *q = P + I[t * 3 + k] * 3; a[k] = proj(&sc, V(q[0], q[1], q[2])); } float A = (a[1].x - a[0].x) * (a[2].y - a[0].y) - (a[1].y - a[0].y) * (a[2].x - a[0].x); if (fabsf(A) < 1e-9f) continue; int x0 = fmaxf(0, floorf(fminf(a[0].x, fminf(a[1].x, a[2].x)))), x1 = fminf(SM - 1, ceilf(fmaxf(a[0].x, fmaxf(a[1].x, a[2].x)))), y0 = fmaxf(0, floorf(fminf(a[0].y, fminf(a[1].y, a[2].y)))), y1 = fminf(SM - 1, ceilf(fmaxf(a[0].y, fmaxf(a[1].y, a[2].y))));
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) { float px = x + .5f, py = y + .5f, u = ((a[1].x - px) * (a[2].y - py) - (a[1].y - py) * (a[2].x - px)) / A, v = ((a[2].x - px) * (a[0].y - py) - (a[2].y - py) * (a[0].x - px)) / A, q = 1 - u - v; if (u < 0 || v < 0 || q < 0) continue; float z = u * a[0].z + v * a[1].z + q * a[2].z; if (z < sm[y * SM + x]) sm[y * SM + x] = z; } }
  // ground occlusion on a grid
  int GN = 72; float gx0 = lo[0] - 1.2f, gx1 = hi[0] + 1.2f, gy0 = lo[1] - 1.2f, gy1 = hi[1] + 1.2f, *ga = 0; Bvh *b = 0;
  if (ground && mode_ != 1 && mode_ != 4) { b = mk(P, I, nt); ga = malloc(sizeof(float) * GN * GN); for (int j = 0; j < GN; j++) for (int i = 0; i < GN; i++) { v3 o = V(gx0 + (gx1 - gx0) * i / (GN - 1), gy0 + (gy1 - gy0) * j / (GN - 1), .002f); float s = 0; unsigned r = i * 71 + j * 1237; for (int k = 0; k < 24; k++) { float a = (k + rnd(&r)) / 24, ph = 6.2831853f * (k * .618034f + rnd(&r) * .1f), q = sqrtf(a); v3 d = V(q * cosf(ph), q * sinf(ph), sqrtf(1 - a) + 1e-3f); s += hit(b, o, d, 3, 1, 0) >= 3; } ga[j * GN + i] = s / 24; } rm(b); }
  v3 *S = malloc(sizeof(v3) * nt * 3); for (int t = 0; t < nt * 3; t++) { const float *q = P + I[t] * 3; S[t] = proj(&cam, V(q[0], q[1], q[2])); }
  int BH = 48 * ss; Frag *F = malloc(sizeof(Frag) * w * BH * LAY); float *acc = malloc(sizeof(float) * W * 3);
  for (int by = 0; by < h; by += BH) {
    int be = by + BH < h ? by + BH : h; for (int i = 0; i < w * BH * LAY; i++) { F[i].z = 1e9f; F[i].t = -1; }
    for (int t = 0; t < nt; t++) { v3 *a = S + t * 3; if (!ortho && (a[0].z < .02f || a[1].z < .02f || a[2].z < .02f)) continue; float mny = fminf(a[0].y, fminf(a[1].y, a[2].y)), mxy = fmaxf(a[0].y, fmaxf(a[1].y, a[2].y)); if (mxy < by || mny > be) continue; float A = (a[1].x - a[0].x) * (a[2].y - a[0].y) - (a[1].y - a[0].y) * (a[2].x - a[0].x); if (fabsf(A) < 1e-9f) continue; if (cull && A > 0) continue; // screen y is down: front faces have A < 0
      int x0 = fmaxf(0, floorf(fminf(a[0].x, fminf(a[1].x, a[2].x)))), x1 = fminf(w - 1, ceilf(fmaxf(a[0].x, fmaxf(a[1].x, a[2].x)))), y0 = fmaxf(by, floorf(mny)), y1 = fminf(be - 1, ceilf(mxy)); int glass = T[M[t] * 16 + 6] > .5f; float iz0 = ortho ? 1 : 1 / a[0].z, iz1 = ortho ? 1 : 1 / a[1].z, iz2 = ortho ? 1 : 1 / a[2].z;
      for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) { float px = x + .5f, py = y + .5f, u = ((a[1].x - px) * (a[2].y - py) - (a[1].y - py) * (a[2].x - px)) / A, v = ((a[2].x - px) * (a[0].y - py) - (a[2].y - py) * (a[0].x - px)) / A, q = 1 - u - v; if (u < 0 || v < 0 || q < 0) continue; float z = ortho ? u * a[0].z + v * a[1].z + q * a[2].z : 1 / (u * iz0 + v * iz1 + q * iz2); Frag *f = F + ((y - by) * w + x) * LAY, n = {z, t, u, v}; if (!ortho) { n.u = u * iz0 * z; n.v = v * iz1 * z; }
        if (!glass) { if (z < f[0].z) f[0] = n; } else for (int k = 1; k < LAY; k++) if (z < f[k].z) { Frag o = f[k]; f[k] = n; n = o; if (n.t < 0) break; } } }
    for (int Y = by / ss; Y < (be + ss - 1) / ss; Y++) { memset(acc, 0, sizeof(float) * W * 3);
      for (int sy = 0; sy < ss; sy++) for (int x = 0; x < w; x++) { int y = Y * ss + sy; Frag *f = F + ((y - by) * w + x) * LAY; float sx = (x + .5f - w * .5f) / cam.m[12], sz = (h * .5f - y - .5f) / cam.m[12]; v3 r = V(cam.m[0], cam.m[1], cam.m[2]), u = V(cam.m[4], cam.m[5], cam.m[6]), dir = ortho ? fwd : nrm(add(add(mul(r, sx), mul(u, sz)), fwd)), org = ortho ? add(add(cam.eye, mul(r, sx)), mul(u, sz)) : cam.eye; v3 col = env(dir, .3f); float zg = 1e9f;
        if (mode_ == 2 || mode_ == 1 || mode_ == 4) col = V(.35f, .35f, .37f);
        if (ground && dir.z < -1e-4f) { float t = -org.z / dir.z; v3 p = add(org, mul(dir, t)); zg = dot(sub(p, cam.eye), fwd); if (zg < f[0].z && zg > 0) { float a = 1; if (ga && p.x > gx0 && p.x < gx1 && p.y > gy0 && p.y < gy1) { float i = (p.x - gx0) / (gx1 - gx0) * (GN - 1), j = (p.y - gy0) / (gy1 - gy0) * (GN - 1); int i0 = i, j0 = j; if (i0 > GN - 2) i0 = GN - 2; if (j0 > GN - 2) j0 = GN - 2; float fx = i - i0, fy = j - j0; a = (ga[j0 * GN + i0] * (1 - fx) + ga[j0 * GN + i0 + 1] * fx) * (1 - fy) + (ga[(j0 + 1) * GN + i0] * (1 - fx) + ga[(j0 + 1) * GN + i0 + 1] * fx) * fy; }
              float sh = 1; { v3 q = proj(&sc, p); int i = q.x, j = q.y; if (i >= 0 && j >= 0 && i < SM && j < SM && sm[j * SM + i] < q.z - .01f) sh = 0; } float al = .11f + .018f * sinf(p.x * 311) * sinf(p.y * 277); v3 e = add(mul(irr(V(0, 0, 1)), a), dusk_ ? V(0, 0, 0) : mul(V(2.6f, 2.4f, 2.1f), SUN.z * sh)); col = mul(e, mode_ == 3 ? .35f : al * 1.6f); f[0].t = -1; f[0].z = zg; } }
        for (int o_ = 0; o_ < LAY; o_++) { int k = o_ ? LAY - o_ : 0; if (f[k].t < 0 || (k && f[k].z > f[0].z)) continue; int t = f[k].t; // the opaque surface first, then the panes in front of it, the farthest first
          const int *id = I + t * 3; float U = f[k].u, V_ = f[k].v, Q = 1 - U - V_; const float *m = T + M[t] * 16; v3 n = V(0, 0, 0), tint = n; float ao_ = 0; float bw[3] = {U, V_, Q}; for (int c = 0; c < 3; c++) { const float *q = N + id[c] * 3, *cc = C + id[c] * 4; n = add(n, mul(V(q[0], q[1], q[2]), bw[c])); tint = add(tint, mul(V(cc[0], cc[1], cc[2]), bw[c])); ao_ += cc[3] * bw[c]; } n = nrm(n); int back = dot(n, dir) > 0; if (back) n = mul(n, -1); float nv = clampf(-dot(n, dir), 0, 1); v3 p = add(org, mul(dir, ortho ? f[k].z - dot(sub(org, cam.eye), fwd) : f[k].z / dot(dir, fwd))), rd = sub(dir, mul(n, 2 * dot(dir, n)));
          if (mode_ == 1) { col = V(n.x * .5f + .5f, n.y * .5f + .5f, n.z * .5f + .5f); if (back) col = V(1, 0, 1); continue; } if (mode_ == 4) { col = V(ao_, ao_, ao_); continue; }
          float fr = powf(1 - nv, 5); if (m[6] > .5f) { float F0 = .06f, F1 = F0 + (1 - F0) * fr; v3 tr = had(V(m[0], m[1], m[2]), V(1 - m[7], 1 - m[7], 1 - m[7])); col = add(had(col, mul(tr, 1 - F1)), mul(env(rd, .02f), F1)); continue; }
          v3 base = had(V(m[0], m[1], m[2]), tint); float rough = m[3], met = m[4], coat = m[5]; if (mode_ == 3) { base = V(.42f, .41f, .39f); rough = .6f; met = coat = 0; }
          float sh = 1; { v3 q = proj(&sc, add(p, mul(n, .006f))); int i = q.x, j = q.y; if (i >= 0 && j >= 0 && i < SM && j < SM && sm[j * SM + i] < q.z - .006f) sh = 0; } float nl = clampf(dot(n, SUN), 0, 1) * sh; v3 E = add(mul(irr(n), ao_), dusk_ ? V(0, 0, 0) : mul(V(2.6f, 2.4f, 2.1f), nl)); float so = clampf(ao_ * 1.25f - .05f, 0, 1); if (rd.z < 0) so *= clampf(.35f + p.z * .9f, 0, 1);
          v3 c = had(mul(base, 1 - met), E); v3 F0 = mixv(V(.04f, .04f, .04f), base, met); float rl = 1 - rough; v3 Fs = add(F0, mul(sub(V(fmaxf(rl, F0.x), fmaxf(rl, F0.y), fmaxf(rl, F0.z)), F0), fr)); if (mode_ == 2) { col = mul(env(rd, 0), .3f + .7f * nv); continue; }
          c = add(c, mul(had(Fs, env(rd, rough)), so)); if (coat > 0) { float Fc = (.04f + .96f * fr) * coat; c = add(mul(c, 1 - Fc), mul(env(rd, .02f), Fc * so)); } c = add(c, mul(V(m[8], m[9], m[10]), lights)); col = c; }
        int X = x / ss; float e = opts[2]; v3 k = mul(col, e); // simple filmic curve per sample
        float ch[3] = {k.x, k.y, k.z}; for (int c = 0; c < 3; c++) { float q = mode_ == 1 || mode_ == 4 || mode_ == 2 ? ch[c] : (ch[c] * (2.51f * ch[c] + .03f)) / (ch[c] * (2.43f * ch[c] + .59f) + .14f); acc[X * 3 + c] += clampf(q, 0, 1); } }
      for (int X = 0; X < W * 3; X++) { float v = acc[X] / (ss * ss); v = mode_ == 1 ? v : v <= .0031308f ? v * 12.92f : 1.055f * powf(v, 1 / 2.4f) - .055f; out[Y * W * 3 + X] = (unsigned char)(clampf(v, 0, 1) * 255 + .5f); } } }
  free(F); free(acc); free(S); free(sm); free(ga);
}

// ------------------------------------------------------------------ car bodies: blended profile surfaces (meaning of the curves: veh_car.py)
typedef struct { double x0, dx; int n, _; const double *y; } Tab; // equally spaced samples, straight on beyond the ends
static inline double tab(const Tab *t, double x) {
  double u = (x - t->x0) / t->dx; int n = t->n; if (n == 1) return t->y[0]; if (u <= 0) return t->y[0] + u * (t->y[1] - t->y[0]); if (u >= n - 1) return t->y[n - 1] + (u - n + 1) * (t->y[n - 1] - t->y[n - 2]);
  int i = (int)u; double f = u - i, a = t->y[i], b = t->y[i + 1], m0 = i ? (b - t->y[i - 1]) * .5 : b - a, m1 = i < n - 2 ? (t->y[i + 2] - a) * .5 : b - a, g = 1 - f; return g * g * (1 + 2 * f) * a + f * f * (3 - 2 * f) * b + f * g * (g * m0 - f * m1);
}
static inline double slopek(const Tab *t, double x, double k) { double h = .004; double s = k * (tab(t, x + h) - tab(t, x - h)) / (2 * h); return 1 / sqrt(1 + s * s); }
static inline double slope(const Tab *t, double x) { return slopek(t, x, 1); }
static inline double stp(double a, double b, double x) { double t = (x - a) / (b - a); t = t < 0 ? 0 : t > 1 ? 1 : t; return t * t * (3 - 2 * t); }
#define PW 2.35
static inline double smx(double a, double b, double r) { double u = r + a, v = r + b, m = a > b ? a : b; u = u > 0 ? u : 0; v = v > 0 ? v : 0; if (m > -r) m = -r; if (u <= 0) return m + v; if (v <= 0) return m + u; double h = u > v ? u : v, l = u > v ? v : u; if (l < 1e-6 * h) return m + h; return m + h * pow(1 + pow(l / h, PW), 1 / PW); }
enum { TOP, ROOF, NOSE, TAIL, PLAN, SECT, GH, GHP, BOWF, BOWR, BOWG, RT, RG, RU, ZB, RISE, CR, CRR, KW, GATE, BZF, BZR, NTAB };
typedef struct { double y0, y1, fade, s, k, da, dc, db, ea, ek, eb, on; Tab line; } Feat; // on: 0 = flank (line z(y)), 1 = front, 2 = rear (line z(x))
typedef struct { double on, a0, a1, z0, z1, d, e, ez; } Pad;                       // raised (d > 0) or sunk rectangle
typedef struct { double h, w, y0, y1; Tab x; } Bulge;
typedef struct { Tab t[NTAB]; double yf, yr, R, arc, fl[3], rf, rr, rb, rgate, waist; int gate, nf, nb, np; const Feat *f; const Bulge *b; const Pad *p; } Body;
static double softp(double x, double k) { double q = x / k; return q > 30 ? x : q < -30 ? 0 : k * log1p(exp(q)); }
static double bodyF(const Body *B, double x, double y, double z) {
  const Tab *T = B->t; x = fabs(x); double x2 = x * x, zr = z - tab(T + RISE, y), X = tab(T + PLAN, y) - tab(T + SECT, zr);
  double qo[3] = {0, 0, 0};                                         // how far flank, front and rear stand out
  for (int i = 0; i < B->nf; i++) { const Feat *f = B->f + i; double c = f->on > .5 ? x : y; if (c < f->y0 || c > f->y1) continue; double q = z - tab(&f->line, c), e = 0, w = stp(f->y0, f->y0 + f->fade, c) * (1 - stp(f->y1 - f->fade, f->y1, c)); if (f->s != 0) e -= f->s * softp(q, f->k); if (f->da != 0) { double u = (q - f->dc) / f->db; e -= f->da * exp(-u * u); } if (f->ea != 0) e += f->ea / (1 + exp(-q / f->ek)) * exp(-(q > 0 ? q : 0) / f->eb); qo[(int)(f->on + .5)] += w * e; }
  for (int i = 0; i < B->np; i++) { const Pad *p = B->p + i; double c = p->on > .5 ? x : y; if (c < p->a0 - p->e || c > p->a1 + p->e || z < p->z0 - p->ez || z > p->z1 + p->ez) continue; qo[(int)(p->on + .5)] += p->d * stp(p->a0 - p->e, p->a0 + p->e, c) * (1 - stp(p->a1 - p->e, p->a1 + p->e, c)) * stp(p->z0 - p->ez, p->z0 + p->ez, z) * (1 - stp(p->z1 - p->ez, p->z1 + p->ez, z)); }
  X += qo[0];
  for (int i = 0; i < 2; i++) { double dy = y - (i ? B->yr : B->yf), dz = z - B->R, d = sqrt(dy * dy + dz * dz) - B->arc; if (d > .3 || d < -.12) continue; double e = (d - .01 > 0 ? d - .01 : 0) / B->fl[1]; X += B->fl[0] * exp(-e * e) * stp(-.10, -.02, d + .02) * (1 - stp(0, .25, dz - B->arc)); }
  double a = (x - X) * .97, kf = tab(T + BZF, z), kr = tab(T + BZR, z), f = (y - tab(T + NOSE, z) + tab(T + BOWF, x) * kf - qo[1]) * slopek(T + BOWF, x, kf), r = (tab(T + TAIL, z) + tab(T + BOWR, x) * kr - qo[2] - y) * slopek(T + BOWR, x, kr), t = z - tab(T + TOP, y) + tab(T + CR, y) * x2;
  for (int i = 0; i < B->nb; i++) { const Bulge *b = B->b + i; t -= b->h * (1 - stp(b->w, -b->w, x - tab(&b->x, y)) * (1 - stp(b->y1 - .20, b->y1, y))) * stp(b->y0 - .15, b->y0 + .15, y); } // hollow middle of the bonnet, runs out towards the front edge
  t *= slope(T + TOP, y); double low = smx(smx(smx(a, f, B->rf), r, B->rr), t, tab(T + RT, y)); low = smx(low, tab(T + ZB, y) - z, B->rb);
  double Y = y + x2 * tab(T + KW, y), g = (z - tab(T + ROOF, Y) + tab(T + CRR, y) * x2) * slope(T + ROOF, Y), u = smx((x - tab(T + GH, z) - tab(T + GHP, y)) * .95, g, tab(T + RG, y)); if (B->gate) u = smx(u, (tab(T + GATE, z) + tab(T + BOWG, x) - y) * slope(T + BOWG, x), B->rgate);
  double v = tab(T + TOP, y) - .2 - z; if (v > u) u = v; // the cabin ends below the waist
  double ru = tab(T + RU, y); if (B->waist > 0) ru = ru * stp(-.2, -.2 + B->waist, z - tab(T + TOP, y)) + 1e-4; // where its wall stands close to the flank (vans) the rounding runs out before that, else its end shows as an edge
  return -smx(-low, -u, ru);
}
/** first way out (sign 1) or in (sign -1) along rays o + d s, s <= L */
void body_solve(const Body *B, const double *o, const double *d, int n, double L, double sign, double *out) {
  for (int i = 0; i < n; i++) { const double *p = o + i * 3, *q = d + i * 3; double a = 0, b = L, fa = sign * bodyF(B, p[0], p[1], p[2]), fb = 1; int N = 26; for (int k = 1; k <= N; k++) { double s = L * k / N, f = sign * bodyF(B, p[0] + q[0] * s, p[1] + q[1] * s, p[2] + q[2] * s); b = s; fb = f; if (f > 0) break; a = s; fa = f; }
    if (fb > 0 && fa <= 0) for (int k = 0; k < 40 && b - a > 1e-8; k++) { double w = k % 3 == 2 ? .5 : fa / (fa - fb); w = w < .01 ? .01 : w > .99 ? .99 : w; double m = a + (b - a) * w, f = sign * bodyF(B, p[0] + q[0] * m, p[1] + q[1] * m, p[2] + q[2] * m); if (f > 0) { b = m; fb = f; } else { a = m; fa = f; } }
    double s = (a + b) / 2; for (int c = 0; c < 3; c++) out[i * 3 + c] = p[c] + q[c] * s; }
}
void body_normal(const Body *B, const double *P, int n, double h, double *out) { for (int i = 0; i < n; i++) { const double *p = P + i * 3; double g[3], l = 0; for (int c = 0; c < 3; c++) { double a[3] = {p[0], p[1], p[2]}, b[3] = {p[0], p[1], p[2]}; a[c] += h; b[c] -= h; g[c] = bodyF(B, a[0], a[1], a[2]) - bodyF(B, b[0], b[1], b[2]); l += g[c] * g[c]; } l = sqrt(l) + 1e-30; for (int c = 0; c < 3; c++) out[i * 3 + c] = g[c] / l; } }
void body_value(const Body *B, const double *P, int n, double *out) { for (int i = 0; i < n; i++) out[i] = bodyF(B, P[i * 3], P[i * 3 + 1], P[i * 3 + 2]); }
int body_size(void) { return sizeof(Body); }

// ------------------------------------------------------------------ outline edges in a triangulation
// Forces the edges E (pairs of points) into the triangulation T by swapping diagonals (Sloan), then makes the free edges Delaunay again. ok[i] = 1: edge i is there afterwards.
typedef struct { int a, b, t; } Ek;
typedef struct { const double *U; int *T, *B, *vt; unsigned char *F; int nt; } Tri;
static int ekcmp(const void *x, const void *y) { const Ek *p = x, *q = y; return p->a != q->a ? (p->a < q->a ? -1 : 1) : p->b != q->b ? (p->b < q->b ? -1 : 1) : 0; }
static double or2(const double *U, int a, int b, int c) { return (U[b * 2] - U[a * 2]) * (U[c * 2 + 1] - U[a * 2 + 1]) - (U[b * 2 + 1] - U[a * 2 + 1]) * (U[c * 2] - U[a * 2]); }
static int at3(const int *t, int v) { return t[0] == v ? 0 : t[1] == v ? 1 : t[2] == v ? 2 : -1; }
static int edge3(const int *t, int a, int b) { for (int k = 0; k < 3; k++) if ((t[k] == a && t[(k + 1) % 3] == b) || (t[k] == b && t[(k + 1) % 3] == a)) return k; return -1; }
// triangle that holds the edge a-b (its place in *k), -1 if there is none; with r: else the triangle at a through which the line to b leaves
static int fan(const Tri *g, int a, int b, int *k, int *out) {
  for (int turn = 0; turn < 2; turn++) { int t = g->vt[a], n = 0;
    while (t >= 0 && n++ < 4096) { const int *q = g->T + t * 3; int i = at3(q, a); if (i < 0) break; int x = q[(i + 1) % 3], y = q[(i + 2) % 3];
      if (x == b) { *k = i; return t; } if (y == b) { *k = (i + 2) % 3; return t; }
      if (out && *out < 0 && or2(g->U, a, b, x) < 0 && or2(g->U, a, b, y) > 0) *out = t;
      t = g->B[t * 3 + (turn ? i : (i + 2) % 3)]; if (t == g->vt[a]) break; } }
  return -1; }
static int swap2(Tri *g, int t1, int k, double eps) { int t2 = g->B[t1 * 3 + k]; if (t2 < 0) return 0; int *A = g->T + t1 * 3, *C = g->T + t2 * 3, p = A[k], q = A[(k + 1) % 3], r = A[(k + 2) % 3], j = edge3(C, p, q); if (j < 0) return 0; int s = C[(j + 2) % 3];
  if (or2(g->U, s, q, r) <= eps || or2(g->U, p, s, r) <= eps) return 0;
  int *b1 = g->B + t1 * 3, *b2 = g->B + t2 * 3; unsigned char *f1 = g->F + t1 * 3, *f2 = g->F + t2 * 3; int ps = b2[(j + 1) % 3], sq = b2[(j + 2) % 3], qr = b1[(k + 1) % 3], rp = b1[(k + 2) % 3]; unsigned char fps = f2[(j + 1) % 3], fsq = f2[(j + 2) % 3], fqr = f1[(k + 1) % 3], frp = f1[(k + 2) % 3];
  A[0] = p; A[1] = s; A[2] = r; b1[0] = ps; b1[1] = t2; b1[2] = rp; f1[0] = fps; f1[1] = 0; f1[2] = frp; C[0] = s; C[1] = q; C[2] = r; b2[0] = sq; b2[1] = qr; b2[2] = t1; f2[0] = fsq; f2[1] = fqr; f2[2] = 0;
  if (ps >= 0) g->B[ps * 3 + edge3(g->T + ps * 3, p, s)] = t1; if (qr >= 0) g->B[qr * 3 + edge3(g->T + qr * 3, q, r)] = t2; g->vt[p] = g->vt[s] = g->vt[r] = t1; g->vt[q] = t2; return 1; }
static int inside(const double *U, int a, int b, int c, int d) { double ax = U[a * 2] - U[d * 2], ay = U[a * 2 + 1] - U[d * 2 + 1], bx = U[b * 2] - U[d * 2], by = U[b * 2 + 1] - U[d * 2 + 1], cx = U[c * 2] - U[d * 2], cy = U[c * 2 + 1] - U[d * 2 + 1], A = ax * ax + ay * ay, B = bx * bx + by * by, C = cx * cx + cy * cy, D = ax * (by * C - B * cy) - ay * (bx * C - B * cx) + A * (bx * cy - by * cx); return D > 1e-9 * (A + B + C) * (A + B + C); }
int force_edges(const double *U, int n, int *T, int nt, const int *E, int ne, unsigned char *ok) {
  const double eps = 1e-10; Tri g = {U, T, malloc(nt * 3 * sizeof(int)), malloc(n * sizeof(int)), calloc(nt * 3, 1), nt}; Ek *h = malloc(nt * 3 * sizeof(Ek)); int bad = 0, cap = 8192, *L = malloc(cap * 2 * sizeof(int));
  for (int i = 0; i < n; i++) g.vt[i] = -1;
  for (int i = 0; i < nt; i++) { int *t = T + i * 3; if (or2(U, t[0], t[1], t[2]) < 0) { int x = t[1]; t[1] = t[2]; t[2] = x; } for (int k = 0; k < 3; k++) { int a = t[k], b = t[(k + 1) % 3]; g.vt[a] = i; h[i * 3 + k] = (Ek){a < b ? a : b, a < b ? b : a, i * 3 + k}; g.B[i * 3 + k] = -1; } }
  qsort(h, nt * 3, sizeof(Ek), ekcmp); for (int i = 0; i + 1 < nt * 3; i++) if (h[i].a == h[i + 1].a && h[i].b == h[i + 1].b) { g.B[h[i].t] = h[i + 1].t / 3; g.B[h[i + 1].t] = h[i].t / 3; i++; }
  for (int e = 0; e < ne; e++) { int a = E[e * 2], b = E[e * 2 + 1], k, t = -1; ok[e] = 0; if (a == b || g.vt[a] < 0 || g.vt[b] < 0 || fan(&g, a, b, &k, &t) >= 0 || t < 0) continue;
    int i = at3(T + t * 3, a), x = T[t * 3 + (i + 1) % 3], y = T[t * 3 + (i + 2) % 3], m = 0, fine = 1;
    while (m < cap) { L[m * 2] = x; L[m * 2 + 1] = y; m++; k = edge3(T + t * 3, x, y); t = k < 0 ? -1 : g.B[t * 3 + k]; if (t < 0) { fine = 0; break; } const int *q = T + t * 3; int r = q[0] != x && q[0] != y ? q[0] : q[1] != x && q[1] != y ? q[1] : q[2]; if (r == b) break; double s = or2(U, a, b, r); if (fabs(s) < eps) { fine = 0; break; } if (s > 0) y = r; else x = r; }
    if (!fine || m >= cap) continue;
    int lim = 60 * m + 200, from = 0;                                // edges across the line, worked off in turn
    while (m && lim-- > 0) { x = L[from * 2]; y = L[from * 2 + 1]; from = (from + 1) % cap; m--; t = fan(&g, x, y, &k, NULL); if (t < 0) continue; if (g.F[t * 3 + k]) { m = -1; break; }      // an outline edge is in the way
      int o = g.B[t * 3 + k], j = o < 0 ? -1 : edge3(T + o * 3, x, y), r = T[t * 3 + (k + 2) % 3], s = j < 0 ? -1 : T[o * 3 + (j + 2) % 3]; if (o < 0) { m = -1; break; }
      if (!swap2(&g, t, k, eps)) { int w = (from + m) % cap; L[w * 2] = x; L[w * 2 + 1] = y; m++; continue; }
      if (r != a && r != b && s != a && s != b && or2(U, a, b, r) * or2(U, a, b, s) < 0) { int w = (from + m) % cap; L[w * 2] = r; L[w * 2 + 1] = s; m++; } }
    t = fan(&g, a, b, &k, NULL); if (t >= 0) { g.F[t * 3 + k] = 1; int o = g.B[t * 3 + k]; if (o >= 0) g.F[o * 3 + edge3(T + o * 3, a, b)] = 1; } }
  for (int e = 0; e < ne; e++) { int k, t = E[e * 2] == E[e * 2 + 1] || g.vt[E[e * 2]] < 0 ? -1 : fan(&g, E[e * 2], E[e * 2 + 1], &k, NULL); ok[e] = t >= 0; bad += t < 0; if (t >= 0) { g.F[t * 3 + k] = 1; int o = g.B[t * 3 + k]; if (o >= 0) g.F[o * 3 + edge3(T + o * 3, E[e * 2], E[e * 2 + 1])] = 1; } }
  for (int w = 0, c = 1; w < 12 && c; w++) { c = 0; for (int t = 0; t < nt; t++) for (int k = 0; k < 3; k++) { int o = g.B[t * 3 + k]; if (o <= t || g.F[t * 3 + k]) continue; const int *q = T + t * 3; int j = edge3(T + o * 3, q[k], q[(k + 1) % 3]); if (j >= 0 && inside(U, q[0], q[1], q[2], T[o * 3 + (j + 2) % 3])) c += swap2(&g, t, k, eps); } }
  free(g.B); free(g.vt); free(g.F); free(h); free(L); return bad;
}
