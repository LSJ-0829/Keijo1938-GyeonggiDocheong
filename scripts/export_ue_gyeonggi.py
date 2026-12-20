"""경기도청 → UE5 내보내기(FBX). 질감 입힌 gyeonggi.blend(이미지 PBR 판)에서 실행하고, .blend 는 저장하지 않는다(메모리에서만 합침).

"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --disable-autoexec out/gyeonggi.blend -P scripts/export_ue_gyeonggi.py

결과 out/ue/
  gyeonggi_building.fbx    Exterior_Shell · Interior_Shell · Windows · Door_Frames
                           + UCX_Exterior_Shell_### · UCX_Interior_Shell_### (blend 의 충돌 조각 이름 그대로 → UE 가 같은 이름 메시의 단순 충돌로 붙임)
  gyeonggi_doorleaves.fbx  DoorLeaf_## (문짝 + 그 문짝 유리, 원점 = 경첩) — 문 상호작용용으로 따로 둔다
  gyeonggi_ue_manifest.json 재질 슬롯 → 질감 파일(BC · ORM · N(DirectX)) · 문짝 배치(건물 로컬) · 평면 범위

- UV: apply_textures_gyeonggi.py 의 매핑 노드(타일 크기 · 벽돌 켜 오프셋 · 문짝 90° 회전)를 UV 에 구워 넣는다
  → UE 재질은 UV0 를 그대로 읽는다(재질마다 배율 값을 따로 둘 필요 없음). 값이 커서(±60) UE 쪽에서 전체 정밀도 UV 를 켠다.
- 좌표: 건물 로컬 m(X 오른쪽, Y 뒤, Z 위). FBX 단위 배율(FBX_SCALE_UNITS) → UE 에서 cm, UE (x, −y, z).
"""
import bpy, os, re, json, math, sys, zlib
import numpy as np
from mathutils import Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import essentials_gyeonggi as ESS                                    # 아치 벽돌 장 밝기 · 색조(렌더와 같은 값 → manifest)

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT = os.path.join(BLD, "out", "ue")
os.makedirs(OUT, exist_ok=True)
LEAF = re.compile(r"DOOR_(\d+)_leaf_(\d+)$")
LGLASS = re.compile(r"DOOR_(\d+)_glass_(\d+)$")


def coll(o):
    return o.users_collection[0].name if o.users_collection else ""


# ---------- 1) 재질 정보(UE 용) + 매핑 노드 → UV 굽기 ----------
def mapping_of(m):
    if not m or not m.node_tree:
        return None
    mp = next((n for n in m.node_tree.nodes if n.type == "MAPPING"), None)
    if not mp:
        return None
    assert mp.vector_type == "POINT"
    return (tuple(mp.inputs["Location"].default_value), tuple(mp.inputs["Rotation"].default_value), tuple(mp.inputs["Scale"].default_value))


MATS = {}
for m in bpy.data.materials:
    if not m.node_tree or m.users == 0:
        continue
    bc = next((n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and n.image.name.endswith("_BC.png")), None)
    info = {"glass": "glass" in m.name.lower()}
    if bc:
        folder = os.path.dirname(bpy.path.abspath(bc.filepath))
        stem = os.path.basename(bc.filepath)[:-len("_BC.png")]
        info.update(folder=os.path.relpath(folder, ROOT).replace("\\", "/"), stem=stem,
                    BC=f"{stem}_BC.png", ORM=f"{stem}_ORM.png", N=f"{stem}_N.png",
                    tint=list(m["tint"]) if "tint" in m else [1.0, 1.0, 1.0])
        for k in ("ORM", "N"):
            assert os.path.exists(os.path.join(folder, info[k])), (m.name, info[k])
    info["mapping"] = mapping_of(m)
    info["color"] = list(m.diffuse_color)[:3]
    MATS[m.name] = info

baked, nfaces = set(), 0
for o in bpy.data.objects:
    if o.type != "MESH" or o.data in baked or coll(o) == "Collision":
        continue
    me = o.data; baked.add(me)
    uvl = me.uv_layers.active
    if not uvl:
        continue
    maps = [MATS.get(m.name, {}).get("mapping") if m else None for m in me.materials]
    for p in me.polygons:
        mp = maps[p.material_index] if p.material_index < len(maps) else None
        if not mp:
            continue
        (lx, ly, _), (rx, ry, rz), (sx, sy, _) = mp
        assert abs(rx) < 1e-6 and abs(ry) < 1e-6
        c, s = math.cos(rz), math.sin(rz)
        for li in p.loop_indices:
            u, v = uvl.data[li].uv
            x, y = u * sx, v * sy                                    # Blender 매핑(POINT): 배율 → 회전 → 이동
            uvl.data[li].uv = (x * c - y * s + lx, x * s + y * c + ly)
        nfaces += 1
print("UV baked faces", nfaces, "meshes", len(baked))

for m in bpy.data.materials:                                         # FBX 에는 슬롯 이름만(질감 경로 없음)
    if m.node_tree and m.users:
        col = m.diffuse_color
        m.node_tree.nodes.clear()
        out = m.node_tree.nodes.new("ShaderNodeOutputMaterial")
        b = m.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
        b.inputs["Base Color"].default_value = col
        m.node_tree.links.new(b.outputs[0], out.inputs["Surface"])


# ---------- 2) 합치기 ----------
def bake_xform(o, M=None):
    o.data = o.data.copy()
    o.data.transform(M if M is not None else o.matrix_world)
    o.matrix_world = Matrix.Identity(4)


ARCH_ISLANDS = [0]


def bake_brick_col(o):
    """v3.13 아치 벽돌 장마다 색(사용자 지시 2026-12-20 「벽돌 하나하나 연속 그라데이션, 옆 벽돌과 이어지지 않게」)을 UE 로:
    M_BrickArch 면의 섬(맞닿은 면 묶음 = 벽돌 한 장)마다 난수 4 개를 꼭짓점 색 'Col'(sRGB 바이트 = 난수)에 굽는다.
    R · G · B = 색조 섞기(렌더의 Random Per Island 흰 잡음 R · G · B), A = 장 밝기. 그 밖 면은 흰색(1, 1, 1, 1)."""
    me = o.data
    idx = {i for i, m in enumerate(me.materials) if m and m.name.startswith("M_BrickArch")}
    ca = me.color_attributes.get("Col") or me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
    nl = len(me.loops)
    arr = np.ones((nl, 4), dtype=np.float32)
    if idx:
        parent = {}
        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a
        faces = [p for p in me.polygons if p.material_index in idx]
        for p in faces:
            vs = list(p.vertices)
            for v in vs:
                parent.setdefault(v, v)
            r0 = find(vs[0])
            for v in vs[1:]:
                r = find(v)
                if r != r0:
                    parent[r] = r0
        col = {}
        for p in faces:
            r = find(p.vertices[0])
            if r not in col:
                h = zlib.crc32(f"{o.name}:{len(col)}".encode())
                col[r] = [((h >> (8 * k)) & 255) / 255.0 for k in range(4)]
            arr[list(p.loop_indices)] = col[r]
        ARCH_ISLANDS[0] += len(col)
    ca.data.foreach_set("color_srgb", arr.ravel())


def join(objs, name):
    objs = [o for o in objs if o.type == "MESH"]
    for o in objs:
        bake_xform(o)
        bake_brick_col(o)
    with bpy.context.temp_override(active_object=objs[0], object=objs[0], selected_objects=objs, selected_editable_objects=objs):
        bpy.ops.object.join()
    ob = objs[0]
    ob.name = name; ob.data.name = name
    return ob


def unhide(lc):                                                       # 숨긴/뺀 컬렉션(충돌 등)도 뷰 레이어에 넣어야 고르고 합칠 수 있다
    lc.exclude = False; lc.hide_viewport = False
    for c in lc.children:
        unhide(c)


unhide(bpy.context.view_layer.layer_collection)
for c in bpy.data.collections:
    c.hide_viewport = False; c.hide_select = False
objs = [o for o in bpy.data.objects if o.type == "MESH"]
for o in objs:
    o.hide_viewport = False; o.hide_select = False
    if o.name in bpy.context.view_layer.objects:
        o.hide_set(False)
by = {}
for o in objs:
    by.setdefault(coll(o), []).append(o)
leaves = sorted((o for o in by.get("Openings_Doors", []) if LEAF.match(o.name)), key=lambda o: o.name)
lglass = {LGLASS.match(o.name).groups(): o for o in by.get("Openings_Doors", []) if LGLASS.match(o.name)}
door_static = [o for o in by.get("Openings_Doors", []) if not LEAF.match(o.name) and not LGLASS.match(o.name)]
ucx = sorted(by.get("Collision", []), key=lambda o: o.name)

# 문짝: (문짝 메시, 유리 메시, 유리 상대 위치) 이 같으면 한 에셋을 같이 쓴다. 에셋 원점 = 경첩
combos, leaf_rows, used_glass = {}, [], []
for L in leaves:
    t, i = LEAF.match(L.name).groups()
    G = lglass.get((t, i))
    if G:
        used_glass.append(G)
    rel = (L.matrix_world.inverted() @ G.matrix_world) if G else None
    key = (L.data.name, G.data.name if G else None, tuple(round(v, 4) for row in rel for v in row) if rel else None)
    if key not in combos:
        name = f"DoorLeaf_{len(combos):02d}"
        a = bpy.data.objects.new(name, L.data.copy()); bpy.context.scene.collection.objects.link(a)
        parts = [a]
        if G:
            g = bpy.data.objects.new(name + "_g", G.data.copy()); bpy.context.scene.collection.objects.link(g)
            g.data.transform(rel); parts.append(g)
            with bpy.context.temp_override(active_object=a, object=a, selected_objects=parts, selected_editable_objects=parts):
                bpy.ops.object.join()
        a.data.name = name
        combos[key] = a
    loc, rot, sca = L.matrix_world.decompose()
    e = rot.to_euler("XYZ")
    leaf_rows.append({"node": L.name, "asset": combos[key].name, "loc_m": [round(v, 4) for v in loc],
                      "rot_deg": [round(math.degrees(v), 3) for v in e], "scale": [round(v, 4) for v in sca]})
door_static += [g for g in lglass.values() if g not in used_glass]   # 짝 없는 유리는 고정 부분으로
for o in leaves + used_glass:
    bpy.data.objects.remove(o)

# 정문 꽃줄(사용자 에셋, Entrance_Festoon_Ornament): 바깥 껍질에 합친다. 재질 이름 .001 은 본 재질로, UV 이름은 건물과 같게.
fest = by.get("Entrance_Festoon_Ornament", [])
uvname = next((o.data.uv_layers.active.name for o in by["Exterior_Shell"] if o.data.uv_layers.active), "UVMap")
for o in fest:
    for i, m in enumerate(o.data.materials):
        base = re.sub(r"\.\d{3}$", "", m.name) if m else None
        if m and base != m.name and base in bpy.data.materials:
            o.data.materials[i] = bpy.data.materials[base]
    if o.data.uv_layers.active and o.data.uv_layers.active.name != uvname:
        o.data.uv_layers.active.name = uvname
print("FESTOON", [o.name for o in fest])
shell_e = join(by["Exterior_Shell"] + fest, "Exterior_Shell")
shell_i = join(by["Interior_Shell"], "Interior_Shell")
wins = join(by["Openings_Windows"], "Windows")
dframes = join(door_static, "Door_Frames")
for u in ucx:
    if u.matrix_world != Matrix.Identity(4):
        bake_xform(u)


def bbox(o):
    vs = [v.co for v in o.data.vertices]
    return [[round(min(c[i] for c in vs), 4) for i in range(3)], [round(max(c[i] for c in vs), 4) for i in range(3)]]


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


# ---------- 3) FBX ----------
FBX = dict(use_selection=True, object_types={"MESH"}, use_mesh_modifiers=True, mesh_smooth_type="FACE", use_triangles=True,
           use_tspace=False, use_custom_props=False, add_leaf_bones=False, bake_anim=False, path_mode="STRIP",
           apply_scale_options="FBX_SCALE_UNITS", axis_forward="-Z", axis_up="Y", colors_type="SRGB")


def export(obs, fn):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in obs:
        o.hide_set(False); o.hide_viewport = False; o.hide_render = False
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    path = os.path.join(OUT, fn)
    bpy.ops.export_scene.fbx(filepath=path, **FBX)
    return os.path.getsize(path)


building = [shell_e, shell_i, wins, dframes]
sz1 = export(building + ucx, "gyeonggi_building.fbx")
sz2 = export(list(combos.values()), "gyeonggi_doorleaves.fbx")

doors = json.load(open(os.path.join(BLD, "out", "gyeonggi_doors.json"), encoding="utf-8"))["doors"]
dmeta = {d["node"]: d for d in doors}
for r in leaf_rows:
    d = dmeta.get(r["node"], {})
    r.update({k: d.get(k) for k in ("kind", "floor", "open_deg", "yaw_closed_deg", "leaf_w", "leaf_h")})

used = sorted({m.name for o in building + list(combos.values()) for m in o.data.materials if m})
man = {
    "note": "건물 로컬 m: X 오른쪽(정면에서), Y 뒤, Z 위. UE 에셋 = (100x, -100y, 100z) cm. UV 는 매핑을 구워 넣음(UV0 그대로 샘플).",
    "fbx": {"building": "gyeonggi_building.fbx", "doorleaves": "gyeonggi_doorleaves.fbx"},
    "meshes": {o.name: {"bbox_m": bbox(o), "tris": tris(o), "slots": [m.name for m in o.data.materials if m]} for o in building},
    "ucx": {"Exterior_Shell": sum(1 for u in ucx if u.name.startswith("UCX_Exterior_Shell_")),
            "Interior_Shell": sum(1 for u in ucx if u.name.startswith("UCX_Interior_Shell_"))},
    "doorleaf_assets": {a.name: {"bbox_m": bbox(a), "tris": tris(a), "slots": [m.name for m in a.data.materials if m]} for a in combos.values()},
    "doorleaves": leaf_rows,
    "arch_brick": {"vertex_color": "Col: R,G,B = 색조 섞기 난수, A = 장 밝기 난수(섬 = 벽돌 한 장)", "bri_range": list(ESS.BRI_RANGE),
                   "tints_linear": [list(t) for t in ESS.BRICK_TINTS], "tint_amounts": [1.0, 0.7, 0.45], "gradient": [0.8, 1.2], "islands": ARCH_ISLANDS[0]},
    "materials": {k: {kk: vv for kk, vv in MATS[k].items() if kk != "mapping"} for k in used},
    "plan_bbox_m": [[min(bbox(o)[0][i] for o in building) for i in range(3)], [max(bbox(o)[1][i] for o in building) for i in range(3)]],
}
json.dump(man, open(os.path.join(OUT, "gyeonggi_ue_manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("EXPORT building.fbx", sz1, "doorleaves.fbx", sz2, "leaf assets", len(combos), "leaves", len(leaf_rows), "ucx", len(ucx))
for o in building:
    print("  ", o.name, tris(o), bbox(o), len(o.data.materials))
print("PLAN", man["plan_bbox_m"])
