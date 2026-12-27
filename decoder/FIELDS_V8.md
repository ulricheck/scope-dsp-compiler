# Decoder field derivations, contract v0.8 (G3g, D-027)

v0.8 adds 22 single-function ALU computes (compute field CU = 00). They can
stand alone in Type 2 with `IF c`, or be the `cop` of a Type 9 PC-relative or
Type 11 RTS branch-with-compute word. All other fields are as in FIELDS_V7.md
and the earlier field notes.

`lab::v8::decode` calls `lab::v7::decode` first. If v7 accepts the word, the
v7 result is returned (converted to v0.8 types), so every v0.7-valid word
decodes identically by construction. If v7 rejects a word with top byte
`00000001` (Type 2), `00001001` (Type 9 PC-relative) or `00001010` (Type 11
RTS), `decode_v8.cpp` examines it again. It accepts the word only when the
compute field is one of the opcodes below and every other field obeys the
v0.6 rules for that type. Those are the blank bits (D-004), the COND set,
A = CI = 0 (Type 9), LR = 0 (Type 11) and the ELSE rules of DOMAIN_V6 §2.

I composed every new word in `cases_v8.tsv` from the TR tables and figures
below using a throwaway Python field composer. It lives in scratch only, is not
committed and shares no code with `src/decode_v8.cpp`. Each row's `comment`
column holds the bit-level working and the TR page. I did not read
`integration/kernels/V8-KERNELS.md`, the g21k v8 outputs, `research/g21k/`,
`experimental/` or the other lanes' folders. So the bit positions are not
cross-checked against the g21k corpus. DOMAIN_V8 §1 asks for that check, and
the coordinator does it against asm21k.

Sources: TR Rev 2.0, sha256 `2395faeb…4c69`. TR page B-n is PDF page n+104. I
checked Tables B-1 and B-2 on page renders of B-3, B-4 and B-5 (PDF 107-109,
`pdftoppm -r 80`), not only in the extracted text. The extracted text agrees
with the renders on every opcode.

| Ref | Location | What it fixes |
|---|---|---|
| M1 | TR B-2 (PDF 106), single-function compute field figure | 22 `0`, 21-20 CU, 19-12 OPCODE (8 bits), 11-8 RN, 7-4 RX, 3-0 RY. CU = 00 is ALU |
| M2 | TR B-3 (PDF 107), Table B-1 (render) | fixed-point opcodes, first part |
| M3 | TR B-4 (PDF 108), Table B-1 cont. and Table B-2 (render) | AND, OR, XOR, NOT, MIN, MAX, CLIP; float opcodes, first part |
| M4 | TR B-5 (PDF 109), Table B-2 cont. (render) | RND … CLIP Fx BY Fy, including FIX, TRUNC, FLOAT, MIN and MAX |
| M5 | TR A-32, Type 2 figure (FIELDS_V3) | 47-40 `00000001`, 39-38 blank, 37-33 COND, 32-23 blank, 22-0 COMPUTE |
| M6 | TR A-50 / A-56, Types 9 and 11 (FIELDS_V6) | COMPUTE 22-0 is the same compute field as in Type 2 |
| M7 | UM Table 3-4 (pp. 3-13..3-15) | COND codes EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31 |

## Opcode table (compute field 19-12, CU 21-20 = 00, bit 22 = 0)

The detail page is where the operation is described. Its header and the
syntax match the table row, and its text names the operand registers.

| op | Syntax (TR) | OPCODE | Table page | Detail page | Fields used | Must be 0 |
|---|---|---|---|---|---|---|
| sub_i32 | `Rn = Rx – Ry` | `0000 0010` | B-3 | B-7 | RN RX RY | |
| add_ci_i32 | `Rn = Rx + Ry + CI` | `0000 0101` | B-3 | B-8 | RN RX RY | |
| sub_ci_i32 | `Rn = Rx – Ry + CI – 1` | `0000 0110` | B-3 | B-9 | RN RX RY | |
| comp_i32 | `COMP(Rx, Ry)` | `0000 1010` | B-3 | B-11 | RX RY | RN |
| pass_i32 | `Rn = PASS Rx` | `0010 0001` | B-3 | B-18 | RN RX | RY |
| and_i32 | `Rn = Rx AND Ry` | `0100 0000` | B-4 | B-19 | RN RX RY | |
| or_i32 | `Rn = Rx OR Ry` | `0100 0001` | B-4 | B-20 | RN RX RY | |
| xor_i32 | `Rn = Rx XOR Ry` | `0100 0010` | B-4 | B-21 | RN RX RY | |
| not_i32 | `Rn = NOT Rx` | `0100 0011` | B-4 | B-22 | RN RX | RY |
| min_i32 | `Rn = MIN(Rx, Ry)` | `0110 0001` | B-4 | B-23 | RN RX RY | |
| max_i32 | `Rn = MAX(Rx, Ry)` | `0110 0010` | B-4 | B-24 | RN RX RY | |
| clip_i32 | `Rn = CLIP Rx BY Ry` | `0110 0011` | B-4 | B-25 | RN RX RY | |
| neg_f32 | `Fn = –Fx` | `1010 0010` | B-4 | B-32 | RN RX | RY |
| abs_f32 | `Fn = ABS Fx` | `1011 0000` | B-4 | B-33 | RN RX | RY |
| **min_f32** | `Fn = MIN(Fx, Fy)` | **`1110 0001`** | B-5 | B-47 | RN RX RY | |
| **max_f32** | `FN = MAX(Fx, Fy)` (sic, capital N) | **`1110 0010`** | B-5 | B-48 | RN RX RY | |
| fix_f32 | `Rn = FIX Fx` | `1100 1001` | B-5 | B-39 | RN RX | RY |
| fix_by_f32 | `Rn = FIX Fx BY Ry` | `1101 1001` | B-5 | B-39 | RN RX RY (scale) | |
| trunc_f32 | `Rn = TRUNC Fx` | `1100 1101` | B-5 | B-39 | RN RX | RY |
| trunc_by_f32 | `Rn = TRUNC Fx BY Ry` | `1101 1101` | B-5 | B-39 | RN RX RY (scale) | |
| float_i32 | `Fn = FLOAT Rx` | `1100 1010` | B-5 | B-41 | RN RX | RY |
| float_by_i32 | `Fn = FLOAT Rx BY Ry` | `1101 1010` | B-5 | B-41 | RN RX RY (scale) | |

All 20 opcodes that DOMAIN_V8 §1 lists agree with the TR. min_f32 and max_f32
were left to the decoder lane. TR Table B-2 (cont.), p. B-5, gives
`Fn = MIN(Fx, Fy)` = `1110 0001` and `FN = MAX(Fx, Fy)` = `1110 0010`. Their
neighbours are `Fn = Fx COPYSIGN Fy` = `1110 0000` and `Fn = CLIP Fx BY Fy` =
`1110 0011`, and both stay unsupported. The pattern matches the fixed-point
MIN/MAX/CLIP opcodes `0110 0001/0010/0011` with bit 19 set. FIX/TRUNC/FLOAT
follow the same rule: the BY form is the plain form with bit 16 set.

Field mapping, from the TR detail texts. In `FIX Fx BY Ry` and `FLOAT Rx BY Ry`
the operand is in RX (7-4) and the scale in RY (3-0), as the syntax order and
the compute field figure M1 give. B-39 and B-41 say "the scaling factor (Ry)".
COMP has no result register, so RN is unused. B-11 says COMP "compares the
fixed-point field in register Rx with the fixed-point field in register Ry"
and sets only flags.

### Hand examples (checked against the composer)

| Word | Text | Working |
|---|---|---|
| `013e000e137c` | `F3 = MIN(F7, F12)` | 47-40 `00000001`, COND `11111` → 0x3e at 39-32, 32-23 zero, 22 `0`, CU `00`, OPC `1110 0001`, RN `0011`, RX `0111`, RY `1100` → field `0e137c` |
| `013e000e2134` | `F1 = MAX(F3, F4)` | OPC `1110 0010` → field `0e2134`. This was a v0.4 negative ("19-16 = 1110"). It is ok in v0.8 |
| `013e0000a039` | `COMP(R3, R9)` | OPC `0000 1010`, RN `0000` → field `00a039` |
| `013e000216b0` | `R6 = PASS R11` | OPC `0010 0001`, RY `0000` → field `0216b0` |
| `013e000da083` | `F0 = FLOAT R8 BY R3` | OPC `1101 1010`, RN `0000`, RX `1000` (operand), RY `0011` (scale) → field `0da083` |

## Still unsupported (DOMAIN_V8 §1), with TR opcodes

| Syntax | OPCODE | Page |
|---|---|---|
| `Rn = (Rx + Ry)/2` | `0000 1001` | B-3 |
| `Rn = Rx + CI`, `Rn = Rx + CI – 1` | `0010 0101`, `0010 0110` | B-3 |
| `Rn = Rx + 1`, `Rn = Rx – 1` | `0010 1001`, `0010 1010` | B-3 |
| `Rn = –Rx` | `0010 0010` | B-3 |
| `Rn = ABS Rx` | `0011 0000` | B-3 |
| `Fn = ABS (Fx + Fy)`, `Fn = ABS (Fx – Fy)` | `1001 0001`, `1001 0010` | B-4 |
| `Fn = (Fx + Fy)/2` | `1000 1001` | B-4 |
| `Fn = RND Fx` | `1010 0101` | B-5 |
| `Fn = SCALB Fx BY Ry` | `1011 1101` | B-5 |
| `Rn = MANT Fx`, `Rn = LOGB Fx` | `1010 1101`, `1100 0001` | B-5 |
| `Fn = RECIPS Fx`, `Fn = RSQRTS Fx` | `1100 0100`, `1100 0101` | B-5 |
| `Fn = Fx COPYSIGN Fy` | `1110 0000` | B-5 |
| `Fn = CLIP Fx BY Fy` | `1110 0011` | B-5 |
| shifter (CU = 10), any CU = 11 | — | B-2 |

`v8_alu` lists only the 22 v0.8 opcodes, and every other OPCODE falls through to
`lab::v7::decode`. That decoder accepts the five v0.3 ALU opcodes and the v0.4
dual add/subtract field (19-16 `1111`, TR B-98) and rejects everything else. The
new ops are also not accepted in a multifunction field (bit 22 = 1) or under
CU 01/10/11.

## Unused register fields (U2, as in FIELDS_V3)

COMP's RN and RY of the seven one-operand forms (PASS, NOT, –Fx, ABS Fx, FIX,
TRUNC, FLOAT) must be zero, otherwise the word is `unsupported`. The same holds
when the op is a cop. This is the lab policy of FIELDS_V3 U2: the TR neither
calls these fields unspecified nor states their value.

## Rows in cases_v8.tsv

There are 1650 rows: 980 new and 670 v0.7 regression rows. Of the new rows,
374 are ok, 598 unsupported and 8 bad_word.

- **ok, standalone:** every op under all 7 conditions, with rotating registers
  so every field takes all 16 values. For every op there are also all-zero
  registers, all-15 registers, RN 15 with RX 0, and RN = RX aliasing.
- **ok, cop:** for every op, RTS / JUMP (PC) / CALL (PC) with TRUE and no
  ELSE, and with a condition and ELSE. RELADDR6 and J vary.
- **unsupported:**
  - every other CU = 00 OPCODE (0x00-0xEF, minus the 5 v0.3 and 22 v0.8 ones),
    with RN/RX/RY = 1/2/3;
  - each still-unsupported named opcode under a condition, as an RTS cop, as
    a JUMP/CALL (PC) cop and as an ELSE cop;
  - non-zero unused fields, standalone and as a cop;
  - the new opcodes under CU 01/10/11 and with bit 22 = 1;
  - COND codes outside the set, standalone and as a cop with and without ELSE;
  - each Type 2 blank bit (39, 38, 32…23);
  - ELSE with TRUE, and a condition without ELSE;
  - Type 9 A / CI / bit 23, and Type 11 LR / 23 / 39-38 / 32-27, with a new cop;
  - Type 9 indirect (`00001000`), `00001011` and `00000010` with a new compute
    field.
- **v0.7 regression:** all 670 cases_v7.tsv rows, with the comment prefixed
  `v0.7 regression |`. Nine former negatives are now ok and marked
  `v0.7 unsupported, v0.8 ok`. Earlier lanes used them as "different
  computation" or "opcode not in scope" rows: `Rn = Rx – Ry` (twice), PASS Rx,
  COMP(Rx, Ry), –Fx, ABS Fx, Rx + Ry + CI, MIN(Fx, Fy) and MAX(Fx, Fy).

## Uncertainties

- **U1:** not cross-checked against the g21k corpus, by the lane independence
  rule. The TR tables are the only source. Text and renders agree.
- **U2:** unused-field policy as in FIELDS_V3 U2 (HYP about assembler output).
  If asm21k emits a non-zero RY for `Rn = PASS Rx` or similar, the policy needs
  revisiting.
- **U3:** the TR prints `FN = MAX(Fx, Fy)` with a capital N on p. B-5. I read
  this as a typo. It does not affect the encoding.
- No ambiguous ISA encoding blocked a v0.8 form.
