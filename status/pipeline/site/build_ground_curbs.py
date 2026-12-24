"""Curb stones of the ground mesh (build_ground.py): single stones with chamfer, joints, worn paint."""
import math

import numpy as np
from shapely import unary_union
from shapely.geometry import Point, Polygon

import build_ground_paint as paint
from build_ground_lib import cum, noise, normals2, rnd, smooth

GAP, COVER = .008, .01                                                       # joint between two stones; the paving runs this far under the stone
STONE = np.array([.355, .338, .305]); MORTAR = np.array([.17, .155, .13])
PAINT = dict(curb_black=(.052, .051, .050), curb_white=(.60, .583, .535), curb_red=(.33, .050, .037), paint_yellow=(.56, .37, .06), curb_stone=STONE)
KINDS = dict(curb_stone=["curb_stone"], curb_red_white=["curb_red", "curb_white"], curb_black_white=["curb_black", "curb_white"], curb_red_yellow=["curb_red", "paint_yellow"])
MAT = dict(curb_black="site_curb_dark", curb_white="curb_white", curb_red="curb_red", paint_yellow="curb_white", curb_stone="curb_stone")


def chains(G, plot):
    """pieces of one curb line (id before the slash) that meet end to end -> [{id, P, closed, ranges [(piece, i0, i1)], w, strip}]; the raised side is on the left"""
    by = {}
    for c in G["curbs"]: by.setdefault(c["id"].split("/")[0], []).append(c)
    out = []; near = lambda a, b: math.dist(a, b) < .012
    for base, todo in by.items():
        todo = list(todo)
        while todo:
            i = next((k for k, c in enumerate(todo) if not any(near(o["path"][-1], c["path"][0]) for o in todo if o is not c)), 0); c = todo.pop(i); run = [c]
            if not c["closed"]:
                while True:
                    j = next((k for k, o in enumerate(todo) if near(run[-1]["path"][-1], o["path"][0])), None)
                    if j is None: break
                    run.append(todo.pop(j))
            P, R = [], []
            for c in run:
                p = [tuple(v[:2]) for v in c["path"]]; i0 = len(P) - 1 if P else 0; P += p[1:] if P else p; R.append((c, i0, len(P) - 1))
            closed = run[0]["closed"] or (len(P) > 3 and near(P[0], P[-1]))
            if closed and near(P[0], P[-1]): P.pop()
            elif closed: R[-1] = (R[-1][0], R[-1][1], len(P))
            P = np.array(P, float); keep = np.r_[True, np.hypot(*np.diff(P, axis=0).T) > 1e-4]
            if not keep.all(): m = np.cumsum(keep) - 1; m = np.r_[m, m[-1] + 1]; P = P[keep]; R = [(c, int(m[a]), int(m[b])) for c, a, b in R]
            n, _ = normals2(P, closed); w = run[0]["w"]; A = np.vstack([P, P[:1]]) if closed else P; N = np.vstack([n, n[:1]]) if closed else n; q = []
            for a, b, na, nb in zip(A, A[1:], N, N[1:]):
                g = Polygon([a, b, b + nb * (w - COVER), a + na * (w - COVER)]); q.append(g if g.is_valid else g.buffer(0))
            out.append(dict(id=base, P=P, closed=closed, ranges=R, w=w, strip=unary_union(q, grid_size=.001), A=A, N=N))
    return out


def colour(name, wear, r, x, y):
    """-> material, albedo: paint that lost against tyres and dust"""
    c = np.array(PAINT[name]); t = 0 if name == "curb_stone" else np.clip(wear * (.35 + 1.5 * r ** 1.8), 0, .85); s = STONE * (.92 if name != "curb_black" else .62); m = MAT[name]
    if t > .34: m = "curb_stone"
    return m, c * (1 - t) + s * t


def build(W, SC):
    n_stones = 0
    for ci, C in enumerate(W.chains):
        A, N, w = C["A"], C["N"], C["w"]; s = cum(A); seg = np.diff(A, axis=0); seg /= np.maximum(np.hypot(*seg.T)[:, None], 1e-9); sn = np.c_[-seg[:, 1], seg[:, 0]]
        # height of the stone above its reference, along the line; joints
        J = C["ranges"][0][0]["joint"]; edges = sorted({round(float(s[i]), 4) for _, a, b in C["ranges"] for i in (a, b)}); L = s[-1]; J = L / max(1, round(L / J)) if C["closed"] else J
        jo = [q for q in np.arange(0, L + J / 2, J) if q < L - .1 and all(abs(q - e) > .16 for e in edges)]; br = sorted(edges + jo)
        for bi, (a, b) in enumerate(zip(br, br[1:])):
            if b - a < .03: continue
            m = (a + b) / 2; c, i0, i1 = next((r for r in C["ranges"] if s[r[1]] - 1e-4 <= m <= s[r[2]] + 1e-4), C["ranges"][-1]); k = int(m // J); rr = rnd(k, ci, 3); xm, ym = np.interp(m, s, A[:, 0]), np.interp(m, s, A[:, 1]); far = float(W.plotd(xm, ym))
            if W.window and not W.window.contains(Point(xm, ym)): continue
            lod = 0 if far < 42 else 1 if far < 95 else 2
            g = GAP / 2 if lod == 0 else 0; q = np.r_[a + g, s[(s > a + g + .004) & (s < b - g - .004)], b - g]; idx = np.clip(np.searchsorted(s, q, "right") - 1, 0, len(seg) - 1); p = A[idx] + seg[idx] * (q - s[idx])[:, None]; n = sn[idx].copy()
            for t in range(1, len(q) - 1): n[t] = N[np.argmin(abs(s - q[t]))]
            u = (q - s[i0]) / max(s[i1] - s[i0], 1e-6); h = c["h"] + (c.get("h1", c["h"]) - c["h"]) * np.clip(u, 0, 1); zr = W.M.ref(c["ref"], p[:, 0], p[:, 1]) + c["dz"]; jit = (np.array([rnd(k, ci, 5), rnd(k, ci, 6), rnd(k, ci, 7)]) - .5) * (.005 if lod == 0 else 0); h = h + jit[0] * (h > .05)
            ch = np.minimum(.016, h * .5); o0 = jit[1]
            if lod == 0: prof = [(o0, -.06 + 0 * h), (o0 + .006, h - ch), (o0 + .006 + ch, h), (w - .008 + 0 * h, h), (w + 0 * h, h - np.minimum(.008, h * .4)), (w + 0 * h, h - .07)]
            elif lod == 1: prof = [(0 * h, -.05 + 0 * h), (.006 + 0 * h, h - ch), (.006 + ch, h), (w + 0 * h, h)]
            else: prof = [(0 * h, -.05 + 0 * h), (.004 + 0 * h, h), (w + 0 * h, h)]
            R = np.stack([np.c_[p + n * np.broadcast_to(np.asarray(o, float), h.shape)[:, None], zr + v] for o, v in prof], 1)                       # station, profile, xyz
            names = KINDS[c["kind"]]; mat, col = colour(names[k % len(names)], c.get("wear", .45), rr, xm, ym); col = col * (1 + .20 * (rnd(k, ci, 9) - .5)); M = paint.MEAN[mat]
            v = np.r_[0, np.cumsum([.2, .02, w, .01, .06])][:R.shape[1]]; off = rnd(k, ci, 11) * 9; low = np.array([.50, .93, 1.05, 1.0, .9, .6]) if lod == 0 else np.array([.55, .95, 1.03, 1.0]) if lod == 1 else np.array([.6, 1, 1]); occ = np.array([.55, .95, 1, 1, .9, .6]) if lod == 0 else np.array([.55, .95, 1, 1]) if lod == 1 else np.array([.6, 1, 1])
            grime = 1 - .22 * np.clip(noise(q * 2.3, k * .37, 1, 12), 0, 1); rgb = np.clip(col * low[None, :, None] * grime[:, None, None], 0, 1); dust = np.array([.5, .12, .16, .10, .2, .5])[:R.shape[1]][None, :, None] * .55; rgb = rgb * (1 - dust) + paint.DUST * dust; tint = np.concatenate([rgb / M, np.broadcast_to(occ[None, :, None], (*rgb.shape[:2], 1))], 2)
            B = SC("site/curbs", mat); m1 = len(q) - 1; P0, P1 = R[:-1], R[1:]
            Q = np.stack([P0[:, :-1], P1[:, :-1], P1[:, 1:], P0[:, 1:]], 2).reshape(-1, 4, 3); T = np.stack([tint[:-1, :-1], tint[1:, :-1], tint[1:, 1:], tint[:-1, 1:]], 2).reshape(-1, 4, 4)
            uu = q + off; U = np.stack([np.stack(np.broadcast_arrays(uu[:-1, None], v[None, :-1]), -1), np.stack(np.broadcast_arrays(uu[1:, None], v[None, :-1]), -1), np.stack(np.broadcast_arrays(uu[1:, None], v[None, 1:]), -1), np.stack(np.broadcast_arrays(uu[:-1, None], v[None, 1:]), -1)], 2).reshape(-1, 4, 2); B.quads(Q, U, T)
            open_a, open_b = not C["closed"] and bi == 0, not C["closed"] and bi == len(br) - 2
            for end, on in ((0, lod == 0 or open_a), (-1, lod == 0 or open_b)):                                                                       # end faces
                if on: e = R[end]; t = -seg[idx[end]] if end == 0 else seg[idx[end]]; i = np.arange(1, len(e) - 1); tri = np.c_[0 * i, i, i + 1] if end == 0 else np.c_[0 * i, i + 1, i]; B.add(e, tri, np.r_[t, 0], np.c_[e[:, 0] - e[0, 0] + e[:, 1] - e[0, 1] + off, e[:, 2] - e[0, 2]], np.c_[np.broadcast_to(col * .55 / M, (len(e), 3)), np.full(len(e), .5)])
            if lod == 0 and h[-1] > .03 and bi < len(br) - 2:                                                                                          # mortar in the joint behind the stone faces
                t = seg[idx[-1]]; a0, b0 = R[-1], R[-1] + np.r_[t * GAP, 0]; d = np.r_[sn[idx[-1]] * .009, 0]; f0, f1, g0, g1 = a0[0] + d, a0[1] + d, b0[0] + d, b0[1] + d; tb = [a0[4] - [0, 0, .004], b0[4] - [0, 0, .004]]; f1 = f1 - [0, 0, .004]; g1 = g1 - [0, 0, .004]
                SC("site/curbs", "curb_stone").quads([[f0, g0, g1, f1], [f1, g1, tb[1], tb[0]]], np.array([[off, 0], [off + .01, 0], [off + .01, .1], [off, .1]]), np.r_[MORTAR / paint.MEAN["curb_stone"], .5])
            n_stones += 1
    W.n_stones = n_stones
