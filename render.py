"""클론하고 바로 렌더: Blender 5.2 하나만 있으면 된다(Python · Sculta · 사료 불필요).

  blender -b -P render.py                          # 최종 렌더 6장(1920×1080) → out/render/final_<보기>.png
  blender -b -P render.py -- --preview             # 절반 해상도 · 적은 표본(빠른 확인)
  blender -b -P render.py -- --only front tower    # 보기 고르기: front front_flat aerial tower rear passage stair_bs1 …
  blender -b -P render.py -- --rebuild             # out/ 의 중간 결과를 지우고 처음부터

하는 일(각 단계는 따로 띄운 Blender 에서):
  1. 모델: out/gyeonggi.glb 가 없으면 assets/model/ 의 완성본(v3.17, Sculta 빌드 결과)을 쓴다.
     형상을 고쳐 다시 빌드하려면 scripts/build_gyeonggi.py(Sculta 필요) — README '형상 고치기'.
  2. scripts/blend_gyeonggi.py: GLB → out/gyeonggi.blend(컬렉션 · UV · 단색 재질)
  3. scripts/ornament_festoon/: 정문 꽃줄 장식을 코드로 만들어(처음 한 번) gyeonggi.blend 에 놓는다.
  4. scripts/render_gyeonggi.py: Blender Essentials 재질(assets/blender_essentials, CC0) · 물리 하늘 · Cycles.
"""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
ASSETS = os.path.join(HERE, "assets", "model")
S = os.path.join(HERE, "scripts")
try:
    import bpy
    BL = bpy.app.binary_path
except ImportError:                       # 보통 Python 으로 부른 경우: BLENDER 환경 변수 또는 PATH 의 blender
    BL = os.environ.get("BLENDER") or shutil.which("blender") or r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
REBUILD = "--rebuild" in argv
PASS = [a for a in argv if a != "--rebuild"]


def step(name, args):
    t0 = time.time()
    print(f"== {name}", flush=True)
    r = subprocess.run([BL, "-b", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    log = os.path.join(OUT, f"render_{name}.log")
    open(log, "w", encoding="utf-8").write(r.stdout + "\n" + r.stderr)
    if r.returncode != 0 or "Traceback" in r.stdout + r.stderr:
        print((r.stdout + r.stderr)[-3000:])
        sys.exit(f"{name} 실패 (rc {r.returncode}) — {log}")
    print(f"   ok {time.time() - t0:.0f}s", flush=True)
    return r.stdout


def main():
    os.makedirs(OUT, exist_ok=True)
    blend = os.path.join(OUT, "gyeonggi.blend")
    festoon = os.path.join(OUT, "ornament_festoon", "gyeonggi_entrance_festoon.blend")
    if REBUILD:
        for p in (blend, festoon):
            if os.path.exists(p):
                os.remove(p)
    for n in ("gyeonggi.glb", "gyeonggi_collision.glb"):
        if not os.path.exists(os.path.join(OUT, n)):
            shutil.copy2(os.path.join(ASSETS, n), os.path.join(OUT, n))
            print("모델:", n, "← assets/model (완성본)")
    glb = os.path.join(OUT, "gyeonggi.glb")
    if not os.path.exists(blend) or os.path.getmtime(blend) < os.path.getmtime(glb):
        step("blend", ["--factory-startup", "-P", os.path.join(S, "blend_gyeonggi.py")])
    if not os.path.exists(festoon):
        step("festoon_build", ["--factory-startup", "-P", os.path.join(S, "ornament_festoon", "build_festoon_ornament.py")])
    step("festoon_place", ["--disable-autoexec", blend, "-P", os.path.join(S, "ornament_festoon", "place_festoon_ornament.py")])
    out = step("render", ["--disable-autoexec", blend, "-P", os.path.join(S, "render_gyeonggi.py"), "--", *PASS])
    done = [l.split()[-1] for l in out.splitlines() if l.startswith("RENDERED")]
    print("렌더한 보기:", " ".join(done) or "(없음 — out/render_render.log 확인)")
    print("결과 폴더:", os.path.join(OUT, "render"))


main()
