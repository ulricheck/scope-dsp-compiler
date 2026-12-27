# Contract v0.3 numeric and state domain (coordinator-owned, binding for machine and oracle)

Revision **v0.3.1** (D-021) amends the float rules below: ties round to even,
and a multiply by +0 with a non-negative other operand is in domain.

This is a lab contract, not processor exception behaviour. Anything the
manuals leave ambiguous is excluded and returns `unsupported_number` or
`unsupported_state`; it is never guessed. Each lane must confirm every rule
below against the manuals and cite the page. Any disagreement goes to the
coordinator as a minimal example and does not change the lane's behaviour,
exactly as with D-014. Assumptions: A-1, A-4 and A-8 from ASSUMPTIONS.md, plus
MODE1 RND32 = 1, TRUNC = 0 and ALUSAT = 0. Extension bits of the 40-bit
registers are modelled as zero.

## Float operand set and rounding (mul_f32, add_f32, sub_f32)

- **N** is the set of normal finite binary32 values. **N0** is N ∪ {+0}.
  −0, subnormals, infinities and NaN are never valid operands.
- e is the exact rational result: x·y, x+y or x−y. r = RN(e) is e rounded to
  the nearest binary32 value with an unbounded exponent range.
- **Reject `unsupported_number`** if any of these holds:
  1. an operand ∉ N0;
  2. e = 0, except for mul_f32 as below;
  3. |e| < 2⁻¹²⁶ with e ≠ 0 (tiny before rounding);
  4. |r| > the largest finite binary32 value (overflow).
- **Ties (v0.3.1):** if e lies exactly halfway between two adjacent binary32
  values, r is the one whose LSB is 0 (UM p. 2-8, "Round-Toward-Nearest").
  The halfway case between the largest finite value and 2¹²⁸ therefore rounds
  to 2¹²⁸ and is rejected by rule 4, as the UM states. The v0.2 SSFR tie
  exclusion (b) is **not** lifted.
- **Zero products (v0.3.1):** for mul_f32 with e = 0, i.e. at least one
  operand is +0:
  - if the other operand is +0 or positive, the result is **+0** (bits
    00000000) and is in domain;
  - if the other operand is negative, the IEEE result would be −0, and the MN
    flag of a −0 result is not stated in the manuals. This stays **rejected**.
  - Zero sums (add_f32 and sub_f32 with e = 0) stay rejected, because the sign
    of x + (−x) is not stated in the manuals.
- Otherwise the result is r, which is in N, or +0 from a zero product. It is
  written as 32 bits with the extension zero.
- Note: for mul_f32 this **replaces** the exact-only v0.1/v0.2 domain. v0.1 and
  v0.2 stay frozen and unchanged.

## Status rules (in domain)

"Unchanged" means the bit keeps its value from before the instruction. No STKY
bit is ever set by an in-domain float op.

For a +0 product (v0.3.1): mn = 0 (+0 is not negative, UM p. 2-35), mi = 0
(no NaN and no ∞ × 0), mv = 0, and **mu = 0**. MU follows UM p. 2-36 (MU means
"smaller than the smallest number the processor can represent", and +0 is
representable) together with the IEEE 754 compatibility clause of UM p. 2-4,
under which an exact zero is not an underflow. TR p. B-62 ("unbiased exponent
of the result is less than −126") does not single out zero. This is a
documented reading, not an observation; see HARDWARE-VALIDATION.md HV-zero.

| op | ALU ASTAT (az av an ac as ai af) | MUL ASTAT (mn mv mu mi) | STKY |
|---|---|---|---|
| mul_f32 | unchanged | mn = sign(r), mv = mu = mi = 0 | unchanged |
| mul_ssfr | unchanged | as DOMAIN_V2 | unchanged |
| add_f32, sub_f32 | az = 0, an = sign(r), av = ac = as = ai = 0, af = 1 | unchanged | unchanged |
| pass_f32 (x ∈ N0, Rn = x) | az = (x = +0), an = sign(x), av = ac = as = ai = 0, af = 1 | unchanged | unchanged |
| comp_f32 (x, y ∈ N0) | az = (x = y), an = (x < y), av = ac = as = ai = 0, af = 1 | unchanged | unchanged |
| add_i32 (all inputs) | az = (r = 0), an = r[31], av = signed overflow, ac = carry out of bit 31, as = ai = af = 0 | unchanged | aos ∨= av |
| loads, stores, load_imm, jump, nop | unchanged | unchanged | unchanged |

- **add_i32:** r = (x + y) mod 2³² (ALUSAT = 0). All inputs are in domain.
- **comp_f32:** writes no register. The CACC compare accumulator is not
  modelled, and no supported op reads it.

## Conditions (compute ops only)

- The condition is evaluated on `status` as it is before the instruction.
- **EQ** = az, **NE** = ¬az.
- For **LT, GE, LE and GT**, the result is `unsupported_state` if, at
  evaluation, either of these holds:
  - az ∧ an;
  - ¬af ∧ av, i.e. the last ALU op was fixed-point and overflowed.

  The rendered UM Table 3-4 (p. 3-15) gives LT = (¬AF ∧ (AN ⊕ (AV ∧ ¬ALUSAT)))
  ∨ (AF ∧ AN ∧ ¬AZ), and the lab does not model the fixed-overflow branch
  (D-020, machine lane D3-1). Otherwise:
  - LT = an
  - GE = ¬an
  - LE = an ∨ az
  - GT = ¬(an ∨ az)
- **Condition false:** the instruction changes nothing (no register, status or
  memory change) and performs no numeric domain check. The step still counts,
  with pc and delay-slot bookkeeping as usual.
- Register indices are still validated (`bad_register`) before the condition
  is evaluated.

## Memory and flow

The v0.2 rules apply unchanged to dm_load, dm_store, jump, step and run
(DOMAIN_V2.md "Memory and flow", including the RunResult definition and
atomicity: any error leaves the Machine bit-identical). In addition:

- **dm_load_abs / dm_store_abs:**
  - The address A = imm. No I or L register is involved.
  - Region and initialisation checks are as v0.2. Status is unchanged.
- **load_imm:** R[rn] = imm, with status unchanged.
- **nop:** no effect besides step bookkeeping.

Error precedence is machine-defined and must be documented in NOTES_V3.md. The
oracle never depends on it, except for the kernel-level rejection rows in the
oracle schema.

## Kernel-level semantics

See integration/kernels/V3-KERNELS.md. A kernel run is the sequential
composition of the ops above, in PM order with delayed-branch semantics. A
vector is in domain iff every executed op is in domain, including computed
values that are never stored.

## Text encodings for lanes and integration (binding)

- **Status mask:** 19 bits, printed as 5 lowercase hex digits. Bit order from
  bit 0: az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis.
  All set is `7ffff`.
- **Kernel oracle rows:** give the final status for both initial statuses,
  `00000` and `7ffff`. ALU and MUL ASTAT bits that the kernel does not write
  keep their initial values, and sticky bits OR in.
- **Values:** 8 lowercase hex digits (binary32 bits or int32 two's complement).
