#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-27): contract v0.6 (D-024) with route 2.
# usage: assemble_v6.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (binutils/app/asm21k, asm/a21000, cdump/cdump, link/ld21k)
#   OUT_DIR    fresh directory outside the lab checkout
# Steps (one --network none container, then host Python with -I):
#   1. kernels: fixtures/v6/K.asm (verbatim V6-KERNELS.md listings)
#        asm21k -pp K.asm -> K.cpp (rc 134 "double free" tolerated if K.cpp exists, as A8)
#        a21000 -adsp21060 -l K.is; cdump; ld21k -a a8_lab.ach K.obj a8_ret_sync.obj
#      a21000 warnings are recorded (v6_check.tsv asm_warnings), not fatal
#      -> v6_words.tsv, v6_check.tsv (v6_tsv.py)
#   2. corpus: fixtures/f14_v6.asm -> a21000 -l, cdump, ld21k -a lab9000.ach
#      -> asm21k_words_v6.tsv (make_tsv.py), asm21k_relocs_v6.tsv, asm21k_linked_v6.tsv,
#         tr_check_v6.tsv (tr_check.py)
#   3. negatives: each fixtures/reject_v6.tsv text alone in seg_pmco -> asm21k_reject_v6.tsv
# Then every table is compared byte for byte with the committed copy in fixtures/.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
BUILD=$(realpath "$1"); OUT=$2
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
[ -e "$OUT" ] && { echo "OUT_DIR exists: $OUT" >&2; exit 2; }
mkdir -p "$OUT"; OUT=$(realpath "$OUT")
case "$OUT" in "$(git -C "$HERE" rev-parse --show-toplevel)"*) echo "OUT_DIR inside the lab checkout" >&2; exit 2;; esac
mkdir -p "$OUT/src" "$OUT/w" "$OUT/f14" "$OUT/neg" "$OUT/adi/21k/etc"
cp "$FIX"/v6/*.asm "$OUT/src/"; chmod a-w "$OUT"/src/*
cp "$FIX/a8/a8_lab.ach" "$FIX/a8/a8_ret_sync.asm" "$OUT/w/"
cp "$FIX/f14_v6.asm" "$FIX/lab9000.ach" "$OUT/f14/"
tail -n +2 "$FIX/reject_v6.tsv" | cut -f2 > "$OUT/neg/texts.txt"
cat > "$OUT/run.sh" <<'RUN'
set -u; ulimit -c 0
B=/b/binutils; A=$B/asm/a21000; C=$B/cdump/cdump; L=$B/link/ld21k
cp $A /o/adi/21k/etc/a21000   # asm21k execs $ADI_DSP/21k/etc/a21000 (mp.c:360-378)
fail=0
cd /o/w
$A -adsp21060 -o a8_ret_sync.obj a8_ret_sync.asm > a8_ret_sync.log 2>&1 || { echo "stub failed"; exit 1; }
for s in /o/src/*.asm; do
  k=$(basename "$s" .asm); cp "$s" "$k.asm"
  ADI_DSP=/o/adi $B/app/asm21k -pp "$k.asm" > "$k.pp.log" 2>&1; rc=$?
  if [ $rc -ne 0 ] && ! { [ $rc -eq 134 ] && grep -aq 'double free' "$k.pp.log" && [ -s "$k.cpp" ]; }; then
    echo "$k asm21k-pp rc=$rc"; cat "$k.pp.log"; fail=1; continue; fi
  cp "$k.cpp" "$k.is"
  $A -adsp21060 -l -o "$k.obj" "$k.is" > "$k.asm.log" 2>&1 || { echo "$k a21000 FAILED"; cat "$k.asm.log"; fail=1; continue; }
  grep -aq Warning "$k.asm.log" && { echo "$k a21000 warning(s), recorded:"; grep -a Warning "$k.asm.log"; }
  $C "$k.obj" > "$k.cdump" 2>&1 || { echo "$k cdump FAILED"; fail=1; continue; }
  $L -a a8_lab.ach -o "$k.exe" "$k.obj" a8_ret_sync.obj > "$k.ld.log" 2>&1 || { echo "$k ld21k FAILED"; cat "$k.ld.log"; fail=1; continue; }
  echo "$k ok (asm21k-pp rc=$rc)"
done
cd /o/f14
$A -adsp21060 -l -o f14_v6.obj f14_v6.asm > f14_v6.log 2>&1 || { echo "f14 a21000 FAILED"; cat f14_v6.log; exit 1; }
grep -aq Warning f14_v6.log && { echo "f14 WARNING"; cat f14_v6.log; fail=1; }
$C f14_v6.obj > f14_v6.cdump 2>&1; $L -a lab9000.ach -o f14_v6.exe f14_v6.obj > f14_v6.ldlog 2>&1 || { echo "f14 link FAILED"; cat f14_v6.ldlog; exit 1; }
echo "f14_v6 ok"
cd /o/neg; : > raw.tsv
while IFS= read -r t; do
  printf '.SEGMENT/PM seg_pmco;\n%s\n.ENDSEG;\n' "$t" > neg.asm
  if $A -adsp21060 -l -o neg.obj neg.asm > neg.log 2>&1; then
    got=accept; w=$(grep -aE '^[0-9a-f]{6}  [0-9a-f]{12}' neg.lst | awk '{print $2}'); [ -n "$w" ] || w=-
  else got=reject; w=-; fi
  nw=$(grep -ac '^%asm21000 - neg.asm, line [0-9]*: Warning' neg.log)
  msg=$(grep -av -e '^%asm21000 - Completed' -e '^ *At line' neg.log | tr '\t\n' '  ' | sed 's/  */ /g; s/^ //; s/ $//')
  printf '%s\t%s\t%s\t%s\n' "$got" "$nw" "$w" "${msg:--}" >> raw.tsv
  rm -f neg.obj neg.lst
done < texts.txt
exit $fail
RUN
docker run --rm --network none --user "$(id -u):$(id -g)" \
  -v "$BUILD:/b:ro" -v "$OUT:/o" sharc-lab-g21k-multilib:1 bash /o/run.sh | tee "$OUT/run.log"
rc=0
python3 -I "$HERE/v6_tsv.py" "$OUT/src" "$OUT/w" "$OUT/v6_words.tsv" "$OUT/v6_check.tsv" || rc=1
python3 -I "$HERE/make_tsv.py" "$OUT/f14" "$OUT/f14" "$OUT/f14/words.tsv" "$OUT/f14/relocs.tsv"
python3 -I "$HERE/link_tsv.py" "$OUT/f14/words.tsv" "$OUT/f14" 0x9000 "$OUT/f14/linked9000.tsv"
cp "$OUT/f14/words.tsv" "$OUT/asm21k_words_v6.tsv"
cp "$OUT/f14/relocs.tsv" "$OUT/asm21k_relocs_v6.tsv"
cp "$OUT/f14/linked9000.tsv" "$OUT/asm21k_linked_v6.tsv"
python3 -I "$HERE/tr_check.py" "$OUT/f14/words.tsv" "$OUT/f14/linked9000.tsv" "$OUT/f14/relocs.tsv" "$OUT/f14" > "$OUT/tr_check_v6.tsv"
python3 -I "$HERE/v4_reject.py" "$FIX/reject_v6.tsv" "$OUT/neg/raw.tsv" "$OUT/asm21k_reject_v6.tsv"
awk -F'\t' 'NR>1 && $6!="agree"{bad++} END{print "tr_check_v6 non-agree rows: " bad+0; exit bad>0}' "$OUT/tr_check_v6.tsv" || rc=1
for t in v6_words.tsv v6_check.tsv asm21k_words_v6.tsv asm21k_relocs_v6.tsv asm21k_linked_v6.tsv tr_check_v6.tsv asm21k_reject_v6.tsv; do
  if [ -e "$FIX/$t" ]; then cmp -s "$OUT/$t" "$FIX/$t" && echo "same: $t" || { echo "DIFFERS: $t"; rc=1; }
  else echo "new (not committed yet): $t"; fi
done
exit $rc
