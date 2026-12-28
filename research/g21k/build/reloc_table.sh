#!/usr/bin/env bash
# SHARC Lab g21k lane (original, 2026-12-28): G4 relocation reference table from asm21k objects.
# usage: reloc_table.sh BUILD_DIR SRC_DIR OUT_DIR [LINK_DIR]
#   BUILD_DIR  route-2 build (binutils/app/asm21k, asm/a21000, cdump/cdump, link/ld21k), read only
#   SRC_DIR    directory of *.s files (lab fixtures or sharc-kc --module output), read only
#   OUT_DIR    fresh directory outside the lab checkout
#   LINK_DIR   optional: one *.ach and *.asm stubs; every assembled object is linked with them
# Per K.s (one --network none container, sharc-lab-g21k-multilib:1, no pull):
#   1. asm21k -pp K.s -> K.cpp (g21k's preprocessor strips /* */; rc 134 "double free" at exit
#      tolerated if K.cpp exists, BUILD.md), K.is = K.cpp
#   2. timeout 20 a21000 -adsp21060 -l -o K.obj K.is   (killed -> hang)
#      cdump K.obj -> K.cdump (g21k's dump, used only as a cross-check of our reader)
#   3. if LINK_DIR: ld21k -a LINK.ach -o K.exe K.obj STUB.obj...
# Then on the host (python3 -I build/reloc_coff.py, our own COFF reader):
#   OUT_DIR/reloc_words.tsv, reloc_relocs.tsv, reloc_status.tsv (+ reloc_linked.tsv with LINK_DIR)
# Column layout: build/reloc_coff.py docstring and REPORT.md "G4 relocation reference".
set -euo pipefail
[ $# -eq 3 ] || [ $# -eq 4 ] || { echo "usage: $0 BUILD_DIR SRC_DIR OUT_DIR [LINK_DIR]" >&2; exit 2; }
BUILD=$(realpath "$1"); SRC=$(realpath "$2"); OUT=$3; LINK=${4:-}
HERE=$(dirname "$(realpath "$0")")
[ -e "$OUT" ] && { echo "OUT_DIR exists: $OUT" >&2; exit 2; }
ls "$SRC"/*.s > /dev/null 2>&1 || { echo "no *.s in $SRC" >&2; exit 2; }
mkdir -p "$OUT"; OUT=$(realpath "$OUT")
case "$OUT" in "$(git -C "$HERE" rev-parse --show-toplevel)"*) echo "OUT_DIR inside the lab checkout" >&2; exit 2;; esac
mkdir -p "$OUT/src" "$OUT/w" "$OUT/link" "$OUT/adi/21k/etc"
cp "$SRC"/*.s "$OUT/src/"; chmod a-w "$OUT"/src/*
if [ -n "$LINK" ]; then
  LINK=$(realpath "$LINK")
  [ "$(ls "$LINK"/*.ach | wc -l)" -eq 1 ] || { echo "LINK_DIR needs exactly one .ach" >&2; exit 2; }
  cp "$LINK"/*.ach "$LINK"/*.asm "$OUT/link/"
fi
cat > "$OUT/run.sh" <<'RUN'
set -u; ulimit -c 0
B=/b/binutils; A=$B/asm/a21000; L=$B/link/ld21k; C=$B/cdump/cdump
cp $A /o/adi/21k/etc/a21000   # asm21k execs $ADI_DSP/21k/etc/a21000 (mp.c:360-378)
stubs=""
cd /o/link
if ls *.ach > /dev/null 2>&1; then
  ACH=/o/link/$(ls *.ach)
  for a in *.asm; do
    $A -adsp21060 -o "${a%.asm}.obj" "$a" > "${a%.asm}.log" 2>&1 || { echo "stub $a failed"; cat "${a%.asm}.log"; exit 1; }
    stubs="$stubs /o/link/${a%.asm}.obj"
  done
fi
cd /o/w; : > status.raw
for s in /o/src/*.s; do
  k=$(basename "$s" .s); cp "$s" "$k.s"
  ( ADI_DSP=/o/adi $B/app/asm21k -pp "$k.s" > "$k.pp.log" 2>&1; exit $? ) 2> /dev/null; rc=$?
  if [ $rc -ne 0 ] && ! { [ $rc -eq 134 ] && grep -aq 'double free' "$k.pp.log" && [ -s "$k.cpp" ]; }; then
    printf '%s\tpp-error\t-\t%s\t-\n' "$k" "asm21k -pp rc=$rc" >> status.raw; continue; fi
  cp "$k.cpp" "$k.is"
  timeout 20 $A -adsp21060 -l -o "$k.obj" "$k.is" > "$k.asm.log" 2>&1; arc=$?
  nw=$(grep -ac 'Warning' "$k.asm.log")
  msg=$(grep -av -e '^%asm21000 - Completed' -e '^ *At line' "$k.asm.log" | tr -d '\000' | tr '\t\n' '  ' | sed 's/  */ /g; s/^ //; s/ $//')
  if [ $arc -eq 124 ]; then st=hang; msg="$(head -c 100 "$k.asm.log" | tr '\t\n' '  ' | sed 's/  */ /g; s/ $//') [a21000 killed after 20 s]"
  elif [ $arc -eq 0 ] && [ -s "$k.obj" ]; then st=ok; $C "$k.obj" > "$k.cdump" 2>&1 || st=cdump-error
  else st=reject; rm -f "$k.obj"; fi
  link=-
  if [ $st = ok ] && [ -n "$stubs" ]; then
    if $L -a "$ACH" -o "$k.exe" "$k.obj" $stubs > "$k.ld.log" 2>&1; then link=ok
    else link="fail: $(tr -d '\000' < "$k.ld.log" | tr '\t\n' '  ' | sed 's/  */ /g; s/^ //; s/ $//')"; rm -f "$k.exe"; fi
  fi
  printf '%s\t%s\t%s\t%s\t%s\n' "$k" "$st" "$nw" "${msg:--}" "$link" >> status.raw
done
RUN
docker run --rm --network none --user "$(id -u):$(id -g)" \
  -v "$BUILD:/b:ro" -v "$OUT:/o" sharc-lab-g21k-multilib:1 bash /o/run.sh | tee "$OUT/run.log"
python3 -B -I "$HERE/reloc_coff.py" table "$OUT/w" "$OUT"
