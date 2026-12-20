"""경기도청 렌더 단계 재질 = Blender 5.2 'Online Essentials' 재질(Blender Foundation, CC0)로 바꿔 끼우기.

- 내려받은 곳: https://cdn.extensions.blender.org/asset-libraries/essentials/ (Blender 의 bpy.types.AssetLibrary.online_assets_url())
  → assets/blender_essentials/materials/*.blend (색인 _v1/assets-00000.json 의 SHA256 과 대조함).
- Essentials 재질은 절차형(노드) 재질이라 UE 로는 그대로 못 간다. 그래서 **렌더(.blend · Cycles) 단계에만** 쓴다.
  UE 는 out/textures 의 PBR 이미지(BC/ORM/N, 이음매 없는 타일)를 쓴다(ue/import_keijo_gyeonggi.py).
- 좌표: blend_gyeonggi.py 의 상자 투영 UV(1 UV = 1 m)를 Vector 입력으로 넣는다 → 객체가 달라도 무늬가 이어진다.
  Essentials 그룹은 입력 좌표 길이가 0.5 이하이면 객체 좌표로 바꿔 버리므로(Bricks: Math.030/032 GREATER_THAN 0.5),
  Z 에 100 을 더해 늘 0.5 를 넘게 한다(무늬는 X·Y 만 쓰므로 모양은 같다).
- 벽돌: 'Bricks - Regular' 그룹은 한 켜 걸러 길이 2 배(Stretch Factor 2) · ¼ 어긋남(Regular Offset 0.25) = 영국식 쌓기.
  치수는 BRICK_COURSES.md · out/textures/brick/keijo1909_english/meta.json: 켜 0.0697, 마구리 피치 0.11805(길이 피치 0.2361), 줄눈 0.0091.
  켜 맞춤: 47425 켜 자 0 켜 = 모델 Z −0.20 → Vector Y = v − Z0.
- 색: 컬러 사진으로 맞춘 기존 질감(out/textures/*/..._BC.png)의 선형 평균색에서 출발해, 견본 비교(기존 | Essentials 나란히)로
  벽돌 편차 · 나무 결 대비(Wood Contrast −1.0, Scale 2.5)를 맞췄다(재질 판정은 그대로, 무늬만 Essentials).
"""
import os

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
ESS = os.path.join(BLD, "assets", "blender_essentials", "materials")   # 레포에 포함(CC0) — assets/blender_essentials/README.md
Z0 = -0.20
ZLIFT = 100.0

# 우리 재질 키 → (Essentials 파일, Essentials 재질, 그룹 출력, 그룹 입력값, 좌표 설정)
#   좌표 설정: z0 = 켜 맞춤(Y 에서 뺌), swap = U·V 바꿈(결을 세로로)
SPEC = {
    "M_Brick": ("materials__bricks.blend", "Bricks - Regular", "BSDF", {
        "Base Color": (0.26, 0.072, 0.042, 1), "Color Variation": 0.6, "Grout Color": (0.30, 0.28, 0.25, 1), "Roughness": 0.85,
        "Bump": 1.0, "Scale": 1.0, "Displacement": False, "Width": 0.11805, "Height": 0.0697, "Depth": 0.006,
        "Corner Roundness": 0.002, "Bevel": 0.003, "Bevel Roundness": 0.5, "Grout Width": 0.0091,
        "Stretch Frequency": 2, "Stretch Factor": 2.0, "Regular Offset Frequency": 2, "Regular Offset": 0.25,
        "Staggered Offset": 0.0, "Random Width": 0.0, "Random Height": 0.0, "Random Offset": 0.0, "Random Rotation": 0.15, "Seed": 7.0},
        dict(z0=Z0)),
    "M_BrickArch": ("materials.blend", "Concrete - Clean", "BSDF", {             # 쐐기 벽돌(형상 · 줄눈 홈): 쌓기 무늬 없이 벽돌 색 · 결만
        "Base Color": (0.205, 0.058, 0.034, 1), "Roughness": 0.85, "Bump": 0.6, "Scale": 1.0}, dict(per_brick=True)),
    "M_Mortar": ("materials.blend", "Concrete - Clean", "BSDF", {                # 아치 줄눈 속: 벽 'Bricks - Regular' 의 Grout Color 와 같은 색
        "Base Color": (0.30, 0.28, 0.25, 1), "Roughness": 0.92, "Bump": 0.4, "Scale": 1.0}, {}),
    "M_Stone": ("materials.blend", "Concrete - Clean", "BSDF", {
        "Base Color": (0.61, 0.56, 0.45, 1), "Roughness": 0.78, "Bump": 0.5, "Scale": 1.0}, {}),
    "M_Granite": ("materials.blend", "Concrete - Clean", "BSDF", {
        "Base Color": (0.40, 0.378, 0.341, 1), "Roughness": 0.75, "Bump": 0.7, "Scale": 4.0}, {}),
    "M_InteriorPlaster": ("materials.blend", "Concrete - Clean", "BSDF", {
        "Base Color": (0.715, 0.678, 0.574, 1), "Roughness": 0.9, "Bump": 0.25, "Scale": 0.7}, {}),
    "M_Concrete": ("materials.blend", "Concrete - Clean", "BSDF", {
        "Base Color": (0.32, 0.31, 0.27, 1), "Roughness": 0.85, "Bump": 0.6, "Scale": 1.0}, {}),
    "M_RoofSlate": ("materials__tiles.blend", "Tiles - Regular", "BSDF", {       # 일본 슬레이트(玄昌石) 폭 0.20 · 노출 0.115(slate_jp)
        "Base Color": (0.050, 0.058, 0.071, 1), "Color Variation": 0.3, "Roughness": 0.62, "Coat Weight": 0.0,
        "Grout Color": (0.015, 0.016, 0.018, 1), "Grout Roughness": 0.8, "Bump": 1.0, "Scale": 1.0, "Displacement": False,
        "Width": 0.20, "Height": 0.115, "Depth": 0.004, "Corner Roundness": 0.001, "Bevel": 0.002, "Bevel Roundness": 0.0,
        "Grout Width": 0.003, "Stretch Factor": 1.0, "Regular Offset": 0.5, "Random Rotation": 0.1, "Seed": 3.0}, {}),
    "M_StairWood": ("materials__wood.blend", "Wooden Boards - Strip", "BSDF", {   # 참나무 마루널 폭 0.125(wood_stair_oak)
        "Base Color": (0.13, 0.06, 0.024, 1), "Coat Weight": 0.2, "Coat Roughness": 0.4, "Bump": 1.0, "Scale": 1.0,
        "Length": 1.8, "Width": 0.125, "Regular Offset": 0.5, "Staggered Offset": 0.0}, {}),
    "M_DoorLeaf": ("materials__wood.blend", "Wood - Plywood", "Shader", {
        "Base Color": (0.075, 0.033, 0.012, 1), "Contrast": -1.0, "Coat Weight": 0.4, "Coat Roughness": 0.35, "Bump": 1.0, "Scale": 2.5},
        dict(swap=True)),
    "M_DoorFrame": ("materials__wood.blend", "Wood - Plywood", "Shader", {
        "Base Color": (0.10, 0.045, 0.017, 1), "Contrast": -1.0, "Coat Weight": 0.3, "Coat Roughness": 0.4, "Bump": 1.0, "Scale": 2.5},
        dict(swap=True)),
    "M_CornicePaint": ("materials.blend", "Plastic", "BSDF", {                    # 나무 처마 짙은 칠(__PHO) = 칠한 면
        "Base Color": (0.033, 0.019, 0.013, 1), "Roughness": 0.55, "Subsurface Weight": 0.0, "Scale": 1.0,
        "Granulate Amount": 0.05, "Granulate Color": (0.02, 0.012, 0.008, 1), "Micro Detail Strength": 0.5}, {}),
    "M_WindowFrame": ("materials.blend", "Plastic", "BSDF", {                     # 흰 칠 창틀
        "Base Color": (0.84, 0.82, 0.74, 1), "Roughness": 0.45, "Subsurface Weight": 0.0, "Scale": 1.0,
        "Granulate Amount": 0.0, "Micro Detail Strength": 0.4}, {}),
    "M_WroughtIron": ("materials.blend", "Plastic", "BSDF", {                     # 검은 칠 단철(칠한 면이라 금속 아님)
        "Base Color": (0.011, 0.010, 0.0115, 1), "Roughness": 0.5, "Subsurface Weight": 0.0, "Scale": 1.0,
        "Granulate Amount": 0.1, "Granulate Color": (0.03, 0.02, 0.015, 1), "Micro Detail Strength": 0.6}, {}),
    "M_RidgeMetal": ("materials__metal.blend", "Metal - Galvanized", "BSDF", {    # 아연 용마루
        "Base Color": (0.20, 0.21, 0.22, 1), "Roughness": 0.55, "Bump": 1.0, "Scale": 1.0}, {}),
    "M_Paving": ("materials__bricks.blend", "Bricks - Natural", "BSDF", {         # 통로 화강석 포장(granite_setts 0.20 × 0.12)
        "Base Color": (0.27, 0.254, 0.21, 1), "Color Variation": 0.6, "Grout Color": (0.06, 0.055, 0.05, 1), "Roughness": 0.85,
        "Bump": 1.0, "Scale": 1.0, "Displacement": False, "Width": 0.20, "Height": 0.12, "Depth": 0.008,
        "Corner Roundness": 0.01, "Bevel": 0.01, "Bevel Roundness": 0.5, "Grout Width": 0.012, "Stretch Factor": 1.0,
        "Regular Offset": 0.5, "Random Width": 0.3, "Random Height": 0.15, "Random Offset": 0.4, "Random Rotation": 0.3, "Seed": 11.0}, {}),
    "M_Glass": ("materials.blend", "Glass", "BSDF", {
        "Base Color": (0.90, 0.93, 0.91, 1), "Roughness": 0.0, "IOR": 1.52, "Thin Wall": False, "Transmission Weight": 1.0, "Shadows": 1.0}, {}),
}   # M_VentDark 는 그대로(검은 환기구 안쪽)


def key_of(name):
    base = name.split(".")[0].split("__")[0]
    return base if base in SPEC else None


def load_sources(bpy):
    """필요한 Essentials 재질을 붙여 오고 {(파일, 재질): 그룹 노드} 를 돌려준다."""
    need = {}
    for fn, mat, *_ in SPEC.values():
        need.setdefault(fn, set()).add(mat)
    got = {}
    for fn, mats in need.items():
        with bpy.data.libraries.load(os.path.join(ESS, fn), link=False) as (src, dst):
            dst.materials = [m for m in src.materials if m in mats]
        for m in dst.materials:
            g = next(n for n in m.node_tree.nodes if n.type == "GROUP")
            got[(fn, m.name.split(".")[0] if m.name not in mats else m.name)] = (m, g)
    return got


# 아치 쐐기 벽돌 장마다 색(사용자 지시 2026-12-20 「각 벽돌 하나하나 연속적인 그라데이션, 바로 옆 벽돌이랑 이어지지 않게」):
#   쐐기 벽돌은 낱장 = 메시 섬(v3.12b) → Cycles 'Random Per Island' + 인스턴스 'Random' 으로 장마다 난수 셋(흰 노이즈).
#   장 색 = 기본색에서 주황 · 짙은 적갈 · 분홍 쪽으로 섞고 밝기 0.70–1.25 배(벽 'Bricks - Regular' Color Variation 0.6 과 비슷한 폭).
#   장 안 그라데이션 = 물체 좌표 노이즈(한 무늬 ≈ 0.5 m, 벽돌 한 장 안에서는 한쪽으로 기우는 연속 변화)를 장마다 다른 곳에서 읽어 0.80–1.20 배
#   → 장 안에서는 연속, 이웃 장과는 경계에서 끊김. UE 는 같은 규칙을 정점색으로 구워 넣는다(export_ue_gyeonggi.py).
BRI_RANGE = (0.79, 1.41)                                   # 아치 벽돌 장 밝기 범위(UE 재질도 같은 값, export manifest)
BRICK_TINTS = ((0.235, 0.080, 0.036), (0.165, 0.047, 0.031), (0.215, 0.060, 0.050))   # 주황 · 짙은 적갈 · 분홍(선형 RGB)


def per_brick_color(nt, g, base):
    N, L = nt.nodes.new, nt.links.new
    geo = N("ShaderNodeNewGeometry"); geo.location = (-1500, 500)
    obi = N("ShaderNodeObjectInfo"); obi.location = (-1500, 300)
    seed = N("ShaderNodeCombineXYZ"); seed.location = (-1300, 450)
    L(geo.outputs["Random Per Island"], seed.inputs["X"]); L(obi.outputs["Random"], seed.inputs["Y"]); seed.inputs["Z"].default_value = 0.37
    wn = N("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "3D"; wn.location = (-1100, 450)
    L(seed.outputs[0], wn.inputs["Vector"])
    wn2 = N("ShaderNodeTexWhiteNoise"); wn2.noise_dimensions = "3D"; wn2.location = (-1100, 250)   # 둘째 난수 셋(밝기 · 노이즈 자리)
    sc2 = N("ShaderNodeVectorMath"); sc2.operation = "ADD"; sc2.location = (-1300, 250); sc2.inputs[1].default_value = (5.1, 2.3, 7.7)
    L(seed.outputs[0], sc2.inputs[0]); L(sc2.outputs[0], wn2.inputs["Vector"])
    sepc = N("ShaderNodeSeparateColor"); sepc.location = (-900, 450); L(wn.outputs["Color"], sepc.inputs[0])
    col = None
    prev = N("ShaderNodeRGB"); prev.location = (-900, 650); prev.outputs[0].default_value = base
    col = prev.outputs[0]
    for i, (tint, amt) in enumerate(zip(BRICK_TINTS, (1.0, 0.7, 0.45))):
        t = N("ShaderNodeRGB"); t.location = (-700 + 150 * i, 800); t.outputs[0].default_value = (*tint, 1)
        f = N("ShaderNodeMath"); f.operation = "MULTIPLY"; f.location = (-700 + 150 * i, 600); f.inputs[1].default_value = amt
        L(sepc.outputs[("Red", "Green", "Blue")[i]], f.inputs[0])
        mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.location = (-600 + 150 * i, 650)
        L(f.outputs[0], mx.inputs["Factor"]); L(col, mx.inputs["A"]); L(t.outputs[0], mx.inputs["B"])
        col = mx.outputs["Result"]
    # 장 밝기 0.79–1.41(v3.13: 옛 0.70–1.25 에서 ×1.13 — 사용자 지적 「아치 벽돌이 짙어 보인다」, 같은 빛 렌더 실측 벽돌 면 sRGB 휘도
    #   아치 0.481 ↔ 벽 0.509 = 선형 13 % 어둡다. 줄눈 폭도 벽과 같게 BJW 9.1 mm 로 고침)
    bri = N("ShaderNodeMapRange"); bri.location = (-700, 250)
    L(wn2.outputs["Value"], bri.inputs["Value"]); bri.inputs["To Min"].default_value = BRI_RANGE[0]; bri.inputs["To Max"].default_value = BRI_RANGE[1]
    tc = N("ShaderNodeTexCoord"); tc.location = (-1300, 0)
    off = N("ShaderNodeVectorMath"); off.operation = "MULTIPLY_ADD"; off.location = (-1100, 0)
    L(wn2.outputs["Color"], off.inputs[0]); off.inputs[1].default_value = (61.0, 47.0, 53.0); L(tc.outputs["Object"], off.inputs[2])
    nz = N("ShaderNodeTexNoise"); nz.noise_dimensions = "3D"; nz.location = (-900, 0)
    nz.inputs["Scale"].default_value = 2.0; nz.inputs["Detail"].default_value = 0.0; nz.inputs["Roughness"].default_value = 0.5
    L(off.outputs[0], nz.inputs["Vector"])
    grd = N("ShaderNodeMapRange"); grd.location = (-700, 0)                  # 장 안 0.80–1.20(노이즈 0.3–0.7 → 선형)
    grd.inputs["From Min"].default_value = 0.30; grd.inputs["From Max"].default_value = 0.70
    grd.inputs["To Min"].default_value = 0.80; grd.inputs["To Max"].default_value = 1.20
    L(nz.outputs["Fac"], grd.inputs["Value"])
    k = N("ShaderNodeMath"); k.operation = "MULTIPLY"; k.location = (-450, 150); L(bri.outputs[0], k.inputs[0]); L(grd.outputs[0], k.inputs[1])
    mul = N("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.location = (-150, 450)
    mul.inputs["Factor"].default_value = 1.0
    L(col, mul.inputs["A"])
    kc = N("ShaderNodeCombineColor"); kc.location = (-300, 150)
    for ch in ("Red", "Green", "Blue"):
        L(k.outputs[0], kc.inputs[ch])
    L(kc.outputs[0], mul.inputs["B"])
    L(mul.outputs["Result"], g.inputs["Base Color"])


def rebuild(bpy, m, src_group, out_name, params, vec):
    """우리 재질(이름·슬롯 그대로)의 노드를 Essentials 그룹 하나로 바꾼다."""
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (500, 0)
    g = nt.nodes.new("ShaderNodeGroup"); g.node_tree = src_group.node_tree; g.location = (200, 0)
    for i in src_group.inputs:                                    # 원 재질 값부터(메뉴 소켓 등은 건너뜀)
        if i.is_linked or not hasattr(i, "default_value"):
            continue
        try:
            g.inputs[i.name].default_value = i.default_value
        except (TypeError, KeyError, AttributeError):
            pass
    for k, v in params.items():
        g.inputs[k].default_value = v
    if "Vector" in g.inputs:
        uv = nt.nodes.new("ShaderNodeUVMap"); uv.location = (-700, 0)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-500, 0)
        com = nt.nodes.new("ShaderNodeCombineXYZ"); com.location = (-100, 0)
        nt.links.new(uv.outputs["UV"], sep.inputs[0])
        u, v = sep.outputs["X"], sep.outputs["Y"]
        if vec.get("z0"):
            sub = nt.nodes.new("ShaderNodeMath"); sub.operation = "SUBTRACT"; sub.location = (-300, -80)
            nt.links.new(v, sub.inputs[0]); sub.inputs[1].default_value = vec["z0"]; v = sub.outputs[0]
        if vec.get("swap"):
            u, v = v, u
        nt.links.new(u, com.inputs["X"]); nt.links.new(v, com.inputs["Y"]); com.inputs["Z"].default_value = ZLIFT
        nt.links.new(com.outputs[0], g.inputs["Vector"])
    if vec.get("per_brick"):
        per_brick_color(nt, g, params["Base Color"])
    nt.links.new(g.outputs[out_name], out.inputs["Surface"])
    m.displacement_method = "BUMP"                                # 큰 면이라 참 변위 대신 범프만
    m["render_material"] = f"Blender Essentials: {src_group.node_tree.name}"


def apply(bpy):
    src = load_sources(bpy)
    done = []
    for m in list(bpy.data.materials):
        k = key_of(m.name)
        if not k or m.library or not m.node_tree or m.name in {s[0].name for s in src.values()}:
            continue
        fn, mat, out_name, params, vec = SPEC[k]
        sm, sg = src[(fn, mat)]
        rebuild(bpy, m, sg, out_name, params, vec)
        done.append(f"{m.name} <- {mat}")
    for sm, _ in src.values():                                   # 붙여 온 원 재질은 지운다(그룹은 우리 재질이 씀)
        if sm.users == 0:
            bpy.data.materials.remove(sm)
    return done
