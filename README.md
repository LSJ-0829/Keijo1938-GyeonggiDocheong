# 경기도청(구 내부 청사) 1910 — 생성 코드

경성 1938 재현 작업([자료조사 아카이브](https://lsj-0829.github.io/keijo1938-archive/))의 완성 건물입니다.
국가기록원 「내부청사신축공사설계도」(1909–10)를 읽어 본관을 코드로 만듭니다. 기준 시점은 **1910년 준공 당시**이고, 1938년까지의 개조는 넣지 않았습니다.
도면이 있는 내부(방, 복도, 계단 4곳, 문, 굴뚝몸, 2층 바닥)까지 재현했고, UE 5.8 레벨에 놓아 걸어 다닐 수 있습니다(문짝 71, 볼록 충돌 458).

| 정면 | 공중 |
|---|---|
| ![정면](renders/front.png) | ![공중](renders/aerial.png) |
| ![탑 · 정문](renders/tower.png) | ![배면](renders/rear.png) |
| ![통로](renders/passage.png) | ![중앙 계단실](renders/stair_bs1.png) |

## 무엇이 들어 있나

| 경로 | 내용 |
|---|---|
| `scripts/keijo1938/build_gyeonggi.py` | 본관 빌더. 도면 판독값(척 격자 · px 보정) → Sculta 스크립트 → `out/keijo1938/gyeonggi/gyeonggi.glb` (+ 충돌 GLB, 문 목록) |
| `scripts/keijo1938/gyeonggi_details.py` · `gyeonggi_wing.py` | 탑 · 정문 · 양옆 방 · 지붕창 · 굴뚝 · 날개 · 띠 · 창 머리 등 1:20 상세 부재 |
| `scripts/keijo1938/check_gyeonggi.py` | 형상 점검(문 · 통로 · 걸음 경로) |
| `scripts/keijo1938/blend_gyeonggi.py` | GLB → `gyeonggi.blend`(축척 굽기 · 정점 붙이기 · 컬렉션) |
| `scripts/keijo1938/apply_textures_gyeonggi.py` · `essentials_gyeonggi.py` | 질감(렌더는 Blender Essentials 재질, UE 는 PBR 이미지) |
| `scripts/keijo1938/render_gyeonggi.py` | Cycles 렌더(최종 · 점검 보기) |
| `scripts/keijo1938/compare_gyeonggi.py` | 모형 단면 · 입면을 도면 위에 겹쳐 보기(도면 이미지는 직접 내려받아야 함) |
| `scripts/keijo1938/export_ue_gyeonggi.py`, `ue/*.py` | UE 내보내기(FBX + manifest) · 가져오기(커맨드렛) · 레벨 배치(Unreal MCP) |
| `scripts/keijo1938/ornament_festoon/` | 정문 꽃줄 장식 배치 · 생성 · 검증 스크립트 |
| `tools/keijo_harness/` | 모델링 하네스: 도면 숫자 판독 · 빌드 · 상한 없는 겹침 검사 · 미리보기 · 관문(README 참고) |
| `data/keijo1938/buildings/30_경기도청/MODEL_NOTES.md` | 판본별 판독 근거(도면 · px · 값) · 결정 · QA 기록 |
| `…/BRICK_COURSES.md` · `WING_READINGS.md` · `calib.json` | 벽돌 켜 치수, 날개 판독표, 도면 보정값 |

## 실행

필요: Python 3.13(`requirements.txt`), [Sculta](https://www.npmjs.com/package/sculta-3d)(WSL 의 Node 에 전역 설치), Blender 5.2, (UE) Unreal Engine 5.8.

```bash
python -I scripts/keijo1938/build_gyeonggi.py            # SCULTA_NODE_HOME=<WSL 안 Node 접두>, 엄격 불리언
python -I scripts/keijo1938/check_gyeonggi.py
blender -b --factory-startup -P scripts/keijo1938/blend_gyeonggi.py
blender -b out/keijo1938/gyeonggi/gyeonggi.blend -P scripts/keijo1938/apply_textures_gyeonggi.py
blender -b --disable-autoexec out/keijo1938/gyeonggi/gyeonggi.blend -P scripts/keijo1938/render_gyeonggi.py -- --only front
```

한 번에(빌드 · 점검 · blend · 겹침 검사): `bash tools/keijo_harness/pipe.sh <태그>` (`BLENDER=<blender 경로>`).

이 레포에 **넣지 않은 것**
- 국가기록원 도면 이미지와 그것을 따라 그린 벡터: 이용 조건을 확인하지 못해 공개하지 않습니다. 아래 원문 뷰어에서 보고, `data/keijo1938/buildings/30_경기도청/drawings_nara/` 에 두면 `compare_gyeonggi.py` · `dwg.py` 가 씁니다.
- 질감 이미지(`out/textures`, 컬러 사진에서 만든 PBR 타일)와 Blender Essentials 재질(CC0, Blender 의 온라인 에셋 라이브러리에서 받음). 없으면 질감 없이 렌더됩니다.
- 정문 꽃줄 장식 에셋(`out/keijo1938/gyeonggi/ornament_festoon/*.blend`). 없으면 장식 없이 진행됩니다.

## 근거 도면 (국가기록원 일제시기 건축도면)

| 번호 | 도면명 | 링크 |
|---|---|---|
| 47421 | 내부청사신축공사설계도 / 1 (1·2층 평면) | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047421) |
| 47422 | 내부청사문급석원신설상세도 / 17 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047422) |
| 47424 | 내부청사평면도 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047424) |
| 47425 | 내부청사신축공사설계도 / 현관정면상세 / 7 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047425) |
| 47426 | 내부청사신축공사설계도 / 표입구지발구급수부구응접상세 / 11 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047426) |
| 47427 | 내부청사신축공사설계도 / 3 (배면 · 측면) | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047427) |
| 47428 | 내부청사신축공사설계도 / 계단상세 / 12 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047428) |
| 47429 | 내부청사신축공사설계도 / 대신실차관실상세 / 13 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047429) |
| 47430 | 내부청사신축공사설계도 / 구계상세 / 9 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047430) |
| 47431 | 내부청사신축공사설계도 / 각가상세 / 10 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047431) |
| 47432 | 내부청사신축공사설계도 / 상복급소옥복 / 6 (바닥틀 · 지붕틀) | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047432) |
| 47433 | 내부청사당호급요당호설계변경도 / 14 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047433) |
| 47434 | 내부청사신축공사설계도 / 2 (정면) | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047434) |
| 47435 | 내부청사신축공사설계도 / 4 / 지형항타평면 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047435) |
| 47437 | 내부청사신축공사설계도 / 5 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047437) |
| 47438 | 내부청사신축공사설계도 / 8 / 중앙상세 | [원문 뷰어](https://theme.archives.go.kr/viewer/common/archWebViewer.do?eid=0000047438) |

값의 우선순위: 도면 > 사양 > 양식 > 가족값, 1:20 > 1:100, 1938 이전 사진 > 설계, 변경도 > 신축도.
판독 해상도 밖이라 추정한 값은 코드 · MODEL_NOTES 에 `__EST` 로 표시했습니다.
