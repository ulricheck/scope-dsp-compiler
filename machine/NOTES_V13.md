# Machine lane notes, contract v0.13 (D-042)

`lab::v13::execute`, `step` and `run` live in `machine/execute_v13.cpp`. They follow
`include/lab/DOMAIN_V13.md` and `include/lab/contract_v13.hpp` at main 5627bc4 (D-042), with the
coordinator rulings A13-1 … A13-6 and row F2i of main 75ae906 and ruling Q13-2 (F10) of main c830698, on
top of
DOMAIN_V12 … V2. Everything not listed here is as in NOTES_V12.md and earlier notes. The v0.1 to v0.12
sources and tests are unchanged.

Sources read as data only: `integration/studio_kit/observed/t3r3-20261229-142157.tsv` (OBS rows) and the
probe sources `integration/studio_kit/t3r3/t3_{shfl,btfl,fdfl,fixfl,mffl,par,cmov,modw,dot,dote1,dot4}.s`
(to map each row to its instruction sequence). `oracle/` and the `*_model.py` / `*_compare.py` files were
not read; the pass counts were derived by hand from the B4 rule and agree with the task's
"dot k + 2, dote1 / dot4 k + 1".

## API and implementation

- Signatures as contract_v13.hpp. `lab::v13::decode` is the decoder lane's; the tests link a TEST-ONLY
  stub (`tests/stub_decoder_v13.cpp`, tag 0xDE, made-up words).
- `execute_v13.cpp` is `execute_v12.cpp` copied into `lab::v13` with these changes:
  - **F1–F7** (`shifter`): register-form sv by the §1 table; btst_r takes every p. The `_i` forms keep
    their V10 domain and v0.12 flags, except F2i: ashift_i / or_ashift_i sv unknown for n > 0
    (ruling A13-2).
  - **F8** (`compute_v8`, FIX/TRUNC): R = +2³¹ gives an = 0, av = ai = 1 known, avs / ais `sticky_unk`;
    R = −2³¹ gives an = 1, av = ai = 0 and leaves avs / ais alone.
  - **F9**: the −0 product (mul_f32 and the multiplier part of mf_mul_*, discarded or not) writes mn = 1.
  - **F10** (`multifunction`): the sign of the discarded overflowing product is sign(x) ⊕ sign(y).
    Positive: mn = mu = mi = 0, mv = 1, mvs `sticky_unk`, mus / mis unchanged. Negative: the v0.12 L8 rule in full (ruling Q13-2): mn mv mu mi unknown, mvs mus mis unknown
    unless already 1. The code already did this; Q13-2 only confirms it, and a labelled test was added.
  - **B1**: the v0.6 "no ELSE with a cop requires TRUE" check exempts jump_pc6 that is not delayed. The
    existing `branch()` already runs the cop iff taken and does nothing when false.
  - **B2**: `modify()` = I7 check, then `post_index(I, s32(M), L, B, Type 3)` (L9 included), commit I.
  - **B3**: dm_load_post / dm_store_post accept a condition. The generic condition step (position 4)
    returns ok on false before `dag_move` runs, so no DAG or access check is made.
  - **B4**: `do_loop()` pushes `{e, 0, cond, false}` for do_until and skips the count check.
    exec_impl adds e < P + 3 → `bad_sequence`. step() adds the e − 2 test and the condition-loop end
    (below).
- **step() for condition loops.** All of this happens outside a delay slot, for the innermost loop only,
  as DOMAIN_V7 §3.
  - At pc = e − 2 with term ≠ always, after the mode1 / canonical / pc / fetch / decode checks: evaluate
    term with `evaluate()` (DOMAIN_V12 §1, the same function as every condition). An indeterminate
    outcome, or a DOMAIN_V3 unsupported case, returns `unsupported_state` with nothing changed.
  - Execute the instruction. Only on success set `loop_stack[k].ending` to the outcome. The loop record
    is indexed, because a DO cannot succeed at e − 2 or e (nesting rule).
  - At e: loop back iff !ending, with ending = false and pc = b. Otherwise pop both stacks and continue
    at e + 1. The e + 1 address bound uses this decision, as for counter loops.
- Atomicity is unchanged in kind. The e − 2 test runs on the unmodified Machine, and `ending` is written
  only after the instruction succeeded.

## Rules relied on (DOMAIN_V13 section → code → evidence)

| Rule | DOMAIN_V13 | Code | Evidence (as DOMAIN_V13 states it) |
|---|---|---|---|
| ashift_r sv overflow rule, every n | §1 F1 | `shifter` | OBS 15 rows (MM-002); HYP x ≠ 0 / x = 0 for n ≥ 32 |
| or_ashift_r sv unknown n > 0, 0 for −31 ≤ n ≤ 0, unknown n ≤ −32 | §1 F2, ruling A13-1 | `shifter` | — |
| ashift_i / or_ashift_i sv unknown n > 0, 0 for n ≤ 0 | §1 F2i, ruling A13-2 | `shifter` | — (MM-002 refutes the V10 basis) |
| lshift_r / or_lshift_r sv = (n > 0) | §1 F3 | `shifter` | OBS; HYP x = 0 with n ≥ 32 |
| bit ops sv = (p < 0 or p > 31) | §1 F4 | `shifter` | OBS t3_btfl |
| btst_r every p | §1 F5 | `shifter` | OBS t3_btfl |
| field ops sv | §1 F6, F7 | `shifter` | OBS t3_fdfl; len6 = 0, bit6 > 32 unknown; or_fdep_se_r unchanged |
| FIX/TRUNC ±2³¹ flags | §1 F8 | `compute_v8` | OBS t3_fixfl; HYP for avs/ais at −2³¹ |
| −0 product mn = 1 | §1 F9 | `compute`, `multifunction` | OBS t3_fixfl, t3_mffl |
| discarded overflowing product | §1 F10 | `multifunction` | OBS 1 row (t3_mffl prec_ovf); HYP mus/mis |
| zero sums | §1 F11 | unchanged (v0.12 L6) | OBS rows now reproduced |
| B1 jump_pc6 IF cond, cop, no ELSE | §2 B1 | `exec_impl` field check, `branch` | OBS t3_par (EQ), HYP other conditions |
| B2 modify | §2 B2 | `modify` | OBS t3_modw |
| B3 conditional Type 3 | §2 B3 | `exec_impl` (condition before `dag_move`) | OBS t3_cmov (EQ, L = 0), HYP others |
| B4 do_until, e − 2 test | §2 B4, §3 | `do_loop`, `step` | OBS t3_dot / t3_dote1 / t3_dot4 (EQ), HYP others |
| v0.12 equivalence | §6 | the whole file | TEST machine.v13.v12same |

## Error precedence

The v0.12 order (NOTES_V12.md), and:
- **1 (unsupported)**: the following are unsupported.
  - do_until with cond = always, a cond outside the seven values, rx ≠ 0, count ≠ 0, imm ≥ 2²⁴, a cop,
    delayed or else.
  - modify with a condition, cop, else, delayed, count or dag ≠ none.
  - A conditional cop without ELSE on call_pc6 or rts, or on a delayed jump_pc6.
  - A condition on every other non-compute, non-branch op except dm_load_post / dm_store_post.
- **2 (bad_register)**: modify with ireg > 7 or mreg > 7.
- **3 (bad_sequence)**: a DO in a delay slot, then do_until with e < P + 3. This includes e ≤ P; see
  A13-3.
- **4 (condition)**: B1 and B3 conditions here. An indeterminate condition is `unsupported_state`; a false
  one is ok with nothing changed.
- **6 (unsupported_state)**:
  - modify: I7, then the DOMAIN_V9 §3 postmodify domain.
  - B3 (true only): the DOMAIN_V9 / L9 checks, then bad_address (7).
  - do_until: the DOMAIN_V7 §2 domain checks (e ≥ 2²⁴, 6 loops, 28 PC entries, nesting).
- **step(), e − 2 test**: after mode1, canonical, the pc bound, the PM fetch and decode; before the
  instruction's own checks (A13-4).

## Ambiguities (each with a minimal example) and the coordinator rulings

Each case was first implemented on its most literal or most conservative reading. The coordinator
ruled on all six (DOMAIN_V13 "Rulings", main 75ae906):
- **A13-1** and **A13-2** changed lab::v13 (second commit on lab/machine);
- **A13-3 … A13-6** accept the implementation as it stands.

- **A13-1 (F2 for n ≤ −32).** The F2 row says "sv = 0 for n ≤ 0 (V10)". V10 only covered
  −31 ≤ n ≤ 0, v0.12 left n ≤ −32 unknown, and no or_ashift row was observed.
  - **Implemented:** the literal text, so sv = 0 known for every n ≤ 0.
  - Example: R3 = 0, R1 = 0x80000000, R2 = −32 (0xFFFFFFE0), `R3 = R3 OR ASHIFT R1 BY R2`. v13 gives
    R3 = 0xFFFFFFFF and sv = 0 known; v0.12 gave sv unknown.
  - If the coordinator meant only the V10 range, n ≤ −32 should stay unknown. That is a one-line change.
  - **Ruling A13-1 (now implemented):** sv = 0 for −31 ≤ n ≤ 0, unknown for n ≤ −32 (as v0.12). The
    example now gives sv unknown. ashift_r keeps sv = 0 for every n ≤ 0 (F1, OBS n = −32, −40).
- **A13-2 (the `_i` forms keep a rule MM-002 refutes).** §1 "Not changed: every `_i` shifter form". So
  ashift_i and or_ashift_i keep the V10 sv = (n > 0), which is the same TR reading MM-002 shows wrong for
  ashift_r.
  - **Implemented** as written.
  - Example: R1 = 0xC0000000, `R3 = ASHIFT R1 BY 1` (immediate) → sv = 1 known (V10). The register
    form with R2 = 1 → sv = 0 (OBS t3_shfl lost1).
  - Recommend: F1 for ashift_i, and sv unknown for or_ashift_i with n > 0, or both unknown for n > 0
    until an `_i` row is recorded.
  - **Ruling A13-2 / row F2i (now implemented):** ashift_i and or_ashift_i sv unknown for n > 0; sv = 0
    for n ≤ 0. F1 is not applied to the immediate form. The example now gives sv unknown. lshift_i /
    or_lshift_i keep sv = (n > 0); the `_i` domain (|n| ≤ 31) is unchanged.
- **A13-3 (do_until with e ≤ P).** Ruling: accepted as implemented. The check sits at the position
  of the V7 e ≤ P check, before the loop-stack and PC-stack limits. The code checks it just before
  do_loop(), whose first check is e ≤ P / e ≥ 2²⁴; e < P + 3 and e ≥ 2²⁴ cannot both hold, so the
  order is the same. Two rules apply. DOMAIN_V7 §2 makes "e ≤ P" `unsupported_state`, a
  domain check at position 6. B4 makes "e ≥ P + 3, else `bad_sequence`".
  - **Implemented:** `bad_sequence` for every e < P + 3, at the bad_sequence position, so it also beats
    the 6-loop and 28-entry checks.
  - Example: `DO (PC, 0) UNTIL EQ` (imm = 0) at P = 0x40 → `bad_sequence`. With 6 loops active and
    imm = 1 → `bad_sequence`, not `unsupported_state`.
- **A13-4 (where the e − 2 test sits in step()).** Ruling: accepted as implemented. B4 says only "step() first evaluates term … before the
  instruction at e − 2 executes".
  - **Implemented:** after the step() checks that do not depend on the instruction (mode1, canonical,
    pc bound, PM fetch, decode), and before execute's own order.
  - Example: e − 2 holds `R16 = PASS R1` (bad_register), az unknown, UNTIL EQ → `unsupported_state`
    (the test). A missing PM word at e − 2 → `bad_address`.
- **A13-5 (Loop records outside the v0.13 forms, input Machines only).** Ruling: accepted as
  implemented.
  - **Implemented:**
    - A counter loop with ending = true: ending is ignored, as is `remaining` of a condition loop.
    - A term outside the seven Cond values: `unsupported_state` at the e − 2 test.
    - The test, like the DOMAIN_V7 loop end, is not made while a delay slot is pending. A loop with a
      pending slot cannot arise, because branches are rejected inside loops.
  - Example: loop_stack = {{0x13, 5, always, true}}, pc = 0x13 → counter rule (remaining 5 → 4, back to
    b).
- **A13-6 (unused fields on the new ops).** Ruling: accepted as implemented. B2 says "cond = always, cop = nop, all other fields default".
  - **Implemented** with the O9-1 / O7-5 precedent. On modify, unused register fields and imm are
    ignored. cond, cop, else, delayed, count and dag ≠ none are `unsupported`.
  - For do_until "as do_lce" was applied: rx ≠ 0 is `unsupported`, and rn / ry / ireg / ra / rs /
    rxa / rya are ignored.
  - Example: `modify ireg=0 mreg=1 rn=15 imm=0x123` → ok (I0 += M1). `do_until rx=1` → `unsupported`.

## Readings confirmed for the independent side (coordinator question, no code change)

- **B3:** the order is bad_register (step 2), then the condition (step 4), then every DAG check
  (inside dag_move, reached only when the condition is true). A false condition with I7 is ok and changes
  nothing. Tested in machine.v13.forms (b3: I7, M = −L, I outside the buffer, no access; false gives ok
  with nothing changed, true gives the error; bad_register before the condition).
- **B1:** the cop's register fields are checked (bad_register, step 2) before bad_sequence (step 3).
  jump_pc6 with delayed = true, a cop and cond ≠ always is `unsupported` (step 1; only the non-delayed
  form is lifted). Both are tested in machine.v13.forms (b1).

## Tests (machine.v13.*)

| Test | What |
|---|---|
| machine.v13.flags | Covers:<br>- F1–F3 at n = INT_MIN, −40, −32, −31, −1, 0, 1, 2, 30, 31, 32, 33, 256, INT_MAX, with x chosen on both sides of the overflow rule (top n + 1 bits equal / not), including the HYP x = 0 and other-x cases for n ≥ 32;<br>- F2 unknown for every n > 0, 0 for n = −31 … 0, unknown for n = −32, −40, INT_MIN (A13-1);<br>- F2i: ashift_i / or_ashift_i at n = −31, −1, 0, 1, 31 (unknown for n > 0, 0 otherwise), lshift_i / or_lshift_i unchanged, |n| ≥ 32 still rejected (A13-2);<br>- F4/F5 at p = INT_MIN, −32, −128, −1, 0, 1, 31, 32, 127, 128, 256, INT_MAX × 3 x values (btst_r: no write, sz/sv);<br>- F6/F7 for 18 y values (len6 = 0 with bit6 = 0 / 4 / 32 / 33 / 63, bit6 + len6 = 32 / 33 / 36 / 64, len 32 / 33, y[31:12] ≠ 0) × 6 ops;<br>- F8 every FIX/TRUNC form at ±2³¹ × 3 MODE1 × sticky old 0 / 1 / unknown, the neighbours, 40-bit 2³¹ − ½;<br>- F9 mul_f32 and mf_mul_* (written and discarded), RND32 = 1 rejected;<br>- F10 sign ++ / −− / +− × sticky old 0 / 1 / unknown × rn = ra / rs, non-discarded and RND32 = 1 still rejected;<br>- Q13-2: negative discarded product, both sign orders × sticky old 0 / 1 / unknown × rn = ra / rs, prior known mn mv mu mi become unknown, mos untouched;<br>- F11;<br>- the "Not changed" `_i` forms;<br>- **the 46 round 3 row runs**: t3_shfl 15, t3_btfl 8, t3_fdfl 7, t3_fixfl 11, t3_mffl 4 + prec_ovf. Each probe sequence runs from an all-unknown status, with STKY from the record where it was read. Every known flag bit is compared with the recorded ASTAT / STKY word (2248 bits), every flag the probe writes must be known, and every register output must match |
| machine.v13.forms | Covers:<br>- B1: 6 conditions × true / false × forward / backward targets; an indeterminate condition; the old status decides; error order (failing cop, target range, AC unknown, bad_register, delay slot, loop); the "Not lifted" list (call_pc6, rts, delayed) and the ELSE / TRUE forms; t3_par rows through run(); step() with an unknown flag.<br>- B2: the 6 t3_modw rows for I0–I6; L = 0 wraps mod 2³²; M = L; M = −L, \|M\| > L, I outside, L > 2³¹ − 1 → `unsupported_state`; I7; field errors; unused fields; delay slot.<br>- B3: 6 conditions × load / store × true / false with L ≠ 0; an indeterminate condition; false with I7, M = −L, no access, I outside → ok and unchanged (true → the error); bad_register; the not-lifted pre / Type 4 / Type 1 forms; the 6 t3_cmov rows; step() |
| machine.v13.until | Covers:<br>- The 12 t3_dot / t3_dote1 / t3_dot4 rows through run() (passes 3 4 5 3 3 3 / 2 3 4 / 2 3 4, R1 = 0, stacks empty), and k = 1..3 for the flag written at e − 3, e − 2, e − 1 and e, with exact step counts.<br>- The Loop record through each step of a t3_dot run.<br>- All 6 conditions × start values × directions against the pass formula "first j with c(s + d(j − 1))", including never-ending loops → step_limit.<br>- A condition loop inside a counter loop, and a counter loop inside a condition loop; nesting violation.<br>- e < P + 3 (imm 1, 2, 0, −1, −2²³) → `bad_sequence`; execute() push.<br>- Unknown az / an at the test → `unsupported_state` with the Machine unchanged; an unknown flag the condition does not need passes; an unknown flag written after e − 2 is seen in the next pass.<br>- A failing e − 2 instruction leaves ending unrecorded; a branch in the body; field and domain checks; the e = 0xFFFFFF address bound; counter loops unchanged |
| machine.v13.brute | 300000 seeded cases (seed 21065): all 15 register-form shifter ops (btst_r included) on random canonical flag states. The values are checked against the bit-by-bit reference of machine.v12.brute, the flags against an independent formulation of F1–F7. The ashift overflow uses 64-bit s32(x)·2ⁿ ∉ [−2³¹, 2³¹), not the shift-back form the machine uses |
| machine.v13.v12same | 250000 seeded cases (seed 21065):<br>- 2/5 gen10, 2/5 the machine.v12.v11same targeted families, 1/5 B1/B3 neighbours; a random canonical unknown set on 1/3 of the cases.<br>- Runs execute() and step() of lab::v13 against the real lab::v12 and checks §6: equal error and state where v12 is not unsupported_*, except the §1 flag changes. A v12-unknown flag may become known; ashift_r sv may change value (F1); or_ashift_r (F2) and ashift_i / or_ashift_i (F2i) sv may become unknown but otherwise equal v12; v13 never makes any other v12-known flag unknown.<br>- A v12 `unsupported` B1/B3 form, or a wild gen10 op value that v0.13 numbers as modify / do_until (91, 92), may execute; every v13 error is atomic.<br>- Coverage guard: ≥ ¼ v12-domain rows, ≥ 1000 flag-change rows, ≥ 1000 new-form rows.<br>- Extra runs: seeds 7 and 99 with 400000 cases each pass. Seed 7 first exposed the wild-op artefact, which was fixed in the test |

### Mutation check (TEST, 24 mutants of execute_v13.cpp)

Mutants M1–M16 and M18–M20 each fail at least one machine.v13 test:
- **F1–F4:** ashift sv = n > 0; or_ashift known; the F6 len6 = 0 bound; btst_r / bit-op sv for p < 0
  (caught by flags and brute).
- **F8:** an unknown at +2³¹; avs `sticky_unk` at −2³¹.
- **F9 / F10:** mn = 0 for −0; negative discarded product treated as positive; mus `sticky_unk` (all
  caught by flags).
- **B1:** cop run when false (caught by forms); call_pc6 lifted (caught by forms and v12same).
- **B4:** the test reading e − 2's own result; the test at e − 1; e < P + 3 dropped; unknown test
  ignored (all caught by until).
- **B2:** modify ignoring L; modify through I7 (caught by forms).
- **F3:** x = 0 with n ≥ 32 unknown (caught by flags and brute).
- **B3:** a false condition still postmodifies (caught by forms).

After the rulings, four more mutants were checked:
- M21 (A13-1 reverted: or_ashift_r n ≤ −32 known 0): caught by flags and brute;
- M22 (A13-2 reverted: ashift_i / or_ashift_i sv = n > 0): caught by flags. v12same allows this case
  by design;
- M23 (F2i unknown also for n ≤ 0): caught by flags;
- M24 (F2i applied to lshift_i too): caught by flags and v12same.

M17 ("ending not cleared on loop back") is equivalent: a loop-back happens only when ending is already
false.

## Uncertainty and next check

- The OBS rows pin only EQ for B1, B3 and B4, and only L = 0 for B3. The other conditions are HYP, as
  DOMAIN_V13 says.
- After ruling A13-2 no sv rule that the record contradicts is kept. The `_i` ashift sv is unknown
  until HV-ashi (DOMAIN_V13 §7) records it.
- **Next check:**
  - Integration: run the round 3 kernels (t3_dot, t3_dote1, t3_dot4, t3_par, t3_cmov, t3_modw) through
    lab_decoder + lab::v13 and compare with the record.
  - Oracle lane: lab.v13ops.v1 rows against this machine, especially A13-1, A13-3 and A13-4, where the
    oracle may have read the text differently.
  - Hardware: HV-ashsv0, HV-mvneg, HV-condL, HV-cb7 and HV-ashi (DOMAIN_V13 §7).
