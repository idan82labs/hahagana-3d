"""Curb stones of the ground mesh (build_ground.py): single stones with chamfer, joints, worn paint."""
import math

import numpy as np
import shapely
from shapely import contains_xy, unary_union
from shapely.geometry import LineString, Polygon

import build_ground_paint as paint
from build_ground_lib import cum, noise, normals2, rnd

GAP, COVER = .008, .01                                                       # joint between two stones; the paving runs this far under the stone
STONE = np.array([.355, .338, .305]); MORTAR = np.array([.17, .155, .13])
PAINT = dict(curb_black=(.052, .051, .050), curb_white=(.60, .583, .535), curb_red=(.33, .050, .037), paint_yellow=(.56, .37, .06), curb_stone=STONE)
KINDS = dict(curb_stone=["curb_stone"], curb_red_white=["curb_red", "curb_white"], curb_black_white=["curb_black", "curb_white"], curb_red_yellow=["curb_red", "paint_yellow"])
MAT = dict(curb_black="site_curb_dark", curb_white="curb_white", curb_red="curb_red", paint_yellow="curb_white", curb_stone="curb_stone")


def chains(G, plot):
    """pieces of one curb line (id before the slash) that meet end to end -> [{id, P, closed, ranges [(piece, i0, i1)], w, strip}]; the raised side is on the left"""
    by = {}; own = plot.buffer(-.05)                                                                       # the edgings of the beds inside our plot are made with the plaza
    for c in G["curbs"]:
        if own.contains(LineString([v[:2] for v in c["path"]]).interpolate(.5, normalized=True)): continue
        by.setdefault(c["id"].split("/")[0], []).append(c)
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


def foot(W, c, x, y, h):
    """height from which a curb of height h is measured.  At the drives of the yards the line comes down or up to the pavement together with the drive and ends 1 cm above it"""
    return W.M.ref(c["ref"], x, y) + c["dz"] + W.M.mouth(c["id"], c["dz"] + h - .010, x, y)


def backs(W):
    """top of the curb along its back line: points Nx3"""
    out = []
    for C in W.chains:
        s = cum(C["A"]); q = np.unique(np.r_[np.arange(0, s[-1], .4), s]); p, n = (np.stack([np.interp(q, s, v) for v in M.T], 1) for M in (C["A"], C["N"])); z = np.zeros(len(q))
        for c, a, b in C["ranges"]: m = (q >= s[a] - 1e-6) & (q <= s[b] + 1e-6); u = np.clip((q[m] - s[a]) / max(s[b] - s[a], 1e-6), 0, 1); h = c["h"] + (c.get("h1", c["h"]) - c["h"]) * u; z[m] = foot(W, c, p[m, 0], p[m, 1], h) + h
        out.append(np.c_[p + n * (C["w"] - COVER), z])
    return np.concatenate(out)


def stones(C, ci, W):
    """divide a line into stones -> arrays per stone; in the coarse version four unpainted stones are one piece, except close to the building"""
    s = cum(C["A"]); L = s[-1]; J = C["ranges"][0][0]["joint"]; J = L / max(1, round(L / J)) if C["closed"] else J; edges = sorted({round(float(s[i]), 4) for _, a, b in C["ranges"] for i in (a, b)})
    plain = lambda q: next((r[0]["kind"] == "curb_stone" for r in C["ranges"] if s[r[1]] <= q <= s[r[2]]), False)
    jo = np.arange(0, L + J / 2, J); fine = W.close(np.interp(jo, s, C["A"][:, 0]), np.interp(jo, s, C["A"][:, 1])); jo = [q for i, q in enumerate(jo) if q < L - .1 and all(abs(q - e) > .16 for e in edges) and not (W.lo and i % 4 and plain(q) and not fine[i])]; br = np.array(sorted(edges + jo)); a, b = br[:-1], br[1:]; m = (a + b) / 2; ok = b - a > .03
    piece = np.array([next((k for k, r in enumerate(C["ranges"]) if s[r[1]] - 1e-4 <= v <= s[r[2]] + 1e-4), len(C["ranges"]) - 1) for v in m]); x, y = np.interp(m, s, C["A"][:, 0]), np.interp(m, s, C["A"][:, 1]); far = W.plotd(x, y)
    if W.window: ok &= contains_xy(W.window, x, y)
    first, last = np.r_[True, np.zeros(len(a) - 1, bool)], np.r_[np.zeros(len(a) - 1, bool), True]; k = (m // J).astype(int)
    return s, dict(a=a[ok], b=b[ok], k=k[ok], piece=piece[ok], x=x[ok], y=y[ok], lod=(np.where(W.close(x, y), 0, 2) if W.lo else np.where(far < NEAR, 0, np.where(far < 78, 1, 2)))[ok], first=first[ok] & (not C["closed"]), last=last[ok] & (not C["closed"]))


def colours(C, S, ci):
    """-> material id per stone, albedo per stone: paint that lost against tyres and dust"""
    n = len(S["k"]); r = rnd(S["k"], ci, 3); mats, col = [], np.zeros((n, 3))
    for i in range(n):
        c = C["ranges"][S["piece"][i]][0]; ks = KINDS[c["kind"]]; name = ks[S["k"][i] % len(ks)]; wear = c.get("wear", .45) * (1.35 if c["kind"] == "curb_black_white" else 1); t = 0 if name == "curb_stone" else float(np.clip(wear * (.30 + 1.3 * r[i] ** 1.8), 0, .85)); mats.append("curb_stone" if t > .36 else MAT[name]); col[i] = np.array(PAINT[name]) * (1 - t) + STONE * (.92 if name != "curb_black" else .62) * t
    return np.array(mats), col * (1 + .20 * (rnd(S["k"], ci, 9) - .5))[:, None]


NEAR = 32.0      # stones closer to our plot than this have all their edges and joints
FLUSH = .013     # smaller steps between a stone and the paving behind it are evened out further away
PROFILE = [  # per level of detail: brightness, occlusion, dust of the points of the section (foot, face, top, back)
    dict(low=[.50, .93, 1.05, 1.0, .9, .6], occ=[.55, .95, 1, 1, .9, .6], dust=[.5, .12, .16, .10, .2, .5]), dict(low=[.55, .95, 1.03, 1.0], occ=[.55, .95, 1, 1], dust=[.5, .12, .16, .1]), dict(low=[.6, 1, 1], occ=[.6, 1, 1], dust=[.5, .14, .12])]


def build(W, SC):
    W.n_stones, W.risen, M_STONE = 0, 0.0, np.array(paint.MEAN["curb_stone"])
    for ci, C in enumerate(W.chains):
        s, S = stones(C, ci, W); n = len(S["k"]); A, N, w = C["A"], C["N"], C["w"]
        if not n: continue
        W.n_stones += n; mats, col = colours(C, S, ci); seg = np.diff(A, axis=0); seg /= np.maximum(np.hypot(*seg.T)[:, None], 1e-9); sn = np.c_[-seg[:, 1], seg[:, 0]]
        # stations: both ends of every stone and the corners of the line in between
        g = np.where(S["lod"] == 0, GAP / 2, 0); lo, hi = S["a"] + g, S["b"] - g; i0, i1 = np.searchsorted(s, lo + .004, "right"), np.searchsorted(s, hi - .004, "left"); q, own, vtx = [], [], []
        for k in range(n): v = np.arange(i0[k], i1[k]); q.append(np.r_[lo[k], s[v], hi[k]]); own.append(np.full(len(v) + 2, k)); vtx.append(np.r_[-1, v, -1])
        q, own, vtx = np.concatenate(q), np.concatenate(own), np.concatenate(vtx); idx = np.clip(np.searchsorted(s, q, "right") - 1, 0, len(seg) - 1); end = np.r_[own[1:] != own[:-1], True]; idx = np.where(end & (q - s[idx] < 1e-6) & (idx > 0), idx - 1, idx); p = A[idx] + seg[idx] * (q - s[idx])[:, None]; nn = np.where((vtx >= 0)[:, None], N[np.maximum(vtx, 0)], sn[idx])
        pc = [r[0] for r in C["ranges"]]; pi = S["piece"][own]; get = lambda f: np.array([f(r) for r in pc])[pi]; r0, r1 = np.array([s[r[1]] for r in C["ranges"]])[pi], np.array([s[r[2]] for r in C["ranges"]])[pi]; u = np.clip((q - r0) / np.maximum(r1 - r0, 1e-6), 0, 1); h0, h1 = get(lambda c: c["h"]), get(lambda c: c.get("h1", c["h"])); h = h0 + (h1 - h0) * u
        zr = np.zeros(len(q))
        for j in np.unique(pi): m = pi == j; zr[m] = foot(W, pc[j], p[m, 0], p[m, 1], h[m])
        lod = S["lod"][own]; J = (np.stack([rnd(S["k"], ci, 5), rnd(S["k"], ci, 6)], 1) - .5) * .005 * (S["lod"] == 0)[:, None]; h = h + J[own, 0] * (h > .05); off = rnd(S["k"], ci, 11) * 9; grime = 1 - .22 * np.clip(noise(q * 2.3, own * .37 + ci, 1, 12), 0, 1); M = np.array([paint.MEAN[m] for m in mats])
        for L in range(3):
            st = np.flatnonzero(lod == L)
            if not len(st): continue
            H, O = h[st], J[own[st], 1]; ch = np.minimum(.016, H * .5); one = np.ones(len(st))
            if L == 0: sec = [(O, -.06 * one), (O + .006, H - ch), (O + .006 + ch, H), ((w - .008) * one, H), (w * one, H - np.minimum(.008, H * .4)), (w * one, H - .07)]; v = [0, .2, .22, .22 + w, .23 + w, .29 + w]
            elif L == 1: sec = [(0 * one, -.05 * one), (.006 * one, H - ch), (.006 + ch, H), (w * one, H)]; v = [0, .2, .22, .22 + w]
            else: sec = [(0 * one, -.05 * one), (.004 * one, H), (w * one, H)]; v = [0, .2, .2 + w]
            R = np.stack([np.c_[p[st] + nn[st] * o[:, None], zr[st] + z] for o, z in sec], 1); k = own[st]; f = PROFILE[L]; rgb = np.clip(col[k][:, None] * np.array(f["low"])[None, :, None] * grime[st][:, None, None], 0, 1); d = np.array(f["dust"])[None, :, None] * .55; rgb = rgb * (1 - d) + paint.DUST * d
            fa, la = np.flatnonzero(np.r_[True, k[1:] != k[:-1]]), np.flatnonzero(np.r_[k[1:] != k[:-1], True]); inn = np.zeros((len(st), 2)); inn[fa] += seg[idx[st[fa]]] * .03; inn[la] -= seg[idx[st[la]]] * .03       # at the end of a line the ground beside the stone counts, not the one beyond it
            around = lambda c, e, i=0: W.mesh_z(c[:, 0] + e * nn[st, 0] + i * inn[:, 0], c[:, 1] + e * nn[st, 1] + i * inn[:, 1]); front, back = R[:, 0], R[:, -1]; zf = around(front, -.03); front[:, 2] = np.minimum(front[:, 2], zf - .03); zb = around(back, .03, 1)     # the stone starts below the ground in front of it
            e1 = sec[1][0]; front[:, :2] += nn[st] * (np.clip(-e1 * (zf - front[:, 2]) / np.maximum(R[:, 1, 2] - zf, .004) - .001, -.06, 0) - sec[0][0])[:, None]     # and so far out that its face meets the road before the edge of the asphalt: no slit
            if L: m = abs(back[:, 2] - zb) <= FLUSH; back[m, 2] = zb[m] + .001                                                                # no slit between the stone and the paving behind it
            T = np.concatenate([rgb / M[k][:, None], np.broadcast_to(np.array(f["occ"], float)[None, :, None], (*rgb.shape[:2], 1))], 2); uu = q[st] + off[k]; UV = np.stack([np.broadcast_to(uu[:, None], R.shape[:2]), np.broadcast_to(np.array(v)[None], R.shape[:2])], -1); quad = lambda X: np.stack([X[:-1, :-1], X[1:, :-1], X[1:, 1:], X[:-1, 1:]], 2); same = np.r_[k[1:] == k[:-1]] & (np.diff(st) == 1); Q, U, Tq = quad(R)[same], quad(UV)[same], quad(T)[same]; mq = mats[k[:-1][same]]
            for m in np.unique(mq): z = mq == m; SC("site/curbs", m).quads(Q[z].reshape(-1, 4, 3), U[z].reshape(-1, 4, 2), Tq[z].reshape(-1, 4, 4))
            bare = back[:, 2] - zb > (FLUSH if L else -.005); o = np.flatnonzero(same & (bare[:-1] | bare[1:]))         # the ground behind lies lower (parking bays, yards, steep soil)
            low = np.c_[back[:, :2], np.minimum(np.minimum(zb, around(back, .03)), back[:, 2]) - .03]; ub = UV[:, -1]; ul = ub + np.c_[0 * zb, back[:, 2] - low[:, 2]]; tb = T[:, -1]; tl = tb * [.85, .85, .85, .65]
            for m in np.unique(mats[k[o]]) if len(o) else []: z = o[mats[k[o]] == m]; SC("site/curbs", m).quads(*(np.stack([a[z], a[z + 1], b[z + 1], b[z]], 1) for a, b in ((back, low), (ub, ul), (tb, tl))))
            crown = R[:, 3 if L == 0 else -1, 2]; edge = around(back, -.008, 1); over = edge - crown > .004; o = np.flatnonzero(same & (over[:-1] | over[1:])); W.risen += float(np.hypot(*(back[o + 1] - back[o])[:, :2].T).sum()) if len(o) else 0
            if len(o):                                                                                                                      # paving or soil that lies higher than the stone in front of it: its edge, down to the stone
                E = back[:, :2] - nn[st] * COVER; hi, lo_ = np.c_[E, np.maximum(edge, crown - .02)], np.c_[E, crown - .02]; earth = shapely.distance(shapely.points(back[:, :2]), W.softline) < .06; ce = np.where(earth[:, None], [.33, .27, .19], [.33, .31, .28]) / M_STONE; ch_, cl = np.c_[ce, 0 * zb + .9], np.c_[ce * .8, 0 * zb + .6]; uh, ul = np.c_[uu, 0 * zb], np.c_[uu, hi[:, 2] - lo_[:, 2]]
                SC("site/curbs", "curb_stone").quads(*(np.stack([a[o + 1], a[o], b[o], b[o + 1]], 1) for a, b in ((hi, lo_), (uh, ul), (ch_, cl))))
            np_ = R.shape[1] + 1; i = np.arange(1, np_ - 1)
            top = R[:, 1 if L == 2 else 2, 2]; dz = np.r_[0, np.where(st[fa[1:]] == st[la[:-1]] + 1, top[fa[1:]] - top[la[:-1]], 0)]          # a high stone beside a dropped one shows its end
            for e, sgn, on in ((fa, -1, S["first"][k[fa]] | (dz > .012)), (la, 1, S["last"][k[la]] | (np.r_[dz[1:], 0] < -.012))):               # end faces
                e = e[on]; tri = np.c_[0 * i, i, i + 1] if sgn < 0 else np.c_[0 * i, i + 1, i]
                for m in np.unique(mats[k[e]]) if len(e) else []:
                    z = e[mats[k[e]] == m]; X = np.concatenate([R[z], R[z, -1:]], 1); o = seg[idx[st[z]]] * sgn * .04                               # section + the corner below the back edge
                    for j, low_ in ((0, X[:, 0, 2]), (-1, low[z, 2])): X[:, j, 2] = np.minimum(low_, W.mesh_z(X[:, j, 0] + o[:, 0], X[:, j, 1] + o[:, 1]) - .03)
                    c = np.concatenate([np.broadcast_to((col[k[z]] * .55 / M[k[z]])[:, None], (len(z), np_, 3)), np.full((len(z), np_, 1), .5)], 2); SC("site/curbs", m).add(X.reshape(-1, 3), (tri[None] + np.arange(len(z))[:, None, None] * np_).reshape(-1, 3), np.repeat(np.c_[seg[idx[st[z]]] * sgn, np.zeros(len(z))], np_, 0), np.stack([X[..., 0] + X[..., 1], X[..., 2]], -1).reshape(-1, 2), c.reshape(-1, 4))
            if L == 0:                                                                                                                      # sandy mortar closes the joint between the sections of two stones
                z = la[:-1][(st[la[:-1] + 1] == st[la[:-1]] + 1) & (~S["last"][k[la[:-1]]]) & (np.linalg.norm(R[la[:-1], 1, :2] - R[la[:-1] + 1, 1, :2], axis=1) < .05)]; a0, b0 = R[z], R[z + 1]; c = np.r_[MORTAR / paint.MEAN["curb_stone"], .5]; uv = np.array([[0, 0], [.01, 0], [.01, .1], [0, .1]]); B = SC("site/curbs", "curb_stone")
                soil = (shapely.distance(shapely.points(a0[:, 4, :2]), W.softline) < .06) | (a0[:, 4, 2] - zb[z] > .001)                 # where soil or a lower paving lies behind the curb its back can be seen
                for i, j in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5)): m = soil if i > 2 else np.ones(len(z), bool); B.quads(np.stack([a0[m, i], b0[m, i], b0[m, j], a0[m, j]], 1), uv, c)
