"""작업 시작 · 판독 기록(하네스 0 · 1단계).
.venv/Scripts/python -I harness/task.py start "<사용자 요청 한 줄>"
    → out/harness/current/ 를 새로 만든다(옛 것은 out/harness/archive/<시각>/ 로 옮김).
      readings.md(판독표) · views.json(미리보기 카메라) · state.json(단계 기록)
.venv/Scripts/python -I harness/task.py read <부재> <도면> <보기/위치> <px 값> <m 값> "<메모>"
    → 판독표에 한 줄 추가. 한 부재마다 서로 다른 도면 · 보기 2 개 이상이 있어야 gate 를 통과한다.
.venv/Scripts/python -I harness/task.py decide <부재> "<값>" "<근거(우선순위)>"
    → 결정 표에 한 줄(도면 > spec > 양식 > 가족값, 1:20 > 1:100, 1938 전 사진 > 설계, 변경도 > 신축도).
.venv/Scripts/python -I harness/task.py view <이름> cx cy cz tx ty tz [렌즈=40] [EV=0]
    → 미리보기 카메라 추가(render_gyeonggi --views 형식, 5번째 값 = 노출 EV; 실내는 task.py view … 렌즈 EV 로 4–5).
      고친 부재마다 2 개 이상(정면 + 비스듬히/위/뒤).
.venv/Scripts/python -I harness/task.py cmp <compare 보기 이름> ...
    → 도면 겹침 비교에 쓸 compare_gyeonggi 보기 등록.
.venv/Scripts/python -I harness/task.py status
"""
import json
import os
import shutil
import sys
import time

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
H = os.path.join(BLD, "out", "harness")
CUR = os.path.join(H, "current")
RD = os.path.join(CUR, "readings.md")
ST = os.path.join(CUR, "state.json")
VW = os.path.join(CUR, "views.json")


def state():
    return json.load(open(ST, encoding="utf-8")) if os.path.exists(ST) else {}


def put(**kw):
    s = state(); s.update(kw)
    json.dump(s, open(ST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main(a):
    cmd = a[0] if a else "status"
    if cmd == "start":
        if os.path.exists(CUR):
            dst = os.path.join(H, "archive", time.strftime("%Y%m%d_%H%M%S"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(CUR, dst)
        os.makedirs(os.path.join(CUR, "dwg"))
        open(RD, "w", encoding="utf-8").write(
            f"# 작업: {a[1] if len(a) > 1 else ''}\n시작 {time.strftime('%Y-%m-%d %H:%M')}\n\n"
            "## 판독(부재마다 서로 다른 도면·보기 2 개 이상)\n| 부재 | 도면 | 보기/위치 | px | m | 메모 |\n|---|---|---|---|---|---|\n")
        json.dump([], open(VW, "w", encoding="utf-8"))
        put(task=a[1] if len(a) > 1 else "", started=time.time(), cmp=[])
        print("작업 폴더", CUR)
    elif cmd == "read":
        m, d, v, px, mv = a[1:6]
        note = a[6] if len(a) > 6 else ""
        row = f"| {m} | {d} | {v} | {px} | {mv} | {note} |\n"
        txt = open(RD, encoding="utf-8").read()
        i = txt.find("\n## 결정")                     # 결정 표가 이미 있으면 판독 표 끝(그 앞)에 끼운다
        txt = txt + row if i < 0 else txt[:i + 1].rstrip("\n") + "\n" + row + txt[i:]
        open(RD, "w", encoding="utf-8").write(txt)
        print("기록", m, d, v)
    elif cmd == "decide":
        txt = open(RD, encoding="utf-8").read()
        if "## 결정" not in txt:
            txt += "\n## 결정(값 · 근거)\n| 부재 | 값 | 근거 |\n|---|---|---|\n"
        txt += f"| {a[1]} | {a[2]} | {a[3] if len(a) > 3 else ''} |\n"
        open(RD, "w", encoding="utf-8").write(txt)
        print("결정", a[1])
    elif cmd == "view":
        v = json.load(open(VW, encoding="utf-8"))
        n = a[1]; c = list(map(float, a[2:5])); t = list(map(float, a[5:8]))
        lens = float(a[8]) if len(a) > 8 else 40
        ev = float(a[9]) if len(a) > 9 else 0.0
        v = [x for x in v if x[0] != n] + [[n, c, t, lens, ev]]
        json.dump(v, open(VW, "w", encoding="utf-8"), indent=1)
        print(len(v), "views")
    elif cmd == "cmp":
        s = state(); put(cmp=sorted(set(s.get("cmp", [])) | set(a[1:])))
        print("cmp", state()["cmp"])
    else:
        s = state()
        print(json.dumps(s, ensure_ascii=False, indent=1))
        if os.path.exists(RD):
            print(open(RD, encoding="utf-8").read())


if __name__ == "__main__":
    main(sys.argv[1:])
