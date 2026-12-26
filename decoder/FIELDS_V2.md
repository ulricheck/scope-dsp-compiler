# Decoder field derivations, contract v0.2 (G3)

Every positive word in `cases_v2.tsv` was assembled by hand from the manual
figures below. Nothing in the TSV comes from code that shares logic with
`src/decode_v2.cpp`. The `integration/kernels/` words and
`integration/review_cases.tsv` were not read before this file and the TSV were
committed. Register and address values were chosen independently of any
kernel. Bit numbers run from 47 (MSB) to 0.

## Sources (DOC)

| Tag | File in ~/sharc-manuals | sha256 | Revision |
|---|---|---|---|
| TR | `3789835185494138226006565L_book_tr.pdf` | `2395faeb5375f76c399404f8222e67f296c55b2a2ec732d4d0b3b353c0814c69` | ADSP-21065L SHARC DSP Technical Reference, Rev 2.0 |
| UM | `37788354774923823818314265L_book_um.pdf` | `f13a96737084b79948098e7c474b278a860a76756df83486f83f1c35e4efb5ef` | ADSP-21065L SHARC DSP User's Manual, Rev 2.0 |

Both hashes were re-checked with `sha256sum` on 2026-12-26. Page references
are given as printed page / PDF page. TR A-n is PDF n+20 and TR B-n is PDF
n+104. The bit layouts of Type 8 (PDF 66, 67), Type 15 (PDF 86) and Table B-4
(PDF 156) were checked on `pdftoppm -r 90..110` renders, not only in the
extracted text.

| Ref | Location | What it fixes |
|---|---|---|
| E1 | TR A-32 / PDF 52, Type 2 opcode (G1 FIELDS.md D1) | 47-45 `000`, 44-40 `00001`, 39-38 blank, 37-33 COND, 32-23 blank, 22-0 COMPUTE |
| E2 | TR A-19 / PDF 39, "Opcode Notation" | the processor ignores unspecified bits (lab policy D-004: they must be zero) |
| E3 | TR A-19..A-23 / PDF 39-43, Table A-5 | B: 0 = Jump, 1 = Call. A: 0 = do not pop loop/PC stacks. CI: 0 = do not clear the current interrupt. CU: 01 = Multiplier. G: 0 = DAG1 or Data Memory, 1 = DAG2 or Program Memory. J: 0 = nondelayed, 1 = Delayed. DMD and PMD (memory access direction): 0 = Read, 1 = Write. UREG: "see Universal Register Codes" |
| E4 | UM 3-15 / PDF 117, Table 3-4 | COND 31 = TRUE (G1 D4) |
| E5 | TR B-2 / PDF 106, single-function compute field | 22 = 0, 21-20 CU, 19-12 OPCODE, 11-8 RN, 7-4 RX, 3-0 RY |
| E6 | TR B-50/B-51 / PDF 154/155, Table B-3 and footnote 1 | `Rn = Rx*Ry mod2` = `01yx f00r`; `MRF = Rx*Ry` `01yx f10r`; `MRB = Rx*Ry` `01yx f11r`; `Rn = MRF+Rx*Ry` `10yx f00r`; `Rn = MRF-Rx*Ry` `11yx f00r`; `Fn = Fx*Fy` `0011 0000`. y/x = 1 signed, f = 1 fractional, r = 1 rounded |
| E7 | TR B-52 / PDF 156, Table B-4 | (SSFR) = `_ _11 1_ _1`, so with `01yx f00r` the opcode is `0111 1001` = 0x79 |
| E8 | TR B-54 / PDF 158, "Rn = Rx * Ry mod2" | function and flags MN, MV, MU, MI. The extension field of Rn is set to 0 |
| E9 | TR A-65 / PDF 85, "Ureg<->DM\|PM (indirect addressing) (Type 15)" | syntax `ureg = DM(<data32>, Ia)` and `DM(<data32>, Ia) = ureg`. I is premodified by the immediate and not updated. The ureg may not be from the same DAG as Ia |
| E10 | TR A-66 / PDF 86, Type 15 opcode | 47-45 `101`, 44 G, 43-41 I, 40 D, 39-32 UREG (8 bits), 31-24 DATA upper 8, 23-0 DATA lower 24. **No blank bits and no COND field** |
| E11 | TR A-26 / PDF 46, Table A-9 "Map 1, universal register codes" | bits 7-4 = `0000` with bits 3-0 = n gives Rn (R0-R15). `0001` = I0-I15, `0010` = M, `0011` = L, `0100` = B, `0110` = FADDR/DADDR/PC/PCSTK/..., `0111` = USTAT1/2, IRPTL, MODE2, MODE1, ASTAT (0x7C), IMASK, STKY, IMASKP |
| E12 | TR A-45..A-47 / PDF 65-67, "Direct Jump\|Call (Type 8)" | direct opcode: 47-45 `000`, 44-40 `00110`, 39 B, 38 A, 37-33 COND, 32-27 blank, 26 J, 25 blank, 24 CI, 23-0 ADDR. The PC-relative form has 44-40 `00111` and 23-0 RELADDR |
| E13 | TR A-63 / PDF 83 (Type 14 direct: 47-45 `000`, 44-42 `100`); TR A-67 / PDF 87 (Type 16: 47-45 `100`, 44 `1`) | neighbours used for negative rows |
| E14 | TR text, all opcode figures | `101` in bits 47-45 occurs only in Type 15 (searched all Type figures in TR Appendix A) |

## Form 1: mul_f32 `Fn = Fx*Fy`

Unchanged from G1 (FIELDS.md). Fixed bits 47-12 = `0x013e00130`, and the
operands are RN/RX/RY in bits 11-0. Positive rows `013e00130259` (2,5,9),
`013e00130c3e` (12,3,14), `013e0013001f` (0,1,15) and `013e00130fe0` (15,14,0)
are G1 words, re-derived in FIELDS.md.

## Form 2: mul_ssfr `Rn = Rx*Ry (SSFR)`

| Bits | Field | Value | Source |
|---|---|---|---|
| 47-45 | group | `000` | E1 |
| 44-40 | Type 2 | `00001` | E1 |
| 39-38 | blank | `00` (D-004) | E1, E2 |
| 37-33 | COND | `11111` TRUE | E1, E4 |
| 32-23 | blank | 0 (D-004) | E1, E2 |
| 22 | single function | `0` | E5 |
| 21-20 | CU | `01` multiplier | E3, E5 |
| 19-12 | OPCODE | `0111 1001`: `01` Rn = Rx*Ry, y=1 (S), x=1 (S), f=1 (F), `00` Rn destination, r=1 (R) | E6, E7 |
| 11-8 / 7-4 / 3-0 | RN / RX / RY | 0-15 | E5 |

Fixed part, by hand: 2^40 = `0x0100_0000_0000`, plus 31·2^33 = `0x003E_0000_0000`,
plus 2^20 = `0x0000_0010_0000`, plus 0x79·2^12 = `0x0000_0007_9000`, gives
`0x013E_0017_9000`. Operands add n·0x100 + x·0x10 + y.

| Word | Assembly | n x y | Note |
|---|---|---|---|
| `013e00179259` | R2 = R5*R9 (SSFR) | 2 5 9 | bits 23-0 `0001 0111 1001 0010 0101 1001` |
| `013e001790f1` | R0 = R15*R1 (SSFR) | 0 15 1 | rn 0, rx 15 |
| `013e00179f0e` | R15 = R0*R14 (SSFR) | 15 0 14 | rn 15, rx 0 |
| `013e00179b3c` | R11 = R3*R12 (SSFR) | 11 3 12 | distinct |
| `013e00179777` | R7 = R7*R7 (SSFR) | 7 7 7 | aliasing (all equal) |

Blank bits per form: 39-38 and 32-23.

## Forms 3 and 4: dm_load `Rn = DM(<data32>, Ia)`, dm_store `DM(<data32>, Ia) = Rn`

| Bits | Field | Value | Source |
|---|---|---|---|
| 47-45 | Type 15 | `101` | E10, E14 |
| 44 | G | `0` = data memory (G=1 = PM → unsupported) | E3, E10 |
| 43-41 | I | Ia, 0-7 → `ireg`. With G = 0 the I register is a DAG1 register, I0-I7 | E3 (DMI 0-7 for DAG1), E10 |
| 40 | D | `0` = read → dm_load, `1` = write → dm_store (**see U1**) | E3 (DMD), E10 |
| 39-32 | UREG | `0000 nnnn` = Rn → `rn`. Every other code (I, M, L, B, PC..., USTAT, MODE, ASTAT, STKY, undefined) → unsupported | E11 |
| 31-0 | DATA | 32-bit immediate modifier → `imm` | E9, E10 |

Register restriction (E9): the ureg may not be in the same DAG as Ia. R0-R15
are register file locations, not DAG registers, so the restriction never
applies to a supported word. Words with ureg I/M/L/B are rejected anyway.
Type 15 has **no blank bits** and **no condition field** (E10). There is
therefore no D-004 check and no conditional version of this form.

Fixed part: `101` in 47-45 = `0xA000_0000_0000`. Then I·2^41, D·2^40, n·2^32, DATA.

| Word | Assembly | rn ireg imm | Derivation (47-32 = `101 G III D UUUUUUUU`) |
|---|---|---|---|
| `a00000000000` | R0 = DM(0x00000000, I0) | 0 0 00000000 | `101 0 000 0 00000000` = 0xa000 |
| `ae0fffffffff` | R15 = DM(0xffffffff, I7) | 15 7 ffffffff | `101 0 111 0 00001111` = 0xae0f |
| `a00380000001` | R3 = DM(0x80000001, I0) | 3 0 80000001 | `101 0 000 0 00000011` = 0xa003, imm high bit set |
| `aa090000c000` | R9 = DM(0x0000c000, I5) | 9 5 0000c000 | `101 0 101 0 00001001` = 0xaa09 |
| `a40c12345678` | R12 = DM(0x12345678, I2) | 12 2 12345678 | `101 0 010 0 00001100` = 0xa40c |
| `a10000000000` | DM(0x00000000, I0) = R0 | 0 0 00000000 | `101 0 000 1 00000000` = 0xa100 |
| `af0ffffffffe` | DM(0xfffffffe, I7) = R15 | 15 7 fffffffe | `101 0 111 1 00001111` = 0xaf0f |
| `a70680000000` | DM(0x80000000, I3) = R6 | 6 3 80000000 | `101 0 011 1 00000110` = 0xa706 |
| `ad0100000040` | DM(0x00000040, I6) = R1 | 1 6 00000040 | `101 0 110 1 00000001` = 0xad01 |
| `a30adeadbeef` | DM(0xdeadbeef, I1) = R10 | 10 1 deadbeef | `101 0 001 1 00001010` = 0xa30a |

## Form 5: jump `JUMP <addr24> (DB)`

| Bits | Field | Value | Source |
|---|---|---|---|
| 47-45 | group | `000` | E12 |
| 44-40 | Type 8 direct | `00110` (`00111` = PC-relative → unsupported) | E12 |
| 39 | B | `0` jump (1 = CALL → unsupported) | E3, E12 |
| 38 | A | `0` (LA → unsupported) | E3, E12 |
| 37-33 | COND | `11111` TRUE | E4, E12 |
| 32-27 | blank | 0 (D-004) | E2, E12 |
| 26 | J | `1` delayed (0 = nondelayed → unsupported) | E3, E12 |
| 25 | blank | 0 (D-004) | E2, E12 |
| 24 | CI | `0` (CI → unsupported) | E3, E12 |
| 23-0 | ADDR | 24-bit absolute address → `imm`, `delayed = true` | E12 |

Fixed part: `00110`·2^40 = `0x0600_0000_0000`, plus 31·2^33 = `0x003E_0000_0000`,
plus 2^26 = `0x0000_0400_0000`, gives `0x063E_0400_0000`. ADDR adds directly.

| Word | Assembly | imm |
|---|---|---|
| `063e04000000` | JUMP 0x000000 (DB) | 00000000 |
| `063e04ffffff` | JUMP 0xffffff (DB) | 00ffffff |
| `063e0400a5c3` | JUMP 0x00a5c3 (DB) | 0000a5c3 |
| `063e04800000` | JUMP 0x800000 (DB) | 00800000 |

Blank bits per form: 32-27 and 25.

## Negative rows (status `unsupported` unless noted)

All words are hand-computed from the layouts above. Base for the Type 2 rows: R2/R5/R9 (`...259`).

- **Other mod2 variants of `Rn = Rx*Ry`** (E6, E7): opcode `01yx f00r` for each of the 15 other (y,x,f,r).
  These are 0x40, 0x41, 0x48, 0x49, 0x50, 0x51, 0x58, 0x59, 0x60, 0x61, 0x68, 0x69, 0x70 (SSI), 0x71 and 0x78 (SSF).
  The words are `013e001{op}259`, from `013e00140259` to `013e00178259`. The four f=0, r=1 codes (0x41, 0x51, 0x61, 0x71) are not listed in Table B-4.
- **Other multiplier destinations and operations** (E6): `013e0017d059` MRF = R5*R0 (SSFR) (0x7d), `013e0017f059` MRB = (0x7f),
  `013e001b9259` R2 = MRF + R5*R9 (SSFR) (0xb9), `013e001f9259` R2 = MRF - R5*R9 (SSFR) (0xf9).
- **CU and multifunction**: the 0x79 byte with CU 00 (`013e00079259`), CU 10 (`013e00279259`) or CU 11 (`013e00379259`); bit 22 set (`013e00579259`).
- **Conditional multiplies** (E4): IF EQ (COND 0) `010000179259`, IF NE (16) `012000179259`, IF NOT BM (30) `013c00179259`,
  and for mul_f32 `010000130259` and `012000130259`.
- **Type 2 blank bits**: bit 38 `017e00179259`, bit 39 `01be00179259`, bit 32 `013f00179259`, bit 23 `013e00979259`;
  for mul_f32, bit 38 `017e00130259` and bit 23 `013e00930259`.
- **Type 15 with G = PM**: `b00380000001` (load form) and `b10000000000` (store form).
- **Type 15 with a ureg that is not R0-R15** (E11): I0 `a01000000005`, M0 `a02000000005`, L3 `a03300000005`, B0 `a04000000005`,
  USTAT1 `a07000000005`, ASTAT `a07c00000005`, a store of ASTAT `a17c00000005`, code 0x80 (Map 2 range, not Table A-9)
  `a08000000005`, code 0xff `a0ff00000005`, and a store of I7 `a11700000005`.
  The I0 and I7 rows also violate the same-DAG restriction (E9).
- **Neighbour types** (E13): Type 14 R3 = DM(0x80000001) direct `100380000001`; Type 16 `900000000005`.
- **Jump variants** (E3, E12), all with ADDR 0x000100:
  - nondelayed JUMP `063e00000100`;
  - CALL (DB) `06be04000100` and CALL `06be00000100`;
  - JUMP (DB, LA) `067e04000100` and JUMP (LA) `067e00000100`;
  - JUMP (DB, CI) `063e05000100` and JUMP (CI) `063e01000100`;
  - LA+CI+DB `067e05000100`.
- **Conditional jumps**: IF EQ `060004000100`, IF NE `062004000100`, IF NOT BM `063c04000100`.
- **PC-relative**: JUMP (PC, 0x100) (DB) `073e04000100` and JUMP (PC, 0) (DB) `073e04000000`.
- **Jump blank bits**: bit 32 `063f04000100`, bit 31 `063e84000100`, bit 27 `063e0c000100`, bit 25 `063e06000100`.
- **Other**: NOP-like `000000000000`, all ones `ffffffffffff`, Type 2 compute 0 `013e00000000`.
- **`bad_word`**: `0001a00380000001`, `8000063e04000000`, `0001013e00179259`, `0001000000000000`, `ffffffffffffffff`.

## Effects excluded from the projection (machine/oracle lanes, DOMAIN_V2.md)

- **mul_ssfr**:
  - MN, MV, MU and MI in ASTAT, and the sticky bits (E8);
  - the 80-bit product and MR, which an Rn destination does not write (E8: "either in ... Rn or one of the MR");
  - the 40-bit extension field set to 0 (E8);
  - rounding details (DOMAIN_V2.md).
- **mul_f32**: as in G1 FIELDS.md.
- **dm_load/dm_store**:
  - the 40-bit memory word width and 48-bit PX paths;
  - the DAG modulo or circular addressing that applies when L ≠ 0 (DOMAIN_V2.md: `unsupported_state`);
  - wait states and bus conflicts;
  - the effect latency of loads.
- **jump**:
  - pipeline timing;
  - the semantics of the two delay slots and their restrictions (machine lane);
  - the interaction with loops and interrupts (A and CI are rejected).

## Uncertainties

- **U1 (Type 15 D polarity): the main open point.** TR A-66 says only "D Selects the access type (read or write)". The single-letter acronym D is **not** in Table A-5. The only direction definitions in Table A-5 are DMD and PMD ("Memory access direction 0 Read, 1 Write"). Type 1 describes DMD and PMD with the same words, "Select the access types (read or write)", and Type 10 calls its direction bit D. The decoder adopts D = 0 → read (ureg = DM(...), dm_load) and D = 1 → write (DM(...) = ureg, dm_store), on the basis of Table A-5 DMD. The evidence class is DOC by analogy, not an explicit statement for Type 15. Falsifier: any vendor-assembled Type 15 word, or an independent oracle (for example the coordinator's MAME cross-check), giving the opposite polarity. If that happens, swap the two ops in `type15()` and the `cases_v2.tsv` rows. The bit layout stays the same. Mutation M3 confirms the tests catch a swap.
- **U2 (G for the I field).** With G = 0, Table A-5 G says "DAG1 or Data Memory", and DMI lists 0-7 for DAG1. Field I is therefore read as I0-I7. G = 1 (PM, I8-I15 per PMI) is unsupported.
- **U3 (unspecified bits).** As in D-004, hardware probably ignores the blank bits (Type 2: 39-38 and 32-23; Type 8: 32-27 and 25), while the lab rejects words with them set. Type 15 has no blank bits.
- **U4 (code 15 of Table 3-4).** Irrelevant, as in G1: only COND 31 is accepted.
- No vendor assembler, emulator or kernel word was used to produce or check any encoding.
