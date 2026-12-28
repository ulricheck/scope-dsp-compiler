# sharc-kc IR subset, contract v0.8 extension

Lane A8 (lab/llvm), D-026 strategy B. This file extends `IR-SUBSET-V7.md`
(and through it `research/llvm/IR-SUBSET.md`). Those rules stay valid.
Diagnostics cite this file as `IR-SUBSET-V8.md §n`. Everything not listed is
rejected with exit status 2 and a diagnostic. Each new rejection has a case
in `negative/cases.tsv`. Contract references are `include/lab/contract_v8.hpp`
and `include/lab/DOMAIN_V8.md`.

The rule is the same as before: **the emitted code computes the LLVM IR
result on every in-domain input**. An input where an emitted instruction
would leave the contract domain is a documented kernel input-domain
restriction. The IR interpreter marks it out of domain, and the tests count
it and skip it. Every such restriction is listed below.

## 1. Compares, selects and new intrinsics

| IR | emitted | note |
|---|---|---|
| `icmp eq/ne/slt/sle/sgt/sge i32 a, b` as the only use of a select or of its block's branch | `COMP(Ra, Rb)` + `IF c …` | COMP sets AZ = (a = b) and AN = (sa < sb), with AV = 0 and AF = 0, so every condition is inside D-020 |
| unsigned `icmp` of two values (`ult` …), `icmp` on i64, an icmp with two uses | rejected | COMP is signed; there is no carry condition in scope |
| `select (icmp …), i32 x, i32 y` | false value tied (copied with `Rn = PASS Rx` if still live), `COMP`, `IF c Rn = PASS Rx` | |
| `select (icmp slt/sle a, b), a, b` (and the `sgt/sge` and swapped forms) | `Rn = MIN(Ra, Rb)` / `MAX` | exact for all inputs |
| `llvm.smin/smax.i32` | `MIN` / `MAX` | |
| `llvm.fabs.f32`, `llvm.minnum/maxnum.f32` | `ABS`, `MIN`, `MAX` | exact on N0 (no NaN, no −0) |
| `fneg float` | `Fn = -Fx` | **restriction:** operand ≠ +0 (the result −0 is outside N0, DOMAIN_V8 §3) |
| `llvm.abs.i32 x` | `t = 0 - x; r = MAX(x, t)` | exact for every x: abs(INT_MIN) = INT_MIN. Fixed `ABS` and `-Rx` stay out of scope (DOMAIN_V8 §1) |
| `select c, v, y` where v is a single-use v0.8 compute in the same block | `IF c Rn = <op>` tied to y | the IF-conditional compute; if v is the false value, the condition is negated (valid in the domain). Only v0.8 ops are folded, so older kernels are unchanged |
| `llvm.umin/umax`, `llvm.copysign`, others | rejected | |

A conditional branch on an icmp first tries the v0.7 range guard (constants,
IR-SUBSET-V7.md §2). If that does not match, a signed or equality compare
becomes `COMP(Rx, Ry); IF c JUMP …`. The fcmp branch rules (IR-SUBSET-V7.md §1)
apply unchanged. All v0.8 computes may be folded into Type 9/11 branches
(`[IF c] JUMP/CALL (PC, l), [ELSE] op`, `RTS, op`) under the DOMAIN_V6 rules.
They are barriers for multifunction pairing.

## 2. Integer arithmetic and i64

- `sub i32` → `Rn = Rx - Ry`. `nsw`/`nuw` are rejected, as for `add`.
- `and/or/xor i32` → `AND/OR/XOR`. `xor x, -1` → `NOT`.
- **i64** values exist only as two 32-bit halves (lo, hi). Allowed:
  - `zext i32 to i64`;
  - `shl i64 x, 32` and `lshr i64 x, 32`, which move a half;
  - `trunc i64 to i32`;
  - `and/or/xor i64`, done per half. A half known to be zero is folded away
    without an instruction;
  - `add i64` → `lo = Rx + Ry` (sets AC), then `hi = Rx + Ry + CI`;
  - `sub i64` → `lo = Rx - Ry` (AC = no borrow), then `hi = Rx - Ry + CI - 1`.
- The two halves of add/sub are emitted back to back. Nothing that writes AC
  can come between them: they are pairing barriers, and a jump or the exit
  delay slot may separate them only by a branch, which does not change flags.
- Flags `nuw`/`nsw` on `shl`, `disjoint` on `or` and `exact` on `lshr` are
  accepted. The interpreter marks their poison cases out of domain.
- Rejected: `mul`, `sext`, other shift amounts, `ashr`, i64 compare, select,
  phi, store and load. (From contract v0.10, i32 `shl/lshr/ashr` and
  sext/zext of a trunc i32 → iN are accepted on the shifter, see
  IR-SUBSET-V10.md. The i64 forms listed here stay rejected.)

## 3. Conversions

- `fptosi float to i32` → `Rn = TRUNC Fx`. Both round toward zero.
  **Restriction:** v = 0 or 2⁻¹²⁶ ≤ |v| < 2³¹, and **not −1 < v < 0**
  (HV-truncneg, DOMAIN_V8 §4). Outside int32 the IR result is poison.
- `sitofp i32 to float` → `Fn = FLOAT Rx`, **only if the operand is proven
  to lie in [−2²⁴, 2²⁴]**, where both conversions are exact. FLOAT rounds
  toward zero, sitofp to nearest.
  - The proof is a conservative range analysis over constants, `smin`/`smax`
    (and their select forms), `and` with a non-negative mask, and selects.
  - Anything else is rejected and the diagnostic gives the range it found.
- `uitofp`, `fptoui` and conversions to/from other widths are rejected.

## 4. Builtins (kernels/sharc_kernel.h)

Each builtin is one instruction. Its semantics are DOMAIN_V8 §2/§4, not C's.
It is defined exactly in `src/v8num.cpp` (integer arithmetic, used by the
interpreter and the lane-local executor) and independently in
`tests/host_kernels.cpp` (host double arithmetic, native C).

| builtin | instruction | result | input domain |
|---|---|---|---|
| `float __sharc_float_q31(int32_t x)` | `R = -31; Fn = FLOAT Rx BY R` | RZ32(x · 2⁻³¹), +0 for x = 0 | every x |
| `int32_t __sharc_fix_q31(float f)` | `R = 31; Rn = FIX Fx BY R` | RNE(f · 2³¹), ties to even | f ∈ N0, \|f\| < 1 (so \|f · 2³¹\| < 2³¹) |
| `float __sharc_float(int32_t x)` | `Fn = FLOAT Rx` | RZ32(x) | every x |
| `float __sharc_float_by(int32_t x, int32_t s)` | `Fn = FLOAT Rx BY Ry` | RZ32(x · 2ˢ) | −128 ≤ s ≤ 127; x = 0 or 2⁻¹²⁶ ≤ \|x · 2ˢ\| < 2¹²⁸ |
| `int32_t __sharc_fix(float f)` | `Rn = FIX Fx` | RNE(f) | f ∈ N0, \|f\| < 2³¹ |
| `int32_t __sharc_fix_by(float f, int32_t s)` | `Rn = FIX Fx BY Ry` | RNE(f · 2ˢ) | s range; v = 0 or 2⁻¹²⁶ ≤ \|v\| < 2³¹ |
| `int32_t __sharc_trunc_by(float f, int32_t s)` | `Rn = TRUNC Fx BY Ry` | RZ(f · 2ˢ) | as fix_by, and not −1 < v < 0 |
| `int32_t __sharc_clip(int32_t x, int32_t y)` | `Rn = CLIP Rx BY Ry` | x limited to [−\|y\|, \|y\|] | x, y ≠ INT_MIN |

A wrong declaration is rejected (`negative/builtin_sig`). Scale constants are
loaded with Type 17 and shared within a block.

## 5. Listings and options

- `--listing8 FILE` writes the v0.7 listing format with lab::v8::Op names
  (DOMAIN_V8 §6).
- `--listing7` refuses a kernel that uses a v0.8 form (exit 3, note). For
  older kernels it is unchanged.
- Every option (`--abs-branches`, `--no-multifunction`,
  `--no-short-branches`) must compute the same words. llvm_sharc.golden
  checks this.
