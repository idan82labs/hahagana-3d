"""Which drawing is it? Floor, kind and title from the texts of a sheet, in Hebrew and English."""
import math
import re

import words

_ORD_HE = {"ראשונה": 1, "שניה": 2, "שנייה": 2, "שלישית": 3, "רביעית": 4, "חמישית": 5, "שישית": 6, "ששית": 6, "שביעית": 7, "שמינית": 8,
           "תשיעית": 9, "עשירית": 10}
_LET_HE = {c: i + 1 for i, c in enumerate("אבגדהוזחט")} | {"י": 10, "יא": 11, "יב": 12, "יג": 13, "יד": 14, "טו": 15, "טז": 16}
_ORD_EN = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split())}
_NUMS = r"[-–−]?\d{1,2}(?:\s*(?:[-–,&+/]|עד|ו-?|to|and|thru|through)\s*[-–−]?\d{1,2})*"

# meaning -> pattern; the first that fits wins, so special ones come first
_VIEW = (r"\bperspectives?\b|\b3[\s-]?d\s+(?:\w+\s+)?(?:views?|perspectives?|images?|models?)\b|\brenderings?\b|\baxonometr\w+|\bisometric\w*|"
         r"הדמי(?:ה|ות)(?![\u05d0-\u05ea])|פרספקטיב|אקסונומטרי|איזומטרי")
_LOOK = r"(?<![\u05d0-\u05ea])מבט(?:ים)?(?![\u05d0-\u05ea])(?!\s*ל?חזית|\s*['\"׳]?[\u05d0-\u05eaA-Z0-9]['׳]?(?:\s|$))"      # not the arrow of a view: מבט א'"
_KIND = [
    ("ignore", r"תקר[הת]|אינסטלצי|חשמל|מיזוג|כיבוי|קונסטרוקצי|יסודות|כלונסאות|ריצוף|פיגום|reflected ceiling|\brcp\b|electrical|plumbing|mechanical|\bhvac\b|"
               r"structural|foundation|framing|sprinkler|lighting plan|furniture schedule|demolition|הריס(?:ה|ות)|\balarm\b|\bmonitoring\b|life safety|\begress\b|\bevacuation\b|גילוי אש|תו?כנית מילוט|"
               r"(?:חישובי?|תרשי(?:ם|מי))\s+ה?שטחים|מצב\s+(?:ה)?קיים(?!.*(?:מוצע|חדש))|בטיחות|(?:תו?כנית|מערך)\s+(?:ה)?(?:ניקוז|תנועה)|תנועה\s+וחני|מדידה|"
               r"\barea\s+(?:calculations?|diagrams?)\b|\bexisting\s+(?:conditions?|state|situation|(?:\w+\s+){0,3}plans?)\b(?!.*\b(?:proposed|new)\b)|\bfire\s+(?:safety|protection)\b|\bdrainage\b|"
               r"\btraffic\b|\bsurvey\b|(?<!parking )\bstructure\s+plan\b"),
    ("ignore", r"רשימ(?:ת|ות)|טבל(?:ת|אות)|area schedule|מקרא|\bפרט(?:י|ים)?\b|\bdetails?\b|\bschedules?\b|\blegend\b|general notes|drawing list|\bcover\b|תוכן עניינים"),
    ("ignore", _VIEW + "|" + _LOOK),
    ("section", r"\bחת(?:ך|כים)\b|\bsections?\b|\bschnitt\b|\bcoupe\b"),
    ("elevation", r"\bחזי(?:ת|תות)\b(?!\s+מסחרית)|\belevations?\b|\bfa[cç]ades?\b|\bansicht\b"),
    ("site", r"תו?כנית\s+(?:ה)?(?:העמדה|סביבה|מגרש|פיתוח|מצב)|תרשים\s+(?:סביבה|מגרש)|\bsite\s+plan\b|\blocation\s+plan\b|\bplot\s+plan\b|\blandscape\b|העמדה|\blageplan\b"),
    ("plan", r"תו?כני(?:ת|ות)|\bplans?\b|\bgrundriss\b|\bקומ(?:ה|ת|ות)\b|\bfloors?\b|\blevels?\b|\bgeschoss\b"),
]
_KIND = [(k, re.compile(p, re.I)) for k, p in _KIND]


_ONE_HE = ("(?:ה?(?:" + "|".join(_ORD_HE) + ")|(?:" + "|".join(sorted(_LET_HE, key=len, reverse=True)) + r")['’‘׳`\"״]?|\d{1,2})(?![\u05d0-\u05ea])")
_FLOOR_HE = re.compile(r"קומ(?:ה|ות|ת)\s*(?:מס['׳.]*\s*)?(?:מגורים|משרדים|טיפוסית|טיפוסיות)?\s*[:(\-–]?\s*(" + _ONE_HE
                       + r"(?:\s*(?:[-–−,&+/]|עד|ו-?)\s*" + _ONE_HE + ")*)")


def _spelt(s):
    """"ב'-ג'", "א', ב' ו-ג'", "שניה ושלישית", "א עד ד" -> numbers"""
    out, till, last = [], False, 0
    for m in re.finditer(r"(עד|[-–−])|(?<![\u05d0-\u05ea])(ו-?)(?=ה?(?:" + "|".join(_ORD_HE) + r")|[\u05d0-\u05ea]{1,2}['’‘׳`]|\d)|(" + _ONE_HE + ")", s):
        if m.group(1):
            till = bool(out) and s[last:m.start()].strip() == ""
            last = m.end()
            continue
        if m.group(2):
            continue
        w = re.sub(r"['’‘׳`\"״]", "", m.group(3))
        n = int(w) if w.isdigit() else _LET_HE.get(w) or _ORD_HE.get(w) or _ORD_HE.get(w[1:]) or None
        if n is None:
            continue
        a, b = (out[-1], n) if till and out else (n, n)
        out += range(min(a, b), max(a, b) + 1) if abs(a - b) < 60 else [n]
        till, last = False, m.end()
    return sorted(set(out))


def _span(s):
    """'3-6', '3,4,5', '2 to 5', '3 & 4' -> numbers"""
    s = re.sub(r"[–−]", "-", s)
    out = []
    for part in re.split(r"[,&+/]|\band\b|\bו-?", s):
        part = part.strip()
        m = re.fullmatch(r"(-?\d{1,2})\s*(?:-|עד|to|thru|through)\s*(-?\d{1,2})", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and b - a < 60:
                out += range(a, b + 1)
                continue
            if b < a and a - b < 60 and a > 0:            # '10-6' written from right to left
                out += range(b, a + 1)
                continue
        m = re.fullmatch(r"-?\d{1,2}", part)
        if m:
            out.append(int(part))
    return sorted(set(out))


def floors(s):
    """text -> {"floors": [numbers], "role": 'ground'|'roof'|'basement'|'mezzanine'|None, "typical": bool} or None

    Numbers as printed: 0 ground floor, -1 first basement. 'First floor' stays 1; whether that is the ground floor is
    settled when all sheets are known."""
    t = " " + re.sub(r"\s+", " ", re.sub(r"[!|¦](?=\s*\d)|(?<![\d.])1\s*[:/]\s*\d{2,4}(?!\d)", " ", s)) + " "      # (the scale beside it is no number of a floor)
    t = re.sub(r"(קומה )חני(?=י?ה )", r"\1שני", t)          # (a parking storey is "קומת חנייה"; drawn letters: the first stroke of the letter was lost)
    t = re.sub(r"(?<![\u05d0-\u05ea])([יט])[\"״]([א-ט])(?![\u05d0-\u05ea])", r"\1\2", t)      # י"א -> יא
    low = t.lower()
    typical = bool(re.search(r"טיפוסי|typical|\btyp\b\.?", low))
    if re.search(r"(?<![\d\-–.,])\d{1,2}\s+(?:קומות|floors\b|storeys\b|stories\b|levels\b)(?!\s*\d)", low) and not re.search(r"תו?כנית|\bplan\b", low):
        return None                                       # "5 קומות + גג" says how many there are
    # ---- Hebrew
    m = re.search(r"קומ(?:ה|ות|ת)\s*(?:מס['׳.]*\s*)?(?:מגורים|משרדים|טיפוסית|טיפוסיות)?\s*[:(\-–]?\s*(" + _NUMS + r")(?![\d.])", t)
    if m:
        f = _span(m.group(1))
        if f:
            low_one = [v for v in f if v < 0]
            return {"floors": f, "role": "basement" if len(low_one) == len(f) else "ground" if f == [0] else None, "typical": typical or len(f) > 1}
    if re.search(r"קומ(?:ה|ת)\s*(?:ה)?(?:קרקע|כניסה|עמודים|מפולשת|לובי|מסחר|מסחרית)|\bקרקע\b|\bק\.\s*קרקע", t):
        return {"floors": [0], "role": "ground", "typical": False}
    m = re.search(r"(?<![\u05d0-\u05ea])(?:ה)?(?:מרת(?:ף|פים)|חניון|חני?יה)\s+(?:ה)?(עליו|תחתו)(?:ן|נה)(?![\u05d0-\u05ea])(?:\s*[-–−]?\s*(\d{1,2})(?!\d))?", t)
    if m:                                                 # two basements without numbers: the upper one is the first
        return {"floors": [-int(m.group(2)) if m.group(2) else -1 if m.group(1) == "עליו" else -2], "role": "basement", "typical": False}
    m = re.search(r"(?:קומת\s+)?(?:ה)?מרת(?:ף|פים)\s*(?:מס['׳.]*\s*)?[:(]?\s*([-–−]?\d{1,2})?|קומת\s+(?:ה)?(?:חניה|חנייה|חניון)\s*([-–−]?\d{1,2})?|\bחניון\s*([-–−]?\d{1,2})|תו?כנית\s+(?:ה)?חניון", t)
    if m:
        n = next((g for g in m.groups() if g), None)
        return {"floors": [-abs(int(re.sub(r"[–−]", "-", n))) if n else -1], "role": "basement", "typical": False}
    if re.search(r"קומת\s+(?:ה)?גג|תו?כנית\s+(?:ה)?גג(?:ות)?\b|(?<![\u05d0-\u05ea])(?:ה)?גג(?:ות)?(?![\u05d0-\u05ea])(?!\s*(?:רעפים|פח))", t):
        return {"floors": [], "role": "roof", "typical": False}
    if re.search(r"קומת\s+(?:ה)?(?:ביניים|יציע)|\bיציע\b|קומת\s+גלריה", t):
        return {"floors": [], "role": "mezzanine", "typical": False}
    m = _FLOOR_HE.search(t) or re.search(r"תו?כנית\s+\S+\s+(ה?(?:" + "|".join(_ORD_HE) + r"))(?![\u05d0-\u05ea])", t)      # (the word between was not readable)
    if m:
        f = _spelt(m.group(1))
        if f:
            return {"floors": f, "role": None, "typical": typical or len(f) > 1}
    # ---- English
    if re.search(r"\bground\s*(?:floor|level|storey|story)?\b(?!\s*water)|\bg\.?\s?f\.?\b(?=.*\bplan\b)|\bentrance (?:floor|level)\b|\blobby (?:floor|level|plan)\b|\berdgeschoss\b|\brez-de-chauss", low):
        return {"floors": [0], "role": "ground", "typical": False}
    m = re.search(r"\b(upper|lower|sub)[\s-]*(?:basement|cellar|parking|garage)\b(?!\s*(?:level|floor)?\s*[-–−]?\d)", low)
    if m:
        return {"floors": [-1 if m.group(1) == "upper" else -2], "role": "basement", "typical": False}
    m = re.search(r"\b(?:basement|cellar|parking(?: level)?|garage(?: level)?)\s*(?:level|floor|no\.?|#)?\s*([-–−]?\d{1,2})?\b|\b[bp]\s?-?([1-9])\b(?=.*\b(?:plan|level|floor)\b)", low)
    if m:
        n = m.group(1) or m.group(2)
        return {"floors": [-abs(int(re.sub(r"[–−]", "-", n))) if n else -1], "role": "basement", "typical": False}
    if re.search(r"\broof(?:s|top)?\b(?!\s*(?:drain|detail|garden|tile|slab|beam|hatch))|\bpenthouse roof\b", low):
        return {"floors": [], "role": "roof", "typical": False}
    if re.search(r"\bmezzanine\b", low):
        return {"floors": [], "role": "mezzanine", "typical": False}
    m = re.search(r"\b(?:levels?|floors?|storeys?|stor(?:y|ies)|lvl|fl)\.?\s*(?:no\.?|#|plans?)?\s*[:(\-–]?\s*(" + _NUMS + r")(?![\d.'\"]|\s*(?:m|cm|mm)\b)", low)
    if m:
        f = _span(m.group(1))
        if f:
            return {"floors": f, "role": "basement" if all(v < 0 for v in f) else "ground" if f == [0] else None, "typical": typical or len(f) > 1}
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)\s*(?:(?:-|–|to|through|&|and)\s*(\d{1,2})(?:st|nd|rd|th))?\s*(?:floors?|levels?|stor(?:ey|y|eys|ies))\b", low)
    if m:
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        return {"floors": list(range(min(a, b), max(a, b) + 1)), "role": None, "typical": typical or a != b}
    o = "|".join(_ORD_EN)
    m = re.search(r"\b(" + o + r")\s*(?:(?:-|–|to|through|&|and)\s*(" + o + r"))?\s*(?:floors?|levels?|stor(?:ey|y|eys|ies))\b", low)
    if m:
        a, b = _ORD_EN[m.group(1)], _ORD_EN[m.group(2) or m.group(1)]
        return {"floors": list(range(min(a, b), max(a, b) + 1)), "role": None, "typical": typical or a != b}
    m = re.search(r"(?<![\w.])l(\d{1,2})(?:\s*(?:-|–|to)\s*l?(\d{1,2}))?(?![\w.])", low)
    if m and (len(s) < 24 or re.search(r"plan|floor|level", low)):
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        return {"floors": list(range(min(a, b), max(a, b) + 1)), "role": None, "typical": typical or a != b}
    if typical and re.search(r"floor|level|stor|קומ|תו?כנית|plan", low):
        return {"floors": [], "role": None, "typical": True}
    return None


def kind(s):
    """'plan' | 'section' | 'elevation' | 'site' | 'ignore' | None of a title"""
    for k, p in _KIND:
        if p.search(s):
            return k
    return None


_LABEL = re.compile(r"entr(?:y|ance)|stairs?\b|access|above|below|\bover\b|\bline\b|drain|\bfin(?:ish)?\b|slab|height|\bjoist|\bbeam|\bup\b|\bdn\b|\bto\b|\bsee\b|openings?\b|vent\b|hatch|"
                    r"כניסה ל|כניסת|מעל|מתחת|ירידה|עלייה|\bקו\b|לובי ה|מ\"ר|m²|sqm|מדרגות|מעלית|ראה|נקז|פתח", re.I)
_SECTION = re.compile(r"^\W*(?:(?:building|cross|long(?:itudinal)?|transverse|wall|site|typical|main|partial|schematic|north|south|east|west|[\d.]+)[\s\-]*)*sections?\b|\bsections?\s*[:#\-]?\s*(?:[a-z0-9]{1,2}\b|[a-z0-9]+\s*[-–]\s*[a-z0-9]+)|חת(?:ך|כים)|schnitt|coupe", re.I)
_NAMES = re.compile(_VIEW + r"|תו?כנית|\bplans?\b|חתך|\bsections?\b|חזית|\belevations?\b", re.I)
_ORDINARY = re.compile(r"תו?כנית\s+(?:ה)?קומ|floor\s+plan|plan\s+(?:of\s+)?(?:level|floor)|level\s+\S+\s+plan|roof\s+plan|תו?כנית\s+(?:ה)?גג", re.I)


_ROOM = re.compile(r"\brooms?\b|\brm\b|closet|shaft|panel|cabinet|equip|storage|(?<![\u05d0-\u05ea])(?:חדר(?:י)?|ארון|ארונות|פיר(?:י)?|נישת|נישה|גומחת|לוח|מחסן|קיר|דלת|פתח)(?![\u05d0-\u05ea])", re.I)
_SHEET = re.compile(_VIEW + r"|תו?כני(?:ת|ות)|גיליון|\bplans?\b|\bdrawings?\b|\bschedules?\b|רשימ(?:ת|ות)|\blayout\b", re.I)


def beside(s):
    """what also stands on the sheets of plans: legend, notes, a detail"""
    return kind(s) == "ignore" and _KIND[1][1].search(s) is not None


def titles(D, name="", outline=""):
    """texts that may be the title of the drawing, best first: [{"s", "kind", "floors", "score", "why", "text": number}]

    Large letters, words like 'plan', and a place in the title block or under the drawing speak for a title; labels of rooms
    and the marks of storeys in a section are small and many, and a word like 'roof above' names no sheet."""
    T = [t for t in D.texts if len(t["s"]) > 1 and t.get("conf", 1) > .25]
    out = []
    if T:
        hs = sorted(t["h"] for t in T)
        usual, most = hs[len(hs) // 2], hs[-1]
        for i, t, s in [(i, t, t["s"]) for i, t in enumerate(D.texts)] + _two_lines(D.texts, 1.15 * usual):
            if len(s) < 2 or len(s) > 90 or words.level_mark(s) is not None and len(s) < 12:
                continue
            f, k = floors(s), kind(s)
            if not f and not k:
                continue
            rel = t["h"] / max(usual, 1e-9)
            score = min(4.0, rel) * .6 + 1.5 * (t["h"] / most)
            why = [f"height {rel:.1f} x the usual text"]
            bad = k == "section" and not _SECTION.search(s) or _LABEL.search(s) and not _ORDINARY.search(s)
            bad = bad or k == "ignore" and not _SHEET.search(s) and (rel < 1.5 or _ROOM.search(s) is not None)      # electrical closet
            bad = bad or not f and rel < 1.3 and re.match(r"\s*\d{1,2}\s*[.)]\s+\S", s) is not None      # a numbered note: "3. do not measure in the plan"
            if _NAMES.search(s) and not bad:
                score += 1.2 if len(s) < 46 else .4
                why.append("names the drawing")
            if f and k in ("plan", None) and not bad:
                score += .5
            if len(s) > 45:
                score -= .8
            if t["at"][1] < D.size[1] * .2 and t["at"][0] > D.size[0] * .6 and not bad:
                score += .3
                why.append("in the title block's corner")
            if bad:                                       # E-COMMAND SECTION, BASEMENT ENTRY, line of roof above
                score -= 1.6
                why.append("more likely a label")
            out.append({"s": s, "kind": k or "plan", "floors": f, "score": score, "why": ", ".join(why), "text": i})
    for src, w in ((outline, 1.6), (name, 1.4)):
        s = re.sub(r"[_\-.]+", " ", src or "")
        f, k = floors(s), kind(s)
        if f or k:
            out.append({"s": src, "kind": k or "plan", "floors": f, "score": w, "why": "name of the bookmark" if src is outline else "name of the file", "text": None})
    out.sort(key=lambda o: -o["score"])
    return out


def _two_lines(T, least):
    """a title in two lines: 'FIRST FLOOR' over 'PLAN' -> [(number, text, both lines)]"""
    big = [(i, t) for i, t in enumerate(T) if t["h"] >= least and 1 < len(t["s"]) < 40 and re.search(r"[^\W\d]", t["s"])]
    out = []
    for i, a in big[:200]:
        r = math.radians(a["rot"])
        c, s = math.cos(r), math.sin(r)
        for j, b in big[:200]:
            if i == j or abs(b["h"] / a["h"] - 1) > .12 or abs(b["rot"] - a["rot"]) > 1:
                continue
            dx, dy = b["at"][0] - a["at"][0], b["at"][1] - a["at"][1]
            u, v = dx * c + dy * s, -dx * s + dy * c
            long = max(a["box"][2] - a["box"][0], a["box"][3] - a["box"][1], b["box"][2] - b["box"][0], b["box"][3] - b["box"][1])
            if -2.6 * a["h"] < v < -1.1 * a["h"] and abs(u) < .5 * long:
                x, y, both = a["s"], b["s"], f"{a['s']} {b['s']}"
                if (floors(both) or {}).get("floors") != (floors(x) or floors(y) or {}).get("floors") or not (_NAMES.search(x) and _NAMES.search(y)) and _NAMES.search(both) and (floors(both) or kind(both)):
                    out.append((i, a, both))
    return out
