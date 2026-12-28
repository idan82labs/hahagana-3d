"""Hadas 5: what stands inside the rooms (inner partitions, furniture), layout "plan" of CONTRACT 3.3.  Ids and sizes are those of data/furniture.json.
rot = degrees counter-clockwise; at 0 a chair looks to +y, a cabinet opens to +y, the user of a desk sits on its -y side."""
import math
import numpy as np

R3 = lambda v: round(float(v), 3)


class Lay:
    """one office or room"""
    def __init__(s, id, T): s.id, s.T, s.walls, s.doors, s.items, s.zones = id, T, [], [], [], []

    def wall(s, a, b, glass=False, t=None):
        k = "abcdefghijkl"[len(s.walls)]; s.walls.append(dict(id=f"{s.id}-{k}", kind="partition_glass" if glass else "partition", a=[R3(v) for v in a], b=[R3(v) for v in b], t=t or (.05 if glass else .10), office=s.id)); return s.walls[-1]

    def door(s, w, at, side=1, hinge="a", wd=.90):
        a, b = np.array(w["a"]), np.array(w["b"]); u = (b - a) / np.linalg.norm(b - a); n = np.array((-u[1], u[0])) * side; c = a + u * at; g = w["kind"] == "partition_glass"
        h = c + u * (-1 if hinge == "a" else 1) * (wd / 2 - .04) + n * w["t"] / 2; o = h + n * (wd - .08)
        s.doors.append(dict(id=f"{s.id}-d{len(s.doors) + 1}", kind="glass" if g else "single", wall=w["id"], c=[R3(v) for v in c], w=wd, h=2.35 if g else 2.10, hinge=[R3(v) for v in h], open_to=[R3(v) for v in o]))

    def it(s, id, x, y, rot=0, wd=None): s.items.append(dict(id=id, p=[R3(x), R3(y)], rot=R3(rot % 360), **({"wd": [R3(v) for v in wd]} if wd else {}))); return s

    def at(s, x, y, rot):
        """frame for a group: (local x, local y, extra rotation) -> it()"""
        c, q = math.cos(math.radians(rot)), math.sin(math.radians(rot)); return lambda id, u, v, r=0, wd=None: s.it(id, x + u * c - v * q, y + u * q + v * c, rot + r, wd)

    # groups
    def bench(s, x, y, n=2, rot=0, both=True):
        """desks side by side, two rows face to face"""
        g = s.at(x, y, rot)
        for i in range(n):
            u = (i - (n - 1) / 2) * 1.6
            for k in (1, -1) if both else (-1,): v = k * .4 if both else 0; r = 180 if k > 0 else 0; g("desk_bench", u, v, r); g("pc_monitor", u, v * .55 if both else .12, r); g("chair_task", u + .06 * k, v + k * .72, r)
        return s

    def boss(s, x, y, rot=0):
        g = s.at(x, y, rot); g("desk_exec", 0, 0, 0, (1.8, .9)); g("chair_task", 0, -.78); g("chair_visitor", -.42, .82, 180); g("chair_visitor", .42, .82, 180); return s

    def meet(s, x, y, rot=0, l=2.8, w=1.1, ends=True):
        g = s.at(x, y, rot); id = "table_meeting" if l <= 2.8 else "table_meeting_l"; g(id, 0, 0, 0, (l, w)); n = int((l - .2) / .68)
        for i in range(n): u = (i - (n - 1) / 2) * .68; g("chair_meeting", u, w / 2 + .28, 180); g("chair_meeting", u, -w / 2 - .28, 0)
        if ends: g("chair_meeting", l / 2 + .28, 0, 90); g("chair_meeting", -l / 2 - .28, 0, 270)
        return s

    def round(s, x, y, n=4, d=1.2, chair="chair_visitor"):
        s.it("table_round_120", x, y, 0, (d, d))
        for i in range(n): a = 2 * math.pi * i / n + .6; s.it(chair, x + math.cos(a) * (d / 2 + .3), y + math.sin(a) * (d / 2 + .3), math.degrees(a) + 90)
        return s

    def sofa(s, x, y, rot=0, big=True):
        g = s.at(x, y, rot); g("sofa_3" if big else "sofa_2", 0, 0); g("coffee_table_organic", 0, 1.05); g("armchair_lounge", -.75, 2.05, 170); g("armchair_lounge", .75, 2.05, 190); return s

    def row(s, id, x, y, rot, n, w):
        """n pieces of the width w side by side along their wall, beginning at x, y (middle of the first one)"""
        g = s.at(x, y, rot)
        for i in range(n): g(id, -i * w, 0, 0, (w, {"cabinet_tall": .474, "cabinet_low": .474, "lockers": .467, "retail_shelf": .45}.get(id, .45)))
        return s

    def zone(s, kind, *box): x0, y0, x1, y1 = box; s.zones.append(dict(kind=kind, poly=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]])); return s

    def json(s): return dict(walls=s.walls, doors=s.doors, items=s.items, zones=s.zones)


def floor1(H):
    o = []; A = lambda k: o.append(Lay(f"L01-{k:02d}", H)) or o[-1]
    a = A(1); w = a.wall((4.05, .20), (4.05, 6.675), True); a.door(w, 5.55, 1, "b"); a.boss(2.2, 3.0, 90); a.row("cabinet_low", 1.4, 6.43, 180, 2, 1.2); a.bench(6.25, 2.55, 2, 90); a.sofa(10.25, 3.4, 90, False); a.row("cabinet_tall", 5.0, 6.43, 180, 3, 1.0); a.it("plant_ficus", 10.2, .75); a.zone("private", .3, .2, 4.0, 6.675)
    a = A(2); a.bench(13.2, 2.4, 2, 90); a.bench(18.7, 2.4, 2, 90); a.round(16.2, 4.3); a.row("cabinet_tall", 14.4, 6.43, 180, 4, 1.0); a.it("kitchen_counter", 20.25, 6.35, 180); a.it("printer_mfp", 11.3, 4.9, 270)
    a = A(3); w = a.wall((28.35, .20), (28.35, 4.25), True); a.wall((28.30, 4.25), (32.325, 4.25)); a.door(w, 3.45, 1, "b"); a.meet(30.35, 2.15); a.bench(26.45, 2.5, 2, 90); a.it("reception_desk", 22.6, 3.9, 270, (2.4, .8)); a.it("chair_task", 21.98, 3.9, 270); a.it("sofa_2", 24.6, 6.2, 180); a.row("cabinet_tall", 29.2, 6.43, 180, 3, 1.0); a.zone("meeting", 28.4, .2, 32.325, 4.2)
    a = A(4); f = a.wall((32.475, 4.25), (37.85, 4.25), True); a.wall((35.10, .20), (35.10, 4.225)); a.wall((37.80, .20), (37.80, 4.225)); a.door(f, 1.95, -1, "b"); a.door(f, 4.65, -1, "b"); a.boss(33.7, 2.2, 180); a.boss(36.4, 2.2, 180); a.bench(40.35, 4.9, 2, 80); a.row("cabinet_low", 38.2, 9.02, 180, 3, 1.2); a.round(36.6, 6.4); a.it("plant_palm", 41.0, 8.2); a.zone("private", 32.475, .2, 35.05, 4.2); a.zone("private", 35.15, .2, 37.75, 4.2)
    a = A(5); w = a.wall((27.90, 11.55), (32.35, 11.55), True); a.wall((32.40, 11.50), (32.40, 14.95)); a.door(w, 3.7, -1, "b"); a.meet(30.05, 13.4); a.bench(35.3, 12.3, 2, 90); a.bench(39.2, 12.4, 2, 90); a.round(42.4, 12.6, 5); a.row("cabinet_low", 39.4, 9.655, 0, 3, 1.2); a.it("printer_mfp", 31.6, 9.2, 0); a.zone("meeting", 27.9, 11.6, 32.35, 15.3)
    a = A(6); f = a.wall((.30, 20.25), (8.025, 20.25)); a.wall((4.05, 20.20), (4.05, 24.00)); a.door(f, 3.0, 1, "b"); a.door(f, 4.6, 1, "a"); a.boss(1.75, 22.3, 270); a.boss(6.2, 22.4, 90)
    for y in (8.9, 13.0, 17.2): a.bench(3.3, y, 2)
    a.sofa(7.55, 12.9, 90, False); a.row("cabinet_low", 7.78, 8.7, 90, 2, 1.2); a.it("printer_mfp", 7.6, 19.6, 90); a.zone("private", .3, 20.3, 4.0, 24.0); a.zone("private", 4.1, 20.3, 8.0, 24.0)
    a = A(7); a.bench(14.3, 18.3, 2, 90); a.row("cabinet_low", 11.0, 20.96, 180, 1, 1.2); a.round(11.8, 19.4, 3, 1.0); a.it("plant_ficus", 16.2, 15.95)
    return o


def floor2(H):
    o = []; A = lambda k: o.append(Lay(f"L02-{k:02d}", H)) or o[-1]
    a = A(1); w = a.wall((.30, 17.55), (8.025, 17.55), True); a.door(w, 5.9, 1, "a"); a.meet(4.1, 20.8, 90, 4.0, 1.2); a.it("tv_wall", 4.1, 23.93, 180); f = a.wall((4.05, 6.75), (4.05, 12.20), True); a.wall((.30, 6.75), (4.075, 6.75)); a.wall((.30, 9.45), (4.025, 9.45)); a.wall((.30, 12.15), (4.075, 12.15)); a.door(f, 1.9, 1, "a"); a.door(f, 3.5, 1, "a"); a.boss(1.9, 8.1, 90); a.boss(1.9, 10.8, 90)
    a.bench(3.0, 2.6, 2, 90); a.bench(6.1, 2.6, 2, 90); a.bench(12.2, 2.5, 3); a.it("reception_desk", 13.6, 5.35, 180, (2.6, .8)); a.it("chair_task", 13.6, 6.0, 180); a.bench(3.4, 14.8, 2); a.row("cabinet_tall", 7.78, 14.4, 90, 3, 1.0); a.sofa(7.55, 10.8, 90, False)
    a.zone("meeting", .3, 17.6, 8.0, 24.0); a.zone("private", .3, 6.8, 4.0, 9.4); a.zone("private", .3, 9.5, 4.0, 12.1)
    a = A(2); w = a.wall((28.35, .20), (28.35, 6.675), True); a.door(w, 5.5, 1, "b"); a.meet(30.4, 3.2, 90); a.bench(20.6, 2.5, 2, 90); a.bench(26.6, 2.5, 2, 90); a.round(23.6, 4.3); a.row("cabinet_tall", 20.6, 6.43, 180, 4, 1.0); a.it("kitchen_counter", 25.8, 6.35, 180); a.it("phone_booth", 17.0, 1.0, 270); a.zone("meeting", 28.4, .2, 32.3, 6.675)
    a = A(3); k = H.IN; m = np.array(H.SE) + H.U * 9.45 + k * H.CURT; q = m + k * ((m[0] - 37.90) / -k[0]); w = a.wall(m, q); v = a.wall((37.90, q[1] - .05), (37.90, 15.30), True); a.door(v, 1.05, 1, "a"); a.meet(40.9, 12.6, -10, 4.0, 1.2); a.zone("meeting", 37.95, 10.4, 43.0, 15.3)
    a.wall((27.90, 12.0), (32.375, 12.0)); a.wall((32.40, 11.95), (32.40, 14.95), True); a.boss(29.9, 13.7, 90); a.door(a.walls[-1], 1.0, 1, "a"); a.bench(35.2, 2.6, 2, 90); a.bench(38.6, 2.6, 2, 90); a.bench(35.1, 11.6, 2, 90); a.bench(40.0, 6.7, 2, 80); a.sofa(28.45, 10.4, 270, False); a.row("cabinet_low", 31.6, 11.71, 180, 1, 1.2); a.it("reception_desk", 36.0, 7.4, 90, (2.4, .8)); a.it("chair_task", 36.65, 7.4, 90); a.it("plant_palm", 33.4, 5.9)
    a = A(4); a.sofa(12.0, 16.0, 0); a.bench(14.6, 18.9, 2, 90); a.row("cabinet_low", 11.8, 20.96, 180, 1, 1.2)
    return o


def floor4(H):
    a = Lay("L04-01", H); f = a.wall((4.05, 9.40), (4.05, 24.00), True)
    for y in (9.45, 12.15, 14.85, 17.55, 20.25): a.wall((.30, y), (4.025, y))
    for i in range(5): a.door(f, .75 + 2.70 * i if i < 4 else 12.6, 1, "a"); a.boss(1.95, 10.8 + 2.70 * i, 90) if i < 4 else a.meet(2.15, 22.2, 90, 2.0, 1.0, False)
    m = np.array(H.SE) + H.U * 9.45 + H.IN * H.CURT; w = a.wall((34.50, 9.341), m); v = a.wall((34.50, 9.29), (34.50, 15.30), True); a.door(v, 1.2, 1, "a"); a.meet(39.3, 12.4, 0, 6.0, 1.4); a.it("tv_wall", 34.6, 13.4, 270); a.row("cabinet_low", 39.4, 9.65, 0, 2, 1.2)
    for x in (13.0, 27.3, 30.6, 34.3, 37.9): a.bench(x, 2.6, 2, 90)
    a.bench(4.2, 2.6, 2, 90)
    a.it("lobby_desk", 21.0, 3.2, 0, (3.4, .9)); a.it("chair_task", 20.4, 2.5); a.it("chair_task", 21.6, 2.5); a.sofa(17.6, 4.4, 180, True); a.it("plant_palm", 23.8, 5.6); a.round(10.8, 18.2); a.round(14.2, 18.6); a.it("kitchen_counter", 12.3, 20.86, 180); a.it("kitchen_counter", 14.7, 20.86, 180); a.bench(6.4, 12.6, 2, 90); a.bench(6.4, 20.4, 2, 90); a.row("cabinet_tall", 32.2, 9.05, 0, 3, 1.0); a.sofa(28.45, 12.4, 270); a.it("phone_booth", 33.9, 14.7, 180)
    a.zone("meeting", 34.55, 9.4, 43.0, 15.3)
    for i in range(4): a.zone("private", .3, 9.5 + 2.7 * i, 4.0, 12.1 + 2.7 * i)
    return [a]


def ground(H):
    o = []; A = lambda k: o.append(Lay(k, H)) or o[-1]
    a = A("lobby"); a.it("lobby_desk", 14.0, 5.0, 180); a.it("chair_task", 13.3, 5.75, 180); a.it("chair_task", 14.7, 5.75, 180); a.it("lobby_sofa", 13.3, 1.1, 0); a.it("lobby_armchair", 12.0, 2.9, 200); a.it("lobby_armchair", 14.5, 2.9, 165); a.it("lobby_table_l", 13.3, 2.4); a.it("lobby_sofa", 25.0, 4.6, 90); a.it("lobby_table_s", 23.8, 4.6); a.it("plant_palm", 24.7, 7.7); a.it("plant_palm", 11.7, 6.0); a.it("lobby_directory", 25.5, 6.7, 90)
    a = A("cafe"); a.it("cafe_counter", 4.2, 5.1, 180); a.it("cafe_backbar", 6.3, 6.42, 180, (3.0, .466)); a.it("display_fridge", 7.3, 5.1, 180)
    for x, y in ((1.5, 1.1), (3.5, 1.1), (5.5, 1.1), (1.5, 3.0), (3.5, 3.0), (5.5, 3.0), (9.6, 1.3), (9.6, 3.0)): a.it("cafe_table_sq", x, y); a.it("cafe_chair", x - .58, y, 270); a.it("cafe_chair", x + .58, y, 90)
    a = A("cafe-kitchen"); a.it("kitchen_counter", 1.6, 11.29, 180); a.it("kitchen_counter", 4.0, 11.29, 180); a.it("fridge", 5.7, 11.29, 180); a.it("fridge", 6.3, 11.29, 180); a.it("kitchen_counter", 2.6, 9.0, 0, (2.4, .8)); a.it("shelf_wall", .52, 8.6, 270)
    a = A("shop-1"); [a.it("retail_shelf", 25.96, 1.4 + 1.2 * i, 270) for i in range(5)]; [a.it("retail_shelf", 33.44, 1.4 + 1.2 * i, 90) for i in range(5)]; [a.it("retail_shelf", 28.6 + dx, 4.2 + y, r) for dx in (0, 1.2) for y, r in ((-.23, 180), (.23, 0))]; a.it("reception_desk", 31.6, 7.2, 180, (2.0, .7)); a.it("chair_task", 31.6, 7.85, 180)
    a = A("shop-2"); [a.it("retail_shelf", 34.06, 1.4 + 1.2 * i, 270) for i in range(6)]; [a.it("retail_shelf", 38.0 + dx, 3.6 + y, r) for dx in (0, 1.2, 2.4) for y, r in ((-.23, 180), (.23, 0))]; a.it("reception_desk", 38.6, 7.4, 180, (2.4, .8)); a.it("chair_task", 38.6, 8.05, 180); [a.it("retail_shelf", 35.6 + 1.2 * i, 9.02, 180) for i in range(2)]
    a = A("management"); a.bench(14.4, 18.2, 2, 90); a.row("cabinet_tall", 13.6, 20.95, 180, 3, 1.0); a.it("table_round_120", 11.6, 19.2); a.it("chair_visitor", 11.6, 20.1, 180); a.it("chair_visitor", 11.6, 18.3)
    a = A("K-kitchen"); [a.it("lockers", 13.15, 9.5 + 1.2 * i, 90) for i in range(2)]; a.it("shower_tray", 10.75, 11.36)
    a = A("store"); [a.it("shelf_wall", 1.3 + 1.6 * i, 17.24, 180) for i in range(4)]; [a.it("shelf_wall", 1.3 + 1.6 * i, 12.0, 0) for i in range(4)]
    return o
