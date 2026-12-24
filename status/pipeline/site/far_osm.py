"""OpenStreetMap features around the site in local EN metres (input of the far view).

    from far_osm import features
    F = features()      # list of dicts: {id, kind: point|line|area, tags, p | line | rings:[outer, hole, ...]}

Raw XML of map calls (api.openstreetmap.org) lies in $FAR_CACHE/osm, the parsed result in $FAR_CACHE/work/osm.pkl.  (c) OpenStreetMap contributors, ODbL.
"""
import glob, os, pickle, sys
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import frames as FR

CACHE = Path(os.environ.get("FAR_CACHE", "/tmp/claude-0/s/725425805060/scratchpad/site_far"))
AREA_KEYS = ("building", "building:part", "landuse", "natural", "leisure", "amenity", "area", "water", "man_made", "power", "waterway", "tourism", "place", "historic", "shop", "industrial")


def _parse():
    from pyproj import Transformer
    T = Transformer.from_crs(4326, 2039, always_xy=True)
    N, W, R = {}, {}, {}
    for f in sorted(glob.glob(str(CACHE / "osm/*.xml"))):
        for e in ET.parse(f).getroot():
            t = {q.get("k"): q.get("v") for q in e.findall("tag")}
            if e.tag == "node": N[e.get("id")] = (float(e.get("lon")), float(e.get("lat")), t)
            elif e.tag == "way": W[e.get("id")] = ([q.get("ref") for q in e.findall("nd")], t)
            elif e.tag == "relation": R[e.get("id")] = ([(m.get("type"), m.get("ref"), m.get("role")) for m in e.findall("member")], t)
    ids = list(N); ll = np.array([N[i][:2] for i in ids]); E, Nn = T.transform(ll[:, 0], ll[:, 1]); o = FR._F["local_EN_origin"]
    P = {i: (e - o["itm_E0"], n - o["itm_N0"]) for i, e, n in zip(ids, E, Nn)}
    out = [dict(id="n" + i, kind="point", tags=N[i][2], p=P[i]) for i in ids if N[i][2]]; used = set()
    for i, (nd, t) in W.items():
        q = [P[k] for k in nd if k in P]
        if len(q) < 2: continue
        closed = nd[0] == nd[-1] and len(q) > 3; area = closed and (any(k in t for k in AREA_KEYS) and t.get("area") != "no") and not (("highway" in t or "barrier" in t or "railway" in t) and t.get("area") != "yes")
        if t: out.append(dict(id="w" + i, kind="area" if area else "line", tags=t, **({"rings": [q[:-1]]} if area else {"line": q})))
    for i, (mem, t) in R.items():
        if t.get("type") != "multipolygon": continue
        def rings(role):
            seg = [list(W[r][0]) for ty, r, ro in mem if ty == "way" and r in W and (ro or "outer") == role]; res = []
            while seg:
                c = seg.pop(0); go = True
                while go and c[0] != c[-1]:
                    go = False
                    for k, s in enumerate(seg):
                        if s[0] == c[-1]: c += s[1:]
                        elif s[-1] == c[-1]: c += s[::-1][1:]
                        elif s[-1] == c[0]: c = s[:-1] + c
                        elif s[0] == c[0]: c = s[::-1][:-1] + c
                        else: continue
                        seg.pop(k); go = True; break
                q = [P[k] for k in c if k in P]
                if len(q) > 3: res.append((q[:-1] if c[0] == c[-1] else q, c[0] == c[-1]))
            return res
        O = rings("outer"); I = [r for r, ok in rings("inner") if ok]
        for r, ok in O: out.append(dict(id="r" + i, kind="area", tags=t, rings=[r] + (I if len(O) == 1 else [h for h in I if _inside(h[0], r)]), closed=ok))
    return out


def _inside(p, r):
    x, y = p; a = np.asarray(r); b = np.roll(a, -1, 0); c = (a[:, 1] > y) != (b[:, 1] > y)
    return bool(np.count_nonzero(c & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / np.where(b[:, 1] == a[:, 1], 1e-9, b[:, 1] - a[:, 1]) + a[:, 0])) % 2)


def features(refresh=False):
    p = CACHE / "work/osm.pkl"; src = glob.glob(str(CACHE / "osm/*.xml")); stamp = (len(src), max(os.path.getmtime(f) for f in src))
    if p.exists() and not refresh:
        d = pickle.loads(p.read_bytes())
        if d["stamp"] == stamp: return d["f"]
    f = _parse(); p.write_bytes(pickle.dumps(dict(stamp=stamp, f=f))); return f


if __name__ == "__main__":
    from collections import Counter
    F = features("--refresh" in sys.argv); print(len(F), Counter(f["kind"] for f in F))
    b = [f for f in F if f["kind"] == "area" and "building" in f["tags"]]; c = np.array([np.mean(f["rings"][0], 0) for f in b]); d = np.hypot(c[:, 0] - 80, c[:, 1] + 8)
    for lo, hi in ((0, 320), (320, 1000), (1000, 2000), (2000, 3000), (3000, 5000), (5000, 9000)):
        m = [q for q, x in zip(b, d) if lo <= x < hi]; print(lo, hi, len(m), "levels", sum("building:levels" in q["tags"] for q in m), "height", sum("height" in q["tags"] for q in m), "roof", sum("roof:shape" in q["tags"] for q in m), Counter(q["tags"]["building"] for q in m).most_common(8))
    for k in ("natural", "landuse", "leisure", "man_made", "power", "railway", "highway", "barrier", "waterway"): print(k, Counter(f["tags"][k] for f in F if k in f["tags"]).most_common(22))
