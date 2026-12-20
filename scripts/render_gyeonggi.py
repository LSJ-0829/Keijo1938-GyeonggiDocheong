"""경기도청 최종 렌더(질감 입힌 .blend → Cycles). 렌더용 하늘·해·땅·카메라는 임시로 만들고 gyeonggi.blend 에는 저장하지 않는다.

"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --disable-autoexec out/gyeonggi.blend -P scripts/render_gyeonggi.py -- [--preview] [--only front rear ...] [--image-textures] [--save-blend] [--views 보기.json]
- 재질: 기본은 Blender 5.2 Online Essentials 재질(essentials_gyeonggi.py, 사용자 지시 2026-12-19 "Blender 에서 제공하는 종합 텍스쳐를 렌더링 단계에서 적용").
  --image-textures 를 주면 UE 와 같은 PBR 이미지 질감(apply_textures_gyeonggi.py)으로 렌더한다(결과 이름 끝 _imgtex).
- --save-blend: 렌더 장면(Essentials 재질 · 하늘 · 해 · 땅 · 카메라)을 out/gyeonggi_render.blend 로 따로 저장한다.
- 하늘은 Blender 물리 하늘(Nishita). Essentials HDRI(City · Courtyard · Sunrise)는 현대 건물 · 들판이 배경과 유리 반사에 비쳐 쓰지 않는다.
결과: out/render/final_<보기>.png (1920 × 1080, AgX). --preview 는 절반 해상도 · 적은 표본.
"""
import bpy, os, sys, math
from mathutils import Vector

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT = os.path.join(BLD, "out", "render")
os.makedirs(OUT, exist_ok=True)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PREVIEW = "--preview" in argv
ESSENTIALS = "--image-textures" not in argv
SAVE_BLEND = "--save-blend" in argv
ONLY = [a for a in argv[argv.index("--only") + 1:] if not a.startswith("--")] if "--only" in argv else None
VIEWS = argv[argv.index("--views") + 1] if "--views" in argv else None       # 점검용 보기 목록(JSON)
TAG = ("prev" if PREVIEW else "final") + ("" if ESSENTIALS else "_imgtex")
if ESSENTIALS:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import essentials_gyeonggi
    for line in essentials_gyeonggi.apply(bpy):
        print("ESS", line)

sc = bpy.context.scene
sc.render.engine = "CYCLES"
cy = sc.cycles
prefs = bpy.context.preferences.addons["cycles"].preferences
for dev in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = dev
        prefs.get_devices()
        if any(d.type == dev for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == dev
            cy.device = "GPU"
            break
    except TypeError:
        continue
print("DEVICE", cy.device, prefs.compute_device_type)
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.05 if PREVIEW else 0.015
cy.samples = 64 if PREVIEW else 384
cy.use_denoising = True
try:
    cy.denoiser = "OPTIX" if cy.device == "GPU" else "OPENIMAGEDENOISE"
except TypeError:
    pass
cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces = 12, 5, 4, 8
cy.transparent_max_bounces = 16
cy.sample_clamp_indirect = 8.0
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = 50 if PREVIEW else 100
sc.render.image_settings.file_format = "PNG"
sc.view_settings.view_transform = "AgX"
try:
    sc.view_settings.look = "AgX - Base Contrast"
except TypeError:
    pass

# 하늘(물리 하늘) + 해: 정면(모델 −Y = 서쪽)에 오후 해(남서쪽 = 모델 +X · −Y)가 비스듬히 든다.
D_SUN = Vector((0.45, -0.62, 0.64)).normalized()                   # 해 쪽 방향
world = bpy.data.worlds.new("RenderSky"); sc.world = world; world.use_nodes = True
nt = world.node_tree; nt.nodes.clear()
sky = nt.nodes.new("ShaderNodeTexSky")
try:
    sky.sky_type = "NISHITA"
except TypeError:
    pass
try:
    sky.sun_disc = False                                            # 해 원반은 램프가 맡음(하늘 밝기 방향만 맞춤)
except AttributeError:
    pass
sky.sun_elevation = math.asin(D_SUN.z)
sky.sun_rotation = math.atan2(D_SUN.x, D_SUN.y)
bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs[1].default_value = 0.35
out = nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(sky.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0])
sun = bpy.data.objects.new("_RSun", bpy.data.lights.new("_RSun", "SUN")); sc.collection.objects.link(sun)
sun.data.energy = 4.0; sun.data.angle = math.radians(0.6)
sun.rotation_euler = (-D_SUN).to_track_quat("-Z", "Y").to_euler()

# 땅(마당 흙 · 마사토 톤): 모델 Z 0, 통로 포장(0.132)과 앞 경사(0.057)보다 아래
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 10, -0.002))
ground = bpy.context.active_object; ground.name = "_RGround"
gm = bpy.data.materials.new("_RGroundMat"); gm.use_nodes = True
b = gm.node_tree.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.16, 0.135, 0.105, 1); b.inputs["Roughness"].default_value = 0.95
nz = gm.node_tree.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0
bump = gm.node_tree.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.15
gm.node_tree.links.new(nz.outputs["Fac"], bump.inputs["Height"]); gm.node_tree.links.new(bump.outputs["Normal"], b.inputs["Normal"])
ground.data.materials.append(gm)

cam = bpy.data.objects.new("_RCam", bpy.data.cameras.new("_RCam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.clip_start = 0.05; cam.data.clip_end = 1000

if SAVE_BLEND:                                                      # 렌더 장면을 따로 저장(gyeonggi.blend 는 그대로 = UE 용 이미지 질감)
    cam.location, cam.data.lens = (-30.0, -36.0, 1.7), 24
    cam.rotation_euler = (Vector((3.0, 6.0, 6.5)) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLD, "out", "gyeonggi_render.blend"), copy=True)
    print("SAVED gyeonggi_render.blend")

# (이름, 카메라, 바라보는 점, 렌즈 mm, 노출)
SHOTS = [
    ("front", (-30.0, -36.0, 1.7), (3.0, 6.0, 6.5), 24, 0.0),            # 정면 왼쪽 3/4 (사람 눈높이)
    ("front_flat", (0.0, -95.0, 6.0), (0.0, 0.0, 6.0), 42, 0.0),          # 정면 바로 앞(망원)
    ("tower", (-6.0, -16.0, 1.7), (0.0, 0.0, 8.5), 24, 0.0),             # 탑 · 정문
    ("rear", (36.0, 62.0, 1.7), (0.0, 12.0, 6.0), 26, 0.0),              # 뒤 오른쪽 3/4
    ("aerial", (-58.0, -46.0, 48.0), (0.0, 12.0, 0.0), 30, 0.0),          # 공중(H 평면 · 지붕)
    ("passage", (0.0, 0.9, 1.6), (0.0, 12.0, 2.6), 16, 1.2),             # 통로 안(반자돌림 · 受付口 · 통로 문)
    ("stair_bs1", (-9.6, 1.6, 1.6), (-8.4, 0.1, 2.7), 16, 3.0),          # 중앙 계단실 창(BS1) 안쪽, 계단참 밑 빈 곳(광선 확인: x −10.04…−6.24, y 0.22…1.82, z …3.16)
    ("wing_stair", (-25.25, 4.15, 1.7), (-28.6, 8.5, 3.0), 16, 4.0),    # 서쪽 날개 계단실: 남쪽 빈 띠(y 3.78–5.53) 동쪽 끝에서 북서로(왼쪽 계단 · 엄지기둥 x −26.8, 오른쪽 복도)
    #   v3.12: 예전 자리(−25.1, 2.2)는 복도 안이라 왼쪽 절반이 벽(x −26.52)과 문짝 DOOR_08 에 가렸다(광선 확인 q26)
]
INTERIOR = {"stair_bs1", "wing_stair"}
if VIEWS:                                                          # [[이름, 카메라, 바라보는 점, 렌즈, 노출], ...] → JSON 옆에 qa_<이름>.png
    import json
    SHOTS = [tuple(v) for v in json.load(open(VIEWS, encoding="utf-8"))]
    OUT, TAG = os.path.dirname(os.path.abspath(VIEWS)), "qa"
for name, loc, tgt, lens, ev in SHOTS:
    if ONLY and name not in ONLY:
        continue
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    sc.view_settings.exposure = ev
    inside = name in INTERIOR                                       # 창으로만 빛이 드는 실내: 표본을 늘린다
    cy.samples = (256 if PREVIEW else 1536) if inside else (64 if PREVIEW else 384)
    cy.adaptive_threshold = (0.03 if PREVIEW else 0.008) if inside else (0.05 if PREVIEW else 0.015)
    sc.render.filepath = os.path.join(OUT, f"{TAG}_{name}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name)
