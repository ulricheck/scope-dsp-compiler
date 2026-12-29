#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-29): D-040 probe-ext (include/lab/PROBE-EXT.md P1-P5),
# asm21k OBS encodings.
# usage: assemble_probe_ext.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (as reloc_table.sh); OUT_DIR fresh, outside the lab checkout
# 1. gen_probe_ext.py --check: the committed fixtures/probe_ext/*.s are exactly the generated set;
# 2. reloc_table.sh on fixtures/probe_ext/*.s with the G4 stub fixtures/reloc/link (seg_sync at
#    0x9000, _out0 = 0xC010, ret_sync = 0x8192); asm21k -pp, a21000 -adsp21060 -l, ld21k;
# 3. probe_ext.py (TR-only field decode, tr_check.py word, departures table);
# then compares each table byte for byte with fixtures/probe_ext_<name>.tsv (name = status,
# words, relocs, symbols, linked, fields, departures).
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
python3 -B -I "$HERE/gen_probe_ext.py" --check "$FIX/probe_ext"
"$HERE/reloc_table.sh" "$1" "$FIX/probe_ext" "$2" "$FIX/reloc/link"
for t in status words relocs symbols linked; do mv "$2/reloc_$t.tsv" "$2/probe_ext_$t.tsv"; done
python3 -B -I "$HERE/probe_ext.py" "$2/probe_ext_words.tsv" "$2/probe_ext_linked.tsv" "$2/probe_ext_status.tsv" \
  "$FIX/probe_ext" "$2/probe_ext_fields.tsv" "$2/probe_ext_departures.tsv"
rc=0
for t in status words relocs symbols linked fields departures; do
  if [ -e "$FIX/probe_ext_$t.tsv" ]; then
    cmp -s "$2/probe_ext_$t.tsv" "$FIX/probe_ext_$t.tsv" && echo "same: probe_ext_$t.tsv" || { echo "DIFFERS: probe_ext_$t.tsv"; rc=1; }
  else echo "new (not committed yet): probe_ext_$t.tsv"; fi
done
exit $rc
