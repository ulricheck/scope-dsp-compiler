# Machine lane handoff (G1)

- Branch: lab/machine. Base commit: 1abe375f66f00e741bb00b7099600368267153f6.
- Paths changed (machine/ only): CMakeLists.txt, execute.cpp, tests/check.hpp,
  tests/product.cpp, tests/alias.cpp, tests/errors.cpp, tests/random.cpp,
  NOTES.md, HANDOFF.md.
- Provides: static library `lab_machine` (PUBLIC link lab_contract, C++20,
  -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror,
  no fast-math, no -march) implementing `lab::execute`.
- CTest names: machine.product, machine.alias, machine.errors, machine.random.
  No new dependencies.

## Commands

    cd <worktree>
    LAB_JOBS=8 bash scripts/test.sh                      # Debug, ./build (exports gcc-13)
    rm -rf build-release
    CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
    cmake --build build-release --parallel 8
    ctest --test-dir build-release --output-on-failure   # -O3 -DNDEBUG
    ./build/machine/machine_random_test <seed> <count>   # extra seeded runs

## Results (TEST, 2026-12-26, Ubuntu 24.04, GCC 13.3.0, CMake from PATH)

- Compiler verified in both trees: `grep CMAKE_CXX_COMPILER: build*/CMakeCache.txt`
  -> `/usr/bin/g++-13` for build/ and build-release/ (build-release deleted and
  reconfigured clean with CC/CXX set, per coordinator correction).

- Debug (scripts/test.sh): 6/6 passed (contract, vectors, 4 x machine.*).
- Release (-O3 -DNDEBUG, g++-13, clean tree): 6/6 passed, no warnings.
- machine.random seed 21065 count 200000: ok=81816 (zero=5818),
  unsupported_number=118184. Extra: seed 1, count 1000000: pass
  (ok=409985, unsupported_number=590015).
- Manual mutation check: 7 mutants of execute.cpp (drop inexact check, drop
  each range bound, drop dst index check, accept +0 * -normal, write on error,
  touch neighbour register) each failed at least one machine.* test.

## Evidence

- TEST: commands above at this commit.
- DOC: ADSP-21065L User's Manual (sha256 f13a9673...b5ef, matches
  manuals.sha256) printed pp. 2-4, 2-5, 2-33..2-35 for 40-bit registers,
  RND32, denormal flushing, ASTAT/STKY multiplier flags. Used only to list
  unmodelled effects (NOTES.md); no manual text committed.
- Fixture values: fixtures/gain.json; hand-derived expectations in
  tests/product.cpp; independent binary64 oracle in tests/random.cpp.

## Uncertainty

- Projection only: the 32-bit result equals the IEEE exact product. Whether
  hardware gives the same bits depends on RND32=1 and zero extension LSBs in
  the 40-bit registers (HYP, see NOTES.md). Flags, timing, flush-to-zero
  behaviour, signed-zero handling are not modelled.
- Error precedence follows the coordinator decision (unsupported >
  bad_register > unsupported_number); SPEC.md itself does not order them.

## Blockers / note for coordinator

- No blocker for the machine lane.
- Root observation (not a machine change): configuring without CC/CXX picks
  /usr/bin/c++ = GCC 10.5.0, and the root tests/contract.cpp then fails to
  compile (`std::bit_cast` missing). scripts/test.sh exports gcc-13, so the
  documented path works; a bare `cmake -S . -B build-release` does not.
  Minimal repro: `cmake -S . -B /tmp/x -DCMAKE_BUILD_TYPE=Release && cmake --build /tmp/x`
  on this host. Suggest documenting CXX=g++-13 for Release in README/STATUS.

## Next check

- G2 runner: link lab_machine with lab_decoder and replay oracle rows; expect
  bit-identical r[dst] and untouched registers. Rejected oracle rows should
  map to `unsupported_number` here.
