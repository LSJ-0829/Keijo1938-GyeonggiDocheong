"""경기도청 GLB(+충돌 GLB) → 건물만 담은 .blend (Blender 헤드리스). 모델링 원칙: data/keijo1938/MODELING_PRINCIPLES.md

"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --factory-startup -P scripts/keijo1938/blend_gyeonggi.py [-- --render]
결과: out/keijo1938/gyeonggi/gyeonggi.blend  (단위 m, 원점 = 정면 중앙 지면, 정면 = -Y)
- 컬렉션: Exterior_Shell / Interior_Shell / Openings_Windows / Openings_Doors / Collision(UCX_, 와이어 표시·렌더 제외)
- 같은 원형을 쓰는 창·문은 메시 데이터를 공유(Alt+D 와 같음). 문짝 오브젝트 원점 = 경첩.
- UV: 면 방향별 상자 투영, 1 UV = 1 m (텍셀 밀도는 재질에서 512 px/m 로 통일)
"""
import bpy, bmesh, os, sys, math

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out", "keijo1938", "gyeonggi")
RENDER = "--render" in sys.argv

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"; sc.unit_settings.scale_length = 1.0

COLS = {}
for n in ("Exterior_Shell", "Interior_Shell", "Openings_Windows", "Openings_Doors", "Collision"):
    COLS[n] = bpy.data.collections.new(n); sc.collection.children.link(COLS[n])


def col_of(name):
    if name.startswith("UCX_"): return "Collision"
    if name.startswith(("EXT_", "DET_")): return "Exterior_Shell"
    if name.startswith(("INT_", "STAIR_")): return "Interior_Shell"
    if name.startswith("WIN_"): return "Openings_Windows"
    if name.startswith("DOOR_"): return "Openings_Doors"
    return None


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


new = import_glb(os.path.join(OUT, "gyeonggi.glb")) + import_glb(os.path.join(OUT, "gyeonggi_collision.glb"))
# 그룹 빈 객체(Exterior_Shell 등)를 풀고 컬렉션으로 옮긴다(월드 변환 유지)
for o in new:
    if o.type != "MESH":
        continue
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
    c = col_of(o.name)
    for uc in list(o.users_collection):
        uc.objects.unlink(o)
    COLS[c or "Exterior_Shell"].objects.link(o)
for o in new:
    if o.type == "EMPTY":
        bpy.data.objects.remove(o)

# v3.6g(asset-qa) 1) 축척 굽기: Sculta glTF 는 모양이 같은 상자류(창대·유리·문틀 등)를 메시 하나로 합치고 노드 축척으로 크기를 맞춘다
#   (예: 둥근 지붕창 몸 = 탑 오목부 벽돌 띠 메시 × (0.23, 10.5, 11.4)). 축척을 메시에 구워 넣는다 — 같은 (메시, 축척) 묶음은 계속 공유.
#   UV(1 UV = 1 m)는 반드시 이 뒤에 계산해야 실제 크기와 맞는다(전에는 늘어나 있었음).
from mathutils import Matrix
sgroups = {}
for o in bpy.data.objects:
    if o.type == "MESH" and any(abs(v - 1) > 1e-6 for v in o.scale):
        sgroups.setdefault((o.data.name, tuple(round(v, 6) for v in o.scale)), []).append(o)
for (mname, s), obs in sgroups.items():
    me = obs[0].data.copy()
    me.transform(Matrix.Diagonal((*s, 1.0)))
    for o in obs:
        o.data = me
        o.scale = (1.0, 1.0, 1.0)
print("SCALE baked", sum(len(v) for v in sgroups.values()), "objects,", len(sgroups), "meshes")


# 2) 메시 정리(메시 데이터 단위): flat 셰이딩 때문에 갈라 둔 정점을 다시 붙이고(Sculta 출력은 닫힌 다양체),
#   면적 0 면(짧은 변 → 녹임, 세 점이 한 줄인 삼각형 → 가장 긴 변 뒤집기)을 없앤 뒤 flat 셰이딩(모든 객체가 Sculta flat()).
def fix_slivers(bm, area=1e-9, rounds=6):
    for _ in range(rounds):
        es = set()
        for f in bm.faces:
            if f.calc_area() < area:
                e = max(f.edges, key=lambda e_: e_.calc_length())
                if len(e.link_faces) == 2:
                    es.add(e)
        if not es:
            break
        bmesh.ops.rotate_edges(bm, edges=list(es), use_ccw=False)
    return sum(1 for f in bm.faces if f.calc_area() < area)


cl = dict(merged=0, left=0, meshes=0)
done = set()
for o in bpy.data.objects:
    if o.type != "MESH" or o.data in done or o.name.startswith("UCX_"):
        continue
    done.add(o.data)
    me = o.data
    bm = bmesh.new(); bm.from_mesh(me)
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)          # 1e-5 는 float 반올림으로 9.6 µm 쌍을 놓침(v3.9 QA)
    bmesh.ops.dissolve_degenerate(bm, dist=2e-5, edges=bm.edges)
    cl["left"] += fix_slivers(bm)
    cl["merged"] += n0 - len(bm.verts); cl["meshes"] += 1
    bm.to_mesh(me); bm.free()
    if me.has_custom_normals:
        a = me.attributes.get("custom_normal")
        if a is not None:
            me.attributes.remove(a)
    me.shade_flat()
print("CLEAN", cl)

# 상자 투영 UV (메시 데이터 단위로 한 번만; 공유 메시는 같은 UV)
done = set()
for o in bpy.data.objects:
    if o.type != "MESH" or o.data in done or o.name.startswith("UCX_"):
        continue
    done.add(o.data)
    bm = bmesh.new(); bm.from_mesh(o.data)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for l in f.loops:
            p = l.vert.co
            l[uv].uv = (p.x, p.y) if ax == 2 else ((p.x, p.z) if ax == 1 else (p.y, p.z))
    bm.to_mesh(o.data); bm.free()

# 외벽의 실내 쪽 면 = 회반죽(외피 메시 안에서 재질 슬롯만 나눔). 면 중심을 법선 방향으로 2 cm 옮겨 외피 안쪽 영역이면 실내 면
sys.path.insert(0, os.path.join(os.path.dirname(OUT), "..", "..", "scripts", "keijo1938"))
from build_gyeonggi import INNER_T, Z_1F, PASSAGE_EXT_T
ext = bpy.data.objects["EXT_walls"]; plaster = bpy.data.objects["INT_structure"].active_material
ext.data.materials.append(plaster); slot = len(ext.data.materials) - 1
mw = ext.matrix_world; nin = 0
# v3.10 중앙 통로는 바깥 공간: 통로 쪽 면(정문·뒤 아치 옆면 포함)은 벽돌 그대로(47425 斷面·47438 廊下昇降口正面의 벽돌 켜)
inbox = lambda c, bs: any(b[0] <= c.x <= b[1] and b[2] <= c.y <= b[3] and b[4] <= c.z <= b[5] for b in bs)
for f in ext.data.polygons:
    c = mw @ (f.center + f.normal * 0.02)
    if c.z > Z_1F and any(b[0] <= c.x <= b[1] and b[2] <= c.y <= b[3] for b in INNER_T) and not inbox(c, PASSAGE_EXT_T):
        f.material_index = slot; nin += 1
print("EXT inner faces -> plaster", nin)
# 통로벽(INT_structure)의 통로 쪽 벽면 = 벽돌(천장 밑면은 회반죽 그대로)
ist = bpy.data.objects["INT_structure"]; brick = ext.data.materials[0]
ist.data.materials.append(brick); bslot = len(ist.data.materials) - 1
mwi = ist.matrix_world; nb = 0
for f in ist.data.polygons:
    nw = (mwi.to_3x3() @ f.normal).normalized()
    if abs(nw.z) < 0.5 and inbox(mwi @ (f.center + f.normal * 0.02), PASSAGE_EXT_T):
        f.material_index = bslot; nb += 1
print("INT passage faces -> brick", nb, brick.name)

for o in COLS["Collision"].objects:
    o.display_type = "WIRE"; o.hide_render = True
COLS["Collision"].hide_viewport = False
bpy.context.view_layer.layer_collection.children["Collision"].hide_viewport = True   # 기본은 숨김(눈 아이콘으로 켬)

# 창유리: glTF alphaMode BLEND(불투명도 0.18) → 안에서 바깥이 보이고, 빛·그림자도 통과
for m in bpy.data.materials:
    if m.name.startswith("M_Glass"):
        for k, v in (("surface_render_method", "BLENDED"), ("use_transparent_shadow", True), ("use_backface_culling", False)):
            if hasattr(m, k):
                setattr(m, k, v)
        m.diffuse_color = (*m.diffuse_color[:3], 0.18)              # 뷰포트(솔리드) 표시도 반투명
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None
        print("GLASS", m.name, "alpha", round(bsdf.inputs["Alpha"].default_value, 2) if bsdf else None,
              "linked", bool(bsdf and bsdf.inputs["Alpha"].is_linked), getattr(m, "surface_render_method", None))

stats = {n: len(c.objects) for n, c in COLS.items()}
shared = len({o.data for o in bpy.data.objects if o.type == "MESH"})
print("COLLECTIONS", stats, "mesh datablocks", shared)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "gyeonggi.blend"))

if RENDER:
    # 1930 사진(정면, 서남쪽에서) 비교용 + 실내 한 장
    world = bpy.data.worlds.new("W"); sc.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.8, 0.85, 1); world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sc.collection.objects.link(sun)
    sun.data.energy = 3.5; sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
    gnd = bpy.data.meshes.new("G"); bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=80); bm.to_mesh(gnd)
    g = bpy.data.objects.new("Ground", gnd); sc.collection.objects.link(g); g.location = (0, 0, -0.001)
    sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    sc.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Standard"
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
    for name, loc, rot, lens in (("front", (-38, -62, 6), (84, 0, -31), 35),
                                 ("tower", (-5, -15, 4.5), (82, 0, -18), 32),
                                 ("wing", (-20, -18, 5.0), (84, 0, 33), 28),
                                 ("rear", (25, 45, 6), (84, 0, 146), 30),
                                 ("towerrear", (9, 30, 18), (68, 0, 160), 35),
                                 ("corridor", (-20, 6.1, 2.75), (88, 0, -90), 18),
                                 ("stair", (-24.6, 3.9, 2.9), (80, 0, 69), 16),
                                 ("stairC", (-6.0, 6.6, 3.2), (85, 0, 150), 16),
                                 ("passage", (0, -1.5, 1.6), (88, 0, 0), 20),
                                 ("window_out", (11.0, 3.6, 2.3), (88, 0, 180), 22),          # 1층 앞방 안에서 정면 창 밖
                                 ("window_out2", (-12.0, 3.6, 6.6), (90, 0, 200), 22)):         # 2층 앞방 안에서 창 밖
        cam.location = loc; cam.rotation_euler = tuple(math.radians(v) for v in rot); cam.data.lens = lens
        sc.render.filepath = os.path.join(OUT, f"blend_{name}.png")
        bpy.ops.render.render(write_still=True)
    print("RENDERED")
