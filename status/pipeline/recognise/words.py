"""words - what the texts of a plan say: room kinds, numbers, printed areas (Hebrew, English)."""
import re

# the first that fits decides; Hebrew quotes come in many shapes, they are made alike first
KINDS = [
    ("balcony", r"מרפס|מרפסת|balcon|loggia|סוכה"),
    ("terrace", r"טרס|\bגג פתוח|terrace|roof ?deck|patio|פטיו|\bcanopy\b|covered (?:entry|entrance|walkway|porch)|\bporch\b|\bcarport\b|גגון|רחבת כניסה|סככה"),
    ("mamad", r"ממ\"?[דמקס]\b|מרחב מוגן|\bמוגן\b|מקלט|shelter|safe ?room|protected (space|room|area)|\bmamad\b|\bmamak\b|\bmamam\b"),
    ("management", r"ניהול|שומר|שמירה|ביטחון|management|security|guard|concierge"),
    ("liftlobby", r"(לובי|מבוא[הת]) ?ה?מעלי|(lift|elevator) (lobby|hall|foyer)"),
    ("corridor", r"(לובי|מבוא[הת]|פרוזדור|מסדרון) ?ה?(שירותי|שרותי)|(wc|toilets?|washroom|restroom) (lobby|corridor|ante|hall|vestibule)"),
    ("wc_acc", r"נכים|נגיש|accessible|disabled|handicap|\bacc\.? ?wc|wc ?acc|\bada\b|unisex acc"),
    ("wc_m", r"גברים|\bmen\b|\bmen'?s|gents|male\b(?<!female)|wc ?\(?m\)?\b|herren"),
    ("wc_f", r"נשים|women|ladies|female|wc ?\(?[wf]\)?\b|damen"),
    ("wc", r"שירותים|שרותים|שירותי\b|שרותי\b|ביהכ|בית שימוש|\bwc\b|\bw\.c|toilet|restroom|lavator|washroom|bathroom|מקלחת|shower"),
    ("stairs", r"מדרגות|חדר מדר|stair|treppe|escalier"),
    ("lift", r"^מעלית|מעליות|^elevator|^lift(?! lobby)|\baufzug"),
    ("shaft", r"פיר\b|פירים|shaft|\bduct|riser|\bפיר "),
    ("lobby", r"לובי|מבואה|מבואת|כניסה|lobby|entrance|foyer|vestibule|reception hall|atrium|אטריום"),
    ("corridor", r"מסדרון|פרוזדור|מעבר|corridor|hallway|\bhall\b|passage|circulation|aisle|flur"),
    ("retail", r"חנות|מסחר|קפה|ביסטרו|מסעדה|bistro|shop\b|retail|store ?front|cafe|café|restaurant|showroom|commercial|אולם תצוגה"),
    ("parking", r"חניון|חניה|חנייה|parking|garage|רמפה|ramp"),
    ("utility", r"טכני|חשמל|תקשורת|מחסן|אשפה|גנרטור|שנאי|משאבות|מים\b|ארון|ארונות|ניקיון|מיזוג|מכונות|technical|electric|\belec|mechanic|\bmech|plant ?(room|area)|מערכות|storage|\bstore\b|\bstorage|janitor|cleaner|refuse|garbage|trash|comm(s|unication)|server|\bit room|telecom|pump|generator|transformer|closet|cupboard|boh\b|מאגר|פינוי|אספקה|service|מלתח|locker|changing|אופני|bicycle|\bbikes?\b|machine"),
    ("kitchen", r"מטבח|מטבחון|kitchen|pantry|tea ?point"),
    ("meeting", r"ישיבות|ישיבה|meeting|conference|board ?room"),
    ("office", r"משרד|office|suite|unit|יחידה|קליניק|clinic|open ?space|אופן ?ספייס|workspace|tenant|שוכר|study|studio|מרפאה|bureau|חלל עבודה|אזור עבודה"),
    ("roof", r"גג\b|^roof"),
]
KINDS = [(k, re.compile(v, re.I)) for k, v in KINDS]
UNIT = r"(?:מ\"?ר|מטר(?:ים)? ?(?:רבוע|מרובע)\S*|m\s?[2²]|sq\.? ?m(?:eters?|etres?)?|sqm|кв\.?м|qm)"
AREA = [re.compile(r"(\d{1,5}(?:[.,]\d{1,2})?)\s*" + UNIT + r"(?!\w)", re.I), re.compile(UNIT + r"\s*[:=]?\s*(\d{1,5}(?:[.,]\d{1,2})?)(?![\d.])", re.I)]
FEET = re.compile(r"(\d[\d,]{0,6}(?:\.\d+)?)\s*(?:sq\.? ?f(?:ee)?t\.?|sf\b|ft\s?[2²])", re.I)
NUMBER = re.compile(r"(?<![\d.,])(\d{1,4}[A-Za-zא-ת]?|[A-Za-z]-?\d{1,4})(?![\d.,])")
DESCRIBES = re.compile(r"\bapron\b|\blanding\b|\bpav(?:ing|ement|ers?)\b|\bsidewalk\b|\bstoop\b|concrete (?:pad|walk|slab)|\b(notes?|typ|slope|line of|above|below|over|existing|see|scale|north|drawn|sheet|legend|dn|up|h ?=)\b|\bקו\b|ראה|שיפוע|צפון|קנ\"מ|הערה|מעל|מתחת|קיים|ירידה|עליי?ה", re.I)      # a remark, no name of a room
HEB = re.compile(r"[א-ת]")
RAMP = re.compile(r"רמפ[הת]|\bramps?\b", re.I)


def plain(s):
    """quotes and dashes made alike, control characters out"""
    s = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", s)
    s = s.replace("״", '"').replace("”", '"').replace("“", '"').replace("׳", "'").replace("’", "'").replace("''", '"').replace("–", "-").replace("־", "-")
    return re.sub(r"\s+", " ", s).strip()


def kind(s):
    s = plain(s)
    for k, r in KINDS:
        if r.search(s):
            return k
    return None


def area(s):
    """printed area in m2 or None"""
    s = plain(s)
    for r in AREA:
        m = r.search(s)
        if m:
            t = m.group(1)
            v = float(t.replace(",", "") if re.fullmatch(r"\d{1,3},\d{3}", t) else t.replace(",", "."))
            return v if 0.3 <= v <= 60000 else None
    m = FEET.search(s)
    return round(float(m.group(1).replace(",", "")) * .09290304, 1) if m else None


def number(s):
    """number of a room or an office in its name: 'משרד 4' -> '4', 'Office 201A' -> '201A'"""
    s = plain(s)
    for r in AREA + [FEET]:
        s = r.sub(" ", s)
    m = NUMBER.search(s)
    return m.group(1) if m else None


SIZE = re.compile(r"^\D{0,2}(\d{2,4})\s*[/xX×*]\s*(\d{2,4})\D{0,3}$")
SILL = re.compile(r"(?:אדן|א\.? ?ח|סף|(?<![א-ת])ס(?=\s*=)|sill|s\.?h\.?|brh|u\.?k\.?)\s*[=:.+]?\s*(\d+(?:[.,]\d+)?)", re.I)
LEVEL = re.compile(r"^[+\-±]\s*\d+[.,]\d+")
WAY = [(1, re.compile(r"^(עלי+ה|עולה|למעלה|up)\b", re.I)), (-1, re.compile(r"^(ירידה|יורד|למטה|dn|down)\b", re.I))]
TAG = re.compile(r"^(?:\d{1,2}[.\-]\d{2}[A-Za-z]?|[A-Za-zא-ת]{1,2}[-.]?\d{1,3}(?:[.\-]\d{1,2})?|\d{1,3}[A-Za-zא-ת]?)$")
STEPS = re.compile(r"(\d{1,2})\s*(?:[xX×*]|רומים|רום|שלחים|מדרגות|risers?|steps?|R\b)\s*(?:של|of|@|[-:])?\s*(\d{1,3}(?:[.,]\d+)?)\s*[/xX×]\s*(\d{2,3}(?:[.,]\d+)?)", re.I)


def metres(v):
    """a number of a size note: millimetres, centimetres or metres"""
    v = float(str(v).replace(",", "."))
    return v / 1000 if v >= 600 else v / 100 if v >= 10 else v


def sort_texts(T, dims=()):
    """what the texts are for -> dict(names = the texts that may name an area, sizes [dict(at, w, h, sill)], levels, ways [(at, up 1 | down -1)],
    steps [(at, number of risers, riser, going)]). `dims`: numbers of the texts that are printed dimensions"""
    import numpy as np
    dims = set(dims)
    names, sizes, sills, levels, ways, bare, steps = [], [], [], [], [], [], []
    for i, t in enumerate(T):
        s = plain(t["s"])
        if i in dims:
            if re.fullmatch(r"\d{2,3}", s):                      # the upper number of a door's size is often its width between the jambs
                bare.append((t, s, True))
            continue
        if not s:
            continue
        m = STEPS.search(s)
        a, b = (metres(m.group(k)) for k in (2, 3)) if m else (0, 0)
        a, b = (a / 10, b / 10) if a >= 1 else (a, b)              # 170/280: millimetres
        if .1 <= a <= .22 and .2 <= b <= .4:
            steps.append((t["at"], int(m.group(1)), a, b))
            continue
        m = SIZE.match(s)
        way = next((k for k, r in WAY if r.match(s)), None)
        if m:
            sizes.append(dict(at=t["at"], w=metres(m.group(1)), h=metres(m.group(2)), sill=None, rot=t["rot"], th=t["h"]))
        elif SILL.search(s) and not kind(s):
            sills.append((t["at"], metres(SILL.search(s).group(1)), t["h"]))
        elif LEVEL.match(s):
            levels.append((t["at"], s))
        elif way and len(s) < 12:
            ways.append((t["at"], way))
        elif re.fullmatch(r"\d{2,4}(?:[.,]\d)?", s):
            bare.append((t, s, False))
        else:
            names.append(t)
    # a width over a height: the size of a door
    used = set()
    for i, (a, x, _) in enumerate(bare):
        for j, (b, y, dim) in enumerate(bare):
            if i == j or i in used or j in used or dim or abs((a["rot"] - b["rot"] + 90) % 180 - 90) > 5 or abs(a["h"] / max(b["h"], 1e-6) - 1) > .15:
                continue
            r = np.radians(a["rot"])
            u, v, d = np.array([np.cos(r), np.sin(r)]), np.array([-np.sin(r), np.cos(r)]), np.array(b["at"]) - a["at"]
            w, h = metres(x.replace(",", ".")), metres(y.replace(",", "."))
            if -2.4 * a["h"] < d @ v < -.9 * a["h"] and abs(d @ u) < 1.2 * a["h"] and .5 <= w <= 6 and 1.7 <= h <= 4.5:
                used |= {i, j}
                sizes.append(dict(at=((np.array(a["at"]) + b["at"]) / 2).tolist(), w=w, h=h, sill=None, rot=a["rot"], th=a["h"]))
    for at, v, h in sills:
        near = [(float(np.hypot(*(np.array(q["at"]) - at))), k) for k, q in enumerate(sizes)]
        if near and min(near)[0] < 4 * h + .1:
            sizes[min(near)[1]]["sill"] = v
    names += [t for i, (t, s, dim) in enumerate(bare) if i not in used and not dim]
    return dict(names=names, sizes=sizes, levels=levels, ways=ways, steps=steps)


def blocks(T, up=2.3, side=1.2, apart=lambda a, b: False):
    """texts that stand under each other and belong together -> labels [dict(lines, at, h, rot, box, he, en, name, tag, area, no, kind)]
    apart: tells whether a wall stands between two points"""
    import numpy as np
    mark = [re.match(r"([A-Z])[\s:.=]+(?=\d)", plain(t["s"])) if area(t["s"]) is not None else None for t in T]
    if "A" in {m.group(1) for m in mark if m} and len({m.group(1) for m in mark if m}) > 1:
        T = [t for t, m in zip(T, mark) if not m or m.group(1) == "A"]      # "A 125 SF" over "P 110 SF": the area as drawn, not the one of the programme
    n = len(T)
    top = list(range(n))

    def root(i):
        while top[i] != i:
            top[i] = top[top[i]]
            i = top[i]
        return i
    bare = [bool(re.fullmatch(r"[\d.,]+", plain(t["s"]))) for t in T]
    link = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = T[i], T[j]
            if abs((a["rot"] - b["rot"] + 90) % 180 - 90) > 5 or not .55 < a["h"] / max(b["h"], 1e-6) < 1.8 or bare[i] and bare[j]:
                continue
            r = np.radians(a["rot"])
            u, v = np.array([np.cos(r), np.sin(r)]), np.array([-np.sin(r), np.cos(r)])
            d = np.array(b["at"]) - a["at"]
            wa, wb = (abs(np.dot(np.array([t["box"][2] - t["box"][0], t["box"][3] - t["box"][1]]), np.abs(u))) for t in (a, b))
            h = max(a["h"], b["h"])
            if abs(d @ v) < up * h and abs(d @ u) < side * h + (wa + wb) / 2 * .8 and (abs(d @ v) > .5 * h or abs(d @ u) < (wa + wb) / 2 + 1.2 * h):
                # a bare number joins only what it stands straight above, below or beside
                if (bare[i] or bare[j]) and abs(d @ v) > .5 * h and abs(d @ u) > 1.5 * h:
                    continue
                if not apart(a["at"], b["at"]):
                    link.append((float(np.hypot(*d)) / h, i, j))
    own = lambda i: bool(area(T[i]["s"]))
    has = {i: own(i) for i in range(n)}
    for _, i, j in sorted(link):                                  # the nearest first; two printed areas never share a label
        a, b = root(i), root(j)
        if a != b and not (has[a] and has[b]):
            top[b] = a
            has[a] = has[a] or has[b]
    # a printed area that stands centred under a name, but farther off than the lines of one text: the nearest name without an area
    G, cand = {}, []
    for i in range(n):
        G.setdefault(root(i), []).append(i)
    lone = [k for k, q in G.items() if has[k] and all(own(i) or bare[i] for i in q)]
    names = [k for k, q in G.items() if not has[k] and any(re.search(r"[A-Za-zא-ת]{2,}", T[i]["s"]) for i in q)]
    for k in lone:
        for m in names:
            for i in (i for i in G[k] if own(i)):
                for j in G[m]:
                    a, b, h = T[i], T[j], max(T[i]["h"], T[j]["h"])
                    r, d = np.radians(a["rot"]), np.array(T[j]["at"]) - T[i]["at"]
                    x, y = d @ (np.cos(r), np.sin(r)), d @ (-np.sin(r), np.cos(r))
                    if abs(x) < .6 * h and abs(y) < 5 * h and abs((a["rot"] - b["rot"] + 180) % 360 - 180) < 5 and .5 < a["h"] / max(b["h"], 1e-6) < 2 and not apart(a["at"], b["at"]):
                        cand.append((abs(y) / h + (y < 0), k, m))
    for _, k, m in sorted(cand):
        if k in lone and m in names:
            top[k] = m
            lone.remove(k), names.remove(m)
    g = {}
    for i in range(n):
        g.setdefault(root(i), []).append(T[i])
    out = []
    for q in g.values():
        r = np.radians(q[0]["rot"])
        v, u = np.array([-np.sin(r), np.cos(r)]), np.array([np.cos(r), np.sin(r)])
        heb = any(HEB.search(t["s"]) for t in q)
        tall = max(max(t["h"] for t in q), 1e-6)
        q.sort(key=lambda t: (-round(np.dot(t["at"], v) / tall / .8), np.dot(t["at"], u) * (-1 if heb else 1)))
        L = [plain(t["s"]) for t in q]
        A = next((x for x in (area(s) for s in L) if x), None)
        bare_ = {s: re.sub(r"\s+", " ", re.sub("|".join(x.pattern for x in (*AREA, FEET)), " ", s, flags=re.I)).strip(" ,;:-") for s in L}      # without the areas in them
        words_ = [s for s in L if re.search(r"[A-Za-zא-ת]{2,}", re.sub(UNIT, " ", bare_[s], flags=re.I))]
        he, en = [s for s in words_ if HEB.search(s)], [s for s in words_ if not HEB.search(s)]
        he, en = " ".join(bare_[s] for s in he).strip(), " ".join(bare_[s] for s in en).strip()
        tag = next((s for s in L if TAG.match(s) and not area(s)), None)
        k = next((x for x in (kind(s) for s in words_) if x), None)
        b = [f(t["box"][i] for t in q) for i, f in ((0, min), (1, min), (2, max), (3, max))]
        name = he or en
        out.append(dict(lines=L, at=np.mean([t["at"] for t in q], 0).tolist(), h=max(t["h"] for t in q), rot=q[0]["rot"], box=b, he=he, en=en, name=name, tag=tag, area=A, no=(number(he) if he else None) or (number(en) if en else None), kind=k,
                        conf=min(t.get("conf", 1) for t in q)))
    return out


# names of rooms in the other language, for sheets that have only one
PAIRS = """חדר אשפה=Waste room|אשפה=Waste room|חדר חשמל=Electrical room|ארון חשמל=Electrical cupboard|חשמל=Electrical room|חדר תקשורת=IT room|ארון תקשורת=IT cupboard|תקשורת=IT room|חדר שרתים=Server room|חדר משאבות=Pump room|חדר מכונות=Machine room|
חדר מכונות מעליות=Lift machine room|חדר גנרטור=Generator room|גנרטור=Generator room|חדר שנאים=Transformer room|חדר טכני=Technical room|חדר מיזוג אוויר=Air handling room|מאגר מים=Water tank|מחסן=Storage|מחסנים=Storage rooms|ניקיון=Cleaner|חדר ניקיון=Cleaner|
מלתחה=Changing room|מלתחות=Changing rooms|חדר אופניים=Bicycle room|מטבח=Kitchen|מטבחון=Kitchenette|חדר ישיבות=Meeting room|חדר אוכל=Dining room|קבלה=Reception|ארכיון=Archive|לובי=Lobby|לובי כניסה=Entrance lobby|מבואה=Lobby|מבואת כניסה=Entrance lobby|
מבואת מעליות=Lift lobby|לובי מעליות=Lift lobby|מבואה מוגנת=Protected lobby|מבואת שירותים=WC lobby|מסדרון=Corridor|מעבר=Passage|שירותים=WC|שירותי נשים=WC women|שירותי גברים=WC men|שירותי נכים=Accessible WC|מקלחת=Shower|מקלחות=Showers|
ממ"מ=Shelter|ממ"ק=Shelter|ממ"ד=Shelter|מרחב מוגן=Shelter|מקלט=Shelter|בית קפה=Café|מסעדה=Restaurant|חנות=Shop|מסחר=Retail|משרד=Office|משרד ניהול=Building management|מרפסת=Balcony|מרפסת שירות=Service balcony|מרפסת גג=Roof terrace|טרסה=Terrace|
גג=Roof|גג טכני=Plant area|שטח טכני=Plant area|פיר=Shaft|מדרגות=Stairs|חדר מדרגות=Stairs|מעלית=Lift|חניון=Parking|חניה=Parking|חדר ביטחון=Security room|שומר=Guard|חדר עובדים=Staff room|חדר המתנה=Waiting room|חדר טיפולים=Treatment room|חדר=Room"""
TO_EN = {a: b for a, b in (p.strip().split("=") for p in PAIRS.replace("\n", "").split("|"))}
TO_HE = {}
for _a, _b in TO_EN.items():
    TO_HE.setdefault(_b.lower(), _a)


def other(name, table):
    """the name in the other language, a number or letter at its end kept: 'חנות 2' -> 'Shop 2'; None if it is not a common one"""
    s = plain(name)
    m = re.match(r"^(.*?)[\s.-]*(\d{1,4}[A-Za-z]?|[A-Zא-י])?$", s)
    for base, tail in ((s, None), (m.group(1), m.group(2)) if m else (s, None)):
        t = table.get(base) or table.get(base.lower())
        if t:
            if tail and table is TO_EN and tail in "אבגדהוזחטי":
                tail = "ABCDEFGHIJ"["אבגדהוזחטי".index(tail)]
            return t + (f" {tail}" if tail else "")
    return None
