#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-28): G4 relocation reference fixtures (D-031).
# usage: assemble_reloc.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (as reloc_table.sh); OUT_DIR fresh, outside the lab checkout
# Runs reloc_table.sh on fixtures/reloc/*.s with fixtures/reloc/link (original stub +
# .ach: seg_sync at 0x9000), then compares each table byte for byte with the committed
# copy fixtures/reloc_g4_<name>.tsv (name = status, words, relocs, symbols, linked).
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
"$HERE/reloc_table.sh" "$1" "$FIX/reloc" "$2" "$FIX/reloc/link"
rc=0
for t in status words relocs symbols linked; do
  if [ -e "$FIX/reloc_g4_$t.tsv" ]; then
    cmp -s "$2/reloc_$t.tsv" "$FIX/reloc_g4_$t.tsv" && echo "same: reloc_g4_$t.tsv" || { echo "DIFFERS: reloc_g4_$t.tsv"; rc=1; }
  else echo "new (not committed yet): reloc_g4_$t.tsv"; fi
done
exit $rc
