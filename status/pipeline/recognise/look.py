"""look - draws what the recogniser found over the sheet (for the report and for the eye)."""
import cv2
import numpy as np

from geom import Frame, polys


class Canvas:
    def __init__(s, x0, y0, x1, y1, ppm=30, img=None):
        s.o, s.k = (x0, y1), ppm
        s.im = img if img is not None else np.full((int((y1 - y0) * ppm), int((x1 - x0) * ppm), 3), 255, np.uint8)

    def px(s, p):
        return np.round(((np.asarray(p, float).reshape(-1, 2) - s.o) * (s.k, -s.k) - .5) * 16).astype(np.int32)

    def fill(s, g, color, alpha=1.0):
        im = s.im if alpha == 1 else s.im.copy()
        for p in polys(g):
            cv2.fillPoly(im, [s.px(np.asarray(r.coords)[:, :2]) for r in (p.exterior, *p.interiors)], color, cv2.LINE_AA, 4)
        if alpha < 1:
            s.im = cv2.addWeighted(im, alpha, s.im, 1 - alpha, 0)

    def edge(s, g, color, w=1):
        for p in polys(g):
            for r in (p.exterior, *p.interiors):
                cv2.polylines(s.im, [s.px(np.asarray(r.coords)[:, :2])], True, color, w, cv2.LINE_AA, 4)

    def line(s, a, b, color, w=1):
        p = s.px([a, b])
        cv2.line(s.im, tuple(map(int, p[0])), tuple(map(int, p[1])), color, w, cv2.LINE_AA, 4)

    def segs(s, E, color, w=1):
        if len(E):
            P = np.stack([s.px(E[:, :2]), s.px(E[:, 2:4])], 1)
            cv2.polylines(s.im, list(P), False, color, w, cv2.LINE_AA, 4)

    def arc(s, c, r, a0, a1, color, w=1):
        t = np.radians(np.linspace(a0, a1, max(4, int(abs(a1 - a0) / 6))))
        cv2.polylines(s.im, [s.px(np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)], 1))], False, color, w, cv2.LINE_AA, 4)

    def dot(s, p, r, color, w=-1):
        q = s.px([p])[0]
        cv2.circle(s.im, tuple(map(int, q)), int(r * s.k * 16), color, w, cv2.LINE_AA, 4)

    def text(s, p, t, color=(0, 0, 0), h=.4, w=1):
        q = s.px([p])[0] // 16
        cv2.putText(s.im, t, tuple(map(int, q)), cv2.FONT_HERSHEY_SIMPLEX, h, color, w, cv2.LINE_AA)

    def save(s, path):
        cv2.imwrite(str(path), s.im)
