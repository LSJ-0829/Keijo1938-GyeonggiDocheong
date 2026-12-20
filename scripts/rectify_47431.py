"""47431(角家詳細 1:20) 각 부분을 기울기·켜 보정으로 펴서 m 격자 위에 그린다(v3.9 날개 판독 도구).
시트가 0.29° 기울고 사다리꼴로 찌그러져 있어 벽돌 켜(0.0697 m)로 편 식을 쓴다. 값은 calib.json 의 wing_detail 과 같다.
python scripts/rectify_47431.py PIECE u0 u1 z0 z1 SCALE(px/m) STEP(m) OUT.png
PIECE: elev(u = 날개 중심 기준 X) | sec(u = 벽 바깥면 기준 Y, + = 안) | para | ped | A | side | Bpl | plan
"""
import os, sys, glob
import numpy as np
from PIL import Image, ImageDraw, ImageOps
BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")
D = os.path.join(ROOT, 'data', 'buildings', '30_경기도청', 'drawings_nara') + os.sep
C = 0.0697
KH = 108.24
y0x = lambda x: 1719.12 - (x - 262.5) * 0.002717
kz = lambda x: (7.4474 + (x - 262.5) * 3.14e-5) / C          # px/m
# 단면 벽 바깥면 선: (y, x) 점들(직선 보간/외삽)
SECW = np.array([(380, 1173.9), (640, 1175.8), (940, 1177.84), (1410, 1180.86), (1620, 1181.82), (1795, 1181.9)], float)
def to_px(piece, u, z):
    """(u, z) m 배열 → 원본 (x, y)"""
    if piece == 'elev':
        x = 593.86 + KH * u
        for _ in range(4):
            y = y0x(x) - z * kz(x); x = 593.86 + 0.0051 * (y - 1000) + KH * u
        return x, y
    if piece == 'sec':
        y = 1712.9 + 0.0 * z - z * 106.9                      # 2층·지붕 켜(y0 1712.88, 106.94) — 아래층은 따로
        for _ in range(3):
            # 1층 아래(켜 13..20 y0 1716.25), 2층 바닥(66..83 y0 1713.45), 2층 위(124..137 1712.88): 켜 → y 조각 보간
            zn = np.array([0.0, 16.5 * C, 74.5 * C, 130.5 * C, 180 * C]); yn = np.array([1716.4, 1716.25 - 16.5 * 7.5562, 1713.45 - 74.5 * 7.4427, 1712.88 - 130.5 * 7.4535, 1712.88 - 180 * 7.4535])
            y = np.interp(z, zn, yn)
            y = np.where(z > zn[-1], yn[-1] - (z - zn[-1]) * 106.94, y)
        xw = np.interp(y, SECW[:, 0], SECW[:, 1])
        return xw + KH * u, y
    if piece in PCS:
        xw, yb, zb, lean = PCS[piece]
        y = yb - (z - zb) * 106.95
        return xw + lean * (y - yb) + KH * u, y
    raise SystemExit(piece)
# 따로 그린 단면: (벽 바깥면 x @ 기준 y, 기준 y, 기준 z, 기울기)
PCS = {
    'para': (141.3, 439.0, 9.68, 0.005),
    'ped':  (291.0, 390.0, 10.0, 0.005),
    'A':    (1096.0, 366.0, 12.7, 0.010),
    'side': (1095.0, 1200.0, 4.9, 0.005),
}
def rect(piece, u0, u1, z0, z1, S):
    f = [p for p in glob.glob(D + '*.jpg') if '47431' in p][0]
    im = np.asarray(Image.open(f).convert('L'), dtype=np.float32)
    W, H = int(round((u1 - u0) * S)), int(round((z1 - z0) * S))
    U, Z = np.meshgrid(u0 + (np.arange(W) + .5) / S, z1 - (np.arange(H) + .5) / S)
    x, y = to_px(piece, U, Z)
    x = np.clip(x, 1, im.shape[1] - 3); y = np.clip(y, 1, im.shape[0] - 3)
    # bicubic(Catmull-Rom)
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int); fx, fy = x - xi, y - yi
    def w(t): return (-.5*t+t*t-.5*t**3, 1-2.5*t*t+1.5*t**3, .5*t+2*t*t-1.5*t**3, -.5*t*t+.5*t**3)
    wx, wy = w(fx), w(fy); out = np.zeros_like(x)
    for j in range(4):
        row = sum(wx[i] * im[yi + j - 1, np.clip(xi + i - 1, 0, im.shape[1]-1)] for i in range(4)); out += wy[j] * row
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
def draw(im, u0, u1, z0, z1, S, st, out, grid=True):
    im = ImageOps.autocontrast(im, cutoff=0.5).convert('RGB'); d = ImageDraw.Draw(im, 'RGBA')
    W, H = im.size; dec = 3 if st < 0.0999 and abs(st * 100 - round(st * 100)) > 1e-6 else 2
    k = int(np.ceil(u0 / st - 1e-9))
    while k * st < u1:
        X = (k * st - u0) * S; major = k % 5 == 0
        d.line([(X, 0), (X, H)], fill=(255, 0, 0, 110 if major else 45), width=1)
        if major or st * S > 60: d.text((X + 2, 2), f'{k*st:.{dec}f}', fill=(220, 0, 0)); d.text((X + 2, H - 12), f'{k*st:.{dec}f}', fill=(220, 0, 0))
        k += 1
    k = int(np.ceil(z0 / st - 1e-9))
    while k * st < z1:
        Y = (z1 - k * st) * S; major = k % 5 == 0
        d.line([(0, Y), (W, Y)], fill=(0, 0, 255, 110 if major else 45), width=1)
        if major or st * S > 60: d.text((2, Y + 1), f'{k*st:.{dec}f}', fill=(0, 0, 220)); d.text((W - 34, Y + 1), f'{k*st:.{dec}f}', fill=(0, 0, 220))
        k += 1
    im.save(out); print(im.size)
if __name__ == '__main__':
    p = sys.argv[1]; u0, u1, z0, z1, S, st = map(float, sys.argv[2:8])
    draw(rect(p, u0, u1, z0, z1, S), u0, u1, z0, z1, S, st, sys.argv[8])
