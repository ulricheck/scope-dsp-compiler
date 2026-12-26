#!/usr/bin/env bash
set -euo pipefail

export CC="${CC:-/usr/bin/gcc-13}"
export CXX="${CXX:-/usr/bin/g++-13}"

cd "$(dirname "$0")/.."
j=${LAB_JOBS:-2}
[[ $j =~ ^[1-9][0-9]*$ ]] || exit 2
cmake -S . -B build -DCMAKE_BUILD_TYPE=Debug
cmake --build build --parallel "$j"
ctest --test-dir build --output-on-failure --parallel "$j"
