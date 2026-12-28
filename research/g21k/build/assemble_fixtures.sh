#!/usr/bin/env bash
# SHARC Lab g21k research: assemble the original synthetic fixtures with a built a21000.
# Original lab script (2026-12-26).
#
# usage: assemble_fixtures.sh ROUTE BUILD_DIR OUT_DIR [FIX_DIR]
#   ROUTE      m32 | legacy (run inside the route's container, --network none) | native (host)
#   BUILD_DIR  output of build.sh for that route (mounted read-only)
#   OUT_DIR    fresh results directory outside lab checkouts
# Produces OUT_DIR/{*.obj,*.lst,*.cdump,*.exe,reject.out,words.tsv,relocs.tsv,linked9000.tsv}.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROUTE=$1; B=$(cd "$2" && pwd); OUT=$3; FIX=$(cd "${4:-$HERE/../fixtures}" && pwd)
case "$OUT" in */sharc-lab/*|*/sharc-lab-workers/*) echo "OUT must be outside lab checkouts" >&2; exit 1;; esac
rm -rf "$OUT"; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
# f12_v4.asm, f13_v5.asm, f14_v6.asm, f15_v7.asm, f15_v8.asm, f16_v9.asm and f16_v10.asm (contract v0.4-v0.10 corpora) have their own tables (assemble_v4.sh .. assemble_v10.sh).
for f in "$FIX"/*.asm; do case $f in *_v4.asm|*_v5.asm|*_v6.asm|*_v7.asm|*_v8.asm|*_v9.asm|*_v10.asm) ;; *) cp "$f" "$OUT"/ ;; esac; done
cp "$FIX"/reject.tsv "$FIX"/lab9000.ach "$OUT"/
cat > "$OUT/run.sh" <<'IN'
#!/bin/sh
# runs inside the container (or on the host for route native); cwd = results dir
set -u
A=$1/binutils/asm/a21000; C=$1/binutils/cdump/cdump; L=$1/binutils/link/ld21k
for f in f*.asm; do
  s=${f%.asm}
  "$A" -adsp21060 -l -o "$s.obj" "$f" > "$s.log" 2>&1 || { echo "ASSEMBLY FAILED: $f"; cat "$s.log"; exit 1; }
  "$C" "$s.obj" > "$s.cdump" 2>&1
  if [ "${NO_LINK:-0}" = 0 ]; then "$L" -a lab9000.ach -o "$s.exe" "$s.obj" > "$s.ldlog" 2>&1 || { echo "LINK FAILED: $f"; cat "$s.ldlog"; exit 1; }; fi
  mkdir -p no21060 && cp "$f" no21060/ && ( cd no21060 && "$A" -l -o "$s.obj" "$f" > "$s.log" 2>&1; echo "$f rc=$?" >> ../no21060.out )
done
: > reject.out
tail -n +2 reject.tsv | while IFS="$(printf '\t')" read -r expect text reason; do
  printf '.SEGMENT/PM seg_pmco;\n%s\n.ENDSEG;\n' "$text" > neg.asm
  if "$A" -adsp21060 -l -o neg.obj neg.asm > neg.log 2>&1; then got=accept; w=$(grep -aE '^[0-9a-f]{6}  [0-9a-f]{12}' neg.lst | awk '{print $2}'); else got=reject; w=-; fi
  msg=$(grep -aE 'Error|Warning|[Ii]llegal|error' neg.log | grep -av Completed | head -2 | tr '\t\n' '  ' | sed 's/  */ /g')
  printf '%s\t%s\t%s\t%s\t%s\n' "$expect" "$got" "$w" "$text" "$msg" >> reject.out
  rm -f neg.obj neg.lst neg.log
done
rm -f neg.asm
IN
chmod +x "$OUT/run.sh"
U="$(id -u):$(id -g)"
case "$ROUTE" in
  m32)    docker run --rm --network none --user "$U" -v "$B:/b:ro" -v "$OUT:/o" -w /o sharc-lab-g21k-multilib:1 ./run.sh /b ;;
  legacy) docker run --rm --network none --user "$U" -v "$B:/b:ro" -v "$OUT:/o" -w /o sharc-lab-g21k-i386:1 ./run.sh /b ;;
  native) ( cd "$OUT" && NO_LINK=1 ./run.sh "$B" ) ;;   # ld21k is not LP64-safe (BUILD.md)
  *) echo "unknown route" >&2; exit 2 ;;
esac
python3 -I "$HERE/make_tsv.py" "$OUT" "$OUT" "$OUT/words.tsv" "$OUT/relocs.tsv"
[[ $ROUTE == native ]] || python3 -I "$HERE/link_tsv.py" "$OUT/words.tsv" "$OUT" 0x9000 "$OUT/linked9000.tsv"
bad=$(awk -F'\t' '$1!=$2' "$OUT/reject.out" | wc -l)
echo "reject cases: $(wc -l < "$OUT/reject.out") expectation mismatches: $bad"
[[ $bad == 0 ]]
