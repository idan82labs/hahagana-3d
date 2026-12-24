#!/usr/bin/env python3
"""Contact sheet from single-view boards, in the order of the material table:
node matview.mjs --mats $(python3 contact.py --ids) --views ball --w 420 --h 340 --out DIR; python3 contact.py DIR out.jpg [columns]"""
import os, sys
import cv2, numpy as np
from materials import M
if sys.argv[1:2] == ["--ids"]: print(",".join(M)); sys.exit()
d, out = sys.argv[1:3]; n = int(sys.argv[3]) if len(sys.argv) > 3 else 8; I = []
for i in M:
    f = f"{d}/{i}.jpg"
    if not os.path.exists(f): print("missing", i); continue
    a = cv2.resize(cv2.imread(f), (300, 243), interpolation=cv2.INTER_AREA); b = np.full((22, 300, 3), 28, np.uint8); cv2.putText(b, i, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, .46, (235, 235, 235), 1, cv2.LINE_AA); I.append(np.vstack([a, b]))
c = len(I)
while len(I) % n: I.append(np.full_like(I[0], 28))
cv2.imwrite(out, np.vstack([np.hstack(I[k:k + n]) for k in range(0, len(I), n)]), [1, 90]); print(out, c)
