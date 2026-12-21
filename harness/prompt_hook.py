"""UserPromptSubmit 훅: 경성1938 모델링 요청이면 keijo-model 순서를 쓰라고 맥락을 넣는다(막지 않음)."""
import json
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

try:
    h = json.loads(sys.stdin.buffer.read().decode('utf-8', 'replace'))
except Exception:
    sys.exit(0)
p = str(h.get("prompt", ""))
try:                                   # 요청 순간의 모델링 원본 시각(Stop 관문이 '이번 요청에서 고쳤나'를 이것으로 판단)
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gate
    gate.snapshot()
except Exception:
    pass
if re.search(r"도면|모델링|박공|패디먼트|굴뚝|지붕|석재|벽돌|창문|아치|띠|머릿돌|장식|어색|렌더|UE5?|언리얼|keijo|경성|탑|현관|날개", p, re.I):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext":
        "[keijo 하네스] 경성1938 모델링 작업이면 먼저 Skill keijo-model 을 불러 그 0–6 단계를 순서대로 한다(명령은 건물 폴더 Keijo1938-buildings/Keijo1938-<이름> 에서): "
        "task.py start → 지금 모양 보기 → dwg.py 로 부재마다 두 도면 이상 숫자 판독(task.py read/decide) → 수정 → "
        "harness/pipe.sh → shots.py → sheet_qa.jpg·sheet_cmp.jpg 를 Read 로 직접 봄(어긋나면 다시) → MODEL_NOTES → progress.py · 메인 site/publish.py(아카이브 진행 기록) → gate.py check. "
        "Stop 훅이 증거 없이 끝내면 막는다."}}, ensure_ascii=False))
