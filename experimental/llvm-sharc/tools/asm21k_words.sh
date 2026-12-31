#!/usr/bin/env bash
# SHARC Lab A8 (lab/llvm), original developer step: assemble every committed
# expected/<k>.s with the route-2 asm21k build (read-only, one --network none
# container) and write the linked PM words to expected/asm21k_words.tsv.
# The table is a self-generated test fixture: llvm_sharc.v7.emulator decodes
# these words with the real lab::v7 decoder and checks them against sharc-kc's
# own v0.7 listing (v0.8 kernels: asm21k_words_v8.tsv, llvm_sharc.v8.emulator;
# v0.9 kernels: asm21k_words_v9.tsv, llvm_sharc.v9.emulator, which also
# requires the lab-asm words to be identical; v0.10 kernels:
# asm21k_words_v10.tsv, llvm_sharc.v10.emulator, likewise; IR-SUBSET-V11.md
# kernels: asm21k_words_v11.tsv, llvm_sharc.v11.emulator; IR-SUBSET-V12.md kernels:
# asm21k_words_v12.tsv, llvm_sharc.v12.emulator; IR-SUBSET-V13.md kernels:
# asm21k_words_v13.tsv, llvm_sharc.v13.emulator; IR-SUBSET-V14.md kernels, with
# SRC_DIR = expected/v14: asm21k_words_v14.tsv, llvm_sharc.v14.emulator; IR-SUBSET-V15.md
# kernels, SRC_DIR = expected/v15: asm21k_words_v15.tsv, llvm_sharc.v15.emulator). Tests never run this script or
# the assembler.
# usage: asm21k_words.sh BUILD_DIR OUT_DIR [SRC_DIR]
#   BUILD_DIR  route-2 build (binutils/app/asm21k, asm/a21000, link/ld21k)
#   OUT_DIR    fresh directory outside the lab checkout
#   SRC_DIR    directory of .s files (default: expected/; a scratch probe dir for syntax checks)
# Pipeline as research/g21k/build/assemble_v7.sh: asm21k -pp (rc 134 "double
# free" tolerated if K.cpp exists), a21000 -adsp21060, ld21k -a a8_lab.ach with
# the a8_ret_sync stub (ret_sync at PM 0x8192, kernels at 0x9000).
set -euo pipefail
[ $# -eq 2 ] || [ $# -eq 3 ] || { echo "usage: $0 BUILD_DIR OUT_DIR [SRC_DIR]" >&2; exit 2; }
BUILD=$(realpath "$1"); OUT=$2
HERE=$(dirname "$(realpath "$0")"); LS=$(realpath "$HERE/.."); TOP=$(git -C "$HERE" rev-parse --show-toplevel)
FIX=$TOP/research/g21k/fixtures/a8
[ -e "$OUT" ] && { echo "OUT_DIR exists: $OUT" >&2; exit 2; }
mkdir -p "$OUT"; OUT=$(realpath "$OUT")
case "$OUT" in "$TOP"*) echo "OUT_DIR inside the lab checkout" >&2; exit 2;; esac
mkdir -p "$OUT/src" "$OUT/w" "$OUT/adi/21k/etc"
SRC=${3:-$LS/expected}
SB=$(basename "$(realpath "$SRC")")
if [ "$SB" = v16 ] || [ "$SB" = v17 ] || [ "$SB" = v18 ]; then  # contract v0.17 texts are kept as .s17 (IR-SUBSET-V16.md §7)
  for f in "$SRC"/*.s17; do cp "$f" "$OUT/src/$(basename "$f" .s17).s"; done
else cp "$SRC"/*.s "$OUT/src/"; fi
rm -f "$OUT"/src/graph_*.s   # graph outputs are covered by llvm_sharc.graph
chmod a-w "$OUT"/src/*
cp "$FIX/a8_lab.ach" "$FIX/a8_ret_sync.asm" "$OUT/w/"
cat > "$OUT/run.sh" <<'RUN'
set -u; ulimit -c 0
B=/b/binutils; A=$B/asm/a21000; L=$B/link/ld21k
cp $A /o/adi/21k/etc/a21000
fail=0
cd /o/w
$A -adsp21060 -o a8_ret_sync.obj a8_ret_sync.asm > a8_ret_sync.log 2>&1 || { echo "stub failed"; exit 1; }
for s in /o/src/*.s; do
  k=$(basename "$s" .s); cp "$s" "$k.asm"
  ADI_DSP=/o/adi $B/app/asm21k -pp "$k.asm" > "$k.pp.log" 2>&1; rc=$?
  if [ $rc -ne 0 ] && ! { [ $rc -eq 134 ] && grep -aq 'double free' "$k.pp.log" && [ -s "$k.cpp" ]; }; then
    echo "$k asm21k-pp rc=$rc"; cat "$k.pp.log"; fail=1; continue; fi
  cp "$k.cpp" "$k.is"
  $A -adsp21060 -l -o "$k.obj" "$k.is" > "$k.asm.log" 2>&1 || { echo "$k a21000 FAILED"; cat "$k.asm.log"; fail=1; continue; }
  grep -aq Warning "$k.asm.log" && { echo "$k a21000 warning(s):"; grep -a Warning "$k.asm.log"; fail=1; }
  $L -a a8_lab.ach -o "$k.exe" "$k.obj" a8_ret_sync.obj > "$k.ld.log" 2>&1 || { echo "$k ld21k FAILED"; cat "$k.ld.log"; fail=1; continue; }
  echo "$k ok"
done
exit $fail
RUN
docker run --rm --network none --user "$(id -u):$(id -g)" \
  -v "$BUILD:/b:ro" -v "$OUT:/o" sharc-lab-g21k-multilib:1 bash /o/run.sh | tee "$OUT/run.log"
# Contract v0.8 kernels (those with an expected <k>.v8.tsv), v0.9 kernels
# (<k>.v9.tsv) and v0.10 kernels (<k>.v10.tsv) go to their own tables, so the v0.7 fixture of
# llvm_sharc.v7.emulator and the v0.8 fixture stay as they were.
# IR-SUBSET-V14.md kernels (SRC_DIR = expected/v14, contract v0.16 listings
# <k>.v16.tsv): one table, asm21k_words_v14.tsv, llvm_sharc.v14.emulator.
# IR-SUBSET-V15.md kernels (SRC_DIR = expected/v15): one table,
# asm21k_words_v15.tsv, llvm_sharc.v15.emulator.
# IR-SUBSET-V16.md kernels (SRC_DIR = expected/v16, contract v0.17 with the
# MODE1 sequence, sources <k>.s17): one table, expected/v16/asm21k_words.tsv,
# llvm_sharc.v16.emulator.
# IR-SUBSET-V17.md kernels (SRC_DIR = expected/v17, sources <k>.s17): expected/v17/asm21k_words.tsv,
# llvm_sharc.v17.emulator.
# IR-SUBSET-V18.md kernels (SRC_DIR = expected/v18, sources <k>.s17): expected/v18/asm21k_words.tsv,
# llvm_sharc.v18.emulator.
if [ "$SB" = v18 ]; then
  python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v18.tsv"
  if cmp -s "$OUT/asm21k_words_v18.tsv" "$LS/expected/v18/asm21k_words.tsv"; then echo "same: expected/v18/asm21k_words.tsv"
  else echo "DIFFERS or new: $OUT/asm21k_words_v18.tsv (copy to expected/v18/asm21k_words.tsv after review)"; fi
  exit 0
fi
if [ "$SB" = v17 ]; then
  python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v17.tsv"
  if cmp -s "$OUT/asm21k_words_v17.tsv" "$LS/expected/v17/asm21k_words.tsv"; then echo "same: expected/v17/asm21k_words.tsv"
  else echo "DIFFERS or new: $OUT/asm21k_words_v17.tsv (copy to expected/v17/asm21k_words.tsv after review)"; fi
  exit 0
fi
if [ "$SB" = v16 ]; then
  python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v16.tsv"
  if cmp -s "$OUT/asm21k_words_v16.tsv" "$LS/expected/v16/asm21k_words.tsv"; then echo "same: expected/v16/asm21k_words.tsv"
  else echo "DIFFERS or new: $OUT/asm21k_words_v16.tsv (copy to expected/v16/asm21k_words.tsv after review)"; fi
  exit 0
fi
if [ "$(basename "$(realpath "$SRC")")" = v15 ]; then
  python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v15.tsv"
  if cmp -s "$OUT/asm21k_words_v15.tsv" "$LS/expected/asm21k_words_v15.tsv"; then echo "same: asm21k_words_v15.tsv"
  else echo "DIFFERS or new: $OUT/asm21k_words_v15.tsv (copy to expected/ after review)"; fi
  exit 0
fi
if compgen -G "$SRC/*.v16.tsv" > /dev/null; then
  python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v14.tsv"
  if cmp -s "$OUT/asm21k_words_v14.tsv" "$LS/expected/asm21k_words_v14.tsv"; then echo "same: asm21k_words_v14.tsv"
  else echo "DIFFERS or new: $OUT/asm21k_words_v14.tsv (copy to expected/ after review)"; fi
  exit 0
fi
V8=$(cd "$SRC" && ls -- *.v8.tsv 2>/dev/null | sed 's/\.v8\.tsv$//' | paste -sd, -)
V9=$(cd "$SRC" && ls -- *.v9.tsv 2>/dev/null | sed 's/\.v9\.tsv$//' | paste -sd, -)
V10=$(cd "$SRC" && ls -- *.v10.tsv 2>/dev/null | sed 's/\.v10\.tsv$//' | paste -sd, -)
V11=$(cd "$SRC" && ls -- *.v11.tsv 2>/dev/null | sed 's/\.v11\.tsv$//' | paste -sd, -)
V12=$(cd "$SRC" && ls -- *.v12.tsv 2>/dev/null | sed 's/\.v12\.tsv$//' | paste -sd, -)
V13=$(cd "$SRC" && ls -- *.v13.tsv 2>/dev/null | sed 's/\.v13\.tsv$//' | paste -sd, -)
python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words.tsv" --exclude "$V8,$V9,$V10,$V11,$V12,$V13"
python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v8.tsv" --only "$V8"
python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v9.tsv" --only "$V9"
python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v10.tsv" --only "$V10"
python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v11.tsv" --only "$V11"
python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v12.tsv" --only "$V12"
python3 -I "$HERE/asm21k_words.py" "$TOP/research/g21k/build" "$OUT/src" "$OUT/w" "$OUT/asm21k_words_v13.tsv" --only "$V13"
for t in asm21k_words.tsv asm21k_words_v8.tsv asm21k_words_v9.tsv asm21k_words_v10.tsv asm21k_words_v11.tsv asm21k_words_v12.tsv asm21k_words_v13.tsv; do
  if cmp -s "$OUT/$t" "$LS/expected/$t"; then echo "same: $t"
  else echo "DIFFERS or new: $OUT/$t (copy to expected/ after review)"; fi
done
