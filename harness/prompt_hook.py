"""하네스를 켤 때(OpenCode · Hermes 의 keijo_harness 스위치) 부른다: 원본 시각을 남기고 keijo-model 순서를 돌려준다(막지 않음). 단어로 판단하지 않는다."""
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

try:
    json.loads(sys.stdin.buffer.read().decode('utf-8', 'replace'))
except Exception:
    sys.exit(0)
try:                                   # 요청 순간의 모델링 원본 시각(Stop 관문이 '이번 요청에서 고쳤나'를 이것으로 판단)
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gate
    gate.snapshot()
except Exception:
    pass
print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext":
    "[keijo 하네스] 먼저 Skill keijo-model 을 불러 그 0–6 단계를 순서대로 한다(명령은 건물 폴더 Keijo1938-buildings/Keijo1938-<이름> 에서): "
    "task.py start → 지금 모양 보기 → dwg.py 로 부재마다 두 도면 이상 숫자 판독(task.py read/decide) → 수정 → "
    "harness/pipe.sh → shots.py → sheet_qa.jpg·sheet_cmp.jpg 를 Read 로 직접 봄(어긋나면 다시) → MODEL_NOTES → progress.py · 메인 site/publish.py(아카이브 진행 기록) → gate.py check. "
    "끝날 때 관문이 증거 없이 끝내면 막는다."}}, ensure_ascii=False))
