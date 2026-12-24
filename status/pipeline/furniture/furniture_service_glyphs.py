"""Own signage alphabet of the service group: every character is drawn here as centre-line strokes (cap height 1, one stroke weight)
and turned into polygons. Only the characters used on signs exist; no font files are involved.
python3 furniture_service_glyphs.py out.png draws a specimen."""
import math
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

W = .165; T, B = 1 - W / 2, W / 2          # stroke weight, centre lines of the top and base bars


def e(cx, cy, rx, ry, a0, a1, n=14):
    """elliptic arc, degrees"""
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def c(x, y, r=.13): return e(x - r, y - r, r, r, 90, 0, 5)          # rounded top-right corner ending below (x, y)


O = lambda cx, cy, rx, ry: e(cx, cy, rx, ry, 0, 360, 32)
# character: (width, [strokes], lowest point)
S = {
    "A": (.76, [[(.045, -.12), (.38, .95), (.715, -.12)], [(.18, .27), (.58, .27)]]), "C": (.72, [e(.40, .5, .315, T - .5, 46, 314, 26)]), "D": (.74, [[(B, B), (B, T), *e(.33, .5, .325, T - .5, 90, -90, 20), (B, B), (B, .5)]]),
    "E": (.60, [[(.58, T), (B, T), (B, B), (.58, B)], [(B, .5), (.52, .5)]]), "F": (.56, [[(.55, T), (B, T), (B, -.1)], [(B, .48), (.49, .48)]]), "H": (.74, [[(B, -.1), (B, 1.1)], [(.655, -.1), (.655, 1.1)], [(B, .5), (.655, .5)]]), "I": (W, [[(B, -.1), (B, 1.1)]]),
    "L": (.55, [[(B, 1.1), (B, B), (.54, B)]]), "N": (.76, [[(B, -.1), (B, 1.1)], [(.675, -.1), (.675, 1.1)], [(B, .98), (.675, .02)]]), "O": (.82, [O(.41, .5, .325, T - .5)]),
    "P": (.65, [[(B, -.1), (B, T), *e(.35, .67, .215, T - .67, 90, -90), (B, .67 - (T - .67))]]), "R": (.70, [[(B, -.1), (B, T), *e(.35, .67, .215, T - .67, 90, -90), (B, .67 - (T - .67))], [(.33, .43), (.625, -.12)]]),
    "S": (.63, [[*e(.315, .708, .215, T - .708, 22, 270, 18), *e(.315, .292, .225, .292 - B, 90, -156, 18)[1:]]]), "T": (.66, [[(0, T), (.66, T)], [(.33, -.1), (.33, T)]]),
    "0": (.60, [O(.30, .5, .215, T - .5)]), "1": (.46, [[(.33, -.1), (.33, 1.1)], [(.33, .93), (.08, .72)]]), "2": (.60, [[*e(.30, .69, .205, T - .69, 170, -32, 16), (.105, B + .02), (.105, B), (.56, B)]]),
    "3": (.60, [[*e(.28, .705, .195, T - .705, 152, -90, 16), (.20, .705 - (T - .705))], [(.20, .705 - (T - .705)), *e(.28, .295, .22, .705 - (T - .705) - .295, 90, -152, 16)]]), "4": (.62, [[(.42, -.1), (.42, 1.1)], [(.40, 1.0), (.10, .29), (.60, .29)]]),
    "5": (.60, [[(.52, T), (.16, T), (.125, .53), *e(.285, .335, .215, .335 - B, 122, -150, 16)]]), "6": (.60, [O(.30, .315, .212, .315 - B), [(.088, .315), (.10, .52), (.185, .74), (.40, .95)]]), "7": (.56, [[(.03, T), (.465, T), (.18, -.12)]]),
    "8": (.60, [O(.30, .710, .180, T - .710), O(.30, .300, .212, .300 - B)]), "9": (.60, [O(.30, .685, .212, T - .685), [(.512, .685), (.50, .48), (.415, .26), (.20, .05)]]),
    ".": (W, [[(0, B), (W, B)]]),
    # Hebrew block letters
    "א": (.73, [[(.05, 1.06), (.68, -.06)], [(.60, 1.1), (.60, .74), (.44, .47)], [(.13, -.1), (.13, .33), (.29, .58)]]), "ב": (.68, [[(.05, T), *c(.53, T, .15), (.53, B)], [(0, B), (.68, B)]]),
    "ג": (.52, [[(.05, T), *c(.36, T, .12), (.36, .42), (.45, -.12)], [(.03, B), (.17, B), (.35, .36)]]), "ה": (.71, [[(.03, T), *c(.625, T, .14), (.625, -.1)], [(.14, -.1), (.14, .60)]]), "ו": (.30, [[(.02, T), *c(.215, T, .11), (.215, -.1)]]),
    "ח": (.71, [[(B, -.1), (B, T), *c(.625, T, .14), (.625, -.1)]]), "י": (.30, [[(.02, T), *c(.215, T, .11), (.215, .47)]]), "כ": (.62, [[(.04, T), *e(.27, .5, .265, T - .5, 90, -90, 18), (.04, B)]]),
    "מ": (.75, [[(.045, 1.08), (.19, .60), (.075, -.12)], [(.175, .63), (.33, T), *c(.665, T, .16), (.665, B), (.36, B)]]), "ן": (.30, [[(.02, T), *c(.215, T, .11), (.215, -.30)]], -.30), "נ": (.44, [[(.09, T), *c(.355, T, .11), (.355, B), (.02, B)]]),
    "ס": (.78, [O(.40, .5, .30, T - .5), [(.03, T), (.48, T)]]), "ע": (.71, [[(.625, 1.1), (.625, .62), (.50, .32), (.02, .055)], [(.135, 1.1), (.135, .66), (.36, .22)]]), "צ": (.67, [[(.065, 1.07), (.585, .27), (.585, B), (.05, B)], [(.585, 1.1), (.585, .74), (.39, .53)]]),
    "ר": (.62, [[(.04, T), *c(.535, T, .17), (.535, -.1)]]), "ש": (.85, [[(B, 1.1), (.10, .50), *e(.38, .40, .27, .40 - B, 190, 270, 8), *e(.47, .40, .27, .40 - B, 270, 350, 8), (.765, 1.1)], [(.425, 1.1), (.40, .62), (.13, .42)]]), "ת": (.72, [[(.08, T), *c(.635, T, .14), (.635, -.1)], [(.20, T), (.20, .20), (.12, B), (-.02, B)]]),
}


def stroke(p):
    """closed centre lines give a ring without a seam"""
    if len(p) > 20 and math.dist(p[0], p[-1]) < 1e-6: q = Polygon(p); return q.buffer(W / 2, quad_segs=4).difference(q.buffer(-W / 2, quad_segs=4))
    return LineString(p).buffer(W / 2, cap_style=2, join_style=2 if len(p) < 7 else 1, mitre_limit=6, quad_segs=4)


def glyph(ch, tol=.0025):
    """outline polygons; tol = simplification in cap heights (smaller for large numerals)"""
    w, strokes, *lo = S[ch]; g = unary_union([stroke(p) for p in strokes])
    g = g.intersection(box(-1, lo[0] if lo else 0, 3, 1)).buffer(.004).buffer(-.004).simplify(tol); ps = [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.area > 1e-4]
    r = lambda x: [(round(a, 4), round(b, 4)) for a, b in list(x.coords)[:-1]]; return {"adv": w + .15, "p": [(r(q.exterior), [r(h) for h in q.interiors if Polygon(h).area > 1e-4]) for q in ps]}


G = {k: glyph(k) for k in S}; G[" "] = {"adv": .42, "p": []}; CAP = 1.0

if __name__ == "__main__":
    import sys
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1500, 860), "#0b7f49"); d = ImageDraw.Draw(im)
    for i, (s, h) in enumerate((("מרחב מוגן", 105), ("יציאה  כיבוי אש", 105), ("מערכת סינון", 105), ("PROTECTED SPACE", 80), ("FIRE HOSE  AIR FILTRATION", 80), ("0123456789", 80))):
        s = s[::-1] if any("א" <= q <= "ת" for q in s) else s; x, y = 40, 140 + i * 138
        for q in s:
            for o, hs in G[q]["p"]:
                d.polygon([(x + a * h, y - b * h) for a, b in o], fill="white"); [d.polygon([(x + a * h, y - b * h) for a, b in k], fill="#0b7f49") for k in hs]
            x += G[q]["adv"] * h
    im.save(sys.argv[1])
