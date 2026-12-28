# sharc-kc IR subset, contract v0.10 extension (the shifter)

Lane A8 (lab/llvm). This file extends `IR-SUBSET-V9.md`, `IR-SUBSET-V8.md`,
`IR-SUBSET-V7.md` and `research/llvm/IR-SUBSET.md`. Those rules stay valid.
Diagnostics cite this file as `IR-SUBSET-V10.md §n`. Everything not listed
here is rejected with exit status 2 and a diagnostic. Each new rejection has
a case in `negative/cases.tsv`. The contract references are
`include/lab/contract_v10.hpp` and `include/lab/DOMAIN_V10.md` (D-030).

The rule has not changed: **the emitted code computes the LLVM IR result on
every in-domain input.** An input on which an emitted instruction would leave
the contract domain is a documented kernel input-domain restriction. The IR
interpreter marks such an input out of domain. On the machine every such
input in this file gives `unsupported_number`, and the tests check this.

Hard limits (all enforced, and all checked by `tools/check_asm.py --v10`, by
the lane-local executor or by the emulator test):
- a Type 6 data8 immediate (shift and rotate counts, bit numbers) is always
  in −31..31 (bit numbers 0..31), so DATAEX is always the sign extension of
  DATA[7] (O10-1). Fields use the raw 12-bit {len6, bit6}, with len ≥ 1 and
  bit + len ≤ 32;
- a constant count of 0 is never emitted (it folds away);
- no BTST, no SV/SZ condition, no EXP/LEFTZ/LEFTO/FPACK/FUNPACK, no Type 6
  with a memory access, and no conditional shifter op;
- a shifter op is never paired with anything (no Type 9/11 fold, no cop of
  a branch); it is always its own Type 2 or Type 6 instruction;
- an OR form (`Rn = Rn OR LSHIFT …`) always has its OR operand in Rn.

## 1. Shifts (`shl`, `lshr`, `ashr` i32)

- **Constant count C in 1..31**: Type 6 `LSHIFT Rx BY C` (shl),
  `LSHIFT Rx BY −C` (lshr) and `ASHIFT Rx BY −C` (ashr).
- **C = 0** folds away: the result is the operand's register.
- **C ≥ 32** is rejected ("shift amount N is >= 32, which is poison in LLVM
  IR"). A shift of two constants is rejected as an unfolded constant
  expression.
- **Register count y**: Type 2 `LSHIFT Rx BY Ry` (shl). For lshr and ashr
  the count is negated once per block (`Rt = Rz − Ry`, with Rz = 0) and the
  result is `LSHIFT/ASHIFT Rx BY Rt`.
  - **Input domain: 0 ≤ y ≤ 31.** Outside it the LLVM result is poison,
    and the interpreter marks the input out of domain.
  - Unless y is proven to lie in 0..31 (the checker's value range, for
    example `and y, 31`; a zext of i1..i5; an unsigned field of at most 5
    bits), the block gets one check per count value:
    `Rd = BCLR Ry BY Ry` into a dead register. BCLR stops with
    `unsupported_number` unless 0 ≤ y ≤ 127 (DOMAIN_V10 §4), and the shift
    stops unless −31 ≤ ±y ≤ 31. Together the machine stops exactly when y
    lies outside 0..31. Without the check, a y in −31..−1 would silently
    shift the other way.
- `nuw`, `nsw` and `exact` are accepted. Their poison cases are outside the
  interpreter's domain. The emitted code computes the plain shift.
- Shifts of other widths are rejected, except the v0.8 i64 `shl`/`lshr` by
  exactly 32 (IR-SUBSET-V8.md §2). This includes an i64 `ashr` and any i16
  or i8 shift.

## 2. Rotates (`@llvm.fshl.i32` / `@llvm.fshr.i32`)

- Only rotates are accepted: `fshl/fshr(x, x, c)`. Two different value
  operands are rejected, as are non-i32 funnel shifts and all-constant
  calls.
- **Constant c**: `ROT Rx BY ±(c mod 32)`, positive for fshl and negative
  for fshr. If c mod 32 = 0 the call folds away.
- **Register c**: LLVM defines the result for every c (count c mod 32).
  The emitted count is kept exactly in −31..31:
  `Rt = FEXT Rc BY 0:5` (left out when c is proven in 0..31), then
  `ROT Rx BY Rt` for fshl, or `Ru = Rz − Rt` and `ROT Rx BY Ru` for fshr.
  There is **no input-domain restriction**.

## 3. Bit fields and single bits

Every pattern is matched exactly and checked against DOMAIN_V10 §3, with
1 ≤ len and p + len ≤ 32. Anything else stays an ordinary shift or ALU op.

| LLVM IR (constants p, len, k) | emitted |
|---|---|
| `and x, 2^len − 1` | `FEXT x BY 0:len` |
| `and (lshr x, p), 2^len − 1` | `FEXT x BY p:min(len, 32 − p)` |
| `lshr (and x, (2^len − 1) << p), p` | `FEXT x BY p:len` |
| `lshr (shl x, a), r`, a ≤ r | `FEXT x BY (r − a):(32 − r)` |
| `ashr (shl x, a), r`, a ≤ r | `FEXT x BY (r − a):(32 − r) (SE)` |
| `zext (trunc x to iN)` | `FEXT x BY 0:N` |
| `sext (trunc x to iN)` | `FEXT x BY 0:N (SE)` |
| `shl (low field of y), p` | `FDEP y BY p:(32 − p)` (with the field's own len if that is shorter) |
| `and (shl y, p), (2^len − 1) << p` | `FDEP y BY p:len` |
| `or x, 1 << k` / `and x, ~(1 << k)` / `xor x, 1 << k` | `BSET` / `BCLR` / `BTGL x BY k` |

- A field whose operand is itself a right shift by q (lshr or ashr) reads
  through it, as `FEXT x BY (p + q):len`, provided p + q + len ≤ 32, so no
  fill bit is read. The same holds for `(SE)`.
- `trunc i32 → iN` (N < 32) is accepted only when every user is a sext or
  zext back to i32. Otherwise it is rejected ("a trunc of an i32 to iN may
  only feed sext/zext back to i32"). A sext or zext to i32 must come from
  such a trunc ("sext/zext to i32 is supported only of a trunc of an i32
  value"). The v0.8 rules for i32 ↔ i64 conversions are unchanged.
- An operand that no emitted instruction reads any more after this is
  dropped. An operand that is still read elsewhere keeps its own
  instruction.

## 4. OR forms

`or z, w`, where w is a constant LSHIFT, ASHIFT or FDEP planned by §1/§3,
becomes `Rz = Rz OR LSHIFT/ASHIFT Rx BY n` or `Rz = Rz OR FDEP Rx BY p:len`,
with the destination tied to z. This applies only when all of the following
hold:
- z is an i32 value with its own register, defined in the same block, and
  not a phi;
- z is not an alias (a shift or rotate by 0, or a trunc);
- the `or` is z's last use, and z has no alias users.

Otherwise the shift and the OR are emitted separately (the `or_live` IR
case). `or x, shl x, n` with both operands the same value also works: the
tied register is read before it is written.

## 5. Flags

Shifter ops write only SV, SZ and SS (DOMAIN_V10 §5). The emitted code never
reads SV, SZ or SS: no BTST and no shifter condition is emitted, and every
condition is an ALU condition (EQ, NE, LT, GE, LE, GT).

sharc-kc does **not** rely on the shifter leaving the ALU flags intact. Every
COMP (or other flag setter) is emitted directly before its conditional
reader, as in v0.3–v0.9. `tools/check_asm.py --v10` and the emulator test
check that no shifter op directly precedes a conditional instruction. The
emulator test starts every run with SV = SZ = AZ = AN = 1, as junk.

## 6. Listing (`--listing10`)

- The columns are those of the v0.9 listing. `op` uses the lab::v10::Op
  names: `lshift_r/_i`, `ashift_r/_i`, `rot_r/_i`, `or_lshift_i`,
  `or_ashift_i`, `bset_i`, `bclr_r/_i`, `btgl_i`, `fext_i`, `fext_se_i`,
  `fdep_i` and `or_fdep_i`.
- `_r` forms use rn, rx and ry. `_i` forms use rn, rx and imm (the raw
  12-bit field).
- A kernel that uses any v0.10 form refuses `--listing7`, `--listing8` and
  `--listing9` (exit 3, note "uses contract v0.10 forms").
- Older kernels never use v0.10 forms, and their outputs are byte-identical.
  The asm21k tables `asm21k_words.tsv`, `_v8.tsv` and `_v9.tsv` regenerate
  as "same".

## 7. Out-of-scope forms (rejected or not matched)

- BTST, and SV/SZ conditions. (A BTST of the count would be a check without
  a scratch register. See HANDOFF.md, question Q10-1.)
- EXP, LEFTZ, LEFTO, FPACK and FUNPACK. `@llvm.ctlz` is rejected as an
  unsupported intrinsic.
- Type 6 with a memory access, and conditional shifter ops.
- `fshl/fshr` of two different values; i64 or narrower funnel shifts.
- Shifts of non-i32 types other than the v0.8 i64 by-32 forms.
- The OR FDEP (SE) forms (`or_fdep_se`) and FDEP (SE) (`fdep_se`) are never
  emitted. A deposit of a sign-extended field is emitted as FEXT (SE)
  followed by FDEP.
