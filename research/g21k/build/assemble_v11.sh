#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-28): contract v0.11 (D-033) MODE1 stores, OBS encodings.
# usage: assemble_v11.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (as reloc_table.sh); OUT_DIR fresh, outside the lab checkout
# Runs reloc_table.sh on fixtures/v11/*.s (one probe per file, so a rejected spelling cannot hide
# another) with the G4 stub fixtures/reloc/link (seg_sync at 0x9000, _out0 = 0xC010), then
# v11_mode1.py (TR-only field decode of every word) and compares each table byte for byte with
# the committed copy fixtures/v11_mode1_<name>.tsv (name = status, words, relocs, symbols,
# linked, fields).
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
"$HERE/reloc_table.sh" "$1" "$FIX/v11" "$2" "$FIX/reloc/link"
for t in status words relocs symbols linked; do mv "$2/reloc_$t.tsv" "$2/v11_mode1_$t.tsv"; done
python3 -B -I "$HERE/v11_mode1.py" "$2/v11_mode1_words.tsv" "$2/v11_mode1_linked.tsv" "$2/v11_mode1_fields.tsv"
rc=0
for t in status words relocs symbols linked fields; do
  if [ -e "$FIX/v11_mode1_$t.tsv" ]; then
    cmp -s "$2/v11_mode1_$t.tsv" "$FIX/v11_mode1_$t.tsv" && echo "same: v11_mode1_$t.tsv" || { echo "DIFFERS: v11_mode1_$t.tsv"; rc=1; }
  else echo "new (not committed yet): v11_mode1_$t.tsv"; fi
done
exit $rc
