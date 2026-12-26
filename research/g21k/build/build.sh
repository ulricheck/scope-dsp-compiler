#!/usr/bin/env bash
# SHARC Lab g21k research: reproducible build of the g21k binutils (asm, cdump, link, ldr, app).
# Original lab script (2026-12-26).
#
# usage: build.sh SRC_CLONE OUT_DIR [m32|native|legacy]
#   SRC_CLONE  a clone of https://github.com/sergev/g21k (checked: HEAD must be the pinned commit)
#   OUT_DIR    fresh build tree, created outside every lab checkout; SRC_CLONE is never modified
#   route m32 (default, recommended): Ubuntu 24.04 container, gcc-13 -m32, no source patches
#   route native (experimental):      host /usr/bin/gcc-13, LP64, mechanical rewrite (lp64_rewrite.py)
#   route legacy:                     i386 Debian 12 container, native 32-bit gcc-12, no source patches
# Container builds run with --network none as the calling uid. LAB_JOBS sets make -j (default 2).
set -euo pipefail
PIN=4a1ac30113973f051941b1b6a4645f8eb1622011
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(cd "$1" && pwd); OUT=$2; ROUTE=${3:-m32}
J=${LAB_JOBS:-2}; [[ $J =~ ^[1-9][0-9]*$ ]] || { echo "bad LAB_JOBS" >&2; exit 2; }
head=$(git -C "$SRC" rev-parse HEAD)
[[ $head == "$PIN" ]] || { echo "SRC HEAD $head != pinned $PIN" >&2; exit 1; }
[[ -z $(git -C "$SRC" status --porcelain) ]] || { echo "SRC clone is dirty" >&2; exit 1; }
case "$OUT" in "$HERE"*|*/sharc-lab/*|*/sharc-lab-workers/*) echo "OUT must be outside lab checkouts" >&2; exit 1;; esac
rm -rf "$OUT"; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
git -C "$SRC" archive --format=tar "$PIN" binutils | tar -x -C "$OUT"
U="$(id -u):$(id -g)"
case "$ROUTE" in
  m32)
    IMG=sharc-lab-g21k-multilib:1
    docker image inspect "$IMG" >/dev/null 2>&1 || docker build -q -t "$IMG" -f "$HERE/Dockerfile.multilib" "$HERE"
    docker run --rm --network none --user "$U" -v "$OUT:/work" -w /work/binutils "$IMG" sh -c \
      "CC='gcc-13 -m32' ./configure --with-adidsp=/opt/adi >../configure.log 2>&1 && make -j$J CC='gcc-13 -m32' >../make.log 2>&1"
    docker run --rm --network none "$IMG" cat /pkg-versions.txt > "$OUT/pkg-versions.txt" ;;
  legacy)
    IMG=sharc-lab-g21k-i386:1
    docker image inspect "$IMG" >/dev/null 2>&1 || docker build -q -t "$IMG" -f "$HERE/Dockerfile.i386" "$HERE"
    docker run --rm --network none --user "$U" -v "$OUT:/work" -w /work/binutils "$IMG" sh -c \
      "CC=gcc ./configure --with-adidsp=/opt/adi >../configure.log 2>&1 && make -j$J CC=gcc >../make.log 2>&1"
    docker run --rm --network none "$IMG" cat /pkg-versions.txt > "$OUT/pkg-versions.txt" ;;
  native)
    CCN="/usr/bin/gcc-13 -no-pie -include $HERE/lp64_compat.h -Wpointer-to-int-cast -Wint-to-pointer-cast"
    ( cd "$OUT/binutils" && CC=/usr/bin/gcc-13 ./configure --with-adidsp=/opt/adi >../configure.log 2>&1 \
      && python3 -I "$HERE/lp64_rewrite.py" . > ../rewrite.log \
      && make -j"$J" CC="$CCN" >../make.log 2>&1 )
    if grep -qE 'warning: .*\[-W(pointer-to-int-cast|int-to-pointer-cast|int-conversion)\]' "$OUT/make.log"; then
      echo "native: pointer/int conversion warnings remain, see $OUT/make.log" >&2; exit 1; fi ;;
  *) echo "unknown route $ROUTE" >&2; exit 2 ;;
esac
for b in asm/a21000 cdump/cdump cdump/coffdump link/ld21k ldr/mem21k app/asm21k; do  # ld21k is built but NOT valid on route native
  [[ -x $OUT/binutils/$b ]] || { echo "missing $b (see $OUT/make.log)" >&2; exit 1; }
done
echo "$ROUTE $PIN" > "$OUT/route.txt"
echo "build ok: route=$ROUTE out=$OUT"
