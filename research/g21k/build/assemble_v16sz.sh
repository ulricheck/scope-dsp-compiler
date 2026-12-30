#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-30): D-051 SZ / NOT SZ (include/lab/DOMAIN_V16.md s.2),
# asm21k OBS words for the source lines of the assembler lane's V16_SZ_WORDS.tsv plus controls.
# usage: assemble_v16sz.sh BUILD_DIR OUT_DIR
#   BUILD_DIR  route-2 build (as reloc_table.sh); OUT_DIR fresh, outside the lab checkout
# 1. gen_v16sz.py --check: the committed fixtures/v16sz/*.s are the generated set (one line each);
# 2. reloc_table.sh on fixtures/v16sz/*.s (no link: every positive word is position-independent);
# 3. v16sz_tsv.py -> OUT_DIR/v16_sz_words.tsv, compared byte for byte with fixtures/v16_sz_words.tsv.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
python3 -B -I "$HERE/gen_v16sz.py" --check "$FIX/v16sz"
"$HERE/reloc_table.sh" "$1" "$FIX/v16sz" "$2"
python3 -B -I "$HERE/v16sz_tsv.py" "$2" "$2/v16_sz_words.tsv"
if [ -e "$FIX/v16_sz_words.tsv" ]; then
  cmp -s "$2/v16_sz_words.tsv" "$FIX/v16_sz_words.tsv" && echo "same: v16_sz_words.tsv" || { echo "DIFFERS: v16_sz_words.tsv"; exit 1; }
else echo "new (not committed yet): v16_sz_words.tsv"; fi
