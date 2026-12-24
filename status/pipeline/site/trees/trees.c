// Small kernels of the tree pipeline: orthographic visibility buffer with cut-out test, many-direction occlusion, transmittance through a voxel field.
#include <math.h>
#include <stdlib.h>
#include <string.h>

static inline float mn(float a, float b) { return a < b ? a : b; }
static inline float mx(float a, float b) { return a > b ? a : b; }

void zraster(int W, int H, int nt, const float *P, const int *F, const float *UV, const unsigned char *A, int tw, int th, const unsigned char *fl, float *zb, int *id, float *ba) {
  for (int t = 0; t < nt; t++) {
    const int i0 = F[t * 3], i1 = F[t * 3 + 1], i2 = F[t * 3 + 2]; const float *a = P + i0 * 3, *b = P + i1 * 3, *c = P + i2 * 3;
    float ar = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]); if (fabsf(ar) < 1e-9f) continue; float k = 1.f / ar;
    int x0 = (int)ceilf(mx(0.f, mn(a[0], mn(b[0], c[0])) - .5f)), x1 = (int)floorf(mn(W - 1.f, mx(a[0], mx(b[0], c[0])) - .5f)), y0 = (int)ceilf(mx(0.f, mn(a[1], mn(b[1], c[1])) - .5f)), y1 = (int)floorf(mn(H - 1.f, mx(a[1], mx(b[1], c[1])) - .5f));
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
      float px = x + .5f, py = y + .5f, u = ((px - a[0]) * (c[1] - a[1]) - (py - a[1]) * (c[0] - a[0])) * k, v = ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) * k;
      if (u < -1e-6f || v < -1e-6f || u + v > 1.000001f) continue; float z = a[2] + (b[2] - a[2]) * u + (c[2] - a[2]) * v; int q = y * W + x; if (z <= zb[q]) continue;
      if (fl[t]) { float w = 1 - u - v, s = UV[i0 * 2] * w + UV[i1 * 2] * u + UV[i2 * 2] * v, r = UV[i0 * 2 + 1] * w + UV[i1 * 2 + 1] * u + UV[i2 * 2 + 1] * v; int tx = (int)floorf(s * tw), ty = (int)floorf((1 - r) * th); tx = tx < 0 ? 0 : tx >= tw ? tw - 1 : tx; ty = ty < 0 ? 0 : ty >= th ? th - 1 : ty; if (A[ty * tw + tx] < 128) continue; }
      zb[q] = z; id[q] = t; ba[q * 2] = u; ba[q * 2 + 1] = v;
    }
  }
}

void occlusion(int nq, const float *Q, const float *N, int nt, const float *P, const int *F, int nd, const float *D, const float *wd, int res, float bias, float lift, float *out) {
  float *zb = malloc(sizeof(float) * res * res), *acc = calloc(nq, sizeof(float)), *sum = calloc(nq, sizeof(float)); int nv = 0; for (int i = 0; i < nt * 3; i++) if (F[i] >= nv) nv = F[i] + 1;
  float *T = malloc(sizeof(float) * 3 * (nv + 1));
  for (int d = 0; d < nd; d++) {
    const float *w = D + d * 3; float s[3], t[3]; { float h[3] = {0, 0, 1}; if (fabsf(w[2]) > .9f) { h[0] = 1; h[2] = 0; } s[0] = h[1] * w[2] - h[2] * w[1]; s[1] = h[2] * w[0] - h[0] * w[2]; s[2] = h[0] * w[1] - h[1] * w[0]; float l = 1 / sqrtf(s[0] * s[0] + s[1] * s[1] + s[2] * s[2]); for (int k = 0; k < 3; k++) s[k] *= l; t[0] = w[1] * s[2] - w[2] * s[1]; t[1] = w[2] * s[0] - w[0] * s[2]; t[2] = w[0] * s[1] - w[1] * s[0]; }
    float lo0 = 1e30f, hi0 = -1e30f, lo1 = 1e30f, hi1 = -1e30f;
    for (int i = 0; i < nv; i++) { const float *p = P + i * 3; float x = p[0] * s[0] + p[1] * s[1] + p[2] * s[2], y = p[0] * t[0] + p[1] * t[1] + p[2] * t[2]; T[i * 3] = x; T[i * 3 + 1] = y; T[i * 3 + 2] = p[0] * w[0] + p[1] * w[1] + p[2] * w[2]; lo0 = mn(lo0, x); hi0 = mx(hi0, x); lo1 = mn(lo1, y); hi1 = mx(hi1, y); }
    float sc = (res - 2) / mx(1e-6f, mx(hi0 - lo0, hi1 - lo1)); for (int i = 0; i < res * res; i++) zb[i] = -1e30f;
    for (int f = 0; f < nt; f++) {
      const float *a = T + F[f * 3] * 3, *b = T + F[f * 3 + 1] * 3, *c = T + F[f * 3 + 2] * 3; float ax = (a[0] - lo0) * sc + 1, ay = (a[1] - lo1) * sc + 1, bx = (b[0] - lo0) * sc + 1, by = (b[1] - lo1) * sc + 1, cx = (c[0] - lo0) * sc + 1, cy = (c[1] - lo1) * sc + 1, ar = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax); if (fabsf(ar) < 1e-9f) continue; float k = 1 / ar;
      int x0 = (int)ceilf(mn(ax, mn(bx, cx)) - .5f), x1 = (int)floorf(mx(ax, mx(bx, cx)) - .5f), y0 = (int)ceilf(mn(ay, mn(by, cy)) - .5f), y1 = (int)floorf(mx(ay, mx(by, cy)) - .5f); if (x0 < 0) x0 = 0; if (y0 < 0) y0 = 0; if (x1 > res - 1) x1 = res - 1; if (y1 > res - 1) y1 = res - 1;
      for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) { float px = x + .5f, py = y + .5f, u = ((px - ax) * (cy - ay) - (py - ay) * (cx - ax)) * k, v = ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) * k; if (u < 0 || v < 0 || u + v > 1) continue; float z = a[2] + (b[2] - a[2]) * u + (c[2] - a[2]) * v; if (z > zb[y * res + x]) zb[y * res + x] = z; }
    }
    for (int q = 0; q < nq; q++) {
      const float *n = N + q * 3; float c = n[0] * w[0] + n[1] * w[1] + n[2] * w[2]; if (c <= 0) continue; c *= wd[d]; sum[q] += c; float p[3] = {Q[q * 3] + n[0] * lift, Q[q * 3 + 1] + n[1] * lift, Q[q * 3 + 2] + n[2] * lift};
      int x = (int)(((p[0] * s[0] + p[1] * s[1] + p[2] * s[2]) - lo0) * sc + 1), y = (int)(((p[0] * t[0] + p[1] * t[1] + p[2] * t[2]) - lo1) * sc + 1); if (x < 0 || y < 0 || x >= res || y >= res || zb[y * res + x] <= p[0] * w[0] + p[1] * w[1] + p[2] * w[2] + bias) acc[q] += c;
    }
  }
  for (int q = 0; q < nq; q++) out[q] = sum[q] > 0 ? acc[q] / sum[q] : 1; free(zb); free(acc); free(sum); free(T);
}

void transmit(int nq, const float *Q, int nx, int ny, int nz, const float *G, const float *lo, float cell, int nd, const float *D, const float *wd, float ds, float *out) {
  float inv = 1 / cell, ws = 0; for (int d = 0; d < nd; d++) ws += wd[d];
  for (int q = 0; q < nq; q++) {
    float a = 0; for (int d = 0; d < nd; d++) {
      if (wd[d] <= 0) continue; float x = (Q[q * 3] - lo[0]) * inv, y = (Q[q * 3 + 1] - lo[1]) * inv, z = (Q[q * 3 + 2] - lo[2]) * inv, dx = D[d * 3] * ds * inv, dy = D[d * 3 + 1] * ds * inv, dz = D[d * 3 + 2] * ds * inv, o = 0; x += dx * 1.2f; y += dy * 1.2f; z += dz * 1.2f;
      while (o < 6.f) { float fx = x - .5f, fy = y - .5f, fz = z - .5f; int i = (int)floorf(fx), j = (int)floorf(fy), k = (int)floorf(fz); if (i < -1 || j < -1 || k < -1 || i >= nx || j >= ny || k >= nz) break; fx -= i; fy -= j; fz -= k; float e = 0;
        for (int c = 0; c < 8; c++) { int I = i + (c & 1), J = j + (c >> 1 & 1), K = k + (c >> 2); if (I < 0 || J < 0 || K < 0 || I >= nx || J >= ny || K >= nz) continue; e += G[(I * ny + J) * nz + K] * ((c & 1) ? fx : 1 - fx) * ((c >> 1 & 1) ? fy : 1 - fy) * ((c >> 2) ? fz : 1 - fz); }
        o += e * ds; x += dx; y += dy; z += dz; }
      a += wd[d] * expf(-o); }
    out[q] = a / ws; }
}
