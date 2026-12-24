"""Road surfaces and ground. Scans (CC0) are re-graded: slow brightness drift removed, colour set to the site, relief from the scan; coatings, dirt and mixes are our own."""
from texkit import *
from cc0 import scan


def _px(a, n): return a if a.shape[0] == n else cv2.resize(a, (n, n), interpolation=cv2.INTER_AREA)
def _grade(s, mean, contrast=1.0, sat_=1.0, drift=90, keep=.15):
    a = flat_light(np.maximum(s["albedo"], 1e-3), drift, keep); return fit(saturate(a, sat_), hexlin(mean) if isinstance(mean, str) else mean, contrast, .01, .8)
def _amp(n, k, low=None):
    """slopes x k. low: remove the net tilt of a scan and keep only this share of the slopes longer than 1/8 tile; hex tiling turns every patch, so a tilt of 3 degrees would show as light and dark patches in low sun"""
    s = n[..., :2] / np.maximum(n[..., 2:], .12)
    if low is not None: p = s.shape[0] // 4; b = cv2.GaussianBlur(np.pad(s, ((p, p), (p, p), (0, 0)), mode="wrap"), (0, 0), s.shape[0] / 16)[p:-p, p:-p]; s = s - b * (1 - low); s = s - s.reshape(-1, 2).mean(0)
    n = np.dstack([s * k, np.ones(s.shape[:2], f32)]); return (n / np.linalg.norm(n, axis=2, keepdims=True)).astype(f32)
def _ao(a): d = 1 - a; return 1 - d * min(1.0, .10 / float(d.mean()))      # scan AO is far too deep for a light model that also takes micro shadows from it (the dry soil lost 87 % of its sun)
def _hf(s): h = s["height"]; return h - cv2.GaussianBlur(np.pad(h, 64, mode="wrap"), (0, 0), 20)[64:-64, 64:-64]


def asphalt():
    """main road: dense asphalt 0/11, a few years old, bitumen worn off the stones"""
    s = scan("asphalt_pit_lane"); k = Kit("asphalt", 2.0, 2048); c = _grade(s, "#4b4a49", .80, .28); t = lum(c); ao = s["ao"]; h = _hf(s); up = rng01(h)
    c = mix(c, c * np.array([1.10, 1.08, 1.04], f32), up) * (1 - .22 * (1 - up) ** 2)[..., None]; r = .84 + .10 * (1 - up) - .06 * smooth(.09, .2, t); finish("asphalt", c, r, normal=_amp(s["normal"], 1.0), ao=ao ** 1.1, height=up, relief=.004, own=False, h=None)


def asphalt_old():
    """side streets and car parks: bleached, stones polished, dust in the pores"""
    s = scan("Asphalt031"); k = Kit("asphalt_old", 2.0, 2048); c = _grade(s, "#69665f", 1.0, .0) * np.array([1.02, 1.0, .955], f32); up = rng01(_hf(s)); dust = smooth(-.6, 1.6, k.fbm(6, 300, .9)) * (1 - up * .6); c = mix(c, np.array([.25, .215, .165], f32), .22 * dust); tar = smooth(1.6, 2.4, k.fbm(7, 200, .9)); c *= (1 - .16 * tar)[..., None]
    r = .86 + .06 * dust - .05 * up - .05 * tar; finish("asphalt_old", c, r, normal=_amp(s["normal"], .9), ao=s["ao"], height=up, relief=.003, own=False)


def asphalt_red():
    """bus lane: red pigmented binder over the asphalt, polished through on the stone tips, rubber film. Our own coat on the scanned relief"""
    s = scan("asphalt_pit_lane"); k = Kit("asphalt_red", 2.0, 2048); up = rng01(_hf(s)); stone = _grade(s, "#6a625b", .9, .40); t = np.clip(lum(stone) / lum(stone).mean(), .35, 2.6); w = .55 * k.fbm(5, 420, .95) + .95 * unit(up) + .45 * k.fbm(2, 12, 1.0); worn = smooth(.75, 2.3, w); gi, gd, gp = k.grains(.0022); g = k.r.standard_normal(len(gp)).astype(f32)[gi]
    red = hexlin("#a03a40") * (np.exp(.10 * g + .05 * k.fbm(4, 200, 1.0)) * t ** .42)[..., None]; red = mix(red, hexlin("#ae6868"), .35 * smooth(.2, 1.6, k.fbm(5, 260, 1.0))); c = mix(red, stone, .80 * worn); film = smooth(-.2, 2.0, k.fbm(3, 160, 1.0)); c = mix(c, np.array([.07, .062, .058], f32), .34 * film * (.4 + .6 * up)); c *= (1 - .38 * (1 - up) ** 2)[..., None]
    n = blend_n(_amp(s["normal"], .95), k.normal(.00006 * g + .00005 * k.band(.0015))); finish("asphalt_red", saturate(c, .675) * 1.15, .87 - .06 * worn - .05 * film + .02 * g, normal=n, ao=s["ao"], height=up, relief=.004, own=True, noisy=True)


def road_paint():
    """thermoplastic marking with glass beads: rolled skin, stone tips and chips worn through, few hairline cracks. Neutral white, tint for yellow / blue"""
    s = scan("asphalt_pit_lane"); k = Kit("road_paint", 2.0, 2048); up = rng01(_hf(s)); asp = _grade(s, "#55524f", .9, .25); g = k.band(.0016, .5)
    w = .60 * k.fbm(9, 620, .75) + .62 * unit(up) + .50 * k.fbm(1.5, 9, 1.0); worn = smooth(1.62, 2.25, w); thin = smooth(.5, 2.0, w); p = k.points(.11, 1.0); dx, dy = (k.band(.03) * .008 + k.band(.006) * .001 for _ in (0, 1)); d, i = k.cells(p, 2, dx, dy); crack = (1 - smooth(.0002, .0010, k.edge(p, i, dx, dy))) * smooth(.4, 1.3, k.fbm(3, 30, 1.0)); bare = np.maximum(worn, .6 * crack)
    q = np.array([.72, .715, .685], f32) * np.exp(.03 * g + .035 * k.fbm(5, 200, 1.0))[..., None]; dirt = sat(.14 + .30 * smooth(-.3, 2, k.fbm(3, 300, 1.0)) + .22 * thin + .25 * (1 - up) ** 2); q = mix(q, np.array([.22, .205, .185], f32), dirt * .60); c = mix(q, asp, .90 * bare)
    hh = .0011 * k.blur(1 - bare, .0008) + .00005 * g; n = blend_n(mix(_amp(s["normal"], .5), _amp(s["normal"], 1.0), bare), k.normal(hh)); finish("road_paint", c, mix(.58 + .14 * dirt + .02 * g, .88, bare), normal=n, ao=mix(s["ao"] ** .5, s["ao"], bare), height=sat(.35 * up + .6 * (1 - bare)), relief=.004, own=True, noisy=True)


def soil():
    """dark garden soil for beds and planters"""
    s = scan("brown_mud_dry"); c = _grade(s, "#624c39", .92, .62); finish("soil", c, .92 + .05 * (1 - rng01(s["height"])), normal=_amp(s["normal"], 1.0, 0.5), ao=_ao(s["ao"]), height=rng01(s["height"]), relief=.03, own=False, rdo=16)


def soil_dry():
    """the Nesher lots: pale grey-beige clay, shrinkage cracks, limestone chips"""
    s = scan("dry_ground_rocks"); c = _grade(s, "#b3a38b", .85, .50, 140, .25); finish("soil_dry", saturate(c, .84), np.full(c.shape[:2], .93, f32) + .03 * (1 - rng01(s["height"])), normal=_amp(s["normal"], 1.0, 0.8), ao=_ao(s["ao"]), height=rng01(s["height"]), relief=.045, own=False, rdo=16)


def gravel():
    """crushed limestone 16-25 mm, light grey with a warm dust"""
    s = scan("gravel_floor_02"); k = Kit("gravel", 2.0, 2048); c = _grade(s, "#aba497", .95, .55); c = mix(c, np.array([.42, .36, .28], f32), .14 * smooth(-.6, 1.6, k.fbm(4, 60, 1.1)) + .12 * (1 - rng01(s["height"]))); finish("gravel", c, .88 + .06 * (1 - rng01(s["height"])), normal=_amp(s["normal"], 1.0), ao=_ao(s["ao"]), height=rng01(s["height"]), relief=.028, own=False, rdo=16)


def grass_lawn():
    """kikuyu lawn, a little sun-tired"""
    s = scan("Grass004"); k = Kit("grass_lawn", 2.0, 2048); c = _grade(s, "#5b7434", .95, .82); up = rng01(s["height"]); y = smooth(-.2, 2.0, k.fbm(4, 160, 1.0)); c = mix(c, c * np.array([1.45, 1.12, .9], f32), .45 * y); c *= (.62 + .5 * up)[..., None]; finish("grass_lawn", c, .78 + .12 * (1 - up), normal=_amp(s["normal"], .9), ao=_ao(s["ao"]), height=up, relief=.035, own=False, rdo=16)


def grass_dry():
    """summer-dry grass over soil"""
    s = scan("withered_grass"); k = Kit("grass_dry", 2.0, 2048); c = _grade(s, "#ae976e", 1.22, .92, 110, .4); up = rng01(s["height"]); g = smooth(.6, 1.9, k.fbm(4, 90, 1.0)); c = mix(c, lum(c)[..., None] * np.array([.86, 1.10, .50], f32) * .8, .22 * g); finish("grass_dry", c, .86 + .08 * (1 - up), normal=_amp(s["normal"], 1.0), ao=_ao(s["ao"]), height=up, relief=.035, own=False, rdo=16)


def scrub():
    """batha slope: clay and stones, straw and green weeds mixed by height (own composite, 4 m)"""
    n = 2048; k = Kit("scrub", 4.0, n); A = scan("dry_ground_rocks"); B = scan("withered_grass"); G = scan("forrest_ground_01"); T = lambda a: np.tile(_px(a, n // 2), (2, 2) + (1,) * (a.ndim - 2)); L = []
    for s, m, ct, st, f in ((A, "#a5967c", .85, .50, lambda a: a), (B, "#a08d5f", 1.0, .85, T), (G, "#6f7544", 1.0, .8, T)): L.append((f(_grade(s, m, ct, st, 110, .25)), f(s["normal"]), f(s["ao"]), rng01(f(s["height"]))))
    straw = k.fbm(4, 260, .9); weed = k.fbm(5, 200, .9); W = np.stack([.55 * L[0][3], .55 * L[1][3] + .55 * straw + .1, .55 * L[2][3] + .55 * weed - .15], -1); W = np.maximum(0, W - W.max(-1, keepdims=True) + .22); W /= W.sum(-1, keepdims=True)
    c, nm = (sum(l[j] * W[..., i:i + 1] for i, l in enumerate(L)) for j in (0, 1)); ao, h = (sum(l[j] * W[..., i] for i, l in enumerate(L)) for j in (2, 3)); finish("scrub", saturate(c, .68), .88 + .07 * (1 - h), normal=_amp(nm, 1, .8), ao=_ao(ao), height=rng01(h + .15 * unit(W[..., 1] + W[..., 2])), relief=.06, own=True, noisy=True, rdo=16)


def mulch():
    """shredded bark mulch in the planting beds"""
    s = scan("wood_chips"); k = Kit("mulch", 2.0, 2048); c = _grade(s, "#61462f", .85, .72); up = rng01(s["height"]); finish("mulch", c * (.7 + .4 * up)[..., None], .88 + .07 * (1 - up), normal=_amp(s["normal"], 1.0, 0.8), ao=_ao(s["ao"]), height=up, relief=.03, own=False, rdo=16)
