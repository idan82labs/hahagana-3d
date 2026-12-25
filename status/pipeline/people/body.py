"""Bodies: MakeHuman base mesh and morphs (CC0 data, see fetch.py), joints, skinning, and a posing system with targets for hands and feet.

    b = Body(sex="m", age=42, weight=.6, muscle=.55, height=1.78, face={"nose/nose-hump-incr": .4})
    P = Pose(b, STAND | {...}); P.points()          # all points of the base mesh (helpers included) in the pose
    P.frames(36)                                    # the way from the rest pose to the pose, for the cloth
Own code; only the numbers of the mesh, targets, rig and weights are read. Frame: metres, z up, front +y, the figure's right at +x.
"""
import gzip, json
import numpy as np
from kit import MH, TMP, F32, unit, smoothstep

_c = {}
def _json(p):
    if p not in _c: _c[p] = json.loads((MH / p).read_text())
    return _c[p]


def base():
    """points (dm, original axes), quads of the body, texture coordinates per corner, vertex groups"""
    f = TMP / "cache/base.npz"
    if not f.exists():
        v, t, F, T, g, G = [], [], [], [], "", []
        for l in (MH / "3dobjs/base.obj").read_text().splitlines():
            if l.startswith("v "): v.append([float(x) for x in l.split()[1:4]])
            elif l.startswith("vt "): t.append([float(x) for x in l.split()[1:3]])
            elif l.startswith("g "): g = l[2:].strip()
            elif l.startswith("f ") and not g.startswith("joint"):
                q = [[int(y) for y in x.split("/")[:2]] for x in l.split()[1:]]; q = q + [q[-1]] if len(q) == 3 else q; F.append([a[0] - 1 for a in q]); T.append([a[1] - 1 for a in q]); G.append(g)
        n = sorted(set(G)); f.parent.mkdir(parents=True, exist_ok=True); np.savez(f, v=np.array(v, F32), t=np.array(t, F32), F=np.array(F, np.int32), T=np.array(T, np.int32), G=np.array([n.index(x) for x in G], np.int16), names=np.array(n))
    d = np.load(f); return {k: d[k] for k in d.files}


def target(name):
    f = TMP / "cache/targets" / (name.replace("/", "__") + ".npz")
    if not f.exists():
        p = MH / "targets" / (name + ".target.gz")
        if not p.exists(): f.parent.mkdir(parents=True, exist_ok=True); np.savez(f, i=np.zeros(0, np.int32), d=np.zeros((0, 3), F32)); return np.zeros(0, np.int32), np.zeros((0, 3), F32)
        a = np.array(" ".join(l for l in gzip.decompress(p.read_bytes()).decode().splitlines() if l and l[0] != "#").split(), np.float64).reshape(-1, 4); f.parent.mkdir(parents=True, exist_ok=True); np.savez(f, i=a[:, 0].astype(np.int32), d=a[:, 1:].astype(F32))
    d = np.load(f); return d["i"], d["d"]


def tri3(x, lo, mid, hi): return [(n, w) for n, w in ((lo, max(0, 1 - 2 * x)), (mid, 1 - abs(2 * x - 1)), (hi, max(0, 2 * x - 1))) if w > 1e-4]


class Body:
    def __init__(s, sex="f", age=30, weight=.5, muscle=.5, height=1.65, proportions=.75, race=None, cup=.5, face=None):
        """age in years, weight and muscle 0..1 (.5 average), height in metres, race: shares of caucasian / african / asian, face: detail targets -> amount"""
        B = base(); v = B["v"].copy(); g = [("male" if sex == "m" else "female", 1.0)]; a = [("young", 1.0)] if age <= 25 else [("young", 1 - (age - 25) / 65), ("old", (age - 25) / 65)]; race = race or {"caucasian": 1.0}; M = tri3(muscle, "minmuscle", "averagemuscle", "maxmuscle"); W = tri3(weight, "minweight", "averageweight", "maxweight"); h = .5 + (height - (1.76 if sex == "m" else 1.63)) * 2.2; tot = {}
        def put(n, w): tot[n] = tot.get(n, 0) + w
        for G, wg in g:
            for A, wa in a:
                for R, wr in race.items(): put(f"macrodetails/{R}-{G}-{A}", wg * wa * wr)
                for m, wm in M:
                    for w, ww in W:
                        k = wg * wa * wm * ww; put(f"macrodetails/universal-{G}-{A}-{m}-{w}", k)
                        if h > .5: put(f"macrodetails/height/{G}-{A}-{m}-{w}-maxheight", k * min(1, 2 * h - 1))
                        if h < .5: put(f"macrodetails/height/{G}-{A}-{m}-{w}-minheight", k * min(1, 1 - 2 * h))
                        if proportions > .5: put(f"macrodetails/proportions/{G}-{A}-{m}-{w}-idealproportions", k * (2 * proportions - 1))
                        if sex == "f" and cup != .5: put(f"breast/{G}-{A}-{m}-{w}-{'max' if cup > .5 else 'min'}cup-averagefirmness", k * abs(2 * cup - 1))
        for n, w in (face or {}).items(): put(n, w)
        for n, w in tot.items(): i, d = target(n); v[i] += d * w
        s.spec = dict(sex=sex, age=age); q = np.stack([-v[:, 0], v[:, 2], v[:, 1]], 1) * .1; nb = 13380; s.k = height / (q[:nb, 2].max() - q[:nb, 2].min()); q *= s.k; q[:, 2] -= q[:nb, 2].min(); s.p = q.astype(np.float64); s.B = B; s.nb = nb
        s.quads = B["F"][B["G"] == list(B["names"]).index("body")]; s.quv = B["T"][B["G"] == list(B["names"]).index("body")]; s.uv = B["t"]; s.f = np.concatenate([s.quads[:, [0, 1, 2]], s.quads[:, [0, 2, 3]]]); s.fw = np.concatenate([s.quv[:, [0, 1, 2]], s.quv[:, [0, 2, 3]]]); ok = (s.f[:, 0] != s.f[:, 1]) & (s.f[:, 1] != s.f[:, 2]) & (s.f[:, 2] != s.f[:, 0]); s.f, s.fw = s.f[ok], s.fw[ok]
        # joints
        R = _json("rigs/standard/rig.default.json"); gr = _json("mesh_metadata/basemesh_vertex_groups.json"); ids = lambda n: np.concatenate([np.arange(a, b + 1) for a, b in gr[n]])
        def at(j):
            if j["strategy"] == "CUBE": return s.p[ids(j["cube_name"])].mean(0)
            return s.p[j["vertex_index"]] if j["strategy"] == "VERTEX" else s.p[j["vertex_indices"]].mean(0)
        left = dict(R); s.names = []; s.parent = {}
        while left:
            for n in list(left):
                if not left[n]["parent"] or left[n]["parent"] in s.names: s.names.append(n); s.parent[n] = left.pop(n)["parent"] or None
        s.idx = {n: i for i, n in enumerate(s.names)}; s.head = {n: at(R[n]["head"]) for n in s.names}; s.tail = {n: at(R[n]["tail"]) for n in s.names}; s.group = lambda n: ids(n)
        f = TMP / "cache/weights.npy"
        if not f.exists():
            w = np.zeros((len(B["v"]), len(s.names)), F32)
            for n, l in _json("rigs/standard/weights.default.json")["weights"].items():
                if n in s.idx and len(l): l = np.array(l); w[l[:, 0].astype(int), s.idx[n]] = l[:, 1]
            w[w.sum(1) == 0, s.idx["root"]] = 1; np.save(f, w / w.sum(1, keepdims=True)); (TMP / "cache/weights.json").write_text(json.dumps(s.names))
        from scipy.sparse import csr_matrix
        s.W = np.load(f); s.Ws = csr_matrix(s.W); assert json.loads((TMP / "cache/weights.json").read_text()) == s.names

    def attach(s, idx, bary=None): return s.W[idx] if bary is None else np.einsum("ij,ijk->ik", bary, s.W[idx])


# ================================================================ rotations
def rot(axis, deg):
    a = unit(np.asarray(axis, float)); t = np.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
def frame(u, a): u = unit(u); a = unit(np.asarray(a, float) - u * np.dot(u, a)); return np.stack([u, a, np.cross(u, a)], 1)
def swing(u, v):
    u, v = unit(u), unit(v); c = np.cross(u, v); s = np.linalg.norm(c)
    if s < 1e-8: return np.eye(3) if np.dot(u, v) > 0 else rot(np.cross(u, (1, .3, .2)), 180)
    return rot(c, np.degrees(np.arctan2(s, np.dot(u, v))))
def quat(R):
    t = np.trace(R)
    if t > 0: r = np.sqrt(1 + t) * 2; q = [r / 4, (R[2, 1] - R[1, 2]) / r, (R[0, 2] - R[2, 0]) / r, (R[1, 0] - R[0, 1]) / r]
    else:
        i = int(np.argmax(np.diag(R))); j, k = (i + 1) % 3, (i + 2) % 3; r = np.sqrt(max(1e-12, 1 + R[i, i] - R[j, j] - R[k, k])) * 2; q = [0] * 4; q[0] = (R[k, j] - R[j, k]) / r; q[1 + i] = r / 4; q[1 + j] = (R[j, i] + R[i, j]) / r; q[1 + k] = (R[k, i] + R[i, k]) / r
    q = np.array(q); return q if q[0] >= 0 else -q
def turn(R, t):
    """the same rotation, only the share t of its angle"""
    q = quat(R); a = 2 * np.degrees(np.arctan2(np.linalg.norm(q[1:]), q[0])); return np.eye(3) if a < 1e-6 else rot(q[1:], a * t)
def twist_of(R, axis): q = quat(R); return 2 * np.degrees(np.arctan2(np.dot(q[1:], unit(axis)), q[0]))


# ================================================================ poses
RELAXED = dict(curl=(18, 28, 14), spread=2, thumb=(0, 12, 10))
HANDS = { # per finger index..little: bend of the three joints in degrees; thumb: opposition, bend of the middle and last joint
    "relaxed": RELAXED, "flat": dict(curl=(4, 6, 4), spread=3, thumb=(-8, 4, 4)), "fist": dict(curl=(72, 88, 45), spread=0, thumb=(38, 38, 40)), "soft": dict(curl=(32, 42, 22), spread=1, thumb=(8, 16, 14)),
    "grip": dict(curl=(52, 62, 34), spread=0, thumb=(34, 26, 24)), "cup": dict(curl=(34, 46, 26), spread=2, thumb=(36, 16, 18)), "phone": dict(curl=(16, 58, 34), spread=1, thumb=(10, 16, 34)), "type": dict(curl=(16, 38, 20), spread=4, thumb=(6, 10, 14)),
    "pocket": dict(curl=(20, 30, 16), spread=0, thumb=(14, 12, 12)), "point": dict(curl=(48, 60, 30), first=(8, 14, 8), spread=0, thumb=(24, 26, 22)), "handle": dict(curl=(66, 74, 38), spread=0, thumb=(30, 26, 24))}


class Pose:
    """pose: pelvis (forward tilt, right side up, turn to the left), spine, neck, head: the same three angles in degrees relative to what carries them; hip (x, y): place of the pelvis, seat: height of a chair or None;
    feet: side -> (x, y, z, heading, heel up) of the ankle's place on the ground; knees: side -> direction; hands: side -> dict(at, fingers, palm, elbow, hold, rel 'world' | 'chest' | 'hip', rest: height of the table the fingers lie on)"""
    def __init__(s, b, pose, sole=.0):
        s.b, s.d, s.sole = b, pose, sole; s.lift = .09 * b.k; s.W, s.P = {}, {}; s.solve()
        if pose.get("seat") is not None:
            w = sum(b.W[:b.nb, b.idx[n]] for n in ("root", "spine05", "pelvis.L", "pelvis.R", "upperleg01.L", "upperleg01.R", "upperleg02.L", "upperleg02.R")); i = np.flatnonzero(w > .6)
            for _ in range(2): q = s.points()[i]; s.lift += pose["seat"] - pose.get("press", .010) - q[:, 2].min(); s.solve()

    def carry(s, n):
        """place and rotation a bone gets from its parent"""
        p = s.b.parent[n]; R, o = s.W[p], s.P[p]; return R, o + R @ (s.b.head[n] - s.b.head[p])
    def put(s, n, R): s.P[n] = s.carry(n)[1] if s.b.parent[n] else s.P[n]; s.W[n] = R

    def solve(s):
        s.W, s.P = {}, {} # every bone anew: those of the face hang on the head
        b, d = s.b, s.d; E = lambda a: rot((0, 0, 1), a[2]) @ rot((0, 1, 0), -a[1]) @ rot((1, 0, 0), -a[0]); hipx, hipy = d.get("hip", (0, 0)); pel = E(d.get("pelvis", (0, 0, 0))); mid = (b.head["upperleg01.L"] + b.head["upperleg01.R"]) / 2; z = d.get("z", mid[2]); feet = d["feet"]
        def ankle(k):
            x, y, fz, hd, up = feet[k]; F = rot((0, 0, 1), hd) @ rot((1, 0, 0), -up); a0 = b.head[f"foot.{k}"]; ball = b.head[f"toe2-1.{k}"]; R0 = rot((0, 0, 1), 0); piv = np.array([ball[0], ball[1], -s.sole]) if up >= 0 else np.array([a0[0], a0[1] - .052 * b.k, -s.sole]); return np.array([x, y, fz + s.sole]) + rot((0, 0, 1), hd) @ (piv - [a0[0], a0[1], -s.sole]) + F @ (a0 - piv) - [0, 0, s.sole], F
        A = {k: ankle(k) for k in "LR"}
        def legs(z):
            r = b.head["root"]; s.W["root"] = pel; s.P["root"] = np.array([hipx, hipy, z]) + pel @ (r - mid); return {k: s.P["root"] + pel @ (b.head[f"upperleg01.{k}"] - r) for k in "LR"}
        if d.get("seat") is None and "z" not in d: # as high as the longer reaching leg allows
            z = 9
            for k in "LR":
                H = legs(0)[k]; L = np.linalg.norm(b.head[f"lowerleg01.{k}"] - b.head[f"upperleg01.{k}"]) + np.linalg.norm(b.head[f"foot.{k}"] - b.head[f"lowerleg01.{k}"]); a = A[k][0]; r2 = (L * d.get("reach", {}).get(k, .994)) ** 2 - (H[0] - a[0]) ** 2 - (H[1] - a[1]) ** 2; z = min(z, a[2] + np.sqrt(max(r2, .01)) - H[2])
        if d.get("seat") is not None: z = d["seat"] + s.lift
        H = legs(z)
        def chain(names, ang, share):
            for n, q in zip(names, share): R = s.carry(n)[0]; s.put(n, R @ E([x * q for x in ang]))
        chain(["spine05", "spine04", "spine03", "spine02", "spine01"], d.get("spine", (0, 0, 0)), [.12, .22, .26, .24, .16])
        for k in "LR": # legs
            s.put(f"pelvis.{k}", s.carry(f"pelvis.{k}")[0]); h, a = s.carry(f"upperleg01.{k}")[1], A[k][0]; F = A[k][1]; h0, k0, a0 = b.head[f"upperleg01.{k}"], b.head[f"lowerleg01.{k}"], b.head[f"foot.{k}"]; toe0 = b.head[f"toe2-1.{k}"] - a0; toe0[2] = 0; l1, l2 = np.linalg.norm(k0 - h0), np.linalg.norm(a0 - k0); kd = np.asarray(d.get("knees", {}).get(k, rot((0, 0, 1), feet[k][3] * .8) @ np.array([0, 1, .0])), float)
            v = a - h; D = min(np.linalg.norm(v), (l1 + l2) * .9995); v = unit(v); al = (l1 * l1 - l2 * l2 + D * D) / (2 * D); q = unit(kd - v * np.dot(kd, v)); K = h + v * al + q * np.sqrt(max(l1 * l1 - al * al, 0)); a = h + v * D; u1, f1 = unit(K - h), unit(a - K); u0, f0 = unit(k0 - h0), unit(a0 - k0); ax0 = np.cross(u0, -toe0); ax1 = np.cross(u1, -(q - u1 * np.dot(q, u1))) if abs(np.dot(q, u1)) < .97 else np.cross(-v, u1)
            Ru = frame(u1, ax1) @ frame(u0, ax0).T; Rf = frame(f1, ax1) @ frame(f0, ax0).T; par = s.carry(f"upperleg01.{k}")[0]; Rs = swing(par @ u0, u1) @ par; tw = twist_of(Ru @ Rs.T, u1); s.put(f"upperleg01.{k}", rot(u1, tw * .35) @ Rs); s.put(f"upperleg02.{k}", Ru); s.put(f"lowerleg01.{k}", Rf); s.put(f"lowerleg02.{k}", Rf)
            hd, upa = feet[k][3], feet[k][4]; s.put(f"foot.{k}", rot((0, 0, 1), hd) @ rot((1, 0, 0), -upa)); flat = rot((0, 0, 1), hd) @ rot((1, 0, 0), -min(upa, 0) - max(upa, 0) * .12)
            for n in b.names:
                if n.startswith("toe") and n.endswith(k): s.put(n, flat if n.split("-")[1][0] == "1" else s.carry(n)[0])
        chain(["neck01", "neck02", "neck03", "head"], d.get("neck", (0, 0, 0)), [.22, .22, .2, .36])
        for k in "LR": s.arm(k, d["hands"][k])
        gz = d.get("gaze", (0, 0))
        for n in b.names:
            if n in s.W: continue
            R = s.carry(n)[0]; s.put(n, R @ E((gz[0], 0, gz[1])) if n.startswith("eye.") else R)

    def arm(s, k, h):
        b = s.b; sg = -1 if k == "L" else 1; h = {**dict(hold="relaxed", rel="world"), **h}; f = np.eye(3); o = np.zeros(3)
        if h["rel"] == "chest": f, o = s.W["spine01"], s.P["spine01"]
        if h["rel"] == "hip": f, o = s.W["root"], s.P["root"]
        at = h["at"]; T = o + f @ np.array([at[0], at[1], 0 if at[2] is None else at[2]], float); el = f @ np.asarray(h.get("elbow", (sg * .5, -.8, -.4)), float); cl = f"clavicle.{k}"; s.put(cl, s.carry(cl)[0]); sh = f"shoulder01.{k}"; s.put(sh, s.carry(sh)[0]); S = s.carry(f"upperarm01.{k}")[1]
        T[2] = S[2] - .5 if at[2] is None else T[2]; up = np.degrees(np.arccos(np.clip(np.dot(unit(T - S), (0, 0, -1)), -1, 1))); fw = np.dot(unit(T - S), s.W["spine01"][:, 1]); lift = (up - 45) * .17 + h.get("shrug", 0); Rc = rot(s.W["spine01"][:, 1], -sg * lift) @ rot((0, 0, 1), sg * max(0, fw) * h.get("reach", 7)); s.W[cl] = Rc @ s.W[cl]; s.put(sh, Rc @ s.carry(sh)[0]); S = s.carry(f"upperarm01.{k}")[1]
        S0, E0, H0 = b.head[f"upperarm01.{k}"], b.head[f"lowerarm01.{k}"], b.head[f"wrist.{k}"]; l1, l2 = np.linalg.norm(E0 - S0), np.linalg.norm(H0 - E0)
        if at[2] is None: T[2] = S[2] - np.sqrt(max(((l1 + l2) * h.get("straight", .972)) ** 2 - (T[0] - S[0]) ** 2 - (T[1] - S[1]) ** 2, .01)) # an arm that simply hangs
        v = T - S; D = np.clip(np.linalg.norm(v), abs(l1 - l2) + .02, (l1 + l2) * .998); v = unit(v); al = (l1 * l1 - l2 * l2 + D * D) / (2 * D); q = unit(el - v * np.dot(el, v)); K = S + v * al + q * np.sqrt(max(l1 * l1 - al * al, 0)); T = S + v * D; u1, f1 = unit(K - S), unit(T - K); u0, f0 = unit(E0 - S0), unit(H0 - E0); a0, a1 = np.cross(u0, f0), np.cross(u1, f1)
        if np.linalg.norm(a1) < .02: a1 = np.cross(-q, u1) * -1
        Ru = frame(u1, a1) @ frame(u0, a0).T; Rf = frame(f1, a1) @ frame(f0, a0).T; par = s.carry(f"upperarm01.{k}")[0]; Rs = swing(par @ u0, u1) @ par; tw = twist_of(Ru @ Rs.T, u1); s.put(f"upperarm01.{k}", rot(u1, tw * .4) @ Rs); s.put(f"upperarm02.{k}", Ru)
        n0, h0 = s.palm(k)
        if "fingers" in h: Rh = frame(f @ np.asarray(h["fingers"], float), f @ np.asarray(h["palm"], float)) @ frame(h0, n0).T
        else: Rh = rot(f1, h.get("pron", 0)) @ Rf @ rot(np.cross(h0, n0), h.get("bend", 0))
        tw = twist_of(Rh @ Rf.T, f1); s.twist = getattr(s, "twist", {}); s.twist[k] = tw; s.put(f"lowerarm01.{k}", rot(f1, tw * .25) @ Rf); s.put(f"lowerarm02.{k}", rot(f1, tw * .7) @ Rf); s.put(f"wrist.{k}", Rh)
        H = h["hold"]; H = HANDS[H] if isinstance(H, str) else H; pa = Rh @ n0
        for i in range(1, 5): m = f"metacarpal{i}.{k}"; s.put(m, s.carry(m)[0])
        for i in range(2, 6):
            c = H.get("first", H["curl"]) if i == 2 else H["curl"]; d0 = unit(b.tail[f"finger{i}-1.{k}"] - b.head[f"finger{i}-1.{k}"]); ax = unit(np.cross(d0, n0)); fan = (i - 3.4) * H.get("spread", 2) * sg; q = 1 + (i - 2) * .06
            if "rest" in h: q *= s.lay(k, i, rot(n0, -fan), ax, [a * q for a in c], h["rest"])
            for j in range(3): n = f"finger{i}-{j + 1}.{k}"; R = s.carry(n)[0]; s.put(n, R @ (rot(n0, -fan) if j == 0 else np.eye(3)) @ rot(ax, c[j] * q))
        op, t1, t2 = H["thumb"]; n = f"finger1-1.{k}"; d0 = unit(b.tail[n] - b.head[n]); little = unit(b.head[f"finger5-1.{k}"] - b.head[n]); Rt = rot(np.cross(d0, unit(n0 * .8 + little * .4)), op)
        for up_ in range(0, 73, 6) if "rest" in h else (0,): # beside the palm, as far up as the table asks
            s.put(n, s.carry(n)[0] @ rot(np.cross(d0, -n0), up_) @ Rt); low = 9.0
            for j, a in ((2, t1), (3, t2)): m = f"finger1-{j}.{k}"; dj = unit(b.tail[m] - b.head[m]); s.put(m, s.carry(m)[0] @ rot(np.cross(dj, little), a)); low = min(low, s.P[m][2] - .009, (s.P[m] + s.W[m] @ (b.tail[m] - b.head[m]))[2] - .0075)
            if low >= h.get("rest", 0): break

    def lay(s, k, i, fan, ax, c, z):
        """how far a finger may bend until it meets the table or the keys at height z: share of its curl, below 0 it is stretched"""
        b = s.b; J = [f"finger{i}-{j}.{k}" for j in (1, 2, 3)]; R0, o = s.carry(J[0]); at = [b.head[J[1]] - b.head[J[0]], b.head[J[2]] - b.head[J[1]], b.tail[J[2]] - b.head[J[2]]]; lo, hi = -.6, 1.0
        def low(t):
            R, p, m = R0 @ fan, o, 9.0
            for a, d, r in zip(c, at, (.0085, .0075, .0065)): R = R @ rot(ax, a * t); p = p + R @ d; m = min(m, p[2] - r)
            return m
        if low(hi) >= z: return hi
        for _ in range(12): m = (lo + hi) / 2; lo, hi = (m, hi) if low(m) >= z else (lo, m)
        return lo

    def palm(s, k):
        """direction out of the palm and along the hand in the rest pose"""
        b = s.b; w, i, p, t = b.head[f"wrist.{k}"], b.head[f"finger2-1.{k}"], b.head[f"finger5-1.{k}"], b.tail[f"finger1-3.{k}"]; n = unit(np.cross(i - w, p - w)); n = n if np.dot(t - (w + i + p) / 3, n) > 0 else -n; return n, unit((b.head[f"finger3-1.{k}"] + b.head[f"finger4-1.{k}"]) / 2 - w)

    def matrices(s, t=1.0):
        """per bone rotation and offset; t < 1: on the way from the rest pose"""
        b = s.b; R = np.empty((len(b.names), 3, 3)); T = np.empty((len(b.names), 3))
        if t >= 1:
            for i, n in enumerate(b.names): R[i] = s.W[n]; T[i] = s.P[n] - s.W[n] @ b.head[n]
            return R, T
        if not hasattr(s, "loc"): s.loc = {n: quat(s.W[n] if not b.parent[n] else s.W[b.parent[n]].T @ s.W[n]) for n in b.names}
        W, P = {}, {}
        for i, n in enumerate(b.names):
            q = s.loc[n]; a = 2 * np.degrees(np.arctan2(np.linalg.norm(q[1:]), q[0])); r = rot(q[1:], a * t) if a > 1e-6 else np.eye(3); p = b.parent[n]
            if p: W[n] = W[p] @ r; P[n] = P[p] + W[p] @ (b.head[n] - b.head[p])
            else: W[n] = r; P[n] = b.head[n] * (1 - t) + s.P[n] * t
            R[i] = W[n]; T[i] = P[n] - W[n] @ b.head[n]
        return R, T
    def skin(s, p, w, t=1.0):
        """points with weights (n, bones) in the pose"""
        from scipy.sparse import csr_matrix, issparse
        R, T = s.matrices(t); w = w if issparse(w) else csr_matrix(w); q = w @ np.concatenate([R.reshape(-1, 9), T], 1); return np.einsum("nij,nj->ni", q[:, :9].reshape(-1, 3, 3), p) + q[:, 9:]
    def points(s, t=1.0): return s.skin(s.b.p, s.b.Ws, t)
    def frames(s, K, p=None, w=None):
        from scipy.sparse import csr_matrix
        p, w = (s.b.p[:s.b.nb], s.b.Ws[:s.b.nb]) if p is None else (p, csr_matrix(w)); return np.stack([s.skin(p, w, float(smoothstep(0, 1, i / (K - 1)))) for i in range(K)]).astype(F32)
    def bone(s, n): return s.W[n], s.P[n]


STAND = dict(pelvis=(0, 0, 0), spine=(0, 0, 0), neck=(0, 0, 0), hip=(0, 0), feet={"L": (-.10, .10, 0, 8, 0), "R": (.10, .10, 0, -8, 0)}, hands={"L": dict(at=(-.26, .02, .84), elbow=(-.35, -.9, 0), pron=0), "R": dict(at=(.26, .02, .84), elbow=(.35, -.9, 0), pron=0)})


# ================================================================ parts that are bound to the base mesh (hair, shoes, eyebrows of the CC0 packs)
def bound(b, folder):
    """mesh of a .mhclo part fitted to a body: points (rest pose), quads or triangles, uv, uv indices, weights"""
    from pathlib import Path
    folder = Path(folder); c = next(folder.glob("*.mhclo")); f = TMP / "cache/parts" / (folder.name + ".npz")
    if not f.exists():
        obj, sc, rows, on = None, {}, [], False
        for l in c.read_text(errors="replace").splitlines():
            q = l.split()
            if not q: continue
            if q[0] == "obj_file": obj = q[1]
            elif q[0] in ("x_scale", "y_scale", "z_scale"): sc[q[0][0]] = [float(x) for x in q[1:4]]
            elif q[0] == "verts": on = True
            elif q[0].startswith("delete"): on = False
            elif on and (q[0][0].isdigit() or q[0][0] == "-") and len(q) in (1, 9): rows.append([int(q[0])] * 3 + [1, 0, 0, 0, 0, 0] if len(q) == 1 else [int(x) for x in q[:3]] + [float(x) for x in q[3:9]])
        T, F, W = [], [], []
        for l in (folder / obj).read_text(errors="replace").splitlines():
            if l.startswith("vt "): T.append([float(x) for x in l.split()[1:3]])
            elif l.startswith("f "):
                q = [[int(y or 0) for y in x.split("/")[:2]] for x in l.split()[1:]]
                for k in range(1, len(q) - 1): F.append([q[0][0] - 1, q[k][0] - 1, q[k + 1][0] - 1]); W.append([q[0][1] - 1, q[k][1] - 1, q[k + 1][1] - 1])
        rows = np.array(rows, float); f.parent.mkdir(parents=True, exist_ok=True); np.savez(f, i=rows[:, :3].astype(np.int32), w=rows[:, 3:6], o=rows[:, 6:9], F=np.array(F, np.int32), W=np.array(W, np.int32), T=np.array(T, F32), s=np.array([sc.get(a, [0, 0, 0]) for a in "xyz"]))
    d = np.load(f); m = np.stack([-b.p[:, 0], b.p[:, 2], b.p[:, 1]], 1) * 10; sc = [abs(m[int(a), k] - m[int(c_), k]) / d_ if d_ else 1 for k, (a, c_, d_) in enumerate(d["s"])]; q = np.einsum("nk,nkj->nj", d["w"], m[d["i"]]) + d["o"] * sc; p = np.stack([-q[:, 0], q[:, 2], q[:, 1]], 1) * .1
    w = np.clip(d["w"], 0, 1); w /= np.maximum(w.sum(1, keepdims=True), 1e-9); return p, d["F"], d["T"], d["W"], np.einsum("nk,nkb->nb", w, b.W[d["i"]])


def hidden(b, folder):
    """points of the body that the part covers (delete list of the .mhclo), on both feet"""
    from pathlib import Path
    q = next(Path(folder).glob("*.mhclo")).read_text(errors="replace").split("delete_verts", 1)[1:]; h = np.zeros(len(b.p), bool); t = " ".join(l for l in (q[0] if q else "").splitlines() if l[:1].isdigit()).split(); i = 0
    while i < len(t):
        if i + 2 < len(t) and t[i + 1] == "-": h[int(t[i]):int(t[i + 2]) + 1] = True; i += 3
        else: h[int(t[i])] = True; i += 1
    return h[:b.nb]
