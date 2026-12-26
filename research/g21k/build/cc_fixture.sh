#!/usr/bin/env bash
# SHARC Lab g21k research: compile fixtures/cc/kernels.c with g21k cc1 -O2 and assemble with a21000.
# Original lab script (2026-12-26).  usage: cc_fixture.sh GCC_BUILD BINUTILS_LEGACY_BUILD OUT_DIR
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); G=$(cd "$1" && pwd); B=$(cd "$2" && pwd); OUT=$3
rm -rf "$OUT"; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
grep -v '^/\*' "$HERE/../fixtures/cc/kernels.c" > "$OUT/k.i"   # cc1 takes preprocessed C
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$G:/g:ro" -v "$B:/b:ro" -v "$OUT:/o" -w /o sharc-lab-g21k-gcc:1 sh -c \
  '/g/gcc/g21k/cc1 -quiet -O2 k.i -o kernels.s && /b/binutils/asm/a21000 -adsp21060 -l -o kernels.obj kernels.s'
{ printf 'addr\tword\tsrc_line\ttext\n'
  grep -aE '^[0-9a-f]{6}  [0-9a-f]{12} ' "$OUT/kernels.lst" | sed -E 's/^([0-9a-f]{6})  ([0-9a-f]{12}) +([0-9]+)  [[:space:]]*/\1\t\2\t\3\t/'; } > "$OUT/kernels_words.tsv"
python3 -I "$HERE/coff21k.py" "$OUT/kernels.obj" | cut -f3 > "$OUT/obj.words"
[[ $(tail -n +2 "$OUT/kernels_words.tsv" | wc -l) == $(wc -l < "$OUT/obj.words") ]] && echo "cc fixture ok: $(wc -l < "$OUT/obj.words") words"
