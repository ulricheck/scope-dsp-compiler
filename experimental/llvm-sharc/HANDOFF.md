# A8 LLVM lane: sharc-kc contract v0.4–v0.7 emission (D-026, strategy B)

- **Branch:** lab/llvm. **Base commit:** 406af78 (main, fast-forwarded with
  `git merge --ff-only main`). Final commit: see the coordinator report (the commit
  that adds this file).
- **Written paths:** only `experimental/llvm-sharc/`. Nothing in the main repo,
  `include/`, `STATUS.md`, sibling worktrees or root files.
  `research/llvm/` is unchanged, and `research/llvm/HANDOFF.md` still describes the
  v0.2 state. The new subset rules are in `experimental/llvm-sharc/IR-SUBSET-V7.md`.
- **Toolchain:** LLVM/Clang 18.1.3 (`/usr/lib/llvm-18`), GCC 13
  (`CC=gcc-13 CXX=g++-13`), CMake, Python 3.11. No new packages, no network, no
  fast-math, no `-march=native`.
  - One new LLVM component is linked: `analysis` (LoopInfo, DominatorTree).
    It is part of the same pinned package.

## Summary

sharc-kc now accepts restricted control flow and emits these contract forms
where the IR calls for them:

- v0.4: conditional and direct Type 8 jumps (`--abs-branches`); float
  multifunction `Fm = F3-0 * F7-4, Fa = F11-8 ± F15-12`; dual add/subtract and
  `mf_mul_addsub`.
- v0.5: PC-relative Type 8 jumps. This is the default for intra-kernel flow.
- v0.6: `CALL (PC, lbl)` / `RTS` for internal (noinline) helpers. Type 9
  `JUMP/CALL (PC, lbl), [ELSE] compute` and Type 11 `RTS, compute` are used where
  a fold is safe.
- v0.7: `LCNTR = n, DO lbl UNTIL LCE` (constant 1..65535) and `LCNTR = Rk, DO …`
  (an i32 count guarded to 1..65535). Up to six nested levels, with NOP padding
  for the e_in ≤ e_out − 3 rule. Loop bodies have no branches.

Everything else is rejected with exit status 2 and a diagnostic. FP stays
strict: no contraction, no reassociation.

The 8 original kernels emit byte-identical `.s`, `.tsv` and `.nolisting` files
(`git diff expected/` shows no change). `gain_q31` still equals
`integration/kernels/gain.tsv` (llvm_sharc.g3_listing). The 3 graph outputs are
also unchanged (llvm_sharc.graph). Each existing kernel gains a
`expected/<k>.v7.tsv`.

Every program is checked on the lab emulator: the real `lab::v7::decode` and
the real `lab::v7::run` (lab_decoder + lab_machine). The input is the asm21k
words of the committed `.s`, against the IR interpreter and native C.

## New kernels (original C, committed `.ll`, `.abi`, expected `.s` / `.v7.tsv`)

| kernel | forms used (v0.7 listing) | words | slot / input domain tested |
|---|---|---|---|
| `clip_knee` (two-slope knee, diamond) | `comp_f32`, `IF GT JUMP (PC, …)` (jump_pc), `JUMP (PC, …), F2 = F3 + F0` (jump_pc6 + add_f32), `mf_mul_add`, exit `JUMP ret_sync (DB)` | 18 (16 body + jump + 1 NOP) | in, thr, hi, lo, makeup: random normal binary32, exponent −6…6, random sign; every 4th vector has thr = in + 1 ulp |
| `clip_knee_abs` (same IR, `--abs-branches`) | `IF GT JUMP lbl` and `JUMP lbl` (Type 8 direct, v0.4) | 19 | as clip_knee |
| `comp_knee` (hard knee, triangle) | `IF LE JUMP (PC, …)` on the negated `fcmp ogt` | 12 | as clip_knee |
| `biquad` (DF-I, 4 state words) | `mf_mul_add` ×2 | 23 | b0..a2 uniform in [−0.5, 0.5); in and state normal |
| `ms_width` (mid/side) | `mf_mul_addsub`, `addsub_f32` | 11 | normal |
| `pow_n` (x·gⁿ, n an i32 param) | range guard: `add_i32`; `IF LE JUMP (PC, …), ELSE R2 = R1 + R3` (Type 9 ELSE); `IF GE JUMP (PC, …)`; `LCNTR = R1, DO … UNTIL LCE` (1-instruction body) | 13 | n: every edge 0, 1, 2, 0xFFFE, 65535, 65536, 0x10000, −1, INT_MIN, INT_MAX, 0xFFFF0001, 0x7FFF0000, then 1..40 or any 32-bit word; g ∈ 1 ± 2⁻¹³ |
| `smooth8` (8 one-pole steps) | `LCNTR = 8, DO …` (3-instruction body) | 10 | k uniform in [−1, 1); in and state normal |
| `decay_nest` (4 × (3 × mul) + add) | nested `do_lce` with 3 NOPs of nesting padding | 12 | a uniform in [−1, 1); in and b normal |
| `shaper2` (helper for two channels) | `CALL (PC, lbl), F14 = PASS F0` ×2 (call_pc6 + pass), `RTS, F15 = F13 + F14` (Type 11) | 13 | normal |

Slot addresses follow the existing manifests: sync 0xC100…, params 0xC300…,
state 0xC200…, code 0x9000, ret_sync 0x8192.

Two vector sets are outside the numeric domain and are skipped:
- clip_knee/comp_knee with x == t exactly, because x − t is an exact zero sum
  (IR-SUBSET.md §5). The test therefore uses t = x + 1 ulp.
- smooth8 vectors whose differences cancel exactly (the reported out-of-domain
  counts).

## Tests (all unique CTest names)

- `llvm_sharc.v7.asm.<k>` for the 7 new kernels, comp_knee and clip_knee_abs:
  expected `.s` and `.v7.tsv`, plus structural checks. Structural checks: one
  exit, two delay slots, labels for every `(PC, …)` target, DO ends are labels,
  registers ≤ 15.
- `llvm_sharc.asm.<k>` (8 existing): now also checks `<k>.v7.tsv`.
- `llvm_sharc.v7.emulator` (seed 21065, 1024 vectors). It checks:
  - the fixture text matches each listing source line (a staleness check);
  - each fixture word is decoded with `lab::v7::decode` and must equal
    sharc-kc's v0.7 logical instruction field by field;
  - each kernel is run with `lab::v7::run` from 0x9000 to ret_sync with I7 = 0
    and 1. Results must equal the IR interpreter and native C bit for bit;
  - stacks are empty at ret_sync, and no delay slots are pending;
  - steps equal the lane-local executor's;
  - registers the listing never names are untouched, and so are the other
    buffer half, I/L and PM;
  - every new op is covered.
  It covers all 17 programs (8 old + 9 new/variant).
- `llvm_sharc.golden` (seed 21065, 4096 vectors): native == IR interpreter ==
  lane-local executor (I7 = 0/1) for all 16 kernels. It also requires that
  `--abs-branches`, `--no-multifunction` and `--no-short-branches` compute the
  same words. A new branch test covers 12 fcmp predicates × {diamond, triangle}
  × {x,y order} × 4 option sets.
  A helper_cfg test covers an internal helper with a branch (Type 9 ELSE) and
  a counted loop ending just before its RTS, called twice. It is lane-local
  only: it is not in the asm21k fixture, so it does not run on the lab
  emulator.
- `llvm_sharc.reject`: 25 cases (13 old + 12 new). The old `loop` case now fails
  because its trip count is not guarded to 1..65535 (new message). New cases:

| case | rejection |
|---|---|
| loop_big | constant trip count 70000 > 65535 |
| loop_wide | trip count guarded only to [1, 100000] |
| loop_iv | induction variable used in the body (LCNTR not readable) |
| loop_store | store in a loop body |
| loop_branch (hand-written .ll) | conditional branch in a loop body (DOMAIN_V7 §3) |
| loop_call | call in a loop body |
| loop_deep | nesting depth 7 > 6 |
| loop_two | clang's `icmp eq iv, 0` two-pass form (not the recognised exit test) |
| recursion (hand-written .ll) | recursive internal call |
| helper_int | integer helper argument |
| int_phi (hand-written .ll) | i32 phi |
| switch | `switch` terminator |

Commands:

    cd <worktree>
    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    # lane only:
    ctest --test-dir build -R llvm_sharc --output-on-failure

Final run [TEST, base 406af78 plus this commit, 2026-12-27, GCC 13.3 Debug,
LLVM 18.1.3]: `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` gave
**100% tests passed, 0 failed out of 278** (3 `module.*` skipped by design, as
on the base).
- 26 tests are `llvm_sharc.*`; the base had 16, so 9 `v7.asm` tests and 1 `v7.emulator` test are new (268 → 278 overall).
- `llvm_sharc.golden` took 33.9 s and `llvm_sharc.v7.emulator` 2.8 s.
- The run was made while other lanes were running tests, so timings are
  approximate.

## asm21k fixture (self-generated, stated here as required)

`expected/asm21k_words.tsv` holds 185 rows: kernel, pm_addr, linked word and
instruction text, for all 17 programs. It was produced by
`tools/asm21k_words.sh` (original), which follows
`research/g21k/build/assemble_v7.sh`:
- it runs the route-2 build at
  `/home/ecku/projects/sharc-lab-external/g21k/build-m32` read-only, in
  `sharc-lab-g21k-multilib:1` with `--network none`;
- the pipeline is asm21k -pp, a21000 -adsp21060, then ld21k with
  `research/g21k/fixtures/a8/a8_lab.ach` and the `a8_ret_sync` stub;
- words are read with `research/g21k/build/coff21k.py` (lab code, imported read-only).

No assembler code or other output is committed; tests never run the assembler.
- [OBS, 2026-12-27] asm21k assembled every `.s` without a21000 warnings. The
  known asm21k -pp "double free" (rc 134, output present) was tolerated, as in
  the g21k lane.
- [TEST] The fixture words of the 8 original kernels equal the g21k lane's
  `research/g21k/fixtures/a8_words.tsv`, except the relocated low 24 bits of
  `JUMP ret_sync (DB)`: that table holds object words, this one holds linked
  words. Checked by a scratch comparison.
- Regenerate after any `.s` change:
  `bash tools/asm21k_words.sh <build-m32> <fresh dir outside the checkout>`.
  Then copy the result to `expected/`. The emulator test reports stale rows.

## Evidence

- [TEST 406af78+this commit, `llvm_sharc.v7.emulator 21065 1024`, GCC 13
  Debug] 185 asm21k words decode to sharc-kc's v0.7 listing field by field. All
  17 programs give the same results as the IR interpreter and native C on the
  real v7 machine. pow_n reached 65 547 steps (n = 65535).
- [TEST, `llvm_sharc.golden 21065 4096`] Native == interpreter == lane-local
  executor for 16 kernels and 3 option variants, plus 12 × 4 × 4 branch-form
  checks.
- [TEST, scratch mutation check, not committed] 15 mutants of the new emission
  and checking paths (table in "Mutation check"). Every mutant is killed by at
  least one llvm_sharc test.
- [DOC] Form choices follow contract_v4..v7.hpp and DOMAIN_V4..V7.md:
  - ELSE only with cond ≠ TRUE;
  - no conditional branch with a parallel compute without ELSE;
  - no branch while a loop is active;
  - DO count 1..0xFFFF;
  - e_in ≤ e_out − 3;
  - ≤ 6 loops, ≤ 28 PC stack entries;
  - the multifunction register classes.
- [DOC, DOMAIN_V7 §3; HYP for hardware] One-instruction counter loops (pow_n)
  are inside the contract domain. Their hardware timing is open (HV-short).
  Falsifying experiment: run pow_n on hardware with n ∈ {1, 2, 65535}.
- [HYP] The guard lowering keeps flag reads inside D-020 (no LT/GE/LE/GT
  after AV, never AZ∧AN). This is argued in IR-SUBSET-V7.md §2 and checked by
  the emulator at all guard edges. A hardware falsifier is the same pow_n
  run.

## Mutation check (scratch: `/tmp/claude-1000/s/467824994861/scratchpad/llvm-v7/mut/mutate.py`)

Each mutant edits one line of `src/`, rebuilds, and runs `llvm_sharc.golden`
(semantic, lane-local executor), `llvm_sharc.v7.emulator` (real decoder and
machine), and the text tests (`asm`, `v7.asm`, `reject`) separately. The file is
restored after each mutant. The emulator column for C mutants mostly reflects
the fixture staleness check, because the emitted text changes. For L mutants
(listing only) it reflects the field-by-field decode comparison.

| mutant | golden | v7.emulator | text |
|---|---|---|---|
| C1 fcmp branch not negated (triangle) | kills | kills | kills |
| C2 guard lower test LE → LT | kills | kills | kills |
| C3 guard upper bound hi+1 → hi | kills | kills | kills |
| C4 Type 9 ELSE dropped | kills | kills | kills |
| C5 nesting padding 3 → 2 | kills | kills | kills |
| C6 addsub sum/diff swapped (listing) | – | kills | kills |
| C7 multifunction bank constraint dropped | kills | kills | kills |
| L1 Type 9 RELADDR + 1 | – | kills | kills |
| L2 DO end = loop_end (not −1) | – | kills | kills |
| L3 multifunction rxa/rya swapped | – | kills | kills |
| L4 ELSE flag not listed | – | kills | kills |
| L5 Type 8 PC-relative RELADDR + 1 | not separated (run 1) | kills | kills |
| L6 do_lce_r count register wrong | not separated (run 1) | kills | kills |
| S1 checker: trip count limit + 5000 | – (run 1) | – | kills (reject) |
| S2 checker: guard range ×2 | – (run 1) | – | kills (reject) |

All 15 mutants are killed.

C1 survived the first run, because no kernel took the negated branch. That
led to adding `comp_knee` and the golden branch-form test, and C1 is now killed.

L5–S2 were not repeated in the second run. "(run 1)" marks the first run,
which counted golden and the emulator together:
- for S1/S2 neither of them killed;
- for L5/L6 the emulator killed (its decode comparison).

The second run was cut short by the incident below; C7 was then run alone.
L mutants change only the logical listing, which golden does not read.
S mutants change only the checker; their rejection cases are in reject.

## Uncertainty and limits

- The two-pass loop shape that clang -O1 produces (`icmp eq iv, 0`) is
  rejected (loop_two) rather than recognised. Other canonical exit forms
  (`icmp ult`, a decrementing iv) are rejected as well.
- `mf_mul_sub` is implemented and mapped, but no kernel emits it. The
  emulator test does not require it.
- There is no spilling. Values live across calls must avoid the helper's
  registers, otherwise the call is rejected.
- Cycle estimates for kernels with branches, loops or calls are not given
  ("cycles depend on the path and trip counts").
- The emitted header still says "Not assembled and not run on hardware". This
  keeps the 8 original files byte-identical. The `.s` files are now assembled
  by asm21k (OBS above) but have not been run on hardware.
- In the Debug build `llvm_sharc.golden` takes about 35 s (it was 9 s). Most
  of the time goes to the n ≤ 65535 pow_n runs and the option variants.

## Incident (needs coordinator attention)

At 2026-12-27 about 19:20 CET I stopped my own scratch mutation run with
`kill -INT $(pgrep -f "python3 mutate.py")`. That pattern also matched the
machine lane's v8 mutation run (`/tmp/claude-1000/s/467824994861/scratchpad/machine-v8/mutate.py`),
which received SIGINT and stopped with KeyboardInterrupt.

That script has no try/finally, so its scratch copy
`/tmp/claude-1000/s/467824994861/scratchpad/machine-v8/src/machine/execute_v8.cpp`
is left with its active mutant "xor is or" applied (line 446: `v = x | y;`).
Its `mut.log` stops after "max is min".

The machine worktree file `machine/machine/execute_v8.cpp` is not affected:
it still has `v = x ^ y;`. I did not touch the other lane's files. That
lane's scratch copy needs line 446 restored before its mutation run is
repeated.

## Blockers

None. No root contract change is needed.

## Next check

- Hardware (coordinator-owned HV items): pow_n at n ∈ {1, 2, 65535} for
  HV-short and LCNTR=Rk; shaper2 for HV-call; clip_knee/comp_knee for HV-par
  (Type 9 compute timing) and conditional PC-relative jumps.
- Extend the exit-test recogniser (loop_two shape, `icmp ult`) once a
  coordinator decision covers it.
