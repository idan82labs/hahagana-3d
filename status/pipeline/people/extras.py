"""What people carry and put on last: phone, cup, glass, bags, backpack, laptop, tray, badge, eyewear, kippa, headscarf, apron, helmet. Own shapes, laid on the finished figure."""
from types import SimpleNamespace
import numpy as np
from kit import *
from body import rot, frame
from wear import Garment, capsule, clip, loops, smin, adjacency
from parts import ACC, Lay, box, lathe, pieces, push, rib, ribbon, tube
import atlas

WHITE = (.93, .92, .90)


def hand(P, k):
    """frame of a hand: middle of the palm, fingers, out of the palm, towards the thumb"""
    b = P.b; R, o = P.bone(f"wrist.{k}"); n0, h0 = P.palm(k); n, h = R @ n0, R @ h0; s = np.cross(n, h); th = P.P[f"finger1-2.{k}"] - o; s = s if s @ th > 0 else -s; return o + h * .080 * b.k, h, n, s


def right(R): return R if np.linalg.det(R) > 0 else R * [-1, 1, 1]


def pouch(size, tint, nu=14, soft=.45, mat="people_leather"):
    """soft bag: rounded section that narrows to the top, sagging a little"""
    w, d, h = size; rows = [(-.5, .55, .70), (-.485, .82, .90), (-.40, 1.0, 1.0), (-.1, .92, 1.0), (.25, .66, .97), (.44, .40, .93), (.5, .26, .90)]; T = np.linspace(0, 2 * np.pi, nu + 1)[:-1]; ce = lambda x: np.sign(x) * np.abs(x) ** soft
    P_ = np.concatenate([np.stack([ce(np.cos(T)) * w / 2 * b_, ce(np.sin(T)) * d / 2 * a, np.full(nu, z * h) - .008 * np.cos(T) ** 2 * (z > 0)], 1) for z, a, b_ in rows] + [[[0, 0, -h / 2]], [[0, 0, h / 2 - .012]]]); f = []
    for r in range(len(rows) - 1):
        for i in range(nu): a, b_ = r * nu + i, r * nu + (i + 1) % nu; f += [(a, b_, b_ + nu), (a, b_ + nu, a + nu)]
    n = len(P_); e = (len(rows) - 1) * nu
    for i in range(nu): f += [(n - 2, (i + 1) % nu, i), (n - 1, e + i, e + (i + 1) % nu)]
    m = Mesh(P_, np.array(f), np.stack([P_[:, 0] + P_[:, 1], P_[:, 2]], 1), mat=mat); m.c[:, :3] = tint; return m


def blob(size, tint, mat, e=.5, nu=16, nv=9, uv=1.0):
    """rounded box (superellipsoid): backpack, helmet"""
    U, V = np.linspace(0, 2 * np.pi, nu + 1)[:-1], np.linspace(-np.pi / 2, np.pi / 2, nv); ce = lambda x: np.sign(x) * np.abs(x) ** e; P_ = np.concatenate([[[0, 0, -.5]]] + [np.stack([ce(np.cos(v)) * ce(np.cos(U)) / 2, ce(np.cos(v)) * ce(np.sin(U)) / 2, np.full(nu, ce(np.sin(v)) / 2)], 1) for v in V[1:-1]] + [[[0, 0, .5]]]) * size; f = []
    for i in range(nu): j = (i + 1) % nu; f.append((0, 1 + j, 1 + i)); f.append((len(P_) - 1, 1 + (nv - 3) * nu + i, 1 + (nv - 3) * nu + j))
    for r in range(nv - 3):
        for i in range(nu): a, c = 1 + r * nu + i, 1 + r * nu + (i + 1) % nu; f += [(a, c, c + nu), (a, c + nu, a + nu)]
    m = Mesh(P_, np.array(f), np.stack([(P_[:, 0] + P_[:, 1]) * uv, P_[:, 2] * uv], 1), mat=mat); m.c[:, :3] = tint; return m


def tumbler(q, drink=(.62, .30, .05), up_=(0, 0, 1.0)):
    m = lathe([(.0, -.046), (.027, -.046), (.029, -.043), (.0325, .044), (.0335, .046), (.0315, .045), (.0300, .022), (.0, .022)], atlas.spot("gloss"), (.80, .84, .86), n=14, center=q, axis=up_); z = (m.p - q) @ np.asarray(up_, float); m.c[(z < .0225) & (z > -.0425), :3] = drink; m.c[-28:, :3] = np.asarray(drink) * .8; return m


def mug(q, tint=WHITE, drink=(.10, .055, .03)):
    m = lathe([(.0, -.048), (.026, -.048), (.030, -.040), (.040, .046), (.0405, .048), (.0375, .046), (.036, .030), (.0, .030)], atlas.spot("gloss"), tint, n=16, center=q); m.c[-32:, :3] = drink; return m


def laptop(at, turn=0.0, tint=(.55, .56, .58), size=(.325, .225), open_=108):
    """on a table: middle of the hinge edge nearest to the user at `at`, facing the user (-y)"""
    w, d = size; R0 = rot((0, 0, 1), turn); a = box((w, d, .015), atlas.spot("white"), tint, bevel=.2, tex=(2, 1, "keys", 0, 1, .97, -.95)).move(None, (0, d / 2, .0075)); c = box((w, .006, d * .95), atlas.spot("white"), tint, bevel=.2, tex=(1, -1, "screen", 0, 2, .95, -.92)).move(None, (0, 0, d * .475)).move(rot((1, 0, 0), -(open_ - 90)), (0, d - .004, .016)); return [("prop", m.move(R0, at)) for m in (a, c)]


def props(pr, fig, b, t, P, L, G):
    kind, k = pr[0], pr[1] if len(pr) > 1 and pr[1] in ("L", "R") else "R"; o = pr[-1] if isinstance(pr[-1], dict) else {}; out = []; S, so = P.bone("spine01"); H, oh = P.bone("root"); chest = lambda p: so + S @ (np.asarray(p, float) - b.head["spine01"]); outer = "layer" if "layer" in G else "top"
    if kind == "phone": c, h, n, s = hand(P, k); q = c + h * .022 + n * .024 + s * .040; R = right(np.stack([h, s, -n], 1)); out.append(("prop", box((.071, .146, .008), atlas.spot("gloss"), (.05, .05, .055), tex=(2, 1 if R[:, 2] @ n > 0 else -1, "screen", 1, 0, .98, .98)).move(R, q)))
    if kind in ("cup", "glass"): c, h, n, s = hand(P, k); q = c + h * .020 + n * (.040 if kind == "cup" else .034); out.append(("prop", mug(q, o.get("tint", WHITE)) if kind == "cup" else tumbler(q, o.get("drink", (.62, .30, .05)))))
    if kind == "table_cup": out.append(("prop", mug(np.array(o["at"], float) + [0, 0, .048], o.get("tint", WHITE))))
    if kind == "laptop": out += laptop(o["at"], o.get("turn", 0), o.get("tint", (.55, .56, .58)))
    if kind == "tray":
        c, h, n, s = hand(P, k); q = c + h * .03 + n * .030; m = lathe([(.0, -.004), (.165, -.004), (.178, .012), (.181, .012), (.168, -.008), (.0, -.008)][::-1], atlas.spot("gloss"), (.16, .10, .07), n=22, center=q); out += [("prop", m), ("prop", mug(q + [.06, .05, .044])), ("prop", mug(q + [-.055, .035, .044])), ("prop", tumbler(q + [.0, -.075, .043]))]
    if kind == "shoulderbag": # at the hip on a strap over the same shoulder, below the arm; a hand that holds the strap leads it
        s = 1 if k == "R" else -1; g = G[outer]; T = Lay(SimpleNamespace(p=g.p, x=g.x, f=g.f[(np.asarray(g.part)[g.f] == 0).all(1)])); S_ = Bvh(g.x, g.f[((np.asarray(g.part) == 0) | (np.linalg.norm(g.p - t.sh * [s, 1, 1], axis=1) < .115 * b.k))[g.f].all(1)]); sh = t.sh * [s * .62, 1, 1] + [0, -.01, 0]; top = [lay(Lay(g), sh + [0, 0, .3], (0, 0, -1), .006, (s * .006, 0, 0))]; hipc = oh + H @ (t.hip * [s, 1, 1] - b.head["root"]); side = H @ np.array([s, 0, 0]); fw = H @ np.array([0, 1.0, 0]); size = o.get("size", (.285, .10, .215)); c = hipc + side * (.075 + size[1] / 2) * o.get("off", 1.0) + [0, 0, o.get("z", .015)]; R = np.stack([fw, side, np.array([0, 0, 1.0])], 1); R = R if np.linalg.det(R) > 0 else R * [1, -1, 1]; tint = o.get("tint", (.115, .066, .040)); out.append(("prop", pouch(size, tint).move(R, c + [0, 0, -.01])))
        r = size[0] * .36; ring = lambda e: c + fw * r * e - side * .004 + [0, 0, size[2] * .46]; at = lambda y, z: lay(T, (s * .104 * b.k, y * .5, z), (0, -y, 0), .007, (s * .005, 0, 0)); # outwards, past a wide neckline
        zs, zw = t.sh[2] - .085 * b.k, t.hip[2] + .30 * b.k; hd = fig["P"]["hands"][k]; front = [at(1, zs), at(1, zw)]
        if hd.get("hold") == "grip": q, h, n, _ = hand(P, k); front[1] = q + n * .017 + h * .012
        path = np.array([ring(1), *front[::-1], top[0], at(-1, zs), at(-1, zw), ring(-1)]); u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]; from scipy.interpolate import PchipInterpolator; q = PchipInterpolator(u, path)(np.linspace(0, u[-1], 27)); q[2:-2] = push(S_, q[2:-2], .006); st = ribbon(q, S_, .017, .0035, (.5, .5), np.asarray(tint) * 1.35, "people_leather"); out.append(("prop", st))
    if kind == "handbag": # carried in the hand by a short handle
        c, h, n, s = hand(P, k); size = o.get("size", (.34, .11, .26)); tint = o.get("tint", (.05, .045, .045)); q = c + h * .030 + n * .022; f = unit((s if abs(s[2]) < .7 else n) * [1, 1, 0]); R = right(np.stack([f, np.cross((0, 0, 1), f), np.array([0, 0, 1.0])], 1)); m = q - [0, 0, .11 + size[2] / 2]; out.append(("prop", pouch(size, tint).move(R, m)))
        for e in (-1, 1): a = np.linspace(-1, 1, 9)[:, None]; y = R[:, 1] * e * .014; path = m + [0, 0, size[2] / 2 - .01] + y + f * a * size[0] * .27 * (1 - .75 * (1 - np.abs(a)) ** .5 * 0) + np.array([0, 0, 1.0]) * (.115 * (1 - np.abs(a) ** 2.6)); st = tube(path, .006, atlas.spot("grain"), np.asarray(tint) * 1.3, n=6, flat=.6); st.mat = "people_leather"; out.append(("prop", st))
    if kind == "backpack":
        T = Lay(G[outer]); zs = t.sh[2]; tint = o.get("tint", (.050, .058, .070)); size = np.array(o.get("size", (.29, .17, .43))); q, n = T.at(T.rays([[0, t.neck[1], zs - .20]], (0, -1, 0)), 0.0); R = S @ rot((1, 0, 0), 4); c = q[0] - R @ np.array([0, size[1] / 2 - .018, 0]); bp = blob(size, tint, "people_far", .42); bp.p = (bp.p * (1 - .16 * np.clip(bp.p[:, 2:] / size[2] * 2, 0, 1))).astype(F32); pk = blob(size * [.80, .45, .42], np.asarray(tint) * 1.25, "people_far", .45).move(None, (0, -size[1] * .40, -size[2] * .20)); out += [("prop", bp.move(R, c)), ("prop", pk.move(R, c))]
        for s in (-1, 1):
            a = np.radians([-52, -28, -5, 18, 42, 64, 82]); D = np.stack([0 * a, np.sin(a), np.cos(a)], 1); O = np.array([s * .092, t.neck[1] - .005, zs - .085]); p1, _ = T.at(T.rays(np.tile(O, (len(a), 1)), D), .009); low = np.array([[s * .62, 1, 0], [s, .45, 0], [s, -.10, 0], [s * .9, -1, 0]]); p2, _ = T.at(T.rays(np.stack([np.zeros(4), np.full(4, t.neck[1]), zs - np.array([.215, .255, .285, .30])], 1), low), .008); from scipy.interpolate import PchipInterpolator; q = np.concatenate([p1, p2]); u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]; g = G[outer]; S_ = Bvh(g.x, g.f); q = push(S_, PchipInterpolator(u, q)(np.linspace(0, u[-1], 17)), .006); out.append(("prop", ribbon(q, S_, .036, .007, (.5, .5), np.asarray(tint) * 1.15, "people_far")))
    if kind == "badge": # lanyard and card on the outermost garment of the chest
        T = L["top"]; nk = t.neck; z0, z1 = nk[2] - .075 * b.k, nk[2] - .30 * b.k; z = np.linspace(z0, z1, 9); u = (z0 - z) / (z0 - z1); x0 = o.get("x", .012)
        for s in (-1, 1): out.append(("small", T.strip(np.stack([x0 + s * (.070 * (1 - u) ** 1.0 + .003), 0 * z + nk[1], z], 1), .011, .0022, ACC, tint=o.get("tint", (.05, .13, .30)), edge=False).copy()))
        for _, m in out[-2:]: m.uv[:] = atlas.spot("white")
        q, n = T.at(T.rays([[x0, nk[1] + .4, z1 - .040]], (0, -1, 0)), .006); f = unit(n[0] * [1, 1, .25]); r = unit(np.cross(f, (0, 0, 1))); R = np.stack([r, f, np.cross(r, f)], 1); out.append(("small", box((.056, .0016, .086), atlas.spot("white"), WHITE, tex=(1, 1, "card", 0, 2, -1, -1)).move(R, q[0])))
    if kind == "glasses": out.append(("small", glasses(b, P, o.get("tint", (.02, .018, .016)), o.get("wide", 1.0))))
    return out


def on_head(b, P, p): R, o = P.bone("head"); return (np.asarray(p) - b.head["head"]) @ R.T + o


def glasses(b, P, tint, wide=1.0):
    ms = []; eye = {s: b.p[b.group("helper-r-eye" if s > 0 else "helper-l-eye")] for s in (1, -1)}; T = np.linspace(0, 2 * np.pi, 17); hip = []
    for s in (1, -1):
        e = eye[s]; c = np.array([(e[:, 0].max() + e[:, 0].min()) / 2, e[:, 1].max() + .0105, (e[:, 2].max() + e[:, 2].min()) / 2 - .003]); ce = lambda x: np.sign(x) * np.abs(x) ** .62; w, h = .0228 * wide, .0162 * wide; ring = c + np.stack([ce(np.cos(T)) * w + s * .001, -np.abs(np.cos(T)) * .0012 - .0028 * np.clip(s * np.cos(T), 0, 1), ce(np.sin(T)) * h], 1); ms.append(tube(on_head(b, P, ring), .0013, atlas.spot("gloss"), tint, n=5)); a = c + [s * (w + .001), -.003, .007]; ear = np.array([s * (abs(c[0]) + w + .012), c[1] - .098, c[2] + .010]); u = np.linspace(0, 1, 6)[:, None]; tm = a + (ear - a) * u; tm = np.concatenate([tm, ear[None] + [[-s * .002, -.018, -.012]]]); ms.append(tube(on_head(b, P, tm), .0013, atlas.spot("gloss"), tint, n=5)); hip.append(c - [s * (w - .001), 0, -.004])
    u = np.linspace(0, 1, 5)[:, None]; ms.append(tube(on_head(b, P, hip[0] + (hip[1] - hip[0]) * u + np.array([0, .003, .003]) * np.sin(np.pi * u)), .0013, atlas.spot("gloss"), tint, n=5)); return merge(ms)


def kippa(b, P, under, tint=(.16, .20, .42), half=33, back=36, seg=22, rings=6, thick=.007):
    """cap on hair or scalp; under: meshes of the head"""
    m = merge(under); B = Bvh(m.p, m.f); R, o = P.bone("head"); top = b.p[:b.nb, 2].max(); c = on_head(b, P, [[0, b.head["eye.L"][1] - .085, top - .095]])[0]; ax = R @ unit(np.array([0, -np.sin(np.radians(back)), np.cos(np.radians(back))])); F = frame(ax, R @ np.array([1.0, 0, 0])); A = np.linspace(0, 1, rings + 1)[1:]; T = np.linspace(0, 2 * np.pi, seg + 1)[:-1]
    D = np.concatenate([[ax]] + [np.cos(a * np.radians(half)) * F[:, 0] + np.sin(a * np.radians(half)) * (np.cos(T)[:, None] * F[:, 1] + np.sin(T)[:, None] * F[:, 2]) for a in A]); t, _, r = B.rays(c + D * .26, -D, .26); rad = np.where(t >= 0, .26 - r, np.nan); rad = np.where(np.isfinite(rad), rad, np.nanmedian(rad)); q = rad[1:].reshape(rings, seg)
    for _ in range(3): q = np.maximum(q, (np.roll(q, 1, 1) + np.roll(q, -1, 1)) / 2) * .5 + (np.roll(q, 1, 1) + np.roll(q, -1, 1)) * .25; q[1:-1] = q[1:-1] * .5 + (q[2:] + q[:-2]) * .25
    q = q + .0035; rad = np.r_[max(q[0].mean(), rad[0] + .003), q.ravel()]; p = c + D * rad[:, None]; f = [(0, 1 + i, 1 + (i + 1) % seg) for i in range(seg)]; uv = [[.5, .5]] + [[.5 + .47 * a * np.cos(x), .5 + .47 * a * np.sin(x)] for a in A for x in T]
    for k in range(rings - 1):
        for i in range(seg): a, d = 1 + k * seg + i, 1 + k * seg + (i + 1) % seg; f += [(a, a + seg, d + seg), (a, d + seg, d)]
    n0 = len(p); e = 1 + (rings - 1) * seg; p = np.concatenate([p, p[e:e + seg] - D[e:e + seg] * thick]); uv += uv[e:e + seg]
    for i in range(seg): a, d = e + i, e + (i + 1) % seg; f += [(a, n0 + i, n0 + (i + 1) % seg), (a, n0 + (i + 1) % seg, d)]
    m = Mesh(p, np.array(f), atlas.cell("kippa")(np.array(uv)), mat=ACC)
    if (m.n[0] @ ax) < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy(); m.renormal()
    m.c[:, :3] = np.asarray(tint) / .40; m.dome = (c, ax, half, thick); return m


def press(h, cap, dome, gap=.003, rim=.6):
    """hair h under a cap: `gap` below its surface, below its whole thickness at the rim, rising again beside it. dome: middle of the head, axis, half angle and thickness of the cap; rim: degrees that a reduced cap may lack at its edge"""
    c, ax, half, thick = dome; B = Bvh(cap.p, cap.f); t = np.radians(half - rim)
    def seen(q): # distance from the middle, highest one allowed, degrees from the axis
        r = np.linalg.norm(q - c, axis=1); d = (q - c) / r[:, None]; k = np.clip(d @ ax, -1, 1); a = np.degrees(np.arccos(k)); o = k < np.cos(t); e = d.copy(); e[o] = ax * np.cos(t) + unit(d[o] - ax * k[o, None]) * np.sin(t); i, _, R = B.rays(np.tile(c, (len(q), 1)), e, .3)
        return r, np.where((i >= 0) & (a < half + 9), R - gap - (thick + .001 - gap) * smoothstep(half - 2.5, half - .5, a) + np.maximum(0, a - half - 1) * .0035, np.inf), a
    r, lim, a = seen(h.p); h.p = (c + (h.p - c) * np.minimum(1, lim / r)[:, None]).astype(F32); W = np.array([(i, j, 6 - i - j) for i in range(7) for j in range(7 - i)]) / 6
    for _ in range(25): # a triangle that reaches over the rim or stands beside it like a wall: its corners go down until its middle is free too
        f = h.f[(seen(h.p)[2][h.f] < half + 9).any(1)]; r, lim, a = seen(np.einsum("sk,fkc->fsc", W, h.p[f]).reshape(-1, 3)); over = np.maximum(0, r - lim - .0007).reshape(len(f), len(W)).max(1)
        if over.max() <= 0: break
        down = np.zeros(len(h.p)); np.maximum.at(down, f.ravel(), np.repeat(over * 1.02 + 2e-5 * (over > 0), 3)); h.p -= (unit(h.p - c) * down[:, None]).astype(F32)


def split(p, f):
    """points at which two folds of a surface touch are doubled, one for each fold, otherwise the reduction gets stuck there. Around an edge with four triangles those belong together whose normals agree"""
    n = len(f); e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); c = np.arange(3 * n).reshape(-1, 3); a, b = c.T.ravel(), c[:, [1, 2, 0]].T.ravel(); fl = e[:, 0] > e[:, 1]; a, b = np.where(fl, b, a), np.where(fl, a, b); k = np.sort(e, 1); o = np.lexsort(k.T[::-1]); k, a, b, fl = k[o], a[o], b[o], fl[o]
    _, s, c = np.unique(k, axis=0, return_index=True, return_counts=True); two = s[c == 2]; L = [np.c_[a[two], a[two + 1]], np.c_[b[two], b[two + 1]]]; nn = unit(np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]))
    for i, m in zip(s[c > 2], c[c > 2]):
        r = np.arange(i, i + m); u, v = r[fl[r]], r[~fl[r]]
        while len(u) and len(v): d = nn[a[u] // 3] @ nn[a[v] // 3].T; x, y = np.unravel_index(d.argmax(), d.shape); L += [np.c_[a[u[x]], a[v[y]]], np.c_[b[u[x]], b[v[y]]]]; u, v = np.delete(u, x), np.delete(v, y)
    _, i, v = np.unique(pieces(np.concatenate(L), 3 * n), return_index=True, return_inverse=True); return p[f.reshape(-1)[i]], v.reshape(-1, 3).astype(np.int32)


def hemline(x, f, over, step=.0072, soft=.012, band=10):
    """a hem cut out of a grid is ragged: its line is smoothed, its points are spread evenly and the cloth beside it follows, still outside of what is worn below. -> points, lock: one point every `step` stays when the mesh is thinned"""
    way = lambda q: np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([q, q[:1]]), axis=0), axis=1))]; at = lambda q, s, u: np.stack([np.interp(u * s[-1], s, np.r_[q[:, k], q[0, k]]) for k in range(3)], 1)
    def low(v, w): c = np.fft.rfft(v, axis=0); return np.fft.irfft((c.T * np.exp(-2 * (np.pi * np.arange(len(c)) * w) ** 2)).T, len(v), axis=0) # once around, without what is finer than w
    x = np.array(x, float); L = max(loops(f), key=lambda L: way(x[L])[-1]); n = len(L); A = adjacency(len(x), f); dg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)[:, None]; near = np.full(len(x), band); near[L] = 0
    for i in range(1, band): near[(near == band) & (A @ (near == i - 1).astype(float) > 0)] = i
    free = (near > 0) & (near < band)
    for turn in range(4):
        q = x[L]; s = way(q); a = np.arange(n) / n; u = (a + low(s[:-1] / s[-1] - a, 8 / n)) % 1
        if turn == 3: # the last time the point nearest to every mark of an even division goes to that mark
            K = int(round(s[-1] / step)); d = np.abs(s[None, :-1] - np.arange(K)[:, None] * s[-1] / K); i, k = np.unique(np.minimum(d, s[-1] - d).argmin(1), return_index=True); o = np.argsort(k); i, k = i[o], k[o]; i[0] -= n * (i[0] > n / 2); u = np.interp(np.arange(n), np.r_[i[-1] - n, i, i[0] + n], np.r_[k[-1] - K, k, k[0] + K] / K) % 1
        D = np.zeros_like(x); D[L] = at(low(at(q, s, np.arange(1024) / 1024), soft * (1 if turn < 3 else .5) / s[-1]), np.arange(1025) / 1024 * s[-1], u) - q
        for _ in range(60): D[free] = (A @ D / dg)[free]
        x += D
        if turn < 3:
            for g in over: x[near < band] = push(Bvh(g.x, g.f), x[near < band], .0055, .05)
            for _ in range(4): N = normals(x, f); x += N * (np.maximum(0, ((A @ x / dg - x) * N).sum(1)) * np.clip((band - near) / 4, 0, 1) * .7)[:, None] # cloth spans the crease between arm and chest instead of lining it
    w = f[(near[f] < band).all(1)]
    for _ in range(30): # where the cloth was pushed together it lies in small creases: smoothed out
        k = np.unique(w[(unit(np.cross(x[w[:, 1]] - x[w[:, 0]], x[w[:, 2]] - x[w[:, 0]])) * normals(x, f)[w].mean(1)).sum(1) < .6]); k = k[free[k]]
        if not len(k): break
        x[k] += (A @ x / dg - x)[k] * .6
    for g in over: x[free] = push(Bvh(g.x, g.f), x[free], .0045, .05)
    lock = np.zeros(len(x), np.uint8); lock[L[i % n]] = 1; return x, lock


def scarf(t, P, over, style="hijab", mat="people_dress", h=.0085):
    """headscarf. hijab: around the face, over neck and shoulders; wrap: bound to the back, neck and ears free below. Cut from the distance field of head and shoulders, folds in the field"""
    b = t.b; k = b.k; eye = (b.head["eye.L"] + b.head["eye.R"]) / 2; chin = b.tail["jaw"]; nk = t.neck; top = b.p[:b.nb, 2].max(); cy = eye[1] - .085 * k; hi = style == "hijab"; lo = np.array([-.27, eye[1] - .27, (nk[2] - .19) if hi else chin[2] + .0]); up_ = np.array([.27, eye[1] + .10, top + .05]); n = np.ceil((up_ - lo) / h).astype(int); G = np.stack(np.meshgrid(*[np.arange(m) for m in n], indexing="ij"), -1) * h + lo; x, y, z = G[..., 0], G[..., 1], G[..., 2]; F = t.bv.signed(G.reshape(-1, 3), .12).reshape(n).astype(float)
    bun = np.exp(-((y - (cy - .095 * k)) / .05) ** 2 - ((z - (eye[2] + (.0 if hi else .030))) / .050) ** 2 - (x / .06) ** 2); off = .008 + (.003 if hi else .011) * smoothstep(eye[2] + .01, eye[2] + .08, z) + (.020 if hi else .042) * bun; R = F - off
    if hi:
        R = np.where(np.hypot(x, y - nk[1]) > .235, .1, R); a, c = np.array([0, cy + .012, chin[2] + .055]), np.array([0, nk[1] + .012, nk[2] - .035]); R = smin(R, capsule(G, a, c, .076 * k, .100 * k), .035); w = smoothstep(chin[2] + .05, chin[2] - .03, z); s = z * .92 + x * .42 + .10 * np.abs(np.arctan2(x, y - nk[1])) * .3; R = R - w * (.0080 * np.sin(2 * np.pi * s / .046) + .0045 * np.sin(2 * np.pi * (s * 1.7 + x * .5) / .061 + 1.3)); g = smoothstep(eye[2] + .02, eye[2] + .06, z); R = R - g * .0024 * np.sin(2 * np.pi * (z * .6 - y * .8 + x * .3) / .048)
    else: s = z * .75 - y * .66 + x * .22; R = R - .0032 * np.sin(2 * np.pi * s / .030) - .0018 * np.sin(2 * np.pi * (s - .5 * x) / .021 + .7)
    p, f = surface(np.pad(R, 1, constant_values=.1), lo - h, h, relax=2); x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    if hi: zc = (eye[2] + chin[2]) / 2 + .012; q = np.hypot(x / (.0585 * k), (z - zc) / np.where(z > zc, eye[2] + .052 * k - zc, zc - chin[2] + .006)); face = np.where(y > cy + .012, (1 - q) * .055, -.1); r = np.sqrt(x ** 2 + (y - nk[1]) ** 2 + (.95 * (z - nk[2])) ** 2); phi = np.maximum(face, np.where(z < nk[2] + .05, r - (.178 + .030 * np.clip((y - nk[1]) / .1, -1, 1)), -.1))
    else: d = unit(np.array([0, .62, .78])); a = np.array([0, eye[1] - .005, eye[2] + .052 * k]); c = np.array([0, cy - .075, chin[2] + .035]); nn = unit(np.cross((1, 0, 0), a - c)); nn = nn if nn[2] > 0 else -nn; phi = -((p - a) @ nn) - .006 * np.sin(x * 30)
    p, f = split(*clip(p, f, phi, h)[:2]); l = pieces(np.concatenate([f[:, :2], f[:, 1:]]), len(p))[f[:, 0]]; u, f = np.unique(f[l == np.bincount(l).argmax()], return_inverse=True); p, f = p[u], f.reshape(-1, 3).astype(np.int32); i, bc, _ = t.bv.closest(p, .2); fb = b.f[i]; w = b.W[fb[:, 0]] * (1 - bc.sum(1))[:, None] + b.W[fb[:, 1]] * bc[:, :1] + b.W[fb[:, 2]] * bc[:, 1:]; A = adjacency(len(p), f); dg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)[:, None]
    for _ in range(12): w = w * .4 + .6 * (A @ w) / dg
    g = Garment(t, p, f, np.zeros(len(p), int), "top"); g.x = P.skin(p, w)
    for o in over: g.x = push(Bvh(o.x, o.f), g.x, .004, .05)
    for _ in range(2): m = A @ g.x / dg - g.x; g.x = g.x + m * .35
    if hi: g.x, g.lock = hemline(g.x, f, over)
    g.mat = mat; g.style = style; return g


def apron(t):
    """bib and long front panel, one piece, cut from a straight tube around the clothes"""
    zh = t.hip[2]; g = t.skirt(ease=(.017, .020), waist=.335 * t.b.k, length=.47, flare=.015); p = g.p; z = p[:, 2]; wb = zh + .085; th = np.degrees(np.abs(np.arctan2(p[:, 0], p[:, 1] - t.hip[1] + .02))); bib = np.interp(z, [wb, wb + .05, zh + .335 * t.b.k], [.175, .125, .105]); a = np.where(z > wb, (np.abs(p[:, 0]) - bib) * 1.0, (th - 98) * .003); a = np.where((z > wb) & (p[:, 1] < t.hip[1]), .05, a); q, f, _ = clip(p, g.f, a, t.h); r = Garment(t, q, f, np.zeros(len(q), int), "top"); r.wb = wb; r.hem = q[:, 2] - .47; r.top_ = zh + .335 * t.b.k; return r


def lay(L, o, d, off=.004, step=(0, 0, 0), tries=9):
    """a point on a garment; when the ray misses (neckline, open front) the start moves on by `step`"""
    for k in range(tries):
        h = L.rays([np.asarray(o, float) + np.asarray(step, float) * k], d)
        if h[0][0] >= 0: return L.at(h, off)[0][0]
    return L.at(L.near([np.asarray(o, float) + unit(np.asarray(d, float)) * .45]), off)[0][0]


def apron_parts(t, g, L, P, tint=1.0):
    """neck strap and tie"""
    out = []; T = Lay(g); nk = t.neck; b = t.b; k = b.k; S = L.get("layer", L["top"]); z = g.top_ - .014; side = []
    for s in (1, -1): side.append([lay(T, (s * .094, .5, z), (0, -1, 0), .003, (-s * .004, 0, -.004))] + [lay(S, (s * x, .5, zz), (0, -1, 0), .005, (s * .006, 0, -.006)) for x, zz in ((.092, g.top_ + .045), (.092, nk[2] - .085 * k))] + [lay(S, (s * .090, nk[1] + .004, nk[2] + .25), (0, 0, -1), .005, (s * .006, 0, 0)), lay(S, (s * .066, -.5, nk[2] - .012), (0, 1, 0), .005, (0, 0, -.008))])
    path = np.array(side[0] + [lay(S, (0, -.5, nk[2] - .020), (0, 1, 0), .005, (0, 0, -.008))] + side[1][::-1]); u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]; from scipy.interpolate import PchipInterpolator
    q = PchipInterpolator(u, path)(np.linspace(0, u[-1], 33)); q[1:-1] = push(Bvh(S.g.x, S.g.f), q, .004)[1:-1]; m = ribbon(q, Bvh(S.g.x, S.g.f), .020, .0030, (0, 0), (1, 1, 1), g.mat); m.uv = np.stack([m.p[:, 0], m.p[:, 2]], 1).astype(F32); m.w = m.f.copy(); out.append(("small", m)); out.append(("small", S.ring((0, nk[1] - .01, g.wb + .004), (0, .05, 1), (0, -1, 0), (-.012, -.012, .012, .012), (.001, .005, .005, .001), g.mat, n=26, span=(-112, 112)))); return out


def helmet(b, P, tint=(.035, .037, .042), n=28, rows=12, strap=(13, 5)):
    """town helmet of a scooter rider: shell with a short peak, and a strap; .coarse: the same for the middle distance"""
    eye = b.head["eye.L"] * [0, 1, 1]; top = b.p[:b.nb, 2].max(); c = np.array([0, eye[1] - .082, eye[2] + .030]); r = np.array([.094, .118, top - c[2] + .024]); U, V = np.linspace(0, 2 * np.pi, n + 1)[:-1], np.linspace(0, 1, rows + 1)[1:]; pts = [c + [0, 0, r[2]]]; face = smoothstep(.20, .50, np.cos(U - np.pi / 2))
    for v in V: a = np.radians(100) * v * (1 - .14 * face * smoothstep(.80, 1.0, v)); pts += list(c + np.stack([np.sin(a) * np.cos(U) * r[0], np.sin(a) * np.sin(U) * r[1], np.cos(a) * r[2] * np.ones(n)], 1))
    e = 1 + (rows - 1) * n; pts += [c + (np.array(q) - c) * [.90, .92, 1] + [0, 0, .002] for q in pts[e:e + n]]; f = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)]
    for k in range(rows):
        for i in range(n): a, d = 1 + k * n + i, 1 + k * n + (i + 1) % n; f += [(a, a + n, d + n), (a, d + n, d)]
    m = Mesh(on_head(b, P, np.array(pts)), np.array(f), np.tile(atlas.spot("white"), (len(pts), 1)), mat=ACC); m.c[:, :3] = tint
    if m.n[0] @ (P.bone("head")[0] @ np.array([0, 0, 1.0])) < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy(); m.renormal()
    chin = b.tail["jaw"]; ms = [m]; u = np.linspace(-1, 1, strap[0])[:, None]; path = np.concatenate([u * [.080, 0, 0]], 1) + np.array([0, chin[1] - .045, chin[2] - .008]) + (np.abs(u) ** 2.2) * np.array([0, -.004, eye[2] - chin[2] + .010]); path = push(t_bv(b), path, .003); ms.append(tube(on_head(b, P, path), .008, atlas.spot("white"), (.02, .02, .022), n=strap[1], flat=.2)); m = merge(ms)
    if rows > 5: m.coarse = helmet(b, P, tint, 14, 5, (7, 3))
    return m


def t_bv(b): return Bvh(b.p[:b.nb], b.f)
