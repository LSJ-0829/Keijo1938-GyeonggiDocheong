"""경기도청(구 내부 청사) 양쪽 날개(角家) — v3.9 (2026-12-18). gyeonggi_details.py 가 불러 쓴다.

기준: 탑(v3.7)과 같다 — 한 부재를 두 방향 이상(입면·단면·평면)에서 읽어 동시에 맞추고, 모든 값은 1:20 상세에서.
  정면·난간벽·박공·받침기둥 = 47431 角家(기울기·벽돌 켜로 편 값), 옆면·배면 창·처마·굴뚝·눈썹창 = 47430 矩計,
  안뜰 차양문 = 47426 表入口, 위치 = 47421 평면 · 47427 입면 · 47432 지붕 평면 · 47437 기초.
판독값 전체와 보정식은 data/keijo1938/buildings/30_경기도청/WING_READINGS.md.

좌표(정면 원형): 원점 = 날개 중심(±93척)·벽 바깥면, x = 오른쪽, y = 안쪽(+)·바깥(−), z = 지반선 기준 m.
  두 날개에 회전 없이 그대로 놓으므로 좌우 대칭이어야 한다.
"""
import math
from shapely.affinity import scale as sscale, translate
from shapely.geometry import LineString, Polygon, box as sbox
from shapely.ops import unary_union
import build_gyeonggi as B
import gyeonggi_details as D

f3, bx, vslab, ext2d, union, outline = D.f3, D.bx, D.vslab, D.ext2d, D.union, D.outline
BJW = D.BJW                          # v3.13 아치 벽돌 줄눈 9.1 mm(벽 쌓기 줄눈과 같음)
JW, JD = D.JW, D.JD                  # 돌 줄눈 폭 8 mm · 깊이 6 mm (사용자 결정 2026-12-15: 석재·부재 선만 형상)
IN = -0.012                          # 쇠시리 끝을 벽 속으로 묻는 깊이(벽면과 같은 평면이 생기지 않게)
PROUD = 0.005                        # 벽과 같은 면인 돌·홍예 벽돌이 앞으로 나오는 양(같은 평면 방지)
HALF = round((B.WO - B.WI) / 2 + B.H1, 3)     # 날개 정면 반폭 3.867


# ---------------- 쇠시리 도구 ----------------
def curve(z0, p0, z1, p1, kind, n=4):
    """(z, p) 사분 타원 점들(시작점 제외). cove = 오목, ovolo = 볼록, ogee = 아래 오목+위 볼록, cyma = 아래 볼록+위 오목."""
    if kind in ("ogee", "cyma"):
        zm, pm = (z0 + z1) / 2, (p0 + p1) / 2
        a, b = ("cove", "ovolo") if kind == "ogee" else ("ovolo", "cove")
        return curve(z0, p0, zm, pm, a, max(2, n // 2 + 1)) + curve(zm, pm, z1, p1, b, max(2, n // 2 + 1))
    out = []
    for i in range(1, n + 1):
        t = math.pi / 2 * i / n
        if (p1 > p0) == (kind == "cove"):
            out.append((z0 + (z1 - z0) * math.sin(t), p1 - (p1 - p0) * math.cos(t)))
        else:
            out.append((z1 - (z1 - z0) * math.cos(t), p0 + (p1 - p0) * math.sin(t)))
    return out


def prof(*seg):
    """띠 단면 = [(z, 내밀기)] 아래 → 위. 항목 (z, p) 는 곧은 선, (z, p, 종류) 는 앞 점에서 곡선."""
    out = []
    for s in seg:
        out += [s] if len(s) == 2 else curve(*out[-1], s[0], s[1], s[2])
    return [(round(z, 4), round(p, 4)) for z, p in out]


def ext_x(poly, x0, x1):
    """(y, z) 다각형을 X 방향으로 밀어냄."""
    return f"({ext2d(Polygon([(-z, y) for y, z in poly.exterior.coords]), x0, x1)} | rot(0, 90, 0))"


def pblock(x0, x1, y0, y1, pr, sides="xXyY"):
    """네모(x0..x1, y0..y1) 둘레에 단면 pr 을 두른 입체 = (XZ 윤곽) ∩ (YZ 윤곽). 모서리가 저절로 연귀로 맞는다.
    (꼭짓점마다 두 입체의 면이 정확히 만나는 퇴화 교차라 큰 띠에서는 Sculta 가 비다양체를 낸다 → 띠는 pring)"""
    g = lambda c, p: p if c in sides else 0.0
    pm = max(p for _, p in pr) + 0.05
    xz = Polygon([(x1 + g("X", p), z) for z, p in pr] + [(x0 - g("x", p), z) for z, p in pr[::-1]])
    yz = Polygon([(y1 + g("Y", p), z) for z, p in pr] + [(y0 - g("y", p), z) for z, p in pr[::-1]])
    return f"({vslab(xz, y0 - pm, y1 + pm)} | intersect({ext_x(yz, x0 - pm, x1 + pm)}))"


def psweep(path, pr, d=0.10):
    """닫힌 평면 경로 [(x, y)] 를 따라 단면 pr [(높이, 내밀기)] + 안쪽 d 까지를 sweep 한 고리(속은 비움).
    모서리(오목·볼록)는 정확한 연귀(꼭짓점 = 경로 꼭짓점 × 단면 점, 불리언 없음).
    Sculta sweep: 단면 u → 진행 방향 오른쪽, v → −z. 그래서 경로는 바깥 테두리 반시계 · 안뜰 테두리 시계로 준다."""
    sec = [(p, -z) for z, p in pr] + [(-d, -pr[-1][0]), (-d, -pr[0][0])]
    return f"sweep({D.P(sec)}, [{', '.join(f'({f3(x)}, {f3(y)}, 0.000)' for x, y in path)}], closed=true)"


def pring(x0, x1, y0, y1, pr, d=0.10):
    """네모 둘레 고리(psweep, 반시계)."""
    return psweep([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], pr, d)


def recess(x0, x1, z0, z1, yf, d, bev, n=3):
    """앞면 yf 에서 안으로 d 들어간 네모 판(오목한 모접기 폭 bev)을 파내는 커터."""
    def side(a0, a1):
        c = [(a0 + bev * (1 - math.cos(math.pi / 2 * i / n)), yf + d * math.sin(math.pi / 2 * i / n)) for i in range(n + 1)]
        c2 = [(a1 - (a - a0), y) for a, y in c][::-1]
        return [(a0, yf - 0.05)] + c + c2 + [(a1, yf - 0.05)]
    xy = ext2d(Polygon(side(x0, x1)), z0 - 0.01, z1 + 0.01)
    yz = ext_x(Polygon([(y, z) for z, y in side(z0, z1)]), x0 - 0.01, x1 + 0.01)
    return f"({xy} | intersect({yz}))"


def arcp(cx, cz, r, a0, a1, n):
    """원호 점(도)."""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def wedge(cx, cz, r0, r1, a0, a1, n=4):
    """부채꼴 고리 다각형(중심 (cx, cz), 각도 a0..a1 도)."""
    return Polygon(arcp(cx, cz, r1, a0, a1, n) + arcp(cx, cz, r0, a1, a0, n))


# ---------------- 가로 띠·처마 단면 (47431 斷面·붙임기둥 모서리 = 47430 뒤 斷面과 0.01 m 안에서 같음) ----------------
PLINTH = prof((-0.01, 0.068), (0.35, 0.068), (0.421, 0.018, "cove"), (0.43, IN))
SILLB = prof((1.456, IN), (1.464, 0.0), (1.495, 0.03, "cove"), (1.495, 0.058), (1.545, 0.058), (1.545, 0.09), (1.718, 0.09), (1.748, 0.0), (1.754, IN))
BELTA = prof((4.452, IN), (4.46, 0.0), (4.4875, 0.02), (4.5325, 0.068, "cove"), (4.5325, 0.08), (4.664, 0.08), (4.684, 0.0), (4.69, IN))
BELTB = prof((5.147, IN), (5.154, 0.0), (5.16, 0.015), (5.189, 0.05, "cove"), (5.189, 0.068), (5.303, 0.068), (5.303, 0.105), (5.345, 0.105), (5.368, 0.0), (5.374, IN))
ARCHI = prof((8.988, IN), (8.988, 0.023), (9.114, 0.023), (9.114, 0.04), (9.248, 0.04), (9.309, 0.08, "ogee"), (9.309, 0.097), (9.3375, 0.097), (9.352, 0.0), (9.356, IN))
CORN = prof((9.686, IN), (9.686, 0.03), (9.716, 0.034), (9.764, 0.0875, "ovolo"), (9.764, 0.207), (9.895, 0.207), (9.895, 0.23), (9.93, 0.25), (9.955, 0.27),
            (10.03, 0.355, "cyma"), (10.03, 0.375), (10.055, 0.375), (10.10, 0.0), (10.104, IN))
ARCHI_Z0 = 8.988                                   # 아키트레이브 밑(ARCHI 첫 점; 47430 · 47431)
STONE_BELTS = {"plinth": PLINTH, "sill": SILLB, "A": BELTA, "B": BELTB, "arch": ARCHI}
BELTS = dict(STONE_BELTS, corn=CORN)
CAPITAL = prof((9.25, IN), (9.255, 0.013), (9.309, 0.053, "ogee"), (9.315, 0.063), (9.345, 0.063), (9.356, 0.0), (9.36, IN))   # 붙임기둥 주두(기둥 면 기준)

# 붙임기둥(47431 입면 두 짝 좌우 평균 · 平面 .143 · 側面 상세)
PILX, PILH, PILF = 1.836, 0.417, -0.137      # 가운데 |x|, 반폭, 앞면
PILB = 0.46                                  # 밑 덩이·아래 덩이 반폭
BRK_B = 0.1775                               # 띠 B 가 붙임기둥을 감쌀 때 앞으로 나오는 양(몸 −.245 · 쪽테 −.283)


def belt_outline(rects, slot=None):
    """직사각형들의 합집합 윤곽 → [닫힌 경로 [(x, y)], ...] (바깥 반시계, 안뜰 시계 = 진행 오른쪽이 늘 건물 밖).
    slot: 건물을 꿰뚫는 바깥 공간(중앙 통로) — 빼면 띠가 정문 옆면을 돌아 통로 벽을 따라 뒤 아치로 나간다."""
    from shapely.geometry.polygon import orient
    u = unary_union([sbox(x0, y0, x1, y1) for x0, x1, y0, y1 in rects])
    if slot is not None:
        u = u.difference(slot)
    out = []
    for p in (u.geoms if u.geom_type == "MultiPolygon" else [u]):
        p = orient(p.simplify(1e-6), 1.0)
        for r in [p.exterior] + list(p.interiors):
            out.append(list(r.coords)[:-1])
    return out


def belt_ring(pr, rects=None, inset=0.05, slot=None):
    """건물 바깥 둘레 띠: 직사각형들(벽 바깥면)의 합집합 윤곽을 따라 단면을 한 번에 sweep(오목·볼록 모서리 모두 정확한 연귀).
    벽 속 inset 보다 안쪽(건물 안으로 들어간 윤곽 포함)은 비운다.
    (v3.9: 직사각형마다 고리를 만들어 합치면 같은 단면이 오목 모서리에서 만나는 꼭짓점마다 퇴화 교차가 생겨 Sculta 가 비다양체를 냈다)"""
    z0, z1 = pr[0][0] - 0.05, pr[-1][0] + 0.05
    fp = D.footprint() if slot is None else D.footprint().difference(slot)
    core = fp.buffer(-inset, join_style=2, mitre_limit=5)
    return f"({union([psweep(path, pr, d=inset + 0.05) for path in belt_outline(rects or B.FOOT, slot)])} | cut({ext2d(core, z0, z1)}))"


def passage_slot():
    """중앙 통로(정문 개구 · 통로 · 뒤 아치 개구) 평면 — 기단이 이 둘레를 돈다(47425 斷面: 정문 벽 앞·뒤 면과 옆면 모두 기단)."""
    return unary_union([sbox(x0, y0, x1, y1) for x0, x1, y0, y1, _, _ in B.PASSAGE_EXT_T])


def belt_rects():
    """띠마다 두르는 직사각형. 몸체 앞면의 띠 A·B·아키트레이브는 없고(47430 表側: 세로 돌띠·이빨 돌림띠), 탑 오목부 앞면엔 창대 띠가 없다(47425).
    몸체 사각형의 앞을 건물 속(Y 2)으로 옮기면 그 앞면 띠는 core 로 비워져 사라진다."""
    wings, (bx0, bx1, _, by1), rear, flanks = B.FOOT[:2], B.FOOT[2], B.FOOT[3], B.FOOT[4:]
    back = (bx0, bx1, 2.0, by1)
    fx = B.FX1
    sill = wings + [back, rear] + flanks + [(bx0, -fx, -B.H1, 2.0), (fx, bx1, -B.H1, 2.0)]
    hi = wings + [back, rear] + flanks + [(-B.PR, B.PR, -B.H1, 2.0)]
    return {"plinth": B.FOOT, "sill": sill, "A": hi, "B": hi, "arch": hi, "corn": B.FOOT}


# ---------------- 띠 돌 이음 ----------------
# 정면(47431 입면, 좌우 평균 → 대칭): 이음 |x|
FRONT_JOINTS = {"plinth": (0.49, 1.47, 2.445, 3.43), "sill": (0.27, 1.4175, 2.42, 3.43), "A": (0.4755, 1.21, 2.45, 3.43),
                "B": (0.4785, 1.21, 2.46, 3.43), "arch": (0.0, 0.94, 2.45, 3.43), "corn": (0.47, 3.44)}
# 몸체 양옆 방 앞면(47425 v3.10, |X|): 기단은 모서리 돌 + 셋 고르게(가운데 돌에 환기구 홈), 창대 띠는 모서리 돌 + FA1 창대 돌(sill_stone, ±.5615).
#   47425 판독: 기단 −5.875 · −4.953 · −4.031 · −3.105, 창대 띠 −5.868 · −5.049 · −3.926 · −3.103(모서리 끝 −6.38 / −2.58 은 띠 되돌림 면).
FLANK_JOINTS = {"plinth": (5.873, 4.950, 4.027, 3.104), "sill": (5.873, 3.104),
                # v3.11 47425 正面 띠 줄 판독: 띠 A·B·아키트레이브 이음도 기단과 같은 세로줄(5.87 · 4.94 · 4.02 · 3.09, ±1 cm)
                "A": (5.873, 4.950, 4.027, 3.104), "B": (5.873, 4.950, 4.027, 3.104), "arch": (5.873, 4.950, 4.027, 3.104)}
# 탑 오목 벽(|x| < PR, 앞면 y −H1) 띠 이음(v3.11, 47425 正面): 띠 A ±0.861 · ±1.692(가운데는 이맛돌), 띠 B 0 · ±0.852 · ±1.683
BAY_JOINTS = {"A": (0.857, 1.69), "B": (0.0, 0.855, 1.69)}
# 옆면(47426): 띠 A·B·아키트레이브가 같은 줄, 앞 모서리에서 0.716 다음 0.883 마다. 그린 범위(앞 ≈ 5.5 m) 뒤와 배면은 같은 간격으로 이어 감(__EST).
SIDE_J0, SIDE_JP = 0.716, 0.883
# 기단·창대 띠(47426 좁은 창 양옆 ±0.414 = 창 가장자리 + 0.10, 기단과 창대 띠가 같은 줄) → 창마다 양옆, 사이는 고르게 나눔(__EST)
WIN_JX = 0.10


def joint_cutter(pr):
    """벽면 y 0, x 0 자리에서 띠 겉면을 따라 JD 깊이(면에 수직)로 파는 줄눈 커터(밖으로 4 cm 여유).
    v3.12: 띠 단면을 JD 만큼 안으로 줄인 속을 창(벽면 뒤 4 mm ~ 바깥 4 cm)에서 뺀다. 예전처럼 겉선을 p 로만 옮기면
    가로 계단 면(같은 z, 예: 띠 A 4.5325)에서 커터 면과 띠 면이 같은 평면이 돼 겹친 삼각형이 생겼다(q25 날개 바깥 옆면)."""
    sec = Polygon([(-p, z) for z, p in pr] + [(0.10, pr[-1][0]), (0.10, pr[0][0])])   # 띠 단면(가로 = −p, 앞 = −; 뒤는 psweep 처럼 벽 속 0.10)
    core = sec.buffer(-JD, join_style=2)
    po = max(p for _, p in pr) + 0.04
    z0, z1 = min(z for z, _ in pr) - 0.004, max(z for z, _ in pr) + 0.004
    win = Polygon([(-po, z0), (JD - 0.002, z0), (JD - 0.002, z1), (-po, z1)])     # 뒷변 = 벽면 뒤 4 mm(속 경계와 만나는 변이 모든 띠에서 ≥ 1.5 mm)
    cut2d = win.difference(core).buffer(0)
    assert cut2d.geom_type == "Polygon", cut2d.geom_type
    return ext_x(cut2d, -JW / 2, JW / 2)


def side_runs(wins, doors):
    """날개 옆면·배면마다 (축, 면 좌표, yaw, u 범위, 1층 창·문 [(u, 반폭)])."""
    out = []
    yf, yr = B.WF - B.H1, B.WR + B.H1
    for s in (-1, 1):
        for nm, wc, o in (("wing_o", s * B.WO, s), ("wing_i", s * B.WI, -s)):
            face = wc + o * B.H1
            lows = [(w[1], B.WTYPE[w[2]]["w"] / 2) for w in wins if w[5] == nm and abs(w[3] - wc) < 1e-6 and B.WTYPE[w[2]]["z0"] < 2.5]
            dl = [((d[2] + d[3]) / 2, (d[3] - d[2]) / 2) for d in doors if d[6] == "ext" and abs(d[1] - wc) < 1e-6]
            if nm == "wing_o":
                spans = [(yf, yr)]
            else:                                                     # 안뜰면: 앞 조각(몸체 앞) · 뒤 조각(몸체 뒤)
                spans = [(yf, -B.H1), (B.BR + B.H1, yr)]
            for a, b in spans:
                out.append(("y", face, 270 if o < 0 else 90, a, b, [v for v in lows if a < v[0] < b], [v for v in dl if a < v[0] < b], nm))
        lows = [(w[1], B.WTYPE[w[2]]["w"] / 2) for w in wins if w[5] == "wing_b" and w[1] * s > 0 and B.WTYPE[w[2]]["z0"] < 2.5]
        out.append(("x", yr, 180, s * B.sh(93) - HALF, s * B.sh(93) + HALF, lows, [], "wing_b"))
    return out


def sym_belt_joints(a, b, j0=SIDE_J0, jp=SIDE_JP):
    """두 끝이 모두 모서리인 면: 양 끝에서 j0, 그 사이를 jp 에 가까운 같은 간격으로(모서리 대칭)."""
    n = max(1, round((b - a - 2 * j0) / jp))
    st = (b - a - 2 * j0) / n
    return [a + j0 + st * i for i in range(n + 1)]


def side_belt_joints(a, b, corner_first=True):
    """띠 A·B·아키트레이브: 앞 모서리에서 0.716, 다음 0.883 마다."""
    u, out = a + SIDE_J0, []
    while u < b - 0.3:
        out.append(u); u += SIDE_JP
    return out


def low_belt_joints(a, b, lows, doors):
    """기단·창대 띠: 창·문 양옆(+0.10) + 그 사이를 1.15 m 이하로 나눔, 모서리 돌 0.45."""
    edges = [a + 0.437, b - 0.437]
    for u, hw in lows:
        edges += [u - hw - WIN_JX, u + hw + WIN_JX]
    for u, hw in doors:
        edges += [u - hw - 0.53, u + hw + 0.53]                       # 47426: 문 오른쪽 이음 1.29 m
    edges = sorted(e for e in edges if a + 0.3 < e < b - 0.3)
    keep = []
    for e in edges:
        if not keep or e - keep[-1] > 0.25:
            keep.append(e)
    out = []
    solid = [(u - hw - WIN_JX, u + hw + WIN_JX) for u, hw in lows] + [(u - hw - 0.5, u + hw + 0.5) for u, hw in doors]
    for p, q in zip(keep, keep[1:]):
        out.append(p)
        if any(p >= s0 - 0.02 and q <= s1 + 0.02 for s0, s1 in solid):
            continue
        n = max(1, math.ceil((q - p) / 1.15))
        out += [p + (q - p) * i / n for i in range(1, n)]
    if keep:
        out.append(keep[-1])
    return out


def joint_ops(wins, doors):
    """띠 이음 커터 묶음: {띠 이름: [(커터 식, 점들), ...]} — merged_cutter 로 합쳐 한 번에 판다."""
    yw = B.WF - B.H1
    at = {}
    for k, us in FRONT_JOINTS.items():
        pts = []
        for s in (-1, 1):
            for u in us:
                if k == "sill" and u < 1.6:                           # .27 · 1.4175 는 창대 돌(sill_stone) 양 끝 틈이 대신한다
                    continue
                for e in ((1,) if u == 0 else (-1, 1)):
                    pts.append((s * B.sh(93) + e * u, yw, 0.0))
        at.setdefault((k, 0), []).extend(pts)
    yfl = B.FF - B.H1                                                 # 양옆 방 앞면(v3.10)
    for k, us in FLANK_JOINTS.items():
        at.setdefault((k, 0), []).extend((s * u, yfl, 0.0) for u in us for s in (-1, 1))
    for k, us in BAY_JOINTS.items():
        at.setdefault((k, 0), []).extend((s * u, -B.H1, 0.0) for u in us for s in ((1,) if u == 0 else (-1, 1)))
    for ax, face, yw_, a, b, lows, dl, nm in side_runs(wins, doors):
        pt = (lambda u: (face, u, 0.0)) if ax == "y" else (lambda u: (u, face, 0.0))
        if nm == "wing_b":                                            # 배면: 연도 좌우 대칭(모서리에서 같은 간격)
            c = (a + b) / 2
            us = [a + SIDE_J0 + SIDE_JP * i for i in range(4)]
            belts = [u for u in us if abs(u - c) > 0.62]
            belts += [2 * c - u for u in belts]
        else:
            belts = side_belt_joints(a, b)
        low = low_belt_joints(a, b, lows, dl)
        if nm == "wing_b":
            c = (a + b) / 2
            low = [u for u in low if abs(u - c) > 0.70]
        if nm == "wing_o" or (nm == "wing_i" and b > 1.0):           # v3.11 배면·바깥 옆면도 돌: 두 모서리에서 같은 간격(대칭, __EST)
            belts = sym_belt_joints(a, b)
        for k in ("A", "B", "arch"):
            at.setdefault((k, yw_), []).extend(pt(u) for u in belts)
        at.setdefault(("plinth", yw_), []).extend(pt(u) for u in low)
        ed = [u + e * (hw + WIN_JX) for u, hw in lows for e in (-1, 1)]
        at.setdefault(("sill", yw_), []).extend(pt(u) for u in low if all(abs(u - v) > 0.03 for v in ed))
    out = {}
    for (k, y_), pts in at.items():
        c = joint_cutter(BELTS[k])
        out.setdefault(k, []).append((c if not y_ else f"({c} | rot(0, 0, {y_}))", pts))
    return out


def merged_cutter(groups):
    """[(커터 식, 점들), ...] → 자리마다 놓은 커터를 모두 합친 식 하나.
    Sculta 의 일괄 cut(b, at=[...]) 은 자리마다 큰 띠 메시에 따로 불리언을 해서(한 자리 ≈ .6 s) 먼저 작은 커터끼리 합친다."""
    parts = []
    for e, pts in groups:
        if not pts:
            continue
        p0 = pts[0]
        first = f"({e} | move({f3(p0[0])}, {f3(p0[1])}, {f3(p0[2])}))"
        parts.append(f"({first} | add({e}, at={at_list(pts[1:])}))" if len(pts) > 1 else first)
    return union(parts)


def belt_breaks():
    """붙임기둥을 감싸고 나오는 띠 B · 주두 · 처마(날개 정면 4곳). 반환 (띠 B 윤곽에 더할 네모들, 주두 고리 목록, 처마 윤곽에 더할 네모들).
    띠 B·처마는 같은 단면이라 윤곽에 넣어 한 번에 sweep 하고, 주두(다른 단면)는 따로 두른 고리를 합친다.
    주두 고리 뒤(벽 속 3 cm) 면도 쇠시리를 둘러 벽 속으로 숨긴다. 속 빈 곳은 붙임기둥 몸(5.58–9.70)이 채움."""
    rb, caps, rc = [], [], []
    yw = B.WF - B.H1
    for s in (-1, 1):
        for e in (-1, 1):
            c = s * B.sh(93) + e * PILX
            rb.append((c - PILB, c + PILB, yw - BRK_B, yw + 0.03))
            caps.append(pring(c - PILH, c + PILH, yw + PILF, yw + 0.03, CAPITAL, d=0.06))
            rc.append((c - PILH, c + PILH, yw + PILF, yw + 0.03))
    return rb, caps, rc


# ---------------- 창 (치수는 B.WTYPE, 창살 나눔은 SASH) ----------------
def fan(t, ztop, half_top, n, gap=None, y1=0.04, core=False):
    """윗면 수평 벽돌 부챗살(평아치): 벽과 같은 면(5 mm 나옴). 밑면은 개구 머리보다 3 mm 아래(벽 개구와 같은 평면 방지).
    평아치(seg) 개구는 벽을 64각 원기둥(B.seg_cutter)으로 파서 현 가운데가 R(1 − cos π/64) 처진다 → 그만큼 더 내린다(v3.9 QA, WF2 1.4 mm)."""
    gap = BJW if gap is None else gap
    drop = 0.003
    if t["head"] == "seg":
        r0 = ((t["w"] / 2) ** 2 + t["rise"] ** 2) / (2 * t["rise"])
        drop += r0 * (1 - math.cos(math.pi / 64))
    return D.jack_head(dict(t, z1=t["z1"] - drop), ztop, half_top - t["w"] / 2, n, y0=-PROUD, y1=y1, g=gap / 2,
                       core=D.mcore(-PROUD) if core else None)                 # core=True: 줄눈 모르타르 속(v3.12)


# 창틀 명세(높이는 모두 지반선 기준 m; 47430 裏側窓 · 47431 · 47426). yf = 창틀 앞·뒤 면(벽 바깥면에서), yu/yl = 윗창·아랫창 가운데 깊이
#   glass = 유리 칸: (아래, 위, 깊이 이름, 가로 살 높이들), rails = (아래, 위, 깊이 이름)
SASH = {
    "R1": dict(yf=(0.327, 0.448), yu=0.357, yl=0.404, sill=(1.735, 1.822), head=3.90,
               up=(2.903, 3.824, (3.20, 3.526)), lo=(1.884, 2.84, (2.203, 2.515))),
    "RN": dict(yf=(0.327, 0.448), yu=0.357, yl=0.404, sill=(1.735, 1.818), head=3.435,
               up=(2.642, 3.364, (3.003,)), lo=(1.877, 2.578, (2.259,))),
    "WA1": dict(yf=(0.330, 0.457), yu=0.357, yl=0.404, sill=(1.735, 1.8275), head=None, fan=(3.52, 0.357), transom=(3.3925, 3.4475),
                up=(2.6575, 3.34, (3.00,)), lo=(1.91, 2.605, (2.265,))),
    "R2": dict(yf=(0.220, 0.347), yu=0.256, yl=0.303, sill=(6.110, 6.18), head=None, fan=(7.815, 0.283), transom=(7.70, 7.76),
               up=(6.983, 7.655, (7.33,)), lo=(6.235, 6.914, (6.588,))),
    "WF2": dict(yf=(0.205, 0.342), yu=0.256, yl=0.303, sill=(6.115, 6.16), head=None, fan=(7.8375, 0.283), transom=(7.7146, 7.779),
                up=(6.977, 7.671, (7.329,)), lo=(6.235, 6.929, (6.592,))),
}
SASH["RH"] = SASH["R2"]                                    # 안뜰 2층 앞 창: 창짝은 R2 와 같음(47426 유리·살 높이가 모두 ±5 mm)
# 몸체 정면(47430 表側 1:20, v3.10): 1층 BF1 = 裏側 R1 꼴(윗창·아랫창 3단 × 2열), 2층 BF2 = R2 꼴(부챗살창 2 + 띠장 + 2단 × 2열 두 짝).
#   높이는 表側 창 칸 열 평균 판독(±1 px = ±0.014), 창틀 깊이는 앞벽 斷面이 R1 · R2 와 같다.
SASH["BF1"] = dict(yf=(0.327, 0.448), yu=0.357, yl=0.404, sill=(1.735, 1.836), head=3.914,
                   up=(2.912, 3.836, (3.225, 3.538)), lo=(1.910, 2.850, (2.225, 2.548)))
SASH["BF2"] = dict(yf=(0.220, 0.347), yu=0.256, yl=0.303, sill=(6.105, 6.171), head=None, fan=(7.818, 0.283), transom=(7.71, 7.764),
                   up=(6.990, 7.672, (7.349,)), lo=(6.237, 6.923, (6.601,)))
# 몸체 가운데(47425 玄關正面 1:20, v3.10): 창 칸 가운데 열 판독. 창틀 깊이는 단면 없음 → 같은 층 벽의 날개·배면 창과 같게(__EST).
#   FA1 = 1층 반원 아치창(띠장 + 반원 부챗살창 + 2단 × 2열 두 짝, WA1 꼴), FL2 = 양옆 방 2층 · C2 = 탑 아래 2층(띠장 + 평아치 부챗살창 + 2단 × 2열, R2 꼴).
SASH["FA1"] = dict(yf=(0.330, 0.457), yu=0.357, yl=0.404, sill=(1.734, 1.784), head=None, fan=(3.52, 0.357), transom=(3.398, 3.467),
                   up=(2.600, 3.347, (2.939,)), lo=(1.838, 2.534, (2.180,)))
SASH["FL2"] = dict(yf=(0.220, 0.347), yu=0.256, yl=0.303, sill=(6.106, 6.170), head=None, fan=(7.633, 0.283), transom=(7.525, 7.578),
                   up=(6.870, 7.463, (7.181,)), lo=(6.230, 6.808, (6.516,)))
SASH["C2"] = dict(yf=(0.220, 0.347), yu=0.256, yl=0.303, sill=(6.097, 6.152), head=None, fan=(7.83, 0.283), transom=(7.738, 7.805),
                  up=(6.966, 7.680, (7.307,)), lo=(6.208, 6.898, (6.570,)))
FRV, STV, BARV, BARH = 0.0275, 0.045, 0.0175, 0.0125      # 보이는 틀 · 문살(선대) · 세로살 반폭 · 가로살 반폭


def sash_rs():
    """날개 계단참 밑 창(47427 1:100): 여닫이 두 짝(가운데 맞대 .10), 가로살 하나 2.43, 유리 1.93–2.98. 틀 깊이는 R1 과 같게(__EST)."""
    t = B.WTYPE["RS"]
    hw, zt = t["w"] / 2, t["z1"]
    y0, y1 = 0.327, 0.448
    full, inner = outline(t["w"], 1.735, zt, "flat", grow=0.004), outline(t["w"], 1.5, zt, "flat", grow=-FRV)
    gi, g0, g1, yc = hw - FRV - STV, 1.93, 2.98, 0.385
    leaf_ = sbox(-hw + FRV - 0.004, 1.80, hw - FRV + 0.004, zt - FRV + 0.004).difference(unary_union([sbox(0.05, g0, gi, g1), sbox(-gi, g0, -0.05, g1)]))
    wood = [vslab(full.difference(inner), y0, y1), vslab(leaf_, yc - 0.02, yc + 0.02),
            bx(-gi - 0.005, gi + 0.005, yc - 0.012, yc + 0.012, 2.43 - BARH, 2.43 + BARH),
            ext_x(Polygon([(0.235, 1.715), (0.235, 1.77), (0.255, 1.78), (yc - 0.02, 1.81), (y1, 1.822), (y1, 1.715)]), -hw - 0.004, hw + 0.004),
            bx(-hw - 0.004, hw + 0.004, 0.28, y1, t["z0"] - 0.004, 1.725)]
    return union(wood), union([bx(0.045, gi + 0.006, yc - 0.003, yc + 0.003, g0 - 0.006, g1 + 0.006), bx(-gi - 0.006, -0.045, yc - 0.003, yc + 0.003, g0 - 0.006, g1 + 0.006)])


# v3.10 계단실 창 BS1(47428 窓外面 · 窓内面 · 斷面 1:20). 가로 75.9 px/m(47430 과 같은 종이 늘음: 벽 두께 33 px → .46 = T1,
#   둘레 돌 ±50 · ±43 · 개구 ±35 px 가 47430 BF1 과 px 까지 같다), 세로 70.48 px/m(GZ28). 원점 = 벽 바깥면 · 창 가운데.
#   여닫이 두 짝(가운데 기둥 ±.053 · 유리 .092–.408, 3단: 살 2.213 · 2.540) + 띠장 2.937–3.065 + 위는 테 두른 막힌 판(계단참 3.41 이 뒤로 지남).
#   깊이(斷面): 아래 틀 .316–.435 · 창짝 가운데 .382 · 기둥 .340–.435 · 띠장 .224–.435 · 막힌 판 틀 .198–.329(판 .250) · 안벽 .461.
#   안쪽(窓内面): 둘레 테 ±.567(안 ±.461), 위 3.065 · 안 3.036, 창 밑 판(stool) ±.553 · 1.788–1.830 · 앞 .487, 밑 판(apron) 1.660–1.745.
BS1 = dict(fr=(0.316, 0.435), leaf_y=0.382, mull=(0.053, 0.340), glass=(0.092, 0.408, 1.873, 2.880), bars=(2.213, 2.540),
           sill=(1.735, 1.80), transom=(2.937, 3.065, 0.224), blind=(0.198, 0.329, 0.250), trim=(0.567, 0.461, 3.065, 3.036, 0.481),
           stool=(0.553, 1.788, 1.830, 0.487), apron=(0.50, 1.660, 1.786, 0.476))   # apron 위 1.745–1.788 은 쇠시리 띠 → 판 밑까지 한 덩이


def sash_bs1():
    t, s = B.WTYPE["BS1"], BS1
    hw, zs = t["w"] / 2, t["z1"]
    ov, th = 0.004, 0.020
    zb, zl = s["sill"]
    ta, tb, ty = s["transom"]
    y0, y1 = s["fr"]
    b0, b1, bp = s["blind"]
    full = outline(t["w"], zb, zs, "flat", grow=0.004)
    inner = outline(t["w"], zb - 0.2, zs, "flat", grow=-FRV)
    ring = full.difference(inner)
    wood = [vslab(ring.intersection(sbox(-2, 0, 2, tb)), y0, y1),                  # 아래 틀(창짝 자리)
            vslab(ring.intersection(sbox(-2, tb, 2, 20)), b0, b1)]                 # 위 틀(막힌 판 자리, 앞으로 나옴)
    ix = hw - FRV
    # 막힌 판: 테(.035) + 판
    wood.append(vslab(sbox(-ix - ov, tb, ix + ov, zs - FRV + ov).difference(sbox(-ix + 0.035, tb + 0.035, ix - 0.035, zs - FRV - 0.035)), b0 + 0.017, b1))
    wood.append(vslab(sbox(-ix, tb + 0.03, ix, zs - FRV - 0.03), bp, b1))
    # 띠장
    wood.append(bx(-ix - ov, ix + ov, ty, y1, ta, tb))
    # 가운데 기둥
    m, my = s["mull"]
    wood.append(bx(-m, m, my, y1, zl - 0.01, ta + 0.003))
    # 여닫이 두 짝
    g0, g1, gz0, gz1 = s["glass"]
    yc = s["leaf_y"]
    glass = []
    for e in (-1, 1):
        lo, hi = sorted((e * (m - 0.002), e * (ix + ov)))
        glo, ghi = sorted((e * g0, e * g1))
        leaf = sbox(lo, zl - 0.004, hi, ta + 0.003).difference(sbox(glo, gz0, ghi, gz1))
        wood.append(vslab(leaf, yc - th, yc + th))
        for zb_ in s["bars"]:
            wood.append(bx(glo - 0.005, ghi + 0.005, yc - 0.012, yc + 0.012, zb_ - BARH, zb_ + BARH))
        glass.append(bx(glo - 0.006, ghi + 0.006, yc - 0.003, yc + 0.003, gz0 - 0.006, gz1 + 0.006))
    # 나무 문지방(돌 창대 위)
    yb = y0 - 0.092
    wood.append(ext_x(Polygon([(yb, zb - 0.02), (yb, zb + 0.035), (yb + 0.02, zb + 0.045), (yc - 0.02, zl - 0.012), (y1, zl), (y1, zb - 0.02)]),
                      -hw - ov, hw + ov))
    # 안쪽 둘레 테 · 창 밑 판 · 밑 판(窓内面)
    ro, ri, rt, rti, ry = s["trim"]
    yw = B.T1 - 0.003                                                        # 안벽(.46) 속 3 mm 부터
    wood.append(vslab(sbox(-ro, s["stool"][2] - 0.002, ro, rt).difference(sbox(-ri, 1.0, ri, rti)), yw, ry))
    so, sz0, sz1, sy = s["stool"]
    wood.append(bx(-so, so, y1 - 0.01, sy, sz0, sz1))
    ao, az0, az1, ay = s["apron"]
    wood.append(bx(-ao, ao, yw, ay, az0, az1 + 0.004))
    return union(wood), union(glass)


def sash(kind):
    """오르내리창(틀·윗창·아랫창·부챗살창·문지방). 원점 = 벽 바깥면·창 가운데, z = 지반선. 반환 (나무, 유리)."""
    if kind == "RS":
        return sash_rs()
    if kind == "BS1":
        return sash_bs1()
    t, s = B.WTYPE[kind], SASH[kind]
    hw, hd, ri, zs = t["w"] / 2, t["head"], t.get("rise", 0.0), t["z1"]
    zb = s["sill"][0]
    y0, y1 = s["yf"]
    full = outline(t["w"], zb, zs, hd, ri, grow=0.004, n=24)                 # 개구보다 4 mm 크게(틀이 벽에 물림)
    inner = outline(t["w"], zb - 0.2, zs, hd, ri, grow=-FRV, n=24)
    wood = [vslab(full.difference(inner), y0, y1)]
    glass = []
    gi = hw - FRV - STV                                                       # 유리 반폭 ≈ 0.385–0.39
    th = 0.020                                                                # 창짝 반두께
    top = inner.bounds[3]
    z_up1 = s["transom"][0] if "transom" in s else s["head"] - FRV            # 윗창 윗끝
    ov = 0.004

    def pane(y, zlo, zhi, zg0, zg1, bars):
        """창짝 하나: 바깥 zlo..zhi, 유리 zg0..zg1, 가로 살."""
        ring = sbox(-hw + FRV - ov, zlo, hw - FRV + ov, zhi).difference(sbox(-gi, zg0, gi, zg1))
        wood.append(vslab(ring, y - th, y + th))
        wood.append(bx(-BARV, BARV, y - 0.014, y + 0.014, zg0 - 0.005, zg1 + 0.005))
        for zb_ in bars:
            wood.append(bx(-gi - 0.005, gi + 0.005, y - 0.012, y + 0.012, zb_ - BARH, zb_ + BARH))
        glass.append(bx(-gi - 0.006, gi + 0.006, y - 0.003, y + 0.003, zg0 - 0.006, zg1 + 0.006))
    g0, g1, bars = s["up"]
    h0, h1, bars2 = s["lo"]
    pane(s["yu"], h1, z_up1 + ov, g0, g1, bars)                               # 윗창(만남대 = 아랫창 윗대와 같은 높이)
    pane(s["yl"], s["sill"][1] - 0.02, g0, h0, h1, bars2)                     # 아랫창
    if "transom" in s:
        za, zt = s["transom"]
        wood.append(bx(-hw + FRV - ov, hw - FRV + ov, y0 - 0.012, y1 - 0.01, za, zt))     # 띠장
        zg, yg = s["fan"]
        fo = outline(t["w"], zt - 0.01, zs, hd, ri, grow=-FRV + ov, n=24)
        fi = outline(t["w"], zg, zs, hd, ri, grow=-FRV - STV, n=24).intersection(sbox(-2, zg, 2, 20))
        wood.append(vslab(fo.difference(fi), yg - th, yg + th))
        wood.append(vslab(sbox(-BARV, zg - 0.005, BARV, 20).intersection(fi.buffer(0.005)), yg - 0.014, yg + 0.014))
        glass.append(vslab(fi.buffer(0.006, join_style=2), yg - 0.003, yg + 0.003))
    # 나무 문지방(앞으로 내밀고 물매): 돌 창대 위 → 아랫창 밑대 밑
    z0_, z1_ = s["sill"]
    yb = y0 - (0.092 if y0 > 0.3 else 0.018)
    wood.append(ext_x(Polygon([(yb, z0_ - 0.02), (yb, z0_ + 0.035), (yb + 0.02, z0_ + 0.045), (s["yu"] - 0.02, z1_ - 0.012), (y1, z1_), (y1, z0_ - 0.02)]),
                      -hw - ov, hw + ov))
    if t["z0"] < z0_ - 0.03:                                                  # 1층: 돌 창대 뒤(안쪽) 밑틀 — 개구 바닥까지 메움
        wood.append(bx(-hw - ov, hw + ov, 0.28, y1, t["z0"] - 0.004, z0_ - 0.01))
    return union(wood), union(glass)


def stone_sill_2f():
    """2층 옆·뒤 창대 돌(47430 裏側): 개구 폭, 벽과 같은 면, 5.93–6.118, 윗면 살짝 물매."""
    hw = B.WTYPE["R2"]["w"] / 2
    return ext_x(Polygon([(-PROUD, 5.93), (-PROUD, 6.112), (0.235, 6.124), (0.235, 5.93)]), -hw - 0.002, hw + 0.002)


SILL_F = {"R1": 1.67, "RN": 1.67, "RS": 1.67, "WA1": 1.6975,              # 1층 창대 윗면의 앞 높이(47430 裏側 斷面 · 47431 斷面)
          "FA1": 1.718}                                                   # v3.10 FA1: 斷面 없음, 47425 입면의 창 밑 앞선이 띠 앞 윗선과 같은 줄(1.701 · 옆 1.702) → 띠 앞 윗면 높이(__EST)
SILL_JX = {"WA1": 0.116, "FA1": 0.1315}                                   # 창대 돌 이음 = 개구 옆 + (정면 47431 ±.574, 옆면 47426 ±.414 = +.10, 47425 FA1 ±.5615)


def belt_poly(pr, back=0.05, off=0.0):
    """띠 단면 (y, z) 다각형(벽 속 back 까지). off = 앞면을 안으로 물린 양(줄눈 바닥)."""
    pts = [(-(p - off), z) for z, p in pr if p > IN]
    za, zb = pts[0][1] + off, pts[-1][1] - off
    return Polygon([(back, za)] + [(y, min(max(z, za), zb)) for y, z in pts] + [(back, zb)]).buffer(0)


def sill_stone(kind):
    """1층 창대 = 창대 띠의 창 자리 돌 한 장(47430·47431 斷面, 47426 이음): 띠 단면 + 개구 자리 윗면은 앞 z_front → 안 1.748 물매, 벽 속 .285 까지.
    양 끝 4 mm 씩 떼어 줄눈(8 mm)을 만들고, JD 들어간 속살이 이웃 띠 속 2 mm 까지 들어가 틈으로 벽이 비치지 않는다."""
    hw, jx, zf = B.WTYPE[kind]["w"] / 2, SILL_JX.get(kind, WIN_JX), SILL_F[kind]
    e = hw + jx
    yb, zb = 0.285, 1.748
    k = (zb - zf) / (yb + 0.09)
    z = lambda y: zf + k * (y + 0.09)
    # 속살(줄눈 바닥): 띠 단면을 사방으로 JD 들임 → 이웃 띠 속 2 mm 에서 띠의 단·뒷면과 같은 평면이 생기지 않음(v3.9 QA)
    core = belt_poly(SILLB).buffer(-JD, join_style=2)
    body = union([ext_x(belt_poly(SILLB), -e + JW / 2, e - JW / 2), ext_x(core, -e - JW / 2 - 0.002, e + JW / 2 + 0.002)])
    # 창 자리 홈: 벽 앞(벽면 .5 mm 앞까지)은 개구 폭, 벽 속은 개구 옆면에서 1.5 mm 물림(묻힌 단 면이 벽 개구 옆면과 겹치지 않게).
    #   속 덩이는 ±(hw+1 mm): 창틀 옆면(개구 옆 +4 mm)과 3 mm 띄움(v3.14: +2.5 mm 는 3자리 반올림으로 +3 mm 가 돼 1 mm 뿐이었음)
    npoly = Polygon([(-0.20, z(-0.20)), (0.06, z(0.06)), (0.06, 1.90), (-0.20, 1.90)])
    notch = union([ext_x(npoly.intersection(sbox(-0.30, 0.0, -0.0005, 3.0)), -hw, hw),
                   ext_x(npoly.intersection(sbox(-0.001, 0.0, 0.30, 3.0)), -hw - 0.0015, hw + 0.0015)])
    deep = ext_x(Polygon([(0.03, 1.56), (0.03, z(0.03)), (yb, zb), (yb, 1.56)]), -hw - 0.001, hw + 0.001)
    return f"(({body} | cut({notch})) | add({deep}))"


def sill_gap(kind):
    """창대 돌 자리만큼 창대 띠를 비우는 커터."""
    e = B.WTYPE[kind]["w"] / 2 + SILL_JX.get(kind, WIN_JX)
    return bx(-e - JW / 2, e + JW / 2, -0.30, 0.20, 1.40, 1.80)


# ---------------- 환기구 (47430 裏側 · 47431 정면) ----------------
VENT = dict(zs=0.41, r0=0.25, r1=0.48, notch=0.23, zn=0.345)            # 보통(47430): 시작 .41, 기단 홈 ±.23
VENT_F = dict(zs=0.447, r0=0.25, r1=0.4695, notch=0.218, zn=0.353)      # 날개 정면(47431)
VENT_D = 0.236                                                           # 쇠살 깊이(47430 斷面 x 1055)


def vent_parts(v, nb=21):
    """반환 (벽돌 홍예, 기단 윗면 물매, 쇠살, 어두운 속, 굴 커터, 기단 홈 커터, 줄눈 모르타르 속).
    홍예: 벽돌 nb = 21 장(47431). v3.12: 아치 벽돌 질감에 쌓기 무늬가 없어(사용자 지시 2026-12-19) 방사 이음 20 줄(폭 JW)로 나눈 낱장으로 만들고
    틈 뒤에 흰 모르타르 속을 둔다(벽면 앞, 다른 아치와 같은 규칙). 낱장이라 장마다 색이 따로 간다(v3.12b)."""
    zs, r0, r1 = v["zs"], v["r0"], v["r1"]
    rj = []
    for j in range(1, nb):
        a = math.pi * j / nb
        c, s_ = math.cos(a), math.sin(a)
        rj.append(LineString([(c * (r0 - 0.02), zs + s_ * (r0 - 0.02)), (c * (r1 + 0.02), zs + s_ * (r1 + 0.02))]).buffer(BJW / 2, cap_style=2))
    pcs = wedge(0, zs, r0, r1, 0, 180, 2 * nb).difference(unary_union(rj))     # v3.12b: 21 장 낱장(장마다 색 · 그라데이션, 사용자 지시 2026-12-20) — 틈은 모르타르 속이 메움
    assert pcs.geom_type == "MultiPolygon" and len(pcs.geoms) == nb, (pcs.geom_type, len(getattr(pcs, "geoms", [])))
    ring = union([vslab(g, -PROUD, 0.06) for g in pcs.geoms])
    a0 = 90.0 / nb                                                             # 속은 첫 벽돌 가운데부터(q27: 시작선까지 두면 기단 윗면 · 이음 홈 벽과 1 mm 안에서 겹침)
    rcore = D.mortar_slab(wedge(0, zs, r0, r1, a0, 180 - a0, 2 * nb - 1).buffer(-D.MORTAR_IN, join_style=2), *D.mcore(-PROUD))
    hole = Polygon(arcp(0, zs, r0 + 0.004, 0, 180, 24) + [(-r0 - 0.004, v["zn"] + 0.02), (r0 + 0.004, v["zn"] + 0.02)])
    tunnel = vslab(hole, -0.10, 0.31)
    notch = bx(-v["notch"], v["notch"], -0.12, 0.10, v["zn"], 0.60)
    # 굴 바닥 = 기단 돌 윗면(앞 .34 → 안 .375 물매, 47430 斷面)
    ledge = ext_x(Polygon([(-0.0605, 0.20), (-0.0605, v["zn"] - 0.004), (VENT_D + 0.03, v["zn"] + 0.034), (VENT_D + 0.03, 0.20)]), -v["notch"] + 0.0, v["notch"])
    # 쇠살: 바깥 테 + 안 테(조각 이음) + 종려잎 + 꼭대기 고리 (47431 입면; 다른 환기구는 같은 쇠살로 봄, __EST)
    w = 0.011
    ln = lambda pts, ww=w: LineString(pts).buffer(ww / 2, quad_segs=2)
    sh = [Polygon(arcp(0, zs, r0 + 0.002, 0, 180, 24)).difference(Polygon(arcp(0, zs, r0 - 0.014, 0, 180, 24))),
          Polygon(arcp(0, zs, 0.203, 0, 180, 20)).difference(Polygon(arcp(0, zs, 0.190, 0, 180, 20))),
          sbox(-r0 - 0.002, zs - 0.03, r0 + 0.002, zs + 0.006)]
    for a in (18, 48, 72, 108, 132, 162):                                     # 두 테 사이 이음쇠
        c, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
        sh.append(ln([(0.195 * c, zs + 0.195 * s_), (0.24 * c, zs + 0.24 * s_)], 0.02))
    z = lambda q: zs + q
    sh.append(LineString(arcp(0, z(0.215), 0.026, 0, 360, 12)).buffer(0.005, quad_segs=2))                     # 꼭대기 고리
    for e in (-1, 1):
        m = lambda pts: [(e * x_, z(q)) for x_, q in pts]
        sh += [ln(m([(0.006, 0.0), (0.008, 0.06), (0.022, 0.115), (0.055, 0.165), (0.085, 0.183), (0.094, 0.165), (0.080, 0.130), (0.045, 0.095), (0.012, 0.075)])),
               ln(m([(0.012, 0.075), (0.060, 0.095), (0.105, 0.120), (0.140, 0.128), (0.150, 0.105), (0.130, 0.080), (0.085, 0.070), (0.030, 0.062)])),
               ln(m([(0.010, 0.060), (0.055, 0.045), (0.105, 0.030), (0.150, 0.035), (0.165, 0.065), (0.150, 0.085)])),
               ln(m([(0.014, 0.045), (0.045, 0.005), (0.080, 0.020), (0.060, 0.045), (0.030, 0.050)])),
               ln(m([(0.100, 0.004), (0.125, 0.022), (0.170, 0.004)]))]
    sh.append(ln([(0.0, z(0.07)), (0.0, z(0.19))]))
    iron = union([vslab(q, VENT_D - 0.008, VENT_D + 0.008) for q in sh])     # 조각마다 판(구멍 많은 한 판은 Sculta 삼각분할이 깨짐)
    dark = vslab(Polygon(arcp(0, zs, r0 - 0.002, 0, 180, 24) + [(-r0 + 0.002, v["zn"] - 0.01), (r0 - 0.002, v["zn"] - 0.01)]), 0.290, 0.320)
    return ring, ledge, iron, dark, tunnel, notch, rcore


# ---------------- 날개 정면 원형 (47431) ----------------
WX1, WX2 = 0.8385, 0.6745          # 1층·2층 창 가운데 |x|
SLAB = (1.143, 8.643, 8.918)       # 2층 창 위 긴 판의 들어간 칸(바깥 윤곽)
APR = (0.325, 1.02, 5.625, 5.892)  # 앞치마 들어간 판(바깥 윤곽)


def leaf(cx, cz, w, h, deg=0.0, n=4):
    """월계 잎 모양(렌즈) 다각형."""
    pts = [(w / 2 * math.sin(math.pi * i / n), -h / 2 + h * i / n) for i in range(n + 1)]
    pts += [(-x, z) for x, z in pts[1:-1][::-1]]
    a = math.radians(deg)
    return Polygon([(cx + x * math.cos(a) - z * math.sin(a), cz + x * math.sin(a) + z * math.cos(a)) for x, z in pts])


def pilaster(c):
    """붙임기둥 한 짝의 돌(가운데 x = c). 입면 47431 · 側面 상세 · 平面(들어간 판, 오목 모접기)."""
    out = [bx(c - PILB, c + PILB, -0.187, 0.02, 4.935, 5.17),                  # 띠 B 아래 덩이
           bx(c - PILB, c + PILB, -0.175, 0.02, 5.35, 5.592)]                  # 밑 덩이
    body = bx(c - PILH, c + PILH, PILF, 0.02, 5.58, 9.70)
    cuts = []
    # 긴 들어간 판: 바깥 ±.3035, 안 ±.27, z 5.853(안 5.887) → 8.368, 가운데 |dx| < .0955 는 8.264 까지
    r = recess(c - 0.3035, c + 0.3035, 5.853, 8.60, PILF, 0.025, 0.034)
    cuts.append(f"({r} | intersect({bx(c - 0.40, c + 0.40, -0.30, 0.0, 5.80, 8.368)}) | cut({bx(c - 0.0955, c + 0.0955, -0.30, 0.0, 8.264, 8.40)}))")
    # 위 장식: 새긴 띠(들어간 바탕 .012 + 잎 돋을새김) — 윗 띠 |dx| .0435–.303 z 9.005–9.118, 옆 띠 |dx| .19–.303 z 8.727–9.118 · 8.368–8.634 (깊이·잎 모양 __EST)
    lv = []
    yo0, yo1 = PILF + 0.003, PILF + 0.02
    for g in (-1, 1):
        strip = unary_union([sbox(0.0435, 9.005, 0.3035, 9.118), sbox(0.19, 8.727, 0.3035, 9.06), sbox(0.19, 8.375, 0.3035, 8.634)])
        strip = translate(sscale(strip, xfact=g, origin=(0, 0)), c)
        cuts.append(vslab(strip, -0.30, PILF + 0.012))
        x3 = [0.208, 0.2467, 0.2855]
        for zc, h in ((8.438, 0.122), (8.567, 0.122), (8.795, 0.128), (8.932, 0.128)):
            lv += [leaf(c + g * x, zc, 0.034, h) for x in x3]
        lv += [leaf(c + g * 0.118, 9.0615 + d, 0.033, 0.135, 90) for d in (-0.0365, 0.0, 0.0365)]
        for dg in (45, -45):                                                   # 모서리: 엇걸린 잎
            lv += [leaf(c + g * 0.2467, 9.0615, 0.034, 0.150, dg)]
    # 가로 이음: 앞면·옆면·판 바닥
    js = []
    for z in (6.20, 6.81, 7.415, 8.023, 8.634):
        a, b = z - JW / 2, z + JW / 2
        js += [bx(c - PILH - 0.02, c + PILH + 0.02, -0.25, PILF + JD, a, b),
               bx(c - PILH - 0.02, c - PILH + JD, -0.25, 0.03, a, b), bx(c + PILH - JD, c + PILH + 0.02, -0.25, 0.03, a, b)]   # 옆 이음은 묻힌 .02 까지 관통(QA)
        if z < 8.3:
            js.append(bx(c - 0.27, c + 0.27, -0.25, PILF + 0.025 + JD, a, b))
    out.append(f"({body} | cut({union(cuts)}) | add({union([vslab(l, yo0, yo1) for l in lv])}) | cut({union(js)}))")
    # 까치발 2 + 작은 덩이 + 방울(側面 상세: 아래 덩이 면에서 이어지는 곡선)
    sp = [(4.332, -0.064), (4.412, -0.100), (4.537, -0.141), (4.662, -0.168), (4.787, -0.182), (4.945, -0.186)]
    for d in (-0.222, 0.222):
        x = c + d
        bd = ext_x(Polygon([(0.02, 4.32)] + [(-0.064, 4.32)] + [(y, z) for z, y in sp] + [(0.02, 4.945)]), x - 0.1315, x + 0.1315)
        fl = []
        for k in (-0.055, 0.055):
            fl.append(ext_x(Polygon([(-0.30, 4.30), (-0.064 + 0.022, 4.30)] + [(y + 0.022, z) for z, y in sp] + [(-0.30, 4.945)]), x + k - 0.0275, x + k + 0.0275))
        out.append(f"({bd} | cut({union(fl)} | intersect({bx(x - 0.2, x + 0.2, -0.4, 0.1, 4.3275, 4.936)})))")
        out.append(bx(x - 0.16, x + 0.16, -0.065, 0.02, 4.21, 4.3275))
        for k in (-0.078, 0.078):
            xz = vslab(Polygon([(x + k - 0.055, 4.07), (x + k + 0.055, 4.07), (x + k + 0.025, 4.215), (x + k - 0.025, 4.215)]), -0.20, 0.05)
            yz = ext_x(Polygon([(-0.085, 4.07), (0.02, 4.07), (0.02, 4.215), (-0.05, 4.215)]), x + k - 0.1, x + k + 0.1)
            out.append(f"({xz} | intersect({yz}))")
    return out


def front_2f_stone():
    """2층 창 둘레 돌: 창대 · 앞치마(들어간 판 2 · 세로 홈 3) · 창 위 긴 판. 벽과 같은 면인 곳은 5 mm 나옴."""
    e = 1.4295                                                                 # 붙임기둥 속 1 cm 까지
    out = []
    # 창대: 창 자리(개구 ±.454)는 윗면 물매(앞 6.0875 → 안 6.125), 나머지는 6.115 → 벽 6.135
    low = ext_x(Polygon([(0.02, 5.962), (-0.05, 5.97), (-0.09, 5.998), (-0.09, 6.0875), (0.215, 6.1255), (0.215, 6.0), (0.02, 6.0)]), -e, e)
    stool = Polygon([(0.012, 6.05), (-0.0895, 6.05), (-0.0895, 6.115), (0.0, 6.135), (0.012, 6.137)])
    edge_cut = union([bx(x - 0.002, x + 0.002, -0.0005, 0.30, 5.9, 6.2) for x in (-WX2 - 0.454, -WX2 + 0.454, WX2 - 0.454, WX2 + 0.454)])
    keep = [f"({ext_x(stool, a, b)} | cut({edge_cut}))" for a, b in ((-WX2 + 0.454, WX2 - 0.454), (WX2 + 0.454, e), (-e, -WX2 - 0.454))]   # 묻힌 끝면이 창 옆면과 겹치지 않게(QA)
    clip = union([bx(a, b, 0.0, 0.30, 5.9, 6.2) for a, b in ((-WX2 + 0.456, WX2 - 0.456), (WX2 + 0.456, e + 0.1), (-e - 0.1, -WX2 - 0.456))])
    sill = f"(({low} | cut({clip})) | add({union(keep + [ext_x(Polygon([(0.02, 5.962), (-0.04, 5.97), (-0.08, 6.0), (-0.08, 6.08), (0.02, 6.09)]), -e, e)])}))"
    out.append(sill)
    # 아래 띠 · 가운데/양끝 덩이 · 들어간 판
    out.append(ext_x(Polygon([(0.02, 5.35), (-0.08, 5.35), (-0.08, 5.49), (-0.065, 5.545), (0.02, 5.552)]), -e, e))
    fl = []
    for x in (-0.083, 0.0, 0.083):
        cap = unary_union([sbox(x - 0.021, 5.629, x + 0.021, 5.921), Polygon(arcp(x, 5.629, 0.021, 180, 360, 8)), Polygon(arcp(x, 5.921, 0.021, 0, 180, 8))])
        fl.append(vslab(cap, -0.10, -0.055 + 0.020))
    # v3.14 뒷면 0.015: bx 3자리 반올림으로 0.02 → 0.0195 가 되어 창대 뒷면(0.02)과 0.5 mm(sculta 0.4.7 겹침 검사)
    out.append(f"({bx(-0.2225, 0.2225, -0.055, 0.015, 5.54, 5.975)} | cut({union(fl)}))")
    for s in (-1, 1):
        out.append(bx(*sorted((s * 1.13, s * e)), -0.055, 0.015, 5.54, 5.975))
        x0, x1 = sorted((s * 0.215, s * 1.14))
        r0, r1 = sorted((s * APR[0], s * APR[1]))
        out.append(f"({bx(x0, x1, -PROUD, 0.085, 5.54, 5.972)} | cut({recess(r0, r1, APR[2], APR[3], -PROUD, 0.04 + PROUD, 0.0325)}))")
    # 긴 판: 들어간 칸 깊이 .045, 빗면
    sl = bx(-e, e, -PROUD, 0.085, 8.567, 8.998)
    out.append(f"({sl} | cut({recess(-SLAB[0], SLAB[0], SLAB[1], SLAB[2], -PROUD, 0.045 + PROUD, 0.033)}))")
    # 이음: 창대·아래 띠 x 0, 긴 판 ±.476
    js = [bx(-JW / 2, JW / 2, -0.12, -0.084, 5.95, 6.125), bx(-JW / 2, JW / 2, -0.12, -0.074, 5.34, 5.5)]
    for s in (-1, 1):
        x = s * 0.476
        js += [bx(x - JW / 2, x + JW / 2, -0.05, -0.002, 8.56, 9.01), bx(x - JW / 2, x + JW / 2, -0.05, 0.045 + JD, 8.678, 8.887)]   # 바닥은 벽면 2 mm 앞(QA)
    return [f"({union(out)} | cut({union(js)}))"]


def front_1f_arch(xc, ri=0.4575, ro=0.685, z0=3.505, zo=3.53, zb=3.43, zs=None):
    """1층 반원 아치(47431): 안 r .4575(중심 z 3.505), 바깥 r .685(중심 z 3.53), 한쪽 14개(시작선 밑 한 켜 + 13) + 이맛돌 셋.
    몸체 양옆 방 FA1(47425, v3.10)도 같은 꼴: 안 r .43 · 바깥 r .664 동심(중심 3.499), 시작선 밑 켜 3.41–3.474(옆 벽 켜와 같은 줄).
    zs = 시작선 밑 켜 윗면(기본 = 홍예 중심 높이). zs < z0 이면 첫 장이 zs 까지 내려온다(안 = 개구 옆면, 바깥 = 연직).
    반환 (벽돌 고리 목록, 돌 이맛돌 목록, 줄눈 모르타르 속): 고리는 창틀 위 아치 벽돌(사용자 결정 2026-12-18, 형상), 이맛돌은 돌.
    속(v3.12)은 벽돌 · 이맛돌 윤곽을 함께 메워 이맛돌 옆 줄눈도 흰색."""
    r0, r1, z1c = ri - 0.003, ro, zo                                             # 안 반지름은 벽 개구보다 3 mm 작게
    zs = z0 if zs is None else zs
    out, stone, polys = [], [], []
    ag = math.degrees(BJW / 2 / r0)
    a_end = math.degrees(math.acos(0.1075 / r0))                                # 이맛돌 옆면이 안둘레와 만나는 각
    def ray(a):
        """안 원호 점, 바깥 원호(중심 z1c) 점 — 이음은 안 원호 중심에서 방사."""
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        dz = z0 - z1c
        t = -dz * s + math.sqrt(max(r1 * r1 - (dz * c) ** 2, 0.0))
        return (r0 * c, z0 + r0 * s), (t * c, z0 + t * s)
    low = zs < z0 - 1e-6
    for e in (-1, 1):
        n = 13
        for i in range(n):
            a, b = a_end * i / n + ag, a_end * (i + 1) / n - ag * 0.9
            if i == 0 and low:
                a = 0.0
            m = [a + (b - a) * k / 2 for k in range(3)]
            pts = [ray(v)[1] for v in m] + [ray(v)[0] for v in m[::-1]]
            if i == 0 and low:                                                   # 첫 장: 시작선 밑 켜 윗줄(zs)까지
                pts = [(r0, zs + BJW / 2), (ray(0.0)[1][0], zs + BJW / 2)] + pts
            polys.append(Polygon([(xc + e * x, z) for x, z in pts]))
            out.append(vslab(polys[-1], -PROUD, 0.06))
        xa_, xb_ = sorted((xc + e * r0, xc + e * r1))
        out.append(bx(xa_, xb_, -PROUD, 0.06, zb, zs - BJW / 2))          # 시작선 밑 한 켜
        polys.append(sbox(xa_, zb, xb_, zs - BJW / 2))
    # 이맛돌: 가운데(앞으로 휘어 나옴 .015 → .085) + 양옆(띠 A 오목 쇠시리 밑에서 끝, 거의 벽면 .022)
    in_arc = lambda x: z0 + math.sqrt(r0 * r0 - x * x)
    g = BJW / 2
    xs = [-0.055 + g, 0.0, 0.055 - g]
    key = Polygon([(xc + x, in_arc(x)) for x in xs] + [(xc + 0.115 - g, 4.5325), (xc - 0.115 + g, 4.5325)])
    side_prof = Polygon([(0.06, 3.90), (-0.013, 3.90), (-0.015, 3.95), (-0.034, 4.08), (-0.055, 4.21), (-0.071, 4.38), (-0.0785, 4.5325), (0.06, 4.5325)])
    stone.append(f"({vslab(key, -0.20, 0.06)} | intersect({ext_x(side_prof, xc - 0.3, xc + 0.3)}))")
    for e in (-1, 1):
        st = Polygon([(xc + e * (0.055 + g), in_arc(0.055 + g)), (xc + e * (0.1075 - g), in_arc(0.1075 - g)), (xc + e * (0.236 - g), 4.4875), (xc + e * (0.1055 + g), 4.4875)])
        stone.append(vslab(st, -0.021, 0.06))
        polys.append(st)
    polys.append(key)
    core = D.mortar_slab(D.mortar_env(polys, 0.009), *D.mcore(-PROUD))
    return out, stone, core


# 난간벽 단면 = (z, 벽 바깥면에서 안으로 물러난 깊이) → pblock 의 p = −깊이. 앞·ㄱ자 옆·안쪽 끝이 모두 같은 단면(47431 正面 모서리·왼쪽위 단면·斷面)
PARA = prof((10.02, 0.01), (10.42, 0.01), (10.445, -0.02), (10.45, -0.035), (10.495, -0.06, "ovolo"), (10.50, -0.07), (10.525, -0.087),
            (10.985, -0.087), (11.01, -0.04, "cove"), (11.085, -0.04), (11.085, -0.015), (11.12, -0.015))
PARA_TOP = [(11.10, -0.08), (11.27, -0.08)]                                     # 머리돌(모서리 ~ 받침기둥)
PARA_T = 0.34                                                                   # 뒤면 깊이
PARA_R = [(9.9, 0.0), (10.587, 0.0), (10.587, -0.045), (10.66, -0.045), (10.66, 0.0), (11.165, 0.0), (11.165, -0.03), (11.24, -0.03), (11.275, 0.01), (11.40, 0.01)]   # 뒤 물끊기
PARA_IN = 0.698                                                                 # 안쪽 끝 기준선(판 ±.785 · 밑돌 ±.692 · 갓 ±.737/.713)
RET_B, RET_P, RET_S = 1.115, 0.62, 0.87                                         # ㄱ자 옆: 밑돌 끝 · 판 끝 · 오목 곡선 아래 끝(左側面 658.3/665.5/662 px)


def parapet(e):
    """난간벽 한쪽(e = ±1): 앞(받침기둥 뒤로 이어져 ±.785 에서 끝남) + ㄱ자 옆 되돌림. 반환 (몸 식, 이음 목록)."""
    xa, xb = sorted((e * PARA_IN, e * HALF))
    out_s, in_s = ("X", "x") if e > 0 else ("x", "X")
    solid = pblock(xa, xb, 0.0, RET_B, PARA, "xXy")
    # 머리돌: 모서리 ~ 받침기둥 속
    ta, tb = sorted((e * PEDX, e * HALF))
    top = pblock(ta, tb, 0.0, RET_P + 0.0, PARA_TOP, out_s + "y")
    # 속 비우기(뒤 단면)
    va, vb = (xa - 1.0, xb - PARA_T) if e > 0 else (xa + PARA_T, xb + 1.0)
    void = pblock(va, vb, PARA_T, RET_B + 1.0, [(z, p) for z, p in PARA_R], out_s + "y")
    # 옆 되돌림 뒤끝: 밑돌 위는 (.87, 10.60) → (.62, 10.97) 오목하게 줄고, 갓은 .05/.075 더 나간다
    sw = [(RET_S, 10.60)] + [(y, z) for z, y in curve(10.60, RET_S, 10.97, RET_P, "cove", 6)]
    end = Polygon([(RET_S, 10.5255)] + sw + [(RET_P, 10.985), (RET_P + 0.047, 11.01), (RET_P + 0.047, 11.085), (RET_P + 0.072, 11.085), (RET_P + 0.072, 11.1205), (RET_P + 0.0, 11.1205),
                   (RET_P + 0.0, 11.5), (3.0, 11.5), (3.0, 10.5255)])
    cutend = ext_x(end, *sorted((e * (HALF - 0.8), e * (HALF + 0.3))))
    return f"(({solid} | add({top})) | cut({void}) | cut({cutend}))"


def parapet_joints(e):
    """세로 이음: 밑돌·쇠시리 ±2.95, 판 ±2.45·±3.435, 갓+머리돌 ±2.95 (앞) — 옆면은 ㄱ자 대칭(모서리에서 같은 거리)."""
    js = []
    h = JW / 2
    p_at = lambda z: next((d0 + (d1 - d0) * ((z - z0) / (z1 - z0) if z1 > z0 else 0) for (z0, d0), (z1, d1) in zip(PARA, PARA[1:]) if z0 <= z <= z1), PARA[-1][1])
    def seg(u, za, zb, top=False):
        """앞면 이음 u = 모서리에서 잰 거리. 단면을 따라 JD 깊이."""
        pts = [(z, p) for z, p in PARA if za - 1e-6 <= z <= zb + 1e-6]
        if pts[0][0] > za + 1e-6: pts.insert(0, (za, p_at(za)))
        if pts[-1][0] < zb - 1e-6: pts.append((zb, p_at(zb)))
        if top: pts += [(11.12, -0.08), (11.275, -0.08)]
        poly = Polygon([(-0.06, pts[0][0])] + [(-(p - JD), z) for z, p in pts] + [(-0.06, pts[-1][0])]).buffer(0)
        return poly
    for x, za, zb, top in ((2.95, 10.10, 10.525, False), (2.45, 10.525, 10.985, False), (3.435, 10.525, 10.985, False), (2.95, 10.985, 11.12, True)):
        js.append(ext_x(seg(x, za, zb, top), e * x - h, e * x + h))
        d = HALF - x                                                            # 옆면: 모서리에서 같은 거리(되돌림 길이 안에 드는 것만)
        if d < RET_P - 0.05:
            poly = seg(x, za, zb, top)
            q = f"({ext_x(poly, -h, h)} | rot(0, 0, {90 if e > 0 else 270}) | move({f3(e * HALF)}, {f3(d)}, 0))"
            js.append(q)
    if True:                                                                    # 머리돌 윗면 이음
        js.append(bx(e * 2.95 - h, e * 2.95 + h, 0.0, 0.40, 11.27 - JD, 11.30))
    return js


PEDX, PEDY = 1.844, 0.28
PED = prof((10.02, 0.20), (10.445, 0.20), (10.445, 0.1525), (10.52, 0.1525), (10.52, 0.1125), (10.985, 0.1125), (10.985, 0.17), (11.175, 0.17), (11.185, 0.1525),
           (11.275, 0.0725, "ovolo"), (11.275, 0.075), (11.31, 0.075), (11.375, 0.0, "cove"), (11.76, 0.0))
PED_HEAD = [(11.745, 0.05), (11.81, 0.05), (11.81, 0.0775), (11.855, 0.0775), (11.855, 0.0), (11.985, 0.0)]


def pedestal(e):
    """받침기둥(박공 양옆): 앞·옆 쇠시리, 뒤는 평평(Y .4975), 머리 쇠시리만 4면. 47431 正面 + 받침기둥 단면 + 斷面 너머 선 + 左側面."""
    h = 0.2175
    cx, cy = e * PEDX, PEDY
    x0, x1, y0, y1 = cx - h, cx + h, cy - h, cy + h
    out = [pblock(x0, x1, y0, y1, PED, "xXy"), pblock(x0, x1, y0, y1, PED_HEAD, "xXyY")]
    cuts = []
    hd = 0.33                                                                   # 몸(dado) 반폭: 세로선 ±.2175 = 가운데 판이 1.5 cm 앞(모서리 띠가 물러남, 깊이 __EST)
    for fx in (-1, 1):
        a, b = sorted((cx + fx * 0.2175, cx + fx * (hd + 0.05)))
        cuts.append(bx(a, b, cy - hd - 0.05, cy - hd + 0.015, 10.52, 10.985))
        # 옆면 쪽 앞 모서리 띠
        a, b = sorted((cx + fx * (hd - 0.015), cx + fx * (hd + 0.05)))
        cuts.append(bx(a, b, cy - hd - 0.05, cy - 0.2175, 10.52, 10.985))
    # 몸 아래 작은 들어간 판 ±.102 z 10.52–10.625 깊이 .03 (앞·옆)
    cuts.append(bx(cx - 0.102, cx + 0.102, cy - hd - 0.05, cy - hd + 0.03, 10.52, 10.625))
    for fx in (-1, 1):
        a, b = sorted((cx + fx * (hd - 0.03), cx + fx * (hd + 0.05)))
        cuts.append(bx(a, b, cy - 0.102, cy + 0.102, 10.52, 10.625))
    body = f"({union(out)} | cut({union(cuts)}))"
    # 반원판 r .115 (z 11.615–11.745) 4면 .03
    half = Polygon(arcp(0, 11.73, 0.115, 180, 360, 12) + [(0.115, 11.755), (-0.115, 11.755)])
    discs = []
    for rz in (0, 90, 180, 270):
        discs.append(f"({vslab(half, -h - 0.03, -h + 0.02)} | rot(0, 0, {rz}) | move({f3(cx)}, {f3(cy)}, 0))")
    return f"({body} | add({union(discs)}))"


AZ, WZ = 11.105, 11.0675            # 홍예 중심 · 둥근 창 중심 높이
RF = 0.0575                         # 박공 띠 앞면 Y
TY = RF + 0.105                     # 바탕 Y .1625
PB = 0.46                           # 박공 뒤면


def revolve_y(pts, cz, segs=96):
    """(r, Y) 단면 다각형을 (x 0, z cz) 축 둘레로 돌린 입체(축 = Y)."""
    return f"(revolve([{', '.join(f'({f3(r)}, {f3(-y)})' for r, y in pts)}], segs={segs}) | rot(90, 0, 0) | move(0, 0, {f3(cz)}))"


def rpts(*seg):
    """(r, Y) 점열. (r, Y, 'cove') 는 오목 사분원."""
    out = []
    for s in seg:
        if len(s) == 2:
            out.append(s)
        else:
            r0, y0 = out[-1]
            for i in range(1, 5):
                t = math.pi / 2 * i / 4
                out.append((r0 + (s[0] - r0) * math.sin(t), s[1] - (s[1] - y0) * math.cos(t)) if s[2] == "cove" else
                           (s[0] - (s[0] - r0) * math.cos(t), y0 + (s[1] - y0) * math.sin(t)))
    return out


def pediment():
    """반원 박공 + 둥근 창 둘레 + 빛살 + 창 밑돌(47431 正面 + 斷面 + A 단면). 반환 (돌 목록, 나무·쇠 살, 유리, 어두운 속)."""
    Y = lambda d: RF + d
    # 1) 몸: 바탕면 Y .1625 ~ 뒤 .46. 홍예 중심 위는 반원, 아래는 받침기둥 뒤까지 벽
    disc = revolve_y([(0.0, PB), (0.0, TY), (1.30, TY), (1.30, 0.20), (1.505, 0.20), (1.463, PB)], AZ)
    low = bx(-1.50, 1.50, TY, PB, 10.02, AZ + 0.01)
    # 2) 홍예 띠(바깥 r 1.525 앞 → 1.465 뒤 물매; 1.36–1.518 앞면, 오목 → 1.324, 1.25–1.324 .055, 오목 → 1.222 바탕)
    ring = revolve_y(rpts((1.465, PB - 0.004), (1.524, RF), (1.36, RF), (1.324, Y(0.055), "cove"), (1.25, Y(0.055)), (1.222, Y(0.105) + 0.0, "cove"), (1.222, 0.26), (1.30, PB - 0.004)), AZ)
    # 3) 가운데 쇠시리 .954–.902 (.055), 오목 → .878
    mid = revolve_y(rpts((0.954, TY + 0.03), (0.954, Y(0.055)), (0.902, Y(0.055)), (0.878, TY, "cove"), (0.878, TY + 0.03)), AZ)
    upper = bx(-1.7, 1.7, -0.2, 0.8, AZ - 0.02, 13.0)                            # 띠는 홍예 중심 위(난간벽 갓 11.12 위)만
    # 4) 둥근 창 둘레(창 중심): .708–.638 .06 | .638–.55 .08 | 곡선 → .50 .12 | 돌 속면 .475 → Y .245
    arch = revolve_y(rpts((0.708, 0.25), (0.708, Y(0.06)), (0.638, Y(0.06)), (0.638, Y(0.08)), (0.55, Y(0.08)), (0.50, Y(0.12), "cove"), (0.475, Y(0.128)), (0.475, 0.25)), WZ)
    # 5) 빛살: 이맛돌(±6.45°, 꼭대기까지) · 곁살 74.3–83.55° · 옆살 25.65–38.65°. 앞면 = 창 쪽으로 물러나는 빗면
    def ray(a0, a1, r1, ya, yb, rb, top=None):
        """각 a0..a1, r .476 → r1. 앞면 Y: r = .476 에서 ya, r = rb 에서 yb (가운데 각 방향으로 기운 평면)."""
        am = math.radians((a0 + a1) / 2)
        body = vslab(wedge(0, WZ, 0.476, r1, a0, a1, 3), 0.0, 0.30)
        L = r1 + 0.2
        side = Polygon([(0.0, 0.30), (0.0, ya - (yb - ya) / (rb - 0.476) * 0.476), (L, ya + (yb - ya) / (rb - 0.476) * (L - 0.476)), (L, 0.30)])
        # (반지름 방향, Y) 단면을 빛살 폭으로 밀어냄: XY 평면 다각형(x = 반지름, y = Y)을 z 로 밀고 Y 축 둘레로 세움
        pr = f"({ext2d(side, -0.6, 0.6)} | rot(0, {f3(-math.degrees(am))}, 0) | move(0, 0, {f3(WZ)}))"
        return f"({body} | intersect({pr}))"
    wedges = [(83.55, 96.45), (74.3, 83.55), (96.45, 105.7), (25.65, 38.65), (141.35, 154.35)]
    gap = math.degrees(JW / 2 / 1.0)
    rays = [ray(83.55 + gap, 96.45 - gap, 1.62, 0.115, RF, 1.50)]
    for a0, a1 in wedges[1:]:
        rays.append(ray(a0 + (gap if a0 > 90 else 0), a1 - (gap if a1 < 90 else 0), 1.262, 0.140, 0.085, 1.25))
    key_top = revolve_y([(0.0, 0.0), (1.524 + 0.004, 0.0), (1.524 + 0.004, RF), (1.465, PB), (0.0, PB)], AZ)
    rays[0] = f"({rays[0]} | intersect({key_top}))"
    wcut = union([vslab(wedge(0, WZ, 0.30, 1.25 if i else 1.80, a0, a1, 3), -0.2, TY + 0.02 if i else 0.30) for i, (a0, a1) in enumerate(wedges)])
    # 6) 창 구멍
    hole = f"cyl(0.474, 1.2, segs=96, axis=y, at=(0, 0.3, {f3(WZ)}))"
    # 이음: 띠(홍예 중심) 30.65° 57.1°(좌우) · 창 둘레(창 중심) −10.85° · 이맛돌 옆면은 빛살 틈
    js = []
    for a in (30.65, 57.1, 122.9, 149.35):
        js.append(f"({bx(1.24, 1.60, -0.1, RF + JD, -JW / 2, JW / 2)} | rot(0, {f3(-a)}, 0) | move(0, 0, {f3(AZ)}))")
        js.append(f"({bx(1.20, 1.36, -0.1, Y(0.055) + JD, -JW / 2, JW / 2)} | rot(0, {f3(-a)}, 0) | move(0, 0, {f3(AZ)}))")
    for a in (-10.85, 190.85):
        js.append(f"({bx(0.49, 0.712, -0.1, Y(0.08) + JD, -JW / 2, JW / 2)} | rot(0, {f3(-a)}, 0) | move(0, 0, {f3(WZ)}))")
    for s in (-1, 1):                                                            # 창 밑돌 옆 이음: 가로 z 10.42, 빗 이음
        js.append(bx(*sorted((s * 0.49, s * 0.72)), -0.1, TY + JD, 10.42 - JW / 2, 10.42 + JW / 2))
        (xa, za), (xb, zb) = (0.50, 10.60), (0.70, 10.42)
        dx, dz = xb - xa, zb - za
        L_ = math.hypot(dx, dz); nx, nz = -dz / L_ * JW / 2, dx / L_ * JW / 2
        js.append(vslab(Polygon([(s * (xa + nx), za + nz), (s * (xb + nx), zb + nz), (s * (xb - nx), zb - nz), (s * (xa - nx), za - nz)]), -0.1, TY + JD))
    # v3.14 sculta 0.4.7 엄격 모드: (띠 ∩ 위) ∪ 창 둘레 순서는 도구를 0.05 mm 옮겨야 해서 거부됨(두 입체는 떨어져 있음) →
    # 창 둘레는 바탕과 합친 뒤에 더한다(같은 형상 · 삼각형 수 같음, 부피 차 1e-5 m³)
    mould = f"(({ring} | add({mid})) | intersect({upper}) | cut({wcut}))"
    stone = f"(({disc} | intersect({upper}) | add({low}) | add({mould}) | add(({arch} | cut({wcut}))) | add({union(rays)})) | cut({hole}) | cut({union(js)}))"
    # 7) 창 밑돌: ±.49, z 10.02–10.56, Y −.025; 가운데 홈 ±.225 (10.105–10.245, 바닥 Y .04, 가운데 이음)
    block = f"({bx(-0.49, 0.49, -0.025, TY + 0.02, 10.02, 10.56)} | cut({union([bx(-0.225, 0.225, -0.1, 0.04, 10.0, 10.245), bx(-JW / 2, JW / 2, -0.1, 0.04 + JD, 10.0, 10.245)])}))"
    # 8) 창틀·살: 나무 테 r .428–.4755 (Y .25–.39), 세로살 ±.10 ±.289(폭 .033), 가로 쇠 z 11.26 · 10.873 (Y .265–.315), 유리 Y .345
    C = lambda r, n=64: Polygon([(r * math.cos(2 * math.pi * i / n), WZ + r * math.sin(2 * math.pi * i / n)) for i in range(n)])
    wood = [vslab(C(0.478).difference(C(0.428)), 0.246, 0.39)]
    for x in (-0.289, -0.10, 0.10, 0.289):
        wood.append(vslab(sbox(x - 0.0165, 10, x + 0.0165, 12.5).intersection(C(0.432)), 0.315, 0.365))
    iron = [vslab(sbox(-1, z - 0.0125, 1, z + 0.0125).intersection(C(0.434)), 0.265, 0.318) for z in (11.26, 10.873)]
    glass = vslab(C(0.430), 0.343, 0.347)
    dark = vslab(C(0.476), 0.405, 0.43)                                       # 창 구멍(r .474) 벽에 2 mm 물림(QA: 떠 있음 방지)
    return [stone, block], union(wood), union(iron), glass, dark


def wing_front():
    """날개 정면 원형 묶음(두 날개에 그대로 놓음)."""
    stone, brick, mort = [], [], []
    for e in (-1, 1):
        stone += pilaster(e * PILX)
        ring, keys, rc = front_1f_arch(e * WX1)      # v3.10: 고리는 벽돌(기록 '창틀 위 아치 벽돌 — 1층 반원 아치 한쪽 14장'), 이맛돌 셋은 돌
        brick += ring
        stone += keys
        mort.append(rc)
    stone += front_2f_stone()
    wf = B.WTYPE["WF2"]
    for e in (-1, 1):
        brick.append(f"({fan(wf, 8.5675, 0.604, 17)} | move({f3(e * WX2)}, 0, 0))")
        mort.append(f"({fan(wf, 8.5675, 0.604, 17, core=True)} | move({f3(e * WX2)}, 0, 0))")
    pst, wood, iron, glass, dark = pediment()
    top = pst + [parapet(-1), parapet(1), pedestal(-1), pedestal(1)]
    js = parapet_joints(-1) + parapet_joints(1)
    return dict(stone=union(stone), top=f"({union(top)} | cut({union(js)}))", brick=union(brick), brick_core=union(mort), wood=wood, iron=iron, glass=glass, dark=dark)


# ---------------- 벽에서 파낼 것 ----------------
def wall_cuts(wins):
    """날개 벽 홈: 정면 앞치마 들어간 판·긴 판 칸(돌판 속 깊이만큼 벽도 비움)."""
    out = []
    yw = B.WF - B.H1
    for s in (-1, 1):
        xw = s * B.sh(93)
        for e in (-1, 1):
            a, b = sorted((xw + e * (APR[0] - 0.01), xw + e * (APR[1] + 0.01)))
            out.append(bx(a, b, yw - 0.05, yw + 0.065, APR[2] - 0.01, APR[3] + 0.01))
        out.append(bx(xw - SLAB[0] - 0.01, xw + SLAB[0] + 0.01, yw - 0.05, yw + 0.065, SLAB[1] - 0.01, SLAB[2] + 0.01))
    for w in wins:                                                            # 안뜰 갓 창: 앞치마 자리 4 cm(47430 앞 斷面과 같은 꼴)
        if w[2] == "RH":
            p, y_ = D.face_pt(w[0], w[1], w[3], w[4]), D.yaw(w[0], w[4])
            out.append(f"({vslab(RH_APRON, -0.05, 0.04)} | rot(0, 0, {y_}) | move({f3(p[0])}, {f3(p[1])}, 0))")
    return out


# ---------------- 안뜰 2층 앞 창의 갓 달린 돌 둘레 (47426 · 47427 · 사진 서27650) ----------------
RH_APRON = Polygon([(-0.452, 5.635), (-0.255, 5.635), (-0.255, 5.703), (0.255, 5.703), (0.255, 5.635), (0.452, 5.635), (0.452, 5.96), (-0.452, 5.96)])


def hood_window():
    """몸체 정면 2층 창과 같은 꼴(세로 돌띠 없음, 47426 1:20). 갓 = 중심 z 7.33 의 호 셋(r 1.26 · 1.206 · 1.12), 끝은 ±.673 까지 수평(8.43 · 8.38 · 8.295),
    부챗살 19(중심 z 7.20), 창대 ±.523, 발 달린 앞치마 ±.452(몸체 정면처럼 벽에 4 cm 들어간 판, 47430 斷面). 내밀기는 47430 表側 斷面(갓 .045/.07). 반환 (돌, 벽돌)."""
    t = B.WTYPE["RH"]
    st = [ext_x(Polygon([(0.02, 5.941), (-0.006, 5.941), (-0.03, 5.972), (-0.03, 6.080), (0.235, 6.118), (0.235, 5.95)]), -0.4565, 0.4565),
          ext_x(Polygon([(0.015, 5.9425), (-0.0055, 5.9425), (-0.0295, 5.9735), (-0.0295, 6.079), (0.015, 6.0855)]), -0.523, 0.523),
          vslab(RH_APRON.buffer(-0.003, join_style=2), 0.035, 0.06)]
    c0, rise = t["w"] / 2, t["rise"]
    R0 = (c0 * c0 + rise * rise) / (2 * rise)
    zc, HC, AP = t["z1"] + rise - R0 - 0.003, 7.33, 7.20
    R0 -= 0.0                                                                  # 밑면은 개구 머리보다 3 mm 아래(zc 에서 뺌)
    def hit(a, r, c):
        """꼭짓점 (0, AP) 에서 각 a(위 = 0) 로 뻗은 선이 원(중심 z c, 반지름 r)과 만나는 점."""
        sx, sz = math.sin(a), math.cos(a)
        d = AP - c
        k = -d * sz + math.sqrt(max(d * d * sz * sz - d * d + r * r, 0.0))
        return (k * sx, AP + k * sz)
    n, al = 19, math.atan2(c0, t["z1"] - AP)
    bk, bpolys = [], []
    for i in range(n):
        u, v = -al + 2 * al * i / n, -al + 2 * al * (i + 1) / n
        g = 0.004 / 1.05
        u, v = (u + g if i else u), (v - g if i < n - 1 else v)
        bk.append(vslab(Polygon([hit(u, R0, zc), hit(v, R0, zc), hit(v, 1.116, HC), hit(u, 1.116, HC)]), -PROUD, 0.04))
        bpolys.append(Polygon([hit(u, R0, zc), hit(v, R0, zc), hit(v, 1.116, HC), hit(u, 1.116, HC)]))
    def arc(r, xe, m=20):
        """반지름 r, 가로 끝 ±xe 의 호 점(왼 → 오른)."""
        q = math.asin(xe / r)
        return [(r * math.sin(-q + 2 * q * i / m), HC + r * math.cos(-q + 2 * q * i / m)) for i in range(m + 1)]
    e = 0.673
    hood = Polygon([(-e, 8.43), (-e, 8.295)] + arc(1.12, 0.567) + [(e, 8.295), (e, 8.43)] + arc(1.26, 0.615)[::-1])
    lip = Polygon([(-e, 8.43), (-e, 8.38)] + arc(1.206, 0.595) + [(e, 8.38), (e, 8.43)] + arc(1.26, 0.615)[::-1])
    js = []
    for s_ in (-1, 1):                                                         # 이음: 갓 중심에서 방사 ±8.95°
        tf = f" | rot(0, {f3(s_ * 8.95 - 90)}, 0) | move(0, 0, {f3(HC)})"
        js += [f"({bx(1.08, 1.30, -0.20, -0.045 + JD, -JW / 2, JW / 2)}{tf})", f"({bx(1.206, 1.30, -0.20, -0.07 + JD, -JW / 2, JW / 2)}{tf})"]
    st.append(f"(({vslab(hood, -0.045, 0.02)} | add({vslab(lip, -0.07, 0.02)})) | cut({union(js)}))")
    core = D.mortar_slab(D.mortar_env(bpolys, 0.006), *D.mcore(-PROUD))        # v3.12 줄눈 모르타르 속
    return union(st), union(bk), core


# ---------------- 안뜰 차양문 (47426 表入口 1:20, 뒤 문 47427 背·右側面內) ----------------
CD = dict(w=B.OMOTE_W, top=3.885)                                              # 개구 폭 5.00尺 · 머리


def canopy_door(zs, n, lat0, pan):
    """차양문 한 벌. 원점 = 벽 바깥면·문 가운데(바깥 −y). zs = 문지방 윗면, n = 단 수, lat0 = 격자 유리 밑, pan = 아래 판 (z0, z1).
    반환 dict(stone, wood, slate, metal, frame, leaf 는 gyeonggi_details 의 문짝이 맡음, glass)."""
    hw = CD["w"] / 2
    r = zs / n
    st = []
    # 문지방 돌 + 단(통돌, 턱 .03 = 아래 단과 겹침; 47426 斷面 코 .30 .61 .915)
    st.append(bx(-hw - 0.04, hw + 0.04, -0.02, 0.462, zs - 0.19, zs))                # 뒤는 개구 끝(.456)보다 6 mm 방 쪽(문턱)
    tr = 0.305
    js = []
    for i in range(1, n):
        y1 = -tr * (i - 1) + 0.03
        y0 = -tr * i
        zt = zs - r * i
        st.append(bx(-0.822, 0.822, y0, y1 if i > 1 else 0.045, (zt - r - 0.025) if i < n - 1 else -0.03, zt))   # v3.14 첫 단 뒤 .045(기단 띠 뒷면과 0.5 mm → 5.5 mm)
        if i % 2 == 1:                                                         # 가운데 이음은 한 단씩 엇갈림(입면: 둘째·넷째)
            js.append(bx(-JW / 2, JW / 2, y0 - 0.05, y0 + JD, zt - r + 0.001, zt + 0.01))
            js.append(bx(-JW / 2, JW / 2, y0 - 0.05, y1 - 0.031, zt - JD, zt + 0.01))
    steps = f"({union(st)} | cut({union(js)}))" if js else union(st)
    # 소매벽: 윗면 문지방 + .075, .19 까지 평평 → 오목 → 빗면 → (0.98, .25) → 1.11 까지 평평
    run = tr * (n - 1)
    yb, yc = run + 0.065, run + 0.195                                          # 47426(n=4): .98 · 1.11
    zt = zs + 0.075
    k = (zt - 0.10 - 0.25) / (yb - 0.235)
    cheek = Polygon([(0.03, -0.03), (0.03, zt), (-0.185, zt), (-0.188, zt - 0.045), (-0.205, zt - 0.075), (-0.235, zt - 0.10), (-yb, 0.25), (-yc, 0.25), (-yc, -0.03)])
    ck = []
    for s in (-1, 1):
        a, b = sorted((s * 0.8225, s * 1.01))
        e = ext_x(cheek, a, b)
        # 이음: 빗면 가운데에서 직각으로, 아래 평평한 곳 시작선
        ym = -(0.235 + (yb - 0.235) * 0.50); zm = 0.25 + k * (yb + ym)
        L_ = math.hypot(1.0, k); nx, nz = -k / L_, -1.0 / L_
        cut1 = Polygon([(ym - 0.004, zm + 0.03), (ym + 0.004, zm + 0.03), (ym + 0.004 + 0.25 * 0.45, zm - 0.25), (ym - 0.004 + 0.25 * 0.45, zm - 0.25)])
        o0, o1 = sorted((s * 1.004, s * 1.05))
        jc = [ext_x(cut1, o0, o1), bx(*sorted((s * 0.78, s * 1.05)), -yc - 0.05, -yc + JD, 0.246, 0.254)]
        ck.append(f"({e} | cut({union(jc)}))")
    # 차양: 모임지붕, 슬레이트 3켜
    ze, zr, pj, hh, hr = 4.02, 4.445, 0.707, 1.44, 0.678
    sl, mt = [], []
    for i in range(3):                                                         # 켜마다 아래 끝이 12 mm 들린 겹침
        f0, f1 = i / 3, (i + 1) / 3 + 0.03
        a, b = lambda f: pj * (1 - f), lambda f: hh + (hr - hh) * f
        z = lambda f: ze + (zr - ze) * f
        lift = 0.014
        xz = Polygon([(-b(f0) - 0.0, z(f0) - 0.03), (b(f0), z(f0) - 0.03), (b(f0), z(f0) + lift), (b(min(f1, 1.0)), z(min(f1, 1.0)) + 0.002), (-b(min(f1, 1.0)), z(min(f1, 1.0)) + 0.002), (-b(f0), z(f0) + lift)])
        yz = Polygon([(0.01, z(f0) - 0.03), (-a(f0), z(f0) - 0.03), (-a(f0), z(f0) + lift), (-a(min(f1, 1.0)), z(min(f1, 1.0)) + 0.002), (0.01, z(min(f1, 1.0)) + 0.002)])
        sl.append(f"({vslab(xz, -pj - 0.05, 0.005)} | intersect({ext_x(yz, -hh - 0.05, hh + 0.05)}))")
    sj = []
    th = math.atan2(zr - ze, pj)
    for i in range(3):                                                         # 세로 이음 .363 간격, 켜마다 반 칸 엇갈림(위 켜 −.54 …)
        off = 0.0 if i == 1 else 0.1815
        f0, f1 = i / 3, (i + 1) / 3
        xs = [off + 0.363 * j for j in range(-5, 5)]
        lim = hh + (hr - hh) * f1 - 0.10
        for x in xs:
            if abs(x) < lim:
                y0, y1 = -pj * (1 - f0), -pj * (1 - f1)
                z0, z1 = ze + (zr - ze) * f0, ze + (zr - ze) * f1
                if i == 2:                                                     # 맨 윗켜: 벽 속까지(QA)
                    pg = [(y0 - 0.02, z0 + 0.006), (y1, z1 - 0.004), (y1 + 0.02, z1 - 0.004), (y1 + 0.02, z1 + 0.05), (y0 - 0.02, z0 + 0.05)]
                else:
                    pg = [(y0 - 0.02, z0 + 0.006), (y1, z1 - 0.004), (y1, z1 + 0.05), (y0 - 0.02, z0 + 0.05)]
                sj.append(ext_x(Polygon(pg), x - 0.004, x + 0.004))
    slate = f"({union(sl)} | cut({union(sj)}))"
    # 마루 물막이·내림마루(납/함석), 물받이
    mt.append(ext_x(Polygon([(0.012, 4.375), (-0.115, 4.372), (-0.115, 4.39), (-0.02, 4.448), (0.012, 4.462)]), -hr - 0.03, hr + 0.03))   # 뒤끝 벽 속 .012(슬레이트 뒤 .005 와 겹침 방지)
    L_h = math.sqrt(pj ** 2 + (hh - hr) ** 2)
    inc = math.degrees(math.atan2(zr - ze, L_h))
    for s in (-1, 1):
        az = math.degrees(math.atan2(s * (hh - hr), pj))                       # −y 에서 잰 방위
        bar = ext2d(Polygon([(-0.045, -0.02), (0.045, -0.02), (0.045, 0.004), (0.018, 0.026), (-0.018, 0.026), (-0.045, 0.004)]), 0.0, math.hypot(L_h, zr - ze) + 0.005)
        mt.append(f"({bar} | rot({f3(90 + inc)}, 0, 0) | rot(0, 0, {f3(az)}) | move({f3(s * hr)}, 0, {f3(zr + 0.004)}))")
    gut = Polygon([(-pj + 0.005, 4.03), (-pj - 0.027, 4.03), (-pj - 0.027, 4.005), (-pj - 0.005, 3.972), (-pj + 0.03, 3.965), (-pj + 0.03, 4.0)])
    # 물받이: 앞·양옆 (pblock 으로 연귀)
    gp = [(3.965, -0.03), (3.972, 0.005), (4.005, 0.027), (4.03, 0.027)]
    ring = f"({pblock(-hh, hh, -pj, 0.02, gp, 'xXy')} | cut({bx(-hh + 0.045, hh - 0.045, -pj + 0.045, 0.1, 3.9, 4.1)}))"
    mt.append(ring)
    # 나무: 처마 판(3.89–3.97, 쇠시리) · 반자 · 벽 기둥 · 버팀 · 들보
    fp = [(3.89, 0.0), (3.905, -0.012), (3.955, -0.022), (3.975, -0.022)]
    wd = [f"({pblock(-hh + 0.045, hh - 0.045, -pj + 0.02, 0.004, fp, 'xXy')} | cut({bx(-hh + 0.11, hh - 0.11, -pj + 0.085, 0.1, 3.80, 3.925)}))"]
    for s in (-1, 1):
        x = s * 0.82
        post = ext_x(Polygon([(0.003, 3.21), (-0.045, 3.21), (-0.045, 3.365), (-0.058, 3.375), (-0.058, 3.415), (-0.050, 3.425), (-0.050, 3.93), (0.003, 3.93)]), x - 0.052, x + 0.052)
        groove = [bx(x + k - 0.006, x + k + 0.006, -0.10, -0.045 + 0.008, 3.235, 3.35) for k in (-0.025, 0.0, 0.025)]     # 기둥 밑 세로 홈 3(47426 정면)
        wd.append(f"({post} | cut({union(groove)}))")
        wd.append(ext_x(Polygon([(-0.045, 3.48), (-0.045, 3.585), (-0.367, 3.93), (-0.455, 3.93)]), x - 0.036, x + 0.036))
        wd.append(bx(x - 0.045, x + 0.045, -0.50, 0.003, 3.90, 3.96))
    # 문틀: 개구 안 Y .29–.451(방 벽면 .455 보다 4 mm 앞), 채광창(세 칸), 가로대 3.085–3.22
    y0, y1 = 0.29, 0.451
    top = CD["top"]
    fr = [bx(-hw - 0.004, -hw + 0.06, y0, y1, zs - 0.01, top + 0.004), bx(hw - 0.06, hw + 0.004, y0, y1, zs - 0.01, top + 0.004),
          bx(-hw + 0.05, hw - 0.05, y0, y1, 3.825, top + 0.004),
          ext_x(Polygon([(y0 - 0.012, 3.17), (y0 - 0.012, 3.205), (y0 + 0.01, 3.22), (y1, 3.22), (y1, 3.085), (y0 + 0.012, 3.085), (y0 + 0.012, 3.14), (y0, 3.15)]), -hw + 0.05, hw - 0.05)]
    ring_ = sbox(-hw + 0.055, 3.215, hw - 0.055, 3.83).difference(sbox(-0.693, 3.284, 0.693, 3.815))
    fr.append(vslab(ring_, 0.355, 0.40))
    for x in (-0.2275, 0.2435):                                                # 세로대: 47426 px 265.5 · 300.3 (가운데 282)
        fr.append(bx(x - 0.0175, x + 0.0175, 0.355, 0.40, 3.275, 3.825))
    glass = bx(-0.70, 0.70, 0.375, 0.381, 3.28, 3.82)
    return dict(stone=union([steps] + ck), wood=union(wd), slate=slate, metal=union(mt), frame=union(fr), glass=glass)


def canopy_leaf(zs, lat0, pan, gap=0.003):
    """차양문 문짝 한 장(로컬: 경첩 = x 0, 바닥 = z 0 = 문지방 윗면 + gap, 두께 y ±.0225). 반환 (나무, 유리, 폭, 높이)."""
    hw = CD["w"] / 2
    lw = round(hw - 0.06 - gap, 3)
    z0 = zs + gap
    lh = round(3.085 - gap - z0, 3)
    t = 0.0225
    z = lambda v: v - z0
    g0, g1 = z(lat0), z(2.993)
    x0, x1 = 0.052, lw - 0.048                                                 # 격자 유리 ≈ 0.60 폭
    body = sbox(0, 0, lw, lh).difference(sbox(x0, g0, x1, g1))
    pw = 0.245
    p0, p1 = z(pan[0]), z(pan[1])
    holes = [(x0 + 0.012, x0 + 0.012 + pw), (x1 - 0.012 - pw, x1 - 0.012)]
    wood = [vslab(body, -t, t)]
    cuts = [recess(a, b, p0, p1, -t, 0.010, 0.016) for a, b in holes]
    back = [f"({recess(a, b, p0, p1, -t, 0.010, 0.016)} | rot(0, 0, 180) | move({f3(a + b)}, 0, 0))" for a, b in holes]
    rai = [vslab(sbox(a + 0.035, p0 + 0.035, b - 0.035, p1 - 0.035), -t + 0.003, t - 0.003) for a, b in holes]
    wood[0] = f"(({wood[0]} | cut({union(cuts + back)})) | add({union(rai)}))"
    # 마름모 격자: 폭 .1155 · 높이 .227 (47426), 살 폭 .012
    win = sbox(x0, g0, x1, g1)
    dx, dz = 0.1155, 0.227
    bars = []
    k = int((g1 - g0) / dz * 1.0) + 8
    for s in (-1, 1):
        for i in range(-k, 2 * k):
            xa = x0 + 0.03 + dx * i
            ln = LineString([(xa, g1 + 0.02), (xa + s * dx / dz * (g1 - g0 + 0.04), g0 - 0.02)]).buffer(0.0055, cap_style=2)
            q = ln.intersection(win.buffer(0.004))
            if not q.is_empty and q.area > 1e-5:
                bars.append((q, 0.007 if s < 0 else 0.0062))
    # 살대마다 판(구멍 많은 한 판은 Sculta 삼각분할이 깨짐). 두 방향 두께 ±7 · ±6.2 mm: 교차점 겉면이 같은 평면이 되지 않게(v3.9 QA)
    wood.append(union([vslab(q, -tq, tq) for q, tq in bars]))
    glass = bx(x0 - 0.005, x1 + 0.005, -0.0025, 0.0025, g0 - 0.005, g1 + 0.005)
    return union(wood), glass, lw, lh


# ---------------- 지붕: 작은 눈썹창 · 굴뚝 머리 · 연도 · 마루 ----------------
BROW_Y0, BROW_Y1 = 1.13, 2.40      # 지붕 앞 끝 · 마루가 본 지붕과 만나는 곳(벽 바깥면에서 안으로)
BROW_D = BROW_Y0 + B.OVH           # 처마 끝에서 물매 따라 수평 거리 1.40


def brow_vent():
    """작은 눈썹창(47430 表側 입면·斷面 1:20). 원점 = 지붕 앞 끝 가운데·지붕면 높이(처마 끝에서 1.40 m), 안쪽 = +y.
    지붕면 꼭대기 +.80(마루 수평, 1.27 m 안에서 본 지붕과 만남), 반폭 1.03, 두께 .07, 박공널 앞면, 비늘살 45° 5장."""
    z0 = 0.0
    ap, hw = 0.80, 1.035
    k = ap / hw
    d = BROW_Y1 - BROW_Y0 + 0.25
    th = 0.07
    roof = Polygon([(-hw, z0 - 0.01), (0, ap), (hw, z0 - 0.01), (hw - 0.11, z0 - 0.01), (0, ap - th - 0.012), (-hw + 0.11, z0 - 0.01)])
    slate = [vslab(roof, 0.0, d)]
    # 박공널: 지붕 밑선 ~ 세모 구멍(꼭지 +.57, 반폭 .70 @ +.06)
    op = Polygon([(-0.70, 0.06), (0.70, 0.06), (0.0, 0.575)])
    inner = Polygon([(-hw + 0.085, z0), (hw - 0.085, z0), (0, ap - th)])
    barge = inner.difference(op).difference(sbox(-0.62, -1, 0.62, 0.06)).intersection(sbox(-2, 0.045, 2, 2))
    wood = [vslab(barge, 0.004, 0.045)]
    # 비늘살 창: 틀 + 45° 널 5장(Y .125–.24)
    fr = Polygon([(-0.82, 0.0), (0.82, 0.0), (0, 0.655)])
    wood.append(vslab(fr.difference(Polygon([(-0.66, 0.065), (0.66, 0.065), (0, 0.56)])), 0.125, 0.245))
    for i in range(5):
        zc = 0.115 + 0.092 * i
        half = (0.60 - zc) * (0.66 / 0.50) - 0.0
        half = max(0.08, min(half, 0.70))
        sl = Polygon([(0.135, zc - 0.048), (0.145, zc - 0.058), (0.238, zc + 0.035), (0.228, zc + 0.045)])
        wood.append(f"({ext_x(sl, -half, half)} | intersect({vslab(fr, 0.0, 0.4)}))")
    dark = vslab(Polygon([(-0.80, 0.0), (0.80, 0.0), (0, 0.64)]), 0.262, 0.29)
    metal = [bx(-hw - 0.02, hw + 0.02, -0.035, 0.06, z0 - 0.035, z0 + 0.012),                                                   # 밑 물막이
             vslab(Polygon([(-0.075, ap - 0.052), (0, ap + 0.006), (0.075, ap - 0.052), (0.075, ap - 0.03), (0, ap + 0.028), (-0.075, ap - 0.03)]), -0.006, d)]   # 마루 덮개
    return union(slate), union(wood), dark, union(metal)


CH_H = 0.46                        # 굴뚝 몸 반폭(.92 네모)
CH_LO = prof((-0.45, IN), (-0.44, 0.034), (-0.395, 0.034), (-0.39, 0.048), (-0.368, 0.056), (-0.347, 0.048), (-0.343, IN))


def chimney_head(hx=CH_H, hy=CH_H, R=0.425, r=0.186, dz=0.0, n=23):
    """굴뚝 머리(47430 煙突頭部 斷面·立面 1:20). 원점 = 덮개 밑 가운데, 덮개 축 = Y. hx·hy = 몸 반폭(축 직각 · 축 방향).
    dz = 아래띠를 위로 당기는 양(뒤 연도는 목이 짧음). n = 마구리 벽돌 장 수(v3.12b: 낱장, 틈 JW 뒤 모르타르 속).
    반환 (벽돌 덮개, 띠·가운데 덩이, 줄눈 모르타르 속(v3.12: 덮개 안 3 mm — 이음 홈 6 mm 중 3 mm 가 흼))."""
    arch = Polygon(arcp(0, 0, R, 0, 180, 40) + [(-R, -0.01), (-r, -0.01)] + arcp(0, 0, r, 180, 0, 20) + [(r, -0.01), (R, -0.01)])
    js2d = unary_union([LineString([(math.cos(math.pi * j / n) * (r - 0.03), math.sin(math.pi * j / n) * (r - 0.03)),
                                    (math.cos(math.pi * j / n) * (R + 0.03), math.sin(math.pi * j / n) * (R + 0.03))]).buffer(BJW / 2, cap_style=2) for j in range(1, n)])
    pcs = arch.difference(js2d)                                                # v3.12b: 마구리 n 장 = 낱장(이음 폭 JW, 길이 전체) — 장마다 색 · 그라데이션(사용자 지시 2026-12-20)
    assert pcs.geom_type == "MultiPolygon" and len(pcs.geoms) == n, (pcs.geom_type, len(getattr(pcs, "geoms", [])))
    hood = union([vslab(g, -hy, hy) for g in pcs.geoms])
    up = [(-0.14, IN), (-0.107, 0.054), (0.0, 0.054)]
    lo = [(z + dz, p) for z, p in CH_LO]
    core = bx(-hx + 0.05, hx - 0.05, -hy + 0.05, hy - 0.05, -0.6, 0.2)
    bands = [f"({pblock(-hx, hx, -hy, hy, up)} | cut({bx(-hx + 0.16, hx - 0.16, -hy + 0.16, hy - 0.16, -0.6, -0.02)}))",
             f"({pblock(-hx, hx, -hy, hy, lo)} | cut({core}))"]
    zc = -0.355 + dz
    for s_ in (-1, 1):                                                         # 목 가운데 덩이 .30 폭 .034 내밀기(네 면)
        bands.append(bx(-0.15, 0.15, *sorted((s_ * (hy + 0.034), s_ * (hy - 0.03))), zc, -0.10))
        bands.append(bx(*sorted((s_ * (hx + 0.034), s_ * (hx - 0.03))), -0.15, 0.15, zc, -0.10))
    core = D.mortar_slab(arch.buffer(-D.MORTAR_IN, join_style=2), -hy + D.MORTAR_IN, hy - D.MORTAR_IN)
    return hood, union(bands), core


FL_H, FL_D0, FL_D1, FL_Z = 0.475, -0.335, 0.355, 11.22        # 뒤 연도 윗몸: 반폭(X) · 벽 바깥면에서 안·밖 · 덮개 밑 높이
FLUE_YC = B.WR + B.H1 + (FL_D0 + FL_D1) / 2
FL_HEAD = dict(hx=(FL_D1 - FL_D0) / 2, hy=FL_H, R=0.335, r=0.175, dz=0.07, n=17)     # 축 X 로 돌려 놓음: hx = 깊이 쪽


def rear_flue(xc):
    """날개 뒷벽 연도 몸(47427 背面·左側面, 47432 屋根伏·바닥틀): 아래 반폭 .5775 → 어깨 4.83–5.18 → 위 .475, 내밀기 .355.
    처마 위는 벽 바깥면에 중심을 둔 .95 × .69 몸(두 구멍의 중심이 벽면, 바닥틀 평면). 세로 홈 둘(가운데 ±.16, 폭 .14) 8.82–10.72."""
    yw = B.WR + B.H1
    h = FL_H
    zt = FL_Z - 0.03                                                           # 몸 윗면 = 머리 띠 속
    xz = Polygon([(xc - 0.5775, -0.02), (xc + 0.5775, -0.02), (xc + 0.5775, 4.83), (xc + h, 5.18), (xc + h, zt), (xc - h, zt), (xc - h, 5.18), (xc - 0.5775, 4.83)])
    body = vslab(xz, yw - 0.03, yw + FL_D1)
    top = bx(xc - h, xc + h, yw + FL_D0, yw + FL_D1, B.Z_CORN - 0.25, zt)
    gr = union([bx(xc + s * 0.16 - 0.07, xc + s * 0.16 + 0.07, yw + FL_D1 - 0.06, yw + FL_D1 + 0.05, 8.82, 10.72) for s in (-1, 1)])
    return f"(({body} | add({top})) | cut({gr}))"


def ridge_profile(lift=0.0, t=None):
    """마루 단면(47430 斷面): 오각형(반폭 .068, 어깨 +.20, 꼭지 +.25) + 물끊기(반폭 .13, 지붕면 위 .05–.075). t = 마루 양쪽 물매(내림마루는 /√2)."""
    z = lambda v: v + lift
    t = B.PITCH if t is None else t
    body = Polygon([(-0.068, z(-0.06)), (0.068, z(-0.06)), (0.068, z(0.20)), (0.0, z(0.25)), (-0.068, z(0.20))])
    flash = Polygon([(-0.13, z(0.075 - 0.13 * t)), (0.0, z(0.075)), (0.13, z(0.075 - 0.13 * t)), (0.13, z(-0.13 * t - 0.02)), (0.0, z(-0.06)), (-0.13, z(-0.13 * t - 0.02))])
    return unary_union([body, flash]).buffer(0)


def bar(poly, p0, p1, ext0=0.0, ext1=0.0):
    """단면 poly(가로, 위)를 p0(높은 쪽) → p1 로 밀어낸 막대."""
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    h = math.hypot(dx, dy)
    L_ = math.sqrt(h * h + dz * dz)
    th = math.degrees(math.atan2(-dz, h))
    az = math.degrees(math.atan2(dx, -dy))                                     # −y 방향이 0°, +x 쪽이 +90°
    return (f"({ext2d(poly, -ext0, L_ + ext1)} | rot({f3(90 + th)}, 0, 0) | rot(0, 0, {f3(az)}) | move({f3(p0[0])}, {f3(p0[1])}, {f3(p0[2])}))")


# ---------------- 묶음: 띠 · 환기구 · 굴뚝 · 마루 (gyeonggi_details.exterior_details 가 부름) ----------------
def at_list(pts):
    return "[" + ", ".join(f"({f3(p[0])}, {f3(p[1])}, {f3(p[2])})" for p in pts) + "]"


def low_windows(wins):
    """1층 창 가운데 새 창대 돌을 쓰는 것: [(종류, 점, yaw)]."""
    return [(w[2], D.face_pt(w[0], w[1], w[3], w[4]), D.yaw(w[0], w[4])) for w in wins if w[2] in SILL_F]


def vent_places(wins):
    """환기구 자리 {"VENT": [(점, yaw)], "VENT_F": [...]}. 1층 창 밑마다(47430·47427·47437), 날개 정면은 가운데 하나(47431),
    날개 바깥면 8.7 m 창 밑에는 없음(47427·47437).
    오른 날개 안뜰면 RN(表入口 옆, Y −0.99) 밑에도 없음: 47426 正面(1:20)이 기단을 이음까지 그리고 환기구는 없음, 47427 右側面內(1:100)도 없음
    (47437 床下伏은 그 자리 벽에 네모 표시 — 1:20 입면 우선, MODEL_NOTES v3.9)."""
    v = [(D.face_pt(w[0], w[1], w[3], w[4]), D.yaw(w[0], w[4])) for w in wins
         if w[2] in ("BF1", "BS1", "FA1", "R1", "RS") and not (w[5] == "wing_o" and 8.5 < w[1] < 9.0)]
    return {"VENT": v, "VENT_F": [((s * B.sh(93), B.WF - B.H1, 0.0), 0) for s in (-1, 1)]}


def brick_zone():
    """띠 A·B·아키트레이브가 벽돌인 곳: 배면(뒤 안뜰 포함)과 날개 바깥 옆면. 47430 裏側 斷面 벽돌 빗금·사진 서2290. 앞·앞 안뜰은 돌(47426·서27650)."""
    xo, yw = B.WO + B.H1, B.WF - B.H1
    z0, z1 = 4.3, 9.6
    def zone(g, gx):
        """바깥 옆면 경계 x = 벽면 − gx(벽 속: 띠 단면의 벽면 꼭짓점과 겹치지 않게)."""
        return union([bx(-40, 40, 3.0, 45, z0, z1), bx(xo - gx, 40, yw + g, 3.5, z0, z1), bx(-40, -xo + gx, yw + g, 3.5, z0, z1)])
    return zone(0.006, 0.03), zone(-0.002, 0.04)                               # (벽돌 쪽, 돌에서 뺄 쪽) — 앞 모서리 줄눈 8 mm, 벽 속 1 cm


def belts(wins, doors, door_cuts, extra_stone, gate_ops, bay_cut, gate_cuts=()):
    """띠 세 부품의 스크립트: EXT_bands(돌: 기단·창대 띠 전체 + 앞·안뜰의 A·B·아키트레이브 + 이빨 돌림띠), EXT_bands_brick(배면·바깥면), EXT_cornice(나무 처마).
    gate_cuts: 정문·뒤 아치 개구 — 기단은 이 개구를 돌아 통로로 들어가므로(passage_slot) 기단 밖의 띠에만 쓴다."""
    L = []
    M = B.MAT
    G = "Exterior_Shell/Detail"
    R = belt_rects()
    yr = B.WR + B.H1
    jo = joint_ops(wins, doors)
    flue = []
    for s in (-1, 1):
        xc = s * B.sh(93)
        flue += [bx(xc - 0.5675, xc + 0.5675, yr - 0.06, yr + 1.0, 1.0, 4.83), bx(xc - FL_H + 0.01, xc + FL_H - 0.01, yr - 0.06, yr + 1.0, 4.82, 10.3)]
    # 차양문 자리: 띠의 벽 속 묻힌 부분(.05)은 문 옆면에서 3 mm 물린다(같은 커터로 자르면 묻힌 끝면이 문 옆면과 같은 평면, v3.9 QA).
    #   벽면 .5 mm 앞에서 시작(띠 단면의 p=0 꼭짓점이 벽면 위라 그 평면을 피함).
    dsl = []
    for r in doors:
        ax_, wc, u0, u1, zf = r[:5]
        if r[6] != "ext":
            continue
        o = 1 if wc < 0 else -1                                                # 안뜰 쪽
        xf = wc + o * B.H1                                                     # 안뜰 벽 바깥면
        a_, b_ = sorted((xf + o * 0.0005, xf - o * 0.15))
        dsl.append(bx(a_, b_, u0 - 0.003, u1 + 0.003, zf - 0.05, B.CD_TOP))
    L.append(f"_beltcut = {union(door_cuts + flue + dsl)}")
    # 정문·뒤 아치(기단 밖의 띠): 같은 개구 커터로 자르면 띠의 벽 속 끝면이 개구 옆면과 같은 평면 → 묻힌 부분만 3 mm 더 물린다(차양문과 같은 방식).
    gsl = []
    for yf_, o in ((-B.H1, -1), (B.CR + B.H1, 1)):                                # 앞면(밖 −y) · 뒷면(밖 +y)
        a_, b_ = sorted((yf_ + o * 0.0005, yf_ - o * 0.15))
        gsl.append(bx(-B.GATE_W / 2 - 0.003, B.GATE_W / 2 + 0.003, a_, b_, -0.1, B.GATE_SPRING))
    L.append(f"_beltcut2 = _beltcut | add({union(list(gate_cuts) + gsl)})" if gate_cuts else "_beltcut2 = _beltcut")
    # 환기구 기단 홈
    vn = []
    for k, v in (("VENT", VENT), ("VENT_F", VENT_F)):
        pl = vent_places(wins)[k]
        for y_ in sorted({y for _, y in pl}):
            notch = bx(-v["notch"], v["notch"], -0.12, 0.10, v["zn"], 0.60)
            vn.append((f"({notch} | rot(0, 0, {y_}))", [p for p, y in pl if y == y_]))
    # 창대 돌 자리
    sg = []
    lw = low_windows(wins)
    for k in sorted({k for k, _, _ in lw}):
        for y_ in sorted({y for q, _, y in lw if q == k}):
            sg.append((f"({sill_gap(k)} | rot(0, 0, {y_}))", [p for q, p, y in lw if q == k and y == y_]))
    wrap = [(s * B.sh(93) - 0.5775, s * B.sh(93) + 0.5775, yr - 0.02, yr + FL_D1) for s in (-1, 1)]    # 기단이 연도 밑동을 감쌈(윤곽에 더함)
    # v3.10 기단은 정문 옆면을 돌아 통로 벽을 따라 뒤 아치로 나간다(47425 斷面: 정문 벽 앞 0.062 · 뒤 0.063 내밀기, 옆면에 켜 없음)
    L.append(f"_g_plinth = ({belt_ring(PLINTH, list(R['plinth']) + wrap, slot=passage_slot() if gate_cuts else None)} | cut(_beltcut)) | cut({merged_cutter(vn + jo['plinth'])})")
    L.append(f"_g_sill = ({belt_ring(SILLB, R['sill'])} | cut(_beltcut2)) | cut({merged_cutter(sg + jo['sill'])})")
    rb, caps, rc = belt_breaks()
    for k in ("A", "B", "arch"):
        e = belt_ring(BELTS[k], list(R[k]) + (rb if k == "B" else []))
        # v3.12: 이음은 띠마다 따로 판다 — 세 띠 커터를 합쳐 한 번에 파면 Sculta 불리언이 비다양체를 냄(q25, NM 6 · B 12, 띠 뒷면 모서리).
        #   이음 커터는 주두 고리와 닿지 않으므로(교집합 0) 고리를 나중에 더해도 형상은 같다.
        L.append(f"_g_b{k} = ({e} | cut(_beltcut2)) | cut({merged_cutter(jo[k])})")   # v3.11: 탑 오목 벽의 띠 A 도 돌(47425 正面 이음 ±0.857 · ±1.69)
    # v3.11: 띠 A·B·아키트레이브는 네 면 모두 돌(47430 裏側 입면: 띠 면에 벽돌 빗금이 없고, 아키트레이브 선 = ARCHI 단 높이). 옛 brick_zone 은 오독
    L.append("_g_hi = _g_bA | add(_g_bB) | add(_g_barch)")
    L.append(f"_g_hist = _g_hi | add({union(caps)})")
    L.append(f"_g_bands = (_g_plinth | add(_g_sill) | add(_g_hist) | add({extra_stone}))" + "".join(f" | {o}" for o in gate_ops))
    L.append(f'EXT_bands = _g_bands | flat() | {M["stone"]} | group("{G}")')
    L.append(f'EXT_cornice = ({belt_ring(CORN, list(R["corn"]) + rc)} | cut(_beltcut2)) | cut({merged_cutter(jo["corn"])})'
             + f' | flat() | {M["cornice"]} | group("{G}")')
    return L


def vent_lines(wins):
    """환기구 부품과 벽에서 팔 굴(일괄 불리언 목록). 반환 (스크립트 줄, 벽 cut 목록)."""
    L, cuts = [], []
    M = B.MAT
    pl = vent_places(wins)
    for k, v in (("VENT", VENT), ("VENT_F", VENT_F)):
        ring, ledge, iron, dark, tunnel, _, rcore = vent_parts(v)
        n = k.lower()
        L += [f"_{n}_ring = {ring} | flat() | {M['archbrick']}", f"_{n}_ledge = {ledge} | flat() | {M['stone']}",
              f"_{n}_iron = {iron} | flat() | {M['iron']}", f"_{n}_dark = {dark} | flat() | {M['vent']}",
              f"_{n}_mortar = {rcore} | flat() | {M['mortar']}"]
        pts, ys = [p for p, _ in pl[k]], [y for _, y in pl[k]]
        for part, grp in (("ring", "Exterior_Shell"), ("mortar", "Exterior_Shell"), ("ledge", "Exterior_Shell/Detail"), ("iron", "Exterior_Shell/Detail"), ("dark", "Exterior_Shell/Detail")):
            L.append(D.inst_lines(f"_{n}_{part}", pts, ys, grp, f"DET_{n}_{part}"))
        cuts += D.batch_ops("cut", [(tunnel, pts, ys)])
    return L, cuts


def ridge_lines():
    """용마루·내림마루(47430 斷面). 지붕마다 마루 막대 + 모서리 내림마루. 반환 식 목록."""
    out = []
    P_, H_ = ridge_profile(), ridge_profile(t=B.PITCH / math.sqrt(2))
    for k, r in B.ROOF_T.items():
        kind, (x0, x1, y0, y1) = r[0], r[1][:4]
        t = r[1][5] if len(r[1]) > 5 else B.PITCH
        dx, dy = x1 - x0, y1 - y0
        ze = B.Z_CORN
        if kind == "gable":
            ym, zr = (y0 + y1) / 2, ze + t * dy / 2
            out.append(bar(P_, (x0, ym, zr), (x1, ym, zr)))
            continue
        if kind == "gable_y":                                                  # 눈썹지붕: 앞(박공 속) → 모임지붕 앞면과 만나는 곳
            xm, zr = (x0 + x1) / 2, ze + t * dx / 2
            yh = B.WF - B.E + (zr - ze) / B.PITCH
            out.append(bar(ridge_profile(t=t), (xm, yh + 0.12, zr), (xm, y0, zr)))
            continue
        h = min(dx, dy) / 2
        zr = ze + t * h
        if dy >= dx:
            xm = (x0 + x1) / 2
            a, b = (xm, y0 + h, zr), (xm, y1 - h, zr)
            ends = [((x0, y0), a), ((x1, y0), a), ((x0, y1), b), ((x1, y1), b)]
        else:
            ym = (y0 + y1) / 2
            a, b = (x0 + h, ym, zr), (x1 - h, ym, zr)
            ends = [((x0, y0), a), ((x0, y1), a), ((x1, y0), b), ((x1, y1), b)]
        if math.dist(a, b) > 0.05:
            out.append(bar(P_, a, b, 0.02, 0.02))
        for (cx, cy), q in ends:
            out.append(bar(H_, q, (cx, cy, ze), 0.03, 0.0))
    return out
