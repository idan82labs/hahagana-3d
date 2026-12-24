#!/usr/bin/env python3
"""options_groups - furniture that belongs together, with the floor it needs (frame of a group: front = +y, back to the wall = -y).

Clearances behind these numbers: 0.75 m free behind the back of a chair pulled up to a desk or table (its back is 0.355 m from the edge), 0.90 m to
pass, 1.10 m in front of kitchens and counters, 0.90 m in front of cabinets.  Seats that stand with their back to a wall need no space behind them."""
import math

import numpy as np

from options_lib import BODY, CAT, CLEAR, Group

CH, BACK = .06, .355                              # a pulled-up chair: its centre / its back outside the edge of the table
FREE = BACK + .75                                 # edge of the table -> next wall


# ------------------------------------------------------------------ work places
def screen(g, rng, x, y, r=0, top=.74, lamp=True, rear=.40, kind=None, L=1.6):
    """what stands on a desk of length L; (x, y) = middle of the desk, r = way the user looks"""
    c, s = math.cos(math.radians(r)), math.sin(math.radians(r))
    P = lambda a, b: (x + a * c - b * s, y + a * s + b * c)
    k = kind or rng.choice(["one", "one_b", "dual", "laptop"], p=[.42, .22, .2, .16])
    if k == "dual":
        g.it("pc_dual", *P(0, rear - .30), r, z=top, solid=False)
        if rng.random() < .6:
            g.it("books_stack", *P(.17 - L / 2, -.10), r + rng.uniform(-20, 20), z=top, solid=False)
    else:
        q = P(0, rear - .35)
        g.it({"one": "pc_monitor", "one_b": "pc_monitor_b", "laptop": "laptop"}[k], *(q if k != "laptop" else P(0, -.08)), r + (rng.uniform(-6, 6) if k == "laptop" else 0), z=top, solid=False)
        if rng.random() < .72:
            g.it(rng.choice(["desk_clutter_a", "desk_clutter_b"]), *(q if k != "laptop" else P(0, -.02)), r, z=top, solid=False)
    if lamp and rng.random() < .3 and (k != "dual" or L > 1.55):
        g.it("desk_lamp", *P(L / 2 - .13, rear - .29), r, z=top, solid=False)
    return g


def bench(n, rng, L=1.6, d=.8, both=True, a=None, b=None, divider=True, free=FREE, head=None):
    """row of n desks along x, seam at y = 0; a / b: which places exist on the side y < 0 / y > 0; head: 'low' | 'plant' at the end +x"""
    g = Group("bench", hull=True)
    a, b = [True] * n if a is None else a, ([True] * n if b is None else b) if both else [False] * n
    X = lambda i: (i - (n - 1) / 2) * L
    for side, on in ((-1, a), (1, b)):
        r = 0 if side < 0 else 180
        for i in range(n):
            if not on[i]:
                continue
            g.it("desk_bench", X(i), side * d / 2, r, L, d)
            g.it("chair_task", X(i) + rng.uniform(-.12, .12), side * (d + CH + rng.uniform(0, .05)), r + rng.uniform(-14, 14))
            screen(g, rng, X(i), side * d / 2, r, rear=d / 2 - (.05 if divider else 0), L=L)
            g.reach((X(i), side * (d + free - .30)))
        on = [i for i in range(n) if on[i]]
        if on:
            x0, x1 = X(on[0]) - L / 2, X(on[-1]) + L / 2
            g.body((x0 + x1) / 2, side * (d + BACK) / 2, x1 - x0, d + BACK, z1=1.02)
            g.clear((x0 + x1) / 2, side * (d + free) / 2, x1 - x0, d + free)
    if divider:
        for i in range(n):
            if a[i] and b[i]:
                g.it("desk_divider", X(i), 0, 0, L - .01, z=.74)
    if head and a[-1] and b[-1]:
        x = X(n - 1) + L / 2
        if head == "low":
            g.it("cabinet_low", x + .24, 0, -90, 1.6)
            g.it("plant_pothos", x + .24, rng.uniform(-.5, .5), z=.75, solid=False)
            g.body(x + .24, 0, .48, 1.6, z1=.75)
        else:
            g.it("plant_trough", x + .30, 0, 90, 1.5)
            g.body(x + .30, 0, .58, 1.5, z1=1.05)
    g.meta.update(desks=sum(a) + sum(b), n=n, L=L)
    return g


def bench_hull(n, L, d=.8):
    """only the floor that bench(n) needs, for the search"""
    g = Group("bench", hull=True)
    for s in (-1, 1):
        g.body(0, s * (d + BACK) / 2, n * L, d + BACK, z1=1.02).clear(0, s * (d + FREE) / 2, n * L, d + FREE)
    return g


def sitstand(rng, pair=True):
    """one or two height adjustable desks back to back with a felt screen between them"""
    g = Group("sitstand")
    for r, y in ((0, -.41), (180, .41)) if pair else ((0, 0),):
        s = 1 if r == 0 else -1
        g.it("desk_sitstand", 0, y, r)
        g.it("chair_task", rng.uniform(-.1, .1), y - s * (.40 + CH), r + rng.uniform(-14, 14))
        screen(g, rng, 0, y, r)
        g.clear(0, y - s * (.4 + FREE / 2), 1.6, FREE).reach((0, y - s * (.4 + FREE - .3)))
    if pair:
        g.it("desk_divider", 0, 0, 0, 1.59, z=.74)
    g.meta["desks"] = 2 if pair else 1
    return g


def executive(rng, w=1.6, d=.8, visitors=2, ret=0, seat=None):
    """desk of a private office: the user sits at -y, visitors at +y; ret = -1 / 1: side return at the user's left / right"""
    g = Group("exec")
    cx = -.14 if ret > 0 else 0.
    g.it("desk_exec", 0, 0, 0, w, d)
    g.it("chair_task", cx, -d / 2 - CH, rng.uniform(-12, 12))
    k = rng.choice(["one", "dual", "laptop"], p=[.45, .25, .3])
    if k == "dual":
        g.it("pc_dual", -.05, d / 2 - .25, 0, z=.75, solid=False)
    else:
        g.it("pc_monitor" if k == "one" else "laptop", 0, d / 2 - .30 if k == "one" else -.06, 0 if k == "one" else rng.uniform(-8, 8), z=.75, solid=False)
        g.it(rng.choice(["desk_clutter_a", "desk_clutter_b"]), 0, d / 2 - .30 if k == "one" else 0, 0, z=.75, solid=False)
    if k != "dual" or w > 1.75:
        g.it("desk_lamp", rng.choice([-1, 1]) * (w / 2 - .13), d / 2 - .26, 0, z=.75, solid=False)
    g.clear(0 if not ret else -ret * .22, -d / 2 - FREE / 2, w - (.45 if ret else 0), FREE)
    if ret:
        L = 1.0
        g.it("desk_return", ret * (w / 2 - .215), -d / 2 - L / 2, 90 if ret > 0 else -90, L, .43)
        g.it(rng.choice(["books_stack", "vase_branch", "plant_pothos"]), ret * (w / 2 - .22), -d / 2 - L + rng.uniform(.2, .4), rng.uniform(0, 360), z=.74, solid=False)
    for i in range(visitors):
        x = 0 if visitors == 1 else (-.38, .38)[i]
        g.it(seat or "chair_visitor", x, d / 2 + .37, 180 + (rng.uniform(4, 12) * (-1 if x > 0 else 1) if visitors > 1 else rng.uniform(-10, 10)))
    g.reach((cx, -d / 2 - .72))
    if visitors:
        g.reach_any((-.38, d / 2 + .95), (.38, d / 2 + .95), (-w / 2 - .35, d / 2 + .3), (w / 2 + .35, d / 2 + .3))
    g.meta.update(desks=1)
    return g


# ------------------------------------------------------------------ tables
def _table_id(w):
    return "table_meeting_s" if w <= 2.3 else "table_meeting" if w <= 3.3 else "table_meeting_l"


def table(rng, w, d, n, ends=0, chair="chair_meeting", free=FREE, dress=True, tag="table"):
    """meeting table w x d with n chairs on each long side and `ends` chairs at the ends (1 = only at -x)"""
    g = Group(tag, hull=True)
    g.it(_table_id(w), 0, 0, 0, w, d)
    p = min(.74, (w - .12) / n)
    legs = [w / 2 - .42, .42 - w / 2] + [0.] * (w > 3.3)            # frames under the top: a chair in front of one stands a hand further out
    for s in (-1, 1):
        for i in range(n):
            x = (i - (n - 1) / 2) * p
            g.it(chair, x, s * (d / 2 + CH + (.075 if min(abs(x - q) for q in legs) < .30 else .015)), (0 if s < 0 else 180) + rng.uniform(-4, 4))
    e = [(-1, 270), (1, 90)][:ends]
    for s, r in e:
        g.it(chair, s * (w / 2 + CH + .03), 0, r + rng.uniform(-5, 5))
    x0, x1 = -w / 2 - (BACK if ends else 0), w / 2 + (BACK if ends > 1 else 0)
    g.body((x0 + x1) / 2, 0, x1 - x0, .7 if ends else d, z1=.91).body(0, 0, max(w - .02, n * p), d + 2 * BACK + .12, z1=.91)
    g.clear(0, 0, w, d + 2 * free)
    c0, c1 = -w / 2 - (free if ends else .45), w / 2 + (free if ends > 1 else .45)
    g.clear((c0 + c1) / 2, 0, c1 - c0, 1.0)
    g.reach_any((0, d / 2 + free - .3), (-w / 2 - .6, 0), (w / 2 + .6, 0)).reach_any((0, -d / 2 - free + .3), (-w / 2 - .6, 0), (w / 2 + .6, 0))
    if dress:
        for i in range(n * 2):
            if rng.random() < .3:
                s = -1 if i < n else 1
                g.it("laptop", ((i % n) - (n - 1) / 2) * p, s * (d / 2 - .24), 0 if s < 0 else 180, z=.746, solid=False)
        g.it("vase_branch" if rng.random() < .6 else "books_stack", w * .28 * rng.choice([-1, 1]) if w > 2.5 else 0, 0, rng.uniform(0, 360), z=.746, solid=False)
    g.meta.update(seats=2 * n + ends)
    return g


def round_table(rng, D=1.2, n=4, chair="chair_meeting", free=None, turn=None):
    g = Group("round", hull=True)
    g.it("table_round_120" if D < 1.35 else "table_round_150", 0, 0)
    t = rng.uniform(0, 360 / n) if turn is None else turn
    for i in range(n):
        a = math.radians(t + i * 360 / n)
        R = D / 2 + CH + .04
        g.it(chair, R * math.cos(a), R * math.sin(a), math.degrees(a) + 90 + rng.uniform(-6, 6))
    q = D + 2 * BACK
    g.body(0, 0, q * .74, q * .74, z1=.91).body(0, 0, q, q * .42, z1=.91).body(0, 0, q * .42, q, z1=.91)
    F = D + 2 * (free if free is not None else FREE - .06)
    g.clear(0, 0, F * .74, F * .74).clear(0, 0, F, F * .42).clear(0, 0, F * .42, F)
    g.reach_any(*[(math.cos(a) * (F / 2 - .3), math.sin(a) * (F / 2 - .3)) for a in np.arange(8) * math.pi / 4])
    g.it(rng.choice(["vase_branch", "books_stack"]), 0, 0, rng.uniform(0, 360), z=.744, solid=False)
    g.meta.update(seats=n)
    return g


def high_table(rng, w=2.4, n=3, both=True, laptops=True, tag="high"):
    """standing-height table with stools; both=False: one long side against a wall (back = -y)"""
    g = Group(tag, hull=True)
    g.it("table_high", 0, 0, 0, w)
    q = rng.uniform(-.2, .2) * w
    for s in (-1, 1) if both else (1,):
        for i in range(n):
            x = (i - (n - 1) / 2) * min(.75, (w - .1) / n)
            g.it("bar_stool", x + rng.uniform(-.04, .04), s * (.40 + .16 + rng.uniform(0, .06)), rng.uniform(0, 360))
            if laptops and abs(x - q) > .34 and rng.random() < .4:
                g.it("laptop", x, s * .2, 0 if s < 0 else 180, z=1.054, solid=False)
    y0 = -.40 - (.42 if both else 0)
    g.body(0, (y0 + .82) / 2, w, .82 - y0, z1=1.05)
    g.clear(0, .4 + .55, w, 1.1)
    if both:
        g.clear(0, -.4 - .55, w, 1.1).reach((0, -1.25))
    g.reach((0, 1.25))
    g.it("vase_branch" if rng.random() < .5 else "plant_pothos", q, 0, z=1.054, solid=False)
    g.meta.update(seats=n * (2 if both else 1))
    return g


def cafe(rng, kind="sq", n=2):
    """bistro table: sq 2-4 chairs, wood 4 chairs, round 4"""
    g = Group("cafe", hull=True)
    if kind == "wood":
        g.it("cafe_table_wood", 0, 0)
        for x in (-.35, .35):
            for s in (-1, 1):
                g.it("cafe_chair", x, s * (.375 + .13), (0 if s < 0 else 180) + rng.uniform(-9, 9))
        g.body(0, 0, 1.4, .75 + 2 * .40, z1=.82).clear(0, 0, 1.4, .75 + 2 * 1.0)
        g.reach_any((0, 1.3), (0, -1.3), (1.2, 0), (-1.2, 0))
        g.it("vase_branch", .1, 0, z=.74, solid=False)
    else:
        g.it("cafe_table_sq", 0, 0)
        for i in range(n):
            a = [0, 180, 90, 270][i]
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            g.it("cafe_chair", c * (.35 + .16), s * (.35 + .16), a + 90 + rng.uniform(-7, 7))
        g.body(0, 0, 1.55, .72, z1=.82)
        if n > 2:
            g.body(0, 0, .72, 1.55, z1=.82)
        g.clear(0, 0, 2.5, .8)
        g.reach_any((1.1, 0), (-1.1, 0), (0, 1.0), (0, -1.0))
        g.it(rng.choice(["vase_branch", "books_stack"]), .05, .02, rng.uniform(0, 360), z=.74, solid=False)
    g.meta.update(seats=4 if kind == "wood" else n)
    return g


# ------------------------------------------------------------------ soft seating (back to the wall at y = 0)
def lounge(rng, kind="sofa3", rug=True):
    g = Group("lounge")
    if kind == "sofa3":                           # three-seater, table, two armchairs opposite
        g.it("sofa_3", 0, .46)
        g.it("coffee_table_organic", 0, 1.72, rng.uniform(-6, 6))
        for x in (-.55, .55):
            g.it("armchair_lounge", x, 2.86, 180 + rng.uniform(-10, 10) - 8 * np.sign(x))
        g.it("side_table_round", 1.50, .36).it("desk_lamp" if rng.random() < .3 else "vase_branch", 1.50, .36, z=.45, solid=False)
        if rug:
            g.it("rug_rect", 0, 1.75, 0, 3.0, 2.3)
        g.it("books_stack", .1, 1.72, rng.uniform(0, 360), z=.38, solid=False)
        w, d, seats = 2.4, 3.2, 5
        g.clear(0, 1.15, 2.2, .3).reach_any((-1.45, 1.6), (1.45, 1.6))
    elif kind == "sofa2":                         # two-seater, small table, armchair across the corner
        g.it("sofa_2", 0, .45)
        g.it("coffee_table_organic", .05, 1.62, rng.uniform(-6, 6))
        g.it("armchair_lounge", 1.32, 1.62, 90 + rng.uniform(-6, 12))
        g.it("floor_lamp", 1.22, .32)
        if rug:
            g.it("rug_rect", .1, 1.50, 0, 2.4, 1.7)
        g.it(rng.choice(["books_stack", "vase_branch"]), .1, 1.62, rng.uniform(0, 360), z=.38, solid=False)
        g.clear(0, 1.08, 1.7, .35).reach_any((-1.0, 1.35), (0, 2.35))
        seats = 3
    elif kind == "corner":                        # corner sofa with a round rug
        g.it("sofa_corner", 0, 1.01)
        g.it("coffee_table_organic", .42, 1.55, rng.uniform(-10, 10))
        g.it("pouf", 1.30, 2.10, rng.uniform(0, 360))
        if rug:
            g.it("rug_round", .45, 1.75)
        g.it(rng.choice(["books_stack", "vase_branch"]), .40, 1.55, rng.uniform(0, 360), z=.38, solid=False)
        g.clear(.45, 1.08, 1.8, .2).reach_any((1.65, 1.5), (.4, 2.5))
        seats = 5
    elif kind == "pair":                          # two armchairs with a table between them
        g.it("armchair_lounge", -.72, .40, -8 + rng.uniform(-6, 2)).it("armchair_lounge", .72, .40, 8 + rng.uniform(-2, 6))
        g.it("side_table_round", 0, .36).it(rng.choice(["books_stack", "vase_branch"]), 0, .36, rng.uniform(0, 360), z=.45, solid=False)
        g.clear(0, 1.08, 2.0, .6).reach_any((-.7, 1.35), (.7, 1.35), (0, 1.35))
        seats = 2
    elif kind == "sofa":                          # a sofa and a side table: reception, focus corner
        g.it("sofa_2", 0, .45).it("side_table_round", 1.20, .36).it("vase_branch", 1.20, .36, z=.45, solid=False)
        g.clear(0, 1.2, 1.7, .6).reach_any((-.6, 1.5), (0, 1.5), (.6, 1.5))
        seats = 2
    elif kind == "face":                          # two sofas facing each other (stands free or with its back to a wall)
        g.it("sofa_3", 0, .46).it("sofa_2", 0, 3.00, 180)
        g.it("coffee_table_organic", 0, 1.72, rng.uniform(-6, 6)).it("books_stack", -.1, 1.72, rng.uniform(0, 360), z=.38, solid=False)
        g.it("floor_lamp", 1.45, .35)
        if rug:
            g.it("rug_rect", 0, 1.73, 0, 3.0, 2.3)
        g.clear(0, 1.15, 2.2, .3).reach_any((-1.5, 1.7), (1.5, 1.7))
        seats = 5
    else:
        raise KeyError(kind)
    g.meta.update(seats=seats)
    x0, y0, x1, y1 = g.ext(BODY)
    return g.zone("lounge", x0 - .1, 0, x1 + .1, y1 + .1)


def waiting(rng, n=1, kind="bench"):
    """seats in a row with their back to the wall"""
    g = Group("waiting")
    if kind == "bench":
        for i in range(n):
            g.it("waiting_bench", (i - (n - 1) / 2) * 1.93, .29)
        w = n * 1.93
        k = 3 * n
    else:                                          # armchairs with small tables
        k = n
        w = n * .74 + (n // 2) * .62
        x = -w / 2
        for i in range(n):
            g.it("armchair_lounge", x + .37, .40, rng.uniform(-4, 4))
            x += .74
            if i % 2 == 0 and i < n - 1:
                g.it("side_table_round", x + .31, .36).it(rng.choice(["books_stack", "vase_branch"]), x + .31, .36, rng.uniform(0, 360), z=.45, solid=False)
                x += .62
    d = .58 if kind == "bench" else .77
    g.clear(0, d + .4, w, .8).reach_any((-w / 4, d + .5), (w / 4, d + .5), (0, d + .5))
    g.meta.update(seats=k)
    return g.zone("lounge", -w / 2, 0, w / 2, d + .7)


def waiting_island(rng, n=1):
    """free-standing waiting area: benches back to back, a green divider at one end"""
    g = Group("waiting")
    w = n * 1.93
    for i in range(n):
        x = (i - (n - 1) / 2) * 1.93
        g.it("waiting_bench", x, -.31, 180).it("waiting_bench", x, .31, 0)
    g.it("plant_trough", w / 2 + .32, 0, 90)
    for s in (-1, 1):
        g.clear(0, s * (.60 + .45), w, .9).reach_any((-w / 4, s * 1.15), (w / 4, s * 1.15), (0, s * 1.15))
    g.meta.update(seats=6 * n)
    return g.zone("lounge", -w / 2, -1.2, w / 2 + .6, 1.2)


# ------------------------------------------------------------------ reception
def reception(rng, w=2.8, staff=1, back=True, wall="slats"):
    """counter in front of a feature wall: wall at y = 0, staff between, visitors at +y"""
    small = w <= 2.25
    g = Group("reception")
    y = 1.35 + .45
    g.it("reception_desk_s" if small else "reception_desk", 0, y, 0, w)
    X = [0.] if small else [-.45 if w < 2.7 else -.6] if staff == 1 else [-w / 2 + .62, -w / 2 + 1.36]
    for x in X:
        g.it("chair_task", x, y - .73, rng.uniform(-15, 15))
        g.it("pc_monitor", x - (.30 if small else 0), y - .20, 0, z=.742, solid=False)
    g.clear(0, y - .45 - .55, w, 1.1, z1=1.05)
    g.clear(0, y + .45 + .60, w, 1.2)
    if wall == "slats":
        n = 2 if w < 2.6 else 3
        for i in range(n):
            g.it("acoustic_slats", (i - (n - 1) / 2) * 1.2, .035)
    elif wall == "art":
        g.it("gallery_painting_c" if w > 2.6 else "wall_art_a", 0, .01 if w > 2.6 else .03)
    g.it(rng.choice(["vase_branch", "plant_pothos"]), -w / 2 + .30, y + .27, z=1.10, solid=False)
    g.reach((0, y + 1.0)).reach_any((-w / 2 + .3, y - 1.0), (w / 2 - .3, y - 1.0), (0, y - 1.0))
    g.meta.update(back=back)
    return g.zone("reception", -w / 2 - .2, 0, w / 2 + .2, y + 1.4)


# ------------------------------------------------------------------ kitchens and services (back to the wall at y = 0)
def kitchen(rng, w=2.4, fridge=True, v=0, wet=True, side=1, upper=True):
    """counter with sink, wall units, machine; wet=False: a dry coffee point without a sink"""
    g = Group("kitchen")
    x0 = -w / 2
    if wet:
        s = w < 1.7
        X = {0: .60, 1: 0., 2: -.60}[v] * w / 2.4 if not s else .28
        g.it("kitchen_counter_s" if s else ["kitchen_counter", "kitchen_counter_c", "kitchen_counter_r"][v], 0, .33, 0, w, sink=[X, .33], **({} if s else {"v": v}))
        if upper:
            g.it("kitchen_wall_units_s" if s else "kitchen_wall_units", 0, .18, 0, w)
            g.it("kitchen_splash", 0, .008, 0, w)
        free = [q for q in np.arange(x0 + .22, w / 2 - .2, .5) if abs(q - X) > .5]
        for q, id in zip(free if v != 2 else free[::-1], ["coffee_machine", "water_bar" if s else "microwave", "water_bar", "dish_rack"]):
            g.it(id, q, .30 if id != "dish_rack" else .33, 0, z=.90, solid=False)
        top = .90
    else:
        n = max(1, round(w / 1.4))
        for i in range(n):
            g.it("cabinet_low", x0 + (i + .5) * w / n, .235, 0, w / n)
        g.it("coffee_machine", x0 + .3, .25, z=.75, solid=False).it("water_bar", x0 + .75, .25, z=.75, solid=False)
        if w > 1.7:
            g.it("shelf_decor", w / 2 - .42, .22, z=.75, solid=False)
            g.it("wall_art_c", -side * .1, .025)
    if fridge:
        g.it("fridge", side * (w / 2 + .31), .335)
    a, b = x0 - (.61 if fridge and side < 0 else 0), w / 2 + (.61 if fridge and side > 0 else 0)
    d = .66 if wet else .49
    g.clear((a + b) / 2, d + .55, b - a, 1.1).reach((0, d + .55))
    g.meta.update(wet=wet, w=w)
    return g.zone("kitchen", a, 0, b, d + 1.1)


def storage(rng, n=2, kind="tall", w=1.0, top=True):
    """cabinets side by side against a wall"""
    g = Group("storage")
    id, d = {"tall": ("cabinet_tall", .474), "low": ("cabinet_low", .474), "shelf": ("shelf_wall", .413), "lockers": ("lockers", .467), "credenza": ("credenza", .45), "med": ("med_cabinet", .431)}[kind]
    y = {"tall": .23, "low": .23, "shelf": .175, "lockers": .23, "credenza": .225, "med": .216}[kind]
    for i in range(n):
        g.it(id, (i - (n - 1) / 2) * w, y, 0, w)
    if kind in ("low", "credenza") and top:
        z = .75 if kind == "low" else .72
        for i in range(n):
            if rng.random() < .75:
                g.it(rng.choice(["shelf_decor", "plant_pothos", "books_stack", "vase_branch"]), (i - (n - 1) / 2) * w + rng.uniform(-.15, .15), y, rng.uniform(-8, 8), z=z, solid=False)
    W = n * w
    f = .6 if kind in ("credenza", "shelf") else .85
    g.clear(0, d + f / 2, W, f).reach_any((-W / 4, d + .5), (W / 4, d + .5), (0, d + .5))
    return g


def printer(rng, low=1.2):
    """copy corner"""
    g = Group("printer")
    g.it("printer_mfp", -low / 2 - .02, .35)
    if low:
        g.it("cabinet_low", .32, .235, 0, low).it("shelf_decor", .32, .22, z=.75, solid=False)
        g.it("waste_bin", low / 2 + .32 + .17, .17)
    g.clear(-low / 2 - .02, .7 + .45, .8, .9).reach((-low / 2, 1.15))
    if low:
        g.clear(.32, .49 + .35, low, .7)
    return g


def booths(rng, n=1):
    """telephone booths side by side, doors to +y"""
    g = Group("booth")
    for i in range(n):
        g.it("phone_booth", (i - (n - 1) / 2) * 1.01, .50)
    g.clear(0, 1.05 + .55, n * 1.01, 1.1).reach((0, 1.75))
    g.meta.update(booths=n)
    return g


def single(id, y=None, reach=0, tag=None, clear=0, w=None, **k):
    """one piece with its back at y = 0"""
    g = Group(tag or id)
    from options_lib import extent
    x0, y0, z0, x1, y1, z1 = extent(id, [w, 0] if w and CAT[id].get("stretch") == "w" else None)
    g.it(id, 0, -y0 if y is None else y, 0, w, **k)
    if clear:
        g.clear(0, y1 - y0 + clear / 2, x1 - x0, clear)
    if reach:
        g.reach((0, y1 - y0 + reach))
    return g


def plant(rng, kind=None):
    kind = kind or rng.choice(["plant_ficus", "plant_monstera", "plant_snake", "plant_palm"], p=[.35, .3, .2, .15])
    g = Group("plant")
    return g.it(kind, 0, 0)


def art(rng, kind=None):
    kind = kind or rng.choice(["wall_art_a", "wall_art_b", "wall_art_c", "gallery_painting", "gallery_painting_b"], p=[.3, .2, .25, .1, .15])
    g = Group("art")
    g.it(kind, 0, .025 if kind.startswith("wall_art") else .006, 0)
    b = g.boxes[0]
    g.boxes.append([b[0], .13, b[2], .12, *b[4:]])      # keeps tall furniture from standing in front of the picture
    g.type.append(CLEAR)
    g.mask.append(g.mask[0])
    return g


# ------------------------------------------------------------------ medical
def exam(rng, curtain=False, stool=True, side=1):
    """examination bed with its long side to the wall (y = 0): head at -x * side"""
    g = Group("exam")
    g.it("exam_bed", 0, .34, -90 * side)
    if stool:
        g.it("exam_stool", side * .55, .95 + .12, rng.uniform(0, 360))
    g.clear(0, .68 + .40, 1.8, .8).reach((0, 1.25))
    g.meta["beds"] = 1
    return g


def exam_free(rng, lamp=True, trolley=True, dental=False):
    """bed or dental chair that can be reached from both long sides (head at -y)"""
    g = Group("treat")
    if dental:
        g.it("dental_chair", 0, 0).it("exam_stool", .82, -.35, rng.uniform(0, 360)).it("med_trolley", 1.05, .45, 90)
        g.clear(.95, 0, .95, 1.9).clear(-.85, .3, .75, 1.3)
    else:
        g.it("exam_bed", 0, 0).it("exam_stool", .75, -.30, rng.uniform(0, 360))
        if lamp:
            g.it("exam_lamp", -.68, -.75, 0)
        if trolley:
            g.it("med_trolley", .95, .60, 90)
        g.clear(.80, 0, .95, 1.9).clear(-.78, .2, .90, 1.5)
    g.reach((.95, -.8)).reach_any((-.95, .3), (0, 1.35))
    g.meta["beds"] = 1
    return g


def scanner(rng):
    """bed with an ultrasound unit (screen on a trolley) beside its head"""
    g = Group("treat")
    g.it("exam_bed", 0, 0).it("med_trolley", .86, -.62, 180).it("pc_monitor", .86, -.61, 180, z=.959, solid=False).it("exam_stool", .86, .12, rng.uniform(0, 360))
    g.clear(.85, .1, 1.0, 2.0).clear(-.78, .2, .90, 1.5)
    g.reach((.86, .85)).reach_any((-.95, .3), (0, 1.35))
    g.meta["beds"] = 1
    return g


def blood(rng):
    """chair for taking blood, trolley and stool beside it (wall at y = 0)"""
    g = Group("blood")
    g.it("armchair_lounge", 0, .42, rng.uniform(-4, 4)).it("med_trolley", .74, .30, 0).it("exam_stool", .72, .95, rng.uniform(0, 360))
    g.clear(.1, .82 + .40, 1.9, .8).reach((0, 1.25))
    return g


def beds(rng, n, p=2.15):
    """recovery: beds with their heads to the wall (y = 0), screens between them"""
    g = Group("treat")
    for i in range(n):
        x = (i - (n - 1) / 2) * p
        g.it("exam_bed", x, 1.0).it("chair_visitor", x + .65, .42, rng.uniform(-6, 6))
        if i < n - 1:
            g.it("acoustic_panel", x + p / 2 + .02, .98, 90, 1.8)
    w = n * p
    g.clear(0, 1.0, w - .3, 2.0).clear(0, 2.0 + .55, w, 1.1)
    for i in range(n):
        g.reach(((i - (n - 1) / 2) * p, 2.5))
    g.meta["beds"] = n
    return g


def doctor(rng, w=1.4, d=.7, side=1, patients=1):
    """desk with its long side to the wall (y = 0, the doctor looks at the wall), patient chair at its end (+x * side)"""
    g = Group("doctor")
    g.it("desk_bench", 0, d / 2 + .01, 180, w, d)
    g.it("pc_monitor", -side * .12, .30, 180, z=.74, solid=False).it(rng.choice(["desk_clutter_a", "desk_clutter_b"]), -side * .12, .30, 180, z=.74, solid=False)
    y = d + CH + .045
    g.it("chair_task", -side * .10, y, 180 + side * rng.uniform(12, 30))
    for i in range(patients):
        g.it("chair_visitor", side * (w / 2 + .33), .42 + i * .62, side * 90 + rng.uniform(-8, 8))
    g.clear(-side * .1, d + FREE / 2, 1.0, FREE).reach((-side * .1, d + FREE - .35))
    g.meta.update(desks=1)
    return g


def basin(rng):
    g = Group("basin")
    g.it("basin_clinic", 0, .245).it("towel_dispenser", .47, .06)
    g.clear(0, .49 + .35, .6, .7).reach((0, .95))
    return g
