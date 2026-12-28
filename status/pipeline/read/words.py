"""Text of drawings: glyphs with positions -> lines of text in logical order.

CAD programs store Hebrew in visual order, in logical order, or letter by letter. What counts is therefore only where a
glyph stands on the paper: glyphs are put into lines by position, read from left to right along the line, and the
visual string is turned into the logical one (`logical`)."""
import math
import re
import unicodedata

RTL = re.compile(r"[\u0590-\u05ff\u0600-\u06ff\ufb1d-\ufdff\ufe70-\ufeff]")
CTRL = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad]")
_MIRROR = str.maketrans("()[]{}<>«»", ")(][}{><»«")
_NUM = r"[+\-±−–]?\d+(?:[.,:/'\"\-–x×*]\d+)*[+\-−±%°]?"
_LTR = re.compile(r"[A-Za-z\u00c0-\u024f\u0370-\u03ff\u0400-\u04ff]")


def logical(v):
    """the visual string of one line (glyphs from left to right) in reading order

    A line with Hebrew runs from right to left: the whole is turned round, and what runs from left to right inside it
    (numbers with their signs and separators, Latin words with the spaces between them) is turned back."""
    if not RTL.search(v):
        return v
    # pieces of the visual line: numbers, Latin words, everything else letter by letter
    parts = [m.group() for m in re.finditer(_NUM + r"|[A-Za-z\u00c0-\u024f\u0370-\u03ff\u0400-\u04ff][A-Za-z0-9\u00c0-\u024f\u0370-\u03ff\u0400-\u04ff.&'_/\-]*|.", v, re.S)]
    # Latin words keep their order when only spaces or signs stand between them (a number after a Latin word belongs to it)
    out, i = [], 0
    kind = lambda p: "L" if _LTR.match(p) else "N" if re.match(r"[+\-±−–]?\d", p) else "R" if RTL.match(p) else "x"
    while i < len(parts):
        if kind(parts[i]) == "L" or (kind(parts[i]) == "N" and _next_latin(parts, i, kind)):
            j = last = i
            while j + 1 < len(parts) and kind(parts[j + 1]) != "R":
                j += 1
                if kind(parts[j]) in "LN":
                    last = j
                elif parts[j] in "/|-–—" and parts[j - 1] == " " and parts[j + 1:j + 2] == [" "] and not _latin_behind(parts, j, kind):
                    break                                 # 'FLOOR 2 / 2' before a Hebrew word: the second number is the word's
            out.append("".join(parts[i:last + 1]))
            i = last + 1
        else:
            out.append(parts[i])
            i += 1
    s = "".join(p.translate(_MIRROR) if len(p) == 1 else _sign(p) for p in reversed(out))
    return _brackets(s)


def _next_latin(parts, i, kind):
    """a number belongs to a Latin word that follows it: '2 BHK' (but not two numbers side by side)"""
    j = i + 1
    while j < len(parts) and kind(parts[j]) == "x" and not parts[j].strip():
        j += 1
    return j < len(parts) and kind(parts[j]) == "L"


def _latin_behind(parts, j, kind):
    for p in parts[j + 1:]:
        if kind(p) in "LR":
            return kind(p) == "L"
    return True


def _sign(p):
    """'3.60+' as it looks in a line that runs from right to left is '+3.60'"""
    m = re.fullmatch(r"(\d[\d.,:/]*)([+\-−±])", p)
    return m.group(2) + m.group(1) if m else p


def _brackets(s):
    """some programs store the mirrored brackets, some the plain ones: an opening one comes first"""
    a, b = s.find("("), s.find(")")
    return s.translate(_MIRROR) if b >= 0 and (a < 0 or b < a) and s.count("(") == s.count(")") else s


# ---------------------------------------------------------------------------------------------- old encodings
_1255 = {0xe0 + i: chr(0x5d0 + i) for i in range(27)}      # Hebrew bytes of Windows shown as Latin letters: àáâ -> אבג
_862 = {0x80 + i: chr(0x5d0 + i) for i in range(27)}       # the same of DOS, still found in CAD fonts


def decode_old(texts):
    """[string] -> [string]: Hebrew that was stored in an old code page and comes out as àáâ or as control characters"""
    for table, lo, hi in ((_1255, 0xe0, 0xfa), (_862, 0x80, 0x9a)):
        n = sum(1 for t in texts for c in t if lo <= ord(c) <= hi)
        latin = sum(1 for t in texts for c in t if "a" <= c.lower() <= "z")
        words = sum(1 for t in texts for w in t.split() if len(w) > 1 and all(lo <= ord(c) <= hi or c in "\"'" for c in w))
        if n >= 4 and words >= 2 and not any(RTL.search(t) for t in texts) and (lo == 0x80 or words * 3 > latin / 5):
            return [t.translate(table) for t in texts]
    return texts


# ---------------------------------------------------------------------------------------------- glyphs -> lines
def assemble(glyphs, cap=.7):
    """glyphs: dicts {c, x, y (start of the base line, y up), rot (degrees), w (advance), size, …} -> texts of drawing/1

    A line is continued by the glyph that stands on the same base line right behind it."""
    groups = {}
    for i, g in enumerate(glyphs):
        if g["size"] <= 0 or not g["c"] or CTRL.match(g["c"]):
            continue
        groups.setdefault(round(g["rot"] * 2) % 720, []).append((i, g))
    out = []
    for k, items in sorted(groups.items()):
        a = math.radians(items[0][1]["rot"])
        c, s = math.cos(a), math.sin(a)
        G = sorted(((g["x"] * c + g["y"] * s, -g["x"] * s + g["y"] * c, i, g) for i, g in items), key=lambda t: (round(t[0], 4), t[2]))
        lines, bins = [], {}
        for x, y, i, g in G:
            size, cell = g["size"], g["size"] * .25
            best = None
            for b in (-1, 0, 1):                          # lines whose base line is near, by height of the base line
                for ln in bins.get(int(y // cell) + b, ()):
                    q = ln["size"]
                    if not .6 < size / q < 1.67 or abs(ln["y"] - y) > .22 * max(q, size):
                        continue
                    gap = x - ln["end"]
                    if -.45 * q < gap < .95 * q and (best is None or gap < best[0]):
                        best = (gap, ln)
            if best is None:
                if not g["c"].strip():
                    continue
                ln = {"y": y, "x0": x, "end": x + g["w"], "size": size, "g": [(x, y, g)], "i": i}
                lines.append(ln)
                for b in {int(y // (size * .25)), int(y // (size * .25 * 1.3)), int(y // (size * .25 / 1.3))}:
                    bins.setdefault(b, []).append(ln)
                continue
            ln = best[1]
            if not g["c"].strip() and x + g["w"] < ln["end"] - .02 * size:
                continue                                  # a space inside the sign before it (a ligature)
            if any(p["c"] == g["c"] and abs(px - x) < .12 * size and abs(py - y) < .12 * size for px, py, p in ln["g"][-3:]):
                continue                                  # bold made by printing twice
            ln["g"].append((x, y, g))
            ln["end"] = max(ln["end"], x + min(g["w"], 1.2 * size))
        for ln in lines:
            t = _line(ln, a, cap)
            if t:
                out.append((ln["i"], t))
    out.sort(key=lambda t: t[0])
    texts = [t for _, t in out]
    for t, s in zip(texts, decode_old([t["v"] for t in texts])):
        t["s"] = clean(logical(s))
        del t["v"]
    return [t for t in texts if t["s"]]


def _line(ln, a, cap):
    G = ln["g"]
    while G and not G[-1][2]["c"].strip():
        G.pop()
    if not G:
        return None
    gaps = sorted(G[i + 1][0] - G[i][0] - G[i][2]["w"] for i in range(len(G) - 1) if G[i][2]["c"].strip() and G[i + 1][2]["c"].strip())
    usual = max(0, gaps[len(gaps) // 3]) if len(gaps) > 2 else 0      # letters set apart in a title
    explicit = any(not g["c"].strip() for _, _, g in G)
    v, end = "", None
    for x, y, g in G:
        if end is not None and v and not v.endswith(" ") and g["c"].strip() and x - end > usual + (.45 if explicit else .2) * g["size"]:
            v += " "
        v += " " if not g["c"].strip() else g["c"]
        end = x + g["w"]
    size = max(g["size"] for _, _, g in G)
    x0, x1 = min(x for x, _, _ in G), max(x + g["w"] for x, _, g in G)
    y = sorted(y for _, y, _ in G)[len(G) // 2]
    h = size * cap
    c, s = math.cos(a), math.sin(a)
    back = lambda u, w: (u * c - w * s, u * s + w * c)
    P = [back(u, w) for u in (x0, x1) for w in (y - .3 * h, y + h)]
    first = G[0][2]
    bad = sum(1 for _, _, g in G if g["c"] == "\ufffd" or "\ue000" <= g["c"] <= "\uf8ff")
    t = {"v": v, "s": v, "at": back((x0 + x1) / 2, y + h / 2), "h": h, "rot": math.degrees(a) % 360,
         "box": (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)),
         "conf": round(max(.05, 1 - bad / len(G)), 2)}
    t.update({k: first[k] for k in ("layer", "style") if first.get(k) is not None})
    return t


def clean(s):
    s = CTRL.sub("", unicodedata.normalize("NFKC", s) if any("\ufb1d" <= c <= "\ufb4f" or "\uff01" <= c <= "\uff5e" for c in s) else s)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------------------------------------- numbers
_FT = re.compile(r"""^\s*(?:(\d+(?:\.\d+)?)\s*(?:'|’|′|ft\.?)\s*[-–]?\s*)?(?:(\d+)(?:\s*[-–\s]\s*(\d+)/(\d+))?|(\d+)/(\d+))?\s*(?:"|”|″|''|in\.?)?\s*$""")


def length(s):
    """printed dimension -> (value, unit 'ft' | 'mm' | 'cm' | 'm' | None = not said, decimals; feet: 1 = with a fraction), or None when it is none"""
    t = s.strip().replace("−", "-").replace("’", "'").replace("″", '"').replace("”", '"').replace("′", "'")
    if ("'" in t or '"' in t) and re.search(r"\d", t) and not RTL.search(t):
        m = _FT.match(t)
        if m and any(m.groups()):
            ft, inch, a, b, c, d = m.groups()
            if "'" in t or '"' in t or ft:
                v = float(ft or 0) * 12 + float(inch or 0) + (float(a) / float(b) if a and float(b) else 0) + (float(c) / float(d) if c and float(d) else 0)
                return (v / 12, "ft", 1 if a or c else 0) if v > 0 else None
        return None
    m = re.fullmatch(r"(?:[≈~±=]\s*)?(\d{1,3}(?:[ ,']\d{3})+|\d+)(?:([.,])(\d+))?\s*(mm|cm|m|מ\"מ|ס\"מ|מ'|מטר)?\.?", t, re.I)
    if not m:
        return None
    whole, dec, unit = m.group(1), m.group(3), (m.group(4) or "").lower()
    if dec is None and m.group(1).count(",") == 1 and len(m.group(1).split(",")[1]) == 3 and len(m.group(1).split(",")[0]) <= 3:
        whole = whole.replace(",", "")
    v = float(re.sub(r"[ ,']", "", whole) + ("." + dec if dec else ""))
    unit = {"mm": "mm", 'מ"מ': "mm", "cm": "cm", 'ס"מ': "cm", "m": "m", "מ'": "m", "מטר": "m"}.get(unit)
    return (v, unit, len(dec or "")) if v > 0 else None


def level_mark(s):
    """'+3.60', '±0.00', 'FFL +10.70', 'מפלס 3.60+' -> metres above zero, or None. Only what is clearly a level"""
    t = s.replace("−", "-").replace("–", "-").replace(",", ".")
    if re.match(r"\s*=", t):                              # '= +61.80' below '±0.00': the same floor, counted from the sea
        return None
    m = re.search(r"([+\-±])\s*(\d{1,3}(?:\.\d{1,3})?)(?![\d.])|(?<![\d.])(\d{1,3}\.\d{1,3})\s*([+\-±])(?!\d)", t)
    word = re.search(r"\b(?:FFL|SSL|FL|EL|LVL|LEVEL|T\.?O\.?[SPW]\.?|B\.?O\.?[SB]\.?)\b|מפלס|רום|גובה", t, re.I)
    if m:
        sign, v = (m.group(1), m.group(2)) if m.group(2) else (m.group(4), m.group(3))
        if "." not in v and not word:                     # '+2' alone may be anything
            return None
        return -float(v) if sign == "-" else float(v)
    if word:
        m = re.search(r"(?<![\d.])(\d{1,3}\.\d{1,3})(?![\d.])", t)
        if m:
            return float(m.group(1))
    return None
