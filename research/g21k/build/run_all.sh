#!/usr/bin/env bash
# SHARC Lab g21k research: reproduce every committed result from a clean clone.
# Original lab script (2026-12-26).
# usage: run_all.sh SRC_CLONE OUT_ROOT LAB_REPO [CASES_V2_COMMIT]
#   LAB_REPO        a sharc-lab checkout (read-only: decoder/cases.tsv, integration/*.tsv)
#   CASES_V2_COMMIT commit of LAB_REPO whose decoder/cases_v2.tsv is compared (default 590ac4f)
# Exits non-zero if any regenerated table differs from research/g21k/fixtures/.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); FIX=$HERE/../fixtures
SRC=$1; O=$2; REPO=$(cd "$3" && pwd); V2=${4:-590ac4f}
mkdir -p "$O"; O=$(cd "$O" && pwd)
for r in m32 legacy native; do
  "$HERE/build.sh" "$SRC" "$O/build-$r" "$r"
  "$HERE/smoke.sh" "$O/build-$r" "$r"
  "$HERE/assemble_fixtures.sh" "$r" "$O/build-$r" "$O/out-$r"
done
python3 -I "$HERE/compare_routes.py" "$O/out-m32" "$O/out-legacy"
python3 -I "$HERE/compare_routes.py" "$O/out-m32" "$O/out-native"
rm -rf "$O/lanefix"; mkdir -p "$O/lanefix"
git -C "$REPO" show "$V2:decoder/cases_v2.tsv" > "$O/lanefix/cases_v2@$V2.tsv"
python3 -I "$HERE/lane_rows_asm.py" "$O/lanefix/cases_v2@$V2.tsv" "$O/lanefix/f99_cases_v2.asm"
cp "$FIX/reject.tsv" "$FIX/lab9000.ach" "$O/lanefix/"
"$HERE/assemble_fixtures.sh" m32 "$O/build-m32" "$O/out-lane" "$O/lanefix"
python3 -I "$HERE/tr_check.py" "$O/out-m32/words.tsv" "$O/out-m32/linked9000.tsv" "$O/out-m32/relocs.tsv" "$FIX" > "$O/tr_check.tsv"
python3 -I "$HERE/compare_lanes.py" "$O/out-m32/words.tsv" "$O/out-m32/linked9000.tsv" "$REPO" \
  "$O/lanefix/cases_v2@$V2.tsv" "$O/out-lane/words.tsv" > "$O/lane_compare.tsv"
(printf 'expect\tgot\tword\ttext\tmessage\n'; cat "$O/out-m32/reject.out") > "$O/reject.tsv"
"$HERE/build_gcc.sh" "$SRC" "$O/build-gcc"
"$HERE/cc_fixture.sh" "$O/build-gcc" "$O/build-legacy" "$O/out-cc"
rc=0
chk() { cmp -s "$1" "$2" && echo "same: $(basename "$2")" || { echo "DIFFERS: $2"; rc=1; }; }
chk "$O/out-m32/words.tsv" "$FIX/asm21k_words.tsv"
chk "$O/out-m32/relocs.tsv" "$FIX/asm21k_relocs.tsv"
chk "$O/out-m32/linked9000.tsv" "$FIX/asm21k_linked9000.tsv"
chk "$O/reject.tsv" "$FIX/asm21k_reject.tsv"
chk "$O/tr_check.tsv" "$FIX/tr_check.tsv"
chk "$O/lane_compare.tsv" "$FIX/lane_compare.tsv"
chk "$O/out-cc/kernels.s" "$FIX/cc/kernels.s"
chk "$O/out-cc/kernels_words.tsv" "$FIX/cc/kernels_words.tsv"
rm -rf "$O/out-v4"; "$HERE/assemble_v4.sh" "$O/build-m32" "$O/out-v4" || { echo "DIFFERS: contract v0.4 tables (assemble_v4.sh)"; rc=1; }
rm -rf "$O/out-v5"; "$HERE/assemble_v5.sh" "$O/build-m32" "$O/out-v5" || { echo "DIFFERS: contract v0.5 tables (assemble_v5.sh)"; rc=1; }
rm -rf "$O/out-v6"; "$HERE/assemble_v6.sh" "$O/build-m32" "$O/out-v6" || { echo "DIFFERS: contract v0.6 tables (assemble_v6.sh)"; rc=1; }
rm -rf "$O/out-v7"; "$HERE/assemble_v7.sh" "$O/build-m32" "$O/out-v7" || { echo "DIFFERS: contract v0.7 tables (assemble_v7.sh)"; rc=1; }
rm -rf "$O/out-v8"; "$HERE/assemble_v8.sh" "$O/build-m32" "$O/out-v8" || { echo "DIFFERS: contract v0.8 tables (assemble_v8.sh)"; rc=1; }
rm -rf "$O/out-v9"; "$HERE/assemble_v9.sh" "$O/build-m32" "$O/out-v9" || { echo "DIFFERS: contract v0.9 tables (assemble_v9.sh)"; rc=1; }
rm -rf "$O/out-v10"; "$HERE/assemble_v10.sh" "$O/build-m32" "$O/out-v10" || { echo "DIFFERS: contract v0.10 tables (assemble_v10.sh)"; rc=1; }
rm -rf "$O/out-reloc"; "$HERE/assemble_reloc.sh" "$O/build-m32" "$O/out-reloc" || { echo "DIFFERS: G4 relocation tables (assemble_reloc.sh)"; rc=1; }
rm -rf "$O/out-kmod"; "$HERE/assemble_kmod.sh" "$O/build-m32" "$O/out-kmod" || { echo "DIFFERS: sharc-kc --module relocation tables (assemble_kmod.sh)"; rc=1; }
rm -rf "$O/out-v11"; "$HERE/assemble_v11.sh" "$O/build-m32" "$O/out-v11" || { echo "DIFFERS: contract v0.11 MODE1-store tables (assemble_v11.sh)"; rc=1; }
rm -rf "$O/out-probe-ext"; "$HERE/assemble_probe_ext.sh" "$O/build-m32" "$O/out-probe-ext" || { echo "DIFFERS: D-040 probe-ext tables (assemble_probe_ext.sh)"; rc=1; }
rm -rf "$O/out-probe-ext-irq"; "$HERE/assemble_probe_ext_irq.sh" "$O/build-m32" "$O/out-probe-ext-irq" || { echo "DIFFERS: D-045 probe-ext IRQ tables (assemble_probe_ext_irq.sh)"; rc=1; }
rm -rf "$O/out-v16sz"; "$HERE/assemble_v16sz.sh" "$O/build-m32" "$O/out-v16sz" || { echo "DIFFERS: D-051 SZ / NOT SZ table (assemble_v16sz.sh)"; rc=1; }
rm -rf "$O/out-v17mode1"; "$HERE/assemble_v17mode1.sh" "$O/build-m32" "$O/out-v17mode1" || { echo "DIFFERS: D-053 MODE1 table (assemble_v17mode1.sh)"; rc=1; }
exit $rc
