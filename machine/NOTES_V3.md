# Machine lane notes, contract v0.3 (D-019)

`lab::v3::execute`, `step` and `run` live in `machine/execute_v3.cpp`, and
they follow `include/lab/DOMAIN_V3.md` (main 684908e) as written. Where the
manuals disagree with DOMAIN_V3, the behaviour still follows DOMAIN_V3. Each
disagreement is listed below with a minimal example. The v0.1/v0.2 code and
tests are unchanged.

Manuals (DOC, printed page numbers):
- UM = User's Manual, sha256 f13a9673…b5ef
- TR = Technical Reference, sha256 2395faeb…4c69

The condition-code footnotes were read from the **rendered** page: UM PDF page
117, printed p. 3-15, rendered with `pdftoppm` at 400 dpi. No manual text or
images are committed.

## Implementation method

Float results are computed exactly with integer arithmetic. No host floating
point is used in `execute_v3.cpp`.

**mul:** P = Sx·Sy, which is below 2^48 and exact, with value
P·2^(ex+ey−300). With a +0 operand (v0.3.1), the result is +0 if the other
operand's sign bit is 0, otherwise `unsupported_number`.

**add/sub:**
- The operand with the larger exponent is shifted left by
  d = min(ex − ey, 38). Both fit in 64 bits, and the signed sum or difference
  is exact.
- Clamping d at 38 preserves the result. For a true gap d > 38, the smaller
  operand is below 2^−14 ulp of the larger, and so is the clamped stand-in.
  For any such contribution δ, a ± δ:
  - rounds to a (for subtraction at a power of two, the ulp below is a/2^24
    and δ is still below a quarter of it);
  - is never a tie, never zero, and never tiny, since d > 38 needs
    ex ≥ 40;
  - does not overflow.
  So the clamped value has the same RN result and the same exclusion class.
  Tests that cover this: gaps of 253 (max + min normal) and 1 − 2^−63.

**Rounding (`round_rn`):** the magnitude M with bit length n is cut to 24
bits.
- er = the biased exponent of the unrounded value. tiny ⇔ er < 1, which
  means |e| < 2^−126 before rounding.
- The remainder is compared with half an ulp. Above rounds up; exactly half
  rounds up only if the kept LSB is 1, i.e. to even (v0.3.1). A carry
  renormalises.
- overflow ⇔ er > 254 after rounding. Every out-of-domain class returns the
  same `unsupported_number`.

**Independent references (tests only):**
- `tests/ref_v3.hpp` holds every value as an exact 640-bit integer times
  2^−300. It has no alignment or clamping, and it rounds by reading the guard
  bit plus an OR of all lower bits.
- The host FPU is a third check on ok cases only: `FLT_EVAL_METHOD == 0`, and
  RN-even equals RN away from ties.
- `tests/refmachine_v3.hpp` is a whole-instruction reference: a condition
  truth table and the status table written out field by field.
- SSFR uses the same derivation as v0.2. The reference is the v0.2 lane's
  sign-magnitude and 16-bit-limb model.

## Manual confirmation of each DOMAIN_V3 rule

| Rule | Manual | Verdict |
|---|---|---|
| add/sub round to nearest at the 32-bit boundary (TRUNC = 0, RND32 = 1) | TR p. B-26 (Fn = Fx + Fy) and p. B-27 (Fn = Fx − Fy): "Rounding is to nearest (IEEE) or by truncation, to a 32-bit or to a 40-bit boundary, as defined by the rounding mode and rounding boundary bits in MODE1"; UM p. 2-15 (TRUNC = 0 selects round-to-nearest; RND32 = 1 outputs 32-bit IEEE results and flushes the 8 input LSBs) | confirmed |
| mul_f32 rounds to nearest | UM p. 2-33 ("TRUNC = 0 rounds to nearest"; RND32 = 1 "rounds the mantissa of the result to twenty-three bits"). TR p. B-62 (Fn = Fx * Fy) states no rounding | confirmed by UM; TR silent |
| Exclusion 1 (operand ∉ N0) | TR p. B-26/B-27: "Denormal inputs are flushed to ±Zero. A NAN input returns an all 1s result"; UM p. 2-4 (flush and NaN form) | consistent (these cases would need the hardware's special-value rules) |
| Exclusion 2 (e = 0) | TR p. B-26: AZ "Set if the postrounded result is … zero". The sign of an exact zero is not stated for x + (−x) | consistent, conservative. v0.3.1: lifted for mul_f32 +0 products, see below |
| Exclusion 3 (tiny before rounding) | TR p. B-26/B-27: "Postrounded denormal returns ±Zero", AZ and AU on a postrounded denormal; TR p. B-62: MU when the "unbiased exponent of the result is less than −126" | consistent. The manual tests after rounding; DOMAIN rejects before rounding, which is a superset of the ambiguous values |
| Exclusion 4 (overflow) | TR p. B-26/B-27: "Postrounded overflow returns ±Infinity (round-to-nearest)", AV set; TR p. B-62: MV | consistent |
| Exclusion 5 (tie) | **UM p. 2-8 states ties-to-even explicitly** (quoted below) | **lifted by D-021 (v0.3.1)**: mul/add/sub ties round to even; implemented |
| Status for add/sub: az = 0, an = sign, av = ac = as = ai = 0 | TR p. B-26/B-27 flag lists: AZ is denormal or zero, so 0 in domain; AN negative; AV overflow, 0 in domain; AC and AS cleared; AI on NaN or Inf combinations, 0 in domain | confirmed |
| af = 1 for float ALU ops, af = 0 for fixed | UM p. 2-19 "ALU Floating-Point Flag (AF)": "sets AF if the last operation was a floating-point operation. Otherwise, it clears AF"; UM p. 2-16 Table 2-3, bit 10 | confirmed. The TR flag lists do not mention AF |
| Sticky bits unchanged for in-domain float ops | UM p. 2-17 Table 2-4 (AUS, AVS, AOS, AIS) and pp. 2-17/2-18 (AUS on underflow, AVS with AV, AIS with AI); UM p. 2-16 "Once set, a sticky flag remains high until explicitly cleared" | confirmed |
| PASS: az = (x = +0), an = sign, others 0, af = 1 | TR p. B-34: AZ is a ±Zero result, AN negative, AV/AC/AS cleared, AI on NaN; UM p. 2-18 (AC cleared for PASS) | confirmed (−0 excluded, so ±0 = +0) |
| COMP: az = (x = y), an = (x < y), others 0, af = 1 | TR p. B-31: AZ equal, AN when Fx < Fy, AV/AC/AS cleared, AI on NaN; UM p. 2-18 (AC cleared for COMP) | confirmed. CACC (ASTAT 31:24) is shifted by COMP (TR p. B-31, UM p. 2-16) and is not modelled |
| add_i32 flags | TR p. B-6 (Rn = Rx + Ry): AZ all 0s; AN MSB; AV is the XOR of the carries of the two most significant adder stages, i.e. signed overflow; AC carry from the MSB stage; AS and AI cleared. UM p. 2-18: "sets AV **and AOS**". UM p. 2-15: with ALUSAT = 0 the result is unaltered (wraps) | confirmed |
| Multiplier ops leave ALU flags, ALU ops leave multiplier flags | UM p. 2-16 (the ALU flags "reflect the result of the most recent ALU operation"); UM p. 2-34 (same for the multiplier) | confirmed |
| mul_f32: mn = sign, mv = mu = mi = 0 | TR p. B-62: MN negative, MV exponent > 127, MU exponent < −126, MI on NaN or Inf·0; all 0 in domain | confirmed |
| Condition read from the status before the instruction | UM p. 2-17: "updates a flag at the end of the cycle in which the status is generated, and the new value is available on the next cycle" | confirmed |
| Condition false → no effect | TR p. A-32 Type 2: "The instruction is executed if the specified condition tests true" | confirmed |
| EQ = az, NE = ¬az | UM Table 3-4 row 0 (p. 3-13) and row 16 (p. 3-14); "Numbers 16 through 30 are the compliments of numbers 0 through 14" (p. 3-14) | confirmed |
| LT/GE/LE/GT | UM p. 3-13 to 3-15 Table 3-4, rows 1, 2, 17, 18 with footnotes 1–4 (rendered) | D3-1 below; **resolved by D-020** (¬af ∧ av now → `unsupported_state`) |
| Type 14 absolute DM: A = addr32, no I or L register | TR p. A-63: "The entire data memory or program memory address is specified in the instruction. Data memory addresses are 32 bits wide" | confirmed |
| Type 17 load_imm: R[rn] = data32, extension 0 | TR p. A-69: "If the register is 40 bits wide, the data is placed in the most significant 32 bits, and the least significant 8 bits are loaded with 0s" | confirmed |
| NOP | TR p. A-77: "A null operation; only increments the fetch address" | confirmed |
| Type 15, delayed branch, step/run | as NOTES_V2.md (TR p. A-64, UM pp. 3-17/3-19/3-21, 4-6) | unchanged |

### Ties-to-even statement (quoted, for lifting exclusion 5)

UM p. 2-8, Data Formats, "Round-Toward-Nearest" (the list starts on p. 2-7
with "The processor supports two modes of rounding. Both modes follow the IEEE
754 standard definitions"):

> "If the result before rounding is exactly halfway between two numbers in
> the destination format (differing by an LSB), the processor rounds the
> result to the number that has an LSB equal to 0."

The same paragraph also says: "a result that is halfway between the maximum
floating-point value and Infinity rounds to Infinity". That is consistent with
classifying max + ½ulp as overflow if ties are lifted. The section sits
between "Fixed-Point Format" (p. 2-7) and the float rounding-boundary text. It
plausibly governs floating-point ALU and multiplier results; the TR's
"(IEEE)" wording on pp. B-26/B-27 agrees. I would **not** use it for the SSFR
fixed-point tie (v0.2 exclusion (b)). The MR rounding text (UM p. 2-31) is
separate and does not refer back to it.

## Contract v0.3.1 (D-021): independent manual check

Implemented in `execute_v3.cpp` (`round_rn`, `f32_mul`) and tested in
machine.v3.float and machine.v3.v031. Manuals re-read from the same PDFs
(text layer via `pdftotext -layout`), printed pages:

| v0.3.1 rule | Manual | Verdict |
|---|---|---|
| Ties round to the neighbour with LSB 0 | UM p. 2-8 "Round-Toward-Nearest" (quoted above); UM p. 2-7: both modes "follow the IEEE 754 standard definitions" | confirmed |
| FLT_MAX + ½ ulp → overflow, rejected | UM p. 2-8: "a result that is halfway between the maximum floating-point value and Infinity rounds to Infinity"; TR p. B-26 / UM p. 2-35: overflow sets AV / MV | confirmed. Ties-to-even gives the same answer, since FLT_MAX has LSB 1 |
| SSFR tie stays excluded | UM p. 2-8 sits in the float Data Formats text; MR rounding (UM p. 2-31) does not refer to it | agree, not lifted |
| +0 product: result 00000000 | UM p. 2-4: IEEE 754/854 compatible "in all respects, except" (no inexact flag, NaN form, denormal flushing); none of the exceptions touches an exact zero product, so IEEE gives +0 for +0 × (+0 or positive) | confirmed |
| mn = 0 | UM p. 2-35 "sets MN whenever the result … is negative. Otherwise, it clears MN"; TR p. B-62 "Set if the result is negative" | confirmed (+0 is not negative) |
| mv = 0 | UM p. 2-35 (post-rounded overflow, unbiased exponent > 127); TR p. B-62 | confirmed |
| mi = 0 | UM p. 2-36 MI: NaN input or "Infinity and Zero"; TR p. B-62 | confirmed (no ∞ in N0) |
| **mu = 0** | UM p. 2-36 MU: "sets MU whenever the result … is smaller than the smallest number the processor can represent in the output format. Otherwise, it clears MU." and, for floating point, "whenever the post-rounded result underflows (unbiased exponent < –126). **Denormal operands are treated as 0s, so they never cause underflows.**" UM p. 2-4: underflow is tied to "denormal or underflow result"; an exact zero is neither. TR p. B-62: "Set if the unbiased exponent of the result is less than –126" | **agree with the contract** (reading below) |
| −0 product stays rejected | UM p. 2-35 MN defines "negative", not the sign bit; MN of a −0 result is not stated | agree, conservative |
| Zero sums stay rejected | Sign of x + (−x) not stated (TR pp. B-26/B-27) | agree |

**MU on an exact zero (HV-zero).** My reading agrees with D-021, with one
additional argument and one remaining risk:

- *Support beyond D-021:* UM p. 2-36 says denormal operands "are treated as
  0s, so they never cause underflows". That sentence only makes sense if a zero
  operand never causes MU. A product with a +0 operand is therefore not an
  underflow. This is the case D-021 admits, so the contract reading is the more
  direct one.
- *Remaining risk:* the parenthesis "(unbiased exponent < –126)" on UM p. 2-36
  and the TR p. B-62 sentence are written in terms of the result exponent. The
  encoded exponent field of +0 is 0, which would be an unbiased exponent of
  −127 if read literally. A hardware implementation that tests only the
  result exponent field would set MU for 0 × x. That is the HV-zero
  observation. Minimal example: `F2 = F0 * F1`, F0 = 00000000,
  F1 = 3f800000, ASTAT = 7ffff before. Contract and machine: F2 = 00000000,
  ASTAT = 7f87f (mn, mv, mu, mi clear). The literal TR reading would give
  ASTAT = 7fa7f (mu = 1). No change was made.
- MUS (sticky) is set together with MU on underflow (UM p. 2-36). If HV-zero
  showed MU = 1, MUS would also need checking. The contract keeps every STKY
  bit unchanged.

No disagreement with D-021, so no behaviour was changed beyond the contract.

## Disagreements with DOMAIN_V3 (behaviour unchanged, as instructed)

**D3-1. LT/GE/LE/GT when af = 0 and av = 1 — accepted, resolved by D-020 (main ffa7b62).** Since this revision the machine returns `unsupported_state` for LT/GE/LE/GT when ¬af ∧ av at evaluation, in addition to az ∧ an; with af = 1 an AV bit does not block evaluation. Tested in machine.v3.cond (all four conditions × all az/an, plus the add_i32 0x7FFFFFFF + 1 example). Original finding: The rendered footnotes read:

1. LT: `[NOT AF and (AN xor (AV and NOT ALUSAT)) or (AF and AN and NOT AZ)] = 1`
2. LE: `[NOT AF and (AN xor (AV and NOT ALUSAT)) or (AF and AN)] or NOT AZ = 1`
3. GE: footnote 1's expression `= 0`
4. GT: footnote 2's expression `= 0`

The overbars are on AF, ALUSAT and AZ.

- **Effect with ALUSAT = 0.** For af = 0, LT = AN xor AV: the true sign of
  a wrapped fixed-point result. DOMAIN_V3 uses LT = an.
  - Minimal example: initial status {af = 0, av = 1, an = 0, az = 0}, then
    `IF LT F1 = PASS F2` with F2 = 1.0.
  - DOMAIN_V3 skips it (pc and slots advance only). The manual executes it
    (F1 = 1.0, az = 0, an = 0, af = 1).
  - The state is reachable in-domain: `R2 = R0 + R1` with
    0x7FFFFFFF + 1 leaves av = 1, an = 1, af = 0. Then LT is
    DOMAIN 1 versus manual 0 (an xor av = 0).
  - **Suggestion:** also return `unsupported_state` when ¬af ∧ av for
    LT/GE/LE/GT, or model af = 0 as an xor av. The 11 kernels are
    unaffected: phase_acc evaluates LT right after COMP (af = 1, av = 0).
- **The az ∧ an exclusion is conservative for af = 1.** With af = 1,
  footnote 1 is AN ∧ ¬AZ, which is fully determined, so LT = GE-complement is
  unambiguous for az ∧ an (LT = 0, GE = 1). The "lost overbar" problem
  belongs to the pdftotext rendering, not to the printed page.
- **Footnotes 2 and 4 carry an overbar on the trailing AZ.** Read literally,
  LE would be true for every non-zero result, contradicting the row
  description "ALU ≤ 0". I read it as a typesetting error (LE = … or AZ).
  Only that corrected reading matches DOMAIN's LE = an ∨ az, and only for
  af = 1, or af = 0 ∧ av = 0. This is a second reason to keep
  LE/GT under DOC review.

**D3-2. COMP and CACC (no behaviour impact).** TR p. B-31 says the CACC MSB
"is set if the X-operand is greater than the Y-operand (its value is the AND
of AZ and AN)". X > Y is ¬AZ ∧ ¬AN, so the parenthetical is inconsistent.
CACC is not modelled and nothing reads it.

**D3-3. Ties-to-even is stated (UM p. 2-8, above). Resolved by D-021
(v0.3.1):** exclusion 5 is lifted for mul/add/sub and implemented.

**D3-4. "AU" in the TR flag lists.** TR pp. B-6, B-26, B-27, B-31 and B-34
list an "AU" flag. UM p. 2-16 Table 2-3 (ASTAT) has no AU bit, so it maps to
the sticky AUS (UM p. 2-17 Table 2-4). AUS is never set in domain, so there
is no effect. Recorded for the oracle lane's citations.

No disagreement was found for: the status table rows, Type 14/17/21, add_i32
and AOS, the PASS/COMP flags, EQ/NE, or condition-false semantics.

## Error precedence (machine-defined; DOMAIN_V3 leaves it to the lane)

`execute`:
1. `unsupported`:
   - an op or condition value outside the enums;
   - a condition other than `always` on a non-compute op;
   - `delayed` ≠ (op == jump);
   - a jump target ≥ 2^24.
2. `bad_register`: an index the op uses is out of range (field table in
   contract_v3.hpp). Unused fields are ignored, as in v0.2. For example, rn
   of comp_f32 and rx/ry/ireg of load_imm are not checked.
3. condition:
   - LT/GE/LE/GT with az ∧ an, or with ¬af ∧ av (D-020) → `unsupported_state`;
   - false → `ok` with no change and no numeric check.
4. `bad_sequence`: a jump while a delay slot is pending.
5. `unsupported_state`: Type 15 with L[ireg] ≠ 0.
6. `bad_address`: region or uninitialised word, Type 14 and 15.
7. `unsupported_number`.

`step` and `run`: identical to v0.2 (NOTES_V2.md), including:
- pc ≥ 2^24 → `bad_address`;
- a sequential pc that would reach 2^24 → `bad_address` before execute;
- a decoder `{ok, nullopt}` → `unsupported`;
- the stop check comes before the step-limit check.

## Projected vs unmodelled

The same as NOTES_V2.md, plus:
- **ALU flags** AZ, AV, AN, AC, AS, AI and AF, and the sticky AUS, AVS, AOS
  and AIS, are projected.
- **CACC** (ASTAT 31:24) and the shifter flags are not modelled.
- **MODE1** is assumed: RND32 = 1, TRUNC = 0, ALUSAT = 0, BR0 = 0 (A-8).
  - With ALUSAT = 1, add_i32 would saturate.
  - The condition formulas depend on ALUSAT (D3-1).
- **40-bit (RND32 = 0) arithmetic** is not modelled, and extension bits are
  zero. Hardware results equal these only if the source extension bits are
  zero (UM p. 2-15; and RND32 = 1 flushes the 8 input LSBs anyway).

Evidence: the semantics are DOC as cited; behaviour is TEST (HANDOFF.md). No
OBS.
