#!/bin/bash
# 하네스 3단계: 빌드(Sculta 엄격) → check → blend → 상한 없는 겹침 검사(eps 1 mm, 같은 방향 면).
# 사용: bash harness/pipe.sh <태그>      결과: out/harness/current/zf_<태그>.json + 요약
set -u
# Git Bash 가 /home/... 꼴 환경 변수를 Windows 경로로 바꾸지 않게(WSL 안 Node 경로)
export MSYS2_ENV_CONV_EXCL="SCULTA_NODE_HOME${MSYS2_ENV_CONV_EXCL:+;$MSYS2_ENV_CONV_EXCL}"
T=${1:-run}
P="$(cd "$(dirname "$0")/.." && pwd)"          # 건물 폴더(이 레포)
PW="$(cd "$P" && pwd -W 2>/dev/null || echo "$P")"
BL="${BLENDER:-/c/Program Files/Blender Foundation/Blender 5.2/blender.exe}"
C="$P/out/harness/current"; CW="$PW/out/harness/current"
mkdir -p "$C"
cd "$P"
t0=$(date +%s)
.venv/Scripts/python -I scripts/build_gyeonggi.py > "$C/build_$T.log" 2>&1; rc=$?
echo "build rc=$rc $(( $(date +%s) - t0 ))s | $(tail -1 "$C/build_$T.log")"
if [ $rc -ne 0 ]; then
  tail -30 "$C/build_$T.log"
  echo "→ rc 3 = SCULTA_BOOLEAN_APPROXIMATE(엄격 거부): 해당 불리언 순서를 바꾸거나 맞닿는 면을 띄운다. --no-strict 로 넘기지 않는다."
  exit 1
fi
.venv/Scripts/python -I scripts/check_gyeonggi.py > "$C/check_$T.log" 2>&1; echo "check rc=$? $(tail -1 "$C/check_$T.log")"
timeout 900 "$BL" -b --factory-startup -P scripts/blend_gyeonggi.py > "$C/blend_$T.log" 2>&1; echo "blend rc=$? saved=$(grep -c 'Saved as' "$C/blend_$T.log")"
timeout 1500 "$BL" -b out/gyeonggi.blend -P "$PW/harness/zf_all.py" -- "$CW/zf_$T.json" 0.001 2>&1 | grep ZF_DONE
.venv/Scripts/python -I harness/gate.py zf "$CW/zf_$T.json"
echo "total $(( $(date +%s) - t0 ))s"
