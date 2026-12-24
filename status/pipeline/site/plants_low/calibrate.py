"""Compares the LODs of the finished plants: mean colour in sun light (seen with and against the sun, from eye height and from above) and covered area.
usage: python3 calibrate.py [id …] [--atlas ktx2|png|half]   -> table and CACHE/calibrate.json; the colour ratios LOD0 / LOD2 belong into lod2.GAIN"""
import json, math, subprocess, sys, tempfile
import numpy as np
from common import *
from build import glb


def box(f):
    P = []; import struct; b = f.read_bytes(); n = struct.unpack_from("<I", b, 12)[0]; j = json.loads(b[20:20 + n]); a = [j["accessors"][p["attributes"]["POSITION"]] for p in j["meshes"][0]["primitives"]]; lo, hi = np.min([q["min"] for q in a], 0), np.max([q["max"] for q in a], 0); return np.array([lo[0], -hi[2], lo[1]]), np.array([hi[0], -lo[2], hi[1]]), len(j["meshes"])


def main(ids, atlas):
    import outdoor, indoor
    ids = ids or list(outdoor.PLANTS); sc = []; old = CACHE / "calibrate.json"; R = json.loads(old.read_text()) if old.exists() else {}
    for id in ids:
        f = ROOT / f"assets/plants/{id}.glb"; f = f if f.exists() else ROOT / f"assets/furniture/{id}.glb"; lo, hi, n = box(f); c, r = (lo + hi) / 2, float(np.linalg.norm(hi - lo)) / 2; trail = "trail" in id
        for l in range(n):
            S = []
            for k, (az, el) in enumerate(((-60, 8), (75, 8), (200, 8), (-20, 45))):
                if trail: az = 90 + (az + 20) * .4
                a, e = math.radians(az), math.radians(el); S.append(dict(cam=(c + 9 * r * np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])).tolist(), look=c.tolist(), fov=13.2, shR=r * 1.3, mean=f"{id}/{l}/{k}", **({"sun": [-.45, .6, .7]} if trail else {})))
            sc.append(dict(items=[dict(glb=str(f), lod=l)], shots=S, ground=0))
    with tempfile.TemporaryDirectory(dir=CACHE) as d:
        J, O = Path(d) / "c.json", Path(d) / "o.json"; J.write_text(json.dumps(dict(w=64, h=64, sm=1024, atlas=atlas, ground=0, scenes=sc, means=str(O)))); subprocess.run(["node", str(HERE / "view.mjs"), str(J)], check=True); M = json.loads(O.read_text())
    T = {}
    for q in M: i, l, k = q["id"].split("/"); T.setdefault(i, {}).setdefault(int(l), []).append(q["v"])
    for i, L in T.items():
        A = {l: np.array(v) for l, v in L.items()}; R[i] = {}
        for l in range(1, len(A)): w = A[0][:, 3:]; g = (A[0][:, :3] * w).sum(0) / (A[l][:, :3] * w).sum(0); cov = A[l][:, 3] / A[0][:, 3]; R[i][str(l)] = dict(gain=g.round(3).tolist(), cover=cov.round(2).tolist()); print(f"{i:20s} LOD{l} colour LOD0/LOD{l} {g.round(2)}  covered area {cov.round(2)}")
    old.write_text(json.dumps(R))


if __name__ == "__main__":
    a = sys.argv[1:]; at = "ktx2"
    if "--atlas" in a: i = a.index("--atlas"); at = a[i + 1]; del a[i:i + 2]
    main(a, at)
