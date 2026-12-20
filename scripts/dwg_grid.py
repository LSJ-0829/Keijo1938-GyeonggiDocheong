"""도면 판독용: 원본 px 좌표 격자를 그린 확대 이미지.
python -I scripts/dwg_grid.py <도면 jpg 이름 일부> x0 y0 x1 y1 배율 격자px 출력이름"""
import sys, glob, os
from PIL import Image, ImageDraw
BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")
D = os.path.join(ROOT, "data", "buildings", "30_경기도청", "drawings_nara")
f = [p for p in glob.glob(os.path.join(D, "*.jpg")) if sys.argv[1] in os.path.basename(p)][0]
x0, y0, x1, y1, k, g = map(int, sys.argv[2:8])
im = Image.open(f).convert("RGB").crop((x0, y0, x1, y1)).resize(((x1 - x0) * k, (y1 - y0) * k), Image.LANCZOS)
d = ImageDraw.Draw(im)
for y in range((y0 // g + 1) * g, y1, g):
    major = y % (g * 5) == 0
    d.line([(0, (y - y0) * k), (im.width, (y - y0) * k)], fill=(255, 0, 0) if major else (255, 170, 170), width=1)
    if major: d.text((2, (y - y0) * k + 1), str(y), fill=(255, 0, 0))
for x in range((x0 // g + 1) * g, x1, g):
    major = x % (g * 5) == 0
    d.line([((x - x0) * k, 0), ((x - x0) * k, im.height)], fill=(0, 0, 255) if major else (170, 170, 255), width=1)
    if major: d.text(((x - x0) * k + 2, 2), str(x), fill=(0, 0, 255))
out = os.path.join(BLD, "out", "dwg", sys.argv[8] + ".png")
im.save(out); print(out, im.size)
