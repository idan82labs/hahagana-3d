"""Windows by rule for a storey whose drawing shows none (a sketch, a plan of areas only): every room that needs daylight gets it, in the manner of building.json → style.facade.main.
Doors that are drawn in the outer walls stay. Everything made here stands in P["filled"], for the list of assumptions."""
import math
from shapely.geometry import LineString, Point, Polygon

GLAZED = ("curtain", "recessed")
BRIGHT = ("office", "lobby", "corridor", "retail", "management", "meeting", "cafe", "shop")
SMALL = ("wc_m", "wc_f", "wc_acc", "stairs")                                       # a narrow window; shafts, shelters and stores get none
STEP = .25


def unknown(P): return not any(f["kind"] in GLAZED or f.get("windows") for f in P["facade"])


def stretches(P, a, b, depth=.95):
    """[(s0, s1, room)] along an outer edge: what lies behind it"""
    L = math.dist(a, b); u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); n = (-u[1], u[0]); R = [(Polygon(r["poly"]).buffer(.02), r) for r in P["rooms"] if not r["kind"].startswith("balcony")]; out = []
    k = max(1, round(L / STEP))
    for i in range(k):
        s = L * (i + .5) / k; ray = LineString([(a[0] + u[0] * s + n[0] * .05, a[1] + u[1] * s + n[1] * .05), (a[0] + u[0] * s + n[0] * depth, a[1] + u[1] * s + n[1] * depth)]); r = max(((g.intersection(ray).length, j) for j, (g, _) in enumerate(R)), default=(0, 0)); r = R[r[1]][1] if r[0] > .15 else None
        if out and out[-1][2] is r: out[-1][1] = L * (i + 1) / k
        else: out.append([L * i / k, L * (i + 1) / k, r])
    return out


def row(s0, s1, w, gap, sill, head):
    """windows of one width at equal distances, `gap` from the ends of a room at least"""
    n = int((s1 - s0 - gap) / (w + gap))
    if n < 1: n, w = 1, s1 - s0 - 2 * min(gap, .4)
    if w < .5: return []
    g = (s1 - s0 - n * w) / (n + 1); return [{"s0": round(s0 + g + i * (w + g), 3), "s1": round(s0 + g + i * (w + g) + w, 3), "sill": sill, "head": head} for i in range(n)]


def fit(P, style, role, h):
    """runs for every edge of the outline; P is changed in place"""
    if not P.get("outline") or not P["rooms"] or role not in ("ground", "office"): return
    out = P["outline"]; g = Polygon(out); out = out if g.exterior.is_ccw else out[::-1]; doors = [(f, d) for f in P["facade"] for d in f.get("doors") or []]; runs, count = [], 0; main = style["main"]; shop = role == "ground" and style["ground"] == "glazed"; head = min(style["head"], (h or 3.6) - .75)
    for i, (a, b) in enumerate(zip(out, [*out[1:], out[0]])):
        L = math.dist(a, b)
        if L < .5: continue
        S = stretches(P, a, b); win = []; bright = sum(q[1] - q[0] for q in S if q[2] and q[2]["kind"] in BRIGHT); own = [d for f, d in doors if LineString([a, b]).distance(Point(d["c"])) < .5]; f = {"id": f"rule-{i + 1}", "a": a, "b": b, "doors": own, "src": "rule"}
        if L > 2.4 and bright > .75 * L and (shop or main == "curtain"): runs.append({**f, "kind": "curtain", "windows": []}); count += 1; continue
        for s0, s1, r in S:
            if r is None or s1 - s0 < 1.1 or L < 2.4: continue                    # returns of a recess stay plain
            free = [(s0, s1)]                                                    # beside the doors of this side
            for d in own: c = (d["c"][0] - a[0]) * (b[0] - a[0]) / L + (d["c"][1] - a[1]) * (b[1] - a[1]) / L; free = [v for x, y in free for v in ((x, min(y, c - d["w"] / 2 - .15)), (max(x, c + d["w"] / 2 + .15), y)) if v[1] - v[0] > 1.]
            for x, y in free:
                if r["kind"] in SMALL: win += row((x + y) / 2 - .6, (x + y) / 2 + .6, .6, .3, max(1.5, head - .9), head)
                elif r["kind"] in BRIGHT: win += row(x, y, 2.4, .25, style["sill"], head) if main == "bands" else row(x, y, 1.5, 1.0, style["sill"], head)
        runs.append({**f, "kind": "punched", "windows": win}); count += len(win)
    for i, f in enumerate(runs):                                                 # … or are glazed like the fronts on both sides of them
        L = math.dist(f["a"], f["b"]); beside = runs[i - 1], runs[(i + 1) % len(runs)]
        if f["kind"] == "punched" and .9 < L < 2.4 and all(math.dist(p, q) < .05 for p, q in ((beside[0]["b"], f["a"]), (f["b"], beside[1]["a"]))) and all(q["kind"] == "curtain" and math.dist(q["a"], q["b"]) >= 2.4 for q in beside) and any(q[2] and q[2]["kind"] in BRIGHT for q in stretches(P, f["a"], f["b"])): f["kind"] = "curtain"; count += 1
    P["facade"] = runs; P["filled"].append(f"no windows in the drawing: {count} windows and glazed fronts by rule ({main})")


def entrance(P, role):
    """a ground floor nobody can enter gets a sliding door into its lobby, in the middle of the longest front the lobby has"""
    if role != "ground" or not P["facade"]: return
    halls = [r for r in P["rooms"] if r["kind"] == "lobby"] or [r for r in P["rooms"] if r["kind"] == "corridor"]; best = None
    for r in halls:
        g = Polygon(r["poly"]).buffer(.75)
        if any(g.contains(Point(d["c"])) for f in P["facade"] for d in f.get("doors") or []): return
        if any(g.contains(Point(d["c"])) and Polygon(P["outline"]).exterior.distance(Point(d["c"])) < .6 for d in P["doors"]): return
    for f in P["facade"]:
        for s0, s1, r in stretches(P, f["a"], f["b"]):
            if r in halls and s1 - s0 > 2.6 and (best is None or (f["kind"] in GLAZED, s1 - s0) > best[0]): best = ((f["kind"] in GLAZED, s1 - s0), f, (s0 + s1) / 2)
    if not best: return
    _, f, s = best; a, b = f["a"], f["b"]; L = math.dist(a, b); W = 1.8
    if f["kind"] in GLAZED and len(f.get("stations") or []) > 3: s = min(((p + q) / 2 for p, q in zip(f["stations"][:-1], f["stations"][1:])), key=lambda v: abs(v - s))       # its axis in the middle of a bay
    f["windows"] = [w for w in f.get("windows") or [] if w["s1"] < s - W / 2 - .2 or w["s0"] > s + W / 2 + .2]
    f.setdefault("doors", []).append({"id": "rule-entrance", "kind": "sliding", "c": [round(a[0] + (b[0] - a[0]) * s / L, 4), round(a[1] + (b[1] - a[1]) * s / L, 4)], "w": W, "h": 2.4, "hinge": None, "open_to": None, "src": "rule"}); P["filled"].append(f"no entrance in the drawing: sliding door at {f['doors'][-1]['c']}")
