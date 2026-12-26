#!/usr/bin/env bash
# SHARC Lab g21k research smoke test (original, 2026-12-26).
# usage: smoke.sh BUILD_DIR [m32|legacy|native]   -- assembles `F0 = F1 * F2;` and expects 013e00130012
# (hand-derived from TR p.A-32/B-2/B-62 before g21k was built; research/toolchain/REPORT.md section 3.1).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); B=$(cd "$1" && pwd); R=${2:-m32}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
printf '.SEGMENT/PM seg_pmco;\nF0 = F1 * F2;\n.ENDSEG;\n' > "$T/s.asm"
case $R in
  m32)    docker run --rm --network none --user "$(id -u):$(id -g)" -v "$B:/b:ro" -v "$T:/t" -w /t sharc-lab-g21k-multilib:1 /b/binutils/asm/a21000 -adsp21060 -o s.obj s.asm ;;
  legacy) docker run --rm --network none --user "$(id -u):$(id -g)" -v "$B:/b:ro" -v "$T:/t" -w /t sharc-lab-g21k-i386:1 /b/binutils/asm/a21000 -adsp21060 -o s.obj s.asm ;;
  native) ( cd "$T" && "$B/binutils/asm/a21000" -adsp21060 -o s.obj s.asm ) ;;
esac
w=$(python3 -I "$HERE/coff21k.py" "$T/s.obj" | cut -f3)
[[ $w == 013e00130012 ]] && echo "smoke ok: $w" || { echo "smoke FAILED: got $w" >&2; exit 1; }
