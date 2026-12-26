# Coordinator independent encoding review (G2)

Derived by the coordinator from the manuals alone, before reading the decoder
lane's FIELDS.md or code. Machine-checked by `integration.review`, which decodes
`integration/review_cases.tsv` with lab_decoder and requires agreement with this
derivation and with any overlapping row of decoder/cases.tsv.

## Sources (DOC)

| Ref | File | SHA-256 | Revision |
|---|---|---|---|
| TR | 3789835185494138226006565L_book_tr.pdf | 2395faeb…814c69 | ADSP-21065L SHARC DSP Technical Reference, Rev 2.0, July 2003, 82-001903-01 |
| UM | 37788354774923823818314265L_book_um.pdf | f13a9673…b5ef | ADSP-21065L SHARC DSP User's Manual |

Hashes verified with `(cd ~/sharc-manuals && sha256sum -c ~/projects/sharc-lab/manuals.sha256)`.

| Fact | Citation |
|---|---|
| Compute (Type 2) `IF COND compute;` opcode: bits 47:45 = `000`, 44:40 = `00001`, 39:38 blank, 37:33 = COND, 32:23 blank, 22:0 = COMPUTE. If no condition is specified COND is TRUE. | TR p. A-32 (PDF p. 52), "Type 2 Opcode" figure (checked visually on the rendered page, not only in pdftotext output) |
| COND is a 5-bit status condition code, 0–31 | TR pp. A-19–A-20 (PDF pp. 39–40), Table A-5 "Opcode acronyms" (COND row on the continuation page) |
| TRUE = 31 (always true, IF); EQ = 0; NOT BM = 30 | UM p. 3-14/3-15 (PDF p. 117), Table 3-4 "Condition and loop termination codes" |
| Single-function compute field: bit 22 = `0`, 21:20 = CU, 19:12 = OPCODE, 11:8 = RN, 7:4 = RX, 3:0 = RY. CU: 00 ALU, 01 Multiplier, 10 Shifter | TR p. B-2 (PDF p. 106), "Single-Function Operations"; also TR Table A-5 (CU) |
| Multiplier `Fn = Fx*Fy` OPCODE = `0011 0000` | TR p. B-50 (PDF p. 155), Table B-3 "Summary of multiplier operations" |
| ALU `Fn = Fx + Fy` OPCODE = `1000 0001` | TR p. B-4 (PDF p. 108), Table B-2 (floating-point ALU summary) |
| Parallel multiplier/ALU multifunction forms have compute bit 22 = 1, 6-bit opcode e.g. `000100` = `Rm=R3-0*R7-4 (SSFR), Ra=R11-8+R15-12` | TR p. B-94 (layout) and p. B-102 (PDF p. 206), Table B-10 |
| `Fn = Fx*Fy` status effects: MN, MV, MU, MI (not projected by the lab contract) | TR p. B-62 (PDF p. 166) |

## Derivation

`F2 = F3 * F4;` (no condition → COND = TRUE = 31)

```
47:45 000  44:40 00001        -> bits 47:40 = 0000 0001        = 0x01 << 40
39:38 00   37:33 11111 (31)   -> 31 << 33                       = 0x3e_0000_0000
32:23 0
22    0    (single function)
21:20 01   (multiplier)       -> 1 << 20                        = 0x10_0000
19:12 0011 0000               -> 0x30 << 12                     = 0x03_0000
11:8  RN=2  7:4 RX=3  3:0 RY=4                                  = 0x234
word = 0x0100_0000_0000 + 0x3e_0000_0000 + 0x13_0234 = 0x013e00130234
```

| Word | Meaning | Expected |
|---|---|---|
| 013e00130234 | F2 = F3*F4 | ok dst 2 lhs 3 rhs 4 |
| 013e00130d7b | F13 = F7*F11 | ok 13 7 11 |
| 013e00130fff | F15 = F15*F15 (aliasing) | ok 15 15 15 |
| 010000130234 | IF EQ F2 = F3*F4 (COND 0) | unsupported (conditional) |
| 013c00130234 | IF NOT BM F2 = F3*F4 (COND 30) | unsupported (conditional) |
| 013e00081234 | F2 = F3+F4 (ALU, opcode 0x81) | unsupported (different computation) |
| 013e00440000 | multifunction parallel multiply/ALU, Table B-10 opcode 000100, all register fields 0 | unsupported (multifunction) |
| 0001013e00130234 | F2 = F3*F4 with bit 48 set | bad_word |

Policy note (lab decision, not ISA fact): the figure leaves bits 39:38 and 32:23
blank. Correction after cross-check with the decoder lane: TR p. A-19 (PDF p. 39),
"Opcode Notation", states "The processor ignores unspecified bits when it decodes
the instruction, but reserves the bits for future use." (DOC). My first draft
wrongly said the TR is silent. Therefore real hardware probably executes e.g.
`017e00130259` (bit 38 set) as a multiply (HYP; falsify only with an authorized
hardware trace). The lab decoder deliberately rejects such words as
`unsupported` (accepts only the canonical, assembler-emitted encoding). This is a
known, intentional discrepancy between lab projection and processor, recorded in
DECISIONS.md D-004; it is not part of the review table above.

## Result

See STATUS.md G2 entry for the `integration.review` result against the merged
decoder.
