"""Plot boundary shared by the ground mesh (outside) and the plaza (inside) -> data/site/plot.json

    python3 status/pipeline/site/build_ground_plot.py        (run again whenever ground.json / levels.json change)

poly      the plot polygon = plots.status of ground.json, CCW, frame B.  site_ground.glb stops exactly on this line, site_plaza.glb fills the inside.
platform  outline of the raised plaza (plots.platform), for orientation
edge      the same line with extra points (every metre and wherever the paving outside changes): [x, y, z_out, z_in]
          z_out = top of the paving just outside (the height of the site_ground vertices on this line), z_in = top of our own ground just inside.
          Use these points on the common line and both meshes meet without cracks; where z_in > z_out a wall or a slope closes the difference.
          At the mouth of the car-park ramp (MOUTH in build_ground_data.py) z_out = z_in: the asphalt outside rises to the level of the plot.
outside   [first edge index, surface id, kind] of the surface that adjoins outside, in walking order
"""
import json, sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_ground_data as D
import ground_model as gm

STEP = 1.0


def boundary(G=None):
    """-> list of (x, y, outside surface index, inside surface index) along the plot polygon, CCW, densified; shared by both teams"""
    M = gm.model(); G = G or json.loads((gm.SITE / "ground.json").read_text())
    P = [tuple(p) for p in G["plots"]["status"]]
    if not Polygon(P).exterior.is_ccw: P = P[::-1]
    L = LineString(P + P[:1]); S = {0.0}
    for p in P: S.add(round(L.project(Point(p)), 3))
    for k in M.tree.query(L, predicate="intersects"):                             # corners of all neighbours that lie on the line
        for r in [M.surfaces[k]["poly"], *M.surfaces[k]["holes"]]:
            for q in r:
                if L.distance(Point(q)) < .003: S.add(round(L.project(Point(q)), 3))
    s = sorted(S); keep = [s[0]]
    for a in s[1:]:
        if a - keep[-1] > .02 and L.length - a > .02: keep.append(a)
    s = []
    for a, b in zip(keep, keep[1:] + [L.length]):
        n = max(1, int(np.ceil((b - a) / STEP - 1e-6))); s += [a + (b - a) * i / n for i in range(n)]
    return L, s


def main():
    M = gm.model(); G = json.loads((gm.SITE / "ground.json").read_text()); L, s = boundary(G); E, run = [], []; mouth = LineString(D.b(D.MOUTH))
    for i, a in enumerate(s):
        p = L.interpolate(a); m = L.interpolate((a + (s[i + 1] if i + 1 < len(s) else L.length)) / 2); q, r = L.interpolate(max(a - .05, 0)), L.interpolate(min(a + .05, L.length))
        d = np.array([r.x - q.x, r.y - q.y]); d /= np.hypot(*d); n = np.array([d[1], -d[0]])                            # outside = right of a CCW ring
        o = M.surfaces[M.index(m.x + n[0] * .06, m.y + n[1] * .06)[0]]; j = M.surfaces[M.index(m.x - n[0] * .06, m.y - n[1] * .06)[0]]
        zi = round(M.surface_z(j, p.x, p.y), 3); E.append([round(p.x, 3), round(p.y, 3), zi if mouth.distance(p) < .05 else round(M.surface_z(o, p.x, p.y), 3), zi])
        if not run or run[-1][1] != o["id"]: run.append([i, o["id"], o["kind"]])
    out = {"_doc": __doc__.split("\n\n", 2)[2].strip().replace("\n          ", " "), "frame": "B", "origin_local_EN": G["registration"]["origin_local_EN"],
           "poly": G["plots"]["status"], "platform": G["plots"]["platform"], "edge": E, "outside": run}
    (gm.SITE / "plot.json").write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in out.items()) + "\n}\n")
    print(f"plot.json: {len(out['poly'])} corners, {len(E)} edge points, area {Polygon(out['poly']).area:.0f} m2, outside: {[r[1] for r in run]}")


if __name__ == "__main__":
    main()
