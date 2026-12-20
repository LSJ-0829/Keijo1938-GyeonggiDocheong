"""도면 선분 추출: 배경 대비 어두운 화소의 가로/세로 연속 구간(희미한 선 포함).
사용: python lines.py IMG x0 y0 x1 y1 h|v [minlen=8] [thr=18] [gap=2] > out.json
출력: [{"pos": 중심(가로선이면 y, 세로선이면 x, 소수), "a": 시작, "b": 끝, "w": 두께(px), "dark": 평균 어둡기}]
"""
import json
import sys

import numpy as np
from PIL import Image, ImageFilter

img, x0, y0, x1, y1, d = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6]
minlen = int(sys.argv[7]) if len(sys.argv) > 7 else 8
thr = float(sys.argv[8]) if len(sys.argv) > 8 else 18
gap = int(sys.argv[9]) if len(sys.argv) > 9 else 2

im = Image.open(img).convert("L")
bg = np.asarray(im.filter(ImageFilter.MedianFilter(15)), dtype=np.float32)   # 종이 바탕(선 굵기 < 7 px)
a = np.asarray(im, dtype=np.float32)
dk = np.clip(bg - a, 0, None)[y0:y1, x0:x1]
if d == "v":
    dk = dk.T                      # 세로선 = 전치한 가로선
H, W = dk.shape
mask = dk > thr

# 행마다 구간(짧은 틈 gap 허용)
runs = []                          # (row, a, b, darksum)
for r in range(H):
    m = mask[r]
    c = 0
    while c < W:
        if not m[c]:
            c += 1
            continue
        s, e, holes = c, c, 0
        while e + 1 < W and (m[e + 1] or (e + 2 < W and any(m[e + 2:e + 2 + gap]))):
            e += 1
        if e - s + 1 >= minlen:
            runs.append((r, s, e, float(dk[r, s:e + 1].mean())))
        c = e + 1

# 이웃 행에서 겹치는 구간을 한 선으로 묶음(선 두께 1–4 px, 기울기 ±1 px)
runs.sort()
lines = []
for r, s, e, dm in runs:
    hit = None
    for L in lines:
        if L["r1"] >= r - 1 and L["r1"] < r and min(e, L["b"]) - max(s, L["a"]) > 0.6 * min(e - s, L["b"] - L["a"]):
            hit = L
            break
    if hit is None:
        lines.append(dict(r0=r, r1=r, a=s, b=e, ws=[(r, dm * (e - s + 1))], dsum=dm))
    else:
        hit["r1"] = r
        hit["a"], hit["b"] = min(hit["a"], s), max(hit["b"], e)
        hit["ws"].append((r, dm * (e - s + 1)))
        hit["dsum"] = max(hit["dsum"], dm)

out = []
for L in lines:
    if L["r1"] - L["r0"] > 5:      # 너무 두꺼우면 면(칠)이지 선이 아님
        continue
    wsum = sum(w for _, w in L["ws"])
    pos = sum(r * w for r, w in L["ws"]) / wsum
    off = y0 if d == "h" else x0
    off2 = x0 if d == "h" else y0
    out.append(dict(pos=round(pos + off, 2), a=L["a"] + off2, b=L["b"] + off2, w=L["r1"] - L["r0"] + 1, dark=round(L["dsum"], 1)))
out.sort(key=lambda o: (o["pos"], o["a"]))
json.dump(out, sys.stdout, ensure_ascii=False)
