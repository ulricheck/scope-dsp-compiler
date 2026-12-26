#!/usr/bin/env bash
# SHARC Lab g21k research: secondary target, build g21k cc1 (GCC 2.3.3-based, target 21k).
# Original lab script (2026-12-26).
# usage: build_gcc.sh SRC_CLONE OUT_DIR
# Route: i386 Debian 12 container (Dockerfile.gcc), --network none, make -j1 (the old Makefile
# races on generated insn-*.h). Two compatibility edits to gcc/g21k/c-parse.in for bison 3.8 are
# applied by sed to the copy in OUT_DIR only (see BUILD.md "Compiler patches C1, C2").
set -euo pipefail
PIN=4a1ac30113973f051941b1b6a4645f8eb1622011
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(cd "$1" && pwd); OUT=$2
[[ $(git -C "$SRC" rev-parse HEAD) == "$PIN" ]] || { echo "SRC not at $PIN" >&2; exit 1; }
case "$OUT" in */sharc-lab/*|*/sharc-lab-workers/*) echo "OUT must be outside lab checkouts" >&2; exit 1;; esac
rm -rf "$OUT"; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
git -C "$SRC" archive --format=tar "$PIN" gcc | tar -x -C "$OUT"
P=$OUT/gcc/g21k/c-parse.in
# C1: bison 3 requires a type on $$ in mid-rule actions (4 sites: start_struct x2, start_enum x2)
sed -i 's/\$\$ = start_struct/$<ttype>$ = start_struct/; s/\$\$ = start_enum/$<ttype>$ = start_enum/' "$P"
# C2: bison 3 no longer defines YYLEX (2 sites)
sed -i 's/yychar = YYLEX;/yychar = yylex ();/' "$P"
[[ $(grep -cE 'ttype>\$ = start_(struct|enum)' "$P") == 4 && $(grep -c 'yychar = yylex ();' "$P") == 2 ]] || { echo "patch sites changed" >&2; exit 1; }
IMG=sharc-lab-g21k-gcc:1
docker image inspect "$IMG" >/dev/null 2>&1 || docker build -q -t "$IMG" -f "$HERE/Dockerfile.gcc" "$HERE"
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$OUT:/work" -w /work/gcc/g21k "$IMG" sh -c \
  "./configure --target=21k --host=i686-unknown-linux >../../configure.log 2>&1 && make -j1 CC='gcc -std=gnu89 -fcommon -w' cc1 >../../make-cc1.log 2>&1"
docker run --rm --network none "$IMG" cat /pkg-versions.txt > "$OUT/pkg-versions.txt"
[[ -x $OUT/gcc/g21k/cc1 ]] && echo "build ok: cc1 at $OUT/gcc/g21k/cc1"
