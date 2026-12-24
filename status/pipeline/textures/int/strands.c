// Periodic height-field tools for the interior texture generators (called through ctypes from texkit.py).
//  strands(): z-buffer rasteriser for round / flattened yarns given as chains of tapered capsules, wraps around in x and y.
//  ao():      horizon based ambient occlusion of a periodic height field (cosine weighted, cos^2 of the horizon per azimuth).
//  relax():   Lloyd-like repulsion of periodic points (blue noise).
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
static inline int wrap(int a, int n) { a %= n; return a < 0 ? a + n : a; }
// seg: x0 y0 z0 r0 x1 y1 z1 r1 s0 s1 (pixels; s = arc length); id per segment; flat: height scale of the cross section (1 = round); pw: cross-section exponent (.5 = circle, larger = softer)
void strands(int n, int m, const float* seg, const int32_t* id, float flat, float pw, float* H, int32_t* ID, float* S, float* V, float* A) {
  for (int k = 0; k < m; k++) { const float* q = seg + 10 * k; float x0 = q[0], y0 = q[1], z0 = q[2], r0 = q[3], x1 = q[4], y1 = q[5], z1 = q[6], r1 = q[7], R = r0 > r1 ? r0 : r1;
    float dx = x1 - x0, dy = y1 - y0, L2 = dx * dx + dy * dy, L = sqrtf(L2) + 1e-9f, ang = atan2f(dy, dx);
    int ax = (int)floorf((x0 < x1 ? x0 : x1) - R), bx = (int)ceilf((x0 > x1 ? x0 : x1) + R), ay = (int)floorf((y0 < y1 ? y0 : y1) - R), by = (int)ceilf((y0 > y1 ? y0 : y1) + R);
    for (int y = ay; y <= by; y++) { int yy = wrap(y, n); for (int x = ax; x <= bx; x++) { float px = x - x0, py = y - y0, t = L2 > 1e-8f ? (px * dx + py * dy) / L2 : 0; t = t < 0 ? 0 : t > 1 ? 1 : t;
        float ex = px - t * dx, ey = py - t * dy, d2 = ex * ex + ey * ey, r = r0 + t * (r1 - r0); if (d2 >= r * r) continue;
        float c = powf(1 - d2 / (r * r), pw), h = z0 + t * (z1 - z0) + flat * r * c; int o = yy * n + wrap(x, n);
        if (h > H[o]) { H[o] = h; ID[o] = id[k]; S[o] = q[8] + t * (q[9] - q[8]); V[o] = (dx * py - dy * px) / (L * r); A[o] = ang; } } } }
}
void ao(int w, int h, const float* H, float px, int dirs, int steps, float maxr, float* out) { // H and px in the same unit; maxr in pixels
  float* D = malloc(sizeof(float) * steps); for (int s = 0; s < steps; s++) { float f = (s + 1.f) / steps; D[s] = 1 + (maxr - 1) * f * f; } memset(out, 0, sizeof(float) * w * h);
  for (int d = 0; d < dirs; d++) { float a = 6.2831853f * (d + .37f) / dirs, cx = cosf(a), cy = sinf(a); int* ox = malloc(sizeof(int) * steps); int* oy = malloc(sizeof(int) * steps); float* id = malloc(sizeof(float) * steps); int m = 0;
    for (int s = 0; s < steps; s++) { int X = (int)lrintf(cx * D[s]), Y = (int)lrintf(cy * D[s]); if (!X && !Y) continue; if (m && ox[m - 1] == X && oy[m - 1] == Y) continue; ox[m] = X; oy[m] = Y; id[m++] = 1.f / (px * sqrtf((float)(X * X + Y * Y))); }
    for (int y = 0; y < h; y++) for (int s = 0; s < 1; s++) { float* T = out + (size_t)y * w; for (int x = 0; x < w; x++) { float c = H[(size_t)y * w + x], t = 0; for (int k = 0; k < m; k++) { int X = x + ox[k], Y = y + oy[k]; X = X < 0 ? X + w : X >= w ? X - w : X; Y = Y < 0 ? Y + h : Y >= h ? Y - h : Y; float g = (H[(size_t)Y * w + X] - c) * id[k]; if (g > t) t = g; } T[x] += 1.f / (1.f + t * t); } }
    free(ox); free(oy); free(id); }
  for (size_t i = 0; i < (size_t)w * h; i++) out[i] /= dirs; free(D);
}
