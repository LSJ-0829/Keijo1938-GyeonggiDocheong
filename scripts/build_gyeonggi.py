"""경기도청(구 내부 청사, 1910 준공) 본관 빌더 — Sculta.  v3: 척(尺) 중심선 격자 + 도면 상세.

근거(국가기록원 「내부청사신축공사설계도」 1909):
  평면 0000047421(1:100), 정면 47434, 배면·측면 47427, 지붕·바닥틀 47432,
  현관정면상세 47425(1:20), 각가상세 47431(1:20), 중앙상세 47438, 계단상세 47428, 구적·배면창 47430, 표입구 47426.
치수 읽는 법·추정 목록은 notes/MODEL_NOTES.md.

좌표(건물 로컬, m): X = 정면에서 볼 때 오른쪽, Y = 뒤쪽(+), Z = 위. 원점 = 몸체 앞벽 중심선 가운데, 지면.
평면 px → m(축마다 축척이 다름): X = (px - 747.5)/4.393 척, Y = (858.75 - py)/4.306 척, 1척 = 0.30303 m.
2층 평면 = 시트 y + 431. 아래 방·문 px 목록 중 2층 것은 옛 기준(시트 y + 434)으로 적혀 있어 Y2() 로 3 px 보정.
외부 장식(띠·처마·창 둘레·탑·박공·굴뚝 …)은 gyeonggi_details.py, 양쪽 날개(角家)는 gyeonggi_wing.py(v3.9).

실행:  .venv/Scripts/python -I scripts/build_gyeonggi.py [--render]
"""
import os, subprocess, sys, json

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT = os.path.join(BLD, "out")
NODE = os.environ.get("SCULTA_NODE_HOME", "/usr/local")   # sculta-3d 를 전역 설치한 Node 의 접두(WSL 안 경로; nvm 이면 ~/.nvm/versions/node/vXX)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ---------------- 단위·평면 보정 ----------------
SH = 0.30303                      # 1척 (m)
KX, KY, PCX, PFY = 4.393, 4.306, 747.5, 858.75


def sh(c): return round(c * SH, 4)
def X(px): return round((px - PCX) / KX * SH, 3)
def Y(py): return round((PFY - py) / KY * SH, 3)
def Y2(py): return Y(py - 3)      # 2층 px(옛 +434 기준) → 바른 위치


# ---------------- 높이 (v3.6: 1:20 상세도의 벽돌 켜 자로 통일) ----------------
# 켜 자: 1켜 = 0.0697 m = 2寸3分(東京形 벽돌 2寸 + 줄눈 3分), 0켜 = 지반선(GL) = 모델 Z 0.
# 47430 矩計(72.1 px/m, 0켜 y 1000)·47428 階段(70.3, y 884)·47431 角家(106.84, y 1719.3)·47425 玄関(110.5, y 1819)
# 단면이 ±0.02 m 안에서 서로 맞는다. (v3.5 까지는 47431 을 0.0687 m/켜·지면 y 1716 으로, 47425 를 지면 y 1797 로 읽어
# 몸체가 1.3 % 낮고 탑·양옆 방 장식은 0.20 m 낮았다 — MODEL_NOTES 「v3.6 높이 기준」)
# v3.9: 1.15 · 5.49 는 마루가 아니라 **걸레받이 윗선**이었다(오독). 마루 널 윗면은 다섯 장의 1:20 斷面에서
#   1층 .93(47430 .933/.945 · 47428 .921/.910 · 47431 .924/.908 · 47426 .894 · 47438 .909–.932), 2층 5.27(47430 5.283/5.257 · 47428 5.262).
Z_1F, Z_1C = 0.93, 4.62           # 1층 마루(널 윗면), 1층 반자(평반자 밑면) — 반자돌림 4.48–4.62
Z_2F, Z_2C = 5.27, 9.01           # 2층 마루, 2층 반자 — 반자돌림 8.86–9.01 (47430 斷面)
Z_SK1, Z_SK2 = 1.15, 5.49         # 걸레받이 윗선(1·2층)
Z_CORN = 10.05                    # 처마 돌림띠·물받이 윗면 = 지붕 시작 (47425 144켜 10.04 · 47430 · 47431 10.04–10.08)
CORN_H = 0.15                     # 반자돌림(廻縁) 높이 (47430 斷面: 벽에서 0.15 내려옴, 내밀기 ≈ 0.20)
# 지붕: 47430 横斷面(가로 74.1 px/m, 세로 72.1) 뒤 물매 0.635 px/px → 0.653, 용마루(지붕면) 12.75 →
# 처마 10.05 높이에서 지붕면이 벽 중심선 밖 0.50 m(= 바깥면 + 0.27, 물받이 안쪽 끝).
PITCH, OVH = 0.653, 0.27
RISER_LO, RISER_HI = 13, 10       # v3.9: 47428 斷面·正面·平面, 47421 1·2층 평면 4곳 모두 1층 → 참 13단, 참 → 2층 10단(옛 12 + 11 은 오독)
DOOR_H = 2.40

# ---------------- 벽 중심선 (척 → m) ----------------
WO, WI = sh(105), sh(81)          # 날개 바깥·안쪽 벽 |X|
WF, WR = sh(-18), sh(72)          # 날개 앞·뒤 벽 Y
BR = sh(24)                       # 몸체 뒷벽 Y (앞벽 = 0)
FX0, FX1, FF = sh(9.5), sh(20), sh(-3)   # 중앙 통로벽(탑 기둥) |X|, 양옆 방 바깥 |X|, 양옆 방 앞벽 Y
CR = sh(37.5)                     # 중앙 뒤 돌출부 뒷벽 Y
P0, P1 = sh(7.35), 3.117          # 탑 기둥(정면 폭) |X| (현관정면상세 47425: 기둥선 496/598·1092/1194, 가로 111.95 px/m → 2.206/3.117; 47434 2.17/3.08)
TD = sh(20.5)                     # 탑 깊이(중앙상세 "205")
T1, T2, TP = 0.46, 0.35, 0.58     # 외벽 1층 2B, 2층 1½B(바깥면 수직), 탑 기둥 2½B
H1 = T1 / 2                       # 중심선 → 바깥면
# v3.6: 탑 아래 앞 돌출부(양옆 방) 안쪽 면 |X|. 통로벽 芯 ±9.5척(평면 47421 기둥벽 芯々 19'00)에서 2B 의 반 = 2.649 m.
#   47425(1:20, 가로 111.95 px/m·중심 843.4) 2.657, 47434(1:100) 2.62–2.68. 예전 P0(2.227)는 지붕 위 탑 기둥 폭이라 돌출부와 다르다.
PR = FX0 - T1 / 2


def box(x0, x1, y0, y1, z0, z1):
    # v3.10 시험: 4·6자리로 쓰면 3자리 반올림(±0.5 mm)이 숨기던 같은 면 3곳(탑↔INT 0.12, 기단↔차양문 단, 1F 바닥)이 드러나고
    # 정문 깎기 교차가 비다양체가 되며, 5.27 실틈은 그대로였다 → 3자리 유지(실틈은 불리언 자체 문제).
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1))
    return f"box({x1-x0:.3f}, {y1-y0:.3f}, {z1-z0:.3f}, at=({(x0+x1)/2:.3f}, {(y0+y1)/2:.3f}, {(z0+z1)/2:.3f}))"


def T(x0, x1, y0, y1, z0, z1):
    return (*sorted((x0, x1)), *sorted((y0, y1)), z0, z1)


# 바깥면 기준 덩어리(평면 직사각형: x0,x1,y0,y1)
FOOT = [(-(WO + H1), -(WI - H1), WF - H1, WR + H1), (WI - H1, WO + H1, WF - H1, WR + H1),   # 날개
        (-WI, WI, -H1, BR + H1),                                                            # 몸체
        (-(FX0 + TP / 2), FX0 + TP / 2, BR - 0.2, CR + H1),                                 # 중앙 뒤 돌출부
        (-(FX1 + H1), -PR, FF - H1, 0.0), (PR, FX1 + H1, FF - H1, 0.0)]                     # 양옆 방 + 탑 기둥
mass = [box(*f, 0, Z_CORN) for f in FOOT]

# ---------------- 방 (평면 px: x0,x1,y0,y1) — 1층은 Y(), 2층은 Y2() ----------------
ROOMS_1F = [
    (290, 388, 552, 676), (290, 360, 679, 752), (363, 388, 679, 856), (290, 388, 757, 805),
    (290, 360, 807, 856), (290, 388, 859, 933),                                   # 왼쪽 날개
    (362, 703, 758, 785), (395, 505, 788, 857), (509, 600, 788, 857), (602, 657, 758, 857),
    (660, 703, 788, 869),                                                          # 왼쪽 몸체
    (792, 837, 788, 828), (792, 837, 831, 869), (840, 892, 758, 857), (895, 960, 788, 857),
    (963, 1021, 788, 857), (1024, 1100, 788, 857), (792, 1133, 758, 785),          # 오른쪽 몸체
    (1106, 1206, 552, 622), (1106, 1131, 625, 882), (1134, 1206, 625, 674), (1134, 1206, 677, 752),
    (1106, 1206, 757, 806), (1134, 1206, 808, 856), (1106, 1131, 885.5, 933), (1134, 1206, 859, 933),
]
# v3.9 土間(오른 날개 앞, 47421·47426 支拂口 斷面): 복도와 칸막이 y 882–885.5(옛 857.5 는 벽 중심선 연장), 바닥 .715(콘크리트)
DOMA, Z_DOMA = (1106, 1131, 885.5, 933), 0.715
DOMA_STEP = (1107, 1127.5, 885.5, 889.5, 0.916)                                  # 문 앞 디딤단(x0, x1, y0, y1, 윗면)
ROOMS_2F = [
    (290, 388, 552, 628), (290, 357, 631, 679), (290, 357, 682, 752), (360, 388, 631, 859),
    (290, 388, 757, 812), (290, 357, 814, 859), (290, 388, 862, 933),
    (362, 1133, 758, 785),                                                         # 2층 복도(중앙 관통)
    (395, 504, 788, 857), (507, 600, 788, 857), (602, 657, 758, 857), (660, 703, 788, 869),
    (710, 785, 703, 752), (710, 785, 788, 857),                                    # 중앙 문서과·앞방
    (792, 837, 788, 869), (840, 892, 758, 857), (895, 960, 788, 857), (963, 1100, 788, 857),
    (1106, 1206, 552, 672), (1106, 1131, 677, 859), (1134, 1206, 677, 752), (1106, 1206, 757, 806),
    (1134, 1206, 808, 858), (1106, 1206, 862, 933),
]
PASSAGE = (710, 785, 703, 857)    # 중앙 관통 통로(지면 높이, 앞 정문 ↔ 뒤 아치)
STAIR_1F = [(290, 388, 757, 805), (1106, 1206, 757, 806), (602, 657, 758, 857), (840, 892, 758, 857)]
STAIR_2F = [(290, 388, 757, 812), (1106, 1206, 757, 806)]

# 문: ("h", y, x0, x1) = X 방향 벽, ("v", x, y0, y1) = Y 방향 벽 (px)
DOORS_1F = [("h", 677, 365, 380), ("h", 786, 405, 420), ("h", 786, 483, 498), ("h", 786, 520, 535),
            ("h", 786, 576, 591), ("h", 786, 670, 685), ("h", 858, 292, 307), ("h", 858, 366, 381),
            ("h", 786, 903, 918), ("h", 786, 970, 985), ("h", 786, 1032, 1047), ("h", 623, 1110, 1125),
            ("h", 675.5, 1188, 1201), ("h", 857.5, 1188, 1201), ("h", 883.75, 1112, 1125),
            ("v", 311.25, 786, 799), ("v", 1182, 786, 799), ("v", 507, 835, 849),
            ("v", 361, 725, 740), ("v", 361, 822, 837), ("v", 838, 798, 812), ("v", 838, 840, 855),
            ("v", 1132, 640, 655), ("v", 1132, 725, 740), ("v", 1132, 815, 830), ("v", 1132, 862, 877)]
DOORS_2F = [("h", 629, 368, 383), ("h", 786, 405, 420), ("h", 786, 478, 493), ("h", 786, 518, 533),
            ("h", 786, 573, 588), ("h", 786, 675, 690), ("h", 786, 740, 755), ("h", 755, 738, 753),
            ("h", 786, 800, 815), ("h", 786, 905, 920), ("h", 786, 975, 990), ("h", 786, 1058, 1073),
            ("h", 675, 1116, 1131), ("h", 674.5, 1188, 1201), ("h", 680.5, 295, 310),
            ("h", 860, 295, 310), ("h", 860, 368, 383), ("h", 860, 1116, 1131), ("h", 860, 1188, 1203),
            ("v", 505.5, 838, 852), ("v", 961.5, 839, 853),
            ("v", 358, 647, 662), ("v", 358, 729, 744), ("v", 358, 830, 845),
            ("v", 1132, 720, 735), ("v", 1132, 820, 835)]
PASSAGE_DOORS = [("v", 706.5, 772), ("v", 788.5, 772)]                          # 廊下昇降口(47438 1:20): 벽 중심선 x, 문 가운데 y
PD = dict(w=1.245, sill=0.744, spring=3.23, head=3.09, crown=3.85, dep=0.335)  # 개구 폭 · 돌 문지방(셋째 단) 윗면 · 홍예 시작 · 문짝 머리 · 꼭대기 · 돌 문지방 깊이

# 47421 평면도 문짝 개폐·경첩 방향·쌍여닫이 표: (층, o, c, a) -> (경첩끝 'lo'|'hi'|'dbl', 여는쪽 'N'|'S'|'E'|'W')
# 'lo' = 작은 u (가로벽 W, 세로벽 S), 'hi' = 큰 u (가로벽 E, 세로벽 N), 'dbl' = 양쪽 경첩 쌍여닫이
DOOR_SWINGS = {
    # 1F
    ("1F", "h", 677, 365): ("dbl", "N"), ("1F", "h", 858, 366): ("dbl", "S"), ("1F", "h", 623, 1110): ("dbl", "N"),
    ("1F", "h", 786, 405): ("lo", "S"),  ("1F", "h", 786, 483): ("hi", "S"),
    ("1F", "h", 786, 520): ("lo", "S"),  ("1F", "h", 786, 576): ("hi", "S"),
    ("1F", "h", 786, 670): ("hi", "S"),  ("1F", "h", 858, 292): ("lo", "S"),
    ("1F", "h", 786, 903): ("lo", "S"),  ("1F", "h", 786, 970): ("lo", "S"),  ("1F", "h", 786, 1032): ("lo", "S"),
    ("1F", "h", 675.5, 1188): ("hi", "S"), ("1F", "h", 857.5, 1188): ("hi", "S"), ("1F", "h", 883.75, 1112): ("lo", "N"),
    ("1F", "v", 311.25, 786): ("lo", "E"),  ("1F", "v", 1182, 786): ("lo", "W"), ("1F", "v", 507, 835): ("lo", "W"),
    ("1F", "v", 361, 725): ("lo", "W"),  ("1F", "v", 361, 822): ("lo", "W"),
    ("1F", "v", 838, 798): ("hi", "W"),  ("1F", "v", 838, 840): ("lo", "W"),
    ("1F", "v", 1132, 640): ("hi", "E"), ("1F", "v", 1132, 725): ("lo", "E"),
    ("1F", "v", 1132, 815): ("hi", "E"), ("1F", "v", 1132, 862): ("hi", "E"),
    # 2F
    ("2F", "h", 629, 368): ("dbl", "N"), ("2F", "h", 860, 368): ("dbl", "S"),
    ("2F", "h", 675, 1116): ("dbl", "N"), ("2F", "h", 860, 1116): ("dbl", "S"),
    ("2F", "h", 786, 405): ("lo", "S"),  ("2F", "h", 786, 478): ("hi", "S"),
    ("2F", "h", 786, 518): ("lo", "S"),  ("2F", "h", 786, 573): ("hi", "S"),
    ("2F", "h", 786, 675): ("hi", "S"),  ("2F", "h", 786, 740): ("hi", "S"),  ("2F", "h", 755, 738): ("lo", "N"),
    ("2F", "h", 786, 800): ("lo", "S"),  ("2F", "h", 786, 905): ("hi", "S"),
    ("2F", "h", 786, 975): ("lo", "S"),  ("2F", "h", 786, 1058): ("hi", "S"),
    ("2F", "h", 674.5, 1188): ("hi", "N"), ("2F", "h", 680.5, 295): ("lo", "S"),
    ("2F", "h", 860, 295): ("lo", "S"),  ("2F", "h", 860, 1188): ("hi", "S"),
    ("2F", "v", 505.5, 838): ("lo", "W"), ("2F", "v", 961.5, 839): ("lo", "E"),
    ("2F", "v", 358, 647): ("hi", "W"),  ("2F", "v", 358, 729): ("lo", "W"),  ("2F", "v", 358, 830): ("lo", "W"),
    ("2F", "v", 1132, 720): ("lo", "E"), ("2F", "v", 1132, 820): ("lo", "E"),
}
_SWING_VEC = {"N": (0, 1), "S": (0, -1), "E": (1, 0), "W": (-1, 0)}   # 통로 → 1층 복도(계단 올라)


def rbox(r, fl):
    yf = Y if fl == "1F" else Y2
    return (*sorted((X(r[0]), X(r[1]))), *sorted((yf(r[2]), yf(r[3]))))


# ---------------- 외벽 안쪽 면(층마다 다름) ----------------
def inner_boxes(d, z0, z1):
    """바깥면에서 d 만큼 안쪽 영역(외피/내부 분리용)."""
    return [(-(WO + H1) + d, -(WI - H1) - d, WF - H1 + d, WR + H1 - d, z0, z1),
            (WI - H1 + d, WO + H1 - d, WF - H1 + d, WR + H1 - d, z0, z1),
            (-(WO + H1) + d, WO + H1 - d, -H1 + d, BR + H1 - d, z0, z1),
            (-(FX0 + TP / 2) + d, FX0 + TP / 2 - d, BR - 0.3, CR + H1 - d, z0, z1),
            (-(FX1 + H1) + d, -(FX0 + TP / 2), FF - H1 + d, -H1 + d + 0.01, z0, z1),
            (FX0 + TP / 2, FX1 + H1 - d, FF - H1 + d, -H1 + d + 0.01, z0, z1)]


# v3.10: 2층 안쪽 영역을 Z_2F 보다 8 mm 아래서 시작(3 mm 는 걸레받이 밑 5.265 · 문 커터 5.258 과 1–2 mm 라 겹침) — 1층 벽 턱(2층 벽이 얇아지는 0.11 띠) 윗면 5.27 을 INT 바닥이 덮어,
#   EXT 턱 윗면과 INT 바닥 윗면이 같은 높이로 맞닿아 생기던 실틈 겹침(불리언 0.1–0.6 mm)을 없앤다. 턱 윗면(EXT)은 8 mm 아래에 묻힌다.
INNER_T = inner_boxes(T1, -0.2, Z_2F - 0.008) + inner_boxes(T2, Z_2F - 0.008, Z_CORN + 0.2)
INNER = [box(*t) for t in INNER_T]


def in_lines(d):
    """외벽 안쪽 면 선: (값, 다른 축 범위 lo, hi). 범위 밖의 방은 그 선에 맞추지 않는다
    (예: 몸체 앞벽 안쪽 선을 날개 안 방에 적용하면 이웃 방이 같은 선으로 끌려가 겹쳐 칸막이가 사라진다)."""
    big = 99.0
    wing_y = (WF - H1, WR + H1)
    xs, ys = [], []
    for s in (-1, 1):
        xs += [(s * (WO + H1 - d), *wing_y),                                   # 날개 바깥벽
               (s * (WI - H1 + d), WF - H1, 0.0), (s * (WI - H1 + d), BR + H1, WR + H1),   # 날개 안쪽(안뜰) 벽: 몸체 구간 제외
               (s * (FX1 + H1 - d), FF - H1, 0.0),                             # 양옆 방 바깥벽
               (s * (FX0 + TP / 2), FF - H1, CR + H1), (s * (FX0 - TP / 2), FF - H1, CR + H1)]   # 탑 기둥·통로벽
    wing_x = [(-(WO + H1), -(WI - H1)), (WI - H1, WO + H1)]
    ys += [(-H1 + d, -(WI - H1), WI - H1), (BR + H1 - d, -(WI - H1), WI - H1)]            # 몸체 앞·뒤벽(날개 제외)
    ys += [(v, *wx) for wx in wing_x for v in (WF - H1 + d, WR + H1 - d)]                  # 날개 앞·뒤벽
    ys += [(CR + H1 - d, -(FX0 + TP / 2), FX0 + TP / 2), (FF - H1 + d, -(FX1 + H1), FX1 + H1)]
    return xs, ys


IN1, IN2 = in_lines(T1), in_lines(T2)


def snap(v, lines, out, lo=-99.0, hi=99.0, tol=0.36):
    """외벽 안쪽 면 가까이면 그 면에서 5 mm 바깥으로(같은 평면이 겹치면 불리언이 비다양체가 됨).
    lines = (값, 범위 lo, hi); 방의 다른 축 구간 [lo, hi] 와 0.3 m 이상 겹치는 선만 쓴다."""
    cand = [l for l, a, b in lines if min(hi, b) - max(lo, a) > 0.3]
    if not cand:
        return v
    best = min(cand, key=lambda l: abs(v - l))
    return round(best + out * 0.005, 3) if abs(v - best) < tol else v


def room_rect(r, fl):
    """방 안쪽 직사각형(외벽 안쪽 면에 맞춘 값)."""
    x0, x1, y0, y1 = rbox(r, fl)
    lx, ly = IN1 if fl == "1F" else IN2
    return snap(x0, lx, -1, y0, y1), snap(x1, lx, 1, y0, y1), snap(y0, ly, -1, x0, x1), snap(y1, ly, 1, x0, x1)


def room_box(r, fl, z0, z1):
    return box(*room_rect(r, fl), z0, z1)


# ---------------- 창 (평면 47421 외벽 개구 판독, 척) ----------------
# 창 종류: 폭·창대·윗선·머리 모양(flat/seg/arch) — 높이는 각가상세·현관상세·정면도 보정값
# v3.6: 높이는 모두 1:20 상세도 켜 자(GL = 0) 기준으로 다시 읽음. z0 = 돌 창대 윗면, z1 = 머리(평)·홍예 시작(아치)
WTYPE = {
    # 몸체 정면 1층(47430 表側窓 1:20): 창대 윗면 1.72, 머리 3.93(액자 돌 윗면 4.00), 위로 쐐기돌 3.93–4.47
    "BF1": dict(w=0.91, z0=1.72, z1=3.93, head="flat"),
    # 계단실 정면 1층(47428 窓外面·窓内面·斷面, v3.10): 개구·돌 둘레는 BF1 과 같고, 여닫이 두 짝 + 띠장(2.937–3.065) 까지 벽을 뚫고,
    # 그 위(3.062–3.93)는 계단참(3.41)이 지나가는 막힌 판 — 벽은 바깥면에서 판 틀 뒷면(.329) 3 mm 앞까지만 판다(gyeonggi_wing.BS1)
    "BS1": dict(w=0.91, z0=1.72, z1=3.93, head="flat", glaze_top=3.062, blind_d=0.326),
    # 몸체 정면 2층(47430 表側窓): 창대 윗면 6.09, 평아치 홍예 시작 7.98, 크라운 8.14. 창대 밑 받침(5.60–6.07)
    "BF2": dict(w=0.91, z0=6.09, z1=8.08, head="seg", rise=0.125),   # v3.10: 47430 表側 받침 8.08–8.09 · 크라운 8.20(앞벽 斷面 8.225) — 裏側 R2 와 같은 꼴
    # v3.9 배면·측면·날개(47430 裏側 · 47431 · 47426 · 47427, WING_READINGS.md). z0 = 벽 개구 밑(돌 창대 속), 창짝·창대 돌은 gyeonggi_wing.py
    "R1": dict(w=0.915, z0=1.66, z1=3.90, head="flat"),            # 1층: 벽돌 부챗살 윗면 4.184
    "R2": dict(w=0.91, z0=6.10, z1=8.07, head="seg", rise=0.12),   # 2층: 시작 8.07, 꼭대기 8.19, 부챗살 윗면 8.42
    "RN": dict(w=0.634, z0=1.66, z1=3.435, head="flat"),           # 오른 날개 안뜰 1층 좁은 창(47426)
    "RS": dict(w=0.915, z0=1.66, z1=3.05, head="flat"),            # 날개 계단참(3.383, 밑 3.156) 아래 창(47427)
    "RH": dict(w=0.91, z0=6.10, z1=8.07, head="seg", rise=0.12),   # 안뜰 2층 앞 창: 갓 달린 돌 둘레(47426), 개구는 R2
    "WA1": dict(w=0.915, z0=1.68, z1=3.505, head="arch"),          # 날개 정면 1층 반원 아치(47431)
    "WF2": dict(w=0.908, z0=6.08, z1=8.233, head="seg", rise=0.094),   # 날개 정면 2층 쌍창(47431)
    # 중앙 양옆 방·탑 아래(47425 玄関 1:20): 옛 지면 y 1797 → 켜 자 0켜 y 1819: +0.199
    "FA1": dict(w=0.86, z0=1.749, z1=3.499, head="arch"),          # 1층 아치창
    "FL2": dict(w=0.76, z0=6.15, z1=7.90, head="seg", rise=0.07),     # 2층 쌍창(47425: 폭 0.76, 6.15–7.90 + 평아치 크라운 7.97(v3.10: 네모 아님), 벽돌 평아치 윗면 8.195)
    "C2": dict(w=0.90, z0=6.15, z1=8.205, head="seg", rise=0.05),     # 탑 아래 2층 세 창(47425 v3.10: 옆 8.205 · 크라운 8.255 = 부채 밑면, 옛 7.98/8.23 은 유리 아치 오독)
}
DZ_G = 0.199                                         # 47425·47438 옛 판독값(지면 y 1797) → 켜 자 기준(0켜 y 1819)
BAR_F = [27.8, 35.8, 43.8, 51.8, 59.7, 67.7, 75.8]
BAR_B = [16.2, 25.9, 35.5, 45.2, 54.8, 64.4, 74.3]
# 날개 옆면 창 자리 Y(m): 47421 평면 · 47437 기초 · 47427 입면 평균(v3.9). (1층, 2층). 1층 5.38/5.40 은 계단참 밑 작은 창(RS)
WSIDE = {-1: ([-3.66, -1.64, 1.78, 8.73, 11.39, 14.58, 17.18, 19.82], [-2.66, 1.75, 5.35, 8.71, 11.33, 14.49, 17.88, 20.21]),
         1: ([-3.63, -1.63, 1.82, 8.76, 11.40, 14.62, 18.07, 19.98], [-2.65, 1.79, 5.42, 8.78, 11.01, 14.40, 17.09, 19.67])}
WSTAIR = {-1: 5.38, 1: 5.40}
WINNER = {-1: ([-2.74, 14.71, 17.24, 19.77], [-2.70, 10.96, 14.43, 17.87, 20.22]),      # 앞 2층(−2.70/−2.71)은 갓 달린 창 RH
          1: ([-0.99, 14.60, 18.98], [-2.71, 10.89, 14.50, 17.17, 19.70])}                # −0.99 = 좁은 창 RN
WX1, WX2, WXB = 0.8385, 0.6745, 1.58                                                      # 날개 중심에서: 정면 1·2층 창, 배면 창


def window_records():
    """(축, u, 종류, 벽 중심선, 바깥 부호, 벽 이름). 축 'x' = X 방향 벽(u = X), 'y' = Y 방향 벽(u = Y)."""
    w = []
    for s in (-1, 1):
        for c in BAR_F:          # 첫 칸(±27.8척)은 중앙 계단실 → 1층 창은 위가 막힌 BS1(47428)
            w += [("x", sh(s * c), "BS1" if c == BAR_F[0] else "BF1", 0.0, -1, "bar_f"), ("x", sh(s * c), "BF2", 0.0, -1, "bar_f")]
        for c in BAR_B:
            w += [("x", sh(s * c), "R1", BR, 1, "bar_b"), ("x", sh(s * c), "R2", BR, 1, "bar_b")]
        w += [("x", sh(s * 3.1), "R2", CR, 1, "cen_b")]
        w += [("y", sh(30.2), "R2", s * (FX0 + TP / 2 - H1), s, "cen_s")]   # 2F 중앙 뒤 돌출부(E) 동·서 측면 창(47421·47424·47432)
        w += [("x", round(s * (FX1 + H1 + PR) / 2, 4), "FA1", FF, -1, "flank")]   # v3.10: 양옆 방 앞면 가운데 ±4.4697(47425 −4.4755 · 환기구 −4.4885; 옛 14.7척 = 2층 쌍창 가운데)
        w += [("x", sh(s * c), "FL2", FF, -1, "flank") for c in (12.7, 16.7)]   # 47425(가로 111.95 px/m): 가운데 −3.849 · −5.068
        w += [("x", round(s * 1.677, 4), "C2", 0.0, -1, "tower")]   # v3.14 47425 1:20: 붙임기둥 면 2.2815 · 1.0725 가운데 = 창틀 가운데 1.678/1.686 (옛 5.5척 1.667)
        xw = s * sh(93)                                                                      # 날개 중심(93척)
        for e in (-1, 1):
            w += [("x", round(xw + e * WX1, 4), "WA1", WF, -1, "wing_f"), ("x", round(xw + e * WX2, 4), "WF2", WF, -1, "wing_f")]
            w += [("x", round(xw + e * WXB, 4), "R1", WR, 1, "wing_b"), ("x", round(xw + e * WXB, 4), "R2", WR, 1, "wing_b")]
        f1, f2 = WSIDE[s]
        w += [("y", c, "R1", s * WO, s, "wing_o") for c in f1] + [("y", WSTAIR[s], "RS", s * WO, s, "wing_o")]
        w += [("y", c, "R2", s * WO, s, "wing_o") for c in f2]
        i1, i2 = WINNER[s]
        w += [("y", c, "RN" if (s > 0 and c < 0) else "R1", s * WI, -s, "wing_i") for c in i1]
        w += [("y", c, "RH" if c < 0 else "R2", s * WI, -s, "wing_i") for c in i2]
    w += [("x", 0.0, "C2", 0.0, -1, "tower")]
    return w


def seg_cutter(w, z0, z1, rise, cx, cy, ax, depth):
    """평아치 머리 개구: 직사각형 + (원기둥 ∩ 개구 폭). z1 = 홍예 시작, 크라운 = z1 + rise."""
    c = w / 2
    R = (c * c + rise * rise) / (2 * rise)
    zc = z1 + rise - R
    if ax == "x":
        rect = box(cx - c, cx + c, cy - depth / 2, cy + depth / 2, z0, z1 + 0.005)
        cyl = f"cyl({R:.3f}, {depth:.3f}, segs=64, axis=y, at=({cx:.3f}, {cy:.3f}, {zc:.3f}))"
        clip = box(cx - c, cx + c, cy - depth / 2 - 0.01, cy + depth / 2 + 0.01, z1 - 0.01, z1 + rise + 0.01)
    else:
        rect = box(cy - depth / 2, cy + depth / 2, cx - c, cx + c, z0, z1 + 0.005)
        cyl = f"cyl({R:.3f}, {depth:.3f}, segs=64, axis=x, at=({cy:.3f}, {cx:.3f}, {zc:.3f}))"
        clip = box(cy - depth / 2 - 0.01, cy + depth / 2 + 0.01, cx - c, cx + c, z1 - 0.01, z1 + rise + 0.01)
    return f"({rect} | add({cyl} | intersect({clip})))"


def arch_cutter(w, z0, zs, cx, cy, ax, depth):
    """반원 아치 개구: 직사각형(창대~홍예 시작) + 반원기둥."""
    c = w / 2
    if ax == "x":
        rect = box(cx - c, cx + c, cy - depth / 2, cy + depth / 2, z0, zs + 0.005)
        cyl = f"cyl({c:.4f}, {depth:.3f}, segs=64, axis=y, at=({cx:.3f}, {cy:.3f}, {zs:.3f}))"
    else:
        rect = box(cy - depth / 2, cy + depth / 2, cx - c, cx + c, z0, zs + 0.005)
        cyl = f"cyl({c:.4f}, {depth:.3f}, segs=64, axis=x, at=({cy:.3f}, {cx:.3f}, {zs:.3f}))"
    return f"({rect} | add({cyl}))"


CUT_D = 0.80                       # 개구 커터 깊이(벽 중심선 ± 0.40)


def opening_cut(ax, u, wc, t, depth=CUT_D):
    w, z0, z1, head = t["w"], t["z0"], t["z1"], t["head"]
    if head == "seg":
        return seg_cutter(w, z0, z1, t["rise"], u, wc, ax, depth)
    if head == "arch":
        return arch_cutter(w, z0, z1, u, wc, ax, depth)
    if ax == "x":
        return box(u - w / 2, u + w / 2, wc - depth / 2, wc + depth / 2, z0, z1)
    return box(wc - depth / 2, wc + depth / 2, u - w / 2, u + w / 2, z0, z1)


def win_cut(r):
    ax, u, k, wc, out, _ = r
    t = WTYPE[k]
    if "glaze_top" not in t:
        return opening_cut(ax, u, wc, t)
    # 47428 계단실 창(BS1): 띠장 위(glaze_top–z1)는 막힌 판(나무, gyeonggi_wing.sash_bs1).
    #   판 자리는 바깥면에서 blind_d 까지만 파고, 그 뒤는 벽(계단참 앞판 쪽, 47428 窓内面 · 斷面)으로 남긴다.
    g = t["glaze_top"]
    lower = opening_cut(ax, u, wc, dict(t, z1=g, head="flat"))
    f0 = wc + out * (H1 + 0.05)
    f1 = wc + out * (H1 - t["blind_d"])
    a, b = sorted((f0, f1))
    blind = box(u - t["w"] / 2, u + t["w"] / 2, a, b, g, t["z1"]) if ax == "x" else box(a, b, u - t["w"] / 2, u + t["w"] / 2, g, t["z1"])
    return f"({lower} | add({blind}))"


# ---------------- 문 ----------------
# 기록: (축, 벽 중심선, u0, u1, 바닥 z, 높이, 종류, 층, 원본)
FR = 0.06                          # 문틀·창틀 각재 폭
GATE_W, GATE_SPRING, GATE_CROWN = 3.50, 3.279, 3.699   # 정문(현관정면상세 47425 1:20, v3.6 켜 자 +0.199): 문설주 선 x 647/1039 → 가로 111.95 px/m 로 3.50(11.6척), 평아치
# v3.10 정문 벽(통로벽 사이 앞벽) 두께: 47425 斷面(정문 중심선) 앞면 1375.6 · 뒷면 1443.1 이 바닥부터 2층 마루(5.2)까지 한 줄 → 67.5 px = 0.603
#   (평면 47421 도 이 벽만 두껍다: 먹 칠 0.73 vs 보통 벽 0.50). 쇠살문 경첩 기둥은 뒷면 0.05 앞(斷面 1435.6–1438.6 → 가운데 y 0.322).
GATE_T = 0.603
GATE_BACK = round(-T1 / 2 + GATE_T, 3)                    # 0.373 = 통로 쪽 면
GATE_LEAF_Y = 0.322                                       # 쇠살문 판 가운데
# 47425 정면: 쇠살문 바깥 기둥(문살 틀) 바깥선 |x| 1.687 = 문 옆면(1.748)에서 0.061 안. 경첩 고리 z 1.59–1.66 · 2.53–2.60(斷面 기둥 고리와 같은 높이)
GATE_HINGE_GAP = 0.061
GATE_PINTLES = (1.6235, 2.5645, 0.063)                    # 경첩 고리 가운데 z 2곳, 높이
# 쇠살문 한 짝(47425 정면 1:20 v3.10 재판독, 높이 = 절대 z; 판 밑 = 포장 + 0.01). 옛 값(v3.4)은 v3.6 켜 자 보정 전 판독이라 0.05–0.27 높았다.
#   밑틀 윗선 0.168 · 고리 줄 가로대 0.358 / 0.520(고리 지름 0.14, 한 짝 10개) · 가운데 가로대 1.646 · 아케이드 구슬 1.912 / 위 가로대 1.995
#   곡선 손잡이대 z = zc + sag·(1−t)² (t = 경첩 0 → 가운데 1; 칸 가운데 20점 최소제곱, rms 1.9 / 5.5 mm)
#   경첩 쪽 기둥 꼭대기 2.92(정면 2.913 · 斷面 2.933) · 가운데 기둥 머리 2.40–2.43 · 꼭지 끝 2.614
#   세로살: 위 9개(경첩 ~ 꼭대기), 사이 살 10개는 고리 줄 위 가로대 ~ 가운데 가로대만(그 위·아래는 위 살만)
GATE_LEAF = dict(bot_top=0.168, ring_rails=(0.358, 0.520), ring=(0.439, 0.060, 0.010), mid=1.646,
                 bead=1.912, arc_top=1.995, rail_h=0.026, up=(2.3373, 0.4453), lo=(2.1870, 0.4303),
                 hinge_top=2.92, centre_top=2.40, cap_h=0.03, finial_top=2.614)
Z_PAVE = 0.132                                             # 중앙 통로 포장 윗면(47438 斷面 y 1889.5)
# v3.9 안뜰 문 3곳은 모두 차양문(47426 表入口 1:20 · 47427 · 47421). 아치문 廊下昇降口(47438)는 중앙 통로 → 복도 문(PASSAGE_DOORS).
OMOTE_W, CD_TOP, CD_HEAD = sh(5.0), 3.885, 3.085           # 개구 폭 5尺, 채광창 윗선, 문짝 머리
# (날개 부호, 가운데 Y, 문지방 윗면, 단 수, 격자 유리 밑, 아래 판 (z0, z1))
EXT_DOORS = ((-1, 10.85, 0.94, 5, 1.892, (1.12, 1.772)), (1, 10.88, 0.94, 5, 1.892, (1.12, 1.772)), (1, -2.727, 0.745, 4, 1.697, (0.925, 1.577)))
CD_TREAD = 0.305                                           # 차양문 바깥 단 디딤(47426 斷面 코 .30 · .61 · .915)


def door_records():
    d = []
    for lst, zf, fl, yf in ((DOORS_1F, Z_1F, "1F", Y), (DOORS_2F, Z_2F, "2F", Y2)):
        for o, c, a, b in lst:
            dh = 1.82 if (fl == "1F" and o == "v" and c in (311.25, 1182)) else DOOR_H   # 계단참 아래 給仕控所 문
            if o == "h":
                d.append(("x", yf(c), *sorted((X(a), X(b))), zf, dh, "in", fl, (o, c, a, b)))
            else:
                d.append(("y", X(c), *sorted((yf(a), yf(b))), zf, dh, "in", fl, (o, c, a, b)))
    for o, c, py in PASSAGE_DOORS:
        d.append(("y", X(c), round(Y(py) - PD["w"] / 2, 4), round(Y(py) + PD["w"] / 2, 4), Z_1F, round(PD["head"] - Z_1F, 4), "passage", "1F", (o, c, py, py)))
    d += [("x", 0.0, -GATE_W / 2, GATE_W / 2, Z_PAVE + 0.01, GATE_SPRING - 0.25 - Z_PAVE - 0.01, "gate", "1F", None)]     # 정문 쇠살문
    for i, (s, yc, zs, *_r) in enumerate(EXT_DOORS):
        d.append(("y", s * WI, round(yc - OMOTE_W / 2, 4), round(yc + OMOTE_W / 2, 4), zs, round(CD_HEAD - zs, 4), "ext", "1F", i))
    return d


def door_cut(r):
    ax, wc, u0, u1, zf, h, kind, _, src = r
    if kind == "gate":
        t = dict(w=u1 - u0, z0=-0.05, z1=GATE_SPRING, head="seg", rise=GATE_CROWN - GATE_SPRING)
        return opening_cut(ax, (u0 + u1) / 2, wc, t, depth=1.2)
    if kind == "ext":                                                          # 차양문: 문지방 돌 밑 12 mm 부터 채광창 위까지, 안쪽은 벽 안면 5 mm 앞까지
        o = 1 if wc < 0 else -1                                                # 안뜰 쪽
        a, b = sorted((wc + o * (H1 + 0.27), wc - o * (T1 - H1 - 0.004)))
        return box(a, b, u0, u1, zf - 0.012, CD_TOP)
    if kind == "passage":                                                      # 廊下昇降口(47438): 반원 아치, 통로 쪽 .335 는 돌 문지방(.744)까지 낮음
        o = 1 if wc < 0 else -1                                                # 통로 쪽
        xf = o * -abs(X(PASSAGE[1]))                                           # 통로 벽면
        a, b = sorted((xf + o * 0.30, xf - o * PD["dep"]))
        arch = opening_cut(ax, (u0 + u1) / 2, wc, dict(w=PD["w"], z0=zf, z1=PD["spring"], head="arch"), depth=1.1)
        return f"({arch} | add({box(a, b, u0, u1, PD['sill'] - 0.012, 2.0)}))"
    t = 0.8
    if ax == "x":
        return box(u0, u1, wc - t / 2, wc + t / 2, zf, zf + h)
    return box(wc - t / 2, wc + t / 2, u0, u1, zf, zf + h)


# 뒤 아치(배면도 47427): v3.10 폭 = 정문과 같은 3.50. 옛 sh(12)=3.636 은 근거 기록 없는 어림.
#   47421 평면: 앞·뒤 개구 먹 가장자리가 같은 px(723.4 / 772.2). 47427(1:100) 개구 3.52. 홍예 시작·꼭대기도 정문과 1 px 안에서 같다.
REAR_ARCH = dict(w=GATE_W, z0=-0.05, z1=GATE_SPRING, head="seg", rise=GATE_CROWN - GATE_SPRING)
# 중앙 통로 = 바깥 공간(47425 斷面·47438 廊下昇降口正面: 통로 벽에 벽돌 켜, 기단이 정문 옆면을 돌아 통로로 들어감).
#   (x0, x1, y0, y1, z0, z1): 정문 개구 · 통로 · 뒤 아치 개구. 통로 쪽 벽면(EXT_walls · INT_structure)은 회반죽이 아닌 벽돌(blend).
PASSAGE_Y1 = round(CR + H1 - T1 + 0.005, 4)               # 뒷벽 통로 쪽 면
PASSAGE_EXT_T = [(-GATE_W / 2, GATE_W / 2, -H1 - 0.2, GATE_BACK, -0.2, GATE_CROWN + 0.1),
                 (X(PASSAGE[0]), X(PASSAGE[1]), GATE_BACK, PASSAGE_Y1, -0.2, Z_1C),
                 (-GATE_W / 2, GATE_W / 2, PASSAGE_Y1 - 0.01, CR + H1 + 0.2, -0.2, GATE_CROWN + 0.1)]


def canopy_of(r):
    """차양문 문 기록 → EXT_DOORS 항목."""
    return EXT_DOORS[r[8]]


def is_double_door(r):
    ax, wc, u0, u1, zf, h, kind, fl, src = r
    if kind in ("gate", "ext", "passage"):
        return True
    if src and (fl, src[0], src[1], src[2]) in DOOR_SWINGS:
        return DOOR_SWINGS[(fl, src[0], src[1], src[2])][0] == "dbl"
    return (u1 - u0) >= 1.2


def door_hinge_end(r):
    ax, wc, u0, u1, zf, h, kind, fl, src = r
    if src and (fl, src[0], src[1], src[2]) in DOOR_SWINGS:
        return DOOR_SWINGS[(fl, src[0], src[1], src[2])][0]
    return "lo"


def room_side(r):
    """문짝이 열리는 쪽(건물 로컬 단위 벡터). 47421 평면도 여는 호 기준, 미지정 시 방 쪽."""
    ax, wc, u0, u1, zf, h, kind, fl, src = r
    if kind == "gate":
        return (0, 1)
    if kind == "ext":
        return (1, 0) if wc < 0 else (-1, 0)
    if kind == "passage":
        return (-1, 0) if wc < 0 else (1, 0)
    o, c, a, b = src
    if (fl, o, c, a) in DOOR_SWINGS:
        return _SWING_VEC[DOOR_SWINGS[(fl, o, c, a)][1]]
    rooms = ROOMS_1F if fl == "1F" else ROOMS_2F
    stairs = STAIR_1F if fl == "1F" else STAIR_2F
    best = None
    for sgn in (-1, 1):
        px, py = ((a + b) / 2, c + 10 * sgn) if o == "h" else (c + 10 * sgn, (a + b) / 2)
        hit = [0 if r_ in stairs else min(r_[1] - r_[0], r_[3] - r_[2])
               for r_ in rooms if r_[0] <= px <= r_[1] and r_[2] <= py <= r_[3]]
        m = max(hit) if hit else -1
        if best is None or m > best[0]:
            best = (m, sgn)
    sgn = best[1]
    return (0, -sgn) if o == "h" else (sgn, 0)


# ---------------- 계단 (ㄷ자 2단 꺾임; 계단상세 47428: 계단참이 외벽 쪽, 가운데 트인 우물, 목조 난간) ----------------
RISE = (Z_2F - Z_1F) / (RISER_LO + RISER_HI)      # 0.1887 (47428: 13.3 px / 70.3 px/m = 0.189)
Z_LAND = Z_1F + RISE * RISER_LO                    # 3.383 (47428 斷面 3.362–3.385)
LAND_T = 0.227                                     # 계단참 두께(47428 斷面: 밑면 3.156)


SOFFIT_T = 0.15                    # 위 계단 디딤판 코 아래 판 두께(47428 단면: 경사 밑면)
SOFFIT_BOARD = 0.20                # 밑면 널판 띠 두께(디딤판 덩어리 밑 계단 모양을 덮음, ≥ RISE)


def flight(u0, u1, v0, v1, z0, along, n, soffit=False, zmin=None, zclip=None):
    """디딤판 덩어리(단 n 개 = 디딤 n-1 개 + 마지막 단은 참·마루). 두 계단이 같은 길이 [u0, u1] 에 놓이므로
    디딤 깊이는 아래 계단(12단) 0.29, 위 계단(11단) 0.32 로 다르다(47428 平面 19.9 / 21.8 px).
    soffit=True 면 밑이 바닥까지 막히지 않고 경사 밑면(47428 위 계단 斷面·正面의 널판 밑면).
    zmin = 디딤판 덩어리 밑 하한(바닥에서 시작하는 계단: 첫 단이 바닥 밑으로 내려가지 않게), zclip = 밑면 널판 하한(v3.13)."""
    run = (u1 - u0) / (n - 1)
    out = []
    for i in range(n - 1):
        a, b = u0 + run * i, u0 + run * (i + 1)
        zt = z0 + RISE * (i + 1)
        zb = z0 + RISE * i - SOFFIT_T if soffit else z0 - 0.02
        if zmin is not None:
            zb = max(zb, zmin)
        out.append((*sorted((a, b)), v0, v1, zb, zt) if along == "x" else (v0, v1, *sorted((a, b)), zb, zt))
    if soffit:
        SOFFITS.append((along, u0, u1, v0, v1, z0, n, zclip))
    return out, (along, u0 - run, u1, v0, v1, z0, z0 + RISE * n, soffit)


STAIRS, SOLIDS, VOIDS, RAILS, RAMPS, BALUS, CLOSET_WALLS, SOFFITS, GOOSE = [], [], [], [], [], [], [], [], []
# BALUS: 난간 손스침 선 (시작점, 끝점). 동자(돌린 기둥)는 이 선을 따라 세운다(gyeonggi_details.stair_details)
# GOOSE: 계단참 U자 손스침(47428 平面: 우물 끝에서 반원으로 돌아 위 계단으로 이어짐, 계단참에 엄지기둥 없음)
#        (아래 계단 끝 (x, y), 위 계단 시작 (x, y), 볼록한 쪽 단위벡터)
WELL = 0.12                        # 두 계단참 사이 트인 우물 폭
# v3.9 날개 계단(47421 1·2층 평면): 아래 13단 첫 단 357.4 → 참 끝 312.1, 위 10단 첫 단 311.4 → 2층 끝 346.1, 2층 난간 347.8 (오른쪽 1136.0 · 1181.2 · 1182.7 · 1148.7 · 1146.1).
#   아래·위 계단의 시작과 끝이 서로 달라 두 층을 꿰는 엄지기둥은 없다(47428 斷面: 1층 첫 단과 2층 난간 끝에 따로).
WST = {-1: (357.4, 312.1, 311.4, 346.1, 347.8, 311.25), 1: (1136.0, 1181.2, 1182.7, 1148.7, 1146.1, 1182.0)}
for s in (-1, 1):
    xa1, xl1, xl2, xb2, x_r, x_c = (X(v) for v in WST[s])
    x_w = s * (WO + H1 - T1 + 0.005)        # 외벽 안쪽 면에서 5 mm 벽 속으로(같은 평면 방지)
    ym = Y(781)
    ya0, ya1, yb0, yb1 = Y(757), ym + WELL / 2, ym - WELL / 2, Y(805)
    st, rp = flight(xa1, xl1, ya1, ya0, Z_1F, "x", RISER_LO); STAIRS += st; RAMPS.append(rp)
    SOLIDS += [T(x_w, xl1, ya0, yb1, Z_LAND - LAND_T, Z_LAND)]                         # 계단참 슬래브(밑 給仕控所)
    d0, d1 = sorted((Y(786), Y(799)))                                                  # 1F 날개 계단참 아래 給仕控所 간막이(47421)
    zt_c = Z_LAND - LAND_T + 0.02
    CLOSET_WALLS += [T(x_c - 0.07, x_c + 0.07, ya0 + 0.05, d1, Z_1F - 0.02, zt_c),
                     T(x_c - 0.07, x_c + 0.07, d0, yb1 - 0.05, Z_1F - 0.02, zt_c),
                     T(x_c - 0.07, x_c + 0.07, d0 - 0.01, d1 + 0.01, Z_1F + 1.82, zt_c)]
    st, rp = flight(xl2, xb2, yb1, yb0, Z_LAND, "x", RISER_HI, soffit=True); STAIRS += st; RAMPS.append(rp)
    VOIDS += [box(x_w, xb2, Y(757), Y(805), Z_1C - 0.05, Z_2F + 0.05)]
    RAILS += [T(x_r - 0.05, x_r + 0.05, Y(757), ym, Z_2F, Z_2F + 0.9)]                  # 2층 우물 가장자리
    # 난간 선은 디딤판 안쪽 5 cm(우물 쪽 가장자리): 첫 계단 = [ya1, ya0], 둘째 = [yb1, yb0], 계단참 = xl2 바깥
    # 끝점은 바닥·계단참 쪽으로 5–6 cm 내어 엄지기둥이 그 면 위에 서고, 이웃 구간과 한 점에서 만난다
    xa, xl = xa1 - 0.06 * s, xl2 + 0.05 * s
    BALUS += [((xa, ya1 + 0.05, Z_1F), (xl, ya1 + 0.05, Z_LAND)),
              ((xl, yb0 - 0.05, Z_LAND), (x_r, yb0 - 0.05, Z_2F)),
              ((x_r, Y(757), Z_2F), (x_r, yb0 - 0.05, Z_2F))]                        # 2층 우물 난간
    GOOSE += [((xl, ya1 + 0.05), (xl, yb0 - 0.05), (float(s), 0.0))]
# 중앙 계단(47421 1·2층 평면): 아래 13단 788.4 → 832.9, 위 10단 831.9 → 799, 2층 난간 797.6. 47428(1:20)은 전체가 ≈ 0.3 m 길다 → 실내 단계에서 확정.
for xa0, xa1, xb0, xb1 in ((602, 629.5, 629.5, 657), (865, 892, 840, 865)):
    ya_, yl1, yl2, yb_, y_r, y_w = Y(788.4), Y(832.9), Y(831.9), Y(799), Y(797.6), Y(857) - 0.005
    xm = X(629.5) if xa0 < 700 else X(865)
    lo, hi = X(min(xa0, xb0)), X(max(xa1, xb1))
    if xa0 < 700:      # 첫 참 = 우물 왼쪽
        fa, fb = (lo, xm - WELL / 2), (xm + WELL / 2, hi)
    else:
        fa, fb = (xm + WELL / 2, hi), (lo, xm - WELL / 2)
    # v3.13(사용자 지시 2026-12-20 「도면에 없으면 밑을 막아두지 말고 방은 만들지 말되 계단 밑으로 갈 수 있게」): 47421 1층 평면에
    #   중앙 계단 밑 방이 없다(날개 계단 밑 給仕控所와 다름). 아래 계단도 위 계단처럼 경사 밑면(널판)으로 하고, 위 계단 첫머리 밑
    #   바닥~참 덩이는 참 두께 보로 바꿔 계단 밑과 참 밑(계단실 창 BS1 앞)을 걸어서 지나갈 수 있게 한다.
    # 널판 밑 = 디딤 덩이 밑 1 cm 아래(같은 평면 방지, q30 QA).
    # v3.17 (사용자 지적 2026-12-20 「중앙현관 양 옆 계단이 없어졌어」): v3.13 에서 이 주석이 같은 줄의 `STAIRS += st; RAMPS.append(rp)` 를
    #   삼켜 아래 계단(1층 → 참 13단)이 모형에서 빠졌다 → 문장을 주석 밖으로.
    st, rp = flight(ya_, yl1, *fa, Z_1F, "y", RISER_LO, soffit=True, zmin=Z_1F - 0.02, zclip=Z_1F - 0.03)
    STAIRS += st; RAMPS.append(rp)
    # v3.10: 계단참은 슬래브(47428 斷面 · 窓内面: 참 밑으로 계단실 창 BS1 의 여닫이가 보인다). 옛 바닥부터 꽉 찬 덩이는 창 안을 막았다.
    SOLIDS += [T(lo, hi, yl1, y_w, Z_LAND - LAND_T, Z_LAND), T(*fb, yl2, yl1 - 0.02, Z_LAND - LAND_T, Z_LAND)]
    st, rp = flight(yl2, yb_, *fb, Z_LAND, "y", RISER_HI, soffit=True, zclip=Z_LAND - LAND_T + 0.003); STAIRS += st; RAMPS.append(rp)
    VOIDS += [box(lo, hi, yb_, y_w, Z_1C - 0.05, Z_2F + 0.05)]
    ea = fa[1] - 0.05 if xa0 < 700 else fa[0] + 0.05
    eb = fb[0] + 0.05 if xa0 < 700 else fb[1] - 0.05
    ya, yl = ya_ + 0.06, min(yl1, yl2) - 0.05
    # v3.10: 2층 우물 난간을 우물(0.12) 건너 위 계단 손스침 선(eb)까지 늘려 한 엄지기둥에서 만나게 했다.
    #   옛 끝(우물 가장자리 xm ∓ 0.06)은 위 계단 끝 기둥과 0.17 떨어져 기둥이 둘 섰고 갓(0.18)끼리 1 cm 겹쳤다(같은 면 겹침 16).
    #   2층 바닥 끝(Y(799))은 우물까지 이어져 늘린 칸도 바닥 위에 선다. 47428 확정은 실내 단계.
    wr = (fa[0], eb) if xa0 < 700 else (eb, fa[1])
    RAILS += [T(wr[0], wr[1], y_r - 0.05, y_r + 0.05, Z_2F, Z_2F + 0.9)]
    BALUS += [((ea, ya, Z_1F), (ea, yl, Z_LAND)), ((eb, yl, Z_LAND), (eb, y_r, Z_2F)),
              ((wr[0], y_r, Z_2F), (wr[1], y_r, Z_2F))]
    GOOSE += [((ea, yl), (eb, yl), (0.0, 1.0 if yl1 > ya_ else -1.0))]


# v3.9 중앙 통로 → 1층 복도 문 앞 돌단(47438 1:20 · 47421): (벽면에서 앞 끝, 폭, 윗면). 통로 벽에서 곧게 내려온다(옛 '벽을 따라 7단'은 오류).
PSTEPS = ((0.607, 2.476, 0.330), (0.310, 1.874, 0.532), (0.0, 1.245, 0.744))


def passage_steps(s):
    """충돌용 상자(모양은 gyeonggi_details.passage_door_parts)."""
    xf, yc = s * abs(X(PASSAGE[1])), Y(PASSAGE_DOORS[0][2])
    return [T(xf + s * PD["dep"], xf - s * max(p, 0.001), yc - w / 2, yc + w / 2, Z_PAVE - 0.07, zt) for p, w, zt in PSTEPS]


PASSAGE_STEPS = passage_steps(-1) + passage_steps(1)


def ext_steps(s, yc, zs, n):
    """안뜰 차양문 바깥 단(충돌용 상자; 모양은 gyeonggi_wing.canopy_door): 단 n 개, 디딤 .305, 폭 1.644 + 소매벽."""
    xf, d, r = s * (WI - H1), -s, zs / n
    out = [T(xf + d * CD_TREAD * (i - 1) - d * 0.05, xf + d * CD_TREAD * i, yc - 0.822, yc + 0.822, -0.05, zs - r * i) for i in range(1, n)]
    run = CD_TREAD * (n - 1)
    for e in (-1, 1):                                                           # 소매벽: 문 옆 덩이 + 앞 낮은 덩이(빗면은 세 칸으로 근사)
        y0, y1 = sorted((yc + e * 0.8225, yc + e * 1.01))
        out += [T(xf - d * 0.03, xf + d * 0.235, y0, y1, -0.05, zs + 0.075), T(xf, xf + d * (run + 0.195), y0, y1, -0.05, 0.25)]
        for j in range(3):
            a_, b_ = 0.235 + (run - 0.17) * j / 3, 0.235 + (run - 0.17) * (j + 1) / 3
            out.append(T(xf + d * a_, xf + d * b_, y0, y1, -0.05, zs - 0.025 - (zs - 0.275) * (j + 1) / 3))
    return out


EXT_STEPS = sum((ext_steps(s, yc, zs, n) for s, yc, zs, n, *_r in EXT_DOORS), [])

# ---------------- 지붕 (모임지붕 = 직교 박공 두 개의 교집합; 지붕틀 47432: 날개 앞뒤 끝 모두 모임) ----------------
SLATE_DZ, SLATE_UP = 0.18, 0.010     # v3.9 슬레이트 켜: 처마 → 마루 15켜(물매 따라 ≈ .33 m, 사진 서2290, __PHO). 켜마다 아래 끝이 1 cm 들림


def courses(u0, u1, ze, t, zmax=12.95):
    """물매 선(처마 u0 → 마루 u1)의 점들: 켜마다 들린 끝 → 다음 켜 시작. u 증가 방향은 u1 쪽."""
    d = 1 if u1 > u0 else -1
    zr = ze + t * abs(u1 - u0)
    out, i = [(u0, ze)], 0
    while True:
        za, zb = ze + SLATE_DZ * i, ze + SLATE_DZ * (i + 1)
        out.append((u0 + d * (za - ze) / t, za + SLATE_UP))
        if zb >= min(zr, zmax) - 0.02:
            break
        out.append((u0 + d * (zb - ze) / t, zb))
        i += 1
    out.append((u1, zr))
    return out


def roof_prof(a0, a1, ze, t):
    """박공 단면(가로, 높이) 다각형(반시계): 양쪽 물매에 슬레이트 켜."""
    am = (a0 + a1) / 2
    return courses(a1, am, ze, t) + courses(a0, am, ze, t)[-2::-1]


def gable_x(x0, x1, y0, y1, ze=Z_CORN, t=PITCH):
    """X 방향 박공 프리즘(몸체: 양 끝이 날개 지붕 용마루 속에 묻힘 → 날개와 골(谷)로 만남)."""
    pts = ", ".join(f"({-z:.4f}, {y:.4f})" for y, z in roof_prof(y0, y1, ze, t))
    return f"(extrude2d([{pts}], {x0:.3f}, {x1:.3f}) | rot(0, 90, 0))"


def gable_y(x0, x1, y0, y1, ze=Z_CORN, t=PITCH):
    """Y 방향 박공 프리즘(날개 앞 큰 눈썹지붕: 용마루가 앞뒤로 달리고 뒤끝은 모임지붕 앞면 속에 묻힘 → 골 2줄)."""
    pts = ", ".join(f"({x:.4f}, {z:.4f})" for x, z in roof_prof(x0, x1, ze, t))
    return f"(extrude2d([{pts}], {-y1:.3f}, {-y0:.3f}) | rot(90, 0, 0))"


def hip(x0, x1, y0, y1, ze=Z_CORN, t=PITCH):
    """모임지붕 = 직교 박공 두 개의 교집합."""
    return f"({gable_x(x0, x1, y0, y1, ze, t)} | intersect({gable_y(x0, x1, y0, y1, ze, t)}))"


E = H1 + OVH                       # 벽 중심선 → 처마 끝


# v3.8 날개 앞 큰 눈썹지붕(반원 박공 뒤): 각가상세 47431 正面 숨은선(점선) 세모 꼭짓점 z 12.10, 물매 0.62(좌 0.66·우 0.59 평균),
#   가운데 = 날개 중심(−28.207 판독 ≈ −28.182) / 左側面 47427 용마루 z 12.11(수평, 모임지붕 앞면에 묻힘) / 斷面 47431 박공 뒤 지붕마루 ≈ 12.2
#   / 지붕틀 47432 골 2줄: 처마에서 반폭 = 모임 반폭의 0.78(≈ 3.23 m). → 처마(10.05) 반폭 (12.10 − 10.05)/0.62 = 3.306.
#   정면에서는 반원 박공(꼭대기 12.65)과 난간벽 뒤에 완전히 숨는다(47431 점선) — 옆·위에서만 보임.
# v3.9 재판독(47431 正面 숨은선·받침기둥 단면 10.99@1.845·屋根伏): 꼭대기 12.07, 물매 .595.
# v3.9 앞 모임지붕의 처마선은 다른 변과 같다(벽면 −.27; 47431 斷面 (.455, 10.53), 屋根伏 꼭짓점이 앞뒤 대칭) → 난간벽 자리만 잘라 낸다.
#   (v3.8 까지는 앞 물매가 난간벽 뒤에서 처마 높이로 시작해 0.65 m 뒤로 밀려 있었고, 그 차이를 '1:100 오차'라고 잘못 적었다.)
DORM_Z, DORM_T = 12.07, 0.595
DORM_HW = (DORM_Z - Z_CORN) / DORM_T
PAR_IN, PAR_RET = 0.325, 1.10                    # 난간벽 속까지 남기는 지붕 앞 끝(난간벽 두께 .34), 옆 되돌림 길이
DORM_Y0 = WF - H1 + PAR_IN - 0.03
CEN_HALF = FX0 + TP / 2 + OVH
REAR_HW = FX0 + TP / 2 + 0.12
ROOF_T = {"bar": ("gable", (-sh(93), sh(93), -E, BR + E)),                                     # 몸체
          "wingL": ("hip", (-(WO + E), -(WI - E), WF - E, WR + E)),                                 # 날개(앞뒤 대칭, 앞은 난간벽이 잘라 냄)
          "wingR": ("hip", (WI - E, WO + E, WF - E, WR + E)),
          # 중앙 뒤: 배면도 47427 의 세모가 벽 모서리(±3.04)에서 시작 → 내밀기 0.12
          # (지붕틀 47432: 뒤 모서리 내림마루가 약 3 m 안에서 만남). 앞 끝은 몸체 지붕 속.
          "dormL": ("gable_y", (-sh(93) - DORM_HW, -sh(93) + DORM_HW, DORM_Y0, DORM_Y0 + 3.6, Z_CORN, DORM_T)),
          "dormR": ("gable_y", (sh(93) - DORM_HW, sh(93) + DORM_HW, DORM_Y0, DORM_Y0 + 3.6, Z_CORN, DORM_T)),
          "rear": ("hip", (-REAR_HW, REAR_HW, (BR / 2) - REAR_HW, CR + H1 + 0.12))}       # 물매는 몸체와 같음(꼭대기 ≈ 12.1, 배면도 세모 꼭짓점)
# v3.16 (사용자 지적 2026-12-20 「중앙 현관 양옆 패디먼트 뒤 벽돌과 지붕이 이어지는 부분이 어색」): 옛 "flank" 모임지붕
#   (X ±6.56 · Y −0.84 ~ 3.64)을 없앰. 이 지붕이 몸체 지붕 앞에 따로 솟아 대각 골 + 수평 용마루를 만들고, 그 마루가 탑 옆 벽돌에 끝났다.
#   도면: 47434 正面 지붕창 뒤 px 600–700 슬레이트 가로 켜가 끊김 없음(한 평면) · 난간벽 양끝(640 · 700)에서 오르는 모임 선 없음,
#   47432 床伏及小屋伏 돌출부(px 645–710 × 426–447) 안 선 없음(둥근 지붕창 캡슐만), 47425 側面 지붕창 뒤 덩이 · 지붕 없음.
#   → 몸체 지붕이 처마(−0.5)까지 그대로 내려오고, 그 앞 돌출부(난간벽 뒤 −0.82 ~ −0.5)는 난간벽 뒤 홈통(gyeonggi_details DET_flank_gutter).
ROOF = [gable_x(*r) if k == "gable" else gable_y(*r) if k == "gable_y" else hip(*r) for k, r in ROOF_T.values()]


def wing_roof_cut(grow=0.0):
    """날개 앞 난간벽·박공 자리의 지붕을 비우는 상자들: 앞(난간벽 속 −.015 까지), 양옆 ㄱ자 되돌림, 둥근 창 구멍 뒤.
    grow: 마루(EXT_ridges)는 5 mm 더 비워 지붕 끝면과 같은 평면을 피한다(둘 다 난간벽 속, v3.9 QA)."""
    out, yw, hw, g = [], WF - H1, (WO - WI) / 2 + H1, grow
    for s in (-1, 1):
        xw = s * sh(93)
        out += [box(xw - hw - 1, xw + hw + 1, yw - 1.0, yw + PAR_IN + g, Z_CORN - 0.3, 14.0),
                box(xw - 0.55 - g, xw + 0.55 + g, yw - 1.0, yw + 0.44 + g, 10.40 - g, 11.70 + g)]
        out += [box(*sorted((xw + e * (hw - PAR_IN - g), xw + e * (hw + 1))), yw - 1.0, yw + PAR_RET + g, Z_CORN - 0.3, 14.0) for e in (-1, 1)]
    return out


# v3.7: 탑 상자(옆벽 ±3.015, 앞 기둥 면 −0.33 ~ 뒷벽 5.81, gyeonggi_details 탑 판독) + 가운데 칸 앞(±PR, 정문 위는 지붕 없음)
TOWER_ROOF_CUT = (f"({box(-3.015, 3.015, -0.33, 5.81, Z_CORN - 0.25, 20.0)} | add({box(-PR, PR, -3.0, 5.81, Z_CORN - 0.25, 20.0)}))")


def roof_z(x, y):
    """지붕 겉면 높이(굴뚝·환기창 받침 계산용). 지붕 밖이면 Z_CORN."""
    z = Z_CORN
    for k, r in ROOF_T.values():
        x0, x1, y0, y1 = r[:4]
        t = r[5] if len(r) > 5 else PITCH
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        h = t * min(y - y0, y1 - y)
        if k == "gable_y":
            h = t * min(x - x0, x1 - x)
        if k == "hip":
            h = min(h, t * min(x - x0, x1 - x))
        z = max(z, Z_CORN + h)
    return z


# 굴뚝: 평면 검은 사각형(방 안 굴뚝몸) + 날개 뒷벽 가운데(배면도)
# v3.9 날개 굴뚝 Y = 42尺 · 0尺(47432 바닥틀 치수선 30·18·12·12·18尺 의 칸막이 선; 屋根伏 12.72·.01), 몸 .92 네모(47421 검은 사각형 .91–.97, 47430 煙突頭部)
CHIMNEYS = tuple((s * 29.145, y) for s in (-1, 1) for y in (sh(42), 0.0)) + ((X(507), Y(823)), (X(960), Y(823)))
CH_HALF = 0.46
BREASTS = ([T(x - CH_HALF, x + CH_HALF, y - CH_HALF, y + CH_HALF, 0.0, Z_CORN) for x, y in CHIMNEYS]
           + [T(2.28, 2.96, 9.78, 10.50, Z_2F, Z_CORN)])                                  # 2F 중앙 뒤 文書課 동벽 굴뚝(47421)
# v3.17 47421 2층 평면(위 반쪽, Y = Y(py + 431)) 화소 직접 판독: 굴뚝몸 px 780.5–790.3 × 278.5–288.8 → X 2.28–2.95 · Y 9.78–10.50,
#   연도 구멍(흰 점) 785.0 × 283.5 → X 2.59 · Y 10.15. 옛 Y 10.15–10.85 는 0.35 m 뒤로 밀린 판독(47432 屋根伏 굴뚝 네모 중심 Y 10.26 도 새 값 쪽).
BREAST_EXPRS = [                                                                            # 1F 檢査係·2F 保安課 북동 모서리 45° 굴뚝(47421)
    f"extrude2d([({X(1100) + 0.02:.3f}, {Y(788) + 0.02:.3f}), ({X(1100) - 0.64:.3f}, {Y(788) + 0.02:.3f}), ({X(1100) + 0.02:.3f}, {Y(788) - 0.64:.3f})], 0.000, {Z_CORN:.3f})"
]
# 지붕 위 굴뚝: 평면 굴뚝 6 + 복도·날개 모서리 굴뚝 2(배면도 47427·지붕틀 47432 屋根伏 X ±80척, 2층 평면 모서리 세모 연도 Y 17척;
# 정면도에는 안 그려짐). + 2F 중앙 뒤 文書課 동쪽 모서리 소형 굴뚝 1(47421·47427 背面).
# v3.9 (x, y, 덮개 밑 높이): 날개·몸체 13.915(꼭대기 14.34), 모서리 굴뚝 13.475(꼭대기 13.90; X ±24.25 · Y 4.85)
STACKS = [(x, y, 13.915) for x, y in CHIMNEYS] + [(-24.25, 4.85, 13.475), (24.25, 4.85, 13.475)]
STACK_E = (2.61, 10.14, 11.52)   # v3.17 굴뚝몸 가운데(47421 2층 평면 X 2.28–2.95 · Y 9.78–10.50, 연도 2.59 · 10.15); 옛 (2.68, 10.50)                                                             # 47427 背面 중앙 뒤 박공(+X) 소형 굴뚝(v3.6 보정 +0.07)
# 정문 안 경사 바닥(v3.10, 47425 斷面): 포장이 앞 기단 면(y −0.30)에서 0.045 로 시작해 쇠살문 밑(y ≈ 0.30)까지 0.072 오르고 그 뒤 평평.
#   앞 끝 = 기단 면 3 mm 뒤(기단 속에 묻힘), 높이 = Z_PAVE − 0.075(47438 통로 .132 기준으로 오름만 옮김). 그 앞(마당)은 흙 — 옛 0.3 m 앞 포장 띠는 뺌.
GATE_RAMP = (-0.295, round(Z_PAVE - 0.075, 3), 0.30)                                  # (앞 y, 앞 윗면 z, Z_PAVE 에 닿는 y)
PAVING = T(X(PASSAGE[0]), X(PASSAGE[1]), GATE_RAMP[2], CR + H1 + 0.3, -0.05, Z_PAVE)  # 평평한 통로 판(충돌용 상자). 윗면 .132(47438 斷面, v3.9)
PAVING_YZ = [(GATE_RAMP[0], -0.05), (GATE_RAMP[0], GATE_RAMP[1]), (GATE_RAMP[2], Z_PAVE),
             (CR + H1 + 0.3, Z_PAVE), (CR + H1 + 0.3, -0.05)]                         # 경사 + 판 한 덩어리 (y, z) — x 로 밀어냄

_dr = room_rect(DOMA, "1F")
DOMA_FLOOR = T(_dr[0], _dr[1], _dr[2], _dr[3], Z_DOMA - 0.30, Z_DOMA + 0.004)                # 土間 콘크리트 바닥(윗면 .719: 벽 덩어리 바닥과 같은 평면 방지 4 mm)
DOMA_STEP_T = T(X(DOMA_STEP[0]), X(DOMA_STEP[1]), Y(DOMA_STEP[2]) + 0.01, Y(DOMA_STEP[3]), Z_DOMA - 0.05, DOMA_STEP[4])

# ---------------- 재질 (출처 접미사: __SRC 도면, __PHO 사진, __EST 추정) ----------------
MAT = {
    "brick": 'mat("M_Brick__SRC", color=(0.62, 0.36, 0.28), roughness=0.85)',
    # 모델링한 쐐기 벽돌(홍예·부채·굴뚝 덮개): 쌓기 무늬 없이 벽돌 색·표면 질감만(사용자 지시 2026-12-19) — 줄눈은 형상 홈
    "archbrick": 'mat("M_BrickArch__SRC", color=(0.62, 0.36, 0.28), roughness=0.85)',
    "mortar": 'mat("M_Mortar__EST", color=(0.72, 0.70, 0.64), roughness=0.92)',     # v3.12 아치 줄눈(벽 벽돌 질감의 줄눈과 같은 석회 모르타르 색)
    "plaster": 'mat("M_InteriorPlaster__SRC", color=(0.86, 0.84, 0.78), roughness=0.9)',
    "slate": 'mat("M_RoofSlate__SRC", color=(0.25, 0.27, 0.30), roughness=0.7)',
    "cornice": 'mat("M_CornicePaint__PHO", color=(0.20, 0.15, 0.12), roughness=0.6)',       # 나무 처마: 사진 서2290·서27650 에서 벽돌보다 어두움
    "concrete": 'mat("M_Concrete__SRC", color=(0.60, 0.59, 0.56), roughness=0.9)',           # 土間 바닥(47426 支拂口 斷面)
    "stone": 'mat("M_Stone__SRC", color=(0.80, 0.77, 0.70), roughness=0.8)',
    "stairwood": 'mat("M_StairWood__SRC", color=(0.45, 0.30, 0.18), roughness=0.6)',
    "steps_est": 'mat("M_Granite__EST", color=(0.70, 0.69, 0.66), roughness=0.8)',
    "frame": 'mat("M_WindowFrame__EST", color=(0.93, 0.92, 0.88), roughness=0.5)',
    # 창유리: 안에서 바깥이 보이게 반투명(glTF alphaMode BLEND → UE 가져오기에서 Translucent 재질).
    # transmission 은 쓰지 않는다(glTF 규약상 BLEND 와 같이 쓰면 안 되고, UE 가져오기가 버전마다 다르게 읽음).
    "glass": 'mat("M_Glass__EST", color=(0.80, 0.90, 0.95), roughness=0.05, alpha=0.18, double_sided=true)',
    "doorframe": 'mat("M_DoorFrame__EST", color=(0.40, 0.27, 0.16), roughness=0.55)',
    "door": 'mat("M_DoorLeaf__EST", color=(0.36, 0.24, 0.14), roughness=0.55)',
    "paving": 'mat("M_Paving__SRC", color=(0.55, 0.54, 0.50), roughness=0.85)',
    "iron": 'mat("M_WroughtIron__EST", color=(0.10, 0.10, 0.11), metallic=0.8, roughness=0.45)',
    "zinc": 'mat("M_RidgeMetal__EST", color=(0.42, 0.44, 0.46), metallic=0.6, roughness=0.5)',
    "vent": 'mat("M_VentDark__EST", color=(0.08, 0.08, 0.08), roughness=0.9)',
}


def fmt(v):
    return f"{v:.3f}"


def script():
    """Sculta 스크립트와 문 목록(UE 상호작용용)을 만든다."""
    import gyeonggi_details as GD
    L = ["# generated by build_gyeonggi.py — 수정은 빌더에서"]

    def u(name, items, tail=""):
        # sculta 0.4.6: 리스트 대신 add() 를 이어 붙인다
        if len(items) == 1:
            L.append(f"{name} = {items[0]}{tail}")
        else:
            L.append(f"{name} = {items[0]}\n  | " + "\n  | ".join(f"add({m})" for m in items[1:]) + tail)

    def tb(t):
        return box(*t)

    wins, doors = window_records(), door_records()
    u("_mass", mass)
    cuts = ([room_box(r, "1F", Z_DOMA if r == DOMA else Z_1F, Z_1C) for r in ROOMS_1F] + [room_box(r, "2F", Z_2F, Z_2C) for r in ROOMS_2F])
    px0, px1 = X(PASSAGE[0]), X(PASSAGE[1])
    cuts += [box(px0, px1, GATE_BACK, PASSAGE_Y1, -0.05, Z_1C)]                            # v3.10: 정문 벽 두께 0.603(47425 斷面)
    cuts += [opening_cut("x", 0.0, CR, REAR_ARCH, depth=1.2)]
    cuts += [door_cut(d) for d in doors] + VOIDS + [win_cut(w) for w in wins]
    cuts += GD.counter_cuts()                                                               # 47426 受付口·宿直室 창·支拂口
    cuts += GD.wall_cuts(wins)
    u("_cuts", cuts)
    u("_inner", INNER)        # 통로벽은 INT_structure 에 둔 채 통로 쪽 면만 벽돌(blend). _inner 에서 통로 자리를 빼면 2층 뒤 돌출부 벽에서 비다양체(v3.10)
    L.append("_shell = _mass | cut(_cuts)")
    # 1) 외피: 외벽·지붕·외부 계단
    L.append("_walls_geo = _shell | cut(_inner)")          # EXT_walls 는 외부 장식 뒤에(장식 부피를 파냄, v3.6g)
    u("_gchamf", GD.gate_jamb_chamfers())                  # 정문 문 모서리 깎기(47425 정면·斷面) — 바깥벽에만(_cuts 에 넣으면 INT 불리언이 2층에서 깨짐)
    L.append("_walls_geo = _walls_geo | cut(_gchamf)")
    # 탑 앞면은 정면 벽면과 한 면으로 처마 돌림띠 위에서 곧장 올라간다(현관정면상세 47425) → 탑 자리의 몸체 지붕을 잘라낸다.
    # 날개 앞은 난간벽·박공 자리를 비운다(wing_roof_cut). 날개 뒤 연도는 지붕을 뚫고 올라간다(몸이 지붕과 겹침, 잘라 낼 것 없음).
    u("_wret_cut", wing_roof_cut())
    u("EXT_roof", ROOF, f' | cut(_wret_cut) | cut({TOWER_ROOF_CUT}) | flat() | {MAT["slate"]} | group("Exterior_Shell")')
    # 2) 내부
    u("_breasts", [tb(t) for t in BREASTS] + BREAST_EXPRS)
    L.append(f'INT_structure = _shell | intersect(_inner) | add(_breasts) | flat() | {MAT["plaster"]} | group("Interior_Shell")')
    if CLOSET_WALLS:
        u("INT_structure_closets", [tb(t) for t in CLOSET_WALLS], f' | flat() | {MAT["plaster"]} | group("Interior_Shell")')
    L.append(f'INT_passage_paving = {GD.passage_paving()} | flat() | {MAT["paving"]} | group("Interior_Shell")')
    u("INT_stairs", [tb(t) for t in STAIRS + SOLIDS], f' | flat() | {MAT["stairwood"]} | group("Interior_Shell")')
    L.append(f'INT_doma_floor = {tb(DOMA_FLOOR)} | flat() | {MAT["concrete"]} | group("Interior_Shell")')
    L.append(f'INT_doma_step = {tb(DOMA_STEP_T)} | flat() | {MAT["steps_est"]} | group("Interior_Shell")')
    # 3) 외부 장식 · 계단 난간 · 실내 상세 · 창 · 문
    L += GD.exterior_details(wins, doors)
    # v3.6g(asset-qa): 실내 굴뚝몸(_breasts) 부피는 벽에서 파낸다 → 굴뚝몸과 벽이 같은 평면을 나누지 않음
    # 장식을 벽에서 다 파내는 방식(GD.XCUTS)은 빌드 44분·벽 250,827면(상한 200k 초과)이라 쓰지 않는다(v3.6g).
    # 벽과 장식이 겹쳐 생기는 같은 면은 장식 쪽 치수(묻힘 깊이·개구부 폭)로 피한다.
    # v3.9 환기구 굴(47430·47431 斷面: 벽돌 홍예 속 .24 에 쇠살)은 벽에서 실제로 파낸다(GD.WALL_OPS = 일괄 cut 목록).
    L.append("EXT_walls = _walls_geo | cut(_breasts)" + "".join(f" | {o}" for o in GD.WALL_OPS) + f' | flat() | {MAT["brick"]} | group("Exterior_Shell")')
    L += GD.stair_details()
    L += GD.interior_details()
    L += GD.window_sashes(wins)
    dl, manifest = GD.doors_and_leaves(doors)
    L += dl
    return "\n".join(L) + "\n", manifest


# ---------------- 충돌 메시 (UCX_) ----------------
def rects_from_section(mesh, z):
    """수평 단면(z)을 축정렬 직사각형들로 나눈다(곡선 개구는 계단 근사)."""
    import numpy as np, trimesh
    segs = trimesh.intersections.mesh_plane(mesh, [0, 0, 1], [0, 0, z])
    if len(segs) == 0:
        return []
    seg = np.round(segs[:, :, :2], 3)
    ys = np.unique(seg[:, :, 1])
    rows = []
    for j in range(len(ys) - 1):
        yc = (ys[j] + ys[j + 1]) / 2
        a, b = seg[:, 0], seg[:, 1]
        m = (a[:, 1] - yc) * (b[:, 1] - yc) < 0
        xc = a[m, 0] + (yc - a[m, 1]) * (b[m, 0] - a[m, 0]) / (b[m, 1] - a[m, 1])
        xc = np.sort(xc)
        runs = [(round(xc[i], 3), round(xc[i + 1], 3)) for i in range(0, len(xc) - 1, 2)]
        rows.append((ys[j], ys[j + 1], runs))
    out, open_ = [], {}
    for y0, y1, runs in rows:
        nxt = {}
        for rr in runs:
            nxt[rr] = (open_.pop(rr)[0], y1) if rr in open_ else (y0, y1)
        out += [(r[0], r[1], v[0], v[1]) for r, v in open_.items()]
        open_ = nxt
    out += [(r[0], r[1], v[0], v[1]) for r, v in open_.items()]
    return [o for o in out if o[1] - o[0] > 0.01 and o[3] - o[2] > 0.01]


def ramp_hull(rp):
    import numpy as np, trimesh
    along, ua, ub, v0, v1, z0, z1, soffit = rp
    pts = []
    th = RISE + SOFFIT_T + SOFFIT_BOARD          # 경사 밑면 계단: 디딤 윗선 아래 이만큼(밑면 널판 아랫면까지)
    for uu, zt in ((ua, z0), (ub, z1)):
        for vv in (v0, v1):
            for zz in (zt, (zt - th) if soffit else (z0 - 0.05)):
                pts.append((uu, vv, zz) if along == "x" else (vv, uu, zz))
    return trimesh.convex.convex_hull(np.array(pts))


# 충돌 띠: (단면 높이, 띠 아래, 띠 위)
# v3.9 바깥벽 맨 아래는 환기구 굴(z .35–.66)보다 낮은 .2 에서 자른다. .745 = 表入口 문지방, .715 = 土間 바닥
EXT_BANDS = [(0.2, 0.0, 0.745), (0.84, 0.745, Z_1F), (Z_1F + 0.3, Z_1F, (Z_1C + Z_2F) / 2), (Z_2F + 0.3, (Z_1C + Z_2F) / 2, Z_CORN)]
INT_BANDS = [(0.5, -0.02, Z_DOMA), (0.8, Z_DOMA, Z_1F), (Z_1F + 0.3, Z_1F, Z_1C), ((Z_1C + Z_2F) / 2, Z_1C, Z_2F),
             (Z_2F + 0.3, Z_2F, Z_2C), ((Z_2C + Z_CORN) / 2, Z_2C, Z_CORN)]


def build_collision(glb):
    """외피·내부 각각의 UCX_ 볼록 조각(바닥·벽·계단 경사로). 반환: {이름: trimesh}."""
    import numpy as np, trimesh
    sc = trimesh.load(glb)
    parts = {}
    for node in sc.graph.nodes_geometry:
        if node not in ("EXT_walls", "INT_structure"):
            continue
        tf, g = sc.graph[node]
        m = sc.geometry[g].copy(); m.apply_transform(tf)
        v = m.vertices.copy(); m.vertices = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
        parts[node] = m
    col = {}

    def add(owner, b):
        x0, x1, y0, y1, z0, z1 = b
        n = sum(1 for k in col if k.startswith(f"UCX_{owner}_"))
        col[f"UCX_{owner}_{n:03d}"] = trimesh.creation.box(bounds=[[x0, y0, z0], [x1, y1, z1]])

    for z, z0, z1 in EXT_BANDS:
        for r in rects_from_section(parts["EXT_walls"], z):
            add("Exterior_Shell", (*r, z0, z1))
    for b in EXT_STEPS:
        add("Exterior_Shell", b)
    for z, z0, z1 in INT_BANDS:
        for r in rects_from_section(parts["INT_structure"], z):
            add("Interior_Shell", (*r, z0, z1))
    for b in SOLIDS + CLOSET_WALLS + RAILS + PASSAGE_STEPS + [PAVING, DOMA_STEP_T]:
        add("Interior_Shell", b)
    for rp in RAMPS:
        n = sum(1 for k in col if k.startswith("UCX_Interior_Shell_"))
        col[f"UCX_Interior_Shell_{n:03d}"] = ramp_hull(rp)
    gx, (ry0, rz0, ry1) = GATE_W / 2 + 0.05, GATE_RAMP                     # 정문 안 경사 바닥 쐐기
    n = sum(1 for k in col if k.startswith("UCX_Interior_Shell_"))
    col[f"UCX_Interior_Shell_{n:03d}"] = trimesh.convex.convex_hull(np.array(
        [(x, y, z) for x in (-gx, gx) for y, z in ((ry0, -0.05), (ry0, rz0), (ry1, Z_PAVE), (ry1, -0.05))]))
    return col


def save_collision(col, path):
    import numpy as np, trimesh
    sc = trimesh.Scene()
    for name, m in col.items():
        m = m.copy(); v = m.vertices.copy()
        m.vertices = np.c_[v[:, 0], v[:, 2], -v[:, 1]]
        sc.add_geometry(m, node_name=name, geom_name=name)
    sc.export(path)


def wsl(p):
    p = os.path.abspath(p).replace("\\", "/")
    return p if os.name != "nt" else "/mnt/" + p[0].lower() + p[2:]


def run_sculta(src, glb, extra=()):
    sculta_cmd = [f"{NODE}/bin/node", f"{NODE}/lib/node_modules/sculta-3d/bin/sculta.mjs",
                  "eval", "--strict", "--scene", "--out", wsl(glb), *extra, wsl(src)]
    cmd = ["wsl.exe", "-e", *sculta_cmd] if os.name == "nt" else sculta_cmd
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def main():
    os.makedirs(OUT, exist_ok=True)
    src = os.path.join(OUT, "gyeonggi.sculta")
    text, manifest = script()
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    glb = os.path.join(OUT, "gyeonggi.glb")
    extra = ["--render", wsl(os.path.join(OUT, "preview_quad.png")), "--view", "quad"] if "--render" in sys.argv else []
    r = run_sculta(src, glb, extra)
    sys.stdout.write(r.stdout[-4000:]); sys.stderr.write(r.stderr[-3000:])
    if r.returncode:
        sys.exit(r.returncode)
    with open(os.path.join(OUT, "gyeonggi_doors.json"), "w", encoding="utf-8") as f:
        json.dump({"note": "문짝 노드 = 경첩 피벗. open_deg 만큼 로컬 Z 축으로 돌리면 방 쪽으로 열림. 좌표 = 건물 로컬 m (X 오른쪽, Y 뒤, Z 위)",
                   "doors": manifest}, f, ensure_ascii=False, indent=1)
    col = build_collision(glb)
    save_collision(col, os.path.join(OUT, "gyeonggi_collision.glb"))
    print(f"doors={len(manifest)} windows={len(window_records())} ucx={len(col)}")


if __name__ == "__main__":
    main()
