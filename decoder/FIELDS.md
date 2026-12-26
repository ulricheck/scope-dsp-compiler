# Decoder field derivations (G1)

Every positive word in `cases.tsv` was assembled by hand from the manual
figures below, then written into the TSV. Nothing in the TSV was produced by
code that shares logic with `src/decode.cpp`. Bit numbers are 47 (MSB) to 0.

## Sources (DOC)

| Tag | File in ~/sharc-manuals | sha256 (manuals.sha256) | Revision |
|---|---|---|---|
| TR | `3789835185494138226006565L_book_tr.pdf` | `2395faeb5375f76c399404f8222e67f296c55b2a2ec732d4d0b3b353c0814c69` | ADSP-21065L SHARC DSP Technical Reference, Revision 2.0 (PDF metadata 2003-09-09) |
| UM | `37788354774923823818314265L_book_um.pdf` | `f13a96737084b79948098e7c474b278a860a76756df83486f83f1c35e4efb5ef` | ADSP-21065L SHARC DSP User's Manual, Revision 2.0 |

Hashes re-checked with `sha256sum` on 2026-12-26: both match. Page references
are given as printed page / PDF page (1-based). The TR maps A-n to PDF n+20,
B-n to PDF n+104, E-20 to PDF 270. The UM maps 2-n to PDF n+50 and 3-n to PDF
n+102.

| Ref | Location | What it fixes |
|---|---|---|
| D1 | TR p. A-32 / PDF 52, "Compute (Type 2)", figure "Type 2 Opcode" | bits 47-45 = `000`, bits 44-40 = `00001`, bits 37-33 = COND, bits 22-0 = COMPUTE; bits 39-38 and 32-23 are blank (checked visually on a 150 dpi render of the figure, not only from extracted text). Text: "If no condition is specified, COND is TRUE condition". |
| D2 | TR p. A-19 / PDF 39, "Opcode Notation" | "The processor ignores unspecified bits when it decodes the instruction, but reserves the bits for future use." |
| D3 | TR p. A-20 / PDF 40, Table A-5 "Opcode acronyms" | COND = condition codes 0-31; CU 00 = ALU, 01 = Multiplier, 10 = Shifter (11 is not listed). |
| D4 | UM p. 3-15 / PDF 117, Table 3-4 "Condition and loop termination codes" | Number 31 = TRUE, "always true (IF)". UM p. 3-12 / PDF 114: "The IF TRUE construct creates an unconditional instruction". |
| D5 | TR p. B-2 / PDF 106, "Single-Function Operations", compute field figure | bit 22 = `0`, bits 21-20 = CU, bits 19-12 = OPCODE (8 bits), bits 11-8 = RN, bits 7-4 = RX, bits 3-0 = RY. RN is the result, RX the x operand, RY the y operand. |
| D6 | TR p. B-51 / PDF 155, Table B-3 "Summary of multiplier operations" (cont'd) | `Fn = Fx*Fy` opcode `0011 0000` (0x30). Checked visually on a render. |
| D7 | TR p. B-62 / PDF 166, "Fn = Fx * Fy" | function (Fn gets Fx times Fy) and status flags MN, MV, MU, MI. |
| D8 | TR p. B-101 / PDF 205, "Parallel Multiplier & ALU (Floating-Point)" compute field; TR p. B-103 / PDF 207, Table B-10 | multifunction: bit 22 = `1`, bits 21-16 OPCODE, 15-12 FM, 11-8 FA, 7-6 FXM (F0-F3), 5-4 FYM (F4-F7), 3-2 FXA (F8-F11), 1-0 FYA (F12-F15); `Fm = F3-0 * F7-4, Fa = F11-8 + F15-12` = `011000`. |
| D9 | TR p. B-4 / PDF 108, Table B-2 "Floating-point ALU operations" | `Fn = Fx + Fy` = `1000 0001` (0x81). |
| D10 | TR p. B-50 / PDF 154, Table B-3 and p. B-52 / PDF 156, Table B-4 | `Rn = Rx*Ry mod2` = `01yx f00r`; (SSI) = y=1, x=1, f=0, r=0, so `0111 0000` (0x70). |
| D11 | TR p. B-3 / PDF 107, Table B-1 "Fixed-point ALU operations" | `Rn = ABS Rx` = `0011 0000`. This is the same opcode byte as Fn=Fx*Fy, but with CU=00. |
| D12 | TR p. A-30 / PDF 50, "Compute/dreg<->DM/dreg<->PM (Type 1)" | bits 47-45 = `001`: compute plus parallel DM and PM transfers. |
| D13 | TR p. A-77 / PDF 97, "Nop (Type 21)" | bits 47-40 = `000 00000`, with bit 39 = 0. |

## The one supported form

`Fn = Fx * Fy;` (equivalently `IF TRUE Fn = Fx * Fy;`), Type 2, single-function,
multiplier. Projection: `Instruction{Op::mul_f32, dst=n, lhs=x, rhs=y}`.

| Bits | Field | Required value | Source |
|---|---|---|---|
| 63-48 | outside the 48-bit word | 0, else `bad_word` | SPEC.md |
| 47-45 | instruction group | `000` | D1 |
| 44-40 | Type 2 code | `00001` | D1 |
| 39-38 | unspecified | `00` (lab policy, see U1) | D1, D2 |
| 37-33 | COND | `11111` = 31 = TRUE | D1, D4 |
| 32-23 | unspecified | all `0` (lab policy, see U1) | D1, D2 |
| 22 | single/multifunction | `0` | D5, D8 |
| 21-20 | CU | `01` (Multiplier) | D3, D5 |
| 19-12 | OPCODE | `0011 0000` | D6 |
| 11-8 | RN | n, 0-15 → dst | D5 |
| 7-4 | RX | x, 0-15 → lhs | D5 |
| 3-0 | RY | y, 0-15 → rhs | D5 |

Fixed part, worked by hand:

- bit 40 set (from `00001` in 44-40): 2^40 = `0x0100_0000_0000`
- COND 31 in bits 37-33: 31 × 2^33 = `0x003E_0000_0000`
- CU `01` in 21-20: 2^20 = `0x0000_0010_0000`
- OPCODE 0x30 in 19-12: 0x30 × 2^12 = `0x0000_0003_0000`
- sum: `0x013E_0013_0000`. Operands add n × 0x100 + x × 0x10 + y.

As bit groups, for F2 = F5 * F9:
`000 00001 00 11111 0000000000 | 0 01 00110000 0010 0101 1001`
= bits 47-24 `0000 0001 0011 1110 0000 0000`, bits 23-0 `0001 0011 0000 0010 0101 1001`
= `013e00` `130259`.

## Positive rows

| Word | Assembly | n (11-8) | x (7-4) | y (3-0) | Notes |
|---|---|---|---|---|---|
| `013e00130259` | F2 = F5 * F9 | 0010 | 0101 | 1001 | primary word A, all registers distinct |
| `013e00130c3e` | F12 = F3 * F14 | 1100 | 0011 | 1110 | primary word B; differs from A in all three fields |
| `013e0013001f` | F0 = F1 * F15 | 0000 | 0001 | 1111 | distinct; extremes 0 and 15 |
| `013e00130fe0` | F15 = F14 * F0 | 1111 | 1110 | 0000 | distinct; extremes |
| `013e00130786` | F7 = F8 * F6 | 0111 | 1000 | 0110 | distinct; lhs > rhs |
| `013e00130ad4` | F10 = F13 * F4 | 1010 | 1101 | 0100 | distinct |
| `013e0013044b` | F4 = F4 * F11 | 0100 | 0100 | 1011 | **ALIASING** dst == lhs |
| `013e00130611` | F6 = F1 * F1 | 0110 | 0001 | 0001 | **ALIASING** lhs == rhs (square) |
| `013e00130333` | F3 = F3 * F3 | 0011 | 0011 | 0011 | **ALIASING** all three equal |
| `013e00130bab` | F11 = F10 * F11 | 1011 | 1010 | 1011 | **ALIASING** dst == rhs |

The low 12 bits of each word are the three hex digits n, x, y. For example
F12 = F3 * F14 gives `c`, `3`, `e`, so `0x013E_0013_0000 + 0xC3E = 0x013E_0013_0C3E`.

Distinct-register rows (for the G2 main run): the first six. Aliasing rows
(test separately): the last four. They can be identified mechanically because
some of dst, lhs and rhs are equal.

## Negative rows (status `unsupported` unless noted)

| Word | What it is | Field that differs from the supported form | Source |
|---|---|---|---|
| `013e00081259` | F2 = F5 + F9 (documented float add) | CU = `00`, OPCODE = `1000 0001`: 2^40 + 31·2^33 + 0x81·2^12 + 0x259 | D9 |
| `013e00170259` | R2 = R5 * R9 (SSI) (documented fixed-point multiply) | OPCODE = `0111 0000` (0x170259 = 2^20 + 0x70·2^12 + 0x259) | D10 |
| `013e00030259` | CU=00 with opcode byte 0x30 = `Rn = ABS Rx` (fixed-point ALU; the RY nibble is filled but has no meaning here) | CU = `00` | D11 |
| `013e00230259` | CU = `10` (Shifter) with opcode byte 0x30 | CU | D3 |
| `013e00330259` | CU = `11`, a value not listed in Table A-5 | CU | D3 |
| `013e00131259` | multiplier opcode `0011 0001`, i.e. 0x30 with bit 12 flipped | OPCODE | D6 |
| `010000130259` | IF EQ F2 = F5 * F9 (conditional multiply) | COND = 0 (EQ) | D4 |
| `012000130259` | IF NE F2 = F5 * F9 | COND = 16 (NE): 16·2^33 = 0x20_0000_0000 | D4 |
| `013c00130259` | IF NOT BM F2 = F5 * F9 | COND = 30: 30·2^33 = 0x3C_0000_0000 | D4 |
| `013e00581999` | F1 = F2 * F5, F9 = F10 + F13 (multifunction multiply plus add) | bit 22 = 1; compute = 1·2^22 + 0x18·2^16 + 1·2^12 + 9·2^8 + 2·2^6 + 1·2^4 + 2·2^2 + 1 = 0x581999 (FXM=2 is F2, FYM=1 is F5, FXA=2 is F10, FYA=1 is F13) | D8 |
| `013e00530259` | A word that sets only bit 22 (the multifunction selector) in word A | bit 22 = 1, which turns bits 21-0 into the multifunction layout; the 6-bit OPCODE would be `010011`, which is not in Table B-10 | D5, D8 |
| `200000130259` | Type 1: compute F2 = F5 * F9 with parallel DM and PM transfers (all transfer fields zero) | bits 47-45 = `001`. The exact meaning of the zero transfer fields is not derived here, because any Type 1 word is out of scope | D12 |
| `017e00130259` | word A with unspecified bit 38 set | bits 39-38 ≠ 0 | D1, D2, U1 |
| `013f00130259` | word A with unspecified bit 32 set | bits 32-23 ≠ 0 | D1, D2, U1 |
| `013e00930259` | word A with unspecified bit 23 set | bits 32-23 ≠ 0 | D1, D2, U1 |
| `013e00000000` | Type 2, TRUE, compute field all zero (not Fn=Fx*Fy) | CU/OPCODE | D5 |
| `000000000000` | NOP (Type 21) | bits 44-40 | D13 |
| `ffffffffffff` | all ones | many fields | — |
| `0001013e00130259` | `bad_word`: word A with bit 48 set | above 48 bits | SPEC.md |
| `8000013e00130c3e` | `bad_word`: word B with bit 63 set | above 48 bits | SPEC.md |
| `0001000000000000` | `bad_word`: only bit 48 set | above 48 bits | SPEC.md |
| `ffffffffffffffff` | `bad_word`: all 64 bits set | above 48 bits | SPEC.md |

Operand-field variations: the ten positive rows give each register field values
including 0 and 15. `decoder.sweep` also decodes all 4096 combinations of
n, x and y.

## Status effects excluded from the projection

The logical `mul_f32` covers only the register result. The real instruction
also does the following, and none of it is modelled:

- ASTAT flags MN, MV, MU and MI are written by every Fn = Fx * Fy (TR p. B-62 /
  PDF 166; UM p. 2-34 / PDF 84, Table 2-8, ASTAT bits 6-9).
- Sticky flags MVS, MUS and MIS in STKY (UM p. 2-34 / PDF 84, Table 2-9, STKY bits 7-9;
  MOS is fixed-point only). An explicit ASTAT/STKY write in the same cycle
  takes precedence over the flag update (UM p. 2-34/2-35).
- Rounding mode: TRUNC (round to nearest or round toward zero) and
  RND32 (32-bit or 40-bit result) in MODE1 (UM p. 2-33 / PDF 83). With RND32=0 the
  multiplier reads full 40-bit register values and writes 40-bit extended
  results. With RND32=1 it zeroes the 8 LSBs of the inputs and of the result.
  The lab stores registers as 32-bit binary32. It does not represent the 40-bit
  register file or either mode.
  *Discrepancy, kept visible:* UM Table 2-2 (p. 2-15 / PDF 65) and TR Table E-6
  (p. E-20 / PDF 270) put TRUNC and RND32 at MODE1 bits 15 and 16, while UM Table 2-7
  (p. 2-32 / PDF 82) lists them as bits 0 and 1. This does not affect the
  decoder.
- IEEE deviations: there are no inexact flags. Denormal inputs are flushed to 0,
  and underflowed or denormal results are flushed to 0 with an underflow
  exception. NaN inputs return all-ones NaN (UM p. 2-4 / PDF 54). The SPEC
  restricted domain (normal operands, exact normal products) is chosen so these
  differences do not arise. Handling them is the machine lane's
  `unsupported_number` contract, not the decoder's job.
- Any floating-point exception interrupts enabled by those flags, and pipeline
  timing or cycle effects.

## Uncertainties and policy decisions

- **U1 (unspecified bits).** D2 says the processor *ignores* unspecified bits
  (bits 39-38 and 32-23 of Type 2). Real hardware would therefore probably
  execute, for example, `017e00130259` as F2 = F5 * F9. This lab decoder
  deliberately rejects such words as `unsupported` so it accepts only the
  canonical encoding that an assembler would emit. This is a conservative lab
  policy (HYP for the hardware behaviour, falsified by executing a non-zero
  reserved-bit word on hardware, which is out of scope). It is not a claim
  about the silicon.
- **U2 (UM Table 3-4 inconsistency).** The UM lists both LCE and NOT LCE as
  number 15 and says "16 through 30 are the compliments of numbers 0 through
  14". TRUE = 31 is stated explicitly and is also consistent with position
  32 of TR Table A-2 (p. A-13/A-14 / PDF 33/34, which gives no numbers). Only
  COND = 31 is accepted, so the code-15 ambiguity is irrelevant to this decoder.
- **U3.** The register-field to Fn/Fx/Fy mapping is a plain 4-bit index into
  R0-R15/F0-F15 (Table A-5 "RA, RM, RN, RS, RX, RY ... 0-15", TR p. A-22 /
  PDF 42). The single-function format places no register restrictions (unlike
  multifunction, Table B-9).
- No vendor binary, assembler or emulator was used to produce or check
  encodings. A second independent review of one encoding (for example a manual
  re-derivation of `013e00130c3e` by the coordinator or oracle lane) is still
  required by G2.
