#!/usr/bin/env bash
# G3 acceptance: clean Debug and Release trees, GCC 13, G2 regression + G3 tests.
set -euo pipefail
export CC="${CC:-/usr/bin/gcc-13}"
export CXX="${CXX:-/usr/bin/g++-13}"
cd "$(dirname "$0")/.."
j=${LAB_JOBS:-4}
[[ $j =~ ^[1-9][0-9]*$ ]] || exit 2
expected=(contract vectors decoder.valid decoder.invalid machine.product machine.alias
          machine.errors oracle.exact oracle.repeat integration.selftest integration.tsv
          integration.review integration.protocol integration.g2 integration.alias
          integration.negative contract.v2 decoder.v2.valid decoder.v2.invalid
          decoder.v2.sweep machine.v2.ssfr machine.v2.memory machine.v2.branch machine.v2.kernel
          machine.v2.atomic oracle.v2.exact oracle.v2.repeat oracle.v2.rejected integration.v2.selftest
          integration.v2.tsv integration.v2.review integration.v2.kernel integration.v2.ssfr
          integration.v2.negative integration.v2.protocol mismatch.stimulus mismatch.discriminate
          mismatch.reject integration.g21k.v1 integration.g21k.v2)
for cfg in Debug Release; do
  dir=build-g3-${cfg,,}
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
