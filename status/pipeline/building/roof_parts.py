"""Geometry of the roof garden. Heights are metres above the deck; class G adds the level. Shapes come in as data (roof.py), nothing is placed here."""
import math, random
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import triangulate as _dl, unary_union
from shapely.prepared import prep
from meshkit import Kit, ccw, triangulate
from roof_data import polys, ring

UP = (0, 0, 1)
unit = lambda v: np.asarray(v, float) / max(1e-12, float(np.linalg.norm(v)))
right = lambda d: np.array([d[1], -d[0]])          # of the walking direction = outside of a CCW ring


def mitre(g, d): return g.buffer(d, join_style=2, mitre_limit=5)


def chamfer_ring(r, c):
    """cuts every convex or concave corner of a ring by c (vertical chamfer)"""
    out, n = [], len(r)
    for i in range(n):
        a, b, d = np.array(r[i - 1]), np.array(r[i]), np.array(r[(i + 1) % n]); u, v = b - a, d - b; lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if lu < 3 * c or lv < 3 * c or abs(unit(u) @ unit(v)) > .97: out.append(tuple(b)); continue
        out += [tuple(b - unit(u) * c), tuple(b + unit(v) * c)]
    return out


class G:
    def __init__(s, z0, seed=11):
        s.K, s.z0, s.rnd = Kit(), z0, random.Random(seed)

    def part(s, n, **k): return s.K.part(f"L11/{n}", **k)

    # ------------------------------------------------------------------ helpers
    def tone(s, lo=.88, hi=1.0, warm=.02, ao=1.0):
        t = s.rnd.uniform(lo, hi); w = s.rnd.uniform(-warm, warm); return (min(1, t * (1 + w)), t, min(1, t * (1 - w)), ao)

    def q(s, p, mat, a, b, c, d, uv=None, color=None, pane=None):
        z = s.z0; p.quad(mat, (*a[:2], a[2] + z), (*b[:2], b[2] + z), (*c[:2], c[2] + z), (*d[:2], d[2] + z), uv, pane, color)

    def flat(s, p, mat, g, z, up=True, rot=0.0, org=(0, 0), color=None):
        for q in polys(g):
            if q.area > 1e-7: p.flat(mat, ring(q.exterior.coords), [ring(i.coords) for i in q.interiors], z + s.z0, up, rot, org, color)

    def prism(s, p, g, z0, z1, side, top=None, bottom=None, chamfer=0.0, smooth=0.0):
        """extruded shapely polygon with chamfered top edge (outer ring and holes)"""
        Z = s.z0
        for q in polys(g):
            q = orient(q, 1.0); zt = z1 - chamfer; rs = [ring(q.exterior.coords)] + [ring(i.coords) for i in q.interiors]; inner = q
            for r in rs: p.sides(side, r, z0 + Z, zt + Z, smooth_deg=smooth)
            if chamfer > 0:
                inner = mitre(q, -chamfer); inner = polys(inner); ok = len(inner) == 1 and [len(r) for r in rs] == [len(ring(inner[0].exterior.coords))] + [len(ring(i.coords)) for i in inner[0].interiors]
                if not ok:
                    for r in rs: p.sides(side, r, zt + Z, z1 + Z, smooth_deg=smooth)
                    inner = q
                else:
                    inner = orient(inner[0], 1.0)
                    for r, t in zip(rs, [ring(inner.exterior.coords)] + [ring(i.coords) for i in inner.interiors]):
                        k = int(np.argmin([math.dist(x, r[0]) for x in t])); t = t[k:] + t[:k]
                        for i in range(len(r)):
                            j = (i + 1) % len(r); p.quad(top or side, (*r[i], zt + Z), (*r[j], zt + Z), (*t[j], z1 + Z), (*t[i], z1 + Z))
            if top: s.flat(p, top, inner, z1)
            if bottom: s.flat(p, bottom, q, z0, False)

    def box(s, p, c, size, mat, rot=0.0, bevel=0.0, faces="xXyYzZ", color=None):
        old = p.color
        if color: p.color = color
        p.box((c[0], c[1], c[2] + s.z0), size, mat, rot, bevel, faces); p.color = old

    def beam(s, p, a, b, w, h, mat, up=UP, bevel=0.0, color=None):
        """rectangular bar between two points, w across and h along `up`, faces outwards (Part.beam of meshkit turns them inwards)"""
        a, b = np.array((*a[:2], a[2] + s.z0), float), np.array((*b[:2], b[2] + s.z0), float); L = float(np.linalg.norm(b - a))
        if L < 1e-6: return
        d = (b - a) / L; r = np.cross(up, d); r = np.array([1.0, 0, 0]) if np.linalg.norm(r) < 1e-6 else unit(r); u = np.cross(d, r); e = min(bevel, w * .45, h * .45); x, y = w / 2, h / 2          # r, u, d is right-handed
        R = [(-x, -y), (x, -y), (x, y), (-x, y)] if e <= 0 else [(-x + e, -y), (x - e, -y), (x, -y + e), (x, y - e), (x - e, y), (-x + e, y), (-x, y - e), (-x, -y + e)]; A = [a + r * i + u * j for i, j in R]; B = [q + b - a for q in A]; n = len(R); k = 0.0
        for i in range(n): j = (i + 1) % n; wd = math.dist(R[i], R[j]); p.quad(mat, A[i], A[j], B[j], B[i], [(k, 0), (k + wd, 0), (k + wd, L), (k, L)], None, color); k += wd
        for V, t, nn in ((A, [[0, i + 1, i] for i in range(1, n - 1)], -d), (B, [[0, i, i + 1] for i in range(1, n - 1)], d)): p.tris(mat, V, R, t, np.tile(nn, (n, 1)), color)

    def tube(s, p, path, r, mat, seg=8, caps=True): p.tube([(a[0], a[1], a[2] + s.z0) for a in path], r, mat, seg, caps)

    def cyl(s, p, c, r, z0, z1, mat, seg=20, top=None, bottom=None, r1=None): p.cyl(c, r, z0 + s.z0, z1 + s.z0, mat, seg, top, bottom, r1)

    def limb(s, p, path, radii, mat, seg=8, cap=True, tile=1.0):
        """round bar with changing radius, smooth; the texture goes a whole number of times round it (no seam) and keeps its proportions along it"""
        R = np.asarray(radii, float); k = max(1, round(2 * math.pi * float(R.mean()) / tile)) * tile; f = k / np.maximum(2 * math.pi * R, 1e-4); f = np.minimum(f, 3 * f.min())
        P = np.asarray(path, float) + (0, 0, s.z0); T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; ref = np.array([0, 0, 1.0]) if abs(T[0][2]) < .9 else np.array([1.0, 0, 0]); u = unit(np.cross(T[0], ref)); V, N, UV, L = [], [], [], 0.0
        for i, (q, t, r) in enumerate(zip(P, T, radii)):
            u = unit(u - t * (u @ t)); v = np.cross(t, u); L += np.linalg.norm(q - P[i - 1]) * (f[i] + f[i - 1]) / 2 if i else 0
            for j in range(seg + 1): a = 2 * math.pi * j / seg; o = u * math.cos(a) + v * math.sin(a); V.append(q + o * r); N.append(o); UV.append((k * j / seg, L))
        w = seg + 1; I = [t for i in range(len(P) - 1) for j in range(seg) for t in ([i * w + j, i * w + j + 1, (i + 1) * w + j], [i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j])]
        p.tris(mat, V, UV, I, N)
        if cap: k = (len(P) - 1) * w; p.tris(mat, V[k:k + seg], [(0, 0)] * seg, [[0, j, j + 1] for j in range(1, seg - 1)], np.tile(T[-1], (seg, 1)))

    def lathe(s, p, c, prof, mat, seg=28, mats=None, smooth=True, arc=None):
        """profile [(r, z)] walked upwards on the outside and down on the inside, turned around c; mats = material per profile piece"""
        a0, a1 = arc or (0, 360); full = abs(a1 - a0 - 360) < 1e-6; A = np.radians(np.linspace(a0, a1, seg + 1)); pr = np.asarray(prof, float); ln = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pr, axis=0), axis=1))]
        for i in range(len(pr) - 1):
            (r0, z0), (r1, z1) = pr[i], pr[i + 1]; d = unit((r1 - r0, z1 - z0)); n = (d[1], -d[0]); m = mats[i] if mats else mat
            if m is None: continue
            V = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a), z + s.z0) for a in A for r, z in ((r0, z0), (r1, z1))]; N = [(n[0] * math.cos(a), n[0] * math.sin(a), n[1]) for a in A for _ in (0, 1)]
            flat = abs(z1 - z0) < abs(r1 - r0); R = (r0 + r1) / 2; UV = [(r * math.cos(a), r * math.sin(a)) for a in A for r in (r0, r1)] if flat else [(a * R, ln[i + k]) for a in A for k in (0, 1)]; I = [t for j in range(seg) for t in ([2 * j, 2 * j + 2, 2 * j + 3], [2 * j, 2 * j + 3, 2 * j + 1])]
            I = [t for t in I if np.linalg.norm(np.cross(np.subtract(V[t[1]], V[t[0]]), np.subtract(V[t[2]], V[t[0]]))) > 1e-9]; p.tris(m, V, UV, I, N)
        if not full:
            for a, flip in ((A[0], False), (A[-1], True)):
                pts = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a), z + s.z0) for r, z in pr]; v, t = triangulate([tuple(x) for x in pr]); idx = [[int(np.argmin(np.linalg.norm(pr - v[k], axis=1))) for k in tr] for tr in t]; nn = np.array([math.sin(a), -math.cos(a), 0]) * (-1 if flip else 1)
                P = np.array(pts); I = [tr if np.cross(P[tr[1]] - P[tr[0]], P[tr[2]] - P[tr[0]]) @ nn > 0 else tr[::-1] for tr in idx]; p.tris(mats[0] if mats and mats[0] else mat, P, pr, I, np.tile(nn, (len(P), 1)))

    # ------------------------------------------------------------------ walls: stack of plan shapes
    def stack(s, p, layers, side, up, down, chamfer=.006):
        """layers [(z0, z1, shape)] bottom to top. side(mid, n, z0, z1) -> (material, colour) or None; up / down(shape, z) -> [(shape, material)]"""
        L = [(a, b, MultiPolygon([orient(q, 1.0) for q in polys(g)])) for a, b, g in layers]
        for a, b, g in L:
            for q in polys(g):
                for r in [ring(q.exterior.coords)] + [ring(i.coords) for i in q.interiors]:
                    r = chamfer_ring(r, chamfer) if chamfer else r
                    for i in range(len(r)):
                        P, Q = np.array(r[i]), np.array(r[(i + 1) % len(r)]); l = np.linalg.norm(Q - P)
                        if l < 1e-5: continue
                        d = (Q - P) / l; n = right(d); m = side((P + Q) / 2, n, a, b, l)
                        if m is None: continue
                        u0 = float(P @ d); s.q(p, m[0], (*P, a), (*Q, a), (*Q, b), (*P, b), [(u0, a), (u0 + l, a), (u0 + l, b), (u0, b)], m[1])
        for k in range(len(L)):
            g, z = L[k][2], L[k][1]; above = L[k + 1][2] if k + 1 < len(L) else Polygon()
            for shape, mat, *o in up(g.difference(above), z): s.flat(o[0] if o else p, mat, shape.buffer(0), z)
            if k + 1 < len(L):
                for shape, mat, *o in down(above.difference(g), z): s.flat(o[0] if o else p, mat, shape.buffer(0), z, False)

    # ------------------------------------------------------------------ cladding on a wall face
    def battens(s, p, F, s0, s1, spec, cuts):
        w, d, c = spec["w"], spec["d"], spec["chamfer"]; z0, z1 = spec["z"]; n = max(1, round((s1 - s0) / spec["pitch"])); pt = (s1 - s0) / n; k = 0
        for i in range(n):
            m = s0 + (i + .5) * pt; spans = [(z0, z1)]
            for a, b, lo, hi in cuts:
                if m + w / 2 > a - .004 and m - w / 2 < b + .004: spans = [t for x, y in spans for t in ((x, min(y, lo)), (max(x, hi), y)) if t[1] - t[0] > .03]
            col = s.tone(.70, 1.0, .05); u0 = s.rnd.uniform(0, 1.1); v0 = s.rnd.uniform(0, 1.1)
            for a, b in spans:
                L, R = F.lr(m - w / 2, m + w / 2); P = lambda t, o, z: F.p(t, o, z); si = 1 if R > L else -1
                pts = [(L, 0.0), (L, d - c), (L + si * c, d), (R - si * c, d), (R, d - c), (R, 0.0)]; u = u0
                for (t0, o0), (t1, o1) in zip(pts[:-1], pts[1:]):
                    l = math.hypot(t1 - t0, o1 - o0); ao = .55 if (o0 == 0 or o1 == 0) else 1.0
                    s.q(p, spec["mat"], P(t0, o0, a), P(t1, o1, a), P(t1, o1, b), P(t0, o0, b), [(u, v0 + a), (u + l, v0 + a), (u + l, v0 + b), (u, v0 + b)], (*col[:3], ao)); u += l
                for z, up in ((b, True), (a, False)):
                    r = [P(L, 0, z), P(R, 0, z), P(R, d, z), P(L, d, z)]; r = r[::-1] if up else r; s.q(p, spec["mat"], *r, [(u0, 0), (u0 + w, 0), (u0 + w, d), (u0, d)], (*[x * .8 for x in col[:3]], 1)); k += 1
        return n

    def boards(s, p, F, s0, s1, spec, cuts, posts):
        h, g, d = spec["h"], spec["gap"], spec["d"]; z0, z1 = spec["z"]; n = max(1, round((z1 - z0) / (h + g))); ph = (z1 - z0) / n; edges = [s0, *[q for q in posts if s0 + .1 < q < s1 - .1], s1]
        for fa, fb in zip(edges[:-1], edges[1:]):
            fa += .03 if fa != s0 else 0; fb -= .03 if fb != s1 else 0
            for i in range(n):
                a, b = z0 + i * ph + g / 2, z0 + (i + 1) * ph - g / 2; spans = [(fa, fb)]
                for x0, x1, lo, hi in cuts:
                    if b > lo + .004 and a < hi - .004: spans = [t for x, y in spans for t in ((x, min(y, x0)), (max(x, x1), y)) if t[1] - t[0] > .05]
                for x, y in spans:
                    st = [x]; first = s.rnd.uniform(.35, 1) * spec["len"]
                    while st[-1] + (first if len(st) == 1 else spec["len"]) < y - .5: st.append(st[-1] + (first if len(st) == 1 else spec["len"]))
                    st.append(y)
                    for t0, t1 in zip(st[:-1], st[1:]):
                        col = s.tone(.44, .64, .08) if s.rnd.random() < .28 else s.tone(.74, 1.0, .06); m = (t0 + t1) / 2; c = F.p(m, d / 2, a); u0, v0 = s.rnd.uniform(0, 1), s.rnd.uniform(0, 1); L, R = F.lr(t0 + .0015, t1 - .0015); e = .003; w = abs(R - L); H = b - a
                        fr = [F.p(L, d, a + e), F.p(R, d, a + e), F.p(R, d, b - e), F.p(L, d, b - e)]; s.q(p, spec["mat"], *fr, [(u0, v0), (u0, v0 + w), (u0 + H, v0 + w), (u0 + H, v0)], col)
                        s.q(p, spec["mat"], F.p(L, d, b - e), F.p(R, d, b - e), F.p(R, 0, b), F.p(L, 0, b), [(u0 + H, v0), (u0 + H, v0 + w), (u0 + H + d, v0 + w), (u0 + H + d, v0)], col)
                        s.q(p, spec["mat"], F.p(L, 0, a), F.p(R, 0, a), F.p(R, d, a + e), F.p(L, d, a + e), [(u0, v0), (u0, v0 + w), (u0 + d, v0 + w), (u0 + d, v0)], (*[q * .6 for q in col[:3]], 1))
                        for t, sg in ((L, 0), (R, 1)):
                            r = [F.p(t, 0, a), F.p(t, d, a), F.p(t, d, b), F.p(t, 0, b)]; s.q(p, spec["mat"], *(r if sg == 0 else r[::-1]), [(0, 0), (d, 0), (d, H), (0, H)], col)

    # ------------------------------------------------------------------ slabs of the deck
    def deck(s, p, region, zone, tex, mat, z=0.0):
        """each slab of the bond shows one of the eight slabs of the texture; region = shapely shape to be covered"""
        W, H = zone["size"]; TW, TH = tex["slab"]; ox, oy = zone["origin"]; x0, x1 = zone["x"]; region = region.intersection(box(x0, -50, x1, 90))
        if region.is_empty: return 0
        bx0, by0, bx1, by1 = region.bounds; pr = prep(region); Z = z + s.z0; n = 0; e = .012; n_up = (0, 0, 1.0); J0, J1 = math.floor((by0 - oy) / H), math.ceil((by1 - oy) / H)
        for j in range(J0, J1 + 1):
            y0 = oy + j * H; sh = (j * zone["bond"] % 1) * W; I0, I1 = math.floor((bx0 - ox - sh) / W), math.ceil((bx1 - ox - sh) / W)
            for i in range(I0, I1 + 1):
                a = ox + sh + i * W; c = box(a, y0, a + W, y0 + H)
                if not pr.intersects(c): continue
                r = s.rnd.randrange(4); u0 = (0 if r % 2 == 0 else TW / 2) + TW * s.rnd.randrange(2); v0 = TH * r; t = 1 - .22 * s.rnd.random() ** 1.3; w = s.rnd.uniform(-.02, .02); col = (min(1, t * (1 + w)), t, min(1, t * (1 - w)), 1.0); flip = s.rnd.random() < .5; n += 1
                top = H < TH - 1e-6         # narrower than the texture slab: the last strip shows the upper edge of the slab, so both long joints are drawn
                U = (lambda x: u0 + (a + W - x) if flip else u0 + x - a); V = lambda y: v0 + (y - y0) if not top or y < y0 + H - e + 1e-9 else v0 + TH - (y0 + H - y)
                parts = [(y0, y0 + H)] if not top else [(y0, y0 + H - e), (y0 + H - e, y0 + H)]; full = pr.contains(c)
                for ya, yb in parts:
                    vv = lambda y: (v0 + (y - y0)) if yb < y0 + H - 1e-9 or not top else (v0 + TH - (y0 + H - y))
                    if full:
                        xs = sorted({a, a + W, *[a + W * f for f in ((.5,) if zone["bond"] == .5 else (1 / 3, 2 / 3))]}) if (ya == y0 or yb == y0 + H) else [a, a + W]; k = len(xs)
                        P = [(x, y, Z) for y in (ya, yb) for x in xs]; I = [t2 for q in range(k - 1) for t2 in ([q, q + 1, k + q + 1], [q, k + q + 1, k + q])]; p.tris(mat, P, [(U(x), vv(y)) for x, y, _ in P], I, np.tile(n_up, (len(P), 1)), col)
                    else:
                        for q in polys(region.intersection(box(a, ya, a + W, yb))):
                            if q.area < 2e-5: continue
                            v, t3 = triangulate(ring(q.exterior.coords), [ring(h.coords) for h in q.interiors]); t3 = [k for k in t3 if abs(np.linalg.det(np.array([v[k[1]] - v[k[0]], v[k[2]] - v[k[0]]]))) > 1e-8]; p.tris(mat, np.c_[v, np.full(len(v), Z)], [(U(x), vv(y)) for x, y in v], t3, np.tile(n_up, (len(v), 1)), col)
        return n

    # ------------------------------------------------------------------ planters
    def planter(s, trim, led, shape, h, mat, light=True, t=.05, soil="mulch", drop=.05, cham=.008):
        """box planter over a plan shape: dark recessed plinth with a light line, body with chamfered rim, soil"""
        gap = .045; rec = mitre(shape, -.035); inn = mitre(shape, -t); s.prism(trim, rec, 0, gap + .01, "panel_dark")
        if light:
            for q in polys(mitre(shape, -.0325)): led.sides("led_warm", ring(orient(q, 1.0).exterior.coords), .012 + s.z0, .012 + light + s.z0)
        s.flat(trim, "panel_dark", shape.difference(mitre(shape, -.036)), gap, False); body = shape.difference(inn)
        s.prism(trim, body, gap, h, mat, mat, None, cham); s.flat(trim, soil, inn, h - drop)

    def pot(s, trim, c, r, h, mat, seg=28):
        rb = r * .74; s.lathe(trim, c, [(rb - .02, 0), (rb, .012), (r, h - .02), (r - .012, h), (r - .045, h), (r - .055, h - .015), (r - .06, h - .1)], mat, seg)
        s.cyl(trim, c, r - .058, h - .09, h - .06, "mulch", seg, top="mulch"); return h - .06

    # ------------------------------------------------------------------ catenary
    @staticmethod
    def catenary(a, b, sag, step):
        a, b = np.asarray(a, float), np.asarray(b, float); L = float(np.linalg.norm(b - a)); f = min(1.0, L / 6.5) * sag; N = 200; t = np.linspace(0, 1, N); P = a + (b - a) * t[:, None]; P[:, 2] -= 4 * f * t * (1 - t)
        l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; n = max(2, round(l[-1] / step)); k = np.linspace(0, l[-1], n + 1); return np.stack([np.interp(k, l, P[:, i]) for i in range(3)], 1)

    def bulb(s, trim, led, q, r):
        """socket and globe hanging from the cable point q"""
        x, y, z = q; s.cyl(trim, (x, y), .014, z - .05, z - .002, "metal_black", 6, top="metal_black"); prof = [(1e-4, z - .05 - 2 * r), (r * .62, z - .05 - 1.785 * r), (r * .97, z - .05 - 1.24 * r), (r * .94, z - .05 - .66 * r), (r * .56, z - .05 - .17 * r), (.013, z - .049)]; seg = 12; V, N, I = [], [], []; c = np.array([x, y, z - .05 - r])
        for a in range(seg): 
            for rr, zz in prof: v = np.array([x + rr * math.cos(2 * math.pi * a / seg), y + rr * math.sin(2 * math.pi * a / seg), zz]); V.append(v + (0, 0, s.z0)); N.append(unit(v - c))
        m = len(prof)
        for a in range(seg):
            b = (a + 1) % seg
            for k in range(m - 1):
                if k: I.append([a * m + k, b * m + k, b * m + k + 1])
                else: I.append([a * m, b * m + 1, a * m + 1]); continue
                I.append([a * m + k, b * m + k + 1, a * m + k + 1])
        led.tris("bulb_festoon", V, [(0, 0)] * len(V), I, N)


class Face:
    """vertical wall plane; s = world coordinate along the wall axis, o = distance in front of it"""
    def __init__(f, name, geom):
        x0, y0, x1, y1 = geom.bounds; f.name = name
        f.axis, f.at, f.n, f.lo, f.hi = {"front": (0, y0, (0, -1), x0, x1), "rear": (0, y1, (0, 1), x0, x1), "nw": (1, x0, (-1, 0), y0, y1), "se": (1, x1, (1, 0), y0, y1)}[name]
        t = (-f.n[1], f.n[0]); f.sign = 1 if t[f.axis] > 0 else -1          # +1: s grows to the right seen from outside

    def p(f, s, o, z): return (s, f.at + f.n[1] * o, z) if f.axis == 0 else (f.at + f.n[0] * o, s, z)
    def lr(f, a, b): a, b = min(a, b), max(a, b); return (a, b) if f.sign > 0 else (b, a)
    @property
    def rot(f): return {"front": 180, "rear": 0, "nw": 90, "se": 270}[f.name]          # rot of an object whose front (+y) looks away from the wall
