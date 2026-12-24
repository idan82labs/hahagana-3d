"""Do the storeys fit on top of each other? Compares lifts, stairs, shafts, columns and core walls of each plan with the storey below.

    python3 pipeline/plan/stack_check.py [data/plan]        prints a table, exit code 1 when something stands in the air

Measured in the plan data (metres, building frame), not in the drawing: that the data follow the drawing is checked by the L0x_check.py scripts."""
import json, sys
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

D = sys.argv[1] if len(sys.argv) > 1 else 'data/plan'
LEVELS = ['L00', 'L01', 'L02', 'L03', 'L04', 'L05', 'L06', 'L11']  # L07 to L10 use the plan of L06
P = {l: json.load(open(f'{D}/{l}.json')) for l in LEVELS}
CORE = ('core', 'mamad', 'shaft')
# drawn differently on single pages of the brochure and modelled as drawn: [x, y, reach]
DRAWN = {'L02': [[50.4, 14.4, 1.2], [15.2, 11.1, .5], [8.5, 10.1, .5]], 'L04': [[57.35, 11.0, .8]], 'L05': [[50.4, 14.4, 1.2], [65.75, 11.0, .8], [65.75, 1.2, .8]], 'L06': [[16.5, 26.8, 1.8], [23.7, 16.4, 1.6], [43.7, 14.0, 1.7], [16.3, 20.0, 1.8], [44.9, 14.0, 1.7], [8.6, 19.9, .8], [50.4, 13.4, 1.2], [51.4, 12.6, .5]]}


def shape(s):
    return Polygon(s['poly']) if 'poly' in s else Point(*s['c']).buffer(s['r'], 32)


def columns(p):
    return [(s['id'], shape(s)) for s in p['solids'] if s['kind'] == 'column']


def mass(p):
    w = [LineString([w['a'], w['b']]).buffer(w['t'] / 2, cap_style=2) for w in p['walls'] if w['kind'] in CORE and w['a'] != w['b']]
    return unary_union(w + [shape(s) for s in p['solids'] if s['kind'] in ('column', 'core', 'pier')])


bad = 0
print('storey  lift shafts     stairs          shafts in the slab   columns standing on a column   core walls without a wall below')
for lo, l in zip(LEVELS, LEVELS[1:]):
    a, b = P[lo], P[l]
    sh = {e['id']: Polygon(e['shaft']) for e in a['elevators']}
    lifts = max(Polygon(e['shaft']).exterior.hausdorff_distance(sh[e['id']].exterior) for e in b['elevators'])
    fl = lambda p: {s['id']: [q for f in s['flights'] for t in f['treads'] for q in t] for s in p['stairs']}
    A, B = fl(a), fl(b)
    stairs = max((max(Point(p).distance(Point(q)) for p, q in zip(A[k], B[k])) for k in B if k in A and len(A[k]) == len(B[k])), default=0)
    ha, hb = (unary_union([Polygon(x) for x in p['slab'].get('holes', [])]) for p in (a, b))
    holes = hb.difference(ha.buffer(.02)).area if lo != 'L00' else 0  # the ground slab has other holes: ramps and stairs to the car park are not drawn
    ca, cb = columns(a), columns(b)
    on = [(i, max((q.intersection(r).area / q.area for _, r in ca), default=0)) for i, q in cb]
    worst = min((s for _, s in on), default=1)
    loose = mass(b).difference(mass(a).buffer(.03))
    parts = [g for g in getattr(loose, 'geoms', [loose]) if g.area > .05]
    new = [g for g in parts if not any(g.centroid.distance(Point(x, y)) < r for x, y, r in DRAWN.get(l, []))]
    if l in ('L01', 'L11'):
        new = [g for g in new if g.area > 1 and l != 'L11']  # balcony slots begin on floor 1; the roof has walls of its own (head houses, parapets)
    bad += lifts > .01 or stairs > .01 or holes > .5 or worst < .7 or bool(new)
    print(f"{l}     {lifts * 1000:3.0f} mm          {stairs * 1000:3.0f} mm          {holes:.2f} m2              {len(on):2d}, least overlap {worst * 100:3.0f} %         {', '.join(f'({g.centroid.x:.1f}, {g.centroid.y:.1f}) {g.area:.2f} m2' for g in new) or '-'}")
print('fits' if not bad else f'{bad} storeys to look at')
sys.exit(bool(bad))
