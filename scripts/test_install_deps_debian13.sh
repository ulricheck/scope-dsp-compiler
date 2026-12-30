#!/usr/bin/env bash
# CTest scripts.install_deps_debian13.dryrun: runs the Debian 13 installer in
# --dry-run with a stub os-release and apt-cache. Installs nothing.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
run() { LAB_OS_RELEASE="$t/os" LAB_APT_CACHE="$t/apt" bash "$here/install_deps_debian13.sh" --dry-run; }
stub() { printf '#!/bin/sh\ncase "$2" in %s) exit 1;; esac\nexit 0\n' "$1" > "$t/apt"; chmod +x "$t/apt"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

printf 'ID=debian\nVERSION_ID="13"\n' > "$t/os"
stub none;  out=$(run) || fail "all available"
grep -q 'llvm-18-dev clang-18 libzstd-dev zlib1g-dev g++-13' <<<"$out" || fail "package list: $out"
grep -q 'CC=/usr/bin/gcc-13' <<<"$out" || fail "gcc-13 env"
stub 'g++-13'; out=$(run) || fail "no g++-13"
grep -q 'not proven by the gate' <<<"$out" || fail "default gcc note"
grep -q 'g++-13' <<<"$(grep '^packages' <<<"$out")" && fail "g++-13 listed"
stub 'clang-18'; rc=0; run >/dev/null 2>&1 || rc=$?; [[ $rc == 4 ]] || fail "missing clang-18 rc=$rc"
printf 'ID=ubuntu\nVERSION_ID="24.04"\n' > "$t/os"
stub none; rc=0; run >/dev/null 2>&1 || rc=$?; [[ $rc == 3 ]] || fail "ubuntu rc=$rc"
echo "PASS"
