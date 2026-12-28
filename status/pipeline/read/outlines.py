"""Letters that a vector file draws as shapes (fonts turned into outlines, CAD stroke fonts): found, read by OCR, taken out.

Everything small of the page and its real text are painted on a white sheet of their own; rows of letters are read there.
Real text beside such letters (often only the numbers are real) becomes part of the row."""
import re

import cv2
import numpy as np
import pymupdf

import ocr
import words
from drawing import luma


def read(page, D, opt):
    """adds texts to D and takes their shapes out of its fills and lines -> note for the report, or None. `page` is not turned"""
    W, H = D.size
    small = .03 * max(W, H)
    F = []
    for i, f in enumerate(D.fills):
        c = D.styles[f["style"]]
        if f.get("hatch") or c["layer"] == "picture" or not c["fill"] or luma(c["fill"]) > .55:
            continue
        r = np.array(f["rings"][0], float)
        x0, y0, x1, y1 = *r.min(0), *r.max(0)
        if max(x1 - x0, y1 - y0) < small and max(x1 - x0, y1 - y0) > .0012 * max(W, H):
            F.append((i, x0, y0, x1, y1))
    L = [(i, *l[:4]) for i, l in enumerate(D.lines) if D.styles[l[4]]["layer"] != "picture" and abs(l[2] - l[0]) + abs(l[3] - l[1]) < .5 * small]
    strokes = len(L) > 150 and len(D.texts) < 15          # a page nearly without text: its letters may be strokes
    if len(F) < 12 and not strokes:
        return None
    h = float(np.median([max(b - a, d - c) for _, a, c, b, d in F])) if len(F) >= 12 else 7.0
    P = None
    if strokes:                                            # every drawing by itself, upright and as large as its letters need
        import parts
        P = parts.places(D)
    if P is None:
        z = min(max(30 / max(h, 1), 3.0), 9.0, 9000 / max(W, H))
        jobs = [(F, L if strokes else [], 0.0, (0.0, 0.0, W, H), z)]
    else:
        near, cell, turn = P
        at = lambda x, y: int(near[min(near.shape[0] - 1, max(0, int(y / cell))), min(near.shape[1] - 1, max(0, int(x / cell)))])
        fo, lo = [at((a + b) / 2, (c + d) / 2) for _, a, c, b, d in F], [at((a + c) / 2, (b + d) / 2) for _, a, b, c, d in L]
        jobs = []
        for k in [0, *turn]:
            f, l = [q for q, o in zip(F, fo) if o == k], [q for q, o in zip(L, lo) if o == k]
            if len(f) + len(l) < 12:
                continue
            a = np.radians(-turn.get(k, 0.0))
            R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
            q = np.array([p for _, x0, y0, x1, y1 in f + l for p in ((x0, y0), (x1, y1))], float) @ R.T
            (x0, y0), (x1, y1) = q.min(0) - 4, q.max(0) + 4
            jobs.append((f, l, turn.get(k, 0.0), (x0, y0, x1, y1), min(5.6, 9000 / max(x1 - x0, y1 - y0))))
    new, taken, gone, out, missed = [], set(), set(), set(), False
    for f, l, turn_, box, z in jobs:
        r = _read(page, D, opt, f, l, turn_, box, z, h, plain=P is None)
        if r is None:
            continue
        if isinstance(r, str):
            missed = r
            continue
        new += r[0]
        taken |= r[1]
        gone |= r[2]
        out |= r[3]
    if not new:
        return missed or None
    D.texts = [t for k, t in enumerate(D.texts) if k not in taken] + new
    D.fills = [f for i, f in enumerate(D.fills) if i not in gone]
    if out:
        D.lines = [l for i, l in enumerate(D.lines) if i not in out]
    return f"{len(new)} texts are drawn as shapes and were read by OCR"


def _read(page, D, opt, F, L, turn, box, z, h, plain):
    """the letters of one place of the page, turned upright -> (texts, numbers of the real texts they replace, of fills, of lines that are letters), None, or what is missing"""
    a = np.radians(-turn)
    R0 = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    X0, Y0, X1, Y1 = box
    w, hh = round((X1 - X0) * z), round((Y1 - Y0) * z)
    im = np.zeros((hh, w), np.uint8)

    def flat(p):
        p = np.asarray(p, float).reshape(-1, 2) @ R0.T
        return np.stack([(p[:, 0] - X0) * z, (Y1 - p[:, 1]) * z], 1)
    pix = lambda p: np.round(flat(p) * 16).astype(np.int32)
    back = lambda x, y: (np.array([x / z + X0, Y1 - y / z]) @ R0)
    for i, *_ in F:
        cv2.fillPoly(im, [pix(r) for r in D.fills[i]["rings"]], 1, cv2.LINE_8, 4)
    for i, a, b, c, d in L:
        p, q = pix([(a, b), (c, d)]).tolist()
        cv2.line(im, p, q, 1, max(2, round(D.styles[D.lines[i][4]]["width"] * z)), cv2.LINE_8, 4)
    shapes_ = im > 0
    ink = shapes_ | _text_only(page, z, (w, hh)) if plain else shapes_
    R = ocr.rows(ink, max(2.0, .08 * h * z) if plain else 2.0)
    own = _touching(R.lab, shapes_)
    R.rows = [r for r in R.rows if own[r.ids].any()]
    if not plain:                                         # a title is larger than everything else and stands alone: it is looked at, too
        usual = float(np.median([r.h for r in R.rows if r.sure] or [1e9]))
        for r in R.rows:
            if len(r.ids) >= 4 and r.turns == [0] and 1.25 * usual < r.h < 6 * usual and r.box[2] - r.box[0] > 1.6 * r.h:
                r.sure = True
        for r in R.rows:                                  # letters of a plotter are thinner than any printed ones: strokes of a tenth of their height are read best
            k = int(round(.055 * r.h)) if r.h > 36 else 0      # (small figures run together: 5 becomes S)
            if k:
                x0, y0, x1, y1 = max(0, r.box[0] - k), max(0, r.box[1] - k), r.box[2] + k, r.box[3] + k
                q = R.lab[y0:y1, x0:x1]
                fat = (cv2.dilate(np.isin(q, r.ids).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k + 1, k + 1))) > 0) & (q == 0)
                q[fat] = r.ids[0]
                ink[y0:y1, x0:x1] |= fat
    if sum(r.sure for r in R.rows) < (3 if plain else 1):
        return None
    if not opt.get("ocr", True) or not ocr.available():
        return "letters are drawn as shapes and no OCR is installed: names and numbers in them are not read"
    got = ocr.read(1 - ink.astype(np.float32), [R])
    if not plain:
        got += _titles(1 - ink.astype(np.float32), R, {id(r) for _, r, _ in got})
    bare = lambda s: re.sub(r"[^\w]", "", s)
    new, taken, mask = [], set(), np.zeros(len(R.st), bool)
    for _, r, t in got:
        mask[r.ids] = True
        if not t:                                         # part of the text before
            continue
        c = np.array([back(x, y) for x in (t["box"][0], t["box"][2]) for y in (t["box"][1], t["box"][3])])
        (x0, y0), (x1, y1) = c.min(0), c.max(0)
        inside = [k for k, q in enumerate(D.texts) if x0 - .3 * h < q["at"][0] < x1 + .3 * h and y0 - .3 * h < q["at"][1] < y1 + .3 * h]
        s = t["s"]
        if not plain:
            s = re.sub(r"^[{\[(|](?=\d{2,3}$)", "1", s)
        if not plain and re.fullmatch(r"[\dSOlIB|.,]{2,7}", s) and re.search(r"\d", s):
            s = s.translate(str.maketrans("SOlI|B", "501118"))
        for k in inside:                                  # digits that are real text are right, whatever OCR says
            a = bare(D.texts[k]["s"])
            if a.isdigit() and a not in bare(s):
                m = re.search(r"\d+", s)
                s = s.replace(m.group(), a, 1) if m else (s + " " + a if words.RTL.search(s) else a + " " + s)
        if any(len(bare(D.texts[k]["s"])) > len(bare(s)) for k in inside):
            continue
        taken |= set(inside)
        new.append({"s": s, "at": (float(x0 + x1) / 2, float(y0 + y1) / 2), "h": r.h / z, "rot": (t["rot"] + turn) % 360 if turn else t["rot"], "box": (float(x0), float(y0), float(x1), float(y1)), "conf": t["conf"]})
    if not new:
        return None
    mask = np.append(mask, False)[R.lab]

    def hit(p):
        q = flat(p).astype(int)
        return mask[np.clip(q[:, 1], 0, hh - 1), np.clip(q[:, 0], 0, w - 1)]

    def of_text(ring):                                    # a point of the outline is always ink, its middle often is not
        q = np.array(ring, float)[:: max(1, len(ring) // 8)]
        return np.mean(np.concatenate([hit(q * .9 + np.array(ring, float).mean(0) * .1), hit(q)])) > .4
    gone = {i for i, *_ in F if of_text(D.fills[i]["rings"][0])}
    out = {i for (i, *_), k in zip(L, hit([((a + c) / 2, (b + d) / 2) for _, a, b, c, d in L]).tolist() if L else ()) if k}
    return new, taken, gone, out


def _titles(g, R, have):
    """large rows that were not understood among the many others, once more each by itself: what they say decides which storey the drawing is"""
    import titles
    big = sorted((r for r in R.rows if r.sure and id(r) not in have and len(r.ids) >= 4 and r.turns == [0]), key=lambda r: -r.h)[:14]
    out = []
    for r in big:
        im = cv2.copyMakeBorder(ocr._crop(g, R.lab, r, 0), 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255)
        s, c = ocr._line([(q[0], q[2], q[4], q[5]) for q in ocr._run(im, ocr.available(), 7)])
        if c > .75 and len(s) > 3 and (titles.kind(s) or titles.floors(s)):
            out.append((R, r, {"s": s, "box": r.box, "h": float(r.h), "rot": 0.0, "conf": round(min(1.0, c), 2)}))
    return out


def _touching(lab, mask):
    own = np.zeros(int(lab.max()) + 1, bool)
    own[np.unique(lab[mask])] = True
    own[0] = False
    return own


def _text_only(page, z, size):
    """the real text of a page alone, as a mask"""
    d = pymupdf.open()
    d.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
    p = d[0]
    p.set_rotation(0)
    p.add_redact_annot(p.rect)
    p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_REMOVE, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED, text=pymupdf.PDF_REDACT_TEXT_NONE)
    m = p.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY, alpha=False)
    a = np.frombuffer(m.samples, np.uint8).reshape(m.h, m.w) < 150
    out = np.zeros((size[1], size[0]), bool)
    h, w = min(out.shape[0], a.shape[0]), min(out.shape[1], a.shape[1])
    out[:h, :w] = a[:h, :w]
    return out
