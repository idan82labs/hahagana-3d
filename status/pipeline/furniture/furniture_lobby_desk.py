"""Lobby reception desks: the curved travertine desk of p11 (gold logo, LED plinth, lit top edge, equipped staff side) and the dark stone desk of p12."""
from furniture_lobby_lib import *

W, D, H = 4.2, 1.1, 1.12            # overall
R, RB = .50, .15                    # front / rear corner radius
CX, CY = 1.62, .17                  # staff cut-out: half width, front limit above the worktop


def outline(L, d=0.0):
    """outer line from the right rear return around the front (+y) to the left rear return, inset by d"""
    x, y = W / 2 - d, D / 2 - d; return fillet([(CX, -y), (x, -y), (x, y), (-x, y), (-x, -y), (-CX, -y)], [0, RB - d, R - d, R - d, RB - d, 0], [0, (8, 4, 2)[L], (18, 9, 3)[L], (18, 9, 3)[L], (8, 4, 2)[L], 0])


def u_plate(L, d, cy, cx=CX):
    """plan of a U-shaped plate: outline inset by d minus the staff cut-out"""
    o = Polygon(outline(L, d)); r = .06; c = Polygon(fillet([(-cx, -1), (cx, -1), (cx, cy), (-cx, cy)], [0, 0, r, r], (6, 3, 1)[L], True)); return o.difference(c)


def lobby_desk():
    def b(L):
        T, N, G = "travertine", "wood_walnut", "gold_brushed"; o = []
        P = outline(L); s = seglen(P); tot = s[-1]; mid = tot / 2; xs = W / 2 - R; joints = sorted([mid, mid - xs, mid + xs, mid - xs - (math.pi / 2) * R, mid + xs + (math.pi / 2) * R])
        # stone shell: underside return, face, eased top edge, narrow ledge, drop into the light groove
        if L < 2:
            Q, off = stations(P, joints if L == 0 else [], .0022, .0016); sec = fillet([(-.05, .058), (0, .058), (0, 1.1), (-.024, 1.1), (-.024, 1.082)], [0, .003, .004, .0015, 0], (3, 1)[L]); o.append(sweep(Q, sec, T, sec_closed=False, sa=35, off=off))
        else: o.append(sweep(P, [(0, .02), (0, 1.1), (-.03, 1.1)], T, sec_closed=False))
        if L == 2:
            o += flat(prism(u_plate(L, .036, CY), [(0, 1.1), (0, H)], T, T)); o.append(cbox((0, -.12, .70), (2 * CX, .6, .04), N, 0)); o.append(cbox((0, .30, 0), (2 * CX, .3, 1.09), N, 0, faces="y")); o += group(logo(.56, .008, L=2), lambda p: p.move(1.04, D / 2, .5)); return o
        # light line under the top, brass trim, LED band in the shadow gap, brass foot
        o.append(sweep(P, [(-.036, 1.084), (-.036, 1.1115)], "lobby_led", sec_closed=False)); o.append(sweep(P, [(-.024, 1.084), (-.036, 1.084)], T, sec_closed=False).flip() if 0 else sweep(P, [(-.022, 1.0835), (-.038, 1.0835)], T, sec_closed=False))
        o.append(sweep(P, fillet([(-.06, .0455), (-.003, .0455), (-.003, .0585)], [0, .001, 0], 1), G, sec_closed=False)); o.append(sweep(P, [(-.028, .012), (-.028, .0415)], "lobby_led", sec_closed=False))
        o.append(sweep(P, fillet([(-.013, 0), (-.013, .012), (-.05, .012)], [0, .0015, 0], (2, 1)[L]), G, sec_closed=False)); o.append(sweep(P, [(-.028, .0415), (-.05, .0458)], "metal_black", sec_closed=False))
        # transaction top (stone, eased edge, overhangs the light groove by 6 mm)
        o += flat(prism(u_plate(L, .030, CY), [(.002, 1.1085), (0, 1.1105), (0, H - .003), (.003, H)] if L == 0 else [(0, 1.1085), (0, H)], T, T, T, sa=30))
        # ---- staff side
        up = CY - .012; o.append(cbox((0, .33, .77), (2 * CX, .012, .315), N, 0, grain=0, faces="yY"))                      # rear wall of the pigeon holes
        o.append(cbox((0, .25, 1.0835), (2 * CX, .17, .024), N, .001, grain=0, key="sof"))
        n = 6 if L == 0 else 3
        for i in range(n + 1): x = -CX + .011 + (2 * CX - .022) * i / n; o.append(cbox((x, .245, .77), (.018, .172, .3135), N, .0012 if L == 0 else 0, grain=2, key=f"dv{i}"))
        o.append(cbox((0, .245, .765), (2 * CX, .172, .014), N, .0012 if L == 0 else 0, grain=0, key="bs"))
        if L == 0:
            o.append(cbox((0, .25, .925), (2 * CX, .15, .012), N, .001, grain=0, key="sh"))
            q = rng("desk-props"); cols = ["#d9d4c8", "#e9e6df", "#8c98a2", "#c9a27a", "#f2efe8", "#59636b"]
            for i in range(6):
                x = -CX + .28 + .54 * i
                for z in (.779, .937):
                    if q.random() < .3: continue
                    h = q.uniform(.012, .05); w = q.uniform(.21, .3); o.append(cbox((x + q.uniform(-.08, .08), .252, z), (w, .14, h), "lobby_prop_matte", .001).tint(cols[q.integers(6)]))
        # end blocks: inner cheeks and rear stiles
        for sx in (-1, 1): o.append(cbox((sx * (CX + .009), -.17, .0), (.018, .75, 1.108), N, .001, grain=2, key=f"ck{sx}", faces="xXyZ"))
        # worktop with front lip, legs-free knee space, modesty panel
        o.append(cbox((0, -.105, .71), (2 * CX, .60, .032), N, .003, grain=0, key="wt")); o.append(cbox((0, .40, .0), (2 * CX, .02, .75), N, 0, grain=2, faces="y")); o.append(cbox((0, .30, .742), (2 * CX, .22, .012), N, 0, grain=0, faces="Z"))
        for sx in (-1, 1):                                                                                                # drawer pedestals
            x = sx * (CX - .245); o.append(cbox((x, -.03, .06), (.45, .62, .648), "laminate_dark", .002, faces="xXyzZ")); o.append(cbox((x, -.0, .0), (.40, .52, .06), "metal_black", 0, faces="xXy"))
            for i, (z, h) in enumerate(((.066, .298), (.368, .164), (.536, .164)) if L == 0 else ((.066, .634),)): o.append(cbox((x, -.349, z), (.444, .018, h), N, .002, grain=0, key=f"dr{sx}{i}")); o.append(cbox((x, -.3635, z + h - .034), (.16, .012, .012), G, .002)) if L == 0 else None
        if L == 0:
            for x in (-.62, .62): o.append(lathe([(.033, .742), (.031, .7455), (.022, .7455), (.021, .7435), (0, .7435)], 20, "metal_black").move(x, .10))
        o.append(sweep([(CX - .02, .175, 1.074), (-CX + .02, .175, 1.074)], [(-.004, -.004), (.004, -.004), (.004, .004), (-.004, .004)], "lobby_led"))   # task light under the shelf edge
        # ---- logo
        o += group(logo(.56, .010, L=L), lambda p: p.move(1.04, D / 2 - .0005, .50)); return o
    make("lobby_desk", b, note="visitor side with gold logo = +y, staff sit at -y (worktop z=0.74, transaction top z=1.12); LED plinth and lit top edge")


if __name__ == "__main__": run({"lobby_desk": lobby_desk})
