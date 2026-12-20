"""하네스 4단계: 미리보기 렌더 + 도면 겹침 비교 + 한 장 모음(contact sheet).
.venv/Scripts/python -I tools/keijo_harness/shots.py [--tex]
  1) (--tex) 질감 · 꽃줄 다시 입힘(apply_textures → place_festoon) — 질감은 마지막 단계 원칙: 형태 확인 중에는 빼도 된다
  2) render_gyeonggi --preview --views current/views.json → current/qa_<이름>.png
  3) compare_gyeonggi <state.cmp 보기들> → out/keijo1938/gyeonggi/cmp/<보기>_ovl.png
  4) current/sheet_qa.jpg · current/sheet_cmp.jpg  ← 이 두 장을 Read 로 반드시 본다(gate 가 대화 기록에서 확인)
"""
import json
import os
import subprocess
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CUR = os.path.join(ROOT, "out", "keijo1938", "harness", "current")
OUT = os.path.join(ROOT, "out", "keijo1938", "gyeonggi")
BL = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
S = os.path.join(ROOT, "scripts", "keijo1938")


def run(args, log):
    with open(os.path.join(CUR, log), "w", encoding="utf-8", errors="replace") as f:
        r = subprocess.run(args, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    print(log, "rc", r.returncode)
    return r.returncode


def sheet(paths, out, w=800):
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        return
    ims = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        ims.append(im.resize((w, int(im.height * w / im.width))))
    hmax = max(i.height for i in ims)
    cols = min(2, len(ims))
    rows = -(-len(ims) // cols)
    s = Image.new("RGB", (w * cols, hmax * rows), "white")
    for i, im in enumerate(ims):
        s.paste(im, ((i % cols) * w, (i // cols) * hmax))
    s.save(out, quality=88)
    print("SHEET", out, len(ims))


def main(a):
    st = json.load(open(os.path.join(CUR, "state.json"), encoding="utf-8"))
    blend = os.path.join(OUT, "gyeonggi.blend")
    if "--tex" in a:
        run([BL, "-b", blend, "-P", os.path.join(S, "apply_textures_gyeonggi.py")], "tex.log")
        run([BL, "-b", "--disable-autoexec", blend, "-P", os.path.join(S, "ornament_festoon", "place_festoon_ornament.py")], "festoon.log")
    views = json.load(open(os.path.join(CUR, "views.json"), encoding="utf-8"))
    if views:
        run([BL, "-b", "--disable-autoexec", blend, "-P", os.path.join(S, "render_gyeonggi.py"), "--", "--preview", "--views",
             os.path.join(CUR, "views.json")], "render.log")
        sheet([os.path.join(CUR, f"qa_{v[0]}.png") for v in views], os.path.join(CUR, "sheet_qa.jpg"))
    cmp = st.get("cmp", [])
    if cmp:
        run([BL, "-b", "--factory-startup", "-P", os.path.join(S, "compare_gyeonggi.py"), "--", *cmp], "compare.log")
        sheet([os.path.join(OUT, "cmp", f"{c}_ovl.png") for c in cmp], os.path.join(CUR, "sheet_cmp.jpg"), w=900)
        sheet([os.path.join(OUT, "cmp", f"{c}_sbs.png") for c in cmp], os.path.join(CUR, "sheet_sbs.jpg"), w=900)


if __name__ == "__main__":
    main(sys.argv[1:])
