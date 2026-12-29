#!/usr/bin/env python3
"""data/offices.json from the finished floor plans (CONTRACT 3.2): numbering, areas, polygons, entries, facades and view spots.
usage: python3 pipeline/plan/offices.py [--check]      floors 7-10 repeat the plan of floor 6 with their own ids (L07-1 …)

View spots: for every side on which an office has glass, one place (two if its glass front is longer than 11 m) at eye height 1.6 m, 1.0-1.5 m
behind the glass, in the middle of a glass bay, free of walls, columns and the furniture of layout "plan"; looking straight out, 3 degrees down.
"""
import json, math, sys
from pathlib import Path
from shapely.affinity import rotate, translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plantools as pt

ROOT = Path(__file__).resolve().parents[2]
EYE, KEEP = 1.6, .32          # eye height, free radius around the viewer


PALETTES = {'L07': 'sand olive graphite sand oak', 'L08': 'oak graphite oak olive sand', 'L09': 'graphite oak sand oak olive', 'L10': 'olive sand oak graphite oak'}

def bays(run, plan, outline):
    """glass bays of a facade run: (middle point on the inner face, width), and the outward normal"""
    ax, ay = run['a']; bx, by = run['b']; l = math.hypot(bx - ax, by - ay); ux, uy = (bx - ax) / l, (by - ay) / l
    n = (uy, -ux); m = Point((ax + bx) / 2 - n[0] * .6, (ay + by) / 2 - n[1] * .6)
    if not outline.contains(m): n = (-n[0], -n[1])
    d = run.get('profile', {}).get('inner') or run.get('depth') or .225; st = run.get('stations') or []; out = []
    if st:
        for s, e in zip(st, st[1:]): out.append(((s + e) / 2, e - s))
    for w in run.get('windows') or []: out.append(((w['s0'] + w['s1']) / 2, w['s1'] - w['s0']))
    return [((ax + ux * s - n[0] * d, ay + uy * s - n[1] * d), w, s) for s, w in out], n, l


def blockers(plan, layout):
    solid = []; low = []
    for w in plan['walls'] + (layout or {}).get('walls', []):
        if w.get('a') and w.get('b'): solid.append(LineString([w['a'], w['b']]).buffer((w.get('t') or .1) / 2, cap_style=2))
    for s in plan['solids']:
        if s.get('poly'): solid.append(Polygon(s['poly']).buffer(0))
        elif s.get('c') and s.get('r'): solid.append(Point(s['c']).buffer(s['r']))
    for i in (layout or {}).get('items', []):
        w, d = i.get('wd') or (.6, .6); low.append(translate(rotate(box(-w / 2, -d / 2, w / 2, d / 2), i.get('rot', 0), origin=(0, 0)), *i['p']))
    return unary_union(solid), unary_union(low) if low else Polygon()


def views(oid, poly, plan, layout, outline):
    solid, low = blockers(plan, layout); inner = solid.intersection(outline.buffer(-.45)); room = poly.buffer(.05); found = {}; runs = {}
    for run in plan['facade']:
        if not run.get('a') or not run.get('b'): continue
        bs, n, l = bays(run, plan, outline)
        for (x, y), w, s in bs:
            if not room.contains(Point(x - n[0] * .45, y - n[1] * .45)) or w < .5: continue
            runs.setdefault(run['side'], []).append((s, w, run['id'])); best = None
            for back in (1.15, 1.0, 1.35, 1.5, .85, 1.8):
                for side in (0, .25, -.25, .5, -.5):
                    p = Point(x - n[0] * back - n[1] * side, y - n[1] * back + n[0] * side)
                    if not room.contains(p) or solid.distance(p) < KEEP: continue
                    cost = abs(back - 1.15) + abs(side) * .8 + (1.2 if low.distance(p) < .22 else 0)
                    cone = Polygon([(p.x, p.y), (x + n[0] * .1 - n[1] * 1.6, y + n[1] * .1 + n[0] * 1.6), (x + n[0] * .1 + n[1] * 1.6, y + n[1] * .1 - n[0] * 1.6)])
                    cost += 1.5 * inner.intersection(cone).area
                    if best is None or cost < best[0]: best = (cost, p)
            if best: found.setdefault(run['side'], []).append((best[0], s, best[1], n, run['id']))
    out = []
    for side, c in found.items():
        c.sort(key=lambda q: q[1]); mid = sum(q[1] for q in c) / len(c); wide = sum(w for _, w, _ in runs[side])
        first = min(c, key=lambda q: q[0] + abs(q[1] - mid) * .06); pick = [first]
        if wide > 11:
            far = [q for q in c if abs(q[1] - first[1]) > 5.5 or q[4] != first[4]]
            if far: pick.append(min(far, key=lambda q: q[0] - abs(q[1] - first[1]) * .04))
        out += [(side, wide, q) for q in pick]
    out.sort(key=lambda q: -q[1]); res = []
    for k, (side, _, (cost, s, p, n, rid)) in enumerate(out):
        res.append(dict(id=f"{oid}-{'abcdefgh'[k]}", eye=[round(p.x, 3), round(p.y, 3), EYE], look_bearing_plan_deg=round(math.degrees(math.atan2(n[1], n[0])), 2), pitch_deg=-3, side=side))
    return res, sorted(runs, key=lambda q: -sum(w for _, w, _ in runs[q]))


def number(rid): return rid.split('-', 1)[1].lstrip('0')


def numbered(res, old):
    """`index` of every office.  It is baked into the models of its storey, so a storey keeps the block of numbers it has in the last offices.json, also when it loses offices (their numbers stay empty) or gains some that still fit
    in front of the next storey's block.  Where a block does not fit any more all offices are numbered anew, 1 2 3 ..., and every storey has to be built again."""
    first, by, n, fits = {}, {}, 1, True
    for o in old: first[o['level']] = min(o['index'], first.get(o['level'], 1 << 20))
    for o in res: by.setdefault(o['level'], []).append(o)
    for L, a in by.items(): f = first.get(L, n); fits &= f >= n; n = max(f, n) + len(a)
    n = 1
    for L, a in by.items():
        n = first.get(L, n) if fits else n
        for o in a: o['index'] = n; n += 1
    return fits or not old


def main():
    levels = json.load(open(ROOT / 'data/levels.json'))['levels']; res = []; issues = []; cache = {}
    for lv in levels:
        L, src = lv['id'], lv['plan']
        if L in ('L00', 'L11') or not (ROOT / f'data/plan/{src}.json').exists(): continue
        if src not in cache:
            P = pt.load_level(src); f = ROOT / f'data/layouts/{src}.json'; cache[src] = (P, json.load(open(f)) if f.exists() else {})
        P, lay = cache[src]; outline = Polygon(P['outline']).buffer(0); rooms = [r for r in P['rooms'] if r['kind'] == 'office']
        rooms.sort(key=lambda r: (int(''.join(c for c in number(r['id']) if c.isdigit())), number(r['id'])))
        for r in rooms:
            oid = r['id'].replace(src, L, 1); poly = Polygon(r['poly']).buffer(0); v, sides = views(oid, poly, P, (lay.get(r['id']) or {}).get('plan'), outline)
            ds = [d for d in P['doors'] if d.get('office') == r['id'] and d.get('c')]; entry = None
            if ds:
                c = Point(ds[0]['c']); q = poly.exterior.interpolate(poly.exterior.project(c)); a = poly.representative_point()
                best = min((Point(c.x + math.cos(t * math.pi / 8) * .9, c.y + math.sin(t * math.pi / 8) * .9) for t in range(16)), key=lambda p: -poly.exterior.distance(p) if poly.contains(p) else 9); entry = [round(best.x, 3), round(best.y, 3)]
            m = poly.representative_point() if not poly.contains(poly.centroid) else poly.centroid
            o = dict(index=0, id=oid, level=L, no=number(r['id']), area=r.get('area_printed') or round(r.get('area_gross') or r['area_poly']), poly=[[round(c, 3) for c in p] for p in r['poly']],
                     centroid=[round(m.x, 3), round(m.y, 3)], entry=entry or [round(m.x, 3), round(m.y, 3)], doors=[d['id'] for d in ds], facades=sides, views=v, layout_default='plan' if src != 'L01' else 'open')  # the brochure furnishes floors 2-10 only
            c = PALETTES.get(L, '').split()                         # floors 7-10 share one drawn plan: other colours, so that they do not repeat each other behind the glass
            if c and c[int(o['no']) - 1] != 'oak': o['palette_default'] = c[int(o['no']) - 1]
            if r.get('holes'): o['holes'] = r['holes']
            if not r.get('area_printed'): o['area_source'] = 'measured'
            if src != L: o['like'] = r['id']
            bal = [b for b in P['rooms'] if b['kind'] == 'balcony_assigned' and b.get('office') == r['id']]
            if bal: o['balcony'] = dict(room=bal[0]['id'], area=bal[0].get('area_printed') or round(bal[0].get('area_poly') or Polygon(bal[0]['poly']).area))
            if not ds: issues.append(f'{oid}: no entrance door')
            if not v: issues.append(f'{oid}: no view spot')
            res.append(o)
    f = ROOT / 'data/offices.json'; old = json.load(open(f)) if f.exists() else []
    if not numbered(res, old): issues.append('the offices of a storey do not fit into its old block of numbers: all numbered anew, build every storey again (interior.py, partitions.py)')
    if '--check' not in sys.argv: json.dump(res, open(f, 'w'), ensure_ascii=False, separators=(',', ':'))
    by = {}
    for o in res: by.setdefault(o['level'], []).append(o)
    for L, a in by.items(): print(L, len(a), 'offices', sum(o['area'] for o in a), 'm2, views', sum(len(o['views']) for o in a), '| sides', ' '.join(f"{o['no']}:{'+'.join(o['facades'])}" for o in a))
    print('issues:', *(issues or ['none']), sep='\n  ')


if __name__ == '__main__': main()
