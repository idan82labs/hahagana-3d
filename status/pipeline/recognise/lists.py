"""lists - sizes of doors and windows that stand in the lists of the set only: a mark beside the opening (D3, W-12), its width, height and sill in a table on another sheet."""
import gzip
import json
import re
import statistics

from words import SIZE, plain

MARK = re.compile(r"(?:([A-Za-z\u05d0-\u05ea]{1,3})\s*[-.]?\s*(\d{1,3})([a-z\u05d0-\u05ea]?)|(\d{1,3})\s*-\s*([A-Za-z\u05d0-\u05ea]{1,3}))")
HEAD = (("sill", r"(?:גובה\s+)?(?:אדן|סף).{0,8}|(?:sill|brh).{0,9}"),
        ("size", r"(?:מידות|מידה|גודל|sizes?|dimensions?|w\s*x\s*h).{0,9}"),
        ("w", r"רוחב.{0,9}|width.{0,9}|w\.?"),
        ("h", r"גובה.{0,9}|height.{0,9}|h\.?"),
        ("mark", r"סימון|סימן|סימול|סוג|מס'?|מספר|פריט|פרט|(?:door|window)?\s*(?:mark|type|tag|no\.?|number|code|id)"))
NUMBER = re.compile(r"(\d{1,4}(?:[.,]\d{1,3})?)\s*(?:mm|cm|m|מ\"מ|ס\"מ|מ')?")


def mark(s):
    """a mark as one writes it in a list and beside an opening: 'D-3', 'D3' and 'd 03' are the same"""
    m = MARK.fullmatch(plain(s))
    return f"{(m.group(1) or m.group(5)).upper()}-{int(m.group(2) or m.group(4))}{(m.group(3) or '').upper()}" if m else None


def table(T, own=None):
    """[{mark: (w, h, sill)}] of the lists among the texts of one sheet, the numbers as they are printed. own: list that gets the texts of the marks in them"""
    head = []
    for t in T:
        s = plain(t["s"]).lower()
        k = next((k for k, r in HEAD if re.fullmatch(r, s)), None)
        if k and abs(t.get("rot", 0)) < 5:
            head.append((k, t))
    out = []
    for k, w in head:
        if k not in ("w", "size"):
            continue
        line = [(q, t) for q, t in head if abs(t["at"][1] - w["at"][1]) < .8 * w["h"]]
        near = lambda q: min((t for p, t in line if p == q), key=lambda t: abs(t["at"][0] - w["at"][0]), default=None)
        C = {k: w, "mark": near("mark"), "h": near("h") if k == "w" else None, "sill": near("sill")}
        if not C["mark"] or k == "w" and not C["h"]:
            continue
        far = 1.5 * max(abs(t["at"][0] - w["at"][0]) for q, t in C.items() if t and q != "sill")      # another table beside it has a sill of its own
        C = {q: t for q, t in C.items() if t and abs(t["at"][0] - w["at"][0]) <= (2 if q == "sill" else 1) * far}
        x0, x1 = min(t["at"][0] for t in C.values()) - far, max(t["at"][0] for t in C.values()) + far
        cells = {id(t): q for q, t in C.items()}                       # every cell belongs to the nearest heading of the line, also to those that say something else
        top = [t for t in T if abs(t["at"][1] - w["at"][1]) < .8 * w["h"] and x0 < t["at"][0] < x1]
        of = lambda t: cells.get(id(min(top, key=lambda c: abs(c["at"][0] - t["at"][0]))))
        below = sorted((t for t in T if x0 < t["at"][0] < x1 and t["at"][1] < w["at"][1] - .8 * w["h"]), key=lambda t: -t["at"][1])
        R, last, step = {}, w["at"][1], None
        for m in (t for t in below if of(t) == "mark"):
            y = m["at"][1]
            if step and last - y > 2.3 * step:
                break                                                   # the end of the table
            step = step or last - y
            last = y
            name = mark(m["s"])
            if not name:
                continue
            row = {of(t): plain(t["s"]) for t in below if abs(t["at"][1] - y) < .4 * step}
            if k == "size":
                q = SIZE.match(row.get("size", ""))
                v = q and (float(q.group(1)), float(q.group(2)))
            else:
                q = [NUMBER.fullmatch(row.get(c, "")) for c in ("w", "h")]
                v = tuple(float(x.group(1).replace(",", ".")) for x in q) if all(q) else None
            q = NUMBER.fullmatch(row.get("sill", ""))
            if v and own is not None:
                own.append(m)
            if v:
                R[name] = (*v, float(q.group(1).replace(",", ".")) if q else None)
        if len(R) > 1:
            out.append(R)
    return out


def read(files):
    """{mark: {w, h, sill}} in metres of all sheets; a mark with two sizes says nothing"""
    out, odd = {}, set()
    for f in files:
        with gzip.open(f, "rt", encoding="utf-8") as g:
            T = json.load(g).get("texts") or []
        for R in table(T):
            k = statistics.median(v[1] for v in R.values())            # doors and windows are .5 to 4 m high: that tells the unit of the table
            k = 1000 if k > 450 else 100 if k > 10 else 1
            for name, (w, h, sill) in R.items():
                v = dict(w=round(w / k, 3), h=round(h / k, 3), sill=None if sill is None else round(sill / k, 3))
                if out.setdefault(name, v) != v:
                    odd.add(name)
    return {k: v for k, v in out.items() if k not in odd}


def beside(notes, marks, T=()):
    """marks among the texts T of a plan become the sizes that the list gives them; those of a list that stands beside the plan are none"""
    left, own = [], []
    table(T, own)
    for t in notes["names"]:
        v = marks.get(mark(t["s"]) or "") if not any(t is o for o in own) else None
        if v:
            notes["sizes"].append(dict(at=t["at"], w=v["w"], h=v["h"], sill=v["sill"], rot=t["rot"], th=t["h"], mark=mark(t["s"])))
        else:
            left.append(t)
    notes["names"] = left
