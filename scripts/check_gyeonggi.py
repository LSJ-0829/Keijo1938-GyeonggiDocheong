"""경기도청 블록아웃 검증 이미지: 평면 단면(1·2층) ↔ 평면도, 정면 정투영 ↔ 정면도 겹침.

.venv/Scripts/python -I scripts/check_gyeonggi.py
출력: out/check_plan_1F.png, check_plan_2F.png, check_front.png
"""
import math
import os
import numpy as np, trimesh
from PIL import Image, ImageDraw

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT = os.path.join(BLD, "out")
DWG = os.path.join(ROOT, "data", "buildings", "30_경기도청", "drawings_nara")
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_gyeonggi as B
SH, KX, KY, CX, FY = B.SH, B.KX, B.KY, B.PCX, B.PFY


def to_px(x, y):
    return x / SH * KX + CX, FY - y / SH * KY


def load(name="gyeonggi.glb"):
    """노드 이름 → 건물 로컬(Z-up) 메시. 인스턴스는 노드 변환을 적용한다."""
    sc = trimesh.load(os.path.join(OUT, name))
    parts = {}
    for node in sc.graph.nodes_geometry:
        tf, g = sc.graph[node]
        m = sc.geometry[g].copy(); m.apply_transform(tf)
        # glTF Y-up → 건물 로컬 Z-up: (x, y, z)_gltf = (X, Z, -Y)
        v = m.vertices.copy(); m.vertices = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
        parts[node] = m
    return parts


def cat(name):
    """부위 분류(그림 색·걷기 점검용)."""
    if name in ("EXT_walls", "INT_structure", "EXT_tower"): return "walls"
    if name in ("INT_stairs", "INT_passage_paving") or name.startswith(("INT_passage_steps", "EXT_steps")): return "stairs"
    if name in ("EXT_roof", "EXT_tower_roof"): return "roof"
    if name.startswith(("EXT_", "DET_", "STAIR_", "INT_handrails")): return "trim"
    if "_leaf" in name: return "leaf"
    if "_glass" in name: return "glass"
    return "frame"


def merged(parts, cats):
    return trimesh.util.concatenate([m for k, m in parts.items() if cat(k) in cats])


def plan_overlay(parts, z, floor, yoff):
    im = Image.open(os.path.join(DWG, "1909_0000047421_내부청사신축공사설계도_1.jpg")).convert("RGB")
    im = im.resize((im.width * 2, im.height * 2))
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    col = {"walls": (220, 30, 30, 150), "stairs": (30, 90, 230, 170), "leaf": (20, 170, 60, 200), "frame": (240, 150, 0, 160)}
    for name, m in parts.items():
        if cat(name) not in col:
            continue
        segs = trimesh.intersections.mesh_plane(m, [0, 0, 1], [0, 0, z])
        for seg in segs:
            pts = [((to_px(x, y)[0]) * 2, (to_px(x, y)[1] + yoff) * 2) for x, y, _ in seg]
            d.line(pts, fill=col[cat(name)], width=3)
    out = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    box = (250, 520 + yoff, 1240, 960 + yoff)
    out.crop(tuple(v * 2 for v in box)).save(os.path.join(OUT, f"check_plan_{floor}.png"))


def front_overlay(parts):
    im = Image.open(os.path.join(DWG, "1909_0000047434_내부청사신축공사설계도_2.jpg")).convert("RGB")
    k, kz, cx, gy = 16.58, 15.85, 745.5, 624.5   # 정면도 가로·세로 px/m(스캔 비등방), 중심 x, 지반선 y (v3.6: 처마 윗면 10.05 = y 465)
    sc = 2
    im = im.resize((im.width * sc, im.height * sc))
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    shade = {"walls": (200, 40, 40), "roof": (40, 40, 160), "trim": (30, 150, 60), "stairs": (120, 120, 120),
             "frame": (240, 240, 240), "glass": (120, 200, 255), "leaf": (90, 60, 30)}
    tris = []
    for name, m in parts.items():
        if name == "INT_structure" or name.startswith("INT_"):
            continue
        for f in m.faces:
            p = m.vertices[f]
            tris.append((p[:, 1].min(), name, p))
    tris.sort(key=lambda t: -t[0])          # 뒤(+Y)부터 그려서 앞이 덮게
    for _, name, p in tris:
        pts = [((x * k + cx) * sc, (gy - zz * kz) * sc) for x, _, zz in p]
        d.polygon(pts, fill=shade[cat(name)] + (70,), outline=shade[cat(name)] + (200,))
    out = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    out.crop((190 * sc, 360 * sc, 1300 * sc, 640 * sc)).save(os.path.join(OUT, "check_front.png"))


def vsection(parts, axis, c, name):
    """수직 단면: axis='x' 이면 X=c 평면(가로축 Y), 'y' 이면 Y=c 평면(가로축 X)."""
    k = 40
    n = [1, 0, 0] if axis == "x" else [0, 1, 0]
    o = [c, 0, 0] if axis == "x" else [0, c, 0]
    segs = {p: trimesh.intersections.mesh_plane(m, n, o) for p, m in parts.items()}
    allp = np.concatenate([s.reshape(-1, 3) for s in segs.values() if len(s)])
    hi = 1 if axis == "x" else 0
    h0, h1 = allp[:, hi].min() - 1, allp[:, hi].max() + 1
    W, H = int((h1 - h0) * k), int(16 * k)
    im = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(im)
    for z in range(0, 16):
        d.line([(0, H - z * k), (W, H - z * k)], fill=(225, 225, 225))
        d.text((2, H - z * k - 12), f"{z}m", fill=(150, 150, 150))
    col = {"walls": (200, 30, 30), "stairs": (30, 90, 230), "roof": (40, 40, 40), "trim": (30, 150, 60),
           "frame": (240, 150, 0), "glass": (0, 170, 220), "leaf": (20, 170, 60)}
    for p, sg in segs.items():
        for a, b in sg:
            d.line([((a[hi] - h0) * k, H - a[2] * k), ((b[hi] - h0) * k, H - b[2] * k)], fill=col[cat(p)], width=2)
    im.save(os.path.join(OUT, f"check_{name}.png"))


# 걷기 점검: UE 기본 캐릭터 캡슐(반지름 0.42 m, 키 1.92 m, 최대 턱 0.45 m) 기준
ROUTES = {}
ROUTES['정문→중앙계단→2층 대신실'] = [(0, -3), (0, 0.2), (-2.0, 1.0), (-2.0, 2.8), (-2.0, 6.1), (-3.5, 6.1), (-9.1, 6.1), (-9.1, 4.95),
         (-9.1, 1.9), (-8.1, 1.0), (-7.2, 1.9), (-7.2, 4.95), (-7.2, 6.1), (-23.1, 6.1), (-23.1, 3.0)]
ROUTES['1층 복도→왼쪽 날개 계단→2층'] = [(-20, 6.3), (-26.0, 6.3), (-29.6, 6.3), (-30.6, 5.5), (-29.6, 4.6), (-26.0, 4.6),
                                    (-25.3, 4.6), (-25.3, 1.0)]
ROUTES['안뜰→오른쪽 날개 문→복도'] = [(20.0, 10.88), (23.0, 10.88), (25.3, 10.88), (25.3, 8.0)]


def walk(m, name, ROUTE, z0=0.0):
    """m = 걷기 대상 메시(문짝 제외: 열리므로)."""
    pts = []
    for (x0, y0), (x1, y1) in zip(ROUTE, ROUTE[1:]):
        n = max(2, int(np.hypot(x1 - x0, y1 - y0) / 0.05))
        pts += [(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, (x1 - x0, y1 - y0)) for t in np.linspace(0, 1, n, endpoint=False)]
    z = z0; worst = {"step": 0, "head": 99, "side": 99}; bad = []
    for x, y, (dx, dy) in pts:
        hit, _, _ = m.ray.intersects_location([[x, y, z + 0.46]], [[0, 0, -1]])
        zs = [h[2] for h in hit if h[2] <= z + 0.46] + [0.0]   # 메시 밖은 지면(z=0, UE 지형)
        nz = max(zs)
        if abs(nz - z) > 0.45:
            bad.append(("턱/바닥", round(x, 2), round(y, 2), round(z, 2), round(nz, 2)))
        worst["step"] = max(worst["step"], abs(nz - z)); z = nz
        up, _, _ = m.ray.intersects_location([[x, y, z + 0.05]], [[0, 0, 1]])
        head = min([h[2] for h in up], default=99) - z
        worst["head"] = min(worst["head"], head)
        if head < 1.95: bad.append(("머리", round(x, 2), round(y, 2), round(z, 2), round(head, 2)))
        L = np.hypot(dx, dy); px, py = -dy / L, dx / L
        side = []
        for sgn in (1, -1):
            hs, _, _ = m.ray.intersects_location([[x, y, z + 1.0]], [[sgn * px, sgn * py, 0]])
            side.append(min([np.hypot(h[0] - x, h[1] - y) for h in hs], default=99))
        worst["side"] = min(worst["side"], sum(side))
        if sum(side) < 0.9: bad.append(("폭", round(x, 2), round(y, 2), round(z, 2), round(sum(side), 2)))
    lines = [f"[{name}] 점 {len(pts)}, 최대 턱 {worst['step']:.3f} m, 최소 머리 여유 {worst['head']:.2f} m, "
             f"최소 통로 폭 {worst['side']:.2f} m, 도착 높이 {z:.2f} m, 문제 {len(bad)}"]
    lines += [f"  문제 {b}" for b in bad[:30]]
    print("walk problems:", len(bad))
    return lines


def door_swing(parts):
    """문짝을 경첩 기준으로 open_deg 만큼 돌렸을 때 벽·계단에 박히는지(피벗·여는 방향 점검)."""
    import json
    man = json.load(open(os.path.join(OUT, "gyeonggi_doors.json"), encoding="utf-8"))["doors"]
    solids = [parts[k] for k in parts if cat(k) in ("walls", "stairs")]
    bad, lines = [], []
    for d in man:
        hx, hy, hz = d["hinge_local_m"]; w, h = d["leaf_w"], d["leaf_h"]
        for label, ang in (("닫힘", d["yaw_closed_deg"]), ("열림", d["yaw_closed_deg"] + d["open_deg"])):
            a = np.radians(ang)
            uu, zz = np.meshgrid(np.linspace(0.12, w - 0.02, 8), np.linspace(0.1, h - 0.1, 6))
            pts = np.c_[hx + np.cos(a) * uu.ravel(), hy + np.sin(a) * uu.ravel(), hz + zz.ravel()]
            inside = np.zeros(len(pts), bool)
            for m in solids:
                inside |= m.contains(pts)
            if inside.mean() > 0.05:
                bad.append((d["node"], label, round(float(inside.mean()), 2)))
    lines.append(f"[문짝 {len(man)}개] 닫힘·열림(경첩 회전) 상태에서 벽·계단에 박힌 것 {len(bad)}")
    lines += [f"  문제 {b}" for b in bad]
    return lines


def wall_thickness(parts):
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from build_gyeonggi import rects_from_section
    lines = []
    for nm, z in (("EXT_walls", 1.4), ("EXT_walls", 6.5), ("INT_structure", 1.4), ("INT_structure", 6.5)):
        r = rects_from_section(parts[nm], z)
        th = sorted(min(a[1] - a[0], a[3] - a[2]) for a in r if max(a[1] - a[0], a[3] - a[2]) > 0.6)
        lines.append(f"[벽 두께 {nm} z={z}] 조각 {len(r)}, 얇은 순 {[round(t, 2) for t in th[:6]]}")
    return lines


def _segs(m, z):
    S = trimesh.intersections.mesh_plane(m, (0, 0, 1), (0, 0, z))
    return np.array([(a[0], a[1], b[0], b[1]) for a, b in S]) if len(S) else np.zeros((0, 4))


def _inside(S, px, py):
    """단면 선분(짝홀 교차)으로 점이 고체 안인지."""
    if not len(S):
        return False
    x0, y0, x1, y1 = S.T
    c = (y0 > py) != (y1 > py)
    xi = x0 + (py - y0) * (x1 - x0) / np.where(y1 == y0, 1e-12, y1 - y0)
    return int(np.count_nonzero(c & (xi > px))) % 2 == 1


def door_walls(P):
    """실내 문 양 끝 0.15 m 바깥이 벽 속이어야 한다(문만 있고 벽이 없는 곳 찾기)."""
    m = trimesh.util.concatenate([P[n] for n in P if n.startswith(("EXT_walls", "INT_structure"))])
    cache, bad = {}, []
    for r in B.door_records():
        ax, wc, u0, u1, zf, h, kind, fl, src = r
        if kind in ("gate", "ext"):
            continue
        z = round(zf + 1.2, 3)
        S = cache.setdefault(z, _segs(m, z))
        miss = [round(u, 2) for u in (u0 - 0.15, u1 + 0.15) if not _inside(S, *((u, wc) if ax == "x" else (wc, u)))]
        if miss:
            bad.append(f"  {fl} {kind} {src} 벽 없음 {miss}")
    return [f"[문 양옆 벽] 문 {len([d for d in B.door_records() if d[6] not in ('gate', 'ext')])}개, 문제 {len(bad)}"] + bad


def stair_rails(P):
    """난간: 동자 받침 1 cm 아래가 고체(디딤판·계단참·바닥), 동자 윗끝 ≥ 손스침 중심, 손스침 끝 = 엄지기둥 몸통 안."""
    import gyeonggi_details as GD
    rails, bals, posts = GD.stair_rail_layout()
    sups = [P[n] for n in P if n.startswith(("INT_stairs", "INT_structure", "EXT_walls"))]   # 부품마다 따로(겹친 고체를 합치면 짝홀 판정이 뒤집힘)
    cache, bad = {}, []
    def on_solid(x, y, zz):
        return any(_inside(cache.setdefault((i, zz), _segs(m, zz)), x, y) for i, m in enumerate(sups))
    for (x, y, z), h in bals:
        if not on_solid(x, y, round(z - 0.01, 3)):
            bad.append(f"  동자 받침 없음 ({x:.2f}, {y:.2f}, {z:.2f})")
    def rail_z(x, y):
        best = None
        for a, b, kind in rails:
            if kind != "top": continue
            d = np.subtract(b[:2], a[:2]); L2 = float(d @ d)
            t = float(np.clip(np.subtract((x, y), a[:2]) @ d / L2, 0, 1)) if L2 > 0 else 0.0
            q = np.add(a[:2], t * d)
            if np.hypot(*(q - (x, y))) < 0.03:
                zr = a[2] + (b[2] - a[2]) * t
                best = zr if best is None else best
        return best
    for (x, y, z), h in bals:
        zr = rail_z(x, y)
        if zr is None or z - 0.01 + h + 0.01 < zr - 0.001:
            bad.append(f"  동자가 손스침에 안 닿음 ({x:.2f}, {y:.2f}) 윗끝 {z + h:.2f} 손스침 {zr}")
    tops = [(a, b) for a, b, kind in rails if kind == "top"]
    for k, (a, b) in enumerate(tops):
        for e in (a, b):
            ok = any(np.hypot(e[0] - p[0], e[1] - p[1]) < 0.08 and p[2] - 0.02 <= e[2] <= rz + 0.08 for p, rz in posts)
            # 엄지기둥이 없으면 다른 손스침 끝과 한 점(3D 1 cm 안)에서 이어져야 한다(계단참 U자 손스침)
            ok = ok or any(j != k and min(math.dist(e, q[0]), math.dist(e, q[1])) < 0.01 for j, q in enumerate(tops))
            if not ok:
                bad.append(f"  손스침 끝이 기둥에 안 붙음 {tuple(round(v, 2) for v in e)}")
    for p, rz in posts:
        if not on_solid(p[0], p[1], round(p[2] - 0.03, 3)):
            bad.append(f"  엄지기둥 받침 없음 {tuple(round(v, 2) for v in p)}")
    return [f"[계단 난간] 손스침 {sum(1 for r in rails if r[2] == 'top')}, 동자 {len(bals)}, 엄지기둥 {len(posts)}, 문제 {len(bad)}"] + bad[:20]


if __name__ == "__main__":
    P = load()
    print(len(P), "nodes")
    plan_overlay(P, 2.4, "1F", 0)
    plan_overlay(P, 6.8, "2F", -431)
    front_overlay(P)
    vsection(P, "x", B.X(616), "sec_stairC_A")
    vsection(P, "y", B.Y(769), "sec_stairW_A")
    vsection(P, "x", B.sh(93), "sec_wingR")
    vis = merged(P, ("walls", "stairs"))
    C = load("gyeonggi_collision.glb")
    col = trimesh.util.concatenate(list(C.values()))
    L = []
    for tag, m in (("보이는 메시", vis), ("UCX 충돌", col)):
        L += [f"== 걷기: {tag} =="]
        L += sum((walk(m, k, r, B.Z_1F if k.startswith('1층') else 0.0) for k, r in ROUTES.items()), [])
    L += door_swing(P)
    L += wall_thickness(P)
    L += door_walls(P)
    L += stair_rails(P)
    L += [f"[UCX] 조각 {len(C)}, 모두 볼록: {all(m.is_convex for m in C.values())}"]
    open(os.path.join(OUT, "check_walk.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("ok")
