"""경기도청 본관 — 외부 장식·창호·문·계단 난간 (build_gyeonggi.py 가 불러 씀).

원형(proto) 좌표: 벽을 따라 로컬 X, 바깥쪽 = 로컬 −Y, 벽 바깥면 = y 0, Z = 지면 기준 절대 높이.
배치: inst(at=(벽 위 점), rot=(0,0,yaw)). yaw: 바깥 −Y 0°, +Y 180°, −X 270°, +X 90°.
치수 근거(도면 번호)는 각 함수 주석. 추정은 MODEL_NOTES.md 의 EST 목록.
"""
import math
from shapely.affinity import translate
from shapely.geometry import LineString, Polygon, box as sbox
from shapely.ops import unary_union
import build_gyeonggi as B

f3 = lambda v: f"{v:.3f}"


# ---------------- 2D → Sculta 도우미 ----------------
def ring_pts(coords):
    pts = [(round(x, 4), round(y, 4)) for x, y in coords]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    out = []
    for p in pts:
        if not out or p != out[-1]:
            out.append(p)
    return out


def P(pts):
    return "[" + ", ".join(f"({f3(x)}, {f3(y)})" for x, y in pts) + "]"


def ext2d(poly, z0, z1):
    """shapely 다각형(구멍 가능) → extrude2d (평면 XY, 높이 z0..z1)."""
    if poly.geom_type == "MultiPolygon":
        parts = [ext2d(p, z0, z1) for p in poly.geoms]
        return union(parts)
    from shapely.geometry.polygon import orient
    poly = orient(poly.buffer(0), 1.0)
    holes = [ring_pts(h.coords) for h in poly.interiors]
    hs = f", holes=[{', '.join(P(h) for h in holes)}]" if holes else ""
    return f"extrude2d({P(ring_pts(poly.exterior.coords))}, {f3(z0)}, {f3(z1)}{hs})"


def vslab(poly, y0, y1):
    """(x, z) 평면 다각형 → 두께 y0..y1 의 수직 판 (rot(90,0,0): 평면 y → Z, 돌출 z → −Y)."""
    return f"({ext2d(poly, -y1, -y0)} | rot(90, 0, 0))"


def union(items):
    items = [i for i in items if i]
    if not items:
        return None
    if len(items) == 1:
        return items[0]
    return "(" + items[0] + "".join(f" | add({i})" for i in items[1:]) + ")"


def bx(x0, x1, y0, y1, z0, z1):
    return B.box(x0, x1, y0, y1, z0, z1)


def outline(w, z0, z1, head, rise=0.0, grow=0.0, n=20):
    """개구 윤곽(x, z) — 원점 = 개구 가운데. grow 만큼 바깥으로 키운 윤곽(동심)."""
    c = w / 2 + grow
    if head == "flat":
        return Polygon([(-c, z0), (c, z0), (c, z1 + grow), (-c, z1 + grow)])
    if head == "arch":
        zb = min(z0, z1)
        pts = ([(-c, zb), (c, zb)] if zb < z1 else []) + [(c * math.cos(a), z1 + c * math.sin(a)) for a in
                                                          [math.pi * i / n for i in range(n + 1)]]
        poly = Polygon(pts)
        if z0 > z1:                                        # 홍예 시작보다 위에서 자른 반원
            poly = poly.intersection(sbox(-c - 1, z0, c + 1, z1 + c + 1))
        return poly
    c0 = w / 2
    R0 = (c0 * c0 + rise * rise) / (2 * rise)
    zc = z1 + rise - R0
    R = R0 + grow
    phi = math.asin(min(1.0, c / R))
    pts = [(-c, z0), (c, z0)] + [(R * math.cos(math.pi / 2 - phi + 2 * phi * i / n), zc + R * math.sin(math.pi / 2 - phi + 2 * phi * i / n))
                                 for i in range(n + 1)]
    return Polygon(pts)


def top_z(t, grow=0.0):
    if t["head"] == "flat":
        return t["z1"] + grow
    if t["head"] == "arch":
        return t["z1"] + t["w"] / 2 + grow
    return t["z1"] + t["rise"] + grow


# v3.12 아치 줄눈 모르타르(사용자 지시 2026-12-19 「아치쪽에 몰드 사이에 줄눈이 동일하게 흰색으로 보이게」):
#   쐐기 벽돌 틈 · 이음 홈 뒤에 흰 모르타르 '속'(M_Mortar)을 둔다. 속 = 조각들의 틈을 메운 윤곽에서 MORTAR_IN(3 mm) 줄인 판이고,
#   깊이는 조각 앞면 + 3 mm ~ 벽면 − 0.8 mm(벽면 앞에만 → 벽 개구 면과 만나지 않음). 반원통 덮개는 속을 몸 안에 묻는다(홈 6 mm 중 3 mm 가 흼).
MORTAR_IN, MORTAR_WALL = 0.003, 0.0008


def mcore(y_front, wall=0.0):
    """속의 깊이 범위: 조각 앞면 + 3 mm ~ 벽면 − 0.8 mm."""
    return (y_front + MORTAR_IN, wall - MORTAR_WALL)


def mortar_env(polys, close):
    """조각 다각형들의 틈(폭 ≤ 2·close)을 메운 윤곽을 MORTAR_IN 만큼 줄인 것."""
    env = unary_union([p.buffer(close, join_style=2, mitre_limit=10) for p in polys])
    return env.buffer(-close - MORTAR_IN, join_style=2, mitre_limit=10)


def mortar_slab(env, ya, yb):
    """env(Polygon | MultiPolygon) → 두께 ya..yb 판. 0.5 mm 단순화(buffer 가 남긴 길이 0 변 · 짧은 변 → Sculta 얇은 면 · 자기 교차 방지)."""
    env = env.simplify(0.0005, preserve_topology=True)
    geoms = [env] if env.geom_type == "Polygon" else [g for g in env.geoms if g.area > 1e-6]
    return union([vslab(g, ya, yb) for g in geoms])


def voussoirs(t, depth, n, y0=-0.07, y1=0.03, key=0.12, gap=0.012, soffit=0.0, core=None):
    """아치·평아치 홍예석(쐐기돌 포함). 반원: 중심 = (0, z1); 평아치: 동심 원호.
    soffit: 밑면(안 반지름)을 개구보다 이만큼 안쪽으로(벽 개구 커터 64각 활꼴의 처짐 + 3 mm → 같은 면 겹침 없음).
    core = (ya, yb) 이면 조각 대신 줄눈 모르타르 속(v3.12)을 돌려준다."""
    w, z1 = t["w"], t["z1"]
    if t["head"] == "arch":
        cz, R0, a0, a1 = z1, w / 2, 0.0, math.pi
    elif t["head"] == "seg":
        c0, rise = w / 2, t["rise"]
        R0 = (c0 * c0 + rise * rise) / (2 * rise)
        cz = z1 + rise - R0
        phi = math.asin(c0 / R0)
        a0, a1 = math.pi / 2 - phi, math.pi / 2 + phi
    else:
        return None
    out, polys = [], []
    da = (a1 - a0) / n
    if gap is None:                      # 벽돌 홍예(v3.13): 두께 가운데에서 줄눈 폭 BJW
        gap = BJW * R0 / (R0 + depth / 2)
    for i in range(n):
        g = gap / (2 * R0)
        s, e = a0 + da * i + g, a0 + da * (i + 1) - g
        ro = R0 + depth + (key if i == n // 2 else 0.0)
        arc = lambda r, a: (r * math.cos(a), cz + r * math.sin(a))
        k = max(2, math.ceil((e - s) / (math.pi / 32)))            # 큰 돌도 원호를 따라가게(돌 1개 = 세모 되던 문제)
        pts = [arc(ro, s + (e - s) * j / k) for j in range(k + 1)] + [arc(R0 - soffit, s + (e - s) * j / k) for j in range(k, -1, -1)]
        if t["head"] == "seg":           # 평아치: 양 끝 홍예석은 수직면으로 깎아 벽선에 맞춤(현관상세)
            pass
        polys.append(Polygon(pts))
        out.append(vslab(Polygon(pts), y0 - (0.02 if i == n // 2 else 0), y1))
    if core:
        return mortar_slab(mortar_env(polys, 0.6 * gap * (R0 + depth + key) / R0 + 0.001), *core)
    return union(out)


def surround(t, b=0.13, y0=-0.06, y1=0.03, ears=False):
    """창 둘레 돌(architrave): 개구 윤곽을 b 만큼 키운 띠. 아래(창대 쪽)는 열려 있다."""
    outer = outline(t["w"], t["z0"], t["z1"], t["head"], t.get("rise", 0.0), grow=b)
    inner = outline(t["w"], t["z0"] - 0.05, t["z1"], t["head"], t.get("rise", 0.0), grow=0.0)
    poly = outer.difference(inner)
    if ears:                              # 귀(耳) 달린 머리 — 몸체 2층창(정면도)
        zt = t["z1"] - 0.10
        c = t["w"] / 2 + b
        poly = poly.union(sbox(-c - 0.07, zt - 0.16, c + 0.07, zt))
    return vslab(poly, y0, y1)


def sill(t, ext=0.15, proj=0.12, h=0.10, brackets=False):
    w, z0 = t["w"], t["z0"]
    s = [bx(-w / 2 - ext, w / 2 + ext, -proj, 0.03, z0 - h, z0)]
    if brackets:                          # 창대 밑 까치발 둘(정면도 몸체 2층)
        for x in (-w / 2 + 0.05, w / 2 - 0.05):
            s.append(vslab(Polygon([(x - 0.05, z0 - h), (x + 0.05, z0 - h), (x + 0.04, z0 - h - 0.22), (x - 0.04, z0 - h - 0.22)]),
                           -proj + 0.03, 0.03))
    return union(s)


def keystone(xc, zb, zt, wb=0.18, wt=0.28, y0=-0.10, y1=0.03):
    return vslab(Polygon([(xc - wb / 2, zb), (xc + wb / 2, zb), (xc + wt / 2, zt), (xc - wt / 2, zt)]), y0, y1)


def vent(z=0.40, r=0.235, ring=0.225):
    """지하 환기구: 반원 홍예 + 쇠살(어두운 반원판). 정면도·배면도 창 밑마다.
    47430 表側·裏側(1:20): 기단 윗면(0.40)에서 홍예 시작, 안 반지름 0.235, 홍예 바깥 반지름 0.46(꼭대기 0.86)."""
    t = dict(w=2 * r, z0=z, z1=z, head="arch")
    return union([voussoirs(t, ring, 7, y0=-0.05, y1=0.02, key=0.04),
                  vslab(Polygon([(r * math.cos(math.pi * i / 16), z + r * math.sin(math.pi * i / 16)) for i in range(17)]), -0.01, 0.02)])


# ---------------- 벽 면 배치 ----------------
def yaw(ax, out):
    return (0 if out < 0 else 180) if ax == "x" else (270 if out < 0 else 90)


def face_pt(ax, u, wc, out, y_extra=0.0):
    f = wc + out * (B.H1 + y_extra)
    return (u, f, 0.0) if ax == "x" else (f, u, 0.0)


_XREG = None      # exterior_details() 동안 외부 장식 배치(원형, 점, 회전)를 모은다 → 벽 부조 파기(_xtrim)


def placed(proto, pts, yaws):
    """inst() 와 같은 배치를 불리언용 식으로: 원형 | rot(0, 0, yaw) | move(점)."""
    out = []
    for p, yw in zip(pts, yaws):
        e = proto if not (float(yw) % 360) else f"({proto} | rot(0, 0, {yw}))"
        out.append(f"({e} | move({f3(p[0])}, {f3(p[1])}, {f3(p[2])}))")
    return out


def batch_ops(op, reg):
    """(원형, 점들, 회전들) 기록 → 같은 (원형, 회전)끼리 묶은 Sculta 일괄 불리언 op(원형, at=[...]) 목록."""
    grp = {}
    for proto, pts, yaws in reg:
        for p, yw in zip(pts, yaws):
            grp.setdefault((proto, float(yw) % 360), []).append(p)
    out = []
    for (proto, yw), pts in grp.items():
        e = proto if not yw else f"({proto} | rot(0, 0, {yw:g}))"
        at = "[" + ", ".join(f"({f3(p[0])}, {f3(p[1])}, {f3(p[2])})" for p in pts) + "]"
        out.append(f"{op}({e}, at={at})")
    return out


WALL_OPS = []     # v3.9 EXT_walls 에서 파낼 일괄 불리언(환기구 굴) — exterior_details 가 채우고 build_gyeonggi 가 씀


def inst_lines(proto, pts, yaws, group, name):
    if _XREG is not None:
        _XREG.append((proto, list(pts), list(yaws)))
    at = "[" + ", ".join(f"({f3(p[0])}, {f3(p[1])}, {f3(p[2])})" for p in pts) + "]"
    rot = "[" + ", ".join(f"(0, 0, {y})" for y in yaws) + "]"
    return f'inst({proto}, at={at}, rot={rot}, group="{group}", name="{name}")'


# ---------------- 띠·처마 (바깥면 둘레를 키운 고리) ----------------
def footprint():
    return unary_union([sbox(x0, y0, x1, y1) for x0, x1, y0, y1 in B.FOOT])


def band(z0, z1, proj, inset=0.04):
    F = footprint()
    ring = F.buffer(proj, join_style=2, mitre_limit=5).difference(F.buffer(-inset, join_style=2, mitre_limit=5))
    return ext2d(ring, z0, z1)


# 가로 띠(v3.6, 켜 자 GL = 0): (z0, z1, 내밀기). 47431 角家 입면 선 판독 + 47425 켜 표(BRICK_COURSES.md) + 47430 矩計
BANDS = [
    # v3.6f 내밀기는 1:20 斷面 확대 실측(벽면 기준). 예전 값(창대 띠 0.14 등)은 저해상 겹침에서 모델 선을 도면 선으로 잘못 읽은 것.
    (0.00, 0.355, 0.067), (0.35, 0.40, 0.035),   # 기단 돌(plinth): 47430 뒤 斷面 0.067, 윗모서리 0.35→0.40 경사. 높이 47425 0–5.8켜(0.40)
    (1.47, 1.53, 0.06), (1.52, 1.72, 0.09),      # 1층 창대 띠: 앞 斷面 0.093·뒤 0.09·47431 0.087(아래 모서리 쇠시리/모접기). 47431 1.47–1.72
    (4.47, 4.56, 0.035), (4.555, 4.67, 0.07),    # 2층 바닥 띠 A: 뒤 斷面 윗면 4.66 에서 0.067, 아래로 오목하게 4.48. 47431 4.47–4.68
    (5.16, 5.27, 0.045), (5.265, 5.33, 0.08), (5.325, 5.37, 0.10),   # 띠 B: 뒤 斷面 윗쇠시리 0.10(5.33–5.37), 오목 곡선 → 5.20 에서 0.03
    # 처마 아키트레이브(v3.6e): 47430 裏側 斷面·입면(평띠 9.00–9.10–9.255 는 0.025, 쇠시리 9.255–9.34 는 0.094),
    #   47431 정면 모서리 되돌림(8.98/9.10/9.27/9.33/9.35, 0.03·0.05·0.10), 47425 돌출부 모서리(0.08).
    #   몸체 정면 칸은 이 띠 대신 이빨 돌림띠(EXT_frieze_course), 날개 정면 붙임기둥 위는 주두 쇠시리.
    (9.00, 9.105, 0.02), (9.10, 9.265, 0.035), (9.26, 9.315, 0.06), (9.31, 9.345, 0.09),
    # 처마 돌림띠(v3.6e): 9.345–9.68 은 벽돌. 47430 앞 斷面(밑쇠시리 0.08–0.11, 코로나 판 0.21, 처마 밑 0.285, 물받이 끝 0.387)·
    #   뒤 斷面(0.09 / 0.195 / 0.307 / 0.367), 47431 斷面(붙임기둥 사이 0.064 / 0.19 / 끝 0.364)·모서리(0.095 / 0.236 / 0.29 / 0.39),
    #   47425 돌출부 모서리(0.082 / 0.204 / 0.32). 높이: 47431 9.68–9.72–9.76–9.90–9.95–10.03(–10.05), 47425 9.66/9.73/9.86/9.90/10.02.
    #   (예전 값 0.16 / 0.26 / 0.40 / 0.46 은 창 안쪽 면을 기준으로 잰 것이라 0.07–0.09 컸다)
    (9.68, 9.725, 0.04), (9.72, 9.77, 0.085), (9.765, 9.90, 0.21), (9.895, 9.95, 0.27), (9.945, 9.99, 0.32), (9.985, 10.05, 0.37),
]


# v3.8 돌 줄눈(사용자 결정 2026-12-15: 석재·부재 선만 형상, 벽돌 켜는 질감 단계 노멀맵). 홈 폭 8 mm · 깊이 6 mm.
JW, JD = 0.008, 0.006
# v3.13 아치 벽돌 줄눈 폭 = 벽 쌓기 줄눈(사용자 지적 2026-12-20 「아치 벽돌이 일반 벽돌보다 짙어 보인다 — 줄눈이 얇아서」):
#   벽 질감 Grout Width 0.0091 = keijo1909 프리셋 j(47425 켜 7.705 px ÷ 110.5 px/m = 0.0697 = 벽돌 60.6 + 줄눈 9.1 mm). 돌 줄눈 JW 8 mm 는 그대로.
BJW = 0.0091


def barrel_joints(cx, cz, R, r, n, y0, y1, ends=True):
    """반원통 벽돌 덮개(축 = y, 중심 (cx, cz), 바깥 R · 안 r)의 마구리 방사 이음 홈(v3.11): 장 수 n → 이음 n−1 줄.
    바깥 면 · 안(밑) 면은 길이 전체, 양 끝면은 r→R 방사선으로 JD 깊이. 반환 커터 식 목록."""
    out = []
    for j in range(1, n):
        th = math.pi * j / n
        d, p = (math.cos(th), math.sin(th)), (-math.sin(th), math.cos(th))
        strip = lambda ra, rb, w=BJW / 2: Polygon([(cx + d[0] * rr + e * p[0] * w, cz + d[1] * rr + e * p[1] * w) for rr, e in ((ra, -1), (rb, -1), (rb, 1), (ra, 1))])
        if ends and r > 0.02:
            # v3.12: 한 줄 = 테 모양 커터 하나(온 단면 띠에서 속을 뺌; 속은 더 넓게 → 옆면이 겹치지 않음).
            #   예전처럼 바깥 · 안 · 끝면 조각을 합치면 조각끼리 옆면이 같은 평면이라 불리언이 깨졌다(q25 뒤 연도 덮개 n 17, 경계 모서리 4).
            core = vslab(strip(r + JD, R - JD, 0.012), y0 + JD, y1 - JD)
            out.append(f"({vslab(strip(r - 0.03, R + 0.03), y0 - 0.02, y1 + 0.02)} | cut({core}))")
            continue
        out.append(vslab(strip(R - JD, R + 0.03), y0 - 0.01, y1 + 0.01))
        if r > 0.02:
            out.append(vslab(strip(r - 0.03, r + JD), y0 - 0.01, y1 + 0.01))
        if ends:
            out += [vslab(strip(max(r - 0.01, 0.0), R + 0.01), y1 - JD, y1 + 0.02), vslab(strip(max(r - 0.01, 0.0), R + 0.01), y0 - 0.02, y0 + JD)]
    return out
# 몸체 정면 2층 창 밑판(47430 表側: ±0.448, 5.71–5.93, 양끝 발 ±0.26–0.448 은 5.63 까지)
APRON2 = Polygon([(-0.448, 5.63), (-0.26, 5.63), (-0.26, 5.71), (0.26, 5.71), (0.26, 5.63), (0.448, 5.63), (0.448, 5.93), (-0.448, 5.93)])


def wall_cuts(wins):
    """벽 홈(들어간 판): 몸체 정면 2층 창 밑판 0.04(47430 앞 斷面) + 날개(gyeonggi_wing: 정면 앞치마·긴 판 칸, 안뜰 갓 창 앞치마)."""
    import gyeonggi_wing as W
    out = []
    for c in B.BAR_F:
        for s in (-1, 1):
            out.append(f"({vslab(APRON2, -0.05, 0.04)} | move({f3(B.sh(s * c))}, {f3(-B.H1)}, 0))")
    return out + W.wall_cuts(wins)


# ---------------- 창구 (v3.9, 47426 1:20 · WING_READINGS) ----------------
# 受付口(통로 서벽, 평면 y 808): 개구 .76, 선반 윗면 1.36(두께 .06, 통로 쪽 .15 · 방 쪽 .07 내밀기, 폭 1.05, 까치발 3 = u 0 · ±.36),
#   머리 2.91, 통로 쪽 벽돌 부챗살 윗면 3.27(윗변 반폭 .557, 17장). 창: 아래 막힌 판 1.39–1.63 · 유리 1.64–2.10 · 만남대 2.10–2.15 ·
#   유리 2.15–2.62 · X 격자 2.62–2.89(3칸), 3열. 창틀은 벽 속 통로 면에서 .24–.35(斷面). 宿直室 창(통로 동벽)은 상세 없음 → 같은 꼴 __EST.
UK = dict(w=0.76, z0=1.36, z1=2.91, fan=3.27, fan_hw=0.557, n=17, y=808)
UK_FR = (0.24, 0.35)
# 支拂口(土間 ↔ 사무실 칸막이 전체, 평면 y 885.5–933): 밑 .91–1.14 · 몸(널) 1.14–1.81 · 상판 1.81–1.856(평면 x 1129.2–1137.3) ·
#   2칸 × 3짝(윗유리 2.36–2.81 · 아래 1.88–2.32, 가운데 창구 .34 폭 1.88–2.29 는 열림) · 틀 머리 2.854 · 돌림띠 3.116. 기둥 양끝·가운데.
SHC = dict(z0=0.93, z1=2.854)
SHC_LIGHTS = ((0.17, 0.63), (0.69, 1.03), (1.09, 1.54), (1.75, 2.21), (2.28, 2.62), (2.68, 3.14))   # 뒤 끝(土間 뒷벽 면)에서 앞으로 m
SHC_POSTS = ((0.0, 0.15), (1.58, 1.73), (3.16, 3.347))


def uk_faces():
    """受付口 벽: (통로 벽면 |X|, 방 쪽 벽면 |X|, 가운데 Y)."""
    return abs(B.X(B.PASSAGE[1])), abs(B.room_rect((660, 703, 788, 869), "1F")[1]), B.Y(UK["y"])


def shc_faces():
    """支拂口 칸막이: (土間 쪽 면 X, 사무실 쪽 면 X, 뒤 끝 Y, 앞 끝 Y) — 土間 방 윤곽(벽 면에 맞춘 값)."""
    d = B.room_rect(B.DOMA, "1F")
    return d[1], B.room_rect((1134, 1206, 861, 933), "1F")[0], d[3], d[2]


# v3.18 (재점검 2026-12-22) 방 안쪽 나무 마감: 47430 矩計(1:20)에 앞 · 뒤 창, 1 · 2층 모두 그려져 있는데 계단실 창 BS1 말고는 빠져 있었다.
#   창 둘레틀: 개구 옆 ±.455 → ±.56(폭 .105), 머리 3.93 → 4.045. 창턱 1.789–1.845(±.615, 벽 안면에서 앞창 .10 · 뒷창 .075 → .085), 밑판 ±.553 밑 1.678.
#   걸레받이: 윗선 1.15 · 5.49(47430 y 917 · 604), 두께 .03. 문 둘레틀(2층 문): 문짝 옆 · 위에서 .145(554 → 565 px), 밑 받침 높이 .27.
#   높이는 창마다 나무 문지방 윗선(SASH sill)에서 잰다: 창턱 윗면 +.03 · 밑면 −.012, 밑판 밑 −.13(47428 BS1 · 47430 BF1 두 창의 가운데 값).
#   뺀 곳: 47429 전용 마감 방(大臣室 · 次官室), 1층 계단실 벽(斷面이 없어 걸레받이가 층계를 어떻게 따라가는지 모름), 土間, 층계 밑 給仕控所(RS 창 · 낮은 문).
JN = dict(cas=0.105, cas_y=0.035, stool=(0.030, -0.012, 0.16, 0.085), apron=(-0.13, 0.098, 0.030), sk_h=0.215, sk_t=0.030, dc=0.08, dc_in=0.02, dc_y=0.030, pl=(0.27, 0.040))


def interior_joinery(M, G):
    import gyeonggi_wing as W
    L, J, miss = [], JN, []
    rects = {"1F": [(tuple(r), B.room_rect(r, "1F")) for r in B.ROOMS_1F], "2F": [(tuple(r), B.room_rect(r, "2F")) for r in B.ROOMS_2F]}
    minister = {(395, 504, 790.3, 857), (507, 600, 790.3, 857)}

    def room(fl, x, y, k):
        c = [(n, q) for n, q in rects[fl] if q[0] < x < q[1] and q[2] < y < q[3]]
        return max(c, key=lambda t: t[1][k + 1] - t[1][k]) if c else None
    # 1) 창
    protos = {}
    for ax, u, kind, wc, out, _nm in B.window_records():
        if kind in ("BS1", "RS"):
            continue
        fl = "1F" if B.WTYPE[kind]["z0"] < 4 else "2F"
        f = wc + out * B.H1
        p = (u, f - out * 1.2) if ax == "x" else (f - out * 1.2, u)
        hit = room(fl, *p, 0 if ax == "x" else 2)
        if not hit or hit[0] in minister:
            miss += [] if hit else [("창", kind, round(u, 2))]
            continue
        q = hit[1]
        lo, hi = (q[0], q[1]) if ax == "x" else (q[2], q[3])
        face = (q[2] if out < 0 else q[3]) if ax == "x" else (q[0] if out < 0 else q[1])
        dep, yw = round(abs(face - f), 3), yaw(ax, out)
        sx = round(math.cos(math.radians(yw)) if ax == "x" else math.sin(math.radians(yw)))
        a, b = sorted((sx * (lo - u), sx * (hi - u)))                                # 로컬 x 로 본 방 끝(가까우면 자름)
        key = (kind, dep, round(max(a, -0.9), 3), round(min(b, 0.9), 3))
        protos.setdefault(key, []).append((face_pt(ax, u, wc, out), yw))
    for n, ((kind, dep, a, b), lst) in enumerate(sorted(protos.items())):
        t, sd = B.WTYPE[kind], W.SASH[kind]
        zs, y1, hw = sd["sill"][1], sd["yf"][1], t["w"] / 2
        st, ap = J["stool"], J["apron"]
        clip = sbox(a - 0.003, 0, b + 0.003, 20)
        o = lambda g: outline(t["w"], zs + st[0] - 0.002, t["z1"], t["head"], t.get("rise", 0.0), grow=g, n=24)
        cas = o(J["cas"]).difference(sbox(-hw - 0.006, 0, hw + 0.006, zs + 0.2).union(o(0.006))).intersection(clip)
        c = lambda v: round(min(max(v, a - 0.003), b + 0.003), 3)
        parts = [vslab(cas, dep - 0.004, dep + J["cas_y"]),
                 bx(-hw - 0.002, hw + 0.002, round(y1 - 0.01, 3), dep + 0.02, round(zs + st[1], 3), round(zs + st[0], 3)),
                 bx(c(-hw - st[2]), c(hw + st[2]), dep - 0.004, dep + st[3], round(zs + st[1], 3), round(zs + st[0], 3)),
                 bx(c(-hw - ap[1]), c(hw + ap[1]), dep - 0.004, dep + ap[2], round(zs + ap[0], 3), round(zs + st[1] + 0.004, 3))]
        L.append(f"_wtrim{n} = {union(parts)} | flat() | {M['frame']}")
        L.append(inst_lines(f"_wtrim{n}", [p for p, _ in lst], [y for _, y in lst], G, f"INT_window_trim_{kind}_{n}"))
    # 2) 문 둘레틀(벽 양쪽 면) + 3) 걸레받이 자리에서 뺄 문
    cas, holes = [], {"1F": [], "2F": []}
    for r in B.door_records():
        ax, wc, u0, u1, zf, h, kind, fl, _src = r
        if kind == "gate":
            continue
        g = J["dc"] - 0.005 if kind == "in" else 0.22
        holes[fl].append(sbox(u0 - g, wc - 0.7, u1 + g, wc + 0.7) if ax == "x" else sbox(wc - 0.7, u0 - g, wc + 0.7, u1 + g))
        if kind != "in":
            continue
        for sg in (-1, 1):
            um = (u0 + u1) / 2
            hit = room(fl, *((um, wc + sg * 0.45) if ax == "x" else (wc + sg * 0.45, um)), 0 if ax == "x" else 2)
            if h < 2.0 or (hit and hit[0] in minister):
                continue
            q = hit[1] if hit else None
            face = None if not q else ((q[2] if sg > 0 else q[3]) if ax == "x" else (q[0] if sg > 0 else q[1]))
            if face is None or not 0.05 < abs(face - wc) < 0.42:
                miss.append(("문", fl, ax, round(wc, 2), round(um, 2), sg))
                continue
            lo, hi = (q[0], q[1]) if ax == "x" else (q[2], q[3])

            def bar(a, b, d0, d1, z0, z1):
                a, b = round(max(a, lo - 0.003), 3), round(min(b, hi + 0.003), 3)
                if b - a < 0.01:
                    return None
                v = sorted((round(d0, 3), round(d1, 3)))
                return bx(a, b, *v, round(z0, 3), round(z1, 3)) if ax == "x" else bx(*v, a, b, round(z0, 3), round(z1, 3))
            dc, di, zt = J["dc"], J["dc_in"], zf + h
            fb, ff, fp, fi = face - sg * 0.012, face + sg * (J["dc_y"] + 0.003), face + sg * J["pl"][1], wc + sg * 0.075
            zb = zf - 0.002                                       # 밑면: 걸레받이(−10 mm) · 날개 아치(−4 mm)와 다른 높이
            cas += [bar(u0 - dc, u0 + di, fb, ff, zb, zt + dc), bar(u1 - di, u1 + dc, fb, ff, zb, zt + dc),
                    bar(u0 + di - 0.01, u1 - di + 0.01, fb + sg * 0.002, ff - sg * 0.003, zt - di, zt + dc - 0.003),                        # 윗대는 옆대보다 3 mm 안
                    bar(u0 - 0.004, u0 + di - 0.003, fi, face + sg * 0.010, zb, zt + 0.004), bar(u1 - di + 0.003, u1 + 0.004, fi, face + sg * 0.010, zb, zt + 0.004),
                    bar(u0 + 0.007, u1 - 0.007, fi - sg * 0.003, face + sg * 0.013, zt - di + 0.003, zt + 0.007),                            # 문틀까지 메우는 속대
                    bar(u0 - dc - 0.006, u0 + di - 0.006, fb + sg * 0.004, fp, zb, zf + J["pl"][0]), bar(u1 - di + 0.006, u1 + dc + 0.006, fb + sg * 0.004, fp, zb, zf + J["pl"][0])]
    L.append(f'INT_door_casing = {union([c for c in cas if c])} | flat() | {M["doorframe"]} | group("{G}")')
    # 3) 걸레받이: 이어진 방은 합친 둘레, 굴뚝몸은 감싸고, 문 · 계단 자리는 뺀다
    corner = Polygon([(B.X(1100) + 0.02, B.Y(788) + 0.02), (B.X(1100) - 0.64, B.Y(788) + 0.02), (B.X(1100) + 0.02, B.Y(788) - 0.64)])
    sk = []
    for fl, zf in (("1F", B.Z_1F), ("2F", B.Z_2F)):
        skip = set(minister) | {(710, 785, 790.3, 857), (660, 703, 790.3, 869)} if fl == "2F" else {(895, 960, 788, 857), tuple(B.DOMA)}
        stair = [B.room_rect(r, fl) for r in (B.STAIR_1F if fl == "1F" else list(B.STAIR_2F) + [(602, 658.3, 759, 857), (836.4, 892, 759, 857)])]
        sp = unary_union([sbox(q[0], q[2], q[1], q[3]) for n, q in rects[fl] if n not in skip])
        sp = sp.difference(unary_union([sbox(b[0], b[2], b[1], b[3]) for b in B.BREASTS if b[4] < zf + 0.1 and b[5] > zf + 0.1] + [corner])).buffer(0)
        ring = sp.buffer(0.005, join_style=2).difference(sp.buffer(-J["sk_t"], join_style=2))
        ring = ring.difference(unary_union(holes[fl] + [sbox(q[0] - 0.02, q[2] - 0.02, q[1] + 0.02, q[3] + 0.02) for q in stair]))
        for g_ in (ring.geoms if hasattr(ring, "geoms") else [ring]):
            if g_.area > 0.002:
                sk.append(ext2d(g_, round(zf - 0.010, 3), round(zf + J["sk_h"], 3)))
    L.append(f'INT_skirting = {union(sk)} | flat() | {M["doorframe"]} | group("{G}")')
    print("안쪽 마감: 창 원형", len(protos), "창", sum(len(v) for v in protos.values()), "문 둘레틀 부재", len([c for c in cas if c]), "걸레받이", len(sk), "못 찾음", miss)
    print("  창턱 윗면", {k: round(W.SASH[k]["sill"][1] + J["stool"][0], 3) for k in ("BF1", "R1", "BF2", "R2")}, "벽 두께", sorted({k[1] for k in protos}))
    return L


# v3.18 (재점검 2026-12-22) 宿直室 북쪽 복도벽의 문 호 없는 개구: 47421 1층 평면 x 812–824 · y 785 px(양 끝 설주선, 회색 칠) → X 4.45–5.27.
#   입면 · 단면이 없어 높이(창대 마루 위 .90, 머리 = 문 머리)와 살 나눔은 __EST. (x0, x1, y0, y1, z0, z1)
DUTY_WIN = (4.45, 5.27, 4.88, 5.30, 1.83, 3.05)


def duty_window():
    x0, x1, _, _, z0, z1 = DUTY_WIN
    ya, yb, xm, zm = 5.025, 5.145, (x0 + x1) / 2, (z0 + z1) / 2
    wood = [bx(x0 - 0.004, x0 + 0.05, ya, yb, z0 - 0.004, z1 + 0.004), bx(x1 - 0.05, x1 + 0.004, ya, yb, z0 - 0.004, z1 + 0.004),
            bx(x0, x1, ya, yb, z1 - 0.05, z1 + 0.004), bx(x0, x1, ya, yb, z0 - 0.004, z0 + 0.05),
            bx(xm - 0.03, xm + 0.03, 5.065, 5.105, z0, z1), bx(x0, x1, 5.07, 5.10, zm - 0.012, zm + 0.012)]
    return union(wood), bx(x0 + 0.04, x1 - 0.04, 5.082, 5.088, z0 + 0.04, z1 - 0.04)


def counter_cuts():
    """창구 개구(벽 덩어리에서). 受付口·宿直室 창은 선반 속(1.34)부터 통로·방 쪽으로 1 cm 넘게,
    支拂口는 칸막이 .93–2.854 전체(양끝 벽 면에서 2 mm 안쪽까지 — 남은 얇은 벽은 나무 칸막이 속에 묻힘)."""
    xp, xr, yu = uk_faces()
    out = [B.box(*DUTY_WIN[:4], DUTY_WIN[4], DUTY_WIN[5])]          # v3.18 宿直室 복도 쪽 창
    for s in (-1, 1):
        a, b = sorted((s * (xp - 0.01), s * (xr + 0.01)))
        out.append(bx(a, b, yu - UK["w"] / 2, yu + UK["w"] / 2, UK["z0"] - 0.02, UK["z1"]))
    x0, x1, ya, yb = shc_faces()
    out.append(bx(x0 - 0.01, x1 + 0.01, yb + 0.002, ya - 0.002, SHC["z0"], SHC["z1"]))
    return out


def uk_window():
    """受付口 창 한 벌(47426 正面·斷面·平面). 원점 = 통로 벽면·창 가운데, 통로 = −y, z 절대. 반환 (나무, 유리, 벽돌 부챗살)."""
    import gyeonggi_wing as W
    hw, t = UK["w"] / 2, passage_wall_t()
    y0, y1 = UK_FR
    wood = [W.ext_x(Polygon([(-0.15, 1.30), (-0.15, 1.342), (-0.135, 1.36), (t + 0.07, 1.36), (t + 0.07, 1.30)]), -0.525, 0.525)]   # 선반
    for u in (-0.36, 0.0, 0.36):                                                   # 까치발(통로 쪽)
        wood.append(W.ext_x(Polygon([(0.01, 1.235), (-0.05, 1.235), (-0.12, 1.305), (0.01, 1.305)]), u - 0.039, u + 0.039))
    fo = sbox(-hw - 0.004, 1.355, hw + 0.004, UK["z1"] + 0.004)
    wood.append(vslab(fo.difference(sbox(-hw + 0.03, 1.385, hw - 0.03, 2.89)), y0, y1))          # 틀(보이는 폭 .03)
    wood.append(vslab(sbox(-hw + 0.028, 1.38, hw - 0.028, 1.645), y0 + 0.02, y1 - 0.02))        # 아래 막힌 판 + 윗대
    for za, zb in ((2.10, 2.15), (2.615, 2.627)):                                                 # 만남대 · 격자 밑대
        wood.append(bx(-hw + 0.028, hw - 0.028, y0 + 0.012, y1 - 0.012, za, zb))
    xs = (-0.117, 0.117)
    for x in xs:                                                                                  # 세로살 2
        wood.append(bx(x - 0.0125, x + 0.0125, y0 + 0.015, y1 - 0.015, 1.64, 2.895))
    bars = []
    for a, b in ((-hw + 0.03, xs[0]), (xs[0], xs[1]), (xs[1], hw - 0.03)):                     # X 격자 3칸
        for p, q in (((a, 2.627), (b, 2.89)), ((a, 2.89), (b, 2.627))):
            bars.append(LineString([p, q]).buffer(0.006, cap_style=2))
    lat = unary_union(bars).intersection(sbox(-hw + 0.028, 2.625, hw - 0.028, 2.892))
    wood.append(vslab(lat, 0.288, 0.302))
    glass = vslab(sbox(-hw + 0.027, 1.639, hw - 0.027, 2.893), 0.292, 0.298)
    fan = jack_head(dict(w=UK["w"], z1=UK["z1"] - 0.003, head="flat"), UK["fan"], UK["fan_hw"] - hw, UK["n"], y0=-W.PROUD, y1=0.04, g=BJW / 2)
    fcore = jack_head(dict(w=UK["w"], z1=UK["z1"] - 0.003, head="flat"), UK["fan"], UK["fan_hw"] - hw, UK["n"], y0=-W.PROUD, y1=0.04, g=BJW / 2,
                      core=mcore(-W.PROUD))
    return union(wood), glass, fan, fcore


def shc_screen():
    """支拂口 나무 칸막이(47426). 실제 좌표. 반환 (나무, 유리)."""
    x0, x1, ya, yb = shc_faces()
    xm, L_ = (x0 + x1) / 2, ya - yb
    Yd = lambda d: ya - d
    e0, e1 = yb - 0.006, ya + 0.006
    sx0, sx1 = B.X(1129.2), B.X(1137.3)
    wood = [bx(x0 - 0.012, x1 + 0.012, e0, e1, 0.91, 1.14),                                     # 밑
            bx(x0 - 0.005, x1 + 0.005, e0, e1, 1.135, 1.815),                                   # 몸(널)
            bx(sx0, sx1, e0, e1, 1.81, 1.856),                                                  # 상판
            bx(x0 - 0.003, x1 + 0.003, e0, e1, 2.81, 2.86),                                     # 틀 머리
            bx(x0 - 0.04, x0 + 0.02, e0, e1, 2.854, 3.116), bx(x1 - 0.02, x1 + 0.04, e0, e1, 2.854, 3.116)]   # 돌림띠(양면)
    for d0, d1 in SHC_POSTS:                                                                     # 기둥 3(양끝은 벽 속 6 mm)
        lo = Yd(d1 + 0.006) if d1 >= L_ - 1e-6 else Yd(d1)
        hi = Yd(d0 - 0.006) if d0 <= 1e-6 else Yd(d0)
        wood.append(bx(x0 - 0.003, x1 + 0.003, lo, hi, 1.85, 2.815))
    # 살대: 밑대 1.85–1.88 · 가운데대 2.32–2.36(창구 칸은 2.29 부터) · 세로대(유리 칸 사이), 윗대는 틀 머리 속.
    #   (구멍 많은 한 판을 밀면 Sculta 삼각분할이 깨져 상자를 합친다)
    xa, xb = xm - 0.04, xm + 0.04
    wood += [bx(xa, xb, Yd(L_ + 0.006), Yd(-0.006), 1.85, 1.88), bx(xa, xb, Yd(L_ + 0.006), Yd(-0.006), 2.32, 2.36)]
    edges = [-0.006] + [v for ab in SHC_LIGHTS for v in ab] + [L_ + 0.006]
    for d0, d1 in zip(edges[0::2], edges[1::2]):
        wood.append(bx(xa, xb, Yd(d1), Yd(d0), 1.875, 2.815))
    for a, b in SHC_LIGHTS:
        if b - a < 0.36:                                                                         # 창구(열린 칸) 위 가로대
            wood.append(bx(xa, xb, Yd(b + 0.005), Yd(a - 0.005), 2.29, 2.325))
    for dc in (0.075, 1.655, 3.25):                                                              # 상판 까치발(양쪽, 기둥 자리 — 수 __EST)
        yc = Yd(dc)
        for poly in (Polygon([(x0 + 0.005, 1.55), (x0 + 0.005, 1.812), (sx0 + 0.02, 1.812), (sx0 + 0.02, 1.78), (x0 - 0.035, 1.55)]),
                     Polygon([(x1 - 0.005, 1.55), (x1 - 0.005, 1.812), (sx1 - 0.02, 1.812), (sx1 - 0.02, 1.78), (x1 + 0.035, 1.55)])):
            wood.append(vslab(poly, yc - 0.025, yc + 0.025))
    glass = []
    for a, b in SHC_LIGHTS:
        glass.append(bx(xm - 0.003, xm + 0.003, Yd(b + 0.006), Yd(a - 0.006), 2.354, 2.816))
        if b - a >= 0.36:
            glass.append(bx(xm - 0.003, xm + 0.003, Yd(b + 0.006), Yd(a - 0.006), 1.874, 2.326))
    return union(wood), union(glass)


# ---------------- 몸체 정면 한 칸 (v3.10: 47430 表側 1:20 다시 판독 — 세로 띠 열 평균 어둠, 가로 75.9 · 세로 72.1 px/m, 칸 가운데 x 230.5) ----------------
# 돌띠 줄눈(47434 1:100 엇갈림 · 1910년대 정면 사진으로 확인). 1층 창 옆 켜 0.233(10켜, 판독 ±0.011), 2층 창 옆 0.220(판독 ±0.007).
BAY_J1 = [round(1.75 + 0.233 * k, 3) for k in range(1, 11)]       # 1.983 … 4.08 (액자까지 가로지름, 4.08 은 액자 위 온폭)
BAY_J2 = [round(6.325 + 0.2201 * k, 3) for k in range(0, 9)]      # 6.325 … 8.086
#   두 창 사이 켜: (아래, 위, 세로 이음 x). 띠 A · B 자리(4.483–4.68 · 5.187–5.374)는 내밀지 않은 통돌(앞벽 斷面), 5.325/5.374 는 겹선.
BAY_JM = [(4.08, 4.305, (-0.335, 0.335)), (4.305, 4.483, ()), (4.483, 4.68, ()), (4.68, 4.937, (-0.335, 0.335)),
          (4.937, 5.187, (0.0,)), (5.187, 5.325, ()), (5.325, 5.374, ()), (5.374, 5.565, (-0.335, 0.335)), (5.565, 5.746, (0.0,))]
# 2층 머리: 벽돌 부채 두께 · 돌 덮개 두께 · 벽돌 장 수 · 덮개 이음(연직에서 rad) · 귀 끝 · 머리 띠 밑/위/쇠시리
BAY_HEAD = dict(fan_t=0.24, hood=0.155, n=19, joints=(0.1536, 0.4398), ear=0.739, zb=8.30, zt=8.43, cap=8.39)


def _ring(cz, r0, r1, a0, a1, n=32):
    """고리 부채꼴 (x, z): 중심 (0, cz), 각도는 연직에서 잰 라디안(a0 < a1)."""
    pa = [(r1 * math.sin(a0 + (a1 - a0) * i / n), cz + r1 * math.cos(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
    pb = [(r0 * math.sin(a1 - (a1 - a0) * i / n), cz + r0 * math.cos(a1 - (a1 - a0) * i / n)) for i in range(n + 1)]
    return Polygon(pa + pb)


def _ray(cz, th, r0, r1, hw):
    """중심 (0, cz) 에서 각 th 방향 r0..r1 의 폭 2·hw 띠(부채·덮개 이음 홈)."""
    d, p = (math.sin(th), math.cos(th)), (math.cos(th), -math.sin(th))
    return Polygon([(r * d[0] + e * hw * p[0], cz + r * d[1] + e * hw * p[1]) for r, e in ((r0, -1), (r1, -1), (r1, 1), (r0, 1))])


def bay_front_proto():
    """원점 = 창 가운데, 앞벽 바깥면(y 0, 바깥 = −y). 반환 (돌, 벽돌 부채).
    v3.10(47430 表側 1:20 다시 판독 · 앞벽 斷面 · 47434 1:100 · 1910년대 정면 사진):
    - 돌띠 ±0.665(1.69 → 머리 띠 밑 8.30)는 돌쌓기다(벽돌 면에서 0.015). 1층 창 옆 켜 0.233, 2층 창 옆 0.220, 두 창 사이는 엇갈림 켜(BAY_JM).
      이음 홈 8 mm · 6 mm(사용자 결정 2026-12-15). 띠 A · B 는 몸체 정면에서 이 돌띠 안의 이음뿐이고 벽돌 기둥에는 없다(v3.6).
    - 1층: 안 액자 ±0.575(위 4.03, 0.025), 쐐기돌 3.93 → 4.545(아래 ±0.10 · 위 ±0.253, 가운데 도드라진 띠 ±0.05 → ±0.117, 깊이 __EST).
    - 2층 머리(예전 돌 홍예 13쪽은 잘못 — 1:20 확대에서 가는 부챗살 19장 = 벽돌, 사용자 결정 「창틀 위 아치형 벽돌은 형상」):
      벽돌 부채 19장(안 R 0.891, 받침 8.08 · 크라운 8.205, 두께 0.24 → 8.445), 위에 돌 덮개(바깥 크라운 8.60, 0.07 내밀기 = 斷面,
      이음 ±8.8° · ±25.2°)가 양끝에서 귀(±0.739, 8.30–8.43)로 내려와 정면을 가로지르는 머리 띠(head_band)와 만난다.
    - 2층 창대 ±0.527(5.94–6.09, 0.02 내밀기) + 개구 속 창대 돌(창틀 밑, 윗면 물매), 밑 판(APRON2)은 벽 홈 바닥(v3.6).
    - 돌 가장자리는 벽 개구보다 3 mm 안쪽(벽 개구 면과 같은 평면 방지, v3.10 QA)."""
    import gyeonggi_wing as W
    t1, t2 = B.WTYPE["BF1"], B.WTYPE["BF2"]
    hw, z0, z1 = t1["w"] / 2, t1["z0"], t1["z1"]
    hw2, z0b, z1b, rb = t2["w"] / 2, t2["z0"], t2["z1"], t2["rise"]
    SW, FS, FA = 0.665, -0.015, -0.025                  # 돌띠 반폭 · 돌띠 앞면 · 액자 앞면
    H = BAY_HEAD
    R0 = (hw2 * hw2 + rb * rb) / (2 * rb)
    zc = z1b + rb - R0
    R1, R2 = R0 + H["fan_t"], R0 + H["fan_t"] + H["hood"]
    phi = math.asin(hw2 / R0)
    # v3.13 2층 머리(사용자 지적 2026-12-20 「본체 2층 창문 아치랑 석재가 겹쳐 있다」). 47430 表側 1:20 실측:
    #   부채 바깥선(= 돌 덮개 안선)은 안 원호와 동심이 아니다 — 중심 z 7.428 · 반지름 1.039(꼭대기 8.467, 귀 밑 8.30 과 x ±0.565 에서 만남,
    #   x 0.35 · 0.45 · 0.52 에서 맞음). 옛 모형은 안 원호와 동심(R1, 꼭대기 8.441)이라 부채 끝(0.578, 8.286)이 덮개 원호 끝(0.551)보다
    #   2.7 cm 밖으로 나와 돌 귀 · 돌띠 모서리 밑으로 파고들어 보였다.
    #   부채 양끝 선 = 시작점(±0.455, 8.08) → 덮개 원호와 귀 밑이 만나는 점(±0.565, 8.30): 끝 선 · 덮개 원호 · 귀 밑 세 선이 한 점에서 만난다.
    #   이음 18 줄 = 꼭짓점 (0, 7.305) 에서 3.07° 간격 방사(19 장; 47430 이음선 맞춤 rms 4.9 mm — 20 장 맞춤도 4.9 mm 라 장 수는 그대로).
    ZE, RE, ZA, STEP = 7.428, 1.039, 7.305, math.radians(3.07)
    xe = math.sqrt(RE * RE - (H["zb"] - ZE) ** 2)
    ex = lambda z: hw2 + (xe - hw2) * (z - z1b) / (H["zb"] - z1b)        # 부채 끝 선 x(z)
    circ = lambda cz, r, k=192: Polygon([(r * math.cos(2 * math.pi * i / k), cz + r * math.sin(2 * math.pi * i / k)) for i in range(k)])
    notch = Polygon([(-ex(7.95), 7.95), (ex(7.95), 7.95), (ex(8.33), 8.33), (-ex(8.33), 8.33)])   # 돌띠에서 부채 자리(끝 선 그대로)
    # --- 돌띠 + 1층 안 액자 ---
    hole1 = sbox(-hw + 0.003, z0 - 0.10, hw - 0.003, z1 - 0.003)
    hole2 = outline(t2["w"], z0b - 0.05, z1b, "seg", rb, grow=-0.003, n=40)
    strip = (sbox(-SW, z0 - 0.03, SW, H["zb"] + 0.005).difference(hole1).difference(hole2)
             .difference(notch).difference(APRON2.buffer(-0.003, join_style=2)))
    o1 = sbox(-hw - 0.12, z0 - 0.06, hw + 0.12, 4.03).difference(hole1)
    body = union([vslab(strip, FS, 0.02), vslab(o1, FA, 0.02)])
    js = []

    def hj(z, xa, xb, yf):                                # 가로 이음: |x| ∈ [xa, xb] 두 쪽(xa ≤ 0 이면 온폭 한 줄)
        a, b = z - JW / 2, z + JW / 2
        if xa <= 0:
            js.append(bx(-xb, xb, yf - 0.03, yf + JD, a, b))
        else:
            js.extend([bx(xa, xb, yf - 0.03, yf + JD, a, b), bx(-xb, -xa, yf - 0.03, yf + JD, a, b)])
    for z in BAY_J1:
        if z < 4.03:
            hj(z, hw - 0.025, 0.59, FA)                    # 액자 부분(앞면 −0.025)
            hj(z, 0.58, SW + 0.02, FS)                     # 돌띠 부분
        else:
            hj(z, 0.0, SW + 0.02, FS)
    bands = [(pr[0][0], pr[-1][0]) for pr in (W.BELTA, W.BELTB)]
    for za, zb, xs in BAY_JM:
        if za > 4.1 and not any(a - 0.001 <= za <= b + 0.001 for a, b in bands):    # 띠 A · B 안 가로선(4.483 · 4.68 · 5.187 · 5.325 · 5.374)은 띠 윤곽선
            hj(za, 0.0, SW + 0.02, FS)
        for x in xs:
            js.append(bx(x - JW / 2, x + JW / 2, FS - 0.03, FS + JD + 0.0015, za - 0.002, zb + 0.002))   # 가로 홈과 바닥이 같은 평면이면 불 연산이 겹친 면을 남김(v3.10 QA)
    hj(5.746, 0.0, SW + 0.02, FS)
    hj(5.94, 0.44, SW + 0.02, FS)                          # 창대 아래 · 위 선이 돌띠까지 이음으로 이어짐
    hj(z0b, 0.52, SW + 0.02, FS)
    for z in BAY_J2:
        hj(z, hw2 - 0.025, SW + 0.02, FS)
    stone = [f"({body} | cut({union(js)}))"]
    # --- 띠 A · B(v3.12, 사용자 지적 2026-12-19 「7개 창 사이 석재 부분에도 석재 띠가 두 줄 튀어나와 있고 벽돌 부분엔 없다」):
    #     날개 · 탑 오목 벽과 같은 단면(BELTA 4.452–4.69 · BELTB 5.147–5.374)을 돌띠 폭(±0.665 − 2 mm)에만. 돌띠 앞면(0.015)에 꼭 놓인
    #     윤곽 점(BELTB 5.16)은 1 mm 밖으로(경계 꼬임 방지). 띠 자리는 통돌(BAY_JM 세로 이음 없음).
    for pr in (W.BELTA, W.BELTB):
        pts = [(z, pp + 0.001 if abs(pp + FS) < 0.0008 else pp) for z, pp in pr]
        stone.append(W.ext_x(Polygon([(-pp, z) for z, pp in pts]), -SW + 0.002, SW - 0.002))
    # --- 1층 쐐기돌(가운데 도드라진 띠) ---
    stone += [keystone(0.0, z1 - 0.003, 4.545, wb=0.20, wt=0.506, y0=-0.03, y1=0.02),
              keystone(0.0, z1 - 0.003, 4.545, wb=0.10, wt=0.234, y0=-0.04, y1=-0.02)]
    # --- 2층 창대 · 개구 속 창대 돌 · 밑 판 ---
    stone += [bx(-0.527, 0.527, -0.02, 0.02, 5.94, z0b + 0.003),
              W.ext_x(Polygon([(-0.01, 5.94), (-0.01, z0b + 0.003), (0.02, z0b + 0.003), (0.235, z0b + 0.03), (0.235, 5.94)]),
                      -hw2 + 0.003, hw2 - 0.003),
              vslab(APRON2.buffer(-0.003, join_style=2), 0.035, 0.06)]
    # --- 2층 덮개 + 귀(머리 띠보다 위아래 3 mm 크게: 띠가 5 mm 물려도 같은 평면이 없음) ---
    zb_, zt_ = H["zb"] - 0.003, H["zt"] + 0.003
    # 부채 자리 원판(= 덮개 안선, 47430 중심 ZE · 반지름 RE − 3 mm): 부채는 덮개 밑으로 3 mm 묻힌다. 192각(실오라기 방지, v3.10 QA)
    disk = circ(ZE, RE - 0.003)
    hood2d = (unary_union([_ring(zc, R1 - 0.004, R2, -1.0, 1.0, 64), sbox(-H["ear"], zb_, H["ear"], zt_)])
              .intersection(sbox(-H["ear"], zb_, H["ear"], zc + R2 + 0.01)).difference(disk))
    hood_js = unary_union([_ray(zc, e * th, R1 - 0.03, R2 + 0.03, JW / 2) for th in H["joints"] for e in (-1, 1)])
    stone.append(f"({vslab(hood2d, -0.07, 0.02)} | cut({vslab(hood_js, -0.10, -0.07 + JD)}))")
    # --- 벽돌 부채 19장: 밑면은 벽 개구 64각보다 3 mm 아래, 양끝은 돌띠 끝 선에서 줄눈 BJW 만큼 안, 이음 BJW(v3.13) ---
    rin = R0 - 0.003 - R0 * (1 - math.cos(math.pi / 64))
    n = H["n"]
    sh = BJW / math.cos(math.atan2(xe - hw2, H["zb"] - z1b))                 # 끝 선을 수직 거리 BJW 만큼 안으로
    wedge = Polygon([(-ex(7.6) + sh, 7.6), (ex(7.6) - sh, 7.6), (ex(8.7) - sh, 8.7), (-ex(8.7) + sh, 8.7)])
    env = circ(ZE, RE).difference(circ(zc, rin)).intersection(wedge)
    fan_js = unary_union([_ray(ZA, e * (k + 0.5) * STEP, 0.6, 1.3, BJW / 2) for k in range((n - 1) // 2) for e in (-1, 1)])
    pcs = env.difference(fan_js)                                               # v3.12b: 19 장 낱장(장마다 색 · 그라데이션), 틈 뒤 모르타르 속
    assert pcs.geom_type == "MultiPolygon" and len(pcs.geoms) == n, (pcs.geom_type, len(getattr(pcs, "geoms", [])))
    fan = union([vslab(g, -0.018, 0.04) for g in pcs.geoms])
    # 모르타르 속: 이음 홈 뒤(벽돌 면 3 mm 뒤) + 양끝 줄눈(돌띠 끝 선에서 1.5 mm 띄움) — 덮개 안선보다 1.5 mm 아래, 벽돌 밑면보다 3 mm 위
    core2d = (notch.buffer(-0.0015, join_style=2).intersection(circ(ZE, RE - 0.0045))
              .difference(circ(zc, rin + MORTAR_IN)))
    core = mortar_slab(core2d, *mcore(-0.018))
    return union(stone), fan, core


def head_band(wins):
    """몸체 정면 창 머리 띠(v3.10, 47430 表側 1:20 — 벽돌 기둥 자리에도 8.30–8.43 사이 켜 선이 없음 · 1910년대 정면 사진의 이어진 흰 띠):
    8.30–8.39 앞 0.022, 윗 쇠시리 8.39–8.43 앞 0.03(斷面 0.02–0.035). 양옆 방 옆면(|X| 6.29)과 날개 안뜰면(24.32)에 2 cm 묻히고,
    창마다 귀(±0.739, bay_front_proto) 속으로 5 mm 물린다. 까치발 밑동이 이 위에 앉는다."""
    import gyeonggi_wing as W
    H = BAY_HEAD
    yw = -B.H1
    prof = Polygon([(yw + 0.02, H["zb"]), (yw - 0.022, H["zb"]), (yw - 0.022, H["cap"]), (yw - 0.03, H["cap"]), (yw - 0.03, H["zt"]), (yw + 0.02, H["zt"])])
    a0, a1 = abs(B.FOOT[4][0]) - 0.02, abs(B.FOOT[0][1]) + 0.02
    out = []
    for s in (-1, 1):
        cs = sorted(abs(w[1]) for w in wins if w[2] == "BF2" and w[1] * s > 0)
        edges = [a0] + [e for c in cs for e in (c - H["ear"] + 0.005, c + H["ear"] - 0.005)] + [a1]
        for p, q in zip(edges[0::2], edges[1::2]):
            out.append(W.ext_x(prof, p, q) if s > 0 else W.ext_x(prof, -q, -p))
    return union(out)


def bracket_pair_proto():
    """프리즈 까치발(콘솔) 한 쌍(47430 表側 입면: 폭 0.16 두 개, 가운데 ±0.135, 밑동 8.40–8.45).
    옆 모양은 앞벽 斷面의 윤곽선: 8.45 에서 0.06 내밀고 오목하게 휘어 9.05 에서 0.29(이빨 돌림띠 밑면)에 닿는다.
    앞면 세로 홈 2줄은 아래 곧은 부분(8.47–8.62)에만 판다."""
    # v3.6e: 47430 앞벽 斷面(벽면 x 496.1)에서 다시 잼 — 예전 0.29 는 창 안쪽 면 기준이라 두 배 가까이 컸다.
    #   8.60 0.022 → 8.70 0.045 → 8.83 0.08 → 8.93 0.12 → 9.03 0.155. 입면(表側): 홈 2줄이 8.48–8.99 내내, 머리 9.00–9.18.
    #   v3.10: 밑동은 머리 띠(8.30–8.43) 위 8.43–8.47(47430 表側 1:20 확대) → 몸은 8.47 부터, 홈은 8.50 부터.
    prof = [(0.012, 8.47), (-0.03, 8.47), (-0.03, 8.60), (-0.05, 8.71), (-0.08, 8.83), (-0.12, 8.93), (-0.15, 9.00), (-0.15, 9.185), (0.012, 9.185)]   # 뒷면 +0.012(v3.6g)
    poly = Polygon([(-z, y) for y, z in prof])
    skin = poly.difference(poly.buffer(-0.015, join_style=2)).intersection(sbox(-8.99, -1.0, -8.50, -0.005))
    if skin.geom_type != "Polygon":
        skin = max(skin.geoms, key=lambda g: g.area)
    out = []
    for xc in (-0.135, 0.135):
        body = f"({ext2d(poly, xc - 0.08, xc + 0.08)} | rot(0, 90, 0))"
        flutes = union([f"({ext2d(skin, xc + d - 0.012, xc + d + 0.012)} | rot(0, 90, 0))" for d in (-0.035, 0.035)])
        out += [f"({body} | cut({flutes}))", bx(xc - 0.10, xc + 0.10, -0.06, 0.02, 8.425, 8.47)]          # 밑면은 띠 속 5 mm
    return union(out)


def dentil_row_proto(half=0.962, wd=0.07, per=0.128):
    """이빨 돌림띠의 이빨(47430 表側 9.01–9.15, 폭 0.07·간격 0.128, 앞 斷面 내밀기 0.10–0.11): 창 가운데 기준 ±half(까치발 쌍 사이)."""
    n = int(2 * half / per)
    xs = [-(n - 1) * per / 2 + per * i for i in range(n)]
    return union([bx(x - wd / 2, x + wd / 2, -0.104, 0.01, 9.01, 9.155) for x in xs])   # 뒷면은 바탕 속(v3.6g)


def fa1_parts(t):
    """양옆 방 1층 아치창 FA1(47425, v3.10): 날개 1층 아치(47431)와 같은 꼴 — 벽돌 고리(시작선 밑 켜 + 한쪽 13장) + 돌 이맛돌 셋.
    47425 반지름 판독(창 가운데 −4.4755, 홍예 중심 3.499): 안 .437(개구 .43) · 바깥 .662–.666(±22–50°, 동심),
    이음선 ±6.4°·±13.6°(이맛돌 옆) · 한쪽 13장, 시작선 밑 켜 3.41–3.474, 이맛돌 z 4.31 반폭 .092 · 옆 이맛돌 바깥 .196(날개 식 .092 · .196).
    옛 원형(두꺼운 돌 쐐기 13 + 받침돌 + 내민 창대)은 오독. 반환 (벽돌 고리, 돌 이맛돌)."""
    import gyeonggi_wing as W
    ring, keys, core = W.front_1f_arch(0.0, ri=t["w"] / 2, ro=0.664, z0=t["z1"], zo=t["z1"], zb=3.41, zs=3.474)
    return union(ring), union(keys), core              # 창대는 창대 띠의 창대 돌(W.sill_stone("FA1"), DET_sill_FA1) — 47425 창 밑이 띠와 같은 선


def jack_head(t, ztop, spl, n, y0=-0.02, y1=0.02, g=0.008, core=None):
    """윗면 수평·양끝이 벌어진 돌 홍예(평홍예 / 평아치). 아랫변 = 창 머리(flat: z1 수평, seg: 원호),
    이음은 양끝 벌어짐 선이 만나는 점(z1 − hw·(ztop − z1)/spl)으로 모인다. 윗변 반폭 = hw + spl."""
    w, z1 = t["w"], t["z1"]
    hw = w / 2
    apex = z1 - hw * (ztop - z1) / spl
    if t["head"] == "flat":
        lo = [(-hw + w * i / n, z1) for i in range(n + 1)]
    else:
        R0 = (hw * hw + t["rise"] ** 2) / (2 * t["rise"])
        zc = z1 + t["rise"] - R0
        phi = math.asin(hw / R0)
        lo = [(R0 * math.cos(math.pi / 2 + phi - 2 * phi * i / n), zc + R0 * math.sin(math.pi / 2 + phi - 2 * phi * i / n)) for i in range(n + 1)]
    out, polys = [], []
    for i in range(n):
        (xa, za), (xb, zb) = lo[i], lo[i + 1]
        ua = xa * (ztop - apex) / (za - apex)
        ub = xb * (ztop - apex) / (zb - apex)
        polys.append(Polygon([(xa + g, za), (xb - g, zb), (ub - g, ztop), (ua + g, ztop)]))
        out.append(vslab(polys[-1], y0, y1))
    if core:                                                                   # v3.12 줄눈 모르타르 속
        return mortar_slab(mortar_env(polys, 1.2 * g + 0.001), *core)
    return union(out)


def fl2_trim(t):
    """양옆 방 2층 창(47425): 두 단 창대(6.05–6.15 · 5.90–6.05). 둘레 돌 없음. 머리 벽돌 평아치 15장은 FANS(v3.10).
    윗단 윗면은 개구 바닥보다 3 mm 낮게(벽 속 2 cm 와 개구 바닥이 같은 평면 방지)."""
    hw = t["w"] / 2
    return union([bx(-hw - 0.02, hw + 0.02, -0.08, 0.02, t["z0"] - 0.10, t["z0"] - 0.003),
                  bx(-hw + 0.03, hw - 0.03, -0.04, 0.02, t["z0"] - 0.25, t["z0"] - 0.10)])


def seg_window_trim(t, voss=0.26, n=9):
    return union([surround(t, b=0.09), sill(t, ext=0.10, proj=0.10), voussoirs(t, voss, n, y0=-0.07, y1=0.02, key=0.08)])


def center2f(c2):
    """탑 아래 2층(C2) 세 창 둘레 돌 — v3.14 (2026-12-20, 사용자 지적 「중앙현관 2층 창문 주변 석재를 도면과 100 % 일치, 머릿돌이 간략화」).
    47425 玄關正面詳細 1:20 다시 판독(정면 111.95 px/m · Z = (1819 − py)/110.55 = 실제 높이, 斷面 같은 축척). 벽면 = 斷面 창 위 나무 인방 앞면 ·
    벽돌 반자 시작 x 1404.2(= SASH 창틀 0.22 뒤와 맞음), 깊이 y = (x − 1404.2)/111.95(앞 = −). 결과는 실제 좌표, 벽면 = y 0(놓을 때 −H1).
      · 붙임기둥: 안쪽 둘 가운데 ±0.848 · 폭 0.449 · 홈 5줄(간격 .0755), 바깥 둘 ±2.4745 · 폭 0.386 · 홈 4줄(.0767) — 바깥 둘은 양옆 방
        옆벽(|X| 2.649) 속에 2.2 cm 묻혀 정면에 0.362 만 보인다(정면 547.5–588). 몸 앞면 −0.110(斷面 1391.5–1392, 5.7–8.5 같음).
        세로 홈: 너비 .03, 끝 반원, 밑 6.635 · 위 8.570(+주두 올림). 아래 5.568–6.578 은 민 돌, 이음 6.578 · 7.590(정면 가로선).
      · 주두(머릿돌): 정면 · 斷面 두 방향에서 같은 단면(몸 면에서 내민 양 Δ):
        밑 띠 .014(8.605–8.625) · 구슬 .037(–8.655) · 목 .003(–8.738) · 목 띠 .022(–8.766) · 볼록 쇠시리 .024→.066(–8.840) · 띠 .072(–8.847)
        · 판(abacus) .090(–8.912) · 윗 띠 .109(아래 모서리 둥긂, –8.940). 판 가운데에서 볼록 쇠시리 앞으로 내려오는 이맛돌 꼴 덩이(폭 .101,
        판 면과 같은 면, 8.766–8.847) = 정면의 T 자 선. 47425 는 이 높이에서 아키트레이브(8.988, 47430·47431)보다 4.8 cm 낮게 읽혀
        주두 전체(와 홈 위끝)를 +0.048 올려 아키트레이브 밑에 닿게 했다(크기 · 꼴은 도면 그대로).
      · 받침: 굽(5.523–5.570, 몸보다 사방 .0155 넓고 앞 −0.1255) · 대좌(5.34–5.523, 안쪽 반폭 .2735 · 바깥 .2285, 앞 −0.150) · 그 사이를
        잇는 밑돌 켜(앞 −0.090, 띠 B 위). 대좌 · 굽 옆선 = 정면 이음선(718/779 · 721/774.5 …).
      · 난간(창마다, 붙임기둥 면 사이): 밑 띠(5.523–5.566, 앞 −0.074), 끝 기둥(창 가운데 ±0.454 바깥, 앞 −0.074), 동자 4 + 양끝 반쪽
        (±0.0855 · ±0.2585 · ±0.454), 동자는 벽에 반쯤 묻힌 돌린 동자(축 y +0.012, 배 반지름 .062 → 앞 −0.050 ≈ 斷面 1398.5),
        머릿돌 켜(손스침 5.964–6.050 앞 −0.1055 = 붙임기둥보다 4.5 mm 뒤, 밑 띠 5.944–5.964 앞 −0.095), 윗면은 창틀(뒤 0.22)까지
        물매(6.050 → 6.097) — 斷面대로 반자 속까지 들어가 창틀 밑을 받친다(벽 개구 바닥을 6.03 까지 낮춤).
    반환 (돌 붙임기둥 · 받침 · 프리즈 식, 난간 식, 벽 cut 목록)."""
    import gyeonggi_wing as W
    dzc = W.ARCHI_Z0 - 8.940                            # 주두 올림 +0.048
    YF = -0.110
    PILS = [(-2.4745, 0.193, 4, 0.0767, 0.2285), (-0.848, 0.2245, 5, 0.0755, 0.2735),
            (0.848, 0.2245, 5, 0.0755, 0.2735), (2.4745, 0.193, 4, 0.0767, 0.2285)]
    XCL = 2.659                                         # 양옆 방 옆벽(2.649) 속 1 cm 에서 자름
    ZP0, ZP1, ZBT, ZS0 = 5.34, 5.523, 5.566, 5.570
    ZS1 = 8.605 + dzc
    FL0, FL1, FR = 6.635, 8.570 + dzc, 0.015
    cap_pr = W.prof((ZS1 - 0.002, 0.014), (8.625 + dzc, 0.014), (8.640 + dzc, 0.037, "ovolo"), (8.655 + dzc, 0.003, "ovolo"),
                    (8.738 + dzc, 0.003), (8.738 + dzc, 0.022), (8.766 + dzc, 0.022), (8.766 + dzc, 0.024), (8.840 + dzc, 0.066, "ovolo"),
                    (8.840 + dzc, 0.072), (8.847 + dzc, 0.072), (8.847 + dzc, 0.090), (8.912 + dzc, 0.090), (8.920 + dzc, 0.109, "ovolo"),
                    (W.ARCHI_Z0 + 0.005, 0.109))
    stone = []
    for xc, hw, nf, sp, ph in PILS:
        part = [bx(xc - ph, xc + ph, -0.150, 0.02, ZP0, ZP1),                                  # 대좌
                bx(xc - hw - 0.0155, xc + hw + 0.0155, YF - 0.0155, 0.02, ZP1, ZS0)]           # 굽
        shaft = bx(xc - hw, xc + hw, YF, 0.02, ZS0, ZS1 + 0.010)
        cuts = []
        for k in range(nf):
            fx = xc + (k - (nf - 1) / 2) * sp
            st = unary_union([sbox(fx - FR, FL0 + FR, fx + FR, FL1 - FR), Polygon(W.arcp(fx, FL0 + FR, FR, 180, 360, 8)),
                              Polygon(W.arcp(fx, FL1 - FR, FR, 0, 180, 8))])
            cuts.append(vslab(st, YF - 0.05, YF + 0.012))
        for zj in (6.578, 7.590):                                                               # 몸 이음(앞 · 옆)
            cuts.append(f"({bx(xc - hw - 0.05, xc + hw + 0.05, YF - 0.05, 0.03, zj - JW / 2, zj + JW / 2)} | "
                        f"cut({bx(xc - hw + JD, xc + hw - JD, YF + JD, 0.06, zj - JW / 2 - 0.01, zj + JW / 2 + 0.01)}))")
        part.append(f"({shaft} | cut({union(cuts)}))")
        part.append(W.pblock(xc - hw, xc + hw, YF, 0.02, cap_pr, sides="xXy"))                # 주두
        part.append(bx(xc - 0.0505, xc + 0.0505, YF - 0.090 + 0.002, 0.02, 8.768 + dzc, 8.852 + dzc))   # 이맛돌 꼴 덩이(판 면 2 mm 뒤)
        e = union(part)
        if abs(xc) > 2:                                                                          # 바깥 기둥: 옆벽 속에서 자름
            e = f"({e} | intersect({bx(-XCL, XCL, -0.5, 0.5, 5.0, 9.6)}))"
        stone.append(e)
    stone.append(bx(-XCL, XCL, -0.090, 0.02, ZP0, ZP1))                                         # 밑돌 켜(대좌 사이)
    # 창 위 프리즈(v3.13 판 그대로, 양끝 = 새 붙임기둥 몸 면)
    faces = sorted([xc - hw for xc, hw, *_ in PILS] + [xc + hw for xc, hw, *_ in PILS])
    zf0 = FANS["C2"][0] - 0.003
    zf1 = W.ARCHI_Z0 + 0.005
    zfm = (FANS["C2"][0] + W.ARCHI_Z0) / 2
    bal, wcut = [], []
    for x in c2:
        lft = max(f for f in faces if f < x - 0.3)                                              # 왼쪽 붙임기둥 오른 면
        rgt = min(f for f in faces if f > x + 0.3)
        fr_ = bx(lft - 0.01, rgt + 0.01, -0.02, 0.02, zf0, zf1)
        pan = union([bx(x - 0.445, x + 0.445, -0.03, -0.012, zfm - 0.1365, zfm + 0.1365),
                     bx(x - 0.414, x + 0.414, -0.03, -0.004, zfm - 0.1095, zfm + 0.1095)])
        stone.append(f"({fr_} | cut({pan}))")
        # 난간
        YB = 0.017                                                                               # 난간 뒷면(돌 0.02 와 같은 평면 피함)
        b = [bx(lft, rgt, -0.074, YB, ZP1 - 0.002, ZBT)]                                         # 밑 띠(굽 속, 밑돌 켜 속 2 mm)
        for s in (-1, 1):
            p0, p1 = sorted((x + s * 0.454, (lft - 0.01) if s < 0 else (rgt + 0.01)))
            b.append(bx(p0, p1, -0.074, YB, ZBT, 5.947))                                       # 끝 기둥(붙임기둥 속 1 cm)
        for dx in (-0.454, -0.2585, -0.0855, 0.0855, 0.2585, 0.454):
            bxc = x + dx
            body = _rev([(0.0, 5.606), (0.045, 5.606), (0.041, 5.617), (0.035, 5.626), (0.027, 5.635), (0.017, 5.645), (0.015, 5.654),
                         (0.019, 5.663), (0.024, 5.672), (0.033, 5.681), (0.042, 5.690), (0.052, 5.699), (0.059, 5.708), (0.062, 5.717),
                         (0.062, 5.726), (0.052, 5.735), (0.041, 5.744), (0.036, 5.753), (0.032, 5.762), (0.027, 5.771), (0.023, 5.780),
                         (0.019, 5.789), (0.018, 5.800), (0.018, 5.825), (0.020, 5.834), (0.028, 5.844), (0.031, 5.853), (0.028, 5.862),
                         (0.023, 5.871), (0.027, 5.880), (0.036, 5.889), (0.040, 5.897), (0.0, 5.897)], 24)
            dn = [bx(bxc - 0.045, bxc + 0.045, 0.012 - 0.045, YB, ZBT, 5.608),                 # 굽 · 머리 네모(벽에 반쯤)
                  f"({body} | move({f3(bxc)}, 0.012, 0))",
                  bx(bxc - 0.045, bxc + 0.045, 0.012 - 0.045, YB, 5.895, 5.947)]
            b.append(f"({union(dn)} | intersect({bx(bxc - 0.08, bxc + 0.08, -0.2, YB, 5.5, 6.0)}))")
        cop = Polygon([(-0.095, 5.944), (-0.095, 5.964), (-0.1055, 5.964), (-0.1055, 6.050), (0.14, 6.097), (0.221, 6.097), (0.221, 5.944)])
        b.append(W.ext_x(cop.intersection(sbox(-0.2, 5.9, YB, 6.2)), lft - 0.01, rgt + 0.01))  # 손스침(벽 앞)
        b.append(W.ext_x(cop.intersection(sbox(0.0, 5.9, 0.221, 6.2)), x - 0.46, x + 0.46))       # 창 반자 속 창대(창틀 앞 0.22 까지)
        bal.append(union(b))
        wcut.append(f"cut({bx(x - 0.45, x + 0.45, -0.01, 0.2235, 6.03, 6.151)})")                  # 반자 바닥을 창대 밑으로
    return union(stone), union(bal), wcut


def balustrade(width, z0=5.40, z1=5.90, n=5, proj=0.14):
    """2층 세 창 밑 난간(현관상세): 받침 + 돌린 동자 + 손스침."""
    out = [bx(-width / 2, width / 2, -proj, 0.02, z0, z0 + 0.08), bx(-width / 2 - 0.03, width / 2 + 0.03, -proj - 0.02, 0.02, z1 - 0.08, z1)]
    for i in range(n):
        x = -width / 2 + width * (i + 0.5) / n
        out.append(f"(revolve([(0.05, 0), (0.05, 0.04), (0.035, 0.07), (0.065, 0.18), (0.07, 0.24), (0.04, 0.32), "
                   f"(0.03, 0.36), (0.045, 0.38), (0.045, 0.42), (0, 0.42)], segs=12) | move({f3(x)}, {f3(-proj / 2)}, {f3(z0 + 0.08)}))")
    return union(out)


# ---------------- 탑 (현관정면상세 47425, 중앙상세 47438, 상복급소옥복 47432) ----------------
# v3.7 (2026-12-15) 재판독 — 한 부재를 두 방향 이상에서 맞춰 정함(MODEL_NOTES '탑 재판독').
#  · 평면 상자: 네 모서리에 같은 정사각 기둥(0.915)이 앞·뒤·옆 벽면보다 0.10 내민다.
#    47438 小屋伏(앞 0.09·옆 0.13)·中央上部斷面(감실 상자가 앞벽 선에서 뒤로 0.94)·47432 屋根伏(네 모서리 같은 네모)·
#    47425 정면(양옆 방 난간벽 끝이 기둥 아래 바깥쪽을 가림 → 기둥은 그 뒤)·47425 斷面(부채꼴 창 벽 = 2층 가운데 칸 벽면).
#  · 앞뒤 바깥(기둥 면끼리) 6.24 = 「205」(47438 小屋伏 662 px·中央上部斷面 666 px, 106.2 px/m).
#  · 기둥 |X| 2.20–3.115: 47425 정면 2.204/3.113 · 47438 배면 2.199/3.117(축 x 845.4 · 1023.9).
TWW = 3.015                      # 탑 옆벽 바깥면 |X| (기둥 바깥 3.115 − 0.10)
TWT = B.T2                       # 탑 벽 두께(1½B)
TYF, TYR = -B.H1, 5.81           # 앞벽(부채꼴 창 벽) · 뒷벽 바깥면
PX0, PX1 = 2.20, 3.115           # 모서리 기둥 |X|
PJ = 0.10                        # 기둥 내밀기(앞·뒤·옆 같음)
PFY, PRY = TYF - PJ, TYR + PJ    # 앞·뒤 기둥 바깥면(−0.33 / 5.91)
PD = PX1 - PX0                   # 기둥 한 변 0.915 (3척)
PC = (PX0 + PX1) / 2             # 기둥 = 감실 가운데 |X| 2.6575 (47425 단면 표시 A 점선 x 1143 → 2.659)
# 거친돌 이음 홈(실제 높이). 47425 좌·우 기둥, 47438 배면 기둥이 2 cm 안에서 같다 → 탑 둘레를 도는 같은 켜.
QJ = [(12.975, 13.01), (12.695, 12.73), (12.415, 12.45), (12.14, 12.175), (11.86, 11.895),
      (11.575, 11.61), (11.29, 11.325), (11.02, 11.055), (10.745, 10.78), (10.40, 10.43)]
TW = TWW                         # (예전 이름)
Z_TP = 14.15                     # 난간벽 갓 윗면(옛 좌표, 실제 14.35)
Z_FAN, R_FAN = 10.49, 1.28       # 부채꼴 창 홍예 시작, 창 반지름(옛 좌표)
# 탑 굴뚝: 옆벽에 걸친 0.92 네모. 가운데 |X| 2.88 = 47425 정면 왼 2.87·오른 2.93 · 47438 배면 2.93 · 小屋伏 2.87(X 2.41–3.33) 평균.
# 앞뒤 2.05–2.97 = 47438 小屋伏(앞 기둥 면에서 2.35–3.27) · 中央上部斷面(2.33–3.37, 띠 포함).
TCH_X0, TCH_X1 = 2.42, 3.34
TCH_Y0, TCH_Y1 = 2.05, 2.97


def tower_parts():
    """탑 몸(벽돌)·지붕·장식(돌)·부채꼴 창(창틀·유리). 높이는 옛 좌표(결과를 B.DZ_G 올림), 새 판독값은 c(실제 높이)."""
    import gyeonggi_wing as W
    c = lambda z: z - B.DZ_G
    ZC = B.Z_CORN - B.DZ_G
    yf, yb, t = TYF, TYR, TWT
    zb = ZC - 0.6
    body = [bx(-TWW, TWW, yf, yb, zb, c(13.29))]
    hollow = bx(-TWW + t, TWW - t, yf + t, yb - t, zb - 0.1, c(14.6))
    # 부채꼴 창 구멍은 홍예돌 안둘레(R_FAN)보다 12 mm 크게: 48각 현의 가운데(×cos 3.75°)도 홍예돌 밖에 오도록(QA 같은 면 겹침)
    fan = (f"(cyl({R_FAN + 0.012:.3f}, 0.9, segs=48, axis=y, at=(0, {f3(yf)}, {f3(Z_FAN)})) | intersect("
           f"{bx(-R_FAN - 0.1, R_FAN + 0.1, yf - 0.5, yf + 0.5, Z_FAN, Z_FAN + R_FAN + 0.1)}))")

    def ring(o, z0, z1, i=0.3):
        """탑 벽면 둘레 고리(o = 벽면에서 내민 길이, i = 안쪽 두께)."""
        return f"({bx(-TWW - o, TWW + o, yf - o, yb + o, z0, z1)} | cut({bx(-TWW + i, TWW - i, yf + i, yb - i, z0 - 0.1, z1 + 0.1)}))"
    # 난간벽(돌): 코니스 밑 13.29 ~ 갓 14.35, 쇠시리 14.01–14.09(0.03), 갓 14.23–14.35(0.06) — 정면·배면 같은 높이
    # 난간벽 안면 = 탑 벽 안면(두께 0.35): 47438 中央上部斷面에서 안쪽 세로선이 위까지 한 줄
    parapet = [ring(0.0, c(13.29), Z_TP, t), ring(0.03, c(14.01), c(14.09), 0.25), ring(0.06, c(14.23), Z_TP, t + 0.01)]
    # 난간벽 마름돌 줄눈(47425 정면): 가로 13.72, 세로 아래·위 켜 ±0.33·±1.21·±1.878, 가운데 켜 0·±1.545
    # v3.13(사용자 지적 2026-12-20 「타워 석재 무늬가 전면에만 적용됐고 측면·배면에는 없다」): 47438 배면은 줄눈을 그리지 않았으나
    #   난간벽은 탑을 한 바퀴 도는 같은 돌벽(같은 켜 높이 · 같은 쇠시리)이라 배면은 정면과 같은 줄눈(벽감 자리도 같음),
    #   옆면은 앞뒤 기둥(y 0.585 · 4.995)과 굴뚝(2.05–2.97) 사이 두 토막을 같은 켜로 나눈다 — 아래·위 켜 0.73 · 0.675 길이, 가운데 켜는 반 장 엇갈림.
    def jv(face, u, z0, z1):                          # 세로 홈(폭 14 mm, 깊이 12 mm): face = 'f' 정면 · 'r' 배면 · ('s', ±1) 옆면
        if face == "f":
            return bx(u - 0.007, u + 0.007, yf - 0.2, yf + 0.012, z0, z1)
        if face == "r":
            return bx(u - 0.007, u + 0.007, yb - 0.012, yb + 0.2, z0, z1)
        sx = face[1]
        return bx(*sorted((sx * (TWW - 0.012), sx * (TWW + 0.2))), u - 0.007, u + 0.007, z0, z1)
    # 세로 홈 끝 = 켜 경계 그대로(q31: 2 mm 띄우거나 넘기면 오히려 탑 장식 합치기가 깨졌다 — 이 값으로 q30 통과)
    ZG0, ZG1, ZG2, ZG3, ZG4, ZG5 = c(13.44), c(13.72), c(13.735), c(14.01), c(14.09), c(14.35)
    gv = [bx(-PX0, PX0, yf - 0.2, yf + 0.012, c(13.72), c(13.735)), bx(-PX0, PX0, yb - 0.012, yb + 0.2, c(13.72), c(13.735))]
    for fc in ("f", "r"):
        for u_ in (0.33, 1.21, 1.878):
            for s in (-1, 1):
                gv += [jv(fc, s * u_, ZG0, ZG1), jv(fc, s * u_, ZG4, ZG5)]
        for u_ in (0.0, 1.545, -1.545):
            gv.append(jv(fc, u_, ZG2, ZG3))
    for sx in (-1, 1):
        # 굴뚝 쪽 끝은 굴뚝 면 5 mm 앞에서 멈춤(딱 맞추면 반올림으로 굴뚝 몸 1 mm 띠가 홈 속에 남아 같은 평면, q30 QA)
        for ya, yb_ in ((PFY + PD, TCH_Y0 - 0.005), (TCH_Y1 + 0.005, PRY - PD)):
            gv.append(bx(*sorted((sx * (TWW - 0.012), sx * (TWW + 0.2))), ya, yb_, c(13.72), c(13.735)))    # 기둥 뒷면 · 굴뚝 옆면에서 멈춤(정면 가로 홈이 기둥 안면 ±2.20 에서 멈추는 것과 같이)
            nb_ = max(2, round((yb_ - ya) / 0.70))
            L_ = (yb_ - ya) / nb_
            for k in range(1, nb_):
                gv += [jv(("s", sx), ya + k * L_, ZG0, ZG1), jv(("s", sx), ya + k * L_, ZG4, ZG5)]
            for k in range(nb_):
                gv.append(jv(("s", sx), ya + (k + 0.5) * L_, ZG2, ZG3))
    # 굴뚝 몸(벽돌, 옆벽에 걸침)
    chim = []
    for s in (-1, 1):
        cx0, cx1 = sorted((s * TCH_X0, s * TCH_X1))
        zr = min(B.roof_z(s * TCH_X1, TCH_Y0), B.roof_z(s * TCH_X1, TCH_Y1)) - 0.4 - B.DZ_G
        chim.append(bx(cx0, cx1, TCH_Y0, TCH_Y1, zr, c(14.80)))
    # 탑 지붕(난간벽 속 외쪽 물매, 47438 中央上部斷面: 앞벽 안쪽 위 14.15 → 뒷벽 안쪽 위 12.06, 두께 0.20)
    roof = (f"(extrude2d([({f3(yf + 0.3)}, {f3(c(13.95))}), ({f3(yb - 0.3)}, {f3(c(11.86))}), ({f3(yb - 0.3)}, {f3(c(12.06))}), ({f3(yf + 0.3)}, {f3(c(14.15))})], "
            f"{f3(-TWW + 0.3)}, {f3(TWW - 0.3)}) | rot(90, 0, 90))")
    trim, tcut = [], list(gv)
    # 부채꼴 창 홍예 + 이맛돌(위 끝 = 아키트레이브 위 12.92, 47425 정면·47438 斷面 소용돌이 까치발) + 창대
    tf = dict(w=2 * R_FAN, z0=Z_FAN, z1=Z_FAN, head="arch")
    # v3.12: 벽돌 홍예에서 이맛돌 자리(+ 줄눈 JW)를 판다 — 따로 둔 두 부품(벽돌 · 돌)의 뒷면이 y −0.2 에서 같은 평면이었다(q25 QA)
    kpoly = Polygon([(-0.15, Z_FAN + R_FAN - 0.05), (0.15, Z_FAN + R_FAN - 0.05), (0.22, c(12.92)), (-0.22, c(12.92))])
    arch_b = [f"(({voussoirs(tf, 0.34, 41, key=0.0, gap=None)} | move(0, {f3(yf)}, 0)) | cut({vslab(kpoly.buffer(BJW, join_style=2), yf - 0.3, yf + 0.1)}))"]
    arch_m = [f"({voussoirs(tf, 0.34, 41, key=0.0, gap=None, core=mcore(-0.07))} | move(0, {f3(yf)}, 0))"]     # v3.12 줄눈 모르타르(이맛돌 옆 줄눈까지)   # v3.11 홍예 = 벽돌(47425 가는 방사선 41장), 이맛돌·창대는 돌
    trim.append(keystone(0.0, Z_FAN + R_FAN - 0.05, c(12.92), wb=0.30, wt=0.44, y0=-0.12 + yf, y1=0.03 + yf))
    trim.append(bx(-R_FAN - 0.25, R_FAN + 0.25, yf - 0.12, yf, Z_FAN - 0.12, Z_FAN))          # 창대: 벽면에서 앞으로만
    # 탑 앞 아래(47425): 받침돌 켜 10.04–10.34(기둥 면과 한 면) · 굽 띠 10.34–10.40(+0.03, 끝 ±2.73 에서 양옆 방 난간벽에 묻힘)
    #   · 기둥 사이 돌 켜 10.43–10.66(이음 ±1.56)
    trim += [bx(-PX1, PX1, PFY, yf + 0.3, ZC - 0.02, c(10.34)),
    #   (기둥 사이 띠는 기둥 속으로 1 cm 묻어 한 덩어리로 합쳐지게: 맞닿기만 하면 안쪽 면이 남아 탑 몸에 같은 면이 생김, QA)
             bx(-2.73, 2.73, PFY - 0.03, yf + 0.3, c(10.34), c(10.40)),
             bx(-PX0 - 0.01, -1.566, yf - 0.01, yf + 0.02, c(10.43), c(10.66)), bx(-1.554, 1.554, yf - 0.01, yf + 0.02, c(10.43), c(10.66)),
             bx(1.566, PX0 + 0.01, yf - 0.01, yf + 0.02, c(10.43), c(10.66))]
    #   이음 ±1.56 = 세 장 사이 12 mm 틈(틈 바닥 = 탑 벽면). 옛 홈 커터는 반올림으로 띠 밑에 0.7 mm 띠를 남겨 같은 평면(q30 QA)
    # 마름모 장식: 십자로 4개 한 무리, 중심 X ±1.63 z 12.0(옛) (47425)
    for s in (-1, 1):
        for dx, dz in ((0.0, 0.20), (0.0, -0.20), (-0.10, 0.0), (0.10, 0.0)):
            xc, zc = s * 1.63 + dx, 12.0 + dz
            trim.append(vslab(Polygon([(xc, zc - 0.12), (xc + 0.08, zc), (xc, zc + 0.12), (xc - 0.08, zc)]), yf - 0.04, yf + 0.02))
    # 기둥 사이 엔태블러처(정면만; 47438 배면은 코니스뿐): 아키트레이브 12.72–12.92(면 12.755·12.845, 밑선 = 기둥 이음 12.71 과 일직선,
    #   세로 이음 ±0.57·±1.25·±1.92), 프리즈 12.92–13.29 바탕 + 세로 막대 19(0.2165 간격, 폭 0.078, 위아래 머리)
    #   (겹쳐 쌓는 띠는 위 띠 속으로 5 mm 묻음: box() 가 가운데·크기로 반올림해 맞닿는 면이 1 mm 벌어지는 것을 막음, QA)
    trim += [bx(-PX0 - 0.01, PX0 + 0.01, yf - 0.04, yf + 0.02, c(12.72), c(12.76)), bx(-PX0 - 0.01, PX0 + 0.01, yf - 0.05, yf + 0.02, c(12.755), c(12.85)),
             bx(-PX0 - 0.01, PX0 + 0.01, yf - 0.06, yf + 0.02, c(12.845), c(12.925)), bx(-PX0 - 0.01, PX0 + 0.01, yf - 0.02, yf + 0.02, c(12.92), c(13.29))]
    tcut += [bx(s * u_ - 0.006, s * u_ + 0.006, yf - 0.1, yf - 0.03, c(12.72), c(12.92)) for u_ in (0.57, 1.25, 1.92) for s in (-1, 1)]
    for k in range(-9, 10):
        x = k * 0.2165
        trim += [bx(x - 0.039, x + 0.039, yf - 0.07, yf, c(12.95), c(13.25)),
                 bx(x - 0.045, x + 0.045, yf - 0.085, yf, c(12.92), c(12.95)),
                 bx(x - 0.045, x + 0.045, yf - 0.10, yf, c(13.25), c(13.29))]
    # 코니스 13.29–13.44: 탑 둘레를 끊김 없이 도는 한 띠(47425 정면 13.29·13.385·13.44 가 기둥 위까지 한 선, 47438 배면 같은 높이).
    #   바깥면 = 기둥 면 + 0.055 (47425: 띠 끝 3.17 − 기둥 3.115)
    co = PJ + 0.055
    inner = bx(-TWW + 0.3, TWW - 0.3, yf + 0.3, yb - 0.3, c(13.2), c(13.5))
    trim += [f"({bx(-TWW - co + 0.02, TWW + co - 0.02, yf - co + 0.02, yb + co - 0.02, c(13.29), c(13.385))} | cut({inner}))",
             f"({bx(-TWW - co, TWW + co, yf - co, yb + co, c(13.385), c(13.44))} | cut({inner}))"]
    # 난간벽 벽감(정면·배면 같음): u ±0.805, 기둥띠 0.22(13.26–13.84 옛, 세로 홈 2), 벽감 r 0.167, 머리 R 0.27
    niches = []
    # v3.18 (재점검 2026-12-22) 벽감 머리 높이 · 자리: 47425 정면 머리 위 210 px = 14.555 · 벽감 윗선 222 = 14.446 · 옆선 741/777 · 916/951(가운데 ±.779, 폭 .32),
    #   47438 배면 784 = 14.571 · 795.5 = 14.46 · 1090/1124(±.787). 반원 가운데는 난간벽 윗면(14.36)이 아니라 14.292 → 옛 모양은 머리 6.5 cm · 벽감 5 cm 높고 2.4 cm 바깥이었다.
    UN, Z_NC = 0.783, round(14.292 - B.DZ_G, 3)
    for s in (-1, 1):
        xc = s * UN
        for yF, sg in ((yf, -1), (yb, 1)):
            def ys(d0, d1):
                return sorted((yF + sg * d0, yF + sg * d1))
            y0, y1 = ys(0.05, -0.02)
            trim.append(f"({bx(xc - 0.11, xc + 0.11, y0, y1, 13.26, 13.84)} | cut({union([bx(xc + k - 0.008, xc + k + 0.008, *ys(0.06, 0.03), 13.32, 13.78) for k in (-0.08, 0.08)])}))")
            trim.append(bx(xc - 0.14, xc + 0.14, *ys(0.06, -0.02), 13.80, 13.86))
            y0c, y1c = ys(0.05, -0.02)
            trim.append(vslab(Polygon([(xc - 0.12, 13.80), (xc + 0.12, 13.80), (xc + 0.07, 13.72), (xc - 0.07, 13.72)]), y0c, y1c))
            y0, y1 = ys(0.04, -0.30)
            crest = f"({vslab(outline(0.54, Z_NC, Z_NC, 'arch'), y0, y1)} | move({f3(xc)}, 0, 0))"
            ringc = f"({vslab(outline(0.56, Z_NC, Z_NC, 'arch').difference(outline(0.48, Z_NC, Z_NC, 'arch')), *ys(0.06, 0.02))} | move({f3(xc)}, 0, 0))"
            trim += [crest, ringc]
            niches.append(f"({vslab(outline(0.322, 13.86, Z_NC, 'arch'), *ys(0.2, -0.14))} | move({f3(xc)}, 0, 0))")

    # 네 모서리 기둥 + 감실(모두 같은 꼴; 바깥 두 면에 같은 장식 — 정면·배면 1:20, 47438 中央上部斷面 옆모습 상자 0.92–0.94)
    #   a = 면 가운데에서 가로 거리(+ = 바깥 모서리 쪽), n = 면에서 바깥으로. h = 기둥 반폭 0.4575.
    #   47425·47438 실측(가운데 2.657 기준): 까치발 a ±0.165·±0.343(13.72–13.80, 내밀기 0.07), 창대 13.80–13.86(안쪽 끝 h+0.03,
    #   바깥 모서리 옆으로 0.07), 가는 기둥 ±0.394–0.457(내밀기 0.04, 주두 14.36–14.40), 넓은 기둥 ±0.12–0.394, 가운데 칸 ±0.12
    #   (안에 난간벽 쇠시리와 같은 높이 띠 14.01–14.09·14.23–14.31), 엔태블러처 14.40–14.52(끝 h+0.0975, 0.095), 갓판 14.52–14.56
    #   (h+0.1225, 0.12), 다락 14.56–14.765(기둥 면 그대로). 그 위 갓·반원 머리는 굴뚝 것(가운데 2.866) → 감실에는 없음.
    h = PD / 2

    def pier(s, front):
        x0, x1 = sorted((s * PX0, s * PX1))
        y0, y1 = (PFY, PFY + PD) if front else (PRY - PD, PRY)
        ym = (y0 + y1) / 2
        ny = -1 if front else 1                       # 정면(배면) 바깥 방향
        yF = y0 if front else y1

        def fbox(face, a0, a1, n0, n1, z0, z1):
            if face == "y":
                X0, X1 = sorted((s * (PC + a0), s * (PC + a1)))
                Y0, Y1 = sorted((yF + ny * n0, yF + ny * n1))
            else:                                       # 바깥 옆면: a+ = 정면(배면) 쪽 모서리
                X0, X1 = sorted((s * (PX1 + n0), s * (PX1 + n1)))
                Y0, Y1 = sorted((ym + ny * a0, ym + ny * a1))
            return bx(X0, X1, Y0, Y1, z0, z1)
        core = bx(x0, x1, y0, y1, ZC - 0.3, c(14.765))
        chan = [f"({bx(x0 - 0.1, x1 + 0.1, y0 - 0.1, y1 + 0.1, c(a), c(b))} | cut({bx(x0 + 0.02, x1 - 0.02, y0 + 0.02, y1 - 0.02, c(a) - 0.1, c(b) + 0.1)}))"
                for a, b in QJ]
        rec = [fbox(f_, -0.12, 0.12, 0.1, -0.15, c(13.86), c(14.40)) for f_ in ("y", "x")]

        def drop(face, ac):
            """창대 밑 받침(v3.13, 사용자 지적 2026-12-20 「타워 이 부분이 도면이랑 달라」 — 옛 모양은 위가 넓은 두 단 상자).
            47425 정면 1:20 실측(양 기둥 8개): 밑이 넓은 사다리꼴 — 위 폭 0.045 · 밑 0.085, 높이 0.10(13.70–13.80, 47438 斷面 0.094),
            기둥 바깥 모서리에 보이는 옆모습도 밑으로 갈수록 더 내민다(위 0.040 → 밑 0.055). 앞모습 사다리꼴 기둥 ∩ 옆모습 사다리꼴 기둥.
            위는 창대 속 5 mm, 뒤는 기둥 속 1 cm. 옆모습 기둥은 위아래 · 옆으로 1–2 mm 더 커서 두 입체의 면이 겹치지 않는다."""
            za, zm = c(13.70), c(13.80)
            zt = zm + 0.005
            wt, wb, pt, pb, nb = 0.045, 0.085, 0.040, 0.055, -0.01
            hw_ = lambda z: wb / 2 + (wt - wb) / 2 * (z - za) / (zm - za)
            pr_ = lambda z: pb + (pt - pb) * (z - za) / (zm - za)
            z0_, z1_ = za - 0.002, zt + 0.002
            if face == "y":
                U = lambda a: s * (PC + a)                    # 면 가로 → X
                N = lambda n: yF + ny * n                      # 면에서 바깥 → Y
            else:
                U = lambda a: ym + ny * a                      # 면 가로 → Y
                N = lambda n: s * (PX1 + n)                    # 면에서 바깥 → X
            fr = Polygon([(U(ac - hw_(za)), za), (U(ac + hw_(za)), za), (U(ac + hw_(zt)), zt), (U(ac - hw_(zt)), zt)])
            sd = Polygon([(N(nb - 0.002), z0_), (N(pr_(z0_)), z0_), (N(pr_(z1_)), z1_), (N(nb - 0.002), z1_)])
            n0_, n1_ = sorted((N(nb), N(pb + 0.004)))
            u0_, u1_ = sorted((U(ac - wb / 2 - 0.004), U(ac + wb / 2 + 0.004)))
            if face == "y":                                    # 앞모습 = (X, Z) 판을 Y 로, 옆모습 = (Y, Z) 판을 X 로
                return f"({vslab(fr, n0_, n1_)} | intersect({W.ext_x(sd, u0_, u1_)}))"
            return f"({W.ext_x(fr, n0_, n1_)} | intersect({vslab(sd, u0_, u1_)}))"
        el = []
        for f_ in ("y", "x"):
            for ac in (0.343, 0.165, -0.165, -0.343):
                el.append(drop(f_, ac))
            el += [fbox(f_, -h - 0.03, h + 0.07, -0.01, 0.07, c(13.80), c(13.86)),
                   fbox(f_, 0.394, h, -0.01, 0.04, c(13.86), c(14.36)), fbox(f_, -h, -0.394, -0.01, 0.04, c(13.86), c(14.36)),
                   fbox(f_, 0.379, h + 0.015, -0.01, 0.05, c(14.36), c(14.40)), fbox(f_, -h - 0.015, -0.379, -0.01, 0.05, c(14.36), c(14.40)),
                   fbox(f_, 0.12, 0.394, -0.01, 0.02, c(13.86), c(14.40)), fbox(f_, -0.394, -0.12, -0.01, 0.02, c(13.86), c(14.40)),
                   fbox(f_, -0.12, 0.12, -0.15, -0.12, c(14.01), c(14.09)), fbox(f_, -0.12, 0.12, -0.15, -0.12, c(14.23), c(14.31)),
                   fbox(f_, -h - 0.0975, h + 0.095, -0.01, 0.095, c(14.40), c(14.52)),
                   fbox(f_, -h - 0.1225, h + 0.12, -0.01, 0.12, c(14.52), c(14.56))]
        # 47438 小屋伏: 탑 안쪽 모서리는 벽 안면(두께 0.35)끼리 바로 만난다 → 기둥 속이 방 안으로 나오지 않게 탑 속을 파냄
        inner_ = bx(-TWW + t - 0.01, TWW - t + 0.01, yf + t - 0.01, yb - t + 0.01, ZC - 0.4, c(15.0))   # 1 cm 더 파서 안면은 벽돌만 보이게
        return f"(({core} | cut({union(chan + rec + [inner_])})) | add({union(el)}))"
    for s in (-1, 1):
        trim += [pier(s, True), pier(s, False)]
        # 굴뚝 돌 장식(실제 높이, 47438 中央上部斷面 + 47425 정면·47438 배면 옆 끝으로 확인):
        #   아래 띠 13.66–13.75(+0.065): 단면에만 보이고 정면·배면 굴뚝 옆 끝에는 없음 → 난간벽 안쪽(탑 옆벽 바깥면 안)만 두름
        #   위 띠 14.46–14.535(+0.04)·14.535–14.57(+0.07): 감실 엔태블러처 갓과 같은 높이로 세 도면에 모두 보임
        #   쇠시리 14.80–14.85(+0.03) · 갓 14.85–14.95(+0.066), 그 위 반원통 덮개(R 0.425)
        def cb(o_, z0, z1, x_out=None):
            xo = TCH_X1 + o_ if x_out is None else x_out
            return bx(*sorted((s * (TCH_X0 - o_), s * xo)), TCH_Y0 - o_, TCH_Y1 + o_, c(z0), c(z1))
        trim += [cb(0.065, 13.66, 13.75, x_out=TWW), cb(0.04, 14.46, 14.535), cb(0.07, 14.535, 14.57),
                 cb(0.03, 14.80, 14.85), cb(0.066, 14.85, 14.95)]
        uc, zc, R, r = (TCH_X0 + TCH_X1) / 2, c(14.95), 0.425, 0.186
        # 덮개는 벽돌(47438 中央上部斷面 벽돌 빗금, 부채 23켜 ≈ 벽돌 두께, 옛 사진에서 어두움)
        # v3.12b: 덮개 = 속 반원기둥(반지름 r − 4 mm, 끝면에서 고리 안쪽으로 보이는 막음면) + 23 장 낱장 띠(r + 4 mm ~ R, 이음 폭 JW, 길이 전체).
        #   끝 고리 쐐기 i 는 띠 i 와 2 cm 겹쳐 한 장이 된다(쐐기 틈 각 ±1.85° > 띠 틈 각 ±1.2°, 이웃 띠와는 닿지 않음). 장마다 색 · 그라데이션(사용자 지시 2026-12-20).
        cx_, ang = s * uc, [math.pi * k / 96 for k in range(97)]
        Ro = R - 0.0015                                                        # 띠 바깥 = 고리 바깥 R 보다 1.5 mm 안(같은 원통면이면 합치기가 깨짐: 열린 모서리 2 · 비다양체 1)
        core2d = Polygon([(cx_ + (r - 0.004) * math.cos(a), zc + (r - 0.004) * math.sin(a)) for a in ang])
        ann = Polygon([(cx_ + Ro * math.cos(a), zc + Ro * math.sin(a)) for a in ang] + [(cx_ + (r + 0.004) * math.cos(a), zc + (r + 0.004) * math.sin(a)) for a in ang[::-1]])
        jl = unary_union([LineString([(cx_ + (r - 0.02) * math.cos(math.pi * j / 23), zc + (r - 0.02) * math.sin(math.pi * j / 23)),
                                      (cx_ + (R + 0.03) * math.cos(math.pi * j / 23), zc + (R + 0.03) * math.sin(math.pi * j / 23))]).buffer(BJW / 2, cap_style=2)
                          for j in range(1, 23)])
        strips = ann.difference(jl)
        assert strips.geom_type == "MultiPolygon" and len(strips.geoms) == 23, (strips.geom_type, len(getattr(strips, "geoms", [])))
        arch_b.append(union([vslab(core2d, TCH_Y0, TCH_Y1)] + [vslab(g, TCH_Y0, TCH_Y1) for g in strips.geoms]))
        Rm = Ro - MORTAR_IN                                                    # v3.12 덮개 속 모르타르(띠 바깥면에서 3 mm 안 — 틈 3 mm 가 흼)
        arch_m.append(f"(cyl({Rm:.3f}, {f3(TCH_Y1 - TCH_Y0 - 2 * MORTAR_IN)}, segs=48, axis=y, at=({f3(s * uc)}, {f3((TCH_Y0 + TCH_Y1) / 2)}, {zc})) | intersect("
                      f"{bx(s * uc - Rm, s * uc + Rm, TCH_Y0, TCH_Y1, zc + MORTAR_IN, zc + R)}))")
        # 끝 고리 쐐기 틈 각은 띠 틈 각(BJW/2 ÷ r ≈ ±1.4°)보다 커야 한다(쐐기 i 가 띠 i 와만 겹침) → 옛 gap 0.012(±1.85°) 유지.
        #   BJW 로 줄이면 첫 쐐기 밑면이 거의 수평(시작선 + 3 mm)이 되어 모르타르 속 밑면과 같은 평면(q30 QA).
        ringv = voussoirs(dict(w=2 * r, z0=zc, z1=zc, head="arch"), R - r, 23, y0=0.0, y1=0.05, key=0.0, gap=0.012)
        rv_m = {TCH_Y0 - 0.03: (MORTAR_IN, 0.03 - MORTAR_WALL), TCH_Y1 - 0.02: (0.02 + MORTAR_WALL, 0.05 - MORTAR_IN)}   # 앞 고리는 −Y 쪽, 뒤 고리는 +Y 쪽이 보임
        for yo in (TCH_Y0 - 0.03, TCH_Y1 - 0.02):
            arch_b.append(f"({ringv} | move({f3(s * uc)}, {f3(yo)}, 0))")
            rvm = voussoirs(dict(w=2 * r, z0=zc, z1=zc, head="arch"), R - r, 23, y0=0.0, y1=0.05, key=0.0, gap=0.012, core=rv_m[yo])
            arch_m.append(f"({rvm} | move({f3(s * uc)}, {f3(yo)}, 0))")
    # 부채꼴 창 창호(47425 세로선 실측): 넓은 문설주 2(X ±0.435–0.60)로 세 칸, 가운데 칸 세로살 ±0.145·가로살 3(실제 11.01·11.285·11.546),
    #   옆 칸 세로살 ±0.90·가로살 2
    sash = [f"({vslab(outline(2 * R_FAN + 0.02, Z_FAN, Z_FAN, 'arch').difference(outline(2 * R_FAN - 0.12, Z_FAN + 0.06, Z_FAN, 'arch')), -0.05, 0.05)} | move(0, {f3(yf + 0.20)}, 0))"]
    yy0, yy1 = yf + 0.16, yf + 0.24
    top = lambda x: Z_FAN + math.sqrt(max(R_FAN ** 2 - x * x, 0.0)) - 0.03
    for sx in (-1, 1):
        sash.append(bx(min(sx * 0.435, sx * 0.60), max(sx * 0.435, sx * 0.60), yf + 0.14, yf + 0.26, Z_FAN, top(0.60)))
        sash.append(bx(sx * 0.90 - 0.02, sx * 0.90 + 0.02, yy0, yy1, Z_FAN, top(0.92)))
        for zz in (10.83, 11.10):
            xm = math.sqrt(R_FAN ** 2 - (zz - Z_FAN) ** 2) - 0.03
            sash.append(bx(min(sx * 0.60, sx * xm), max(sx * 0.60, sx * xm), yy0, yy1, zz - 0.018, zz + 0.018))
    for x in (-0.145, 0.145):
        sash.append(bx(x - 0.018, x + 0.018, yy0, yy1, Z_FAN, top(abs(x))))
    for zz in (c(11.013), c(11.285), c(11.546)):
        sash.append(bx(-0.435, 0.435, yy0, yy1, zz - 0.018, zz + 0.018))
    glass = f"({vslab(outline(2 * R_FAN - 0.1, Z_FAN + 0.04, Z_FAN, 'arch'), -0.003, 0.003)} | move(0, {f3(yf + 0.20)}, 0))"
    # 굴뚝은 탑 속을 판 뒤에 더한다(47438 中央上部斷面: 굴뚝이 탑 지붕 위로 탑 안에 선다).
    # 앞벽 아래(처마 윗면 10.05 밑)는 본채 벽(EXT_walls, 같은 두께·같은 면)이 맡는다 → 겹침 없게 탑 몸에서 뺌
    under = bx(-TWW - 0.01, TWW + 0.01, yf - 0.1, yf + t + 0.001, zb - 0.2, ZC)
    body_s = f"(({union(body)} | cut({hollow}) | cut({under}) | add({union(chim)})) | cut({fan}))"
    trim_s = f"({union(trim + parapet)} | cut({union(niches + tcut)}))"
    up = f" | move(0, 0, {f3(B.DZ_G)})"
    return f"({body_s}{up})", f"({roof}{up})", f"({trim_s}{up})", f"({union(sash)}{up})", f"({glass}{up})", f"({union(arch_b)}{up})", f"({union(arch_m)}{up})"


# ---------------- 둥근 지붕창(양옆 방 위, 정면도) ----------------
def round_dormer_proto():
    """둥근 지붕창(현관정면상세 47425, 1:20). 원점 = 양옆 방 정면 바깥면 위 가운데.
    둥근 창 중심 10.84: 유리 r 0.41, 테 0.49–0.62(도드라짐)·0.62–0.69. 반원 덮개 r 0.81–0.98(홍예 시작 10.97, 바깥 쇠시리 0.93–0.98)
    + 세로 홈 이맛돌 11.25–11.81. 받침 몸: 폭 ±0.89(10.49 위), 오목 곡선으로 ±0.76(10.22), 턱 10.15–10.22(원형 테 바깥만), 밑 9.87–10.15."""
    zo, zs = 10.84, 10.97
    # v3.15 (사용자 지적 2026-12-20 「박공 뒤 벽돌과 지붕이 이어지는 부분이 어색」): 옛 모형은 얼굴 판 뒤에 벽돌 상자
    #   (0.12–2.10, 깊이 2 m)를 두어 지붕 위로 네모 덩이가 솟았다. 47425 측면(x 1248–1317, 111.95 px/m): 지붕창은 얼굴 면
    #   (난간벽 면 x 1262)에서 0.49 뒤(1317)까지 한 덩이 돌, 윗선 = 덮개 꼭대기(497 → 11.96, 평평 = 반원 지붕을 옆에서 본 선),
    #   덮개만 앞으로 볼록(1248–1257), 뒤에 아무 덩이 없음. 47432 屋根伏도 난간벽 위 길쭉한 둥근 끝 막대(깊이 8 px ≈ 0.5 m)뿐.
    #   → 얼굴 윤곽 그대로 0.12–0.49 를 돌로 채우고, 옆 · 뒷면에 가로 이음 2(측면 가로선 560 · 578 → 실제 11.39 · 11.17),
    #   밑에 난간벽 갓 높이 턱(측면 590–598, 옆으로 0.03). 뒷면은 그대로 지붕에 선다(측면도에 뒤 덩이 · 지붕 덮개 없음).
    body = None
    prof = [(-0.76, 9.87), (0.76, 9.87), (0.76, 10.22)]
    prof += [(0.76 + 0.13 * (1 - math.cos(math.pi / 2 * i / 6)), 10.22 + 0.27 * math.sin(math.pi / 2 * i / 6)) for i in range(1, 7)]
    prof += [(0.89, zs - 0.06)] + [(0.81 * math.cos(math.pi * i / 32), zs + 0.81 * math.sin(math.pi * i / 32)) for i in range(33)]
    prof += [(-0.89, zs - 0.06)] + [(-0.76 - 0.13 * (1 - math.cos(math.pi / 2 * i / 6)), 10.22 + 0.27 * math.sin(math.pi / 2 * i / 6)) for i in range(6, 0, -1)]
    prof += [(-0.76, 10.22)]
    face = Polygon(prof)
    solid = face
    face = face.difference(Polygon([(0.41 * math.cos(2 * math.pi * i / 48), zo + 0.41 * math.sin(2 * math.pi * i / 48)) for i in range(48)]))
    YB_ = 0.49                                                                   # 뒷면(얼굴 면 뒤 0.49, 47425 측면 1317)
    grv = []
    for zj in (11.39 - B.DZ_G, 11.17 - B.DZ_G):                                  # 옆 · 뒷면 가로 이음(JW · JD)
        strip = sbox(-2, zj - JW / 2, 2, zj + JW / 2)
        grv += [vslab(solid.difference(solid.buffer(-JD, join_style=2)).intersection(strip), 0.15, YB_ + 0.01),
                vslab(solid.intersection(strip), YB_ - JD, YB_ + 0.01)]
    # v3.17 (사용자 「남은 차이 다 해결」): 지붕창 밑(9.87) 과 벽 윗면(Z_CORN − DZ_G = 9.851, 국소) 사이 1.9 cm 틈으로 벽돌이 실처럼 보임 →
    #   얼굴 판 뒤(0.01–0.49) 밑동 폭(±0.76)으로 돌 덧댐 9.83–9.875(벽 속 2 cm). 앞면(−0.04–0.01)은 도면 밑선 9.87 그대로.
    back = f"(({vslab(solid, 0.12, YB_)} | add({bx(-0.92, 0.92, 0.12, YB_ + 0.03, 10.82, 10.89)}) | add({bx(-0.76, 0.76, 0.01, YB_, 9.83, 9.875)})) | cut({union(grv)}))"
    def ring(r0, r1, y0, y1):
        c1 = [(r1 * math.cos(2 * math.pi * i / 48), zo + r1 * math.sin(2 * math.pi * i / 48)) for i in range(48)]
        c0 = [(r0 * math.cos(2 * math.pi * i / 48), zo + r0 * math.sin(2 * math.pi * i / 48)) for i in range(48)]
        return vslab(Polygon(c1, [c0[::-1]]), y0, y1)
    hood = dict(w=1.60, z0=zo, z1=zo, head="arch")                               # 덮개 중심 = 둥근 창 중심, 꼭대기 11.80 = 이맛돌 머리
    trim = [vslab(face, -0.04, 0.14), back,
            ring(0.62, 0.69, -0.10, 0.02), ring(0.40, 0.625, -0.14, 0.02),
            vslab(Polygon([(0.96 * math.cos(math.pi * i / 32), zo + 0.96 * math.sin(math.pi * i / 32)) for i in range(33)]
                          + [(0.79 * math.cos(math.pi * i / 32), zo + 0.79 * math.sin(math.pi * i / 32)) for i in range(32, -1, -1)]), -0.02, 0.04),  # 이음새 뒤 돌림 바탕(틈 가림)
            voussoirs(hood, 0.16, 7, y0=-0.12, y1=0.02, key=0.0, gap=0.02),
            voussoirs(dict(w=1.84, z0=zo, z1=zo, head="arch"), 0.04, 1, y0=-0.15, y1=-0.08, key=0.0, gap=0.0),
            vslab(Polygon([(-0.09, 11.25), (0.09, 11.25), (0.135, 11.81), (-0.135, 11.81)]), -0.18, 0.02),
            bx(-0.13, -0.10, -0.21, -0.16, 11.30, 11.76), bx(-0.015, 0.015, -0.21, -0.16, 11.30, 11.76), bx(0.10, 0.13, -0.21, -0.16, 11.30, 11.76),
            vslab(Polygon([(-0.40, 10.03), (0.40, 10.03), (0.30, zo - 0.66), (-0.30, zo - 0.66)]), -0.10, 0.02),
            bx(-0.40, 0.40, -0.10, 0.02, 9.90, 10.03)]
    for e in (-1, 1):                                                            # 어깨 턱(원형 테 바깥만) + 홍예 받침
        trim.append(bx(*sorted((e * 0.72, e * 1.04)), -0.12, 0.14, 10.15, 10.22))
        trim.append(bx(*sorted((e * 0.79, e * 1.03)), -0.14, 0.14, zs - 0.06, zs + 0.05))
    # 창살: 십자 + 네 오목 원호(별 모양)
    g = [bx(-0.41, 0.41, -0.06, -0.03, zo - 0.015, zo + 0.015), bx(-0.015, 0.015, -0.06, -0.03, zo - 0.41, zo + 0.41)]
    for sx in (-1, 1):
        for sz in (-1, 1):
            pts = [(sx * 0.41 * (1 - math.cos(a)), zo + sz * 0.41 * (1 - math.sin(a))) for a in [math.pi / 2 * i / 10 for i in range(11)]]
            g.append("tube([" + ", ".join(f"({f3(x)}, -0.045, {f3(z)})" for x, z in pts) + "], r=0.014)")
    g.append(ring(0.395, 0.415, -0.06, -0.03))
    glass = vslab(Polygon([(0.41 * math.cos(2 * math.pi * i / 48), zo + 0.41 * math.sin(2 * math.pi * i / 48)) for i in range(48)]), -0.02, 0.0)
    g.append(vslab(Polygon([(0.42 * math.cos(2 * math.pi * i / 48), zo + 0.42 * math.sin(2 * math.pi * i / 48)) for i in range(48)]), 0.10, 0.13))   # 유리 뒤 어두운 지붕 속
    up = f" | move(0, 0, {f3(B.DZ_G)})"                                          # v3.6: 47425 옛 판독 → 켜 자 기준 +0.199
    return None, f"({union(trim)}{up})", f"({union(g)}{up})", f"({glass}{up})"


# ---------------- 지붕 위: 중앙 뒤 작은 굴뚝(STACK_E, 배면 단계까지 옛 원형) ----------------
CH_TOP = 13.32      # 굴뚝 몸 윗면(정면도 47434 옛 보정 13.25 → v3.6 보정(지반 y 624.5, 15.85 px/m) +0.07; 덮개 꼭대기 14.17)


SCH_HX, SCH_HY = 0.285, 0.345   # 중앙 뒤 작은 굴뚝 몸 반폭(v3.17 47421 굴뚝몸 X 2.28–2.96 · Y 9.78–10.50 안, 47427 폭 .55 · 47432 .64 × .68)


# v3.16 (사용자 지시 2026-12-20 「굴뚝은 다른 곳에서 많이 쓰여서 돌려쓸 수 있을 것」) 머리 = 47430 煙突頭部 공용 머리(W.chimney_head)를 축 X 로 돌려 씀.
#   47427 背面 재판독(1:100, 14.2 px/m, 굴뚝 열 703–709 단면 봉우리): 376.83(11.49, 덮개 위 끝 — 축이 X 라 뒤에서 직사각형) ·
#   383.00 / 386.08(11.06 / 10.84, 띠 두 줄 간격 3.1 px) — 날개 굴뚝(같은 머리, 덮개 밑 13.915) 337.36 · 343.82 / 347.00(간격 3.2 px)과 같은 꼴.
#   날개 굴뚝 띠선 343.82 = 13.82 = 덮개 밑 − 0.095 → 이 굴뚝 덮개 밑 11.06 + 0.095 = 11.16, 덮개 R = 11.49 − 11.16 ≈ 0.31(몸 반폭 .345 − .035, 날개 .46 − .035 와 같은 규칙).
#   덮개 길이(X) = 47427 열 702.05–710.22(0.55) ≈ 몸 X 폭 .57. 47432 屋根伏의 바깥 · 안 두 겹 네모도 날개 굴뚝(1047–1060)과 같은 그림법.
#   v3.15 의 「까치발 + 돌 갓, 반원 없음」은 376.83 선을 탑 기둥선(374.05)과 묶어 버리고 덮개를 못 본 판독 → 버림.
SCH_ZB = 11.16
# v3.17 덮개 R 다시: 같은 장의 날개 굴뚝 선을 모형값으로 맞춰 보면 덮개 위 끝은 +0.07(337.36 → 14.27, 모형 14.34), 띠선은 덮개 밑 −0.095.
#   같은 치우침을 이 굴뚝에 쓰면 덮개 위 끝 11.49 + 0.07 = 11.56, 덮개 밑 11.155 → R ≈ 0.40(v3.16 의 0.31 은 위 끝 치우침을 빼먹음).
#   띠 바깥(몸 반폭 .345 + .054 = .399)과 같은 면이 되지 않게 R 0.39(9 mm 안). r · n 은 날개 머리 비례(r/R .437, 벽돌 폭 ≈ .058) → .17 · 21.
SCH_HEAD = dict(hx=SCH_HY, hy=SCH_HX, R=0.39, r=0.17, dz=0.0, n=21)       # 축 X 로 돌려 놓음: hx = Y 쪽 반폭(반원 쪽)


def small_chimney():
    """중앙 뒤(文書課 동벽) 작은 굴뚝 몸(벽돌). 자리 · 몸: 47421 2층 평면 굴뚝몸 X 2.28–2.96 · Y 9.78–10.50 안(v3.17),
    47432 屋根伏 네모 0.64 × 0.68. 머리는 W.chimney_head(**SCH_HEAD) 를 (STACK_E x, y, SCH_ZB) 에 90° 로 둔다."""
    sx, sy, _ = B.STACK_E
    hx, hy = SCH_HX, SCH_HY
    z0 = min(B.roof_z(sx + s1 * hx, sy + s2 * hy) for s1 in (-1, 1) for s2 in (-1, 1)) - 0.4
    return bx(sx - hx, sx + hx, sy - hy, sy + hy, z0, SCH_ZB - 0.03)


def chimney_proto(z0):
    """굴뚝(정면도: 반원 덮개 얹은 굴뚝). 원점 = 굴뚝 중심, z0 = 지붕면 아래 시작."""
    c0, c1, c2 = CH_TOP, CH_TOP + 0.15, CH_TOP + 0.41
    shaft = bx(-0.42, 0.42, -0.36, 0.36, z0, c0)
    cap = union([bx(-0.50, 0.50, -0.44, 0.44, c0, c1), bx(-0.44, -0.30, -0.30, 0.30, c1, c2),
                 bx(0.30, 0.44, -0.30, 0.30, c1, c2),
                 # 반원 덮개(정면·배면도: 막힌 반원에 작은 아치 구멍) — 앞뒤 마구리에 깊이 0.18 구멍, 가운데는 막힘
                 f"(cyl(0.44, 0.60, segs=24, axis=y, at=(0, 0, {f3(c2)})) | cut(cyl(0.20, 0.36, segs=20, axis=y, at=(0, 0.30, {f3(c2)}))) "
                 f"| cut(cyl(0.20, 0.36, segs=20, axis=y, at=(0, -0.30, {f3(c2)}))) | cut({bx(-0.6, 0.6, -0.5, 0.5, c0 - 0.25, c2)}))",
                 bx(-0.30, 0.30, -0.06, 0.06, c1, c2)])
    return shaft, cap


# ---------------- 정문·뒤 아치 장식 ----------------
def gate_core():
    """정문 · 뒤 아치 벽돌 홍예의 줄눈 모르타르 속(v3.12) — gate_trim 의 홍예와 같은 값."""
    t = dict(w=B.GATE_W, z0=0.0, z1=B.GATE_SPRING, head="seg", rise=B.GATE_CROWN - B.GATE_SPRING)
    c0, rise = B.GATE_W / 2, B.GATE_CROWN - B.GATE_SPRING
    sag = (c0 * c0 + rise * rise) / (2 * rise) * (1 - math.cos(math.pi / 64))
    return voussoirs(t, 0.48, 55, y0=-0.06, y1=0.02, key=0.0, gap=None, soffit=round(sag + 0.003, 4), core=mcore(-0.06))


def gate_trim(front=True):
    """정문 평아치(현관정면상세 47425, 1:20): 얇은 쐐기 55개(두께 0.48) + 긴 세로 이맛돌(폭 0.32, 세로 홈 2)
    + 이맛돌 위 꽃줄(둥근 장식 2개 ±0.62·z 4.86, 늘어진 꽃줄 4.45 까지, 양 끝 늘어뜨린 장식 4.14 까지). 원점 = 정문 가운데, 앞벽 바깥면."""
    t = dict(w=B.GATE_W, z0=0.0, z1=B.GATE_SPRING, head="seg", rise=B.GATE_CROWN - B.GATE_SPRING)
    c0, rise = B.GATE_W / 2, B.GATE_CROWN - B.GATE_SPRING
    sag = (c0 * c0 + rise * rise) / (2 * rise) * (1 - math.cos(math.pi / 64))  # 벽 개구 커터(seg_cutter, 64각)의 활꼴 처짐 4.6 mm
    ring = voussoirs(t, 0.48, 55, y0=-0.06, y1=0.02, key=0.0, gap=None, soffit=round(sag + 0.003, 4))
    # v3.11: 홍예는 벽돌(47425 가는 방사선 55장 = 창 머리 벽돌 부채와 같은 표기, 서27650 벽돌 톤) — 이맛돌·꽃줄만 돌. 반환 (벽돌 홍예, 돌 장식 | None)
    if not front:                                                                # 뒤 아치(배면도 47427)는 이맛돌 없이 홍예만
        return ring, None
    ring = f"({ring} | cut({bx(-0.158, 0.158, -0.4, 0.05, 3.3 + B.DZ_G, 4.6 + B.DZ_G)}))"
    # v3.10: 옛 돌 문설주(양옆 0.10 × 내밀기 0.05)는 도면에 없다 — 47425 斷面에서 벽면 앞으로 나온 선이 없고, 정면의 문 옆 띠 선은
    #   벽 안쪽(문 옆면) 깊이로도 그려진 모서리 깎기(gate_jamb_chamfers)다. 문 옆면은 벽돌 켜가 그대로 이어진다.
    return ring, f"({gate_keystone()} | move(0, 0, {f3(B.DZ_G)}))"          # v3.6: 47425 옛 판독 → +0.199 (꽃줄은 gate_festoon, 절대 높이)


# 정문 문 모서리 깎기(v3.10, 47425 1:20): 정면(앞면 다리 w)과 斷面(문 옆면 다리 d, z +0.054 보정 = 기단 선 맞춤) 두 방향에서 같은 띠.
#   위로 갈수록 넓다(정면 0.089 → 0.169, 斷面 0.077 → 0.165; 2차 맞춤 rms 1.0 / 0.8 mm). 벽돌 켜가 띠 속에도 이어짐 → 벽 자체를 깎은 면.
#   끝막이: 위 z 2.945 → 3.115 사분원(r 0.17, 정면 좌·우 평균), 아래 0.50 → 0.40 사분 타원(기단 윗면에서 끝남).
CHAMF_W = (-0.00312, 0.04373, 0.0676)          # w(z) 2차 계수(정면 좌·우 평균 18줄)
CHAMF_D = (-0.00055, 0.03786, 0.05861)         # d(z) 2차 계수(斷面 10줄)
CHAMF_Z = (0.40, 0.50, 2.945, 3.115)           # 아래 끝, 아래 끝막이 위, 위 끝막이 아래, 위 끝


def passage_paving():
    """중앙 통로 포장: 정문 안 경사(B.GATE_RAMP, 47425 斷面) + 평평한 판(47438 .132) 한 덩어리, 통로 폭으로 밀어냄."""
    import gyeonggi_wing as W
    return W.ext_x(Polygon(B.PAVING_YZ), B.X(B.PASSAGE[0]), B.X(B.PASSAGE[1]))


def gate_jamb_chamfers():
    """정문 양쪽 문 모서리(앞면 y −H1, x ±GATE_W/2)를 깎는 커터(벽에만). 단면마다 세모(앞면 다리 w, 옆면 다리 d) + 바깥 여유 m."""
    pv = lambda c, z: c[0] * z * z + c[1] * z + c[2]
    zb1, zb0, zt0, zt1 = CHAMF_Z
    secs = []
    for k in range(5):                                                           # 아래 끝막이(사분 타원)
        ph = math.pi / 2 * k / 4
        secs.append((zb0 - (zb0 - zb1) * math.cos(ph), math.sin(ph), zb0))
    for z in (0.85, 1.25, 1.70, 2.15, 2.55):
        secs.append((z, 1.0, z))
    for k in range(5):                                                           # 위 끝막이(사분원)
        ph = math.pi / 2 * k / 4
        secs.append((zt0 + (zt1 - zt0) * math.sin(ph), math.cos(ph), zt0))
    m, x0, yf = 0.03, B.GATE_W / 2, -B.H1
    out = []
    for s in (-1, 1):
        lev = []
        for z, f, zr in secs:
            w, d = pv(CHAMF_W, zr) * f, pv(CHAMF_D, zr) * f
            kk = pv(CHAMF_W, zr) / pv(CHAMF_D, zr)                               # 끝막이에서 w/d 비 유지(세모가 모서리 점으로 줄어듦)
            uv = [(-m, -m), (w + m * kk, -m), (-m, d + m / kk)]                  # u = 문 옆면에서 벽 쪽, v = 앞면에서 벽 속
            pts = [(s * (x0 + u), yf + v) for u, v in uv]
            if s < 0:
                pts = pts[::-1]                                                  # 반시계 유지
            lev.append(f"({f3(z)}, [{', '.join(f'({f3(x)}, {f3(y)})' for x, y in pts)}])")
        out.append(f"loft([{', '.join(lev)}])")
    return out


# 정문 이맛돌 — 현관정면상세 47425(1:20)의 正面(가로 · 높이 윤곽)과 오른쪽 斷面(정문 중심선, 돌출 깊이)을 픽셀 판독한 값.
# 옛 판독(지면 y 1797) 좌표 그대로 두고, 놓을 때 DZ_G(+0.199)를 더한다(v3.6). 斷面 S자 까치발형 · 정면 사다리꼴 · 세로 홈 4.
KEY_PROF = [(3.475, 0.110), (3.484, 0.118), (3.493, 0.127), (3.511, 0.145), (3.530, 0.160), (3.560, 0.163), (3.593, 0.154),
            (3.611, 0.136), (3.620, 0.118), (3.630, 0.054), (3.650, 0.045), (3.700, 0.040), (3.770, 0.045), (3.810, 0.054),
            (3.840, 0.063), (3.870, 0.072), (3.910, 0.085), (3.950, 0.100), (3.980, 0.109), (4.010, 0.130), (4.040, 0.145),
            (4.070, 0.163), (4.100, 0.181), (4.130, 0.199), (4.160, 0.217), (4.190, 0.235), (4.220, 0.253), (4.250, 0.262),
            (4.300, 0.262), (4.340, 0.244), (4.370, 0.226), (4.410, 0.210)]          # 단면: (z, 벽면에서 돌출 m) — S자 까치발형 이맛돌
KEY_W0, KEY_W1 = 0.132, 0.157                                                 # 정면: 반폭(아래 z 3.55, 위 z 4.41)
KEY_LINES = (0.0225, 0.105)                                                   # 정면 세로선(가운데 쌍 ±0.0225, 안쪽 ±0.11→0.10)


def gate_keystone():
    # 이맛돌: 정면 사다리꼴(반폭 0.132→0.157) ∩ 단면 S자 윤곽. 정면 세로선 4개는 얕은 홈(폭 0.012, 깊이 0.008)
    z_lo, z_hi = KEY_PROF[0][0], KEY_PROF[-1][0]
    front_ = vslab(Polygon([(-KEY_W0, z_lo), (KEY_W0, z_lo), (KEY_W1, z_hi), (-KEY_W1, z_hi)]), -0.30, 0.02)
    def side(off=0.0):
        pts = [(0.02, z_lo)] + [(-(d - off), z) for z, d in KEY_PROF] + [(0.02, z_hi)]
        return f"({vslab(Polygon(pts), -0.25, 0.25)} | rot(0, 0, 90))"            # (y, z) 윤곽을 x 방향으로 밀어냄
    key = f"({front_} | intersect({side()}))"
    grooves = []
    for a in KEY_LINES:
        for s in (-1, 1):
            grooves.append(f"({vslab(Polygon([(s * a - 0.006, z_lo + 0.15), (s * a + 0.006, z_lo + 0.15), (s * a + 0.006, z_hi - 0.01), (s * a - 0.006, z_hi - 0.01)]), -0.35, 0.0)} | cut({side(0.008)}))")
    return f"({key} | cut({union(grooves)}))"


# 꽃줄은 이번 빌드에서 뺌(사용자 결정 2026-12-19 「여기까지만 완료하고, 일단 장식 제외하고, 나머지 부분 완성해」) — 판독값 · 코드는
# 다음 작업을 위해 남김. 남은 과제: 잎 감싼 컵이 나무껍질처럼 읽힘, 묶음별 다시 짜기 면 수(묶음당 1–3만) · 시간(수십 초), 덩어리 분리.
FESTOON = False
# v3.12 정문 꽃줄 — 47425 正面 ×4 확대(kx 111.95 · kz 110.545 px/m, GL y 1819, 중심 x 843.4)와 斷面(벽면 x 1375.6) 다시 판독. 절대 높이.
# 판독(사용자 확인 · 사용자가 준 참고 그림 2장 2026-12-19 포함):
#  - 양쪽 위 = 벽에서 수직으로 나온 원판(원기둥): 정면 원 맞춤 중심 z 5.044 · 5.040, r .066 · .065(이맛돌 중심선 기준 왼 −0.601 ·
#    오른 +0.622, 손그림 비대칭 → 평균 ±0.611). 斷面 직사각 윤곽 앞면 ≈ 0.06. 앞면 = 둥근 테 + 가운데 고리 · 단추(참고 그림).
#  - 원판 밑 짧은 목 → 묶음 띠(가로선 4.957 · 4.937–4.940, 두 쪽 같음) → 아래로 잎이 감싼 두 단(잎끝이 벌어진 종 꼴, 끝 ≈ 4.79 · 4.70)
#    → 리본 X ≈ 4.50–4.58(띠 A 앞면 위) · 포도송이 4.33–4.48. 띠를 지나는 몸은 뒷면이 띠 앞면(0.08)을 타고 넘는다.
#  - 꽃줄 팔: 원판 아래 안쪽 테(왼 −33° · 오른 −41° → −37°)에서 나와 묶음 띠를 지나 잎 컵 네 단이 겹치며 가운데로 굵어짐
#    (잎끝은 가운데 쪽, 정면 ±0.52 4.955–5.00 → ±0.30 4.78–4.88 → ±0.13 4.66–4.79).
#  - 가운데 열매 뭉치(±0.17 · 4.58–4.84, 斷面 앞면 ≈ 0.16) + 리본 X — 띠 A 위 · 이맛돌 머리(4.609)에 얹힘(사용자 「석재 띠에 얹혀진 형상」,
#    「열매 뭉치와 리본까지는 정확」).
F_BOSS = (0.611, 5.042, 0.065, 0.058)            # 원판 |x| · 중심 z · 반지름 · 앞면
F_NECK = (0.022, -0.026, 4.950)                  # 목: 반지름 · 축 깊이 y · 밑
F_COLLAR = (4.947, 0.029, 0.010, -0.030)         # 묶음 띠: 중심 z · 반지름 · 반높이 · 축 깊이 y
F_TIER = [(4.945, 4.855, 0.018, 0.024, -0.030), (4.875, 4.780, 0.020, 0.030, -0.033),
          (4.800, 4.712, 0.024, 0.036, -0.036)]   # 잎 감싼 단: 밑동 · 심 밑 · r0 · r1 · 축 y — 잎끝 ≈ 4.835 · 4.760 · 4.692,
#                                                   잎끝 겉 반폭(r1 + 11 mm + 0.5 r1 + 6 mm) ≈ 47425 반폭(.042 · .052 · .062) + 8 mm
F_ARM = [(0.12, 4.722, 0.065, 0.112), (0.20, 4.768, 0.059, 0.090), (0.30, 4.830, 0.050, 0.066), (0.42, 4.915, 0.036, 0.054),
         (0.52, 4.9775, 0.0225, 0.050), (0.559, 5.003, 0.020, 0.050)]           # 팔 |x| · 중심 z · 반두께 · 앞면(끝 = 원판 −37° 테)
F_ARMCUP = [(0.036, 0.165), (0.130, 0.280), (0.245, 0.400), (0.365, 0.505)]   # 팔 잎 컵: 붙음점에서 팔 길이 s 범위
F_GRAPES = [(0.0, 4.430, 0.034), (0.045, 4.447, 0.030), (0.077, 4.468, 0.024), (0.025, 4.387, 0.030), (0.0, 4.348, 0.026),
            (0.056, 4.402, 0.026)]                                               # 늘어뜨림 밑 포도송이 |du| · z · r
F_BUNCH = [(0.0, 4.700, 0.050, 0.165), (0.078, 4.668, 0.040, 0.150), (0.055, 4.765, 0.036, 0.130), (0.132, 4.712, 0.032, 0.122),
           (0.156, 4.664, 0.029, 0.112), (0.0, 4.797, 0.030, 0.092), (0.185, 4.700, 0.026, 0.100)]   # 가운데 열매 |x| · z · r · 앞면
# (0.156, 4.664) 은 판독 (0.160, 4.662, r .028) 에서 4 mm · 1 mm 조정: 이웃 열매와 2.4 mm 만 겹치면 불 연산 이음매가 자기 교차 → 7 mm 겹침
F_RIB = [((-0.17, 4.640), (0.17, 4.800)), ((0.17, 4.640), (-0.17, 4.800))]      # 가운데 리본 X(정면 판독을 x = 0 대칭으로)


def _tab(tab, k):
    """첫 칸을 열쇠로 한 선형 보간 → 나머지 칸."""
    t = sorted(tab)
    if k <= t[0][0]:
        return t[0][1:]
    for a, b in zip(t, t[1:]):
        if k <= b[0]:
            u = (k - a[0]) / (b[0] - a[0])
            return tuple(p + (q - p) * u for p, q in zip(a[1:], b[1:]))
    return t[-1][1:]


def _band_a(z):
    """받침면 깊이: 탑 오목 벽의 띠 A(BELTA) 단면, 띠 밖은 벽면 0."""
    import gyeonggi_wing as W
    pts = W.BELTA
    if z <= pts[0][0] or z >= pts[-1][0]:
        return 0.0
    best = 0.0
    for (za, pa), (zb, pb) in zip(pts, pts[1:]):
        if za <= z <= zb:
            best = max(best, max(pa, pb) if zb - za < 1e-9 else pa + (pb - pa) * (z - za) / (zb - za))
    return max(0.0, best)


def _depth(e, x, z):
    """타원체 e = (cx, cy, cz, ax, ay, az, ang, …) 의 (x, z) 에서 앞면 깊이(벽면 바깥 +). 벗어나면 −1."""
    cx, cy, cz, ax, ay, az, ang = e[:7]
    c, s_ = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    u, v = (x - cx) * c + (z - cz) * s_, -(x - cx) * s_ + (z - cz) * c
    q = (u / ax) ** 2 + (v / az) ** 2
    return -cy + ay * math.sqrt(1.0 - q) if q < 1.0 else -1.0


def _surf(es, x, z):
    return max([_depth(e, x, z) for e in es] + [-1.0])


def _seated(x, z, ax, az, thick, ang=0.0, embed=0.008):
    """받침면(벽 · 띠 A)에 얹은 타원체: 높이 범위 안 받침면의 가장 얕은 곳 − embed 를 뒤, 가장 깊은 곳 + thick 을 앞으로.
    띠 모서리를 지나는 부재는 벽과 띠 사이 구석을 채우며 띠를 타고 넘는다(띠를 뚫지 않음)."""
    c, s_ = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    hz = math.hypot(ax * s_, az * c)
    b = [_band_a(z + hz * k / 4) for k in range(-4, 5)]
    back, front = min(b) - embed, max(b) + thick
    ay = (front - back) / 2
    return (x, -(back + ay), z, ax, ay, az, ang, 0.0)


def _ball_on(es, x, z, r, proud):
    """몸 표면에 반쯤 묻힌 구: 앞면 = 표면 + proud (몸 밖이면 받침면 기준)."""
    d0 = _surf(es, x, z)
    d0 = _band_a(z) if d0 < 0 else d0
    return (x, -(d0 + proud) + r, z, r, r, r, 0.0, 0.0)


def _flat(es, x, z, ang, L, W, T, proud, base=None, cap=None):
    """몸 표면에 얹은 납작한 부재(잎 · 리본 조각): 가운데 앞면 = 표면 + proud, 긴 축은 표면 기울기를 따라 숙임. 몸 밖이면 None.
    base · cap: 앞 잎을 타고 쌓이더라도 base 표면에서 cap 이상은 뜨지 않게(쌓임 누적 방지)."""
    sf = (lambda x_, z_: min(_surf(es, x_, z_), _surf(base, x_, z_) + cap)) if base is not None else (lambda x_, z_: _surf(es, x_, z_))
    d0 = sf(x, z)
    if d0 < 0:
        return None
    ex, ez = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    dp, dm = (sf(x + k * ex * 0.6 * L, z + k * ez * 0.6 * L) for k in (1, -1))
    dp, dm = (d0 if d < 0 else d for d in (dp, dm))
    tilt = max(-25.0, min(25.0, math.degrees(math.atan2(dm - dp, 1.2 * L))))   # +x 끝이 얕으면 벽 쪽(+y)으로(가시처럼 서지 않게 ±25°)
    return (x, -(d0 + proud) + T, z, L, T, W, ang, tilt)


def _mirror(e):
    return (-e[0],) + tuple(e[1:6]) + (-e[6], -e[7]) + tuple(e[8:])


def _rots(tilt, ang):
    """Sculta rot(0, θ, 0) 은 오른손 법칙(+x → −z)이라 표준각 ang 은 −ang, 숙임은 z 축 회전(+x → +y)을 먼저."""
    return (f" | rot(0, 0, {tilt:.1f})" if abs(tilt) > 0.05 else "") + (f" | rot(0, {-ang:.1f}, 0)" if abs(ang) > 0.05 else "")


def _lens(L, W, n=8):
    """끝이 뾰족한 잎 윤곽(두 원호), 긴 축 x ±L, 가운데 반폭 W."""
    R = (L * L + W * W) / (2 * W)
    up = [(-L + 2 * L * i / n, max(0.003, math.sqrt(max(R * R - (-L + 2 * L * i / n) ** 2, 0.0)) - (R - W))) for i in range(n + 1)]   # 끝 반폭 ≥ 3 mm(복셀 2 mm 에서 끝이 떨어지지 않게)
    return Polygon(up + [(x, -z) for x, z in reversed(up[1:-1])])


def _eexpr(e, segs=12):
    """부재 → Sculta 식. 끝 칸 kind: 'e' 타원체 · 'leaf' 뾰족 잎(가운데 잎맥 두둑) · 'band' 리본 조각(납작 네모)."""
    x, y, z, ax, ay, az, ang, tilt = e[:8]
    kind = e[8] if len(e) > 8 else "e"
    r = _rots(tilt, ang)
    if kind == "leaf":
        body = f"({vslab(_lens(ax, az), -ay, ay)} | add({vslab(_lens(0.9 * ax, 0.42 * az), -1.9 * ay, -0.5 * ay)}))"
        return f"({body}{r} | move({x:.4f}, {y:.4f}, {z:.4f}))"
    if kind == "band":
        return f"({vslab(sbox(-ax, -az, ax, az), -ay, ay)}{r} | move({x:.4f}, {y:.4f}, {z:.4f}))"
    return f"(sphere(1, segs={segs}) | scale({ax:.4f}, {ay:.4f}, {az:.4f}){r} | move({x:.4f}, {y:.4f}, {z:.4f}))"


def _as(e, kind):
    return tuple(e[:8]) + (kind,) if e else None


def _rev(prof, segs=28):
    return "revolve([" + ", ".join(f"({r:.4f}, {z:.4f})" for r, z in prof) + f"], segs={segs})"


def _leaf_outline(zt, ztip, W):
    """잎 윤곽(국부 x-z): 밑동 zt(위) → 잎끝 ztip(아래), 최대 반폭 W, 가장자리 결각 두 쌍. 끝 반폭 ≥ 3 mm(복셀 2 mm)."""
    prof = [(0.0, 0.55), (0.15, 0.85), (0.35, 1.0), (0.47, 0.95), (0.53, 0.70), (0.59, 0.88), (0.70, 0.68), (0.75, 0.45),
            (0.80, 0.56), (0.92, 0.26), (1.0, 0.0)]
    pts = [(max(0.003, w * W), zt + (ztip - zt) * t) for t, w in prof]
    return Polygon(pts + [(-x, z) for x, z in reversed(pts)])


def _shell(rf, zt, ztip, T, segs):
    """회전 껍질: 안 반지름 rf(z), 두께 T, zt(위) → ztip(아래). (바깥 회전체 − 안 회전체: 축에 닿지 않는 기운 띠 회전체는 Sculta 가 거부)"""
    zs = [zt + (ztip - zt) * i / 10 for i in range(11)]
    outer = _rev([(0.0, zt)] + [(rf(z) + T, z) for z in zs] + [(0.0, ztip)], segs)
    inner = _rev([(0.0, zt + 0.01), (rf(zt) - 0.0005, zt + 0.01)] + [(rf(z), z) for z in zs] +
                 [(rf(ztip) + 0.0005, ztip - 0.01), (0.0, ztip - 0.01)], segs)
    return f"({outer} | cut({inner}))"


def _rib_outline(zt, ztip, W):
    """잎맥 두둑 윤곽: 잎 길이 5–88 %, 가운데 반폭 0.15 W."""
    pts = []
    for i in range(9):
        t = 0.05 + 0.83 * i / 8
        pts.append((max(0.0015, 0.15 * W * math.sin(math.pi * (t - 0.05) / 0.83) ** 0.6), zt + (ztip - zt) * t))
    return Polygon(pts + [(-x, z) for x, z in reversed(pts)])


def _cup(r0, r1, Lc, outer_th, inner_th, flare, ext, segs=28, u0=0.30):
    """잎 감싼 컵(국부, 축 z): 밑동 +Lc/2 → 잎끝 −Lc/2 − ext, 심 원뿔 r0 → r1. 길이 u0 부터 잎이 바깥으로 flare 까지 벌어짐(튤립 꼴).
    안 잎(심 −2 → +5 mm) 위에 바깥 잎(심 −1 → +11 mm, 심에 바로 붙어 다시 짜기에서 끊기지 않음)을 엇갈린 각으로, 바깥 잎끼리는
    틈(안 잎이 6 mm 낮게 보임)을 두어 잎 한 장씩 읽히게. 바깥 잎마다 가운데 잎맥 두둑(4 mm 묻힘, 3.5 mm 도드라짐). 각은 앞(−y) 기준."""
    core = _rev([(0.0, Lc / 2), (r0, Lc / 2), (r1, -Lc / 2), (0.0, -Lc / 2)], segs)
    zt, ztip = Lc / 2 + 0.002, -Lc / 2 - ext
    def rf(off):
        def f(z):
            u = (Lc / 2 - z) / Lc
            return r0 + (r1 - r0) * min(max(u, 0.0), 1.0) + off + flare * (max(0.0, u - u0) / (1.0 - u0 + ext / Lc)) ** 2
        return f
    rm = (r0 + r1) / 2
    rot_ = lambda th: f" | rot(0, 0, {th:.1f})" if abs(th) > 0.05 else ""
    deep = -(r1 + flare + 0.05)
    out = [core]
    for th_set, off, T, wk in ((inner_th, -0.002, 0.007, 0.56), (outer_th, -0.001, 0.012, 0.46)):
        W = wk * (rm + off + T)
        prism = vslab(_leaf_outline(zt, ztip, W), deep, 0.0)
        out += [f"({_shell(rf(off), zt, ztip, T, segs)} | intersect({prism}{rot_(th)}))" for th in th_set]
        if T > 0.010:                                    # 바깥 잎 잎맥
            pr2 = vslab(_rib_outline(zt, ztip, W), deep, 0.0)
            out += [f"({_shell(rf(off + T - 0.004), zt, ztip, 0.0075, segs)} | intersect({pr2}{rot_(th)}))" for th in th_set]
    return union(out)


def _arm_path():
    """팔 중심선(오른쪽, 원판 붙음점 → 가운데): [(x, z, h, 앞면)] 과 누적 길이."""
    pts = sorted(F_ARM, key=lambda r_: -r_[0])
    segl = [math.hypot(q[0] - p_[0], q[1] - p_[1]) for p_, q in zip(pts, pts[1:])]
    def at(s_):
        for (p_, q), L in zip(zip(pts, pts[1:]), segl):
            if s_ <= L:
                return tuple(u + (v - u) * s_ / L for u, v in zip(p_, q))
            s_ -= L
        return pts[-1]
    return at


def _arm_cups(k=0.85):
    """팔 잎 컵 배치(오른쪽): [(cx, cz, θy, Lc, r0, r1, y축, flare, 바깥 잎 각, 안 잎 각, k)].
    컵 국부 −z(잎끝) → 가운데 쪽 아래(rot(0, θy, 0), θy = 90 − 처짐각). 잎끝 겉 반높이 r1 + 11 mm + flare = 47425 팔 반두께 h(s1) + 8 mm,
    flare = 0.45 r1 + 6 mm. 다음 컵 밑동 r0 = 앞 컵 r1 의 0.75(앞 컵 잎 속에서 나옴)."""
    at = _arm_path()
    out, r_prev = [], None
    for i, (s0, s1) in enumerate(F_ARMCUP):
        p0, p1 = at(s0), at(s1)
        Lc = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        phi = math.degrees(math.atan2(p0[1] - p1[1], p0[0] - p1[0]))
        r1 = max(0.014, (p1[2] + 0.008 - 0.011 - 0.006) / 1.45)
        fl = 0.45 * r1 + 0.006
        r0 = 0.012 if r_prev is None else max(0.010, 0.75 * r_prev)
        r_prev = r1
        rm, fm = (r0 + r1) / 2, (p0[3] + p1[3]) / 2
        ot, it = ((0.0, 62.0, -62.0, 124.0, -124.0), (31.0, -31.0, 93.0, -93.0)) if i % 2 == 0 else \
                 ((31.0, -31.0, 93.0, -93.0), (0.0, 62.0, -62.0, 124.0, -124.0))
        out.append(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, 90.0 - phi, Lc, r0, r1, -(fm - k * (rm + 0.011)), fl, ot, it, k))
    return out


def _cups_depth(cups, x, z):
    """팔 잎 컵 겉면 깊이(벽면 바깥 +, 타원 단면 근사). 벗어나면 −1."""
    best = -1.0
    for cx, cz, thy, Lc, r0, r1, ya, fl, ot, it, k in cups:
        dx, dz = -math.sin(math.radians(thy)), -math.cos(math.radians(thy))      # 국부 −z 의 세계 방향
        u = (x - cx) * dx + (z - cz) * dz                                        # 잎끝 쪽 +
        if abs(u) > Lc / 2:
            continue
        r = r0 + (r1 - r0) * (u + Lc / 2) / Lc + 0.011
        q = math.hypot(x - cx - u * dx, z - cz - u * dz)
        if q < r:
            best = max(best, -ya + k * math.sqrt(r * r - q * q))
    return best


def gate_festoon():
    """v3.12 정문 꽃줄(돌). 원점 = 정문 가운데 · 벽면(y 0, 바깥 −y), 절대 높이. 반환 (Sculta 식, [(부재, segs)]).
    원판 · 목 · 묶음 띠 · 잎 감싼 단(늘어뜨림 2 · 팔 4) + 타원체 부재(몸 · 열매 · 리본 조각)를 add 로 합친 뒤 복셀 다시 짜기(2 mm)로
    한 덩어리 — 잎이 몸에 스치듯 닿는 곳에서 불 연산이 비다양체 점을 내기 때문."""
    x0, zb, rb, fb = F_BOSS
    pass
    def boss(xc):
        disc = f"cyl({rb:.3f}, 0.058, segs=40, axis=y, at=({xc:.3f}, -0.019, {zb:.3f}))"          # 벽 속 1 cm ~ 앞 0.048
        rim = _rev([(rb - 0.011, 0.0), (rb, 0.0), (rb, 0.004), (rb - 0.003, 0.008), (rb - 0.008, 0.008), (rb - 0.011, 0.005)], 40)
        ring = _rev([(0.017, 0.0), (0.027, 0.0), (0.027, 0.006), (0.024, 0.009), (0.020, 0.009), (0.017, 0.006)], 32)
        btn = f"(sphere(1, segs=24) | scale(0.016, 0.009, 0.016) | move({xc:.3f}, -0.048, {zb:.3f}))"
        face = [f"({e} | rot(90, 0, 0) | move({xc:.3f}, -0.047, {zb:.3f}))" for e in (rim, ring)]
        return union([disc] + face + [btn])
    # 늘어뜨림 윗부분: 목(원판 속 → 묶음 띠) · 묶음 띠 · 잎 감싼 두 단 — 모두 같은 세로축
    rn, yn, zn = F_NECK
    zc_, rc_, hc_, yc_ = F_COLLAR
    def drop_top(xc):
        zt3 = zb - rb + 0.011                                         # 목 윗끝 = 원판 아래 테(앞 0.055) 뒤 — 원판 앞면을 뚫지 않게
        neck = f"({_rev([(0.0, zt3), (rn, zt3), (rn, zn), (0.0, zn)], 24)} | scale(1, 1.2, 1) | move({xc:.3f}, {yn:.3f}, 0))"
        col = f"({_rev([(0.0, zc_ + hc_), (rc_ - 0.002, zc_ + hc_), (rc_, zc_ + hc_ - 0.003), (rc_, zc_ - hc_ + 0.003), (rc_ - 0.002, zc_ - hc_), (0.0, zc_ - hc_)], 28)} | move({xc:.3f}, {yc_:.3f}, 0))"
        out = [neck, col]
        for i, (zt_, zb2, r0, r1, ya) in enumerate(F_TIER):
            Lc, fl = zt_ - zb2, 0.50 * r1 + 0.006
            ot, it = ((0.0, 62.0, -62.0, 124.0, -124.0), (31.0, -31.0, 93.0, -93.0, 155.0, -155.0)) if i % 2 == 0 else \
                     ((31.0, -31.0, 93.0, -93.0, 155.0, -155.0), (0.0, 62.0, -62.0, 124.0, -124.0))
            out.append(f"({_cup(r0, r1, Lc, ot, it, fl, 0.020)} | scale(1, 0.78, 1) | move({xc:.3f}, {ya:.3f}, {(zt_ + zb2) / 2:.4f}))")
        return out
    # 늘어뜨림 몸(마지막 단 밑): 받침면(띠 A 윗모서리 → 띠 앞면)을 타고 내려옴 + 리본 X + 포도송이
    dhw = [(4.47, 0.085), (4.55, 0.075), (4.65, 0.065), (4.72, 0.060)]      # 정면 반폭(47425)
    core, z = [], 4.715
    while z > 4.47:
        core.append(_seated(x0, z, 0.85 * _tab(dhw, z)[0], 0.034, 0.022))
        z -= 0.030
    gb = _seated(x0, 4.415, 0.085, 0.070, 0.085)                     # 포도송이 받침(띠 밑 벽)
    grapes = []
    for du, zg, r in F_GRAPES:
        for s_ in ((1,) if du == 0 else (1, -1)):
            grapes.append(_ball_on([gb], x0 + s_ * du, zg, r, 0.030 + 0.25 * r))
    rib = []
    for (ua, za), (ub, zb_) in (((-0.050, 4.582), (0.050, 4.496)), ((0.050, 4.582), (-0.050, 4.496))):
        ang = math.degrees(math.atan2(zb_ - za, ub - ua))
        for k in range(6):
            t = (k + 0.5) / 6
            e = _flat(core + [gb] + rib, x0 + ua + (ub - ua) * t, za + (zb_ - za) * t, ang, 0.014, 0.012, 0.0065, 0.006)
            if e:
                rib.append(_as(e, "band"))
    side = [_ball_on(core, x0 + s_ * 0.050, 4.538, 0.016, 0.010) for s_ in (1, -1)]   # 리본 X 양옆 틈의 열매(참고 그림)
    RB = [(e, 12) for e in core] + [(gb, 14)] + [(e, 12) for e in grapes + side] + [(e, 0) for e in rib]
    # 꽃줄 팔: 원판 붙음점 소매 · 묶음 띠 → 잎 컵 네 단(잎끝 가운데 쪽, 번갈아 엇갈린 잎 각) + 뒤 받침 심(벽 쪽 틈 메움) + 열매
    at = _arm_path()
    p0, p1 = at(0.0), at(0.05)
    phi0 = math.degrees(math.atan2(p0[1] - p1[1], p0[0] - p1[0]))
    dx0, dz0 = -math.cos(math.radians(phi0)), -math.sin(math.radians(phi0))
    cups = _arm_cups()
    def arm(sg):
        out = []
        for s_a, s_b, r, ya in ((-0.020, 0.030, 0.018, -0.028), (0.024, 0.038, 0.024, -0.030)):     # 소매(원판 앞면 2 mm 뒤) · 묶음 띠
            h_ = s_b - s_a
            cx, cz = p0[0] + dx0 * (s_a + s_b) / 2, p0[1] + dz0 * (s_a + s_b) / 2
            out.append(f"({_rev([(0.0, h_ / 2), (r, h_ / 2), (r, -h_ / 2), (0.0, -h_ / 2)], 24)} | rot(0, {sg * (90.0 - phi0):.2f}, 0) | move({sg * cx:.4f}, {ya:.4f}, {cz:.4f}))")
        for cx, cz, thy, Lc, r0, r1, ya, fl, ot, it, k in cups:
            out.append(f"({_cup(r0, r1, Lc, ot, it, fl, 0.016)} | rot(0, {sg * thy:.2f}, 0) | scale(1, {k:.2f}, 1) | move({sg * cx:.4f}, {ya:.4f}, {cz:.4f}))")
        return out
    acore, x = [], 0.550
    while x > 0.175:                                     # |x| < 0.17 은 가운데 뭉치 받침이 덮음(열매 윗면에 스치면 자기 교차)
        z, h, fr = _tab(F_ARM, x)
        acore.append(_seated(x, z, 0.030, 0.70 * h, max(0.010, fr - 0.030 - _band_a(z))))
        x -= 0.020
    berry = []
    for xb_, sg_ in ((0.17, 1), (0.21, -1), (0.25, 1)):
        zb3 = _tab(F_ARM, xb_)[0] + 0.30 * _tab(F_ARM, xb_)[1] * sg_
        d0 = _cups_depth(cups, xb_, zb3)
        if d0 > 0:
            berry.append((xb_, -(d0 + 0.010) + 0.018, zb3, 0.018, 0.018, 0.018, 0.0, 0.0))
    RA = [(e, 12) for e in acore] + [(e, 12) for e in berry]
    # 가운데 열매 뭉치: 띠 A 앞면 위 · 이맛돌 머리 위에 앉은 받침 + 열매 + 위 · 옆 잎 + 리본 X
    bb = [_seated(0.0, 4.705, 0.170, 0.075, 0.030)]
    for xf, zf, r, fr in F_BUNCH:
        for s_ in ((1,) if xf == 0 else (1, -1)):
            bb.append((s_ * xf, -fr + r, zf, r, r, r, 0.0, 0.0))
    bl = []
    for s_ in (1, -1):
        bl += [_as(_flat(bb, s_ * 0.060, 4.805, 90.0 - s_ * 38.0, 0.050, 0.016, 0.005, 0.003), "leaf")]   # 옆 잎(±0.175)은 팔 끝 잎 컵이 덮음
    bl = [e for e in bl if e]
    crib = []
    for (xa, za), (xb, zb_) in F_RIB:
        ang = math.degrees(math.atan2(zb_ - za, xb - xa))
        for k in range(8):
            t = (k + 0.5) / 8
            e = _flat(bb + bl + crib, xa + (xb - xa) * t, za + (zb_ - za) * t, ang, 0.024, 0.016, 0.008, 0.010)
            if e:
                crib.append(_as(e, "band"))
    C = [(e, 16) for e in bb] + [(e, 0) for e in bl + crib]
    # 같은 축에 선 타원체는 경선이 겹쳐 꼬이기 쉬움 → 1–2° 씩 돌려 어긋나게(다시 짜기 전 합집합 안정)
    jit = lambda k, e: tuple(e[:6]) + (e[6] + 1.1 * (k % 5 - 2),) + tuple(e[7:])
    RB = [(jit(k, e), sg) for k, (e, sg) in enumerate(RB)]
    RA = [(jit(k + 1, e), sg) for k, (e, sg) in enumerate(RA)]
    C = [(jit(k + 2, e), sg) for k, (e, sg) in enumerate(C)]
    parts = RB + RA + [(_mirror(e), sg) for e, sg in RB + RA] + C
    # Sculta 다시 짜기는 격자 칸 수가 막혀 큰 덩어리(1.4 m)에선 실제 복셀이 6–10 mm 로 커짐(시험: 구 + 1.4 m 막대는 2 mm · 1 mm 모두
    # 1,684 삼각형) → 30–45 cm 묶음별로 다시 짠 뒤(실제 1.4–1.6 mm) 불 연산으로 합침. 원판은 기본 입체끼리 충분히 겹쳐 다시 짜지 않음.
    def grp(items, vox):
        while len(items) > 1:                             # Sculta 0.4.6 은 목록 합집합이 없어 add 사슬 — 12개씩 묶어 나무꼴로
            items = [union(items[i:i + 12]) for i in range(0, len(items), 12)]
        return f"({items[0]} | remesh(voxel_size={vox}))"
    G = [boss(x0), boss(-x0), grp([_eexpr(e, sg) for e, sg in C], 0.0016)]
    for sg in (1, -1):
        mir = (lambda e: e) if sg > 0 else _mirror
        G += [grp(arm(sg) + [_eexpr(mir(e), n) for e, n in RA], 0.0016),
              grp(drop_top(sg * x0), 0.0014),
              grp([_eexpr(mir(e), n) for e, n in RB], 0.0016)]
    return union(G), parts


# ---------------- 중앙 통로 → 1층 복도 문 廊下昇降口 (v3.9, 47438 1:20 正面·內面·斷面 + 47421) ----------------
# 원점 = 통로 벽면·문 가운데, 통로 쪽 = −y, 복도 쪽 = +y, z 절대. 통로 벽 두께 .577(47438 斷面 .575).
# 47438 正面 판독 자: 세로·가로 106.2 px/m, 통로 포장 윗면 .132 = y 1887.5, 문 가운데 x 864.4.
PSTEP_CH = 0.03                                   # 돌단 윗모서리 모접기
PD_IMP = (0.9075, 2.97, 3.244)                    # 받침돌: 바깥 |x|(개구 옆 + .285) · 밑 · 윗면(正面 y 1586.3 · 1557)
PD_KEY = (0.091, 0.163, 4.37, 0.07)               # 이맛돌: 반폭(그린 선 안둘레 .095 · 꼭대기 .167 에서 줄눈 반 4 mm 안), 꼭대기, 꼭대기 내밀기(斷面 0 → .07)
PD_PAN = (0.047, 3.889, 0.100, 4.327, 4.30)       # 이맛돌 오목 판: 밑 반폭·높이, 위 반폭·높이, ∪ 사발 중심 높이(반지름 = 그 높이의 판 반폭)
PD_FR = (0.157, 0.003)                            # 문틀 깊이 · 복도 면에서 물린 양(斷面 문틀 .417 → .574)
PDL = dict(w=0.598, post=0.02, z0=0.935, t=0.045) # 문짝 폭 · 틀 보이는 폭 · 문짝 밑 · 두께


def passage_wall_t():
    """통로 벽 두께(통로 면 → 복도 면). 모델 .577 = 47438 斷面 .575."""
    return round(abs(B.room_rect((362, 703, 758, 785), "1F")[1]) - abs(B.X(B.PASSAGE[1])), 4)


def passage_places():
    """통로 문 두 곳의 (통로 벽면 점, yaw)."""
    xp = abs(B.X(B.PASSAGE[1]))
    out = []
    for o, c, py in B.PASSAGE_DOORS:
        s = -1 if B.X(c) < 0 else 1
        out.append(((s * xp, B.Y(py), 0.0), yaw("y", -s)))
    return out


def passage_key():
    """이맛돌 정면 윤곽(x, z): 안둘레(홍예 r .62) 위 반폭 .091 → 꼭대기 4.37 반폭 .163, 곧은 옆선(거의 방사)."""
    hb, ht, zt, _ = PD_KEY
    r0, zs = B.PD["w"] / 2 - 0.0025, B.PD["spring"]
    a = math.degrees(math.asin(hb / r0))
    arc = [(r0 * math.sin(math.radians(-a + 2 * a * i / 8)), zs + r0 * math.cos(math.radians(-a + 2 * a * i / 8))) for i in range(9)]
    return Polygon(arc + [(ht, zt), (-ht, zt)])


def passage_door_trim():
    """반환 (돌: 받침돌·이맛돌·문 아래 양옆 돌, 벽돌 홍예, 돌단 3). 벽면과 같은 면인 것은 5 mm 앞(PROUD).
    홍예: 벽돌 한쪽 19장(r .62 → .87, 이음 방사, 줄눈 8 mm), 받침돌 위 줄눈 4 mm, 이맛돌 옆 줄눈 8 mm(그린 선 = 줄눈 가운데).
    받침돌 |x| .6255–.9075 z 2.97–3.244. 이맛돌: 앞면이 밑 .005 → 꼭대기(4.37) .07 로 기울어 내밂(斷面),
    오목 판 두 단(사다리꼴 테 안 .006, ∪ 사발 아래 .012 — 正面의 판 테와 굵은 호). 문 아래 양옆 돌 |x| .6255–.876,
    z .52(둘째 단 속) → 1.097, 윗면 S 곡선. 돌단: 윗면 .33 · .532 · .744, 앞 끝 .607 · .31 · 0, 폭 2.476 · 1.874 · 1.245
    (셋째 단 = 돌 문지방: 양끝 4 mm 벽 속, 문 안 .338 까지), 윗모서리 모접기 .03."""
    import gyeonggi_wing as W
    P_ = B.PD
    hw, zs = P_["w"] / 2, P_["spring"]
    pr = W.PROUD
    r0, r1 = hw - 0.0025, 0.87
    ix1, iz0, iz1 = PD_IMP
    key = passage_key()
    imp = unary_union([sbox(-ix1, iz0, -(hw + 0.003), iz1), sbox(hw + 0.003, iz0, ix1, iz1)])
    ann = (Polygon(W.arcp(0, zs, r1, 0, 180, 96) + W.arcp(0, zs, r0, 180, 0, 96))
           .difference(key.buffer(BJW, join_style=2)).difference(imp.buffer(BJW / 2, join_style=2)))
    a_k = 90.0 - math.degrees(math.asin(PD_KEY[0] / r0))
    g = math.degrees(BJW / 2 / 0.745)
    brick, n = [], 19
    for e in (-1, 1):
        for i in range(n):
            a = a_k * i / n + (g if i else 0.0)
            b = a_k * (i + 1) / n - g if i < n - 1 else a_k + 6.0
            if e < 0:
                a, b = 180.0 - b, 180.0 - a
            q = W.wedge(0, zs, r0 - 0.01, r1 + 0.01, a, b, 3).intersection(ann)
            if not q.is_empty and q.area > 1e-5:
                brick.append(vslab(q, -pr, 0.06))
    stone = [vslab(imp, -pr, 0.06)]
    sc = [(0.876, 0.91), (0.845, 0.916), (0.812, 0.93), (0.789, 0.952), (0.777, 0.985), (0.766, 1.03), (0.748, 1.068), (0.725, 1.097)]
    for e in (-1, 1):
        stone.append(vslab(Polygon([(e * (hw + 0.003), 0.52), (e * 0.876, 0.52)] + [(e * x, z) for x, z in sc] + [(e * (hw + 0.003), 1.097)]), -pr, 0.06))
    hb, ht, zt, kp = PD_KEY
    zb = zs + r0 * math.cos(math.asin(hb / r0)) - 0.05
    side = W.ext_x(Polygon([(0.06, zb), (-pr, zb), (-kp, zt), (0.06, zt)]), -0.3, 0.3)

    def face(d):
        """앞면에서 d 들어간 면의 앞쪽(파낼 곳)."""
        return W.ext_x(Polygon([(-0.3, zb), (-pr + d, zb), (-kp + d, zt), (-0.3, zt)]), -0.3, 0.3)
    p0, z0_, p1, z1_, zc = PD_PAN
    rr = p0 + (p1 - p0) * (zc - z0_) / (z1_ - z0_)
    rim = Polygon([(-p0, z0_), (p0, z0_), (p1, z1_), (-p1, z1_)])
    bowl = Polygon([(-p0, z0_), (p0, z0_)] + W.arcp(0, zc, rr, 0, -180, 24))
    pan = union([f"({vslab(rim, -0.3, 0.06)} | intersect({face(0.006)}))", f"({vslab(bowl, -0.3, 0.06)} | intersect({face(0.012)}))"])
    stone.append(f"(({vslab(key, -0.2, 0.06)} | intersect({side})) | cut({pan}))")
    steps = []
    for k_, (p, w, zt_) in enumerate(B.PSTEPS):
        last = k_ == len(B.PSTEPS) - 1
        yb_ = B.PD["dep"] + 0.003 if last else 0.02
        yf = -max(p, 0.003)
        w_ = w + (0.008 if last else 0.0)
        steps.append(W.ext_x(Polygon([(yb_, B.Z_PAVE - 0.07), (yf, B.Z_PAVE - 0.07), (yf, zt_ - PSTEP_CH), (yf + PSTEP_CH, zt_), (yb_, zt_)]), -w_ / 2, w_ / 2))
    pcore = mortar_slab(Polygon(W.arcp(0, zs, r1, 0, 180, 96) + W.arcp(0, zs, r0, 180, 0, 96)).buffer(-MORTAR_IN, join_style=2), *mcore(-pr))   # v3.12 줄눈 모르타르(이맛돌 · 받침돌 옆까지)
    return union(stone), union(brick), union(steps), pcore


def passage_frame():
    """통로 문 틀(47438 斷面·內面): 문설주 · 반원 머리 · 가로대 3.09–3.19 · 채광창 세로살 ±.19, 깊이 .417 → .574(복도 면 3 mm 안).
    나무 문지방(斷面): 몸 앞면 .322(돌 문지방 위), 윗면 .932, 통로 쪽 코 .29(.90–.932). 반환 (나무, 유리)."""
    import gyeonggi_wing as W
    P_ = B.PD
    hw, zs = P_["w"] / 2, P_["spring"]
    t = passage_wall_t()
    y1 = t - PD_FR[1]
    y0 = y1 - PD_FR[0]
    ri = hw - PDL["post"]
    o = outline(2 * (hw + 0.004), PDL["z0"] - 0.01, zs, "arch", n=32)
    i_ = outline(2 * ri, PDL["z0"] - 0.05, zs, "arch", n=32)
    wood = [vslab(o.difference(i_), y0, y1), bx(-ri - 0.002, ri + 0.002, y0, y1, P_["head"], 3.19)]
    for x in (-0.19, 0.19):
        wood.append(bx(x - 0.0175, x + 0.0175, y0 + 0.04, y1 - 0.04, 3.185, zs + math.sqrt(ri * ri - x * x) + 0.005))
    wood.append(W.ext_x(Polygon([(0.322, 0.742), (0.322, 0.90), (0.296, 0.904), (0.29, 0.914), (0.296, 0.928), (0.306, 0.932), (y1, 0.932), (y1, 0.742)]),
                        -hw - 0.004, hw + 0.004))
    fan = outline(2 * ri + 0.006, 3.185, zs, "arch", n=32).intersection(sbox(-1, 3.185, 1, 5))
    ym = (y0 + y1) / 2
    return union(wood), vslab(fan, ym - 0.003, ym + 0.003)


def passage_leaf():
    """통로 문짝 한 장(47438 正面): 윗판 2(2.147–3.0) · 가운데 가로판 1(1.785–2.0) · 아랫판 2(1.116–1.634), 양면 도드라짐.
    원점 = 경첩 아래(z .935). 반환 (식, 폭, 높이, 두께)."""
    lw, lt, z0 = PDL["w"], PDL["t"], PDL["z0"]
    lh = round(B.PD["head"] - 0.003 - z0, 3)
    z = lambda v: v - z0
    rects = [(0.077, 0.256, z(2.147), z(3.0)), (0.347, 0.519, z(2.147), z(3.0)), (0.077, 0.514, z(1.785), z(2.0)),
             (0.072, 0.244, z(1.116), z(1.634)), (0.340, 0.509, z(1.116), z(1.634))]
    out = [bx(0, lw, -lt / 2, lt / 2, 0, lh)]
    for x0, x1, za, zb in rects:
        out += [bx(x0, x1, lt / 2 - 0.002, lt / 2 + 0.010, za, zb), bx(x0, x1, -lt / 2 - 0.010, -lt / 2 + 0.002, za, zb)]
    return union(out), lw, lh, lt


# ---------------- 조립: 외부 장식 ----------------
FANS = {"R1": (4.184, 0.577, 17), "RN": (3.71, 0.449, 12), "RS": (3.334, 0.55, 17), "R2": (8.42, 0.635, 19),   # 벽돌 부챗살: 윗면, 윗변 반폭, 장 수
        "FL2": (8.195, 0.477, 15), "C2": (8.515, 0.60, 17)}   # v3.10 47425: 양옆 방 2층 · 탑 아래 2층 머리도 벽돌 부채(장 너비 ≈ .06, 옛 돌 11 · 13쪽은 오독)


def exterior_details(wins, doors):
    """v3.9 외부 장식. 양쪽 날개(gyeonggi_wing — 정면 원형 · 창대 돌 · 벽돌 부챗살 · 환기구 · 차양문 · 눈썹창 · 굴뚝 머리 · 연도 · 마루 · 띠)는
    1:20 상세를 두 방향 이상에서 맞춘 새 원형, 몸체 정면 칸 · 탑 · 양옆 방 · 정문은 옛 원형(다음 단계에서 같은 기준으로).
    WALL_OPS(EXT_walls 에서 팔 환기구 굴)를 채운다."""
    import gyeonggi_wing as W
    L = []
    M = B.MAT
    G, GI = "Exterior_Shell/Detail", "Interior_Shell/Detail"
    WALL_OPS.clear()
    fp = lambda w: face_pt(w[0], w[1], w[3], w[4])
    fy = lambda w: yaw(w[0], w[4])

    def put(name, expr, mat, pts, yaws, grp, node, flat=True):
        L.append(f"{name} = {expr}{' | flat()' if flat else ''} | {M[mat]}")
        L.append(inst_lines(name, pts, yaws, grp, node))

    # 1) 정문 홍예 · 뒤 아치 홍예 — 띠가 이 부피를 파내므로 먼저
    g_ring, g_trim = gate_trim(True)
    put("_gate_ring", g_ring, "archbrick", [(0, -B.H1, 0)], [0], "Exterior_Shell", "EXT_gate_arch")       # v3.11 정문 홍예 = 벽돌
    put("_gate_ring_m", gate_core(), "mortar", [(0, -B.H1, 0)], [0], "Exterior_Shell", "EXT_gate_arch_mortar")   # v3.12 줄눈 모르타르
    put("_gate_trim", g_trim, "stone", [(0, -B.H1, 0)], [0], G, "DET_arch")                               # 이맛돌(돌)
    if FESTOON:
        put("_gate_fest", f"({gate_festoon()[0]} | smooth(angle=60))", "stone", [(0, -B.H1, 0)], [0], G, "DET_festoon", flat=False)   # v3.12 꽃줄(돌, 47425 다시)
    put("_rarch_trim", gate_trim(False)[0], "archbrick", [(0, B.CR + B.H1, 0)], [180], "Exterior_Shell", "EXT_rear_arch")   # 배면도 47427: 꽃줄 없음, 벽돌 홍예
    put("_rarch_m", gate_core(), "mortar", [(0, B.CR + B.H1, 0)], [180], "Exterior_Shell", "EXT_rear_arch_mortar")
    # 쇠살문 경첩 고리(47425 정면 고리 z 1.59–1.66 · 2.53–2.60, 斷面 기둥 고리 같은 높이): 문 옆면에 4 cm 박혀 문짝 바깥 기둥 1 mm 앞까지
    pz = []
    for s_ in (-1, 1):
        for zc in B.GATE_PINTLES[:2]:
            hh = B.GATE_PINTLES[2] / 2
            pz.append(bx(s_ * (B.GATE_W / 2 - B.GATE_HINGE_GAP), s_ * (B.GATE_W / 2 + 0.04), B.GATE_LEAF_Y - 0.015, B.GATE_LEAF_Y + 0.015, zc - hh, zc + hh))
    L.append(f'DET_gate_pintles = {union(pz)} | flat() | {M["iron"]} | group("{G}")')
    # 2) 띠·처마(gyeonggi_wing.belts): 정문·뒤 아치·차양문 자리는 비우고, 몸체 정면 이빨 돌림띠 몸(47430 表側)은 돌 띠와 한 덩어리
    # v3.11: 옛 탑 오목 벽 벽돌 띠(EXT_bay_band, 4.61–4.76)는 꽃줄 가운데 매듭 斷面의 오독 → 없앰. 띠 A(돌)가 탑 오목 벽에도 두른다(47425 正面)
    bay_cut = None
    crs = []
    for s_ in (-1, 1):
        a_, b_ = sorted((s_ * (B.FX1 + B.H1), s_ * (B.WI - B.H1)))
        crs += [bx(a_, b_, -B.H1 - 0.03, -B.H1 + 0.02, 9.00, 9.155),      # 이빨 뒤 바탕
                bx(a_, b_, -B.H1 - 0.12, -B.H1 + 0.02, 9.15, 9.185),      # 이빨 위 쇠시리
                bx(a_, b_, -B.H1 - 0.156, -B.H1 + 0.02, 9.18, 9.305),     # 띠판
                bx(a_, b_, -B.H1 - 0.166, -B.H1 + 0.02, 9.30, 9.335)]     # 윗쇠시리
    door_cuts = [B.door_cut(d) for d in doors if d[6] == "ext"]
    gate_cuts = [B.door_cut(d) for d in doors if d[6] == "gate"] + [B.opening_cut("x", 0.0, B.CR, B.REAR_ARCH, depth=1.2)]
    gate_ops = batch_ops("cut", [("_gate_ring", [(0, -B.H1, 0)], [0]), ("_gate_trim", [(0, -B.H1, 0)], [0]), ("_rarch_trim", [(0, B.CR + B.H1, 0)], [180])])
    # (v3.12 줄눈 모르타르 속은 홍예 윤곽 안 3 mm 이고 홍예 꼭대기 ~4.18 < 띠 A 4.452 → 띠와 닿지 않아 여기 넣지 않음)
    L += W.belts(wins, doors, door_cuts, union(crs), gate_ops, bay_cut, gate_cuts)
    # 3) 날개 정면(47431 角家: 붙임기둥 · 1층 아치 · 2층 돌 · 난간벽 · 받침기둥 · 반원 박공 · 둥근 창) — 두 날개에 회전 없이
    wf = W.wing_front()
    wp = [(s * B.sh(93), B.WF - B.H1, 0.0) for s in (-1, 1)]
    put("_wf_stone", f"({wf['stone']} | add({wf['top']}))", "stone", wp, [0, 0], G, "DET_wingfront_stone")
    put("_wf_brick", wf["brick"], "archbrick", wp, [0, 0], "Exterior_Shell", "EXT_wingfront_arch")
    put("_wf_mortar", wf["brick_core"], "mortar", wp, [0, 0], "Exterior_Shell", "EXT_wingfront_arch_mortar")
    put("_wf_wood", wf["wood"], "frame", wp, [0, 0], G, "DET_wingfront_wood")
    put("_wf_iron", wf["iron"], "iron", wp, [0, 0], G, "DET_wingfront_iron")
    put("_wf_glass", wf["glass"], "glass", wp, [0, 0], G, "DET_wingfront_glass", flat=False)
    put("_wf_dark", wf["dark"], "vent", wp, [0, 0], G, "DET_wingfront_dark")
    # 4) 몸체 정면 칸(v3.10 47430 表側 1:20 다시 판독: 돌띠 줄눈 · 쐐기돌 · 벽돌 부채 19장 · 덮개와 귀) + 이어진 머리 띠. 환기구는 5) 의 새 원형
    btrim, bfan, bcore = bay_front_proto()
    bf = sorted({w[1] for w in wins if w[2] in ("BF1", "BS1")})
    put("_bay_trim", btrim, "stone", [(x, -B.H1, 0) for x in bf], [0] * len(bf), G, "DET_bay_front")
    put("_bay_fan", bfan, "archbrick", [(x, -B.H1, 0) for x in bf], [0] * len(bf), G, "DET_bay_fan")
    put("_bay_fan_m", bcore, "mortar", [(x, -B.H1, 0) for x in bf], [0] * len(bf), G, "DET_bay_fan_mortar")
    put("_hband", head_band(wins), "stone", [(0.0, 0.0, 0.0)], [0], G, "DET_head_band")
    mids = []
    for s in (-1, 1):
        cs = [B.sh(c) for c in B.BAR_F]
        mids += [s * (a + b) / 2 for a, b in zip(cs, cs[1:])] + [s * (cs[0] - B.sh(4))]
    put("_brk", bracket_pair_proto(), "stone", [(x, -B.H1, 0) for x in mids], [0] * len(mids), G, "DET_frieze_bracket")
    put("_dent", dentil_row_proto(), "stone", [(x, -B.H1, 0) for x in bf], [0] * len(bf), G, "DET_frieze_dentils")
    # 5) 배면·옆면·안뜰 창(47430 裏側 · 47426 · 47427 · 47431): 1층 창대 돌(창대 띠 단면), 벽돌 부챗살, 2층 창대 돌, 안뜰 2층 앞 갓 창
    for k in ("R1", "RN", "RS", "WA1", "FA1"):
        sel = [w for w in wins if w[2] == k]
        put(f"_sill_{k}", W.sill_stone(k), "stone", [fp(w) for w in sel], [fy(w) for w in sel], G, f"DET_sill_{k}")
    for k, (zt, ht, n) in FANS.items():
        sel = [w for w in wins if w[2] == k]
        put(f"_fan_{k}", W.fan(B.WTYPE[k], zt, ht, n), "archbrick", [fp(w) for w in sel], [fy(w) for w in sel], "Exterior_Shell", f"EXT_win_arch_{k}")
        put(f"_fan_{k}_m", W.fan(B.WTYPE[k], zt, ht, n, core=True), "mortar", [fp(w) for w in sel], [fy(w) for w in sel], "Exterior_Shell", f"EXT_win_arch_{k}_mortar")
    sel = [w for w in wins if w[2] == "R2"]
    put("_sill_R2", W.stone_sill_2f(), "stone", [fp(w) for w in sel], [fy(w) for w in sel], G, "DET_sill_R2")
    hs, hb, hm = W.hood_window()
    sel = [w for w in wins if w[2] == "RH"]
    put("_rh_stone", hs, "stone", [fp(w) for w in sel], [fy(w) for w in sel], G, "DET_win_RH")
    put("_rh_fan", hb, "archbrick", [fp(w) for w in sel], [fy(w) for w in sel], "Exterior_Shell", "EXT_win_arch_RH")
    put("_rh_fan_m", hm, "mortar", [fp(w) for w in sel], [fy(w) for w in sel], "Exterior_Shell", "EXT_win_arch_RH_mortar")
    # 양옆 방·탑 창(47425, v3.10): FA1 벽돌 고리 + 돌 이맛돌·창대, FL2 돌 창대(머리 벽돌 부채는 위 FANS), C2 는 FANS 만
    sel = [w for w in wins if w[2] == "FA1"]
    fb, fs, fm = fa1_parts(B.WTYPE["FA1"])
    put("_pw_FA1", fs, "stone", [fp(w) for w in sel], [fy(w) for w in sel], G, "DET_win_FA1")
    put("_fa1_ring", fb, "archbrick", [fp(w) for w in sel], [fy(w) for w in sel], "Exterior_Shell", "EXT_win_arch_FA1")
    put("_fa1_ring_m", fm, "mortar", [fp(w) for w in sel], [fy(w) for w in sel], "Exterior_Shell", "EXT_win_arch_FA1_mortar")
    sel = [w for w in wins if w[2] == "FL2"]
    put("_pw_FL2", fl2_trim(B.WTYPE["FL2"]), "stone", [fp(w) for w in sel], [fy(w) for w in sel], G, "DET_win_FL2")
    # 6) 환기구(47430 裏側 · 47431): 벽돌 홍예 · 기단 물매 · 쇠살 · 어두운 속, 굴은 벽에서 판다
    vl, vc = W.vent_lines(wins)
    L += vl
    WALL_OPS.extend(vc)
    # 7) 탑 아래 2층(C2): 붙임기둥 4(받침 · 홈 · 주두) + 창 위 프리즈 + 난간 3 — v3.14 center2f(47425 1:20 다시 판독, 실제 좌표)
    c2 = sorted(w[1] for w in wins if w[2] == "C2")
    c2_stone, c2_bal, c2_cut = center2f(c2)
    put("_cen2f", c2_stone, "stone", [(0, -B.H1, 0)], [0], G, "DET_center_2F")
    put("_bal", c2_bal, "stone", [(0, -B.H1, 0)], [0], G, "DET_balustrade")
    WALL_OPS.extend(f"cut(({c[4:-1]}) | move(0, {f3(-B.H1)}, 0))" for c in c2_cut)       # 창 반자 바닥 → 창대 밑(벽면 = −H1)
    # 8) 안뜰 차양문(47426 表入口 1:20 · 47427): 단·소매벽(돌) · 차양(나무·슬레이트·함석). 문틀·유리·문짝은 doors_and_leaves
    for tag, idx in (("rear", (0, 1)), ("front", (2,))):
        _, _, zs, n, lat0, pan = B.EXT_DOORS[idx[0]]
        cd = W.canopy_door(zs, n, lat0, pan)
        pts = [face_pt("y", B.EXT_DOORS[i][1], B.EXT_DOORS[i][0] * B.WI, -B.EXT_DOORS[i][0]) for i in idx]
        ys = [yaw("y", -B.EXT_DOORS[i][0]) for i in idx]
        put(f"_cd_{tag}_stone", cd["stone"], "stone", pts, ys, "Exterior_Shell", f"EXT_steps_canopy_{tag}")
        put(f"_cd_{tag}_wood", cd["wood"], "cornice", pts, ys, G, f"DET_canopy_{tag}_wood")
        put(f"_cd_{tag}_slate", cd["slate"], "slate", pts, ys, G, f"DET_canopy_{tag}_slate")
        put(f"_cd_{tag}_metal", cd["metal"], "zinc", pts, ys, G, f"DET_canopy_{tag}_metal")
    # 9) 탑
    body, troof, ttrim, tsash, tglass, tarch, tmort = tower_parts()
    L += [f"_g_ttrim = {ttrim}", f"_g_tarch = {tarch}", f"_g_tower = (({body}) | cut(_g_ttrim)) | cut(_g_tarch)",   # v3.6g: 탑 몸에서 장식 부피를 파냄
          f'EXT_tower = _g_tower | flat() | {M["brick"]} | group("Exterior_Shell")',
          f'EXT_tower_arch = _g_tarch | flat() | {M["archbrick"]} | group("Exterior_Shell")',     # v3.11 부채꼴 창 홍예 · 굴뚝 덮개(벽돌 쐐기)
          f'EXT_tower_arch_mortar = {tmort} | flat() | {M["mortar"]} | group("Exterior_Shell")',   # v3.12 줄눈 모르타르
          f'EXT_tower_roof = {troof} | flat() | {M["zinc"]} | group("Exterior_Shell")',
          f'EXT_tower_trim = _g_ttrim | flat() | {M["stone"]} | group("{G}")',
          f'WIN_tower_frame = {tsash} | flat() | {M["frame"]} | group("Openings/Windows")',
          f'WIN_tower_glass = {tglass} | {M["glass"]} | group("Openings/Windows")']
    # 10) 둥근 지붕창(양옆 방) + 양옆 방 앞 난간벽(47425)
    db, dt, dg, dgl = round_dormer_proto()
    L += [f"_rd_trim = {dt} | flat() | {M['stone']}", f"_rd_grille = {dg} | flat() | {M['iron']}",
          f"_rd_glass = {dgl} | flat() | {M['glass']}"]
    yw = round(B.FF - B.H1, 3)                                         # −1.139: box() 는 3자리라 윤곽(4자리)과 0.1 mm 어긋나 끝면에 실틈 겹침이 났다
    rp = [(s * B.sh(14.85), yw, 0) for s in (-1, 1)]                   # 얼굴 = 양옆 방 난간벽 면(47425)
    par = []
    for s_ in (-1, 1):
        xd = B.sh(14.85)
        for (a_, b_), (c_, d_) in (((2.72, xd - 0.75), (2.765, xd - 0.88)), ((xd + 0.75, B.FX1 + B.H1), (xd + 0.88, B.FX1 + B.H1))):
            x0, x1 = sorted((s_ * a_, s_ * b_))                  # 아래(지붕창 밑동 ±0.76 에 붙음)
            u0, u1 = sorted((s_ * c_, s_ * d_))                  # 위(지붕창 몸 ±0.89 에 붙음)
            x0b, x1b = (x0, x1 - 0.02) if s_ > 0 and x1 >= B.FX1 + B.H1 - 1e-6 else ((x0 + 0.02, x1) if s_ < 0 and x0 <= -(B.FX1 + B.H1) + 1e-6 else (x0, x1))
            par += [bx(x0b, x1b, yw - 0.10, yw + 0.32, B.Z_CORN - B.DZ_G - 0.07, 10.23), bx(x0, x1, yw, yw + 0.32, 10.16, 10.51),
                    bx(u0, u1, yw, yw + 0.32, 10.49, 10.64),
                    bx(u0, u1, yw - 0.09, yw + 0.36, 10.62, 10.75), bx(u0, u1, yw - 0.03, yw + 0.32, 10.74, 10.87)]
            prof = Polygon([(yw - 0.10, 10.23)] + [(yw - 0.10 + 0.10 * (1 - math.cos(math.pi / 2 * i / 6)), 10.23 + 0.13 * math.sin(math.pi / 2 * i / 6)) for i in range(1, 7)] + [(yw + 0.05, 10.36), (yw + 0.05, 10.23)])
            par.append(f"(extrude2d({[(round(y, 4), round(z, 4)) for y, z in prof.exterior.coords[:-1]]}, {f3(x0)}, {f3(x1)}) | rot(90, 0, 90))")
        xa, xb_ = sorted((s_ * (B.FX1 + B.H1 - 0.32), s_ * (B.FX1 + B.H1)))
        par.append(bx(xa, xb_, yw + 0.005, yw + 0.6, B.Z_CORN - B.DZ_G + 0.01, 10.87))   # 처마 윗면 + 1 cm, 앞면은 판보다 5 mm 뒤
    L.append(f"_g_parapet = ({union(par)} | move(0, 0, {f3(B.DZ_G)}))")   # v3.6: 47425 +0.199
    L.append(f'DET_flank_parapet = _g_parapet | flat() | {M["stone"]} | group("{G}")')
    # v3.16 난간벽 뒤 홈통(사용자 지적 「패디먼트 뒤 벽돌과 지붕이 이어지는 부분」): 옛 flank 모임지붕을 걷어 내자 난간벽 뒷면(−0.82)과
    #   몸체 처마(−0.50) 사이에 벽돌 벽 윗면(10.05)이 실처럼 드러남. 47432 돌출부 안선(py 439 ≈ Y −0.65)까지 = 난간벽 뒤 평평한 홈통 자리 → 아연 판.
    #   Y: 난간벽 속 1 cm ~ 처마 밑 5 cm(지붕 밑에 묻힘), Z 10.04–10.065(벽 윗면을 덮고, 지붕창 밑 10.069 와 4 mm 띄움),
    #   X: 탑 옆벽(±3.015) 속 1.5 cm ~ 바깥 되돌림(FX1+H1−0.32) 속 1 cm.
    # v3.17: 바깥 끝을 되돌림 속(5.96)에서 바깥벽 면 6 mm 안(6.285)까지 — 되돌림 뒤끝(−0.539)과 처마(−0.50) 사이 벽 윗면 4 cm 도 덮음(레이캐스트 확인).
    gut = [bx(*sorted((s_ * 3.0, s_ * (B.FX1 + B.H1 - 0.006))), round(B.FF - B.H1 + 0.31, 3), -B.E + 0.05, 10.04, 10.065) for s_ in (-1, 1)]
    L.append(f'DET_flank_gutter = {union(gut)} | flat() | {M["zinc"]} | group("{G}")')
    for nm in ("trim", "grille", "glass"):                              # v3.15: 뒤 벽돌 상자(body) 없앰 — 돌 덩이가 trim 에 들어감
        L.append(inst_lines(f"_rd_{nm}", rp, [0, 0], G, f"DET_round_dormer_{nm}"))
    # 11) 작은 눈썹창(47430 表側 1:20): 처마 끝에서 물매 따라 1.40. 몸체 앞 4×2 · 뒤 3×2(47432 · 47427, 몸체 단계에서 다시),
    #     날개 바깥 Y 15.75 · 9.98 · 3.58, 안뜰 17.28 · 10.93(47432 屋根伏 · 47427 左側面 · 우측 내면)
    sl, wd, dk, mt = W.brow_vent()
    zb_ = B.Z_CORN + B.PITCH * W.BROW_D
    bp_, by_ = [], []
    for s in (-1, 1):
        for x in (8.4, 13.1, 17.8, 22.3):
            bp_.append((s * x, -B.E + W.BROW_D, zb_)); by_.append(0)
        for x in (7.9, 13.7, 19.4):
            bp_.append((s * x, B.BR + B.E - W.BROW_D, zb_)); by_.append(180)
        for y in (15.75, 9.98, 3.58):
            bp_.append((s * (B.WO + B.E - W.BROW_D), y, zb_)); by_.append(270 if s < 0 else 90)
        for y in (17.28, 10.93):
            bp_.append((s * (B.WI - B.E + W.BROW_D), y, zb_)); by_.append(90 if s < 0 else 270)
    for part, e, mat in (("slate", sl, "slate"), ("wood", wd, "cornice"), ("dark", dk, "vent"), ("metal", mt, "zinc")):
        put(f"_brow_{part}", e, mat, bp_, by_, G, f"DET_brow_vent_{part}")
    # 12) 굴뚝: 몸 .92 네모(47421 · 47430), 머리 = 반원 벽돌 덮개 + 돌 띠 둘(47430 煙突頭部), 덮개 밑 13.915 · 모서리 13.475(v3.9)
    hood, bands, hcore = W.chimney_head()
    shafts = [bx(x - W.CH_H, x + W.CH_H, y - W.CH_H, y + W.CH_H, B.roof_z(x, y) - 0.4, zb - 0.03) for x, y, zb in B.STACKS]
    sx, sy, sz = B.STACK_E
    shafts.append(small_chimney())                                     # v3.16 중앙 뒤 작은 굴뚝 몸(47421 · 47432), 머리는 공용(아래)
    L.append(f"_g_chimneys = {union(shafts)}")
    L.append(f'EXT_chimneys = _g_chimneys | flat() | {M["brick"]} | group("Exterior_Shell")')
    hp = [(x, y, zb) for x, y, zb in B.STACKS]
    put("_ch_hood", hood, "archbrick", hp, [0] * len(hp), "Exterior_Shell", "EXT_chimney_hood")
    put("_ch_hood_m", hcore, "mortar", hp, [0] * len(hp), "Exterior_Shell", "EXT_chimney_hood_mortar")
    put("_ch_band", bands, "stone", hp, [0] * len(hp), G, "DET_chimney_band")
    sh_, sb_, sc_ = W.chimney_head(**SCH_HEAD)                         # v3.16 중앙 뒤 작은 굴뚝 머리 = 47430 공용 머리, 축 X(47427 背面 덮개 옆모습)
    spt = [(sx, sy, SCH_ZB)]
    put("_sch_hood", sh_, "archbrick", spt, [90], "Exterior_Shell", "EXT_chimney_hood_s")
    put("_sch_hood_m", sc_, "mortar", spt, [90], "Exterior_Shell", "EXT_chimney_hood_s_mortar")
    put("_sch_band", sb_, "stone", spt, [90], G, "DET_chimney_band_s")
    # 13) 날개 뒷벽 연도(47427 背面·左側面 · 47432): 몸(벽돌, 세로 홈 둘) + 머리(덮개 축 X)
    L.append(f"_g_flues = {union([W.rear_flue(s * B.sh(93)) for s in (-1, 1)])}")
    L.append(f'EXT_rear_flues = _g_flues | flat() | {M["brick"]} | group("Exterior_Shell")')
    fh, fb, fcore = W.chimney_head(**W.FL_HEAD)
    fpt = [(s * B.sh(93), W.FLUE_YC, W.FL_Z) for s in (-1, 1)]
    put("_fl_hood", fh, "archbrick", fpt, [90, 90], "Exterior_Shell", "EXT_rear_flue_hood")
    put("_fl_hood_m", fcore, "mortar", fpt, [90, 90], "Exterior_Shell", "EXT_rear_flue_hood_mortar")
    put("_fl_band", fb, "stone", fpt, [90, 90], G, "DET_rear_flue_band")
    # 14) 용마루·내림마루(47430 斷面): 굴뚝 자리는 끊음(굴뚝 몸보다 2 cm 안)
    rc = [bx(x - W.CH_H + 0.02, x + W.CH_H - 0.02, y - W.CH_H + 0.02, y + W.CH_H - 0.02, B.roof_z(x, y) - 0.4, zb) for x, y, zb in B.STACKS]
    rc.append(bx(sx - SCH_HX + 0.02, sx + SCH_HX - 0.02, sy - SCH_HY + 0.02, sy + SCH_HY - 0.02, B.roof_z(sx, sy) - 0.6, SCH_ZB))
    L.append(f'EXT_ridges = ({union(W.ridge_lines())}) | cut({union(rc)}) | cut({union(B.wing_roof_cut(0.005))}) | flat() | {M["zinc"]} | group("{G}")')
    # 15) 중앙 통로 → 1층 복도 문(47438): 받침돌·이맛돌·문 아래 양옆 돌 · 벽돌 홍예 · 돌단 3
    pst_, pbr_, pstep_, pmort_ = passage_door_trim()
    pp = passage_places()
    ppt, pyw = [p for p, _ in pp], [y for _, y in pp]
    put("_pd_stone", pst_, "stone", ppt, pyw, GI, "INT_passage_door_stone")
    put("_pd_arch", pbr_, "archbrick", ppt, pyw, GI, "INT_passage_door_arch")
    put("_pd_arch_m", pmort_, "mortar", ppt, pyw, GI, "INT_passage_door_arch_mortar")
    put("_pd_steps", pstep_, "stone", ppt, pyw, GI, "INT_passage_steps")
    return L


# ---------------- 계단 난간·측판·보(계단상세 47428: 1디딤판 1동자, 세로홈 엄지기둥, 측판 側桁) ----------------
RAIL_H = 0.80                      # 47428: 손스침 중심 높이 ~0.77–0.80 m
BAL_PROFILE = [(0.032, 0), (0.032, 0.05), (0.020, 0.09), (0.044, 0.24), (0.042, 0.34), (0.022, 0.56),
               (0.026, 0.62), (0.018, 0.67), (0.030, 0.72), (0.030, 0.76), (0, 0.76)]


def baluster_proto(h):
    """돌린 동자(47428: 하부 배부른 항아리형 + 상부 테이퍼 + 목링 + 나팔머리)."""
    k = h / 0.76
    return "revolve([" + ", ".join(f"({r}, {f3(z * k)})" for r, z in BAL_PROFILE) + "], segs=12)"


def stair_rail_layout():
    """난간 배치(데이터만): 손스침 선·동자(디딤판당 1개, 47428)·엄지기둥. 검사(check_stair_rails)와 모델이 같은 값을 쓴다."""
    rails, bals, posts = [], [], []
    for p0, p1 in B.BALUS:
        if abs(p0[2] - p1[2]) < 1e-6:                               # 수평
            z = p0[2]
            rails.append(((p0[0], p0[1], z + RAIL_H), (p1[0], p1[1], z + RAIL_H), "top"))
            rails.append(((p0[0], p0[1], z + 0.04), (p1[0], p1[1], z + 0.04), "bottom"))
            n = max(2, int(math.dist(p0[:2], p1[:2]) / 0.22))
            for i in range(1, n):
                t = i / n
                bals.append(((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, z), RAIL_H))
            posts += [(p0, z + RAIL_H), (p1, z + RAIL_H)]
        else:                                                         # 계단
            lo, hi = (p0, p1) if p0[2] < p1[2] else (p1, p0)
            ntr = round((hi[2] - lo[2]) / B.RISE) - 1                 # 디딤판 수(flight 와 같음: 아래 11, 위 10)
            r0, r1 = lo[2] + B.RISE + RAIL_H, hi[2] + RAIL_H
            rails.append(((lo[0], lo[1], r0), (hi[0], hi[1], r1), "top"))
            for i in range(ntr):
                f = 0.5                                               # 47428: 디딤판당 동자 1개
                t = (i + f) / ntr
                bals.append(((lo[0] + (hi[0] - lo[0]) * t, lo[1] + (hi[1] - lo[1]) * t, lo[2] + B.RISE * (i + 1)), RAIL_H + B.RISE * f))
            posts += [(p, rz) for p, rz in ((lo, r0), (hi, r1)) if abs(p[2] - B.Z_LAND) > 1e-6]   # 계단참 쪽 끝은 U자 손스침으로 이어짐
    # 계단참 U자 손스침(47428 平面·斷面): 아래 계단 손스침 끝(참+RAIL_H) → 반원 → 위 계단 손스침 시작(참+RISE+RAIL_H)
    za, zb = B.Z_LAND + RAIL_H, B.Z_LAND + B.RISE + RAIL_H
    for a2, b2, nv in B.GOOSE:
        cx, cy = (a2[0] + b2[0]) / 2, (a2[1] + b2[1]) / 2
        r = math.dist(a2, b2) / 2
        ex, ey = (a2[0] - cx) / r, (a2[1] - cy) / r
        n_seg = 10
        pts = []
        for i in range(n_seg + 1):
            th = math.pi * i / n_seg
            pts.append((cx + r * (math.cos(th) * ex + math.sin(th) * nv[0]),
                        cy + r * (math.cos(th) * ey + math.sin(th) * nv[1]), za + (zb - za) * i / n_seg))
        pts[0], pts[-1] = (a2[0], a2[1], za), (b2[0], b2[1], zb)
        rails += [(pts[i], pts[i + 1], "top") for i in range(n_seg)]
        apex = pts[n_seg // 2]
        bals.append(((apex[0], apex[1], B.Z_LAND), apex[2] - B.Z_LAND))                 # 반원 꼭지 동자 1개(계단참 위)
    uniq = []                                                       # 같은 자리 엄지기둥은 하나(손스침 높이 중 큰 값)
    for p, rz in posts:                                             # v3.6g: 평면 거리로(높이만 다른 두 기둥이 1 cm 어긋나 겹쳤음)
        for q in uniq:
            if math.dist(p[:2], q[0][:2]) < 0.05 and abs(p[2] - q[0][2]) < 0.5:
                if p[2] < q[0][2]:
                    q[0] = p
                q[1] = max(q[1], rz); break
        else:
            uniq.append([p, rz])
    return rails, bals, uniq


def stair_details():
    L = []
    M = B.MAT
    G = "Interior_Shell/StairRail"
    rails, bals, posts = stair_rail_layout()
    hs = sorted({round(h, 3) for _, h in bals})
    for k, h in enumerate(hs):
        L.append(f"_baluster{k} = {baluster_proto(h + 0.01)} | flat() | {M['stairwood']}")    # +1 cm: 손스침 속으로
        pts = [p for p, hh in bals if round(hh, 3) == h]
        L.append(inst_lines(f"_baluster{k}", [(x, y, z - 0.01) for x, y, z in pts], [0] * len(pts), G, f"STAIR_baluster{k}"))
    # 엄지기둥(47428): 사각 몸체(3줄 세로홈) + 목링 + 박공 갓 + 둥근 목 + 구슬 꼭지(擬宝珠)
    tops = sorted({round(rz - p[2] + 0.08, 3) for p, rz in posts})
    for k, ht in enumerate(tops):
        shaft = bx(-0.07, 0.07, -0.07, 0.07, 0.0, ht + 0.02)
        if ht > 0.36:
            grooves = []
            for d in (-0.036, 0.0, 0.036):
                grooves.append(bx(d - 0.008, d + 0.008, -0.08, 0.08, 0.24, ht - 0.04))
                grooves.append(bx(-0.08, 0.08, d - 0.008, d + 0.008, 0.24, ht - 0.04))
            # 바깥 1cm만 파서 안쪽 코어는 남김 (관통 회피)
            core = bx(-0.055, 0.055, -0.055, 0.055, 0.22, ht - 0.02)
            shaft = f"(({shaft} | cut({union(grooves)})) | add({core}))"
        cap = [shaft,
               bx(-0.082, 0.082, -0.082, 0.082, ht - 0.01, ht + 0.03),
               bx(-0.090, 0.090, -0.090, 0.090, ht + 0.02, ht + 0.07),
               bx(-0.068, 0.068, -0.068, 0.068, ht + 0.06, ht + 0.10),
               f"cyl(0.036, 0.04, segs=12, at=(0, 0, {f3(ht + 0.115)}))",
               f"sphere(0.072, segs=16, at=(0, 0, {f3(ht + 0.18)}))"]
        L.append(f"_newel{k} = {union(cap)} | flat() | {M['stairwood']}")
        pts = [p for p, rz in posts if round(rz - p[2] + 0.08, 3) == ht]
        L.append(inst_lines(f"_newel{k}", [(x, y, z - 0.02) for x, y, z in pts], [0] * len(pts), G, f"STAIR_newel{k}"))
    za, zb = B.Z_LAND + RAIL_H - 1e-6, B.Z_LAND + B.RISE + RAIL_H + 1e-6
    def is_turn(a, b):                                               # 계단참 U자 조각: 두 끝이 모두 참 손스침 높이 사이
        return za <= a[2] <= zb and za <= b[2] <= zb
    def tube_of(a, b, kind):
        return f"tube([({f3(a[0])}, {f3(a[1])}, {f3(a[2])}), ({f3(b[0])}, {f3(b[1])}, {f3(b[2])})], r={0.035 if kind == 'top' else 0.03})"
    tubes = [tube_of(a, b, kind) for a, b, kind in rails if not is_turn(a, b)]
    L.append(f'INT_handrails = {union(tubes)} | flat() | {M["stairwood"]} | group("{G}")')
    # U자 손스침은 따로 한 부품: 곧은 손스침과 끝에서 접선이 같아 옆면이 한 평면에 겹치므로(합치면 비다양체) 겹쳐 두기만 한다
    turn = []
    for a2, b2, _ in B.GOOSE:
        seg = [(a, b) for a, b, kind in rails if kind == "top" and is_turn(a, b)
               and min(math.dist(a[:2], a2), math.dist(a[:2], b2), math.dist(b[:2], a2), math.dist(b[:2], b2)) < 0.25]
        pts = [seg[0][0]] + [b for _, b in seg]
        turn.append("tube([" + ", ".join(f"({f3(p[0])}, {f3(p[1])}, {f3(p[2])})" for p in pts) + "], r=0.035)")
    if turn:
        L.append(f'INT_handrail_turns = {union(turn)} | flat() | {M["stairwood"]} | group("{G}")')
    # 닫힌 계단 옆판(側桁, 47428): 경사 난간 선 바로 아래 계단코~측판 아랫선까지 판재 + 2층 우물 보 장식띠
    str_parts = []
    for p0, p1 in B.BALUS:
        if abs(p0[2] - p1[2]) < 1e-6:
            if abs(p0[2] - B.Z_2F) < 0.05:
                x0, x1 = min(p0[0], p1[0]), max(p0[0], p1[0])
                y0, y1 = min(p0[1], p1[1]), max(p0[1], p1[1])
                str_parts.append(bx(x0 - 0.04, x1 + 0.04, y0 - 0.04, y1 + 0.04, B.Z_2F - 0.14, B.Z_2F + 0.01))
            continue
        lo, hi = (p0, p1) if p0[2] < p1[2] else (p1, p0)
        dx, dy = hi[0] - lo[0], hi[1] - lo[1]
        L_ = math.hypot(dx, dy)
        deg = math.degrees(math.atan2(dy, dx))
        z0, z1 = lo[2], hi[2]
        poly = [(0.0, z0 - 0.14), (L_, z1 - B.RISE - 0.12), (L_, z1 + 0.14), (0.0, z0 + B.RISE + 0.14)]
        sb = f"(({vslab(Polygon(poly), -0.048, 0.015)}) | rot(0, 0, {f3(deg)}) | move({f3(lo[0])}, {f3(lo[1])}, 0))"
        str_parts.append(sb)
    if str_parts:
        L.append(f'INT_stair_stringers = {union(str_parts)} | flat() | {M["stairwood"]} | group("{G}")')
    # 위 계단 경사 밑면 널판(47428 斷面: 계단참→2층 계단 밑이 경사선, 正面: 세로 널판으로 보임)
    sof = []
    for along, u0, u1, v0, v1, z0, n, zclip in B.SOFFITS:
        run = (u1 - u0) / (n - 1)
        d = 1.0 if u1 > u0 else -1.0
        def zl(u):                                                   # 밑면 윗선(디딤판 덩어리 밑선과 같은 기울기)
            return z0 - B.SOFFIT_T + B.RISE * (u - u0) / run
        ua, ub = u0 - 0.02 * d, u1 + 0.015 * d                       # 위 끝은 2층 바닥판 속 1.5 cm(계단 끝면과 같은 평면 방지, v3.9 QA)
        poly = [(ua, zl(ua)), (ub, zl(ub)), (ub, zl(ub) - B.SOFFIT_BOARD), (ua, zl(ua) - B.SOFFIT_BOARD)]
        if zclip is not None:                                        # v3.13: 바닥 · 참 보 밑으로 내려가지 않게 자름(밑면 = 바닥 속 2 cm / 보 밑 3 mm 위)
            pc = Polygon(poly).intersection(sbox(min(ua, ub) - 1.0, zclip, max(ua, ub) + 1.0, 99.0))
            poly = [tuple(q) for q in pc.exterior.coords[:-1]]
        va, vb = sorted((v0, v1))
        e_ = 0.0045                                                  # 옆면: 옆판(側桁) 바깥면(v ∓ .002)과 겹치지 않게 그 속으로
        if along == "x":
            sof.append(vslab(Polygon(poly), va + e_, vb - e_))
        else:                                                        # u = Y: 로컬 x=u, 로컬 y=-v 로 만들고 Z 90° 회전
            sof.append(f"(({vslab(Polygon(poly), -vb + e_, -va - e_)}) | rot(0, 0, 90))")
    if sof:
        L.append(f'INT_stair_soffits = {union(sof)} | flat() | {M["stairwood"]} | group("{G}")')
    return L


# ---------------- 실내 상세 (47426 受付口·宿直室·支拂口·應接室 · 47429 大臣室/次官室 · 47430 복도 아치) ----------------
CARCH = ((3.60, 0.793), (7.89, 0.843))     # 복도 아치(47430): 1층 시작 3.60 · 꼭대기 4.39, 2층 7.89 · 8.74 (반지름)
CARCH_BASE = 0.22                            # 기둥 밑돌 = 걸레받이 윗선(1.15 / 5.49 → 마루에서 .22)


def _carch_proto(w, h_tot, spr, r, base=CARCH_BASE, hd=0.14, e=0.0):
    """복도 반원 플라스터 아치(47430·47428). 원점 = 복도 중심, 바닥 Z=0. r = 아치 반지름(기둥 안면), spr = 시작 높이(마루에서), hd = 벽 두께의 반,
    e = 높이 비킴(모서리에서 만나는 두 아치의 밑돌 · 이맛돌 면이 겹치지 않게, v3.18)."""
    hw = w / 2
    pts = [(-hw, -e), (-hw, h_tot), (hw, h_tot), (hw, -e), (r, -e), (r, spr)]
    pts += [(r * math.cos(math.pi * i / 24), spr + r * math.sin(math.pi * i / 24)) for i in range(1, 24)]
    pts += [(-r, spr), (-r, -e)]
    arch_ring = outline(2 * r + 0.22, spr, spr, "arch").difference(outline(2 * r - 0.01, spr - 0.02, spr, "arch"))
    parts = [vslab(Polygon(pts), -hd, hd), vslab(translate(arch_ring, 0, e), -hd - 0.03, hd + 0.03)]
    for s in (-1, 1):
        parts.append(bx(*sorted((s * (r - 0.03), s * (hw + 0.01))), -hd - 0.03, hd + 0.03, spr - 0.12 - e, spr + e))
        parts.append(bx(*sorted((s * r, s * (hw + 0.01))), -hd - 0.02, hd + 0.02, -e, base + e))
    return union(parts)


def _rosette_proto(r_out, n_petals):
    """천장 중심 장식(47426 1:20). 원점 = 천장 중앙 Z=0, 아래(-Z)로 돌출."""
    parts = [f"cyl({f3(r_out)}, 0.035, segs=36, at=(0, 0, -0.015))",
             f"(torus({f3(r_out * 0.90)}, 0.025, segs=32) | move(0, 0, -0.035))",
             f"(torus({f3(r_out * 0.42)}, 0.020, segs=24) | move(0, 0, -0.042))",
             f"cyl({f3(r_out * 0.22)}, 0.055, segs=24, at=(0, 0, -0.035))"]
    for i in range(n_petals):
        ang = 2 * math.pi * i / n_petals
        cx, cy = r_out * 0.65 * math.cos(ang), r_out * 0.65 * math.sin(ang)
        parts.append(f"(cyl({f3(r_out * 0.16)}, 0.030, segs=12, at=({f3(cx)}, {f3(cy)}, -0.032)))")
    return union(parts)


def _segments(u0, u1, holes):
    """구간 [u0, u1] 에서 holes [(a, b), ...] 를 뺀 연속 구간 리스트."""
    spans = [(u0, u1)]
    for h0, h1 in holes:
        lo, hi = min(h0, h1), max(h0, h1)
        nxt = []
        for a, b in spans:
            if hi <= a or lo >= b:
                nxt.append((a, b))
            else:
                if a < lo: nxt.append((a, lo))
                if b > hi: nxt.append((hi, b))
        spans = nxt
    return [(a, b) for a, b in spans if b - a > 0.08]


def interior_details():
    L = []
    M = B.MAT
    G = "Interior_Shell/Detail"

    # 1) 복도 반원 플라스터 아치(모양 47430). 자리 = 47421 평면의 두꺼운 벽 점선 개구:
    #    v3.18 (재점검 2026-12-22) 몸체 ↔ 날개 벽(x 384–391 · 1096–1103 px, 1·2층), 날개 복도 ↔ 계단실 벽(y 751–757 px, 1·2층), 2층 통로벽(x 702–709 · 783–790 px).
    #    옛 자리 가운데 중앙 계단 옆(px 657 · 840) 4곳은 평면에 점선도 벽도 없고 47428 正面에도 없어 지웠고, 빠져 있던 날개 4곳 · 2층 통로벽 2곳을 넣었다. 두께 = 그 벽 두께(면에서 12 mm 안).
    c1, c2 = B.room_rect((362, 703, 758, 785), "1F"), B.room_rect((362, 1133, 759, 787), "2F")
    x2 = B.WI - B.H1 + B.T2 / 2                       # 2층 벽(1½B, 바깥면 수직)의 두께 가운데
    for fl, zf, zc, (spr, rad), cy, tw, xs in (("1F", B.Z_1F, B.Z_1C, CARCH[0], c1, B.T1, B.WI), ("2F", B.Z_2F, B.Z_2C, CARCH[1], c2, B.T2, x2)):
        L.append(f"_carch{fl[0]} = {_carch_proto(cy[3] - cy[2] + 0.04, zc - zf + 0.02, spr - zf, rad, hd=tw / 2 - 0.012)} | flat() | {M['plaster']}")
        yc = (cy[2] + cy[3]) / 2
        L.append(inst_lines(f"_carch{fl[0]}", [(-xs, yc, zf), (xs, yc, zf)], [90, 90], G, f"INT_corridor_arch_{fl}"))
        rl = B.room_rect((363, 388, 679, 856), "1F") if fl == "1F" else B.room_rect((363, 388, 631, 860), "2F")
        rr = B.room_rect((1106, 1131, 627.4, 882), "1F") if fl == "1F" else B.room_rect((1106, 1131, 682.4, 860), "2F")
        yw = B.BR + B.H1 - tw / 2
        L.append(f"_carchw{fl[0]} = {_carch_proto(rl[1] - rl[0] + 0.05, zc - zf + 0.02, spr - zf, rad, hd=tw / 2 - 0.012, e=0.004)} | flat() | {M['plaster']}")
        L.append(inst_lines(f"_carchw{fl[0]}", [((rl[0] + rl[1]) / 2, yw, zf), ((rr[0] + rr[1]) / 2, yw, zf)], [0, 0], G, f"INT_corridor_arch_wing_{fl}"))
    L.append(f"_carcht = {_carch_proto(c2[3] - c2[2] + 0.04, B.Z_2C - B.Z_2F + 0.02, CARCH[1][0] - B.Z_2F, CARCH[1][1], hd=B.TP / 2 - 0.012)} | flat() | {M['plaster']}")
    L.append(inst_lines("_carcht", [(-B.FX0, (c2[2] + c2[3]) / 2, B.Z_2F), (B.FX0, (c2[2] + c2[3]) / 2, B.Z_2F)], [90, 90], G, "INT_corridor_arch_tower_2F"))

    # 2) 47426 창구(v3.9): 受付口(통로 서벽) · 宿直室 창(통로 동벽, 상세 없음 → 같은 꼴 __EST) · 支拂口(土間 옆 칸막이 전체)
    uw, ug, uf, ufm = uk_window()
    xp, _, yu = uk_faces()
    upt, uyw = [(-xp, yu, 0.0), (xp, yu, 0.0)], [90, 270]
    L += [f"_uk_wood = {uw} | flat() | {M['doorframe']}", f"_uk_glass = {ug} | {M['glass']}", f"_uk_fan = {uf} | flat() | {M['archbrick']}",
          f"_uk_fan_m = {ufm} | flat() | {M['mortar']}",
          inst_lines("_uk_wood", upt, uyw, G, "INT_counter_window_wood"), inst_lines("_uk_glass", upt, uyw, G, "INT_counter_window_glass"),
          inst_lines("_uk_fan", upt, uyw, G, "INT_counter_window_arch"), inst_lines("_uk_fan_m", upt, uyw, G, "INT_counter_window_arch_mortar")]
    sw, sg = shc_screen()
    L.append(f'INT_counters_wood = {sw} | flat() | {M["doorframe"]} | group("{G}")')
    L.append(f'INT_counters_glass = {sg} | {M["glass"]} | group("{G}")')

    dw, dg = duty_window()
    L.append(f'INT_duty_window_wood = {dw} | flat() | {M["doorframe"]} | group("{G}")')
    L.append(f'INT_duty_window_glass = {dg} | {M["glass"]} | group("{G}")')

    # 3) 47429 大臣室·次官室 실내 장식 (요벽판 腰羽目 · 걸레받이 · 프리즈/코니스 · 연통구/청소구 · 오버도어)
    mw, ms, mi = [], [], []
    z2, zc2 = B.Z_2F, B.Z_2C
    # 벽면은 INT_structure 와 같은 B.room_rect(외벽 안쪽 면에 맞춘 값)에서 잡는다 — 평면 픽셀 Y2(857)=.334 는 실제 벽면 .115 와 22 cm 어긋남(v3.9 QA)
    _r1, _r2 = B.room_rect((395, 504, 790.3, 857), "2F"), B.room_rect((507, 600, 790.3, 857), "2F")
    assert abs(_r1[2] - _r2[2]) < 1e-6 and abs(_r1[3] - _r2[3]) < 1e-6
    y_bot, y_top = _r1[2] + 0.005, _r1[3] - 0.005
    # 두 방: (x0, x1, 문 X구간 리스트, 남창 X 리스트)
    min_rooms = [
        (_r1[0] + 0.005, _r1[1] - 0.005, [(B.X(407), B.X(422)), (B.X(481.7), B.X(496.7))], [B.sh(-75.8), B.sh(-67.7), B.sh(-59.7)]),
        (_r2[0] + 0.005, _r2[1] - 0.005, [(B.X(518), B.X(533)), (B.X(573), B.X(588))], [B.sh(-51.8), B.sh(-43.8), B.sh(-35.8)]),
    ]
    bf2 = B.WTYPE["BF2"]
    zf0 = z2 - 0.005                                   # 걸레받이 밑은 바닥 속 5 mm(벽 밑면 · 바닥면과 같은 평면 방지, v3.9 QA)
    for rx0, rx1, ndoors, wxs in min_rooms:
        # 남쪽 외벽(y=y_bot, +Y 방쪽) & 북쪽 복도벽(y=y_top, -Y 방쪽)
        w_holes = [(wx - bf2["w"] / 2 - 0.06, wx + bf2["w"] / 2 + 0.06) for wx in wxs]
        d_holes = [(dx0 - 0.06, dx1 + 0.06) for dx0, dx1 in ndoors]
        for a, b in _segments(rx0, rx1, d_holes):
            mw += [bx(a, b, y_top - 0.015, y_top + 0.01, z2 + 0.26, z2 + 1.34),         # 요벽 바탕 널판
                   bx(a, b, y_top - 0.025, y_top + 0.01, zf0, z2 + 0.28),
                   bx(a, b, y_top - 0.028, y_top + 0.01, z2 + 0.94, z2 + 1.00),
                   bx(a, b, y_top - 0.034, y_top + 0.01, z2 + 1.32, z2 + 1.38)]
            n_st = max(1, round((b - a) / 0.40))
            for i in range(n_st + 1):
                xs_w = a + (b - a) * i / n_st
                mw.append(bx(max(a, xs_w - 0.025), min(b, xs_w + 0.025), y_top - 0.022, y_top + 0.01, z2 + 0.27, z2 + 1.33))   # 앞면은 걸레받이(.025)보다 3 mm 뒤(1 mm 면 사이 실오라기 방지)
        mw.append(bx(rx0, rx1, y_top - 0.04, y_top + 0.01, zc2 - 0.30, zc2))                   # 북벽 상부 프리즈·코니스
        for a, b in _segments(rx0, rx1, w_holes):
            mw += [bx(a, b, y_bot - 0.01, y_bot + 0.015, z2 + 0.26, z2 + 1.34),         # 남벽 창 사이 요벽 바탕 널판
                   bx(a, b, y_bot - 0.01, y_bot + 0.025, zf0, z2 + 0.28),
                   bx(a, b, y_bot - 0.01, y_bot + 0.028, z2 + 0.94, z2 + 1.00),
                   bx(a, b, y_bot - 0.01, y_bot + 0.034, z2 + 1.32, z2 + 1.38)]
            n_st = max(1, round((b - a) / 0.40))
            for i in range(n_st + 1):
                xs_w = a + (b - a) * i / n_st
                mw.append(bx(max(a, xs_w - 0.025), min(b, xs_w + 0.025), y_bot - 0.01, y_bot + 0.022, z2 + 0.27, z2 + 1.33))
        # 47429 正面 창(1:20): 액연(폭 0.125) + 평아치 머리 덮개(폭 1.49 m, 양끝 까치발) + 창대(폭 1.24 m, 밑 까치발 2) + 창 아래 요벽
        bw, bz0, bz1, brs = bf2["w"], bf2["z0"], bf2["z1"], bf2["rise"]
        arch_frame = outline(bw, bz0 - 0.01, bz1, "seg", brs, grow=0.125).difference(outline(bw, bz0 - 0.05, bz1, "seg", brs, grow=0.004))   # 안쪽은 창 옆면에서 4 mm 물림(QA)
        hood = (outline(bw, bz1 - 0.2, bz1, "seg", brs, grow=0.29).difference(outline(bw, bz1 - 0.3, bz1, "seg", brs, grow=0.14))
                .intersection(sbox(-1.0, bz1, 1.0, bz1 + 1.0)))
        hood_lip = (outline(bw, bz1 - 0.2, bz1, "seg", brs, grow=0.31).difference(outline(bw, bz1 - 0.3, bz1, "seg", brs, grow=0.25))
                    .intersection(sbox(-1.0, bz1 + 0.06, 1.0, bz1 + 1.0)))
        for wx in wxs:
            mw += [bx(wx - 0.50, wx + 0.50, y_bot - 0.01, y_bot + 0.025, zf0, bz0 - 0.07),              # 창 아래 요벽
                   bx(wx - 0.62, wx + 0.62, y_bot - 0.01, y_bot + 0.075, bz0 - 0.08, bz0 - 0.01),       # 창대
                   vslab(translate(arch_frame, wx), y_bot - 0.01, y_bot + 0.04),                       # 액연
                   vslab(translate(hood, wx), y_bot - 0.01, y_bot + 0.08),                             # 머리 덮개
                   vslab(translate(hood_lip, wx), y_bot - 0.01, y_bot + 0.11)]                         # 덮개 윗 쇠시리
            for s_ in (-1, 1):
                mw.append(bx(*sorted((wx + s_ * 0.60, wx + s_ * 0.69)), y_bot - 0.01, y_bot + 0.07, bz1 - 0.22, bz1 + 0.005))   # 머리 까치발
                mw.append(bx(*sorted((wx + s_ * 0.45, wx + s_ * 0.54)), y_bot - 0.01, y_bot + 0.06, bz0 - 0.30, bz0 - 0.075))  # 창대 까치발
        mw.append(bx(rx0, rx1, y_bot - 0.01, y_bot + 0.04, zc2 - 0.30, zc2))                   # 남벽 상부 프리즈·코니스
        for i in range(int((rx1 - rx0) / 0.65)):
            xc_f = rx0 + 0.32 + 0.65 * i
            mw.append(bx(xc_f - 0.04, xc_f + 0.04, y_bot - 0.01, y_bot + 0.052, zc2 - 0.26, zc2 - 0.06))
        for dx0, dx1 in ndoors:                                                                 # 북문 오버도어 코니스
            mw.append(bx(dx0 - 0.14, dx1 + 0.14, y_top - 0.07, y_top + 0.01, z2 + B.DOOR_H + 0.02, z2 + B.DOOR_H + 0.16))
        # 동·서 벽 (굴뚝 x=507 기준)
        cy0, cy1 = B.Y(823) - B.CH_HALF, B.Y(823) + B.CH_HALF                                   # 굴뚝몸(_breasts)과 같은 반폭
        dy0, dy1 = sorted((B.Y2(838), B.Y2(852)))
        for wall_x, is_div, side_sg in ((rx0, abs(rx0 - B.X(507)) < 0.4, 1), (rx1, abs(rx1 - B.X(507)) < 0.4, -1)):
            xa, xb = (wall_x - 0.01, wall_x + 0.025) if side_sg > 0 else (wall_x - 0.025, wall_x + 0.01)
            xba, xbb = (wall_x - 0.01, wall_x + 0.015) if side_sg > 0 else (wall_x - 0.015, wall_x + 0.01)
            # 벽 장식은 굴뚝몸 옆면 속 5 mm 까지(굴뚝몸의 ㄷ자 걸레받이·프리즈 속), 남·북 끝은 벽 속 5 mm(칸막이 끝면과 같은 평면 방지)
            holes_y = [(dy0 - 0.06, dy1 + 0.06), (cy0 + 0.005, cy1 - 0.005)] if is_div else []
            for a, b in _segments(y_bot - 0.008, y_top + 0.008, holes_y):      # 남·북벽 장식 뒷면(±.01)과 2 mm 띄움
                mw += [bx(xba, xbb, a, b, z2 + 0.26, z2 + 1.34),
                       bx(xa, xb, a, b, zf0, z2 + 0.28), bx(xa, xb, a, b, z2 + 0.94, z2 + 1.00), bx(xa, xb, a, b, z2 + 1.32, z2 + 1.38)]
                n_st = max(1, round((b - a) / 0.40))
                for i in range(n_st + 1):
                    ys_w = a + (b - a) * i / n_st
                    mw.append(bx(xa, xb, max(a, ys_w - 0.025), min(b, ys_w + 0.025), z2 + 0.27, z2 + 1.33))
            mw.append(bx(wall_x - (0.01 if side_sg > 0 else 0.04), wall_x + (0.04 if side_sg > 0 else 0.01), y_bot - 0.008, y_top + 0.008, zc2 - 0.30, zc2))
            if is_div:
                # 47429 左面 굴뚝몸: 걸레받이와 상부 프리즈만 감싸고, 몸통은 회반죽 + 난로 연통구(煙突口)·재청소구(掃除口)
                #   걸레받이(.025)·프리즈(.04)는 굴뚝몸 앞·양옆을 ㄷ자로 감싸고 칸막이 벽 속 5 mm 에서 끝난다(끝면이 굴뚝몸 옆면과 같은 평면이 되지 않게)
                cx = B.X(507) + side_sg * B.CH_HALF
                wx_in = wall_x - side_sg * 0.01

                def _wrap(d, z0_, z1_):
                    xo, xi = cx + side_sg * d, cx - side_sg * 0.01
                    outer = sbox(min(wx_in, xo), cy0 - d, max(wx_in, xo), cy1 + d)
                    inner = sbox(min(wx_in - side_sg * 0.05, xi), cy0 + 0.01, max(wx_in - side_sg * 0.05, xi), cy1 - 0.01)
                    return ext2d(outer.difference(inner), z0_, z1_)
                mw += [_wrap(0.025, zf0, z2 + 0.28), _wrap(0.04, zc2 - 0.30, zc2)]
                ym_c = (cy0 + cy1) / 2
                mi.append(bx(*sorted((cx, cx + side_sg * 0.03)), ym_c - 0.11, ym_c + 0.11, z2 + 0.38, z2 + 0.56))   # 掃除口
                mi.append(bx(*sorted((cx, cx + side_sg * 0.025)), ym_c - 0.13, ym_c + 0.13, z2 + 2.42, z2 + 2.68))  # 煙突口 명판
                mi.append(f"cyl(0.085, 0.06, segs=16, axis=x, at=({f3(cx + side_sg * 0.03)}, {f3(ym_c)}, {f3(z2 + 2.55)}))")
                mw.append(bx(wall_x - (0.01 if side_sg > 0 else 0.07), wall_x + (0.07 if side_sg > 0 else 0.01),
                             dy0 - 0.14, min(dy1 + 0.14, cy0 - 0.01), z2 + B.DOOR_H + 0.02, z2 + B.DOOR_H + 0.16))  # 연결문 오버도어
    L.append(f'INT_minister_wood = {union(mw)} | flat() | {M["doorframe"]} | group("{G}")')
    L.append(f'INT_minister_iron = {union(mi)} | flat() | {M["iron"]} | group("{G}")')

    # 4) 47426 應接室 스텐실/몰딩 띠 + 천장 중심 장식(天井中心飾: 8엽 Ø1.26 m · 5엽 Ø0.91 m)
    L.append(f"_ros8 = {_rosette_proto(0.63, 8)} | flat() | {M['plaster']}")
    L.append(f"_ros5 = {_rosette_proto(0.455, 5)} | flat() | {M['plaster']}")
    r8_pts = [((B.X(395) + B.X(504)) / 2, (y_bot + y_top) / 2, B.Z_2C),
              ((B.X(507) + B.X(600)) / 2, (y_bot + y_top) / 2, B.Z_2C)]
    r5_pts = [((B.X(710) + B.X(785)) / 2, (B.Y2(790.3) + B.Y2(857)) / 2, B.Z_2C),   # 第一應接室(2F)
              ((B.X(660) + B.X(703)) / 2, (B.Y2(790.3) + B.Y2(869)) / 2, B.Z_2C),   # 第二應接室(2F)
              ((B.X(895) + B.X(960)) / 2, (B.Y(788) + B.Y(857)) / 2, B.Z_1C)]     # 第三應接室(1F)
    L.append(inst_lines("_ros8", r8_pts, [0, 0], G, "INT_ceiling_rosette_8"))
    L.append(inst_lines("_ros5", r5_pts, [0, 0, 0], G, "INT_ceiling_rosette_5"))
    # 第三應接室(1F)·第一/第二應接室(2F) 벽 다도/프리즈 띠
    rt = []
    for (rx0, rx1, ry0, ry1), zf_, zc_ in (
        (B.room_rect((710, 785, 790.3, 857), "2F"), B.Z_2F, B.Z_2C),
        (B.room_rect((895, 960, 788, 857), "1F"), B.Z_1F, B.Z_1C),
    ):
        rx0, rx1, ry0, ry1 = rx0 + 0.005, rx1 - 0.005, ry0 + 0.005, ry1 - 0.005
        ya, yb_ = ry0 - 0.008, ry1 + 0.008                # 옆벽 장식은 남·북벽 속 3 mm 까지(칸막이 끝면 · 남북 띠 뒷면과 같은 평면 방지, v3.9 QA)
        rt += [bx(rx0, rx1, ry0 - 0.01, ry0 + 0.03, zc_ - 0.32, zc_),
               bx(rx0, rx1, ry1 - 0.03, ry1 + 0.01, zc_ - 0.32, zc_),
               bx(rx0 - 0.01, rx0 + 0.03, ya, yb_, zc_ - 0.32, zc_),
               bx(rx1 - 0.03, rx1 + 0.01, ya, yb_, zc_ - 0.32, zc_),
               bx(rx0 - 0.01, rx0 + 0.025, ya, yb_, zf_ - 0.005, zf_ + 0.26),
               bx(rx1 - 0.025, rx1 + 0.01, ya, yb_, zf_ - 0.005, zf_ + 0.26),
               bx(rx0 - 0.01, rx0 + 0.03, ya, yb_, zf_ + 0.96, zf_ + 1.02),
               bx(rx1 - 0.03, rx1 + 0.01, ya, yb_, zf_ + 0.96, zf_ + 1.02)]
    L.append(f'INT_reception_trim = {union(rt)} | flat() | {M["plaster"]} | group("{G}")')

    # 5) 반자돌림(廻縁): 47430·47428·47431 斷面 — 벽에서 반자까지 0.15 높이, 0.20 내밀기(3단 근사).
    #    1층 계단실(반자 없이 트임)과 자체 프리즈·코니스가 있는 방(大臣室·次官室 47429, 應接室 47426)은 뺀다.
    own = {("2F", (395, 504, 790.3, 857)), ("2F", (507, 600, 790.3, 857)), ("2F", (710, 785, 790.3, 857)),
           ("2F", (660, 703, 790.3, 869)), ("1F", (895, 960, 788, 857))}
    # v3.10: 평면이 겹치는 방(2층 복도 ↔ 계단실 · 날개 복도처럼 벽 없이 이어진 한 공간)은 하나로 합쳐 그 둘레에만 돌린다.
    #   방마다 따로 돌리면 복도 반자돌림이 트인 곳을 가로지르고, 같은 높이 고리끼리 겹친 윗면이 불리언에서 겹친 세모(같은 면 겹침)로 남았다.
    rings = []
    for fl, rooms, zc in (("1F", B.ROOMS_1F, B.Z_1C), ("2F", B.ROOMS_2F, B.Z_2C)):
        polys = []
        for r in rooms:
            if (fl, tuple(r)) in own or (fl == "1F" and tuple(r) in {tuple(q) for q in B.STAIR_1F}):
                continue
            x0, x1, y0, y1 = B.room_rect(r, fl)
            polys.append(sbox(x0, y0, x1, y1))
        merged = unary_union(polys)
        for sp in (merged.geoms if merged.geom_type == "MultiPolygon" else [merged]):
            outer = sp.buffer(0.005, join_style=2)
            for za, zb, d in ((zc - B.CORN_H, zc - 0.10, 0.045), (zc - 0.10, zc - 0.05, 0.10), (zc - 0.05, zc, 0.20)):
                if sp.buffer(-(d + 0.15), join_style=2).is_empty:          # 좁은 방은 그 단을 뺌(옛 규칙: 짧은 변 ≤ 2d + 0.3)
                    continue
                rings.append(ext2d(outer.difference(sp.buffer(-d, join_style=2)), za, zb))
    L.append(f'INT_ceiling_cornice = {union(rings)} | flat() | {M["plaster"]} | group("{G}")')

    L += interior_joinery(M, G)

    # 6) 중앙 통로 반자돌림(v3.10, 47438 廊下昇降口斷面 · 47425 斷面): 통로 네 벽(정문 · 뒤 아치 벽 안쪽 면 포함)을 한 바퀴 돈다.
    #    밑 4.37 = 통로 문 이맛돌 꼭대기(47438 같은 줄) → 반자(Z_1C). 4단 내밀기는 PASSAGE_CORN(47425 윗단 .10 · 아랫단 .05, 47438 단면 덩이 .085).
    sp = sbox(B.X(B.PASSAGE[0]), B.GATE_BACK, B.X(B.PASSAGE[1]), B.PASSAGE_Y1)
    outer = sp.buffer(0.005, join_style=2)
    pc = [ext2d(outer.difference(sp.buffer(-d, join_style=2)), za, zb) for za, zb, d in PASSAGE_CORN]
    L.append(f'INT_passage_cornice = {union(pc)} | flat() | {M["plaster"]} | group("{G}")')
    return L


# 통로 반자돌림 단(밑, 위, 벽에서 내밀기). 높이 선: 47438 內面 4.38 · 4.44 · 4.47 · 4.53 · 4.56 · 반자 4.60(모델 Z_1C 4.62 — 2 cm 는 판독 2 px),
#   47425 斷面 쇠시리: 윗단(반자 ~ 0.11 아래) .098, 아랫단 .054. 단 사이 곡선(쇠시리)은 판독 해상도(1 px ≈ 9 mm) 밖 → 4단 근사(__EST).
PASSAGE_CORN = ((4.37, 4.42, 0.025), (4.42, 4.47, 0.050), (4.47, 4.56, 0.080), (4.56, B.Z_PC, 0.095))


# ---------------- 창호(창틀·살·유리) ----------------
def sash_parts(t):
    """원점 = 개구 아래 가운데(z = 0), 벽면 방향 = 로컬 X, 두께 = 로컬 Y."""
    w, h, head = t["w"], t["z1"] - t["z0"], t["head"]
    rise = t.get("rise", 0.0)
    d = 0.10
    o = outline(w, 0.0, h, head, rise)
    inner = outline(w, B.FR, h, head, rise, grow=-B.FR)
    frame = [vslab(o.difference(inner), -d / 2, d / 2)]
    top = top_z(dict(t, z1=h))
    bars = [bx(-0.025, 0.025, -0.035, 0.035, B.FR - 0.01, top - B.FR + 0.01)]              # 가운데 세로살
    zt = h if head != "flat" else h * 0.78                                                     # 가로대(transom)
    bars.append(bx(-w / 2 + B.FR - 0.01, w / 2 - B.FR + 0.01, -0.035, 0.035, zt - 0.03, zt + 0.03))
    n = max(1, round((zt - B.FR) / 0.50))
    for i in range(1, n):
        z = B.FR + (zt - B.FR) * i / n
        bars.append(bx(-w / 2 + B.FR - 0.01, w / 2 - B.FR + 0.01, -0.02, 0.02, z - 0.015, z + 0.015))
    glass = vslab(inner, -0.003, 0.003)
    return union(frame + bars), glass


def window_sashes(wins):
    """창짝. 날개·배면·옆면 창(R1 R2 RN RS RH WA1 WF2)과 몸체 정면 BF1 · BF2(v3.10, 47430 表側) · 계단실 BS1(v3.10, 47428)은 gyeonggi_wing.sash
    (47430 · 47431 · 47426 · 47427 1:20, 원점 = 벽 바깥면), 양옆 방 FA1 · FL2 와 탑 아래 C2(v3.10, 47425)도 같은 길."""
    import gyeonggi_wing as W
    L = []
    M = B.MAT
    kinds = sorted({w[2] for w in wins})
    for k, kind in enumerate(kinds):
        t = B.WTYPE[kind]
        sel = [w for w in wins if w[2] == kind]
        if kind in W.SASH or kind in ("RS", "BS1"):
            fr, gl = W.sash(kind)
            at = [face_pt(w[0], w[1], w[3], w[4]) for w in sel]
            rot = [yaw(w[0], w[4]) for w in sel]
        else:
            fr, gl = sash_parts(t)
            at, rot = [], []
            dp = {"BF1": 0.17, "BS1": 0.17, "BF2": 0.07}.get(kind, 0.10)
            for ax, uu, _, wc, out, _n in sel:
                p = wc - out * dp                              # 창틀: 벽 중심선에서 안쪽 dp (47430 앞 斷面)
                at.append((uu, p, t["z0"]) if ax == "x" else (p, uu, t["z0"]))
                rot.append(0 if ax == "x" else 90)
        L.append(f"_wf{k} = {fr} | flat() | {M['frame']}")
        L.append(f"_wg{k} = {gl} | {M['glass']}")
        L.append(inst_lines(f"_wf{k}", at, rot, "Openings/Windows", f"WIN_{kind}_frame"))
        L.append(inst_lines(f"_wg{k}", at, rot, "Openings/Windows", f"WIN_{kind}_glass"))
    return L


# ---------------- 문틀·문짝 ----------------
LEAF_ROWS = ((0.087, 0.397), (0.47, 0.753), (0.815, 0.934))   # 47433: 문짝 높이에 대한 판넬 (밑, 위)


def leaf_proto(lw, lh, lt, ltype):
    """문짝(원점 = 경첩 아래, 로컬 +X 로 뻗음): 47433(6/8판넬 唐戶·마름모 유리 腰唐戶) · 47438(5판넬 廊下昇降口)."""
    if ltype == "gate":
        return None
    def add_panels(rects):
        p = []
        for x0, x1, z0, z1 in rects:
            for sgn in (-1, 1):
                y0, y1 = (lt / 2 - 0.002, lt / 2 + 0.010) if sgn > 0 else (-lt / 2 - 0.010, -lt / 2 + 0.002)
                p.append(bx(x0, x1, y0, y1, z0, z1))
        return p
    mx = lw / 2
    if ltype == "omote":                                 # 47426·47433 腰唐戶: 하부 2세로판넬 + 상부 마름모 격자 유리창
        zh = lh * 0.43
        out = [bx(0.0, lw, -lt / 2, lt / 2, 0.0, zh),
               bx(0.0, 0.09, -lt / 2, lt / 2, zh - 0.02, lh), bx(lw - 0.09, lw, -lt / 2, lt / 2, zh - 0.02, lh),
               bx(0.07, lw - 0.07, -lt / 2, lt / 2, lh - 0.09, lh)]
        out += add_panels([(0.09, mx - 0.02, 0.11, zh - 0.07), (mx + 0.02, lw - 0.09, 0.11, zh - 0.07)])
        # 상부 마름모 격자(菱組) 2D 통합 후 돌출
        ux0, ux1, uz0, uz1 = 0.075, lw - 0.075, zh - 0.015, lh - 0.075
        win_clip = sbox(ux0, uz0, ux1, uz1)
        bars = [sbox(ux0, uz0, ux0 + 0.018, uz1), sbox(ux1 - 0.018, uz0, ux1, uz1),
                sbox(ux0, uz0, ux1, uz0 + 0.018), sbox(ux0, uz1 - 0.018, ux1, uz1)]
        dx, dz = ux1 - ux0, uz1 - uz0
        step = dx / 2.0
        slope = dz / (2.0 * step)
        for s_ in (-1, 1):
            for c0 in (-2, -1, 0, 1, 2, 3):
                xc = ux0 + c0 * step
                if s_ > 0:
                    poly = Polygon([(xc - 0.012, uz0), (xc + 0.012, uz0), (xc + dx + 0.012, uz0 + dx * slope), (xc + dx - 0.012, uz0 + dx * slope)])
                else:
                    poly = Polygon([(xc - 0.012, uz1), (xc + 0.012, uz1), (xc + dx + 0.012, uz1 - dx * slope), (xc + dx - 0.012, uz1 - dx * slope)])
                bars.append(poly.intersection(win_clip))
        lat = unary_union([b for b in bars if not b.is_empty])
        out.append(vslab(lat, -0.010, 0.010))
        return union(out)
    out = [bx(0, lw, -lt / 2, lt / 2, 0, lh)]
    if ltype == "rouka":                                 # 47438 廊下昇降口: 상 2 + 중 가로 1 + 하 2 (한 짝 5판넬)
        rects = [(0.08, mx - 0.02, lh * 0.48, lh - 0.11), (mx + 0.02, lw - 0.08, lh * 0.48, lh - 0.11),
                 (0.08, lw - 0.08, lh * 0.36, lh * 0.44),
                 (0.08, mx - 0.02, 0.12, lh * 0.32), (mx + 0.02, lw - 0.08, 0.12, lh * 0.32)]
    else:
        # v3.18 (재점검 2026-12-22) 판넬 줄 높이: 47433(1:10) 양여닫이 가로선 383/435 · 462/586 · 618/754 px, 문짝 354 → 792 px. 옛 비율(.057–.34 · .40–.69 · .75–.95)은 가운데 · 아래 줄이 12 cm 낮았다.
        (a0, a1), (b0, b1), (c0, c1) = [(round(p * lh, 3), round(q * lh, 3)) for p, q in LEAF_ROWS]
        if ltype == "in8":                               # 47433 우측 8판넬 쌍여닫이(한 짝: 상 1 + 중 1 + 하 2)
            rects = [(0.08, lw - 0.08, c0, c1), (0.08, lw - 0.08, b0, b1), (0.08, mx - 0.02, a0, a1), (mx + 0.02, lw - 0.08, a0, a1)]
        else:                                            # 47433 중앙 6판넬 외여닫이(2열 × 3단)
            rects = [r for z in ((c0, c1), (b0, b1), (a0, a1)) for r in ((0.09, mx - 0.025, *z), (mx + 0.025, lw - 0.09, *z))]
    return union(out + add_panels(rects))


def gate_leaf_proto(lw, lh):
    """정문 쇠살문 한 짝(47425 정면·斷面 1:20, v3.10 재판독 — 값은 B.GATE_LEAF): 원점 = 경첩 쪽 밑(포장 + 0.01).
    기둥 2 · 밑틀 · 가로대 4(고리 줄 위·아래, 가운데, 아케이드 위) · 곡선 손잡이대 2(처짐 서로 다름) · 위 세로살 9 · 사이 살 10 · 고리 10 · 아케이드 10 · 가운데 꼭지 반쪽."""
    G = B.GATE_LEAF
    zb = B.Z_PAVE + 0.01
    def r_(z):
        return z - zb
    fw, rh = 0.03, G["rail_h"] / 2                                                  # 기둥 폭(정면 겹선 0.027) · 가로대 반 높이
    bw, bw2 = 0.009, 0.008                                                           # 세로살 반 폭(정면 겹선 0.017–0.018) · 사이 살(외줄)
    a0, a1 = fw / 2, lw - fw / 2                                                     # 칸 나눔 양 끝 = 두 기둥 가운데
    def zcurve(x, key):
        zc, sag = G[key]
        t = min(max(x / lw, 0.0), 1.0)
        return r_(zc + sag * (1.0 - t) ** 2)
    out = [bx(0, fw, -0.015, 0.015, 0, r_(G["hinge_top"])),                          # 경첩 쪽 기둥(꼭대기 2.92)
           bx(lw - fw, lw, -0.015, 0.015, 0, r_(G["centre_top"])),                   # 가운데 맞닿는 기둥(머리 2.40)
           bx(0, lw, -0.02, 0.02, 0.0, r_(G["bot_top"]))]                            # 밑틀(윗선 0.168)
    for z in (*G["ring_rails"], G["mid"], G["arc_top"]):                             # 가로대 4
        out.append(bx(a0, a1, -0.02, 0.02, r_(z) - rh, r_(z) + rh))
    for key in ("up", "lo"):                                                         # 곡선 손잡이대 2줄(위 처짐 0.445, 아래 0.430)
        pts = [(a0 + (a1 - a0) * i / 16, zcurve(a0 + (a1 - a0) * i / 16, key)) for i in range(17)]
        out.append(f"tube([{', '.join(f'({f3(x)}, 0, {f3(z)})' for x, z in pts)}], r=0.0125)")
    k = 10                                                                           # 47425: 한 짝 10칸(칸 0.165)
    xs = [a0 + i * (a1 - a0) / k for i in range(1, k)]                               # 위 세로살 9개: 밑틀 ~ 위 손잡이대
    for x in xs:
        out.append(bx(x - bw, x + bw, -bw, bw, r_(G["bot_top"]) - 0.002, zcurve(x, "up")))
    zs, zt = r_(G["bead"]), r_(G["arc_top"]) - rh - 0.008                            # 아케이드: 구슬에서 위 가로대 밑(2 mm 물림)까지
    for x in [a0] + xs + [a1]:
        rb = 0.018 if x in (a0, a1) else 0.02                                        # 기둥 마디는 두 짝 사이 틈(8 mm)을 넘지 않게
        out.append(f"sphere({rb}, segs=10, at=({f3(x)}, 0, {f3(zs)}))")              # 받침 구슬(두 기둥에도 — 정면 기둥 마디)
    ends = [fw] + xs + [lw - fw]
    for i, (a, b) in enumerate(zip(ends[:-1], ends[1:])):                            # 작은 반원꼴 아케이드 10
        l_ = a + (0.0 if i == 0 else bw)
        r2 = b - (0.0 if i == len(ends) - 2 else bw)
        c, rad = (l_ + r2) / 2, (r2 - l_) / 2
        arc = [(c - rad * math.cos(math.pi * j / 8), zs + (zt - zs) * math.sin(math.pi * j / 8)) for j in range(9)]
        out.append(f"tube([{', '.join(f'({f3(x)}, 0, {f3(z)})' for x, z in arc)}], r=0.01)")
    for x in [(p + q) / 2 for p, q in zip([a0] + xs, xs + [a1])]:                    # 사이 살 10: 고리 줄 위 가로대 ~ 가운데 가로대
        out.append(bx(x - bw2, x + bw2, -bw2, bw2, r_(G["ring_rails"][1]), r_(G["mid"])))
    zr, R, rr = G["ring"]
    for i in range(k):                                                               # 고리 10(가로대 사이, 위아래 2 mm 물림)
        x = a0 + (i + 0.5) * (a1 - a0) / k
        out.append(f"(torus({R}, {rr}, segs=14) | rot(90, 0, 0) | move({f3(x)}, 0, {f3(r_(zr))}))")
    # 가운데 꼭지(47425: 머리 갓 2.40–2.43, 정면 두 고리 소용돌이 2.475, 잎 끝 2.614 — 단순화): 두 짝이 반씩 가짐
    zc0, ch = r_(G["centre_top"]), G["cap_h"]
    zft, zb2 = r_(G["finial_top"]), zc0 + ch + 0.05
    fin = union([f"cyl(0.04, {f3(ch)}, segs=16, at=({f3(lw)}, 0, {f3(zc0 + ch / 2)}))",
                 f"sphere(0.035, segs=16, at=({f3(lw)}, 0, {f3(zc0 + ch + 0.03)}))",
                 f"(torus(0.022, 0.006, segs=12) | rot(90, 0, 0) | move({f3(lw - 0.05)}, 0, {f3(zc0 + ch + 0.045)}))",
                 f"cone(0.03, 0.0, {f3(zft - zb2)}, at=({f3(lw)}, 0, {f3((zft + zb2) / 2)}))"])
    out.append(f"({fin} | intersect({bx(lw - 0.2, lw - 0.001, -0.2, 0.2, zc0 - 0.05, zft + 0.1)}))")
    return union(out)


CD_LEAF_Y = 0.39            # 차양문 문짝 가운데 깊이(벽 바깥면에서, 47426 斷面)


def _loc(p, yw, lx, ly, z):
    """배치(점 p, 회전 yw)된 원형의 로컬 (lx, ly) · 높이 z → 건물 좌표."""
    c, s_ = math.cos(math.radians(yw)), math.sin(math.radians(yw))
    return (round(p[0] + c * lx - s_ * ly, 4), round(p[1] + s_ * lx + c * ly, 4), round(z, 4))


def _leaf_yaw(yw, e):
    """경첩이 로컬 x = e·hx 에 있고 가운데(−e 쪽)로 뻗는 문짝의 회전."""
    c, s_ = math.cos(math.radians(yw)), math.sin(math.radians(yw))
    return int(round(math.degrees(math.atan2(-e * s_, -e * c)))) % 360


def doors_and_leaves(doors):
    """문틀·문짝(+ UE 상호작용용 문짝 목록). 실내 문(47433)·정문(47425)은 옛 원형, 안뜰 차양문(47426)·통로 문(47438)은 v3.9."""
    import gyeonggi_wing as W
    L, manifest = [], []
    M = B.MAT
    frames, leaves = {}, {}

    def add_leaf(key, pos, yw, r, lw, lh, prov):
        n = B.room_side(r)
        dx, dy = math.cos(math.radians(yw)), math.sin(math.radians(yw))
        open_deg = 90 if (-dy * n[0] + dx * n[1]) > 0 else -90
        leaves.setdefault(key, []).append((pos, yw))
        manifest.append({"key": key, "kind": r[6], "floor": r[7], "hinge_local_m": [round(v, 3) for v in pos], "yaw_closed_deg": yw,
                         "open_deg": open_deg, "leaf_w": lw, "leaf_h": lh, "provenance": prov})

    for r in doors:
        ax, wc, u0, u1, zf, h, kind, fl, src = r
        if kind == "ext":                                  # 안뜰 차양문(47426 表入口 1:20): 문짝 두 장, 틀 속 깊이 .39, 문지방 위 3 mm
            s, yc, zs, n_, lat0, pan = B.EXT_DOORS[src]
            p, yw = face_pt("y", yc, s * B.WI, -s), yaw("y", -s)
            frames.setdefault(("ext", zs, n_, lat0, pan), []).append((p, yw))
            lw, lh = W.canopy_leaf(zs, lat0, pan)[2:]
            hx = round(W.CD["w"] / 2 - 0.06 - 0.0015, 4)
            for e in (-1, 1):
                add_leaf(("canopy", zs, lat0, pan), _loc(p, yw, e * hx, CD_LEAF_Y, zs + 0.003), _leaf_yaw(yw, e), r, lw, lh,
                         "SRC 47426 表入口 1:20(문짝 판·마름모 격자·깊이) · 47421 위치·여는 쪽")
                manifest[-1]["double_acting"] = src == 2          # v3.18 表入口: 47421 · 47426 平面이 벽 양쪽에 호를 그림
            continue
        if kind == "passage":                              # 통로 문(47438 1:20): 문짝 두 장, 복도 쪽 틀 면에 붙음, 복도 쪽으로 열림
            sg = -1 if wc < 0 else 1
            p, yw = (sg * abs(B.X(B.PASSAGE[1])), round((u0 + u1) / 2, 4), 0.0), yaw("y", -sg)
            frames.setdefault(("passage",), []).append((p, yw))
            _, lw, lh, lt = passage_leaf()
            hx = round(B.PD["w"] / 2 - PDL["post"] - 0.001, 4)    # 경첩 쪽은 설주에 1 mm(QA: 사방 3 mm 면 떠 있음)
            ly = round(passage_wall_t() - PD_FR[1] - lt / 2 - 0.003, 4)
            for e in (-1, 1):
                add_leaf(("passage",), _loc(p, yw, e * hx, ly, PDL["z0"]), _leaf_yaw(yw, e), r, lw, lh,
                         "SRC 47438 廊下昇降口 1:20(문짝 판·틀·문지방) · 47421 위치 / EST 경첩 쪽")
            continue
        wd = round(u1 - u0, 3)                             # 실내 문 · 정문(옛 원형)
        if kind == "in":
            pos = ((u0 + u1) / 2, wc, zf) if ax == "x" else (wc, (u0 + u1) / 2, zf)
            frames.setdefault(("in", wd, h), []).append((pos, 0 if ax == "x" else 90))
        lt = 0.05 if kind == "gate" else 0.045
        lh = round(h, 3) if kind == "gate" else round(h - 0.09, 3)
        dbl = B.is_double_door(r)
        inset = B.GATE_HINGE_GAP if kind == "gate" else B.FR       # 정문: 문 옆면과 바깥 기둥 사이 0.061 = 벽에 박힌 경첩 고리(DET_gate_pintles)
        lw = round((wd - 2 * inset) / (2 if dbl else 1) - 0.005, 3)
        ltype = "gate" if kind == "gate" else ("in8" if dbl else "in6")
        hend = B.door_hinge_end(r)
        hg = 0.001 if kind == "gate" else 0.003            # 정문 쇠살문은 포장 위 1 cm, 경첩 고리 끝에서 1 mm — v3.10 돌 문설주는 도면에 없어 뺌
        wc = B.GATE_LEAF_Y if kind == "gate" else wc       # 47425 斷面: 경첩 기둥은 정문 벽 뒷면(통로 쪽) 0.05 앞
        if dbl:
            hinges = [(u0 + inset + hg, 1), (u1 - inset - hg, -1)]
        elif hend == "hi":
            hinges = [(u1 - inset - hg, -1)]
        else:
            hinges = [(u0 + inset + hg, 1)]
        for hu, dirn in hinges:
            if ax == "x":
                pos, yw = (hu, wc, zf), (0 if dirn > 0 else 180)
            else:
                pos, yw = (wc, hu, zf), (90 if dirn > 0 else 270)
            add_leaf(("in", lw, lh, lt, ltype), pos, yw, r, lw, lh, "SRC 개구 위치 · 경첩 쪽 · 여는 방향(47421 평면, v3.18 재대조) · 문짝 크기(47433 · 47425)")
    for k, (key, lst) in enumerate(sorted(frames.items(), key=lambda kv: str(kv[0]))):
        gl = None
        if key[0] == "ext":
            cd = W.canopy_door(*key[1:])
            fr, gl = cd["frame"], cd["glass"]
        elif key[0] == "passage":
            fr, gl = passage_frame()
        else:
            _, wd, h = key
            d = 0.16
            fr = f"({bx(-wd / 2, wd / 2, -d / 2, d / 2, 0, h)} | cut({bx(-wd / 2 + B.FR, wd / 2 - B.FR, -d / 2 - 0.1, d / 2 + 0.1, -0.05, round(h - B.DOOR_HEAD, 3))}))"
        pts, ys = [p for p, _ in lst], [y for _, y in lst]
        L.append(f"_df{k} = {fr} | flat() | {M['doorframe']}")
        L.append(inst_lines(f"_df{k}", pts, ys, "Openings/Doors", f"DOOR_{k:02d}_frame"))
        if gl:
            L.append(f"_dfg{k} = {gl} | {M['glass']}")
            L.append(inst_lines(f"_dfg{k}", pts, ys, "Openings/Doors", f"DOOR_{k:02d}_transom_glass"))
    for k, (key, lst) in enumerate(sorted(leaves.items(), key=lambda kv: str(kv[0]))):
        gl = None
        if key[0] == "canopy":
            proto, gl = W.canopy_leaf(*key[1:])[:2]
            mat = M["door"]
        elif key[0] == "passage":
            proto, mat = passage_leaf()[0], M["door"]
        else:
            _, lw, lh, lt, kk = key
            proto = gate_leaf_proto(lw, lh) if kk == "gate" else leaf_proto(lw, lh, lt, kk)
            mat = M["iron"] if kk == "gate" else M["door"]
        pts, ys = [p for p, _ in lst], [y for _, y in lst]
        L.append(f"_dl{k} = {proto} | flat() | {mat}")
        L.append(inst_lines(f"_dl{k}", pts, ys, "Openings/Doors", f"DOOR_{k:02d}_leaf"))
        if gl:
            L.append(f"_dlg{k} = {gl} | {M['glass']}")
            L.append(inst_lines(f"_dlg{k}", pts, ys, "Openings/Doors", f"DOOR_{k:02d}_glass"))
        idx = 0
        for m in manifest:
            if m["key"] == key:
                m["node"] = f"DOOR_{k:02d}_leaf" if len(lst) == 1 else f"DOOR_{k:02d}_leaf_{idx}"
                idx += 1
    for m in manifest:
        del m["key"]
    return L, manifest
