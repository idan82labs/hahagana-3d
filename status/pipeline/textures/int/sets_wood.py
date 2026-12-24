"""Woods, grown rather than scanned: every plank / veneer leaf is a plane cut through its own synthetic log (wobbling pith, random ring widths,
early / late wood, pores, medullary flecks), so no two planks are alike and nothing is book-matched. Authored with the grain along x, stored with the grain along +v (turn=True)."""
from texkit import *


def _ln(nx, ny, kx, ky, seed, wrap=True):
    """periodic lattice noise, kx * ky cells over nx * ny pixels, std ~ 1"""
    kx, ky = max(1, int(round(kx))), max(1, int(round(ky))); g = rng("ln", seed).standard_normal((ky, kx)).astype(np.float32); g = np.tile(g, (4 if ky < 4 else 1, 4 if kx < 4 else 1)); 
    x = (np.arange(nx, dtype=np.float32) + .5) * kx / nx - .5; y = (np.arange(ny, dtype=np.float32) + .5) * ky / ny - .5; X, Y = np.meshgrid(x, y); return sample(g, X, Y, cv2.INTER_CUBIC) * 1.45

def _oct(nx, ny, kx, ky, seed, n=3, gain=.5): return sum(_ln(nx, ny, kx * 2 ** i, ky * 2 ** i, (seed, i)) * gain ** i for i in range(n))


def _sheen(seed, a=.014): return a * noise(("sheen", seed), 3, 170, .9, (14, 1))     # gloss changes in streaks along the grain; clouds would show as stains in window reflections


# contrast across the grain within a hand's width, measured on photographs: .045-.067 of the brightness
OAK = dict(ring=.0030, rsd=.32, late=.09, early=.25, drift=.045, band=.07, pore=.32, porelen=.016, poredens=.9, fleck=.05, lateline=.09, fibre=.068)
WAL = dict(ring=.0052, rsd=.42, late=.10, early=.0, drift=.10, band=.16, pore=.30, porelen=.011, poredens=.55, fleck=.0, lateline=.25, fibre=.07)


def _cut(nx, ny, px, seed, sp, cut="crown", figure=1.0, periodic=True):
    """tone (log luminance), pore mask 0..1, red shift for a board nx (along the grain) by ny pixels"""
    r = rng("cut", seed); L, B = nx * px, ny * px; s = (np.arange(nx) + .5) / nx; t = ((np.arange(ny) + .5) / ny - .5) * B
    def wob(a, lo=1, hi=4): o = np.zeros(nx, np.float32); [o.__iadd__(a / k ** 1.2 * r.normal() * np.sin(2 * np.pi * (k * s + r.random()))) for k in range(lo, hi + 1)]; return o
    if cut == "crown": c0, d0 = r.uniform(-.22, .22) * B, r.uniform(.03, .075); dep = d0 + wob(.016 * figure * max(L, .8), 1, 2) + wob(.003, 3, 6)
    elif cut == "rift": c0, d0 = r.choice([-1, 1]) * r.uniform(.75, 1.4) * max(B, .16), r.uniform(.06, .16); dep = d0 + wob(.010 * figure, 1, 3)
    else: c0, d0 = r.choice([-1, 1]) * r.uniform(1.2, 2.2) * max(B, .16), r.uniform(.0, .04); dep = d0 + wob(.008 * figure, 1, 3)
    cen = c0 + wob(.010 * figure, 1, 3); T = t[:, None] - cen[None, :]
    dist = _oct(nx, ny, max(1, L / .55), max(1, B / .07), (seed, "d"), 2) * .0030 * figure + _oct(nx, ny, L / .12, B / .018, (seed, "e"), 2) * .00055 * figure + _ln(nx, ny, L / .03, B / .003, (seed, "f")) * .00012
    R = np.sqrt(T * T + np.maximum(dep, .004)[None, :] ** 2).astype(np.float32) + dist.astype(np.float32); R = np.maximum(R, 0)
    m = int(R.max() / sp["ring"] * 2.5) + 40; w = sp["ring"] * np.exp(sp["rsd"] * (r.standard_normal(m) * .75 + np.convolve(r.standard_normal(m), np.ones(7) / 2.65, "same") * .65)); edge = np.concatenate([[0], np.cumsum(w)])
    k = np.interp(R, edge, np.arange(m + 1)).astype(np.float32); i = np.minimum(k.astype(np.int32), m - 1); f = k - i; tone_ring = r.standard_normal(m + 1).astype(np.float32); grp = np.convolve(r.standard_normal(m + 1), np.hanning(9) / 2.0, "same").astype(np.float32)
    early = np.exp(-((f - .10) / .13) ** 2) + np.exp(-((f - 1.10) / .13) ** 2); late = f ** 2.2; line = smooth(.72, .97, f) * (1 - smooth(.985, 1.0, f))
    soft = np.clip(sp["ring"] / 8 / px, 0, 1)                                        # rings below a few pixels fade instead of aliasing
    wide = _oct(nx, ny, max(1, L / .9), B / .035, (seed, "g"), 3); st1 = _ln(nx, ny, L / .10, B / .0016, (seed, "h")); st2 = _ln(nx, ny, L / .035, B / (px * 1.6), (seed, "i")); st3 = _ln(nx, ny, L / .25, B / .006, (seed, "j"))
    pn = _ln(nx, ny, L / sp["porelen"], B / (px * 1.25), (seed, "p")) + .35 * _ln(nx, ny, L / (sp["porelen"] * 3), B / (px * 2.2), (seed, "q")); dens = np.clip(sp["early"] / .15 * early * sp["poredens"] + (1 - sp["early"] / .15) * sp["poredens"] + .08, 0, 1.2); pore = smooth(1.55 - 1.15 * dens, 2.5 - 1.15 * dens, pn)
    fl = 0
    if sp["fleck"]: fl = smooth(1.9, 2.7, _ln(nx, ny, L / .022, B / .0022, (seed, "k"))) * (1.0 if cut != "crown" else .5)
    tone = (-sp["late"] * late - sp["early"] * early * .6 * (.6 + .4 * np.clip(st1, -1.5, 2)) - sp["lateline"] * line * soft + sp["band"] * grp[i] + .03 * tone_ring[i] + sp["drift"] * .55 * wide + sp["fibre"] * (.55 * st1 + .45 * st2 + .35 * st3) - sp["pore"] * min(1.0, .0006 / px) * pore - sp["fleck"] * fl)
    tone = tone - tone.mean(); q = 1.5 * tone.std(); tone = np.where(tone > q, q + (tone - q) * .25, tone)          # no sapwood-bright outliers
    return tone.astype(np.float32), pore.astype(np.float32), (.35 * wide + .5 * grp[i]).astype(np.float32), f


def _shade(tone, red, base, sat=1.0):
    """darker = more saturated and redder, like heartwood"""
    b = hexlin(base) if isinstance(base, str) else base; k = np.array([.86, 1.0, 1.22], np.float32); k = 1 + (k - 1) * sat; return b * np.exp((tone - tone.mean())[..., None] * k + red[..., None] * np.array([.012, 0, -.022], np.float32) * sat)


def _veneer(seed, tile, sp, base, leaves, cuts, figure=1.0, seam=.05, leaf_tone=.025, sat=1.0):
    """leaves of veneer laid side by side across v, random matched"""
    r = rng("ven", seed); px = tile / W; w = r.uniform(.8, 1.25, leaves); e = np.round(np.concatenate([[0], np.cumsum(w / w.sum())]) * W).astype(int); T, P, C = [], [], []
    for j in range(leaves):
        ny = e[j + 1] - e[j]; t, p, c, _ = _cut(W, ny, px, (seed, j), sp, cuts[j % len(cuts)], figure); t = t - t.mean() + r.normal(0, leaf_tone)
        q = min(int(.03 / px), ny - 1); h = np.hanning(2 * q + 3)[1:-1]; h /= h.sum(); m = t.mean(1); t = t - (.6 * np.convolve(np.pad(m, q, mode="reflect"), h, "valid"))[:, None].astype(np.float32)            # broad light / dark bands would show the repeat
        y = np.minimum(np.arange(ny), np.arange(ny)[::-1]); t = t - (seam * np.exp(-(y / 1.1) ** 2))[:, None].astype(np.float32); T.append(t); P.append(p); C.append(c + r.normal(0, .35))
    t, p, c = (np.concatenate(q) for q in (T, P, C)); return _shade(t, c, base, sat), p, t


def wood_oak(tile=1.2):
    """calm rift / crown cut European oak veneer, matt lacquer - desks, tables, fronts"""
    a, p, t = _veneer("oak0", tile, OAK, "#c39c6e", 6, ["rift", "rift", "crown", "rift", "quarter", "crown"], .8); px = tile / W
    pack("wood_oak", a, np.clip(.50 + .16 * p + _sheen("wo"), .35, .8), -5e-5 * p + 1.2e-5 * t / .1, tile=tile, turn=True, mono=True, flat=True)

def wood_walnut(tile=1.2):
    a, p, t = _veneer("walnut2", tile, WAL, "#7b5940", 5, ["crown", "rift", "crown", "rift", "crown"], 1.1, leaf_tone=.035); px = tile / W
    pack("wood_walnut", a, np.clip(.47 + .16 * p + _sheen("ww"), .33, .8), -5e-5 * p + 1.0e-5 * t / .15, tile=tile, turn=True, mono=True, flat=True)

ASH = dict(ring=.0034, rsd=.38, late=.12, early=.125, drift=.035, band=.06, pore=.17, porelen=.014, poredens=.8, fleck=.0, lateline=.12, fibre=.058)
def wood_ash(tile=1.2):
    """pale, white oiled ash: strong but soft ring figure, almost no yellow"""
    a, p, t = _veneer("ash1", tile, ASH, "#d8c8b0", 5, ["crown", "rift", "crown", "rift", "rift"], 1.0, leaf_tone=.02, sat=.8); px = tile / W
    pack("wood_ash", a, np.clip(.52 + .15 * p + _sheen("was", .012), .35, .8), -5e-5 * p + 1.2e-5 * t / .1, tile=tile, turn=True, mono=True, flat=True)

def door_wood(tile=1.5):
    """crown cut oak veneer for flush doors, slightly toasted"""
    a, p, t = _veneer("door0", tile, OAK, "#a97f56", 5, ["crown", "crown", "rift", "crown", "rift"], 1.0, leaf_tone=.03); px = tile / W
    pack("door_wood", a, np.clip(.47 + .15 * p + .02 * noise("wd", 2, 30, 1.2), .33, .8), -4e-5 * p + 1.2e-5 * t / .1, tile=tile, turn=True, mono=True, flat=True)

SLAT = dict(WAL, ring=.0034, band=.13, drift=.07, lateline=.20)
def wood_slats(tile=1.2):
    """walnut brown solid slat wood: narrow quarter / rift strips, so neighbouring slats differ. For modelled slats"""
    a, p, t = _veneer("slats", tile, SLAT, "#8d694b", 26, ["rift", "quarter", "quarter", "rift", "quarter"], .8, seam=0, leaf_tone=.06); px = tile / W
    pack("wood_slats", a, np.clip(.56 + .14 * p + .02 * noise("wsl", 2, 30, 1.2), .4, .85), -5e-5 * p + 1.2e-5 * t / .1, tile=tile, turn=True, mono=True, flat=True)

def wood_slats_panel(tile=1.2, n=28, gap=.0112, depth=.018):
    """the same wood as an acoustic slat panel for flat walls: 28 slats per tile, pitch 42.9 mm, 31.7 mm slat, 18 mm deep, black felt behind"""
    px = tile / W; r = rng("slatp"); e = np.round(np.arange(n + 1) * W / n).astype(int); T, P, C, Z = [], [], [], []; pitch = tile / n
    for j in range(n): t, p, c, _ = _cut(W, e[j + 1] - e[j], px, ("sp", j), SLAT, ["rift", "quarter", "quarter", "crown"][j % 4], .8); T.append(t - t.mean() + r.normal(0, .10)); P.append(p); C.append(c + r.normal(0, .5))
    t, p, c = (np.concatenate(q) for q in (T, P, C)); a = _shade(t, c, "#8d694b"); y = np.mod((grid()[1] + .5) * px, pitch) - pitch / 2; d = (pitch - gap) / 2 - np.abs(y); face = smooth(-px * .5, px * .5, d); rnd = np.sqrt(np.clip(1 - (1 - np.clip(d / .0022, 0, 1)) ** 2, 0, 1)) * .0022 - .0022
    felt = hexlin("#231c17") * np.exp(.12 * noise("spf", 100, None, .2))[..., None]; occ = mix(.16 + .10 * np.clip(-d / (gap / 2), 0, 1), 1 - .25 * p - .22 * np.exp(-np.maximum(d, 0) / .003), face); alb = mix(felt, a * (1 - .25 * np.exp(-np.maximum(d, 0) / .0015))[..., None], face[..., None])
    H = np.where(d > 0, rnd, -.0022) - 5e-5 * p * face; pack("wood_slats_panel", alb, mix(.60, np.clip(.56 + .14 * p, .4, .85), face), H, tile=tile, occ=occ, height=face * (1 + rnd / depth), relief=depth, turn=True, mono=True)


def _planks(name, tile, sp, base, rows, two, tone_sd, rough, sat=1.0, figure=1.0, cuts=("crown", "rift", "crown", "rift", "quarter")):
    """floor boards: each row has one or two boards per tile, random stagger, every board its own cut; bevelled long and short edges"""
    r = rng("planks", name); px = tile / W; e = np.round(np.arange(rows + 1) * W / rows).astype(int); A = np.zeros((W, W, 3), np.float32); PO, D = np.zeros((W, W), np.float32), np.zeros((W, W), np.float32); last = None; prev = 0.
    for j in range(rows):
        ny = e[j + 1] - e[j]; two_ = two[j % len(two)]
        while True:
            x0 = r.random(); 
            if last is None or .22 < abs(x0 - last) < .78: break
        last = x0; cutx = [0, W] if not two_ else [0, int(W * r.uniform(.40, .62)), W]
        for a, b in zip(cutx[:-1], cutx[1:]):
            nx = b - a; t, p, c, _ = _cut(nx, ny, px, (name, j, a), sp, cuts[r.integers(len(cuts))], figure)
            while True:
                q = r.normal(0, tone_sd)
                if abs(q - prev) > tone_sd * .45: break
            prev = q; col = _shade(t, c, base, sat) * np.exp(q * np.array([.8, 1, 1.25], np.float32) + r.normal(0, 1) * np.array([.012, 0, -.02], np.float32)); y = (np.minimum(np.arange(ny), np.arange(ny)[::-1]) + .5) * px; xx = (np.minimum(np.arange(nx), np.arange(nx)[::-1]) + .5) * px
            d = np.minimum(y[:, None], xx[None, :]); ii = np.ix_(np.arange(e[j], e[j + 1]), (np.arange(a, b) + int(x0 * W)) % W); A[ii] = col; PO[ii] = p; D[ii] = d
    gap = 1 - smooth(.0003, .0016, D); bev = np.clip(D / .0028, 0, 1); A = A * (1 - .72 * gap)[..., None] * (1 - .10 * (1 - bev))[..., None]; H = -.0007 * (1 - bev) - 4e-5 * PO + 1.0e-5 * noise((name, "w"), 3, 30, 1.0, (4, 1))
    pack(name, A, np.clip(rough + .13 * PO + .02 * noise((name, "r"), 2, 40, 1.2) + .3 * gap, .3, .9), H, tile=tile, turn=True, mono=True, flat=True)

def wood_oak_floor(tile=2.0): _planks("wood_oak_floor", tile, OAK, "#b9946b", 10, (0, 1, 0, 0, 1), .055, .47)
def wood_walnut_floor(tile=2.0): _planks("wood_walnut_floor", tile, WAL, "#6e503b", 12, (0, 0, 1), .10, .46)
