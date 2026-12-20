#!/bin/bash
# 하네스 3단계: 빌드(Sculta 엄격) → check → blend → 상한 없는 겹침 검사(eps 1 mm, 같은 방향 면).
# 사용: bash tools/keijo_harness/pipe.sh <태그>      결과: out/keijo1938/harness/current/zf_<태그>.json + 요약
set -u
T=${1:-run}
P="$(cd "$(dirname "$0")/../.." && pwd)"
PW="$(cd "$P" && pwd -W 2>/dev/null || echo "$P")"
BL="${BLENDER:-/c/Program Files/Blender Foundation/Blender 5.2/blender.exe}"
C="$P/out/keijo1938/harness/current"; CW="$PW/out/keijo1938/harness/current"
mkdir -p "$C"
cd "$P"
t0=$(date +%s)
.venv/Scripts/python -I scripts/keijo1938/build_gyeonggi.py > "$C/build_$T.log" 2>&1; rc=$?
echo "build rc=$rc $(( $(date +%s) - t0 ))s | $(tail -1 "$C/build_$T.log")"
if [ $rc -ne 0 ]; then
  tail -30 "$C/build_$T.log"
  echo "→ rc 3 = SCULTA_BOOLEAN_APPROXIMATE(엄격 거부): 해당 불리언 순서를 바꾸거나 맞닿는 면을 띄운다. --no-strict 로 넘기지 않는다."
  exit 1
fi
.venv/Scripts/python -I scripts/keijo1938/check_gyeonggi.py > "$C/check_$T.log" 2>&1; echo "check rc=$? $(tail -1 "$C/check_$T.log")"
timeout 900 "$BL" -b --factory-startup -P scripts/keijo1938/blend_gyeonggi.py > "$C/blend_$T.log" 2>&1; echo "blend rc=$? saved=$(grep -c 'Saved as' "$C/blend_$T.log")"
timeout 1500 "$BL" -b out/keijo1938/gyeonggi/gyeonggi.blend -P "$PW/tools/keijo_harness/zf_all.py" -- "$CW/zf_$T.json" 0.001 2>&1 | grep ZF_DONE
.venv/Scripts/python -I tools/keijo_harness/gate.py zf "$CW/zf_$T.json"
echo "total $(( $(date +%s) - t0 ))s"
