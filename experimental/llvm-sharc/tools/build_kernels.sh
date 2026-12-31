#!/usr/bin/env bash
# Regenerates kernels/*.ll (and negative/, accepted/, graph/, async/, tables/) from the .c files with the pinned clang-18 (D-016).
# Developer step; the .ll files are committed and tests never run clang.
set -euo pipefail
cd "$(dirname "$0")/.."
CLANG=${CLANG:-/usr/lib/llvm-18/bin/clang}
"$CLANG" --version | head -1
FLAGS=(-target x86_64-unknown-linux-gnu -O1 -ffp-contract=off -fno-fast-math -fno-unroll-loops -S -emit-llvm -Ikernels)
for c in kernels/*.c negative/*.c accepted/*.c graph/*.c async/*.c tables/*.c; do
  [ -e "$c" ] || continue
  out="${c%.c}.ll"
  extra=()
  case "$c" in
    negative/contract_fast.c) extra=(-ffp-contract=fast) ;;  # deliberately violates the subset
  esac
  "$CLANG" "${FLAGS[@]}" "${extra[@]}" "$c" -o "$out"
done
