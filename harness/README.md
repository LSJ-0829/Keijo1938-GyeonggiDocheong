# keijo 모델링 하네스 (2026-12-20)

Opus 5.5 **max** 세션의 모델링 순서(판독을 숫자로 → 수정 → 빌드 → 직접 보고 다시 → 기록)를 낮은 노력 모델도 똑같이 밟게 하는 장치.
근거: 대화 기록 분석 — 요청당 도구 호출 max 27 · xhigh 16 · high 10, 그중 그림 확인 max 4.9 · xhigh 1.9 · high 0.7,
빌드 고리 max 2.2 · high 0.7. max 는 도면 선을 자·단면 봉우리로 소수 px 까지 읽고, 고친 뒤 렌더·도면 겹침을 보고 다시 고쳤다.

| 구성 | 위치 | 하는 일 |
|---|---|---|
| 순서(스킬) | `~/.claude/skills/keijo-model/SKILL.md` | 0 시작 · 1 판독 · 2 수정 · 3 빌드 · 4 확인 고리 · 5 기록 · 6 렌더/UE |
| 켜기 | `prompt_hook.py` (OpenCode · Hermes 플러그인 `keijo-harness` 가 부름) | 단어로 반응하지 않는다. 에이전트가 요청을 판단해 `keijo_harness` 스위치를 켜거나 사용자가 `/keijo on/off/auto` 로 정한다. 켜면 작업 순서 + 원본 시각 스냅숏 |
| 끝내기 관문 | `gate.py --hook stop` (같은 플러그인이 끝날 때 부름) | 이번 요청에서 원본을 고쳤는데 판독표 · 겹침 OK · 미리보기/대조 그림 · 그림을 실제로 Read · MODEL_NOTES 가 없으면 한 번 막음 |
| 판독 | `dwg.py` | ls · views · over · crop(px 눈금) · lines · prof · px2m · m2px |
| 작업 기록 | `task.py` | start · read · decide · view · cmp · status → `out/harness/current/` |
| 빌드 | `pipe.sh <태그>` | Sculta 엄격 빌드 → check → blend → 상한 없는 겹침 → `gate.py zf`(허용 `accepted_zf.json`) |
| 확인 | `shots.py [--tex]` | 미리보기 렌더 · 도면 겹침 → `sheet_qa.jpg` · `sheet_cmp.jpg` |
| 원본 도구 | `lines.py` · `prof.py` · `zf_all.py` | max 세션이 scratchpad 에 만들어 쓰던 것(옮겨 보존) |

건너뛰기: 사용자가 말한 경우만 `gate.py waive "이유"`. 자동 훅은 OpenCode · Hermes 에만 건다. Claude Code 에는 걸지 않는다(사용자 지시 2026-12-22) — 거기서는 끝내기 전에 `gate.py` 를 직접 돌린다.
주의: `pipe.sh` 의 blend 단계는 질감 없는 gyeonggi.blend 를 다시 쓴다 — 렌더 · 내보내기 전 `shots.py --tex`(질감 · 꽃줄)를 돌린다.
