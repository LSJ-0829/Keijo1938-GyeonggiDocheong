"""하네스 관문(gate). 낮은 노력 모델도 max 세션과 같은 확인을 빠뜨리지 않게, 끝내기 전에 단계별 증거를 검사한다.

.venv/Scripts/python -I harness/gate.py check        사람이 보는 점검표(통과 여부)
.venv/Scripts/python -I harness/gate.py zf <json>    겹침 결과를 허용 목록(accepted_zf.json)과 대조해 state 에 기록
.venv/Scripts/python -I harness/gate.py waive "<이유>"  이번 작업에서 관문을 건너뜀(사용자가 그렇게 말한 경우만)
훅(OpenCode · Hermes 플러그인만, Claude Code 에는 걸지 않음): prompt_hook.py 가 요청 때 원본 시각을 src_snapshot.json 에 남기고, 끝날 때 --hook stop 으로 부른다.
    그 뒤 모델링 원본(scripts/*.py)을 고쳤는데 증거가 모자라면 한 번 막고(decision block) 빠진 단계를 알려 준다. stop_hook_active 면 다시 막지 않는다.

검사 항목(원본을 고친 시각 이후여야 함)
  R 판독   current/readings.md: 부재마다 서로 다른 도면·보기 2 개 이상 + 결정 표
  B 빌드   current/state.json zf_ok = 참, 그 zf json 이 원본보다 새것(pipe.sh)
  V 보기   current/sheet_qa.jpg · sheet_cmp.jpg 가 빌드(gyeonggi.glb)보다 새것(shots.py)
  L 봤음   대화 기록에서 원본 수정 뒤 sheet_qa / sheet_cmp(또는 qa_*.png · *_ovl.png)를 Read 함
  N 기록   MODEL_NOTES.md 가 원본보다 새것
"""
import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
import time

BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 건물 폴더(이 레포)
HERE = os.path.dirname(os.path.abspath(__file__))
CUR = os.path.join(BLD, "out", "harness", "current")
ST = os.path.join(CUR, "state.json")
SRC_GLOB = [os.path.join(BLD, "scripts", n) for n in
            ("build_gyeonggi.py", "gyeonggi_details.py", "gyeonggi_wing.py", "essentials_gyeonggi.py", "kit.py")]
GLB = os.path.join(BLD, "out", "gyeonggi.glb")
NOTES = os.path.join(BLD, "notes", "MODEL_NOTES.md")
SRC_RE = re.compile(r"(build_gyeonggi|gyeonggi_details|gyeonggi_wing|essentials_gyeonggi|kit)\.py")   # (참고용)


def mt(p):
    return os.path.getmtime(p) if os.path.exists(p) else 0.0


def state():
    return json.load(open(ST, encoding="utf-8")) if os.path.exists(ST) else {}


def put(**kw):
    os.makedirs(CUR, exist_ok=True)
    s = state(); s.update(kw)
    json.dump(s, open(ST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def zf(path):
    acc = json.load(open(os.path.join(HERE, "accepted_zf.json"), encoding="utf-8"))
    d = json.load(open(path, encoding="utf-8"))
    bad = []
    for p in d["pairs"]:
        lim = acc.get(p["where"])
        if lim is None or p["n"] > lim:
            bad.append((p["where"], p["n"], p["samples"][:3]))
    ok = not bad
    put(zf_ok=ok, zf_json=path, zf_bad=[b[:2] for b in bad])
    print("ZF_GATE", "OK (허용 목록 안)" if ok else "FAIL")
    for w, n, s in bad:
        print(f"  새 겹침 {w}: {n} 삼각형 쌍, 위치 표본 {s}")
    if bad:
        print("  → 같은 방향 면이 1 mm 안에 겹침. 한쪽을 2–5 mm 띄우거나(bx 3 자리 반올림 주의: 가운데·크기가 딱 떨어지는 값), 숨은 쪽을 지운다.")


def readings_ok():
    p = os.path.join(CUR, "readings.md")
    if not os.path.exists(p):
        return False, "readings.md 없음 — task.py start 부터"
    rows = [l for l in open(p, encoding="utf-8") if l.startswith("|") and not l.startswith("|---") and not l.startswith("| 부재")]
    per = {}
    dec = 0
    sec = "read"
    for l in open(p, encoding="utf-8"):
        if l.startswith("## 결정"):
            sec = "dec"
        if not l.startswith("|") or l.startswith("|---") or l.startswith("| 부재"):
            continue
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if sec == "read" and len(c) >= 3:
            per.setdefault(c[0], set()).add((c[1], c[2]))
        elif sec == "dec":
            dec += 1
    if not per:
        return False, "판독 기록 0 줄"
    thin = [m for m, v in per.items() if len({d for d, _ in v}) < 2 and len(v) < 2]
    if thin:
        return False, f"보기 1 개뿐인 부재: {', '.join(thin)} (두 방향 이상 판독)"
    if dec == 0:
        return False, "결정 표 없음(task.py decide)"
    return True, f"부재 {len(per)} · 결정 {dec}"


SNAP = os.path.join(BLD, "out", "harness", "src_snapshot.json")


def snapshot():
    """UserPromptSubmit 훅이 부른다: 요청이 들어온 순간의 모델링 원본 시각."""
    os.makedirs(os.path.dirname(SNAP), exist_ok=True)
    json.dump({"t": time.time(), "src": max(mt(p) for p in SRC_GLOB)}, open(SNAP, "w", encoding="utf-8"))


def edited_this_turn():
    if not os.path.exists(SNAP):
        return False
    s = json.load(open(SNAP, encoding="utf-8"))
    return max(mt(p) for p in SRC_GLOB) > s["src"] + 0.5


def transcript_reads(tp, since_epoch):
    """대화 기록 끝부분에서 since_epoch 뒤에 Read 한 미리보기 · 대조 그림 경로."""
    if not tp or not os.path.exists(tp):
        return []
    from datetime import datetime
    size = os.path.getsize(tp)
    with open(tp, "rb") as f:
        f.seek(max(0, size - 30_000_000))
        data = f.read().decode("utf-8", "replace").splitlines()
    reads = []
    for line in data:
        if '"tool_use"' not in line or '"Read"' not in line:
            continue
        try:
            d = json.loads(line)
            ts = datetime.fromisoformat(d.get("timestamp", "").replace("Z", "+00:00")).timestamp()
        except Exception:
            continue
        if ts < since_epoch:
            continue
        for c in d.get("message", {}).get("content", []) or []:
            if c.get("type") == "tool_use" and c.get("name") == "Read":
                fp = str(c.get("input", {}).get("file_path", ""))
                if re.search(r"(sheet_qa|sheet_cmp|qa_[^\\/]*\.png|_ovl\.png|_sbs\.png)", fp):
                    reads.append(fp)
    return reads


def check(tp=None, quiet=False):
    s = state()
    src = max(mt(p) for p in SRC_GLOB)
    res = []
    if s.get("waived"):
        return True, [("W", True, f"건너뜀: {s['waived']}")]
    ok, msg = readings_ok(); res.append(("R 판독", ok, msg))
    zj = s.get("zf_json", "")
    ok = bool(s.get("zf_ok")) and mt(zj) > src
    res.append(("B 빌드·겹침", ok, f"zf_ok={s.get('zf_ok')} zf 새것={mt(zj) > src} 남은 {s.get('zf_bad', [])}"))
    g = mt(GLB)
    sq, sc = mt(os.path.join(CUR, "sheet_qa.jpg")), mt(os.path.join(CUR, "sheet_cmp.jpg"))
    res.append(("V 미리보기·대조", sq > g > src and sc > g, f"glb 새것={g > src} sheet_qa 새것={sq > g} sheet_cmp 새것={sc > g}"))
    if tp is not None:
        reads = transcript_reads(tp, src)
        qa = any("sheet_qa" in r or "qa_" in r for r in reads)
        cm = any("sheet_cmp" in r or "_ovl" in r or "_sbs" in r for r in reads)
        res.append(("L 직접 봄", qa and cm, f"수정 뒤 Read: 미리보기 {qa} · 대조 {cm}"))
    res.append(("N 기록", mt(NOTES) > src, f"MODEL_NOTES 새것={mt(NOTES) > src}"))
    pg = mt(os.path.join(BLD, "progress.json"))
    res.append(("A 아카이브", pg > src, f"progress.json 새것={pg > src} (progress.py 로 한 줄 → 메인 site/publish.py)"))
    allok = all(r[1] for r in res)
    if allok:
        put(passed_at=time.time())
    return allok, res


def main(a):
    if a and a[0] == "snapshot":
        return snapshot()
    if a and a[0] == "zf":
        return zf(a[1])
    if a and a[0] == "waive":
        put(waived=a[1] if len(a) > 1 else "사용자 지시")
        return print("waived")
    if a and a[0] == "--hook":
        try:
            h = json.loads(sys.stdin.buffer.read().decode('utf-8', 'replace'))
        except Exception:
            h = {}
        if h.get("stop_hook_active"):
            return
        tp = h.get("transcript_path")
        if not edited_this_turn():                # 이번 요청에서 모델링 원본을 안 고침 → 관문 없음
            return
        ok, res = check(tp)
        if ok:
            return
        miss = "; ".join(f"[{k}] {m}" for k, o, m in res if not o)
        print(json.dumps({"decision": "block", "reason":
              "keijo 모델링 관문 미통과 — 끝내기 전에 빠진 단계를 마저 하라(Skill keijo-model = ~/.claude/skills/keijo-model/SKILL.md 순서). "
              + miss + " | 사용자가 건너뛰라고 했으면 gate.py waive \"이유\"."}, ensure_ascii=False))
        return
    ok, res = check(None)
    for k, o, m in res:
        print(f"{'OK ' if o else 'NO '} {k:12s} {m}")
    print("GATE", "PASS" if ok else "FAIL", "(L 직접 봄 은 훅에서만 대화 기록으로 확인)")


if __name__ == "__main__":
    main(sys.argv[1:])
