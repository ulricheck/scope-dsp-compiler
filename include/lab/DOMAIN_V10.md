# Contract v0.10 numeric and state domain (coordinator-owned, binding; D-030)

This builds on DOMAIN_V9 (and through it V8…V3.1, V2). Everything there
still holds unless this file changes it.
- **Sources:** TR rev 2.0 (Table B-6, pp. B-63…B-85; Type 6 pp. A-39…A-41)
  and UM rev 2.0 (pp. 2-41…2-46). The coordinator read-up checked the tables
  on the page renders (scratchpad/shf10).
- **Evidence classes:** DOC unless marked HYP or OBS.

**Principle for this contract (new):**
- **Value ambiguities are excluded.** The domain is narrowed until the TR and
  the UM agree on the result bits.
- **Flag-only ambiguities** are resolved by one stated reading (HYP), with a
  hardware check, when no v0.10 instruction can observe the flag. The SV/SZ
  conditions are out of scope and ASTAT cannot be read, so SV, SZ and SS are
  model state only in v0.10. The SV/SZ conditions must not join a later
  contract until those HV checks are settled.

## 1. Forms

- **Type 2 compute, CU = 10** (TR B-2): OPCODE 19:12, RN 11:8, RX 7:4,
  RY 3:0.
  - Allowed with `IF c` (c ∈ the v0.3 set) and as the cop of rts, jump_pc6
    and call_pc6 (DOMAIN_V6 rules unchanged).
  - btst_r requires RN = 0. Opcodes outside the table below are `unsupported`.

| Op (_r / _i) | Opcode (TR B-63/B-64) | Text |
|---|---|---|
| lshift | 0000 0000 | `Rn = LSHIFT Rx BY Ry` / `BY <data8>` |
| or_lshift | 0010 0000 | `Rn = Rn OR LSHIFT Rx BY …` |
| ashift | 0000 0100 | `Rn = ASHIFT Rx BY …` |
| or_ashift | 0010 0100 | `Rn = Rn OR ASHIFT Rx BY …` |
| rot | 0000 1000 | `Rn = ROT Rx BY …` |
| bclr / bset / btgl / btst | 1100 0100 / 1100 0000 / 1100 1000 / 1100 1100 | `Rn = BCLR Rx BY …`, …, `BTST Rx BY …` |
| fext / fext_se | 0100 0000 / 0100 1000 | `Rn = FEXT Rx BY Ry [(SE)]` / `BY <bit6>:<len6> [(SE)]` |
| fdep / fdep_se | 0100 0100 / 0100 1100 | `Rn = FDEP Rx BY … [(SE)]` |
| or_fdep / or_fdep_se | 0110 0100 / 0110 1100 | `Rn = Rn OR FDEP Rx BY … [(SE)]` |

Excluded opcodes (`unsupported`): EXP 1000 0000, EXP (EX) 1000 0100,
LEFTZ 1000 1000, LEFTO 1000 1100, FPACK 1001 0000 and FUNPACK 1001 0100.

- **Type 6 without data access** (TR A-40):
  - Layout: 47:40 = 000 00010, COND 37:33, DATAEX 30:27, bit 22 = 0,
    SHIFTOP 21:16, DATA 15:8, RN 7:4, RX 3:0.
  - The blank bits 39:38, 32:31 and 26:23 must be 0, otherwise the word is
    `unsupported` (v0.6 precedent; HYP).
  - **SHIFTOP = OPCODE[7:2]** of the table above. The TR does not state this
    mapping. It is OBS from ADI's asm21k (g21k fixtures, e.g. ASHIFT BY −3 =
    `023e7801fd01`) and is checked by HV-shiftop.
  - Type 6 *with* a data access (47:45 = 100) is `unsupported`.
  - `imm` = {DATAEX, DATA}, 12 bits.
    - **Shift and bit ops (data8):** DATAEX must equal the sign extension of
      DATA[7], otherwise the word is `unsupported` (asm21k does this; the
      hardware reading is HV-dataex). The operand is n = s8(DATA).
    - **FDEP/FEXT:** bit6 = imm[5:0] and len6 = imm[11:6].
  - btst_i requires RN = 0.
- **Execute-level field rules** (as v0.9 O9-1): imm ≥ 4096 on an _i op is
  `unsupported`.
  - **Amendment (O10-1, oracle lane):** for the data8 _i ops (all except
    fdep*/fext*), an imm whose bits 11:8 are not the sign extension of
    imm[7] is also `unsupported` at execute level, the same rule as the
    decoder.
    - Example: lshift_i with imm = 0x0fd is `unsupported`; imm = 0xffd
      means n = −3. Unused register fields are ignored.

## 2. Register model

- The shifter operates on the 32-bit fixed-point field, which is exactly
  `Machine::r` (UM 2-41).
- The 40-bit extension byte is not modelled. Every in-scope result is the
  full 32-bit value.

## 3. Operand domains

Outside these domains the op returns `unsupported_number` and changes
nothing. Ry is read as y = R[ry]; for _i ops the operand comes from imm.

| Ops | Operand | Domain | Reason |
|---|---|---|---|
| lshift, ashift, or_lshift, or_ashift, rot | n = s32(y) (_r) or s8(DATA) (_i) | −31 ≤ n ≤ 31 | The count source (32-bit Ry vs the 8-bit shf8 field, TR B-65 vs UM 2-42) and off-scale fill/wrap at \|n\| ≥ 32 are not stated exactly (HV-shcount, HV-shfill, HV-rot) |
| bclr, bset, btgl, btst | p = s32(y) (_r) or s8(DATA) (_i) | 0 ≤ p ≤ 127 | Both count readings agree. Negative positions have ambiguous SV/SZ (HV-bitneg) |
| fdep*, fext* | _r: y[31:12] = 0, bit6 = y[5:0], len6 = y[11:6] | 1 ≤ len6 and bit6 + len6 ≤ 32 | The TR leaves len6 = 0, len6 > 32 and off-scale fields unstated (HV-fd) |

## 4. Semantics

All arithmetic is on 32-bit unsigned words. "x" is R[rx], and for the OR
forms "z" is the old R[rn].

- **lshift:** n ≥ 0 gives x << n; n < 0 gives x >> −n, filling with zeros.
- **ashift:** n ≥ 0 gives x << n, filling with zeros; n < 0 gives an
  arithmetic right shift by −n, filling with copies of x[31].
- **rot:** rotate left by n mod 32. A negative n rotates right.
- **or_lshift / or_ashift:** R[rn] = z | shift(x, n).
- **bclr / bset / btgl:**
  - for p ≤ 31: R[rn] = x & ~(1<<p), x | (1<<p), or x ^ (1<<p);
  - for 32 ≤ p ≤ 127: R[rn] = x ("no bits are cleared/set/toggled",
    TR B-70…B-72).
- **btst:** no register is written.
- **Field ops**, with f = x[len6−1:0]:
  - fdep: f << bit6, with every other bit 0 (TR B-74).
  - fdep_se: as fdep, then the bits above bit6 + len6 − 1 are copies of
    f[len6−1] (TR B-78).
  - or_fdep / or_fdep_se: R[rn] = z | the fdep / fdep_se value (TR B-76,
    B-80).
  - fext: (x >> bit6) & (2^len6 − 1), with the upper bits 0 (TR B-82).
  - fext_se: as fext, sign-extended from bit len6 − 1 (TR B-84).
- **Flags.** Shifter ops write only sz, sv and ss. Every ALU, multiplier and
  sticky flag is unchanged (UM 2-45; HV-shflags).
  - **ss = 0** for every in-scope op (only EXP sets it).
  - **sz:**
    - Rule: final 32-bit result == 0.
    - For OR forms, "result" is read as the final R[rn] (HYP, HV-orsz; the TR
      says "shifted result").
    - For btst: sz = 1 iff p > 31 or x[p] = 0.
  - **sv:**
    - lshift, ashift and their OR forms: sv = (n > 0), the per-op TR text
      B-65/B-67 (HYP, HV-shsv). The UM's "significant bits lost" reading is
      not adopted.
    - rot: 0.
    - Bit ops: sv = (p > 31).
    - Field ops in domain: 0.
- **Error order:** as DOMAIN_V8 §5 (fields → bad_register →
  bad_sequence → unsupported_state → condition → unsupported_number). A false
  condition skips the domain checks (DOMAIN_V8 precedent).

## 5. Status text encoding (v10)

- 22 bits, written as 6 hex digits.
- Bits 0–18 are as DOMAIN_V3; then bit 19 = sv, bit 20 = sz, bit 21 = ss.
- Runners print `st=%06x`.

## 6. Hardware checks

| ID | Check |
|---|---|
| HV-shsv | SV after LSHIFT 1 BY 1, LSHIFT 0 BY 1, ASHIFT 1 BY 1 |
| HV-shcount | counts and positions from Ry = 0x100, 0xFFFFFF00, 256, −1. **OBS 2026-12-28 (T3):** the whole signed 32-bit Ry (T3-S1, T3-B1) |
| HV-shfill | ASHIFT 0x80000000 BY −1/−32/−40, LSHIFT BY ±32/±40. **OBS (T3):** LSHIFT 0; ASHIFT left 0, right sign fill (T3-S1) |
| HV-rot | ROT BY 32, 33, −40. **OBS (T3):** n mod 32 (T3-S1) |
| HV-orsz | OR LSHIFT with a zero shifted value and Rn ≠ 0. **OBS (T3):** value Rn; flag part open |
| HV-bitneg | BSET/BTST BY −1: SV, SZ. **OBS (T3), values only:** Rx unchanged outside 0..31 (T3-B1); flags open |
| HV-fd | FDEP/FEXT with len6 = 0, len6 > 32, bit6 + len6 > 32, and y[31:12] ≠ 0. **OBS (T3):** T3-F1 |
| HV-dataex | Type 6 data8 with DATAEX ≠ sext(DATA[7]) |
| HV-shiftop | Type 6 SHIFTOP = OPCODE[7:2] |
| HV-shflags | ALU and multiplier flags preserved across shifter ops |
