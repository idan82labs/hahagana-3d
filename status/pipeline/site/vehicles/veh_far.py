"""Fourth level of detail: at most 60 triangles per vehicle for traffic beyond about 150 m. All of them stand in one file, one node per id."""
from veh_kit import *
import veh_cars, veh_heavy

W = "veh_glass_far"


def quad(k, m, a, b, c, d): k.tris(m, [a, b, c, d], [(0, 1, 2, 3)], 1)
def prism(k, m, prof, w):
    """side profile [(y, z)] (counter-clockwise seen from the right side, starting and ending at the bottom) of half width w, open below"""
    p = np.array(prof, float); n = len(p); R = np.c_[np.full(n, w), p]; L = R * (-1, 1, 1); k.tris(m, np.r_[R, L], [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + i + 1, i + 1) for i in range(n - 1)], 1)
def box5(k, m, x, y0, y1, z0, z1): prism(k, m, [(y0, z0), (y1, z0), (y1, z1), (y0, z1)][1:] + [(y0, z0)], x)
def wheels(k, w, axles, R, zt):
    for y in axles: box5(k, "veh_tyre", w, y - R * .92, y + R * .92, 0, zt)
def lamps(k, x, yf, zf, yr, zr, w=.22, h=.10):
    for s in (-1, 1):
        a, b = sorted((s * x, s * (x - w))); quad(k, "headlight", (b, yf, zf), (a, yf, zf), (a, yf, zf + h), (b, yf, zf + h)); quad(k, "taillight", (a, yr, zr), (b, yr, zr), (b, yr, zr + h), (a, yr, zr + h))


def car(k, sp, H, boxy=False):
    c = veh_cars.Car(sp); w = float(c.plan(0)) - .02; zb = float(c.zb(0)) + .02; ys = np.linspace(-4, 4, 1601); nose = float(c.nose(sp["lamps"]["head"]["at"][0][2] if sp["lamps"]["head"]["at"][0][0] == "f" else .7)); tail = float(min(c.tail(np.linspace(.3, 1, 40)))); t = lambda y: float(c.top(y)); yw = sp["scuttle_y"]; paint = sp.get("paint", "car_paint"); hd = nose - .30
    prism(k, paint, [(nose, zb), (nose, t(nose - .06)), (hd, t(hd)), (yw, t(yw) + .01), (tail, t(tail + .1)), (tail, zb)], w); ya, yb = sp["wind_y"] - .05, sp.get("roof_y", None)
    if yb is None: yb = float(c.gate(H - .06)); y3 = float(c.gate(t(tail + .2)))
    else: y3 = sp["deck_y"]
    x0, x1 = float(c.gh(t(0))) - .01, float(c.gh(H - .03)) - .02; z0 = t(0) - .02; A = [(x0, yw - .03), (x0, y3)]; B = [(x1, ya), (x1, yb + .02)]; zf, zr = float(c.roof(ya)), float(c.roof(yb + .02)); P = lambda p, z, s=1: (s * p[0], p[1], z)
    for s in (1, -1): q = [P(A[1], z0, s), P(A[0], z0, s), P(B[0], zf, s), P(B[1], zr, s)]; quad(k, paint if boxy else W, *(q if s > 0 else q[::-1]))
    quad(k, W, P(A[0], z0), P(A[0], z0, -1), P(B[0], zf, -1), P(B[0], zf)); quad(k, paint if boxy else W, P(A[1], z0, -1), P(A[1], z0), P(B[1], zr), P(B[1], zr, -1)); quad(k, paint, P(B[1], zr, -1), P(B[1], zr), P(B[0], zf), P(B[0], zf, -1))
    if boxy:
        d = np.array(sp["dlo"]); a, b, e, f = d[:, 0].min() if boxy == 1 else -abs(y3) + .4, d[:, 0].max() - .35, d[:, 1].min() + .02, d[:, 1].max(); g = lambda z: float(c.gh(z)) + .012
        for s in (1, -1): q = [(s * g(e), a, e), (s * g(e), b + .30, e), (s * g(f), b, f), (s * g(f), a, f)]; quad(k, W, *(q if s > 0 else q[::-1]))
    wheels(k, w - .02, c.ax, c.R, zb + .02) if sp.get("wheels", True) else wheels(k, w - .02, (c.yf, c.yr), c.R, zb + .02); at = lambda n: [p for p in sp["lamps"][n]["at"]]; z = lambda n: min(p[2] for p in at(n)); lamps(k, w - .06, nose + .01, z("head"), tail - .01, z("tail") if "tail" in sp["lamps"] else .8)
    return w, zb, nose, tail, t


def bus(k):
    H, yj = veh_heavy, veh_heavy.YJ
    for a, b in ((H.FY - .02, yj + .02), (yj - .02, H.RY1 + .03)):
        box5(k, "bus_grey", 1.265, b, a, .28, 3.06)
        for s in (1, -1): f = lambda m, z0, z1, x=1.275: quad(k, m, *([(s * x, b + .1, z0), (s * x, a - .1, z0), (s * x, a - .1, z1), (s * x, b + .1, z1)][::s])); f(W, .99, 2.48); f("bus_red", .28, .985)
    quad(k, W, (1.15, H.FY, .95), (-1.15, H.FY, .95), (-1.15, H.FY, 2.4), (1.15, H.FY, 2.4)); quad(k, W, (-.9, H.RY1 + .02, 1.45), (.9, H.RY1 + .02, 1.45), (.9, H.RY1 + .02, 2.3), (-.9, H.RY1 + .02, 2.3)); lamps(k, 1.12, H.FY + .005, .62, H.RY1 + .015, 1.2, .2, .2)
    for y in (H.Y1, H.Y2, H.Y3):
        for s in (1, -1): quad(k, "veh_tyre", *[(s * 1.285, y - .45, .01), (s * 1.285, y + .45, .01), (s * 1.285, y + .45, .93), (s * 1.285, y - .45, .93)][::s])


def lorry(k, w, H, yf, y0, zb, R, axles, y1, load, m, zl0, zl1, w2=None):
    box5(k, "car_paint", w - .02, y0, yf - .02, zb, H - .03); z = lambda f: lerp(zb, H, f); quad(k, W, (w - .12, yf, z(.5)), (-w + .12, yf, z(.5)), (-w + .14, yf - .02, z(.86)), (w - .14, yf - .02, z(.86)))
    for s in (1, -1): quad(k, W, *[(s * (w - .01), y0 + .35, z(.52)), (s * (w - .01), yf - .5, z(.52)), (s * (w - .01), yf - .7, z(.84)), (s * (w - .01), y0 + .35, z(.84))][::s])
    a, b = load; box5(k, m, w2 or w, b, a, zl0, zl1); box5(k, "veh_chassis", w * .8, y1, y0, .55, zl0) if zl0 - .55 > .1 else None; lamps(k, w - .1, yf + .01, zb + .12, y1 - .01, .72, .22, .12)
    for y in axles:
        for s in (1, -1): quad(k, "veh_tyre", *[(s * (w + .005), y - R * .9, .01), (s * (w + .005), y + R * .9, .01), (s * (w + .005), y + R * .9, R * 1.85), (s * (w + .005), y - R * .9, R * 1.85)][::s])


def two(k, vid):
    if vid == "scooter": box5(k, "car_paint", .15, -.92, -.13, .36, .74); box5(k, "car_paint", .19, .40, .56, .30, 1.02); box5(k, "veh_gloss_black", .21, -1.11, -.70, .87, 1.21); quad(k, "headlight", (.06, .57, .92), (-.06, .57, .92), (-.06, .57, 1.04), (.06, .57, 1.04)); quad(k, "taillight", (-.07, -.93, .72), (.07, -.93, .72), (.07, -.93, .78), (-.07, -.93, .78)); [quad(k, "veh_tyre", *[(s * .05, y - .23, .03), (s * .05, y + .23, .03), (s * .05, y + .23, .49), (s * .05, y - .23, .49)][::s]) for y in (.66, -.64) for s in (1, -1)]; quad(k, "car_trim", (-.16, -.13, .35), (.16, -.13, .35), (.16, .42, .35), (-.16, .42, .35)); quad(k, "car_trim", (.33, .40, 1.03), (-.33, .40, 1.03), (-.33, .36, 1.07), (.33, .36, 1.07)); return
    if vid == "kick_scooter": box5(k, "veh_chassis", .08, -.46, .40, .06, .17); prism(k, "veh_chassis", [(.44, .1), (.32, 1.14), (.27, 1.14), (.39, .1)], .022); box5(k, "veh_chassis", .23, .27, .30, 1.10, 1.14); return
    for y in (.53, -.53):
        a = np.arange(6) * tau / 6
        for s in (1, -1): V = np.r_[np.c_[np.full(6, s * .012), y + .345 * np.cos(a), .345 + .345 * np.sin(a)], np.c_[np.full(6, s * .012), y + .27 * np.cos(a), .345 + .27 * np.sin(a)]]; k.tris("veh_tyre", V, [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i)[::s] for i in range(6)], 1)
    for s in (1, -1): k.tris("car_paint", [(s * .012, -.12, .27), (s * .012, .36, .62), (s * .012, .36, .66), (s * .012, -.12, .33)], [(0, 1, 2, 3)[::s]], 1); k.tris("veh_chassis", [(s * .012, -.28, .80), (s * .012, -.10, .30), (s * .012, -.07, .30), (s * .012, -.25, .92)], [(0, 1, 2, 3)[::s]], 1)


def far(k, vid):
    S = veh_cars.SPECS
    with k.ao(.92):
        if vid in S: car(k, S[vid], float(max(S[vid]["roof"], key=lambda p: p[1])[1]), {"van": 1, "minibus": 2}.get(vid, False))
        elif vid == "pickup": car(k, {**veh_cars.PICK_CAB, "nose": veh_cars.PICK_CAB["nose"], "tail": [(.1, -2.88), (2, -2.88)], "top": [(-2.9, 1.16), *[p for p in veh_cars.PICK_CAB["top"] if p[0] > 0]]}, 1.80)
        elif vid == "metronit": bus(k)
        elif vid == "truck_box": lorry(k, 1.10, 2.42, 3.05, 1.30, .52, .39, (1.90, -1.92), -4.10, (1.20, -4.12), "veh_box_white", 1.02, 3.22, 1.14)
        elif vid == "truck_tipper": lorry(k, 1.25, 3.02, 4.05, 2.0, .72, .52, (2.63, -1.55, -2.92), -4.35, (1.78, -4.60), "veh_tipper_grey", 1.22, 2.62)
        elif vid == "truck_crane": lorry(k, 1.25, 2.92, 4.15, 2.1, .72, .50, (2.73, -2.05), -4.35, (.95, -4.45), "alu_silver", 1.14, 1.62); 
        else: two(k, vid)
    return k
