/* Fast parts of the street generators, compiled on demand by street_kit.py (gcc -O2 -shared): ambient occlusion per vertex (small BVH) and a software
   renderer for quick looks (z-buffer, supersampling, one sun with shadow map, analytic sky). Triangle soups, z up, metres. */
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef struct { float lo[3], hi[3]; int a, n; } Node; /* n > 0: leaf with n triangles from a; else children a, a + 1 */
typedef struct { Node *nd; int *id; const float *t; int nn; } Bvh;

static float cen(const float *t, int i, int k) { return (t[i * 9 + k] + t[i * 9 + 3 + k] + t[i * 9 + 6 + k]) / 3; }
static void split(Bvh *b, int me, int a, int n) {
  Node *q = &b->nd[me]; float cl[3] = {1e9f, 1e9f, 1e9f}, ch[3] = {-1e9f, -1e9f, -1e9f};
  for (int k = 0; k < 3; k++) { q->lo[k] = 1e9f; q->hi[k] = -1e9f; }
  for (int i = a; i < a + n; i++) for (int k = 0; k < 3; k++) { for (int c = 0; c < 3; c++) { float v = b->t[b->id[i] * 9 + c * 3 + k]; if (v < q->lo[k]) q->lo[k] = v; if (v > q->hi[k]) q->hi[k] = v; } float v = cen(b->t, b->id[i], k); if (v < cl[k]) cl[k] = v; if (v > ch[k]) ch[k] = v; }
  int ax = 0; for (int k = 1; k < 3; k++) if (ch[k] - cl[k] > ch[ax] - cl[ax]) ax = k;
  if (n <= 4 || ch[ax] - cl[ax] < 1e-7f) { q->a = a; q->n = n; return; }
  /* binned surface area heuristic on the longest axis */
  enum { B = 12 }; int cnt[B] = {0}; float bl[B][3], bh[B][3]; for (int i = 0; i < B; i++) for (int k = 0; k < 3; k++) { bl[i][k] = 1e9f; bh[i][k] = -1e9f; }
  float s = B / (ch[ax] - cl[ax]);
  for (int i = a; i < a + n; i++) { int j = (int)((cen(b->t, b->id[i], ax) - cl[ax]) * s); if (j > B - 1) j = B - 1; cnt[j]++; for (int c = 0; c < 3; c++) for (int k = 0; k < 3; k++) { float v = b->t[b->id[i] * 9 + c * 3 + k]; if (v < bl[j][k]) bl[j][k] = v; if (v > bh[j][k]) bh[j][k] = v; } }
  float best = 1e30f; int cut = -1;
  for (int c = 1; c < B; c++) { float A = 0; for (int side = 0; side < 2; side++) { float l[3] = {1e9f, 1e9f, 1e9f}, h[3] = {-1e9f, -1e9f, -1e9f}; int m = 0; for (int j = side ? c : 0; j < (side ? B : c); j++) { if (!cnt[j]) continue; m += cnt[j]; for (int k = 0; k < 3; k++) { if (bl[j][k] < l[k]) l[k] = bl[j][k]; if (bh[j][k] > h[k]) h[k] = bh[j][k]; } } if (!m) { A = 1e30f; break; } float x = h[0] - l[0], y = h[1] - l[1], z = h[2] - l[2]; A += m * (x * y + y * z + z * x); } if (A < best) { best = A; cut = c; } }
  int i = a, j = a + n - 1; if (cut > 0) { while (i <= j) { int g = (int)((cen(b->t, b->id[i], ax) - cl[ax]) * s); if (g > B - 1) g = B - 1; if (g < cut) i++; else { int x = b->id[i]; b->id[i] = b->id[j]; b->id[j--] = x; } } }
  if (i <= a || i >= a + n) i = a + n / 2;
  int c = b->nn; b->nn += 2; q->a = c; q->n = 0; split(b, c, a, i - a); split(b, c + 1, i, a + n - i);
}
static Bvh build(const float *t, int n) { Bvh b; b.t = t; b.nd = malloc(sizeof(Node) * (2 * n + 2)); b.id = malloc(sizeof(int) * (n + 1)); for (int i = 0; i < n; i++) b.id[i] = i; b.nn = 1; split(&b, 0, 0, n); return b; }
static void drop(Bvh *b) { free(b->nd); free(b->id); }

/* nearest hit within tmax; returns the distance or -1; *back = 1 when the face is seen from behind */
static float cast(const Bvh *b, const float *o, const float *d, float tmax, int any, int *back) {
  float iv[3], best = tmax; int hit = 0, st[64], sp = 0; for (int k = 0; k < 3; k++) iv[k] = 1.f / (fabsf(d[k]) < 1e-9f ? (d[k] < 0 ? -1e-9f : 1e-9f) : d[k]); st[sp++] = 0;
  while (sp) { const Node *q = &b->nd[st[--sp]]; float t0 = 0, t1 = best; for (int k = 0; k < 3; k++) { float x = (q->lo[k] - o[k]) * iv[k], y = (q->hi[k] - o[k]) * iv[k]; if (x > y) { float z = x; x = y; y = z; } if (x > t0) t0 = x; if (y < t1) t1 = y; } if (t0 > t1 * 1.00001f) continue;
    if (!q->n) { if (sp < 62) { st[sp++] = q->a; st[sp++] = q->a + 1; } continue; }
    for (int i = q->a; i < q->a + q->n; i++) { const float *t = b->t + b->id[i] * 9; float e1[3], e2[3], p[3], s[3], w[3]; for (int k = 0; k < 3; k++) { e1[k] = t[3 + k] - t[k]; e2[k] = t[6 + k] - t[k]; }
      p[0] = d[1] * e2[2] - d[2] * e2[1]; p[1] = d[2] * e2[0] - d[0] * e2[2]; p[2] = d[0] * e2[1] - d[1] * e2[0]; float det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2]; if (fabsf(det) < 1e-14f) continue; float id = 1 / det;
      for (int k = 0; k < 3; k++) s[k] = o[k] - t[k]; float u = (s[0] * p[0] + s[1] * p[1] + s[2] * p[2]) * id; if (u < -1e-6f || u > 1.000001f) continue; w[0] = s[1] * e1[2] - s[2] * e1[1]; w[1] = s[2] * e1[0] - s[0] * e1[2]; w[2] = s[0] * e1[1] - s[1] * e1[0];
      float v = (d[0] * w[0] + d[1] * w[1] + d[2] * w[2]) * id; if (v < -1e-6f || u + v > 1.000001f) continue; float z = (e2[0] * w[0] + e2[1] * w[1] + e2[2] * w[2]) * id; if (z > 1e-6f && z < best) { best = z; hit = 1; if (back) *back = det < 0; if (any) return z; } } }
  return hit ? best : -1;
}

/* openness 0..1 of np points with normals; buried = most rays leave through the back of a face */
void st_ao(const float *tri, int nt, const float *p, const float *n, int np, int rays, float dist, float floor_z, float floor_d, float *out, unsigned char *buried) {
  Bvh b = build(tri, nt);
  for (int i = 0; i < np; i++) { const float *N = n + i * 3, *P = p + i * 3; float a[3] = {fabsf(N[0]) < .8f, fabsf(N[0]) >= .8f, 0}, T[3], U[3], o[3], l, occ = 0; int bk = 0;
    T[0] = N[1] * a[2] - N[2] * a[1]; T[1] = N[2] * a[0] - N[0] * a[2]; T[2] = N[0] * a[1] - N[1] * a[0]; l = 1 / sqrtf(T[0] * T[0] + T[1] * T[1] + T[2] * T[2] + 1e-20f); for (int k = 0; k < 3; k++) T[k] *= l; U[0] = N[1] * T[2] - N[2] * T[1]; U[1] = N[2] * T[0] - N[0] * T[2]; U[2] = N[0] * T[1] - N[1] * T[0];
    for (int k = 0; k < 3; k++) o[k] = P[k] + N[k] * 5e-4f;
    for (int j = 0; j < rays; j++) { float s = (j + .5f) / rays, r = sqrtf(s), f = (j + .5f) * 2.399963f, x = r * cosf(f), y = r * sinf(f), z = sqrtf(1 - s), d[3]; for (int k = 0; k < 3; k++) d[k] = T[k] * x + U[k] * y + N[k] * z; int back = 0; float t = cast(&b, o, d, dist, 0, &back); if (t >= 0) { occ += 1 - t / dist; bk += back; } else if (floor_d > 0 && d[2] < -1e-3f && o[2] >= floor_z - 1e-3f) { float q = (o[2] - floor_z) / -d[2]; if (q < floor_d) occ += 1 - q / floor_d; } }
    out[i] = 1 - occ / rays; buried[i] = bk > .62f * rays; }
  drop(&b);
}

/* first hits from outside: counts faces seen from behind (inside-out or open meshes). o, d: m rays */
void st_probe(const float *tri, int nt, const float *o, const float *d, int m, float tmax, float *t, unsigned char *back) { Bvh b = build(tri, nt); for (int i = 0; i < m; i++) { int k = 0; t[i] = cast(&b, o + i * 3, d + i * 3, tmax, 0, &k); back[i] = (unsigned char)k; } drop(&b); }

/* ------------------------------------------------------------------ renderer */
static float mn(float a, float b) { return a < b ? a : b; } static float mx(float a, float b) { return a > b ? a : b; } static float cl(float x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
static float dot(const float *a, const float *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; } static void nrm(float *a) { float l = 1 / sqrtf(dot(a, a) + 1e-20f); a[0] *= l; a[1] *= l; a[2] *= l; }
/* sky radiance for a direction; blur 0..1 */
static void sky(const float *d, float blur, const float *E, float *c) { float h = d[2], w = .03f + .5f * blur, g = cl((h + w) / (2 * w)); g = g * g * (3 - 2 * g); float u = powf(cl(h), .45f + .3f * blur); for (int k = 0; k < 3; k++) { float s = E[k] * (1 - u) + E[3 + k] * u; c[k] = E[6 + k] * (1 - g) + s * g; } }

/* tri: n x 9 positions; nor n x 9; col n x 12 (rgb, ao per corner); uv n x 6; mat n: index into M (rough, metal, spec, emit r g b, sides, texture) x 8; sides: 0 front only, 1 both, 2 both and no shadow, 3 glass
   cam: eye 3, right 3, up 3, forward 3, tan half fov (vertical), ortho half height (0 = perspective); light: sun direction 3, sun colour 3, sky horizon 3, zenith 3, ground 3
   texture: nt images of ts x ts x 7 floats (rgb, normal xy, ao, rough), tile sizes; out: w x h x 4 (rgb linear, coverage) */
void st_render(const float *tri, const float *nor, const float *col, const float *uv, const int *mat, int n, const float *M, const float *cam, const float *li, const float *tex, const float *tile, int ts, int w, int h, int ss, int smn, float *out) {
  int W = w * ss, H = h * ss; float *zb = malloc(sizeof(float) * W * H), *im = calloc((size_t)W * H, 12), *sm = malloc(sizeof(float) * smn * smn); unsigned char *cv = calloc(W * H, 1); for (int i = 0; i < W * H; i++) zb[i] = 1e30f; for (int i = 0; i < smn * smn; i++) sm[i] = 1e30f;
  const float *eye = cam, *R = cam + 3, *U = cam + 6, *F = cam + 9, th = cam[12], oh = cam[13]; float S[3] = {li[0], li[1], li[2]}; nrm(S);
  /* shadow map: orthographic along the sun around the casters (flag 2 of the two-sided field = does not cast) */
  float sr[3] = {-S[1], S[0], 0}, su[3]; if (fabsf(S[2]) > .999f) { sr[0] = 1; sr[1] = 0; } nrm(sr); su[0] = S[1] * sr[2] - S[2] * sr[1]; su[1] = S[2] * sr[0] - S[0] * sr[2]; su[2] = S[0] * sr[1] - S[1] * sr[0];
  float lx = 1e9f, hx = -1e9f, ly = 1e9f, hy = -1e9f; for (int i = 0; i < n; i++) if (M[mat[i] * 8 + 6] < 1.5f) for (int c = 0; c < 3; c++) { float a = dot(tri + i * 9 + c * 3, sr), b = dot(tri + i * 9 + c * 3, su); lx = mn(lx, a); hx = mx(hx, a); ly = mn(ly, b); hy = mx(hy, b); }
  float sc = smn / (mx(hx - lx, hy - ly) + .02f); lx -= .01f; ly -= .01f;
  for (int i = 0; i < n; i++) if (M[mat[i] * 8 + 6] < 1.5f) { float X[3], Y[3], Z[3]; for (int c = 0; c < 3; c++) { const float *p = tri + i * 9 + c * 3; X[c] = (dot(p, sr) - lx) * sc; Y[c] = (dot(p, su) - ly) * sc; Z[c] = -dot(p, S); }
    float A = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0]); if (fabsf(A) < 1e-9f) continue; int x0 = mx(0, floorf(mn(X[0], mn(X[1], X[2])))), x1 = mn(smn - 1, ceilf(mx(X[0], mx(X[1], X[2])))), y0 = mx(0, floorf(mn(Y[0], mn(Y[1], Y[2])))), y1 = mn(smn - 1, ceilf(mx(Y[0], mx(Y[1], Y[2]))));
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) { float px = x + .5f, py = y + .5f, a = ((X[1] - px) * (Y[2] - py) - (X[2] - px) * (Y[1] - py)) / A, b = ((X[2] - px) * (Y[0] - py) - (X[0] - px) * (Y[2] - py)) / A, c = 1 - a - b; if (a < 0 || b < 0 || c < 0) continue; float z = a * Z[0] + b * Z[1] + c * Z[2]; float *q = sm + y * smn + x; if (z < *q) *q = z; } }
  for (int i = 0; i < n; i++) { const float *m = M + mat[i] * 8; float X[8], Y[8], Q[8], B[8][3]; int nv = 0; /* clip at the near plane */
    float zc[3], xc[3], yc[3]; for (int c = 0; c < 3; c++) { float d[3]; for (int k = 0; k < 3; k++) d[k] = tri[i * 9 + c * 3 + k] - eye[k]; xc[c] = dot(d, R); yc[c] = dot(d, U); zc[c] = dot(d, F); }
    const float N0 = .02f; for (int c = 0; c < 3; c++) { int e = (c + 1) % 3; int in = zc[c] > N0, jn = zc[e] > N0; float wv = oh > 0 ? 1 : 0; if (in) { float iz = wv ? 1 : 1 / zc[c], s = wv ? H / (2 * oh) : H / (2 * th); X[nv] = W * .5f + xc[c] * iz * s; Y[nv] = H * .5f - yc[c] * iz * s; Q[nv] = wv ? 1 : iz; B[nv][0] = c == 0; B[nv][1] = c == 1; B[nv][2] = c == 2; nv++; }
      if (in != jn) { float t = (N0 - zc[c]) / (zc[e] - zc[c]), x = xc[c] + t * (xc[e] - xc[c]), y = yc[c] + t * (yc[e] - yc[c]), iz = wv ? 1 : 1 / N0, s = wv ? H / (2 * oh) : H / (2 * th); X[nv] = W * .5f + x * iz * s; Y[nv] = H * .5f - y * iz * s; Q[nv] = wv ? 1 : iz; B[nv][0] = B[nv][1] = B[nv][2] = 0; B[nv][c] = 1 - t; B[nv][e] = t; nv++; } }
    for (int f = 1; f + 1 < nv; f++) { int v[3] = {0, f, f + 1}; float x0_ = X[v[0]], y0_ = Y[v[0]], x1_ = X[v[1]], y1_ = Y[v[1]], x2_ = X[v[2]], y2_ = Y[v[2]], A = (x1_ - x0_) * (y2_ - y0_) - (x2_ - x0_) * (y1_ - y0_); if (fabsf(A) < 1e-9f) continue; int front = A < 0; if (!front && m[6] < .5f) continue; /* y points down: counter-clockwise triangles have a negative area */
      int xa = mx(0, floorf(mn(x0_, mn(x1_, x2_)))), xb = mn(W - 1, ceilf(mx(x0_, mx(x1_, x2_)))), ya = mx(0, floorf(mn(y0_, mn(y1_, y2_)))), yb = mn(H - 1, ceilf(mx(y0_, mx(y1_, y2_))));
      for (int y = ya; y <= yb; y++) for (int x = xa; x <= xb; x++) { float px = x + .5f, py = y + .5f, a = ((x1_ - px) * (y2_ - py) - (x2_ - px) * (y1_ - py)) / A, b = ((x2_ - px) * (y0_ - py) - (x0_ - px) * (y2_ - py)) / A, c = 1 - a - b; if (a < 0 || b < 0 || c < 0) continue;
        float q = a * Q[v[0]] + b * Q[v[1]] + c * Q[v[2]], g[3]; for (int k = 0; k < 3; k++) g[k] = (a * Q[v[0]] * B[v[0]][k] + b * Q[v[1]] * B[v[1]][k] + c * Q[v[2]] * B[v[2]][k]) / q; float P[3], z = 0; for (int k = 0; k < 3; k++) { P[k] = g[0] * tri[i * 9 + k] + g[1] * tri[i * 9 + 3 + k] + g[2] * tri[i * 9 + 6 + k]; z += (P[k] - eye[k]) * F[k]; }
        int o = y * W + x; if (z >= zb[o]) continue; if (m[6] > 2.5f && (x + 3 * y) % 7) continue; /* glass: screen door */ zb[o] = z; cv[o] = m[6] < 1.5f ? 1 : 2; float N[3], C[4], V[3]; for (int k = 0; k < 3; k++) { N[k] = g[0] * nor[i * 9 + k] + g[1] * nor[i * 9 + 3 + k] + g[2] * nor[i * 9 + 6 + k]; V[k] = oh > 0 ? -F[k] : eye[k] - P[k]; } nrm(N); nrm(V); if (!front) for (int k = 0; k < 3; k++) N[k] = -N[k]; for (int k = 0; k < 4; k++) C[k] = g[0] * col[i * 12 + k] + g[1] * col[i * 12 + 4 + k] + g[2] * col[i * 12 + 8 + k];
        float rough = m[0], ao = C[3], NG[3] = {N[0], N[1], N[2]}; int tx = (int)m[7];
        if (tx >= 0) { float a0 = g[0] * uv[i * 6] + g[1] * uv[i * 6 + 2] + g[2] * uv[i * 6 + 4], a1 = g[0] * uv[i * 6 + 1] + g[1] * uv[i * 6 + 3] + g[2] * uv[i * 6 + 5], T[7]; a0 = a0 / tile[tx] * ts; a1 = a1 / tile[tx] * ts; int i0 = (int)floorf(a0), i1 = (int)floorf(a1); float f0 = a0 - i0, f1 = a1 - i1; int j0 = ((i0 % ts) + ts) % ts, j1 = ((i1 % ts) + ts) % ts, k0 = (j0 + 1) % ts, k1 = (j1 + 1) % ts; const float *I = tex + (size_t)tx * ts * ts * 7;
          for (int k = 0; k < 7; k++) T[k] = (1 - f1) * ((1 - f0) * I[(j1 * ts + j0) * 7 + k] + f0 * I[(j1 * ts + k0) * 7 + k]) + f1 * ((1 - f0) * I[(k1 * ts + j0) * 7 + k] + f0 * I[(k1 * ts + k0) * 7 + k]);
          C[0] *= T[0]; C[1] *= T[1]; C[2] *= T[2]; ao *= T[5]; rough = cl(rough * 2 * T[6]); /* tangent frame from the uv gradient */ float e1[3], e2[3], du1 = uv[i * 6 + 2] - uv[i * 6], dv1 = uv[i * 6 + 3] - uv[i * 6 + 1], du2 = uv[i * 6 + 4] - uv[i * 6], dv2 = uv[i * 6 + 5] - uv[i * 6 + 1], det = du1 * dv2 - du2 * dv1; if (fabsf(det) > 1e-12f) { float TT[3], BB[3]; for (int k = 0; k < 3; k++) { e1[k] = tri[i * 9 + 3 + k] - tri[i * 9 + k]; e2[k] = tri[i * 9 + 6 + k] - tri[i * 9 + k]; TT[k] = (e1[k] * dv2 - e2[k] * dv1) / det; BB[k] = (e2[k] * du1 - e1[k] * du2) / det; } nrm(TT); nrm(BB); for (int k = 0; k < 3; k++) N[k] += TT[k] * T[3] - BB[k] * T[4]; nrm(N); } }
        if (rough < .04f) rough = .04f; float nl = dot(N, S), nv_ = mx(dot(N, V), .02f), sh = 1; if (nl > 0) { float bias = .0025f + 1.5f / sc, qx = (dot(P, sr) + dot(NG, sr) * bias - lx) * sc, qy = (dot(P, su) + dot(NG, su) * bias - ly) * sc, qz = -dot(P, S) - bias; float s = 0; for (int e = -1; e < 2; e++) for (int f2 = -1; f2 < 2; f2++) { int ix = (int)(qx + e * .9f), iy = (int)(qy + f2 * .9f); s += ix < 0 || iy < 0 || ix >= smn || iy >= smn || sm[iy * smn + ix] > qz; } sh = s / 9; } else nl = 0;
        float Hh[3], Rr[3], env[3], irr[3], vn = 2 * dot(N, V); for (int k = 0; k < 3; k++) { Hh[k] = V[k] + S[k]; Rr[k] = N[k] * vn - V[k]; } nrm(Hh); sky(Rr, rough, li + 6, env); sky(N, 1, li + 6, irr);
        float a2 = rough * rough; a2 *= a2; float nh = mx(dot(N, Hh), 0), vh = mx(dot(V, Hh), 0), D = a2 / (3.14159f * powf(nh * nh * (a2 - 1) + 1, 2)), kk = (rough + 1) * (rough + 1) / 8, G = 1 / ((nl * (1 - kk) + kk) * (nv_ * (1 - kk) + kk) * 4); /* split-sum fit */ float r0 = 1 - rough, r1 = -.0275f * rough + .0425f, r2 = 1.04f - .572f * rough, r3 = .022f * rough - .04f, a4 = mn(r0 * r0, exp2f(-9.28f * nv_)) * r0 + r1, AB0 = -1.04f * a4 + r2, AB1 = 1.04f * a4 + r3, so = cl(powf(nv_ + ao, exp2f(-16 * rough - 1)) - 1 + ao);
        for (int k = 0; k < 3; k++) { float alb = C[k], F0 = .08f * m[2] * (1 - m[1]) + alb * m[1], fr = F0 + (1 - F0) * powf(1 - vh, 5), dif = alb * (1 - m[1]); im[o * 3 + k] = dif * (li[3 + k] * nl * sh * .31831f + irr[k] * ao) + li[3 + k] * nl * sh * mn(D * G * fr, 40) + env[k] * (F0 * AB0 + AB1) * so + m[3 + k] * (dot(C, C) > 0 ? 1 : 1); } } } }
  for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { float s[4] = {0, 0, 0, 0}; for (int b = 0; b < ss; b++) for (int a = 0; a < ss; a++) { int o = (y * ss + b) * W + x * ss + a; if (cv[o]) { for (int k = 0; k < 3; k++) s[k] += mn(im[o * 3 + k], 12.f); s[3] += 1; } else { float d[3], c[3], u = oh > 0 ? 0 : (x * ss + a + .5f - W * .5f) / (H * .5f) * th, v = oh > 0 ? 0 : (H * .5f - y * ss - b - .5f) / (H * .5f) * th; for (int k = 0; k < 3; k++) d[k] = F[k] + R[k] * u + U[k] * v; nrm(d); sky(d, 0, li + 6, c); for (int k = 0; k < 3; k++) s[k] += c[k]; } } for (int k = 0; k < 4; k++) out[(y * w + x) * 4 + k] = s[k] / (ss * ss); }
  free(zb); free(im); free(sm); free(cv);
}
