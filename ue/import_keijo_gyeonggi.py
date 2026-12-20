"""경기도청(1910) UE 가져오기 — FBX + manifest (v3.13, 2026-12-20). 옛 GLB 블록아웃 가져오기를 대신한다.

실행(에디터를 닫고, 명령줄 커맨드렛):
  "<UE_5.8>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "<uproject>" -run=pythonscript
      -script="ue/import_keijo_gyeonggi.py" -unattended -nopause -nosplash -nullrhi
입력: out/ue/ (scripts/export_ue_gyeonggi.py)
  gyeonggi_building.fbx     Exterior_Shell · Interior_Shell · Windows · Door_Frames + UCX_<메시>_### (걸어 다닐 충돌)
  gyeonggi_doorleaves.fbx   DoorLeaf_## (원점 = 경첩, 문 상호작용은 나중 단계)
  gyeonggi_ue_manifest.json 재질 슬롯 → 질감(BC · ORM · N DirectX) · 색조 · 아치 벽돌 매개변수 · 문짝 배치
결과: /Game/OpenWorldSeoul/Keijo1938/Gyeonggi/<버전>/{Meshes, Textures, Materials}
  - 재질: M_KeijoPBR(BC × 색조, ORM, N) / M_KeijoArchBrick(+ 꼭짓점 색 'Col' 로 벽돌 장마다 밝기 · 색조 · 장 안 그라데이션 —
    Blender 렌더의 Random Per Island 와 같은 뜻) / M_KeijoFlat(질감 없는 슬롯) / M_KeijoGlass(반투명).
  - 충돌: UCX 단순 충돌(복합 충돌은 쓰지 않음). Nanite 끔(유리 · 반투명). UV 값이 커서(±60) 전체 정밀도 UV.
버전 폴더: Saved/import_keijo_gyeonggi.json {"version": "v3"} (없으면 v3).
"""
import json, os, unreal

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
BLD, ROOT = BLD.replace("\\", "/"), ROOT.replace("\\", "/")
UEDIR = f"{BLD}/out/ue"
SAVED = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir())
_cfg = os.path.join(SAVED, "import_keijo_gyeonggi.json")
VER = json.load(open(_cfg, encoding="utf-8"))["version"] if os.path.exists(_cfg) else "v3"
BASE = "/Game/OpenWorldSeoul/Keijo1938/Gyeonggi"
DEST = f"{BASE}/{VER}"
MESH, TEX, MAT = f"{DEST}/Meshes", f"{DEST}/Textures", f"{DEST}/Materials"
man = json.load(open(f"{UEDIR}/gyeonggi_ue_manifest.json", encoding="utf-8"))
AT = unreal.AssetToolsHelpers.get_asset_tools()
SME = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)   # 커맨드렛에서는 None 일 수 있다
LODLIB = next((L for L in (SME, getattr(unreal, "EditorStaticMeshLibrary", None)) if L is not None and hasattr(L, "get_lod_build_settings")), None)
EAL, MEL = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
res = {"version": VER, "log": [], "meshes": {}, "missing_slots": []}


def log(*a):
    s = " ".join(str(x) for x in a)
    res["log"].append(s)
    unreal.log(f"[keijo] {s}")


# 레거시 FBX 가져오기(FbxImportUI 옵션: 메시 따로 · UCX · 꼭짓점 색)를 쓰려고 Interchange FBX 를 끈다
unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 0")


def import_tasks(files, dest, options=None):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename, t.destination_path = f, dest
        t.automated, t.save, t.replace_existing = True, True, True
        if options is not None:
            t.options = options
        tasks.append(t)
    AT.import_asset_tasks(tasks)
    return [str(p) for t in tasks for p in t.imported_object_paths]


# ---------- 1) 질감 ----------
tex_cache = {}


def texture(folder, fn, kind):
    key = f"{folder}/{fn}"
    if key in tex_cache:
        return tex_cache[key]
    name = os.path.splitext(fn)[0]
    path = f"{TEX}/{name}"
    if not EAL.does_asset_exist(path):
        import_tasks([f"{ROOT}/{folder}/{fn}"], TEX)
    t = unreal.load_asset(path)
    if kind == "ORM":
        t.set_editor_property("srgb", False)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    elif kind == "N":
        t.set_editor_property("srgb", False)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        t.set_editor_property("flip_green_channel", False)          # 이미 DirectX(_N.png)
    EAL.save_loaded_asset(t)
    tex_cache[key] = t
    return t


# ---------- 2) 바탕 재질 ----------
def new_material(name):
    """있으면 식(노드)만 비우고 다시 짠다(MI · 메시가 참조 중이라 지우면 실패) — 다시 돌려도 같은 결과."""
    path = f"{MAT}/{name}"
    if EAL.does_asset_exist(path):
        m = unreal.load_asset(path)
        MEL.delete_all_material_expressions(m)
        return m
    return AT.create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def expr(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def mul(m, a, b, x, y, ao="", bo=""):
    e = expr(m, unreal.MaterialExpressionMultiply, x, y)
    MEL.connect_material_expressions(a, ao, e, "A")
    MEL.connect_material_expressions(b, bo, e, "B")
    return e


def lerp(m, a, b, alpha, x, y, ao="", bo="", alo=""):
    e = expr(m, unreal.MaterialExpressionLinearInterpolate, x, y)
    MEL.connect_material_expressions(a, ao, e, "A")
    MEL.connect_material_expressions(b, bo, e, "B")
    MEL.connect_material_expressions(alpha, alo, e, "Alpha")
    return e


def const(m, v, x, y):
    return expr(m, unreal.MaterialExpressionConstant, x, y, r=float(v))


def const3(m, v, x, y):
    return expr(m, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(*v, 1.0))


def pbr_master(name, arch=None):
    """BC × 색조(Tint) → 기본색, ORM(R AO · G 거칠기 · B 금속), N(노멀). arch = manifest arch_brick 이면 장마다 변화를 곱한다."""
    m = new_material(name)
    bc = expr(m, unreal.MaterialExpressionTextureSampleParameter2D, -1400, -200, parameter_name="BC")
    orm = expr(m, unreal.MaterialExpressionTextureSampleParameter2D, -1400, 200, parameter_name="ORM",
               sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    nn = expr(m, unreal.MaterialExpressionTextureSampleParameter2D, -1400, 500, parameter_name="N",
              sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    # v3.14: ORM(Masks 표본기)의 기본 질감은 TC_MASKS 여야 컴파일된다 — 엔진 WhiteSquareTexture(Color)는
    #   "Sampler type is Masks, should be Color" 로 바탕 재질이 깨져 모든 MI 가 기본(체커) 재질이 됐다(-nullrhi 가져오기에선 안 드러남).
    for t, d in ((bc, unreal.load_asset("/Engine/EngineResources/DefaultTexture")), (orm, ORM_DEFAULT),
                 (nn, unreal.load_asset("/Engine/EngineMaterials/DefaultNormal"))):
        t.set_editor_property("texture", d)
    tint = expr(m, unreal.MaterialExpressionVectorParameter, -1400, -450, parameter_name="Tint", default_value=unreal.LinearColor(1, 1, 1, 1))
    col = mul(m, bc, tint, -1100, -250, "RGB", "")
    if arch:
        vc = expr(m, unreal.MaterialExpressionVertexColor, -1400, -700)
        # 색조 섞기: 렌더(essentials per_brick_color)와 같은 색 셋 · 같은 양(R 1.0, G 0.7, B 0.45) — 질감 색에 비율로 곱함
        base = arch["tints_linear"]
        avg = [sum(t[i] for t in base) / 3 for i in range(3)]
        cur = col
        for i, (t, amt) in enumerate(zip(base, arch["tint_amounts"])):
            ratio = const3(m, [t[k] / max(avg[k], 1e-4) for k in range(3)], -1100, -900 - 150 * i)
            tinted = mul(m, cur, ratio, -900 + 150 * i, -700)
            a = mul(m, vc, const(m, amt, -1100, -1300 - 100 * i), -900 + 150 * i, -1100 - 100 * i, ("R", "G", "B")[i], "")
            cur = lerp(m, cur, tinted, a, -750 + 150 * i, -500)
        # 장 밝기(A → bri_range) × 장 안 그라데이션(월드 위치 잡음 + 장마다 다른 위치 = 옆 장과 이어지지 않음)
        bri = lerp(m, const(m, arch["bri_range"][0], -700, -1500), const(m, arch["bri_range"][1], -700, -1400), vc, -500, -1450, "", "", "A")
        wp = expr(m, unreal.MaterialExpressionWorldPosition, -1400, -1700)
        sc = mul(m, wp, const(m, 0.02, -1300, -1800), -1200, -1700)                     # cm → 2 / m (렌더 노이즈 Scale 2)
        off = mul(m, vc, const(m, 100.0, -1300, -1950), -1200, -1900, "RGB", "")
        pos = expr(m, unreal.MaterialExpressionAdd, -1050, -1800)
        MEL.connect_material_expressions(sc, "", pos, "A")
        MEL.connect_material_expressions(off, "", pos, "B")
        nz = expr(m, unreal.MaterialExpressionNoise, -900, -1800, scale=1.0, levels=1, output_min=0.0, output_max=1.0, turbulence=False)
        MEL.connect_material_expressions(pos, "", nz, "Position")
        g0, g1 = arch["gradient"]
        grd = lerp(m, const(m, g0, -700, -1750), const(m, g1, -700, -1650), nz, -500, -1700)
        k = mul(m, bri, grd, -350, -1550)
        col = mul(m, cur, k, -200, -400)
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    MEL.connect_material_property(orm, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(orm, "B", unreal.MaterialProperty.MP_METALLIC)
    MEL.connect_material_property(nn, "RGB", unreal.MaterialProperty.MP_NORMAL)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


def flat_master():
    m = new_material("M_KeijoFlat")
    c = expr(m, unreal.MaterialExpressionVectorParameter, -500, 0, parameter_name="Color", default_value=unreal.LinearColor(0.5, 0.5, 0.5, 1))
    r = expr(m, unreal.MaterialExpressionScalarParameter, -500, 200, parameter_name="Roughness", default_value=0.8)
    MEL.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


def glass_master():
    m = new_material("M_KeijoGlass")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE)
    m.set_editor_property("two_sided", True)
    MEL.connect_material_property(const3(m, (0.60, 0.79, 0.89), -400, 0), "", unreal.MaterialProperty.MP_BASE_COLOR)
    for prop, val, y in ((unreal.MaterialProperty.MP_OPACITY, 0.18, 150), (unreal.MaterialProperty.MP_ROUGHNESS, 0.05, 300),
                         (unreal.MaterialProperty.MP_SPECULAR, 0.5, 450), (unreal.MaterialProperty.MP_METALLIC, 0.0, 600)):
        MEL.connect_material_property(const(m, val, -400, y), "", prop)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


ORM_DEFAULT = next(texture(i["folder"], i["ORM"], "ORM") for i in man["materials"].values() if i.get("ORM"))   # TC_MASKS 질감
M_PBR = pbr_master("M_KeijoPBR")
M_ARCH = pbr_master("M_KeijoArchBrick", man.get("arch_brick"))
M_FLAT, M_GLASS = flat_master(), glass_master()
log("masters ok")


# ---------- 3) 슬롯별 재질 인스턴스 ----------
def instance(slot, info):
    if info.get("glass"):
        return M_GLASS
    name = "MI_" + slot.replace("__", "_")
    path = f"{MAT}/{name}"
    mi = unreal.load_asset(path) if EAL.does_asset_exist(path) else \
        AT.create_asset(name, MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    if info.get("BC"):
        MEL.set_material_instance_parent(mi, M_ARCH if slot.startswith("M_BrickArch") else M_PBR)
        for k in ("BC", "ORM", "N"):
            MEL.set_material_instance_texture_parameter_value(mi, k, texture(info["folder"], info[k], k))
        t = info.get("tint", [1, 1, 1])
        MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(t[0], t[1], t[2], 1))
    else:
        MEL.set_material_instance_parent(mi, M_FLAT)
        c = info.get("color", [0.5, 0.5, 0.5])
        MEL.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(c[0], c[1], c[2], 1))
    MEL.update_material_instance(mi)
    EAL.save_loaded_asset(mi)
    return mi


MI = {slot: instance(slot, info) for slot, info in man["materials"].items()}
log("instances", len(MI))

# ---------- 4) 메시 ----------
opts = unreal.FbxImportUI()
opts.set_editor_property("import_mesh", True)
opts.set_editor_property("import_materials", False)
opts.set_editor_property("import_textures", False)
opts.set_editor_property("import_as_skeletal", False)
opts.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
sd = opts.get_editor_property("static_mesh_import_data")
for k, v in (("combine_meshes", False), ("auto_generate_collision", False), ("generate_lightmap_u_vs", False),
             ("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE), ("build_nanite", False),
             ("remove_degenerates", False), ("one_convex_hull_per_ucx", True),
             ("import_uniform_scale", 100.0)):          # FBX(FBX_SCALE_UNITS)의 1 m 가 1 cm 로 들어왔다(첫 가져오기 65 cm 폭) → m → cm
    try:
        sd.set_editor_property(k, v)
    except Exception as e:                      # 엔진 판마다 속성 이름이 조금씩 다름
        log("opt skip", k, e)
paths = import_tasks([f"{UEDIR}/gyeonggi_building.fbx", f"{UEDIR}/gyeonggi_doorleaves.fbx"], MESH, opts)
log("imported", paths)

for p in EAL.list_assets(MESH, recursive=True, include_folder=False):
    a = unreal.load_asset(p)
    if not isinstance(a, unreal.StaticMesh):
        continue
    ns = a.get_editor_property("nanite_settings")
    ns.enabled = False
    a.set_editor_property("nanite_settings", ns)
    if LODLIB:
        bs = LODLIB.get_lod_build_settings(a, 0)
        bs.set_editor_property("use_full_precision_u_vs", True)    # UV 가 ±60 m 단위(매핑을 구워 넣음)
        bs.set_editor_property("generate_lightmap_u_vs", False)
        LODLIB.set_lod_build_settings(a, 0, bs)
    else:
        log("build-settings API 없음 — 전체 정밀도 UV 못 켬", p)
    slots = []
    for i, sm in enumerate(a.get_editor_property("static_materials")):
        sn = str(sm.get_editor_property("material_slot_name"))
        key = sn if sn in MI else next((k for k in MI if sn.startswith(k) or k.startswith(sn)), None)
        if key:
            a.set_material(i, MI[key])
        else:
            res["missing_slots"].append(f"{p}#{sn}")
        slots.append(sn)
    bsu = a.get_editor_property("body_setup")
    if bsu:
        bsu.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_DEFAULT)
    EAL.save_loaded_asset(a)
    b = a.get_bounding_box()
    agg = bsu.get_editor_property("agg_geom") if bsu else None
    res["meshes"][p] = {"min": [b.min.x, b.min.y, b.min.z], "max": [b.max.x, b.max.y, b.max.z], "tris": a.get_num_triangles(0),
                        "slots": slots, "convex": len(agg.get_editor_property("convex_elems")) if agg else 0}
log("meshes", len(res["meshes"]))
json.dump(res, open(os.path.join(SAVED, "import_keijo_gyeonggi_result.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
