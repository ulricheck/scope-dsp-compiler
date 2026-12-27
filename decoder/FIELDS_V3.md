# Decoder field derivations, contract v0.3 (G3b, D-019)

I composed every positive word in `cases_v3.tsv` by hand from the manual
figures cited below. I then re-checked them with a throwaway field composer
(Python, not committed, no code shared with `src/decode_v3.cpp`).

I did not read the following inputs:
- `research/g21k/fixtures/`;
- the tables in `research/g21k/*.md`;
- `experimental/llvm-sharc/`;
- `integration/kernels/gain.tsv`.

From `integration/kernels/V3-KERNELS.md` I read only the forms list.

Bits are numbered from 47 (MSB) to 0.

## Sources (DOC)

| Tag | File | sha256 | Revision |
|---|---|---|---|
| TR | `~/sharc-manuals/3789835185494138226006565L_book_tr.pdf` | `2395faeb5375f76c399404f8222e67f296c55b2a2ec732d4d0b3b353c0814c69` | ADSP-21065L Technical Reference Rev 2.0 |
| UM | `~/sharc-manuals/37788354774923823818314265L_book_um.pdf` | `f13a96737084b79948098e7c474b278a860a76756df83486f83f1c35e4efb5ef` | ADSP-21065L User's Manual Rev 2.0 |

Page mappings, given as printed page = PDF page:
- TR A-n = PDF n+20.
- TR B-n = PDF n+104.
- UM 3-n = PDF n+102.

I checked the Type 14, Type 17 and Type 21 layouts on page renders (`pdftoppm -r 80`). The Type 2, Type 8 and Type 15 layouts were already render-checked in G1 and G3 (FIELDS.md, FIELDS_V2.md).

| Ref | Location | What it fixes |
|---|---|---|
| F1 | TR A-32 / PDF 52, Type 2 | 47-45 `000`, 44-40 `00001`, 39-38 blank, 37-33 COND, 32-23 blank, 22-0 COMPUTE |
| F2 | TR A-19 / PDF 39 | the processor ignores unspecified bits. The lab requires them to be zero (D-004) |
| F3 | UM 3-13..3-15 / PDF 115-117, Table 3-4 | EQ = 0, LT = 1, LE = 2, NE = 16, GE = 17, GT = 18, TRUE = 31 |
| F4 | TR B-2 / PDF 106, single-function compute field | 22 = 0, 21-20 CU (00 ALU, 01 multiplier, 10 shifter), 19-12 OPCODE, 11-8 RN, 7-4 RX, 3-0 RY. "The x- and the y-operands are received from data registers RX and RY. The result operand is returned to data register RN." |
| F5 | TR B-3/B-4 / PDF 107/108, Table B-1 | `Rn = Rx + Ry` = `0000 0001`. Neighbours: `Rn = Rx - Ry` 0x02, `Rn = Rx + Ry + CI` 0x05, `COMP(Rx, Ry)` 0x0A, `Rn = PASS Rx` 0x21, `Rn = ABS Rx` 0x30 |
| F6 | TR B-4/B-5 / PDF 108/109, Table B-2 | `Fn = Fx + Fy` 0x81, `Fn = Fx - Fy` 0x82, `Fn = COMP(Fx, Fy)` 0x8A (sic, see U3), `Fn = PASS Fx` 0xA1. Neighbours: 0x89 (Fx+Fy)/2, 0x91 ABS(Fx+Fy), 0xA2 -Fx, 0xB0 ABS Fx, 0xE1 MIN |
| F7 | TR B-6 / PDF 110 `Rn = Rx + Ry`; B-26/B-27 / PDF 130/131 `Fn = Fx +/- Fy`; B-31 / PDF 135 `COMP(Fx, Fy)`; B-34 / PDF 138 `Fn = PASS Fx` | Function text. COMP uses only Fx and Fy and writes no register. PASS uses only Fx and Fn |
| F8 | TR B-50..B-52 / PDF 154-156, Tables B-3 and B-4 | `Fn = Fx*Fy` 0x30. `Rn = Rx*Ry (SSFR)` = `01yx f00r` with y = x = f = r = 1, giving 0x79 (as in G3) |
| F9 | TR A-19..A-23 / PDF 39-43, Table A-5 | G: 0 = DAG1 or Data Memory. DMD and PMD: 0 = Read, 1 = Write. B, A, J and CI as in G3 |
| F10 | TR A-26 / PDF 46, Table A-9 | UREG `0000 nnnn` = Rn (R0-R15) |
| F11 | TR A-63/A-64 / PDF 83/84, Type 14 | 47-45 `000`, 44-42 `100`, 41 G, 40 D, 39-32 UREG, 31-0 ADDR. No blank bits. "D Selects the access type (read or write)". DM addresses are 32 bits |
| F12 | TR A-65/A-66 / PDF 85/86, Type 15 | as in G3 (FIELDS_V2.md E9, E10) |
| F13 | TR A-69 / PDF 89, Type 17 | 47-45 `000`, 44-40 `01111`, 39-32 UREG, 31-0 DATA. No blank bits. "A write of 32-bit immediate data to a universal register" |
| F14 | TR A-45..A-47 / PDF 65-67, Type 8 | as in G3 (FIELDS_V2.md E12) |
| F15 | TR A-77 / PDF 97, Type 21 | 47-45 `000`, 44-40 `00000`, bit 39 `0`. Bits 38-0 are blank. TR A-78 / PDF 98: Type 22 IDLE is the same word with bit 39 = `1` |
| F16 | all `000` opcode figures in TR Appendix A | under 47-45 = `000`, bits 44-40 select: `00000` Type 21/22/23, `00001` Type 2, `00110` Type 8 direct, `01111` Type 17, `100xx` Type 14 (only Type 14 has 44-42 = `100`; Type 18 is `10100`, so 44-42 = `101`). `101` in 47-45 is only Type 15 |

## Compute forms (Type 2)

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 0001` | F1 |
| 39-38 | `00` blank | F1, F2 |
| 37-33 | COND ∈ {31 always, 0 eq, 16 ne, 1 lt, 17 ge, 2 le, 18 gt}. Every other code is unsupported | F3 |
| 32-23 | 0, blank | F1, F2 |
| 22 | `0` single-function. Multifunction is unsupported | F4 |
| 21-20, 19-12 | see the table below | F5, F6, F8 |
| 11-8, 7-4, 3-0 | RN, RX, RY | F4 |

| op | CU | OPCODE | RN | RX | RY | Fixed part with COND = TRUE |
|---|---|---|---|---|---|---|
| mul_f32 `Fn = Fx*Fy` | 01 | `0011 0000` | n | x | y | `013e00130000` |
| mul_ssfr `Rn = Rx*Ry (SSFR)` | 01 | `0111 1001` | n | x | y | `013e00179000` |
| add_f32 `Fn = Fx+Fy` | 00 | `1000 0001` | n | x | y | `013e00081000` |
| sub_f32 `Fn = Fx-Fy` | 00 | `1000 0010` | n | x | y | `013e00082000` |
| pass_f32 `Fn = PASS Fx` | 00 | `1010 0001` | n | x | **0** (unused) | `013e000a1000` |
| comp_f32 `COMP(Fx, Fy)` | 00 | `1000 1010` | **0** (unused) | x | y | `013e0008a000` |
| add_i32 `Rn = Rx+Ry` | 00 | `0000 0001` | n | x | y | `013e00001000` |

COND sits in bits 37-33, so bits 39-32 of the word are COND·2. The hex
digits at positions 4-5 of the word are therefore:
- `3e` TRUE;
- `00` EQ;
- `20` NE;
- `02` LT;
- `22` GE;
- `04` LE;
- `24` GT.

Worked example: IF GT F1 = F14*F2.
- 2^40 = `0x0100_0000_0000`.
- 18·2^33 = `0x0024_0000_0000`.
- CU 01: 2^20 = `0x10_0000`.
- 0x30·2^12 = `0x3_0000`.
- Operands 0x1e2.
- Sum: `0124001301e2`.

**Unused register fields.** The F4 figure defines RN, RX and RY for every single-function operation. Two of the operations ignore one of them:
- The syntax and function of `COMP(Fx, Fy)` (F7) have no Rn, and the op writes no register.
- `Fn = PASS Fx` (F7) has no Fy.

The TR does not mark these fields as unspecified, so F2 ("ignores unspecified bits") does not strictly apply to them. **Lab policy:** they must be zero, otherwise the word is unsupported. This extends D-004 and keeps the decoder injective. The contract requires those Instruction fields to be 0, so accepting non-zero values would map many words to one instruction. This is HYP about assembler output: assemblers emit 0 there. If an independent assembler emits non-zero bits in COMP's RN or PASS's RY, the policy has to be revisited (see U2). The negative rows are `013e0008a139`, `013e0008af39` and `013e0008a239` for COMP RN = 1, 15 and 2, and `013e000a16b1` and `013e000a16bf` for PASS RY = 1 and 15.

### Positive compute words

The table columns are rn, rx, ry; `-` marks an unused field.

| op | word | assembly | cond |
|---|---|---|---|
| mul_f32 | `013e00130a6d` | F10 = F6*F13 | always |
| mul_f32 | `0124001301e2` | IF GT F1 = F14*F2 | gt |
| mul_f32 | `010000130f09` | IF EQ F15 = F0*F9 | eq |
| mul_ssfr | `013e00179483` | R4 = R8*R3 (SSFR) | always |
| mul_ssfr | `010200179d2b` | IF LT R13 = R2*R11 (SSFR) | lt |
| mul_ssfr | `01200017900f` | IF NE R0 = R0*R15 (SSFR) | ne |
| add_f32 | `013e0008137c` | F3 = F7+F12 | always |
| add_f32 | `0122000810f1` | IF GE F0 = F15+F1 | ge |
| add_f32 | `010400081fff` | IF LE F15 = F15+F15 | le |
| add_f32 | `010000081948` | IF EQ F9 = F4+F8 | eq |
| sub_f32 | `013e0008251a` | F5 = F1-F10 | always |
| sub_f32 | `012000082cc0` | IF NE F12 = F12-F0 | ne |
| sub_f32 | `01240008203e` | IF GT F0 = F3-F14 | gt |
| sub_f32 | `010200082892` | IF LT F8 = F9-F2 | lt |
| pass_f32 | `013e000a16b0` | F6 = PASS F11 | always |
| pass_f32 | `0102000a10f0` | IF LT F0 = PASS F15 | lt |
| pass_f32 | `0122000a1f00` | IF GE F15 = PASS F0 | ge |
| pass_f32 | `0104000a1220` | IF LE F2 = PASS F2 | le |
| comp_f32 | `013e0008a039` | COMP(F3, F9) | always |
| comp_f32 | `01000008a0f0` | IF EQ COMP(F15, F0) | eq |
| comp_f32 | `01240008a00f` | IF GT COMP(F0, F15) | gt |
| comp_f32 | `01200008a077` | IF NE COMP(F7, F7) | ne |
| add_i32 | `013e00001123` | R1 = R2+R3 | always |
| add_i32 | `010400001f0e` | IF LE R15 = R0+R14 | le |
| add_i32 | `0124000010ff` | IF GT R0 = R15+R15 | gt |
| add_i32 | `012200001881` | IF GE R8 = R8+R1 | ge |

## Type 14: dm_load_abs `Rn = DM(<addr32>)`, dm_store_abs `DM(<addr32>) = Rn`

| Bits | Value | Source |
|---|---|---|
| 47-45 | `000` | F11 |
| 44-42 | `100` | F11 |
| 41 | G = 0 (DM). G = 1 (PM) is unsupported | F9, F11 |
| 40 | D: 0 = read → dm_load_abs, 1 = write → dm_store_abs (**U1**) | F9 (DMD), F11 |
| 39-32 | UREG `0000 nnnn` → rn. Every other code is unsupported | F10 |
| 31-0 | ADDR → imm | F11 |

There are no blank bits and no COND field. Bits 47-40 = `0001 0000` (`0x10`)
for a load and `0001 0001` (`0x11`) for a store. Word = `1D 0n AAAAAAAA`.

| word | assembly | rn imm |
|---|---|---|
| `10050000c010` | R5 = DM(0x0000c010) | 5 0000c010 |
| `1000ffffffff` | R0 = DM(0xffffffff) | 0 ffffffff |
| `100f80000000` | R15 = DM(0x80000000) | 15 80000000 |
| `100b00000000` | R11 = DM(0x00000000) | 11 00000000 |
| `11060000c011` | DM(0x0000c011) = R6 | 6 0000c011 |
| `110000000000` | DM(0x00000000) = R0 | 0 00000000 |
| `110ffffffffe` | DM(0xfffffffe) = R15 | 15 fffffffe |
| `110287654321` | DM(0x87654321) = R2 | 2 87654321 |

Negative rows:
- G = 1: `12050000c010` and `13060000c011`.
- Non-R uregs: I0 `10100000c010`, ASTAT `107c0000c010`, a store of M0 `11200000c010`, code 0xff `10ff00000000`, and a store of PC (0x63) `11630000c011`.

## Type 15: dm_load and dm_store

Unchanged from G3 (FIELDS_V2.md). The positive rows reuse G3 words: `a00380000001`, `ae0fffffffff`, `aa090000c000`, `a70680000000`, `af0ffffffffe`, `ad0100000040` and `a10000000000`.

## Type 17: load_imm `Rn = <data32>`

The layout is 47-40 = `0000 1111` (0x0f), 39-32 UREG = `0000 nnnn`, and 31-0 DATA → imm (F13, F10). There are no blank bits and no COND field.

| word | assembly |
|---|---|
| `0f0000000000` | R0 = 0x00000000 |
| `0f0fffffffff` | R15 = 0xffffffff |
| `0f073f800000` | R7 = 0x3f800000 (1.0f) |
| `0f0a80000001` | R10 = 0x80000001 |

Negative rows: I0 `0f1000000001`, ASTAT `0f7c00000000`, M15 `0f2f00000040`, PC `0f6300000000` and L7 `0f3700000000`.

## Type 8: jump

Unchanged from G3. COND must be TRUE: the 7-condition set applies only to compute ops (contract v0.3). The positive words are `063e04000000`, `063e04ffffff`, `063e04001234` and `063e04800000`. The negative rows are IF EQ `060004000100` and IF GT `062404000100`, plus the G3 variants (nondelayed, CALL, LA, CI, PC-relative, blank bits).

## Type 21: nop

**Bits that must be zero:**
- 47-45 = `000`, 44-40 = `00000` and 39 = `0` are fixed by the figure (F15).
- Bits 38-0 are blank, so the lab requires them to be zero (D-004).

The only accepted word is therefore `000000000000`. This is why NOP has 1 positive row, not 3.

Negative rows: bit 0 `000000000001`, bit 39 (Type 22 IDLE) `008000000000`, bit 38 `004000000000`, bit 32 `000100000000`, bit 31 `000080000000`, bit 23 `000000800000`.

## Other negatives in cases_v3.tsv

- **Other conditions on compute forms:** AC 3 `01060008137c`, AV 4 `01080008137c`, MV 5 `010a00130a6d`, MS 6 `010c00179483`, BM 14 `011c0008251a`, LCE/NOT LCE 15 `011e000a16b0`, NOT AC 19 `01260008a039`, NOT MS 22 `012c00001123`, NOT TF 29 `013a0008137c` and NOT BM 30 `013c00130a6d`.
- **Neighbouring opcodes:**
  - fixed versus float: `Rn = Rx-Ry` `013e0000251a` and `013e00002123`; `Rn = PASS Rx` `013e000216b0`; `COMP(Rx, Ry)` `013e0000a039`;
  - other float ALU opcodes: 0x89 `013e0008937c`, 0x91 `013e0009137c`, 0xA2 `013e000a26b0`, 0xB0 `013e000b06b0`, 0xE1 `013e000e137c`;
  - other fixed ALU opcodes: 0x05 `013e00005123`, and CU 00 with opcode 0x30 (ABS) `013e00030a6d`;
  - wrong CU: 0x01 or 0x81 with CU 01 (`013e00101123`, `013e0018137c`) or CU 10 (`013e0028137c`);
  - other multiplier forms: (SSF) 0x78 `013e00178483` and MRF = 0x7d `013e0017d483`.
- **Multifunction:** `013e0048137c` and `013e00530a6d`.
- **Type 2 blank bits:** `013f0008137c`, `01be0008137c`, `017e00001123`, `013e0088137c` and `013e00801123`.
- **Other types:**
  - Type 15 negatives: G = 1 `b00380000001`, ASTAT `a07c00000005`, store of I7 `a11700000005`;
  - Type 16 `900000000005`;
  - Type 1 `200000130259`;
  - Type 13 (`01110`) `0e0000000000` and Type 12 (`01101`) `0d0000000000`;
  - all ones `ffffffffffff`;
  - Type 2 with compute 0 `013e00000000`.
- **bad_word:** `0001000000000000`, `8000013e0008137c`, `0001000f00000000`, `ffffffffffffffff` and `0100a00380000001`.

## Single-bit neighbours (sweep note)

Some supported forms are one bit apart:
- add_f32 and add_i32 differ only in bit 19 (opcode `1000 0001` versus `0000 0001`).
- add_f32 and pass_f32 differ in bit 17 (`1010 0001`); the result is ok only when RY = 0.
- sub_f32 and comp_f32 differ in bit 15 (`1000 1010`); the result is ok only when RN = 0.
- Type 2 and Type 14 store differ in bit 44 (`00001` versus `10001`).
- NOP and a Type 14 load of R0 from DM(0) differ in bit 44.

`decoder.v3.sweep` checks these flips against the oracle and does not assume that they are rejected.

## Excluded effects

These are the machine and oracle lanes' concern under DOMAIN_V3.md:
- ASTAT/STKY effects of each op (F7): AZ, AU, AN, AV, AC, AS, AI, AF. COMP also shifts the ASTAT 24-31 compare history (CACC), which is not modelled.
- Float rounding modes (MODE1 TRUNC and RND32), denormal flushing and NaN results.
- ALU saturation (MODE1 ALUSAT) for `Rn = Rx + Ry`.
- The 40-bit register extension fields.
- The width of PM and DM accesses.
- Delay slots.

## Uncertainties

- **U1 (D polarity in Type 14, and as before in Type 15).** TR A-64 describes D only as "read or write", and D is not an entry in Table A-5. I take D = 0 = read (load) and D = 1 = write (store) from Table A-5 DMD/PMD, which is the same evidence as assumption A-7. DECISIONS D-018 records that g21k maps Type 15 D = 0 to load. For Type 14 there is no explicit TR statement. If an independent source shows the opposite, swap the two ops in `type14()` and the TSV rows. Mutation M7 shows the tests catch a swap.
- **U2 (unused register fields).** COMP's RN and PASS's RY must be zero as a lab policy, as described above. The TR neither calls them unspecified nor states their value.
- **U3 (TR Table B-2 wording).** Table B-2 lists "Fn = COMP(Fx, Fy)", while the detail page B-31 and Table B-1's fixed form give `COMP(Fx, Fy)` / `COMP(Rx, Ry)` with no destination. I follow B-31: no Fn is written. The opcode byte 0x8A is the same either way.
- **U4 (conditions).** Code 15's double use (LCE / NOT LCE) and the lost-overbar footnotes for LT/LE/GE/GT (DOMAIN_V3) affect evaluation only. The code numbers 1, 2, 17 and 18 are unambiguous in Table 3-4.
- **U5 (D-004 blank bits).** Type 2 bits 39-38 and 32-23, Type 8 bits 32-27 and 25, and Type 21 bits 38-0 must be zero. Hardware ignores them (F2). Types 14, 15 and 17 have no blank bits.
