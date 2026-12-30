#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-30): D-045 probe-ext P1 IRQ stores (IMASK, IRPTL, IMASKP;
# include/lab/PROBE-EXT.md P1), asm21k OBS encodings.
# usage: assemble_probe_ext_irq.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (as reloc_table.sh); OUT_DIR fresh, outside the lab checkout
# 1. gen_probe_ext_irq.py --check: the committed fixtures/probe_ext_irq/*.s are the generated set;
# 2. reloc_table.sh on fixtures/probe_ext_irq/*.s with the G4 stub fixtures/reloc/link (_out0 = 0xC010);
# 3. threeway.py: object / cdump / listing word per PM word (must agree);
# 4. probe_ext.py (TR-only field decode, tr_check.py word, departures table);
# then compares each table byte for byte with fixtures/probe_ext_irq_<name>.tsv.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures"); P=probe_ext_irq
python3 -B -I "$HERE/gen_probe_ext_irq.py" --check "$FIX/$P"
"$HERE/reloc_table.sh" "$1" "$FIX/$P" "$2" "$FIX/reloc/link"
for t in status words relocs symbols linked; do mv "$2/reloc_$t.tsv" "$2/${P}_$t.tsv"; done
python3 -B -I "$HERE/threeway.py" "$2/w" "$2/${P}_status.tsv" "$2/${P}_threeway.tsv"
python3 -B -I "$HERE/probe_ext.py" "$2/${P}_words.tsv" "$2/${P}_linked.tsv" "$2/${P}_status.tsv" \
  "$FIX/$P" "$2/${P}_fields.tsv" "$2/${P}_departures.tsv"
rc=0
for t in status words relocs symbols linked threeway fields departures; do
  if [ -e "$FIX/${P}_$t.tsv" ]; then
    cmp -s "$2/${P}_$t.tsv" "$FIX/${P}_$t.tsv" && echo "same: ${P}_$t.tsv" || { echo "DIFFERS: ${P}_$t.tsv"; rc=1; }
  else echo "new (not committed yet): ${P}_$t.tsv"; fi
done
exit $rc
