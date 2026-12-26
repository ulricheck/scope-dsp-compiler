# Machine lane notes (G1, contracts v0.1)

## Scope

`lab::execute(State&, Instruction)` implements the synthetic logical op
`Op::mul_f32` only. It projects **only the 32-bit register result** onto the
16-entry `State::r` array. It is a lab contract model, not a model of SHARC
exception behaviour.

Restricted numeric domain (SPEC.md, "Restricted domain"):

| Inputs | Result |
|---|---|
| x, y signed normal binary32, exact product x*y is a normal binary32 | `ok`, r[dst] = product bits |
| +0 * +normal, +normal * +0, +0 * +0 | `ok`, r[dst] = 0x00000000 |
| -0 anywhere; +0 * -normal; +0 * subnormal/inf/NaN | `unsupported_number` |
| inf or NaN operand | `unsupported_number` |
| subnormal operand (even if the product would be normal) | `unsupported_number` |
| product needs rounding (more than 24 significant bits) | `unsupported_number` |
| product magnitude >= 2^128 (overflow) | `unsupported_number` |
| product magnitude < 2^-126, including exactly representable subnormals | `unsupported_number` |

## Error precedence (coordinator decision, recorded here)

1. `op != mul_f32` -> `unsupported`, whatever the register indices are.
2. any of dst, lhs, rhs > 15 -> `bad_register` (checked before any read).
3. operands or product outside the domain -> `unsupported_number`.
4. otherwise `ok`.

On every error the whole `State` is bit-identical. On `ok`, only `r[dst]`
changes. Both sources are read into locals before `r[dst]` is written, so
aliasing (dst == lhs, dst == rhs, lhs == rhs, all equal) is safe.

## Method and proof sketch

No host floating-point operation is used in `execute.cpp`; the result does not
depend on the host rounding mode, FTZ/DAZ, x87 precision or compiler FP flags.

For a normal binary32 with biased exponent e in [1, 254] and fraction f,
|v| = S * 2^(e-150) with integer S = 2^23 + f in [2^23, 2^24).

1. P = Sx * Sy is computed exactly in uint64_t: P in [2^46, 2^48).
   |x*y| = P * 2^(ex+ey-300).
2. Let k = 24 if P >= 2^47 else 23. Then P >> k is in [2^23, 2^24).
   The product has a 24-bit significand exactly iff the low k bits of P are
   zero (otherwise any binary32 representation would need more than 24
   significant bits, i.e. rounding). Then S' = P >> k and
   |x*y| = S' * 2^(ex+ey-300+k).
3. Writing that as S' * 2^(er-150) gives er = ex + ey - 150 + k. The result is
   a normal binary32 iff 1 <= er <= 254. er < 1 means the exact value is below
   2^-126 (subnormal or smaller); er > 254 means >= 2^128 (overflow).
4. Bits = (sx xor sy) << 31 | er << 23 | (S' - 2^23). Representation of a
   normal binary32 is unique, so this is the only correct bit pattern.

Because S' is uniquely determined by the value and step 2 is an
iff-condition, the implementation accepts exactly the products in the
domain. `static_assert`s in execute.cpp spot-check the core at compile time.

## Tests (all `machine.*`, NDEBUG-safe: failures counted and returned, no assert)

- `machine.product` reads fixtures/gain.json (path passed from CMake), checks
  all five rows, then hand-computed products: sign combinations, 1.5^2 (carry
  to k = 24), (1+2^-12)(1+2^-11), (2-2^-11)^2 = 0x407fe001 (largest k with
  (2-2^-k)^2 exact), (2-2^-23)*2, smallest normal results (2^-63*2^-63,
  2^-125*0.5), largest normal results ((2-2^-23)2^63 * 2^64 = 0x7f7fffff),
  2^127 * 2^-126, and the admitted zero cases. Each case runs in both operand
  orders with sentinel-filled registers.
- `machine.alias`: for every ordered register pair: dst==lhs, dst==rhs,
  lhs==rhs (squaring), three distinct; every register squared in place;
  in-place squaring of (2-2^-11); failing aliased products; distinct sentinel
  patterns in all unused registers verified untouched.
- `machine.errors`: -0, +0 * -normal, inf/NaN (quiet, signalling, negative),
  subnormal operands (also with partners that would make the product normal),
  inexact ((1+2^-23)^2, (2-2^-12)^2, ...), overflow, underflow including exact
  subnormal results (2^-126 * 0.5); bad dst/lhs/rhs with 16, 17, 255,
  0x80000000, UINT_MAX; move/add_f32/sub_f32 and an out-of-enum op value with
  valid and invalid indices; precedence 1>2, 2>3, 1>3; full-state equality on
  each failure.
- `machine.random` (seed 21065, 200000 cases; any seed/count via argv):
  std::mt19937_64 draws structured operands (few significant bits, exponents
  near both ends) plus zeros, -0, inf/NaN, subnormals and raw bit patterns, and
  random dst/lhs/rhs including aliasing. Independent oracle: binary64 product.
  This is exact because 24+24 = 48 <= 53 significand bits and the exponent of
  the product is within [-252, 256], well inside binary64. Then "in domain"
  iff float(d) is normal and double(float(d)) == d; this holds independently of
  rounding mode because the conversion is exact exactly when d is
  representable. `static_assert(FLT_EVAL_METHOD == 0)` excludes x87 excess
  precision. A coverage guard requires >= 10 % of each outcome
  (actual: 81816 ok, 118184 unsupported_number). The first failing case prints
  seed, index, operands and indices.

Mutation check (TEST, manual, not committed): removing the inexact check, either
range bound, the dst index check, the sign check on the zero partner, adding a
write on error, or touching a neighbour register each made at least one
machine.* test fail.

## Projection vs. unmodelled architectural effects (HYP / not modelled)

The register value produced here is the *projected* 32-bit result only. A real
ADSP-21065L multiply (`Fn = Fx * Fy`) has further effects that this lane does
not model and makes no claim about:

- Register width: the register file is 16 x 40 bits; computation units read
  32-bit operands from 40-bit registers and, in 32-bit mode, zero the eight
  LSBs. `State::r` holds 32 bits only. (DOC: ADSP-21065L User's Manual,
  ~/sharc-manuals/37788354774923823818314265L_book_um.pdf, sha256
  f13a9673...b5ef, printed pp. 2-4/2-5 "Extended-Precision Floating-Point",
  pdf pp. 54-55.)
- RND32 / TRUNC: with RND32=1 the multiplier zeroes the eight input LSBs and
  rounds the mantissa to 23 bits; with RND32=0 it uses 40-bit inputs and
  rounds to 31 bits. TRUNC selects round-to-zero vs nearest. Our domain only
  admits exact products, for which rounding is irrelevant **if** RND32=1 and
  the 8 extension LSBs of the source registers are zero; with RND32=0 and
  nonzero extension bits the hardware result could differ. HYP: falsify by an
  authorized trace with RND32=0 and nonzero extension bits. (DOC: same file,
  printed p. 2-33 "Rounding Boundary", pdf p. 83.)
- Status flags: ASTAT MN (bit 6), MV (7), MU (8), MI (9) and sticky STKY MVS,
  MUS, MIS are updated by multiplies; MN would be set for negative products in
  our domain. Not modelled; the contract excludes flags. (DOC: same file,
  printed pp. 2-34/2-35, Tables 2-8 and 2-9, pdf pp. 84-85.)
- Exceptions and special values: the processor flushes denormal inputs to zero,
  flushes underflowed results to zero with an underflow flag, returns an
  all-ones quiet NaN for NaN inputs and lacks inexact flags. Our model
  instead rejects all of these with `unsupported_number`, by contract, and does
  not predict the hardware output for them. (DOC: same file, printed p. 2-4,
  pdf p. 54.)
- Signed zero: the hardware result for +0 * -normal or -0 inputs is not
  modelled (rejected by contract).
- Timing, pipeline, interrupts, parallel moves, conditions, compute/transfer
  combinations and multiplier result register (MR) fixed-point paths: not
  modelled.

The integer-exact method is consistent with IEEE 754 single precision for exact
products in any rounding mode, which the manual states the processor follows
except for the listed deviations (DOC above). That the 21065L returns exactly
these bits for exact products is therefore DOC-supported for RND32=1 but not
OBS; no hardware or trace was used.
