"""STATUS logo from the brochure PDF (vector, page 3) -> data/brand/logo.json (polygons, y up, mark width = 1) and assets/ui/logo*.svg"""
import json, sys
import numpy as np, pymupdf
from pathlib import Path
from shapely.geometry import Polygon
ROOT = Path(__file__).resolve().parents[2]
page = pymupdf.open(sys.argv[1])[2]
path = max((d for d in page.get_drawings() if d["type"] == "f"), key=lambda d: len(d["items"]))
subs, cur, end = [], [], None          # sub-paths as lists of segments
for it in path["items"]:
    if it[0] == "re":
        r = it[1]; q = [np.array(v, float) for v in ((r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1))]
        if cur: subs.append(cur)
        subs.append([[q[i], q[(i + 1) % 4]] for i in range(4)]); cur, end = [], None; continue
    s = [np.array([p.x, p.y]) for p in it[1:]]
    if end is None or np.linalg.norm(s[0] - end) > 1e-3:
        if cur: subs.append(cur)
        cur = []
    cur.append(s); end = s[-1]
if cur: subs.append(cur)
def flat(sub, n=10):
    out = []
    for s in sub:
        if len(s) == 2: out.append(s[0])
        else:
            for t in np.linspace(0, 1, n, endpoint=False): out.append((1-t)**3*s[0] + 3*(1-t)**2*t*s[1] + 3*(1-t)*t*t*s[2] + t**3*s[3])
    return np.array(out)
polys = [Polygon(flat(s)).buffer(0) for s in subs if len(s) > 1]
polys = [p for p in polys if p.area > 1e-4]
split = 0.5 * (min(p.bounds[1] for p in polys) + max(p.bounds[3] for p in polys))
order = sorted(polys, key=lambda p: -p.area); shapes = []
for p in order:                       # even-odd nesting
    host = next((q for q in shapes if Polygon(q[0].exterior).contains(p.representative_point())), None)
    host[1].append(p) if host else shapes.append([p, []])
res = [Polygon(o.exterior.coords, [list(h.exterior.coords) for h in hs]) for o, hs in shapes]
big = [p for p in res if p.bounds[3] - p.bounds[1] > 20]; tag = [p for p in res if p not in big]
x0, x1 = min(p.bounds[0] for p in big), max(p.bounds[2] for p in big); y1 = max(p.bounds[3] for p in big); y0 = min(p.bounds[1] for p in big); W = x1 - x0
f = lambda c: [[round((x - (x0 + x1) / 2) / W, 5), round((y1 - y) / W, 5)] for x, y in list(c)[:-1]]
J = lambda ps: [{"outer": f(p.exterior.coords), "holes": [f(h.coords) for h in p.interiors]} for p in ps]
(ROOT / "data/brand/logo.json").write_text(json.dumps({"_doc": "STATUS mark; x centred, y up from the baseline of the lower row, unit = mark width", "aspect_h_over_w": round((y1 - y0) / W, 4), "mark": J(big), "tagline": J(tag)}, separators=(",", ":")))
def svg(sel, name):
    b = [min(p.bounds[0] for p in sel), min(p.bounds[1] for p in sel), max(p.bounds[2] for p in sel), max(p.bounds[3] for p in sel)]; d = ""
    for s in subs:
        q = Polygon(flat(s)).buffer(0)
        if not (b[0]-.5 <= q.centroid.x <= b[2]+.5 and b[1]-.5 <= q.centroid.y <= b[3]+.5): continue
        g = lambda v: f"{v[0]-b[0]:.2f} {v[1]-b[1]:.2f}"; d += "M" + g(s[0][0])
        for c in s: d += ("L" + g(c[1])) if len(c) == 2 else ("C" + " ".join(g(v) for v in c[1:]))
        d += "Z"
    (ROOT / f"assets/ui/{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {b[2]-b[0]:.2f} {b[3]-b[1]:.2f}" fill="currentColor"><path fill-rule="evenodd" d="{d}"/></svg>')
svg(res, "logo"); svg(big, "logo-mark")
print("mark shapes", len(big), "tagline shapes", len(tag), "h/w", round((y1 - y0) / W, 3))
