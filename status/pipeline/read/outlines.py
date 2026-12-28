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
    z = min(max(30 / max(h, 1), 3.0), 9.0, 9000 / max(W, H))
    w, hh = round(W * z), round(H * z)
    im = np.zeros((hh, w), np.uint8)
    pix = lambda p: np.round(np.stack([np.asarray(p, float)[:, 0] * z, (H - np.asarray(p, float)[:, 1]) * z], 1) * 16).astype(np.int32)
    for i, *_ in F:
        cv2.fillPoly(im, [pix(r) for r in D.fills[i]["rings"]], 1, cv2.LINE_8, 4)
    if strokes:
        for i, a, b, c, d in L:
            p, q = pix([(a, b), (c, d)]).tolist()
            cv2.line(im, p, q, 1, max(2, round(D.styles[D.lines[i][4]]["width"] * z)), cv2.LINE_8, 4)
    shapes_ = im > 0
    text = _text_only(page, z, (w, hh))
    ink = shapes_ | text
    R = ocr.rows(ink, max(2.0, .08 * h * z))
    own = _touching(R.lab, shapes_)
    R.rows = [r for r in R.rows if own[r.ids].any()]
    n = sum(r.sure for r in R.rows)
    if n < 3:
        return None
    if not opt.get("ocr", True) or not ocr.available():
        return "letters are drawn as shapes and no OCR is installed: names and numbers in them are not read"
    got = ocr.read(1 - ink.astype(np.float32), [R])
    bare = lambda s: re.sub(r"[^\w]", "", s)
    new, taken, mask = [], set(), np.zeros(len(R.st), bool)
    for _, r, t in got:
        mask[r.ids] = True
        if not t:                                         # part of the text before
            continue
        x0, y0, x1, y1 = t["box"][0] / z, H - t["box"][3] / z, t["box"][2] / z, H - t["box"][1] / z
        inside = [k for k, q in enumerate(D.texts) if x0 - .3 * h < q["at"][0] < x1 + .3 * h and y0 - .3 * h < q["at"][1] < y1 + .3 * h]
        s = t["s"]
        for k in inside:                                  # digits that are real text are right, whatever OCR says
            a = bare(D.texts[k]["s"])
            if a.isdigit() and a not in bare(s):
                m = re.search(r"\d+", s)
                s = s.replace(m.group(), a, 1) if m else (s + " " + a if words.RTL.search(s) else a + " " + s)
        if any(len(bare(D.texts[k]["s"])) > len(bare(s)) for k in inside):
            continue
        taken |= set(inside)
        mask[r.ids] = True
        new.append({"s": s, "at": ((x0 + x1) / 2, (y0 + y1) / 2), "h": r.h / z, "rot": t["rot"], "box": (x0, y0, x1, y1), "conf": t["conf"]})
    if not new:
        return None
    D.texts = [t for k, t in enumerate(D.texts) if k not in taken] + new
    mask = np.append(mask, False)[R.lab]
    hit = lambda x, y: mask[min(hh - 1, max(0, int((H - y) * z))), min(w - 1, max(0, int(x * z)))]

    def of_text(ring):                                    # a point of the outline is always ink, its middle often is not
        q = np.array(ring, float)[:: max(1, len(ring) // 8)]
        return np.mean([hit(x, y) for x, y in q * .9 + np.array(ring, float).mean(0) * .1] + [hit(x, y) for x, y in q]) > .4
    gone = {i for i, *_ in F if of_text(D.fills[i]["rings"][0])}
    D.fills = [f for i, f in enumerate(D.fills) if i not in gone]
    if strokes:
        out = {i for i, a, b, c, d in L if hit((a + c) / 2, (b + d) / 2)}
        D.lines = [l for i, l in enumerate(D.lines) if i not in out]
    return f"{len(new)} texts are drawn as shapes and were read by OCR"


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
