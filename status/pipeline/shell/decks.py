"""What the lamps in the soffits of balconies and overhangs light: `light.balconies` of data/building.json (PIPELINE.md 3.6), from the very functions that hang them there (skin.deck_lamps, facade.Storey.hung).

The viewer knows six rows of lamps. Those that light the most come first; the soffits of the others are built without lamps (facade.py asks spare()), so that no lamp glows over a black balcony. The ground floor has none: its paving lies in the light of the street.
    SHOWCASE_ROOT=buildings/ID python3 status/pipeline/shell/decks.py        shows them"""
import contextlib, io, json
from facade import *

MOST = 6                                                                 # ROWS in src/render/glsl/house.glsl.js
WIDE = 2.5                                                               # so far beside a balcony its lamps still show on a wall
SINK = SLAB - DECK - .026                                                # from the floor of a storey down to the lamps in its balconies


def lines(grid):
    """the lamps of a soffit as few long rows: along its front or across, the longest first"""
    left = {(i, j): v for j, w in enumerate(grid) for i, v in enumerate(w) if v}; out = []
    while left:
        best = []
        for a in (0, 1):                                                 # a: the index that grows along the row
            for k in sorted(left):
                q = [k]
                while (n := (q[-1][0] + 1 - a, q[-1][1] + a)) in left: q.append(n)
                best = max(best, q, key=len)
        out.append([left.pop(k) for k in best])
    return out


class Row:
    """lamps S under the soffit g with the free edges `free`; front: its longest free edge"""
    def __init__(s, S, z, g, free, front):
        s.S, s.z, s.g, s.free, s.levels, s.names = [np.array(v) for v in S], z, g, free, [], set(); s.u = (s.S[-1] - s.S[0]) / math.dist(S[0], S[-1]) if len(S) > 1 else front.t; own = [e for e in free if abs(e.t @ s.u) > .9]; s.n = (max(own, key=lambda e: e.L) if own else front).n
        s.n = s.n - s.u * (s.n @ s.u); s.n = s.n / np.linalg.norm(s.n); s.v = np.array((-s.n[1], s.n[0]))

    def to(s, way, near, beside):
        """how far its light belongs to it in one direction: to the wall and a bit into it, on a free side `near` beyond the edge, towards a row beside it half the way"""
        D, across = [], abs(way @ s.n) > .9
        for v in s.S if across else [max(s.S, key=lambda p: p @ way)]:
            q = LineString([v, v + way * 99]).intersection(s.g.exterior); d = min((Point(v).distance(k) for k in (getattr(q, "geoms", None) or [q]) if not k.is_empty), default=1.0); p = Point(v + way * d); D.append(d + (near if any(LineString([e.xy(0), e.xy(e.L)]).distance(p) < .1 for e in s.free) else .35))
        d = sorted(D)[len(D) // 2]; return min([d, *(k / 2 for q in beside if abs(q.u @ s.u) > .9 and (k := float((q.S[0] - s.S[0]) @ way)) > .1)]) if across else d

    def write(s, R):
        others = [q for q in R if q is not s and set(q.levels) & set(s.levels)]; near = min([WIDE, *(q.g.distance(s.g) / 2 for q in others if q.g is not s.g)]); beside = [q for q in others if q.g is s.g]; f = lambda v, n=3: [round(float(c), n) + 0.0 for c in v]
        a, b = [s.to(w, near, beside) for w in (-s.n, s.n)], [s.to(w, near, beside) for w in (-s.v, s.v)]; ends = sorted((s.S[0], s.S[-1]), key=lambda p: p @ s.v); step = (s.S[-1] - s.S[0]) / (len(s.S) - 1) if len(s.S) > 1 else s.u * 1.7
        return dict(at=f(s.S[0]), step=f(step, 4), n=len(s.S), z=s.z, out=f(s.n, 4), deck=[f(p + s.n * i + s.v * j) for p, i, j in ((ends[0], -a[0], -b[0]), (ends[0], a[1], -b[0]), (ends[1], a[1], b[1]), (ends[1], -a[0], b[1]))], levels=s.levels)


def hung():
    """every row of lamps above a storey of offices; the same place on several storeys once"""
    L = levels(); at = {l["id"]: i for i, l in enumerate(L)}; look = Look(); R = {}
    def add(name, l, S, z, *more):
        if not S or l["role"] != "office": return
        q = R.setdefault(json.dumps([[round(float(c), 1) + 0.0 for v in (S[0], S[-1]) for c in v], len(S), round(z / .05)]), Row(S, round(z, 3), *more)); l["id"] in q.levels or q.levels.append(l["id"]); q.names.add(name)
    for name, group in facades().items():
        if group[0]["role"] != "office": continue
        with contextlib.redirect_stdout(io.StringIO()): s = planned(name, group, look)      # its remarks stand in the report of its own step
        for r in s.bal:                                                  # lamps in the slab of a balcony: for the storey below
            D = deck(r["poly"], s.out)
            if not D: continue
            R0 = max(D[0].r, key=lambda q: q.L); g = Polygon(ccw(r["poly"]))
            for q in polys_of(D[1], .01):
                for l in group: b = L[at[l["id"]] - 1]; add(name, b, deck_lamps(q, R0), b["h"] - SINK, g, D[0].r, R0)
        for g in s.over:                                                 # soffit at the height of the ceiling: for the storey itself
            free, front, body = s.hung(g)
            for _, grid in body:
                for S in lines(grid):
                    for l in group: add(name, l, S, s.ceil + .006, g, free, front)
    return sorted(R.values(), key=lambda q: (-len(q.S) * len(q.levels), *q.S[0]))


def rows(): R = hung()[:MOST]; return [q.write(R) for q in R]


def spare(name):
    """lamps of a façade for which the viewer has no row left"""
    if (building().get("light") or {}).get("balconies"): return []
    H = hung(); keep = [v for q in H[:MOST] if name in q.names for v in q.S]; return [v for q in H[MOST:] if name in q.names for v in q.S if all(math.dist(v, k) > .1 for k in keep)]


if __name__ == "__main__":
    for r in rows(): print(json.dumps(r))
    print(f"{max(0, len(hung()) - MOST)} rows without a place in the viewer")
