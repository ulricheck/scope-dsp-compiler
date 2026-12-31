#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-31): D-053 contract v0.17 MODE1 forms (include/lab/DOMAIN_V17.md s.1),
# asm21k OBS words for MODE1 = DM(<addr32>), BIT SET/CLR MODE1 <data32>, the v0.11 store and refusal fixtures.
# usage: assemble_v17mode1.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (as reloc_table.sh); OUT_DIR fresh, outside the lab checkout
# 1. gen_v17mode1.py --check: the committed fixtures/v17mode1/*.s are the generated set (one line each);
# 2. reloc_table.sh on fixtures/v17mode1/*.s (one --network none container; no link: no symbols);
# 3. v17mode1_tsv.py -> OUT_DIR/v17_mode1_words.tsv, compared byte for byte with fixtures/v17_mode1_words.tsv.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
python3 -B -I "$HERE/gen_v17mode1.py" --check "$FIX/v17mode1"
"$HERE/reloc_table.sh" "$1" "$FIX/v17mode1" "$2"
python3 -B -I "$HERE/v17mode1_tsv.py" "$2" "$2/v17_mode1_words.tsv"
if [ -e "$FIX/v17_mode1_words.tsv" ]; then
  cmp -s "$2/v17_mode1_words.tsv" "$FIX/v17_mode1_words.tsv" && echo "same: v17_mode1_words.tsv" || { echo "DIFFERS: v17_mode1_words.tsv"; exit 1; }
else echo "new (not committed yet): v17_mode1_words.tsv"; fi
