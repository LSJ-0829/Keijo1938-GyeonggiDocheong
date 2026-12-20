"""도면 판독 도구(하네스 1단계). Opus 5.5 max 세션이 쓰던 판독 순서를 명령 하나씩으로 굳힌 것.
.venv/Scripts/python -I harness/dwg.py <명령> ...

  ls                                  도면 번호 · 파일 · 크기
  views                               compare_gyeonggi.VIEWS 보정 목록(보기 이름 · 도면 · 방향 · px/m)
  over  <도면> [폭=1000]               전체 축소본(어디를 볼지 고르는 용)
  crop  <도면> x0 y0 x1 y1 [배율=4] [--grid N] [--name 이름]
                                      확대 + 원본 px 눈금(N px 마다 선 · 숫자). 숫자를 읽어 기록한다.
  lines <도면> x0 y0 x1 y1 h|v [minlen=8] [thr=18]
                                      선분 자동 추출(희미한 선 포함) → 선 위치를 소수 px 로
  prof  <도면> h|v a0 a1 b0 b1 [prom=10]
                                      어둡기 단면 봉우리 = 선 위치(h: x a0–a1 띠의 가로선 y, v: y a0–a1 띠의 세로선 x)
  px2m  <보기> px py                   VIEWS 보정으로 도면 px → 모델 (가로, 높이) m
  m2px  <보기> u z                     모델 m → 도면 px(어디를 잘라 볼지)

출력 그림: out/harness/current/dwg/ (작업 폴더 — task.py 가 만든다)
"""
import glob
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageOps

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
DWG = os.path.join(ROOT, "data", "buildings", "30_경기도청", "drawings_nara")
HERE = os.path.dirname(os.path.abspath(__file__))
OUTD = os.path.join(BLD, "out", "harness", "current", "dwg")
PY = sys.executable


def dfile(did):
    fs = sorted(p for p in glob.glob(os.path.join(DWG, "*.jpg")) if did in os.path.basename(p))
    if not fs:
        sys.exit(f"도면 {did} 없음")
    return fs[int(os.environ.get("PAGE", 0))]


def views():
    sys.path.insert(0, os.path.join(BLD, "scripts"))
    import compare_gyeonggi as C          # bpy 없이도 import 된다(try/except)
    return C.VIEWS


def conv(name):
    v = views()[name]
    _, _, side, (cx, kx), (gy, kz) = v
    sgn = -1.0 if side == "rear" else 1.0
    return side, cx, kx, gy, kz, sgn


def save(im, name):
    os.makedirs(OUTD, exist_ok=True)
    p = os.path.join(OUTD, name + ".png")
    im.save(p)
    print(p, im.size)


def main(a):
    cmd = a[0] if a else "help"
    if cmd == "ls":
        for f in sorted(glob.glob(os.path.join(DWG, "*.jpg"))):
            print(Image.open(f).size, os.path.basename(f))
    elif cmd == "views":
        for k, v in views().items():
            print(f"{k:16s} {v[0]} box{v[1]} {v[2]:14s} x{v[3]} z{v[4]}")
    elif cmd == "over":
        im = Image.open(dfile(a[1])).convert("RGB")
        w = int(a[2]) if len(a) > 2 else 1000
        s = w / im.width
        im = im.resize((w, int(im.height * s)))
        d = ImageDraw.Draw(im)
        step = 100
        for gx in range(0, int(w / s), step):
            d.text((gx * s + 2, 2), str(gx), fill=(255, 0, 0))
        for gy in range(0, int(im.height / s), step):
            d.text((2, gy * s + 2), str(gy), fill=(0, 0, 255))
        save(im, f"over_{a[1]}")
    elif cmd == "crop":
        grid, name = None, None
        if "--grid" in a:
            i = a.index("--grid"); grid = int(a[i + 1]); a = a[:i] + a[i + 2:]
        if "--name" in a:
            i = a.index("--name"); name = a[i + 1]; a = a[:i] + a[i + 2:]
        did = a[1]; x0, y0, x1, y1 = map(int, a[2:6])
        S = float(a[6]) if len(a) > 6 else 4
        grid = grid or max(5, int(round(40 / S / 5)) * 5)
        im = ImageOps.autocontrast(Image.open(dfile(did)).convert("L"), cutoff=1).convert("RGB").crop((x0, y0, x1, y1))
        im = im.resize((int(im.width * S), int(im.height * S)), Image.LANCZOS if S < 6 else Image.NEAREST)
        d = ImageDraw.Draw(im, "RGBA")
        for gx in range((x0 // grid) * grid, x1 + 1, grid):
            X = (gx - x0) * S
            if 0 <= X < im.width:
                d.line([(X, 0), (X, im.height)], fill=(0, 150, 255, 70), width=1)
                d.text((X + 2, 2), str(gx), fill=(220, 0, 0, 255))
        for gy in range((y0 // grid) * grid, y1 + 1, grid):
            Y = (gy - y0) * S
            if 0 <= Y < im.height:
                d.line([(0, Y), (im.width, Y)], fill=(0, 150, 255, 70), width=1)
                d.text((2, Y + 2), str(gy), fill=(0, 0, 220, 255))
        save(im, name or f"{did}_{x0}_{y0}_{x1}_{y1}")
    elif cmd == "lines":
        did = a[1]; rest = a[2:]
        r = subprocess.run([PY, "-I", os.path.join(HERE, "lines.py"), dfile(did), *rest], capture_output=True, text=True)
        L = json.loads(r.stdout or "[]")
        for o in L:
            print(f"pos {o['pos']:8.2f}  {o['a']:5d}–{o['b']:5d}  w{o['w']} dark {o['dark']}")
        print(len(L), "lines")
    elif cmd == "prof":
        did = a[1]
        r = subprocess.run([PY, "-I", os.path.join(HERE, "prof.py"), dfile(did), *a[2:]], capture_output=True, text=True)
        print(r.stdout, r.stderr)
    elif cmd == "px2m":
        side, cx, kx, gy, kz, sgn = conv(a[1])
        px, py = float(a[2]), float(a[3])
        print(f"{a[1]} ({side}): 가로 {sgn * (px - cx) / kx:.4f} m  높이 {(gy - py) / kz:.4f} m   (1 px = {1 / kx:.4f} × {1 / kz:.4f} m)")
    elif cmd == "m2px":
        side, cx, kx, gy, kz, sgn = conv(a[1])
        u, z = float(a[2]), float(a[3])
        print(f"{a[1]} ({side}): px {cx + sgn * u * kx:.1f}  py {gy - z * kz:.1f}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
