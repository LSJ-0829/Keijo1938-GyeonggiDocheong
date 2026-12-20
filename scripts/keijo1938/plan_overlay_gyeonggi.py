"""모델 층 단면(실내 벽)을 평면도 47421 위에 겹쳐 그린다 — 칸막이 누락·문만 있고 벽 없는 곳 찾기.

.venv/Scripts/python -I scripts/keijo1938/plan_overlay_gyeonggi.py
결과: out/keijo1938/gyeonggi/plan_overlay_1F.png, _2F.png
  빨강 = 모델 벽 단면(문·창 높이 중간), 파랑 = 문 위치, 바탕 = 도면(1층 아래쪽 / 2층 위쪽 그림)
"""
import os, sys, glob
import numpy as np, trimesh
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_gyeonggi as B

D = os.path.join(B.ROOT, "data", "keijo1938", "buildings", "30_경기도청")
src = [p for p in glob.glob(os.path.join(D, "**", "*.jpg"), recursive=True) if "47421" in os.path.basename(p)][0]
img0 = Image.open(src).convert("RGB")
sc = trimesh.load(os.path.join(B.OUT, "gyeonggi.glb"))
meshes = [g.apply_transform(sc.graph[n][0]) if False else sc.geometry[sc.graph[n][1]].copy().apply_transform(sc.graph[n][0])
          for n in sc.graph.nodes_geometry if n.startswith(("EXT_walls", "INT_structure"))]
m = trimesh.util.concatenate(meshes)


def to_px(x, y, fl):
    px = x / B.SH * B.KX + B.PCX
    py = B.PFY - y / B.SH * B.KY + (3 - 434 if fl == "2F" else 0)     # 2층 목록 px 는 시트 +434 기준
    return px, py


def doors_px(fl):
    return [(o, c, a, b) for o, c, a, b in (B.DOORS_1F if fl == "1F" else B.DOORS_2F)]


for fl, z in (("1F", B.Z_1F + 1.2), ("2F", B.Z_2F + 1.2)):
    im = img0.copy(); dr = ImageDraw.Draw(im, "RGBA")
    segs = trimesh.intersections.mesh_plane(m, (0, 1, 0), (0, z, 0))      # glb 는 Y-up: 모델 (x, y, z) = (gx, -gz, gy)
    for (x0, _, gz0), (x1, _, gz1) in segs:
        dr.line([to_px(x0, -gz0, fl), to_px(x1, -gz1, fl)], fill=(255, 0, 0, 255), width=2)
    for o, c, a, b in doors_px(fl):
        k = -434 if fl == "2F" else 0
        if o == "h":
            dr.rectangle([a, c + k - 3, b, c + k + 3], outline=(0, 80, 255, 255), width=2)
        else:
            dr.rectangle([c - 3, a + k, c + 3, b + k], outline=(0, 80, 255, 255), width=2)
    ys = [to_px(0, y, fl)[1] for y in (B.WF - 1, B.WR + 1)]
    crop = im.crop((260, int(min(ys)) - 20, 1240, int(max(ys)) + 20))
    crop = crop.resize((crop.width * 2, crop.height * 2))
    out = os.path.join(B.OUT, f"plan_overlay_{fl}.png"); crop.save(out); print(out, crop.size)


# ---- 문 양옆 벽 검사: 문 양 끝에서 0.15 m 바깥 점이 벽 단면(짝홀 교차) 안에 있어야 한다 ----
def inside(px, py, S):
    x0, y0, x1, y1 = S[:, 0], S[:, 1], S[:, 2], S[:, 3]
    c = ((y0 > py) != (y1 > py))
    xi = x0 + (py - y0) * (x1 - x0) / np.where(y1 == y0, 1e-12, y1 - y0)
    return int(np.count_nonzero(c & (xi > px))) % 2 == 1


bad = 0
for fl, zf in (("1F", B.Z_1F), ("2F", B.Z_2F)):
    z = zf + 1.2
    segs = trimesh.intersections.mesh_plane(m, (0, 1, 0), (0, z, 0))
    S = np.array([(a[0], -a[2], b[0], -b[2]) for a, b in segs])
    for r in B.door_records():
        ax, wc, u0, u1, zz, h, kind, f2, src = r
        if f2 != fl or kind in ("gate", "ext"):
            continue
        miss = []
        for u in (u0 - 0.15, u1 + 0.15):
            p = (u, wc) if ax == "x" else (wc, u)
            if not inside(*p, S):
                miss.append(round(u, 2))
        if miss:
            bad += 1; print("NO_WALL", fl, kind, src, "missing at", miss)
print("DOOR_WALL_CHECK", "문제", bad)
