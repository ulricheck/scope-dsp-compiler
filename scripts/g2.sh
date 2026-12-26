#!/usr/bin/env bash
# G2 acceptance: clean Debug and Release trees, GCC 13, all lanes present.
set -euo pipefail
export CC="${CC:-/usr/bin/gcc-13}"
export CXX="${CXX:-/usr/bin/g++-13}"
cd "$(dirname "$0")/.."
j=${LAB_JOBS:-4}
[[ $j =~ ^[1-9][0-9]*$ ]] || exit 2
expected=(contract vectors decoder.valid decoder.invalid machine.product machine.alias
          machine.errors oracle.exact oracle.repeat integration.selftest integration.tsv
          integration.review integration.protocol integration.g2 integration.alias
          integration.negative)
for cfg in Debug Release; do
  dir=build-g2-${cfg,,}
  [[ $cfg = Release ]] && dir=build-release
  rm -rf "$dir"
  cmake -S . -B "$dir" -DCMAKE_BUILD_TYPE=$cfg >/dev/null
  grep -q 'CMAKE_CXX_COMPILER:FILEPATH=.*g++-1[3-9]' "$dir/CMakeCache.txt" || { echo "not GCC 13+"; exit 1; }
  cmake --build "$dir" --parallel "$j" >/dev/null
  listed=$(ctest --test-dir "$dir" -N)
  for t in "${expected[@]}"; do
    grep -qE "Test +#[0-9]+: $t\$" <<<"$listed" || { echo "MISSING ctest $t in $cfg"; exit 1; }
  done
  echo "== $cfg ($dir): $(grep -c 'Test *#' <<<"$listed") tests listed"
  ctest --test-dir "$dir" --output-on-failure --parallel "$j"
done
