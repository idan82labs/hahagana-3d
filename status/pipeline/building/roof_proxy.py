"""Coarse stand-in of the roof garden for ray-traced reflections (glass balustrade, tower screen): node L11/proxy, extras {"rt": "proxy"}.
Deck, head houses with their cladding and roofs, pergolas, screens, planters, light profiles and festoon bulbs. Instances (furniture, trees, plants) are added by the
ray tracer itself; parapets and the tower screen are in the proxy of bld_exterior.glb. The technical zone has only its screens, no glass looks into it."""
import math
import numpy as np
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from roof_data import polys, problem

OUT = .03          # cladding stands this far in front of the wall


class Proxy:
    """mixin of roof.Roof, runs after all visible parts"""

    def build_proxy(s):
        g, d = s.g, s.d; X = s.X = g.part("proxy", rt="proxy"); top, led = d["blocks"]["top"], d["blocks"]["ledge"]; cl, can = d["cladding"], d["canopies"]; n0 = X.tri_count()
        body = lambda shape, z0, z1, side, up=None, down=None: [g.prism(X, q.simplify(.02), z0, z1, side, up, down) for q in polys(shape) if q.area > .01]
        for q in polys(s.free.union(s.kerb).buffer(.05, join_style=2).buffer(-.05, join_style=2).simplify(.02)): g.flat(X, d["deck"]["mat"], q, 0.0)
        for b in s.blocks.values():
            for q in polys(b.foot.union(unary_union([r.poly for r in b.rooms if not r.deck])).buffer(.02, join_style=2).buffer(-.02, join_style=2)): body(Polygon(q.exterior), 0, led, b.mat)
            body(b.rim, led, top, "alu_white", "roof_sheet", "stucco_white")
            for o in b.doors:          # closed leaf, a centimetre in front of the wall on its open side
                c, n, u = np.array(o.c), np.array(o.n), np.array(o.u); L = [(*(c + n * (o.t / 2 + .012) + u * x), z) for x, z in ((-o.w / 2, 0), (o.w / 2, 0), (o.w / 2, o.h), (-o.w / 2, o.h))]; s.face(X, "glass_facade" if o.glazed else "door_steel", L, n)
        mat = {"battens": lambda i: cl["battens"]["mat"], "boards": lambda i: cl["boards"]["mat"], "panel": lambda i: i["mat"]}
        for i in cl["items"]:
            if i["type"] not in mat: continue
            f = s.faces[(i["block"], i["face"])]; b = s.blocks[i["block"]]; a, e = max(i["from"], f.lo), min(i["to"], f.hi); z1 = cl["battens"]["z"][1]; free = box(a - OUT * (a < f.lo + .01), 0, e + OUT * (e > f.hi - .01), z1)          # closed at the corners
            for q in b.doors:
                if abs(np.dot(q.n, f.n)) > .9 and abs(q.c[1 - f.axis] - f.at) < .6: free = free.difference(box(q.c[f.axis] - q.w / 2, -1, q.c[f.axis] + q.w / 2, q.h))
            for q in polys(free): s.wall(X, mat[i["type"]](i), f, q, OUT)
        for q in cl["slots"]: f = s.faces[(q["block"], q["face"])]; s.wall(X, "slot_glow", f, box(q["s"] - q["w"] / 2, q["z"][0], q["s"] + q["w"] / 2, q["z"][1]), OUT + .006)
        z = cl["grazer"]
        for q in z["runs"]: f = s.faces[(q["block"], q["face"])]; l, r = f.lr(q["from"], q["to"]); w = z["w"] / 2; s.face(X, "roof_led", [f.p(l, z["off"] - w, z["z"]), f.p(r, z["off"] - w, z["z"]), f.p(r, z["off"] + w, z["z"]), f.p(l, z["off"] + w, z["z"])], (0, 0, -1))
        rims = unary_union([b.rim for b in s.blocks.values()]).buffer(.01, join_style=2); zt = can["beam"]["top"]
        for P, inn in s.can.values(): body(P.difference(rims), zt - can["beam"]["h"], zt, can["beam"]["mat"], can["rib"]["mat"], can["rib"]["mat"])
        body(s.screen, 0, d["screens"]["wall"]["h"], d["screens"]["wall"]["mat"], d["screens"]["wall"]["mat"])
        for q in d["screens"]["louvred"]: body(LineString([q["a"], q["b"]]).buffer(.03, cap_style=2), 0, q["h"], "pergola_dark", "pergola_dark")
        sh = s.planter_shapes()
        for q in d["built_in"]["planters"]:
            if q["id"] in sh: body(sh[q["id"]].simplify(.03), 0, q["h"], q["mat"], "soil")
        n1 = X.tri_count(); r = d["festoon"]["bulb_r"]; a = [(r, 0, 0), (0, r, 0), (-r, 0, 0), (0, -r, 0), (0, 0, r), (0, 0, -r)]; I = [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)]
        for l in s.lamps:          # octahedra of the same projected area
            if l["kind"] == "bulb": k = 1.18; X.tris("bulb_festoon", [(l["c"][0] + x * k, l["c"][1] + y * k, l["c"][2] + z * k + g.z0) for x, y, z in a], [(0, 0)] * 6, I)
        s.report_proxy = {"solids": n1 - n0, "bulbs": X.tri_count() - n1}
        if X.tri_count() > 6000: problem(f"L11/proxy has {X.tri_count()} triangles, more than 6000 slow the reflections down")

    def face(s, X, mat, L, n):
        """quad that faces n (3 or 2 components)"""
        n = np.array([*n, 0][:3], float); L = L if np.cross(np.subtract(L[1], L[0]), np.subtract(L[2], L[0])) @ n > 0 else L[::-1]; s.g.q(X, mat, *[tuple(float(v) for v in p) for p in L])

    def wall(s, X, mat, f, shape, off):
        """polygon in (s, z) on the block face f"""
        sg = 1 if f.lr(0, 1)[0] < f.lr(0, 1)[1] else -1; from_ = [(float(a) * sg, float(z)) for a, z in orient(shape, 1.0 * sg).exterior.coords[:-1]]; T = triangles(Polygon(from_))
        for t in T: V = [f.p(a * sg, off, z) for a, z in t]; n = np.array([*f.n, 0][:3], float); V = V if np.cross(np.subtract(V[1], V[0]), np.subtract(V[2], V[0])) @ n > 0 else V[::-1]; X.tris(mat, [(x, y, z + s.g.z0) for x, y, z in V], [(a, z) for a, z in t], [(0, 1, 2)])


def triangles(p):
    """rectilinear polygon -> triangles (cut into columns at every corner)"""
    xs = sorted({round(c[0], 6) for c in p.exterior.coords}); out = []
    for a, b in zip(xs[:-1], xs[1:]):
        for q in polys(p.intersection(box(a, -10, b, 60))):
            if q.area > 1e-5: x0, y0, x1, y1 = q.bounds; out += [[(x0, y0), (x1, y0), (x1, y1)], [(x0, y0), (x1, y1), (x0, y1)]]
    return out
