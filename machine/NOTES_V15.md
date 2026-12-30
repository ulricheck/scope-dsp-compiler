# Machine lane notes, contract v0.15 (D-046)

`lab::v15::execute`, `step` and `run` are in `machine/execute_v15.cpp`. They follow
`include/lab/DOMAIN_V15.md` and `include/lab/contract_v15.hpp` at main c2c6500. DOMAIN_V14 … V2 apply
underneath. The v0.1 to v0.14 sources and tests are unchanged: `execute_v14.cpp` is byte-identical, so
lab::v14 is bit-identical by construction.

Sources read: DOMAIN_V15.md, DOMAIN_V14.md, DOMAIN_V12.md (L8 and rule 4), contract_v15.hpp and the lane's own
v0.14 sources. Expected values in the tests come from the DOMAIN_V15 §1 table and from hand or exact-rational
derivation. `oracle/`, its generated files, the observed TSVs and the integration compare scripts were not read.

## Implementation

`execute_v15.cpp` is `execute_v14.cpp` copied into `lab::v15`, with one rule added and nothing else.

- **`inf40(neg)`:** sign | biased exponent 255 | zero fraction, so r = sign | 0x7f800000 and x = 0
  (static_assert).
- **H1 in `compute` (mul_f32, standalone or as a branch compute):** under RND32 = 0, a product that
  `f40_mul` rejects with `Rej::overflow` (that is, DOMAIN_V12 L8 rule 4 only) is written as `inf40(sign)`.
  The flags are `set_mul_float(sign)` (mn = sign, mv = mu = mi = 0), then mv = 1 and mvs = 1. mos, mus,
  mis and the ALU flags are not touched.
- **H1 in `multifunction`:** the L8 branch for a discarded product (rn = ra, or rn = rs for mf_mul_addsub) is
  unchanged. Otherwise a `Rej::overflow` product under RND32 = 0 becomes `inf40(sign)`, is written to rn and
  sets the same flags as G3. The ALU part (its values, its rejection, its flags) is computed and checked
  exactly as in v0.14. If the ALU part is out of domain, the whole instruction is still `unsupported_number`.
- `Rej::overflow` is returned only after the operand check (both in N0₄₀, both nonzero) and only when the
  rounded biased exponent exceeds 254, so it matches "the operands are in N0₄₀ and the product would be
  rejected only by rule 4". Tiny products are rejected before rounding and never reach it.

The error positions are unchanged: H1 is decided at position 5 (unsupported_number).

## Readings and questions

- **R15-1 (question for the coordinator; §5 versus the error order).** Take a branch whose compute is an H1
  product and whose taken target is out of range. Minimal example:

  - pc = 0, `JUMP (PC, -1), F9 = F0 * F4` (jump_pc6, imm = 0x3f, cop = mul_f32), F0 = F4 = 1e38,
    RND32 = 0;
  - v0.14 stops at position 5 with `unsupported_number`;
  - in v0.15 the product no longer fails at 5, so the existing position-6 rule (target outside [0, 2²⁴))
    gives `unsupported_state`, and the Machine is unchanged.

  Read literally, §5 says that where v0.14 returns `unsupported_number`, v0.15 returns either that or ok. I
  kept the binding error order (DOMAIN_V6 §3, NOTES_V13), as every earlier lift (L6–L8) did. The other cases
  of this kind are calls at 28 stack entries, rts on an empty stack and rts or call return addresses outside
  [0, 2²⁴). machine.v15.h1 pins the example, and machine.v15.extend counts these rows ("H1 with a later
  error"). If the coordinator wants `unsupported_number` here instead, the change is to keep H1 off for a
  branch compute whose branch would then fail. Please rule on this and update §5.
- **R15-2 (multifunction with the ALU part out of domain).** An H1 product together with an out-of-domain ALU
  part stays `unsupported_number`. This follows from "the ALU part of a multifunction: as v0.14" and the
  atomic multifunction rule. It agrees with §5's exception, because §1's state needs the ALU part to succeed.
- **R15-3 (rn equal to an ALU input).** rn = rxa or rya is a written product, not a discarded one, because
  only the ALU destinations (ra, and rs for the dual form) discard it. The ALU reads its inputs before any
  write. Tested with rn = R8 = rxa.
- **R15-4 (HYP applied as binding):**
  - x = 0;
  - mvs = 1 for the sign orders and for mul_f32;
  - the mf_mul_sub and mf_mul_addsub rows;
  - the rounding boundary (round to nearest even at 32 bits).

No ambiguity required stopping. R15-1 is a precedence question, and the implementation keeps the existing
rule.

## Boundary pairs (F40 sign, biased exponent E, significand S)

Each pair was checked with exact rational arithmetic (Python `fractions`: the exact product, rounded to a
32-bit significand with ties to even, compared with (2 − 2⁻³¹)·2¹²⁷). The overflow predicate in
machine.v15.extend is a separate 64-bit integer rounding.

| | a (E, S) | b (E, S) | exact product | v0.15 |
|---|---|---|---|---|
| A | 254, 0x80000000 | 127, 0xffffffff | the largest finite, exact | finite (r 0x7f7fffff, x 0xff) |
| B | 254, 0x80005a83 | 127, 0xffff4afa | below max + ulp/2 | rounds down to the largest finite |
| C | 254, 0x80000001 | 127, 0xfffffffe | above max + ulp/2 | ±Inf |
| D | 254, 0xe0000000 | 127, 0x92492492 | exactly max + ulp/2 (tie, odd LSB) | ±Inf |
| E | 254, 0x80000000 | 128, 0x80000000 | exactly 2¹²⁸ | ±Inf |
| F | 254, 0xffffffff | 127, 0x80000001 | (2 + 2⁻³¹ − 2⁻⁶²)·2¹²⁷ | ±Inf |

## Tests

- **`machine.v15.h1`:**
  - **Ops and signs:** each op (mul_f32, mf_mul_add, mf_mul_sub, mf_mul_addsub) with all four sign pairs of
    1e38 × 1e38.
  - **Flags before:** mvs, mus, mis and mos each start at 0, 1 or unknown (81 combinations). mn … mi start
    known or unknown, and some ALU and shifter flags are varied.
  - **Expected state:** built by hand from the §1 table (ALU part 1 + 1 and 1 − 1). Every other field must
    equal the state before. v0.14 must give `unsupported_number` with the Machine unchanged.
  - **Named rows:** t5_mvw pos (F10 = 2.0, mvs 1, mos 0) and t5_mvx ±.
  - **Boundary:** pairs A–F for every op and sign. The finite pairs must equal v0.14 exactly.
  - **Still rejected:** RND32 = 1 (written and discarded); the same destination (rn = ra, rn = rs) is still
    G3 and identical to v0.14; an out-of-domain ALU part; denormal or ±Inf operands.
  - **Other forms:** rn = rxa; a false or true condition.
  - **Consumers:** add, sub, mul, pass and comp reads and multifunction reads of the Inf register give
    `unsupported_number`. An integer add reads r, a DM store writes 0x7f800000 or 0xff800000, and a load gives
    it back with x = 0.
  - **step() and run():** step() equals the execute expectation plus pc + 1, run() finishes, and v0.14 step()
    and run() stop with `unsupported_number`.
  - **Branch compute:** jump_pc6 carrying the product, plus the R15-1 example.
- **`machine.v15.extend`** (seed 21065, count 300000, through execute() and step()):
  - **Generators:** the machine.v14.refine generators, plus an H1-aimed family. That family covers operands
    near the bound (E 126 … 129 and 252 … 254, large and small significands, 1e38), every op, rn
    random / ra / rs, an out-of-domain ALU input, Inf or zero operands, conditions, branch computes with
    pc near 0 or an rts stack, RND32 = 0 or 1, random unknown flags and loop positions.
  - **Where v0.14 ≠ `unsupported_number` (or the case is not H1 by the independent predicate):** v0.15 must
    give the same error and an identical Machine.
  - **In the H1 case:** the expected result comes from lab::v14 alone. v0.14 runs the instruction with the
    two multiplier operands set to 1.0. Then the operands are restored, rn = ±Inf and the H1 flags are set.
    An error from that substituted run is the expected error, with the Machine unchanged.
  - **Sample:** 390762 ok rows and 209238 error rows. 43081 rows are H1 lifted, 3175 are H1 with the ALU part
    rejected, 148 are H1 with a later error (R15-1) and 38222 keep `unsupported_number`.
- **Mutation check:** seven mutants of execute_v15.cpp each failed both tests:
  - mul_f32 H1 without mvs;
  - Inf with x = 1;
  - H1 also under RND32 = 1 (mul, mf);
  - multifunction Inf sign forced +;
  - mul_f32 H1 setting mus;
  - multifunction H1 off.
