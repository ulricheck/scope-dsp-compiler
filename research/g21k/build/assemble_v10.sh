#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-28): contract v0.10 (D-030, shifter) with route 2.
# usage: assemble_v10.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (binutils/app/asm21k, asm/a21000, cdump/cdump, link/ld21k)
#   OUT_DIR    fresh directory outside the lab checkout
# Steps (one --network none container, then host Python with -I):
#   1. kernels: fixtures/v10/K.asm (verbatim V10-KERNELS.md listings)
#        asm21k -pp K.asm -> K.cpp (rc 134 "double free" tolerated if K.cpp exists, as A8)
#        a21000 -adsp21060 -l K.is; cdump; ld21k -a a8_lab.ach K.obj a8_ret_sync.obj
#      a21000 warnings are recorded (v10_check.tsv asm_warnings), not fatal
#      -> v10_words.tsv, v10_check.tsv (v10_tsv.py)
#   2. corpus: fixtures/f16_v10.asm -> a21000 -l, cdump, ld21k -a lab9000.ach
#      -> asm21k_words_v10.tsv (make_tsv.py), asm21k_relocs_v10.tsv, asm21k_linked_v10.tsv,
#         tr_check_v10.tsv (tr_check.py --v10: the TR Table B-6 / Type 6 reading plus the v0.9
#         same-DAG rule), shiftop_v10.tsv (v10_shiftop.py); f16_v10.asm must equal gen_v10_corpus.py output
#   3. negatives: each fixtures/reject_v10.tsv text in seg_pmco followed by `neg_end: NOP;`,
#      assembled (a21000 killed after 20 s -> got=hang) and, if it assembles, linked with
#      lab9000.ach -> asm21k_reject_v10.tsv (v10_reject.py = v7_reject.py with tr_check.V10)
# Then every table is compared byte for byte with the committed copy in fixtures/.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
BUILD=$(realpath "$1"); OUT=$2
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
[ -e "$OUT" ] && { echo "OUT_DIR exists: $OUT" >&2; exit 2; }
mkdir -p "$OUT"; OUT=$(realpath "$OUT")
case "$OUT" in "$(git -C "$HERE" rev-parse --show-toplevel)"*) echo "OUT_DIR inside the lab checkout" >&2; exit 2;; esac
python3 -I "$HERE/gen_v10_corpus.py" "$OUT/gen_f16_v10.asm" > /dev/null
cmp -s "$OUT/gen_f16_v10.asm" "$FIX/f16_v10.asm" || { echo "f16_v10.asm differs from gen_v10_corpus.py output" >&2; exit 1; }
mkdir -p "$OUT/src" "$OUT/w" "$OUT/f16" "$OUT/neg" "$OUT/adi/21k/etc"
cp "$FIX"/v10/*.asm "$OUT/src/"; chmod a-w "$OUT"/src/*
cp "$FIX/a8/a8_lab.ach" "$FIX/a8/a8_ret_sync.asm" "$OUT/w/"
cp "$FIX/f16_v10.asm" "$FIX/lab9000.ach" "$OUT/f16/"
tail -n +2 "$FIX/reject_v10.tsv" | cut -f2 > "$OUT/neg/texts.txt"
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
cd /o/f16
$A -adsp21060 -l -o f16_v10.obj f16_v10.asm > f16_v10.log 2>&1 || { echo "f16 a21000 FAILED"; cat f16_v10.log; exit 1; }
grep -aq Warning f16_v10.log && { echo "f16 WARNING"; cat f16_v10.log; fail=1; }
$C f16_v10.obj > f16_v10.cdump 2>&1; $L -a lab9000.ach -o f16_v10.exe f16_v10.obj > f16_v10.ldlog 2>&1 || { echo "f16 link FAILED"; cat f16_v10.ldlog; exit 1; }
echo "f16_v10 ok"
cd /o/neg; : > raw.tsv; mkdir -p exe; n=0
while IFS= read -r t; do
  n=$((n+1)); printf '.SEGMENT/PM seg_pmco;\n%s\nneg_end: NOP;\n.ENDSEG;\n' "$t" > neg.asm
  link=-
  timeout 20 $A -adsp21060 -l -o neg.obj neg.asm > neg.log 2>&1; arc=$?
  if [ $arc -eq 124 ]; then got=hang; w=-
  elif [ $arc -eq 0 ]; then
    got=accept; w=$(grep -aE '^[0-9a-f]{6}  [0-9a-f]{12}' neg.lst | head -1 | awk '{print $2}'); [ -n "$w" ] || w=-
    if $L -a /o/f16/lab9000.ach -o neg.exe neg.obj > neg.ldlog 2>&1; then link=ok; cp neg.exe "exe/$(printf %03d $n).exe"; else link=fail; fi
  else got=reject; w=-; fi
  nw=$(grep -ac '^%asm21000 - neg.asm, line [0-9]*: Warning' neg.log)
  msg=$(grep -av -e '^%asm21000 - Completed' -e '^ *At line' neg.log | tr '\t\n' '  ' | sed 's/  */ /g; s/^ //; s/ $//')
  [ $got = hang ] && msg="$(head -c 100 neg.log | tr '\t\n' '  ' | sed 's/  */ /g; s/ $//') [a21000 killed after 20 s, error output repeating]"
  printf '%s\t%s\t%s\t%s\t%s\n' "$got" "$nw" "$w" "${msg:--}" "$link" >> raw.tsv
  rm -f neg.obj neg.lst neg.exe
done < texts.txt
exit $fail
RUN
docker run --rm --network none --user "$(id -u):$(id -g)" \
  -v "$BUILD:/b:ro" -v "$OUT:/o" sharc-lab-g21k-multilib:1 bash /o/run.sh | tee "$OUT/run.log"
rc=0
python3 -I "$HERE/v10_tsv.py" "$OUT/src" "$OUT/w" "$OUT/v10_words.tsv" "$OUT/v10_check.tsv" || rc=1
python3 -I "$HERE/make_tsv.py" "$OUT/f16" "$OUT/f16" "$OUT/f16/words.tsv" "$OUT/f16/relocs.tsv"
python3 -I "$HERE/link_tsv.py" "$OUT/f16/words.tsv" "$OUT/f16" 0x9000 "$OUT/f16/linked9000.tsv"
cp "$OUT/f16/words.tsv" "$OUT/asm21k_words_v10.tsv"
cp "$OUT/f16/relocs.tsv" "$OUT/asm21k_relocs_v10.tsv"
cp "$OUT/f16/linked9000.tsv" "$OUT/asm21k_linked_v10.tsv"
python3 -I "$HERE/tr_check.py" "$OUT/f16/words.tsv" "$OUT/f16/linked9000.tsv" "$OUT/f16/relocs.tsv" "$OUT/f16" --v10 > "$OUT/tr_check_v10.tsv"
python3 -I "$HERE/v10_reject.py" "$FIX/reject_v10.tsv" "$OUT/neg" "$OUT/asm21k_reject_v10.tsv"
python3 -I "$HERE/v10_shiftop.py" "$FIX/f16_v10.asm" "$OUT/asm21k_linked_v10.tsv" "$OUT/shiftop_v10.tsv" || rc=1
awk -F'\t' 'NR>1 && $6!="agree"{bad++} END{print "tr_check_v10 non-agree rows: " bad+0; exit bad>0}' "$OUT/tr_check_v10.tsv" || rc=1
for t in v10_words.tsv v10_check.tsv asm21k_words_v10.tsv asm21k_relocs_v10.tsv asm21k_linked_v10.tsv tr_check_v10.tsv asm21k_reject_v10.tsv shiftop_v10.tsv; do
  if [ -e "$FIX/$t" ]; then cmp -s "$OUT/$t" "$FIX/$t" && echo "same: $t" || { echo "DIFFERS: $t"; rc=1; }
  else echo "new (not committed yet): $t"; fi
done
exit $rc
