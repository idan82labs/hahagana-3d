#!/usr/bin/env python3
"""Light models of the closed storeys, as phones show them behind the glass: a few hundred rectangles per storey with path-traced pictures instead of 17 000 corners and the shader for rooms.

  rooms.py plan [L04 …] --out DIR                 which rectangles: DIR/L04.json (for rt-bake) and DIR/L04.pick.json (what each of them is)
  rt-bake rooms --level L04 --variant A --bake assets/bake --planes DIR/L04.json --o DIR/L04.bin --aa 4 --spp 48      about a minute a storey (engine/README.md)
  rooms.py pack --raw DIR --out assets/rooms --basisu PATH      pictures of all storeys as texture arrays, corners and triangles

Shown by src/world/rooms.js.

Walls: every wall, partition and column face that can be seen through the glazing (rays in plan, all angles), floor and ceiling: one plane each, furniture: crossed cards at its real place, table tops and seats as
horizontal cards, glass partitions: a card that keeps their frames. Frame B: x along the front, y inwards, z up from the floor of the storey.
Another building than STATUS: SHOWCASE_ROOT; bake/light.py calls all three."""
import argparse, json, math, pathlib, struct, sys
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'lib'))
from root import ROOT, levels, plans, read

PLANS = plans('office')
FRONT = {l['plan']: l['facade'] for l in levels() if l['plan'] == l['id']}
load = lambda p: json.loads((ROOT / p).read_text())  # ROOT / an absolute path = that path


def clear(level):
    """height of the ceiling above the floor of a storey"""
    return next(l for l in levels() if l['id'] == level).get('ceiling') or read('data/levels.json').get('ceiling') or 2.95


def span():
    """x0, y0, x1, y1 of floor and ceiling: over the outlines of all office storeys, in tenths of a metre"""
    P = np.array([q for l in PLANS for q in load(f'data/plan/{l}.json')['outline']], float); lo, hi = P.min(0), P.max(0)
    return [0.0 if v > -.5 else math.floor(v * 10) / 10 for v in lo] + [math.floor(v * 10 + 1e-6) / 10 for v in hi]


def polygon_of(w):
    a, b = np.array(w['a'], float), np.array(w['b'], float); d = b - a; l = np.hypot(*d)
    if l < 1e-6: return None
    d /= l; n = np.array([d[1], -d[0]]) * w['t'] / 2
    return np.array([a + n, b + n, b - n, a - n])  # counter-clockwise: the outside is on the right of every edge


def ccw(p):
    p = np.array(p, float); q = np.roll(p, -1, 0)
    return p if (p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum() > 0 else p[::-1]


def inside(poly, p):
    a, b = poly, np.roll(poly, -1, 0); x, y = p
    m = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide='ignore', invalid='ignore'): t = a[:, 0] + (y - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0])
    return bool((m & (x < t)).sum() % 2)


def glazing(plan):
    """points just behind the glass, the direction inwards and the number of the wall; the walls as point and direction outwards"""
    out = []; sides = []
    own = {f['id']: f for f in plan.get('facade', [])}; walls = list(own.values()) or load('data/plan/common.json')['facade']
    for f in walls:
        if f.get('screen'): continue  # a wall with holes in the open air
        a, b = np.array(f['a'], float), np.array(f['b'], float); l = np.hypot(*(b - a)); d = (b - a) / l; n = np.array([-d[1], d[0]])
        pieces = [(w['s0'], w['s1']) for w in f.get('windows') or []] if f['kind'] == 'punched' else [(.1, l - .1)]
        if f['kind'] == 'punched' and not pieces: continue
        sides.append([round(float(v), 4) for v in (*a, *-n)])
        for s0, s1 in pieces:
            for s in np.arange(s0 + .1, s1 - .05, .2): out.append((*(a + d * s + n * (f.get('depth', .225) + .06)), *n, len(sides) - 1))
    sides, to = together(sides); return np.array([(*q[:4], to[q[4]]) for q in out]).reshape(-1, 5), sides


def together(sides, most=9):
    """The viewer tells nine sides of a house apart (SIDES in src/world/rooms.js). In a house with more, walls that look the same way are one side, seen as soon as the hindmost of them is. If that is not enough, as with round fronts, the
    closest directions are joined as well; such a side counts as seen from everywhere. Returns the sides and the new number of every wall"""
    if len(sides) <= most: return sides, list(range(len(sides)))
    G = []
    for i, (x, y, nx, ny) in enumerate(sides):
        g = next((g for g in G if g['n'] @ (nx, ny) > math.cos(math.radians(2))), None)
        if g: g['walls'].append(i); g['at'] = min(g['at'], x * nx + y * ny)
        else: G.append(dict(n=np.array([nx, ny]), walls=[i], at=x * nx + y * ny))
    while len(G) > most:
        a, b = max(((a, b) for i, a in enumerate(G) for b in G[i + 1:]), key=lambda q: q[0]['n'] @ q[1]['n']); n = a['n'] * len(a['walls']) + b['n'] * len(b['walls'])
        G = [g for g in G if g is not a and g is not b] + [dict(n=n / max(np.hypot(*n), 1e-9), walls=a['walls'] + b['walls'], at=-1000)]
    to = {i: k for k, g in enumerate(G) for i in g['walls']}; return [[round(float(v), 4) for v in (*(g['n'] * g['at']), *g['n'])] for g in G], [to[i] for i in range(len(sides))]


def mask_of(sides): return sum(1 << k for k in set(sides))


def faces_seen(polys, glass, src):
    """polys: list of (points, meta, height). Returns for every edge the stretches that rays from the glazing reach, and how far away the nearest glass is"""
    E = []; own = []
    for i, (p, m, h) in enumerate(polys):
        for k in range(len(p)): E.append((*p[k], *p[(k + 1) % len(p)])); own.append((i, k))
    E = np.array(E); solid = np.array([polys[i][2] > 2.2 and not polys[i][1].get('glass') for i, _ in own]); A, B = E[:, :2], E[:, 2:]; D = B - A; L = np.hypot(D[:, 0], D[:, 1]); N = np.stack([D[:, 1], -D[:, 0]], 1) / np.maximum(L, 1e-9)[:, None]
    hits = [[] for _ in E]
    ang = np.radians(np.arange(-84, 84.1, 3))
    for x, y, nx, ny, side in src:
        base = math.atan2(ny, nx); d = np.stack([np.cos(base + ang), np.sin(base + ang)], 1)
        den = d[:, 0:1] * D[None, :, 1] - d[:, 1:2] * D[None, :, 0]; wx, wy = A[:, 0] - x, A[:, 1] - y
        with np.errstate(divide='ignore', invalid='ignore'):
            t = (wx * D[:, 1] - wy * D[:, 0])[None] / den; s = (wx[None] * d[:, 1:2] - wy[None] * d[:, 0:1]) / den
        ok = (np.abs(den) > 1e-9) & (t > .001) & (s >= 0) & (s <= 1); t = np.where(ok, t, 1e9)
        front = (d @ N.T) < 0  # seen from outside of the wall
        stop = np.where(solid[None], t, 1e9).min(1)
        for r, k in zip(*np.nonzero((t <= stop[:, None] + 1e-4) & (t < 1e8) & front)): hits[k].append((s[r, k] * L[k], t[r, k], int(side)))
    out = []
    for k, h in enumerate(hits):
        if len(h) < 4: continue
        h.sort(); cut = [0] + [i for i in range(1, len(h)) if h[i][0] - h[i - 1][0] > 1.6] + [len(h)]
        for i, j in zip(cut, cut[1:]):
            part = h[i:j]; s0, s1 = max(0, part[0][0] - .3), min(L[k], part[-1][0] + .3)
            if s0 < .35: s0 = 0
            if s1 > L[k] - .35: s1 = L[k]
            if s1 - s0 < .07: continue
            out.append(dict(poly=own[k][0], edge=own[k][1], a=(A[k] + D[k] / L[k] * s0), b=(A[k] + D[k] / L[k] * s1), n=N[k], far=float(np.percentile([q[1] for q in part], 20)), mask=mask_of([q[2] for q in part])))
    return out


BOX = ('cabinet', 'shelf_wall', 'credenza', 'kitchen_counter', 'kitchen_wall', 'reception', 'lockers', 'printer', 'pedestal', 'phone_booth', 'fridge', 'dental', 'server')
FLAT = ('desk', 'table', 'exam_bed')
SEAT = {'chair_task': .48, 'chair_visitor': .46, 'chair_meeting': .47, 'cafe_chair': .46, 'armchair_lounge': .42, 'sofa_2': .43, 'sofa_3': .43, 'sofa_corner': .43, 'sofa_corner_r': .43, 'pouf': .41, 'bar_stool': .75}
SKIP = ('rug', 'wall_art', 'gallery', 'tv_wall', 'whiteboard', 'acoustic', 'kitchen_splash', 'door', 'waste', 'lamp_', 'shelf_wall')  # flat things on walls and floor are in the pictures of these


def furniture(level, src):
    cat = load('data/furniture.json'); lay = load(f'data/layouts/{level}.json'); off = {o['id']: o for o in load('data/offices.json')}
    out = []
    for oid, room in lay.items():
        if oid not in off: continue
        l = room.get(off[oid]['layout_default']) or {}; items = (l.get('items') or []) + (l.get('extras') or [])
        info = []
        for i in items:
            c = cat.get(i['id']); 
            if not c: continue
            s = i.get('s', 1); size = [v * s for v in c['size']]
            if 'wd' in i: size[:2] = i['wd']
            info.append((i, size))
        ground = [q for q in info if q[0].get('z', 0) < .1]
        for i, size in ground:
            if size[2] < .3 or any(w in i['id'] for w in SKIP): continue
            p = np.array(i['p'], float); q = np.hypot(src[:, 0] - p[0], src[:, 1] - p[1]); k = int(q.argmin()); far = float(q[k])
            r = math.radians(i.get('rot', 0)); ax = np.array([math.cos(r), math.sin(r)]); ay = np.array([-ax[1], ax[0]]); top = size[2]
            for j, sj in info:  # what stands on it
                if j.get('z', 0) > .2 and j.get('z', 0) < size[2] + .1:
                    e = np.array(j['p']) - p
                    if abs(e @ ax) < size[0] / 2 and abs(e @ ay) < size[1] / 2: top = max(top, j['z'] + sj[2])
            out.append(dict(mask=mask_of(int(v) for v in src[q < far + 5, 4]), id=i['id'], office=off[oid]['index'], p=p, ax=ax, ay=ay, size=size, top=top, far=far, out=np.array([src[k, 0], src[k, 1]]) - p))
    return out


def plan(level, out):
    P = load(f'data/plan/{level}.json'); C = read('data/plan/common.json', {}); offices = load('data/offices.json'); H = clear(level)
    lay = load(f'data/layouts/{level}.json'); index = {}
    for k, o in enumerate(offices): o.setdefault('index', k + 1); index[o['id']] = o['index']
    src, sides = glazing(P); polys = []
    if not len(src): print(level, 'has no windows'); return
    ring = ccw(P['outline']); area = float((ring[:, 0] * np.roll(ring[:, 1], -1) - np.roll(ring[:, 0], -1) * ring[:, 1]).sum()) / 2; coarse = max(1, math.sqrt(area / LARGE))  # of a large storey the pictures are coarser: they need no more memory than those of STATUS
    walls = [w for w in P['walls'] if w['kind'] != 'parapet' and w.get('h', 9) > .5 and 'cubicle' not in w]
    for o in offices:
        l = (lay.get(o['id']) or {}).get(o['layout_default'])
        if l: walls += l['walls']
    for w in walls:
        p = polygon_of(w)
        if p is not None: polys.append((p, dict(id=w['id'], glass=w['kind'] == 'partition_glass', t=w['t'], a=w['a'], b=w['b']), min(w.get('h', H), H)))
    for s in P['solids']:
        q = s.get('poly') or [[s['c'][0] + s['r'] * math.cos(t), s['c'][1] + s['r'] * math.sin(t)] for t in np.arange(8) * math.pi / 4 + math.pi / 8]
        if s['kind'] in ('column', 'core', 'pier') and 'slotframe' not in s['id']: polys.append((ccw(q), dict(id=s['id']), H))
    rooms = [(np.array(r['poly'], float), index.get(r['id'], 0)) for r in P['rooms']]
    def room_at(p): return next((i for q, i in rooms if i and inside(q, p)), 0)
    planes, pick = [], []
    def add(kind, o, u, v, step, front, back, cut, room, mask=0, **k):
        o, u, v = (np.array(q, float) for q in (o, u, v)); n = [min(W - 2 * PAD, max(2, round(float(np.linalg.norm(q)) / t / coarse))) for q, t in zip((u, v), step if isinstance(step, tuple) else (step, step))]
        planes.append(dict(o=[round(float(q), 4) for q in o], u=[round(float(q), 4) for q in u], v=[round(float(q), 4) for q in v], n=n, **{'from': front, 'to': back}, cut=cut)); pick.append(dict(kind=kind, room=int(room), mask=mask or (1 << len(sides)) - 1, **k))
    x0, y0, x1, y1 = span()  # floor and ceiling: the whole storey
    inner = P.get('inner') or C.get('inner') or P['outline']
    add('ceiling', [x0, y1, H], [x1 - x0, 0, 0], [0, y0 - y1, 0], .05, .62, 0, False, -1, poly=inner)  # seen from below: u x v points down
    add('floor', [x0, y0, 0], [x1 - x0, 0, 0], [0, y1 - y0, 0], .1, .06, 0, False, -1, poly=inner)
    seen = faces_seen(polys, None, src); done = set()
    for f in seen:
        m, h = polys[f['poly']][1], polys[f['poly']][2]; a, b, n = f['a'], f['b'], f['n']; far = f['far']; l = float(np.hypot(*(b - a)))
        if m.get('glass'):
            if l < .4 or far > 6 or m['id'] in done: continue
            done.add(m['id']); A, B = np.array(m['a'], float), np.array(m['b'], float); d = (B - A) / np.hypot(*(B - A)); s = sorted(float((q - A) @ d) for q in (a, b)); A, B = A + d * s[0], A + d * s[1]
            if n @ np.array([d[1], -d[0]]) < 0: A, B = B, A
            add('frame', [*A, 0], [*(B - A), 0], [0, 0, H], (.025, .05), .07, .07, True, room_at((A + B) / 2 + n * .2), f['mask']); continue
        # the edge runs with the solid on its left: seen from outside, u goes from right to left. Turn it round
        add('wall', [*a, 0], [*(b - a), 0], [0, 0, h], .05 if far < 5 else .07 if far < 10 else .1, .3 if l > .5 else .04, 0, False, room_at((a + b) / 2 + n * .15), f['mask'])
    for f in furniture(level, src):
        far, s, id = f['far'], f['size'], f['id']
        if far > 7.5 or (far > 5.2 and s[2] < 1.2): continue
        step = .035 if far < 3 else .05; X, Y, p = f['ax'] * s[0], f['ay'] * s[1], f['p']; o = f['out'] / max(1e-6, np.hypot(*f['out']))
        def card(c, w, wide, deep, z0, z1):  # upright, through c, along w; looks towards the glass
            n = np.array([w[1], -w[0]]); w = w if n @ o >= 0 else -w; add('card', [*(c - w * wide / 2), z0], [*(w * wide), 0], [0, 0, z1 - z0], step, deep, deep, True, f['office'], f['mask'])
        def flat(z, x, y, up, down, k=1): add('top', [*(p - x * k / 2 - y * k / 2), z], [*(x * k), 0], [*(y * k), 0], step, up, down, True, f['office'], f['mask'])
        if any(id.startswith(b) for b in BOX):
            for w, wide, deep in ((f['ax'], s[0], s[1]), (f['ay'], s[1], s[0])):
                n = np.array([w[1], -w[0]]); n = n if n @ o >= 0 else -n
                if n @ o < .17: continue
                w2 = np.array([-n[1], n[0]]); c = p + n * deep / 2; add('box', [*(c - w2 * wide / 2), 0], [*(w2 * wide), 0], [0, 0, f['top']], step, .03, deep * .95, True, f['office'], f['mask'])
            if s[2] < 1.6: flat(s[2], X, Y, f['top'] - s[2] + .03, .1)
        elif id in SEAT or 'chair' in id or 'sofa' in id:
            card(p, f['ax'], s[0] * 1.02, s[1] / 2, 0, s[2] * 1.01)
            if far < 2.4: card(p, f['ay'], s[1] * 1.02, s[0] / 2, 0, s[2] * 1.01)
            if far < 3.4: flat(SEAT.get(id, .45), X, Y, s[2] - .3, .12)
        elif any(w in id for w in FLAT):
            card(p, f['ax'], s[0] * 1.01, s[1] / 2, 0, f['top'] + .01)
            if far < 3: card(p, f['ay'], s[1] * 1.01, s[0] / 2, 0, f['top'] + .01)
            flat(s[2], X, Y, f['top'] - s[2] + .03, .06)
        else:  # plants, stands, lamps
            w = np.array([-o[1], o[0]]); d = max(s[0], s[1]); card(p, w, d, d / 2, 0, f['top'] * 1.01)
            if far < 4: card(p, o, d, d / 2, 0, f['top'] * 1.01)
    out.mkdir(parents=True, exist_ok=True); (out / f'{level}.json').write_text(json.dumps(planes)); (out / f'{level}.pick.json').write_text(json.dumps(dict(sides=sides, planes=pick)))
    kinds = {}
    for p, q in zip(planes, pick): k = kinds.setdefault(q['kind'], [0, 0]); k[0] += 1; k[1] += p['n'][0] * p['n'][1]
    print(level, 'rectangles', len(planes), 'corners', 4 * len(planes), 'thousand texels', round(sum(k[1] for k in kinds.values()) / 1e3), {k: (v[0], round(v[1] / 1e3)) for k, v in kinds.items()})


def triangles(poly):
    """ear clipping, for the outline of floor and ceiling"""
    p = [tuple(q) for q in ccw(poly)]; out = []; cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    while len(p) > 3:
        for i in range(len(p)):
            a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
            if cross(a, b, c) > 1e-9 and not any(q not in (a, b, c) and cross(a, b, q) >= 0 and cross(b, c, q) >= 0 and cross(c, a, q) >= 0 for q in p): out.append((a, b, c)); p.pop(i); break
        else: raise ValueError('outline')
    return out + [tuple(p)]


class Sheet:
    """places rectangles on a picture: always as low as possible (skyline)"""
    def __init__(self, w): self.w, self.line, self.h = w, [(0, 0, w)], 0  # x, height, width
    def put(self, w, h):
        best = None
        for i, (x, _, _) in enumerate(self.line):
            if x + w > self.w: break
            y = 0; j = i; left = w
            while left > 0: y = max(y, self.line[j][1]); left -= self.line[j][2]; j += 1
            if best is None or y < best[1]: best = (x, y)
        x, y = best; new = []
        for a, b, c in self.line:
            if a + c <= x or a >= x + w: new.append((a, b, c)); continue
            if a < x: new.append((a, b, x - a))
            if a + c > x + w: new.append((x + w, b, a + c - x - w))
        new.append((x, y + h, w)); new.sort(); line = [new[0]]
        for q in new[1:]:
            if q[1] == line[-1][1]: line[-1] = (line[-1][0], q[1], line[-1][2] + q[2])
            else: line.append(q)
        self.line = line; self.h = max(self.h, y + h); return x, y


def grown(rgb, ok, n):
    """texels without a value take the mean of their neighbours, n times"""
    import cv2
    rgb, ok = np.where(ok[..., None], rgb, 0).astype('f4'), ok.astype('f4'); k = np.ones((3, 3), 'f4')
    for _ in range(n):
        s = np.dstack([cv2.filter2D(rgb[..., c], -1, k, borderType=cv2.BORDER_CONSTANT) for c in range(3)]); w = cv2.filter2D(ok, -1, k, borderType=cv2.BORDER_CONSTANT); new = (ok < .5) & (w > .5)
        rgb[new] = s[new] / w[new][:, None]; ok[new] = 1
    return rgb


def spread(v, used):
    """fills what lies between the pictures with the colours around it: the small levels of a texture mix neighbours"""
    import cv2
    steps = [(v * used[..., None], used)]
    while min(steps[-1][1].shape) > 4: steps.append(tuple(cv2.resize(q, (steps[-1][1].shape[1] // 2, steps[-1][1].shape[0] // 2), interpolation=cv2.INTER_AREA) for q in steps[-1]))
    low = steps[-1][0] / np.maximum(steps[-1][1], 1e-4)[..., None]
    for c, w in steps[-2::-1]: big = cv2.resize(low, (w.shape[1], w.shape[0]), interpolation=cv2.INTER_LINEAR); low = np.where(w[..., None] > 0, c / np.maximum(w, 1e-4)[..., None], big)
    return low


def outdoors(ring, o, u, v):
    """does the face of an upright rectangle look at a place outside the outline of its storey?"""
    n = np.cross(u, v); n = n / np.linalg.norm(n)
    return abs(n[2]) < .3 and not inside(ring, (o + (u + v) / 2 + n * .05)[:2])


W, PAD, UNIT, AT = 2048, 2, 400, 2  # AT: metres added so that every coordinate is positive
LARGE = 2000  # m2: a storey of STATUS has 1950
TOP = dict(day=.64, lamps=.4)  # kilonits (day: for a sky of 1 kilonit) of the brightest value; what shines is brighter and stays white


def pack(raw, out, basisu):
    import cv2
    raw, out = pathlib.Path(raw), pathlib.Path(out); out.mkdir(parents=True, exist_ok=True); sheets = {}; levels = {}; blob = b''; tall = [0, 0]
    for level in PLANS:
        if not (raw / f'{level}.bin').is_file(): print(level, 'has no light yet'); continue
        P, K = load(raw / f'{level}.json'), load(raw / f'{level}.pick.json'); b = np.fromfile(raw / f'{level}.bin', '<f4').reshape(-1, 7); at = 0; px = []
        for p in P: n = p['n'][0] * p['n'][1]; px.append(b[at:at + n].reshape(p['n'][1], p['n'][0], 7)); at += n
        assert at == len(b), f'{level}: the light belongs to another list'
        two = [Sheet(W), Sheet(W)]; place = {}; order = sorted(range(len(P)), key=lambda i: (K['planes'][i]['kind'] not in ('ceiling', 'floor'), -P[i]['n'][1], -P[i]['n'][0]))
        keep = [i for i in order if not P[i]['cut'] or px[i][..., 6].max() > .3]  # nothing there
        for i in keep: n = P[i]['n']; place[i] = two[P[i]['cut']].put(n[0] + 2 * PAD, n[1] + 2 * PAD)
        tall = [max(t, s.h) for t, s in zip(tall, two)]; sheets[level] = (P, K, px, place)
        corners, index, groups, ring = [], [], {}, np.array(load(f'data/plan/{level}.json')['outline'], float)
        def corner(p, i, a, b, bare=0): x, y = place[i]; n = P[i]['n']; corners.append((p[0], p[1], p[2], x + PAD + a * n[0], y + PAD + b * n[1], K['planes'][i]['room'] & 255, int(P[i]['cut']), K['planes'][i]['mask'], bare)); return len(corners) - 1
        for i in sorted(keep, key=lambda i: (P[i]['cut'], K['planes'][i]['mask'])):
            p, k = P[i], K['planes'][i]; o, u, v = (np.array(p[q]) for q in 'ouv'); new = []
            if 'poly' in k:
                for t in triangles(k['poly']):
                    t = t if k['kind'] == 'floor' else t[::-1]; new += [corner((x, y, o[2]), i, (np.array([x, y, o[2]]) - o) @ u / (u @ u), (np.array([x, y, o[2]]) - o) @ v / (v @ v)) for x, y in t]
            else:
                bare = not p['cut'] and outdoors(ring, o, u, v)  # the outer side of a wall: the facade has it already, and here it would stand in front of the panes. A storey with a front of its own (first floor of STATUS: a terrace): columns without a pane in front of them
                if bare and FRONT.get(level) != level: continue
                c = [corner(o + u * a + v * b, i, a, b, int(bare)) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]; new = [c[0], c[1], c[2], c[0], c[2], c[3]]
            groups.setdefault((p['cut'], k['mask']), []).extend(new)
        for key in sorted(groups): index.append([int(key[0]), key[1], sum(q[3] for q in index), len(groups[key])])
        levels[level] = dict(corners=len(corners), sides=K['sides'], groups=index, _c=corners, _i=[i for key in sorted(groups) for i in groups[key]])
        print(level, len(corners), 'corners', sum(len(g) for g in groups.values()) // 3, 'triangles', len(index), 'groups, heights', [s.h for s in two])
    tall = [(t + 7) // 8 * 8 for t in tall]; files = {}  # the pictures of the day have half the size and are made of blocks of four
    for name, cut in (('walls', 0), ('things', 1)):
        for light, c in (('day', 0), ('lamps', 3)):
            pics = []
            for level, (P, K, px, place) in sheets.items():
                rgb = np.zeros((tall[cut], W, 3), 'f4'); a = np.zeros((tall[cut], W), 'f4'); used = np.zeros((tall[cut], W), 'f4')
                for i, (x, y) in place.items():
                    if P[i]['cut'] != bool(cut): continue
                    q = px[i]; h, w = q.shape[:2]; ok = q[..., 6] > 0; full = np.pad(q[..., c:c + 3], ((PAD, PAD), (PAD, PAD), (0, 0)), mode='edge'); ok = np.pad(ok, PAD, mode='edge')
                    rgb[y:y + h + 2 * PAD, x:x + w + 2 * PAD] = grown(full, ok, 6 if not cut else 4); a[y + PAD:y + PAD + h, x + PAD:x + PAD + w] = q[..., 6]; used[y:y + h + 2 * PAD, x:x + w + 2 * PAD] = 1
                v = spread(np.sqrt(np.clip(rgb / TOP[light], 0, 1)), used); im = np.dstack([v[..., ::-1], a]) if cut else v[..., ::-1]
                if light == 'day': im = cv2.resize(im, (W // 2, tall[cut] // 2), interpolation=cv2.INTER_AREA)
                f = raw / f'{name}_{light}_{level}.png'; cv2.imwrite(str(f), (im * 255 + .5).astype('u1')); pics.append(f)
            files[f'{name}_{light}'] = pics
    return levels, files, tall


def finish(raw, out, basisu, only=None):
    """pictures -> KTX2 arrays, one layer per storey (lamps: UASTC, eight bits per texel on the graphics card; the day, which shows only faintly through mirroring glass: ETC1S, a third of the download, but one coarse colour for four by four texels, which made a mosaic of dark walls at night); corners -> rooms.bin, eight numbers of 16 bits each: place, office, place in the picture, sides of the house that see it, 0; triangles"""
    import cv2, subprocess
    levels, files, tall = pack(raw, out, basisu); out = pathlib.Path(out); jobs = []
    for name in ('walls_lamps', 'things_lamps'):  # .lo: half the size, what every phone shows first and a weak one for good
        files[name + '.lo'] = small = []
        for f in files[name]: im = cv2.imread(str(f), cv2.IMREAD_UNCHANGED); small.append(f.with_name(f.stem + '.lo.png')); cv2.imwrite(str(small[-1]), cv2.resize(im, (im.shape[1] // 2, im.shape[0] // 2), interpolation=cv2.INTER_AREA))
    for name, pics in files.items():
        if only and name not in only: continue
        cut = name.startswith('things'); how = ['-uastc', '-uastc_level', '1', '-uastc_rdo_l', '3', '-uastc_rdo_d', '4096', '-ktx2_zstandard_level', '18'] if name.endswith('lamps') else ['-etc1s', '-q', '255', '-comp_level', '1']
        jobs.append((name, subprocess.Popen([basisu, '-ktx2', *how, '-linear', '-tex_type', '2darray', '-mipmap', '-mip_clamp', '-mip_smallest', '64', '-max_threads', '2', '-force_alpha' if cut else '-no_alpha', *[a for f in pics for a in ('-file', str(f))], '-output_file', str(out / f'{name}.ktx2')], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
    for name, j in jobs:
        text = j.communicate()[0]
        if j.returncode: sys.exit(text[-3000:])
        print(name, round((out / f'{name}.ktx2').stat().st_size / 1e6, 2), 'MB')
    blob = bytearray(); info = {}
    for layer, (level, l) in enumerate(levels.items()):
        c = l.pop('_c'); i = np.array(l.pop('_i'), '<u2'); assert len(c) < 65536
        v = np.array(c); a = np.zeros((len(c), 8), '<u2'); a[:, :3] = np.round((v[:, :3] + AT) * UNIT); a[:, 3] = v[:, 5]; a[:, 6] = v[:, 7]; a[:, 7] = v[:, 8]
        a[:, 4:6] = np.round(np.clip(v[:, 3:5] / np.stack([np.full(len(v), W), np.where(v[:, 6] > 0, tall[1], tall[0])], 1), 0, 1) * 65535)
        info[level] = dict(layer=layer, corners=[len(blob), len(c)], **{k: l[k] for k in ('sides', 'groups')}); blob += a.tobytes(); info[level]['index'] = [len(blob), len(i)]; blob += i.tobytes(); blob += b'\0' * (-len(blob) % 4)
    (out / 'rooms.bin').write_bytes(blob); (out / 'rooms.json').write_text(json.dumps(dict(schema=1, unit=1 / UNIT, at=AT, size=[W, *tall], top=TOP, levels=info), separators=(',', ':'))); print('rooms.bin', round(len(blob) / 1e3), 'kB')


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('what', choices=['plan', 'pack']); a.add_argument('levels', nargs='*'); a.add_argument('--raw'); a.add_argument('--out', required=True); a.add_argument('--basisu', default='basisu'); a.add_argument('--only', nargs='*', help='pack: names of pictures'); a = a.parse_args()
    if a.what == 'plan':
        for l in a.levels or PLANS: plan(l, pathlib.Path(a.out))
    else: finish(a.raw, a.out, a.basisu, a.only)
