// Tools for the people pipeline, compiled on demand by kit.py (gcc -O3 -shared): triangle BVH (rays, closest points, occlusion),
// cloth (extended position based dynamics on a moving body), decimation that keeps texture seams, and a small picture renderer for judging figures.
// Everything is deterministic. Metres, z up.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <float.h>

typedef struct { float x, y, z; } V;
static inline V v3(float x, float y, float z) { V r = {x, y, z}; return r; }
static inline V add(V a, V b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline V sub(V a, V b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline V mul(V a, float s) { return v3(a.x * s, a.y * s, a.z * s); }
static inline float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V cross(V a, V b) { return v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static inline float len(V a) { return sqrtf(dot(a, a)); }
static inline V norm(V a) { float l = len(a); return l > 1e-20f ? mul(a, 1 / l) : v3(0, 0, 1); }
static inline V mad(V a, V b, float s) { return v3(a.x + b.x * s, a.y + b.y * s, a.z + b.z * s); }
static inline float minf(float a, float b) { return a < b ? a : b; }
static inline float maxf(float a, float b) { return a > b ? a : b; }
static inline float clampf(float x, float a, float b) { return x < a ? a : x > b ? b : x; }
static inline uint32_t rnd(uint32_t *s) { uint32_t x = *s; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return *s = x; }
static inline float rf(uint32_t *s) { return (rnd(s) >> 8) * (1.f / 16777216.f); }

// ================================================================ BVH
typedef struct { V lo, hi; int a, n; } Node; // n > 0: leaf with n triangles from a; n = 0: children a and a + 1
typedef struct { Node *nd; int nn, nf; int *id; const V *p; const int *f; } Bvh;

static void tri_box(const Bvh *b, int t, V *lo, V *hi) {
  *lo = v3(1e30f, 1e30f, 1e30f); *hi = v3(-1e30f, -1e30f, -1e30f);
  for (int k = 0; k < 3; k++) { V q = b->p[b->f[t * 3 + k]]; lo->x = minf(lo->x, q.x); lo->y = minf(lo->y, q.y); lo->z = minf(lo->z, q.z); hi->x = maxf(hi->x, q.x); hi->y = maxf(hi->y, q.y); hi->z = maxf(hi->z, q.z); }
}
static float ctr(const Bvh *b, int t, int ax) { const float *A = (const float *)&b->p[b->f[t * 3]], *B = (const float *)&b->p[b->f[t * 3 + 1]], *C = (const float *)&b->p[b->f[t * 3 + 2]]; return A[ax] + B[ax] + C[ax]; }
static void nth(const Bvh *b, int *id, int n, int k, int ax) { int l = 0, r = n - 1; while (l < r) { float pv = ctr(b, id[(l + r) / 2], ax); int i = l, j = r; while (i <= j) { while (ctr(b, id[i], ax) < pv) i++; while (ctr(b, id[j], ax) > pv) j--; if (i <= j) { int t = id[i]; id[i] = id[j]; id[j] = t; i++; j--; } } if (k <= j) r = j; else if (k >= i) l = i; else break; } }
static void build(Bvh *b, int ni, int a, int n) {
  Node *N = &b->nd[ni]; if (n <= 4) { N->a = a; N->n = n; return; }
  V lo = v3(1e30f, 1e30f, 1e30f), hi = v3(-1e30f, -1e30f, -1e30f); for (int i = a; i < a + n; i++) { float c[3]; for (int k = 0; k < 3; k++) c[k] = ctr(b, b->id[i], k); lo.x = minf(lo.x, c[0]); lo.y = minf(lo.y, c[1]); lo.z = minf(lo.z, c[2]); hi.x = maxf(hi.x, c[0]); hi.y = maxf(hi.y, c[1]); hi.z = maxf(hi.z, c[2]); }
  V e = sub(hi, lo); int ax = e.x > e.y ? (e.x > e.z ? 0 : 2) : (e.y > e.z ? 1 : 2), h = n / 2; nth(b, b->id + a, n, h, ax);
  int c = b->nn; b->nn += 2; N->a = c; N->n = 0; build(b, c, a, h); build(b, c + 1, a + h, n - h);
}
static void refit(Bvh *b) {
  for (int i = b->nn - 1; i >= 0; i--) { Node *N = &b->nd[i]; if (N->n) { N->lo = v3(1e30f, 1e30f, 1e30f); N->hi = v3(-1e30f, -1e30f, -1e30f); for (int k = N->a; k < N->a + N->n; k++) { V l, h; tri_box(b, b->id[k], &l, &h); N->lo = v3(minf(N->lo.x, l.x), minf(N->lo.y, l.y), minf(N->lo.z, l.z)); N->hi = v3(maxf(N->hi.x, h.x), maxf(N->hi.y, h.y), maxf(N->hi.z, h.z)); } }
    else { Node *A = &b->nd[N->a], *B = A + 1; N->lo = v3(minf(A->lo.x, B->lo.x), minf(A->lo.y, B->lo.y), minf(A->lo.z, B->lo.z)); N->hi = v3(maxf(A->hi.x, B->hi.x), maxf(A->hi.y, B->hi.y), maxf(A->hi.z, B->hi.z)); } }
}
void *bvh_new(const float *p, const int *f, int nf) { Bvh *b = calloc(1, sizeof *b); b->p = (const V *)p; b->f = f; b->nf = nf; b->id = malloc(sizeof(int) * (nf + 1)); b->nd = malloc(sizeof(Node) * (2 * nf + 2)); for (int i = 0; i < nf; i++) b->id[i] = i; b->nn = 1; if (nf) build(b, 0, 0, nf); else { b->nd[0].a = 0; b->nd[0].n = 0; b->nn = 0; } if (nf) refit(b); return b; }
void bvh_free(void *h) { Bvh *b = h; free(b->id); free(b->nd); free(b); }

static int ray(const Bvh *b, V o, V d, float tmax, float *T, float *U, float *W, int any) {
  int st[64], sp = 0, hit = -1; V id = v3(1 / (fabsf(d.x) > 1e-12f ? d.x : 1e-12f), 1 / (fabsf(d.y) > 1e-12f ? d.y : 1e-12f), 1 / (fabsf(d.z) > 1e-12f ? d.z : 1e-12f)); float best = tmax; if (!b->nn) return -1; st[sp++] = 0;
  while (sp) { const Node *N = &b->nd[st[--sp]]; float ax = (N->lo.x - o.x) * id.x, bx = (N->hi.x - o.x) * id.x, ay = (N->lo.y - o.y) * id.y, by = (N->hi.y - o.y) * id.y, az = (N->lo.z - o.z) * id.z, bz = (N->hi.z - o.z) * id.z;
    float t0 = maxf(maxf(minf(ax, bx), minf(ay, by)), maxf(minf(az, bz), 0)), t1 = minf(minf(maxf(ax, bx), maxf(ay, by)), minf(maxf(az, bz), best)); if (t0 > t1) continue;
    if (!N->n) { const Node *A = &b->nd[N->a]; float dl = 0; V c = sub(add(A[1].lo, A[1].hi), add(A[0].lo, A[0].hi)); dl = dot(c, d); if (dl > 0) { st[sp++] = N->a + 1; st[sp++] = N->a; } else { st[sp++] = N->a; st[sp++] = N->a + 1; } continue; }
    for (int k = N->a; k < N->a + N->n; k++) { int t = b->id[k]; V A = b->p[b->f[t * 3]], e1 = sub(b->p[b->f[t * 3 + 1]], A), e2 = sub(b->p[b->f[t * 3 + 2]], A), q = cross(d, e2); float det = dot(e1, q); if (fabsf(det) < 1e-14f) continue; float inv = 1 / det; V s = sub(o, A); float u = dot(s, q) * inv; if (u < 0 || u > 1) continue; V r = cross(s, e1); float w = dot(d, r) * inv; if (w < 0 || u + w > 1) continue; float tt = dot(e2, r) * inv; if (tt > 0 && tt < best) { best = tt; hit = t; if (U) { *U = u; *W = w; } if (any) return t; } } }
  if (T) *T = best; return hit;
}
static V closest_tri(V p, V a, V b, V c, float *u, float *w) { // Ericson
  V ab = sub(b, a), ac = sub(c, a), ap = sub(p, a); float d1 = dot(ab, ap), d2 = dot(ac, ap); if (d1 <= 0 && d2 <= 0) { *u = *w = 0; return a; }
  V bp = sub(p, b); float d3 = dot(ab, bp), d4 = dot(ac, bp); if (d3 >= 0 && d4 <= d3) { *u = 1; *w = 0; return b; } float vc = d1 * d4 - d3 * d2; if (vc <= 0 && d1 >= 0 && d3 <= 0) { *u = d1 / (d1 - d3); *w = 0; return mad(a, ab, *u); }
  V cp = sub(p, c); float d5 = dot(ab, cp), d6 = dot(ac, cp); if (d6 >= 0 && d5 <= d6) { *u = 0; *w = 1; return c; } float vb = d5 * d2 - d1 * d6; if (vb <= 0 && d2 >= 0 && d6 <= 0) { *u = 0; *w = d2 / (d2 - d6); return mad(a, ac, *w); }
  float va = d3 * d6 - d5 * d4; if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) { float t = (d4 - d3) / ((d4 - d3) + (d5 - d6)); *u = 1 - t; *w = t; return mad(b, sub(c, b), t); } float k = 1 / (va + vb + vc); *u = vb * k; *w = vc * k; return add(a, add(mul(ab, *u), mul(ac, *w)));
}
static inline float box2(const Node *N, V p) { float x = maxf(maxf(N->lo.x - p.x, p.x - N->hi.x), 0), y = maxf(maxf(N->lo.y - p.y, p.y - N->hi.y), 0), z = maxf(maxf(N->lo.z - p.z, p.z - N->hi.z), 0); return x * x + y * y + z * z; }
static int closest(const Bvh *b, V p, float *d2, int guess, float *U, float *W) {
  float best = *d2; int hit = -1, st[64], sp = 0; float u, w; if (guess >= 0) { V q = closest_tri(p, b->p[b->f[guess * 3]], b->p[b->f[guess * 3 + 1]], b->p[b->f[guess * 3 + 2]], &u, &w); V r = sub(p, q); float d = dot(r, r); if (d < best) { best = d; hit = guess; *U = u; *W = w; } } st[sp++] = 0;
  while (sp) { const Node *N = &b->nd[st[--sp]]; if (box2(N, p) >= best) continue; if (!N->n) { float a = box2(&b->nd[N->a], p), c = box2(&b->nd[N->a + 1], p); if (a < c) { st[sp++] = N->a + 1; st[sp++] = N->a; } else { st[sp++] = N->a; st[sp++] = N->a + 1; } continue; }
    for (int k = N->a; k < N->a + N->n; k++) { int t = b->id[k]; V q = closest_tri(p, b->p[b->f[t * 3]], b->p[b->f[t * 3 + 1]], b->p[b->f[t * 3 + 2]], &u, &w), r = sub(p, q); float d = dot(r, r); if (d < best) { best = d; hit = t; *U = u; *W = w; } } }
  *d2 = best; return hit;
}
void bvh_closest(void *h, const float *p, int n, float maxd, int *tri, float *bary, float *dist) { for (int i = 0; i < n; i++) { float d = maxd * maxd, u = 0, w = 0; tri[i] = closest(h, ((const V *)p)[i], &d, i && tri[i - 1] >= 0 ? tri[i - 1] : -1, &u, &w); bary[i * 2] = u; bary[i * 2 + 1] = w; dist[i] = sqrtf(d); } }
void bvh_rays(void *h, const float *o, const float *d, int n, float tmax, int *tri, float *bary, float *t) { for (int i = 0; i < n; i++) tri[i] = ray(h, ((const V *)o)[i], ((const V *)d)[i], tmax, t + i, bary + i * 2, bary + i * 2 + 1, 0); }
/** share of the sky a surface point sees (cosine weighted); occluders further than maxd count less */
void bvh_ao(void *h, const float *p, const float *nrm, int n, int rays, float maxd, float ground, float *out) {
  for (int i = 0; i < n; i++) { V N = norm(((const V *)nrm)[i]), P = mad(((const V *)p)[i], N, .0025f), T = norm(fabsf(N.x) > .6f ? v3(-N.z, 0, N.x) : v3(0, N.z, -N.y)), B = cross(N, T); uint32_t s = 2166136261u ^ (uint32_t)i * 16777619u; s |= 1; rnd(&s); float a = 0, off = rf(&s);
    for (int k = 0; k < rays; k++) { float r = sqrtf((k + .5f) / rays), f = 2.399963f * k + off * 6.2832f, c = sqrtf(maxf(0, 1 - r * r)); V d = add(add(mul(T, r * cosf(f)), mul(B, r * sinf(f))), mul(N, c)); float t = maxd; int q = ray(h, P, d, maxd, &t, 0, 0, 0); float v = q < 0 ? 1 : sqrtf(clampf(t / maxd, 0, 1)) * .85f; if (ground > -1e8f && d.z < 0) { float g = (ground - P.z) / d.z; if (g < t) v = minf(v, .35f + .4f * clampf(g / 1.2f, 0, 1)); } a += v; }
    out[i] = a / rays; }
}

// ================================================================ cloth
/** x: n points (in: start, out: end). tri: mesh; rest: rest positions (lengths are measured there and multiplied by the two scales). body: K frames of nb points, bt: its triangles, thick: distance to keep per body point.
 *  pin: per point 0 free .. 1 fixed to the body (bound at the first frame). par: 0 frames to settle, 1 substeps, 2 stretch compliance, 3 bend compliance, 4 damping per second, 5 friction, 6 gravity, 7 self distance, 8 seconds per frame, 9 shear compliance */
typedef struct { int a, b; float l, c; } Con;
typedef struct { int k, v; } KV; static int cmpkv(const void *a, const void *b) { return ((const KV *)a)->k < ((const KV *)b)->k ? -1 : ((const KV *)a)->k > ((const KV *)b)->k; }
typedef struct { int a, b, o; } Ed; static int cmped(const void *x, const void *y) { const Ed *p = x, *q = y; return p->a != q->a ? (p->a < q->a ? -1 : 1) : p->b != q->b ? (p->b < q->b ? -1 : 1) : p->o < q->o ? -1 : p->o > q->o; }

int drape(float *xf, int n, const int *tri, int m, const float *restf, const float *scale, const float *bodyf, int nb, int K, const int *bt, int nbt, const float *thick, const float *pin, const float *mass, const float *par) {
  V *x = (V *)xf, *p = malloc(sizeof(V) * n), *v = calloc(n, sizeof(V)), *cur = malloc(sizeof(V) * nb), *prv = malloc(sizeof(V) * nb), *bn = malloc(sizeof(V) * nb); const V *rest = (const V *)restf, *body = (const V *)bodyf; int settle = par[0], sub_ = par[1]; float dt = par[8] / sub_, g = par[6], damp = expf(-par[4] * dt), mu = par[5], selfd = par[7];
  // constraints: edges (stretch) and the two points opposite of an edge (bend)
  Ed *e = malloc(sizeof(Ed) * m * 3); int ne = 0; for (int t = 0; t < m; t++) for (int k = 0; k < 3; k++) { int a = tri[t * 3 + k], b = tri[t * 3 + (k + 1) % 3], o = tri[t * 3 + (k + 2) % 3]; e[ne].a = a < b ? a : b; e[ne].b = a < b ? b : a; e[ne++].o = o; } qsort(e, ne, sizeof(Ed), cmped);
  Con *cs = malloc(sizeof(Con) * ne * 2); int nc = 0, ns; for (int i = 0; i < ne; i++) if (!i || e[i].a != e[i - 1].a || e[i].b != e[i - 1].b) { V d = sub(rest[e[i].a], rest[e[i].b]); float s = .5f * (scale[e[i].a] + scale[e[i].b]); cs[nc].a = e[i].a; cs[nc].b = e[i].b; cs[nc].l = len(d) * s; cs[nc++].c = par[2]; } ns = nc;
  for (int i = 1; i < ne; i++) if (e[i].a == e[i - 1].a && e[i].b == e[i - 1].b && e[i].o != e[i - 1].o) { float s = .5f * (scale[e[i].o] + scale[e[i - 1].o]); cs[nc].a = e[i].o; cs[nc].b = e[i - 1].o; cs[nc].l = len(sub(rest[e[i].o], rest[e[i - 1].o])) * s; cs[nc++].c = par[3]; }
  { uint32_t s = 12345; for (int i = ns - 1; i > 0; i--) { int j = rnd(&s) % (i + 1); Con t = cs[i]; cs[i] = cs[j]; cs[j] = t; } for (int i = nc - 1; i > ns; i--) { int j = ns + rnd(&s) % (i - ns + 1); Con t = cs[i]; cs[i] = cs[j]; cs[j] = t; } } // random order: no direction is preferred
  float *w = malloc(sizeof(float) * n); for (int i = 0; i < n; i++) w[i] = pin[i] >= .999f ? 0 : 1.f / mass[i];
  memcpy(cur, body, sizeof(V) * nb); Bvh *b = bvh_new((float *)cur, bt, nbt); int *ct = malloc(sizeof(int) * n), *pt = malloc(sizeof(int) * n); float *cu = malloc(sizeof(float) * n * 2), *pb = malloc(sizeof(float) * n * 4); V *cn = malloc(sizeof(V) * n), *cq = malloc(sizeof(V) * n), *cv = malloc(sizeof(V) * n); float *cd = malloc(sizeof(float) * n); int *pairs = malloc(sizeof(int) * 2 * n * 24), np = 0;
  memset(bn, 0, sizeof(V) * nb); for (int t = 0; t < nbt; t++) { V a = cur[bt[t * 3]], c = cross(sub(cur[bt[t * 3 + 1]], a), sub(cur[bt[t * 3 + 2]], a)); for (int k = 0; k < 3; k++) bn[bt[t * 3 + k]] = add(bn[bt[t * 3 + k]], c); }
  for (int i = 0; i < n; i++) { ct[i] = -1; float d = 1, u = 0, q = 0; pt[i] = -1; if (pin[i] > 0) { pt[i] = closest(b, x[i], &d, -1, &u, &q); if (pt[i] >= 0) { const int *f = &bt[pt[i] * 3]; V N = norm(add(add(mul(bn[f[0]], 1 - u - q), mul(bn[f[1]], u)), mul(bn[f[2]], q))), P = add(add(mul(cur[f[0]], 1 - u - q), mul(cur[f[1]], u)), mul(cur[f[2]], q)), D = sub(x[i], P), T = norm(sub(cur[f[1]], cur[f[0]])); T = norm(mad(T, N, -dot(T, N))); V B = cross(N, T); pb[i * 4] = dot(D, N); pb[i * 4 + 1] = dot(D, T); pb[i * 4 + 2] = dot(D, B); cu[i * 2] = u; cu[i * 2 + 1] = q; } } }
  float *pu = malloc(sizeof(float) * n * 2); memcpy(pu, cu, sizeof(float) * n * 2);
  int F = K - 1 + settle, bad = 0; for (int fr = 1; fr <= F; fr++) {
    const V *A = body + (size_t)nb * (fr - 1 < K ? fr - 1 : K - 1), *B = body + (size_t)nb * (fr < K ? fr : K - 1); int moving = fr < K; float late = fr > K - 1 + settle * .6f ? 1 : 0;
    for (int half = 0; half < 2; half++) { float f0 = half * .5f, f1 = f0 + .5f; if (moving || (fr == K && !half)) { for (int i = 0; i < nb; i++) { prv[i] = add(mul(A[i], 1 - f0), mul(B[i], f0)); cur[i] = add(mul(A[i], 1 - f1), mul(B[i], f1)); } refit(b); memset(bn, 0, sizeof(V) * nb); for (int t = 0; t < nbt; t++) { V a = cur[bt[t * 3]], c = cross(sub(cur[bt[t * 3 + 1]], a), sub(cur[bt[t * 3 + 2]], a)); for (int k = 0; k < 3; k++) bn[bt[t * 3 + k]] = add(bn[bt[t * 3 + k]], c); } }
      float T = par[8] * .5f; int S = sub_ / 2;
      for (int i = 0; i < n; i++) { float d = .0036f, u = 0, q = 0; V P = moving ? mad(x[i], v[i], T) : x[i]; int t = closest(b, P, &d, ct[i], &u, &q); if (t < 0) { cd[i] = 1; cv[i] = v3(0, 0, 0); if (ct[i] >= 0) ct[i] = -1; continue; } ct[i] = t; const int *f = &bt[t * 3]; V Q = add(add(mul(cur[f[0]], 1 - u - q), mul(cur[f[1]], u)), mul(cur[f[2]], q)), N = norm(add(add(mul(bn[f[0]], 1 - u - q), mul(bn[f[1]], u)), mul(bn[f[2]], q))), D = sub(P, Q); float l = sqrtf(d), s = dot(D, N); if (s > 0 && l > 1e-4f) N = norm(add(mul(D, 1 / l), mul(N, .35f))); cn[i] = N; cq[i] = Q; cd[i] = (1 - u - q) * thick[f[0]] + u * thick[f[1]] + q * thick[f[2]]; V o = add(add(mul(prv[f[0]], 1 - u - q), mul(prv[f[1]], u)), mul(prv[f[2]], q)); cv[i] = moving ? mul(sub(Q, o), 1 / T) : v3(0, 0, 0); }
      if (selfd > 0 && !half) { // neighbours in space that are none in the cloth
        float R = selfd * 1.7f, inv = 1 / R; KV *kv = malloc(sizeof(KV) * n); for (int i = 0; i < n; i++) { int cx = (int)floorf(x[i].x * inv), cy = (int)floorf(x[i].y * inv), cz = (int)floorf(x[i].z * inv); kv[i].k = ((cx * 73856093) ^ (cy * 19349663) ^ (cz * 83492791)) & 0x3fffff; kv[i].v = i; } qsort(kv, n, sizeof(KV), cmpkv); int *st = malloc(sizeof(int) * (0x400001)); memset(st, -1, sizeof(int) * 0x400001); for (int i = n - 1; i >= 0; i--) st[kv[i].k] = i; np = 0;
        for (int i = 0; i < n; i++) { int cx = (int)floorf(x[i].x * inv), cy = (int)floorf(x[i].y * inv), cz = (int)floorf(x[i].z * inv), cnt = 0; for (int dx = -1; dx <= 1; dx++) for (int dy = -1; dy <= 1; dy++) for (int dz = -1; dz <= 1; dz++) { int k = (((cx + dx) * 73856093) ^ ((cy + dy) * 19349663) ^ ((cz + dz) * 83492791)) & 0x3fffff; for (int j = st[k]; j >= 0 && j < n && kv[j].k == k; j++) { int o = kv[j].v; if (o <= i || cnt >= 20) continue; V d = sub(x[i], x[o]); if (dot(d, d) > R * R) continue; V r = sub(rest[i], rest[o]); if (dot(r, r) < selfd * selfd * 5) continue; pairs[np * 2] = i; pairs[np++ * 2 + 1] = o; cnt++; } } } free(kv); free(st); }
      for (int s = 0; s < S; s++) { float tt = (s + 1) / (float)S * T, left = T - tt;
        for (int i = 0; i < n; i++) { if (w[i] == 0) { p[i] = x[i]; continue; } v[i] = add(cv[i], mul(sub(v[i], cv[i]), damp)); v[i].z -= g * dt; p[i] = mad(x[i], v[i], dt); }
        for (int i = 0; i < n; i++) if (pt[i] >= 0) { const int *f = &bt[pt[i] * 3]; float u = pu[i * 2], q = pu[i * 2 + 1]; V N = norm(add(add(mul(bn[f[0]], 1 - u - q), mul(bn[f[1]], u)), mul(bn[f[2]], q))), P0 = add(add(mul(prv[f[0]], 1 - u - q), mul(prv[f[1]], u)), mul(prv[f[2]], q)), P1 = add(add(mul(cur[f[0]], 1 - u - q), mul(cur[f[1]], u)), mul(cur[f[2]], q)), P = moving ? add(P0, mul(sub(P1, P0), tt / T)) : P1, Tn = norm(sub(cur[f[1]], cur[f[0]])); Tn = norm(mad(Tn, N, -dot(Tn, N))); V Bn = cross(N, Tn), G = add(P, add(mul(N, pb[i * 4]), add(mul(Tn, pb[i * 4 + 1]), mul(Bn, pb[i * 4 + 2])))); p[i] = w[i] == 0 ? G : add(p[i], mul(sub(G, p[i]), pin[i] * .25f)); }
        float a1 = 1 / (dt * dt); for (int c = 0; c < nc; c++) { int i = cs[c].a, j = cs[c].b; float W = w[i] + w[j]; if (W == 0) continue; V d = sub(p[i], p[j]); float l = len(d); if (l < 1e-9f) continue; float C = l - cs[c].l, k = C / (l * (W + cs[c].c * a1)); p[i] = mad(p[i], d, -k * w[i]); p[j] = mad(p[j], d, k * w[j]); }
        for (int c = 0; c < np; c++) { int i = pairs[c * 2], j = pairs[c * 2 + 1]; float W = w[i] + w[j]; if (W == 0) continue; V d = sub(p[i], p[j]); float l2 = dot(d, d); if (l2 >= selfd * selfd || l2 < 1e-12f) continue; float l = sqrtf(l2), k = (l - selfd) / (l * W) * .5f; p[i] = mad(p[i], d, -k * w[i]); p[j] = mad(p[j], d, k * w[j]); }
        for (int i = 0; i < n; i++) { if (w[i] == 0 || cd[i] >= 1) continue; V Q = mad(cq[i], cv[i], -left); float d = dot(sub(p[i], Q), cn[i]) - cd[i]; if (d < 0) { p[i] = mad(p[i], cn[i], -d); V r = sub(sub(p[i], x[i]), mul(cv[i], dt)); r = mad(r, cn[i], -dot(r, cn[i])); float l = len(r), f = minf(1, mu * -d / maxf(l, 1e-9f)); p[i] = mad(p[i], r, -f); } }
        for (int i = 0; i < n; i++) { if (w[i] == 0) { v[i] = mul(sub(p[i], x[i]), 1 / dt); x[i] = p[i]; continue; } V q = mul(sub(p[i], x[i]), 1 / dt); float l = len(q); if (l > 6) q = mul(q, 6 / l); if (late) q = mul(q, .985f); v[i] = q; x[i] = p[i]; if (!(l < 1e6f)) { bad++; x[i] = rest[i]; v[i] = v3(0, 0, 0); } }
      } } }
  bvh_free(b); free(p); free(v); free(cur); free(prv); free(bn); free(e); free(cs); free(w); free(ct); free(pt); free(cu); free(pb); free(cn); free(cq); free(cv); free(cd); free(pairs); free(pu); return bad;
}

// ================================================================ decimation: collapses onto existing points only, so every attribute stays as it is
/** pos: np points; tri/wed: m triangles as point and as wedge (point + texture coordinate) numbers, both are rewritten; uv per wedge; lock per point 0 free, 1 fixed; weight per point (> 1 = keep detail here); nrm per point. Returns the new number of triangles. */
typedef struct { double a[10]; } Q; typedef struct { float c; int a, b, s; } HE;
static void qadd(Q *q, V n, float d, double w) { double v[4] = {n.x, n.y, n.z, d}; int k = 0; for (int i = 0; i < 4; i++) for (int j = i; j < 4; j++) q->a[k++] += w * v[i] * v[j]; }
static double qev(const Q *q, V p) { const double *a = q->a, x = p.x, y = p.y, z = p.z; return a[0] * x * x + 2 * a[1] * x * y + 2 * a[2] * x * z + 2 * a[3] * x + a[4] * y * y + 2 * a[5] * y * z + 2 * a[6] * y + a[7] * z * z + 2 * a[8] * z + a[9]; }
static void hpush(HE *h, int *n, HE e) { int i = (*n)++; while (i) { int p = (i - 1) / 2; if (h[p].c <= e.c) break; h[i] = h[p]; i = p; } h[i] = e; }
static HE hpop(HE *h, int *n) { HE r = h[0], e = h[--(*n)]; int i = 0; for (;;) { int c = i * 2 + 1; if (c >= *n) break; if (c + 1 < *n && h[c + 1].c < h[c].c) c++; if (h[c].c >= e.c) break; h[i] = h[c]; i = c; } h[i] = e; return r; }
int decimate(const float *pos, int np, int *tri, int *wed, int m, const float *uv, const unsigned char *lock, const float *weight, const float *nrmf, float kn, float border, int target) {
  const V *P = (const V *)pos, *Nn = (const V *)nrmf; Q *q = calloc(np, sizeof(Q)); char *dead = calloc(m, 1); int *stamp = calloc(np, sizeof(int)); int *cnt = calloc(np + 1, sizeof(int));
  for (int i = 0; i < m * 3; i++) cnt[tri[i] + 1]++; for (int i = 0; i < np; i++) cnt[i + 1] += cnt[i]; int **adj = malloc(sizeof(int *) * np), *na = calloc(np, sizeof(int)), *ca = malloc(sizeof(int) * np); for (int i = 0; i < np; i++) { ca[i] = cnt[i + 1] - cnt[i] + 4; adj[i] = malloc(sizeof(int) * ca[i]); } for (int t = 0; t < m; t++) for (int k = 0; k < 3; k++) { int a = tri[t * 3 + k]; adj[a][na[a]++] = t; }
  Ed *e = malloc(sizeof(Ed) * m * 3); int ne = 0; for (int t = 0; t < m; t++) { V a = P[tri[t * 3]], n = cross(sub(P[tri[t * 3 + 1]], a), sub(P[tri[t * 3 + 2]], a)); float A = len(n); if (A > 1e-14f) { n = mul(n, 1 / A); for (int k = 0; k < 3; k++) qadd(&q[tri[t * 3 + k]], n, -dot(n, a), A * weight[tri[t * 3 + k]]); } for (int k = 0; k < 3; k++) { int i = tri[t * 3 + k], j = tri[t * 3 + (k + 1) % 3]; e[ne].a = i < j ? i : j; e[ne].b = i < j ? j : i; e[ne++].o = t; } }
  qsort(e, ne, sizeof(Ed), cmped); int cap = ne * 12 + 1024, nh = 0; HE *h = malloc(sizeof(HE) * cap); char *bd = calloc(np, 1);
  for (int i = 0; i < ne;) { int j = i; while (j < ne && e[j].a == e[i].a && e[j].b == e[i].b) j++; if (j - i == 1) { int t = e[i].o; V a = P[e[i].a], b = P[e[i].b], n = norm(cross(sub(P[tri[t * 3 + 1]], P[tri[t * 3]]), sub(P[tri[t * 3 + 2]], P[tri[t * 3]]))), d = sub(b, a), s = norm(cross(d, n)); float L = dot(d, d) * border; qadd(&q[e[i].a], s, -dot(s, a), L); qadd(&q[e[i].b], s, -dot(s, a), L); bd[e[i].a] = bd[e[i].b] = 1; } i = j; }
#define COST(A, B) ({ Q s; for (int z = 0; z < 10; z++) s.a[z] = q[A].a[z] + q[B].a[z]; V dd = sub(P[A], P[B]); float l2 = dot(dd, dd); (float)(maxf((float)qev(&s, P[B]), 0) + kn * weight[A] * l2 * l2 * (.02f + maxf(0, 1 - dot(Nn[A], Nn[B])))); })
#define PUSH(A, B) do { if (!lock[A]) { if (nh >= cap - 2) { cap *= 2; h = realloc(h, sizeof(HE) * cap); } HE z_ = {COST(A, B), A, B, stamp[A] + stamp[B]}; hpush(h, &nh, z_); } } while (0)
  for (int i = 0; i < ne; i++) if (!i || e[i].a != e[i - 1].a || e[i].b != e[i - 1].b) { PUSH(e[i].a, e[i].b); PUSH(e[i].b, e[i].a); }
  int left = m; while (left > target && nh) { HE c = hpop(h, &nh); int a = c.a, b = c.b; if (na[a] <= 0 || na[b] <= 0 || c.s != stamp[a] + stamp[b]) continue;
    int map[16][2], nm = 0, shared = 0, ok = 1; for (int i = 0; i < na[a] && ok; i++) { int t = adj[a][i]; if (dead[t]) continue; int kb = -1, ka = -1; for (int k = 0; k < 3; k++) { if (tri[t * 3 + k] == b) kb = k; if (tri[t * 3 + k] == a) ka = k; } if (kb >= 0) { shared++; int f = 0; for (int z = 0; z < nm; z++) if (map[z][0] == wed[t * 3 + ka]) f = 1; if (!f && nm < 16) { map[nm][0] = wed[t * 3 + ka]; map[nm++][1] = wed[t * 3 + kb]; } } }
    if (!shared || shared > 2) continue; if (bd[a] && (!bd[b] || shared != 1)) continue; // borders only shrink along themselves
    { int common = 0; for (int i = 0; i < na[a]; i++) { int t = adj[a][i]; if (dead[t]) continue; for (int k = 0; k < 3; k++) { int o = tri[t * 3 + k]; if (o == a || o == b) continue; int dup = 0; for (int i2 = 0; i2 < i && !dup; i2++) { int t2 = adj[a][i2]; if (!dead[t2]) for (int k2 = 0; k2 < 3; k2++) if (tri[t2 * 3 + k2] == o) dup = 1; } if (dup) continue; int f = 0; for (int j = 0; j < na[b] && !f; j++) { int s = adj[b][j]; if (!dead[s]) for (int k2 = 0; k2 < 3; k2++) if (tri[s * 3 + k2] == o) f = 1; } common += f; } } if (common > shared) continue; }
    for (int i = 0; i < na[a] && ok; i++) { int t = adj[a][i]; if (dead[t]) continue; int kb = 0, ka = -1; for (int k = 0; k < 3; k++) { kb |= tri[t * 3 + k] == b; if (tri[t * 3 + k] == a) ka = k; } if (kb) continue; int z = 0; for (; z < nm; z++) if (map[z][0] == wed[t * 3 + ka]) break; if (z == nm) { ok = 0; break; }
      int i1 = tri[t * 3 + (ka + 1) % 3], i2 = tri[t * 3 + (ka + 2) % 3]; V n0 = cross(sub(P[i1], P[a]), sub(P[i2], P[a])), n1 = cross(sub(P[i1], P[b]), sub(P[i2], P[b])); float l0 = len(n0), l1 = len(n1); if (l1 < 1e-12f || dot(n0, n1) < .25f * l0 * l1) { ok = 0; break; } V e1 = sub(P[i1], P[b]), e2 = sub(P[i2], P[b]), e3 = sub(P[i1], P[i2]); float mx = maxf(dot(e1, e1), maxf(dot(e2, e2), dot(e3, e3))); if (l1 / mx < .035f && l1 / mx < .6f * l0 / maxf(maxf(dot(sub(P[i1], P[a]), sub(P[i1], P[a])), dot(sub(P[i2], P[a]), sub(P[i2], P[a]))), dot(e3, e3))) { ok = 0; break; }
      const float *ua = uv + 2 * wed[t * 3 + ka], *ub = uv + 2 * map[z][1], *u1 = uv + 2 * wed[t * 3 + (ka + 1) % 3], *u2 = uv + 2 * wed[t * 3 + (ka + 2) % 3]; float s0 = (u1[0] - ua[0]) * (u2[1] - ua[1]) - (u2[0] - ua[0]) * (u1[1] - ua[1]), s1 = (u1[0] - ub[0]) * (u2[1] - ub[1]) - (u2[0] - ub[0]) * (u1[1] - ub[1]); if (s0 * s1 < 0) ok = 0; }
    if (!ok) continue;
    for (int i = 0; i < na[a]; i++) { int t = adj[a][i]; if (dead[t]) continue; int kb = 0, ka = -1; for (int k = 0; k < 3; k++) { kb |= tri[t * 3 + k] == b; if (tri[t * 3 + k] == a) ka = k; } if (kb) { dead[t] = 1; left--; continue; } for (int z = 0; z < nm; z++) if (map[z][0] == wed[t * 3 + ka]) { wed[t * 3 + ka] = map[z][1]; break; } tri[t * 3 + ka] = b; if (na[b] >= ca[b]) { ca[b] = ca[b] * 2 + 4; adj[b] = realloc(adj[b], sizeof(int) * ca[b]); } adj[b][na[b]++] = t; }
    na[a] = 0; for (int z = 0; z < 10; z++) q[b].a[z] += q[a].a[z]; stamp[b]++; int k2 = 0; for (int i = 0; i < na[b]; i++) if (!dead[adj[b][i]]) adj[b][k2++] = adj[b][i]; na[b] = k2;
    for (int i = 0; i < na[b]; i++) { int t = adj[b][i]; for (int k = 0; k < 3; k++) { int o = tri[t * 3 + k]; if (o != b) { PUSH(b, o); PUSH(o, b); } } } }
  int o = 0; for (int t = 0; t < m; t++) if (!dead[t]) { memmove(tri + o * 3, tri + t * 3, 12); memmove(wed + o * 3, wed + t * 3, 12); o++; }
  for (int i = 0; i < np; i++) free(adj[i]); free(adj); free(na); free(ca); free(cnt); free(q); free(dead); free(stamp); free(e); free(h); free(bd); return o;
}

// ================================================================ pictures: rasterless preview with the light model of the app (sun with soft shadow, sky by direction times vertex occlusion)
typedef struct { float rgb[3], rough, tile, nrm, alpha, spec, trans, sheen; int set, atlas; } Mat; // set: number of the woven set or -1; atlas 1 = uv 0..1 in the atlas
typedef struct { const unsigned char *alb, *nrm, *arh; int n, ca; } Tex;   // ca: channels of alb
static V texel(const unsigned char *t, int n, int ch, float u, float v, int srgb, float *a) { static float L[256]; static int init = 0; if (!init) { for (int i = 0; i < 256; i++) { float c = i / 255.f; L[i] = c <= .04045f ? c / 12.92f : powf((c + .055f) / 1.055f, 2.4f); } init = 1; }
  u = (u - floorf(u)) * n - .5f; v = (v - floorf(v)) * n - .5f; int x = (int)floorf(u), y = (int)floorf(v); float fx = u - x, fy = v - y; float o[4] = {0, 0, 0, 0}; for (int j = 0; j < 2; j++) for (int i = 0; i < 2; i++) { const unsigned char *p = t + (((y + j + n) % n) * n + (x + i + n) % n) * ch; float w = (i ? fx : 1 - fx) * (j ? fy : 1 - fy); for (int k = 0; k < 3; k++) o[k] += w * (srgb ? L[p[k]] : p[k] / 255.f); o[3] += w * (ch > 3 ? p[3] / 255.f : 1); } if (a) *a = o[3]; return v3(o[0], o[1], o[2]); }
/** 1 when nothing but the transparent part of cards is in the way */
static int lit(Bvh *b, V o, V d, float tmax, const int *f, const int *fm, const float *mats, const float *uv, const unsigned char *const *tp, const int *tn, int ntex) {
  for (int it = 0; it < 24; it++) { float t, u, w; int h = ray(b, o, d, tmax, &t, &u, &w, 0); if (h < 0) return 1; const Mat *m = (const Mat *)(mats + 12 * fm[h]); if (m->alpha <= 0 || m->set < 0 || m->set >= ntex || !tp[m->set * 3]) return 0; const int *q = f + h * 3; float a = 1, uu = uv[q[0] * 2] * (1 - u - w) + uv[q[1] * 2] * u + uv[q[2] * 2] * w, vv = uv[q[0] * 2 + 1] * (1 - u - w) + uv[q[1] * 2 + 1] * u + uv[q[2] * 2 + 1] * w; texel(tp[m->set * 3], tn[m->set], 4, uu, vv, 1, &a); if (a >= m->alpha) return 0; o = mad(o, d, t + 4e-6f); tmax -= t; }
  return 1;
}
/** pos, nrm: per corner point; uv, col (rgb + occlusion) per corner point; f: triangles; fm: material per triangle. cam: eye, right, up, forward (unit), tan of half the height. light: sun direction, sun rgb, sky zenith rgb, horizon rgb, ground rgb, exposure */
void picture(const float *pos, const float *nrm, const float *uv, const float *col, int nv, const int *f, int nf, const int *fm, const float *mats, int nm, const unsigned char *const *tp, const int *tn, int ntex, const float *cam, const float *light, int W, int H, int spp, float ground, unsigned char *out) {
  const V *P = (const V *)pos, *N = (const V *)nrm; Bvh *b = bvh_new(pos, f, nf); V eye = {cam[0], cam[1], cam[2]}, R = {cam[3], cam[4], cam[5]}, U = {cam[6], cam[7], cam[8]}, D = {cam[9], cam[10], cam[11]}; float th = cam[12]; V sd = norm(v3(light[0], light[1], light[2])), sc = {light[3], light[4], light[5]}, zen = {light[6], light[7], light[8]}, hor = {light[9], light[10], light[11]}, gnd = {light[12], light[13], light[14]}; float ex = light[15]; float d_; texel((const unsigned char[4]){0, 0, 0, 0}, 1, 4, 0, 0, 1, &d_);
#define SKY(d) ((d).z > 0 ? add(mul(hor, 1 - powf((d).z, .5f)), mul(zen, powf((d).z, .5f))) : add(mul(hor, .5f * maxf(0, 1 + (d).z * 4)), mul(gnd, 1 - .5f * maxf(0, 1 + (d).z * 4))))
#define AMB(n) add(mul(gnd, .5f - .5f * (n).z), mul(add(mul(hor, .55f), mul(zen, .45f)), .5f + .5f * (n).z))
#pragma omp parallel for schedule(dynamic, 8) num_threads(3)
  for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { V sum = v3(0, 0, 0); uint32_t s = (uint32_t)(y * 7919 + x * 104729 + 1) * 2654435761u | 1; rnd(&s); rnd(&s);
    for (int k = 0; k < spp; k++) { float jx = ((k % 2) + rf(&s)) * .5f, jy = ((k / 2 % 2) + rf(&s)) * .5f, sx = (2 * (x + jx) / W - 1) * th * W / H, sy = (1 - 2 * (y + jy) / H) * th; V d = norm(add(D, add(mul(R, sx), mul(U, sy)))), o = eye, c = v3(0, 0, 0); float t, u, w; int hit = -1; V al = v3(0, 0, 0), n, p, ng; float tot = 0, tr = 0, ao = 1, rough = .9f, spec = .5f, sheen = 0; int mt = -1;
      for (int it = 0; it < 24; it++) { hit = ray(b, o, d, 1e4f, &t, &u, &w, 0); if (hit < 0) break; const int *q = f + hit * 3; const Mat *m = (const Mat *)(mats + 12 * fm[hit]); float uu = uv[q[0] * 2] * (1 - u - w) + uv[q[1] * 2] * u + uv[q[2] * 2] * w, vv = uv[q[0] * 2 + 1] * (1 - u - w) + uv[q[1] * 2 + 1] * u + uv[q[2] * 2 + 1] * w, a = 1; tot += t; p = mad(o, d, t); al = v3(m->rgb[0], m->rgb[1], m->rgb[2]);
        if (m->set >= 0 && m->set < ntex && tp[m->set * 3]) { float k_ = m->atlas ? 1 : 1 / m->tile; V tx = texel(tp[m->set * 3], tn[m->set], m->atlas ? 4 : 3, uu * k_, vv * k_, 1, &a); al = v3(al.x * tx.x, al.y * tx.y, al.z * tx.z); }
        if (a < m->alpha) { o = mad(p, d, 4e-6f); hit = -1; continue; }
        float c4[4]; for (int z = 0; z < 4; z++) c4[z] = col[q[0] * 4 + z] * (1 - u - w) + col[q[1] * 4 + z] * u + col[q[2] * 4 + z] * w; al = v3(al.x * c4[0], al.y * c4[1], al.z * c4[2]); ao = c4[3];
        n = norm(add(add(mul(N[q[0]], 1 - u - w), mul(N[q[1]], u)), mul(N[q[2]], w))); V e1 = sub(P[q[1]], P[q[0]]), e2 = sub(P[q[2]], P[q[0]]); ng = norm(cross(e1, e2)); if (dot(ng, d) > 0) { ng = mul(ng, -1); n = mul(n, -1); } rough = m->rough; spec = m->spec; tr = m->trans; sheen = m->sheen; mt = fm[hit];
        if (m->set >= 0 && m->set < ntex && tp[m->set * 3 + 1]) { float k_ = m->atlas ? 1 : 1 / m->tile, du1 = uv[q[1] * 2] - uv[q[0] * 2], dv1 = uv[q[1] * 2 + 1] - uv[q[0] * 2 + 1], du2 = uv[q[2] * 2] - uv[q[0] * 2], dv2 = uv[q[2] * 2 + 1] - uv[q[0] * 2 + 1], det = du1 * dv2 - du2 * dv1; V nt = texel(tp[m->set * 3 + 1], tn[m->set], 3, uu * k_, vv * k_, 0, 0), ar = tp[m->set * 3 + 2] ? texel(tp[m->set * 3 + 2], tn[m->set], 3, uu * k_, vv * k_, 0, 0) : v3(1, .5f, 0); rough *= m->atlas ? 2 * ar.y : 1; ao *= ar.x; if (m->atlas) tr *= ar.z; float px = tot * th * 2 / H, fade = m->atlas ? 1 : clampf(.0022f / px, 0, 1); if (fabsf(det) > 1e-12f) { V T = norm(mul(sub(mul(e1, dv2), mul(e2, dv1)), 1 / det)), B = norm(mul(sub(mul(e2, du1), mul(e1, du2)), 1 / det)); n = norm(add(n, add(mul(T, (nt.x * 2 - 1) * m->nrm * fade), mul(B, (nt.y * 2 - 1) * m->nrm * fade)))); } }
        break; }
      if (hit < 0) { float g = d.z < -1e-5f ? (ground - eye.z) / d.z : -1; if (g > 0) { p = mad(eye, d, g); float a = 0; V T = v3(1, 0, 0), B = v3(0, 1, 0); int ok = 0; for (int z = 0; z < 6; z++) { float r = sqrtf((z + rf(&s)) / 6), ph = 6.2832f * rf(&s); V q = v3(r * cosf(ph), r * sinf(ph), sqrtf(maxf(0, 1 - r * r))); ok += ray(b, mad(p, v3(0, 0, 1), 1e-3f), q, 2.f, 0, 0, 0, 1) < 0; } a = ok / 6.f; (void)T; (void)B; V j = norm(add(sd, v3((rf(&s) - .5f) * .012f, (rf(&s) - .5f) * .012f, 0))); float sh = lit(b, mad(p, v3(0, 0, 1), 1e-3f), j, 60, f, fm, mats, uv, tp, tn, ntex); V am = AMB(v3(0, 0, 1)); float gx = p.x - floorf(p.x), gy = p.y - floorf(p.y), jt = (gx < .008f || gy < .008f) ? .72f : 1, A = .46f * jt; V E = add(mul(am, a), mul(sc, sh * maxf(sd.z, 0))); c = mul(E, A); float fog = clampf((g - 14) / 60, 0, 1); V sk = mul(hor, .9f); c = add(mul(c, 1 - fog), mul(sk, fog)); } else c = SKY(d); sum = add(sum, c); continue; }
      if (dot(n, d) > -.02f) n = norm(mad(n, d, -(dot(n, d) + .02f))); V v = mul(d, -1), j = norm(add(sd, v3((rf(&s) - .5f) * .012f, (rf(&s) - .5f) * .012f, (rf(&s) - .5f) * .012f))); float nl = dot(n, sd), sh = nl > 0 || tr > 0 ? lit(b, mad(p, ng, .0012f), j, 60, f, fm, mats, uv, tp, tn, ntex) : 0; (void)mt; float dif = maxf(nl, 0); V am = AMB(n), E = add(mul(am, ao), mul(sc, sh * dif));
      c = v3(al.x * E.x, al.y * E.y, al.z * E.z); if (tr > 0) { float wr = clampf((nl + .45f) / 1.45f, 0, 1) - dif / 1.0f * .69f; wr = maxf(wr, 0) * tr * 2; float sh2 = lit(b, mad(p, n, .012f), j, 60, f, fm, mats, uv, tp, tn, ntex); c = add(c, v3(al.x * sc.x * wr * sh2, al.y * sc.y * wr * .42f * sh2, al.z * sc.z * wr * .3f * sh2)); }
      float a2 = rough * rough; a2 *= a2; V h = norm(add(sd, v)); float nh = maxf(dot(n, h), 0), nv = maxf(dot(n, v), .02f), vh = maxf(dot(v, h), 0), F0 = .08f * spec, F = F0 + (1 - F0) * powf(1 - vh, 5), k2 = rough * rough * .5f, G = 1 / ((maxf(nl, 0) * (1 - k2) + k2) * (nv * (1 - k2) + k2) * 4), dn = nh * nh * (a2 - 1) + 1, Dg = a2 / (3.14159f * dn * dn); if (nl > 0 && sh > 0) c = add(c, mul(sc, 3.14159f * Dg * G * F * nl)); V rr = sub(mul(n, 2 * nv), v), se = SKY(rr); float Fe = F0 + (maxf(1 - rough, F0) - F0) * powf(1 - nv, 5); c = add(c, mul(se, Fe * ao * ao)); if (sheen > 0) c = add(c, mul(add(mul(am, ao), mul(sc, sh * dif * .5f)), sheen * powf(1 - nv, 3) * .25f));
      sum = add(sum, c); }
    float q[3] = {sum.x * ex / spp, sum.y * ex / spp, sum.z * ex / spp}; for (int z = 0; z < 3; z++) { float a = q[z]; a = a * (2.51f * a + .03f) / (a * (2.43f * a + .59f) + .14f); a = clampf(a, 0, 1); a = a <= .0031308f ? a * 12.92f : 1.055f * powf(a, 1 / 2.4f) - .055f; out[(y * W + x) * 3 + z] = (unsigned char)(a * 255 + .5f); } }
  bvh_free(b);
}
