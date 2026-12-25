"""Legends of the keyboards: what is printed on every key and where it lies in the print sheet (free area of lobby_print that used to hold an unused book cover).
English letter on the left, Hebrew letter on the right, 3.5 mm high, as on the keyboards sold in Israel. furniture_lobby_textures.py draws the sheet, furniture_work_devices.py puts it on the key tops.
A cell is a strip over the upper part of a key top; the rest of the top uses the plain cell."""
BOX = (448, 752, 888, 1337); N = 2048; PPM = 6.0            # pixels in the 2048 sheet, row 0 = top; pixels per mm (the shipped map has half of them)
CW, GAP = 72, 1                                             # width of a cell (12 mm = key top), space between two cells
HIGH = dict(letter=32, word=24, low=22)                     # strip heights in pixels: 5.3 mm letters and digits, 4 mm words, 3.7 mm function keys
HE = dict(zip("QWERTYUIOPASDFGHJKL;'ZXCVBNM,./", "/'קראטוןםפשדגכעיחלךף,זסבהנמצתץ."))
D = ["`~", "1!", "2@", "3#", "4$", "5%", "6^", "7&", "8*", "9(", "0)", "-_", "=+"]
MAIN = [["Esc", *(f"F{i}" for i in range(1, 13)), "@vol-", "@vol+"], [*D, "@back"], ["Tab", *"QWERTYUIOP", "[{", "]}", "\\|"], ["Caps", *"ASDFGHJKL;'", "Enter"], ["Shift", *"ZXCVBNM,./", "Shift"], ["Ctrl", "@win", "Alt", None, "Alt", "Fn", "@menu", "Ctrl"]]
NAV = [["PrtSc", "ScrLk", "Pause"], ["Ins", "Home", "PgUp"], ["Del", "End", "PgDn"], [], [None, "@up", None], ["@left", "@down", "@right"]]
PAD = [["@prev", "@play", "@next", "@mute"], ["Num", "#/", "#*", "#-"], ["#7", "#8", "#9", "#+"], ["#4", "#5", "#6", "#="], ["#1", "#2", "#3", "#%"], ["#0", "#.", "Enter"]]
LAPTOP = [["Esc", *(f"F{i}" for i in range(1, 13)), "PrtSc", "Del"], *MAIN[1:5], ["Ctrl", "Fn", "@win", "Alt", None, "Alt", "Ctrl", "@left", "@down", "@right"]]


def kind(k): return "low" if k in LOW else "word" if len(k) > 2 and k[0] != "#" or k in ("Fn",) else "letter"


LOW = {k for r in (MAIN[0], NAV[0], PAD[0]) for k in r}      # in the 13.5 mm row


def _cells():
    ids = list(dict.fromkeys(k for b in (MAIN, NAV, PAD, LAPTOP) for r in b for k in r if k)); ids.sort(key=lambda k: -HIGH[kind(k)]); c = {}; x, y = BOX[0] + 1, BOX[1] + 1; h = HIGH[kind(ids[0])]
    for k in [*ids, ""]:                                    # "" = plain
        g = HIGH[kind(k)] if k else HIGH["low"]
        if x + CW > BOX[2] or g != h: x, y, h = BOX[0] + 1, y + h + GAP, g
        c[k] = (x, y, x + CW, y + g); x += CW + GAP
    assert y + h <= BOX[3], (y + h, BOX[3]); return c


CELL = _cells()


def cell_uv(k, pad=0):
    x0, y0, x1, y1 = CELL[k or ""]; return (x0 + pad) / N, 1 - (y1 - pad) / N, (x1 - pad) / N, 1 - (y0 + pad) / N


def draw(text, shape=(BOX[3] - BOX[1], BOX[2] - BOX[0]), ss=6):
    """coverage 0..1 of the light print in BOX; text = the text function of furniture_lobby_textures"""
    import numpy as np
    from PIL import Image, ImageDraw
    im = Image.new("L", (shape[1] * ss, shape[0] * ss), 0); d = ImageDraw.Draw(im); m = PPM * ss
    for k, (x0, y0, x1, y1) in CELL.items():
        if not k: continue
        X, Y, W, H = (x0 - BOX[0]) * ss, (y0 - BOX[1]) * ss, (x1 - x0) * ss, (y1 - y0) * ss; at = lambda u, v: (X + u * m, Y + v * m); poly = lambda *p: d.polygon([at(*q) for q in p], fill=255); box = lambda a, b, c, e: d.rectangle([at(a, b), at(c, e)], fill=255)
        put = lambda s, u, v, cap, fam="manrope", wt=600, anchor="l": text(im, at(u, v), s, fam, wt, round(cap / (.72 if fam == "manrope" else .565) * m), 255, anchor)
        w, h = W / m, H / m; c = h / 2
        if k[0] == "@":                                     # little pictures
            n = k[1:]; o = 1.1; tri = lambda x, s, r=1.15: poly((x, c - r), (x + s * 1.9, c), (x, c + r))
            if n in ("left", "right", "up", "down", "back"):
                L = 3.6 if n == "back" else 1.5; dx, dy = dict(left=(-1, 0), right=(1, 0), up=(0, -1), down=(0, 1), back=(-1, 0))[n]; mx, my = o + L / 2 + .9, c; t = .24; a = lambda f, s: (mx + dx * f - dy * s, my + dy * f + dx * s)
                poly(a(-L / 2 - .3, -t), a(L / 2 - .4, -t), a(L / 2 - .4, t), a(-L / 2 - .3, t)); poly(a(L / 2 - .7, -1.0), a(L / 2 + .75, 0), a(L / 2 - .7, 1.0))
            elif n == "win": [box(o + i * 1.5, c - 1.35 + j * 1.5, o + i * 1.5 + 1.28, c - 1.35 + j * 1.5 + 1.28) for i in (0, 1) for j in (0, 1)]
            elif n == "menu": box(o, c - 1.4, o + 2.5, c + 1.4); d.rectangle([at(o + .3, c - 1.1), at(o + 2.2, c + 1.1)], fill=0); [box(o + .65, c - .75 + .62 * j, o + 1.85, c - .52 + .62 * j) for j in range(3)]
            elif n == "play": tri(o, 1); [box(o + 2.6 + j * .85, c - 1.15, o + 3.0 + j * .85, c + 1.15) for j in (0, 1)]
            elif n in ("prev", "next"): s = 1 if n == "next" else -1; q = o if s > 0 else o + 4.2; tri(q, s); tri(q + s * 1.8, s); box(*sorted((q + s * 3.75, q + s * 4.15))[:1], c - 1.15, sorted((q + s * 3.75, q + s * 4.15))[1], c + 1.15)
            else:                                           # loudspeaker
                box(o, c - .55, o + .8, c + .55); poly((o + .6, c - .5), (o + 1.7, c - 1.35), (o + 1.7, c + 1.35), (o + .6, c + .5)); z = o + 2.4
                if n == "mute": d.line([at(z, c - .8), at(z + 1.6, c + .8)], fill=255, width=round(.36 * m)); d.line([at(z, c + .8), at(z + 1.6, c - .8)], fill=255, width=round(.36 * m))
                else: box(z, c - .19, z + 1.7, c + .19); n == "vol+" and box(z + .66, c - .85, z + 1.04, c + .85)
        elif k in LOW: put(k, 1.0, c + 1.15, 2.3)
        elif kind(k) == "word": put(k, 1.0, c + 1.15, 2.4)
        elif k[0] == "#": put(k[1:], 1.2, c + 1.75, 3.5)
        elif len(k) == 2: put(k[0], 1.2, c + (2.6 if k[0] == "`" else 1.75), 3.5); put(k[1], w - 1.2, c + 1.75, 3.1, anchor="r")
        else: put(k, 1.2, c + 1.75, 3.5); put(HE[k], w - 1.2, c + 1.55, 3.3, "assistant", 500 if HE[k] not in "/',." else 700, "r")
    a = np.asarray(im, np.float32) / 255; return a.reshape(shape[0], ss, shape[1], ss).mean((1, 3))
