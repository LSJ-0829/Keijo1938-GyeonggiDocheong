"""내부청사(구 경기도청, 1910) 중앙 현관 상단 석재 꽃줄 부조 장식(Festoon/Swag Relief) 독립 생성 스크립트 (v2 정밀 보정판).

도구 선택: Blender 5.2 (bpy + bmesh + Catmull-Clark Subdivision Surface)
- 근거: 아칸서스 잎의 3차원 곡면·중앙 잎맥·고전 결각(둥근 스캘럽)·부드러운 말림, X자 교차 리본의 입체 직조,
  열매·5엽 로제트 꽃송이의 유기적 볼륨은 복셀 기반 CSG(Sculta)보다 쿼드 세분화 곡면 모델링(Blender)이 월등히 적합함.
- 근거 도면 및 실측:
  * 국가기록원 원도면 1909_0000047425 (내부청사신축공사설계도 현관정면상세 1:20, 정면 + 단면)
  * 기존 모델 gyeonggi.blend 실측 좌표계 (단위 m, 원점 = 정면 중앙 지면, 정면 외향 법선 = -Y)
    - 정면 외벽면(EXT_walls): Y = -0.2305
    - 석재 띠 A(EXT_bands, BELTA): Z = 4.460..4.684, 최대 돌출 d = 0.080 (Y = -0.3105)
    - 석재 띠 B(EXT_bands, BELTB): Z = 5.154..5.368, 최대 돌출 d = 0.105 (Y = -0.3355)
    - 중앙 이맛돌(DET_arch): X = [-0.157, +0.157], 상단 평면 Z = 4.609, 상단 앞면 d = 0.210 (Y = -0.440)
  * 사용자 제공 정면/단면/평면/3D 아이소메트릭 레퍼런스 시트

실행 예:
  blender -b --factory-startup -P scripts/ornament_festoon/build_festoon_ornament.py
결과:
  out/ornament_festoon/gyeonggi_entrance_festoon.blend
  out/ornament_festoon/gyeonggi_entrance_festoon.glb
"""
import os
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

BLD = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT_DIR = os.path.join(BLD, "out", "ornament_festoon")
COLLECTION_NAME = "Entrance_Festoon_Ornament"
OBJECT_NAME = "DET_Entrance_Festoon"
MAT_NAME = "M_Stone__SRC"

# ==============================================================================
# 1. 실측 기준 좌표 (gyeonggi.blend + 47425 1:20 정면·단면 보정값)
# ==============================================================================
Y_WALL = -0.2305       # 중앙 오목 벽 바깥면 (외향 법선 = -Y; 돌출 d -> y = Y_WALL - d)
EMBED = 0.0040         # 벽면/띠/이맛돌 밀착 매립 깊이 (이격 방지, 4.0 mm)

BOSS_X = 0.611         # 좌·우 원형 메달리온(보스) 중심 |X| (47425 좌·우 원 중심 간격 1.2216 m -> 대칭 ±0.611 m)
BOSS_Z = 5.047         # 보스 중심 Z (47425 gate_orn 5.052 · gate_orn_local 5.044 정밀 절충; 상단 5.114 m)
BOSS_R = 0.067         # 보스 외경 반지름 (Subsurf 후 실외경 반지름 0.0666 m = 47425 원 외곽선 정합)

KEY_Z_TOP = 4.609      # 이맛돌 상단 평면 Z
KEY_X_HALF = 0.157     # 이맛돌 상단 반폭
KEY_D_TOP = 0.210      # 이맛돌 상단 앞면 돌출 깊이 (Y = -0.4405)


def band_a_depth(z: float) -> float:
    """EXT_bands 띠 A(W.BELTA)의 벽면(Y_WALL) 기준 외향 돌출 깊이(m)."""
    if z <= 4.460 or z >= 4.684:
        return 0.0
    if z <= 4.4875:
        u = (z - 4.460) / (4.4875 - 4.460)
        return 0.020 * u
    if z <= 4.5325:
        u = (z - 4.4875) / (4.5325 - 4.4875)
        cove = 0.020 + (0.068 - 0.020) * (1.0 - math.sqrt(max(0.0, 1.0 - u * u)))
        return min(0.080, cove + 0.012 * (u ** 4))
    if z <= 4.664:
        return 0.080
    u = (z - 4.664) / (4.684 - 4.664)
    return 0.080 * (1.0 - u)


def backing_depth(x: float, z: float) -> float:
    """임의 (x, z) 지점의 기존 건물 지지면(외벽 + 띠 A) 외향 돌출 깊이."""
    return band_a_depth(z)


def y_from_d(d: float) -> float:
    """벽면 외향 돌출 d(m) -> 월드 Y 좌표."""
    return Y_WALL - d


# ==============================================================================
# 2. 스플라인 및 보간 유틸리티
# ==============================================================================
def eval_catmull_rom(pts, t: float) -> Vector:
    n = len(pts)
    if n == 1:
        return pts[0].copy()
    if n == 2:
        return pts[0].lerp(pts[1], t)
    t_clamped = max(0.0, min(1.0, t))
    seg_f = t_clamped * (n - 1)
    i = min(int(math.floor(seg_f)), n - 2)
    u = seg_f - i
    p0 = pts[max(0, i - 1)]
    p1 = pts[i]
    p2 = pts[i + 1]
    p3 = pts[min(n - 1, i + 2)]
    u2 = u * u
    u3 = u2 * u
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * u
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * u2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * u3
    )


def eval_catmull_tangent(pts, t: float, eps: float = 1e-4) -> Vector:
    t0 = max(0.0, t - eps)
    t1 = min(1.0, t + eps)
    d = eval_catmull_rom(pts, t1) - eval_catmull_rom(pts, t0)
    return d.normalized() if d.length > 1e-9 else Vector((1, 0, 0))


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def lerp_table(tab, x: float):
    if x <= tab[0][0]:
        return tab[0][1:]
    if x >= tab[-1][0]:
        return tab[-1][1:]
    for a, b in zip(tab, tab[1:]):
        if x <= b[0]:
            u = (x - a[0]) / (b[0] - a[0])
            return tuple(p + (q - p) * u for p, q in zip(a[1:], b[1:]))
    return tab[-1][1:]


# ==============================================================================
# 3. 기본 파라메트릭 조형 생성기 (모두 닫힌 다양체 쿼드 메시)
# ==============================================================================
def ensure_outward_normals(bm, verts_added):
    faces = list({f for v in verts_added for f in v.link_faces})
    if faces:
        bmesh.ops.recalc_face_normals(bm, faces=faces)


def add_closed_loft(bm, rings, cap_start=True, cap_end=True):
    n_rings = len(rings)
    n_seg = len(rings[0])
    bm_rings = [[bm.verts.new(p) for p in ring] for ring in rings]
    created = [v for r in bm_rings for v in r]

    for i in range(n_rings - 1):
        r0 = bm_rings[i]
        r1 = bm_rings[i + 1]
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            try:
                bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            except ValueError:
                pass

    if cap_start:
        c0 = sum(rings[0], Vector()) / n_seg
        vc0 = bm.verts.new(c0)
        created.append(vc0)
        r0 = bm_rings[0]
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            try:
                bm.faces.new((vc0, r0[jn], r0[j]))
            except ValueError:
                pass

    if cap_end:
        c1 = sum(rings[-1], Vector()) / n_seg
        vc1 = bm.verts.new(c1)
        created.append(vc1)
        r1 = bm_rings[-1]
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            try:
                bm.faces.new((vc1, r1[j], r1[jn]))
            except ValueError:
                pass

    ensure_outward_normals(bm, created)
    return created


def add_lathe_y(bm, profile_rd, cx: float, cz: float, segs: int = 48):
    """-Y 축 기준 회전체(원형 보스 메달리온 등)."""
    pts = list(profile_rd)
    start_cap = pts[0][0] < 1e-6
    end_cap = pts[-1][0] < 1e-6
    body = pts[1 if start_cap else 0 : (-1 if end_cap else len(pts))]

    rings = []
    for r, d in body:
        y = y_from_d(d)
        ring = []
        for j in range(segs):
            th = 2.0 * math.pi * j / segs
            ring.append(Vector((cx + r * math.cos(th), y, cz + r * math.sin(th))))
        rings.append(ring)

    bm_rings = [[bm.verts.new(p) for p in ring] for ring in rings]
    created = [v for r in bm_rings for v in r]

    for i in range(len(bm_rings) - 1):
        r0, r1 = bm_rings[i], bm_rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))

    if start_cap:
        vc = bm.verts.new(Vector((cx, y_from_d(pts[0][1]), cz)))
        created.append(vc)
        r0 = bm_rings[0]
        for j in range(segs):
            jn = (j + 1) % segs
            bm.faces.new((vc, r0[jn], r0[j]))

    if end_cap:
        vc = bm.verts.new(Vector((cx, y_from_d(pts[-1][1]), cz)))
        created.append(vc)
        r1 = bm_rings[-1]
        for j in range(segs):
            jn = (j + 1) % segs
            bm.faces.new((vc, r1[j], r1[jn]))

    ensure_outward_normals(bm, created)
    return created


def add_acanthus_leaf(
    bm,
    spine_pts,
    normal_pts,
    max_half_w: float,
    base_thick: float,
    tip_thick: float = 0.0055,
    n_lobes: int = 3,
    lobe_amp: float = 0.18,
    lobe_curl: float = 0.0045,
    midrib_h: float = 0.0055,
    cup_depth: float = 0.0045,
    tip_curl: float = 0.009,
    nu: int = 24,
    nv_half: int = 5,
    asym: float = 0.0,
    rounded_tip: bool = False,
):
    """고전 석조 조각 아칸서스 잎(닫힌 쿼드 메시, 보자르 양식 둥근 결각 스캘럽).
    - 날카롭게 갈라진 풀잎 형태 대신, 실제 석재 조각처럼 도톰하고 풍만한 잎몸 + 완만히 파인 U자 결각 +
      뚜렷한 중앙 잎맥(midrib)과 좌우 오목 골(concave flutes)을 구현.
    """
    rings = []
    top_s = [-1.0 + 2.0 * k / (2 * nv_half) for k in range(2 * nv_half + 1)]
    bot_s = [1.0 - 2.0 * k / (2 * nv_half) for k in range(1, 2 * nv_half)]

    for iu in range(nu + 1):
        u = iu / nu
        pos = eval_catmull_rom(spine_pts, u)
        tang = eval_catmull_tangent(spine_pts, u)
        n_raw = eval_catmull_rom(normal_pts, u).normalized()
        b = n_raw.cross(tang)
        if b.length < 1e-6:
            b = Vector((0, 0, 1)).cross(tang)
        b.normalize()
        n = tang.cross(b).normalized()
        if n.dot(n_raw) < 0:
            n = -n
            b = -b

        # 부드러운 끝단 외향 말림
        curl_off = tip_curl * (max(0.0, (u - 0.58) / 0.42) ** 2.0)
        pos = pos + n * curl_off

        # 1) 풍만한 고전 석재 잎 폭 포락선
        if rounded_tip:
            # 5엽 꽃잎용: 끝단이 둥글고 풍만한 하트/부채꼴
            env = math.sin(math.pi * (0.14 + 0.84 * u)) ** 0.55
            env = max(0.18, env)
        else:
            # 아칸서스 잎: 밑동 든든(0.54) -> 중부 풍만(1.0) -> 끝단 도톰한 석조 첨두(0.14)
            if u < 0.36:
                env = 0.54 + 0.46 * smoothstep(0.0, 0.36, u)
            else:
                env = max(0.14, 1.0 - 0.86 * (((u - 0.36) / 0.64) ** 1.48))

        # 2) 고전 아칸서스 둥근 스캘럽 결각(완만한 둥근 잎갈래 + 부드러운 U자 홈)
        if n_lobes > 0 and lobe_amp > 0.0:
            lobe_window = smoothstep(0.12, 0.24, u) * (1.0 - smoothstep(0.84, 0.96, u))
            phase = n_lobes * (u - 0.14) / 0.76
            frac = phase - math.floor(phase)
            # 둥근 잎갈래(0..0.78) + 부드러운 홈(0.78..1.0)
            if frac < 0.78:
                lobe_wave = max(0.0, math.sin(math.pi * (frac / 0.78))) ** 0.75
            else:
                lobe_wave = -0.45 * math.sin(math.pi * ((frac - 0.78) / 0.22))
            lobe_mod = 1.0 + lobe_amp * lobe_window * lobe_wave
        else:
            lobe_window = 0.0
            lobe_wave = 0.0
            lobe_mod = 1.0

        hw = max(0.0045, max_half_w * env * lobe_mod)
        if iu == nu and not rounded_tip:
            hw = max(0.0038, max_half_w * 0.14)

        th = base_thick * (1.0 - u) + tip_thick * u
        rib = midrib_h * (1.0 - 0.78 * (u ** 1.25))
        cup = cup_depth * max(0.0, math.sin(math.pi * min(1.0, u * 1.04)))
        edge_curl = lobe_curl * lobe_window * max(0.0, lobe_wave)

        ring = []
        for s in top_s:
            s_eff = s * (1.0 + asym * 0.12 * (1.0 if s > 0 else -1.0))
            a = abs(s)
            midrib_term = rib * math.exp(-((a / 0.22) ** 2))
            trough_term = -cup * (max(0.0, math.sin(math.pi * a)) ** 1.25)
            rim_term = 0.0024 * (a ** 2) * (1.0 - 0.55 * (a ** 6)) + edge_curl * (a ** 2.0)
            vein = 0.0010 * lobe_window * math.sin(2.0 * math.pi * max(1, n_lobes) * (u - 0.22 * a) / 0.76) * math.sin(math.pi * a)
            edge_round = math.sqrt(max(0.04, 1.0 - (a ** 6)))
            h_top = 0.54 * th * edge_round + midrib_term + trough_term + rim_term + vein
            p = pos + b * (s_eff * hw) + n * h_top
            ring.append(p)

        for s in bot_s:
            s_eff = s * (1.0 + asym * 0.12 * (1.0 if s > 0 else -1.0))
            a = abs(s)
            h_bot = -0.58 * th * (1.0 - 0.68 * (a ** 2)) + 0.30 * edge_curl * (a ** 2.0)
            p = pos + b * (s_eff * hw) + n * h_bot
            ring.append(p)

        rings.append(ring)

    return add_closed_loft(bm, rings, cap_start=True, cap_end=True)


def add_swept_ribbon(
    bm,
    ctrl_pts,
    normal_pts,
    half_w_start: float,
    half_w_end: float,
    thick: float = 0.0115,
    nu: int = 34,
    beaded: bool = True,
    width_swell: float = 0.0,
):
    """고전 석조 리본 띠(양쪽 볼록 비드 테두리 + 부드러운 채널 + 자연스러운 끝단 테이퍼)."""
    prof_s = [-1.0, -0.92, -0.68, -0.30, 0.0, 0.30, 0.68, 0.92, 1.0, 0.70, 0.0, -0.70]
    rings = []
    for iu in range(nu + 1):
        u = iu / nu
        pos = eval_catmull_rom(ctrl_pts, u)
        tang = eval_catmull_tangent(ctrl_pts, u)
        n_raw = eval_catmull_rom(normal_pts, u).normalized()
        b = n_raw.cross(tang)
        if b.length < 1e-6:
            b = Vector((0, 0, 1)).cross(tang)
        b.normalize()
        n = tang.cross(b).normalized()
        if n.dot(n_raw) < 0:
            n = -n
            b = -b

        hw = (half_w_start * (1.0 - u) + half_w_end * u) * (1.0 + width_swell * math.sin(math.pi * u))
        ring = []
        for idx, s in enumerate(prof_s):
            if idx <= 8:
                a = abs(s)
                if a > 0.98:
                    ht = 0.0
                elif beaded:
                    bead = 0.24 * math.exp(-(((a - 0.74) / 0.16) ** 2))
                    center_arch = 0.14 * (1.0 - a * a)
                    ht = thick * (0.54 * math.sqrt(max(0.05, 1.0 - (a ** 8))) + bead + center_arch)
                else:
                    ht = thick * 0.65 * math.sqrt(max(0.05, 1.0 - (a ** 6)))
            else:
                a = abs(s)
                ht = -thick * (0.48 * (1.0 - 0.45 * a * a))
            ring.append(pos + b * (s * hw) + n * ht)
        rings.append(ring)

    return add_closed_loft(bm, rings, cap_start=True, cap_end=True)


def add_sculpted_fruit(
    bm,
    center: Vector,
    rx: float,
    ry: float,
    rz: float,
    aim_dir: Vector = Vector((0, -1, 0)),
    lobes: int = 5,
    lobe_amp: float = 0.048,
    dimple: float = 0.24,
    pear_taper: float = 0.0,
    segs: int = 20,
    rings: int = 12,
):
    """고전 조각 석재 과실(석류·사과·복숭아·배): 5열 미세 굴곡 + 전면 꽃받침(calyx) 오목 홈."""
    aim = aim_dir.normalized()
    rot = aim.to_track_quat("Z", "Y").to_matrix().to_4x4()
    xform = Matrix.Translation(center) @ rot

    ring_pts = []
    for ir in range(1, rings):
        phi = math.pi * ir / rings
        sp = math.sin(phi)
        cp = math.cos(phi)
        taper = 1.0 + pear_taper * cp
        ring = []
        for iseg in range(segs):
            th = 2.0 * math.pi * iseg / segs
            lobe_r = 1.0 + lobe_amp * (sp ** 1.4) * math.cos(lobes * th)
            d_cup = -dimple * math.exp(-((phi / 0.36) ** 2))
            d_rim = 0.075 * dimple * math.exp(-(((phi - 0.42) / 0.14) ** 2)) * (1.0 + 0.38 * math.cos(lobes * th))
            lx = rx * sp * math.cos(th) * lobe_r * taper
            ly = rz * sp * math.sin(th) * lobe_r * taper
            lz = ry * (cp + d_cup + d_rim)
            ring.append(xform @ Vector((lx, ly, lz)))
        ring_pts.append(ring)

    bm_rings = [[bm.verts.new(p) for p in ring] for ring in ring_pts]
    created = [v for r in bm_rings for v in r]
    for i in range(len(bm_rings) - 1):
        r0, r1 = bm_rings[i], bm_rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))

    v_front = bm.verts.new(xform @ Vector((0, 0, ry * (1.0 - dimple))))
    v_back = bm.verts.new(xform @ Vector((0, 0, -ry)))
    created.extend([v_front, v_back])
    for j in range(segs):
        jn = (j + 1) % segs
        bm.faces.new((v_front, bm_rings[0][jn], bm_rings[0][j]))
        bm.faces.new((v_back, bm_rings[-1][j], bm_rings[-1][jn]))

    ensure_outward_normals(bm, created)
    return created


def add_carved_blossom(
    bm,
    center: Vector,
    normal: Vector,
    radius: float,
    n_petals: int = 5,
    thick: float = 0.017,
    phase: float = 0.0,
):
    """고전 5엽 석재 로제트 꽃송이(둥글고 풍만한 오목 꽃잎 5장 + 중앙 볼록 암술 버튼)."""
    n_dir = normal.normalized()
    rot = n_dir.to_track_quat("Z", "Y").to_matrix()
    t1 = rot @ Vector((1, 0, 0))
    t2 = rot @ Vector((0, 1, 0))

    # 1) 뒷받침 쿠션
    add_sculpted_fruit(
        bm,
        center - n_dir * (0.28 * thick),
        radius * 0.74,
        thick * 0.56,
        radius * 0.74,
        aim_dir=n_dir,
        lobes=n_petals,
        lobe_amp=0.05,
        dimple=0.0,
        segs=16,
        rings=8,
    )

    # 2) 둥글고 폭넓은 고전 로제트 꽃잎 n_petals 장 (뾰족한 별 모양 방지: rounded_tip=True)
    for k in range(n_petals):
        ang = phase + 2.0 * math.pi * k / n_petals
        rad_dir = t1 * math.cos(ang) + t2 * math.sin(ang)
        p0 = center + rad_dir * (0.16 * radius) - n_dir * (0.10 * thick)
        p1 = center + rad_dir * (0.58 * radius) + n_dir * (0.12 * thick)
        p2 = center + rad_dir * (0.98 * radius) + n_dir * (0.24 * thick)
        add_acanthus_leaf(
            bm,
            [p0, p1, p2],
            [n_dir, n_dir, (n_dir - 0.10 * rad_dir).normalized()],
            max_half_w=radius * 0.45,
            base_thick=thick * 0.52,
            tip_thick=thick * 0.34,
            n_lobes=0,
            lobe_amp=0.0,
            lobe_curl=0.0,
            midrib_h=0.0005,
            cup_depth=0.0042,
            tip_curl=0.0025,
            nu=10,
            nv_half=3,
            rounded_tip=True,
        )

    # 3) 중앙 볼록 꽃술 버튼
    add_sculpted_fruit(
        bm,
        center + n_dir * (0.24 * thick),
        radius * 0.30,
        thick * 0.44,
        radius * 0.30,
        aim_dir=n_dir,
        lobes=n_petals,
        lobe_amp=0.05,
        dimple=0.14,
        segs=14,
        rings=8,
    )


# ==============================================================================
# 4. 내부청사 중앙 현관 꽃줄(Festoon) 정밀 형상 정의 (Pass 2 47425 겹침 정밀 보정)
# ==============================================================================
# 스웨그 팔 중심선 테이블 (|x| -> (z_center, half_height, front_d))
# Pass 1 47425 오버레이(verify_bp_front_ovl.png) 대조 반영: |x|=0.20..0.48 구간 처짐을 1.5~2.0 cm 자연스럽게 보정!
SWAG_TABLE = [
    (0.00, 4.728, 0.118, 0.156),   # 중앙 꽃다발 받침 심
    (0.10, 4.736, 0.106, 0.150),
    (0.18, 4.752, 0.092, 0.138),
    (0.28, 4.788, 0.078, 0.118),   # 47425 처짐 곡선 밀착 보정
    (0.38, 4.844, 0.060, 0.094),
    (0.47, 4.915, 0.044, 0.072),
    (0.54, 4.982, 0.032, 0.056),   # 보스 하단 내측 묶음 띠 위치
    (0.58, 5.018, 0.024, 0.044),   # 보스 안쪽 결합부
]

# 수직 늘어뜨림(Drop) 중심선 테이블 (z -> (half_w, front_d)) — X = ±BOSS_X
# Pass 2 보정: 하단(Z=4.35..4.46) 코어를 띠 A 하단 쇠시리를 따라 우아한 물방울(teardrop) 형태로 테이퍼링!
DROP_TABLE = [
    (4.358, 0.030, 0.076),   # 최하단 꽃·포도 뒤 깔끔한 물방울 테이퍼 (두꺼운 발뒤꿈치 덩어리 제거!)
    (4.395, 0.052, 0.104),
    (4.448, 0.072, 0.124),   # 띠 A 하단 쇠시리 직전 (자연스럽게 벽면으로 테이퍼)
    (4.495, 0.080, 0.134),   # 띠 A 하부 곡면 감싸기
    (4.545, 0.081, 0.138),   # 띠 A 정면 중앙부 (띠 d=0.080 위에 +58 mm 돌출)
    (4.605, 0.077, 0.135),   # 띠 A 정면 상부
    (4.660, 0.068, 0.120),   # 띠 A 상단 모서리 (d=0.080)
    (4.695, 0.062, 0.090),   # 띠 A 직상부 벽면 구간
    (4.765, 0.053, 0.076),   # 상부 2단 아칸서스 코어
    (4.848, 0.043, 0.063),   # 상부 1단 아칸서스 코어
    (4.928, 0.032, 0.049),   # 목 묶음 띠 하단
    (4.968, 0.026, 0.042),   # 목
    (5.018, 0.024, 0.038),   # 보스 뒷면 결합
]


def build_boss_medallion(bm, sx: float):
    """좌·우 원형 석재 보스 메달리온 (X=±0.612, Z=5.042, R=0.065, d_max=0.062)."""
    cx = sx * BOSS_X
    r = BOSS_R
    profile = [
        (0.0, -EMBED),
        (r * 1.00, -EMBED),
        (r * 1.00, 0.032),
        (r * 0.99, 0.042),
        (r * 0.94, 0.051),
        (r * 0.87, 0.055),
        (r * 0.80, 0.052),
        (r * 0.76, 0.045),
        (r * 0.71, 0.041),
        (r * 0.66, 0.044),
        (r * 0.57, 0.051),
        (r * 0.44, 0.057),
        (r * 0.28, 0.0605),
        (r * 0.12, 0.0622),
        (0.0, 0.0626),
    ]
    add_lathe_y(bm, profile, cx, BOSS_Z, segs=48)


def build_vertical_drop(bm, sx: float):
    """좌·우 수직 늘어뜨림(Pendant Drop, X=±0.612, Z=4.335..5.010)."""
    cx = sx * BOSS_X

    # ------------------------------------------------------------------
    # (1) 벽면 + 띠 A 밀착 지지 코어 (Z = 4.358 .. 5.005, 48단 정밀 로프트)
    # ------------------------------------------------------------------
    nz = 48
    z_bot, z_top = 4.358, 5.014
    n_arc = 14
    rings = []
    for iz in range(nz + 1):
        u = iz / nz
        z = z_bot + (z_top - z_bot) * u
        hw, fd = lerp_table(DROP_TABLE, z)
        end_scale = smoothstep(0.0, 0.08, u) * smoothstep(0.0, 0.04, 1.0 - u)
        hw_eff = max(0.012, hw * (0.42 + 0.58 * end_scale))
        d_back = backing_depth(cx, z) - EMBED
        # 하부 과실 밀집 구간(Z < 4.66)에서는 코어를 약간 뒤로 물려 과실 사이로 민둥한 코어가 드러나지 않게 함
        core_recess = 0.84 if z < 4.65 else 0.94
        d_front = max(d_back + 0.018, fd * core_recess * (0.76 + 0.24 * end_scale))
        ring = []
        for j in range(n_arc):
            th = math.pi * j / (n_arc - 1)
            x = cx + hw_eff * math.cos(th)
            d = d_back + (d_front - d_back) * (max(0.0, math.sin(th)) ** 0.85)
            ring.append(Vector((x, y_from_d(d), z)))
        ring.append(Vector((cx - hw_eff * 0.45, y_from_d(d_back), z)))
        ring.append(Vector((cx + hw_eff * 0.45, y_from_d(d_back), z)))
        rings.append(ring)
    add_closed_loft(bm, rings, cap_start=True, cap_end=True)

    # ------------------------------------------------------------------
    # (2) 보스 하단 이중 묶음 띠 (Collar bands at Z = 4.958, 4.938)
    # ------------------------------------------------------------------
    for zc, rad_x, d_front, h_band in (
        (4.958, 0.036, 0.053, 0.0085),
        (4.938, 0.038, 0.055, 0.0085),
    ):
        pts, norms = [], []
        d_b = backing_depth(cx, zc) - EMBED
        for k in range(13):
            th = -0.05 * math.pi + 1.10 * math.pi * k / 12
            x = cx + rad_x * math.cos(th)
            d = max(d_b, d_b + (d_front - d_b) * max(0.0, math.sin(th)))
            pts.append(Vector((x, y_from_d(d), zc)))
            norms.append(Vector((math.cos(th), -max(0.18, math.sin(th)), 0.0)).normalized())
        add_swept_ribbon(bm, pts, norms, h_band, h_band, thick=0.0085, nu=20, beaded=True)

    # ------------------------------------------------------------------
    # (3) 상부 2단 풍만한 아칸서스 잎 다발 (Z = 4.935 -> 4.655)
    #     Pass 2 보정: 잎 폭을 넓히고 둥근 결각 적용 + 띠 A 어깨 위 자연스러운 밀착(공중 뾰족 돌출 제거)
    # ------------------------------------------------------------------
    def drop_surf(z_val: float, ang_deg: float, extra_d: float = 0.0):
        hw, fd = lerp_table(DROP_TABLE, z_val)
        d_b = backing_depth(cx, z_val) - EMBED
        rad = math.radians(ang_deg)
        x = cx + hw * math.sin(rad)
        d = d_b + (fd - d_b) * (max(0.05, math.cos(rad)) ** 0.85) + extra_d
        n = Vector((math.sin(rad) * 0.82, -max(0.28, math.cos(rad)), 0.0)).normalized()
        return Vector((x, y_from_d(d), z_val)), n

    # 3-A: 1단 상부 잎 5장 (풍만한 잎폭 0.025..0.029, 부드러운 말림)
    tier1_specs = [
        (0.0, 0.0, 4.938, 4.778, 0.029, 0.008, 2),
        (-42.0, -50.0, 4.936, 4.784, 0.027, 0.009, 2),
        (42.0, 50.0, 4.936, 4.784, 0.027, 0.009, 2),
        (-74.0, -82.0, 4.932, 4.792, 0.024, 0.009, 2),
        (74.0, 82.0, 4.932, 4.792, 0.024, 0.009, 2),
    ]
    for a0, a1, z0, z1, mw, tcurl, nl in tier1_specs:
        spts, npts = [], []
        for k in range(5):
            u = k / 4.0
            zk = z0 + (z1 - z0) * u
            ak = a0 + (a1 - a0) * (u ** 1.15)
            p, n = drop_surf(zk, ak, extra_d=0.004 + 0.005 * (u ** 1.2))
            if abs(a1) > 65:
                p.x += math.copysign(0.009 * (u ** 1.5), a1)
            spts.append(p)
            npts.append(n)
        add_acanthus_leaf(
            bm, spts, npts,
            max_half_w=mw, base_thick=0.011, tip_thick=0.0055,
            n_lobes=nl, lobe_amp=0.17, lobe_curl=0.004,
            midrib_h=0.0050, cup_depth=0.0042, tip_curl=tcurl, nu=20, nv_half=4,
        )

    # 3-B: 2단 중부 잎 5장 + 틈새 보강 하부 잎 4장 (Z = 4.835 -> 4.590, X 리본 상단 V 포켓까지 빈틈없이 겹침)
    tier2_specs = [
        (-24.0, -28.0, 4.835, 4.622, 0.036, 0.007, 3),
        (24.0, 28.0, 4.835, 4.622, 0.036, 0.007, 3),
        (-56.0, -68.0, 4.828, 4.636, 0.034, 0.008, 3),
        (56.0, 68.0, 4.828, 4.636, 0.034, 0.008, 3),
        (0.0, 0.0, 4.824, 4.602, 0.036, 0.008, 3),   # 중앙 긴 아칸서스 잎: X 교차 직상단까지 꽉 채움
        # 2단 잎 사이 빈틈을 완벽히 메우는 하부 덧잎(under-skirt leaves) 4장
        (-42.0, -48.0, 4.745, 4.595, 0.032, 0.005, 2),
        (42.0, 48.0, 4.745, 4.595, 0.032, 0.005, 2),
        (-16.0, -18.0, 4.740, 4.588, 0.030, 0.004, 2),
        (16.0, 18.0, 4.740, 4.588, 0.030, 0.004, 2),
    ]
    for idx_l, (a0, a1, z0, z1, mw, tcurl, nl) in enumerate(tier2_specs):
        spts, npts = [], []
        is_under = idx_l >= 5
        for k in range(5):
            u = k / 4.0
            zk = z0 + (z1 - z0) * u
            ak = a0 + (a1 - a0) * (u ** 1.15)
            d_ex = (-0.004 if is_under else 0.003) + (0.003 if is_under else 0.005) * (u ** 1.2)
            p, n = drop_surf(zk, ak, extra_d=d_ex)
            if abs(a1) > 55 and not is_under:
                p.x += math.copysign(0.010 * (u ** 1.4), a1)
            spts.append(p)
            npts.append(n)
        add_acanthus_leaf(
            bm, spts, npts,
            max_half_w=mw, base_thick=0.012, tip_thick=0.0058,
            n_lobes=nl, lobe_amp=0.18, lobe_curl=0.004,
            midrib_h=0.0052, cup_depth=0.0045, tip_curl=tcurl, nu=20, nv_half=4,
        )

    # ------------------------------------------------------------------
    # (4) 하부 단일 X자 교차 리본 (1회만 교차, 밀집 과실층 위로 양 가닥 모두 선명하게 도드라짐)
    #     좌우 대칭 직조: 바깥하단 -> 안쪽상단 리본이 전면(OVER), 바깥상단 -> 안쪽하단 리본이 후면(UNDER)
    # ------------------------------------------------------------------
    single_x_strands = [
        (sx * 78.0, -sx * 74.0, 4.432, 4.648, +0.0235, True),    # 바깥하단 -> 안쪽상단 (전면 OVER)
        (sx * 74.0, -sx * 78.0, 4.648, 4.432, +0.0145, False),   # 바깥상단 -> 안쪽하단 (후면 UNDER, 과실에 파묻히지 않게 돌출 확보)
    ]
    for a0, a1, z0, z1, d_off, is_over in single_x_strands:
        pts, norms = [], []
        for k in range(11):
            u = k / 10.0
            ak = a0 + (a1 - a0) * u
            zk = z0 + (z1 - z0) * u - 0.008 * math.sin(math.pi * u)
            tuck = max(0.0, math.sin(math.pi * u)) ** 0.40
            weave = -0.004 * (1.0 - tuck) + (d_off + (0.0045 if is_over else 0.0015) * math.sin(math.pi * u)) * tuck
            p, n = drop_surf(zk, ak, extra_d=weave)
            pts.append(p)
            norms.append(n)
        add_swept_ribbon(
            bm, pts, norms,
            half_w_start=0.0125, half_w_end=0.0125,
            thick=0.0110, nu=34, beaded=True, width_swell=0.35,
        )

    # ------------------------------------------------------------------
    # (5) 단일 X자 포켓(상·좌·우·하) 빈틈없이 밀집된 과실·열매·받침잎·5엽 로제트 (Z = 4.64 -> 4.333)
    # ------------------------------------------------------------------
    # (5-0) 하부 외곽 틈새를 감싸는 작은 석조 받침 잎(calyx leaves) — 코어 노출 완전 차단
    for side in (-1.0, 1.0):
        for zb0, zb1, ang_c in ((4.615, 4.505, 76.0), (4.495, 4.390, 74.0)):
            spts, npts = [], []
            for k in range(4):
                u = k / 3.0
                zk = zb0 + (zb1 - zb0) * u
                p, n = drop_surf(zk, side * (ang_c - 6.0 * u), extra_d=-0.005 + 0.004 * u)
                spts.append(p)
                npts.append(n)
            add_acanthus_leaf(
                bm, spts, npts,
                max_half_w=0.025, base_thick=0.010, tip_thick=0.005,
                n_lobes=2, lobe_amp=0.14, lobe_curl=0.003,
                midrib_h=0.0035, cup_depth=0.0030, tip_curl=0.004, nu=14, nv_half=3,
            )

    # (5-A) 상단 V · 좌우 < > · 하단 ∧ 포켓에 과실끼리 맞닿아 꽉 들어차도록 밀집 배치
    pocket_fruits = [
        # --- 상단 V 포켓 (X 리본 위쪽 삼각 공간을 빈틈없이 채움) ---
        (0.0,   4.588, 0.026, 0.024, 0.025, 0.002, 0.22),
        (-28.0, 4.606, 0.024, 0.022, 0.023, 0.001, 0.18),
        (+28.0, 4.606, 0.024, 0.022, 0.023, 0.001, 0.18),
        (-48.0, 4.622, 0.021, 0.019, 0.021, 0.000, 0.16),
        (+48.0, 4.622, 0.021, 0.019, 0.021, 0.000, 0.16),
        (0.0,   4.626, 0.021, 0.019, 0.020, -0.002, 0.16),

        # --- 좌·우 측면 < / > 포켓 (주연 과실 + 리본 틈새 밀착 보조 과실로 빈 공간 0) ---
        (-54.0, 4.544, 0.034, 0.031, 0.034, 0.005, 0.24),   # 좌측 주연 과실
        (+54.0, 4.544, 0.034, 0.031, 0.034, 0.005, 0.24),   # 우측 주연 과실
        (-28.0, 4.540, 0.023, 0.019, 0.023, -0.003, 0.18),   # 좌측 X 안쪽 쐐기 과실(리본 아래 밀착, 리본 가리지 않음)
        (+28.0, 4.540, 0.023, 0.019, 0.023, -0.003, 0.18),   # 우측 X 안쪽 쐐기 과실
        (-64.0, 4.588, 0.024, 0.022, 0.024, 0.002, 0.18),   # 좌상단 밀착 과실
        (+64.0, 4.588, 0.024, 0.022, 0.024, 0.002, 0.18),   # 우상단 밀착 과실
        (-46.0, 4.582, 0.020, 0.018, 0.020, 0.001, 0.16),   # 좌상단 내측 열매
        (+46.0, 4.582, 0.020, 0.018, 0.020, 0.001, 0.16),   # 우상단 내측 열매
        (-66.0, 4.496, 0.025, 0.022, 0.024, 0.003, 0.18),   # 좌하단 밀착 과실
        (+66.0, 4.496, 0.025, 0.022, 0.024, 0.003, 0.18),   # 우하단 밀착 과실
        (-46.0, 4.504, 0.021, 0.019, 0.021, 0.001, 0.16),   # 좌하단 내측 열매
        (+46.0, 4.504, 0.021, 0.019, 0.021, 0.001, 0.16),   # 우하단 내측 열매

        # --- 하단 ∧ 포켓 (X 교차 직하단부터 로제트 주변까지 빈틈없이 빽빽하게 채움) ---
        (0.0,   4.486, 0.030, 0.027, 0.029, 0.006, 0.24),   # X 직하단 중앙 과실
        (-28.0, 4.468, 0.026, 0.024, 0.026, 0.005, 0.20),   # 좌측 상부
        (+28.0, 4.468, 0.026, 0.024, 0.026, 0.005, 0.20),   # 우측 상부
        (-52.0, 4.454, 0.026, 0.024, 0.026, 0.006, 0.20),   # 좌측 외곽
        (+52.0, 4.454, 0.026, 0.024, 0.026, 0.006, 0.20),   # 우측 외곽
        (0.0,   4.448, 0.025, 0.023, 0.024, 0.005, 0.18),   # 로제트 상단 바로 뒤 밀착 과실
        (-38.0, 4.426, 0.025, 0.023, 0.025, 0.007, 0.20),   # 로제트 좌상단 밀착
        (+38.0, 4.426, 0.025, 0.023, 0.025, 0.007, 0.20),   # 로제트 우상단 밀착
    ]
    for ang, zb, rx, dep, rz, ex, dmp in pocket_fruits:
        p, n = drop_surf(zb, ang, extra_d=ex)
        add_sculpted_fruit(
            bm, p + n * (0.10 * dep),
            rx, dep, rz,
            aim_dir=n, lobes=5, lobe_amp=0.045, dimple=dmp, segs=18, rings=10,
        )

    # (5-B) 최하단 5엽 로제트 꽃송이 + 빈틈없는 포도/과실 피니얼 뭉치 (Z = 4.333 .. 4.445)
    p_fl, n_fl = drop_surf(4.406, 0.0, extra_d=0.015)
    add_carved_blossom(
        bm, p_fl, (n_fl + Vector((0, 0, -0.16))).normalized(),
        radius=0.044, n_petals=5, thick=0.019, phase=math.radians(18),
    )

    finial_berries = [
        (0.000, 4.357, 0.026, 0.024, 0.013),    # 최하단 중앙 열매 (하단 끝 Z = 4.333)
        (-0.032, 4.372, 0.025, 0.023, 0.011),   # 좌하 밀착 열매
        (+0.032, 4.372, 0.025, 0.023, 0.011),   # 우하 밀착 열매
        (-0.056, 4.402, 0.024, 0.022, 0.008),   # 좌측 밀착 열매
        (+0.056, 4.402, 0.024, 0.022, 0.008),   # 우측 밀착 열매
        (-0.068, 4.432, 0.022, 0.020, 0.006),   # 최외측 좌 밀착
        (+0.068, 4.432, 0.022, 0.020, 0.006),   # 최외측 우 밀착
        (-0.022, 4.388, 0.022, 0.020, 0.010),   # 로제트 좌하단 틈새 완전 밀폐
        (+0.022, 4.388, 0.022, 0.020, 0.010),   # 로제트 우하단 틈새 완전 밀폐
        (-0.044, 4.426, 0.021, 0.019, 0.008),   # 로제트 좌측 틈새 밀폐
        (+0.044, 4.426, 0.021, 0.019, 0.008),   # 로제트 우측 틈새 밀폐
        (0.000,  4.380, 0.022, 0.020, 0.008),   # 로제트 바로 뒤 중앙 틈새 밀폐
    ]
    for dx, zb, rad, dep, ex in finial_berries:
        ang = math.degrees(math.atan2(dx, 0.068))
        p, n = drop_surf(zb, ang, extra_d=ex)
        p.x = cx + dx
        aim = (n + Vector((dx * 2.2, 0, -0.28))).normalized()
        add_sculpted_fruit(
            bm, p + aim * (0.06 * dep),
            rad, dep, rad * 0.98,
            aim_dir=aim, lobes=5, lobe_amp=0.045, dimple=0.22, segs=16, rings=10,
        )


def build_swag_arm(bm, sx: float):
    """좌·우 곡선 꽃줄 팔(Catenary Swag Arm, |X| = 0.09..0.585)."""
    # ------------------------------------------------------------------
    # (1) 스웨그 팔 지지 코어 (|X|: 0.585 -> 0.085, 34단 로프트)
    # ------------------------------------------------------------------
    ns = 34
    n_arc = 14
    rings = []
    for i in range(ns + 1):
        u = i / ns
        ax = 0.585 + (0.085 - 0.585) * u
        zc, hh, fd = lerp_table(SWAG_TABLE, ax)
        hh_c = hh * 0.72
        if u < 0.08:
            hh_c *= 0.65 + 0.35 * (u / 0.08)
        d_front = fd * 0.80
        ring = []
        for j in range(n_arc):
            th = math.pi * j / (n_arc - 1)
            z = zc + hh_c * math.cos(th)
            if ax < KEY_X_HALF + 0.015:
                z = max(KEY_Z_TOP - 0.003, z)
            d_b = backing_depth(sx * ax, z) - EMBED
            d = d_b + max(0.014, (d_front - d_b)) * (max(0.0, math.sin(th)) ** 0.85)
            ring.append(Vector((sx * ax, y_from_d(d), z)))
        for fz in (-0.45, 0.45):
            z = zc + hh_c * fz
            if ax < KEY_X_HALF + 0.015:
                z = max(KEY_Z_TOP - 0.003, z)
            d_b = backing_depth(sx * ax, z) - EMBED
            ring.append(Vector((sx * ax, y_from_d(d_b), z)))
        rings.append(ring)
    add_closed_loft(bm, rings, cap_start=True, cap_end=True)

    def swag_surf(ax: float, beta_deg: float, extra_d: float = 0.0):
        zc, hh, fd = lerp_table(SWAG_TABLE, ax)
        ax_m = max(0.0, ax - 0.01)
        ax_p = min(0.58, ax + 0.01)
        zm, _, fm = lerp_table(SWAG_TABLE, ax_m)
        zp, _, fp = lerp_table(SWAG_TABLE, ax_p)
        tang = Vector((sx * (ax_m - ax_p), y_from_d(fm) - y_from_d(fp), zm - zp)).normalized()
        up_dir = Vector((0, 0, 1))
        up_dir = (up_dir - tang * up_dir.dot(tang)).normalized()
        out_dir = Vector((0, -1, 0))
        out_dir = (out_dir - tang * out_dir.dot(tang) - up_dir * out_dir.dot(up_dir)).normalized()
        if out_dir.y > 0:
            out_dir = -out_dir

        rad = math.radians(beta_deg)
        hh_c = hh * 0.78
        z_est = zc + hh_c * math.sin(rad)
        d_b = backing_depth(sx * ax, z_est) - EMBED
        d_rad = max(0.018, (fd * 0.88) - d_b)
        center_pt = Vector((sx * ax, y_from_d(d_b), zc))
        p = center_pt + up_dir * (hh_c * math.sin(rad)) + out_dir * (d_rad * (max(0.08, math.cos(rad)) ** 0.82) + extra_d)
        if ax < KEY_X_HALF + 0.015:
            p.z = max(KEY_Z_TOP - 0.002, p.z)
        n = (up_dir * math.sin(rad) * 0.80 + out_dir * max(0.30, math.cos(rad))).normalized()
        return p, n, tang, up_dir, out_dir

    # ------------------------------------------------------------------
    # (2) 보스 내측 이중 묶음 띠 (Swag Arm Collar at |X| = 0.542, 0.525)
    # ------------------------------------------------------------------
    for ax_c, d_ex in ((0.542, 0.007), (0.525, 0.008)):
        pts, norms = [], []
        for k in range(13):
            beta = -96.0 + 192.0 * k / 12.0
            p, n, _, _, _ = swag_surf(ax_c, beta, extra_d=d_ex)
            pts.append(p)
            norms.append(n)
        add_swept_ribbon(bm, pts, norms, 0.0082, 0.0082, thick=0.0082, nu=20, beaded=True)

    # ------------------------------------------------------------------
    # (3) 4단 중첩 풍만한 고전 아칸서스 잎 (잎끼리 빈틈없이 기와처럼 중첩)
    # ------------------------------------------------------------------
    arm_leaves = [
        # Tier 1: 보스 묶음 띠 직후 5장 (틈새 완전 덮음)
        (0.538, 0.410,  +64.0, +72.0, 0.029, 0.010, 2, 0.009, +0.008, 0.007),
        (0.538, 0.400,  +24.0, +26.0, 0.030, 0.011, 2, 0.009, +0.002, 0.008),
        (0.538, 0.398,  -08.0, -10.0, 0.030, 0.011, 2, 0.009, -0.002, 0.008),
        (0.538, 0.402,  -40.0, -44.0, 0.030, 0.011, 2, 0.009, -0.006, 0.008),
        (0.535, 0.416,  -72.0, -78.0, 0.028, 0.010, 2, 0.008, -0.010, 0.007),

        # Tier 2: 상중부 아칸서스 잎 6장
        (0.455, 0.300,  +70.0, +84.0, 0.038, 0.012, 3, 0.012, +0.020, 0.010),
        (0.455, 0.292,  +38.0, +42.0, 0.040, 0.013, 3, 0.011, +0.006, 0.011),
        (0.452, 0.282,  +08.0, +10.0, 0.041, 0.013, 3, 0.010,  0.000, 0.012),
        (0.450, 0.285,  -22.0, -26.0, 0.041, 0.013, 3, 0.010, -0.006, 0.012),
        (0.450, 0.295,  -52.0, -60.0, 0.039, 0.012, 3, 0.010, -0.014, 0.011),
        (0.445, 0.312,  -80.0, -86.0, 0.033, 0.011, 3, 0.009, -0.018, 0.009),

        # Tier 3: 중하부 풍성한 아칸서스 잎 7장 (중앙 꽃다발과 틈 없이 이어짐)
        (0.345, 0.190,  +72.0, +86.0, 0.042, 0.013, 3, 0.013, +0.022, 0.012),
        (0.340, 0.172,  +44.0, +48.0, 0.044, 0.014, 3, 0.012, +0.007, 0.013),
        (0.338, 0.162,  +14.0, +16.0, 0.045, 0.014, 3, 0.011, +0.001, 0.014),
        (0.335, 0.160,  -16.0, -20.0, 0.045, 0.014, 3, 0.011, -0.005, 0.014),
        (0.335, 0.170,  -44.0, -52.0, 0.043, 0.014, 3, 0.011, -0.014, 0.013),
        (0.335, 0.184,  -68.0, -78.0, 0.040, 0.013, 3, 0.010, -0.022, 0.011),
        (0.320, 0.192,  -86.0, -90.0, 0.034, 0.011, 3, 0.009, -0.022, 0.009),

        # Tier 4: 중앙 꽃다발을 빈틈없이 감싸 안는 내부 프레임 잎 5장
        (0.240, 0.095,  +68.0, +80.0, 0.040, 0.013, 3, 0.012, +0.016, 0.011),
        (0.232, 0.105,  +32.0, +36.0, 0.038, 0.012, 3, 0.010, +0.005, 0.010),
        (0.228, 0.110,  -02.0, -04.0, 0.038, 0.012, 3, 0.009, -0.002, 0.010),
        (0.225, 0.108,  -36.0, -42.0, 0.038, 0.012, 3, 0.009, -0.010, 0.010),
        (0.225, 0.105,  -64.0, -76.0, 0.038, 0.012, 3, 0.010, -0.014, 0.010),
    ]

    for ax0, ax1, b0, b1, hw, bth, nl, tcurl, lz, ed_end in arm_leaves:
        spts, npts = [], []
        for k in range(5):
            u = k / 4.0
            ax = ax0 + (ax1 - ax0) * u
            bk = b0 + (b1 - b0) * (u ** 1.15)
            p, n, _, _, _ = swag_surf(ax, bk, extra_d=0.002 + ed_end * (u ** 1.25))
            p.z += lz * (u ** 1.7)
            if ax < KEY_X_HALF + 0.012:
                p.z = max(KEY_Z_TOP - 0.002, p.z)
            spts.append(p)
            npts.append(n)
        add_acanthus_leaf(
            bm, spts, npts,
            max_half_w=hw, base_thick=bth, tip_thick=0.0058,
            n_lobes=nl, lobe_amp=0.18, lobe_curl=0.0045,
            midrib_h=0.0054, cup_depth=0.0046, tip_curl=tcurl,
            nu=22, nv_half=4, asym=0.14 * sx,
        )

    # ------------------------------------------------------------------
    # (4) 스웨그 팔 내측 전이부 과실·꽃봉오리 (아칸서스 잎 결을 살리면서 중앙 꽃다발과 빈틈없이 연결)
    # ------------------------------------------------------------------
    arm_fruits = [
        # 내측 전이부(|X| = 0.17..0.28): 잎 포켓 속에 밀착된 과실·열매
        (0.182, +20.0, 0.025, 0.021, 0.012),
        (0.182, -18.0, 0.025, 0.021, 0.012),
        (0.212, +04.0, 0.024, 0.020, 0.012),
        (0.218, -28.0, 0.022, 0.019, 0.011),
        (0.246, -08.0, 0.021, 0.018, 0.010),
        (0.278, +12.0, 0.018, 0.016, 0.009),
        (0.320, -06.0, 0.016, 0.014, 0.008),
    ]
    for ax_f, bf, rad, dep, ex in arm_fruits:
        p, n, _, _, _ = swag_surf(ax_f, bf, extra_d=ex)
        add_sculpted_fruit(
            bm, p + n * (0.12 * dep),
            rad, dep, rad * 0.95,
            aim_dir=n, lobes=5, lobe_amp=0.045, dimple=0.22, segs=16, rings=10,
        )

    # 팔 중하부 감는 가느다란 보조 리본 자락(중앙 X 리본과 유기적으로 연결)
    rib_pts, rib_norms = [], []
    for k in range(7):
        u = k / 6.0
        ax_r = 0.39 - 0.16 * u
        beta_r = -44.0 + 78.0 * u
        p, n, _, _, _ = swag_surf(ax_r, beta_r, extra_d=0.014 + 0.004 * math.sin(math.pi * u))
        rib_pts.append(p)
        rib_norms.append(n)
    add_swept_ribbon(bm, rib_pts, rib_norms, 0.0085, 0.0120, thick=0.0078, nu=22, beaded=True)


def build_central_bouquet_and_ribbons(bm):
    """중앙 과실·꽃다발 및 X자 교차 리본 (|X| <= 0.20, Z = 4.605..4.865)."""
    # ------------------------------------------------------------------
    # (1) 중앙 석재 지지 쿠션 (이맛돌 Z=4.606 위 + 띠 A + 벽면 밀착)
    # ------------------------------------------------------------------
    nz = 18
    n_arc = 16
    z_lo, z_hi = KEY_Z_TOP - 0.003, 4.835
    rings = []
    for iz in range(nz + 1):
        u = iz / nz
        z = z_lo + (z_hi - z_lo) * u
        bell = max(0.0, math.sin(math.pi * (0.12 + 0.84 * u))) ** 0.72
        hw = max(0.035, 0.164 * bell)
        d_b = backing_depth(0.0, z) - EMBED
        # 중앙 지지 쿠션을 약간 뒤로 물려 과실·꽃 사이로 빈 코어 면이 비치지 않도록 함
        d_front = max(d_b + 0.026, 0.128 * (0.45 + 0.55 * bell))
        ring = []
        for j in range(n_arc):
            th = math.pi * j / (n_arc - 1)
            x = hw * math.cos(th)
            d = d_b + (d_front - d_b) * (max(0.0, math.sin(th)) ** 0.80)
            ring.append(Vector((x, y_from_d(d), z)))
        ring.append(Vector((-hw * 0.45, y_from_d(d_b), z)))
        ring.append(Vector((+hw * 0.45, y_from_d(d_b), z)))
        rings.append(ring)
    add_closed_loft(bm, rings, cap_start=True, cap_end=True)

    # ------------------------------------------------------------------
    # (2) 중앙 과실·꽃다발 (빈 공간 없이 과실·열매·5엽 로제트가 빽빽하게 맞물려 꽉 찬 구성)
    # ------------------------------------------------------------------
    hero_fruits = [
        # 상단 중앙 대표 과실
        (0.000, 4.812, 0.126, 0.042, 0.039, 0.040, Vector((0.00, -0.94, +0.34)), 0.04),
        # 상단 좌·우 측면 과실 (중앙 과실과 밀착)
        (-0.064, 4.790, 0.130, 0.040, 0.037, 0.038, Vector((-0.26, -0.94, +0.22)), 0.06),
        (+0.064, 4.790, 0.130, 0.040, 0.037, 0.038, Vector((+0.26, -0.94, +0.22)), 0.06),
        # 중앙 정면 메인 과실 (X 리본 교차점 바로 위 봉긋한 중심)
        (0.000, 4.748, 0.136, 0.044, 0.039, 0.041, Vector((0.00, -0.99, +0.10)), 0.0),
        # 중하 좌·우 대형 과실 (리본 상·하 틈새 완전 밀폐)
        (-0.106, 4.742, 0.126, 0.038, 0.035, 0.036, Vector((-0.34, -0.93, +0.05)), 0.05),
        (+0.106, 4.742, 0.126, 0.038, 0.035, 0.036, Vector((+0.34, -0.93, +0.05)), 0.05),
        # 중앙 좌·우 X 리본 바로 뒤 쐐기 과실 (리본과 주연 과실 사이 틈새 제거)
        (-0.056, 4.724, 0.134, 0.034, 0.031, 0.032, Vector((-0.20, -0.98, +0.02)), 0.0),
        (+0.056, 4.724, 0.134, 0.034, 0.031, 0.032, Vector((+0.20, -0.98, +0.02)), 0.0),
        # 하단 좌·우 과실 (이맛돌 상단 바로 위, 리본 하부 밀착)
        (-0.054, 4.660, 0.134, 0.034, 0.031, 0.032, Vector((-0.18, -0.96, -0.20)), 0.0),
        (+0.054, 4.660, 0.134, 0.034, 0.031, 0.032, Vector((+0.18, -0.96, -0.20)), 0.0),
        # 하단 외측 좌·우 과실 (로제트와 하단 리본 사이 틈새 밀폐)
        (-0.104, 4.668, 0.130, 0.032, 0.029, 0.030, Vector((-0.28, -0.94, -0.15)), 0.0),
        (+0.104, 4.668, 0.130, 0.032, 0.029, 0.030, Vector((+0.28, -0.94, -0.15)), 0.0),
        # 하단 중앙 소과실 (이맛돌 상단 Z=4.609 밀착)
        (0.000, 4.642, 0.140, 0.031, 0.029, 0.030, Vector((0.00, -0.95, -0.30)), 0.0),
    ]
    for x, z, dc, rx, ry, rz, aim, pt in hero_fruits:
        add_sculpted_fruit(
            bm, Vector((x, y_from_d(dc), z)),
            rx, ry, rz, aim_dir=aim,
            lobes=5, lobe_amp=0.050, dimple=0.24, pear_taper=pt, segs=20, rings=12,
        )

    # 좌·우 둥근 5엽 로제트 꽃송이 (중앙 과실 뭉치 양옆 포인트 — 크고 풍성하게 밀착)
    for sx in (-1.0, 1.0):
        add_carved_blossom(
            bm,
            Vector((sx * 0.142, y_from_d(0.138), 4.696)),
            Vector((sx * 0.34, -0.94, -0.05)).normalized(),
            radius=0.039, n_petals=5, thick=0.017, phase=math.radians(12 * sx),
        )

    # 모든 미세 틈새 + 상단 크라운을 빈틈없이 메우는 밀집 열매(berries)
    accent_berries = [
        (0.000, 4.852, 0.102, 0.022),
        (-0.042, 4.838, 0.116, 0.023),
        (+0.042, 4.838, 0.116, 0.023),
        (-0.088, 4.824, 0.112, 0.022),
        (+0.088, 4.824, 0.112, 0.022),
        # 상단 후면 크라운 보강(TOP VIEW 완전 밀폐)
        (0.000, 4.826, 0.064, 0.026),
        (-0.048, 4.820, 0.068, 0.025),
        (+0.048, 4.820, 0.068, 0.025),
        (-0.108, 4.792, 0.116, 0.024),
        (+0.108, 4.792, 0.116, 0.024),
        (-0.146, 4.762, 0.122, 0.024),
        (+0.146, 4.762, 0.122, 0.024),
        (-0.038, 4.772, 0.142, 0.022),
        (+0.038, 4.772, 0.142, 0.022),
        (-0.042, 4.702, 0.144, 0.022),
        (+0.042, 4.702, 0.144, 0.022),
        (-0.086, 4.696, 0.140, 0.022),
        (+0.086, 4.696, 0.140, 0.022),
        (-0.142, 4.652, 0.128, 0.022),
        (+0.142, 4.652, 0.128, 0.022),
        (-0.088, 4.632, 0.128, 0.022),
        (+0.088, 4.632, 0.128, 0.022),
        (-0.034, 4.632, 0.136, 0.021),
        (+0.034, 4.632, 0.136, 0.021),
    ]
    for x, z, dc, rad in accent_berries:
        aim = Vector((x * 2.0, -1.0, (z - 4.72) * 1.6)).normalized()
        add_sculpted_fruit(
            bm, Vector((x, y_from_d(dc), z)),
            rad, rad * 0.92, rad * 0.96,
            aim_dir=aim, lobes=5, lobe_amp=0.035, dimple=0.18, segs=14, rings=8,
        )

    # ------------------------------------------------------------------
    # (3) 상단 뒤 아칸서스 잎(TOP VIEW 크라운 덮음) + 하단 이맛돌 받침 잎
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # 상단 외측 부채꼴 잎
        spts = [
            Vector((sx * 0.025, y_from_d(0.040), 4.812)),
            Vector((sx * 0.072, y_from_d(0.088), 4.840)),
            Vector((sx * 0.128, y_from_d(0.115), 4.852)),
        ]
        npts = [
            Vector((sx * 0.10, -0.78, 0.62)).normalized(),
            Vector((sx * 0.22, -0.85, 0.48)).normalized(),
            Vector((sx * 0.34, -0.88, 0.34)).normalized(),
        ]
        add_acanthus_leaf(
            bm, spts, npts,
            max_half_w=0.034, base_thick=0.012, tip_thick=0.0055,
            n_lobes=3, lobe_amp=0.18, lobe_curl=0.004,
            midrib_h=0.0048, cup_depth=0.0040, tip_curl=0.010, nu=18, nv_half=4,
        )
        # 상단 후면 크라운을 덮는 2번째 중앙 쪽 잎 (TOP VIEW 완벽 마감)
        spts2 = [
            Vector((sx * 0.008, y_from_d(0.018), 4.810)),
            Vector((sx * 0.038, y_from_d(0.062), 4.844)),
            Vector((sx * 0.076, y_from_d(0.098), 4.858)),
        ]
        npts2 = [
            Vector((0.0, -0.55, 0.84)).normalized(),
            Vector((sx * 0.12, -0.72, 0.68)).normalized(),
            Vector((sx * 0.20, -0.82, 0.54)).normalized(),
        ]
        add_acanthus_leaf(
            bm, spts2, npts2,
            max_half_w=0.030, base_thick=0.011, tip_thick=0.0052,
            n_lobes=2, lobe_amp=0.15, lobe_curl=0.003,
            midrib_h=0.0042, cup_depth=0.0035, tip_curl=0.007, nu=16, nv_half=4,
        )

    # 하단 이맛돌 상단 평면(Z=4.609) 위에 얹히는 받침 잎
    for sx, x0, x1, d1 in ((-1.0, -0.02, -0.120, 0.146), (1.0, 0.02, 0.120, 0.146)):
        spts = [
            Vector((x0, y_from_d(0.115), 4.640)),
            Vector(((x0 + x1) * 0.5, y_from_d(0.138), 4.622)),
            Vector((x1, y_from_d(d1), 4.614)),
        ]
        npts = [
            Vector((0.0, -0.95, -0.25)).normalized(),
            Vector((sx * 0.2, -0.94, -0.28)).normalized(),
            Vector((sx * 0.3, -0.90, -0.32)).normalized(),
        ]
        add_acanthus_leaf(
            bm, spts, npts,
            max_half_w=0.026, base_thick=0.010, tip_thick=0.0050,
            n_lobes=2, lobe_amp=0.16, lobe_curl=0.0035,
            midrib_h=0.0040, cup_depth=0.0032, tip_curl=0.006, nu=14, nv_half=3,
        )

    # ------------------------------------------------------------------
    # (4) 중앙 주연 X자 교차 리본 (Pass 2 수정: 공중 직선 돌출 제거!
    #     하단 끝이 이맛돌 모서리(|X|≈0.16)에서 자연스럽게 위로 휘며 스웨그 잎 속으로 감겨 들어감!)
    # ------------------------------------------------------------------
    def make_center_ribbon(direction: int, is_over: bool):
        """direction=+1: 좌하->우상(위), direction=-1: 우하->좌상(아래)."""
        # 명시적 3D 제어점으로 47425·레퍼런스의 우아한 감김 곡선 재현:
        # 하단 끝: 스웨그 하부 잎 속(x=-0.168*dir, z=4.658, d=0.095) -> 이맛돌 위 최저점(x=-0.095*dir, z=4.646, d=0.152)
        # -> 중앙 교차점(x=0, z=4.702, d=0.172/0.159) -> 상단 스웨그 속(x=+0.188*dir, z=4.798, d=0.098)
        d_c = 0.175 if is_over else 0.161
        d_lo = 0.160 if is_over else 0.152
        d_hi = 0.156 if is_over else 0.148
        ctrl = [
            Vector((direction * -0.176, y_from_d(0.088), 4.668)),  # 하단 끝: 스웨그 하부 잎 뒤로 깔끔히 말려 들어감
            Vector((direction * -0.140, y_from_d(0.132), 4.648)),  # 하단 굽이(이맛돌 모서리 안쪽)
            Vector((direction * -0.075, y_from_d(d_lo),  4.656)),  # 중앙 아래 볼록 아치
            Vector((0.0,                y_from_d(d_c),   4.702)),  # 정중앙 교차점
            Vector((direction * +0.085, y_from_d(d_hi),  4.756)),  # 상단 상승 곡선
            Vector((direction * +0.155, y_from_d(0.130), 4.788)),  # 우상단 잎 포켓 진입
            Vector((direction * +0.195, y_from_d(0.092), 4.796)),  # 상단 끝: 스웨그 잎 속 매립
        ]
        norms = [
            Vector((direction * -0.45, -0.88, -0.15)).normalized(),
            Vector((direction * -0.32, -0.92, -0.22)).normalized(),
            Vector((direction * -0.18, -0.97, -0.15)).normalized(),
            Vector((0.0,               -1.00,  0.00)),
            Vector((direction * +0.22, -0.96, +0.14)).normalized(),
            Vector((direction * +0.35, -0.92, +0.18)).normalized(),
            Vector((direction * +0.45, -0.88, +0.15)).normalized(),
        ]
        add_swept_ribbon(
            bm, ctrl, norms,
            half_w_start=0.0110, half_w_end=0.0110,
            thick=0.0115, nu=42, beaded=True, width_swell=0.45,
        )

    make_center_ribbon(direction=+1, is_over=True)
    make_center_ribbon(direction=-1, is_over=False)


# ==============================================================================
# 5. 벽면 후방 클램프 + UV(1 UV = 1 m) + 조립 및 내보내기
# ==============================================================================
def clamp_rear_wall(bm):
    """어떠한 잎 끝이나 코어도 벽면(Y_WALL) 뒤로 EMBED(4.5 mm) 이상 과도하게 파고들지 않도록 정밀 클램프."""
    y_max_allowed = Y_WALL + EMBED + 0.0005
    for v in bm.verts:
        if v.co.y > y_max_allowed:
            v.co.y = y_max_allowed


def box_project_uv_1m(mesh, uv_name="Float2"):
    """blend_gyeonggi.py 규칙과 완벽 동일한 1 UV = 1 m 상자 투영 UV 생성."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.get(uv_name) or bm.loops.layers.uv.new(uv_name)
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for l in f.loops:
            p = l.vert.co
            l[uv_layer].uv = (p.x, p.y) if ax == 2 else ((p.x, p.z) if ax == 1 else (p.y, p.z))
    bm.to_mesh(mesh)
    bm.free()
    mesh.uv_layers.active = mesh.uv_layers.get(uv_name)


def build_festoon_object(collection=None, material=None, subsurf_levels: int = 1):
    """석재 꽃줄 부조 장식 오브젝트(DET_Entrance_Festoon) 생성 후 반환."""
    bm = bmesh.new()

    build_boss_medallion(bm, -1.0)
    build_boss_medallion(bm, +1.0)
    build_vertical_drop(bm, -1.0)
    build_vertical_drop(bm, +1.0)
    build_swag_arm(bm, -1.0)
    build_swag_arm(bm, +1.0)
    build_central_bouquet_and_ribbons(bm)

    clamp_rear_wall(bm)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    target_col = collection or bpy.context.scene.collection
    target_col.objects.link(obj)

    if subsurf_levels > 0:
        mod = obj.modifiers.new(name="Subsurf", type="SUBSURF")
        mod.levels = subsurf_levels
        mod.render_levels = subsurf_levels
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = obj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        new_mesh.name = OBJECT_NAME
        old_mesh = obj.data
        obj.modifiers.remove(mod)
        obj.data = new_mesh
        bpy.data.meshes.remove(old_mesh)

    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    box_project_uv_1m(obj.data, uv_name="Float2")

    if material is None:
        material = bpy.data.materials.get(MAT_NAME)
    if material is None:
        material = bpy.data.materials.new(MAT_NAME)
        bsdf = material.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.604, 0.554, 0.448, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.78
        material.diffuse_color = (0.604, 0.554, 0.448, 1.0)
    obj.data.materials.clear()
    obj.data.materials.append(material)

    return obj


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0

    col = bpy.data.collections.new(COLLECTION_NAME)
    sc.collection.children.link(col)

    obj = build_festoon_object(collection=col, subsurf_levels=1)

    pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    print(f"[FESTOON v2] Built {obj.name}: verts={len(obj.data.vertices)}, polys={len(obj.data.polygons)}")
    print(f"  BBox X=[{min(xs):.4f}, {max(xs):.4f}] (w={max(xs)-min(xs):.4f} m)")
    print(f"  BBox Y=[{min(ys):.4f}, {max(ys):.4f}] (d_max={Y_WALL-min(ys):.4f} m, back={Y_WALL-max(ys):+.4f} m)")
    print(f"  BBox Z=[{min(zs):.4f}, {max(zs):.4f}] (h={max(zs)-min(zs):.4f} m)")

    blend_out = os.path.join(OUT_DIR, "gyeonggi_entrance_festoon.blend")
    glb_out = os.path.join(OUT_DIR, "gyeonggi_entrance_festoon.glb")
    bpy.ops.wm.save_as_mainfile(filepath=blend_out)
    bpy.ops.export_scene.gltf(filepath=glb_out, export_format="GLB", use_selection=False)
    print(f"[FESTOON v2] Saved standalone assets:\n  {blend_out}\n  {glb_out}")


if __name__ == "__main__":
    main()
