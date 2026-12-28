# A8 LLVM lane: sharc-kc contract v0.9 emission (DAG1 addressing)

- **Branch:** lab/llvm. **Base commit:** 6c0eef0 (main, reached with
  `git merge --ff-only main` from 3614037). It contains G3h: lab::v9 decode
  and run, and lab-asm v0.9. The final commit is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`. The new subset rules,
  the register convention and the open I7 point are in
  `experimental/llvm-sharc/IR-SUBSET-V9.md`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11).
  No new dependency, no network and no fast-math. The new test also links
  the in-tree `lab_assembler` library.

## Summary

sharc-kc now emits the contract v0.9 DAG1 forms (IR-SUBSET-V9.md):
- **ABI:**
  - new slot kinds `param_array`, `state_array` (N ≤ 1024 words) and `circ`
    (base, 2 ≤ L ≤ 1024, pointer word);
  - overlap, self-overlap and short-word-space checks.
- **Linear arrays:**
  - A GEP with a constant index becomes Type 14 absolute.
  - A GEP with an affine index of the innermost DO loop's IV becomes a
    stream:
    - Type 15 `DM(0x0, Ik)` for all accesses of the pass but the last;
    - then Type 4 `DM(Ik, s)` (−32 ≤ s ≤ 31, L = 0) or Type 3
      `DM(Ik, Mm)`.
  - Bounds are proven over the IV range. clang's `k ^ 15`, `(r << 5) | 3`
    and `and 0xFFFFFFFF` are proven affine.
  - IVs may now start at a constant.
- **Circular buffers:**
  - `__sharc_circ_read/write/advance` have exact UM 4-10 wrap semantics,
    the same in the IR interpreter and in native C (independent code).
  - Every circular access is a validating Type 3 (an M register, |M| < L).
    A read(0) or write fuses with a following constant advance.
  - An offset read uses a cursor register.
  - A param offset or step is loaded into M with Type 14.
  - Entry is `B, L, I = DM(ptr)`; exit is `DM(ptr) = I` (Type 14), then
    `L = 0`.
- **Registers:**
  - I0–I6 and M0–M7 are allocated; I7 is reserved and never postmodified.
  - Every L is set (linear: 0). B is written for every used I register
    (a B write also sets I).
  - An 8th I register or a 9th M register is rejected.
- **Listings:** `--listing9` adds the `mreg` and `dag` columns. v0.9 kernels
  refuse `--listing7` and `--listing8` (exit 3).

Older outputs are byte-identical:
- all 22 programs (`.s`, `.tsv`, `.nolisting`, `.v7.tsv`, `.v8.tsv`), the
  graph outputs, and gain_q31 vs `integration/kernels/gain.tsv`
  (llvm_sharc.g3_listing);
- `expected/asm21k_words.tsv` and `asm21k_words_v8.tsv`: the regenerated
  tables compared `same`;
- `git diff 6c0eef0 -- experimental/llvm-sharc/expected` shows only new
  files. `tools/build_kernels.sh` regenerated every old `.ll` identically.
  The exception is five v0.8 `.ll` files, which differed only in
  `source_filename` (they had been generated from another cwd). They were
  restored unchanged.

## New kernels (original C, committed `.ll`, `.abi`, `expected/<k>.s` and `<k>.v9.tsv`)

Sync slots are at 0xC100…, params at 0xC300…, code at 0x9000 and ret_sync
at 0x8192. The word count includes the exit jump and its two delay slots.
"Steps" is the run length on lab::v9::run.

| kernel | forms used (count) | words / steps | ABI slots | exact input domain |
|---|---|---|---|---|
| `delayv`: varispeed delay line, y = buf[p + d]·g, buf[p] = x, p += step | Type 17 B×2, L×4, M×1; Type 14 I×2 and M×2 (param d and step), DM(ptr) = I ×2; Type 3 load×2 (cursor, dummy advance), store×1 (M = 0 write); Type 15 cursor read; Type 14 param load; mul_f32 | 22 / 22 | x sync_in, d param i32 0xC300, step param i32 0xC301, g param f32 0xC302, buf circ B = 0xC240 L = 16 ptr 0xC210, out sync_out | 0xC240 ≤ p < 0xC250; −16 < d < 16; −16 < step < 16; buf[wrap(p + d)]·g in the mul domain (IR-SUBSET §5). Tested: every p against d, step ∈ {0, ±1, ±15, 8} and random values in (−16, 16); 35 chained samples; out of domain: p ∈ {B−1, B+L, B+L+1, B+2L, 0, 2³²−1}, d and step ∈ {±16, 17, INT32_MAX, INT32_MIN} |
| `fir8`: 8-tap FIR (c[0..7]) over a circular history, plus a linear snapshot snap[0..7] | Type 17 B×3 (1 circ, 2 streams), L×4, M×1; Type 14 I and DM(ptr) = I; Type 3 write + advance 1 and read + advance 1 (fused); Type 15 store snap (pre); Type 4 load c and snap (+1); DO 8 | 22 / 64 | x sync_in, c param_array 0xC300 ×8, hist circ B = 0xC230 L = 8 ptr 0xC211, snap state_array 0xC240 ×8, y sync_out | 0xC230 ≤ p < 0xC238; every product and partial sum in the f32 domain. p ends at p + 1 (wrapped). Tested: every p, 19 chained samples (2 wraps); p out of domain as above |
| `comb`: feedback comb walking backwards (advance −1), extra tap at offset 5 | Type 17 B×2, L×4, M×3 (0, 5, −1); Type 14 I×2 and DM(ptr) = I ×2; Type 3 read (M = 0), cursor read, write + advance −1 (fused); Type 15 cursor read | 26 / 26 | x sync_in, g param f32, t param f32, buf circ B = 0xC250 L = 12 ptr 0xC212, out and tap sync_out | 0xC250 ≤ p < 0xC25C; x + g·d and m·t in the f32 domain. Tested: every p, 27 chained samples (backward wrap from B to B + L − 1); p out of domain |
| `blockgain`: in-place block gain, a backward-indexed dot product, a strided matrix column, constant elements | Type 14 store/load buf[0], w[15], buf[15], mat[99]; Type 17 B×4, L×2, M = 32; Type 15 pre loads; Type 4 post +1, −1 (load) and +1 (store); Type 3 store with M = 32 (L = 0); DO 16, 15, 4 | 32 / 142 | x sync_in, g param f32, w param_array 0xC310 ×16, buf state_array 0xC240 ×16, mat state_array 0xC280 ×128, y and edge sync_out | all products and sums in the f32 domain (no circular state). Tested: 4 chained samples |

Hand-written IR cases (golden and the real machine with lab-asm words):
- `i8gep`: byte GEP + shl;
- `i32iv`: i32 IV from 2, sext/zext;
- `regcount`: register trip count n ∈ 0..10 with guard;
- `nested`: streams of two loop levels;
- `two_circ`: two circular buffers, a negative offset, param advance, offset
  read after an advance;
- `circ_loop`: circular ops in a loop with a param step, |s| = L − 1 edges;
- `stride3`: Type 4 with +3 and −5;
- `stride40`: Type 3 with M = −40 and repeated loads of one element.

## Tests (all unique CTest names)

- `llvm_sharc.v9.asm.<k>` (4): expected `.s` and `.v9.tsv`. `--listing7`
  and `--listing8` must be refused. Structural checks:
  - no I7 postmodify;
  - no write of I7/M7/L7/B7;
  - no conditional move;
  - every I used is set.
- `llvm_sharc.v9.golden` (seed 21065, 512 vectors, chained samples), with
  every pointer position, wrap edge and domain edge as listed above:
  - **IR interpreter == native C == lane-local executor.** The executor runs
    with I7 = 0/1 and the 4 option sets.
  - The 8 IR cases × 400 vectors are checked against the executor.
  - `circ_step` is checked against an independent single-step definition at
    every p ∈ [B−3, B+L+3] and every k edge, for L ∈ {2, 3, 8, 16, 1024} and
    B near 0 and near 2³².
- `llvm_sharc.v9.emulator` (seed 21065, 1024 vectors):
  - **Words.** `expected/asm21k_words_v9.tsv` (102 rows) == the lab-asm words
    of `expected/<k>.s` (library `lab_assembler`). `expected/<k>.s` must equal
    the current emission.
  - **Decode.** Each word goes through the **real lab::v9::decode** and must
    equal the v0.9 listing field by field.
  - **Run.** Each kernel runs on the **real lab::v9::run** with I7 = 0/1 and
    must be bit-exact against the interpreter and native C, with:
    - junk in every R, I0–6, M0–7, L0–6 and B0–7;
    - steps equal to the lane-local executor's;
    - empty PC and loop stacks and no pending delay slots;
    - no new DM words, and no DM change outside the output, state, array,
      circ and pointer words;
    - unnamed R/I/M/L/B and I7/L7/B7/M7 unchanged, every named L = 0 at
      exit, and PM unchanged.
  - **Out of domain.** Out-of-domain pointers and offsets must be out of the
    interpreter's domain **and** give `unsupported_state` on the machine
    (56 cases over the 3 circ kernels, plus 36 for the IR circ cases).
  - **IR cases.** The 8 IR cases also run on the machine, from lab-asm
    words.
  - **Coverage.** Required: Type 3 load/store, Type 4 load/store, Type 17
    M/L/B, Type 14 I/M load, Type 14 I store, Type 15 through a DAG1
    register, Type 14 data, and DO.
- `llvm_sharc.reject`: 60 cases (41 old + 19 new):
  - array access: v9_nonaffine, v9_oob, v9_misaligned, v9_store_param,
    v9_store_const, v9_escape, v9_selptr (a conditional address);
  - registers: v9_iregs (would need I7), v9_mregs (9th M);
  - loops: v9_condstore (a conditional store in a loop), v9_outer_iv,
    v9_reg_init;
  - circular builtins: v9_circ_k (|k| = L), v9_circ_step (|s| = L),
    v9_circ_var (step computed in R), v9_circ_uses (param with another use),
    v9_circ_direct, v9_circ_wrongarg, v9_circ_sig.
- `llvm_sharc.abi`: 23 cases (12 new):
  - circular buffer: L = 1025 and L = 1 (L too large or small), circ i32,
    pointer inside its own buffer, pointer overlapping a param, a missing
    field, kind state_array for a circ use;
  - arrays: array length 0, array overlap, short-word space, param_array
    stored.

Commands:

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    ctest --test-dir build -R llvm_sharc --output-on-failure
    bash experimental/llvm-sharc/tools/asm21k_words.sh <route-2 build> <fresh dir outside the checkout>

Final run [TEST, base 6c0eef0 plus this commit, 2026-12-28, GCC 13 Debug, LLVM
18.1.3]: `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` gave **100%
tests passed, 0 failed out of 365**.
- 3 `module.*` tests were skipped by design.
- 38 tests are `llvm_sharc.*`: the 32 from before, plus 4 `v9.asm`,
  `v9.golden` and `v9.emulator`.
- Times: llvm_sharc.v9.golden 30 s, llvm_sharc.v9.emulator 19 s and
  llvm_sharc.golden 54 s.

## asm21k fixture (self-generated)

- `tools/asm21k_words.sh` now writes three tables:
  - `asm21k_words.tsv`, without the v8/v9 kernels;
  - `asm21k_words_v8.tsv`;
  - `asm21k_words_v9.tsv` (new: kernels with a `.v9.tsv`; 4 kernels, 102
    rows).
- It uses the route 2 build at `sharc-lab-external/g21k/build-m32`,
  read-only, in `sharc-lab-g21k-multilib:1` with `--network none`.
- [OBS, 2026-12-28] asm21k/a21000/ld21k accepted all 4 kernels without
  warnings. The two older tables were regenerated `same`.
- Every asm21k word equals the lab-asm word (llvm_sharc.v9.emulator).

## Evidence

- [TEST, `llvm_sharc.v9.emulator 21065 1024`] All 102 asm21k words equal
  lab-asm's words and decode with lab::v9::decode to sharc-kc's v0.9
  listing.
  - The runs on lab::v9::run are bit-exact against the IR interpreter and
    native C: delayv 12288, fir8 12288, comb 12288, blockgain 8192.
  - The IR cases ran 512–3072 times each.
  - The interpreter marked no committed-kernel vector out of domain.
  - Every out-of-domain pointer or modify vector gave `unsupported_state`.
- [TEST, `llvm_sharc.v9.golden 21065 512`] Native == interpreter ==
  executor for the 4 kernels and the 8 IR cases. circ_step matches the
  independent definition on every edge.
- [OBS] The asm21k route-2 build accepted every emitted v0.9 text form.
- [DOC] Form semantics: DOMAIN_V9 §2–§3 (B write sets I, Type 4 needs
  L = 0, circular rule UM 4-10/4-11, I7 postmodify unsupported). The
  circular wrap formula is the UM 4-10 rule restricted to |M| < L.
- [HYP] Hardware behaviour of these forms has not been measured. The
  machine lane's model is the only executable reference. The B-sets-I side
  effect used for linear streams is a DOMAIN_V9 statement, not a lab
  measurement.

## Mutation check (scratch: `/tmp/claude-1000/s/467824994861/scratchpad/llvm-v9/mutate.py`)

Each mutant edits one line of `src/`. The script rebuilds `sharc-kc` and
`llvm_sharc_v9_test`, then runs:
- the 4 v9.asm checks, reject and abi;
- `golden 21065 48` and `emulator 21065 48`.

The file is restored in try/finally.

22 mutants were run, and all are killed:

| mutants | killed by |
|---|---|
| post6 sign, stream start + 1, no post (all pre), post first, M stride + 1, no linear L = 0, circ L − 1, no cursor sync store, fused step negated, xor/or affine rules wrong, cursor without the Type 15 read, cursor wrong M, pointer saved to ptr + 1 | asm and golden and emulator |
| no L = 0 restore at exit | asm and emulator ("L not 0 at exit") |
| bounds off by one, M limit 9 | reject |
| pointer inside its own buffer accepted | abi |
| circ wrap +L−1 | golden and emulator |
| Type 4 strides 2..31 off by one (`t4_range`) | golden and emulator, after the `stride3` IR case was added. The first run left it alive: no test had a Type 4 stride other than ±1 |
| circ_step domain `p > B+L` (`circ_dom`) | golden, after the direct circ_step edge check was added. In the first run it survived because the interpreter then wrote the pointer word and failed later by chance |

`no_save` was first written as a line deletion that did not compile; it was
rerun as "save to ptr + 1".

## Uncertainty and limits

- The B write for linear streams. With L = 0, B is not read (DOMAIN_V9).
  sharc-kc still writes `Bk = start` instead of `Ik = start`, so no DAG1
  register the code depends on is undefined. This relies on "a B write also
  sets I". The machine model and the decoder agree with this. If the
  coordinator prefers `Ik =` with no B write, it is a one-line change in
  `plan_dag`.
- **Stream rule.** Each stream must be accessed once per pass in one block
  that dominates the latch. v0.7 loop bodies are straight line anyway, so
  this is defensive.
- **Cursor read.** A circular read at k ≠ 0 costs 4 words. The pointer is
  stored before it only if the kernel advances the buffer. A Type 3 with an
  M register is the only validating way to compute wrap(p + k), and v0.9
  has no MODIFY.
- **Param offsets.** A param offset or step load may have no other use,
  because it is read straight into M. A second load of an asynchronous param
  could differ.
- **Not supported:**
  - arrays in internal functions;
  - streams driven by an outer IV;
  - an IV that is used other than as an index;
  - i32 data arrays (the slot type is accepted, but no kernel uses one);
  - constant stores.
- **Open point (coordinator, ABI owner).** The ADI C-runtime convention
  (I7 = stack pointer, reserved M constants) is not implemented. See
  IR-SUBSET-V9.md §4. The M/I-register note there is from memory, not from a
  cleared document.
- llvm_sharc.v9.golden takes about 30 s and llvm_sharc.v9.emulator about
  19 s (Debug, in the parallel full run).

## Blockers

None. No root contract change is needed.

## Next check

- Hardware (coordinator HV items):
  - delayv on hardware with p at B + L − 1 and d = ±15 checks the wrap;
  - comb checks a backward wrap from B;
  - out-of-domain p is not for hardware (it is unsupported_state by
    contract).
- The g21k lane can independently assemble `expected/{delayv,fir8,comb,
  blockgain}.s` and compare with `expected/asm21k_words_v9.tsv`.
- Coordinator decisions:
  - I7 role under the ADI C runtime;
  - whether `Bk =` or `Ik =` is preferred for linear streams.


## Previous step: contract v0.8 emission (3614037)

- **Branch:** lab/llvm. **Base commit:** 9a722dd (main, reached with
  `git merge --ff-only main` from b9e1618; it contains G3g: lab::v8::decode
  and lab::v8::run). Final commit: see the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`. New subset rules are in
  `experimental/llvm-sharc/IR-SUBSET-V8.md`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11). No
  new dependency, no network, no fast-math.

### Summary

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

### New kernels (original C, committed `.ll`, `.abi`, `expected/<k>.s` and `<k>.v8.tsv`)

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

### Tests (all unique CTest names)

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

### asm21k fixture (self-generated)

- `tools/asm21k_words.sh BUILD OUT [SRC]` now writes two tables:
  - `asm21k_words.tsv` for kernels without a `.v8.tsv`; it is unchanged;
  - `asm21k_words_v8.tsv` (new, 5 kernels, 113 rows).
- The optional SRC lets a scratch probe file be assembled for syntax checks.
- It runs the route-2 build read-only, in `sharc-lab-g21k-multilib:1` with
  `--network none`.
- [OBS, 2026-12-27] asm21k accepted every v0.8 form (probe of all 22 ops,
  `IF c` forms and Type 9 with a v0.8 cop) without a21000 warnings. The
  probe words had the TR opcodes.

### Evidence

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

### Mutation check (scratch: `/tmp/claude-1000/s/467824994861/scratchpad/llvm-v8/mut/mutate.py`)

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

### Uncertainty and limits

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

### Blockers

None. No root contract change is needed.

### Next check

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
