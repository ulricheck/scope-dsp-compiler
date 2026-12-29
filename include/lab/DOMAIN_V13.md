# Contract v0.13 numeric and state domain (coordinator-owned, binding; D-042)

This builds on DOMAIN_V12 (and through it V11…V3.1, V2). Everything there still holds unless this file
changes it.
- **Why:** studio T3 round 3 (2026-12-29 14:21, OBS, `integration/studio_kit/observed/t3r3-20261229-142157.tsv`)
  recorded ASTAT after the v0.10–v0.12 shifter, bit, field, conversion and multiply cases, and the behaviour of
  four forms the contract excluded. Checks: `integration.studio.t3r3.flags` (flags against lab::v12) and
  `integration.studio.t3r3.model` (form rules, alternatives ruled out).
- **Part A (flags):** fixes one wrong flag rule (MM-002) and makes known most flags v0.12 left unknown.
- **Part B (forms):** four forms enter the contract: P2–P5 of include/lab/PROBE-EXT.md. Their encodings are those
  of PROBE-EXT.md (TR-derived by the assembler lane, equal to asm21k: `integration.probeext.asm`). P1 (stores of
  ASTAT, STKY, CURLCNTR, LCNTR) stays probe-only (§4).
- **Evidence classes:** OBS = a recorded row shows the value. HYP = the rule extends the observed rows to cases
  with no row; each such case is listed. Everything not listed keeps its v0.12 status (known by the cited rule,
  or unknown).

## 1. Part A: flag rules

All flags below are written as **known** values (DOMAIN_V12 §1), unless marked unknown.

| ID | Ops | v0.12 | v0.13 | Evidence |
|---|---|---|---|---|
| F1 | ashift_r | sv = (n > 0) for −31 ≤ n ≤ 31 (V10, HYP from TR pp. B-65/B-67); unknown for \|n\| ≥ 32 | **sv = 1 iff n > 0 and the shift overflows**: ashift(x, n) shifted right arithmetically by n ≠ x for n ≤ 31; for n ≥ 32, iff x ≠ 0. sv = 0 for n ≤ 0. Every n. | **MM-002**, OBS 15 rows: 0x80000001·1, 0x12345678·4, 3·31, 0x40000000·1 → 1; 0·1, 0·4, 0xC0000000·1 → 0; n = 32, 33, 256 with x = 0x12345678 → 1; n = −1, −31, −32, −40 → 0. HYP: other x with n ≥ 32, and x = 0 with n ≥ 32 (→ 0). |
| F2 | or_ashift_r | sv as ashift (V10) | **sv unknown for n > 0** (not observed; the V10 rule was the TR reading that MM-002 refutes for ashift). sv = 0 for −31 ≤ n ≤ 0 (V10); **unknown for n ≤ −32**, as v0.12 (ruling A13-1). | — |
| F2i | ashift_i, or_ashift_i | sv = (n > 0) (V10) | **sv unknown for n > 0** (ruling A13-2: the V10 basis is refuted by MM-002; the immediate form was not observed). sv = 0 for n ≤ 0 (V10). | — |
| F3 | lshift_r, or_lshift_r | sv = (n > 0) in V10; unknown for \|n\| ≥ 32 | **sv = (n > 0) for every n** | OBS: n = 1, 4, 31, 32, 33, 256 (x ≠ 0), and 0·1, 0·4 → 1; n ≤ −1 → 0. HYP: x = 0 with n ≥ 32. |
| F4 | bclr_r, bset_r, btgl_r | sv = 1 for 32 ≤ p ≤ 127; unknown for p < 0 or p > 127 | **sv = (p < 0 or p > 31)** for every p | OBS: p = 32, 127, 128, 256, −1, −32 → 1; p = 0, 31 → 0. |
| F5 | btst_r | 0 ≤ p ≤ 127 (V10 §3); outside `unsupported_number` | **every p = s32(y).** p < 0 or p > 127: no register written, sz = 1, sv = 1, ss = 0. 0 ≤ p ≤ 127: V10 (sz = 1 iff p > 31 or x[p] = 0, sv = (p > 31)). | OBS: p = 128, 256, −1, −32, each with x = 0 or 0xFFFFFFFF; V10 rows p = 0, 31, 32, 127 equal. |
| F6 | fdep_r, fdep_se_r, or_fdep_r, fext_r, fext_se_r | sv as V10 inside the V10 domain, unknown outside | bit6 = y[5:0], len6 = y[11:6], y[31:12] ignored. **len6 ≥ 1: sv = (bit6 + len6 > 32). len6 = 0 and bit6 ≤ 32: sv = 0. len6 = 0 and bit6 > 32: sv unknown** (not observed). | OBS (x = 0xA5C3F00F or 0): y = 0x204, 0x1204 (y[31:12] ≠ 0), 0x004 (len6 = 0) → 0; 0x840 (len6 = 33), 0x21C (28 + 8), 0x07F (63 + 1) → 1. |
| F7 | or_fdep_se_r | as F6 rows | **unchanged** (sv unknown outside V10; not observed) | — |
| F8 | fix_f32, fix_by_f32, trunc_f32, trunc_by_f32 (L4) | R = +2³¹: an, av, ai unknown; R = −2³¹: av, ai unknown | **R = +2³¹: an = 0, av = 1, ai = 1. R = −2³¹: av = 0, ai = 0** (an = 1 as v0.12). avs/ais: **avs, ais unknown unless already 1** when R = +2³¹ (STKY was saturated in the record); unchanged when R = −2³¹ (HYP: the sticky contribution mirrors av/ai, TR p. B-40). | OBS: FIX and TRUNC of 2147483647.5 (FIX) / 2³¹ (both); −2147483647.5 and −2³¹. |
| F9 | mul_f32 and the multiplier part of mf_mul_* (L7, −0 product) | mn unknown | **mn = 1** | OBS: −5 × 0, 0 × −0.5, −2³¹ × 0 (single), −1 × 0 (single and dual). |
| F10 | discarded overflowing product (L8) | mn, mv, mu, mi unknown; mvs, mus, mis unknown unless 1 | **positive product: mn = 0, mv = 1, mu = 0, mi = 0**; negative product: **the v0.12 L8 rule unchanged** (mn, mv, mu, mi unknown; mvs, mus, mis unknown unless already 1; ruling Q13-2). mvs: unknown unless already 1 (the record cannot attribute MVS between the two overflowing products of t3_mffl prec_ovf). Positive product only: mus, mis unchanged (HYP: mu = mi = 0 contribute 0). | OBS: 1 row (t3_mffl prec_ovf: `F8 = F0 * F4, F8 = F8 + F12`, F0 = F4 = 0x7E967699). |
| F11 | L6 exact zero sum | az = 1, an = 0 (HYP, HV-zsum) | **same values, now OBS** for the observed rows; other zero sums keep the HYP | OBS: −5 + 5 and 5 + (−5) (t3_fixfl zsum, zsum_neg); 1 − 1 as the difference of `F2 = F8 + F12, F3 = F8 − F12` (t3_mffl c_pos, zdiff). |

- **ss** stays 0 for every shifter op (V10); OBS in every recorded shifter row.
- **Mode:** F1–F7 under every MODE1 that passes DOMAIN_V11 §2; F8 as L4; F9–F11 as L6–L8 (RND32 = 0 only).
- **Not changed:** every `_i` shifter form except F2i, `or_fdep_se_r`, `or_ashift_r` for n > 0 (unknown), FIX/TRUNC above
  2³¹, −0 operands, RND32 = 1 variants of L6–L8, non-discarded overflowing products (one
  row, mv = 1; not lifted), M = −L, I7 postmodify.

## 2. Part B: forms

New Op values (contract_v13.hpp): `modify`, `do_until`. P2 and P4 lift exclusions on existing ops. Fields as v0.11
unless stated.

### B1. P2, conditional PC-relative jump with a compute (HV-par)

- **Op:** jump_pc6 with cond ∈ {eq, ne, lt, ge, le, gt}, cop ≠ nop, else_compute = false, delayed = false.
  This replaces, for this case only, the DOMAIN_V6 §2 rule "No ELSE (E = 0) with cop ≠ nop requires
  COND = TRUE" (HV-par).
- **Semantics:** the condition is evaluated once (DOMAIN_V12 §1 for unknown flags). If true, cop executes
  exactly as standalone and the jump is taken (target P + s6(imm), as jump_pc6). If false, **neither** cop nor
  the jump happens; pc advances. The decision uses the status before the instruction (DOMAIN_V6 §2).
- **Evidence:** OBS for `IF EQ JUMP (PC, n), R2 = R2 + R3` (t3_par: 110 / 11; "cop always executes" ruled
  out). The other five conditions and the other cops are HYP (the same gate, TR Type 9).
- **Not lifted:** call_pc6 and rts with this combination; jump_pc6 delayed with this combination. The ELSE
  form and the TRUE form stay as v0.6.
- Loops: as V7, every branch op is `unsupported_state` while loop_stack is non-empty.

### B2. P3, MODIFY (Ia, Mb) (HV-modwrap)

- **Op:** `modify`: ireg = a (0–7), mreg = b (0–7). cond = always, cop = nop, all other fields default.
  Encoding: Type 7 with COND = TRUE, G = 0 (DAG1), compute field 0 (PROBE-EXT P3). Any other Type 7 word is
  `unsupported` in the decoder.
- **Semantics:** I[a] ← the Type 3 postmodify of I[a] by M[b] with L[a], B[a] (DOMAIN_V9, with L9: M = L gives
  I' = I). No memory access, no flags. The DOMAIN_V9 domain checks of a Type 3 postmodify apply (|M| < L or
  M = L when L ≠ 0; I within the buffer), with the same errors.
- **I7:** a = 7 is `unsupported_state` (HV-cb7 open).
- OBS: t3_modw (wrap up, wrap down, M = −3, M = L, linear; "no wrap" ruled out).

### B3. P4, conditional Type 3 move (HV-condmove)

- **Ops:** dm_load_post and dm_store_post with cond ∈ {eq, ne, lt, ge, le, gt}. v0.12 required cond = always
  (A9-6).
- **Semantics:** the condition is evaluated first (DOMAIN_V12 §1). If false: no memory access, no postmodify,
  no register write. If true: exactly the unconditional op, including the DOMAIN_V9/L9 checks.
- **Error order:** the DOMAIN_V9 address and buffer checks are made only when the condition is true (they
  concern the access that happens). A false condition never fails a DAG check.
- **Not lifted:** dm_load_pre / dm_store_pre and Type 4 forms with a condition.
- **Evidence:** OBS for IF EQ with L = 0, M = 1, true and false (t3_cmov). Other conditions and L ≠ 0 are HYP
  (the condition gates the whole op, as observed; HV-condL).
- OBS: t3_cmov (no access and no postmodify when false; "postmodify regardless" ruled out).

### B4. P5, DO UNTIL cond (HV-dot)

- **Op:** `do_until`: imm = raw 24-bit RELADDR (as do_lce), cond = the termination condition
  ∈ {eq, ne, lt, ge, le, gt}. Encoding: Type 13 with TERM = that condition (PROBE-EXT P5). TERM codes outside
  these six (including LCE and FOREVER) are `unsupported` in the decoder.
- **DO:** as do_lce (DOMAIN_V7 §2: e = P + s24(imm), b = P + 1 pushed on the PC stack, nesting rules, delay-slot
  rule, at most 6 loops), with two changes:
  - the body must hold at least three instructions: e ≥ P + 3, else `bad_sequence` (OBS covers 3 and 4; the
    UM's extra passes of 1- and 2-instruction condition loops are not modelled);
  - the pushed Loop has term = cond, remaining = 0, ending = false (contract_v13.hpp).
  - `ending` is recorded only if the e − 2 instruction executes without error (atomicity).
- **Termination test (OBS rule):** in every pass, when pc = e − 2 of the innermost loop and that loop has
  term ≠ always, step() first evaluates term on the current status (before the instruction at e − 2 executes).
  - If the outcome depends on an unknown flag: `unsupported_state`, Machine unchanged (DOMAIN_V12 §1).
  - Otherwise it records the outcome in the loop's `ending`, then executes the instruction at e − 2.
  - When the instruction at e completes: if `ending`, pop loop_stack and pc_stack and continue at e + 1;
    otherwise set `ending = false` and pc = b.
  - So a flag written at e − 3 or earlier in the pass (or anywhere in the previous pass after its e − 2) is
    seen; the e − 2 instruction's own result is seen in the next pass.
  - OBS: UNTIL EQ in t3_dot (flag at e − 2), t3_dote1 (e − 1), t3_dot4 (e − 3, 4-instruction body). Ruled out:
    "the test sees e − 2's own result", "one extra pass after a true test". The other five conditions are HYP
    (the same test, TR Type 13).
- **Counter loops** (term = always) are unchanged: DOMAIN_V7 §3 (`ending` stays false).
- **Branches** inside an active loop stay `unsupported_state` (V7).
- A loop that never ends runs until `step_limit` (run()).

### Rulings (2026-12-29, machine lane questions; NOTES_V13 in machine/)

- **A13-1, A13-2:** see F2 and F2i. **Q13-2** (oracle lane): see F10; a negative discarded product keeps every v0.12 L8 rule.
- **A13-3:** do_until with e < P + 3, including e ≤ P, is `bad_sequence`, checked at the position of the DOMAIN_V7
  e ≤ P check (before the loop-stack and PC-stack limits). e ≥ 2²⁴ stays as V7.
- **A13-4:** the e − 2 termination test comes after the machine-level checks of step() (MODE1, canonical form, pc
  bound, fetch, decode) and before the e − 2 instruction's own checks. Example: az unknown at the test and an
  instruction at e − 2 that would be `bad_register` → `unsupported_state`.
- **A13-5:** input Machines: `ending` on a counter loop and `remaining` on a condition loop are ignored; a term
  outside the seven Cond values is `unsupported_state` at the test; the test is not made while a delay slot is
  pending (as the V7 loop end).
- **A13-6:** unused fields: modify ignores rx, ry, rn, ra, rs, rxa, rya and imm (O9-1 precedent); cond ≠ always,
  cop, else_compute, delayed, count or dag on modify is `unsupported`. do_until is as do_lce: rx ≠ 0 is
  `unsupported`, the other register fields are ignored.

## 3. Machine state (contract_v13.hpp)

- `Loop` gains `term` (Cond; always = counter loop, as every v0.12 loop) and `ending` (bool).
- `Op` is v0.11's list followed by `modify`, `do_until`. `Instruction` has the v0.11 fields.
- Everything else as v0.12, including `unknown`.

## 4. Not in v0.13

- **P1** (stores of ASTAT, STKY, CURLCNTR, LCNTR): ASTAT holds CACC, BTF and the FLAG pins, STKY the stack
  status bits, and CURLCNTR/LCNTR outside a lab loop reflect the interrupted code (OBS round 3). The machine does
  not model these, so the forms stay probe-only (lab-asm `--probe-ext`).
- HV-cb7 (I7 postmodify / MODIFY), HV-lbr, Type 19 MODIFY with an immediate, Type 7 with a compute.

## 5. Text encodings

- Runner and oracle encodings as DOMAIN_V12 §4. `modify` and `do_until` use the existing field names (`ireg`,
  `mreg`; `imm`, `cond`).
- **Oracle schema lab.v13ops.v1:** lab.v12ops.v1 plus the ops `modify` and `do_until` and the conditional
  dm_load_post / dm_store_post and jump_pc6-with-cop rows.
  - **Coverage:**
    - every F rule on both sides of each boundary, including the HYP cases and the "not changed" cases (still
      unknown);
    - MM-002 rows where v0.12 and v0.13 differ (ashift sv), and or_ashift_r sv now unknown;
    - B1 and B3 with each condition true and false, and with a condition depending on an unknown flag;
    - B2 with L = 0, wrap up, wrap down, M = L, M = −L (`unsupported_state`), I7;
    - B4 as programs (`kernels`-style sequences): flag written at e − 3, e − 2, e − 1, e; 3- and 4-instruction
      bodies; nesting inside a counter loop; e < P + 3 (`bad_sequence`); an unknown flag at the test.

## 6. Equivalence with v0.12

For every Machine and every instruction that v0.12 executes without `unsupported_number` / `unsupported_state`,
v0.13 agrees on error, registers, memory and status, **except** the flags changed in §1 (F1, F2, F2i, F3 for
|n| ≥ 32, F4, F6, F8–F10), where v0.13 writes the listed value instead of v0.12's unknown or (F1, F2) v0.12's
known value. The F1/F2 change for |n| ≤ 31 is the MM-002 correction.

## 7. Hardware checks

| ID | Check |
|---|---|
| HV-ashi | ASHIFT / OR ASHIFT by an immediate count: sv (F2i) |
| HV-ashsv0 | ASHIFT 0 by n ≥ 32, LSHIFT 0 by n ≥ 32, OR ASHIFT sv (F1–F3 HYP cases, F2) |
| HV-mvneg | negative discarded overflowing product: mn; MVS attributable (cleared STKY) |
| HV-condL | P4 with L ≠ 0 |
| HV-cb7 | MODIFY / postmodify through I7 (B7 = 0xFFFFFFFF, L7 = 0 observed) |
