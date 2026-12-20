"""경기도청 .blend 에 질감(PBR)을 입히는 **마지막 단계** — 또는 --strip 으로 걷어내기.

작업 순서(사용자 지시 2026-12-11): 형태를 고칠 때는 질감 없이(단색) 고치고, 맨 마지막에만 이 스크립트로 질감을 입힌다.
  1) build_gyeonggi.py → 2) blend_gyeonggi.py (질감 없는 .blend 를 새로 만듦) → 3) 이 스크립트

"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b out/gyeonggi.blend -P scripts/apply_textures_gyeonggi.py -- [--bond english] [--strip] [--only M_Brick M_Stone] [--render]

- 질감: 벽돌 = scripts/textures/brick_bonds.py(out/textures/brick/; 아치 · 부채 · 굴뚝 덮개 = --bond arch, 줄눈 없음), 그 밖 = scripts/textures/material_textures.py(out/textures/materials/).
- UV: blend_gyeonggi.py 의 상자 투영(1 UV = 1 m)을 쓰고 매핑 노드로 meta.json 의 tile_size_m 에 맞춘다.
  지붕 슬레이트 면만 경사 투영으로 UV 를 다시 깐다(U = 처마와 나란히, V = 경사 위쪽 실제 길이) → 켜가 처마와 나란하고 노출 길이가 실제대로.
- 벽돌 켜 맞춤: 47425 켜 자 0 켜 = 모델 Z −0.20 → 텍스처 아래 줄눈이 Z = −0.20 + k·0.0697 에 온다(BRICK_COURSES.md).
- --strip: 질감 노드를 걷어내고 build_gyeonggi.py 의 단색으로 되돌린다(재질 이름·슬롯은 그대로).
"""
import bpy, bmesh, os, sys, json, math
from mathutils import Vector

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT = os.path.join(BLD, "out")
TEX = os.path.join(ROOT, "out", "textures")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(k, d):
    return argv[argv.index(k) + 1] if k in argv else d
BOND = arg("--bond", "english")
STRIP, RENDER = "--strip" in argv, "--render" in argv
ONLY = argv[argv.index("--only") + 1:] if "--only" in argv else None
Z0 = -0.20

# 재질 → (질감 폴더, 단색 sRGB, 거칠기, 금속, 추가 설정). 단색은 build_gyeonggi.py MAT 표와 같다(--strip 복원용).
TABLE = {
    "M_Brick":          (f"brick/keijo1909_{BOND}", (0.62, 0.36, 0.28), 0.85, 0.0, dict(z0=Z0)),
    "M_BrickArch":      ("brick/keijo1909_arch", (0.62, 0.36, 0.28), 0.85, 0.0, {}),   # 쐐기 벽돌(형상): 쌓기 무늬 없이 색 · 결만
    "M_Mortar":         ("brick/keijo1909_mortar", (0.72, 0.70, 0.64), 0.93, 0.0, {}),  # 아치 줄눈 속(형상): 벽 쌓기 질감의 줄눈과 같은 모르타르
    "M_Stone":          ("materials/stone_dressed", (0.80, 0.77, 0.70), 0.8, 0.0, {}),
    "M_Granite":        ("materials/granite_steps", (0.70, 0.69, 0.66), 0.8, 0.0, {}),
    "M_InteriorPlaster": ("materials/plaster_lime", (0.86, 0.84, 0.78), 0.9, 0.0, {}),
    "M_RoofSlate":      ("materials/slate_jp", (0.25, 0.27, 0.30), 0.7, 0.0, dict(slope_uv=True)),
    "M_StairWood":      ("materials/wood_stair_oak", (0.45, 0.30, 0.18), 0.6, 0.0, {}),
    "M_WindowFrame":    ("materials/paint_window_white", (0.93, 0.92, 0.88), 0.5, 0.0, {}),
    "M_DoorFrame":      ("materials/wood_frame_varnish", (0.40, 0.27, 0.16), 0.55, 0.0, {}),
    "M_DoorLeaf":       ("materials/wood_door_varnish", (0.36, 0.24, 0.14), 0.55, 0.0, {}),
    "M_Paving":         ("materials/granite_setts", (0.55, 0.54, 0.50), 0.85, 0.0, {}),
    "M_WroughtIron":    ("materials/paint_iron_black", (0.10, 0.10, 0.11), 0.45, 0.8, {}),
    "M_RidgeMetal":     ("materials/zinc_sheet", (0.42, 0.44, 0.46), 0.5, 0.6, {}),
    "M_VentDark":       ("materials/paint_vent_dark", (0.08, 0.08, 0.08), 0.9, 0.0, {}),
    # v3.10: 빠졌던 두 재질. tint = 질감 바탕색을 단색표(build_gyeonggi.MAT) 색으로 옮기는 선형 곱(질감 색 → 단색표 색, sRGB 를 선형으로 나눈 값)
    "M_CornicePaint":   ("materials/wood_frame_varnish", (0.20, 0.15, 0.12), 0.6, 0.0, dict(tint=(0.249, 0.326, 0.620))),   # 나무 처마 짙은 칠(__PHO)
    "M_Concrete":       ("materials/plaster_stucco", (0.60, 0.59, 0.56), 0.9, 0.0, dict(tint=(0.528, 0.569, 0.649))),       # 土間 바닥(47426)
}   # M_Glass 는 손대지 않음(반투명 설정 유지)


def key_of(name):
    return next((k for k in TABLE if name.split("__")[0] == k or name.split(".")[0].split("__")[0] == k), None)


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def slope_uv(mats):
    """슬레이트 면: U = 수평(처마 방향), V = 경사 위쪽 길이(m). 공유 메시는 첫 사용 객체 기준."""
    done, nf = set(), 0
    for o in bpy.data.objects:
        if o.type != "MESH" or o.data in done or not any(s.material in mats for s in o.material_slots):
            continue
        done.add(o.data)
        idx = {i for i, s in enumerate(o.material_slots) if s.material in mats}
        mw = o.matrix_world; rot = mw.to_3x3()
        bm = bmesh.new(); bm.from_mesh(o.data); uv = bm.loops.layers.uv.verify()
        for f in bm.faces:
            if f.material_index not in idx:
                continue
            n = (rot @ f.normal).normalized()
            if abs(n.z) > 0.999 or abs(n.z) < 0.05:                     # 평평하거나 수직이면 상자 투영 그대로
                continue
            t = Vector((0, 0, 1)).cross(n).normalized()                # 처마와 나란한 수평 방향
            up = n.cross(t).normalized()                               # 경사 위쪽
            if up.z < 0: up = -up; t = -t
            for l in f.loops:
                p = mw @ l.vert.co
                l[uv].uv = (p.dot(t), p.dot(up))
            nf += 1
        bm.to_mesh(o.data); bm.free()
    return nf


def build(m, folder, extra):
    d = os.path.join(TEX, folder)
    meta = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
    TW, TH = meta["tile_size_m"]
    files = os.listdir(d)
    def f(suf):
        return next((os.path.join(d, x) for x in files if x.endswith(f"_{suf}.png")), None)
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (400, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (100, 0)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1100, 0)
    mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-900, 0)
    rot90 = meta.get("params", {}).get("rot90", False)
    if rot90:                                                       # 결을 세로로: UV 를 90° 돌린 뒤 타일 크기로(가로↔세로 바뀜)
        mp.inputs["Rotation"].default_value = (0, 0, math.radians(90))
        mp.inputs["Scale"].default_value = (1 / TH, 1 / TW, 1)
    else:
        mp.inputs["Scale"].default_value = (1 / TW, 1 / TH, 1)
    if "z0" in extra:
        mp.inputs["Location"].default_value = (0, -extra["z0"] / TH, 0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    def img(suf, y, color):
        p = f(suf)
        if not p: return None
        n = nt.nodes.new("ShaderNodeTexImage"); n.location = (-600, y)
        n.image = bpy.data.images.load(p, check_existing=True)
        n.image.colorspace_settings.name = "sRGB" if color else "Non-Color"
        n.interpolation = "Smart"
        nt.links.new(mp.outputs[0], n.inputs["Vector"]); return n
    bc, ao, r, mt, nn = img("BC", 400, True), img("AO", 100, False), img("R", -200, False), img("M", -450, False), img("N_GL", -700, False)
    mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.location = (-250, 400)
    mul.inputs[0].default_value = 1.0
    nt.links.new(bc.outputs["Color"], mul.inputs[6]); nt.links.new(ao.outputs["Color"], mul.inputs[7])
    if "tint" in extra:                                             # 바탕색 옮김(UE 재질 인스턴스의 Tint 와 같은 값)
        tm = nt.nodes.new("ShaderNodeMix"); tm.data_type = "RGBA"; tm.blend_type = "MULTIPLY"; tm.location = (-80, 400)
        tm.inputs[0].default_value = 1.0
        tm.inputs[7].default_value = (*extra["tint"], 1.0)
        nt.links.new(mul.outputs[2], tm.inputs[6]); nt.links.new(tm.outputs[2], bsdf.inputs["Base Color"])
        m["tint"] = list(extra["tint"])
    else:
        nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
    nt.links.new(r.outputs["Color"], bsdf.inputs["Roughness"])
    if mt: nt.links.new(mt.outputs["Color"], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-250, -700)
    nt.links.new(nn.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    m["texture"] = f"{folder} tile {TW}x{TH} m" + (" rot90" if rot90 else "") + (f" z0 {extra['z0']}" if "z0" in extra else "")
    return TW, TH


def strip(m, col, rough, metal):
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (400, 0)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled"); b.location = (100, 0)
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    b.inputs["Base Color"].default_value = (*[lin(c) for c in col], 1)
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    m.diffuse_color = (*[lin(c) for c in col], 1)
    if "texture" in m: del m["texture"]


done = []
slate_mats = []
for m in bpy.data.materials:
    k = key_of(m.name)
    if not k or (ONLY and not any(m.name.startswith(o) for o in ONLY)):
        continue
    folder, col, rough, metal, extra = TABLE[k]
    m.use_nodes = True
    if STRIP:
        strip(m, col, rough, metal); done.append(m.name); continue
    TW, TH = build(m, folder, extra); done.append(f"{m.name}->{folder}({TW}x{TH})")
    m.diffuse_color = (*[lin(c) for c in col], 1)
    if extra.get("slope_uv"): slate_mats.append(m)
if slate_mats:
    print("SLOPE_UV faces", slope_uv(slate_mats))
print("TEXTURES", "STRIP" if STRIP else "APPLY", len(done)); [print("  ", x) for x in done]
bpy.ops.wm.save_mainfile()

if RENDER:
    sc = bpy.context.scene
    world = bpy.data.worlds.new("W"); sc.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.8, 0.85, 1); world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sc.collection.objects.link(sun)
    sun.data.energy = 3.5; sun.rotation_euler = (math.radians(55), 0, math.radians(-35))
    sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
    tag = "strip" if STRIP else "tex"
    for name, loc, rot, lens in (("front", (-38, -62, 6), (84, 0, -31), 35),
                                 ("tower", (-5, -15, 4.5), (82, 0, -18), 32),
                                 ("close", (-9.0, -4.2, 1.6), (88, 0, -10), 35),
                                 ("roof", (-14, -30, 22), (58, 0, -22), 35),
                                 ("passage", (0, -1.5, 1.6), (88, 0, 0), 20),
                                 ("stair", (-24.6, 3.9, 2.9), (80, 0, 69), 16),
                                 ("window_out", (11.0, 3.6, 2.3), (88, 0, 180), 22)):
        cam.location = loc; cam.rotation_euler = tuple(math.radians(v) for v in rot); cam.data.lens = lens
        sc.render.filepath = os.path.join(OUT, f"{tag}_{name}.png")
        bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam); bpy.data.objects.remove(sun)        # 렌더용 임시 객체는 저장본에 남기지 않음
    print("RENDERED")
