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

# Machine lane handoff (G3, contract v0.2)

- Branch lab/machine, fast-forwarded to main 8bce7ba (includes the DOMAIN_V2
  RunResult clarification). Base commit: 8bce7ba564280498d984c96877ef1c13f54b50ce.
- Paths changed (machine/ only):
  - added: execute_v2.cpp, NOTES_V2.md, tests/check_v2.hpp,
    tests/stub_decoder.cpp, tests/stub_words.hpp, tests/{ssfr, f32status,
    memory, branch, kernel, atomic, random_v2}.cpp;
  - modified: CMakeLists.txt, HANDOFF.md.
  - execute.cpp (v0.1) and the G1 tests are unchanged.
- Provides `lab::v2::execute`, `lab::v2::step` and `lab::v2::run` in
  `lab_machine`. `execute_v2.cpp` is a separate object that references
  `lab::v2::decode` as an external symbol only. v0.1-only users, such as the
  current integration runner, never pull it in.
- **Test-only stub decoder** `machine_stub_decoder` (tests/stub_decoder.cpp).
  Its words are made up (tag byte 0xD5) and are not real encodings. Only the
  machine.v2.* executables link it. Integration must link `lab_decoder`
  instead and must not link the stub.
- Semantics, manual citations, precedence and projection: NOTES_V2.md.
- No new dependencies.

## Commands

    LAB_JOBS=8 bash scripts/test.sh
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 \
      cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
    cmake --build build-release --parallel 8 && ctest --test-dir build-release --parallel 8
    ./build/machine/machine_v2_random_v2_test <seed> <count>
    ./build/machine/machine_v2_atomic_test <seed> <count>

## Results (TEST, 2026-12-26, Ubuntu 24.04, GCC 13.3.0, both trees /usr/bin/g++-13)

- Debug (scripts/test.sh): 49/49 passed. This includes every G1/G2 test
  (machine.*, decoder.*, oracle.*, integration.*) and the 7 new tests:
  machine.v2.ssfr, machine.v2.f32status, machine.v2.memory,
  machine.v2.branch, machine.v2.kernel, machine.v2.atomic, machine.v2.random.
- Release (clean build-release, -O3 -DNDEBUG): 49/49 passed, 0 warnings.
- machine.v2.random, seed 21065, 200000 cases: ok=178861, (a)=2607,
  (b)=3146, (c)=15386. A coverage guard is enforced. Extra runs with seeds 1,
  2, 3 and 99, 10^6 cases each: pass.
- machine.v2.atomic, seed 21065, 50000 random machine/instruction pairs.
  - Every execute class was reached: ok, unsupported, bad_register,
    unsupported_number, bad_address, unsupported_state, bad_sequence.
  - Every step class was reached, plus bad_word.
  - Full-state identity held on every error.
  - On ok, the change footprint is limited to what the op may write.
  - Seeds 1, 2, 3 and 99 (20000 cases each): pass.
- machine.v2.kernel: the stub-encoded GAIN.md kernel with I7 = 0 and I7 = 1
  over 7 vectors.
  - Exactly 5 steps; a bound of 4 gives step_limit with steps = 4 and pc
    0x9004.
  - Full-machine equality: only R0, R1, R2, ASTAT M* and dm[0xC104+I7]
    change (pending_target is set to 0x8192 as part of the branch).
  - Rejections (a), (b) and (c) give unsupported_number with steps = 3,
    pc = 0x9003, pending = 2 and target 0x8192, with R0 and R1 loaded.
  - Negative cases give the expected errors: L7 ≠ 0, missing output region,
    uninitialised input, missing PM word, jump in a delay slot.
- Mutation check (manual; the script lives in scratch and is not committed).
  32 mutants of execute_v2.cpp, all killed by the runtime tests:
  - drop (a), (b) or (c) (static_asserts stripped, so the runtime tests had
    to catch them);
  - round threshold changed; truncation instead of rounding;
  - MN forced to 0; MV set; a sticky bit set;
  - L check dropped; permission check ignored; uninitialised read returns 0;
    a write before the region check; I register updated;
  - bad_sequence dropped; one delay slot instead of two; branch taken a slot
    early;
  - limit checked before stop; stop ignores pending; step count off;
  - pc bound dropped; delayed check dropped; jump imm bound dropped; ireg and
    ry bounds off by one;
  - decoder `{ok, nullopt}` accepted; unsupported_state ordered before
    bad_register.
  The source was restored and verified before commit.

## Evidence

- DOC: UM (sha256 f13a9673…) pp. 2-7, 2-8, 2-27, 2-28, 2-31, 2-32,
  2-34 to 2-37, 3-17, 3-19, 3-21, 4-6, 4-13, 5-11; TR (sha256 2395faeb…)
  pp. A-64, A-65, B-52, B-54. Details in NOTES_V2.md. No manual text is
  committed.
- TEST: the commands above at the commit reported to the coordinator.

## Notes for coordinator (minimal examples in NOTES_V2.md "Disagreements")

1. **Contract compile defect.** `Region` lacks `operator==`, so `Machine`'s
   defaulted `operator==` is a hard error when called (GCC 13). Repro:
   `lab::v2::Machine a, b; (void)(a == b);`. Fix:
   `friend bool operator==(const Region&, const Region&) = default;`.
   The tests use `mt2::same` instead.
2. **MV bit count.** UM p. 2-35 says 17 upper bits; TR p. B-54 says 33
   upper bits for signed fractional. DOMAIN_V2's MV = 0 matches UM. Read
   literally, TR gives MV = 1 for 0x40000000 × 0x40000000. HYP: TR typo.
   Needs OBS.
3. **L ≠ 0 is stricter than the manual.** UM p. 4-6 says premodify ignores
   L. DOMAIN_V2 is implemented as written.
4. **BR0 bit reversal on I0** (UM p. 4-13/4-14) is not modelled and BR0 = 0
   is assumed. The kernel uses I7, so it is unaffected.
5. **Older-silicon premodify restriction** is referenced on UM p. 4-6 but
   not stated on p. 5-16. The mapping from chip revision "-0.3" to errata is
   unknown (HYP).
6. **Ties at full-scale Vol.** Vol = 0x7FFFFFFF with In = ±0.5 is a tie (b),
   so it is unsupported_number.
7. **DOMAIN_V2 citation detail.** The round-at-bit-32 sentence is printed on
   UM p. 2-31 (section heading on p. 2-30). The Type 15 function text is on
   TR p. A-64 (opcode figure on p. A-65).

## Uncertainty

- All the semantics are DOC; none are OBS. The open points:
  - the MV rule (UM against TR);
  - DM word width (32-bit assumed);
  - MODE1 state (BR0 = 0, RND32 = 1).
- These precedence choices are the lane's own; DOMAIN_V2 does not order them:
  - bad_sequence comes after bad_register;
  - unsupported_state comes before bad_address;
  - jump imm ≥ 2^24 → unsupported;
  - sequential pc ≥ 2^24 → bad_address;
  - fields an op does not use are ignored;
  - overlapping regions: access is allowed if any covering region grants it.

## Blockers

- None for the machine lane.

## Next check

- Integration: link lab_machine with the real lab_decoder (not the stub).
  Load the gain.tsv words at 0x9000 and run with I7 ∈ {0, 1} against the
  oracle kernel vectors. Expect the machine.v2.kernel footprint, and
  unsupported_number at steps = 3 for the excluded vectors.
