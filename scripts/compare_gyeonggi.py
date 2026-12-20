"""도면 대조 렌더: 모델을 도면과 같은 범위·축척의 정사영으로 렌더하고 도면 크롭과 나란히(sbs)·겹쳐(ovl) 저장.

"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --factory-startup -P scripts/compare_gyeonggi.py -- [보기이름 ...]
결과: out/cmp/<보기>_sbs.png (왼쪽 도면, 오른쪽 렌더), <보기>_ovl.png (렌더 위에 도면 선을 곱하기)
도면 px → 모델 좌표 보정은 VIEWS 에 있다(MODEL_NOTES.md '재보정 판독'과 같은 값).
"""
import os, sys, math, glob
try:
    import bpy
except ImportError:
    bpy = None

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT = os.path.join(BLD, "out")
CMP = os.environ.get("CMP_DIR") or os.path.join(OUT, "cmp")
DWG = os.path.join(ROOT, "data", "buildings", "30_경기도청", "drawings_nara")

# 이름: (도면 파일 일부, 크롭 x0 y0 x1 y1, 보는 쪽 'front'(-Y 에서) | 'rear'(+Y 에서), px→X 함수 계수 (cx, kx), px→Z (gy, kz))
# front: X = (px - cx)/kx ; rear(도면 오른쪽 = -X): X = -(px - cx)/kx ; Z = (gy - py)/kz
# v3.6 보정: 세로는 1:20 도면의 벽돌 켜 자(0켜 = GL, 1켜 = 0.0697 m), 1:100 은 지반선·처마 윗면(10.05)으로 맞춤.
GZ25 = (1819.0, 7.705 / 0.0697)          # 47425 玄関正面詳細: 0켜 y 1819, 110.55 px/m
# 47425 가로: 111.95 px/m(세로의 1.0127배 — 47431 과 같은 비등방), 중심 x = 문설주 647/1039·돌출부 안쪽 546/1141 → 843.4(아래), 탑 기둥 → 845(위)
XL25, XH25 = (843.4, 111.95), (845.0, 111.95)
GZ31 = (1719.32, 7.4468 / 0.0697)        # 47431 角家詳細: 0켜 y 1719.3, 106.84 px/m(가로는 108.2)
GZ30 = (1000.0, 5.025 / 0.0697)          # 47430 矩計詳細: 0켜 y 1000, 72.10 px/m(가로 75.9: 칸 8척 = 184 px)
GZ28 = (884.0, 4.9125 / 0.0697)          # 47428 階段詳細: 0켜 y 884, 70.48 px/m
VIEWS = {
    "front_full":  ("47434", (90, 300, 1405, 640), "front", (745.5, 16.58), (624.5, 15.85)),
    "rear_full":   ("47427", (262, 300, 1236, 548), "rear", (748.0, 14.79), (540.0, 14.20)),
    "rear_centre": ("47427", (600, 290, 900, 548), "rear", (748.0, 14.79), (540.0, 14.20)),
    "rear_wing":   ("47427", (262, 300, 420, 548), "rear", (748.0, 14.79), (540.0, 14.20)),
    "tower_front": ("47425", (440, 100, 1260, 720), "front", XH25, GZ25),
    "aed_front":   ("47425", (455, 110, 625, 360), "front", XH25, GZ25),
    # 각가상세 47431(1:20), 반원 박공 중심 x 591.7 = 왼쪽 날개 중심 X −sh(93)
    "wing_ped":    ("47431", (400, 330, 790, 640), "front", (591.7 + 28.182 * 108.2, 108.2), GZ31),
    "wing_front":  ("47431", (140, 300, 1060, 1725), "front", (591.7 + 28.182 * 108.2, 108.2), GZ31),
    # 47431 斷面(왼 날개 창 축 X −29.009 = 평면 창 가운데 507.5, 축 597): 1층 바깥면 x 1181 = Y −5.685 → Y = (px − 1796.1)/108.2
    "wing_sec":    ("47431", (1080, 300, 1460, 1725), "secx:-29.009", (1796.1, 108.2), GZ31),
    # 같은 斷面의 다락(지붕창 높이)은 날개 가운데(동그란 창)를 지난다(꺾인 단면) → X −28.182 로도 대조
    # 47427 左側面(1:100): −X 쪽에서 +X 로 본다(화면 오른쪽 = 앞 −Y). 날개 앞 벽면 x 676 = Y −5.685, 뒤 벽면 263 = 22.05 → 14.89 px/m;
    #   지반선 y 862, 처마 돌림띠 윗면 718.4 = 10.05 → 14.29 px/m (v3.8)
    "side_left":   ("47427", (230, 640, 700, 880), "left", (591.35, 14.89), (862.0, 14.29)),
    "side_lfront": ("47427", (560, 650, 700, 760), "left", (591.35, 14.89), (862.0, 14.29)),
    "side_lrear":  ("47427", (235, 670, 330, 760), "left", (591.35, 14.89), (862.0, 14.29)),
    "wing_sec_c":  ("47431", (1080, 300, 1460, 1000), "secx:-28.182", (1796.1, 108.2), GZ31),
    # 현관정면상세 47425: 둥근 지붕창(왼쪽), 정문 위 꽃줄 장식, 양옆 방·정문 아래
    "rdormer":     ("47425", (215, 470, 475, 720), "front", XH25, GZ25),
    "gate_orn":    ("47425", (600, 1230, 1100, 1420), "front", XL25, GZ25),
    # 2026-12-20 꽃줄 대조용 국소 기준: 가로 = 바로 아래 이맛돌 양 옆선 가운데(844.0 px, 모델 x 0), 세로 = 띠 A 아랫선(도면 4.4597 ↔ 모델 4.4507 → 1.0 px)
    "gate_orn_local": ("47425", (600, 1230, 1100, 1420), "front", (844.0, 111.95), (1818.0, 7.705 / 0.0697)),
    # v3.10 정문 아래(문 모서리 깎기·기단) · 정문 斷面(정문 중심선, 앞면 y −0.23 = x 1375.6; 斷面은 정면보다 0.054 낮게 그려져 기단 선으로 맞춤)
    "gate_jamb":   ("47425", (560, 1380, 1130, 1830), "front", XL25, GZ25),
    "gate_sec":    ("47425", (1330, 1080, 1500, 1830), "secx:0.0", (1375.6 + 0.23 * 111.95, 111.95), (1819.0 + 0.054 * 110.55, 110.55)),
    "flank_low":   ("47425", (100, 700, 1200, 1830), "front", XL25, GZ25),
    "c2_detail":   ("47425", (520, 800, 900, 1250), "front", XL25, GZ25),   # v3.14 탑 아래 2층 붙임기둥 · 주두 · 난간(왼쪽 반 + 가운데)
    # 47438 中央詳細: 中央上部斷面 켜 자(140–220켜, 10켜 = 73.14 px) → 세로 104.93 px/m · 0켜 y 2312.9, 가로 106.2(小屋伏 「205」), 배면 탑 축 x 1023.9(v3.7)
    "tower_rear":  ("47438", (1015, 690, 1430, 1240), "rear", (1023.9, 106.2), (2312.9, 104.93)),
    # 中央上部斷面: X 0 에서 자름, 도면 왼쪽 = 앞. 앞 기둥 면(−0.33) = x 202.5 → Y = (px − 237.5)/106.2
    "tower_sec":   ("47438", (170, 690, 900, 1340), "secx:0.0", (237.5, 106.2), (2312.9, 104.93)),
    # 小屋伏(평면, 위에서): 도면 가로 = Y(왼쪽 = 앞), 도면 위 = −X 바깥. 앞 기둥 면(−0.33) x 210, 기둥 바깥(−3.115) y 324, 106.2 px/m(v3.7)
    "tower_plan":  ("47438", (180, 270, 900, 700), "plan", (245.0, 106.2), (654.8, 106.2)),
    # 矩計詳細 47430: 表側(몸체 정면 한 칸, 창 가운데 x 231.5 = X +sh(43.8)), 裏側(배면 창 가운데 x 1201.5 = X −sh(35.5))
    "bay_front":   ("47430", (90, 230, 400, 1000), "front", (231.5 - 13.273 * 75.9, 75.9), GZ30),
    "bay_rear":    ("47430", (1100, 230, 1300, 1000), "rear", (1201.5 - 10.758 * 75.9, 75.9), GZ30),
    # 階段詳細 47428 窓外面: 계단실 창(돌띠 끝 x 180/273 → 가운데 226.5 = X −sh(27.8))
    "stair_win":   ("47428", (60, 470, 340, 884), "front", (223.0 + 8.424 * 75.9, 75.9), GZ28),   # v3.10: 가로 75.9(47430 과 같은 늘음), 창 가운데 px 223.0
    # 47430 矩計 横斷面(1:20): 단면 보기 'secx:<X>' = X 평면에서 자르고 +X 쪽에서 −X 로 본다(도면 왼쪽 = 앞 −Y).
    #   단면부 가로 74.1 px/m(앞·뒤 바깥면 496.1/1071.1 = 24척 + 2×H1), 앞 바깥면 x 496.1 ↔ Y −0.23 → Y = (px − 513.1)/74.1
    "sec_front":   ("47430", (430, 262, 640, 1000), "secx:10.848", (513.1, 74.1), GZ30),
    "sec_rear":    ("47430", (950, 262, 1140, 1000), "secx:10.848", (513.1, 74.1), (997.0, 5.025 / 0.0697)),
    # 47426 表入口(1:20, v3.9): 오른 날개 안뜰면 차양문(Y −2.727). 正面 = 안뜰에서 +X 로(화면 오른쪽 = −Y), 斷面 = Y −2.727 에서 잘라 −Y 쪽에서
    "cd_front":    ("47426", (100, 380, 420, 800), "leftclip:20", (282.0 - 2.727 * 73.6, 73.6), (787.0 + 0.0104 * (282 - 105), 70.6)),
    "cd_sec":      ("47426", (400, 400, 580, 800), "secy:-2.727", (499.0 - 24.3155 * 73.6, 73.6), (789.7, 70.6)),
}
PX = 4          # 도면 1 px 당 출력 px (작은 크롭은 크게)


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, "gyeonggi.glb"))
    fest = os.path.join(OUT, "ornament_festoon", "gyeonggi_entrance_festoon.glb")   # 정문 위 꽃줄(따로 만든 에셋, 같은 좌표 — 2026-12-20)
    if os.path.exists(fest) and os.environ.get("CMP_NO_FESTOON") != "1":
        bpy.ops.import_scene.gltf(filepath=fest)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"; sh.color_type = "MATERIAL"
    sh.show_cavity = True; sh.cavity_type = "BOTH"; sh.show_object_outline = True; sh.object_outline_color = (0, 0, 0)
    sh.show_shadows = False
    sc.display.render_aa = "8"
    sc.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("W"); sc.world = world
    world.color = (1, 1, 1)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"; cam.data.clip_start = 0.1; cam.data.clip_end = 500
    return sc, cam


_CUT = []
_SEG = []


def section_cut(sc, xc, yr, zr, axis="x"):
    """axis x: X > xc 쪽을, axis y: Y < xc 쪽을 불리언으로 떼어 낸다(잘린 면이 닫힌 면으로 보임). 단면에 걸친 물체만, 보기 범위 안만.
    yr = 화면 가로 범위(axis x 면 Y, axis y 면 X)."""
    for ob, mod in _CUT:
        ob.modifiers.remove(mod)
    _CUT.clear(); _SEG.clear()
    cutter = bpy.data.objects.get("_SecCutter")
    if cutter is None:
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        cutter = bpy.context.active_object; cutter.name = "_SecCutter"
        cutter.hide_render = True; cutter.hide_viewport = True
    if axis == "x":
        cutter.location = (xc + 50.0, 0, 0); cutter.scale = (100.0, 400.0, 400.0)
    else:
        cutter.location = (0, xc - 50.0, 0); cutter.scale = (400.0, 100.0, 400.0)
    from mathutils import Vector
    for ob in list(sc.objects):
        if ob.type != "MESH" or ob is cutter or ob.name.startswith("UCX_"):
            continue
        cs = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        x0, x1 = min(c.x for c in cs), max(c.x for c in cs)
        y0, y1 = min(c.y for c in cs), max(c.y for c in cs)
        z0, z1 = min(c.z for c in cs), max(c.z for c in cs)
        if axis == "y":                                   # 축을 바꿔 같은 검사를 쓴다(a = 자르는 축, b = 화면 가로)
            x0, x1, y0, y1 = y0, y1, x0, x1
        if not (x0 < xc < x1) or y1 < yr[0] - 1 or y0 > yr[1] + 1 or z1 < zr[0] - 1 or z0 > zr[1] + 1:
            continue
        m = ob.modifiers.new("_sec", "BOOLEAN"); m.operation = "DIFFERENCE"; m.object = cutter; m.solver = "EXACT"
        _CUT.append((ob, m))
        # 잘린 선: 평면 X = xc 와 삼각형의 교선(도면 위에 파랑으로 겹쳐 그림)
        me = ob.data; mw = ob.matrix_world
        vs = [mw @ v.co for v in me.vertices]
        for poly in me.polygons:
            idx = list(poly.vertices); pts = []
            for i in range(len(idx)):
                p_, q_ = vs[idx[i]], vs[idx[(i + 1) % len(idx)]]
                a_, b_ = (0, 1) if axis == "x" else (1, 0)
                dp, dq = p_[a_] - xc, q_[a_] - xc
                if (dp > 0) != (dq > 0) and abs(dp - dq) > 1e-9:
                    t = dp / (dp - dq); pts.append((p_[b_] + (q_[b_] - p_[b_]) * t, p_.z + (q_.z - p_.z) * t))
            if len(pts) >= 2:
                _SEG.append((round(pts[0][0], 4), round(pts[0][1], 4), round(pts[1][0], 4), round(pts[1][1], 4)))


def render_view(sc, cam, name):
    f, (x0, y0, x1, y1), side, (cx, kx), (gy, kz) = VIEWS[name]
    if not side.startswith(("secx", "secy")):
        for ob, mod in _CUT:
            ob.modifiers.remove(mod)
        _CUT.clear()
    sgn = 1 if side in ("front", "plan") or side.startswith(("secx", "secy")) else -1
    X0, X1 = sorted((sgn * (x0 - cx) / kx, sgn * (x1 - cx) / kx))
    Z0, Z1 = (gy - y1) / kz, (gy - y0) / kz
    w_m, h_m = X1 - X0, Z1 - Z0
    scale = PX if (x1 - x0) < 500 else 2
    W, H = int((x1 - x0) * scale), int((y1 - y0) * scale)
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.pixel_aspect_x = 1.0
    # 가로·세로 축척이 다른 도면(비등방)은 렌더를 가로 m/px 기준으로 찍고 세로는 합성 때 늘린다
    sc.render.resolution_y = max(1, int(round(W * h_m / w_m)))
    cam.data.sensor_fit = "HORIZONTAL"; cam.data.ortho_scale = w_m
    if side == "plan":                               # 평면: 위에서 내려다봄(화면 오른쪽 = +Y, 화면 위 = −X)
        cam.location = (-(Z0 + Z1) / 2, (X0 + X1) / 2, 60.0)
        cam.rotation_euler = (0, 0, math.radians(90))
        cam.data.clip_start = 0.1
    elif side.startswith("secx"):                      # 단면: X = xc 에서 자르고 +X 쪽에서 본다(화면 오른쪽 = +Y)
        xc = float(side.split(":")[1])
        cam.location = (xc + 50.0, (X0 + X1) / 2, (Z0 + Z1) / 2)
        cam.rotation_euler = (math.radians(90), 0, math.radians(90))
        cam.data.clip_start = 49.99
        section_cut(sc, xc, (X0, X1), (Z0, Z1))       # 잘린 면을 채워 도면 단면 윤곽과 맞대 볼 수 있게(v3.7)
    elif side.startswith("secy"):                      # 단면: Y = yc 에서 자르고 −Y 쪽에서 본다(화면 오른쪽 = +X)
        yc = float(side.split(":")[1])
        cam.location = ((X0 + X1) / 2, yc - 50.0, (Z0 + Z1) / 2)
        cam.rotation_euler = (math.radians(90), 0, 0)
        cam.data.clip_start = 49.99
        section_cut(sc, yc, (X0, X1), (Z0, Z1), axis="y")
    elif side == "left" or side.startswith("leftclip"):   # 왼 옆면: −X 에서 +X 로(화면 오른쪽 = −Y). leftclip:XC 는 X < XC 를 안 보이게(오른 날개 안뜰면)
        cam.location = (-80.0, (X0 + X1) / 2, (Z0 + Z1) / 2)
        cam.rotation_euler = (math.radians(90), 0, math.radians(-90))
        cam.data.clip_start = 0.1 if side == "left" else 80.0 + float(side.split(":")[1])
    else:
        cam.location = ((X0 + X1) / 2, -80 if side == "front" else 80, (Z0 + Z1) / 2)
        cam.rotation_euler = (math.radians(90), 0, 0 if side == "front" else math.radians(180))
        cam.data.clip_start = 0.1
    if side.startswith(("secx", "secy")) and _SEG:
        import json as _j
        segs = [((y0_ * sgn * kx + cx, gy - z0_ * kz), (y1_ * sgn * kx + cx, gy - z1_ * kz)) for y0_, z0_, y1_, z1_ in _SEG]
        _j.dump(segs, open(os.path.join(CMP, f"{name}_seg.json"), "w"))
    path = os.path.join(CMP, f"{name}_render.png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    dwg = [p for p in glob.glob(os.path.join(DWG, "*.jpg")) if f in os.path.basename(p)][0]
    return path, dwg, (x0, y0, x1, y1), (W, H)


def composite(path, dwg, box, size, name):
    from PIL import Image, ImageChops, ImageOps, ImageDraw
    W, H = size
    r = Image.open(path).convert("RGB").resize((W, H), Image.LANCZOS)
    d = Image.open(dwg).convert("RGB").crop(box).resize((W, H), Image.LANCZOS)
    sbs = Image.new("RGB", (W * 2 + 8, H + 22), (255, 255, 255))
    sbs.paste(d, (0, 22)); sbs.paste(r, (W + 8, 22))
    dr = ImageDraw.Draw(sbs)
    dr.text((4, 4), f"{name}: drawing {os.path.basename(dwg)[:22]} px{box}", fill=(200, 0, 0))
    dr.text((W + 12, 4), "model (ortho, same extent)", fill=(0, 0, 200))
    sbs.save(os.path.join(CMP, f"{name}_sbs.png"))
    # 겹침: 도면을 회색조로 만들어 대비를 키운 뒤 빨강 선으로, 렌더 위에 곱하기
    g = ImageOps.autocontrast(ImageOps.grayscale(d), cutoff=2)
    lines = Image.merge("RGB", (Image.new("L", g.size, 255), g, g))
    ImageChops.multiply(r, lines).save(os.path.join(CMP, f"{name}_ovl.png"))
    sj = os.path.join(CMP, f"{name}_seg.json")
    if os.path.exists(sj):
        import json as _j
        x0, y0, x1, y1 = box
        sx, sy = W / (x1 - x0), H / (y1 - y0)
        dc = d.copy(); dd = ImageDraw.Draw(dc)
        for (ax, ay), (bx_, by_) in _j.load(open(sj)):
            dd.line([((ax - x0) * sx, (ay - y0) * sy), ((bx_ - x0) * sx, (by_ - y0) * sy)], fill=(0, 60, 255), width=2)
        dc.save(os.path.join(CMP, f"{name}_cut.png"))
        os.remove(sj)


def main():
    os.makedirs(CMP, exist_ok=True)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    names = [a for a in args if a in VIEWS] or list(VIEWS)
    sc, cam = setup()
    done = []
    for n in names:
        done.append((render_view(sc, cam, n), n))
    # PIL 은 Blender 파이썬에 없을 수 있다 → 프로젝트 venv 로 합성
    import json, subprocess
    job = os.path.join(CMP, "_job.json")
    json.dump([[p, d, b, s, n] for (p, d, b, s), n in done], open(job, "w", encoding="utf-8"))
    py = os.path.join(BLD, ".venv", "Scripts", "python.exe") if os.name == "nt" else os.environ.get(
        "GYEONGGI_PY", "python3"
    )
    r = subprocess.run([py, "-I", os.path.abspath(__file__), "--composite", job], capture_output=True, text=True)
    print(r.stdout, r.stderr)
    print("CMP_DONE", names)


if __name__ == "__main__":
    if "--composite" in sys.argv:
        import json
        for p, d, b, s, n in json.load(open(sys.argv[sys.argv.index("--composite") + 1], encoding="utf-8")):
            composite(p, d, tuple(b), tuple(s), n)
    else:
        main()
