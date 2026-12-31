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

# Machine lane handoff (contract v0.3, D-019)

- Branch lab/machine, fast-forwarded to main 684908e. Base commit: 684908e.
- I did not read oracle/, decoder/src, the asm21k/A8 fixture files or
  experimental/llvm-sharc/. Kernel listings were built from the
  V3-KERNELS.md dataflow with my own register allocation, and the word
  counts match.
- Paths changed (machine/ only):
  - added: execute_v3.cpp, NOTES_V3.md, tests/{float, flags, cond, memory,
    kernels, atomic, random}_v3.cpp, tests/check_v3.hpp, tests/ref_v3.hpp,
    tests/refmachine_v3.hpp, tests/stub3.hpp, tests/stub_decoder_v3.cpp;
  - modified: CMakeLists.txt, HANDOFF.md.
  - The v0.1/v0.2 sources and tests are unchanged.
- `lab::v3::execute`, `step` and `run` are in `lab_machine`. execute_v3.cpp
  is a separate object that references `lab::v3::decode` only.
- **Test-only stub** `machine_stub_decoder_v3`: the made-up tag 0xD6 plus a
  table index mapping to a logical Instruction. These are not encodings.
  Integration must link the real lab_decoder.

## Commands

    LAB_JOBS=8 bash scripts/test.sh
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 \
      cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
    cmake --build build-release --parallel 8 && ctest --test-dir build-release --parallel 8
    ./build/machine/machine_v3_float_test <seed> <count>
    ./build/machine/machine_v3_random_test <seed> <count>
    ./build/machine/machine_v3_kernels_test <seed> <vectors-per-kernel>
    ./build/machine/machine_v3_atomic_test <seed> <count>

## Results (TEST, 2026-12-27, Ubuntu 24.04, GCC 13.3.0, both trees g++-13)

- Debug: 120/120 passed, which includes every v0.1, v0.2 and other-lane test
  on main.
- Release (clean, -O3 -DNDEBUG): 120/120 passed, 0 warnings.
- machine.v3.float, seed 21065: 66 hand-derived boundary vectors plus 100k
  random vectors, checked against the 640-bit exact reference, with the host
  FPU as a third check on ok cases. Every class appears for every op
  (mul/add/sub):

  | class | mul | add | sub |
  |---|---|---|---|
  | ok | 10181 | 24037 | 24223 |
  | operand | 2984 | 2978 | 2974 |
  | zero | 3797 | 1854 | 1757 |
  | tiny | 8676 | 1735 | 1689 |
  | overflow | 7674 | 758 | 748 |
  | tie | 46 | 1999 | 1953 |

  The guard requires at least 20 of each. Seeds 1, 2 and 3 at 10^6 cases:
  pass.
- machine.v3.kernels: all 11 kernels, with I7 ∈ {0, 1}, initial status
  00000 and 7ffff, guard words in every region, 4 hand vectors and 300
  random vectors per kernel.
  - 11160 ok runs: steps = word count, pc 0x8192, and the full machine is
    equal except the listing's destination registers.
  - 2216 rejected runs: unsupported_number on a compute op, and the machine
    is identical to a fresh run with max_steps = steps (step_limit).
  - Flow negatives: L7 ≠ 0, missing PM word, jump in a delay slot,
    step_limit, decoder bad_word and {ok, nullopt}, and NOP in a delay slot.
  - Seeds 1, 2 and 3 with 1000 vectors per kernel: pass.
- machine.v3.random, 200k single instructions covering all 14 ops, all
  conditions and random status: whole-machine equality with
  refmachine_v3.hpp.
  - ok 138311, of which 36961 changed nothing (skipped);
    unsupported_number 10430; bad_address 33518; unsupported_state 14157;
    bad_sequence 3584.
  - Seeds 1, 2 and 3 at 300k: pass.
- machine.v3.atomic, 40k random machines plus invalid instructions and stub
  words: identity on every error. Every execute and step error class was
  reached.
- machine.v3.flags covers the status table for every op from 00000, 7ffff and
  two mixed masks. machine.v3.cond covers all 7 conditions × 32 flag
  combinations × 7 compute ops, in and out of domain, plus precedence and the
  register-field table.
- Mutation check (manual; script in scratch, not committed): 45 mutants of
  execute_v3.cpp, with static_asserts stripped, all killed by runtime tests:
  - rounding: tie, tiny, overflow, carry, round direction, truncation, clamp
    width;
  - domain: zero accepted, −0 accepted, sub sign, compare order;
  - flags: every status field, and AOS set and reset;
  - conditions: every condition, az ∧ an, skip semantics, order against
    bad_register;
  - addressing: absolute address, load_imm status, register bounds, L,
    uninitialised read, permissions;
  - flow: jump, delay slots, the delayed flag;
  - SSFR (b) and (c).

  Two mutants first survived or failed to build ("pass rx bound", "cond on
  non-compute"). The register-field test I added to machine.v3.cond kills
  both. The source was verified restored.

## Manual confirmations and disagreements

All in NOTES_V3.md, with pages. Summary:

- **Confirmed:**
  - add/sub rounding (TR pp. B-26/B-27; UM p. 2-15);
  - mul rounding (UM p. 2-33);
  - the add/sub, PASS and COMP flags (TR pp. B-26, B-27, B-34, B-31);
  - AF (UM p. 2-19);
  - add_i32 flags and AOS (TR p. B-6; UM p. 2-18);
  - mul_f32 flags (TR p. B-62);
  - sticky bits (UM pp. 2-16/2-17);
  - the condition reading the prior status (UM p. 2-17);
  - condition-false behaviour (TR p. A-32);
  - EQ/NE (UM p. 3-13/3-14);
  - Type 14 (TR p. A-63), Type 17 (TR p. A-69), NOP (TR p. A-77).
- **Ties-to-even is stated:** UM p. 2-8 (quoted in NOTES_V3). This can lift
  exclusion 5 for float ops, not for the SSFR tie.
- **D3-1:** the rendered Table 3-4 footnotes (UM p. 3-15) give
  LT = (¬AF ∧ (AN xor (AV ∧ ¬ALUSAT))) ∨ (AF ∧ AN ∧ ¬AZ). For af = 0 and
  av = 1, the manual's LT = an xor av, while DOMAIN_V3 uses LT = an.
  - Example: after `R2 = R0 + R1` with 0x7FFFFFFF + 1, DOMAIN LT = 1 and the
    manual gives 0.
  - For af = 1, az ∧ an is actually determined (LT = 0).
  - Footnotes 2 and 4 print an overbar on the trailing AZ, which I take as a
    typo.
  - The kernels are unaffected.
- **D3-2:** TR p. B-31's CACC parenthetical is inconsistent. CACC is not
  modelled.
- **D3-4:** the TR's "AU" flag maps to the STKY bit AUS. There is no effect.

## Uncertainty

- Everything is DOC and TEST; nothing is OBS.
- The assumed MODE1 (RND32 = 1, TRUNC = 0, ALUSAT = 0) is not observed.
- The condition semantics for af = 0 ∧ av = 1 follow DOMAIN_V3 but disagree
  with the manual (D3-1).
- Precedence is the lane's own choice (NOTES_V3.md).

## Blockers

- None.

## Next check

- Integration: link lab_machine v3 with the real decoder and the asm21k
  words. Compare per kernel against the oracle rows, using both status masks
  and both I7 values.
- Coordinator: decide on D3-1 (extend unsupported_state to ¬af ∧ av, or
  model it) and on lifting exclusion 5 (UM p. 2-8).

## D-020 amendment (2026-12-27)

- The `git merge --ff-only main` (main ffa7b62) failed because main does not
  yet contain f48a8bf, so the histories diverge. I did not rebase or merge, to
  avoid rewriting the reported commit or committing outside machine/. The
  amendment is built on f48a8bf, using DOMAIN_V3 as read from
  `git show main:include/lab/DOMAIN_V3.md`. The only DOMAIN_V3 change
  relevant to this lane is the conditions section.
- What changed:
  - execute_v3.cpp: LT, GE, LE and GT now return `unsupported_state` when
    ¬af ∧ av, in addition to az ∧ an. The check sits at precedence step 3,
    as before.
  - refmachine_v3.hpp: updated to match.
  - machine.v3.cond: the expectation now includes av and af. New explicit
    cases cover:
    - af = 0 ∧ av = 1 for all four conditions × all four az/an
      combinations;
    - av = 1 with af = 1 staying evaluable;
    - the 0x7FFFFFFF + 1 example (add_i32), where LT/GE/LE/GT give
      unsupported_state and NE is still evaluated.
  - NOTES_V3.md: D3-1 is marked resolved by D-020, and the precedence text
    is updated.
- Results:
  - Debug: 120/120.
  - Clean Release: 120/120, 0 warnings.
  - machine.v3.random, seed 21065: unsupported_state 25104 (previously
    14157), ok 128510.
- Mutation check: two mutants, both killed by machine.v3.cond and
  machine.v3.random:
  - removing the new check;
  - widening it to `av` alone.

# Machine lane handoff (contract v0.3.1, D-021)

- Branch lab/machine. `git merge --no-edit main` fast-forwarded cfa9552 to
  main 1df7a9b, so there is no merge commit. Base commit: 1df7a9b.
- Paths changed (machine/ only):
  - modified: execute_v3.cpp, tests/ref_v3.hpp, tests/float_v3.cpp,
    CMakeLists.txt, NOTES_V3.md, HANDOFF.md;
  - added: tests/v031_v3.cpp (CTest `machine.v3.v031`).
- Behaviour (mul_f32, add_f32, sub_f32 only):
  - `round_rn`: an exact tie rounds to the neighbour with LSB 0. The
    FLT_MAX + ½ ulp tie carries to 2^128 and is rejected by the existing
    overflow check.
  - `f32_mul`: +0 × (+0 or positive), in either order, gives 00000000.
    The existing mul status code then sets mn = mv = mu = mi = 0 and leaves
    the ALU and STKY bits alone. +0 × negative is still `unsupported_number`.
  - Unchanged: zero sums, tiny before rounding, overflow, operand checks,
    conditions/D-020, and the SSFR tie (b).

## Existing tests changed (they encoded the old tie or zero-product rejection)

- `tests/ref_v3.hpp`:
  - `Cls::tie` is removed and `Res` gains `bool tie`;
  - rounding is now half-to-even;
  - `mul` returns ok/+0 for a +0 operand with a non-negative other operand.
  - `Cls::zero` now means only the rejected zeros. refmachine_v3.hpp and
    kernels_v3.cpp use the reference unchanged, so they follow it
    automatically.
- `tests/float_v3.cpp`:
  - The coverage guard now uses 7 buckets: ok, operand, zero, tiny, overflow,
    tie_even and zero_product. Each needs ≥ 20 per op, and zero_product must
    be 0 for add/sub.
  - `expect` also checks the reference's tie flag.
  - The host-FPU check now also covers ties.
  - Hand vectors changed from rejection to a value:
    - M 3f800001·3fc00000 → 3fc00002;
    - M 3f800003·3fc00000 → 3fc00004;
    - M bf800001·3fc00000 → bfc00002;
    - M 0·3f800000 → 0;
    - M 0·0 → 0;
    - A 3f800000+33800000 → 3f800000;
    - A 3f800001+33800000 → 3f800002;
    - A 3f800000+b3000000 → 3f800000;
    - A 4b800000+3f800000 → 4b800000;
    - A 4b800000+40400000 → 4b800002;
    - S 3f800000−33000000 → 3f800000.
  - A 7f7fffff+73000000 changed from tie to overflow (still rejected).
  - Added vectors:
    - the swapped mul tie;
    - 1·+0, +0·max and min·+0;
    - +0·−1, −1·+0 and −max·+0 (rejected);
    - tiny and overflow mul;
    - a negative add tie;
    - an even-LSB tie at max;
    - an S tie and x − x;
    - S max − (−½ulp) (overflow).
- No other test was weakened. flags/cond/memory/kernels/atomic/random are
  unchanged.

## Commands

    LAB_JOBS=8 bash scripts/test.sh
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 \
      cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
    cmake --build build-release --parallel 8 && ctest --test-dir build-release --parallel 8
    ./build/machine/machine_v3_float_test <seed> <count>
    ./build/machine/machine_v3_v031_test

## Results (TEST, 2026-12-27, Ubuntu 24.04, GCC 13.3.0, both trees /usr/bin/g++-13)

- Machine tests: 19/19 passed in Debug and in a clean Release build, with
  0 warnings. That is the v0.1, v0.2 and v0.3 tests plus the new
  machine.v3.v031.
- Overall scripts/test.sh: 130/132 run, with 3 skipped (module.*, as before).
  **2 failures outside machine/:**
  - integration.v3.ops: oracle row mul_f32 x=3fc00000 y=3f800001
    si=00000 has `result: null`, but the machine gives ok (3fc00002);
  - integration.v3.kernels: gain_f32 row 1, i7=0, init 00000, where the
    oracle rejects and the machine runs ok in 5 steps to 0x8192.
  - Both still use the v0.3 rules: the oracle rows and `op_model` in
    integration/g3v3.py. With machine/ stashed at the same base, all 8
    integration.v3.* tests pass. They need the oracle lane's v0.3.1 rows
    and the coordinator's g3v3 model update. I did not touch them.
- machine.v3.float, seed 21065, 100k:

  | bucket | mul | add | sub |
  |---|---|---|---|
  | ok | 10181 | 24037 | 24223 |
  | operand | 2984 | 2978 | 2974 |
  | zero (rejected) | 1034 | 1854 | 1758 |
  | tiny | 8677 | 1735 | 1689 |
  | overflow | 7695 | 1178 | 1138 |
  | tie_even | 27 | 1581 | 1565 |
  | zero_product | 2769 | 0 | 0 |

  Seeds 1, 2 and 3 at 10^6 cases: pass. The mul tie_even count (27) is close
  to the guard of 20 for this seed and count. It is deterministic, but a much
  smaller count could trip the guard.
- machine.v3.random, seed 21065: ok 129500 (previously 128510),
  unsupported_number 8294 (previously 10430). Seeds 1, 2 and 3 at 300k: pass.
- machine.v3.kernels, seed 21065 × 300: 12612 ok runs, 764 rejected. Seeds 1,
  2 and 3 × 1000: pass.
- Mutation check (manual, static_asserts stripped, all killed by runtime
  tests):
  - tie rejected;
  - tie rounded away from zero;
  - tie to odd;
  - tie always down;
  - −0 product accepted as +0, or as −0;
  - +0 product rejected;
  - +0 product with bits 1;
  - +0 product setting mu;
  - overflow bound off by one;
  - zero sum accepted.

  One equivalent mutant ("−0 product returns −0 bits" after the sign check)
  cannot be killed. Source restored and verified with `cmp`.

## Evidence

- DOC: UM pp. 2-4, 2-7, 2-8, 2-31, 2-35, 2-36 and TR p. B-62, from the same
  PDFs as before (pdftotext -layout). Details are in NOTES_V3.md, "Contract
  v0.3.1 (D-021): independent manual check". No manual text was committed
  beyond short quotes in NOTES.
- TEST: the commands above at the commit reported.

## Manual check: agreement, no disagreement

- Ties to even (UM p. 2-8), FLT_MAX + ½ ulp to infinity (UM p. 2-8), and MN,
  MV and MI on +0 (UM pp. 2-35/2-36, TR p. B-62): confirmed.
- **MU on an exact +0 product: I agree with mu = 0.** There is an extra
  supporting sentence that D-021 does not cite. UM p. 2-36 says "Denormal
  operands are treated as 0s, so they never cause underflows", which implies
  that a zero operand never sets MU. The residual risk is the literal
  exponent test ("unbiased exponent < –126", UM p. 2-36 and TR p. B-62),
  since +0 has an exponent field of 0. Minimal example for HV-zero:
  `F2 = F0 * F1`, F0 = 00000000, F1 = 3f800000, ASTAT 7ffff before.
  - Contract and machine: F2 = 00000000 and ASTAT 7f87f.
  - The literal reading would give ASTAT 7fa7f.
  - If the hardware sets MU, check MUS too: UM p. 2-36 sets MU and MUS
    together.

## Uncertainty

- Everything is DOC and TEST; nothing is OBS. HV-zero and HV-tie are not
  observed.
- MODE1 is still assumed (RND32 = 1, TRUNC = 0, ALUSAT = 0).

## Blockers

- None for the machine lane. Integration needs oracle v0.3.1 rows and a g3v3
  `op_model` update (coordinator/oracle).

## Next check

- After the oracle lane lands v0.3.1, rerun integration.v3.ops and
  integration.v3.kernels. Expect the tie row 3fc00000·3f800001 = 3fc00002
  with MUL bits clear, and gain_f32 with a +0 input to run ok.
- On hardware access: HV-zero (MU, MUS) and HV-tie (1 + 2⁻²⁴ → 3f800000;
  1 + 2⁻²³ + 2⁻²⁴ → 3f800002).

# Machine lane handoff (contract v0.4, D-022)

- Branch lab/machine. `git merge --no-edit main` fast-forwarded f580c00 to
  main 9335a85, so there is no merge commit. Base commit: 9335a85.
- I did not read decoder/, oracle/, research/g21k/ or the V4-KERNELS.md
  listings. The tests use the test-only stub `machine_stub_decoder_v4`
  (tag 0xD7 plus a table index; these are not encodings). Integration must
  link the real lab_decoder.
- Paths changed (machine/ only):
  - added: execute_v4.cpp, NOTES_V4.md, tests/{jump, mf, random, program,
    atomic, v3same}_v4.cpp, tests/check_v4.hpp, tests/gen_v4.hpp,
    tests/ref_v4.hpp, tests/stub4.hpp, tests/stub_decoder_v4.cpp;
  - modified: CMakeLists.txt, HANDOFF.md.
  - The v0.1, v0.2 and v0.3 sources and tests are unchanged.
- `lab::v4::execute`, `step` and `run` are in `lab_machine`. execute_v4.cpp
  is a separate object that references `lab::v4::decode` only.
  machine/NOTES_V4.md exists, as the integration CMake requires.
- **Jumps** follow the coordinator clarification (2026-12-27):
  - execute() checks bad_sequence first, then the condition.
    - false: no change, pc unchanged;
    - taken and delayed: arms the slots, pc unchanged;
    - taken and nondelayed: pc = imm.
  - step() adds 1 to pc for the first two cases and leaves pc alone for the
    third. Tested in machine.v4.jump (execute table and step table) and
    machine.v4.v3same (`execute(jump 5, nondelayed)` → pc = 5).
- Error precedence and the step rules are in NOTES_V4.md. One rule is the
  lane's own: the pc + 1 < 2^24 bound in step() does not apply to a taken
  nondelayed jump.

## Commands

    LAB_JOBS=8 bash scripts/test.sh
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 \
      cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
    cmake --build build-release --parallel 8 && ctest --test-dir build-release --parallel 8
    ./build/machine/machine_v4_random_test <seed> <count>
    ./build/machine/machine_v4_program_test <seed> <count>
    ./build/machine/machine_v4_atomic_test <seed> <count>
    ./build/machine/machine_v4_v3same_test <seed> <count>

## Results (TEST, 2026-12-27, Ubuntu 24.04, GCC 13.3.0, both trees /usr/bin/g++-13)

- Debug (scripts/test.sh): 142/142 passed, with the 3 module.* tests skipped
  as before. This includes the 6 new tests: machine.v4.jump, machine.v4.mf,
  machine.v4.random, machine.v4.program, machine.v4.atomic and
  machine.v4.v3same.
- Release (clean, -O3 -DNDEBUG): 142/142 passed, 0 warnings.
- machine.v4.random, seed 21065, 200k cases. Outcomes (ok / unsupported /
  bad_register / unsupported_number / unsupported_state / bad_sequence):
  - jump: 3361 / 186 / 0 / 0 / 665 / 1296;
  - mf_mul_add: 9221 / 510 / 11911 / 5799 / 3063 / 0;
  - mf_mul_sub: 8895 / 576 / 11787 / 5716 / 2993 / 0;
  - addsub_f32: 17794 / 548 / 2445 / 4744 / 4511 / 0;
  - mf_mul_addsub: 8891 / 523 / 12743 / 5598 / 2939 / 0.
  - 28538 v0.4 ok cases changed the machine, and 1265 were taken nondelayed
    jumps. Both execute() and step() matched ref_v4 on the whole machine.
- machine.v4.program, seed 21065, 20k random programs: ok 1450, step_limit
  1540, bad_sequence 2351, unsupported_number 4611, and the other classes.
  63122 steps in total, all equal to the reference run loop.
- machine.v4.atomic, seed 21065, 40k cases: every execute class (ok,
  unsupported, bad_register, unsupported_number, bad_address,
  unsupported_state, bad_sequence) and every step class (plus bad_word) was
  reached. The machine was identical on every error.
- machine.v4.v3same, seed 21065, 200k v0.3 instructions: v4 equals v3
  (v0.3.1) on the error and the whole machine.
- Seeds 1, 2 and 3 in Release: random 10^6, program 10^5, atomic 10^5 and
  v3same 5·10^5 cases: pass.
- Mutation check (manual; script in scratch, not committed; static_asserts
  stripped; clean Release tree; machine.v4.* only): **52 of 52 mutants of
  execute_v4.cpp killed.**
  - jump flow: bad_sequence after the condition, or dropped; nondelayed
    treated as delayed and the reverse; step adding 1 after a nondelayed
    jump; nondelayed also arming the slots; a false jump taken; the
    condition ignored; an unknown state taken; a false jump leaving pc;
    execute not setting pc; the pc + 1 bound always or never applying;
  - fields: condition accepted on any op, or rejected on jump; delayed on a
    non-jump; the imm bound;
  - multifunction domain: each component's check dropped; a partial write
    on error; the ALU read after the MUL write; the difference read after
    the sum write;
  - flags: an = sign(s) only, sign(a) only, or AND; addsub touching MUL
    bits; mn not set; mu not cleared; az = an; ALU flags not set;
  - ops: sub/add swapped; the difference as a sum or reversed;
  - registers: each bank widened or shifted; each coincidence check
    dropped; the rs bound; addsub banked; mf not a compute op;
    mf_mul_addsub unknown; addsub reading the rx field;
  - condition-false mf still running;
  - v0.3 regressions: the D-020 row and tie to odd.

  One mutant first failed to build (an unused function under -Werror). I
  rewrote it as `if (false && …)` and it was then killed. The source was
  restored and verified with `cmp`.

## Evidence

- DOC: TR pp. A-45, A-46, A-47, B-94, B-95, B-98, B-99, B-101, B-103, B-104,
  B-105; UM pp. 2-10, 2-19, 2-50, 2-51, 2-52, 3-17, 3-18. Each rule is listed
  in the NOTES_V4.md table. Only short quotes are committed.
- TEST: the commands above at the reported commit.

## Manual check: no disagreement with DOMAIN_V4

Observations only, with minimal examples in NOTES_V4.md:
- O4-1: UM p. 3-18 says the two suppressed words are in the fetch and decode
  stages, so the hardware does fetch them. "Not decoded" is a lab
  abstraction. Example: a nondelayed `JUMP 0x800` with a bad_word at
  0x701 and nothing at 0x702 runs ok in 2 steps.
- O4-2: the UM p. 2-50 OR sentence names only "the dual add and subtract
  computation". TR p. B-104 gives no flag list for mf_mul_addsub and points
  to the dual pages, so I agree with ORing them. Example that tells the
  readings apart: F8 = −1, F12 = −2 gives a sum of −3 and a difference of
  +1, and the OR gives an = 1.
- O4-3: "AU" on TR p. B-98, as D3-4. There is no effect.

## Uncertainty

- Everything is DOC and TEST; nothing is OBS. The OR flags of mf_mul_addsub
  and the handling of suppressed words are not observed.
- MODE1 is assumed as before (RND32 = 1, TRUNC = 0, ALUSAT = 0).
- The precedence is the lane's own choice where DOMAIN_V4 is silent (the
  pc + 1 bound for nondelayed jumps; bad_register before bad_sequence cannot
  occur because jumps have no registers).

## Blockers

- None.

## Next check

- Integration v4: link lab_machine with the real lab_decoder. Through the
  runner `exec`, a taken nondelayed jump must leave pc = imm, and a false
  one must leave pc unchanged. Replay the lab.v4ops.v1 rows and the
  lab.v4kernels.v1 rows, including `steps`, for both statuses and I7 values.

# Machine lane handoff (G3d, contract v0.5, D-023)

- Branch lab/machine, fast-forwarded from 8c66e10 to main d2e7644 (contract v0.5).
  Base commit: d2e7644.
- Paths changed (machine/ only):
  - added: execute_v5.cpp, NOTES_V5.md, tests/{check_v5.hpp, gen_v5.hpp,
    ref_v5.hpp, stub5.hpp, stub_decoder_v5.cpp, jumppc_v5.cpp,
    overlap_v5.cpp, random_v5.cpp, program_v5.cpp, atomic_v5.cpp,
    v4same_v5.cpp};
  - modified: CMakeLists.txt (execute_v5.cpp in lab_machine; the
    test-only `machine_stub_decoder_v5`, with tag 0xD8, made-up words,
    never linked into lab_machine; the six tests), HANDOFF.md.
- Provides `lab::v5::execute/step/run` in `lab_machine`. The object
  references `lab::v5::decode` from the decoder lane. No new dependencies.
- CTest names: machine.v5.jumppc, machine.v5.overlap, machine.v5.random,
  machine.v5.program, machine.v5.atomic, machine.v5.v4same.
- Not read: decoder/, oracle/, research/g21k/, V5-KERNELS.md.

## Behaviour (v0.4 unchanged except D-023)

- **jump_pc:**
  - target = m.pc + sign-extended 24-bit imm;
  - checks in this order: unsupported (fields, imm ≥ 2²⁴), bad_sequence,
    then the condition (D-020). Only if the jump is taken, a target outside
    [0, 2²⁴) gives `unsupported_state` with the Machine unchanged;
  - then exactly as `jump`: delayed arms pending_target, nondelayed sets
    pc = target in one step, and the next words are never decoded.
- **MUL/ALU same destination:**
  - rn = ra (all three forms) and rn = rs (mf_mul_addsub) are accepted, and
    the register ends with the ALU value;
  - the product is still computed and domain-checked, and it still sets mn
    and clears mv mu mi;
  - ra = rs is still bad_register;
  - all reads happen before any write.
- Precedence and step rules: NOTES_V5.md. One rule is the lane's own, as in
  v0.4: in step(), the pc + 1 < 2²⁴ bound is skipped only for a taken
  nondelayed jump or jump_pc outside a delay slot. So at pc = 0xFFFFFF, a
  delayed `JUMP (PC, 1) (DB)` gives bad_address, and a nondelayed
  `JUMP (PC, 1)` gives unsupported_state.

## Commands

    LAB_JOBS=8 bash scripts/test.sh
    CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B <fresh-dir> -DCMAKE_BUILD_TYPE=Release
    cmake --build <fresh-dir> --parallel 8 && ctest --test-dir <fresh-dir> --parallel 8
    ./build/machine/machine_v5_random_test <seed> <count>
    ./build/machine/machine_v5_program_test <seed> <count>
    ./build/machine/machine_v5_atomic_test <seed> <count>
    ./build/machine/machine_v5_v4same_test <seed> <count>

## Results (TEST, 2026-12-27, Ubuntu 24.04, GCC 13.3.0, /usr/bin/g++-13)

- Debug (scripts/test.sh): 168/168 passed (3 module.* tests skipped as
  before), including the 6 new machine.v5.* tests.
- Release (fresh tree, -O3 -DNDEBUG): 168/168 passed, 0 warnings.
- machine.v5.random, seed 21065, 200k cases. Outcomes per op (ok /
  unsupported / bad_register / unsupported_number / unsupported_state /
  bad_sequence):
  - jump_pc: 29934 / 2114 / 0 / 0 / 20569 / 16982;
  - mf_mul_add 6186 / 389 / 7747 / 3859 / 1964 / 0, with the other
    multifunction ops similar;
  - 9486 taken nondelayed jump_pc, and 12129 taken with an out-of-range
    target;
  - 2040 accepted overlaps that changed the machine, and 2251 overlaps
    rejected as unsupported_number;
  - execute() and step() match ref_v5 on the whole machine.
- machine.v5.program, seed 21065, 20k programs: ok 1118, step_limit 1479,
  unsupported_state 4861, bad_sequence 3631, and the other classes. 61918
  steps in total, all equal to the reference run loop.
- machine.v5.atomic, seed 21065, 40k cases: every execute class and every
  step class (plus bad_word) was reached, and the machine was identical on
  every error.
- machine.v5.v4same, seed 21065, 200k v0.4 instructions: v5 equals v4
  through execute() and step() whenever there is no overlap. Of 17070
  overlaps, v4 rejected every one, and v5 gave unsupported exactly where v4
  did; 3323 were accepted with a change.
- Seeds 1, 2 and 3 in Release: random 10⁶, program 10⁵, atomic 10⁵ and
  v4same 5·10⁵ cases all passed.
- Mutation check (manual; script in scratch, not committed; static_asserts
  stripped; Release tree; machine.v5.* only): **46 of 47 mutants of
  execute_v5.cpp killed; the survivor is equivalent.**
  - target: from pc + 1, pc + 2 or pc − 1; no sign extension; the wrong
    sign bit; the absolute imm; wrap-around mod 2²⁴; no range check;
  - range: low bound only; high bound only; off by one at either end;
    bad_address instead of unsupported_state;
  - order: range check before the condition, or before bad_sequence;
  - jump_pc fields and flow:
    - no bad_sequence; condition rejected; delayed rejected; imm bound
      dropped; unknown op;
    - excluded from the step() bound; delayed and nondelayed swapped; false
      condition taken; condition ignored; step adding 1 after a nondelayed
      jump_pc;
  - overlap:
    - rn = ra or rn = rs rejected again; ra = rs allowed (both ops);
    - multiplier wins (dropped ALU, late MUL write, over the sum, over the
      difference);
    - the product check skipped on overlap;
    - the MUL flags skipped, or taken from the ALU value;
    - an ALU read after the MUL write; the difference read after the sum;
    - a partial write on error;
  - v0.4 regressions: bad_sequence after the condition; an absolute jump
    treated as relative; the D-020 row; ties to odd; an AND.
  - Equivalent survivor: masking the target with 0xFFFFFF after the range
    check, which cannot change an in-range value.
  - One mutant first failed to build (a tautological compare under
    -Werror). I rewrote it as `false && …`, and it was then killed.
  - The source was restored and checked with `cmp`.

## Evidence

- DOC:
  - TR p. A-47: RELADDR is 24-bit two's complement, "added to the current
    PC value";
  - TR pp. A-59/A-61: DO loop RELADDR is "relative to the DO LOOP
    instruction address";
  - UM p. 3-6: the PC holds the address of the instruction being executed;
  - UM p. 3-17;
  - UM p. 2-10 and pp. 13-7/13-8: same-cycle write precedence DM/ureg > PM
    > ALU > Multiplier > Shifter, and the read happens before the write.
  - The full table is in NOTES_V5.md.
- TEST: the commands above at the reported commit.

## Manual check: no disagreement with DOMAIN_V5

Observations only, each with a minimal example in NOTES_V5.md:
- O5-1: "current PC" is tied to the jump's own address only by the UM
  p. 3-6 definition of PC. With the fetch-address reading, `JUMP (PC, 0x10)`
  at 0x100 would go to 0x112 instead of 0x110. This is HV-pcrel.
- O5-2: UM p. 2-10 does not say whether the overridden multiplier still
  sets its flags. The contract says it does, and the lane implements that:
  F0 = −2, F4 = 3, F8 = 1, F12 = 0.5, `F1 = F0 * F4, F1 = F8 + F12` gives
  F1 = 1.5 and mn = 1. HV candidate.
- O5-3: in step(), a delayed out-of-range jump_pc at 0xFFFFFF gives
  bad_address (the pc + 1 bound comes first), while execute() of the same
  instruction gives unsupported_state. This is the lane's v0.4 rule;
  DOMAIN_V5 does not order the two.

## Uncertainty

- The PC-relative reference point is DOC plus the coordinator's assembler
  OBS, with no hardware observation (HV-pcrel). The MUL flags under an
  overlap are not stated in the manual. MODE1 is assumed as before.

## Blockers

- None.

## Next check

- Integration v5: link lab_machine with the real lab_decoder and replay the
  lab.v5ops.v1 rows (`overlap`, `written`) and the lab.v5kernels.v1 rows
  (clip_hi_pc, repeat_gain_pc, mf_overlap), including `steps`. A jump_pc
  through the runner `exec` must use the runner's pc as P.

# Machine lane handoff (contract v0.6, D-024)

- Branch: lab/machine. Base commit: 3c40d55 (main, contract v0.6 D-024 plus
  the DOMAIN_V6 step 0 field-check amendment), merged by fast-forward from
  e2d1116.
- Paths changed (machine/ only): CMakeLists.txt, execute_v6.cpp,
  NOTES_V6.md, HANDOFF.md, tests/check_v6.hpp, tests/gen_v6.hpp,
  tests/ref_v6.hpp, tests/stub6.hpp, tests/stub_decoder_v6.cpp,
  tests/call_v6.cpp, tests/fields_v6.cpp, tests/random_v6.cpp,
  tests/program_v6.cpp, tests/atomic_v6.cpp, tests/v5same_v6.cpp.
- Provides: `lab::v6::execute`, `step` and `run` in lab_machine. The object
  references `lab::v6::decode` (decoder lane) as an external symbol only.
  The test stub (`machine_stub_decoder_v6`, made-up tag 0xD9) is never
  linked into lab_machine. No new dependencies.
- CTest names: machine.v6.call, machine.v6.fields, machine.v6.random,
  machine.v6.program, machine.v6.atomic, machine.v6.v5same.
- v0.1 to v0.5 sources and tests are unchanged.

## What changed

- execute_v6.cpp = execute_v5.cpp in `lab::v6`, plus:
  - call, call_pc, rts, jump_pc6 and call_pc6 with the PC stack (≤ 28
    entries), return address P + 1 nondelayed and P + 3 delayed;
  - Type 9/11 compute through the same `compute()` function as the
    standalone ops, run on local copies and committed atomically;
  - every branch op in a delay slot is bad_sequence; step() treats every
    branch op as jump.
- The order of checks, the step rules and the manual table are in
  NOTES_V6.md.

## Commands

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B <fresh-dir> -DCMAKE_BUILD_TYPE=Release
    cmake --build <fresh-dir> --parallel 4 && ctest --test-dir <fresh-dir> --parallel 4
    ./build/machine/machine_v6_random_test <seed> <count>
    ./build/machine/machine_v6_program_test <seed> <count>
    ./build/machine/machine_v6_atomic_test <seed> <count>
    ./build/machine/machine_v6_v5same_test <seed> <count>

## Results (TEST, 2026-12-27, Ubuntu 24.04, GCC 13.3.0, /usr/bin/g++-13)

- Debug (scripts/test.sh): 197/197 passed (3 module.* tests skipped as
  before), including the 6 new machine.v6.* tests. 0 warnings.
- Release (fresh tree, -O3 -DNDEBUG): 197/197 passed, 0 warnings.
- machine.v6.random, seed 21065, 200k cases. Outcomes per op (ok /
  unsupported / bad_register / unsupported_number / unsupported_state /
  bad_sequence):
  - call 10737 / 727 / 0 / 0 / 5052 / 5207;
  - call_pc 8051 / 744 / 0 / 0 / 7918 / 5290;
  - rts 7487 / 1210 / 1836 / 1512 / 5204 / 4662;
  - jump_pc6 8642 / 1177 / 1846 / 1465 / 3904 / 4702;
  - call_pc6 7292 / 1176 / 1795 / 1490 / 5399 / 4779;
  - 17334 pushes, 5226 pops, 5211 calls rejected at depth 28, 2906 rts
    on empty, 1819 return addresses ≥ 2²⁴, 6712 parallel and 3601 ELSE
    computes that changed the machine, 4467 rejected computes, and 20198
    taken nondelayed branches;
  - execute() and step() match ref_v6 on the whole machine.
- machine.v6.program, seed 21065, 20k programs: ok 1356, step_limit 2139,
  unsupported_state 3308, bad_sequence 6418, bad_address 4690, and the
  other classes. 116945 steps in total. 4409 runs reached depth ≥ 3, 1697
  reached depth 28, and 479 ended ok after returning to their starting
  depth. All equal to the reference run loop.
- machine.v6.atomic, seed 21065, 40k cases: every execute and step error
  class was reached, including every class of the new ops, and the
  machine was identical on every error.
- machine.v6.v5same, seed 21065, 200k v0.5 instructions: v6 equals v5
  through execute() and step(), and the PC stack stayed untouched.
- Seeds 1, 2 and 3 in Release: random 10⁶, program 10⁵, atomic 10⁵ and
  v5same 5·10⁵ cases all passed.
- Mutation check (manual; script in scratch, not committed; static_asserts
  stripped; Release tree; machine.v6.* only): **61 of 63 mutants of
  execute_v6.cpp killed. Both survivors are equivalent.**
  - return address ±1 or swapped; stack limit 27, 29, or `>`; no stack,
    return-address or empty check; return range off by one;
  - rts reading front(); no pop, or a pop only when nondelayed; no push;
    pushing the target; pushing at the front;
  - 6-bit sign extension as 7 bits, none, or 24 bits; the wrong sign bit;
    relative to P + 1; call_pc treated as absolute; call_pc6 or call not
    treated as a call;
  - each step 0 rule dropped or loosened: the imm bounds of call/call_pc,
    pc6 (also 64 → 65) and rts; any cop allowed; ELSE with TRUE or with
    nop; a parallel compute under a condition; cop or else on other ops;
  - ELSE inverted, always computing, or never doing the parallel compute;
    the compute not committed on either path, or committed without
    registers; a compute error ignored; cop registers unchecked or taken
    from the wrong fields;
  - the unknown condition state ignored; the condition re-read after the
    compute; the stack checked before the compute;
  - bad_sequence only for jumps, not for rts, only in slot 2, or before
    bad_register;
  - step() bound only for jumps; the target range low-only or high-only;
    delayed and nondelayed swapped; pending_slots = 1; pc_set lost;
  - v0.5 regressions: D-020 row dropped, multiplier winning an overlap,
    standalone compute under a false condition.
  - Equivalent survivors: masking the target with 0xFFFFFF after the
    range check, and copying the branch condition into the cop
    instruction (compute() never reads it).
  - One mutant (pc_set lost) first failed to build (unused parameter under
    -Werror). Rewritten as `pc_set = false`, it was killed.
  - The source was restored and checked with `cmp`.

## Evidence

- DOC (full table in NOTES_V6.md):
  - UM pp. 3-18/3-19 and Tables 3-5…3-8: return address n + 1 / n + 3,
    push and pop in the branch's own cycle;
  - UM p. 3-24: the PC stack holds 30 entries of 24 bits, with an
    interrupt at 29; a read right after a delayed call/return shows the
    push or pop;
  - UM p. 3-22: no jump, call or return in a delay slot;
  - TR pp. A-45…A-51 and A-55/A-56: Types 8, 9 and 11; 6-bit
    two's-complement RELADDR; ELSE semantics; "a condition must be
    specified if an ELSE compute clause is specified".
- TEST: the commands above at the reported commit.

## Manual check: no disagreement with DOMAIN_V6

Observations only, each with a minimal example in NOTES_V6.md:
- O6-1: UM p. 3-22 names branches in the delay slots of a jump only. The
  contract excludes them after a delayed call or rts too
  (`CALL 0x40 (DB); RTS; NOP` → bad_sequence). This is conservative.
- O6-2: an rts target ≥ 2²⁴ can only come from a Machine built with such
  an entry (the hardware stack is 24 bits wide). The lane reports
  unsupported_state.
- O6-3: a delayed call at 0xFFFFFF gives bad_address through step() (the
  pc + 1 bound comes first) and unsupported_state through execute(). This
  is the lane's v0.4 rule, as O5-3.
- O6-4: the unused register fields of call/call_pc, and of Type 9/11 with
  cop = nop, are ignored, as for jump in v0.5.
- O6-5: the TR examples `IF EQ CALL(PC,17)(DB), ELSE R6=R6-1;` and
  `IF SZ RTS, ELSE R0=LSHIFT R1 BY R15;` are outside the compute scope,
  so they are unsupported words.

## Uncertainty

- HV-par (a parallel compute under a false condition) stays open; the form
  is excluded.
- The 28-entry bound is a contract choice below the hardware's 29/30.
- The PC-relative reference point (HV-pcrel) now also covers Type 9.
- There is still no hardware observation of call/return timing (HV-call
  is DOC only).

## Blockers

- None.
- Note for the coordinator: the shared scratchpad has a directory named
  `mut6/` that another worker is using. My first mutation attempt wrote
  `mut6/result.txt` there, which may have overwritten that worker's file.
  The file now holds a one-line "can't open file" message and `done`. I
  moved all my scratch work to `machine-lane-v6/` and touched nothing
  else in `mut6/`.

## Next check

- Integration v6: link lab_machine with the real lab_decoder and replay
  the lab.v6ops.v1 rows (`taken`, `computed`, `stack_in`/`stack_out`,
  `next`) and the lab.v6kernels.v1 rows (call_gain, nest_db, loop6,
  cond_call), including `steps` and `max_depth`. The runner's `stack`
  command must map to Machine::pc_stack, top last.

# Machine lane handoff (contract v0.7, D-025)

- Branch: lab/machine. Base commit: b478030 (main, contract v0.7 D-025 plus
  the DOMAIN_V7 §2 field-check amendment 82f47d9 and the §3 address-bound
  amendment), merged into 751e6d9.
- Paths changed (machine/ only): CMakeLists.txt, execute_v7.cpp,
  NOTES_V7.md, HANDOFF.md, tests/check_v7.hpp, tests/gen_v7.hpp,
  tests/ref_v7.hpp, tests/stub7.hpp, tests/stub_decoder_v7.cpp,
  tests/loop_v7.cpp, tests/fields_v7.cpp, tests/random_v7.cpp,
  tests/program_v7.cpp, tests/atomic_v7.cpp, tests/v6same_v7.cpp.
- Provides: `lab::v7::execute`, `step` and `run` in lab_machine. The object
  references `lab::v7::decode` (decoder lane) as an external symbol only.
  The test stub (`machine_stub_decoder_v7`, made-up tag 0xDA) is never
  linked into lab_machine. No new dependencies.
- CTest names: machine.v7.loop, machine.v7.fields, machine.v7.random,
  machine.v7.program, machine.v7.atomic, machine.v7.v6same.
- v0.1 to v0.6 sources and tests are unchanged.

## What changed

- execute_v7.cpp = execute_v6.cpp in `lab::v7`, plus:
  - do_lce / do_lce_r: e = P + s24(imm), push b = P + 1 on the PC stack
    and {e, n} on the loop stack; count 1..0xFFFF, ≤ 6 loops, PC stack
    < 28, nesting e ≤ e_out − 3, b_out ≤ P ≤ e_out − 3; all field checks
    of the amendment before bad_register and bad_sequence; a DO in a slot
    is bad_sequence;
  - every branch op with a loop active is unsupported_state (after
    bad_sequence, before the condition);
  - step(): at the innermost end, loop back to pc_stack.back() while
    remaining > 1, else pop both and go to e + 1. The address bound there
    follows the loop rule (the §3 amendment).
- The order of checks, the step rules, the manual table and the
  observations are in NOTES_V7.md.

## Commands

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B <fresh-dir> -DCMAKE_BUILD_TYPE=Release
    cmake --build <fresh-dir> --parallel 4 && ctest --test-dir <fresh-dir> --parallel 4
    ./build/machine/machine_v7_random_test <seed> <count>
    ./build/machine/machine_v7_program_test <seed> <count>
    ./build/machine/machine_v7_atomic_test <seed> <count>
    ./build/machine/machine_v7_v6same_test <seed> <count>

## Results (TEST, 2026-12-27, Ubuntu 24.04, GCC 13.3.0, /usr/bin/g++-13)

- Debug (scripts/test.sh): 235/235 passed (3 module.* tests skipped as
  before), including the 6 machine.v7.* tests. 0 warnings. Integration
  G3f is still blocked on missing decoder/oracle/g21k files (expected).
- Release (fresh tree, -O3 -DNDEBUG, /usr/bin/g++-13): 235/235 passed,
  0 warnings.
- machine.v7.loop and machine.v7.fields (5280 sweep cases) pass.
- machine.v7.random, seed 21065, 200k cases. Outcomes (ok / unsupported /
  bad_register / unsupported_number / unsupported_state / bad_sequence):
  - do_lce 4585 / 2912 / 0 / 0 / 11750 / 5451;
  - do_lce_r 2220 / 2532 / 391 / 0 / 14386 / 5322;
  - 2504 nested pushes, 3901 loop-backs, 1701 loop exits, 42385
    branches rejected inside loops, 47608 step errors at a loop end;
  - execute() and step() match ref_v7 on the whole machine.
- machine.v7.program, seed 21065, 20k programs: ok 6597, unsupported_state
  10424, step_limit 532, bad_sequence 308, bad_address 199 and the other
  classes. 124993 steps in total. 1378 runs reached loop depth ≥ 3 and
  40 reached ≥ 6. 3451 ran a loop and ended ok. All equal to the
  reference run loop.
- machine.v7.atomic, seed 21065, 40k cases: every execute and step error
  class was reached, including every class of both DO ops and 4945 errors
  at a loop end. The machine was identical on every error.
- machine.v7.v6same, seed 21065, 200k v0.6 instructions: v7 equals v6
  through execute() and step(), and the loop stack stayed empty.
- Seeds 1, 2 and 3 in Release: random 10⁶, program 10⁵, atomic 10⁵ and
  v6same 5·10⁵ cases all passed.
- Mutation check (manual; script in scratch, not committed; Release tree;
  machine.v7.* only): **43 of 47 mutants of execute_v7.cpp killed (42 by
  a test, 1 by the build). The 4 survivors are equivalent.**
  - DO domain: each bound off by one or dropped (e ≤ P, e ≥ 2²⁴, n = 0,
    n > 0xFFFF, depth 6, PC stack 28, e_out − 3 both ways, b_out both
    ways, the missing-PC-stack guard); b pushed as P; remaining n + 1;
    end relative to P + 1 or sign-extended as 23 bits; count from DATA
    for do_lce_r; the push at the front; the PC stack push only when
    not nested;
  - field checks: each amendment rule dropped (imm, count, rx on do_lce,
    count on do_lce_r, count on non-DO ops); rx bound 17; DO missing from
    `is_do`;
  - DO bad_sequence dropped; the branch-in-loop rule dropped, put before
    bad_sequence, or only for taken branches;
  - step: loop-back at remaining > 2 or > 0; no decrement; loop-back to
    b + 1; no PC stack pop; exit to e + 2; the loop tested in a slot; the
    bound always applied at e, never applied at e, or waived for a taken
    branch at e; the missing-PC-stack guard dropped or widened; an
    unrelated depth limit on loop-back;
  - Equivalent survivors: P > e_out − 3 changed to − 2 or − 4 (implied by
    the end rule, O7-1, which DOMAIN_V7 now notes); an rx < 16 check on
    do_lce (rx ≠ 0 is already unsupported); the loop rule skipped when the
    condition is unknown (that gives unsupported_state too, without
    change).
  - The mutant that removed do_lce_r from the `known_op` switch failed to
    build under -Wswitch -Werror. The runtime variant (`is_do` without
    do_lce_r) was killed.
  - The source was restored and checked with `cmp`.

## Evidence

- DOC (full table with page citations in NOTES_V7.md):
  - TR pp. A-58/A-59 (Type 12 forms, RELADDR relative to the DO address,
    a 16-bit count);
  - UM p. 3-25 (b = the instruction after the DO is pushed on the PC
    stack) and Tables 3-9/3-10, p. 3-26 (loop-back and termination);
  - UM pp. 3-28…3-32 Tables 3-11…3-14 (short loops run the body n times);
  - UM pp. 3-32 and 3-34 (six levels), p. 3-35 (LCNTR = 0 means 2³²);
  - UM p. 3-27 (General Restrictions); UM pp. 3-20/3-21 (DO in a delay
    branch);
  - UM pp. 3-33…3-35 (pops and the CURLCNTR decrement at e − 2: the
    representation difference, HV-lcnt).
- TEST: the commands above at the reported commit.

## Manual check: no disagreement with DOMAIN_V7

Observations only, each with a minimal example in NOTES_V7.md:
- O7-1: P ≤ e_out − 3 follows from e ≤ e_out − 3 and e > P. Equivalent
  mutants confirm this; DOMAIN_V7 now says so too.
- O7-2: a slot pending at a loop end follows the slot bookkeeping, and the
  loop is not tested. This is unreachable in the domain.
- O7-3: a loop stack with no PC stack entry gives unsupported_state at its
  end and at a nested DO. This is a lab rule for constructed machines.
- O7-4: settled by the §3 address-bound amendment; both e = 0xFFFFFF
  cases are tested, plus a branch at e.
- O7-5 (**question for the coordinator**): on a DO, the lane ignores rn,
  ry, ireg, ra, rs, rxa and rya and checks only the fields the amendment
  lists. If "any other field" was meant to cover these, it is a
  one-line change. Integration cannot see the difference.
- O7-6: the UM p. 3-25 "last instruction resides at location e − 2"
  wording is ambiguous; it does not affect the model.
- O7-7: away from the loop end, the v0.4 branch waiver of the bound
  stays.
- O7-8: remaining 0 in a constructed machine exits like remaining 1.

## Uncertainty

- HV-lcnt: CURLCNTR / loop-stack timing differs from `remaining`. It is not
  observable in v0.7.
- The nesting distance (3) and the ban on branches in loops are lab
  rules, stricter than the UM.
- n = 0 (2³² passes) and n > 0xFFFF from a register stay excluded.

## Blockers

- None. Scratch work was in a lane-named directory only
  (`machine-v7/`).

## Next check

- Integration v7: link lab_machine with the real lab_decoder and replay
  the lab.v7ops.v1 rows (do_lce/do_lce_r: `loops_in`/`loops_out`,
  `stack_in`/`stack_out`, `next`; the `step_end` rows) and the
  lab.v7kernels.v1 rows including `max_loops`. The runner's `loops`
  command must map to Machine::loop_stack, innermost last.

# Machine lane handoff (contract v0.8, D-027)

- Branch: lab/machine. Base commit: 275b542 (main: contract v0.8 cc84bde,
  the DOMAIN_V8 §4 amendment e69634b, the §1 clarification a0a6dfe and
  later integration-only commits), fast-forwarded.
- Paths changed (machine/ only): CMakeLists.txt, execute_v8.cpp,
  NOTES_V8.md, HANDOFF.md, tests/check_v8.hpp, tests/gen_v8.hpp,
  tests/ref_v8.hpp, tests/stub8.hpp, tests/stub_decoder_v8.cpp,
  tests/alu_v8.cpp, tests/cop_v8.cpp, tests/fields_v8.cpp,
  tests/random_v8.cpp, tests/v7same_v8.cpp.
- Provides: `lab::v8::execute`, `step` and `run` in lab_machine. The object
  references `lab::v8::decode` (decoder lane) as an external symbol only.
  The test stub (`machine_stub_decoder_v8`, made-up tag 0xDB) is never
  linked into lab_machine. No new dependencies.
- CTest names: machine.v8.alu, machine.v8.cop, machine.v8.fields,
  machine.v8.random, machine.v8.v7same.
- v0.1 to v0.7 sources and tests are unchanged.

## What changed

- execute_v8.cpp = execute_v7.cpp in `lab::v8`, plus the 22 D-027 ALU
  computes in one function `compute_v8()`. They are shared by the
  standalone path (IF c) and the cop path of rts / jump_pc6 / call_pc6,
  so the v0.6/v0.7 field, register, sequence, loop and condition rules
  apply unchanged.
- Fixed point: exact 64-bit sums for AC and AV, AOS ∨= AV. CLIP rejects
  0x80000000 in either operand.
- Float ABS/NEG/MIN/MAX on N0. NEG rejects +0.
- Conversions use integer shifts of the significand only. FIX rounds to
  nearest with ties to even; TRUNC rounds toward zero; FLOAT truncates to
  binary32.
- Amendment e69634b: TRUNC with −1 < v < 0 is unsupported_number, and the
  scale is checked first, also for a zero operand.
- Clarification a0a6dfe: unused register fields are ignored, and a used
  field > 15 is bad_register. The code already did this; there are
  explicit tests now.
- Order of checks, manual table and observations: NOTES_V8.md.

## Commands

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    CC=gcc-13 CXX=g++-13 cmake -S . -B <fresh-dir> -DCMAKE_BUILD_TYPE=Release
    cmake --build <fresh-dir> --parallel 4 && ctest --test-dir <fresh-dir> --parallel 4
    ./build/machine/machine_v8_random_test <seed> <count>
    ./build/machine/machine_v8_v7same_test <seed> <count>

## Results (TEST, 2026-12-27, Ubuntu 24.04, GCC 13.3.0, g++-13)

- Debug (scripts/test.sh, at 275b542 plus this work): 275/275 passed, with
  the module.* tests skipped as before. 0 compiler warnings. All 5
  machine.v8.* tests passed.
- Release (fresh tree under the scratchpad, -O3 -DNDEBUG): 275/275 passed,
  0 warnings.
- machine.v8.alu: 924 status/value checks, plus aliasing, IF c, the
  post-overflow condition and unused-field blocks.
  - Amendment cases: TRUNC −0.5, just above −1, −2⁻¹²⁶ and −0.75 (BY −2)
    are rejected; −1, just below −1 and +0.75 are accepted. FIX of −0.4999…
    → 0 and of −0.99… → −1. FIX / TRUNC +0 BY 128 and FLOAT 0 BY 128 are
    unsupported_number.
  - Clarification cases: comp_i32 with rn = 3 or rn = 99 → ok, R3
    unchanged. not_i32 with rx = 1, ry = 17 → ok. Every one-operand op with
    ry ≥ 17 matches ry = 0. A used rn/rx/ry of 16 or more → bad_register.
- machine.v8.cop: all 22 ops × 49 operand pairs × both AC values × 3
  branch forms equal the standalone result plus the branch. Hand cases
  for ELSE, ordering, fields and step/run.
- machine.v8.fields: 222 720 sweep cases.
- machine.v8.random, seed 21065, 200k:
  - 133 223 v0.8 computes;
  - for each op ≥ 1438 ok, ≥ 115 bad_register, ≥ 176 unsupported and
    ≥ 645 unsupported_state;
  - unsupported_number 137 to 2019 for each op whose domain can fail;
  - carry flips on both AC inputs for all three adders (≥ 433 each);
    2679 overflows; 7190 cop runs and 1623 cop domain errors.
  - Extra seeds 1 and 7 with 1M cases each passed (before the amendment).
- machine.v8.v7same, seed 21065, 200k: ok 44 564, unsupported 11 585,
  bad_register 11 874, unsupported_number 7028, bad_address 3214,
  unsupported_state 86 735, bad_sequence 35 000. v8 = v7 on every case.
  Seed 3 with 1M cases also passed.

## Mutation check (lane, scratch tree only)

- Script: `machine-v8/machine_v8_mutate.py` in the session scratchpad. It
  runs on a copy of the worktree (`machine-v8/src`, Release build
  `machine-v8/mbuild`) and restores execute_v8.cpp in try/finally.
  `cmp` against the worktree file was identical before the run, after
  pass 1 and after pass 2.
- **Interruption:** an earlier run was stopped by another lane's
  `kill -INT $(pgrep -f "python3 mutate.py")` (coordinator incident
  report). That left a mutant (xor → or) in the scratch copy; the worktree
  was never touched. A second early run was on pre-amendment source. Both
  were discarded. The counts below are from one complete run on a fresh
  copy of the final source, with a uniquely named script.
- **Pass 1: 68 mutants, 64 killed, 4 survivors.**
  - 48 were killed by the tests: alu and random each kill all 48, cop 18,
    fields 10 (overlapping sets).
  - 16 were killed at compile time by the static_asserts.
  - The 4 survivors are equivalent:
    - `MAX: > → >=`: equal int32 values have equal bits.
    - `CLIP: |x| < |y| → <=`: at |x| = |y|, x already equals ±|y| with
      the sign of x.
    - `CLIP: the sx = 0 branch returns |y|`: that branch is reached only
      when |y| ≤ |x| = 0.
    - `FIX: shift limit 25 → 24`: a 25-bit shift gives q = 0 and
      rem < half either way.
- **Pass 2: the 16 compile-killed mutants rebuilt with the static_asserts
  disabled. 15 were killed by tests** (alu and random each kill all 15;
  cop kills the two rounding ones). This covers the FIX/TRUNC bounds, the
  ties, the TRUNC −1 < v < 0 rule (5 mutants), the FIX shift and sign, and
  the FLOAT bounds, rounding and magnitude.
  - `FIX ignores scale` still fails to compile, from -Werror on the now
    unused `by`. It is a compile kill only. The same rule as runtime
    mutants (`float scale ignored`, `scale upper 128`, …) is killed by alu,
    cop, fields and random.
- Logs: `machine-v8/mut_final.log`, `machine-v8/mut_final_nosa.log`.

## Evidence

- TEST: the commands above at the final commit.
- DOC: UM / TR pages cited in NOTES_V8.md, with one row per DOMAIN_V8 rule.
- Independent reference: tests/ref_v8.hpp. It uses a ripple-carry adder
  and exact binary64 conversions, and reaches v0.7 behaviour through ref7.
  It shares no code with execute_v8.cpp.

## Uncertainty

- HV-fixtie, HV-cvtaf, HV-sub, HV-float40 and HV-truncneg are still
  hardware-unverified readings. The lab follows DOMAIN_V8.
- The 40-bit FLOAT result keeps the 32 MSBs (truncated). Its 8 hidden LSBs
  are modelled as zero and cannot be seen in scope.

## Blockers

- None for the machine lane.

## Next check

- Integration G3g: replay the oracle lab.v8ops.v1 rows through
  lab::v8::execute with the real decoder. Expect bit-identical results,
  and unsupported_number exactly on the rows the oracle rejects (including
  TRUNC −1 < v < 0 and scale-first).

# Machine lane handoff (contract v0.9, D-029)

- Branch: lab/machine. Base commit: e6f28f0 (main: contract v0.9,
  contract_v9.hpp, DOMAIN_V9.md), fast-forwarded.
- Paths changed (machine/ only): CMakeLists.txt, execute_v9.cpp,
  NOTES_V9.md, HANDOFF.md, tests/check_v9.hpp, tests/gen_v9.hpp,
  tests/ref_v9.hpp, tests/stub9.hpp, tests/stub_decoder_v9.cpp,
  tests/dag_v9.cpp, tests/random_v9.cpp, tests/v8same_v9.cpp,
  tests/seq_v9.cpp, tests/fields_v9.cpp.
- Provides: `lab::v9::execute`, `step` and `run` in lab_machine. The object
  references `lab::v9::decode` (decoder lane) as an external symbol only.
  The test stub (`machine_stub_decoder_v9`, made-up tag 0xDC) is never
  linked into lab_machine. It does not use decoder code or the V9 kernels
  file. No new dependencies.
- CTest names: machine.v9.dag, machine.v9.random, machine.v9.v8same,
  machine.v9.seq, machine.v9.fields.
- v0.1 to v0.8 sources and tests are unchanged.

## What changed

- `execute_v9.cpp` is `execute_v8.cpp` in `lab::v9`, plus the 11 D-029
  moves in `dag_move()`:
  - Type 3 / Type 4 pre- and postmodify;
  - the UM p. 4-10 circular update in exact int64, inside the DOMAIN_V9 §3
    domain;
  - I7 postmodify and Type 4 postmodify with L ≠ 0 → unsupported_state;
  - dag_load_imm / dag_load_abs / dag_store_abs, where a B write also sets
    I and an L write changes only L.
- Type 15 dm_load / dm_store no longer reject L ≠ 0. This is the only v0.8
  behaviour change.
- Order of checks (DOMAIN_V9 §4): unsupported → bad_register →
  unsupported_state (§3 order) → bad_address. I and the access are
  committed together, after all checks.
- Manual table, observations O9-1…O9-6 and the reference design:
  NOTES_V9.md.

## Commands

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    CC=gcc-13 CXX=g++-13 cmake -S . -B <fresh-dir> -DCMAKE_BUILD_TYPE=Release
    cmake --build <fresh-dir> --parallel 4 && ctest --test-dir <fresh-dir> --parallel 4
    ./build/machine/machine_v9_random_test <seed> <count>
    ./build/machine/machine_v9_v8same_test <seed> <count>

## Results (TEST, 2026-12-28, Ubuntu 24.04, GCC 13.3.0, g++-13)

- Debug (scripts/test.sh, at e6f28f0 plus this work): 343/343 passed
  (module.* skipped as before), 0 compiler warnings.
- Release (fresh tree in the scratchpad, -O3 -DNDEBUG): 343/343 passed,
  0 warnings.
- machine.v9.dag: hand cases with page citations, all passed. They cover:
  - 22 circular update cases, including every wrap edge in the task list;
  - Figure 4-4 forwards and backwards;
  - 14 circular rejections × load/store;
  - every I7 / Type 4 L ≠ 0 / bad_address / precedence case;
  - unused fields;
  - all dag ops × classes.
- machine.v9.random, seed 21065, 200k: 0 mismatches.
  - For each new op: ≥ 1457 ok, ≥ 1022 unsupported, ≥ 179 bad_register,
    ≥ 321 bad_address (where possible), ≥ 5001 unsupported_state for the
    postmodify ops, and 0 for the others.
  - 4487 circular ok, of which 981 wrapped up and 901 wrapped down.
  - 4161 B writes and 141 Type 15 ok cases with L ≠ 0.
  - Seeds 1 and 7 with 1M cases each passed (Release).
- machine.v9.v8same, seed 21065, 200k: v9 = v8 on every case. Outcomes:
  ok 86 382, unsupported 9054, bad_register 7987, unsupported_number
  14 927, bad_address 1017, unsupported_state 61 322, bad_sequence 19 311.
  753 relaxed Type 15 cases, of which v8 rejects 712. Seeds 1 and 7 with
  1M cases each passed.
- machine.v9.seq: all passed.
- machine.v9.fields: 190 464 sweep cases, all passed.

## Mutation check (scratch copy only, not committed)

- The script is in the scratchpad (machine-v9/mutate.py). It restores
  execute_v9.cpp in try/finally and checks it with cmp: "restored, cmp
  clean: True". The post_index static_asserts are disabled in every
  mutant, so the tests have to do the killing.
- **48 mutants, 47 killed, 1 equivalent survivor.**
  - Killed: every circular bound (L, B + L, I < B, I ≥ B + L, |M| < L and
    its removal), both wrap comparisons and both wrap signs, L ≤ 1 treated
    as linear, the linear sign, and Type 4 wrapping.
  - Also killed: the B→I rule (removed, L→I, I→B), dag register
    selection, I7 (removed, moved to I6, extended to premodify), I updated
    before the access check, premodify ignoring M or wrapping, the
    postmodify address, sext6 (bit and width), M read as unsigned, the
    Type 4 imm check (removed, > 64), the dag-field checks, the mreg / rn /
    ireg register checks, the Type 15 L check put back (killed by v8same,
    dag, random and seq), the access rw check, dag_store_abs storing I,
    dag_abs checked as a load, store_post6 as a premodify, load_pre6 as a
    store, M read from ireg, B read from mreg, dag_load_imm to I only, and
    status touched by a move.
  - The first attempt at "Type 4 wraps" (deleting the `!circ` line) was
    killed by -Werror (unused parameter). A compiling variant
    (`!circ && l == 0xffffffff`) was killed by dag, random and seq.
  - The survivor is `mod >= 0` → `mod > 0`. It is equivalent inside the
    domain (O9-4).

## Evidence

- TEST: the commands above at this commit.
- DOC: UM pp. 4-2, 4-6, 4-7, 4-9 (Figure 4-4), 4-10, 4-11 and 4-12; TR
  pp. A-33…A-36, A-63 and A-69. Each rule is confirmed in the NOTES_V9.md
  table.
- HYP, kept as in DOMAIN_V9: L writes change neither I nor B (HV-lwrite).
  The domain restrictions B + L ≤ 2³² and B ≤ I < B + L are lab choices,
  narrower than UM p. 4-9.

## Uncertainty

- The HV-* rows in DOMAIN_V9 §6 are excluded or HYP; this lane did not
  measure them.
- O9-1 (a dag field on a non-dag op → unsupported; mreg and Type 3 imm are
  ignored) is my reading of "leave every other field at its default".
  Integration cannot observe it, because the decoder only emits defaults.

## Blockers / requests for the coordinator

- None blocking.
- Citation nit (O9-2): DOMAIN_V9 §3 cites UM 4-2 for L ≤ 2³¹ − 1. The bound
  is printed on UM p. 4-11.
- Optional: confirm O9-1, or ask for "ignore dag on non-dag ops". The
  minimal example is `{op = dm_load, dag = Dag::b}`: today it returns
  unsupported.

## Next check

- Integration: link lab_machine with the real lab::v9 decoder, run the V9
  kernels and the A9 oracle rows, and expect bit-identical I/M/L/B, R and
  DM. Rows with a circular postmodify outside the domain should map to
  unsupported_state here.

# Machine lane handoff (contract v0.10, D-030)

- Branch: lab/machine. Base commit: 8b34f76 (main: contract v0.10 5fe3799
  plus the O10-1 DATAEX amendment), fast-forwarded from f1989a6.
- Paths changed (machine/ only): CMakeLists.txt, execute_v10.cpp,
  NOTES_V10.md, HANDOFF.md, tests/check_v10.hpp, tests/gen_v10.hpp,
  tests/ref_v10.hpp, tests/stub10.hpp, tests/stub_decoder_v10.cpp,
  tests/shift_v10.cpp, tests/random_v10.cpp, tests/cop_v10.cpp,
  tests/v9same_v10.cpp, tests/fields_v10.cpp.
- Provides: `lab::v10::execute`, `step` and `run` in lab_machine. The object
  references `lab::v10::decode` (decoder lane) as an external symbol only.
  Test stub `machine_stub_decoder_v10` (made-up tag 0xDD) is never linked
  into lab_machine. No decoder code and no V10 kernels file used. No new
  dependencies.
- CTest names: machine.v10.shift, machine.v10.random, machine.v10.cop,
  machine.v10.v9same, machine.v10.fields. v0.1–v0.9 unchanged.

## What changed

- `execute_v10.cpp` = `execute_v9.cpp` in `lab::v10` plus `shifter()` for
  the 30 ops (DOMAIN_V10 §3–§4): operand domains (counts −31..31, positions
  0..127, fields 1 ≤ len6, bit6 + len6 ≤ 32, Ry[31:12] = 0) →
  unsupported_number; fill / rotate; OR forms; btst writes no register;
  only sv / sz / ss written (ss = 0, sv = n > 0 for shifts, sz of OR forms
  = final value); *_r as cop of rts / jump_pc6 / call_pc6 incl. ELSE; *_i
  never a cop; false IF c skips the domain; imm ≥ 4096 and the O10-1
  DATAEX rule are field checks (first). Unused register fields ignored
  (btst rn, *_i ry, *_r imm), matching the oracle-lane fixed rows.
- Manual confirmations, HYP notes and observations: NOTES_V10.md. Nothing in
  TR B-63…B-85 / UM 2-41…2-46 contradicts the contract. The two HYP
  readings (sv = n > 0 per TR vs UM "significant bits"; sz of OR shifts =
  final Rn) are exactly what the contract states. sz of OR FDEP is DOC
  ("output operand").

## Commands

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    ./build/machine/machine_v10_random_test <seed> <count>
    ./build/machine/machine_v10_v9same_test <seed> <count>

## Results (TEST, 2026-12-28, Ubuntu 24.04, GCC 13.3.0, g++-13, Debug)

- scripts/test.sh: 365/365 passed (3 upstream module tests skipped as
  before), no warnings.
- machine.v10.random (21065, 200000): pass; every shifter op has ok,
  unsupported, bad_register, unsupported_number and unsupported_state
  outcomes, sv/sz = 1 results, and (*_r) ok cop runs.
- machine.v10.v9same (21065, 200000): pass; ok=87459, bad_address=31691,
  unsupported_state=46368, bad_sequence=6353; sv/sz/ss never change.
- machine.v10.fields: 1833984 cases, pass. machine.v10.shift and .cop pass.

## Mutation check (scratch copy only, not committed)

- 38 mutants of execute_v10.cpp, applied to a scratch copy with exact
  string replacement, restored in `finally` and checked with cmp after
  each (scratch copy verified identical to the worktree at the end).
- 38/38 killed by the machine.v10.* tests. 4 of them (lshift sign fill,
  rot direction, fdep_se sign, len-32 mask) and 3 others are also rejected
  at compile time by the static_asserts; those 7 were re-run with the
  shifter static_asserts stripped and all 7 were killed by the tests.
- Includes a v0.9-path mutant (fixed ALU clears sv), killed by v9same and
  random.

## Evidence

- TEST: the commands above at this commit.
- DOC: TR pp. B-63…B-85, UM pp. 2-41…2-47 (NOTES_V10.md table).
- HYP (contract): sv for shifts (HV-shsv), sz of OR shifts (HV-orsz).

## Uncertainty

- Off-domain behaviour (|n| ≥ 32, negative positions, len6 = 0, off-scale
  fields, the shf8 reading of Ry) is excluded, not modelled.
- ALU / multiplier flag preservation across shifter ops follows the
  contract (HV-shflags).

## Blockers / requests

- None. O10-1 is now on main and implemented as specified.

## Next check

- Integration with the real lab_decoder for v0.10 words (Type 2 CU = 10,
  Type 6) once the decoder lane delivers; g3v10.sh.

# Machine lane handoff (contract v0.11, D-033)

- Branch: lab/machine. Base commit: 8801cce (main: D-033 contract v0.11).
- Paths changed (machine/ only): CMakeLists.txt, execute_v11.cpp,
  NOTES_V11.md, HANDOFF.md, tests/check_v11.hpp, tests/stub11.hpp,
  tests/stub_decoder_v11.cpp, tests/ref_v11.hpp, tests/rnd32_v11.cpp,
  tests/mode1_v11.cpp, tests/v10same_v11.cpp, tests/random_v11.cpp,
  tests/v10vec_adapter_v11.cpp.
- Provides: `lab::v11::execute`, `step` and `run` in lab_machine. The object
  references `lab::v11::decode` (decoder lane) as an external symbol only.
  Test stub `machine_stub_decoder_v11` (made-up tag 0xDE) is never linked
  into lab_machine. No new dependencies.
- CTest names: machine.v11.rnd32, machine.v11.mode1, machine.v11.v10same,
  machine.v11.random, machine.v11.v10vec.shift, machine.v11.v10vec.cop,
  machine.v11.v10vec.fields, machine.v11.v10vec.random. v0.1–v0.10 unchanged.

## What changed

- `execute_v11.cpp` = `execute_v10.cpp` in `lab::v11`, with F40 arithmetic on
  w = r << 8 | x: RN_p with p = 24 (RND32 = 1, x flushed on input, result x = 0)
  or p = 32 (RND32 = 0, all 40 bits in and out); exact uint64 products; exact
  sums for exponent difference ≤ 31 and a proved sticky reduction above
  (NOTES_V11.md). FLOAT exact in 40 bits in both modes. Fixed-point results,
  loads and load_imm write x = 0; stores write r. MODE1 required-0 bits →
  unsupported_state first in execute() and step(). mode1_store_abs /
  mode1_store as dm_store_abs / dm_store (Type 15).
- No host floating point; no 128-bit integers.

## Commands

    LAB_JOBS=4 bash scripts/test.sh
    ./build/machine/machine_v11_random_test <seed> <count>
    ./build/machine/machine_v11_v10same_test <seed> <count>

## Results (TEST, 2026-12-28, Ubuntu 24.04, GCC 13.3.0, g++-13, Debug)

- scripts/test.sh (LAB_JOBS=4): 476/476 passed (14 upstream module tests
  skipped, as before: they need the external fork checkout), no warnings.
- machine.v11.v10same (21065, 200000): pass, no mismatch with lab::v10
  (execute and step; half the cases with random carried MODE1 bits; 6-op
  float sequences keep x, so FLOAT's x reaches RND32 = 1 consumers).
- machine.v11.v10vec.*: every machine.v10.shift / cop / fields vector and the
  ref10 random sweep (21065, 200000) pass on lab::v11 through the adapter,
  with x = 0 and mode1 unchanged after every call (FLOAT excepted).
- machine.v11.random (21065, 200000): pass against the exact 768-bit
  reference in both modes; per-op ok / unsupported_number / x ≠ 0 /
  modes-differ coverage guard met.
- machine.v11.rnd32: the pinned studio row 3e29667c · be277555 gives
  bcdd9efd:f3 → DM bcdd9efd under RND32 = 0 and bcdd9efe under RND32 = 1
  (OBS values in integration/studio_kit/observed/t2-20261228-182048.tsv,
  lab_gain_f32 pred7). FLOAT 0x7fffffff → ·0.75 / ·0.25 → FIX gives
  5fffffff / 20000000 under RND32 = 0, matching the q31_pan edge:in=7fffffff
  observed outputs (5fffff80 / 1fffffe0 under RND32 = 1, the v0.10 values).
- Mutation check (scratch backup, restored, cmp verified): 8/8 mutants of
  execute_v11.cpp killed (2 by static_assert).

## Evidence

- TEST: the commands above at this commit.
- DOC: UM pp. 2-5, 2-15, 2-33, 5-40; TR pp. B-26, B-39, B-41, Table E-6
  (NOTES_V11.md table).
- OBS (consistency only, not a replay): the gain_f32 pred7 and q31_pan
  edge:in=7fffffff rows above.

## Uncertainty

- RND32 = 0 itself is HYP-R1 (not read back; HV-mode1bits).
- O11-1: FIX of |v| = 2³¹ − 1/2 (only reachable with x ≠ 0) is excluded
  (unsupported_number), a conservative reading; see Requests.
- The full 136-row studio replay is the coordinator's (integration/); I did
  not run it.

## Requests to the coordinator

- **O11-1 (contract ambiguity).** DOMAIN_V8 §4 / V11 §3.2 admit
  2⁻¹²⁶ ≤ |v| < 2³¹ but do not say what FIX gives when rounding reaches
  2³¹. Minimal failing example: RND32 = 0, R0 = 4effffff:ff
  (v = 2³¹ − 1/2), `R1 = FIX F0` → round-to-even 2³¹ (not an int32); the
  negative 0xceffffff:ff → −2³¹ (the v0.10 overflow value). Implemented as
  unsupported_number for |round(v)| ≥ 2³¹; please confirm or amend so the
  oracle lane agrees.
- O11-2 (minor): run() with an invalid mode1 at pc == stop_pc returns ok,
  0 steps (§2 names only step/execute).
- Table E-6 MODE1 bits 15/16 are on printed p. E-20 of the PDF with sha256
  2395faeb…; DOMAIN_V11 cites pp. E-18/E-19 (page offset only).

## Probe text fields (for integration/, DOMAIN_V11 §5)

- `MODE1` hex8 (default 00010000) ↔ Machine::mode1; `X0`…`X15` hex2
  (default 00) ↔ Machine::x[k]. Print MODE1 always, X<k> only when nonzero.
  T2b replay under R1: MODE1=00000000. Details in NOTES_V11.md.

## Next check

- Integration: replay the 17 T2 kernels on lab::v11 with MODE1=00000000
  (expect 136/136 per D-033), and three-way with the decoder (Type 14/15
  UREG 0x7B) and oracle lab.v11ops.v1 rows, including the O11-1 rows.

# Machine lane handoff (contract v0.11 amended, D-034)

- Branch: lab/machine. Base: 898c9e3 plus the merge of 1383164
  (integration/g2, D-034) as 50a0910.
- D-034 makes `lab::v11::mode1_default` = `mode1_pulsar2` = 0x000014FC
  (RND32 = 0), so `Machine{}` no longer has RND32 = 1. The D-033 word is
  `mode1_v10` = 0x00010000. execute_v11.cpp is unchanged; no semantics change
  is needed (0x14FC passes the §2 check, and its extra bits are carried).
- Paths changed (machine/ only): tests/check_v11.hpp (from10 default
  parameter and `rnd32_1` now `mode1_v10`), tests/v10same_v11.cpp:53,
  tests/v10vec_adapter_v11.cpp (mode1 check and comment), tests/rnd32_v11.cpp
  (new case), NOTES_V11.md (API default, runner text default, T2b and v0.10
  replay notes, tests table), HANDOFF.md.
- Swept machine/ for other uses of the default as "RND32 = 1".
  random_v11.cpp default-constructs a Machine but sets mode1 explicitly.
  mode1_v11.cpp and rnd32_v11.cpp use sentinel_machine(mode1), which is
  explicit. No other v11 test relies on Machine{}. The v0.1-v0.10 notes keep
  A-8 (RND32 = 1); they are frozen and still correct for those contracts.
- New case, in machine.v11.rnd32 as `default_mode1_d034`:
  - `Machine{}.mode1 == 0x000014FC`.
  - A default machine runs the pinned row mul_f32 3e29667c · be277555 and
    gets bcdd9efd:f3, the same as MODE1 = 0.
  - After resetting mode1, the whole machine equals the MODE1 = 0 machine,
    and mode1 is unchanged.
  - `mode1_v10` gives bcdd9efe:00.

## Commands

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh

## Results (TEST, 2026-12-28, GCC 13.3.0, Debug)

- scripts/test.sh: 512/512 passed, 0 failed, no compiler warnings.
- All machine.v11.* pass (rnd32, mode1, v10same, random,
  v10vec.{shift,cop,fields,random}). Before this change rnd32, v10same and
  v10vec.random failed after the merge.
- 18 skipped, all for environment reasons (upstream checkout or
  LAB_SNDPULSAR_FORK_DIR absent):
  - the 14 module tests skipped before;
  - 4 newer tests that came with the merged main, not from machine/:
    module.kmod.mode1_link3(_fork) and
    integration.studio_kit.t2b.rehearsal(.wrongmode).
  - No machine test is skipped.

## Uncertainty

- None new. HYP-M1 (carried bits change nothing) is the contract's statement,
  and the machine implements it as before. The rnd32 case checks it only for
  0x14FC on one float row; the random carried-bit sweeps in v10same and
  machine.v11.random cover it more broadly.

## Next check

- integration.studio.t2b.replay_v11 passes on this merge. Next: the
  coordinator's three-way check with the default MODE1.

# Machine lane handoff (contract v0.12, D-039)

- Branch: lab/machine. Base commit: 33ef08a (coord/v12, D-039), fast-forwarded from 101ca4d with
  `git merge --ff-only 33ef08a`.
- Implements `lab::v12::execute / step / run` (include/lab/contract_v12.hpp) per DOMAIN_V12.md:
  `Machine::unknown` with the §1 write, sticky, canonical and condition rules; the lifted cases L1-L10
  (§2, §3) and every "not lifted" case still rejected as in v0.11. `lab::v12::decode` = `lab::v11::decode`.
  Readings, rule citations, error order, ambiguities: machine/NOTES_V12.md.
- Paths changed (machine/ only):
  - new: execute_v12.cpp, NOTES_V12.md, tests/check_v12.hpp, tests/lifted_v12.cpp, tests/unknown_v12.cpp,
    tests/brute_v12.cpp, tests/v11same_v12.cpp, tests/snap_v12.hpp, tests/v11ref_v12.cpp,
    tests/v11vec_adapter_v12.cpp;
  - changed: CMakeLists.txt (G3k block, appended), HANDOFF.md.
  - execute_v2…v11.cpp and every older test are unchanged.
- No new dependencies. tests/v11ref_v12.cpp compiles execute_v11.cpp a second time with
  `-Dv11=v11ref` (an OBJECT library), so the v0.11 test sources can run v12 and the frozen v0.11 side by
  side; it is test-only and never part of lab_machine.

## Commands

    cd <worktree>
    LAB_JOBS=4 bash scripts/test.sh                                   # Debug, ./build, gcc-13
    rm -rf build-release
    CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
    cmake --build build-release --parallel 4
    ctest --test-dir build-release --output-on-failure --parallel 4
    ctest --test-dir build -R 'machine\.v12\.'                        # the v0.12 lane tests only
    ./build/machine/machine_v12_v11same_test <seed> <count>           # extra seeded runs
    ./build/machine/machine_v12_brute_test <seed> <count>

## Results (TEST, 2026-12-29, Ubuntu 24.04, GCC 13.3.0, both trees /usr/bin/g++-13)

- Debug (`LAB_JOBS=4 bash scripts/test.sh`): 529/529 passed, 0 failed, no compiler warnings
  (483 s). 20 skipped, all environment-dependent and none from machine/ (the 13 module upstream /
  fork / sharc_dis tests and the 7 integration.studio_kit rehearsal tests). 12 new machine.v12.* tests,
  all pass.
- Release (clean build-release, -O3 -DNDEBUG, g++-13): 529/529 passed, 0 failed, no compiler warnings
  (240 s); the same 20 environment skips; all 12 machine.v12.* pass.
- Seeds and counts: machine.v12.v11same seed 21065, 250000 cases (v11-domain / lifted rows per family:
  shift, bit, field, fix, add, mul, mf, dag, gen10, all above the coverage guard); machine.v12.brute
  seed 21065, 300000 cases (50398 in the V10 domain, 249602 lifted); also run once with v11same
  400000 cases, seed 21065: pass.
- v11 vectors through v12 (adapter call counts, compared equal / lifted / rejected by both): rnd32
  107 / 4 / 11, mode1 249 / 0 / 144, v10vec.shift 19951 / 213 / 200, v10vec.cop 3232 / 5582 / 309; the
  random and v10same sweeps run 200000 seeded cases each (seed 21065).
- Mutation check: 15 mutants of execute_v12.cpp (NOTES_V12.md table), each caught (5 by static_assert,
  10 by machine.v12.lifted / unknown / brute).

## Evidence

- TEST: the commands above at the commit this section ships in.
- OBS: lifted values from the T3 round 1 / round 2 tables (read as data): the shifter, bit and field rows
  and the t3_prec, trunc and zero-sign rows are expected values in machine.v12.lifted.
- DOC: TR pp. B-39/B-40 (FIX/TRUNC), B-65 (LSHIFT), B-70 (BCLR), B-75…B-85 (FDEP/FEXT); UM p. 4-10
  (circular update). Flag values the contract marks unknown are not taken from the TR.
- HYP (contract): +0 for every exact zero sum (HV-zsum); the L6 az / an values.

## Uncertainty

- D12-1 (NOTES_V12.md): TR p. B-40 sets AI when a non-saturating FIX result overflows; DOMAIN_V12 L4
  fixes ai = 0 at R = ±2³¹. Implemented as the contract; recommend ai unknown until HV-fix40edge.
- A12-4: dual ALU ops with exactly one zero part use the DOMAIN_V4 OR rule (an can be 1). The oracle may
  read L6 literally (an = 0); a mismatch there is a contract question, not a machine bug.
- The condition rule enumerates at most 16 assignments; it is exact, not a heuristic.

## Blockers

- None. Ambiguities A12-1…A12-6 are implemented conservatively (reject or unknown) and listed with minimal
  examples in NOTES_V12.md for a coordinator ruling.

## Next check

- Coordinator: rulings on A12-1…A12-6 and D12-1.
- Integration: lab::v12 vs the oracle's lab.v12ops.v1 rows (both unknown lists compared), and the T3 /
  T3r2 replays on lab::v12 (every lifted-case row supported). The runner `UNK=` field (§4) maps 1:1 to
  `Machine::unknown` in Status field order.

## v0.12 update: coordinator rulings O12-1 / O12-2 (coord/v12 7b30ffc)

- `git merge --ff-only 7b30ffc` fails: 7b30ffc and c2e833d are siblings on 33ef08a. Not merged (no other
  merge form used). 7b30ffc touches only include/lab/DOMAIN_V12.md and integration/, no machine/ file.
- execute_v12.cpp already implements every ruling (O12-1 = A12-2 behaviour, O12-2 = the Flags sticky
  writers, carried flags by construction, L4/L5 without a MODE1 test, addsub az ORed); unchanged.
- Added tests in machine.v12.unknown (`o12_rulings`): O12-1 standalone / false / indeterminate
  condition / ELSE cop / step(); O12-2 old 0 / 1 / unknown × known 0 / known 1 / unknown contribution;
  carried flags through a false condition and an error; L4/L5 under RND32 = 1 and MODE1 0x14FC.
- Results (TEST): `ctest -R 'machine\.v12\.'` 12/12 in build (Debug) and build-release (Release),
  g++-13, no warnings. Earlier mutants M1 (sticky), M10 (AC read) and M12 are caught by the new cases too.

## v0.12 update: rulings at coord/v12 7b06b53 (D12-1 contract change)

- `git merge --ff-only 7b06b53` fails for the same reason (sibling of c2e833d); not merged. 7b06b53
  changes only include/lab/DOMAIN_V12.md.
- Implemented D12-1: L4 (FIX/TRUNC at R = ±2³¹) now writes ai unknown and ais unknown unless already 1;
  ac = as = 0 stay known (execute_v12.cpp, compute_v8). A12-1, A12-3…A12-6 were accepted as implemented.
- Tests: machine.v12.lifted (ai / ais unknown, ais already 1 stays known, ac / as known 0) and
  machine.v12.unknown (§1 example, ais old 0 / 1 / unknown; O12-2 known-1 contribution into an unknown
  aos for add_i32, sub_i32, add_ci_i32, sub_ci_i32).
- Results (TEST, 2026-12-29, g++-13): Debug `LAB_JOBS=4 bash scripts/test.sh` 529/529 passed, 0 failed
  (482 s); clean Release build-release 529/529 passed, 0 failed (240 s); 20 environment skips in each
  (module upstream/fork, studio_kit rehearsals), no compiler warnings; all 12 machine.v12.* pass.

## v0.12 fix: `_i` bit ops wrongly lifted (integration.v12.ops, 13 of 6497 rows)

- Bug: bclr_i / bset_i / btgl_i with p = s8(DATA8) < 0 returned ok; §2 keeps the V10 domain for every
  `_i` form. Fixed in execute_v12.cpp `shifter()`. Minimal example: `bset_i rn=2 rx=0 imm=fff`,
  MODE1 = 0, R0 = 0x12345678 → unsupported_number.
- Tests: machine.v12.lifted (bclr_i / bset_i / btgl_i / btst_i, p = −1 and −128 rejected; 0, 31, 32, 127
  accepted); machine.v12.v11same draws the `_i` bit ops and fails on any `_i` result that differs from
  v0.11 where v0.11 rejects. Mutant M16 (revert the fix) is caught by lifted and v11same. Why it was
  missed: NOTES_V12.md "Bug found by integration.v12.ops".
- Publication cleanup: the `cd` path in the v0.12 commands is now `cd <worktree>`; no other `/home/` or
  `~/` path in machine/ besides the documented `~/sharc-manuals` location.
- Results (TEST, 2026-12-29, g++-13): Debug `LAB_JOBS=4 bash scripts/test.sh` 529/529 passed, 0 failed;
  clean Release build-release 529/529 passed, 0 failed; 20 environment skips each, no compiler warnings;
  all 12 machine.v12.* pass.

# Machine lane handoff (contract v0.13, D-042)

- **Branch:** lab/machine. **Base commit:** main 5627bc4 (Contract v0.13, D-042), reached with
  `git merge main` (fast-forward from 0f11a00).
- **What this implements:** `lab::v13::execute / step / run` (include/lab/contract_v13.hpp) per
  DOMAIN_V13.md.
  - Part A flag rules F1–F11.
  - Part B forms:
    - B1: jump_pc6 IF cond with a cop and no ELSE;
    - B2: modify;
    - B3: conditional dm_load_post / dm_store_post;
    - B4: do_until, with the e − 2 termination test in step().
- Readings, rule table, error order, the six ambiguities and the mutation check are in
  machine/NOTES_V13.md.
- **Paths changed (machine/ only):**
  - new: execute_v13.cpp, NOTES_V13.md, tests/check_v13.hpp, tests/stub13.hpp,
    tests/stub_decoder_v13.cpp (TEST-ONLY stub of lab::v13::decode), tests/flags_v13.cpp,
    tests/forms_v13.cpp, tests/until_v13.cpp, tests/brute_v13.cpp, tests/v12same_v13.cpp;
  - changed: CMakeLists.txt (G3l block, appended) and HANDOFF.md. execute_v2…v12.cpp and every older
    test are unchanged.
- No new dependencies. `lab::v13::decode` is referenced as an external symbol (decoder lane).
  Integration must link lab_decoder's v13 decode, not the stub.

## Commands

    cd <worktree>
    LAB_JOBS=4 bash scripts/test.sh                                   # Debug, ./build, gcc-13
    rm -rf build-release
    CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
    cmake --build build-release --parallel 4
    ctest --test-dir build-release --output-on-failure --parallel 4
    ctest --test-dir build -R 'machine\.v13\.'                        # the v0.13 lane tests only
    ./build/machine/machine_v13_v12same_test <seed> <count>           # extra seeded runs
    ./build/machine/machine_v13_brute_test <seed> <count>

## Results (TEST, 2026-12-29, Ubuntu 24.04, GCC 13.3.0, both trees /usr/bin/g++-13)

- **Debug** (`LAB_JOBS=4 bash scripts/test.sh`): 565/565 passed, 0 failed, no compiler warnings (536 s).
  - 22 tests were skipped, all environment-dependent and none from machine/: the 13 module upstream /
    fork / sharc_dis tests, research.g21k.probeext.fixture, and 8 integration.studio_kit rehearsal
    tests.
  - The 5 new machine.v13.* tests pass.
- **Release** (clean build-release, -O3 -DNDEBUG, g++-13): 565/565 passed, 0 failed, no compiler warnings
  (267 s), with the same 22 environment skips.
- **After the full runs**, two test-only edits were made:
  - three more until_v13 cases (A13-3/4/5);
  - the v12same wild-op exclusion (see NOTES_V13.md).
  - Both trees were rebuilt, and `ctest -R 'machine\.v13\.'` passed 5/5 in Debug and in Release.
- **Seeds and counts:**
  - machine.v13.v12same, seed 21065, 250000 cases: 157183 v12-domain rows, 44945 of them with §1 flag
    changes; 28166 new-form rows; 64651 rejected by v12; 83357 with a random unknown set.
  - Extra v12same runs: seeds 7 and 99, 400000 cases each, pass.
  - machine.v13.brute, seed 21065, 300000 cases: 260476 with sv known, 39524 with sv unknown. Also
    seed 7 with 1000000 cases: pass.
- **Round 3 rows reproduced (OBS → TEST):**
  - The 46 flag-row runs of t3_shfl / t3_btfl / t3_fdfl / t3_fixfl / t3_mffl: 2248 known flag bits
    equal the record, and every flag a probe writes is known.
  - The t3_par, t3_cmov and t3_modw rows.
  - All 12 t3_dot / t3_dote1 / t3_dot4 rows. For k = 1..3, t3_dot gives k + 2 passes; t3_dote1 and
    t3_dot4 give k + 1.
- **Mutation check:** 20 mutants of execute_v13.cpp. 19 are caught. 1 (M17) is equivalent, so no test
  can catch it.

## Evidence

- **TEST:** the commands above at this commit.
- **OBS (data, not run):** integration/studio_kit/observed/t3r3-20261229-142157.tsv and the probe
  sources integration/studio_kit/t3r3/*.s. The row values are copied into the tests as data.
- **HYP:** the rules DOMAIN_V13 marks HYP are implemented as stated:
  - the other five conditions of B1/B3/B4;
  - B3 with L ≠ 0;
  - x = 0 with n ≥ 32 for F1/F3;
  - avs/ais at −2³¹;
  - mus/mis in F10.
- No manual text is quoted. oracle/ and the integration model / compare scripts were not read.

## Uncertainty

- Six ambiguities, A13-1 … A13-6 (NOTES_V13.md). Each was implemented on its literal or conservative
  reading and needs a ruling.
  - **A13-1:** or_ashift_r sv for n ≤ −32 is now known 0.
  - **A13-2:** the `_i` ashift / or_ashift forms keep the V10 sv rule that MM-002 refutes for the
    register form.
  - **A13-3:** do_until with e ≤ P is `bad_sequence`, not `unsupported_state`, and it comes before
    the DO domain checks.
  - **A13-4:** the e − 2 test sits after fetch / decode and before the instruction's own checks.
  - **A13-5:** inconsistent Loop records in input Machines.
  - **A13-6:** unused fields on modify / do_until.
- Only EQ (and L = 0 for B3) is observed for the new forms.

## Blockers

- None for the machine lane.
- The real `lab::v13::decode` (decoder lane) is needed for the integration runs; this lane tests
  through a stub.

## Next check

- Integration: replay the round 3 kernels through lab_decoder + lab::v13.
- Oracle lane: lab.v13ops.v1 rows, especially A13-1, A13-3 and A13-4.
- Coordinator: rulings on A13-1 … A13-6, A13-2 first.
- Hardware: an `_i` ASHIFT row, and the DOMAIN_V13 §7 checks.

## Addendum: coordinator rulings A13-1 … A13-6 (main 75ae906) and Q13-2 (main c830698)

- **Merges:** lab/machine merged main twice, first 75ae906 (merge 9f5fcef), then c830698
  (merge 6316542). Both merges change only include/lab/DOMAIN_V13.md.
- **Code change (execute_v13.cpp, `shifter`):**
  - **A13-1:** or_ashift_r sv is unknown for n ≤ −32. It stays 0 for −31 ≤ n ≤ 0 and unknown for
    n > 0.
  - **A13-2 / F2i:** ashift_i and or_ashift_i sv is unknown for n > 0 and 0 for n ≤ 0. lshift_i and
    or_lshift_i are unchanged.
- **Q13-2:** a negative discarded product keeps the v0.12 L8 rule in full. The code already did this,
  so nothing changed; a labelled test was added.
- **A13-3 … A13-6:** accepted as implemented, no change.
- **Confirmed readings, with no code change:**
  - B3: bad_register comes before the condition, and the condition before every DAG check, so a false
    condition with I7 is ok and does nothing.
  - B1: the cop's register fields are checked before bad_sequence.
  - B1: a delayed jump_pc6 with a cop and cond ≠ always is `unsupported`.
- **Tests:**
  - flags_v13: A13-1 at n = −31, −32, −40 and INT_MIN; F2i at n = −31, −1, 0, 1 and 31 for every
    `_i` shift; Q13-2 for both sign orders × sticky old 0 / 1 / unknown × rn = ra / rs.
  - brute_v13: the reference now includes A13-1.
  - v12same_v13: the exclusions are narrowed. ashift_r sv may change value. or_ashift_r, ashift_i
    and or_ashift_i sv may only become unknown; where they stay known they must equal v12.
- **Mutation check:** M21–M24 (the rulings reverted or overextended) are all caught; NOTES_V13.md has
  the details.
- **Results (TEST, 2026-12-29):** with the final sources, both trees pass 565/565, 0 failed, with no
  compiler warnings and the same 22 environment skips (none from machine/).
  - Debug (`LAB_JOBS=4 bash scripts/test.sh`): 529 s.
  - Release (clean build-release): 265 s.
  - machine.v13.brute, seed 21065, 300000 cases: 253591 with sv known, 46409 with sv unknown.
  - machine.v13.v12same, seed 21065, 250000 cases: 157183 v12-domain rows (46420 with a flag change),
    28166 new-form rows.
- **Note:** the shared scratchpad holds files of other lanes. This lane's scratch files are now under
  a private machine-v13/ subfolder. One earlier run of a generic scratch script name picked up another
  lane's file; it failed at once, and no result from it was used.

# Machine lane handoff (contract v0.14, D-044, with the G3 amendment)

- **Branch:** lab/machine. **Base commit:** main 817d654. `git merge main` was run three times:
  - 9d64058 (Contract v0.14);
  - df90afc (G3 amendment: mvs = 1, DOMAIN_V14 §1 as amended);
  - 817d654 (ruling A14-1: G2 for immediate counts −31 … 31 only; it was already implemented and tested,
    so no code change).
- **What this implements:** `lab::v14::execute / step / run` (include/lab/contract_v14.hpp) per DOMAIN_V14 §1:
  - G1: or_ashift_r sv as F1 for every n;
  - G2: ashift_i and or_ashift_i sv as F1;
  - G3 (amended): a discarded overflowing product of either sign gives mn = the sign, mv = 1,
    mu = mi = 0, mvs = 1, and leaves mus and mis unchanged.

  Everything else, including errors and their order, is v0.13. machine/NOTES_V14.md has the readings
  (R14-1 … R14-3).
- **Paths changed (machine/ only):**
  - new: execute_v14.cpp, NOTES_V14.md, tests/flags_v14.cpp, tests/refine_v14.cpp;
  - changed: CMakeLists.txt (G3m block, appended) and HANDOFF.md.
  - execute_v1…v13.cpp and every older test are byte-unchanged, so lab::v1…v13 are frozen.
- **Dependencies:** none new. `lab::v14::decode` is `lab::v13::decode` (decoder lane, external symbol).
  The tests use the TEST-ONLY v13 stub.

## Commands

    cd <worktree>
    LAB_JOBS=4 bash scripts/test.sh                                   # Debug, ./build, gcc-13
    ctest --test-dir build -R 'machine\.v14\.'                        # the v0.14 lane tests only
    ./build/machine/machine_v14_refine_test <seed> <count>            # extra seeded refinement runs

## Results (TEST, 2026-12-29, Ubuntu 24.04, GCC 13.3.0, /usr/bin/g++-13)

- **Debug** (`LAB_JOBS=4 bash scripts/test.sh`): exit 0, no compiler warnings (-Werror). Full ctest: 592 tests, 0 failed, 23 skipped (558 s). The final merge of 817d654 changes only DOMAIN_V14.md.
  - The 2 new tests, machine.v14.flags and machine.v14.refine, pass.
  - The skips are environment-dependent and none comes from machine/ (studio_kit rehearsals, module
    upstream/fork).
- **Refinement sample:**
  - machine.v14.refine, seed 21065, 300000 cases (600000 execute + step comparisons): 383747 ok rows and
    216253 error rows. 27801 rows have a G1/G2 sv refined; 35502 have G3 flags refined. 199855 cases have
    unknown flags and 75033 are loop states.
  - Extra run: seed 7, 600000 cases: pass (G1/G2 54997, G3 71850).
- **Mutation check:** three mutants of execute_v14.cpp are each caught by both v14 tests:
  - sv forced to 1 at n = 31;
  - G3 mn forced to 0;
  - G3 also setting mus.

## Evidence

- **TEST:** the commands above at this commit.
- **OBS (DOMAIN_V14 §1 evidence column, copied as data):** t4_shz (12 or_ashift_r rows, plus z32, z33 and
  z256), t4_ashi (the x set for n = 1, 4, 31 and or_ashift_i n = 1), t4_mvneg / t4_mvd (four sign orders; from
  STKY = 0, mvs = 1 and mus = mis = 0) and t4_zsum.
- **HYP as DOMAIN_V14 marks it:** other x and n; mvs = 1 for the three sign orders that were not attributed;
  mus and mis unchanged.
- **Independence:** oracle/, its outputs and the observed TSVs were not read.

## Uncertainty

- **R14-1:** §5 lists only mn, mv, mu and mi as the G3 flags that change. §1 as amended also turns mvs
  (unknown unless 1, now 1) and, for a negative product, mus and mis (unknown unless 1, now unchanged) from
  unknown into known. All three still refine v0.13, and the test accepts them. Suggest updating §5's list.
- **R14-2:** for G1 with Rn = Rx, sv is taken from Rx before the instruction.
- No ambiguity required stopping.

## Blockers

- None.

## Next check

- Integration: run lab.v14ops.v1 against lab_decoder + lab::v14. Then replay the T3 round 4 tables
  (draft and corrected) through lab::v14.
- Coordinator: update DOMAIN_V14 §5 for mvs, mus and mis (R14-1).

# Machine lane handoff (contract v0.15, D-046)

- **Branch:** lab/machine. **Base commit:** main c2c6500 (fast-forward from 2b034a2).
- **What this implements:** `lab::v15::execute / step / run` (include/lab/contract_v15.hpp) per DOMAIN_V15 §1,
  H1: under RND32 = 0 a written overflowing product (mul_f32, or the multiplier part of mf_mul_add / mf_mul_sub
  / mf_mul_addsub when rn is no ALU destination) of operands in N0₄₀, rejected by v0.14 only through L8 rule 4,
  writes ±Inf (r = sign | 0x7f800000, x = 0) with mn = sign, mv = 1, mu = mi = 0, mvs = 1; mos, mus, mis and
  the ALU flags of mul_f32 unchanged; the ALU part of a multifunction as v0.14. Everything else, including
  the error order, is v0.14. Readings R15-1 … R15-4 are in machine/NOTES_V15.md.
- **Paths changed (machine/ only):**
  - new: execute_v15.cpp, NOTES_V15.md, tests/h1_v15.cpp, tests/extend_v15.cpp;
  - changed: CMakeLists.txt (G3n block, appended) and HANDOFF.md.
  - execute_v1…v14.cpp and every older test are byte-unchanged, so lab::v1…v14 are frozen.
- **Dependencies:** none new. `lab::v15::decode` is `lab::v13::decode` (decoder lane, external symbol). The
  tests use the TEST-ONLY v13 stub.

## Commands

    cd <worktree>
    LAB_JOBS=4 bash scripts/test.sh                                   # Debug, ./build, gcc-13
    ctest --test-dir build -R 'machine\.v15\.'                        # the v0.15 lane tests only
    ./build/machine/machine_v15_extend_test <seed> <count>            # extra seeded extension runs

## Results (TEST, 2026-12-30, Ubuntu 24.04, GCC 13, /usr/bin/g++-13)

- **Debug** (`LAB_JOBS=4 bash scripts/test.sh`): exit 0, no compiler warnings (-Werror). Full ctest: 611
  tests, 0 failed, 25 skipped (583 s). The skips are environment-dependent; none comes from machine/.
  - The 2 new tests, machine.v15.h1 and machine.v15.extend, pass.
- **Extension sample:** machine.v15.extend, seed 21065, 300000 cases (600000 execute + step comparisons):
  390762 ok rows, 209238 error rows; 43081 H1 lifted, 3175 H1 with the ALU part rejected, 148 H1 with a
  later error (R15-1), 38222 unsupported_number kept. Extra run: seed 7, 600000 cases: pass (H1 lifted 86618).
- **Mutation check:** seven mutants of execute_v15.cpp each fail both v15 tests (mul_f32 H1 without mvs; Inf
  with x = 1; H1 under RND32 = 1 for mul and for mf; mf Inf sign forced +; mul_f32 H1 setting mus; mf H1 off).

## Evidence

- **TEST:** the commands above at this commit.
- **OBS (DOMAIN_V15 §1, copied as data):** t5_mvw pos (F10 = 2.0, STKY mvs 0 → 1, mos 0), t4_mvw / t5_mvw
  sign rows, t5_mvx (mul_f32 1e38 × ±1e38 → ±Inf).
- **HYP as DOMAIN_V15 marks it:** x = 0; mvs = 1 for the other sign orders and mul_f32; mf_mul_sub and
  mf_mul_addsub; the rounding boundary (round to nearest even at 32 bits; pairs A–F in NOTES_V15.md, checked
  with exact rationals).
- **Independence:** oracle/, its outputs and the observed TSVs were not read. The extend test derives the
  H1 expectation from lab::v14 plus the DOMAIN text, not from lab::v15.

## Uncertainty

- **R15-1 (question):** an H1 product as the compute of a taken branch whose target / return address /
  stack then fails: v0.15 returns the position-6 `unsupported_state` (error order kept), while §5 read
  literally allows only `unsupported_number` or ok. Minimal example: pc = 0, jump_pc6 imm 0x3f (target −1),
  cop F9 = F0 * F4, F0 = F4 = 1e38, RND32 = 0: v14 `unsupported_number`, v15 `unsupported_state`, Machine
  unchanged. Needs a ruling (and a §5 wording update either way).
- **R15-2:** an out-of-domain ALU part keeps the whole multifunction `unsupported_number` (product not lifted).
- **R15-3:** rn = an ALU input (rxa / rya) is a written product.

## Blockers

- None.

## Next check

- Coordinator: rule on R15-1.
- Integration: run lab.v15ops.v1 against lab_decoder + lab::v15; replay the T3 round 5 tables (t5_mvw, t5_mvx)
  through lab::v15.
- Hardware: HV-h1x (the 8 extension bits of the Inf register).

# Machine lane handoff (contract v0.16, D-051)

- **Branch:** lab/machine. **Base commit:** main 5c3ffce. The work started at 4c7f2f2, then fast-forwarded to
  pick up the 9d7852d rulings and the 6ddcdcd decoder merge.
- **What this implements:** `lab::v16::execute / step / run` (include/lab/contract_v16.hpp), per DOMAIN_V16:
  - **S1:** mul_ssfr (b) and (c) are lifted. Ties round to even, mn = R < 0, mv = mu = mi = 0, the sticky bits
    are unchanged, and (a) stays `unsupported_number`.
  - **C1:** Cond::sz / not_sz are accepted in every condition field except the DO UNTIL termination:
    `do_until` gives `unsupported`, and a Loop with that term gives `unsupported_state`. An unknown sz read is
    `unsupported_state`, with the Machine unchanged.
  - **F1:** sz is known only after btst. btst_r outside 0…127 follows F5: sz = 1 known (ruling R16-1). Every
    other sz write leaves sz unknown.

  Everything else, including the error order, is v0.15. Notes are in machine/NOTES_V16.md, including R16-3
  (IF NOT SZ CALL at 0xFFFFFF).
- **Decode switch:** machine/execute_v16.cpp, the line `#define LAB_MACHINE_V16_DECODE 1`.
  - **1 (set now):** step() uses lab::v16::decode, the decoder lane's, merged at 6ddcdcd.
  - **0:** a lab::v13::decode adapter mapped to the v0.16 types, for a build without lab::v16::decode.
    COND 8 / 24 words are then `unsupported`.
  - **Switching:** only that one line changes. The machine.v16.* tests link a TEST-ONLY lab::v16::decode stub
    (tests/stub_decoder_v16.cpp) and pass in both positions (checked). Integration links lab_decoder, as
    usual, and must not link the stub.
- **Paths changed (machine/ only):**
  - new: execute_v16.cpp, NOTES_V16.md, tests/check_v16.hpp, tests/stub16.hpp, tests/stub_decoder_v16.cpp,
    tests/ssfr_v16.cpp, tests/sz_v16.cpp, tests/refine_v16.cpp, tests/switched_v16.cpp;
  - changed: CMakeLists.txt (G3o block, appended), HANDOFF.md.
  - execute_v1…v15.cpp and every older test are byte-unchanged.
- **Dependencies:** none new.

## Commands

    cd <worktree>
    LAB_JOBS=24 bash scripts/test.sh                                  # Debug, ./build, gcc-13
    ctest --test-dir build -R 'machine\.v16\.'                        # the v0.16 lane tests only
    ./build/machine/machine_v16_ssfr_test <seed> <count>
    ./build/machine/machine_v16_refine_test <seed> <count>
    ./build/machine/machine_v16_switched_test <seed> <count>

## Tests (CTest names)

- **machine.v16.ssfr:**
  - The 22 T3 round 6 t6_ssfr rows reproduce the card's R and MN, with MV = MU = 0, STKY 0x04000045
    unchanged and MUS clear. (a) a_minmin stays `unsupported_number`.
  - An independent formula (floor(p / 2³¹), round half to even on the remainder; no M / T / F) is checked
    over every pair of a 741-value edge grid, plus 10⁶ seeded pairs aimed at the regions (ties, (c),
    random registers and flags).
  - Conditional (IF EQ / SZ / NOT SZ), B1 jump_pc6 and rts ELSE compute forms, and step() / run().
- **machine.v16.sz:**
  - btst_r / btst_i at every p in 0…127 (40 x per p), then a random reader of 13 forms.
  - Every (form × SZ / NOT SZ × sz ∈ {0, 1, unknown}): unknown gives `unsupported_state` and an unchanged
    Machine. A non-canonical sz gives `unsupported_state`. Error order: bad_sequence and bad_register before
    the sz read; `unsupported` on ops that take no condition.
  - All 28 other shifter forms (standalone, conditional, branch cop) give sz unknown, and the next sz read
    fails.
  - btst_r outside 0…127 gives F5 (sz = 1 known). btst_i p < 0 gives `unsupported_number`.
  - Non-writers keep sz. DO UNTIL sz / not_sz gives `unsupported`; a Loop term sz gives `unsupported_state`.
  - R16-3 via execute(), the select kernel, and step() on stub13 words.
- **machine.v16.refine:** lab::v16 against lab::v15 on the machine.v15.extend generators plus SSFR-aimed and
  shifter-aimed families, through execute() and step().
  - Identical Machine and error, except for the S1 lift (expected from a v15 run with zero operands plus the
    formula) and the F1 sz-unknown cases (whether the shifter ran is probed by v15 with sz unknown).
- **machine.v16.switched:** execute_v16.cpp is built with the switch at 1 and the stub16 decoder.
  - The select program through run() (JUMP / JUMP (PC) / delayed JUMP / CALL + RTS, IF SZ / NOT SZ).
  - An unknown sz read through step() and run(), and B1 / B3 with sz.
  - A DO UNTIL EQ loop whose body counts bits with BTST + IF NOT SZ.
  - A do_until word with term sz gives `unsupported`.
  - R16-3 at pc 0xFFFFFF (NOT SZ versus EQ, call or jump, sz 0 / 1 / unknown).

## Results (TEST, 2026-12-30, Ubuntu 24.04, GCC 13, /usr/bin/g++-13, LAB_JOBS=24)

- **Debug** (`LAB_JOBS=24 bash scripts/test.sh`) at main 5c3ffce plus this change: exit 0, no compiler warnings (-Werror). Full ctest:
  687 tests, 0 failed, 28 skipped (297 s; the skips are environment-dependent, none from machine/). The 4 new
  tests machine.v16.ssfr, machine.v16.sz, machine.v16.refine and machine.v16.switched pass.
- **machine.v16.ssfr, seed 21065, 10⁶:** in 679627, a 630, b 151769, c 669619, b and c 47436 (the grid
  included). Seed 7, 2·10⁶: pass.
- **machine.v16.refine, seed 21065, 300000** (600000 execute + step comparisons): identical 358582,
  SSFR lifted 47380, SSFR then a later error 398, (a) kept 12816, sz unknown 154223, btst sz known 5610,
  btst outside 0…127 2488, shifter skipped 18503. Seed 7, 600000: pass.
- **Mutation check:** 10 mutants of execute_v16.cpp each fail at least one machine.v16 test, or fail to build
  on the card static_asserts:
  - ties rounded up (the old step-4 rule), ties away from zero, (c) still excluded, mn from the operand signs;
  - sz known after every shifter op, btst outside the range unknown (the pre-ruling reading);
  - unknown sz read as 0, NOT SZ read as SZ;
  - do_until accepting sz, a loop term sz accepted.
- **Bug found by the tests and fixed before the commit:** a typo in stub16's field copy dropped rn, rx and ry
  (caught by machine.v16.switched).

## Evidence

- **TEST:** the commands above at this commit.
- **OBS (data only):**
  - the round 6 inputs, from integration/studio_kit/t3r6/rows.tsv;
  - the card R and ASTAT values, from HARDWARE-VALIDATION.md "T3 round 6" and the run summary
    (results/t3-20261230-205816/summary.txt in sharc-lab-studio-results-20261230-205845.tar.gz, read-only;
    22 values transcribed into tests/ssfr_v16.cpp).
- **DOC / HYP:** as DOMAIN_V16 marks them. The tie rule at other magnitudes is HYP (HV-ssfr-tie).
- **Independence:** decoder/ and oracle/ were not read. The test expectations come from the DOMAIN text,
  from an independent formula, or from lab::v15.

## Uncertainty

- **R16-4:** a shifter op as the ELSE compute of an IF SZ branch reads the old (known) sz, then leaves it
  unknown. This is the usual old-status reading.
- **Switch position 1:** lab::v16 step() has not yet run against the real lab_decoder in an integration test.
  That is the next check.

## Blockers

- None.

## Next check

- Integration: lab_machine + lab_decoder. Replay the T3 round 6 t6_ssfr / t6_ssfrv / t6_btst tables, and
  lab-asm `IF SZ` / `IF NOT SZ` words (V16_SZ_WORDS.tsv), through lab::v16::step.
- Hardware: HV-ssfr-a, HV-ssfr-tie, HV-sz-other.

# Machine lane handoff (contract v0.17, D-053)

- **Branch:** lab/machine. **Base commit:** main af5c506 (fast-forwarded).
- **What this implements:** `lab::v17::execute / step / run` (include/lab/contract_v17.hpp) per DOMAIN_V17:
  the v0.16 semantics plus mode1_load_abs, bit_set_mode1 and bit_clr_mode1.
  - §1: refused (`unsupported`) in either delay slot and at the end of any active DO loop.
  - §2: only RND32 may change (mask exactly 0x00010000; a loaded word differs from MODE1 only in RND32).
    Otherwise `unsupported_state`, with the Machine bit-identical.
  - §3: a successful MODE1 write sets `mode1_settling`. The next instruction must be one of the 61 safe ops,
    otherwise `unsupported_state`. Any instruction that executes clears the flag. MODE1 is written at once,
    because no safe form reads it.
  - Float under RND32 = 1 is the unchanged v0.11 path (Regs::rnd32 from MODE1).
  - Readings R17-1 … R17-4 (error positions, false-condition settling, any-loop end, idempotent writes) are in
    machine/NOTES_V17.md. None changes a supported result.
- **Decode switch:** `#define LAB_MACHINE_V17_DECODE 1` in execute_v17.cpp.
  - **1:** lab::v17::decode, an external symbol until the decoder lane merges (the lab::v2 pattern). No
    existing target references lab::v17.
  - **0:** a lab::v16::decode adapter.
  - The tests link the TEST-ONLY stub tests/stub_decoder_v17.cpp (tag 0xE0; other words go through stub16).
- **Paths changed (machine/ only):**
  - new: execute_v17.cpp, NOTES_V17.md, tests/check_v17.hpp, tests/stub17.hpp, tests/stub_decoder_v17.cpp,
    tests/mode1_v17.cpp, tests/settle_v17.cpp, tests/refuse_v17.cpp, tests/switched_v17.cpp,
    tests/switch0_v17.cpp, tests/v16equiv_v17.cpp;
  - changed: CMakeLists.txt (G3p block, appended), HANDOFF.md.
  - Older sources and tests are byte-unchanged.
- **Dependencies:** none new.

## Commands

    LAB_JOBS=24 bash scripts/test.sh
    ctest --test-dir build -R 'machine\.v17\.'
    ./build/machine/machine_v17_mode1_test <seed> <count>
    ./build/machine/machine_v17_v16_equiv_test <seed> <count>

## Tests (CTest names)

- **machine.v17.mode1:**
  - BIT SET / CLR from 5 MODE1 bases.
  - Every non-RND32 mask is refused: 0, all ones, ~RND32, each of the 31 other single bits alone and with
    RND32, and seeded random masks.
  - Load: equal and RND32-flipped words load. Each other bit flipped (alone, with RND32, the required-zero
    bits) and random words are refused. The access rule gives bad_address.
  - The MODE1 store after the settle reads the new value.
  - 200000 seeded float ops after BIT SET / CLR + NOP equal lab::v16::execute at that MODE1, and before the
    switch equal it at the old MODE1.
- **machine.v17.settle:**
  - Every one of the 96 ops is run as a valid instance with the flag set. The test's own DOMAIN §3 list has
    61 safe ops (same result, flag cleared) and 35 unsafe ones (unsupported_state, unchanged).
  - Conditions: false or unknown flags.
  - The R17-1 positions, and the flag lifetime.
- **machine.v17.refuse:**
  - Field refusals.
  - Delay slots 1 and 2, through execute and step.
  - Loop end (innermost and outer, through execute and step), and e − 1 with a safe e running 3 passes.
  - A delayed branch, or a DO, as the settling instruction.
  - Required-zero MODE1 first.
- **machine.v17.switched:** execute_v17.cpp built with switch 1 and the stub17 decoder.
  - The save / set / settle / body / restore / settle / exit kernel: mul 3e29667c × be277555 and add
    1 + 1.5·2⁻²⁴. Before: bcdd9efd:f3, 3f800000:c0. Body: bcdd9efe:00, 3f800001:00. After the restore:
    RND32 = 0 again. Checked with restore by load and by BIT CLR, and step by step for the flag and MODE1.
  - All 61 safe forms as either settling instruction.
  - 31 unsafe forms there stop run() at that pc.
  - A called module (CALL / RTS) run twice, and RTS right after the restore refused.
- **machine.v17.switch0:** switch 0. A v16 program (float add under both MODE1 values, BTST + IF NOT SZ, a
  DO loop) gives the literal results. A stub17 word is `unsupported`.
- **machine.v17.v16_equiv:** the machine.v16.refine generators plus sz / not_sz variants. lab::v17 equals
  lab::v16 (error and Machine) through execute, step and run (programs of 2–8 words, 12 steps).
  Generated ops whose ordinal is a v0.17 op (wild values) are skipped and counted: 2 of 300000.

## Results (TEST, 2026-12-31, Ubuntu 24.04, GCC 13, /usr/bin/g++-13, LAB_JOBS=24)

- **Debug** (`LAB_JOBS=24 bash scripts/test.sh`): exit 0, no warnings (-Werror). 749 tests, 0 failed (303 s).
  The skips are the environment-dependent studio_kit ones, none from machine/.
- **Release** (-O3, clean tree /tmp/claude-1000/s/467824994861/scratchpad/mach17, g++-13 verified in
  CMakeCache): 749 tests, 0 failed, 0 warnings.
- **machine.v17.mode1, seed 21065, 200000:** float ok 176849, error 23151. RND32 changed the result in 79560.
- **machine.v17.v16_equiv, seed 21065, 300000:** ok 197569, error 102429, RND32 = 1 54004, runs 74814
  (106074 steps), skipped 2. Seed 7, 100000: pass.
- **Mutation check:** 6 mutants of execute_v17.cpp each fail at least one machine.v17 test:
  - abs_f32 made safe;
  - the delay-slot refusal dropped;
  - the loop-end refusal dropped;
  - any mask containing RND32 accepted;
  - a load changing bit 0 accepted;
  - the flag not cleared.

## Evidence

- **TEST:** the commands above.
- **DOC / HYP:** as DOMAIN_V17 marks them. The settling rule is HYP-safe. HV-rnd32-* are open for round 8.
- **Independence:** decoder/ and oracle/ were not read. The expectations come from the DOMAIN text, from
  literal values or from lab::v16.

## Uncertainty

- R17-1 … R17-4 (NOTES_V17.md) need a coordinator ruling. The oracle lane may have chosen other error
  positions where two refusals apply.
- Switch 1 has not run against the real lab::v17::decode yet.

## Blockers

- None.

## Next check

- Integration: lab_machine + lab_decoder (lab::v17::decode) and lab-asm `--contract 17` words for the
  sharc-kc prologue / epilogue, through lab::v17::run.
- Oracle lab.v17ops.v1 comparison, including the R17-1 positions.
