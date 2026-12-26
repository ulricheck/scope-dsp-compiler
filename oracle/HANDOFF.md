# Oracle handoff (G1)

- Base commit: 1abe375 (branch lab/oracle)
- Paths changed: oracle/ only (CMakeLists.txt, f32exact.py, generate.py,
  make_rejected.py, rejected.json, REJECTED.md, validate_capture.py,
  make_capture_example.py, capture-example/*, tests/*, ORACLE.md, HANDOFF.md)
- Dependencies: none beyond Python 3.10+ stdlib.

## Commands

~~~bash
python3 oracle/generate.py --seed 21065 --count 1024 | sha256sum
python3 oracle/make_rejected.py --check
python3 oracle/make_capture_example.py --check
python3 oracle/validate_capture.py oracle/capture-example
LAB_JOBS=4 bash scripts/test.sh
rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
  && cmake --build build-release --parallel 4 && ctest --test-dir build-release --output-on-failure
~~~

## Results (TEST)

2026-12-26, Ubuntu 24.04, CMake root interpreter Python 3.11.15, GCC 13
(`CMAKE_CXX_COMPILER:FILEPATH=/usr/bin/g++-13` in both build/ and
build-release/CMakeCache.txt; build-release recreated from scratch).

- Debug (`LAB_JOBS=4 bash scripts/test.sh`, ./build): 5/5 passed
  (contract, vectors, oracle.exact, oracle.repeat, oracle.capture).
- Release (./build-release): 5/5 passed.
- `ctest -N`: 5 tests, oracle tests uniquely named oracle.exact/.repeat/.capture.
- oracle.capture exercises 24 mutated copies in a temp dir, each rejected with
  the expected reason; the committed example is untouched.

## Evidence

- Output SHA-256 seed 21065 count 1024:
  e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141 (1029 rows);
  identical under Python 3.11.15 and 3.12.3.
- rejected.json: 45 rows, 11 classes, classes in REJECTED.md.
- Every row verified by exact Fraction path and an independent struct/binary64 path.

## Uncertainty

- Domain is the lab policy; no claim about SHARC flags, rounding or denormal
  handling. The machine lane may need to treat -0 * -1 (IEEE +0) as rejected,
  as here.
- Generated distribution is weighted (1/64 zero rows, 1/4 product exponent near
  ends, 1/4 near unity); not uniform over all exact products.
- Capture validator checks structure only; it does not compare signals.

## Blockers

None.

## Next check

Coordinator G2 runner: consume `generate.py --seed 21065 --count 1024` and
rejected.json; verify the SHA-256 above before use.
