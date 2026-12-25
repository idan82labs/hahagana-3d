"""Wall pieces of the lobby, gallery and cafe: display, tenant directory, chalk menus, paintings, plinth.   usage: python status/pipeline/furniture/furniture_lobby_walls.py [ids]
Wall items: back at y = 0, front +y, origin on the floor line below the item (z in the model = height above the floor)."""
from furniture_lobby_lib import *
from furniture_lobby_textures import uv as reg, plate_uv, font


def frame(w, h, face, depth, mat, L, y0=0.0, b=.0015, lip=None, grain=True):
    """mitred frame, outer size w x h, centred on x, standing on z = 0, back at y0. face = visible width, depth = towards the viewer; lip = (width, depth) of a rebate on the inner side"""
    a = face / 2; x, z0, z1 = w / 2 - a, a, h - a; P = [(-x, y0, z0), (x, y0, z0), (x, y0, z1), (-x, y0, z1)]
    if lip and L < 2: s = [(-a, 0), (a - lip[0], 0), (a - lip[0], lip[1]), (a, lip[1]), (a, depth), (-a, depth)]; r = [0, 0, 0, b, b, b]
    else: s = [(-a, 0), (a, 0), (a, depth), (-a, depth)]; r = [0, 0, b, b]
    return sweep(P, fillet(s, r, 1, True) if L == 0 else s, mat, closed=True, up=(0, 1, 0), sa=40, swap=grain)


def mitres(w, h, face, y, t=.0005):
    """hairline joints of a mitred frame: thin dark strips on the diagonals of the front face"""
    o = []
    for sx in (-1, 1):
        for z, sz in ((0, 1), (h, -1)):
            a, b, n = np.array([sx * (w / 2 - .0012), y, z + sz * .0012]), np.array([sx * (w / 2 - face), y, z + sz * face]), np.array([sz * sx, 0, 1.0]) * t / 2 * .7071; q = quad(a - n, a + n, b + n, b - n, "metal_black"); o.append(q if tri_normals(q.P, q.T)[0][0, 1] > 0 else q.flip())
    return [p.ghost() for p in o]


def pic(x0, x1, z0, z1, y, name, mat, lying=False, rect=None):
    """printed / painted rectangle facing +y; x0 < x1. The left edge of the picture is at +x (viewer's left)"""
    u0, v0, u1, v1 = rect or reg(name); t = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    if lying: t = [(u1, v0), (u1, v1), (u0, v1), (u0, v0)]                    # pictures that lie on their side in the atlas (top = left)
    return quad((x1, y, z0), (x0, y, z0), (x0, y, z1), (x1, y, z1), mat, uv=t)


def wall_text(txt, fam, wt, h, mat, L, depth=.002, align="c", track=0.0, tol=.0012):
    """raised lettering facing +y, reference point at x = 0, baseline z = 0, back at y = 0"""
    he = any("\u0590" <= c <= "\u05ff" for c in txt); font(fam, "hebrew" if he else "latin", wt, 32); f = str(SCRATCH / f"fonts/{fam}-{'hebrew' if he else 'latin'}-{wt}.ttf")
    p = prism(text_poly(txt, f, h, track, tol, align), [(0, 0), (0, depth)] if L == 0 else [(0, depth)], mat, top=mat, sa=44, swap=True); return group(flat(p), lambda q: q.xf(np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]], float)))


# ------------------------------------------------------------------ display
def screen(aid="lobby_screen", mark=False):
    W, H, Z = 2.4, 1.4, 1.35
    def b(L):
        o = []
        if L < 2: o.append(cbox((0, .021, .06), (W - .16, .042, H - .12), "metal_black", .004 if L == 0 else 0, faces="xXYzZ"))   # housing, stands off the frame like a slim commercial display
        o.append(frame(W, H, .012, .036, "bronze_dark", L, .040, .0012, (.003, .0325)) if L < 2 else cbox((0, .058, 0), (W, .036, H), "bronze_dark", 0, faces="xXYzZ"))
        if L < 2: o.append(cbox((0, .0445, .007), (W - .014, .009, H - .014), "metal_black", 0, faces="y"))
        e, y = (.0102, .0740) if L < 2 else (.0065, .0790); plate = lambda e, y, m: quad((W / 2 - e, y, e), (-W / 2 + e, y, e), (-W / 2 + e, y, H - e), (W / 2 - e, y, H - e), m); o.append(plate(e, y, "screen_off"))      # glass 2 mm behind the face of the frame, black gasket of 1.2 mm around it
        if L == 0: o.append(plate(.0088, .0710, "metal_black").ghost()); o += mitres(W, H, .009, .07615); o.append(cbox((W / 2 - .06, .0742, .014), (.006, .001, .002), "led_status_white", 0, faces="Y"))
        if mark: o += group(logo(.52, .0012, "screen_ui_gold", max(L, 1)), lambda p: p.move(0, .0743 if L < 2 else .0799, H / 2 - .23))
        return group(o, lambda p: p.move(0, 0, Z))
    make(aid, b, mount="wall", note=f"wall mounted: origin on the floor below, bottom z={Z}, centre z={Z + H / 2:.2f}, faces +y" + ("; gold STATUS mark glows on the panel (channel screen)" if mark else ""), extra=dict(name_en="Lobby display with logo", name_he="מסך לובי עם לוגו") if mark else None)


# ------------------------------------------------------------------ directory
FLOORS = [("roof", None), (10, 5), (9, 5), (8, 5), (7, 5), (6, 5), (5, 18), (4, 11), (3, (1, 2, 2.1, *range(3, 9), 8.1, *range(9, 18))), (2, 18), (1, "clinics"), (0, "ground")]   # units as numbered on the brochure plans
def directory():
    W, H, Z = 1.0, 1.8, .62; f = .020; pitch = .0640; pw, ph = .1545, .0515; xr = -(W / 2 - f - .018)                          # xr = right edge for the viewer
    def b(L):
        o = [frame(W, H, f, .056, "bronze_dark", L, 0, .0016)] + (mitres(W, H, f - .0016, .05615) if L == 0 else [])
        o.append(quad((W / 2 - f, .018, f), (-W / 2 + f, .018, f), (-W / 2 + f, .018, H - f), (W / 2 - f, .018, H - f), "bronze_dark"))
        top = H - f - .222
        if L < 2:
            o += group(logo(.150, .004, "gold_brushed", L), lambda p: p.move(W / 2 - f - .115, .018, top + .068))
            o += group(wall_text("מדריך הבניין", "assistant", 700, .030, "gold_brushed", L, .003, "l"), lambda p: p.move(0)); q = o[-1]; w = np.ptp(q.P[:, 0]); q.move(xr + w, .018, top + .112)
            o += wall_text("BUILDING DIRECTORY", "manrope", 600, .0135, "gold_brushed", L, .002, "l", .0022); q = o[-1]; w = np.ptp(q.P[:, 0]); q.move(xr + w, .018, top + .074)
        z = top; col = lambda i: xr + .112 + (4.5 - (4 - i) - .0) * .1615 if False else xr + .110 + (i + .5) * .1615                                            # column 0 beside the floor number (Hebrew reads from the right)
        for fl, n in FLOORS:
            un = [f"o{k}" for k in (range(1, n + 1) if isinstance(n, int) else n)] if not isinstance(n, (str, type(None))) else []; rows = max(1, -(-len(un) // 5))
            if L < 2: o.append(cbox((0, .0195, z - .0012), (W - 2 * f - .03, .003, .0016), "gold_brushed", 0, faces="YzZ" if L == 0 else "Y"))     # floor divider
            if fl != "roof" and L < 2: o += (q := wall_text(str(fl), "manrope", 700, .0300, "gold_brushed", L, .003, "c")); group(q, lambda p: p.move(xr + .046, .018, z - pitch / 2 - .015))
            for r in range(rows):
                zc = z - (r + .5) * pitch
                if fl == "roof": pl = ["roof"] + [None] * 4
                elif n == "clinics": pl = ["clinics", "*", None, None, None]
                elif n == "ground": pl = ["lobby", "retail", "cafe", None, None]
                else: pl = (un[r * 5:r * 5 + 5] + [None] * 5)[:5]
                if L < 2:
                    for i, k in enumerate(pl):
                        if k in (None, "*"): continue
                        w2 = pw + .1615 * (k == "clinics"); x = col(i) + (.1615 / 2 if k == "clinics" else 0); y = .0225
                        if L == 0: o.append(cbox((x, .0202, zc - ph / 2), (w2, .0045, ph), "lobby_prop_matte", 0, faces="xXzZ").tint("#cfc6b4"))
                        o.append(pic(x - w2 / 2, x + w2 / 2, zc - ph / 2, zc + ph / 2, y, None, "lobby_print", rect=plate_uv(k)))
                    if L == 0: o.append(cbox((-xr - .1615 * 2.5 - .005 + 0, .0190, zc - pitch / 2 + .0005), (.1615 * 5 + .004, .0050, .0052), "metal_black", 0, faces="YzZ"))      # carrier rail below the row
                else:
                    k = sum(1 for q in pl if q); o.append(quad(*[(x, .0225, zz) for x, zz in ((col(k - 1) + pw / 2, zc - ph / 2), (col(0) - pw / 2, zc - ph / 2), (col(0) - pw / 2, zc + ph / 2), (col(k - 1) + pw / 2, zc + ph / 2))], "lobby_prop_matte").tint("#cfc7b7"))
            z -= rows * pitch
        if L == 0:                                                                                                                       # screw covers
            for x in (-1, 1):
                for zz in (.045, H - .045): o.append(lathe([(.0065, 0), (.0065, .0025), (.0045, .0035), (0, .0035)], 12, "gold_brushed").rx(-90).move(x * (W / 2 - f - .014), .018, zz) if 0 else cbox((x * (W / 2 - f / 2), .056, zz), (.006, .0012, .006), "gold_brushed", 0, faces="xXYzZ"))
        return group(o, lambda p: p.move(0, 0, Z))
    make("lobby_directory", b, mount="wall", ao_dist=.12, note=f"wall mounted: origin on the floor below, bottom z={Z}, top z={Z + H:.2f}, faces +y. Lists floors and office numbers of the brochure plans, no tenant names")


# ------------------------------------------------------------------ chalk menus
def menu(aid, w, h, region, z, lying, extra=None):
    def b(L):
        f = .035; o = [frame(w, h, f, .032, "wood_oak", L, .004, .0022, (.010, .016))]; y = .0205 if L < 2 else .0362
        if L < 2: o.append(cbox((0, .008, .01), (w - .02, .010, h - .02), "plastic_black", 0, faces="xXyzZ"))
        o.append(pic(-w / 2 + f - (.0095 if L < 2 else 0), w / 2 - f + (.0095 if L < 2 else 0), f - (.0095 if L < 2 else 0), h - f + (.0095 if L < 2 else 0), y, region, "lobby_chalk", lying))
        if L == 0:                                                                                                                       # chalk ledge with two sticks, hanging eyes
            o.append(sweep([(-.20, .036, .010), (.20, .036, .010)], fillet([(0, 0), (.016, 0), (.016, .010), (.0125, .010), (.0125, .0035), (0, .0035)], [0, .001, .001, .001, .001, 0], 1, True), "metal_black"))
            for x, l, c, r in ((.05, .055, "#f3efe6", 4), (-.03, .038, "#e8c56a", -7)): o.append(lathe([(0, 0), (.0045, 0), (.0048, l), (0, l)], 8, "lobby_prop_matte").tint(c).ry(90).rz(r).move(x, .0433, .0183))
        return group(o, lambda p: p.move(0, 0, z))
    make(aid, b, mount="wall", note=f"wall mounted: origin on the floor below, bottom z={z}, centre z={z + h / 2:.2f}, faces +y; chalk picture drawn by the team (generic menu)", extra=extra)


# ------------------------------------------------------------------ paintings
def painting(aid, w, h, region, L_mat="wood_oak", extra=None, zc=1.55):
    cw, ch = w - .036, h - .036; u0, v0, u1, v1 = reg(region, 4)
    def b(L):
        o = []; z0 = zc - h / 2
        if L < 2:
            # floating frame: slim L-profile, 10 mm shadow gap around the stretched canvas
            a = .004; X, Z0, Z1 = w / 2 - a, a, h - a; s = [(-a, 0), (a + .030, 0), (a + .030, .006), (a, .006), (a, .048), (-a, .048)]
            o.append(sweep([(-X, 0, Z0), (X, 0, Z0), (X, 0, Z1), (-X, 0, Z1)], fillet(s, [0, 0, 0, 0, .001, .0012], 1, True) if L == 0 else s, L_mat, closed=True, up=(0, 1, 0), sa=40, swap=True).move(0, 0, z0))
            R = fillet([(-cw / 2, -ch / 2), (cw / 2, -ch / 2), (cw / 2, ch / 2), (-cw / 2, ch / 2)], .004, (3, 1)[L], True); q = prism(R, [(0, .008), (0, .0385), (.0012, .0420), (.0045, .0436)] if L == 0 else [(0, .008), (0, .0425)], "lobby_art", "lobby_art", sa=62)
            q = merge(flat(q)); q.xf(np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]], float)).move(0, 0, zc)
        else: q = cbox((0, .022, zc - ch / 2), (cw, .0436, ch), "lobby_art", 0, faces="xXYzZ"); o.append(cbox((0, .023, z0), (w, .046, h), L_mat, 0, faces="xXzZ")); o.append(quad((w / 2, .0425, z0), (-w / 2, .0425, z0), (-w / 2, .0425, z0 + h), (w / 2, .0425, z0 + h), L_mat))
        p = q.P[q.T]; q.UV = np.stack([u0 + (cw / 2 - p[..., 0]) / cw * (u1 - u0), v0 + (p[..., 2] - zc + ch / 2) / ch * (v1 - v0)], -1); o.append(q)
        return o
    make(aid, b, mount="wall", ao_dist=.10, note=f"wall mounted: origin on the floor below, centre z={zc}, faces +y; own painted picture", extra=extra)


# ------------------------------------------------------------------ plinth
def plinth():
    W, H = .45, 1.1
    def b(L):
        o = [cbox((0, 0, .025), (W, W, H - .025), "plaster_white", (.0025, .002, 0)[L], sa=40), cbox((0, 0, 0), (W - .05, W - .05, .028), "metal_black", 0, faces="xXyY")]
        if L < 2:
            x, z, y = -.135, H - .115, W / 2
            if L == 0: o.append(cbox((x, y + .0015, z), (.100, .003, .050), "lobby_prop_gloss", .0006, faces="xXYzZ").tint("#f2f0ea"))
            o.append(pic(x - .0485, x + .0485, z + .0015, z + .0485, y + (.0034 if L == 0 else .002), "caption", "lobby_print"))
        return o
    make("gallery_plinth", b, note="white plinth with shadow gap, object stands at z=1.10; caption on the +y face")


def sculpture():
    """pierced stone loop on a plinth"""
    W, H = .42, .96
    def b(L):
        o = [cbox((0, 0, .025), (W, W, H - .025), "plaster_white", (.0025, .002, 0)[L], sa=40), cbox((0, 0, 0), (W - .05, W - .05, .028), "metal_black", 0, faces="xXyY"), cbox((0, 0, H), (.17, .17, .035), "metal_black", (.002, .001, 0)[L])]
        n, m = ((60, 24), (26, 12), (11, 5))[L]; t = np.linspace(0, TAU, n, endpoint=False); P = np.stack([.150 * np.sin(t) * (1 - .10 * np.cos(t)) + .018 * np.sin(2 * t + .6), .040 * np.sin(2 * t), .275 - .205 * np.cos(t)], 1); r = .050 + .034 * (.5 + .5 * np.cos(t)) ** 1.3 + .010 * np.sin(t + .9)
        p = tube(P, r, "travertine", m, closed=True, sa=80, up=(0, 1, 0)); p.P[:, 1] *= .82; z = p.P[:, 2]; p.P[:, 2] = np.where(z < .012, .012 + (z - .012) * .12, z); o.append(uv_box(p).move(0, 0, H + .028) if False else p.move(0, 0, H + .028))
        if L < 2:
            x, z, y = -.12, H - .095, W / 2
            if L == 0: o.append(cbox((x, y + .0015, z), (.100, .003, .0346), "lobby_prop_gloss", .0006, faces="xXYzZ").tint("#f2f0ea"))
            o.append(pic(x - .0485, x + .0485, z + .0013, z + .0333, y + (.0034 if L == 0 else .002), "caption_b", "lobby_print"))
        return o
    make("gallery_sculpture", b, ao_dist=.25, note="extra: stone sculpture on a white plinth; caption on the +y face", extra=dict(name_en="Sculpture on plinth", name_he="פסל על כן"))


if __name__ == "__main__":
    run({"lobby_screen": screen, "lobby_screen_logo": lambda: screen("lobby_screen_logo", True), "lobby_directory": directory, "menu_board": lambda: menu("menu_board", .9, 1.3, "chalk_tall", 1.05, True),
         "menu_board_wide": lambda: menu("menu_board_wide", 2.0, 1.246, "chalk_wide", 1.55, False, dict(name_en="Wide menu chalkboard", name_he="לוח תפריט רחב")),
         "gallery_painting": lambda: painting("gallery_painting", 1.4, 1.0, "art_a"), "gallery_painting_b": lambda: painting("gallery_painting_b", 1.0, .682, "art_b", "metal_black", dict(name_en="Painting, sea", name_he="ציור, ים")),
         "gallery_painting_c": lambda: painting("gallery_painting_c", 1.8, .895, "art_c", "wood_walnut", dict(name_en="Painting, hills", name_he="ציור, הרים")), "gallery_plinth": plinth, "gallery_sculpture": sculpture})
