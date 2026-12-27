# Machine lane notes, contract v0.8 (D-027)

`lab::v8::execute`, `step` and `run` live in `machine/execute_v8.cpp`. They
follow `include/lab/DOMAIN_V8.md` at main 275b542 (cc84bde plus the §4
amendment of e69634b, TRUNC of −1 < v < 0 excluded and the scale checked
first, and the §1 clarification of a0a6dfe, unused register fields
ignored by execute()), which builds on
DOMAIN_V7/V6/V5/V4/V3.1. Everything not listed here is as in NOTES_V7.md
and the earlier notes. Where I read a manual passage differently, the code
still follows the contract; such points are under "Observations", each
with a minimal example. The v0.1 to v0.7 sources and tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`; only short
quotes are committed):
- UM = User's Manual, sha256 f13a9673…b5ef
- TR = Technical Reference, sha256 2395faeb…4c69

I did not read decoder/, oracle/, research/g21k/ or the V8-KERNELS.md
listings.

## Implementation

- `execute_v8.cpp` is `execute_v7.cpp` copied into `lab::v8`, plus:
  - `is_v8_alu()` (the 22 ops) and `is_v8_unary()` (pass/not/abs/neg/fix/
    trunc/float without BY). All 22 are added to `known_op` and to
    `is_compute`. So every generic v0.6/v0.7 rule applies to them unchanged:
    IF c, the field rules, ELSE / parallel cop on rts / jump_pc6 / call_pc6,
    "a branch with a loop active", and the condition before the domain.
  - `registers_ok`: comp_i32 checks rx, ry; the one-operand forms check rn,
    rx; all others check rn, rx, ry. Unused fields are ignored, as before
    (O8-1).
  - `compute_v8()`, called from `compute()`, so the standalone and the cop
    paths share it. It reads x, y and the old status, computes, and writes
    only after every domain check has passed.
- **Fixed point:**
  - sub_i32 / add_ci_i32 / sub_ci_i32 form t = x + b + cin in 64 bits, with
    b = ¬y for the subtracts and cin = 1 (sub_i32) or AC (the CI forms).
  - AC = bit 32 of t. AV = the exact signed sum sx + s(b) + cin outside
    int32 (s(¬y) = −sy − 1). AOS ∨= AV.
  - The other fixed ops set AV = AC = 0 and leave STKY alone. AS, AI and AF
    are cleared by all of them.
  - clip_i32 rejects 0x80000000 in either operand, then follows the DOMAIN
    rule in int64.
- **Float ALU:** abs/neg/min/max keep the operand bits. Their flags are
  set through the v0.3 `set_alu_float`, so af = 1 and av = ac = ai = 0; abs
  then sets as. neg rejects +0. min/max use the v0.3 N0 order `f32_less`.
- **Conversions** use exact integer shifts of the 24-bit significand. No
  host floating point is used.
  - `f32_to_i32(x, s, nearest)`, for x ≠ 0 with E = biased exponent:
    - v = sig · 2^(E+s−150), and |v| ∈ [2^(E+s−127), 2^(E+s−126)). So the
      domain 2⁻¹²⁶ ≤ |v| < 2³¹ is exactly 1 ≤ E + s ≤ 157.
    - For k = E + s − 150 ≥ 0 (k ≤ 7) the magnitude is sig << k, below 2³¹.
    - Otherwise it is shifted right by 1…149 bits. FIX rounds the magnitude
      to nearest, ties to even (symmetric, so the same as on v); TRUNC
      truncates it.
    - A shift over 25 bits leaves |v| < 1/4, so the result is 0 in both
      modes.
    - TRUNC with x < 0 and E + s ≤ 126 (−1 < v < 0) is rejected
      (amendment, HV-truncneg).
    - The sign is applied last.
  - `i32_to_f32(x, s)`: m = |sx| (1…2³¹) with n significant bits. Then
    |v| ∈ [2^(n−1+s), 2^(n+s)), so the domain is exactly
    1 ≤ n − 1 + s + 127 ≤ 254. The 24-bit significand is m truncated (or
    shifted left). sx = 0 gives +0.
  - The scale s = (int32) R[ry] for the BY forms, 0 otherwise. It is
    checked first (−128…127) for every conversion, including x = 0 (O8-3).
  - Flags: FIX/TRUNC give az = (r = 0) and an = r[31]; FLOAT gives
    az = (r = +0) and an = sign. Both set af = 1, av = ac = as = ai = 0, and
    leave STKY unchanged.
- `static_assert`s pin the DOMAIN example (FLOAT 0x01000003 → 0x4B800001),
  ±2³¹ and 2³¹ − 1, the scale extremes, and the ties 1.5, 2.5 and −1.5.

## Error precedence

Unchanged from NOTES_V7.md. The D-027 ops are compute ops, so for a
standalone op: 1 unsupported (field rules: delayed, cop, ELSE, count ≠ 0,
unknown cond) → 2 bad_register (used registers only) → condition unknown
(az ∧ an, or ¬af ∧ av for LT/GE/LE/GT) → unsupported_state; false → ok
without change, and no domain check → unsupported_number. A delay slot
or an active loop never affects a compute.

As cop, the v0.6/v0.7 order: field rules (incl. the cop's own ELSE rules)
→ bad_register of the cop's used registers (checked even if it will not
run) → bad_sequence → loop active → condition → the cop's domain if it
runs → branch range / stack. This matches DOMAIN_V8 §5.

Every error leaves the Machine bit-identical: checked by `exec_atomic` in
every hand test, the fields sweep and the random test's whole-machine
comparison.

## Manual confirmation of each DOMAIN_V8 rule

| Rule | Manual | Verdict |
|---|---|---|
| Opcodes of the 22 ops | TR Table B-1 pp. B-3/B-4, Table B-2 pp. B-4/B-5 (MIN 1110 0001, MAX 1110 0010) | confirmed (bit positions are the decoder's) |
| sub_i32: AZ, AN from r; AV = XOR of the two top carries; AC = top carry; AS, AI cleared | TR p. B-7 | confirmed |
| add_ci_i32: "Adds with carry (AC from ASTAT)", same flags | TR p. B-8 | confirmed |
| sub_ci_i32: "Subtracts with borrow (AC − 1 from ASTAT)", same flags | TR p. B-9 | confirmed via the x + ¬y + AC reading (HV-sub; not stated as such) |
| AV, AOS together for fixed results; AC = carry out of the MSB; AC read by the CI forms | UM p. 2-18 | confirmed |
| AC cleared by logic, PASS, MIN, MAX, COMP, ABS, CLIP | UM p. 2-18; TR pp. B-11, B-18…B-25 | confirmed (ABS: TR p. B-17 says otherwise, which is why fixed ABS is excluded) |
| COMP: AZ equal, AN Rx < Ry, others cleared; CACC bits | TR p. B-11 | confirmed (CACC not modelled, as for comp_f32) |
| PASS, AND, OR, XOR, NOT, MIN, MAX: AZ/AN from r, AV/AC/AS/AI cleared | TR pp. B-18…B-24 | confirmed |
| CLIP: Rx if \|Rx\| < \|Ry\|, else \|Ry\| (Rx positive) or −\|Ry\| (Rx negative) | TR p. B-25 | confirmed; Rx = 0 with Ry = 0 is not covered by the text, and DOMAIN's r = 0 is the only value consistent with both branches |
| AS only for ABS and MANT | UM p. 2-19 | confirmed |
| AF clear for fixed-point ALU ops | UM p. 2-19 ("sets AF if the last operation was a floating-point operation") | confirmed |
| neg_f32: sign complemented; AZ ±0, AN sign, AS cleared | TR p. B-32 | confirmed (+0 excluded, so AZ = 0) |
| abs_f32: sign bit 0; AZ +0, AN cleared, AS input negative | TR p. B-33 | confirmed |
| min_f32 / max_f32: smaller / larger, AZ ±0, AN result negative | TR pp. B-47, B-48 | confirmed (±0 mixtures are outside N0) |
| FIX: TRUNC = 0 rounds to nearest (IEEE); TRUNC always toward 0; scale added to the exponent; 32.0 result | TR p. B-39 | confirmed; tie direction from "nearest (IEEE)" and UM p. 2-8 (LSB 0) → ties to even (HV-fixtie) |
| FIX upper bound: AV if "exponent + scale bias > 157" | TR p. B-40 | confirmed: E + s > 157 ⇔ \|v\| ≥ 2³¹, which includes −2³¹ |
| FIX lower bound: AU if the pre-rounded result is a denormal | TR p. B-40 | consistent (lab exclusion of \|v\| < 2⁻¹²⁶) |
| TRUNC of −1 < v < 0 | TR p. B-39 ("negative underflows … rounded by truncation return −1" vs "always truncates toward 0") | ambiguous; excluded by the amendment (HV-truncneg) |
| FIX/TRUNC flags AZ, AN from r; AC, AS cleared | TR p. B-40 | confirmed; AF not listed there, af = 1 is the HV-cvtaf reading from UM p. 2-19 and TR Table B-2 |
| FLOAT: scale added to the exponent; rounding to a 40-bit boundary regardless of RND32 | TR p. B-41; UM p. 2-15 | confirmed |
| 40-bit format has 32 significand bits; RND32 = 1 consumers drop the 8 LSBs | UM p. 2-5 (extended format; "sets the eight LSBs of floating-point inputs to 0s"); UM p. 2-15 (ALU flushes input LSBs); UM p. 2-33 (multiplier, same); UM pp. 1-13, 5-11 (32-bit data on the upper 32 bits of the DM bus) | confirmed: an int32 is exact in 40 bits and every in-scope reader sees it truncated to binary32 |
| FLOAT flags: AZ zero, AN negative, AC/AS/AI cleared | TR p. B-41 | confirmed (AV/AU cases outside the domain) |
| Conditions after a fixed op with AV = 1 | DOMAIN_V3 / D-020 rule (UM Table 3-4) | unchanged |

## Observations (no change of behaviour)

- **O8-1. Unused register fields are ignored by execute() (confirmed by the
  §1 clarification, main a0a6dfe).** This
  covers COMP's rn, ry of the one-operand forms (also a scale register on
  FIX / TRUNC / FLOAT without BY), and ra/rs/rxa/rya/ireg/imm on every
  v0.8 op, standalone or as cop. It is the O6-4 / O7-5 rule. The decoder
  rejects such words (DOMAIN_V8 §1, FIELDS_V3 U2), so integration cannot
  see the difference. Minimal example: `COMP(R1, R2)` with rn = 99 → ok.
- **O8-2. TRUNC of a small negative value (settled by the amendment).**
  TR p. B-39 says "Negative underflows that are rounded by truncation
  return −1 (0xFF FFFF FF00)", and the same page says TRUNC "always
  truncates toward 0". The lane reported the ambiguity. The DOMAIN_V8 §4
  amendment (main e69634b) excludes it: TRUNC / TRUNC BY with −1 < v < 0
  is unsupported_number (HV-truncneg). In the code this is
  `!nearest && sign && E + s <= 126`, after the range check. FIX of
  −1 < v < 0 is unchanged. Tested: −0.5, just above −1, −2⁻¹²⁶ and
  −0.75 via BY −2 are rejected; −1, just below −1, +0.75 and FIX of
  −0.4999… / −0.99… are accepted.
- **O8-3. The scale bound also applies when the operand is zero (settled
  by the amendment).** `FIX +0 BY 128`, `TRUNC +0 BY 128` and
  `FLOAT 0 BY 128` give unsupported_number. The scale is checked before
  anything else in each conversion.
- **O8-4. A FIX result of 0 from a negative v has an = 0.** Example:
  FIX of −0.5 (tie → 0) and of −0.4999… give r = 0, az = 1, an = 0 (TRUNC
  of these is now excluded, O8-2).
  This follows the rule "an = (r < 0)" and TR p. B-40 ("AN set if the
  fixed-point result is negative"). No disagreement.
- **O8-5. FIX cannot round up to 2³¹.** For 2³⁰ ≤ |v| < 2³¹ the ulp is at
  least 2⁷, so v is already an integer. The domain bound on v is therefore
  the bound on r. No disagreement.

No disagreement with DOMAIN_V8.

## Tests (machine.v8.*)

- `alu`: 924 hand-derived status/value checks (≈230 cases × the AC inputs
  × two base statuses, all-clear and all-set). Each checks the result, the
  exact az/an/av/ac/as/ai/af, AOS ∨= AV or STKY unchanged, the
  multiplier flags and every other register unchanged, and bit-identity
  on error. It covers:
  - carries and overflows with both AC values on the three adders;
  - INT_MIN and INT_MAX on every fixed op; COMP signed/unsigned;
  - CLIP in all sign combinations, equal magnitudes, zeros, and all four
    0x80000000 rejections;
  - ABS/NEG/MIN/MAX with ±0, denormal, inf and NaN rejections;
  - TRUNC of −1 < v < 0 rejected, −1 and +0.75 accepted (amendment);
  - FIX/TRUNC: ties (±0.5, ±1.5, ±2.5, 3.5, 8388606.5, 8388607.5), the
    neighbours of 0.5, ±(2³¹ − 128) in, ±2³¹ out, 2⁻¹²⁶ in, BY 30/31 and
    −126/−127, the E + s = 157/158 edge;
  - scales −128, 127, 128, −129, 0x80000000, 0x7FFFFFFF and 0x100;
  - FLOAT of 0x01000003, 0x01000001, −16777219, 0x7FFFFFFF, ±2³¹, 2⁻¹²⁶
    and 2¹²⁷ edges, BY 96/97/98, and zero with every scale bound.
  It also covers the unused-field rule (COMP with rn = 3 / 99 and NOT with
  ry = 17 are ok, and every one-operand op with ry ≥ 17 equals ry = 0; a
  used rn/rx/ry of 16 or more is bad_register), aliasing (rn = rx, rn = ry,
  rx = ry), IF c with
  false / unknown conditions on out-of-domain operands, the post-overflow
  LT/GE/LE/GT rule, and the AC chain add_i32 → add_ci → sub_ci.
- `cop`: every new op × 7 × 7 operands × both AC × {jump_pc6, call_pc6,
  rts} as a parallel cop. It must equal the standalone result plus the
  branch, and the errors must agree. Also: ELSE semantics on the old status,
  CI forms reading the old AC, the cop domain before stack and range
  errors, bad_sequence / bad_register / loop / unknown condition first,
  unused cop fields ignored, the field rules, and step()/run() with a cop
  (nondelayed, ELSE fall-through, delayed call with two slots, error
  atomicity).
- `fields`: 222 720 cases. Each of the 22 ops × every subset of 5 field
  violations × used-register errors × unused-field sentinels × slots
  0/1/2 × loop × 5 condition states × in/out of domain. The expected class
  comes from the precedence rule, checked through execute() and step().
  Ok results must not depend on the unused fields.
- `random`: 200 000 random instructions, a third of them v0.7 forms from
  gen7, the rest v0.8 ops, standalone and as cop, with edge operands and
  wild fields. They run on random machines, with loops, slots and stacks,
  and are compared whole-machine with `tests/ref_v8.hpp` through execute()
  and step(). Coverage is guarded for each op (ok, unsupported,
  bad_register, unsupported_state, and unsupported_number where the
  domain can fail), carry flips on both AC values, overflows, cop runs and
  cop domain errors.
- `v7same`: lab::v8 against lab::v7 on 200 000 random v0.7 instructions,
  DO and loops included, through execute() and step(). Unknown v0.7 op
  values are mapped to unknown v0.8 values.

`tests/ref_v8.hpp` is the independent reference:
- v0.7 instructions go to ref7 on a converted machine.
- A v0.8 compute goes to ref7 as a stand-in add_i32, on the same used
  registers, to get the field, register, sequence, loop and condition
  errors and the branch effects. ref8 then decides the condition and ELSE
  itself, rejects an out-of-domain compute that runs, and replaces the
  stand-in's register and status effects with its own.
- Its adders are a 32-stage ripple-carry chain: AV = c31 ⊕ c32, the TR
  wording.
- Its conversions use exact host double arithmetic: ldexp, floor, trunc
  and comparisons on values with at most 32 significant bits, so they are
  independent of the rounding mode. The binary32 pattern is assembled by
  truncating the double's mantissa.
- It shares no code with execute_v8.cpp.

## Mutation check

68 mutants of execute_v8.cpp: 64 killed, 4 equivalent survivors (MAX
`>` vs `>=`, CLIP `<` vs `<=`, CLIP's unreachable sx = 0 value, FIX shift
limit 25 vs 24). Of the 16 killed by static_asserts, 15 are also killed
by the tests once the asserts are disabled. Details and the interruption
note are in HANDOFF.md.
