"""Potted trees of the roof garden as instanced assets with three LODs (nodes LOD0..LOD2, origin on the soil, z up).

grow(q) builds stems, boughs and twigs from curves and packs the twigs with leaves or blossom; q comes from roof_design.json (own_trees)."""
import json, math, random, struct
import numpy as np
from meshkit import Kit
from roof_materials import LEAVES, lin
from roof_parts import G, unit

LODS = ((1.0, 1.0, 8), (.30, 1.75, 5), (.055, 3.9, 3))          # share of the leaves, size of a leaf, segments of a stem


def spline(P, n):
    """quadratic curve through three points"""
    a, m, b = [np.asarray(q, float) for q in P]; c = 2 * m - (a + b) / 2; t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * b


def outline(kind, t):
    """radius of the crown at height t = 0 (lowest) .. 1 (top), 1 = widest"""
    t = np.clip(t, 0, 1)
    if kind == "pear": return np.sin(np.pi * t ** .62) ** .8 * (1.06 - .25 * t)
    if kind == "umbrella": return np.sqrt(np.clip(1 - ((t - .42) / .58) ** 2, 0, 1)) if np.ndim(t) == 0 and t > .42 else np.sqrt(np.clip(1 - ((t - .42) / np.where(np.asarray(t) > .42, .58, .55)) ** 2, 0, 1))
    return np.sqrt(np.clip(1 - (2 * t - 1) ** 2, 0, 1))


def skeleton(q, R):
    """(stems, boughs, twigs) as lists of (points, radius at both ends); twigs carry the leaves"""
    H, low, r = q["h"], q["low"], q["d"] / 2; c = np.array([*q.get("off", (0, 0)), 0.0]); k = q["stems"]; n = q["boughs"]; at = lambda f, a, s=1.0: c + (r * s * float(outline(q["shape"], f)) * math.cos(a), r * s * float(outline(q["shape"], f)) * math.sin(a), low + (H - low) * f)
    tips = []
    for i in range(n):
        f = .06 + .86 * ((i + .5) / n) ** (1.0 if q["shape"] != "umbrella" else .85); a = i * 2.39996 + R.uniform(-.25, .25); tips.append(at(f, a, .70 if i % 4 else .34))
    ang = np.array([math.atan2(p[1] - c[1] * .5, p[0] - c[0] * .5) for p in tips]); order = np.argsort(ang); stems, boughs, twigs = [], [], []; base = q["girth"]
    for j in range(k):
        mine = [tips[i] for i in order[j * n // k:(j + 1) * n // k]]; m = np.mean(mine, 0) if k > 1 else c + (0, 0, low + (H - low) * .5); a = 2 * math.pi * (j + .5) / k - math.pi; o = base * 1.5 if k > 1 else 0; foot = np.array([o * math.cos(a), o * math.sin(a), -.06])
        top = foot * .42 + m * .58 if k > 1 else np.array([m[0] * .8, m[1] * .8, low + (H - low) * .30]); top[2] = q.get("fork", low + (H - low) * .22) * R.uniform(.9, 1.12); bend = r * .05
        S = spline([foot, foot * .5 + top * .5 + (R.uniform(-bend, bend), R.uniform(-bend, bend), .06 * H), top], 9); stems.append((S, base, base * .62))
        if k == 1: lead = spline([top, top * .5 + (c + (0, 0, low + (H - low) * .8)) * .5 + (R.uniform(-bend, bend), R.uniform(-bend, bend), 0), c + (0, 0, low + (H - low) * .86)], 6); stems.append((lead, base * .62, base * .2))
        for p in mine:
            if k == 1: f = np.clip((p[2] - low) / (H - low), 0, 1) * .75; b0 = lead[int(round(f * 4))] if f > .12 else S[-1]
            else: b0 = S[-1 - (R.random() < .35)]
            mid = b0 * .5 + p * .5 + np.array([R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(.1, 1.0)]) * np.linalg.norm(p - b0) * .11; B = spline([b0, mid, p], 7); boughs.append((B, base * .36, base * .10)); d = unit(p - b0)
            for t in range(q["twigs"]):
                f = 1.0 if t == 0 else R.uniform(.45, 1.0); s0 = B[min(6, int(round(f * 6)))]; u = np.array([R.gauss(0, 1) for _ in range(3)]); out = unit(s0 - c - (0, 0, low + (H - low) * .4)); w = unit(d * .55 + out * .55 + unit(u) * .75 + np.array([0, 0, q.get("lift", .2)])); L = q["twig"] * R.uniform(.6, 1.15)
                e = s0 + w * L; twigs.append((spline([s0, (s0 + e) / 2 + unit(u) * L * .10, e], 4), base * .10, base * .035))
    return c, stems, boughs, twigs


def leaf_faces(kind, C, N, D, S, tone, lod, simple=False):
    """C centre, N normal, D direction of the leaf, S size -> vertices, normals, uv, colours (rgb), triangles of all leaves"""
    U = D - N * np.sum(D * N, 1)[:, None]; U /= np.linalg.norm(U, axis=1)[:, None]; W = np.cross(N, U); n = len(C)
    if kind == "petals" and lod < 2:
        five = lod == 1 or simple; m = 5 if five else 10; a = np.arange(m) * 2 * math.pi / m; rad = np.full(m, .92) if five else np.where(np.arange(m) % 2 == 0, 1.0, .74); cup = np.full(m, .22) if five else np.where(np.arange(m) % 2 == 0, .30, .10)
        rim = C[:, None] + S[:, None, None] * (U[:, None] * (rad * np.cos(a))[None, :, None] + W[:, None] * (rad * np.sin(a))[None, :, None] + N[:, None] * cup[None, :, None]); V = np.concatenate([C[:, None], rim], 1); nr = N[:, None] * .8 + (rim - C[:, None]) / S[:, None, None] * .35; nn = np.concatenate([N[:, None], nr], 1)
        uv = np.concatenate([np.zeros((1, 2)), np.stack([rad * np.cos(a), rad * np.sin(a)], 1)])[None] * S[:, None, None]; col = np.repeat(tone[:, None], m + 1, 1) * np.concatenate([[[.66, .42, .60]], np.ones((m, 3))])[None]; I = np.array([[0, 1 + i, 1 + (i + 1) % m] for i in range(m)])
    elif kind != "petals" and lod == 0:          # ovate leaf folded along the midrib, drooping tip
        x = np.array([0, .27, .64, 1.0, .64, .27]); y = np.array([0, .5, .39, 0, -.39, -.5]) * .54; z = np.array([0, .085, .05, -.09, .05, .085]); V = C[:, None] + S[:, None, None] * (U[:, None] * x[None, :, None] + W[:, None] * y[None, :, None] + N[:, None] * z[None, :, None])
        nn = N[:, None] + W[:, None] * (y * -.42)[None, :, None] + U[:, None] * (x * .16)[None, :, None]; uv = np.stack([y, x], 1)[None] * S[:, None, None]; col = np.repeat(tone[:, None], 6, 1) * np.array([.96, .80, .84, 1, .84, .80])[None, :, None]; I = np.array([[0, 3, 2], [0, 2, 1], [0, 4, 3], [0, 5, 4]])
    else:
        x = np.array([0, .46, 1.0, .46]) - (.5 if kind == "petals" else 0.0); y = np.array([0, .5, 0, -.5]) * (.95 if kind == "petals" else .52); z = np.array([0, .07, -.05, .07]); V = C[:, None] + S[:, None, None] * (U[:, None] * x[None, :, None] + W[:, None] * y[None, :, None] + N[:, None] * z[None, :, None]) * (2.0 if kind == "petals" else 1.0)
        nn = N[:, None] + W[:, None] * (y * -.35)[None, :, None]; uv = np.stack([y, x], 1)[None] * S[:, None, None]; col = np.repeat(tone[:, None], 4, 1) * np.array([.82, 1, 1, 1])[None, :, None]; I = np.array([[0, 2, 1], [0, 3, 2]])          # two halves folded along the rib
    m = V.shape[1]; return V.reshape(-1, 3), nn, np.broadcast_to(uv, (n, m, 2)).reshape(-1, 2), col, (I[None] + (np.arange(n) * m)[:, None, None]).reshape(-1, 3), m


def grow(q):
    R = random.Random(q["seed"]); rs = np.random.RandomState(q["seed"]); c, stems, boughs, twigs = skeleton(q, R); g = G(0.0); H, low, r = q["h"], q["low"], q["d"] / 2; keep = q.get("keep"); mid = c + (0, 0, low + (H - low) * .42)
    T = []          # places on the twigs: point, direction of the twig
    for P, *_ in twigs:
        L = float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum()); k = max(2, round(L / q["step"])); t = np.linspace(.10, 1.0, k) * 3; i = np.minimum(t.astype(int), 2); f = (t - i)[:, None]; T.append(np.hstack([P[i] * (1 - f) + P[i + 1] * f, np.tile(unit(P[-1] - P[0]), (k, 1))]))
    for P, *_ in boughs: k = max(1, round(.5 * float(np.linalg.norm(P[-1] - P[0])) / q["step"])); f = np.linspace(3, 5.99, k); i = f.astype(int); T.append(np.hstack([P[i] * (1 - (f - i))[:, None] + P[i + 1] * (f - i)[:, None], np.tile(unit(P[-1] - P[0]), (k, 1))]))
    T = np.concatenate(T); T = np.repeat(T, q["bunch"], 0); X, D = T[:, :3], T[:, 3:]; n = len(X); u = rs.normal(size=(n, 3)); u -= D * np.sum(u * D, 1)[:, None]; u /= np.linalg.norm(u, axis=1)[:, None]; out = X - mid; out /= np.maximum(1e-6, np.linalg.norm(out, axis=1))[:, None]; petals = q["kind"] == "petals"; S = rs.uniform(*q["size"], size=n)
    if petals: X = X + u * rs.uniform(.25, 1.0, (n, 1)) * q["puff"]; N = u * .9 + out * .5 + rs.normal(size=(n, 3)) * .25; Dl = rs.normal(size=(n, 3))
    else: Dl = D * .55 + u * .85 + (0, 0, -.12); N = out * .35 + np.array([0, 0, 1.0]) + rs.normal(size=(n, 3)) * .42; X = X + u * .008
    N /= np.linalg.norm(N, axis=1)[:, None]; Dl /= np.linalg.norm(Dl, axis=1)[:, None]; ok = X[:, 2] > .05
    if keep: ok &= ~((X[:, 1] > keep["y"]) & (X[:, 2] > keep["z"]))          # does not grow through the pergola
    X, D, Dl, N, S, out = X[ok], D[ok], Dl[ok], N[ok], S[ok], out[ok]; n = len(X); depth = np.linalg.norm((X - mid) / (r, r, max(.3, (H - low) * .56)), axis=1); ao = np.clip(.30 + .72 * depth ** 1.4, .34, 1.0); a, b = np.array(q["tone"][0]), np.array(q["tone"][1]); t = rs.beta(1.6, 1.6, size=(n, 1)); tone = (a * (1 - t) + b * t) * rs.uniform(.86, 1.0, (n, 1)) * lin(LEAVES[q["leaf"]]); pick = rs.permutation(n)
    for lod, (share, big, seg) in enumerate(LODS):
        if lod == 1 and q.get("lod1"): share, big = q["lod1"]
        if lod == 0 and q["kind"] == "leaf": share = .72
        p = g.K.part(f"LOD{lod}"); i = np.sort(pick[:max(40, int(n * share))]); w = .55; near = i % 5 < 2          # LOD0: two of five flowers with real petals, the others as cups
        for i, simple in ((i[near], False), (i[~near], True)) if petals and lod == 0 else ((i, False),): V, nn, uv, col, I, m = leaf_faces(q["kind"], X[i], N[i], Dl[i], S[i] * big, tone[i], lod, simple); nv = nn.reshape(-1, 3) * w + np.repeat(out[i], m, 0) * (1 - w) + (0, 0, .12); p.tris(q["leaf"], V, uv, I, nv / np.linalg.norm(nv, axis=1)[:, None], np.hstack([col.reshape(-1, 3), np.repeat(ao[i], m)[:, None]]))
        p.color = (1, 1, 1, .85)
        for j, (P, r0, r1) in enumerate(stems + boughs + (twigs if lod == 0 else [])):
            thin = j >= len(stems) + len(boughs); limb = j >= len(stems)
            if lod == 2 and limb: continue
            P = P if lod == 0 else P[::2] if len(P) > 4 else P; P = P if np.allclose(P[-1], (stems + boughs + twigs)[j][0][-1]) else np.vstack([P, (stems + boughs + twigs)[j][0][-1]]); g.limb(p, P, np.linspace(r0, r1, len(P)), q["bark"], 3 if thin else max(3, seg - 3 * limb), False)
        p.color = None
    g.K.info = {"leaves": n, "twigs": len(twigs), "size": np.ptp(X, 0).round(2).tolist(), "top": float(X[:, 2].max())}; return g.K


def add_wind(path, H, r, amount):
    """appends _WIND (bend 0..1, phase 0..1): grows with the height and the distance from the stem, changes smoothly over the crown so that twigs and leaves stay together"""
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); d = bytearray(b[28 + n:])
    for m in j["meshes"]:
        for p in m["primitives"]:
            a = j["accessors"][p["attributes"]["POSITION"]]; P = np.frombuffer(bytes(d), "<f4", a["count"] * 3, j["bufferViews"][a["bufferView"]]["byteOffset"]).reshape(-1, 3); w = np.clip(P[:, 1] / H, 0, 1) ** 1.5 * (.35 + .65 * np.clip(np.hypot(P[:, 0], P[:, 2]) / r, 0, 1)) * amount; ph = (.17 * P[:, 0] + .13 * P[:, 2] + .11 * P[:, 1]) % 1.0
            d += b"\0" * (-len(d) % 4); raw = (np.stack([w, np.abs(2 * ph - 1)], 1) * 65535 + .5).astype("<u2").tobytes(); j["bufferViews"].append({"buffer": 0, "byteOffset": len(d), "byteLength": len(raw), "target": 34962}); d += raw; j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5123, "normalized": True, "count": len(P), "type": "VEC2"}); p["attributes"]["_WIND"] = len(j["accessors"]) - 1
    d += b"\0" * (-len(d) % 4); j["buffers"] = [{"byteLength": len(d)}]; js = json.dumps(j, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    open(path, "wb").write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(d)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(d), 0x004E4942) + bytes(d))
