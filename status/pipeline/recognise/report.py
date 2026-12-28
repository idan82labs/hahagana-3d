"""report - stage `check`: the plans drawn over their sheets, printed against drawn numbers, storeys over each other, the open questions (ask.py) and what was read with doubt.

Writes ROOT/report/: index.html, plan-<level>.jpg, stack.jpg, q/<id>-<n>.jpg (cut-outs of the places a question is about), questions.json."""
import html
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import ask
import correct
import floors
import units
from geom import Frame, left, polys, rect, unit
from look import Canvas
from root import HOME, ROOT, WORK
from sheet import Sheet

# BGR colours of rooms and walls
ROOM = {"office": (120, 200, 120), "retail": (120, 200, 200), "lobby": (90, 190, 255), "corridor": (130, 215, 255), "stairs": (200, 120, 200), "mamad": (90, 90, 230), "shaft": (120, 120, 120), "utility": (190, 170, 120),
        "wc": (230, 170, 60), "wc_m": (230, 170, 60), "wc_f": (230, 150, 110), "wc_acc": (230, 200, 60), "meeting": (110, 170, 215), "management": (160, 200, 120), "parking": (200, 200, 170), "terrace": (170, 220, 190), "balcony_shared": (150, 230, 190), "balcony_assigned": (150, 230, 190)}
WALL = {"core": (60, 40, 40), "mamad": (30, 30, 150), "ext_solid": (120, 40, 0), "demising": (0, 100, 0), "partition": (0, 120, 180), "partition_glass": (220, 180, 0), "wc": (180, 80, 0), "shaft": (90, 90, 90), "parapet": (180, 0, 180)}
RED, BLUE = (40, 40, 220), (220, 90, 20)
E = lambda s: html.escape(str(s if s is not None else ""))


def read(p, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


class Over:
    """one storey: its sheet, seen in the frame of the building"""

    def __init__(s, plan):
        s.plan = plan
        rec = next((q for q in (read(WORK / "sheets.json", {}) or {}).get("sheets", []) if q["sheet"] == plan["source"].get("sheet")), None)
        s.sheet = None
        if rec and rec.get("draw") and (ROOT / rec["draw"]).exists():
            s.sheet = Sheet(str(ROOT / rec["draw"]), turn=rec.get("turn") or 0, per_m=plan["source"]["per_m"], near=plan["source"].get("along"))
        m = plan["source"].get("pose") or [1, 0, 0, 1, 0, 0]
        s.M, s.t = np.array(m[:4]).reshape(2, 2), np.array(m[4:])

    def canvas(s, x0, y0, x1, y1, ppm, pale=.45):
        C = Canvas(x0, y0, x1, y1, ppm)
        if s.sheet is None:
            return C
        img = s.sheet.picture([ROOT, WORK, WORK.parent])
        if img is not None:                                       # the picture of the sheet, turned into the plan
            W = s.sheet.matrix()
            Mi = np.linalg.inv(s.M)
            A = W[:, :2] @ Mi @ np.array([[1 / ppm, 0], [0, -1 / ppm]])
            o = W[:, :2] @ (Mi @ (np.array([x0 + .5 / ppm, y1 - .5 / ppm]) - s.t)) + W[:, 2] - .5
            k = math.sqrt(abs(np.linalg.det(A)))
            src = cv2.GaussianBlur(img, (0, 0), .4 * k) if k > 1.4 else img
            C.im = cv2.warpAffine(src, np.column_stack([A, o]), (C.im.shape[1], C.im.shape[0]), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR, borderValue=(255, 255, 255))
            C.im = cv2.addWeighted(C.im, pale, np.full_like(C.im, 255), 1 - pale, 0)
        else:
            L = s.sheet.lines
            C.segs(np.hstack([L[:, :2] @ s.M.T + s.t, L[:, 2:] @ s.M.T + s.t]), (190, 190, 190))
        return C


def paint(C, P, lay=None, names=True, big=1.0):
    """the recognised plan and what is drawn inside its offices, in colours over the sheet"""
    inner = [o.get("plan") or {} for o in (lay or {}).values()]
    for r in P["rooms"]:
        C.fill(Polygon(r["poly"], r.get("holes")), ROOM.get(r["kind"], (200, 200, 200)), .30)
    for w in P["walls"] + [w for o in inner for w in o.get("walls", [])]:
        C.fill(rect(w["a"], w["b"], w["t"]), WALL.get(w["kind"], (0, 0, 0)), .62)
    for o in P["solids"]:
        C.fill(correct.geometry(o), (40, 40, 40), .8)
    for f in P["facade"]:
        a, b = np.array(f["a"]), np.array(f["b"])
        u = unit(b - a)
        n = left(u)
        L = math.dist(a, b)
        if f["kind"] != "punched":
            C.fill(rect(a + n * f["depth"] / 2, b + n * f["depth"] / 2, f["depth"]), (255, 200, 0), .5)
            for x in f["stations"]:
                C.line(a + u * x, a + u * x + n * f["depth"], (150, 60, 0), 2)
        for w in f["windows"]:
            C.fill(rect(a + u * w["s0"] + n * f["depth"] / 2, a + u * w["s1"] + n * f["depth"] / 2, f["depth"]), (255, 220, 0), .75)
    for d in ask.doors_of(P, lay):
        w = d["w"]
        if d.get("hinge") and d.get("open_to"):
            for h, o in ((d["hinge"], d["open_to"]), (d.get("hinge2"), d.get("open_to2"))):
                if h:
                    C.line(h, o, RED, 2)
                    r, a1 = math.dist(h, o), math.degrees(math.atan2(o[1] - h[1], o[0] - h[0]))
                    v = np.array(d["c"]) - h
                    a0 = math.degrees(math.atan2(v[1], v[0]))
                    da = (a0 - a1 + 180) % 360 - 180
                    C.arc(h, r, a1, a1 + (90 if da > 0 else -90), RED, 1)
        C.dot(d["c"], min(.12, w * .15), RED if d["kind"] != "elevator" else BLUE)
    for t in P["stairs"]:
        for f in t["flights"]:
            for a, b in f["treads"]:
                C.line(a, b, (180, 0, 160), 1)
            m0, m1 = np.mean(f["treads"][0], 0), np.mean(f["treads"][-1], 0)
            C.line(m0, m1, (180, 0, 160), 2)
            up = m1 if (m1 - m0) @ np.array(f["up"]) > 0 else m0
            C.dot(up, .12, (180, 0, 160))
    for e in P["elevators"]:
        c = e["car"]
        C.edge(Polygon(c), BLUE, 2)
        C.line(c[0], c[2], BLUE)
        C.line(c[1], c[3], BLUE)
    C.edge(Polygon(P["outline"]), (0, 140, 0), 2)
    for q in P.get("fixtures", []):
        w, d = q.get("wd") or (.4, .6)
        a = math.radians(q.get("rot", 0))
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        p = np.array(q["p"])
        C.edge(Polygon([p - u * w / 2 - v * d / 2, p + u * w / 2 - v * d / 2, p + u * w / 2 + v * d / 2, p - u * w / 2 + v * d / 2]), (200, 120, 0), 2)
        C.line(p - u * w / 2 - v * d / 2, p + u * w / 2 - v * d / 2, (200, 60, 0), 3)          # its back
    if names:
        for r in P["rooms"]:
            if r["area_poly"] < 2.5:
                continue
            v = ask.fits(r)[1] if r.get("area_printed") else r["area_poly"]
            t = [r["id"], (f"{r['area_printed']:g} | " if r.get("area_printed") else "") + f"{v:.1f} m2"]
            q = C.px([r["label"]])[0] // 16
            h = .42 * big
            for i, x in enumerate(t):
                (w, hh), _ = cv2.getTextSize(x, cv2.FONT_HERSHEY_SIMPLEX, h, 1)
                p = (int(q[0] - w / 2), int(q[1] + (i + .2) * (hh + 6)))
                cv2.putText(C.im, x, p, cv2.FONT_HERSHEY_SIMPLEX, h, (255, 255, 255), 3, cv2.LINE_AA)
                cv2.putText(C.im, x, p, cv2.FONT_HERSHEY_SIMPLEX, h, (0, 0, 0), 1, cv2.LINE_AA)


# ------------------------------------------------------------------------------------------------------ numbers
def dims(over, reach=.35):
    """printed dimensions against the plan: [dict(m, drawn, walls, a, b)]; `walls` = between the recognised faces or axes next to both ends"""
    s, P = over.sheet, over.plan
    if s is None:
        return []
    F = []
    for w in P["walls"]:
        a, b = np.array(w["a"]), np.array(w["b"])
        u, L = unit(b - a), math.dist(a, b)
        F.append((left(u), left(u) @ a, u, u @ a, L, w["t"]))
    out = []
    for d in s.dims:
        a, b = (np.array(d[k]) @ over.M.T + over.t for k in "ab")
        L = math.dist(a, b)
        if L < .05:
            continue
        u = (b - a) / L
        ends = []
        for p in (a, b):
            best = None
            for n, c, v, v0, l, t in F:
                if abs(abs(n @ u) - 1) > 1e-3 or not v0 - 25 < v @ p < v0 + l + 25:
                    continue
                e = (c - n @ p) * (n @ u)                             # from the end of the dimension to the axis, along the dimension
                for x in (e, e - t / 2, e + t / 2):
                    if abs(x) < reach and (best is None or abs(x) < abs(best)):
                        best = x
            ends.append(best)
        out.append(dict(m=d["m"], s=d.get("s"), a=a, b=b, drawn=L, walls=None if None in ends else L + ends[1] - ends[0]))
    return out


def rooms(P):
    """printed areas against drawn ones"""
    rows = []
    for r in P["rooms"]:
        if r.get("area_printed"):
            d, v = ask.fits(r)
            rows.append(dict(id=r["id"], kind=r["kind"], name=r["name_he"] or r["name_en"], printed=r["area_printed"], net=r["area_poly"], gross=r.get("area_gross") or r["area_poly"], off=d / r["area_printed"], bad=ask.bad_fit(r)))
    return rows


def audit(plans):
    """the checks that the plans measured by hand have to pass (pipeline/plan/plantools.py), {level: [what is wrong]}"""
    out = {}
    try:
        sys.path.insert(0, str(HOME / "pipeline/plan"))
        import contextlib
        import io
        import plantools as pt
        pt.DATA = HOME / "data"
        pt._mem["cat"] = pt._catalog()
        pt.dims, pt.labels, pt.page_of = (lambda l: []), (lambda l: []), (lambda l: l)
        for lv, P in plans.items():
            Q = {**P, "rooms": [{**r, "area_printed": None} for r in P["rooms"]], "dims": []}
            with contextlib.redirect_stdout(io.StringIO()):
                r = pt.audit(lv, Q, {}, verbose=False)
            out[lv] = [f"{k}: {t}" for k, c in r["checks"].items() for t in c["detail"]]
    except Exception as e:                                       # the report must come out in any case
        out.setdefault("", []).append(f"checks did not run: {type(e).__name__}: {e}")
    return out


# ------------------------------------------------------------------------------------------------------ page
CSS = """:root{color-scheme:light dark;--b:#8884}body{font:16px/1.45 system-ui,sans-serif;margin:0 auto;max-width:1200px;padding:12px}h1{font-size:1.4em}h2{font-size:1.2em;margin-top:2em;border-top:2px solid var(--b);padding-top:.7em}
img{max-width:100%;height:auto;background:#fff}table{border-collapse:collapse;font-size:.88em}td,th{border:1px solid var(--b);padding:3px 7px;text-align:start}.w{overflow-x:auto}.bad{background:#f443}.mid{background:#fb03}.ok{background:#4a42}
code{font:.85em/1.4 ui-monospace,monospace;background:#8882;padding:2px 5px;border-radius:4px;word-break:break-word;display:inline-block}.q{border:1px solid var(--b);border-radius:8px;padding:8px 10px;margin:10px 0;display:flex;gap:12px;flex-wrap:wrap}.q>div{flex:1 1 260px;min-width:0}.q>.i{flex:0 1 auto;display:flex;gap:8px;flex-wrap:wrap}.q img{width:260px;max-width:86vw}
.k span{display:inline-block;margin:2px 10px 2px 0;white-space:nowrap}.k i{display:inline-block;width:1em;height:1em;margin-inline-end:4px;vertical-align:-.15em;border-radius:3px}nav a{margin-inline-end:12px}small{opacity:.75}"""


def where(q):
    """'L02 (12.3, 4.5)' of a place"""
    return " ".join(str(v) for v in (q["level"] or "", f"({q['at'][0]:.1f}, {q['at'][1]:.1f})" if q["at"] else "") if v)


def value(v):
    return "; ".join(f"{k}: {value(x)}" for k, x in v.items()) if isinstance(v, dict) else ", ".join(value(x) for x in v) if isinstance(v, (list, tuple)) else "" if v is None else str(v)


def page(B, plans, Q, st, doubts, rec, D, extra):
    css = lambda c: f"rgb({c[2]},{c[1]},{c[0]})"
    h = [f"<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{E((B.get('name') or {}).get('en') or ROOT.name)}: plans checked</title><style>{CSS}</style>"]
    h.append(f"<h1>{E((B.get('name') or {}).get('en') or ROOT.name)}: what was read from the plans</h1><p>{len(plans)} storeys drawn, {sum(len(p['walls']) for p in plans.values())} walls, {sum(len(ask.doors_of(p, extra['lays'].get(k))) for k, p in plans.items())} doors, {sum(1 for p in plans.values() for r in p['rooms'] if r['kind'] == 'office')} offices. "
             f"<b>{len(Q) or 'No'} question{'' if len(Q) == 1 else 's'}</b>{', the one that changes most first' if len(Q) > 1 else ''}. Every question says what was assumed; if that is right, nothing has to be done. If not, the line below it settles it: lines that begin with {{ go into <code>corrections.json</code>, which looks like this as a whole: <code>{{\"items\": [line, line]}}</code>; everything else goes into <code>building.json</code>. "
             "Coordinates are metres in the plan, the grid in the pictures has squares of 5 m. Then run <code>showcase.py run</code> again.</p>")
    h.append("<nav>" + " ".join(f"<a href='#{E(l)}'>{E(l)}</a>" for l in plans) + " <a href='#stack'>storeys over each other</a> <a href='#doubt'>read with doubt</a></nav>")
    h.append("<h2>Questions</h2>" + ("" if Q else "<p>Nothing is open.</p>"))
    for n, q in enumerate(Q):
        img = "".join(f"<a href='q/{f}'><img loading=lazy src='q/{f}' alt=''></a>" for f in q.get("img") or [])
        P = q.get("places") or [q]
        spots = "; ".join(E(where(p)) + (f" <span dir=auto>{E(p['what'])}</span>" if p.get("what") and q.get("places") else "") for p in P if p["level"] or p["at"])
        h.append(f"<div class=q id='q{q['id']}'><div><b>{n + 1}.</b> <span dir=auto>{E(q['what'])}</span><br><small>{'where: ' + spots + '<br>' if spots else ''}assumed: <span dir=auto>{E(value(q['assumed']))}</span></small><br>{'<code>' + E(q['answer']) + '</code>' if q['answer'] else ''}</div>{'<div class=i>' + img + '</div>' if img else ''}</div>")
    key = lambda T: "<p class=k>" + "".join(f"<span><i style='background:{css(c)}'></i>{E(k)}</span>" for k, c in T.items()) + "</p>"
    for lv, P in plans.items():
        s = P["source"]
        h.append(f"<h2 id='{E(lv)}'>{E(lv)}</h2><p><span dir=auto>{E(s.get('title') or '')}</span> <small>({E(s.get('sheet'))}, scale {s['per_m']:.4f} units per metre; shown for {E(', '.join(P['applies_to']))})</small></p><a href='plan-{E(lv)}.jpg'><img src='plan-{E(lv)}.jpg' alt='plan {E(lv)}'></a>")
        h.append("<details><summary>colours</summary>Areas:" + key(ROOM) + "Walls:" + key(WALL) + "</details>")
        R = rooms(P)
        rest = [r for r in P["rooms"] if not r.get("area_printed")]
        if R:
            h.append("<div class=w><table><tr><th>room<th>name<th>kind<th>printed m²<th>drawn, net<th>to the middle of the walls<th>nearest differs by")
            for r in sorted(R, key=lambda r: r["id"]):
                c = "ok" if not r["bad"] else "mid" if abs(r["off"]) < .12 else "bad"
                h.append(f"<tr class={c}><td>{E(r['id'])}<td dir=auto>{E(r['name'])}<td>{E(r['kind'])}<td>{r['printed']:g}<td>{r['net']:.1f}<td>{r['gross']:.1f}<td>{100 * r['off']:+.1f} %")
            h.append("</table></div>")
        if rest:
            h.append(f"<details><summary>{len(rest)} areas without a printed size</summary><div class=w><table><tr><th>room<th>name<th>kind<th>m²<th>sure" + "".join(f"<tr class={'ok' if r.get('sure', 1) >= .8 else 'mid' if r.get('sure', 1) >= .5 else 'bad'}><td>{E(r['id'])}<td dir=auto>{E(r['name_he'])}<td>{E(r['kind'])}<td>{r['area_poly']:.1f}<td>{r.get('sure', 1):.2f}" for r in rest) + "</table></div></details>")
        T = D[lv]
        if T:
            e = [abs(t["walls"] - t["m"]) for t in T if t["walls"] is not None]
            f = [t for t in T if t["walls"] is not None and abs(t["walls"] - t["m"]) > .04]
            h.append(f"<p>{len(T)} printed dimensions: the scale differs by {100 * np.median([t['drawn'] / t['m'] - 1 for t in T]):+.2f} %; {len(e)} of them end at walls that were found, {sum(x <= .02 for x in e)} within 2 cm, {sum(x <= .05 for x in e)} within 5 cm.</p>")
            if f:
                h.append(f"<details><summary>{len(f)} dimensions that do not fit</summary><div class=w><table><tr><th>printed<th>between the walls found<th>differs by<th>from<th>to" + "".join(f"<tr class=mid><td>{t['m']:.2f}<td>{t['walls']:.2f}<td>{100 * (t['walls'] - t['m']):+.0f} cm<td>{E(np.round(t['a'], 1).tolist())}<td>{E(np.round(t['b'], 1).tolist())}" for t in sorted(f, key=lambda t: -abs(t["walls"] - t["m"]))) + "</table></div></details>")
        done = rec["done"].get(lv)
        if done:
            h.append("<p>From corrections.json: " + "; ".join(f"{n}: {E(w or 'nothing found there')}" for n, w in done) + "</p>")
    h.append("<h2 id=stack>Storeys over each other</h2><img src='stack.jpg' alt='walls of the cores and columns of all storeys, one colour each'><p class=k>" + extra["key"] + "</p>")
    h.append("<div class=w><table><tr><th>storeys<th>lifts together<th>off<th>stairs<th>off<th>columns<th>off<th>core walls that lie on each other")
    c = lambda r: f"<td>{r['together']} of {min(r['n'])}<td>{'' if r['off'] is None else f'{1000 * r['off']:.0f} mm (most {1000 * r['worst']:.0f})'}"
    for r in st:
        h.append(f"<tr class={'ok' if (r['core'] or 0) > .9 else 'mid' if (r['core'] or 0) > .7 else 'bad'}><td>{E(r['a'])} / {E(r['b'])}{c(r['lifts'])}{c(r['stairs'])}{c(r['columns'])}<td>{'' if r['core'] is None else f'{100 * r['core']:.0f} %'}")
    h.append("</table></div><div class=w><table><tr><th>storey<th>laid over<th>likeness<th>wall faces used<th>middle difference<th>scale changed by" + "".join(f"<tr><td>{E(k)}<td>{E(a['ref'])}<td>{a['score']:.2f}<td>{E(a.get('n') or '')}<td>{1000 * (a.get('error') or 0):.1f} mm<td>{100 * (a.get('k', 1) - 1):+.3f} %" for k, a in rec["align"].items()) + "</table></div>")
    h.append(f"<h2 id=doubt>Read with doubt</h2><p>{len(doubts)} things that were found, but not surely, or that do not quite fit. Nothing has to be done about them; they are the places to look at first if the model looks wrong somewhere.</p>")
    if doubts:
        h.append(f"<details {'open' if len(doubts) < 30 else ''}><summary>the list</summary><div class=w><table><tr><th>storey<th>where<th>what<th><th>sure" + "".join(f"<tr><td>{E(d['level'])}<td>{E(f'({d['at'][0]:.1f}, {d['at'][1]:.1f})' if d['at'] else '')}<td>{E(d['kind'])}<td dir=auto>{E(d['what'])}<td>{'' if d['sure'] is None else f'{100 * d['sure']:.0f} %'}" for d in doubts) + "</table></div></details>")
    h.append(f"<p><small>recognised in {rec['seconds']} s; +x of the plan points to {rec['bearing']}° on the compass</small></p>")
    return "\n".join(h)


def grid(C, x0, y0, x1, y1):
    for x in range(math.ceil(x0 / 5) * 5, int(x1) + 1, 5):
        C.line((x, y0), (x, y1), (225, 225, 225))
        C.text((x + .05, y0 + .1), str(x), (120, 120, 120), .4)
    for y in range(math.ceil(y0 / 5) * 5, int(y1) + 1, 5):
        C.line((x0, y), (x1, y), (225, 225, 225))
        C.text((x0 + .05, y + .1), str(y), (120, 120, 120), .4)


def cutout(s, file, px=1000):
    """the drawing itself, small, for a question about what it shows"""
    im = cv2.imread(str(ROOT / s["image"])) if s.get("image") else None
    if im is None:
        return False
    k = min(1, px / max(im.shape[:2]))
    return cv2.imwrite(str(file), cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 80])


def lost(L, say=print):
    """no plan came out of these sheets: [(storey, sheet, reason, traceback)] -> a report that holds nothing but this question. Exit code 3"""
    out = ROOT / "report"
    out.mkdir(parents=True, exist_ok=True)
    Q, h = [], []
    for lv, s, why, trace in L:
        q = dict(id=f"lost-{lv}", level=lv, what=f"no plan could be made of {s['sheet']} ({lv}): {why}", at=None, assumed="nothing is built", sure=0.0, stop=True,
                 answer='a cleaner drawing in input/ (best the PDF or DXF of the drawing program; if several plans stand on this page, give each plan its own page), or building.json, "sheets": "kind", "level" or "scale" of this sheet; "kind": "ignore" leaves it out')
        Q.append(q)
        h.append(f"<h2>{E(q['what'])}</h2><p>{E(q['answer'])}</p>")
        if cutout(s, out / f"lost-{lv}.jpg", 1600):
            h.append(f"<img src='lost-{lv}.jpg' style='max-width:100%'>")
        if trace:
            (WORK / f"recognise_{lv}.err").write_text(trace, encoding="utf-8")
        say(f"STOP: {q['what']}\n  answer: {q['answer']}")
    (out / "index.html").write_text("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Report</title><body style='font:16px/1.5 system-ui;margin:16px;max-width:900px'>" + "".join(h), encoding="utf-8")
    (out / "questions.json").write_text("[\n" + ",\n".join(" " + json.dumps(q, ensure_ascii=False) for q in Q) + "\n]\n", encoding="utf-8")
    return 3


def stage(say=print):
    B, S, rec = read(ROOT / "building.json", {}), read(WORK / "sheets.json", {}), read(WORK / "recognise.json")
    if rec is None:
        raise SystemExit("work/recognise.json is missing: run the stage `plan` first")
    L = read(ROOT / "data/levels.json")
    lv = [l["id"] for l in L["levels"]]
    plans = {f.stem: read(f) for f in sorted((ROOT / "data/plan").glob("*.json"), key=lambda f: units.order(f.stem)) if f.stem in lv}
    plans = {k: P for k, P in plans.items() if (P.get("source") or {}).get("kind") != "rule"}      # a roof made by rule: no drawing to compare it with, run.py asks about it
    out = ROOT / "report"
    (out / "q").mkdir(parents=True, exist_ok=True)
    for f in [*out.glob("plan-*.jpg"), *(out / "q").glob("*.jpg")]:
        f.unlink()
    overs = {k: Over(P) for k, P in plans.items()}
    st = floors.stack(plans)
    D = {k: dims(o) for k, o in overs.items()}
    lays = {k: read(ROOT / "data/layouts" / f"{k}.json", {}) for k in plans}
    asked = ask.collect(B, S, rec, plans, lays, st, audit(plans), read(WORK / "heights.json", {}), {l["id"]: l["role"] for l in L["levels"]})
    Q = asked.list()
    for k, P in plans.items():
        c = np.array((P.get("slab") or {}).get("outer") or P["outline"])
        x0, y0, x1, y1 = c[:, 0].min() - 2, c[:, 1].min() - 2, c[:, 0].max() + 2, c[:, 1].max() + 2
        ppm = min(60, 2400 / (x1 - x0), 2400 / (y1 - y0))
        C = overs[k].canvas(x0, y0, x1, y1, ppm)
        grid(C, x0, y0, x1, y1)
        paint(C, P, lays[k])
        for n, q in enumerate(Q):
            for p in q.get("places") or [q]:
                if p["level"] == k and p["at"]:
                    C.dot(p["at"], .45, (0, 0, 255), 2)
                    C.text((p["at"][0] + .5, p["at"][1] + .3), str(n + 1), (0, 0, 255), .6, 2)
        cv2.imwrite(str(out / f"plan-{k}.jpg"), C.im, [cv2.IMWRITE_JPEG_QUALITY, 84])
        say(f"{k}: picture, {len(rooms(P))} printed areas, {len(D[k])} printed dimensions")
    for q in Q:                                                  # a cut-out of the first three places of every question
        q["img"] = []
        for p in [p for p in q.get("places") or [q] if p["level"] in plans and p["at"]][:3]:
            (x, y), r = p["at"], 4.0
            C = overs[p["level"]].canvas(x - r, y - r * .75, x + r, y + r * .75, 60, .7)
            paint(C, plans[p["level"]], lays[p["level"]], False)
            C.dot(p["at"], .5, (0, 0, 255), 3)
            q["img"].append(f"{q['id']}-{len(q['img']) + 1}.jpg")
            cv2.imwrite(str(out / "q" / q["img"][-1]), C.im, [cv2.IMWRITE_JPEG_QUALITY, 80])
        for s in [s for s in (S or {}).get("sheets", []) if not q["img"] and (q["what"].startswith(s["sheet"] + ":") or any(p.get("what") == s["sheet"] for p in q.get("places") or ()))][:3]:
            name = f"{q['id']}-{len(q['img']) + 1}.jpg"
            q["img"] += [name] * bool(cutout(s, out / "q" / name))
    # all cores and columns in one picture
    hue = lambda i, n: tuple(int(v) for v in cv2.cvtColor(np.uint8([[[int(170 * i / max(1, n)), 200, 190]]]), cv2.COLOR_HSV2BGR)[0, 0])
    A = np.vstack([np.array(P["outline"]) for P in plans.values()])
    x0, y0, x1, y1 = A[:, 0].min() - 1, A[:, 1].min() - 1, A[:, 0].max() + 1, A[:, 1].max() + 1
    C = Canvas(x0, y0, x1, y1, min(50, 2000 / (x1 - x0)))
    grid(C, x0, y0, x1, y1)
    key = ""
    for i, (k, P) in enumerate(plans.items()):
        c = hue(i, len(plans))
        for w in P["walls"]:
            if w["kind"] in ("core", "mamad"):
                C.edge(rect(w["a"], w["b"], w["t"]), c, 1)
        for o in P["solids"]:
            C.edge(correct.geometry(o), c, 2)
        C.edge(Polygon(P["outline"]), c, 1)
        key += f"<span><i style='background:rgb({c[2]},{c[1]},{c[0]})'></i>{E(k)}</span>"
    cv2.imwrite(str(out / "stack.jpg"), C.im, [cv2.IMWRITE_JPEG_QUALITY, 84])
    (out / "index.html").write_text(page(B, plans, Q, st, asked.doubts, rec, D, dict(key=key, lays=lays)), encoding="utf-8")
    for q in Q:
        q.pop("img", None)
    (out / "questions.json").write_text("[\n" + ",\n".join(" " + json.dumps(q, ensure_ascii=False) for q in Q) + "\n]\n", encoding="utf-8")
    say(f"report/index.html: {len(Q)} questions" + (", first: " + Q[0]["what"] if Q else ""))
    halt = [q for q in Q if q.get("stop")]
    for q in halt:
        say(f"STOP: {q['what']}\n  answer: {q['answer']}")
    return 3 if halt else 0
