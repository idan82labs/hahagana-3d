"""Parts of an envelope by rules, on top of building/facade_lib.py: stone or metal cladding with real joints, deep windows, doors, balconies, soffits, copings.

Everything is described on a Run (s along the wall, d = depth behind its outer line, z up; outside on the right of a -> b), as in facade_lib. Nothing here knows a building: sizes come
from the plan, materials from building.json → style (class Look)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "building"))
from facade_lib import *  # noqa: F401,F403,E402
import facade_lib as fl  # noqa: E402
from plans import HOME, OWN, ROOT, WORK, building, ceiling, level, levels, load_level, plans, read, same, style  # noqa: E402,F401
from shapely.geometry import LineString, Point, Polygon, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

LIB = read("data/materials.json", {}) or json.loads((HOME / "data/materials.json").read_text()); LIB = LIB.get("materials", LIB)      # library and the building's own ones, joined by the driver
PLAIN = {"stone_beige_slabs": "stone_beige"}                              # pictures with joints of their own → the same stone without them: here every joint is built
SURE = .012                                                              # depth of the dark plane behind the joints of a cladding


def safely(what, f, *a, other=None):
    """what the rules cannot build is left out with a note, or `other` stands in for it: never a stop"""
    try: return f(*a)
    except Exception as e:
        problem(f"{what}: {'plain instead' if other else 'left out'}, {e.__class__.__name__}: {e}")
        try: return other() if other else None
        except Exception as e: problem(f"{what}: left out, {e.__class__.__name__}: {e}")


def saved(K, f, by=.0025):
    """writes a model and moves faces apart that lie in one plane with another material; remark for the report"""
    import planes
    f.parent.mkdir(parents=True, exist_ok=True); K.save(str(f), quiet=True); n = len(planes.apart(str(f), by)); return f", {n} faces moved {by * 1000:g} mm out of the plane of others" if n else ""


def polys_of(g, least=1e-4): return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "Polygon" and q.area > least]
def ring_of(g): return ccw([tuple(map(float, q)) for q in list(g.exterior.coords)[:-1]])


class Look:
    """materials and measures of the envelope, from building.json → style; `asked` = ids that the library does not have and what stands in for them"""
    KINDS = {"stone": (.60, 1.20, .006, .004), "metal": (1.20, 1.35, .010, .003), "concrete": (1.20, 2.40, .010, .005), "plaster": (9.0, 9.0, .0, .0), "wood": (.60, 2.40, .006, .003)}      # height and width of a panel, joint, chamfer

    def __init__(s):
        st = style(); s.__dict__.update(st); s.asked = {}
        s.clad = s.find(st["cladding"], "stone_beige"); s.clad = PLAIN.get(s.clad, s.clad); s.fm = s.find(st["frame"], "alu_dark")
        s.dark = sum(int(LIB[s.fm].get("color", "#888888")[i:i + 2], 16) for i in (1, 3, 5)) < 330
        s.neck = "alu_fin_side" if s.fm == "alu_white" else s.fm; s.infm = s.fm                        # both sides of the glass in one colour
        c = s.clad; s.kind = next((k for k, w in (("stone", ("stone", "travert", "marble", "granite", "slate")), ("concrete", ("concrete", "grc")), ("plaster", ("stucco", "plaster", "paint")), ("wood", ("wood", "deck")), ("metal", ("alu", "metal", "panel", "steel", "bronze", "clad"))) if any(q in c for q in w)), "stone")
        s.row, s.wide, s.gap, s.e = s.KINDS[s.kind]; s.vary = {"stone": .13, "concrete": .07, "metal": .035, "wood": .14}.get(s.kind, 0); t = st.get("tint"); s.rgb = tuple(int(t[i:i + 2], 16) / 255 for i in (1, 3, 5)) if t else (1, 1, 1)
        s.trim = "fac_panel" if s.kind in ("metal", "plaster") else s.fm; s.steel = s.fm if s.dark else "steel_painted_dark"

    def find(s, id, other):
        if id in LIB and not LIB[id].get("glass"): return id
        if id: s.asked[id] = other
        return other

    def tone(s, k=1.0, a=1.0): return (*(min(1, v * k) for v in s.rgb), a)


# ------------------------------------------------------------------ cladding
def cut_out(cell, holes, least=.012):
    """rectangle (s0, s1, z0, z1) minus rectangles → rectangles; stones keep their joints and are cut around an opening"""
    out = [cell]
    for a, b, lo, hi in holes:
        nxt = []
        for s0, s1, z0, z1 in out:
            if b <= s0 + 1e-6 or a >= s1 - 1e-6 or hi <= z0 + 1e-6 or lo >= z1 - 1e-6: nxt.append((s0, s1, z0, z1)); continue
            m0, m1 = max(s0, a), min(s1, b); nxt += [(s0, m0, z0, z1), (m1, s1, z0, z1), (m0, m1, z0, max(z0, lo)), (m0, m1, min(z1, hi), z1)]
        out = [q for q in nxt if q[1] - q[0] > least and q[3] - q[2] > least]
    return out


def courses(z0, z1, marks, row):
    """heights of the horizontal joints: through all marks (sills, heads), evenly between them"""
    m = [z0]
    for q in sorted(marks):
        if q - m[-1] > .22 and z1 - q > .22: m.append(q)
    m.append(z1); out = [z0]
    for a, b in zip(m[:-1], m[1:]): n = max(1, round((b - a) / row)); out += [a + (b - a) * (i + 1) / n for i in range(n)]
    return out


def columns(s0, s1, marks, wide, least=.30):
    """upright joints: through the jambs of the windows, evenly between them; jambs that nearly coincide share one line"""
    m = [s0]
    for q in sorted(marks):
        if q - m[-1] > least and s1 - q > least: m.append(q)
    m.append(s1); out = [s0]
    for a, b in zip(m[:-1], m[1:]): n = max(1, math.ceil((b - a) / wide - .12)); out += [a + (b - a) * (i + 1) / n for i in range(n)]
    return out


def groove(p, R, inner, outer, d0, d1, sides):
    """the joint around a panel: dark faces from its edge (inner, depth d0) down to the middle of the gap (outer, d1). Neighbours meet there in the same corners, and that is what it is for: the coarse
    model for the distance (src/world/lib/coarse.js) then closes the joint. Without it black lines thinner than a pixel are left, on phones flickering dots all over a front"""
    x0, x1, w0, w1 = inner; q0, q1, y0, y1 = outer; I = lambda s, z: R.P(s, d0, z); O = lambda s, z: R.P(s, d1, z); uv = [(0, 0), (1, 0), (1, .01), (0, .01)]
    if "b" in sides: p.quad("fac_joint", O(q0, y0), O(q1, y0), I(x1, w0), I(x0, w0), uv)
    if "t" in sides: p.quad("fac_joint", I(x0, w1), I(x1, w1), O(q1, y1), O(q0, y1), uv)
    if "l" in sides: p.quad("fac_joint", O(q0, y0), I(x0, w0), I(x0, w1), O(q0, y1), uv)
    if "r" in sides: p.quad("fac_joint", I(x1, w0), O(q1, y0), O(q1, y1), I(x1, w1), uv)


def strip(p, R, a, b, lo, hi, d, line="hi", deep=.05):
    """joint at the line between two storeys: dark strip in the plane of the wall. The face behind it, level with the line and never seen, holds the wall there when the strip closes in the coarse model, so that no gap is left between two storeys. deep: more than what vanishes in that model"""
    rect(p, R, a, b, lo, hi, d, "fac_joint"); z = hi if line == "hi" else lo; q = [R.P(a, d + deep, z), R.P(b, d + deep, z), R.P(b, d, z), R.P(a, d, z)]; p.quad("fac_joint", *(q if line == "hi" else q[::-1]), [(0, 0), (1, 0), (1, .01), (0, .01)])


def cladding(p, R, s0, s1, zs, holes, look, ends=(None, None), key="", d=0.0, ss=None, back=SURE, mat=None):
    """wall face of single panels with chamfered edges in front of a dark plane. ends: None = free end, "mitre" = the next wall goes on around an outer corner, "in" = around an inner corner;
    or a tuple (kind, Run of the other wall)"""
    mat = mat or look.clad; g, e = look.gap / 2, look.e; z0, z1 = zs[0], zs[-1]; k = [q[0] if q else None for q in ends]; ss = ss or columns(s0, s1, [v for h in holes for v in h[:2]], look.wide)
    b0 = R.s_of(meet(ends[0][1], back, R, back)) if k[0] else s0; b1 = R.s_of(meet(R, back, ends[1][1], back)) if k[1] else s1
    if look.kind == "plaster":                                           # rendered wall: one surface, a groove at the storey line
        H = [(a, b, lo, hi) for a, b, lo, hi in holes]; S = sorted({s0, s1, *[v for h in H for v in h[:2] if s0 < v < s1]}); Z = sorted({z0 + .006, z1, *[v for h in H for v in h[2:] if z0 + .006 < v < z1]})
        for a, b in zip(S[:-1], S[1:]):
            for lo, hi in zip(Z[:-1], Z[1:]):
                if not any(h[0] < (a + b) / 2 < h[1] and h[2] < (lo + hi) / 2 < h[3] for h in H): rect(p, R, a, b, lo, hi, d, mat, True, look.tone())
            if not any(h[0] < (a + b) / 2 < h[1] and h[2] < z0 + .003 < h[3] for h in H): strip(p, R, a, b, z0, z0 + .006, d, "lo")
        return ss
    for i, (a, b) in enumerate(zip(ss[:-1], ss[1:])):
        for j, (lo, hi) in enumerate(zip(zs[:-1], zs[1:])):
            for q0, q1, y0, y1 in cut_out((a, b, lo, hi), holes):
                L, M = (k[0] if q0 <= s0 + 1e-6 else ""), (k[1] if q1 >= s1 - 1e-6 else ""); t = 1 - look.vary * rnd(R.id, key, i, j, round(q0, 2), round(y0, 2)); u, v = (3.1 * rnd("u", R.id, key, i, j), 3.1 * rnd("v", R.id, key, i, j)) if look.kind in ("stone", "wood") else (0, 0)
                c = look.tone(t); w = .16 * look.vary * (rnd("w", R.id, key, i, j) - .5); c = (min(1, c[0] * (1 + w)), c[1], min(1, c[2] * (1 - w)), c[3])
                low, high = y0 <= z0 + 1e-6, y1 >= z1 - 1e-6; x0, x1, w0, w1 = q0 + (g if L != "mitre" else 0), q1 - (g if M != "mitre" else 0), y0 + (-e if low else g), y1 - (2 * g - e if high else g)      # each storey is a model of its own, so no joint between two of them could close: the stone of the upper one starts at the line, the lower one has the joint as a dark strip in the plane of its stones
                if min(x1 - x0, w1 - w0) < 3 * e: continue
                on = "".join(n for n, k_ in (("b", not low), ("r", M != "mitre"), ("t", not high), ("l", L != "mitre")) if k_)
                uv = [(x0 + e + u, w0 + e + v), (x1 - e + u, w0 + e + v), (x1 - e + u, w1 - e + v), (x0 + e + u, w1 - e + v)]
                p.quad(mat, R.P(x0 + e, d, w0 + e), R.P(x1 - e, d, w0 + e), R.P(x1 - e, d, w1 - e), R.P(x0 + e, d, w1 - e), uv, color=c)
                loop(p, R, x0, x1, w0, w1, [(0, d + e), (e, d)], mat, c, sides=on)
                groove(p, R, (x0, x1, w0, w1), (q0 if L != "mitre" else R.s_of(meet(ends[0][1], back - .002, R, back - .002)), q1 if M != "mitre" else R.s_of(meet(R, back - .002, ends[1][1], back - .002)), y0, y1), d + e, d + back - .002, on)
                if high: strip(p, R, x0 + e, x1 - e, y1 - 2 * g, y1, d)
                if high and M == "mitre": Q = ends[1][1]; p.quad("fac_joint", R.P(x1 - e, d, y1 - 2 * g), Q.P(e, d, y1 - 2 * g), Q.P(e, d, y1), R.P(x1 - e, d, y1), [(0, 0), (.01, 0), (.01, .01), (0, .01)])
                if M == "mitre": Q = ends[1][1]; p.quad(mat, R.P(x1 - e, d, w0 + e), Q.P(e, d, w0 + e), Q.P(e, d, w1 - e), R.P(x1 - e, d, w1 - e), [(0, w0), (.006, w0), (.006, w1), (0, w1)], color=c)
    H = [(a, b, lo, hi) for a, b, lo, hi in holes]; S = sorted({b0, b1, *[v for h in H for v in h[:2] if b0 < v < b1]}); Z = sorted({z0, z1, *[v for h in H for v in h[2:] if z0 < v < z1]})
    for a, b in zip(S[:-1], S[1:]):
        for lo, hi in zip(Z[:-1], Z[1:]):
            if not any(h[0] < (a + b) / 2 < h[1] and h[2] < (lo + hi) / 2 < h[3] for h in H): rect(p, R, a, b, lo, hi, d + back, "fac_joint")
    return ss


# ------------------------------------------------------------------ windows
def leaves(w, sash):
    """how a window is divided: (from, to, opens) as parts of its width"""
    if sash == "fixed": n = max(1, round(w / 1.7)); return [(i / n, (i + 1) / n, False) for i in range(n)]
    if w < 1.12: return [(0, 1, True)]
    if w < 2.0: return [(0, .62, False), (.62, 1, True)]
    n = max(3, round(w / .95)); return [(i / n, (i + 1) / n, i % 2 == 1) for i in range(n)]


def surround(F, R, s0, s1, lo, hi, d0, m, wide=.045, out=.035):
    """metal box frame around an opening: stands in front of the cladding and lines the reveal back to the window"""
    loop(F, R, s0, s1, lo, hi, [(-wide, .006), (-wide, -out + .003), (-wide + .003, -out), (-.003, -out), (0, -out + .003), (0, d0 + .002)], m, ao(.96))


def window(K, R, w, N, key, look, t, own=True, room=True):
    """deep window of a solid wall: metal surround, frame, fixed panes and a tilt-and-turn sash with handle, sill, inner reveal and window board"""
    G, F, W = K.part(N["glass"]), K.part(N["frames"]), K.part(N["walls"]); s0, s1, sill, head = w["s0"], w["s1"], w["sill"], w["head"]; m = look.fm; f = .052
    d0 = min(max(.15, (w.get("glass") or [0])[0]), t - .12); d1 = d0 + .072; gl = d0 + .036
    if own: surround(F, R, s0, s1, sill, head, d0, m)
    loop(F, R, s0, s1, sill, head, [(0, d0), (f - .004, d0), (f, d0 + .004), (f, gl - .004)], m); loop(F, R, s0, s1, sill, head, [(f, gl + .004), (f, d1 - .004), (f - .004, d1), (0, d1)], look.infm)
    if room:
        for s, plus in ((s0, True), (s1, False)): cross(W, R, s, d1 - .002, t, sill, head, "plaster_white", plus, ao(.92))
        flat(W, R, s0, s1, d1 - .002, t, head, "plaster_white", False, ao(.9))
        if sill > .25: hbar(W, R, s0 - .03, s1 + .03, [(t + .001, sill - .012), (t + .032, sill - .012), (t + .035, sill - .009), (t + .035, sill + .012), (t + .032, sill + .015), (t + .001, sill + .015)], "panel_white"); flat(W, R, s0, s1, d1 - .002, t + .001, sill + .015, "panel_white", True)
        else: flat(F, R, s0, s1, d1 - .002, t, sill + .002, "alu_silver", True)
    L = s1 - s0; parts = leaves(L, w.get("sash") or "vent"); a0, b0, y0, y1 = s0 + f, s1 - f, sill + f, head - f; bars = []
    for i, (p0, p1, opens) in enumerate(parts):
        x0, x1 = a0 if i == 0 else s0 + L * p0 + .027, b0 if i == len(parts) - 1 else s0 + L * p1 - .027; o = 0
        if i: bars.append((s0 + L * p0 - .027, x0))
        if opens:                                                        # sash in front of the frame on the room side, with its handle
            o = .044
            loop(F, R, x0, x1, y0, y1, [(-.006, d0 + .020), (-.006, d0 + .010), (-.003, d0 + .007), (o - .004, d0 + .007), (o, d0 + .011), (o, gl - .004)], m); loop(F, R, x0, x1, y0, y1, [(o, gl + .004), (o, d1 + .010), (o - .004, d1 + .014), (-.012, d1 + .014), (-.015, d1 + .011), (-.015, d1 - .001)], look.infm)
            zc = y0 + min(1.05, (y1 - y0) * .5); x = x0 + .020; hbar(F, R, x - .013, x + .013, [(d1 + .012, zc - .035), (d1 + .024, zc - .035), (d1 + .024, zc + .035), (d1 + .012, zc + .035)], "handrail_steel"); hbar(F, R, x - .010, x + .105, [(d1 + .024, zc - .009), (d1 + .046, zc - .009), (d1 + .046, zc + .009), (d1 + .024, zc + .009)], "handrail_steel")
        pane(G, R, x0 + o - .003, x1 - o + .003, y0 + o - .003, y1 - o + .003, gl, "glass_facade", 0, (key, i)); bead(F, R, x0 + o, x1 - o, y0 + o, y1 - o, gl)
    for a, b in bars: vbar(F, R, [(a, d0 + .003), (a + .003, d0), (b - .003, d0), (b, d0 + .003), (b, d1 - .003), (b - .003, d1), (a + .003, d1), (a, d1 - .003)], y0, y1, m, False, False)
    if own: hbar(F, R, s0 + .002, s1 - .002, [(d0 + .004, sill + .024), (-.050, sill + .006), (-.054, sill + .002), (-.054, sill - .020), (-.051, sill - .020), (-.051, sill), (-.004, sill + .003), (d0 + .004, sill + .020)], m)


def band(K, R, a, b, sill, head, N, look, t, key):
    """dark panel between two windows of a ribbon: the piers disappear behind it"""
    F, W = K.part(N["frames"]), K.part(N["walls"]); d = .11; panel(F, R, a + .004, b - .004, sill + .004, head - .004, d, look.fm, e=.004, back=.02)
    loop(F, R, a, b, sill, head, [(0, d + .019), (.006, d + .019)], "fac_joint")


# ------------------------------------------------------------------ doors
def pulls(F, R, x, d0, d1, z, l, r=.016):
    """long upright pull handles on both sides of a leaf"""
    for d, sg in ((d0, -1), (d1, 1)):
        q = d + sg * .060; F.tube([R.P(x, q, z), R.P(x, q, z + l)], r, "handrail_steel", seg=12)
        for y in (z + .12, z + l - .12): F.tube([R.P(x, d - sg * .001, y), R.P(x, q, y)], .009, "handrail_steel", seg=8, caps=False)


def glazed_door(K, R, sa, sb, z0, z1, g1, dr, sys_, N, key, frame_mat, in_mat):
    """glazed door in a bay of a curtain wall, called by facade_lib.curtain: swing leaves or an automatic sliding door, closed head piece or a light above it"""
    G, F = K.part(N["glass"]), K.part(N["frames"]); W = sys_.wf / 2; gl = sys_.glass; h = min(dr["h"], g1 - z0 - .02); zh = z0 + h; d0, d1 = gl - .045, gl + .060; m = dr.get("mat", in_mat); a, b = dr["leaf"]; back = min(d1 + .02, sys_.frame[1])
    if g1 - zh > .34:
        hbar(F, R, sa + W, sb - W, [(d0, zh), (back, zh), (back, zh + .06), (d0, zh + .06)], frame_mat, False, False); pane(G, R, sa + W, sb - W, zh + .056, g1, gl, "glass_retail", 2, (*key, "o"))
        loop(F, R, sa + W, sb - W, zh + .06, g1, [(0, gl + .003), (.018, gl + .003), (.018, gl + .006), (0, gl + .006)], "fac_gasket")
    else: hbar(F, R, sa + W, sb - W, [(d0 - .012, zh), (back, zh), (back, g1 + .012), (d0 - .012, g1 + .012)], frame_mat, False, False)
    for q0, q1 in ((sa + W, a), (b, sb - W)):
        if q1 - q0 > .004: vbar(F, R, [(q0, d0), (q1, d0), (q1, d1), (q0, d1)], z0, zh, frame_mat)
    hbar(F, R, sa + W, sb - W, [(d0 - .03, z0 - .02), (d1 + .06, z0 - .02), (d1 + .06, z0 + .006), (d1 + .05, z0 + .012), (d0 - .02, z0 + .012), (d0 - .03, z0 + .006)], "alu_silver", False, False)
    def leaf(x0, x1, dg, i, t=.058, foot=.105, slide=False):
        y0, y1 = z0 + .016, zh - .004; c0, c1 = dg - .022, dg + .022
        loop(F, R, x0, x1, y0, y1, [(0, c1 - .003), (0, c0 + .003), (.003, c0), (t - .003, c0), (t, c0 + .003), (t, dg - .004)], m); loop(F, R, x0, x1, y0, y1, [(t, dg + .004), (t, c1 - .003), (t - .003, c1), (.003, c1), (0, c1 - .003)], m)
        if foot > t:
            for d, out in ((c0 - .001, True), (c1 + .001, False)): rect(F, R, x0 + t, x1 - t, y0 + t, y0 + foot, d + (.002 if out else -.002), m, out)
            flat(F, R, x0 + t, x1 - t, c0 + .001, c1 - .001, y0 + foot, m)
        pane(G, R, x0 + t - .004, x1 - t + .004, y0 + foot - .004, y1 - t + .004, dg, "glass_door", 5, (*key, "d", i)); bead(F, R, x0 + t, x1 - t, y0 + foot, y1 - t, dg, .007); return c0, c1
    if dr.get("slide"):                                                  # two moving leaves inside, two fixed ones outside, drive in the head piece
        w = b - a; q = w / 4
        for i, (x0, x1, dg) in enumerate(((a, a + q + .03, gl - .012), (b - q - .03, b, gl - .012), (a + q, a + 2 * q - .003, gl + .040), (a + 2 * q + .003, b - q, gl + .040))): leaf(x0, x1, dg, i, .040, .070)
        for z in (z0 + 1.02, z0 + 1.56):                                 # row of dots as a sign that there is glass
            for i in range(max(2, int(w / .16))): x = a + w * (i + .5) / max(2, int(w / .16)); rect(F, R, x - .016, x + .016, z - .016, z + .016, gl - .018, "alu_silver")
        return
    for i, q in enumerate(dr["swing"]):
        c0, c1 = leaf(q["x0"], q["x1"], gl, i); left = q["hinge"] < (q["x0"] + q["x1"]) / 2; x = q["x1"] - .029 if left else q["x0"] + .029; pulls(F, R, x, c0, c1, z0 + .62, min(1.25, h - 1.0))
        hx = q["x0"] + .002 if left else q["x1"] - .002
        for z in (z0 + .22, zh - .33): vbar(F, R, [(hx - .012, c1), (hx + .012, c1), (hx + .012, c1 + .016), (hx - .012, c1 + .016)], z, z + .11, "alu_silver", color=ao(1, .85))
    for d, out in ((gl - .006, True), (gl + .006, False)):               # rubber in the gaps around the leaves: no daylight past a closed door
        xs = [a - .002, *[v for q in sorted(dr["swing"], key=lambda q: q["x0"]) for v in (q["x0"] + .003, q["x1"] - .003)], b + .002]
        for q0, q1 in zip(xs[::2], xs[1::2]): rect(F, R, q0, q1, z0 + .012, zh, d, "fac_gasket", out)
        rect(F, R, a, b, z0 + .012, z0 + .020, d, "fac_gasket", out); rect(F, R, a, b, zh - .006, zh, d, "fac_gasket", out)


def swing(R, d, w=None):
    """leaves of a hinged door of the plan on its run: [{x0, x1, hinge}]"""
    out = []; s = R.s_of(d["c"]); w = w or d["w"]
    for k in ("", "2"):
        if d.get("hinge" + k) and d.get("open_to" + k): h = R.s_of(d["hinge" + k]); l = math.dist(d["hinge" + k], d["open_to" + k]); sg = 1 if h < s else -1; out.append({"hinge": h, "x0": min(h, h + sg * l) + (.003 if sg > 0 else .002), "x1": max(h, h + sg * l) - (.002 if sg > 0 else .003)})
    if not out:                                                          # the plan does not say which way: one leaf up to 1.2 m, else two
        a, b = s - w / 2 + .04, s + w / 2 - .04; out = [{"hinge": a, "x0": a + .003, "x1": b - .003}] if w <= 1.25 else [{"hinge": a, "x0": a + .003, "x1": s - .002}, {"hinge": b, "x0": s + .002, "x1": b - .003}]
    return sorted(out, key=lambda q: q["x0"])


def steel_door(K, R, s0, s1, h, d, N, look, t, vents=False):
    """flush steel door in a solid wall: folded frame, leaves with rebate line, lever handles, kick plate, louvres for plant rooms"""
    F, W = K.part(N["frames"]), K.part(N["walls"]); m = look.steel; z0 = 0.0; D = min(.12, t - .10); L = swing(R, d); a, b = L[0]["x0"] - .003, L[-1]["x1"] + .003
    loop(F, R, s0, s1, z0 - .02, h, [(-.045, .006), (-.045, -.012), (-.042, -.015), (-.003, -.015), (0, -.012), (0, D - .006)], m, ao(.96), sides="rtl")
    for q0, q1, zz0, zz1 in ((s0, a, z0, h), (b, s1, z0, h), (a, b, h - .03, h)):
        if q1 - q0 > .003 and zz1 - zz0 > .003: vbar(F, R, [(q0, D - .008), (q1, D - .008), (q1, D + .058), (q0, D + .058)], zz0, zz1, m, False, zz0 > .01)
    for i, q in enumerate(L):
        x0, x1, y0, y1 = q["x0"], q["x1"], z0 + .016, h - .034; e = .003
        for c, out in ((D, True), (D + .046, False)): rect(F, R, x0 + e, x1 - e, y0 + e, y1 - e, c, m, out)
        loop(F, R, x0, x1, y0, y1, [(e, D + .046), (0, D + .046 - e), (0, D + e), (e, D)], m); left = q["hinge"] < (x0 + x1) / 2; hx = x1 - .075 if left else x0 + .075
        for c, sg in ((D, -1), (D + .046, 1)):                           # plate, lever, lock
            vbar(F, R, sorted([(hx - .022, c - .0005), (hx + .022, c - .0005), (hx + .022, c + sg * .009), (hx - .022, c + sg * .009)], key=lambda v: 0), z0 + .93, z0 + 1.15, "handrail_steel"); p = [R.P(hx, c + sg * .008, z0 + 1.08), R.P(hx, c + sg * .052, z0 + 1.08), R.P(hx + (-.12 if left else .12), c + sg * .052, z0 + 1.08)]; F.tube(p, .0095, "handrail_steel", seg=8)
        rect(F, R, x0 + .05, x1 - .05, y0 + .04, y0 + .26, D - .0025, "alu_silver")
        if vents:                                                        # louvre in the upper half
            v0, v1, n = z0 + 1.35, y1 - .18, 9; rect(F, R, x0 + .14, x1 - .14, v0, v1, D - .001, "fac_joint"); loop(F, R, x0 + .11, x1 - .11, v0 - .03, v1 + .03, [(0, D), (0, D - .008), (.03, D - .008), (.03, D - .001)], m)
            for j in range(n): z = v0 + (v1 - v0) * (j + .5) / n; hbar(F, R, x0 + .14, x1 - .14, [(D - .002, z + .022), (D - .016, z - .016), (D - .016, z - .020), (D - .002, z + .017)], m, False, False)
        for z in (z0 + .22, h * .5, h - .36): F.tube([R.P(x0 if left else x1, D - .004, z), R.P(x0 if left else x1, D - .004, z + .11)], .008, "alu_silver", seg=8)
    hbar(F, R, s0, s1, [(-.004, -.02), (D + .12, -.02), (D + .12, .004), (D + .10, .012), (.012, .012), (-.004, .004)], "alu_silver", False, False)
    for c, out in ((D + .012, True), (D + .034, False)): rect(F, R, a - .002, b + .002, z0 + .010, h - .03, c, "fac_gasket", out)      # behind the gaps
    for s, plus in ((s0, True), (s1, False)): cross(W, R, s, D + .05, t, 0, h, "plaster_white", plus, ao(.92))
    flat(W, R, s0, s1, D + .05, t, h, "plaster_white", False, ao(.9)); flat(F, R, s0, s1, D + .11, t, .003, "alu_silver", True)


def slider(K, R, s0, s1, h, N, key, look, t):
    """lift-and-slide door to a balcony: two tracks, one leaf in front of the other"""
    G, F, W = K.part(N["glass"]), K.part(N["frames"]), K.part(N["walls"]); m = look.fm; d0 = min(.14, t - .13); d1 = d0 + .11; f = .045; z0 = 0.0; mid = (s0 + s1) / 2
    surround(F, R, s0, s1, z0 - .028, h, d0, m); loop(F, R, s0, s1, z0, h, [(0, d0), (f, d0), (f, d1), (0, d1)], m, sides="rtl")
    for i, (x0, x1, dg) in enumerate(((s0 + f, mid + .035, d0 + .030), (mid - .035, s1 - f, d0 + .080))):
        w, c0, c1 = .062, dg - .022, dg + .022; loop(F, R, x0, x1, z0 + .012, h - f + .004, [(0, c1), (0, c0 + .003), (.003, c0), (w - .003, c0), (w, c0 + .003), (w, dg - .004)], m); loop(F, R, x0, x1, z0 + .012, h - f + .004, [(w, dg + .004), (w, c1 - .003), (w - .003, c1), (.003, c1), (0, c1 - .003)], look.infm)
        pane(G, R, x0 + w - .004, x1 - w + .004, z0 + .012 + w - .004, h - f - w + .008, dg, "glass_facade", 0, (key, i)); bead(F, R, x0 + w, x1 - w, z0 + .012 + w, h - f + .004 - w, dg)
        if i: pulls(F, R, x0 + w / 2, c0, c1, z0 + .85, .34, .010)
    hbar(F, R, s0, s1, [(-.03, -.022), (d1 + .03, -.022), (d1 + .03, .004), (d1 + .02, .012), (.0, .012), (-.03, .0)], "alu_silver", False, False)
    for s, plus in ((s0, True), (s1, False)): cross(W, R, s, d1 - .002, t, 0, h, "plaster_white", plus, ao(.92))
    flat(W, R, s0, s1, d1 - .002, t, h, "plaster_white", False, ao(.9)); flat(F, R, s0, s1, d1 + .02, t, .003, "alu_silver", True)


# ------------------------------------------------------------------ slabs in the open
def soffit(K, g, z, N, mat, along, step=1.2, lights=(), gap=.008, up=.012, node="slab"):
    """boarded or panelled underside: joints across `along` every `step` metres, holes for lamps, dark plane above the joints"""
    from facade_lib import light_holes
    p = K.part(N[node]); o = light_holes(lights); R = Run(((0, 0), along)); s = [R.s_of(q) for q in g.exterior.coords]; lo, hi = min(s), max(s); n = max(1, round((hi - lo) / step)); a = math.atan2(R.t[1], R.t[0])
    for i in range(n):
        x0, x1 = lo + (hi - lo) * i / n + (gap / 2 if i else -1), lo + (hi - lo) * (i + 1) / n - (gap / 2 if i < n - 1 else -1); q = g.intersection(Polygon([R.xy(x0, -99), R.xy(x1, -99), R.xy(x1, 99), R.xy(x0, 99)]))
        for h in [v for k in polys_of(q, .002) for v in (polys_of(k.difference(o), .002) if o else [k])]:
            c = 1 - .05 * rnd("soffit", round(h.centroid.x, 1), round(h.centroid.y, 1)); flat_poly(p, mat, h, z, False, (c, c, c, .84), a); p.sides(mat, ring_of(h), z, z + up, color=(c, c, c, .5))
    flat_poly(p, "fac_joint", g, z + up, False)
    for x, y in lights: downlight(K, x, y, z, N["lights"])


DECK, SLAB, EDGE = -.02, .20, .050                                       # top of the paving of a balcony, thickness of its slab, width of its edge profile


def deck(Q, outline):
    """polygon of a balcony → its free edges as a trail, and what lies between edge profile and wall; None: it has no free edge"""
    r = ccw(Q); edge = LineString([*outline, outline[0]]); n = len(r); free = [edge.distance(Point((r[i][0] + r[(i + 1) % n][0]) / 2, (r[i][1] + r[(i + 1) % n][1]) / 2)) > .04 for i in range(n)]
    if not any(free): return None
    k = next(i for i in range(n) if free[i] and not free[i - 1]) if not all(free) else 0; pts = [r[k]]
    for i in range(n):
        if not free[(k + i) % n]: break
        pts.append(r[(k + i + 1) % n])
    P = Trail(pts, all(free)); inner = Polygon(r)
    for q in P.r: a, b = q.xy(-2, -2), q.xy(q.L + 2, -2); inner = inner.difference(Polygon([a, b, q.xy(q.L + 2, EDGE + .012), q.xy(-2, EDGE + .012)]))
    return P, inner


def deck_lamps(q, R0):
    """lamps in the soffit of a balcony, one row along its longest edge R0; decks.py tells the viewer what they light"""
    b = q.buffer(-.35)
    if b.is_empty: return []
    m = Run((R0.xy(0, 0), R0.xy(R0.L, 0))); s = [m.s_of(v) for v in b.exterior.coords]; d = [m.d_of(v) for v in b.exterior.coords]; k = max(1, round((max(s) - min(s)) / 1.7)); return [tuple(map(float, m.xy(min(s) + (max(s) - min(s)) * (i + .5) / k, (min(d) + max(d)) / 2))) for i in range(k)]


def without(lamps, spare): return [v for v in lamps if all(math.dist(v, k) > .1 for k in spare)]


def balcony(K, Q, outline, N, look, rails=(), key="", z_top=DECK, thick=SLAB, h=1.10, kerb=.055, roof=False, spare=()):
    """projecting balcony: slab with edge profile and drip, paving, soffit with lamps, glass balustrade on all free sides; Q = its polygon. roof: a terrace on the roof of the storey below: no soffit, its edge stands 2.5 cm in front of the wall below. spare: lamps to be left out"""
    F, T = K.part(N["floor"]), K.part(N["trim"]); D = deck(Q, outline); g = Polygon(ccw(Q))
    if not D: return problem(f"{key}: balcony has no free edge")
    P, inner = D; zb = z_top - thick; fr = EDGE
    lip = -.025 if roof else 0; sweep(T, P, [(lip, zb + .004), (lip, kerb - .005), (lip + .005, kerb), (fr - .003, kerb), (fr, kerb - .003), (fr, z_top - .002), (fr + .012, z_top - .002), (fr + .012, zb + .022), (.030, zb + .022), (.030, zb), (lip + .004, zb)], look.trim, False, False)
    R0 = max(P.r, key=lambda q: q.L); a = math.atan2(R0.t[1], R0.t[0])
    for q in polys_of(inner, .01):
        flat_poly(F, "deck_porcelain", q, z_top, True, uv_rot=a, uv_org=R0.xy(0, fr))
        if not roof: soffit(K, q, zb + .020, N, "fac_panel", tuple(R0.t), 1.2, without(deck_lamps(q, R0), spare))
    if roof and g.buffer(-.6).is_empty: return zb                        # a ledge, nobody walks there
    if rails:                                                            # centre lines of the drawn balustrades, in the order of the edges
        got = []
        for q in P.r: w = min(rails, key=lambda w: math.dist(q.xy(q.L / 2), ((w["a"][0] + w["b"][0]) / 2, (w["a"][1] + w["b"][1]) / 2))); got.append(abs(q.d_of(w["a"])))
        ins = max(.092, min(.14, sum(got) / len(got)))
    else: ins = .092                                                     # the base channel stands behind the edge profile
    B = [tuple(map(float, P.end(0, False, ins)))] + [tuple(map(float, P.end(i, True, ins))) for i in range(len(P.r))]; e0, e1 = Run((B[0], B[1])), Run((B[-2], B[-1])); B[0] = tuple(e0.xy(.012)); B[-1] = tuple(e1.xy(e1.L - .012))
    balustrade_path(K, B, z_top, h - z_top, N, pitch=1.6, rail=look.fm, key=key); return zb


def coping(p, path, z, t, mat, over=.030, high=.045, cuts=3.0, fall=.012):
    """metal cap on a parapet: overhang with drip edges on both sides, slight fall to the inside, open joints"""
    sweep(p, path, [(-over, z - .060), (-over + .003, z - .060), (-over + .003, z + .001), (t + over - .003, z + .001), (t + over - .003, z - .060), (t + over, z - .060), (t + over, z + high - fall - .004), (t + over - .004, z + high - fall), (-over + .004, z + high), (-over, z + high - .004)], mat, cuts=cuts, gap=.008)
