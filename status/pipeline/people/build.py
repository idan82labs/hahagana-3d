"""Builds the figures: body -> pose -> cloth -> details -> three levels of detail -> assets/people/<id>.glb

    python3 build.py ID …            into $PEOPLE_TMP/fig/<id>.pkl and assets/people/<id>.glb (about 10 s of computing each)
    python3 build.py all
"""
import pickle, sys, time
import numpy as np
from kit import *
from body import Body, Pose, bound, hidden, rot
from wear import Tailor, Garment, loops, border, smooth, clip
import atlas, extras as E, figures as F, parts as X
from parts import Lay, SKIN, HAIRM, ACC

OUT = TMP / "fig"; GLB = ROOT / "assets/people"; BUDGET = (9000, 1700, 250); T0 = time.time()
MATS = __import__("json").loads((ROOT / "data/materials.d/people.json").read_text()) if (ROOT / "data/materials.d/people.json").exists() else {}
hexlin = lambda h: [float(atlas.S2L(np.float32(int(h[i:i + 2], 16) / 255))) for i in (1, 3, 5)]


def note(*a): print(f"[{time.time() - T0:5.1f}s cpu {time.process_time():5.1f}]", *a, flush=True)


def solid(lo, hi):
    q = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float); return q, np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (1, 5, 7), (1, 7, 3), (0, 2, 6), (0, 6, 4)])


def dress(fig):
    """body, pose, draped garments"""
    c = F.CHARS[fig["char"]]; b = Body(**c["body"], face={**c["face"], **fig.get("mood", F.CALM), **fig.get("face", {})}); w = fig["wear"]; t = Tailor(b); sk = w["shoes"][0]; sp, sf, _, _, sw = bound(b, PACK / "clothes" / atlas.SHOES[sk][0]); sole = max(0.0, -float(sp[:, 2].min())); P = Pose(b, fig["P"], sole=sole); K = 34; only = lambda d, *no: {k: v for k, v in d.items() if k not in ("mat", "scale", *no)}
    fr = [P.frames(K), P.frames(K, sp, sw)]; tr = [b.f, sf + b.nb]; o = b.nb + len(sp); arm = b.W[:b.nb, [i for i, n in enumerate(b.names) if n.startswith(("upperarm", "lowerarm", "wrist", "metacarpal", "finger"))]].sum(1); low_ = [b.f[(arm[b.f] < .3).all(1)], tr[1]]
    if fig.get("seat"): # the chair comes from below when the thighs are on their way
        lo, hi = fig.get("chair", ((-.21, -.24), (.21, .19))); q, f = solid((*lo, fig["seat"] - .05), (*hi, fig["seat"] - .008)); up_ = np.array([min(0, -(1 - min(1, max(0, (i / (K - 1) - .55) / .40))) * .5) for i in range(K)]); fr.append((q[None] + np.stack([0 * up_, 0 * up_, up_], 1)[:, None]).astype(F32)); tr.append(f + o); low_.append(f + o)
    B = np.concatenate(fr, 1); BT = np.concatenate(tr); BL = np.concatenate(low_); G = {}; pants = w.get("bottom") or w.get("skirt"); wb = (pants or {}).get("waist", .095); z = b.p[:b.nb, 2]
    if "bottom" in w:
        d = w["bottom"]; g = t.bottom(**only(d, "plain")); g.mat = d["mat"]; g.drape(B, BL, .0040, (g.band < .034).astype(float), scale=d.get("scale", 1.0), settle=48); G["bottom"] = g; note("bottom", len(g.p))
        for k, h in fig["P"]["hands"].items(): # a hand in the pocket fills it
            if h.get("hold") == "pocket": i = b.W[:b.nb, [j for j, n in enumerate(b.names) if n.endswith("." + k) and n.startswith(("wrist", "metacarpal", "finger"))]].sum(1) > .5; q = b.f[i[b.f].all(1)]; q = q[(B[-1][q][:, :, 2] < g.x[:, 2].max() - .045).all(1)]; g.x = X.push(Bvh(B[-1], q), g.x, .0035, .06); g.x = smooth(g.x, g.f, 1, .4)
        if fig.get("seat"): seated(g, t, P, fig["seat"], hi[1], Bvh(B[-1], tr[0]), Bvh(B[-1], tr[1]))
    if "skirt" in w: d = w["skirt"]; g = t.skirt(**only(d)); g.mat = d["mat"]; g.drape(B, BL, .0040, (g.band < .034).astype(float), settle=60); G["skirt"] = g; note("skirt", len(g.p))
    n0 = o if fig.get("seat") else B.shape[1]; Bs = B[:, :n0]; fore = b.W[:b.nb, [i for i, n in enumerate(b.names) if n.startswith(("lowerarm", "wrist", "metacarpal", "finger"))]].sum(1); Ts = np.concatenate([b.f[(fore[b.f] < .5).all(1)] if fig.get("free") else b.f, tr[1]]) # free: forearms and hands do not touch the cloth
    def upper(d, extra, name, **kw):
        tuck = d.get("tuck"); e = only(d, "tuck", "kind", "ribbed", "placket", "lapel", "pocket", "button", "cuff", "rib"); e["neck"] = d["kind"]; e = {**e, **({"hem": wb - .022} if tuck else {})}; g = t.top(**e); g.mat = d["mat"]; th = np.full(B.shape[1], .0042 + extra, F32)
        if pants: th[:b.nb] += (.0095 if tuck else .0065) * smoothstep(t.hip[2] + wb + .012, t.hip[2] + wb - .004, z) # trousers and belt below the shirt
        pin = (g.nl > -.016) | (g.hem < .013) if tuck else g.nl > -.016; g.drape(Bs, Ts, th[:n0], pin.astype(float), scale=d.get("scale", 1.0), settle=48, **kw); G[name] = g; note(name, len(g.p))
        if fig.get("free"): q = b.f[(fore[b.f] >= .5).all(1)]; g.x = smooth(X.push(Bvh(B[-1], q), g.x, .004, .035), g.f, 1, .4) # the hands lie on it at the end
        if fig.get("seat"): q = np.maximum(0, fig["seat"] + .006 + extra - g.x[:, 2]); g.x[:, 2] += q; m = B[-1, :b.nb][b.W[:b.nb, b.idx["spine05"]] > .3].mean(0); e = unit((g.x - m) * [1, 1, 0]); g.x += e * np.minimum(q, .03)[:, None] # the tail of a shirt lies on the seat
    if "top" in w: upper(w["top"], 0, "top")
    if "layer" in w: upper({"kind": "layer", **w["layer"]}, .0095, "layer", bend=1.5e-6, mass=1.5)
    if "apron" in w: g = E.apron(t); g.mat = w["apron"].get("mat", "people_apron"); g.drape(Bs, Ts, .016, ((g.top_ - g.p[:, 2] < .028) | (np.abs(g.p[:, 2] - g.wb) < .010)).astype(float), settle=50); G["apron"] = g; note("apron", len(g.p))
    for q, g in G.items(): settle(g)
    return b, t, P, G, B[-1], BT, sole


def seated(g, t, P, seat, edge, body, shoe):
    """trousers of somebody who sits: no cloth caught below the seat, legs that reach down to the shoes, clean hems"""
    x, z = g.x, g.p[:, 2]; up_ = z > t.kn[2] + .03; lim = seat - np.where(x[:, 1] < edge + .02, .003, .012); low = up_ & (x[:, 2] < lim); x[low, 2] = lim[low]
    near = smooth(x, g.f, 3, .5); k = np.zeros(len(x), bool); k[g.f[low[g.f].any(1)].ravel()] = True; k &= up_; x[k] = near[k]; x[up_, 2] = np.maximum(x[up_, 2], lim[up_])
    k = np.abs(z - t.kn[2]) < .10; near = smooth(x, g.f, 4, .5, taubin=False); w = (1 - np.abs(z[k] - t.kn[2]) / .10)[:, None]; x[k] += (near[k] - x[k]) * np.minimum(1, 2 * w); x[k] = X.push(body, x[k], .0035, .05) # no sharp ears beside the knee
    for q, s in ((1, "R"), (2, "L")):
        a, e = P.bone("lowerleg01." + s)[1], P.bone("foot." + s)[1]; l = float(np.linalg.norm(e - a)); ax = (e - a) / l; m = (g.part == q) & (z < t.kn[2] - .01); u = (x - a) @ ax; h = m & (g.hem < .013); d = l + .004 - float(np.median(u[h]))
        if d > .012: x[m] += ax * (d * np.clip(u[m] / (l + .004 - d), 0, 1))[:, None] # pulled down: the cloth had slid up into the back of the knee
        # the hem goes on straight from the leg above it, all around
        hb = .22 if d > .03 else .095; c0 = t.an * [1 if s == "R" else -1, 1, 1]; w = g.p - c0; an = np.arctan2(w[:, 1], w[:, 0]); r = np.flatnonzero(m & (g.hem > hb - .010) & (g.hem < hb + .030)); j = np.flatnonzero(m & (g.hem < hb)); K = np.exp(-(np.angle(np.exp(1j * (an[j][:, None] - an[r][None]))) / .30) ** 2); K /= K.sum(1, keepdims=True); to = K @ (x[r] - ax * ((x[r] - a) @ ax)[:, None]) + ax * ((K @ ((x[r] - a) @ ax + g.hem[r])) - g.hem[j])[:, None]; b = smoothstep(hb, hb - .025, g.hem[j])[:, None]; x[j] = x[j] * (1 - b) + to * b
        x[m] = X.push(body, x[m], .0035, .05); y = X.push(shoe, x[j], .003, .03); y[:, 2] = np.maximum(y[:, 2], x[j, 2]); x[j] = np.where((np.linalg.norm(y - x[j], axis=1) < .018)[:, None], y, x[j]) # over the shoe, never through its sole
    x[:, 2] = np.maximum(x[:, 2], .012); g.x = x


def settle(g):
    """takes the grid noise out of the cloth, more along the hems"""
    from wear import adjacency
    A = adjacency(len(g.x), g.f); d = np.maximum(np.asarray(A.sum(1)).ravel(), 1)[:, None]; e = getattr(g, "hem", None); k = np.full(len(g.x), .35) if e is None else .35 + .45 * smoothstep(.055, .0, e); E = border(g.f); on = np.zeros(len(g.x), bool); on[E.ravel()] = True; from scipy.sparse import coo_matrix
    R = coo_matrix((np.ones(len(E) * 2), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=A.shape).tocsr(); rd = np.maximum(np.asarray(R.sum(1)).ravel(), 1)[:, None]
    for i in range(4):
        m = A @ g.x / d - g.x; m[on] = (R @ g.x / rd - g.x)[on]; s = 1 if i % 2 == 0 else -.92; g.x = g.x + m * (k * s)[:, None]


def outside(g, inner_, gap=.0025, reach=.03, only=None):
    """no point of the inner garment comes through the outer one g; gap: one number or one per point (0 = leave it)"""
    B = Bvh(inner_.x, inner_.f); s = B.signed(g.x, reach); t, b_, d = B.closest(g.x, reach); gap = np.broadcast_to(np.asarray(gap, float), (len(g.x),)); m = (t >= 0) & (s < gap) & (gap > 0) & inner(inner_, t, b_, .009); m = m if only is None else m & only; n = normals(np.asarray(inner_.x, F32), inner_.f); g.x[m] += B.at(t[m], b_[m], n) * (gap - s)[m][:, None]


def inner(g, t, u, margin):
    """hits (triangle, barycentric) on a garment that lie further than `margin` from its open edges"""
    from scipy.spatial import cKDTree
    E_ = border(g.f); a, b = g.x[E_[:, 0]], g.x[E_[:, 1]]; q = Bvh(g.x, g.f).at(np.maximum(t, 0), u, np.asarray(g.x)); return (t >= 0) & (cKDTree(np.concatenate([a, (a + b) / 2])).query(q)[0] > margin)


def under(q, over, reach=.035, margin=.016, lift=None):
    """points hidden by a garment that is worn over them: close to its inner area, on whichever side the cloth ended up. lift: only up to this height above it"""
    h = np.zeros(len(q), bool)
    for g in over:
        B = Bvh(g.x, g.f); t, u, d = B.closest(q, reach); m = inner(g, t, u, margin); h |= m if lift is None else m & (B.signed(q, reach) < lift)
    return h


def trunk(g):
    """a garment without its sleeves or legs"""
    from types import SimpleNamespace
    return SimpleNamespace(x=g.x, f=g.f[(np.asarray(g.part)[g.f] == 0).all(1)])


def covered(p, n, garments, depth=.09, margin=.030):
    """points with cloth in front of them (seen from its inner side), further than `margin` from the next open edge"""
    from scipy.spatial import cKDTree
    c = np.zeros(len(p), bool); far = np.full(len(p), 9.0)
    for g in garments:
        B = Bvh(g.x, g.f); N_ = normals(g.x, g.f); t, u, _ = B.rays(p - n * .004, n, depth); hit = (t >= 0) & ((B.at(np.maximum(t, 0), u, N_) * n).sum(1) > 0); e = np.unique(border(g.f)); d = cKDTree(g.x[e]).query(p)[0]; c |= hit; far = np.where(hit, np.minimum(d, far), far)
    return c & (far > margin)


def assemble(fig, b, t, P, G, B, sole):
    c = F.CHARS[fig["char"]]; w = fig["wear"]; M = []; p = P.points()[:b.nb]; n = normals(p, b.f); tuck = w.get("top", {}).get("tuck")
    for q in ("bottom", "skirt"):
        if "top" in G and q in G: outside(G["top"], G[q], np.interp(G["top"].hem, [.012, .034], [0, .0095 if "belt" in w else .004]) if tuck else .0035)
        if "layer" in G and q in G: outside(G["layer"], G[q], .005, reach=.045)
    if "layer" in G: outside(G["layer"], G["top"], .004, reach=.045)
    coll = None
    if w.get("top", {}).get("kind") == "shirt": coll = X.collar(t, Lay(G["top"]), P, w["top"]["mat"], open_=w["top"].get("open_", 0), **({"stand": .032, "leaf": .034, "point": .052} if "layer" in G else {}))
    if "layer" in G and coll is not None: outside(G["layer"], __import__("types").SimpleNamespace(x=coll.p, f=coll.f), .004, reach=.03)
    if "apron" in G:
        for q in ("top", "bottom", "skirt"):
            if q in G: outside(G["apron"], G[q], .005, reach=.05)
    if "scarf" in w: d = w["scarf"]; G["scarf"] = E.scarf(t, P, [G[q] for q in ("top", "layer") if q in G], d.get("style", "hijab"), d.get("mat", "people_dress"))
    g = list(G.values()); cov = covered(p, n, g) | under(p, g, .03, .030, .0035); hn = b.W[:b.nb, [i for i, q in enumerate(b.names) if q.startswith(("metacarpal", "finger"))]].sum(1) > .4; cov &= ~hn; ft = sum(b.W[:b.nb, i] for i, q in enumerate(b.names) if q.startswith(("foot", "toe"))) > .5; hide = cov | (ft if w["shoes"][0] != "flats" else hidden(b, PACK / "clothes" / atlas.SHOES["flats"][0]))
    for k, h in fig["P"]["hands"].items():
        if h.get("hold") == "pocket": i = b.W[:b.nb, [j for j, q in enumerate(b.names) if q.endswith("." + k) and q.startswith(("wrist", "metacarpal", "finger", "lowerarm02"))]].sum(1) > .5; hide |= i & (Bvh(G["bottom"].x, G["bottom"].f).signed(p, .08) < -.001)
    if "bottom" in G and "top" in G: # what the clothes hide is not there at all
        z = b.p[:b.nb, 2]; ar = b.W[:b.nb, [i for i, q in enumerate(b.names) if q.startswith(("clavicle", "shoulder", "upperarm", "lowerarm", "wrist", "metacarpal", "finger"))]].sum(1) > .25; open_ = min(float(G["top"].p[l, 2].min()) for l in loops(G["top"].f) if G["top"].nl[l].mean() > -.004); hide |= ~ar & (z < open_ - .045) & (z > (.20 if w["shoes"][0] == "flats" else 0))
    body = X.skin(b, P, c.get("face_id", fig["char"]), ~hide[b.f].all(1), c["tint"]); note("skin", body.tris)
    # head and hands get their own share of triangles
    cc = X.charts(b)[~hide[b.f].all(1) & (X.charts(b) >= 0)]; part = np.array([0, 1, 2, 2])[cc]; n_ = np.zeros((len(body.p), 3), bool); n_[body.f.reshape(-1), np.repeat(part, 3)] = True; body.lock = (n_.sum(1) > 1).astype(np.uint8); M += [("head", body.faces(cc == 0)), ("limbs", body.faces((cc == 2) | (cc == 3))), ("hands", body.faces(cc == 1))]; M.append(("eyes", merge([X.eyes(b, P, c["eye"]), X.mouth(b, P)]))); hs, hc = c["hair"]
    if hs and "scarf" not in w and not fig.get("helmet"): M.append(("hair", X.hair(b, P, hs, hc, target=1000))); hd = next(m for q, m in M if q == "head"); R, o_ = P.bone("head"); r0 = (hd.p - o_) @ R + b.head["head"]; ey = b.head["eye.L"]; hd.part = ((r0[:, 2] > ey[2] + .040) | (r0[:, 1] < ey[1] - .115)).astype(int); scalp(hd, M[-1][1], .004); roots(hd, M[-1][1])
    if c.get("kippa") is not None and not fig.get("helmet"): cap = E.kippa(b, P, [m for q, m in M if q in ("head", "hair")], c["kippa"]); M.append(("cap", cap)); E.press(next(m for q, m in M if q == "hair"), cap, cap.dome)
    if fig.get("helmet"): M.append(("helmet", E.helmet(b, P, fig["helmet"])))
    if c.get("glasses"): M.append(("small", E.glasses(b, P, c["glasses"])))
    sh = X.shoes(b, P, *w["shoes"]); legs = [G[q] for q in ("bottom", "skirt") if q in G]
    if legs: hid = under(sh.p, legs, .035, .014, .008); sh = sh.faces(~hid[sh.f].all(1)) # socks and tops of the shoes in the trouser legs
    M.append(("shoes", sh)); loose = "top" in G and not tuck
    for q in G: # what lies hidden below a jacket, an apron or the tail of a shirt is left out
        m = G[q].mesh(G[q].mat); low = q in ("bottom", "skirt"); over = [trunk(G[k]) if low else G[k] for k in ("layer", "apron", "scarf") if k in G] if low or q == "top" else []
        if over: hid = under(G[q].x, over); m = m.faces(~hid[m.f].all(1))
        if low and loose:
            hid = under(m.p, [trunk(G["top"])], .040, .030)
            if fig.get("seat"): q_ = trunk(G["top"]); hid &= covered(m.p, normals(m.p, m.f), [q_], .05, .030) | (np.abs(Bvh(q_.x, q_.f).signed(m.p, .04)) < .015) # in the lap the hem is close to cloth that it does not cover
            m = m.faces(~hid[m.f].all(1))
        M.append((q, m))
    L = {q: Lay(G[q]) for q in G}; nk = t.neck
    if coll is not None:
        d, m = w["top"], w["top"]["mat"]; M.append(("detail", coll)); z0 = nk[2] - .052 * b.k - d.get("open_", 0) - .004; z1 = t.hip[2] + (w.get("bottom") or w.get("skirt") or {}).get("waist", .095) + .006 if tuck else G["top"].p[:, 2].min() + .004; z1 = max(z1, z0 - d["placket"]) if "placket" in d else z1; z1 = max(z1, G["layer"].zb + .020) if "layer" in G and w["layer"]["front"][1] < 0 else z1; z = np.linspace(z0, z1, 26 if "placket" not in d else 8); M.append(("detail", L["top"].strip(np.stack([0 * z + .004, 0 * z + nk[1], z], 1), .032, .0016, m))); zb = np.arange(z0 - .03, z1 + .008, -.088 if "placket" not in d else -.045); M.append(("small", X.buttons(L["top"], np.stack([0 * zb + .004, 0 * zb + nk[1], zb], 1), .0055, ACC, atlas.spot("gloss"), d.get("button", (.85, .84, .80)))))
    if "top" in w:
        d, g = w["top"], G["top"]; shirt = d["kind"] == "shirt" and d.get("length", 1) > .9
        for L_ in loops(g.f):
            if g.nl[L_].mean() > -.004: 
                M.append(("detail", X.yoke(g, L_, coll) if d["kind"] == "shirt" else X.rib(g, L_, d.get("rib", {"crew": .019, "v": .016, "boat": .012}[d["kind"]]), n=40, tint=.93)))
            elif g.cu[L_].mean() > -.008:
                if not shirt: M.append(("detail", X.rib(g, L_, d.get("cuff", .05 if d.get("ribbed") else .018), off=.0024, n=24, tint=.94)))
            elif d.get("ribbed"): M.append(("detail", X.rib(g, L_, .05, off=.0024, n=44, tint=.94)))
        if shirt:
            for s in (1, -1): a, e = t.wr * [s, 1, 1], unit((t.wr - t.el) * [s, 1, 1]); M.append(("detail", L["top"].ring(a, e, (0, 0, 1), (-.056, -.055, -.036, -.018, .006) if "layer" in G else (-.056, -.055, .006), (-.001, .0022, .0022, .0022, .0022) if "layer" in G else (-.001, .0022, .0022), d["mat"], n=14)))
        if d.get("pocket"): z = np.linspace(nk[2] - .185 * b.k, nk[2] - .290 * b.k, 5); M.append(("detail", L["top"].strip(np.stack([0 * z - .078 * b.k, 0 * z + nk[1], z], 1), .090, .0022, d["mat"], tint=.93)))
    if "layer" in G:
        n0 = len(M)
        d, g = w["layer"], G["layer"]; closed = d["front"][1] < 0; la = d.get("lapel", .082); q = X.front_line(g, g.zb if closed else g.p[:, 2].min() + .02); k = np.linalg.norm(np.diff(g.x[q], axis=0), axis=1).sum(); from_neck = lambda u: abs(u - .5) * k; hb = .115 * b.k
        if la == "band": M.append(("detail", X.band(g, q, lambda u: .030 if from_neck(u) < hb else .024, off=.0028, n=54, mid=False, tint=.96)))
        else: lo_ = k / 2 - hb - (0 if closed else k / 2 - hb - .36); M.append(("detail", X.band(g, q, lambda u: float(np.interp(from_neck(u), [0, hb * .6, hb + .010, hb + .020, hb + .032, hb + .020 + (lo_ - .02) * .97, k], [.040, .052, .060, .030, la, .006, .006])), off=.0028, n=64, tint=.93)))
        if la != "band": # seam and vents at the back
            z = np.linspace(nk[2] - .02, g.p[:, 2].min() + .004, 14); M.append(("small", L["layer"].strip(np.stack([0 * z, 0 * z + nk[1], z], 1), .0045, .0016, d["mat"], look=(0, 1, 0), edge=False, tint=.66)))
            for s in (1, -1): z = np.linspace(g.p[:, 2].min() + .19, g.p[:, 2].min() + .002, 5); M.append(("small", L["layer"].strip(np.stack([0 * z + s * .088 * b.k, 0 * z + nk[1], z], 1), .0065, .0018, d["mat"], look=(0, 1, 0), edge=False, tint=.34)))
        for L_ in loops(g.f):
            if g.cu[L_].mean() > -.008: M.append(("detail", X.rib(g, L_, .016, off=.0020, n=20, tint=.95)))
        if closed: M.append(("small", X.buttons(L["layer"], np.array([[.0, nk[1], g.zb - .002]]), .0095, ACC, atlas.spot("gloss"), d.get("button", (.05, .045, .04)))))
        for s in (1, -1): h_ = .021 if la != "band" else .007; M.append(("small", L["layer"].ring((0, t.hip[1], t.hip[2] + .040), (s * .06, 0, 1), (0, 1, 0), (h_, h_ - .0012, -h_ + .0012, -h_), (-.001, .0024, .0024, -.001), d["mat"], n=6, tint=.92, span=(-s * 38, -s * 72))))
        for _, m in M[n0:]: m.name = "own"
    if "apron" in G:
        n0 = len(M); M += E.apron_parts(t, G["apron"], L, P)
        for _, m in M[n0:]: m.name = "own"
    n1 = len(M)
    if "belt" in w and "bottom" in w:
        wb = t.hip[2] + w["bottom"].get("waist", .095); ax = unit(np.array([0, .12, 1.0])); M.append(("detail", L["bottom"].ring((0, nk[1] - .01, wb - .001), ax, (0, 1, 0), (-.0365, -.036, -.004, -.0035), (.0, .0045, .0045, .0), "people_leather", n=30, uv=1, tint=w["belt"]))); q, nn = L["bottom"].at(L["bottom"].rays([[.004, .4, wb - .020]], (0, -1, 0)), .0065); R = np.stack([np.cross(nn[0], (0, 0, 1)), nn[0], np.cross(np.cross(nn[0], (0, 0, 1)), nn[0]) * -1], 1); M.append(("small", X.box((.040, .004, .034), atlas.spot("metal"), (.75, .73, .68)).move(R, q[0])))
    if "bottom" in w and not w["bottom"].get("plain") and not loose:
        m = w["bottom"]["mat"]; wb = t.hip[2] + w["bottom"].get("waist", .095)
        for s in (1, -1): a, e = np.array([s * .085, .5, wb - .038]), np.array([s * .150, .5, wb - .155]); u = np.linspace(0, 1, 6)[:, None]; ln = a + (e - a) * u; dr = unit(np.array([-s * .45, -1, 0])); ln[:, 0] += s * .22; M.append(("small", L["bottom"].strip(ln, .006, .0014, m, side=unit(np.array([.87, 0, .49 * s])), look=dr, tint=.72, start=.0)))
        z = np.linspace(wb - .040, wb - .165, 5); M.append(("small", L["bottom"].strip(np.stack([0 * z + .012, 0 * z + nk[1], z], 1), .005, .0014, m, tint=.75)))
    for _, m in M[n1:]: m.name = "low"
    if "layer" in G or "scarf" in G or "apron" in G or loose: # sewing details below a jacket too
        for i, (q, m) in enumerate(M):
            over = [trunk(G[k]) if m.name == "low" else G[k] for k in ("layer", "apron", "scarf") if k in G and not (k == "layer" and m.mat == G["layer"].mat and m.name == "own")] + ([trunk(G["top"])] if m.name == "low" and loose else [])
            if q in ("detail", "small") and m.mat != ACC and over and m.name != "own": hid = under(m.p, over, .03, .012); M[i] = (q, m.faces(~hid[m.f].all(1)))
        M = [(q, m) for q, m in M if m.tris]
    for pr in fig.get("props", []): M += E.props(pr, fig, b, t, P, L, G)
    note("parts"); return M


SHARE = {"scarf": 1500, "apron": 650, "top": 2900, "bottom": 2150, "skirt": 1500, "layer": 2300, "head": 1500, "limbs": 420, "hands": 760, "hair": 1000, "shoes": 560, "eyes": 200}
CLOSE = {"ponytail01": 740, "short04": 0} # hair that lies on the skull: the triangles it needs at least, so that no gap opens between its strips
KN = {"scarf": 1.2e-3, "apron": 1.2e-3, "head": 6e-4, "hands": 3e-4, "limbs": 3e-4, "top": 1.2e-3, "bottom": 1.2e-3, "skirt": 1.2e-3, "layer": 1.2e-3}


RANK = {"shoes": 0, "head": 0, "limbs": 0, "bottom": 1, "skirt": 1, "top": 2, "layer": 3, "apron": 4, "scarf": 4} # what is worn over what
CLOTH = ("top", "bottom", "skirt", "layer", "scarf", "apron")


def scalp(m, h, gap, reach=.012):
    """the skin below the hair (part 1 of the head) goes back, so that it does not come through at the parting"""
    B = Bvh(h.p, h.f); t, u, _ = B.closest(m.p, reach); k = (t >= 0) & (m.part == 1); s = B.signed(m.p, reach); k &= (s > -gap) & inner(__import__("types").SimpleNamespace(x=B.p, f=B.f), t, u, .014); m.p[k] -= (B.at(t[k], u[k], normals(B.p, B.f)) * (s[k] + gap)[:, None]).astype(F32)


def tight(m, h, gap=.0015, reach=.016, most=.012, rim=.012):
    """scalp() once more after the reduction: hair in fewer pieces cuts straight across the skull. Corners go back by the largest amount by which a triangle next to them comes through"""
    from scipy.spatial import cKDTree
    B = Bvh(h.p, h.f); N = normals(B.p, B.f); T = cKDTree(h.p[np.unique(border(h.f))]); at, below = m.p.copy(), m.part == 1; f = m.f[below[m.f].any(1)]; W = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [.5, .5, 0], [0, .5, .5], [.5, 0, .5], [.34, .33, .33]]); w, v = np.tile(W, (len(f), 1)), np.repeat(f, len(W), 0)
    for _ in range(8):
        q = np.einsum("sk,fkc->fsc", W, m.p[f]).reshape(-1, 3); t, u, _ = B.closest(q, reach); s = B.signed(q, reach); i = np.maximum(t, 0); k = (t >= 0) & (s > -gap) & (T.query(B.at(i, u, B.p))[0] > rim)
        if not k.any(): break
        move = -unit(B.at(i, u, N)) * (s + gap)[:, None]; r, j = np.nonzero((w > .3) & k[:, None]); o = np.argsort(s[r], kind="stable"); D = np.zeros((len(m.p), 3)); D[v[r[o], j[o]]] = move[r[o]] # the last one written is the largest
        d = m.p + D * below[:, None] * 1.05 - at; m.p = (at + d * np.minimum(1, most / np.maximum(np.linalg.norm(d, axis=1), 1e-9))[:, None]).astype(F32)


def roots(m, h):
    """the skin well below the hair takes the colour of the hair: a gap between two locks shows hair, not skin"""
    B = Bvh(h.p, h.f); n = normals(m.p, m.f); u = unit(np.cross(n, [.1, .2, 1.0])); v = np.cross(n, u); w = np.ones(len(m.p))
    for a in [None, *np.arange(8) * np.pi / 4]: d = n if a is None else unit(n * .7 + u * np.cos(a) + v * np.sin(a)); t, _, _ = B.rays(m.p - n * .001, d, .06); w *= t >= 0
    e = np.concatenate([m.f[:, [0, 1]], m.f[:, [1, 2]], m.f[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]]); x = w.copy(); np.minimum.at(x, e[:, 0], w[e[:, 1]]); s, c = np.bincount(e[:, 0], x[e[:, 1]], len(x)), np.maximum(np.bincount(e[:, 0], minlength=len(x)), 1); x = np.where(w > 0, (x + s / c) / 2, 0)[:, None]
    q = mean_colors(m); a = np.stack([np.bincount(m.f.ravel(), np.repeat(q[:, i], 3), len(x)) for i in range(3)], 1) / np.maximum(np.bincount(m.f.ravel(), minlength=len(x)), 1)[:, None]; k = 1.4 * mean_colors(h).mean(0) / np.maximum(a, .004); k /= np.maximum(1, k.max(1, keepdims=True)); m.c[:, :3] *= (1 - x + x * k).astype(F32); m.c[:, 3] = 1 - x[:, 0] # 4th column until the light is worked out: how much of the hair above it a point may share


def clad(q, cloth, reach=.055):
    """points that lie under one of the garments"""
    h = np.zeros(len(q), bool)
    for B in cloth: t, u, _ = B.closest(q, reach); h |= inner(__import__("types").SimpleNamespace(x=B.p, f=B.f), t, u, .007) & (B.signed(q, reach) < 0)
    return h


def beneath(pr, gap, tuck, reach=.022, skin=None):
    """fewer triangles cut corners: what is worn below goes back to at least `gap` below what is worn over it. skin: for the coarse level, points of head and limbs that lie under cloth: they go deeper, also where a large triangle comes through between its corners"""
    H = dict((q, r) for q, r in pr if q in ("head", "hair"))
    if len(H) == 2 and H["head"].part is not None: scalp(H["head"], H["hair"], gap)
    A = {q: r for q, r in pr if q in RANK}; lim = {q: Bvh(r.p, r.f[(r.part[r.f] == 0).all(1)] if r.part is not None else r.f) for q, r in A.items() if RANK[q]}; full = {q: Bvh(r.p, r.f) for q, r in A.items() if RANK[q]}
    for q, r in A.items():
        for Q in A:
            if RANK[Q] <= RANK[q] or q in ("bottom", "skirt") and Q == "top" and tuck or q == "shoes" and Q != "bottom": continue
            B = (lim if RANK[q] == 1 else full)[Q]
            if not len(B.f): continue
            near = skin is not None and q in skin; far_, dip = (.055, .02) if near else (reach, gap); rim = .002 if Q == "scarf" else .007
            t, u, d = B.closest(r.p, far_); g = __import__("types").SimpleNamespace(x=B.p, f=B.f); m = inner(g, t, u, rim) & (skin[q] if near else True); own = m if near else np.ones(len(r.p), bool); m = m & (B.signed(r.p, far_) > -dip)
            if m.any(): n = B.at(t[m], u[m], normals(B.p, B.f)); r.p[m] -= (n * (B.signed(r.p[m], far_) + dip)[:, None]).astype(F32)
            if q not in ("bottom", "skirt", "top") and not near: continue
            for _ in range(8 if near else 3): # a large triangle comes through between its corners
                W = np.array([[.5, .5, 0], [0, .5, .5], [.5, 0, .5], [.34, .33, .33]]); c = np.einsum("sk,fkc->fsc", W, r.p[r.f]).reshape(-1, 3); t, u, d = B.closest(c, far_); e = B.signed(c, far_) + gap * .5; m = inner(g, t, u, rim) & (e > 0)
                if not m.any(): break
                v = -(B.at(t[m], u[m], normals(B.p, B.f)) * e[m][:, None]); i = np.flatnonzero(m); c = r.f[i // 4][W[i % 4] > 0]; o = np.repeat(np.arange(len(i)), (W[i % 4] > 0).sum(1)); s = np.argsort(np.linalg.norm(v[o], axis=1)); a = np.zeros((len(r.p), 3)); a[c[s]] = v[o][s]; r.p += (a * own[:, None]).astype(F32)


def capped(pr, M, rim=.6):
    """after the reduction no hair stands above the cap either"""
    cap = next((m for q, m in M if q == "cap"), None); D = dict(pr)
    if cap is not None and "cap" in D and "hair" in D: E.press(D["hair"], D["cap"], cap.dome, rim=rim)


def rings(pr):
    """neck and wrists, where head, arms and hands are cut apart: every sixth or fifth point of the cut stays at the coarse level, the same ones on both sides. Otherwise each side is reduced on its own and the background shows through. The hem of a scarf keeps every fourth"""
    from scipy.spatial import cKDTree
    S = {q: r for q, r in pr if q in ("head", "limbs", "hands", "scarf") and r.lock is not None}; K = [r.p[L[r.lock[L] > 0][::4 if q == "scarf" else 6 if len(L) > 30 else 5]] for q, r in S.items() if q != "limbs" for L in loops(r.f)]
    if not K: return {}
    K = cKDTree(np.concatenate(K)); return {q: ((K.query(r.p)[0] < 1e-6) & (r.lock > 0)).astype(np.uint8) for q, r in S.items()}


def weld(P, before):
    """points of two parts that were one stay one: at the wrist the hand decides, at the neck the one that moved further"""
    from scipy.spatial import cKDTree
    p, q = np.concatenate([r.p for _, r in P]), np.concatenate(before); k = np.concatenate([np.zeros(len(r.p), bool) if r.lock is None else r.lock > 0 for _, r in P]); i = np.flatnonzero(k); d = np.linalg.norm(p - q, axis=1) + np.concatenate([np.full(len(r.p), 9.0 * (n == "hands")) for n, r in P])
    if len(i):
        for a, b in cKDTree(q[i]).query_pairs(1e-6): a, b = i[a], i[b]; c = a if d[a] > d[b] else b; p[a] = p[b] = p[c]
        for (_, r), o in zip(P, np.cumsum([0] + [len(r.p) for _, r in P])): r.p[:] = p[o:o + len(r.p)]


def free(m, lock=None):
    """the same with other fixed points or none"""
    m = m.copy(); m.lock = lock; return m


def turn(ms):
    """cloth is drawn from its front only: a small face that a collapse folded over is a hole. The normals at its corners still point outwards; it gets their side if that is the open one"""
    a = merge(ms); B = Bvh(a.p, a.f); v = unit(np.random.default_rng(1).normal(size=(64, 3)))
    for m in ms:
        P = m.p[m.f]; g = unit(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])); k = np.flatnonzero(np.einsum("fc,fkc->fk", g, m.n[m.f]).max(1) < -.3)
        if not len(k): continue
        side = lambda e: (B.rays(np.repeat(P[k].mean(1) + g[k] * e, len(v), 0), (v * (np.sign(g[k] @ v.T) * np.sign(e))[:, :, None]).reshape(-1, 3), 3.0)[0] < 0).reshape(len(k), -1).mean(1)
        k = k[side(-4e-4) > side(4e-4) + .05]; m.f = m.f.copy(); m.f[k] = m.f[k][:, ::-1]
    return ms


def levels(M, fig):
    """decimated meshes, occlusion from the full figure"""
    full = merge([m for _, m in M]); occ = Bvh(full.p, full.f); A = [[], [], []]; hs = (F.CHARS[fig["char"]].get("hair") or [None])[0]; tuck = fig["wear"].get("top", {}).get("tuck")
    det = sum(m.tris for q, m in M if q in ("detail", "small")); M = [(q, m.decimate(max(8, int(m.tris * 1600 / det)), kn=2e-5, border=2.0) if det > 1600 and q in ("detail", "small") and m.tris > 40 else m) for q, m in M]
    ex = sum(m.tris for q, m in M if q not in SHARE); base = sum(min(SHARE[q], m.tris) for q, m in M if q in SHARE); k = min(1.0, (BUDGET[0] - 330 - 230 * sum(q in CLOTH for q, _ in M) - ex) / base)
    for i in range(7): # seams and hems come on top: until the sum fits
        pr = [(q, (m if q not in SHARE else X.thin(m, int(max(SHARE[q] * k, CLOSE.get(hs, 0) if q == "hair" else 0)), kn=KN.get(q, 6e-4), border=12.0)).copy()) for q, m in M]; capped(pr, M); beneath(pr, .003, tuck); he = [h for q, r in pr if q in CLOTH for h in X.hems(r, *((.012, .003, True) if q == "scarf" else ()))]; tot = sum(r.tris for _, r in pr) + sum(h.tris for h in he)
        if tot <= BUDGET[0]: break
        k *= .995 - (tot - BUDGET[0]) / sum(r.tris for q, r in pr if q in SHARE)
    for q, r in pr: a = occ.ao(r.p + r.n * .003, r.n, rays=64, maxd=.55, ground=0.0); r.c[:, 3] = np.maximum(np.clip(.12 + .92 * a, 0, 1), (1 - r.c[:, 3]) * .8) if q not in ("hair", "eyes") else np.clip((.45 if q == "hair" else .62) + .55 * a, 0, 1)
    A[0] = [r for _, r in pr] + [h for q, r in pr if q in CLOTH for h in X.hems(r, *((.012, .003, True) if q == "scarf" else ()))]
    note("LOD0", {q: r.tris for q, r in pr if q in SHARE}, "share", round(k, 2), sum(m.tris for m in A[0])); k1 = {"scarf": 300, "apron": 150, "helmet": 90, "top": 560, "bottom": 420, "skirt": 300, "layer": 460, "head": 230, "limbs": 160, "hands": 90, "hair": 210, "shoes": 110, "cap": 48}; f = 1.0; cut = rings(pr); own = {q: m.coarse for q, m in M if hasattr(m, "coarse")}
    for r in own.values(): r.c[:, 3] = np.clip(.12 + .92 * occ.ao(r.p + r.n * .003, r.n, rays=64, maxd=.55, ground=0.0), 0, 1)
    for i in range(9):
        P1 = [(q, own[q] if q in own else free(r, cut.get(q)).decimate(max(12, int(k1[q] * f)), kn=4e-4, border=5.0) if q in k1 else r.decimate(max(12, int(max(24, r.tris * .4) * max(f, .8))), kn=2e-4, border=5.0)) for q, r in pr if q in k1 or q == "prop"]; s1 = sum(m.tris for _, m in P1)
        if s1 <= BUDGET[1]: break
        f *= .985 * BUDGET[1] / s1
    capped(P1, M, 3.0); cloth = [Bvh(r.p, r.f) for q, r in pr if RANK.get(q, 0) > 1]; hd = dict(pr)["head"]; nk = hd.p[hd.lock > 0].mean(0); arm = [Bvh(r.p, r.f[(r.part[r.f] > 0).all(1)]) for q, r in pr if q in ("top", "layer") and r.part is not None and (r.part[r.f] > 0).all(1).any()]; collar = lambda q, r, d: clad(r.p, cloth) & (q == "head" or np.linalg.norm(r.p - nk, axis=1) < d)
    keep = lambda q, r: ((r.lock > 0) & (np.linalg.norm(r.p - nk, axis=1) > .12))[r.f].any(1) if q in cut else False
    P1 = [(q, r.faces(~(collar(q, r, .34) | (clad(r.p, arm) if q == "limbs" else False))[r.f].all(1) | keep(q, r)) if q in ("head", "limbs") else r) for q, r in P1] # skin around the collar and in sleeves: the coarse cloth would cut into it. Not everything under the shirt: hands on the back lie half in it. Nor the wrist: without it the hand is an open shell
    S1 = [(q, r) for q, r in P1 if q in cut]; at = [r.p.copy() for _, r in S1]; beneath(P1, .005, tuck, skin={q: collar(q, r, .26) for q, r in P1 if q in ("head", "limbs")}); weld(S1, at); A[1] = [m for _, m in P1]; A[2] = far(pr, full); tight(hd, dict(pr)["hair"]) if hs in CLOSE and "hair" in dict(pr) else None; turn(A[0]); turn(A[1]); note("LOD1", s1, "LOD2", sum(m.tris for m in A[2])); return A


_T = None
def mean_colors(m):
    """linear colour of every triangle of an atlas part"""
    global _T
    if _T is None: _T = np.load(atlas.OUT / "atlas.npz")["A"]
    c = m.uv[m.w].mean(1); i = np.clip((c * atlas.N).astype(int), 0, atlas.N - 1); return _T[i[:, 1], i[:, 0], :3] * m.c[m.f, :3].mean(1) * hexlin(MATS[m.mat]["color"])


def hull(p, f, h, skirt):
    from scipy.ndimage import binary_dilation, binary_fill_holes, gaussian_filter
    lo = p.min(0) - .08; n = np.ceil((p.max(0) + .08 - lo) / h).astype(int); g = np.stack(np.meshgrid(*[np.arange(k) for k in n], indexing="ij"), -1).reshape(-1, 3) * h + lo; _, _, d = Bvh(p, f).closest(g, .06); d = np.where(np.isfinite(d) & (d < .06), d, .06).reshape(n); shell = d < .023; ins = binary_fill_holes(shell)
    if skirt: # the space inside a skirt is solid
        for k in range(int((p[:, 2].max() * .52 - lo[2]) / h)): ins[:, :, k] = binary_fill_holes(ins[:, :, k])
        ins = binary_fill_holes(ins) # and with it body and head above, which were open at the bottom until now: without this only the two sides of the cloth are left, and nothing of them after the reduction
    fl = np.where(ins & ~binary_dilation(~ins, np.ones((3, 3, 3), bool)), -.03, d - .010); # further in than one cell: solid
    q, t = surface(gaussian_filter(fl, .75), lo, h, relax=1); m = Mesh(q, t); 
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    nc, lab = connected_components(coo_matrix((np.ones(len(t)), (t[:, 0], t[:, 1])), shape=(len(q), len(q)))); sz = np.bincount(lab[t[:, 0]]); m = m.faces(np.isin(lab[t[:, 0]], np.flatnonzero(sz > 60))); m = m.decimate(BUDGET[2] - 4, kn=0, border=1.0); m.renormal()
    for _ in range(12): # legs in a skirt: with the new normals there is more to collapse
        if m.tris > BUDGET[2]: m = m.decimate(BUDGET[2] - 4, kn=0, border=1.0); m.renormal()
    return m


def far(pr, full):
    """closed hull of the whole figure for the distance and the ray tracer"""
    ms = [m for q, m in pr if q in SHARE or q in ("prop", "detail", "cap", "helmet")]; m = None
    for h in (.026, .0252, .0268, .0244): # now and then the reduction gets stuck: another grid
        x = hull(full.p, full.f, h, not any(q == "bottom" for q, _ in pr)); m = x if m is None or x.tris < m.tris else m
        if m.tris <= BUDGET[2]: break
    src = merge([Mesh(a.p, a.f) for a in ms]); mid = np.concatenate([np.full(a.tris, i) for i, a in enumerate(ms)]); col = np.concatenate([mean_colors(a) if a.mat in (SKIN, HAIRM, ACC) else np.ones((a.tris, 3)) * a.c[a.f, :3].mean(1) for a in ms]); T, _, _ = Bvh(src.p, src.f).closest(m.p[m.f].mean(1), .3); T = np.maximum(T, 0); mt = np.array([a.mat if a.mat not in (SKIN, HAIRM, ACC) else "people_far" for a in ms])[mid[T]]; out = []
    ao = Bvh(m.p, m.f).ao(m.p + m.n * .01, m.n, rays=64, maxd=.5, ground=0.0)
    for name in sorted(set(mt)):
        r = m.faces(mt == name); k = np.flatnonzero(mt == name); r2 = Mesh(m.p[m.f[k]].reshape(-1, 3), np.arange(3 * len(k)).reshape(-1, 3), m.p[m.f[k]].reshape(-1, 3)[:, [0, 2]], None, name, None, m.n[m.f[k]].reshape(-1, 3)); r2.c[:, :3] = np.repeat(col[T[k]], 3, 0); r2.c[:, 3] = np.clip(.15 + .9 * ao[m.f[k]].reshape(-1), 0, 1); out.append(r2)
    return out


def build(name):
    fig = F.FIGS[name]; note(name); b, t, P, G, B, BT, sole = dress(fig); M = assemble(fig, b, t, P, G, B, sole); A = levels(M, fig); OUT.mkdir(parents=True, exist_ok=True); pickle.dump(A, open(OUT / f"{name}.pkl", "wb")); q = np.concatenate([m.p for m in A[0]]); sz = write_glb(GLB / f"{name}.glb", A); note(name, "tris", [sum(m.tris for m in a) for a in A], f"{sz / 1024:.0f} kB", "low", q[:, 2].min().round(4), "size", (q.max(0) - q.min(0)).round(2)); return A


if __name__ == "__main__":
    for n in (list(F.FIGS) if sys.argv[1:] == ["all"] else sys.argv[1:]): build(n)
