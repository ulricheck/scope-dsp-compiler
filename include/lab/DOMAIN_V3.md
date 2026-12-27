# Contract v0.3 numeric and state domain (coordinator-owned, binding for machine and oracle)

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
  2. e = 0;
  3. |e| < 2⁻¹²⁶ (tiny before rounding);
  4. |r| > the largest finite binary32 value (overflow);
  5. e lies exactly halfway between two adjacent binary32 values (**tie**).
     Ties-to-even is excluded until every lane finds an explicit manual
     statement, mirroring v0.2 exclusion (b).
- Otherwise the result is r, which is in N. It is written as 32 bits with the
  extension zero.
- Note: for mul_f32 this **replaces** the exact-only v0.1/v0.2 domain. Inexact
  products are now allowed, but zero results are rejected. v0.1 and v0.2 stay
  frozen and unchanged.

## Status rules (in domain)

"Unchanged" means the bit keeps its value from before the instruction. No STKY
bit is ever set by an in-domain float op.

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
