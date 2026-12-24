#!/usr/bin/env python3
"""Contact sheet from single-view boards: node matview.mjs --mats ... --views ball --w 420 --h 340 --out DIR, then contact.py DIR out.jpg [columns]"""
import sys, glob, os
import cv2, numpy as np
d, out = sys.argv[1:3]; n = int(sys.argv[3]) if len(sys.argv) > 3 else 8; F = sorted(glob.glob(d + "/*.jpg")); I = []
for f in F:
    a = cv2.imread(f); a = cv2.resize(a, (300, 243), interpolation=cv2.INTER_AREA); b = np.full((22, 300, 3), 28, np.uint8); cv2.putText(b, os.path.basename(f)[:-4], (6, 16), cv2.FONT_HERSHEY_SIMPLEX, .46, (235, 235, 235), 1, cv2.LINE_AA); I.append(np.vstack([a, b]))
while len(I) % n: I.append(np.zeros_like(I[0]))
cv2.imwrite(out, np.vstack([np.hstack(I[k:k + n]) for k in range(0, len(I), n)]), [1, 90]); print(out, len(F))
