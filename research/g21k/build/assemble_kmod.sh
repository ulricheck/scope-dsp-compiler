#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-28): asm21k relocation tables of the sharc-kc --module
# outputs (G4p, MODULE-PACKAGING.md s.5/s.6). The sources stay in the llvm lane folder
# (experimental/llvm-sharc/expected/module/*.s, read only, copied into OUT_DIR only).
# usage: assemble_kmod.sh BUILD_DIR OUT_DIR
# Runs reloc_table.sh with fixtures/reloc_kmod_link (original stub: ret_sync 0x8192,
# input<i> 0xC000 + 2i, _out<j> 0xC010 + 2j, _priv 0xC020; seg_sync at 0x9000) and compares
# each table byte for byte with fixtures/reloc_kmod_<name>.tsv.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BUILD_DIR OUT_DIR" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); FIX=$(realpath "$HERE/../fixtures")
ROOT=$(git -C "$HERE" rev-parse --show-toplevel)
"$HERE/reloc_table.sh" "$1" "$ROOT/experimental/llvm-sharc/expected/module" "$2" "$FIX/reloc_kmod_link"
rc=0
for t in status words relocs symbols linked; do
  if [ -e "$FIX/reloc_kmod_$t.tsv" ]; then
    cmp -s "$2/reloc_$t.tsv" "$FIX/reloc_kmod_$t.tsv" && echo "same: reloc_kmod_$t.tsv" || { echo "DIFFERS: reloc_kmod_$t.tsv"; rc=1; }
  else echo "new (not committed yet): reloc_kmod_$t.tsv"; fi
done
exit $rc
