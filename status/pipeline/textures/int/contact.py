#!/usr/bin/env python3
"""Contact sheet of the interior materials from the boards of matview.mjs. usage: contact.py --boards DIR --out sheet.png [--view 0] [--cols 10] [--w 300]
view = which of the six pictures of a board: 0 plane + wall + sphere + box, 1 grazing, 2 far, 3 frontal, 4 close-up, 5 sphere (floors: from above)."""
import json, sys
from pathlib import Path
import cv2, numpy as np
A = dict(zip(sys.argv[1::2], sys.argv[2::2])); B = Path(A["--boards"]); V = int(A.get("--view", 0)); C = int(A.get("--cols", 10)); W = int(A.get("--w", 300))
M = json.loads((Path(__file__).resolve().parents[3] / "data/materials.d/textures_int.json").read_text()); cells = []
for k in (k for k in M if k[0] != "_"):
    f = B / f"{k}.png"
    if not f.exists(): print("missing", k); continue
    im = cv2.imread(str(f)); h, w = im.shape[0] // 2, im.shape[1] // 3; c = im[(V // 3) * h:(V // 3 + 1) * h - 2, (V % 3) * w:(V % 3 + 1) * w - 2]; hc = round(W * .857); q = max(W / c.shape[1], hc / c.shape[0]); c = cv2.resize(c, None, fx=q, fy=q, interpolation=cv2.INTER_AREA); y, x = (c.shape[0] - hc) // 2, (c.shape[1] - W) // 2; c = c[y:y + hc, x:x + W]
    bar = np.full((20, W, 3), 32, np.uint8); cv2.putText(bar, k, (5, 14), cv2.FONT_HERSHEY_SIMPLEX, .42, (235, 235, 235), 1, cv2.LINE_AA); cells.append(np.vstack([c, bar]))
cells += [np.full_like(cells[0], 32)] * (-len(cells) % C)
cv2.imwrite(A["--out"], np.vstack([np.hstack(cells[i:i + C]) for i in range(0, len(cells), C)])); print(A["--out"], len(cells))
