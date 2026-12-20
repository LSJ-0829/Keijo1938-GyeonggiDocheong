"""어둡기 단면: 띠(가로 x0–x1) 평균을 행마다(h) 또는 세로 띠 평균을 열마다(v) 구해 봉우리(선)를 찾는다.
사용: python prof.py IMG h x0 x1 y0 y1 [prom=10]   → 가로선 높이(y)
      python prof.py IMG v y0 y1 x0 x1 [prom=10]   → 세로선 위치(x)
"""
import sys

import numpy as np
from PIL import Image, ImageFilter

img, d = sys.argv[1], sys.argv[2]
a0, a1, b0, b1 = map(int, sys.argv[3:7])
prom = float(sys.argv[7]) if len(sys.argv) > 7 else 10
im = Image.open(img).convert("L")
bg = np.asarray(im.filter(ImageFilter.MedianFilter(15)), dtype=np.float32)
dk = np.clip(bg - np.asarray(im, dtype=np.float32), 0, None)
if d == "h":
    p = dk[b0:b1, a0:a1].mean(axis=1)
    off = b0
else:
    p = dk[a0:a1, b0:b1].mean(axis=0)
    off = b0
out = []
for i in range(1, len(p) - 1):
    if p[i] >= p[i - 1] and p[i] > p[i + 1] and p[i] >= prom:
        # 무게중심(봉우리 ±1)
        w = p[i - 1:i + 2]
        c = i + (w[2] - w[0]) / (2 * (2 * w[1] - w[0] - w[2]) + 1e-9)
        out.append((c + off, p[i]))
for c, v in out:
    print(f"{c:8.2f} {v:6.1f}")
