"""Flat pieces on the road follow its mesh (build_ground_marks.py).  A piece keeps its own few triangles as long as they stay at their height above the road; what would touch the layer below or stand off it
is divided along the edges of the mesh and lies exactly at its height.  Paint ends at the foot of the kerb."""
import numpy as np
import shapely
from shapely import STRtree

ROOM = (.0052, .0079)                   # paint may lie between these heights above the road before it is divided
WEAR = .0048                            # rubber, oil and bitumen that paint lies on: not higher than this


def triangles(P): return shapely.polygons(P[:, [0, 1, 2, 0], :2])


class Bed:
    """the road and the paved yards as planes"""
    def __init__(s, W):
        X, N = W.mesh[0], W.mesh[1]; k = np.flatnonzero(W.painted); Q = X[N[k]]; n = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]); s.A, s.g, s.tri = Q[:, 0], -n[:, :2] / np.maximum(n[:, 2:], 1e-12), triangles(Q); s.tree = STRtree(s.tri)

    def z(s, j, p): return s.A[j, 2] + ((p - s.A[j, :2]) * s.g[j]).sum(1)

    def lay(s, P, T, z, lift, low, high, force=None, cut=True):
        """P points, T triangles, z heights of the points, lift -> triangles that stay, new points (triangle, weights, height), their triangles"""
        A = triangles(P[T]); i, j = s.tree.query(A, predicate="intersects"); I = shapely.intersection(A[i], s.tri[j]); a = shapely.area(I); k = a > 2e-6; i, j, I, a = i[k], j[k], I[k], a[k]
        q, o = shapely.get_coordinates(I, return_index=True); last = np.r_[o[1:] != o[:-1], True]; q, o = q[~last], o[~last]                     # rings are closed: the last point repeats the first
        t = i[o]; p0, p1, p2 = (P[T[t, n]] for n in range(3)); D = (p1[:, 0] - p0[:, 0]) * (p2[:, 1] - p0[:, 1]) - (p1[:, 1] - p0[:, 1]) * (p2[:, 0] - p0[:, 0]); u = ((q[:, 0] - p0[:, 0]) * (p2[:, 1] - p0[:, 1]) - (q[:, 1] - p0[:, 1]) * (p2[:, 0] - p0[:, 0])) / D; v = ((p1[:, 0] - p0[:, 0]) * (q[:, 1] - p0[:, 1]) - (p1[:, 1] - p0[:, 1]) * (q[:, 0] - p0[:, 0])) / D; w = np.clip(np.c_[1 - u - v, u, v], 0, 1); w /= w.sum(1, keepdims=True)
        road = s.z(j[o], q); own = (lift[T[t]] * w).sum(1); gap = (z[T[t]] * w).sum(1) - road; lo, hi = np.full(len(T), np.inf), np.full(len(T), -np.inf); np.minimum.at(lo, t, gap - low if low is not None else 1); np.maximum.at(hi, t, gap - high)
        share = np.bincount(i, a, len(T)) / np.maximum(shapely.area(A), 1e-12); gone = (share < .01) & cut; split = ((lo < 0) | (hi > 0) | ((share < .998) & cut) | (False if force is None else force)) & (share > 0) & ~gone
        keep = split[t]; q, o, t, w, zz = q[keep], o[keep], t[keep], w[keep], (road + own)[keep]; _, o, m = np.unique(o, return_inverse=True, return_counts=True); f = np.r_[0, np.cumsum(m)[:-1]]; F = [np.zeros((0, 3), int)]                       # fans of the convex pieces
        for n in range(3, (m.max() if len(m) else 0) + 1): b = f[m >= n]; F.append(np.c_[b, b + n - 2, b + n - 1])
        F = np.concatenate(F); d = (q[F[:, 1], 0] - q[F[:, 0], 0]) * (q[F[:, 2], 1] - q[F[:, 0], 1]) - (q[F[:, 1], 1] - q[F[:, 0], 1]) * (q[F[:, 2], 0] - q[F[:, 0], 0]); F = np.where((d < 0)[:, None], F[:, ::-1], F)[abs(d) > 2e-6]
        return ~split & ~gone, (t, w, zz), F


def lay(W, G):
    """G: groups of pieces (node, material) -> arrays P, T, c, lift, w and the height z of every point; divides what has to be divided"""
    bed = Bed(W); paint = [k for k in G if k[1].startswith("paint")]; far = W.lo; tol = (.0050, .0215) if far else ROOM; report = []
    area = {k: triangles(G[k]["P"][G[k]["T"]]) for k in paint}; every = STRtree(np.concatenate(list(area.values()))) if paint else None
    for k, D in G.items():
        P, T = D["P"], D["T"]; force = None
        if k in area:
            other = [area[o] for o in paint if o != k]; force = np.zeros(len(T), bool)                                                         # white over yellow: both at their exact height
            if other: force[np.unique(STRtree(area[k]).query(np.concatenate(other), predicate="intersects")[1])] = True
            keep, new, F = bed.lay(P, T, D["z"], D["lift"], *tol, force)
        elif k == ("site/roads", "site_asphalt") and every is not None and not far:
            m = np.zeros(len(T), bool); m[np.unique(every.query(triangles(P[T]), predicate="intersects")[0])] = True; i = np.flatnonzero(m); kp, new, F = bed.lay(P, T[i], D["z"], D["lift"], None, WEAR, cut=False); keep = np.ones(len(T), bool); keep[i] = kp; new = (i[new[0]], *new[1:])
        else: continue
        t, w, z = new; n = len(P); mix = lambda v: (v[T[t]] * (w if v.ndim == 1 else w[..., None])).sum(1); V = np.c_[mix(P), z, mix(D["c"]), mix(D["lift"]), mix(D["w"])]; _, first, j = np.unique(np.round(np.c_[V[:, :3] * 2e4, V[:, 3:] * 500]).astype(np.int64), axis=0, return_index=True, return_inverse=True); V = V[first]; F = j.ravel()[F]; F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
        report.append(f"{k[1]} {len(T)} -> {keep.sum() + len(F)}"); D.update(P=np.r_[P, V[:, :2]], z=np.r_[D["z"], V[:, 2]], c=np.r_[D["c"], V[:, 3:6]], lift=np.r_[D["lift"], V[:, 6]], w=np.r_[D["w"], V[:, 7]], T=np.r_[T[keep], F + n])
    print("    laid on the road:", ", ".join(report), flush=True)
