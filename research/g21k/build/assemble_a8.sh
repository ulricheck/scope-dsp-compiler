#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-26): assemble A8 sharc-kc expected .s files with route 2.
# usage: assemble_a8.sh BUILD_DIR A8_EXPECTED_DIR OUT_DIR
#   BUILD_DIR        route-2 build (binutils/app/asm21k, asm/a21000, cdump/cdump, link/ld21k)
#   A8_EXPECTED_DIR  experimental/llvm-sharc/expected (read only; files are copied)
#   OUT_DIR          fresh directory outside the lab checkout
# Pipeline per kernel K.s:
#   1. asm21k -pp K.s     -> K.cpp  (g21k's own preprocessor strips /* */ comments).
#      On glibc 2.39 asm21k aborts *after* closing its output (double fclose of the
#      input, binutils/app/mp.c:734 and :341); exit 134 with that message is tolerated
#      only if K.cpp exists; a8_tsv.py checks K.cpp line by line against K.s.
#   2. a21000 -adsp21060 -l -o K.obj K.is   (K.is = copy of K.cpp)
#   3. cdump K.obj; ld21k -a a8_lab.ach -o K.exe K.obj a8_ret_sync.obj
#      (original stub: ret_sync at PM 0x8192, kernel segment seg_sync at 0x9000).
#   4. a8_tsv.py: words table + TR semantic check.
set -euo pipefail
[ $# -eq 3 ] || { echo "usage: $0 BUILD_DIR A8_EXPECTED_DIR OUT_DIR" >&2; exit 2; }
BUILD=$(realpath "$1"); A8=$(realpath "$2"); OUT=$3
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
[ -e "$OUT" ] && { echo "OUT_DIR exists: $OUT" >&2; exit 2; }
mkdir -p "$OUT"; OUT=$(realpath "$OUT")
case "$OUT" in "$(git -C "$HERE" rev-parse --show-toplevel)"*) echo "OUT_DIR inside the lab checkout" >&2; exit 2;; esac
mkdir -p "$OUT/src" "$OUT/w" "$OUT/adi/21k/etc"
cp "$A8"/*.s "$A8"/*.tsv "$OUT/src/"; chmod a-w "$OUT"/src/*
cp "$FIX/a8/a8_lab.ach" "$FIX/a8/a8_ret_sync.asm" "$OUT/w/"
cat > "$OUT/w/run.sh" <<'RUN'
set -u; ulimit -c 0
B=/b/binutils; cd /o/w; cp $B/asm/a21000 /o/adi/21k/etc/a21000   # asm21k execs $ADI_DSP/21k/etc/a21000 (mp.c:360-378)
$B/asm/a21000 -adsp21060 -o a8_ret_sync.obj a8_ret_sync.asm > a8_ret_sync.log 2>&1 || { echo "stub failed"; exit 1; }
fail=0
for s in /o/src/*.s; do
  k=$(basename "$s" .s); cp "$s" "$k.s"
  ADI_DSP=/o/adi $B/app/asm21k -pp "$k.s" > "$k.pp.log" 2>&1; rc=$?
  if [ $rc -ne 0 ] && ! { [ $rc -eq 134 ] && grep -aq 'double free' "$k.pp.log" && [ -s "$k.cpp" ]; }; then
    echo "$k asm21k-pp rc=$rc"; fail=1; continue; fi
  cp "$k.cpp" "$k.is"
  $B/asm/a21000 -adsp21060 -l -o "$k.obj" "$k.is" > "$k.asm.log" 2>&1 || { echo "$k a21000 FAILED"; cat "$k.asm.log"; fail=1; continue; }
  $B/cdump/cdump "$k.obj" > "$k.cdump" 2>&1 || { echo "$k cdump FAILED"; fail=1; continue; }
  $B/link/ld21k -a a8_lab.ach -o "$k.exe" "$k.obj" a8_ret_sync.obj > "$k.ld.log" 2>&1 || { echo "$k ld21k FAILED"; cat "$k.ld.log"; fail=1; continue; }
  echo "$k ok (asm21k-pp rc=$rc)"
done
exit $fail
RUN
docker run --rm --network none --user "$(id -u):$(id -g)" \
  -v "$BUILD:/b:ro" -v "$OUT:/o" sharc-lab-g21k-multilib:1 bash /o/w/run.sh | tee "$OUT/run.log"
python3 -I "$HERE/a8_tsv.py" "$OUT/src" "$OUT/w" "$OUT/a8_words.tsv" "$OUT/a8_check.tsv"
