"""Ceiling lamps, air diffusers, sprinklers and smoke detectors of the offices. The drawn layout decides: closed rooms get centred lamps, open space rows on every second facade module."""
import math
import cv2
import numpy as np
import shapely
from scipy.ndimage import minimum_filter1d
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import unary_union
from interior_plan import *
from interior_parts import tile_of

LEN = 1.5            # length of the linear fitting
CLEAR = .195         # its axis to walls, partitions and field edges
deg = lambda v: math.degrees(math.atan2(v[1], v[0]))


class Light:
    def frame(s, r, zone, org, u, mod):
        """raster (4 cm) of one ceiling zone in the frame of its facade: distance to walls, to the partitions of the default layout, and the rooms these form"""
        B, L = s.B, s.L; n = left(u); P = unary_union([pt.wall_poly(w) for w in B.drawn(r)] or [Polygon()]); free = r.poly.difference(unary_union([L.mass, B.pocket])).intersection(zone); Q = type("Q", (), {})(); g = Q.g = .04
        Q.org, Q.u, Q.n, Q.mod, Q.tile, Q.P, Q.free, Q.pts = org, u, n, mod, tile_of(mod), P, free, []
        C = np.concatenate([np.array(k.exterior.coords) for k in polys(free)])[:, :2] - org; Q.x0, Q.x1, Q.y0, Q.y1 = (C @ u).min(), (C @ u).max(), (C @ n).min(), (C @ n).max()
        W, H = int((Q.x1 - Q.x0) / g) + 5, int((Q.y1 - Q.y0) / g) + 5

        def mask(G):
            m = np.zeros((H, W), np.uint8)
            for k in polys(G):
                for j, c in enumerate([k.exterior, *k.interiors]):
                    c = np.array(c.coords)[:, :2] - org; cv2.fillPoly(m, [np.round(np.c_[(c @ u - Q.x0) / g + 2, (c @ n - Q.y0) / g + 2] * 16).astype(np.int32)], 0 if j else 1, shift=4)
            return m
        dist = lambda m: cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 5)[1:-1, 1:-1] * g
        Q.m = mask(free); Q.dt = dist(Q.m); Q.dp = cv2.distanceTransform(1 - mask(P), cv2.DIST_L2, 5) * g if not P.is_empty else np.full((H, W), 99.0, np.float32)
        Q.lab = cv2.connectedComponents((Q.m & (Q.dp > .07) & (Q.dt > .07)).astype(np.uint8), connectivity=4)[1]; Q.sizes = np.bincount(Q.lab.ravel()) * g * g
        F = MultiPolygon([q for q in B.fields if q.intersects(free)]); df = dist(mask(F)) + .14 if not F.is_empty else Q.dt; df = np.where(df < .15, 0, df); k = int(LEN / 2 / g)
        run = lambda ax: np.minimum(minimum_filter1d(np.minimum(Q.dt, df), 2 * k + 1, axis=ax, mode="constant"), minimum_filter1d(Q.dp, 2 * k + 1, axis=ax, mode="nearest") + .05)
        Q.lamp, Q.across = run(0), run(1)                                        # room for a fitting along n / along u
        Q.at = lambda x, y: (np.clip(np.round((np.asarray(y) - Q.y0) / g + 2).astype(int), 0, H - 1), np.clip(np.round((np.asarray(x) - Q.x0) / g + 2).astype(int), 0, W - 1))
        Q.world = lambda x, y: org + u * x + n * y; Q.xy = lambda i, j: ((np.asarray(j) - 2) * g + Q.x0, (np.asarray(i) - 2) * g + Q.y0); return Q

    def put(s, r, Q, id, x, y, turn=False):
        """fitting at local coordinates; turn = along the facade instead of across"""
        p = Q.world(x, y); d = Q.u if turn else Q.n; s.lamp(id, p, deg(d), s.B.board_z(p), r.office); Q.pts.append((x, y)); r.lamps.append((p, d, LEN / 2 if id == "lamp_linear" else 0.0))

    def office_lamps(s, r):
        r.lamps = []; r.q = [s.frame(r, *z) for z in s.B.zones_of(r) if polys(r.poly.difference(unary_union([s.L.mass, s.B.pocket])).intersection(z[0]))]
        for Q in r.q: s.room_lamps(r, Q); s.field_lamps(r, Q); s.corner_lamps(r, Q)
        if r.q: s.niche_lamps(r, r.q[0] if len(r.q) == 1 else s.frame(r, r.poly, r.q[-1].org, r.q[-1].u, r.q[-1].mod))

    def scrap(s, r, Q, c):
        """a small piece that the edge of a ceiling zone cuts off a larger drawn room: lit from there"""
        i = np.argwhere(Q.lab == c); i = i[len(i) // 2]; p = Point(Q.world(*Q.xy(*i))); return Q.sizes[c] < 9 and Q.sizes[c] < .6 * next((k.area for k in r.cells if k.distance(p) < .06), 0)

    def views(s, Q):
        """room number -> True when its longest glazed side runs across the main facade of the zone"""
        c = {}
        for f in s.L.P["facade"]:
            if f.get("screen"): continue
            a, b = np.array(f["a"], float), np.array(f["b"], float); v = unit(b - a); l = float(math.dist(a, b)); D = (f.get("profile") or {}).get("inner", f.get("depth", .225)); t = np.arange(.1, l, .2)
            for d in (.30, .50):
                p = a + np.outer(t, v) + left(v) * (D + s.POCKET + d) - Q.org; x, y = p @ Q.u, p @ Q.n; m = (x > Q.x0) & (x < Q.x1) & (y > Q.y0) & (y < Q.y1)
                for k in Q.lab[Q.at(x[m], y[m])]:
                    if k: c.setdefault(int(k), [0, 0])[int(abs(v @ Q.u) < .7)] += 1
        return {k: v[1] > v[0] for k, v in c.items()}

    def room_lamps(s, r, Q):
        """closed rooms: a centred grid, one fitting per 7-9 m2, across the facade the room looks through (rooms inside: along their longer side when they are narrow)"""
        Q.done = set(); look = s.views(Q); h = Q.tile / 2; near = lambda v: round(v / h) * h if abs(round(v / h) * h - v) < .09 else v
        sh = np.array(sorted([(a * .12, b * .12) for a in range(-5, 6) for b in range(-6, 7)], key=lambda q: abs(q[0]) * 1.5 + abs(q[1])))
        for c in range(1, len(Q.sizes)):
            A = Q.sizes[c]
            if not 4.5 < A < 46 or s.scrap(r, Q, c): continue
            I = np.argwhere(Q.lab == c); X, Y = Q.xy(I[:, 0], I[:, 1]); x0, x1 = np.percentile(X, (1, 99)); y0, y1 = np.percentile(Y, (1, 99)); w, d = x1 - x0 + .16, y1 - y0 + .16
            if A / (w * d) < .70: continue
            turn = look[c] if c in look else (d < 2.0 and w > d)
            if d < 1.95 and w >= 1.95: turn = True
            if w < 1.95 and d >= 1.95: turn = False
            a, b = (d, w) if turn else (w, d); best = None                       # a = across the fittings, b = along them
            for i in range(1, 7):
                for j in range(1, 7):
                    if a / i < 1.15 or b / j < 1.9: continue
                    q = 1.1 * abs(i * j - A / 8) / max(1.0, A / 8) + .6 * abs(math.log(a / i / 2.6)) + .55 * abs(math.log(b / j / 2.9))
                    if best is None or q < best[0]: best = (q, i, j)
            if not best: continue
            room = Q.across if turn else Q.lamp; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; got = []; _, i, j = best; ni, nj = (j, i) if turn else (i, j); sx, sy = w / ni, d / nj
            ox, oy = near(cx + (.5 - ni / 2) * sx) - (.5 - ni / 2) * sx, near(cy + (.5 - nj / 2) * sy) - (.5 - nj / 2) * sy
            for k in range(ni):
                for m in range(nj):
                    x, y = ox + (k + .5 - ni / 2) * sx, oy + (m + .5 - nj / 2) * sy; U, V = x + sh[:, 0], y + sh[:, 1]; q = Q.at(U, V); ok = Q.lab[q] == c
                    for g in got: ok &= (np.abs(U - g[0]) > (1.75 if turn else .9)) | (np.abs(V - g[1]) > (.9 if turn else 1.75))
                    f = np.flatnonzero(ok & (room[q] > .5)); f = f if len(f) else np.flatnonzero(ok & (room[q] > CLEAR))
                    if len(f): got.append((U[f[0]], V[f[0]]))
            if got: Q.done.add(c)
            for x, y in got: s.put(r, Q, "lamp_linear", x, y, turn)

    def field_lamps(s, r, Q):
        """open space: rows across the facade on every second module, clear of the drawn partitions"""
        mod, tile = Q.mod, Q.tile; pu = mod * 2 if mod < 1.5 else mod if mod > 1.9 else 2.7; pv = max(tile * 3, round(8.0 / pu / tile) * tile); depth = Q.y1 - max(0.0, Q.y0); y00 = max(0.0, Q.y0)
        free = ~np.isin(Q.lab, list(Q.done)); area = float((free & (Q.lab > 0)).sum() * Q.g ** 2)
        if area < 4: return
        rows = max(1, round(depth / pv)); step = max(tile, round(depth / rows / tile) * tile) if rows < 5 else pv; best = None
        sh = np.array(sorted([(a * tile / 2, b * tile / 2) for a in range(-3, 4) for b in range(-4, 5)], key=lambda q: abs(q[0]) * 1.6 + abs(q[1])))
        for par in (.5, 0.0) if mod < 1.5 else (0.0,):                            # between or on the mullion axes, whichever clears the partitions better
            for yo in (.5, .35, .65):
                got, miss = [], 0
                for i in range(math.floor(Q.x0 / pu) - 1, math.ceil(Q.x1 / pu) + 2):
                    for j in range(int(depth / step) + 2):
                        x, y = (i + par) * pu, y00 + (j + yo) * step; k = Q.at(x, y)
                        if not (Q.x0 < x < Q.x1 and Q.y0 < y < Q.y1) or not Q.m[k] or not free[k]: continue
                        X, Y = x + sh[:, 0], y + sh[:, 1]; w = Q.at(X, Y); ok = (Q.lamp[w] > .42) & free[w] & ((Q.lab[k] == 0) | (Q.lab[w] == Q.lab[k]))
                        for g in got[-60:]: ok &= (np.abs(X - g[0]) > .62 * pu) | (np.abs(Y - g[1]) > 1.75)
                        q = np.flatnonzero(ok)
                        if len(q): got.append((X[q[0]], Y[q[0]], abs(sh[q[0]]).sum()))
                        else: miss += 1
                cost = sum(g[2] for g in got) + 1.2 * miss + 1.5 * abs(len(got) - area / 8.0) + (.4 if yo != .5 else 0)
                if best is None or cost < best[0] - 1e-6: best = (cost, got)
        for g in best[1]: s.put(r, Q, "lamp_linear", *s.centred(Q, g[0], g[1]))

    def centred(s, Q, x, y, turn=False):
        """on the axis of a passage narrower than 2.9 m"""
        t = np.arange(.04, 1.7, .04); side = []
        for k in (-1, 1):
            m = 9.0
            for e in (-.6, 0, .6): i = Q.at(x + (e if turn else k * t), y + (k * t if turn else e)); b = np.flatnonzero((Q.m[i] == 0) | (Q.dp[i] < .03)); m = min(m, t[b[0]] if len(b) else 9.0)
            side.append(m)
        if sum(side) > 2.9: return x, y
        d = (side[1] - side[0]) / 2; X, Y = (x, y + d) if turn else (x + d, y); return (X, Y) if (Q.across if turn else Q.lamp)[Q.at(X, Y)] > CLEAR else (x, y)

    def corner_lamps(s, r, Q):
        """rooms without a lamp of their own and far corners: another line, else a panel, else a downlight"""
        for c in range(1, len(Q.sizes)):
            area = Q.sizes[c]
            if area < 1.1 or c in Q.done or s.scrap(r, Q, c): continue
            I = np.argwhere(Q.lab == c); I = I[(I % 4 == 0).all(1)] if len(I) > 400 else I; X, Y = Q.xy(I[:, 0], I[:, 1]); k = (I[:, 0], I[:, 1]); room = np.minimum(Q.dt, Q.dp)[k]; D = np.full(len(I), 9.0)
            mine = [q for q in Q.pts if Q.lab[Q.at(*q)] == c]; have, want = len(mine), max(1, round(area / 9.5))
            for q in mine: D = np.minimum(D, np.hypot(X - q[0], Y - q[1]))
            while have < want:
                if have and D.max() < 2.0: break
                score = np.minimum(D, 3.2) + .35 * np.minimum(1.2, room); far = D > (2.0 if have else -1); big = area > 6
                opt = [("lamp_linear", 0, (Q.lamp[k] > .5) & big), ("lamp_linear", 1, (Q.across[k] > .5) & big), ("lamp_linear", 0, (Q.lamp[k] > CLEAR) & big), ("lamp_linear", 1, (Q.across[k] > CLEAR) & big), ("lamp_panel", 0, room > .42), ("lamp_downlight_office", 0, room > .10)]; o = next((o for o in opt if (o[2] & far).any()), None)
                if o is None or o[1] and have > 5 and want - have < .15 * want: break     # a long row stays regular: nothing is put across it for the sake of the count
                q = int(np.argmax(np.where(o[2] & far, score, -9))); x, y = s.centred(Q, X[q], Y[q], bool(o[1])) if o[0] == "lamp_linear" else (X[q], Y[q]); s.put(r, Q, o[0], x, y, bool(o[1])); D = np.minimum(D, np.hypot(X - x, Y - y)); have += 1

    def niche_lamps(s, r, Q):
        """corners that hang together with a lit space but lie far from its lamps: walking distance on a 12 cm raster"""
        f = 3; h, w = (Q.m.shape[0] // f) * f, (Q.m.shape[1] // f) * f; F = (Q.m & (Q.dp > .07) & (Q.dt > .07)).astype(np.uint8)[:h, :w].reshape(h // f, f, w // f, f).min((1, 3)); g = f * Q.g; cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3)); sq = np.ones((3, 3), np.uint8)
        ii, jj = np.indices(F.shape); X, Y = Q.xy(ii * f + 1, jj * f + 1); k = (ii * f + 1, jj * f + 1); room = np.minimum(Q.dt, Q.dp)[k]; W = Q.org + X[..., None] * Q.u + Y[..., None] * Q.n
        for _ in range(24):
            S = np.zeros_like(F)
            for p, d, l in r.lamps:                                              # lamps of the neighbouring zone count as well
                for t in (-.6, 0, .6): c = p + d * t * (l > 0) - Q.org; i, j = Q.at(c @ Q.u, c @ Q.n); S[min(i // f, S.shape[0] - 1), min(j // f, S.shape[1] - 1)] = 1
            S &= F
            for i in range(round(2.75 / g)): S = cv2.dilate(S, cross if i % 3 else sq) & F
            U = F & (1 - S); n, lab, st, _c = cv2.connectedComponentsWithStats(U, connectivity=4)
            U = np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] * g * g > 1.3 and room[lab == i].max() > .3]) if n > 1 else U * 0
            if not U.any(): break
            D = np.full(F.shape, 9.0)
            for p, d, l in r.lamps: e = W - p; D = np.minimum(D, np.maximum(np.abs(e @ left(d)) * 1.25, np.abs(e @ d)))
            score = cv2.boxFilter(U.astype(np.float32), -1, (17, 17), normalize=False) * g * g + .8 * np.minimum(1.2, room); base = U.astype(bool) & (D > 1.9)
            o = next((o for o in (("lamp_linear", 0, Q.lamp[k] > .5), ("lamp_linear", 1, Q.across[k] > .5), ("lamp_linear", 0, Q.lamp[k] > CLEAR), ("lamp_linear", 1, Q.across[k] > CLEAR), ("lamp_panel", 0, room > .42), ("lamp_downlight_office", 0, room > .15)) if (o[2] & base).any()), None)
            if o is None: break
            q = np.unravel_index(int(np.argmax(np.where(o[2] & base, score, -9))), F.shape); s.put(r, Q, o[0], *(s.centred(Q, X[q], Y[q], bool(o[1])) if o[0] == "lamp_linear" else (X[q], Y[q])), bool(o[1]))

    def lattice(s, c, d, org, u):
        n = left(u); q = mitre(c, -.12)
        if q.is_empty: return np.zeros((0, 2))
        C = np.concatenate([np.array(k.exterior.coords) for k in polys(q)])[:, :2] - org; a, b = C @ u, C @ n; I, J = np.meshgrid(np.arange(math.floor(a.min() / d), math.ceil(a.max() / d) + 1), np.arange(math.floor(b.min() / d), math.ceil(b.max() / d) + 1))
        P = org + np.outer(I.ravel() * d, u) + np.outer(J.ravel() * d, n); return P[shapely.contains_xy(q, P[:, 0], P[:, 1])]

    def ceiling_kit(s, r):
        """air diffusers between the lamps, sprinklers, smoke detectors: on the tile raster of their zone"""
        if not r.lamps: return
        for Q in r.q:
            t = Q.tile; G = s.lattice(mitre(Q.free, -.35), t, Q.org + Q.u * t / 2 + Q.n * t / 2, Q.u); area = sum(p.area for p in polys(Q.free)); tiles = shapely.prepared.prep(MultiPolygon(polys(mitre(MultiPolygon([q for q in s.B.fields if q.intersects(Q.free)]), -.29))))
            if not len(G): continue
            E = G - Q.org; clear = Q.dp[Q.at(E @ Q.u, E @ Q.n)] > .38; whole = clear & np.array([tiles.contains(Point(g)) for g in G]); K = np.full(len(G), 9.0); T = np.min([np.hypot((G - p) @ left(d), np.maximum(np.abs((G - p) @ d) - l, 0)) for p, d, l in r.lamps], 0)
            for id, share, lamp, gap in (("diffuser_ac", 22, .50, 1.2), ("smoke_detector", 45, .28, .55), ("sprinkler", 12, .28, .50)):
                if area < 6 and id == "diffuser_ac": continue
                M = np.full(len(G), 9.0); ok = whole if id == "diffuser_ac" and whole.any() else clear      # diffusers replace a whole tile
                for _ in range(max(1, round(area / share))):
                    c = np.where((T > lamp) & (K > gap) & ok, M + .15 * np.minimum(2.0, np.minimum(T, K)), -1); k = int(np.argmax(c))
                    if c[k] < 0: break
                    p = G[k]; e = np.hypot(*(G - p).T); M = np.minimum(M, e); K = np.minimum(K, e); s.add(id, p, rot=deg(Q.u), z=s.B.board_z(p), office=r.office, part="ceiling")
