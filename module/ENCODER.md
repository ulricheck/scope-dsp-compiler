# Encoder: contract v0.2 logical instruction to 48-bit word

`lab_module_encoder` (`include/lab_module/encoder.hpp`, `src/encoder.cpp`) and
the CLI `lab_module_encode`. Scope: the five v0.2 forms. Anything else is
rejected (`unsupported`, `bad_register`, `bad_field`). Nothing is approximated.

## 1. Sources

- TR = ADSP-21065L SHARC DSP Technical Reference, Rev 2.0, sha256 `2395faeb…`
  (manuals.sha256). The bit diagrams were read from pages rendered with
  `pdftoppm` at 200 dpi, not only from `pdftotext`.
- UM = ADSP-21065L SHARC DSP User's Manual, sha256 `f13a9673…`.
- `decoder/src` was **not** read or copied. The derivation below is this lane's own.

## 2. Field derivation (DOC)

Unspecified opcode bits are written as 0. TR p. A-19 ("Opcode Notation"): the
processor ignores them when it decodes, but they are reserved.

**Type 2, compute (TR p. A-32, PDF p. 52).** Bits 47:45 = `000`, 44:40 = `00001`,
39:38 blank, 37:33 COND, 32:23 blank, 22:0 COMPUTE.
- COND TRUE = 31 (UM Table 3-4, p. 3-14: "31 TRUE always true (IF)").
- Single-function compute field (TR p. B-2): bit 22 = 0, 21:20 CU, 19:12 OPCODE,
  11:8 RN, 7:4 RX, 3:0 RY. CU = 01 selects the multiplier (TR Table A-5 "CU", p. A-20).
- `Fn = Fx*Fy`: OPCODE `0011 0000` = 0x30 (TR Table B-3, p. B-51).
- `Rn = Rx*Ry mod2`: OPCODE `01yx f00r` (Table B-3, p. B-50). (SSFR) gives
  y = x = 1, f = 1, r = 1 (Table B-4, p. B-52: `_ _11 1_ _1`). The result is
  `0111 1001` = 0x79.

**Type 15, ureg ↔ DM(data32, Ia) (TR p. A-65/A-66, PDF p. 85/86).** Bits 47:45 = `101`,
44 G, 43:41 I, 40 D, 39:32 UREG, 31:0 DATA.
- G = 0 selects DAG1 / data memory (Table A-5 "G", p. A-21).
- UREG of R0..R15 is 0x00..0x0F (Table A-9, p. A-26, column 0000).
- D = 0 is read (`ureg = DM`) and D = 1 is write. Table A-5 defines DMD/PMD this
  way but does not list "D" itself. This is **ASSUMPTIONS A-7** (HYP). The g21k
  assembler agrees (tool evidence, D-018), and so do the coordinator's words.
- The function text says the I register is premodified by DATA and not updated.
  That is relevant to the machine, not to the encoding.

**Type 8, direct JUMP (TR p. A-46, PDF p. 66).** Bits 47:45 = `000`, 44:40 = `00110`,
39 B, 38 A, 37:33 COND, 32:27 blank, 26 J, 25 blank, 24 CI, 23:0 ADDR.
- B = 0 is jump, A = 0 is no loop abort, J = 1 is delayed, CI = 0 (Table A-5,
  pp. A-19..A-21). Only `(DB)` is in v0.2. A non-delayed jump is rejected.

## 3. Validation (TEST, this commit)

| check | class | result |
|---|---|---|
| (a) coordinator words: `integration/kernels/gain.tsv` (5) and the ok rows of `integration/review_cases.tsv` (3) | external validation | **8/8 agree** (`module.encoder.external`) |
| (c) historical asm21k output `research/g21k/fixtures/asm21k_words.tsv` (D-018). Rows that are exactly one of the five forms with numeric operands are parsed by this lane's own regexes | external validation (independent assembler) | **29/29 agree**: 14 mul_f32, 4 mul_ssfr, 6 dm_load, 3 dm_store, 2 jump. 239 rows are out of scope (`module.encoder.g21k`) |
| upstream `sharc_dis.py` (BSD-3, a Python port of MAME's disassembler tables) on encoder output: all 4096 combinations of each multiply form, 16×8×12 per dm form, 8 jump targets | external disassembler | **11,272/11,272** (`module.encoder.sharc_dis`; skipped unless `LAB_SNDPULSAR_DIR` is set) |
| (b) `lab::v2::decode(encode(x)) == x`: exhaustive multiplies, dm forms over every (rn, ireg) × 326 modifiers (walking bits plus 256 seeded with 21065), all 2²⁴ jump targets | **consistency only, not validation** | 16,868,864 instructions, 0 mismatches (`module.encoder.roundtrip`) |
| golden field-isolation words (each field toggled alone), computed by hand in the test | consistency (same reader of the TR) | pass |
| negative: out-of-range registers and fields, non-delayed jump, unused fields set, op values outside the enum | — | pass |

Mutation check (done by hand, not committed): flipping the D bit or changing COND makes 11 of the 21 module tests
fail, including all three external checks.

## 4. Limits

- MAME and sharc_dis do not print the multiplier R (rounding) bit. sharc_dis
  shows 0x79 as `(SSF)`. The `(SSFR)` r bit rests on TR Table B-4, on the
  coordinator's derivation and on asm21k (explicit `(SSFR)` rows: 4/4). g21k
  assembles an unadorned multiply as SSF (D-018). Rows without an explicit
  modifier are therefore excluded from (c).
- sharc_dis prints the mixed-sign modifiers with y first. That has no effect on
  SS forms and is noted only.
- The round trip proves only that the two lab readings of the TR agree.
