# Contract v0.8 domain (coordinator-owned, binding for decoder, machine and oracle)

v0.8 extends v0.7. **Every rule of DOMAIN_V7.md, and through it DOMAIN_V6,
V5, V4 and V3 v0.3.1, applies unchanged**, except the additions below. As
before, lanes confirm each rule against `~/sharc-manuals` and cite pages, and
report any disagreement with a minimal example rather than changing
behaviour.

Assumptions are unchanged: MODE1 RND32 = 1, TRUNC = 0, ALUSAT = 0, 32-bit DM
data. "TR" is the ADSP-21065L Technical Reference, "UM" the User's Manual.

## 1. Forms

All new ops are Type 2 single-function ALU computes (compute field CU = ALU),
with the opcodes of TR Table B-1 (fixed point, pp. B-3/B-4) and Table B-2
(floating point, pp. B-4/B-5). The decoder lane confirms the bit positions
from the TR and the g21k corpus. If they disagree, stop and report.

| op | Text | Opcode | Fields |
|---|---|---|---|
| sub_i32 | `Rn = Rx - Ry` | 0000 0010 | rn rx ry |
| add_ci_i32 | `Rn = Rx + Ry + CI` | 0000 0101 | rn rx ry |
| sub_ci_i32 | `Rn = Rx - Ry + CI - 1` | 0000 0110 | rn rx ry |
| comp_i32 | `COMP(Rx, Ry)` | 0000 1010 | rx ry |
| pass_i32 | `Rn = PASS Rx` | 0010 0001 | rn rx |
| and_i32 / or_i32 / xor_i32 | `Rn = Rx AND/OR/XOR Ry` | 0100 0000 / 0001 / 0010 | rn rx ry |
| not_i32 | `Rn = NOT Rx` | 0100 0011 | rn rx |
| min_i32 / max_i32 | `Rn = MIN(Rx, Ry)` / `MAX` | 0110 0001 / 0010 | rn rx ry |
| clip_i32 | `Rn = CLIP Rx BY Ry` | 0110 0011 | rn rx ry |
| neg_f32 | `Fn = -Fx` | 1010 0010 | rn rx |
| abs_f32 | `Fn = ABS Fx` | 1011 0000 | rn rx |
| min_f32 / max_f32 | `Fn = MIN(Fx, Fy)` / `MAX` | from Table B-2 (decoder lane) | rn rx ry |
| fix_f32 / fix_by_f32 | `Rn = FIX Fx` / `Rn = FIX Fx BY Ry` | 1100 1001 / 1101 1001 | rn rx [ry] |
| trunc_f32 / trunc_by_f32 | `Rn = TRUNC Fx` / `… BY Ry` | 1100 1101 / 1101 1101 | rn rx [ry] |
| float_i32 / float_by_i32 | `Fn = FLOAT Rx` / `… BY Ry` | 1100 1010 / 1101 1010 | rn rx [ry] |

- Register fields that the compute figure defines but the op does not use
  (COMP's RN; RY of the one-operand forms) must be zero, as in v0.3
  (FIELDS_V3 U2). Otherwise the word is `unsupported`.
  This is a decoder rule only. **execute() ignores unused register
  fields**, as v0.6/v0.7 do (DOMAIN_V7, machine O7-5). A used field > 15 is
  `bad_register`.
- Every v0.8 op takes `IF c` like the v0.3 computes. It may also be the `cop`
  of a branch-with-compute form (DOMAIN_V6), under the same ELSE rules.
- **Still `unsupported`:**
  - `Rn = -Rx` and `Rn = ABS Rx`. For ABS, TR p. B-17 says AC is "set if the
    carry from the most significant adder stage is 1", but UM p. 2-18 says
    the ALU clears AC for ABS. For negation, the carry of 0 − Rx is not
    stated anywhere.
  - `Rn = Rx ± 1`, `Rx + CI`, `Rx + CI − 1` and `(Rx + Ry)/2`: not needed
    yet. The last one also depends on TRUNC.
  - The shifter, float CLIP, RND, SCALB, MANT, LOGB, RECIPS, RSQRTS,
    COPYSIGN, `ABS (Fx ± Fy)` and `(Fx + Fy)/2`.

## 2. Fixed-point ops

x = R[rx] and y = R[ry] as unsigned 32-bit words; sx and sy are their two's
complement values. c is the AC bit of `status` before the instruction. All
results are written as 32 bits (extension zero, as before), and af = 0.

| op | Result | az, an | av | ac | as, ai | STKY |
|---|---|---|---|---|---|---|
| sub_i32 | (x + ¬y + 1) mod 2³² | from r | sx − sy out of int32 | carry out of x + ¬y + 1 (= x ≥ y unsigned) | 0 | aos ∨= av |
| add_ci_i32 | (x + y + c) mod 2³² | from r | sx + sy + c out of int32 | carry out of x + y + c | 0 | aos ∨= av |
| sub_ci_i32 | (x + ¬y + c) mod 2³² | from r | sx − sy + c − 1 out of int32 | carry out of x + ¬y + c | 0 | aos ∨= av |
| comp_i32 | no write | az = (x = y), an = (sx < sy) | 0 | 0 | 0 | unchanged |
| pass_i32 | x | from r | 0 | 0 | 0 | unchanged |
| and/or/xor_i32 | x ∧ y, x ∨ y, x ⊕ y | from r | 0 | 0 | 0 | unchanged |
| not_i32 | ¬x | from r | 0 | 0 | 0 | unchanged |
| min_i32 / max_i32 | signed min / max | from r | 0 | 0 | 0 | unchanged |
| clip_i32 | see below | from r | 0 | 0 | 0 | unchanged |

- **"from r"** means az = (r = 0) and an = r[31].
- All inputs are in domain, except for clip_i32 when x or y is 0x80000000
  (|−2³¹| has no int32 value): `unsupported_number`.
- **clip_i32:** r = sx if |sx| < |sy|. Otherwise r = |sy| if sx > 0, and
  −|sy| if sx < 0. If sx = 0 here then sy = 0, so r = 0 (TR p. B-25).
- **Carry reading (DOC + inference, HV-sub):** the TR defines AC as "the
  carry from the most significant adder stage" (pp. B-7…B-9) and AV as the
  XOR of the two top stage carries. UM p. 2-18 says the same. The subtract
  forms are read as an addition of ¬y with a carry in of 1 (sub_i32) or CI
  (sub_ci_i32); this is the only reading consistent with the "+ CI − 1"
  form. AC = 1 therefore means "no borrow".
- **comp_i32:** the CACC bits ASTAT 31:24 are not modelled, as for comp_f32
  (TR p. B-11).
- AS is cleared by all of these ops (TR pp. B-7…B-25; UM p. 2-19 limits AS
  to ABS and MANT).

## 3. Float ALU ops

Operands must be in N0, as in DOMAIN_V3 (normal finite or +0); otherwise
`unsupported_number`. Results keep the operand bits exactly (no rounding).
Flags: af = 1, av = ac = ai = 0, and STKY is unchanged.

| op | Result | az | an | as |
|---|---|---|---|---|
| abs_f32 | sign bit cleared | r = +0 | 0 | x < 0 |
| neg_f32 | sign bit flipped; x = +0 is `unsupported_number` (the result would be −0) | 0 | sign(r) | 0 |
| min_f32 / max_f32 | the smaller / larger value | r = +0 | sign(r) | 0 |

Cited: TR pp. B-32, B-33, B-47 and B-48. ±0 mixtures cannot occur, because
−0 is outside N0.

## 4. Conversions

- **Scale:** s = sy for the `_by` forms, otherwise s = 0. s must satisfy
  −128 ≤ s ≤ 127, otherwise `unsupported_number`. The scale is checked first, even when
  the operand is zero (`FIX +0 BY 128` is rejected). This is a lab bound: the
  width of the exponent adder is not stated, and every useful scale fits.
- **v** is the exact rational value x · 2ˢ, where x is the operand (the
  binary32 value of R[rx], or sx for FLOAT).

### FIX and TRUNC (fix_f32, fix_by_f32, trunc_f32, trunc_by_f32)

- The operand must be in N0, and v must satisfy v = 0 or
  2⁻¹²⁶ ≤ |v| < 2³¹. Otherwise `unsupported_number`.
  - The lower bound keeps the "pre-rounded result is a denormal" case (TR
    p. B-40, AU) out of the domain.
  - The upper bound is the AV rule of TR p. B-40: "exponent + scale bias is
    > 157". It also excludes v = −2³¹, which that rule flags as an overflow.
  - **TRUNC only (amendment, oracle lane):** −1 < v < 0 is also
    `unsupported_number`. TR p. B-39 says "negative underflows that are
    rounded by truncation return –1", and it is not clear whether that covers
    the TRUNC instruction (which "always truncates toward 0") or only FIX
    with TRUNC = 1. HV-truncneg. FIX of −1 < v < 0 is unaffected: round to
    nearest gives 0 or −1 either way. **OBS 2026-12-29 (T3 round 2, `integration.studio.t3r2.model`):** TRUNC of −0.25, −0.5
    and −0.75 returns 0, so the TRUNC instruction rounds toward zero here too. The exclusion
    stays until a contract amendment.
- **Result:**
  - FIX: r = v rounded to the nearest integer, ties to even (TRUNC = 0; TR
    p. B-39 "rounds … to nearest (IEEE)"; UM p. 2-8). HV-fixtie. **OBS 2026-12-29 (T3 round 2, `integration.studio.t3r2.model`):** 2.5 → 2, 3.5 → 4,
    −2.5 → −2.
  - TRUNC: r = v rounded toward zero, whatever the TRUNC bit (TR p. B-39).
  - r is written as an int32 (32.0 format).
- **Flags:** az = (r = 0), an = (r < 0), av = ac = as = ai = 0, and **af = 1**.
  - FIX and TRUNC are listed under floating-point ALU operations (TR Table
    B-2), and AF marks "the last operation was a floating-point operation"
    (UM p. 2-19). TR p. B-40 does not list AF, so this is a reading
    (HV-cvtaf).
  - STKY is unchanged.

### FLOAT (float_i32, float_by_i32)

- The operand is sx, so every register value is accepted. If sx = 0, the
  result is +0 (00000000) with az = 1 and an = 0.
- Otherwise v must satisfy 2⁻¹²⁶ ≤ |v| < 2¹²⁸, else `unsupported_number`.
- **Result: r = v rounded toward zero to binary32.** This is not round to
  nearest. The reasoning:
  - FLOAT rounds "to a 40-bit boundary, regardless of the values of the
    rounding boundary bits" (TR p. B-41; UM p. 2-15, "always forty bits, even
    if RND32=1").
  - The 40-bit format has a 32-bit significand (UM p. 2-5), so every int32
    times 2ˢ is exact. The register holds v exactly in 40 bits.
  - Every consumer in scope reads only the 32 MSBs, i.e. the binary32
    pattern with the mantissa truncated:
    - computation units "ignore the eight LSBs" (UM p. 2-7);
    - the ALU and multiplier flush them under RND32 = 1 (UM pp. 2-15 and
      2-33);
    - 32-bit DM data occupies the upper 32 bits of the 40-bit DM bus (UM
      pp. 1-13, 5-11).
  - The lab Machine keeps the 32 MSBs and models the extension as zero, as
    before. Only the 8 hidden LSBs differ from hardware, and nothing in
    scope can observe them. HV-float40 confirms this.
- **Flags:** az = 0, an = (v < 0), av = ac = as = ai = 0, af = 1. STKY is
  unchanged.
- **Example:** FLOAT of 0x01000003 (16 777 219) gives 0x4B800001
  (16 777 218). Round to nearest would give 0x4B800002.

## 5. Conditions, sequencing and errors

- Conditions are as in DOMAIN_V3. After sub_i32, add_ci_i32 or sub_ci_i32
  with av = 1, LT, GE, LE and GT are `unsupported_state` (¬af ∧ av).
- **Error order** (as in v0.6/v0.7):
  1. field checks;
  2. `bad_register` (any used register > 15);
  3. `bad_sequence`;
  4. `unsupported_state`;
  5. the condition;
  6. `unsupported_number`.

  A false condition performs no domain check.
- **Branch-with-compute:** the cop's domain is checked only when it executes
  (condition true, or false for ELSE), as in v0.6.
- Loop, call and delay-slot rules are unchanged.

## 6. Kernel-level semantics and text encodings

- As DOMAIN_V7, with the kernel set in `integration/kernels/V8-KERNELS.md`.
- **Runner:** `decode`/`exec` keep the 16 v0.7 fields. The new op names are
  those of §1.
- **Oracle ops schema `lab.v8ops.v1`:** one row per executed compute.
  - inputs: `op cond rn rx ry in status_in`, where `in` maps `R<k>` to hex8
    for every register read;
  - outcome: `status computed result status_out`, where `result` maps
    `R<rn>` to hex8, or is `{}` for comp_i32 and when not computed.
  - Rows must cover, for every op, the ok rows, every rejection reason and
    both values of c for the carry ops. For the conversions they must also
    cover ties, ±2³¹ edges, s = −128/127/±128, and FLOAT operands with more
    than 24 significant bits.
- **Oracle kernels schema `lab.v8kernels.v1`:** identical to
  lab.v7kernels.v1.
