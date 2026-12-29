# Machine lane notes, contract v0.14 (D-044)

`lab::v14::execute`, `step` and `run` are in `machine/execute_v14.cpp`. They follow
`include/lab/DOMAIN_V14.md` and `include/lab/contract_v14.hpp` at main 817d654. That revision includes the G3
amendment (mvs = 1, attributed by the corrected T3 round 4 run of 2026-12-29 19:25) and ruling A14-1. DOMAIN_V13 … V2 apply
underneath. The v0.1 to v0.13 sources and tests are unchanged: `execute_v13.cpp` is byte-identical, so
lab::v13 is bit-identical by construction.

Sources read: DOMAIN_V14.md, contract_v14.hpp, DOMAIN_V13.md. Expected values in the tests come from the
DOMAIN_V14 §1 evidence column and from hand or independent 64-bit derivation. `oracle/`, its generated files,
the observed TSVs and the integration compare scripts were not read.

## Implementation

`execute_v14.cpp` is `execute_v13.cpp` copied into `lab::v14`, with two code changes and nothing else.

- **G1, G2 (`shifter`).** The four-way sv branch for ashift / or_ashift (*_r and *_i) is now:
  - n ≤ 0: sv = 0;
  - logical with n > 0: sv = 1;
  - arithmetic with n > 0: sv = 1 iff `ashift(ashift(x, n), −n) != x`. For n ≥ 32 the test is x ≠ 0.

  x is Rx read before the instruction, so the Rn that is OR'ed in never enters. That covers Rn = Rx too.
  The *_i forms keep their V10 count domain (|n| ≤ 31, otherwise `unsupported_number`, as in v0.13).
  lshift_i, or_lshift_i and rot are unchanged.
- **G3 (`multifunction`).** A discarded overflowing product of either sign does the following:
  - `set_mul_float(st, sign)`, so mn = sign(x) ⊕ sign(y) and mv = mu = mi = 0;
  - then mv = 1 and mvs = 1;
  - mus, mis and mos are not touched.

  Written overflowing products, mul_f32 overflow and RND32 = 1 are still `unsupported_number`.
- `run` calls `lab::v14::step` qualified. Machine is a lab::v13 type, so an unqualified call is ambiguous
  through ADL with `lab::v13::step`. The file also takes `mode1_required_zero` and `mode1_rnd32` from lab::v13,
  because contract_v14.hpp re-exports types only.

Error order and every other path are exactly v0.13.

## Readings and ambiguities

- **R14-1 (§5 vs §1, G3 flag list).** §5 names only mn, mv, mu, mi as the G3 flags that change from unknown
  to known. Read literally, §1 (as amended) changes three more:
  - mvs: v0.13 gives "unknown unless already 1", v0.14 gives 1;
  - mus, mis (negative product): v0.13 gives "unknown unless already 1", v0.14 leaves them unchanged.

  All three still refine v0.13: they are unknown or equal in v13 and known in v14, and no v13 known bit
  changes. So I implemented §1 and let `machine.v14.refine` accept mvs, mus and mis as G3 differences. A mus
  or mis that was unknown before must stay unknown. The refinement property holds, so I did not block on this.
  Suggest adding mvs, mus and mis to §5's list.
- **R14-2 (G1, Rn = Rx).** "sv depends on x and n only" is read as x = Rx before the instruction. Tested with
  rn = rx.
- **R14-3 (G3 HYP).** mvs = 1 for the three sign orders that were not attributed is applied as binding text
  (§1 marks it HYP).

- **A14-1 (coordinator ruling, main 817d654).** G2 covers only immediate counts −31 … 31. The code already did
  this: *_i counts outside V10 return `unsupported_number` before any flag logic, exactly as in v0.13.
  machine.v14.flags checks imm = 32, 127, −32 and −128 for ashift_i and or_ashift_i against both v13 and v14.
  No code change.

No ambiguity required stopping.

## Tests

- **`machine.v14.flags`**:
  - **G1/G2:** the overflow boundary for n = 1, 2, 30, 31 (x = lim − 1, lim, −lim, −lim − 1, 0, ±1); n = 0 and
    n = −1 … −31; for *_r, n ∈ {32, 33, 63, 64, 256, 2³¹ − 1} and n ∈ {−32, −33, −40, −256, −2³¹}, with x = 0
    and x ≠ 0. OR'ed register 0, 0x00f00f01 and 0xffffffff, and Rn = Rx. *_i counts outside the V10 domain
    are still rejected. Each case also runs through lab::v13 and checks the value and the v0.13 sv it
    replaces.
  - **G3:** all four sign pairs for mf_mul_add, mf_mul_sub and mf_mul_addsub (rn = ra and rn = rs).
    mvs, mus and mis start independently at 0, 1 or unknown (27 combinations); mn/mv/mu/mi start known or
    unknown. Expected: mvs = 1, and mus/mis keep their value. The diff against v13 is exactly the expected
    flags. Also: non-overflowing products are equal to v13; written overflowing products, RND32 = 1 and
    mul_f32 overflow are `unsupported_number`.
  - **T3 round 4 sample (DOMAIN_V14 §1 evidence):**
    - t4_shz: all 12 or_ashift_r rows, with OR'ed 0 and ≠ 0;
    - t4_shz: z32, z33 and z256 (ashift_r → 0, lshift_r → 1);
    - t4_ashi: the recorded x set for ashift_i n = 1, 4, 31 and or_ashift_i n = 1, with both sv values present
      for each count, plus 10 hand-checked points;
    - t4_mvneg / t4_mvd: four sign orders from STKY = 0 give mvs = 1, mus = mis = 0;
    - t4_zsum.
- **`machine.v14.refine`** (seed 21065, count 300000):
  - **Sources:** each case comes from the machine.v13.v12same generators (gen10, the v0.12-aimed families,
    B1/B3), from a family aimed at G1–G3 (edge counts and operands, *_r shifts as branch cops), or from v0.13
    loop states (condition and counter loops at e − 2, e − 1, e and b, MODIFY, DO UNTIL).
  - **Unknown flags:** a random canonical unknown set.
  - **Paths:** both `execute()` and `step()`.
  - **Checks:**
    - the same error;
    - on an error, both Machines unchanged;
    - on success, everything equal except the G flags;
    - unknown_v14 ⊆ unknown_v13, and the known v13 bits equal in v14;
    - every difference is one of the G1–G3 flags of the op that ran, with the v0.14 value from an independent
      reference (64-bit sv, sign of the product, mvs = 1, mus/mis as before).
- **Mutation check:** the following mutants of execute_v14.cpp each failed machine.v14.flags and
  machine.v14.refine:
  - sv forced to 1 at n = 31;
  - G3 mn forced to 0;
  - G3 setting mus.
