"""진행 상황 기록. 작업을 마칠 때마다 한 줄 남긴다(아카이브 사이트에 그대로 공개되므로 개인 경로는 쓰지 않는다).

  python progress.py "<무엇을 했는지 한 줄>" [--stage 자료조사|착수|"도면 판독"|모델링|검수|완성]

progress.json 에 쌓이고, 메인 레포의 `site/publish.py` 가 모아 아카이브 사이트에 올린다.
"""
import argparse, datetime, json, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "progress.json")
STAGES = ["자료조사", "착수", "도면 판독", "모델링", "검수", "완성"]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("text"); ap.add_argument("--stage", choices=STAGES); a = ap.parse_args()
    d = json.load(open(P, encoding="utf-8")) if os.path.exists(P) else {"stage": "착수", "log": []}
    if a.stage: d["stage"] = a.stage
    d["log"].append({"date": datetime.date.today().isoformat(), "text": a.text})
    with open(P, "w", encoding="utf-8", newline="\n") as f: json.dump(d, f, ensure_ascii=False, indent=1); f.write("\n")
    print("기록", d["stage"], "|", a.text)
