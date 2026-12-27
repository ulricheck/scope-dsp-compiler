# Decoder field derivations, contract v0.4 (G3c, D-022)

I composed every new positive word in `cases_v4.tsv` from the TR figures cited
below. Each row's `comment` column gives the bit-level working, one field per
group. I re-checked the words with a throwaway field composer (Python, not
committed, no code shared with `src/decode_v4.cpp`), and I re-derived seven words by hand
(examples below).

Inputs I did not read: `integration/kernels/V4-KERNELS.md`, `research/g21k/`,
`experimental/llvm-sharc/` and the other lanes' folders.

Bits are numbered from 47 (MSB) to 0. The sources, hashes and page mapping are
the same as in FIELDS_V3.md: TR sha256 `2395faeb…4c69`, TR A-n = PDF n+20, TR
B-n = PDF n+104. I checked the TR figures for B-98, B-101 and B-104 on page
renders (`pdftoppm -r 110`), not only in the extracted text.

| Ref | Location | What it fixes |
|---|---|---|
| G1 | TR A-46 / PDF 66, Type 8 direct | 47-45 `000`, 44-40 `00110`, 39 B, 38 A, 37-33 COND, 32-27 blank, 26 J, 25 blank, 24 CI, 23-0 ADDR |
| G2 | TR A-47 / PDF 67, Type 8 PC-relative | the same layout with 44-40 `00111` and RELADDR. Excluded (DOMAIN_V4) |
| G3 | TR A-45 / PDF 65 | (DB) gives a delayed branch, otherwise the branch is nondelayed. LA and CI are modifiers. "For calls, A and CI are ignored" (A-47) |
| G4 | TR Table A-5 (A-19..A-23) | B: 0 jump, 1 call. **J: 0 nondelayed, 1 delayed.** A and CI: 1 activates |
| G5 | UM Table 3-4 (3-13..3-15) | EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31 (as F3 in v0.3) |
| G6 | TR B-94 / PDF 198 | three multifunction kinds, each with its own 23-bit compute field layout. The four inputs each come from their own set of four registers |
| G7 | TR B-95 / PDF 199, Figure B-4 | multiplier X from R0-R3, multiplier Y from R4-R7, ALU X from R8-R11, ALU Y from R12-R15 |
| G8 | TR B-98 / PDF 202, Dual Add/Subtract (float) | 22 `0`, 21-20 `00`, 19-16 `1111`, 15-12 FS, 11-8 FA, 7-4 FX, 3-0 FY. "the sum in Fa and the difference in Fs" |
| G9 | TR B-96 / PDF 200, Dual Add/Subtract (fixed) | 19-16 `0111`. Excluded |
| G10 | TR B-100 / B-101 / PDF 204-205, Parallel Multiplier & ALU | 22 `1`, 21-16 OPCODE, 15-12 FM (RM), 11-8 FA (RA), 7-6 FXM, 5-4 FYM, 3-2 FXA, 1-0 FYA. Table B-9 gives the banks. "The result operands can be returned to any registers within the Register File" |
| G11 | TR B-102 / B-103 / PDF 206-207, Table B-10 | `Fm = F3-0 * F7-4, Fa = F11-8 + F15-12` = `011000`; `... Fa = F11-8 - F15-12` = `011001`. Others: FLOAT `011010`, FIX `011011`, ABS `011101`, MAX `011110`, MIN `011111`, and fixed point `000100`-`010110` (SSFR, MRF, average). `011100` is not listed |
| G12 | TR B-104 / B-105 / PDF 208-209, Parallel Multiplier and Dual Add/Subtract | fixed point: 22 `1`, 21-20 `10`. Float: 22 `1`, 21-20 `11`, 19-16 FS, 15-12 FM, 11-8 FA, 7-6 FXM, 5-4 FYM, 3-2 FXA, 1-0 FYA. Table B-11 gives the banks |
| G13 | TR B-3..B-5, Tables B-1 and B-2 | no single-function ALU opcode starts with `1111` or `0111`. The dual add/subtract field (22 `0`, CU `00`, 19-16 `1111`) therefore does not collide with a v0.3 form |
| G14 | TR A-32, Type 2 | the compute field (22-0) of an `IF COND compute` word. This is the only container accepted for the new forms. Type 1 (dual move) and Types 3-7 (compute with a move) are excluded (DOMAIN_V4) |

## Type 8: jump (v0.4)

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 0110` | G1 |
| 39 B | `0` (jump). 1 = CALL is unsupported | G1, G4 |
| 38 A | `0`. (LA) is unsupported | G1, G4 |
| 37-33 COND | ∈ {31, 0, 16, 1, 17, 2, 18}. Any other code is unsupported | G5 |
| 32-27 | `000000` blank (D-004) | G1 |
| 26 J | 1 gives `delayed = true` (DB); 0 gives `delayed = false` | G4 |
| 25 | `0` blank (D-004) | G1 |
| 24 CI | `0`. (CI) is unsupported | G1, G4 |
| 23-0 | ADDR → `imm` | G1 |

`cond` is the decoded condition; rn, rx, ry, ireg, ra, rs, rxa and rya are 0.
The v0.3 accepted words (TRUE, J = 1) decode the same as before. Three v0.3
negative rows are now positive: `060004000100` (IF EQ, DB), `062404000100` (IF
GT, DB) and `063e00000100` (TRUE, nondelayed).

Hand example, `IF GE JUMP 0x100 (DB)`: 47-40 = `00000110` gives `06`; B = A = 0;
COND 17 = `10001` sets bits 37 and 33, giving 39-32 = `0010 0010` = `22`; 32-27 = 0;
J = 1 sets bit 26, giving 31-24 = `0000 0100` = `04`; ADDR = `000100`. The word is `062204000100`.
For `IF LT JUMP 0x7fffff` (nondelayed): COND 1 sets bit 33, giving `02`; J = 0 gives `00`; the word is
`0602007fffff`.

## Type 2 with a float multifunction compute field

The outer word is unchanged from v0.3 (FIELDS_V3.md): 47-40 `00000001`, 39-38
blank, 37-33 COND (the v0.4 set), 32-23 blank. All 23 compute bits are
defined by the figures, so the compute field has no unspecified bits.

| op | 22 | 21-20 | 19-16 | 15-12 | 11-8 | 7-6 | 5-4 | 3-2 | 1-0 |
|---|---|---|---|---|---|---|---|---|---|
| mf_mul_add | 1 | `01` | `1000` | FM → rn | FA → ra | FXM → rx = k | FYM → ry = 4+k | FXA → rxa = 8+k | FYA → rya = 12+k |
| mf_mul_sub | 1 | `01` | `1001` | FM → rn | FA → ra | as above | | | |
| mf_mul_addsub | 1 | `11` | FS → rs | FM → rn | FA → ra | as above | | | |
| addsub_f32 | 0 | `00` | `1111` | FS → rs | FA → ra | FX → rxa (7-4, all 16) | | FY → rya (3-0, all 16) | |

For mf_mul_add and mf_mul_sub, bits 21-16 form the 6-bit OPCODE of Table B-10
(`011000` and `011001`).

Unused fields: for mf_mul_add and mf_mul_sub, rs = 0; for addsub_f32, rn = rx
= ry = 0. For all four, ireg = imm = 0 and delayed = false. The register numbers
are full R-file indices (contract_v4.hpp), never the 2-bit bank codes.

**Distinct destinations (contract):** the decoder returns unsupported if rn = ra
(mf_mul_add, mf_mul_sub), if ra = rs (addsub_f32), or if any two of rn, ra and rs
are equal (mf_mul_addsub). A destination may equal a source.

Hand examples:
- `013e0058291b`: COND TRUE. The compute field is `0x58291b` = `1 011000 0010
  1001 00 01 10 11`. That gives F2 = F0 * F5 and F9 = F10 + F15 (mf_mul_add, rn 2, rx 0, ry 5,
  ra 9, rxa 10, rya 15).
- `0124007f0800`: 39-32 = `0x24` gives COND `10010` = GT. The compute field is `0x7f0800` = `1 11
  1111 0000 1000 00 00 00 00`. That gives F0 = F0 * F4, F8 = F8 + F12 and F15 = F8 - F12
  (mf_mul_addsub, rn 0, ra 8, rs 15).
- `013e000f2134`: the compute field is `0x0f2134` = `0 00 1111 0010 0001 0011 0100`. That gives F1 = F3
  + F4 and F2 = F3 - F4 (addsub_f32, ra 1, rs 2, rxa 3, rya 4).
- `013e00591e1b`: `1 011001 0001 1110 00 01 10 11` gives F1 = F0 * F5 and F14 = F10 -
  F15 (mf_mul_sub).

## Positive coverage in cases_v4.tsv

- mf_mul_add 6, mf_mul_sub 6, mf_mul_addsub 7 and addsub_f32 7 rows.
  - Each multifunction op uses every bank index 0-3 in each of FXM, FYM, FXA and FYA, through rotations (0,1,2,3), (1,2,3,0), (2,3,0,1) and (3,0,1,2), plus all-0 and all-3 rows.
  - Destinations cover 0-15 and include destination = source.
  - addsub_f32 uses Fx and Fy from 0 to 15, including Fx = Fy.
- Every condition appears on the new compute forms.
- Jump: 14 new rows (7 conditions × delayed/nondelayed, with addresses 0x10-0xffffff) and 3 rows that changed from v0.3 (unsupported → ok).
- All 126 other v0.3 rows are carried over unchanged as regression rows (50 ok including the 4 jump rows, 71 unsupported, 5 bad_word), with comment `v0.3 regression | …`.

## Negatives (new in cases_v4.tsv)

- **Coincident destinations:**
  - mf_mul_add: FM = FA, `013e0058551b` and `010000589955`. The second also has FA = Fxa.
  - mf_mul_sub: `013e0059551b` and `010000599955`.
  - mf_mul_addsub: FS = FA `013e0075251b`, FS = FM `013e0072291b`, FS = FA `013e0079291b`, FM = FA `013e0072991b`, all three `013e0076661b`.
  - addsub_f32: `013e000f1134` and `013e000fff34`.
- **Fixed-point multifunction:**
  - Table B-10 opcodes `000100`, `000101`, `000110` (average), `001000`, `001010`, `001100`, `010000`, `010101`, `010110`;
  - mul + dual add/subtract with 21-20 = `10`: `013e0065291b`;
  - fixed dual add/subtract `0111`: `013e00072134`.
- **Other float multifunction:** FLOAT `011010`, FIX `011011`, ABS `011101`, MAX `011110`, MIN `011111`. Opcodes not in the table: `011100`, `000000`, `001111`.
- **Near misses of dual add/subtract:**
  - 19-16 = `1110` (`013e000e2134`, opcode 0xE2) and `1011` (`013e000b2134`, 0xB2);
  - CU 01 or CU 10 with 19-16 = `1111` (`013e001f2134`, `013e002f2134`).
- **Conditions outside the set** on the new forms: codes 3, 15, 19, 30, 4 and 20.
- **Blank bits on the new forms:** bit 38, bit 23, bit 32 and bit 39.
- **Multifunction with a data move:** group `001` (Type 1) `20000058291b`, `011` (Types 4/5) `60000058291b`, `010` (Type 3) `4000000f2134`.
- **Jumps:**
  - CALL (DB) `06be04000200`, CALL `06be00000200`, IF EQ CALL `068000000200`;
  - (DB,LA) `067e04000200`, IF NE (LA) `066000000200`;
  - (DB,CI) `063e05000200`, (CI) `063e01000200`, CALL+A+CI `06fe05000200`;
  - PC-relative `073e04000002`, `073e00000002`, IF GT `072400fffffe`;
  - Type 9 indirect `043e04000000` and `053e00000000`;
  - conditions 3, 14, 15, 19, 30 and 8;
  - blank bit 25 `063e06000200`, bit 27 `060008000200`, bit 32 `062304000200`.

## Tests

- `decoder.v4.valid`: every ok row against the decoder and the test's independent mask/value oracle, plus the v0.3 rule. The coverage checks fail the test if:
  - any new op has fewer than 5 rows;
  - any multifunction bank index 0-3 is missing in any bank field;
  - any condition is missing on the new compute forms;
  - any (condition, delayed) jump pair is missing.
- `decoder.v4.invalid`: every error row (decoder, oracle and v0.3 rule), and bits 48-63 set on every positive word.
- `decoder.v4.sweep`:
  - single-bit flips;
  - all 2^23 compute fields under IF TRUE and IF GT, with the exact accepted count checked (2,088,960);
  - all 32 CONDs for every conditional form;
  - all 2^16 Type 8 combinations of B, A, J, CI, COND, bit 25 and bits 32-27;
  - PC-relative and Type 9 variants;
  - all 256 values of bits 47-40 under each base;
  - the Type 2 blank bits on the new forms;
  - 2,000,000 random words (seed 0x21065).
- `decoder.v4.v3_equiv`: wherever `lab::v3::decode` accepts a word, `lab::v4::decode` must return the identical instruction. Where v3 rejects and v4 accepts, the result must be a new op or a new jump variant. It checks:
  - the TSV words;
  - every 7th single-function compute field under all 32 CONDs;
  - 2,000,000 random words (seed 0x30004).
- `decoder/tests/mutants_v4.py` (manual, rebuilds per mutant): 37 mutants of `decode_v4.cpp`, all killed (see HANDOFF.md).

## Excluded effects

Not decoder concerns (DOMAIN_V4):
- flags and the OR rule for dual results;
- read-before-write;
- the delay slot and suppression rules for jumps;
- MODE1 rounding;
- the 40-bit extensions.

## Uncertainties

- **U1 (bank code → register).** Table B-9 / B-11 and Figure B-4 give each bank as a set ("R3-R0", "R7-R4", …) and the syntax as `F3-0 * F7-4`. The TR prints no code table that maps the 2-bit field to a register. I take code k to mean base + k (FXM k → Fk, FYM k → F(4+k), FXA k → F(8+k), FYA k → F(12+k)). The contract (contract_v4.hpp, Fxm → 0-3 etc.) states this mapping too, but it is DOC-implied, not DOC-explicit. The asm21k words are the external check. If they show another mapping, only the four `ins.r* =` lines in `type2_mf()` change.
- **U2 (Table B-10 typos).** "FIX F11-8 by R15-122" reads as R15-12, and opcode `011100` is missing. Both are irrelevant because both opcodes are rejected.
- **U3 (no float average).** Table B-10 lists no float average. All fixed-point average opcodes are rejected.
- **U4 (D-004).** The new compute fields have no blank bits. The Type 2 and Type 8 blank bits must be zero, as in v0.3.
- No ambiguity was found that would block a supported form. CALL, LA, CI and PC-relative are excluded by the contract, not by doubt about their encoding.
