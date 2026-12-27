# A8 LLVM lane: sharc-kc contract v0.8 emission (D-026, strategy B)

- **Branch:** lab/llvm. **Base commit:** 9a722dd (main, reached with
  `git merge --ff-only main` from b9e1618; it contains G3g: lab::v8::decode
  and lab::v8::run). Final commit: see the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`. New subset rules are in
  `experimental/llvm-sharc/IR-SUBSET-V8.md`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11). No
  new dependency, no network, no fast-math.

## Summary

sharc-kc now emits every contract v0.8 form where the IR needs it
(IR-SUBSET-V8.md):
- **Integer ops:**
  - `sub` → `Rn = Rx - Ry`;
  - `and/or/xor` → AND/OR/XOR, and `xor x, -1` → NOT;
  - `llvm.smin/smax` and the icmp+select patterns → MIN/MAX;
  - `llvm.abs` → `0 - x` then `MAX` (exact, abs(INT_MIN) = INT_MIN);
  - i64 values as (lo, hi) halves: add → `+`, `+ CI`; sub → `-`,
    `- Ry + CI - 1`; logic per half; zext, `shl/lshr 32` and trunc move
    halves.
- **Compares:** signed and equality `icmp` → `COMP(Rx, Ry)`, then `IF c JUMP`
  or a conditional PASS. i32 selects use `Rn = PASS Rx`.
- **Float ops:** `fabs` → ABS, `fneg` → `Fn = -Fx`, `minnum/maxnum` → MIN/MAX.
- **Conversions:**
  - `fptosi` → TRUNC;
  - `sitofp` → FLOAT, only with a proven range of ±2²⁴;
  - builtins `__sharc_float_q31`, `__sharc_fix_q31`, `__sharc_float`,
    `__sharc_float_by`, `__sharc_fix`, `__sharc_fix_by`, `__sharc_trunc_by`
    and `__sharc_clip`.
- **Coverage:** a single-use v0.8 compute that feeds a select becomes the
  IF-conditional compute (`IF LT F3 = -F3`). v0.8 computes fold into Type 9/11
  branches like the older computes.

Older outputs are byte-identical:
- all 17 programs (`.s`, `.tsv`, `.nolisting`, `.v7.tsv`), the 3 graph outputs,
  and gain_q31 vs `integration/kernels/gain.tsv` (llvm_sharc.g3_listing);
- `expected/asm21k_words.tsv`: the regenerated v0.7 fixture compared `same`;
- `git diff b9e1618 -- experimental/llvm-sharc/expected` shows only new files.

Two former negative cases are now accepted, because v0.8 has the forms:
`fneg` (fneg) and `clamp` (maxnum/minnum). Their files were removed, and the
same IR is now a positive golden case (`clamp_const`, `fneg_mul`).

## New kernels (original C, committed `.ll`, `.abi`, `expected/<k>.s` and `<k>.v8.tsv`)

Addresses: sync 0xC100…, params 0xC300…, state 0xC200…, code 0x9000,
ret_sync 0x8192. The word count includes the exit jump and its delay slots,
and it equals the steps of a straight-line run.

| kernel | v0.8 forms (and others) | words | input domain (restrictions are checked: the IR interpreter marks them out of domain) |
|---|---|---|---|
| `q31_pan` (1.31 in, float pan law, 1.31 out) | float_by_i32 (BY −31 and BY Ry), fix_by_f32 (BY 31 and BY Ry), sub_i32 (0 − s); load_imm scale constants, sub_f32, mul_f32 | 22 | pan ∈ (0, 1). sh such that −128 ≤ sh ≤ 127, −128 ≤ −sh ≤ 127 and 2⁻¹²⁶ ≤ \|aux·2^sh\| < 2¹²⁸ (or aux = 0). Products in the mul domain (no −0, no underflow), and FIX accepts each product · 2³¹ (\|p\| < 1 holds for pan in (0, 1) unless in = INT_MIN with pan near 1). Tested: in edges 0, ±1, INT_MAX, INT_MIN, ±2³⁰, 2²⁴−1; FIX ties (odd in, pan = 0.5); sh edges −128, 127, 128, −129, 0, ±31, −1 |
| `iclamp` (integer clamp, mask, overshoot, CLIP, select) | max_i32, min_i32, and_i32, not_i32, or_i32, sub_i32, xor_i32, clip_i32, comp_i32, pass_i32 with IF GT; abs as sub_i32 + max_i32 | 28 | every word, except CLIP with in or lim = INT_MIN, and abs(over) with over = INT_MIN (poison in IR). Tested: in edges INT_MIN, INT_MAX, 0, ±1; lo = in, hi = in, lo > hi, full range; mask 0 and ~0; lim = in, −in, 0, INT_MIN |
| `phase64` (64-bit phase accumulator in two state words, detuned second phase) | add_i32 → add_ci_i32, sub_i32 → sub_ci_i32 (the sub_ci in an exit delay slot) | 15 | every word. Tested: carry out of the low half, wrap at 2⁶⁴, borrow, zero increment, p − 1; 16 samples of state |
| `rect_limit` (rectifier, limiter, envelope) | abs_f32, min_f32 as `RTS, F13 = MIN(F15, F14)` (Type 11 with a v0.8 compute), comp_f32 + `IF LT F3 = -F3` (conditional neg_f32), max_f32; call_pc6 with PASS | 16 | in ≠ 0 (neg of +0), ceil > 0 normal, decay ∈ (0, 1), env ≥ 0. Tested: in = +0 (out of domain), ceil = \|in\| and + 1 ulp, env = \|in\| |
| `quant` (float → int quantiser) | trunc_f32 (fptosi), fix_f32, trunc_by_f32, max_i32/min_i32 clamp to ±2²⁴, float_i32 (proven sitofp), comp_i32 + `IF LE JUMP (PC, …), ELSE F0 = ABS F3` (Type 9 ELSE with a v0.8 compute) | 33 | in·steps with \|v\| < 2³¹ and **not −1 < v < 0** (TRUNC, HV-truncneg); trunc_by: −128 ≤ sh ≤ 127, \|in·2^sh\| < 2³¹, not −1 < v < 0; no exact-zero float sums (r = step). Tested: in ∈ {0.5, 1.5, 2.5, −2.5, −0.5, −1, 3, −1.5} with steps = 1 (FIX ties and TRUNC edges), knee = 0 and ±2²⁴, sh edges −128, 127, 128 |

All 22 v0.8 ops appear in decoded words. At least one v0.8 op is the compute
of a Type 9 (abs_f32 ELSE) and of a Type 11 (min_f32) word. Both are
required by llvm_sharc.v8.emulator.

## Tests (all unique CTest names)

- `llvm_sharc.v8.asm.<k>` (5): expected `.s` and `.v8.tsv`, plus the
  structural checks. The `--listing7` request must be refused (exit 3).
- `llvm_sharc.v8.emulator` (seed 21065, 2048 vectors):
  - the fixture `expected/asm21k_words_v8.tsv` (113 rows) must match the
    listing source lines;
  - every word is decoded with the **real lab::v8::decode** and must equal
    sharc-kc's v0.8 listing field by field;
  - an independent opcode check (TR Tables B-1/B-2, bits 19:12 and CU) runs
    for every v0.8 op and cop;
  - each kernel runs on the **real lab::v8::run** with I7 = 0/1 and must be
    bit-exact against the IR interpreter and native C. Stacks must be empty,
    steps must equal the lane-local executor's, and unnamed registers, the
    other buffer half, I/L and PM must be untouched;
  - an `unsupported_number` from the machine on an interpreter-in-domain
    vector is a failure.
- `llvm_sharc.golden` (seed 21065, 4096 vectors):
  - the 5 new kernels run interpreter first, then native, then the
    lane-local executor (I7 = 0/1) and the 3 option variants. A native
    excluded-builtin input on an in-domain vector fails;
  - the skipped vectors are listed per reason;
  - 64 hand-written IR cases × 4 option sets cover:
    - 6 icmp predicates × 2 operand orders in an i32 select, a float select,
      a diamond and a triangle branch;
    - 8 MIN/MAX select patterns;
    - IF-conditional AND/MAX on the true and the false side;
    - i64 with constant halves;
    - abs(INT_MIN) without poison;
    - the former fneg/clamp cases.
- `llvm_sharc.reject`: 41 cases (23 old: fneg and clamp were removed; 18
  new): sitofp_wide, uitofp, fptoui, fptosi_i64, icmp_ult (select),
  icmp_ult_br, icmp_i64, icmp_two_uses, i64_mul, shl_31, ashr, sext,
  select_i64, umin, copysign, sub_nsw, fneg_nsz, builtin_sig.

Commands:

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    ctest --test-dir build -R llvm_sharc --output-on-failure

Final run [TEST, base 9a722dd plus this commit, 2026-12-27, GCC 13 Debug, LLVM
18.1.3]: `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` gave **100%
tests passed, 0 failed out of 327**.
- 3 `module.*` tests were skipped by design.
- 32 tests are `llvm_sharc.*` (26 before, plus 5 `v8.asm` and `v8.emulator`).
- llvm_sharc.golden took 61 s and llvm_sharc.v8.emulator 1.8 s. Other lanes
  ran at the same time.

## asm21k fixture (self-generated)

- `tools/asm21k_words.sh BUILD OUT [SRC]` now writes two tables:
  - `asm21k_words.tsv` for kernels without a `.v8.tsv`; it is unchanged;
  - `asm21k_words_v8.tsv` (new, 5 kernels, 113 rows).
- The optional SRC lets a scratch probe file be assembled for syntax checks.
- It runs the route-2 build read-only, in `sharc-lab-g21k-multilib:1` with
  `--network none`.
- [OBS, 2026-12-27] asm21k accepted every v0.8 form (probe of all 22 ops,
  `IF c` forms and Type 9 with a v0.8 cop) without a21000 warnings. The
  probe words had the TR opcodes.

## Evidence

- [TEST, `llvm_sharc.v8.emulator 21065 2048`] All 113 asm21k words decode
  with lab::v8::decode to sharc-kc's listing. All 5 programs are bit-exact on
  lab::v8::run against the IR interpreter and native C, with I7 = 0/1. The
  machine raised no `unsupported_number`.
  - Runs: q31_pan 3584, iclamp 3584, phase64 4096, rect_limit 3840, quant 2548.
  - Interpreter out of domain: 256, 256, 0, 128 and 774 vectors.
- [TEST, `llvm_sharc.golden 21065 4096`] Native == interpreter == executor
  for 21 kernels, plus the 64 IR cases.
  - Skipped per reason:
    - q31_pan: fix_by 128, float_by 384 (scale edges);
    - iclamp: clip INT_MIN 512;
    - rect_limit: fneg(+0) 256;
    - quant: trunc_by 813, fptosi −1 < v < 0 327, \|v\| ≥ 2³¹ 8,
      exact-zero sum 406.
- [TEST] The native C builtins (host double arithmetic, nearbyint/trunc/
  nextafter) agree with `src/v8num.cpp` (integer arithmetic) on every
  in-domain vector. The real lab::v8 machine agrees with both.
- [DOC] Form choices cite DOMAIN_V8 §1-§5. The opcodes follow TR Tables
  B-1/B-2 (pp. B-3…B-5). Exactness arguments are in IR-SUBSET-V8.md.
- [HYP] Each restriction (fneg +0, TRUNC −1 < v < 0, CLIP INT_MIN, scale and
  range bounds) comes only from the contract domain, not from hardware
  measurements. HV-truncneg, HV-fixtie and HV-float40 remain open.

## Mutation check (scratch: `/tmp/claude-1000/s/467824994861/scratchpad/llvm-v8/mut/mutate.py`)

Each mutant edits one line of `src/` and rebuilds. It then runs, separately:
- `llvm_sharc.golden 21065 512`;
- `llvm_sharc.v8.emulator 21065 512`;
- the text tests (asm, v7.asm, v8.asm, reject).

The file is restored in try/finally.

| mutant | golden | v8.emulator | text |
|---|---|---|---|
| C1 i64 add high half without carry | kills | kills | kills |
| C2 i64 sub high half as add_ci | kills | kills | kills |
| C3 icmp slt as LE | kills | – | – |
| C4 false-side fold without negation | kills | – | – |
| C5 MIN/MAX pattern swapped | kills | – | – |
| C6 llvm.abs with MIN | kills | kills | kills |
| C7 fix_q31 scale 30 | kills | kills | kills |
| C8 float_q31 scale -32 | kills | kills | kills |
| C9 fptosi as FIX | kills | kills | kills |
| C10 icmp branch as float COMP | kills | kills | kills |
| C11 shl 32 keeps the low half | kills | kills | kills |
| C12 i64 or | kills | kills | kills |
| C14 no IF-conditional fold | – | kills | kills |
| C15 v0.8 ops not foldable into branches | – | kills | kills |
| C16 v0.8 ops not pairing barriers | – | – | – |
| C17 i32 select copy with float PASS | kills | – | – |
| T1 text | – | kills | kills |
| L1 listing | – | kills | kills |
| L2 listing | – | kills | kills |
| S1 checker | – | – | kills |
| S2 checker | – | – | kills |
| N1 v8num | kills | kills | – |
| N2 v8num | kills | kills | – |
| C13 NOT not recognised (xor -1) | – | kills | kills |

24 mutants were run:
- 23 are killed by at least one test.
- C16 survives. It removes v0.8 ops as pairing barriers. It is equivalent:
  pairing merges only float mul/add/sub, it respects register dependences,
  and no merged instruction can land between a COMP and its IF compute, or
  between the two halves of an i64 add/sub (they are adjacent). The barrier
  is defensive.
- C13 was rerun after a first variant failed to build (unused lambda under
  -Werror). It is also semantically equivalent (`R = R XOR -1` instead of
  NOT), and it is killed by the text and v8.emulator checks.
- C3, C4, C5 and C17 change paths that only the hand-written golden IR cases
  reach. The golden test kills them.
- N1 and N2 change `src/v8num.cpp`, which both the interpreter and the
  executor use. The independent native C builtins and the real lab::v8
  machine kill them.

## Uncertainty and limits

- An i32 phi is still rejected (`int_phi`), although `pass_i32` would now
  allow integer copies. Not needed by the v0.8 kernels.
- Unsigned compares of two values are rejected. A carry condition is not in
  scope.
- The sitofp range proof is deliberately small: constants, smin/smax,
  `and` with a mask, and select.
- The IF-conditional fold applies only to v0.8 ops, so older kernels keep
  `IF c PASS` and stay byte-identical.
- An i64 add/sub can be split by the exit `JUMP (DB)`. phase64 has its
  sub_ci in a delay slot, and the real machine runs it correctly. This
  relies on branches not writing AC (DOMAIN_V8 §5).
- The golden test now takes about 61 s in Debug.

## Blockers

None. No root contract change is needed.

## Next check

- Hardware (coordinator HV items):
  - quant with v ∈ (−1, 0) decides HV-truncneg;
  - q31_pan with odd in and pan = 0.5 decides HV-fixtie;
  - phase64 checks the carry chain and AC across a delayed branch;
  - rect_limit checks a Type 11 with a v0.8 compute.
- The coordinator can write oracle rows from the table above. The g21k lane
  can assemble `expected/<k>.s` independently and compare with
  `expected/asm21k_words_v8.tsv`.

## Previous step: contract v0.4–v0.7 emission (b9e1618)

### Summary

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

### New kernels (original C, committed `.ll`, `.abi`, expected `.s` / `.v7.tsv`)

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

### Tests (all unique CTest names)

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

### asm21k fixture (self-generated, stated here as required)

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

### Evidence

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

### Mutation check (scratch: `/tmp/claude-1000/s/467824994861/scratchpad/llvm-v7/mut/mutate.py`)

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

### Uncertainty and limits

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

### Incident (needs coordinator attention)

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

### Blockers

None. No root contract change is needed.

### Next check

- Hardware (coordinator-owned HV items): pow_n at n ∈ {1, 2, 65535} for
  HV-short and LCNTR=Rk; shaper2 for HV-call; clip_knee/comp_knee for HV-par
  (Type 9 compute timing) and conditional PC-relative jumps.
- Extend the exit-test recogniser (loop_two shape, `icmp ult`) once a
  coordinator decision covers it.
