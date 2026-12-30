#!/usr/bin/env bash
# Installs the build dependencies of SHARC Lab, including sharc-kc
# (experimental/llvm-sharc), on Debian 13 (trixie).
#
#   bash scripts/install_deps_debian13.sh --dry-run   # show what would be installed
#   bash scripts/install_deps_debian13.sh             # install (asks for sudo, apt asks to confirm)
#
# The script only uses apt. It downloads nothing else, changes no other system
# state and does not start any service, audio or card access.
#
# Pinned versions: the gate is proven with GCC 13 and LLVM 18.1.3 (Ubuntu 24.04).
# Debian 13 ships other point releases. A build there must pass
# `bash scripts/test.sh` before its sharc-kc output is trusted.
#
# Test hooks: LAB_OS_RELEASE (default /etc/os-release) and LAB_APT_CACHE
# (default apt-cache) let the CTest run the dry run with a stub.
set -euo pipefail

dry=0
for a in "$@"; do
  case "$a" in
    --dry-run) dry=1 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown argument: $a" >&2; exit 2 ;;
  esac
done

os_release=${LAB_OS_RELEASE:-/etc/os-release}
apt_cache=${LAB_APT_CACHE:-apt-cache}

id=$(. "$os_release" && echo "${ID:-}")
ver=$(. "$os_release" && echo "${VERSION_ID:-}")
if [[ $id != debian || $ver != 13 ]]; then
  echo "this script is for Debian 13; found ID=$id VERSION_ID=$ver" >&2
  echo "(Ubuntu 24.04: see README.md section 1)" >&2
  exit 3
fi

available() { "$apt_cache" show "$1" >/dev/null 2>&1; }

# Required for the lab build and tests.
base=(build-essential cmake ninja-build git python3 python3-venv unzip)
# Required for sharc-kc. Without them CMake skips experimental/llvm-sharc.
# LLVM 18's CMake package needs the zstd and zlib headers (libzstd-dev was
# missing on the studio PC, 2026-12-30).
llvm=(llvm-18-dev clang-18 libzstd-dev zlib1g-dev)

pkgs=("${base[@]}")
missing=()
for p in "${base[@]}" "${llvm[@]}"; do
  available "$p" || missing+=("$p")
done
if ((${#missing[@]})); then
  echo "not available from the configured apt sources: ${missing[*]}" >&2
  echo "sharc-kc needs llvm-18-dev and clang-18; stopping without installing" >&2
  exit 4
fi
pkgs+=("${llvm[@]}")

# GCC 13 is the gate compiler. Use it if Debian offers it, otherwise the
# default GCC (14 on Debian 13), which the gate has not proven.
cc_note="CC=gcc-13 CXX=g++-13 (the gate compiler)"
if available g++-13; then
  pkgs+=(g++-13)
  cc_env="CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13"
else
  cc_env="CC=/usr/bin/gcc CXX=/usr/bin/g++"
  cc_note="g++-13 is not packaged; the default GCC is used (not proven by the gate)"
fi

echo "packages: ${pkgs[*]}"
echo "compiler: $cc_note"
if ((dry)); then
  echo "dry run: sudo apt-get install ${pkgs[*]}"
else
  sudo apt-get update
  sudo apt-get install "${pkgs[@]}"
  echo
  cmake --version | head -1
  /usr/lib/llvm-18/bin/llvm-config --version | sed 's/^/llvm /'
fi

cat <<EOF

next, in the checkout:
  $cc_env LAB_JOBS=8 bash scripts/test.sh
The CMake output should say "llvm-sharc: using LLVM 18...". The compiler is
then build/experimental/llvm-sharc/sharc-kc.
EOF
