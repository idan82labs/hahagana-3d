"""Surface colours of the far view from Sentinel-2 (L2A, 4 April and 9 May 2026), de-hazed, in frame B.

    from far_sat import sat
    S = sat(); rgb, nir = S.refl(x, y)       linear reflectance (n,3), (n,) at B coordinates

The April scene carries the colours (green fields, the model stands at 21 April) but lies under thin haze; the lift of its darkest
woods against the clear May scene is taken off per band.  Contains modified Copernicus Sentinel data 2026.
"""
import pickle, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE)]
from far_osm import CACHE
from far_terrain import b2ll_np

BANDS = ("B04", "B03", "B02", "B08")


class Sat:
    def __init__(self):
        L = lambda k, b, r: np.load(CACHE / f"sat/{k}_{b}_{r}.npz"); self.fit, self.near, self.far = [], [], []
        A = [L("a", b, "12k") for b in BANDS]; M = [L("m", b, "12k") for b in BANDS]; self.bn = A[0]["b"].tolist(); a = [q["a"][0].astype("f4") for q in A]; m = [q["a"][0].astype("f4") for q in M]
        for i, b in enumerate(BANDS):                                                     # haze = the lift of the darkest woods and of the open sea against May; the gain keeps bright roofs where they are
            s = (a[3] > 2600) & (m[3] > 2600); lo = .8 * (np.percentile(a[i][s], 2) - np.percentile(m[i][s], 2)) if i < 3 else 60.; hi = np.percentile(a[i], 99.5); g = hi / (hi - lo); self.fit.append((float(g), float(-lo * g))); self.near.append(np.clip(a[i] * g - lo * g, 40, 9000) / 1e4)
        F = [L("a", b, "48k") for b in BANDS]; self.bf = F[0]["b"].tolist(); self.far = [np.clip(q["a"][0].astype("f4") * g + o, 40, 9000) / 1e4 for q, (g, o) in zip(F, self.fit)]
        self.near, self.far = np.stack(self.near).astype("f4"), np.stack(self.far).astype("f4")

    def _at(self, D, b, X, Y, order):
        h, w = D.shape[1:]; c = [(b[3] - Y) / (b[3] - b[1]) * h - .5, (X - b[0]) / (b[2] - b[0]) * w - .5]
        return np.stack([ndi.map_coordinates(q, c, order=order, mode="nearest") for q in D], -1)

    def refl(self, x, y, order=1):
        X, Y = b2ll_np(np.asarray(x, float), np.asarray(y, float), 32636); b = self.bn; out = self._at(self.far, self.bf, X, Y, 1); m = (X > b[0] + 60) & (X < b[2] - 60) & (Y > b[1] + 60) & (Y < b[3] - 60)
        if m.any(): out[m] = self._at(self.near, b, X[m], Y[m], order)
        return np.clip(out[..., :3], .002, .9), np.clip(out[..., 3], .002, 1)


def sat(refresh=False):
    from far_sat import Sat as K; p = CACHE / "work/sat.pkl"
    if p.exists() and not refresh: S = K.__new__(K); S.__dict__.update(pickle.loads(p.read_bytes())); return S
    S = K(); p.write_bytes(pickle.dumps(S.__dict__)); return S


if __name__ == "__main__":
    S = sat(True); print("gain, offset per band", [(b, round(g, 3), round(o)) for b, (g, o) in zip(BANDS, S.fit)])
    for n, q in dict(field=(300, 700), lake=(560, 640), ridge=(-900, -2300), bay=(-7000, 6000)).items(): print(n, *[np.round(k, 3) for k in S.refl(np.array([q[0]]), np.array([q[1]]))])
