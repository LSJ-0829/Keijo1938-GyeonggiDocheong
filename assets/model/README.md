# 완성 모델 (v3.18)

`scripts/build_gyeonggi.py`(Sculta, 엄격 불리언)가 만든 결과를 그대로 넣었다. 클론한 뒤 Sculta 없이 바로 렌더하려고 둔다(`render.py` 가 `out/` 에 없으면 이것을 쓴다).

- `gyeonggi.glb` — 본관(외피 · 내부 · 창 · 문틀 · 문짝, 문 71 · 창 136)
- `gyeonggi_collision.glb` — 볼록 충돌 448

형상을 고친 뒤에는 `out/` 의 새 결과로 바꿔 넣는다: `cp out/gyeonggi.glb out/gyeonggi_collision.glb assets/model/` (판본을 MODEL_NOTES 에 적는다).
