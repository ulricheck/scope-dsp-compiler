# Lab encoder: bit fields, sources and assembler decisions

Every field below was taken from the ADSP-21065L SHARC Technical Reference (TR) instruction pages
in `~/sharc-manuals` and checked against the page renders as well as the extracted text. Condition
codes come from the User's Manual (UM). PDF page = A-page + 20 and B-page + 104. The
`research/g21k/fixtures` asm21k tables were used afterwards as the acceptance corpus. No field was
changed to fit them. They agree with the TR fields on every accepted row (see HANDOFF.md).
`decoder/` was not read.

Word = 48 bits. Bit 47 is the MSB. Fields not listed are 0.

## Instruction types

| lab op | TR type, page | bits |
|---|---|---|
| compute ops (Type 2) | Type 2, p. A-32 | 47-40 = `000 00001`, COND 37-33, COMPUTE 22-0 |
| `jump` / `call` | Type 8, p. A-46 | 47-40 = `000 00110`, B 39 (1 = CALL), A 38 = 0, COND 37-33, J 26 (1 = DB), CI 24 = 0, ADDR 23-0 |
| `jump_pc` / `call_pc` | Type 8, p. A-47 | 47-40 = `000 00111`, as above with RELADDR 23-0 (two's complement) |
| `jump_pc6` / `call_pc6` | Type 9, p. A-50 | 47-40 = `000 01001`, B 39, A 38 = 0, COND 37-33, RELADDR 32-27 (6 bits), J 26, E 25 (ELSE), CI 24 = 0, COMPUTE 22-0 |
| `rts` | Type 11, p. A-56 | 47-40 = `000 01010`, COND 37-33, J 26, E 25, LR 24 = 0, COMPUTE 22-0 |
| `do_lce` | Type 12, p. A-58 | 47-40 = `000 01100`, DATA 39-24 (LCNTR value), RELADDR 23-0 |
| `do_lce_r` | Type 12, p. A-59 | 47-40 = `000 01101`, UREG 39-32 (R0-R15 = 0x00-0x0F), RELADDR 23-0 |
| `dm_load_abs` / `dm_store_abs` | Type 14, p. A-63 | 47-42 = `000 100`, G 41 = 0 (DM), D 40 (0 read, 1 write), UREG 39-32, ADDR 31-0 |
| `dm_load` / `dm_store` | Type 15, p. A-66 | 47-45 = `101`, G 44 = 0, I 43-41, D 40, UREG 39-32, DATA 31-0 |
| `load_imm` | Type 17, p. A-69 | 47-40 = `000 01111`, UREG 39-32, DATA 31-0 |
| `nop` | Type 21, p. A-77 | all 0 |

D and G come from TR Table A-5 (p. A-20). The UREG codes for R0-R15 are 0x00-0x0F (TR Table A-9, p. A-26).
F and R name the same universal register, so `F1 = DM(...)` and `R1 = DM(...)` give the same word.

COND (UM Table 3-4, pp. 3-13 to 3-15; the TR condition names are on pp. A-13/A-14): EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18,
TRUE 31.

## COMPUTE field (bits 22-0)

Single function, TR p. B-2: bit 22 = 0, CU 21-20 (00 ALU, 01 multiplier), OPCODE 19-12, RN 11-8,
RX 7-4, RY 3-0. COMP leaves RN = 0. One-operand ops leave RY = 0.

| lab op | text | CU | OPCODE | source |
|---|---|---|---|---|
| add_i32 | Rn = Rx + Ry | 0 | 0x01 | Table B-1, p. B-3 |
| sub_i32 | Rn = Rx - Ry | 0 | 0x02 | B-3 |
| add_ci_i32 | Rn = Rx + Ry + CI | 0 | 0x05 | B-3 |
| sub_ci_i32 | Rn = Rx - Ry + CI - 1 | 0 | 0x06 | B-3 |
| comp_i32 | COMP(Rx, Ry) | 0 | 0x0A | B-3 |
| pass_i32 | Rn = PASS Rx | 0 | 0x21 | B-3 |
| and/or/xor_i32 | Rn = Rx AND/OR/XOR Ry | 0 | 0x40/0x41/0x42 | B-4 |
| not_i32 | Rn = NOT Rx | 0 | 0x43 | B-4 |
| min/max/clip_i32 | Rn = MIN(Rx, Ry), MAX(...), CLIP Rx BY Ry | 0 | 0x61/0x62/0x63 | B-4 |
| add_f32 / sub_f32 | Fn = Fx + Fy / - Fy | 0 | 0x81/0x82 | Table B-2, p. B-4 |
| comp_f32 | COMP(Fx, Fy) | 0 | 0x8A | B-4 |
| pass_f32 / neg_f32 | Fn = PASS Fx / -Fx | 0 | 0xA1/0xA2 | B-4 |
| abs_f32 | Fn = ABS Fx | 0 | 0xB0 | B-4 |
| fix_f32 / trunc_f32 | Rn = FIX/TRUNC Fx | 0 | 0xC9/0xCD | B-5 |
| float_i32 | Fn = FLOAT Rx | 0 | 0xCA | B-5 |
| fix_by / trunc_by / float_by | ... BY Ry | 0 | 0xD9/0xDD/0xDA | B-5 |
| min_f32 / max_f32 | Fn = MIN/MAX(Fx, Fy) | 0 | 0xE1/0xE2 | B-5 |
| mul_f32 | Fn = Fx * Fy | 1 | 0x30 | Table B-3 p. B-50, p. B-51 |
| mul_ssfr | Rn = Rx * Ry (SSFR) | 1 | 0x79 | Table B-3 `01yx f00r`, y = x = 1, f = 0, r = 1; Table B-4 |

Multifunction:

| lab op | page | bits 22-0 |
|---|---|---|
| addsub_f32 | p. B-98 | `0 00 1111`, FS 15-12, FA 11-8, FX 7-4, FY 3-0 |
| mf_mul_add / mf_mul_sub | p. B-101, Table B-10 p. B-103 | bit 22 = 1, OPCODE 21-16 = 011000 (+) / 011001 (-), FM 15-12, FA 11-8, FXM 7-6, FYM 5-4, FXA 3-2, FYA 1-0 |
| mf_mul_addsub | p. B-104 | `1 11`, FS 19-16, FM 15-12, FA 11-8, FXM 7-6, FYM 5-4, FXA 3-2, FYA 1-0 |

The 2-bit operand fields select F0-F3 (FXM), F4-F7 (FYM), F8-F11 (FXA) and F12-F15 (FYA) (TR
Table B-9 p. B-101, Table B-11 p. B-105). The encoder rejects registers outside those banks
(`bad_bank`) and `ra == rs` (`bad_overlap`). `rn == ra` and `rn == rs` are accepted (DOMAIN_V5 s.2).

## Encoder domain (`lab_assembler::encode`)

- Every field that an op does not use must hold its default value. Otherwise the encoder returns
  `bad_field`, or `bad_cop`, `bad_else` or `bad_cond` for those fields. The used fields per op are
  the ones listed in `include/lab/contract_v8.hpp`.
- Registers > 15 give `bad_register`, and `ireg` > 7 does too. `jump`, `call`, `*_pc` and DO
  `imm` must be < 2^24. `jump_pc6` and `call_pc6` `imm` must be < 64. `count` must be < 2^16.
  All of these give `bad_range`.
- `else_compute` requires `cond != TRUE` and `cop != nop` (TR p. A-55, A-50). A compute on
  `rts`, `jump_pc6` or `call_pc6` without ELSE requires `cond == TRUE`, because conditional
  branch plus parallel compute is HV-par and outside the contract (`bad_else`).
- `do_lce` with `count = 0` is encodable. The field check is `count < 2^16`, and the encoder does
  not choose loop semantics. The text assembler rejects count 0 (see below).
- `jump_pc6` and `call_pc6` with `cop = nop` are encodable as Type 9 with COMPUTE 0. The text
  assembler never selects them, because `JUMP (PC, n)` without a compute is Type 8.

## Text assembler (`lab-asm`, `lab_assembler::assemble`)

Accepted syntax, case-insensitive, with optional spaces:
- comments `! ...`, `/* ... */` and `{ ... }`. Statements end with `;`. Labels are `name:`.
- `.SEGMENT [/PM] name;`, `.ENDSEG;`, `.EXTERN a, b;` and `.GLOBAL a;`. Any other directive is rejected.
- `IF <cond>` where cond is one of EQ, NE, LT, GE, LE, GT or TRUE. `IF TRUE` gives the same word as no condition.
- the compute forms in the table above. `Fn = -Fx` and `Fn = - Fx` are accepted.
- `Rn = DM(<addr>, Ik)`, `DM(<addr>, Ik) = Rn`, `Rn = DM(<addr>)` and `DM(<addr>) = Rn`. Fn is accepted in place of Rn.
- `Rn = <int>` (32-bit, negative values allowed, e.g. `R2 = -31`) and `Fn = <float literal>`.
  The float literal must be exactly representable in binary32.
- `[IF c] JUMP|CALL <addr|label> [(DB)]` (Type 8 absolute), `[IF c] JUMP|CALL (PC, <n|label>) [(DB)]` (Type 8 relative).
- `JUMP|CALL (PC, <n|label>) [(DB)], [ELSE] <compute>` (Type 9), `[IF c] RTS [(DB)] [, [ELSE] <compute>]` (Type 11).
- `LCNTR = <1..0xFFFF>, DO <label> UNTIL LCE`, `LCNTR = <n>, DO (PC, <n|label>) UNTIL LCE`
  and `LCNTR = Rk, DO ... UNTIL LCE`. `DO label` and `DO (PC, label)` both encode label minus the DO address.

Frame: the default base is 0x9000 and the default `ret_sync` is 0x8192 (external). Both can be set with
`--base` and `--extern SYM=ADDR`. Every reference to a label or external is listed as a relocation
(abs24, pcrel24 or pcrel6). References to externals are flagged as external. `--object` gives
the asm21k object convention: base 0, externals 0, and Type 8 `(PC, label)` and Type 12 `DO label`
fields hold the raw label value, as in the asm21k `.21k` relocation tables.

### Decisions where the TR, asm21k and the contract differ

The asm21k column gives the behaviour recorded in the `research/g21k/fixtures/asm21k_reject*.tsv`
corpus. "n/a" means the corpus has no row for that input. Every input in the table is rejected
with a diagnostic.

| input | asm21k (corpus) | decision |
|---|---|---|
| `LCNTR = 5, DO 0x9005 UNTIL LCE` (numeric end) | accepts and stores the raw number (`0c0005009005`). TR p. A-59 says the assembler converts the address to a relative one. | rejected as ambiguous. Use a label or `(PC, n)`. |
| `DO (PC, 2) UNTIL NOT LCE` | accepts, word equals `UNTIL LCE` | rejected: NOT LCE is an IF condition (UM Table 3-4), not a Type 12 termination |
| `LCNTR = 0, DO ...` | accepts, DATA 0 | rejected. UM p. 3-35 says count 0 means 2^32 passes, which DOMAIN_V7 s.2 leaves unsupported. The encoder still accepts `count = 0`. |
| `LCNTR = -1`, `-32768`, `0xFFFFFFFF` | accepts and truncates to 16 bits | rejected (count outside 1..0xFFFF) |
| `LCNTR = 0x10000` | rejects | rejected |
| `LCNTR = R16, DO ...` | accepts, UREG 0 | rejected (no register R16, TR Table A-9) |
| `LCNTR = F2, DO ...` | accepts (same ureg code as R2) | rejected. The contract text form is `Rk`. Other uregs are outside the contract. |
| `JUMP (PC, 3), ELSE F0 = F1 + F2` and `RTS, ELSE ...` (no IF) | accepts | rejected: TR pp. A-48 and A-55 say ELSE needs a condition |
| `IF TRUE ..., ELSE compute` | accepts | rejected: DOMAIN_V6 s.2 (the compute can never run) |
| `IF c JUMP (PC, n), compute` (conditional, no ELSE) | accepts | rejected as HV-par. These are the 44 rejected rows in the v8 corpus. |
| 6-bit RELADDR outside -32..31 (`(PC, 32)`, `(PC, -33)`) | accepts and wraps | rejected (TR p. A-51) |
| 24-bit offset outside -2^23..2^23-1 | n/a | rejected instead of wrapping |
| `R3 = R1 - R2 + CI` (no `- 1`) | hangs | rejected. The TR form is `Rx - Ry + CI - 1` (p. B-3). |
| `R3 = R2 + CI`, `R3 = R2 + CI - 1` (one operand) | accepts (TR B-1) | rejected: DOMAIN_V8 s.1 leaves them unsupported |
| `R3 = -R2`, `R3 = ABS R2` | accepts (TR B-1) | rejected: DOMAIN_V8 s.1 leaves them unsupported |
| F/R prefix mixtures (`F3 = PASS R2`, `R5 = FIX R3`, `R3 = MIN(F1, F2)`, `F3 = FLOAT R2 BY F4`) | rejects | rejected |
| `JUMP ... (LA)`, `JUMP ... (CI)`, `RTS (LR)` | accepts (TR A-45/A-48/A-55) | rejected: these set A, CI or LR, which are outside the contract |
| `CALL ... (CI)`, `CALL (PC, n) (LA), compute` | accepts, though the TR lists these modifiers for JUMP only | rejected |
| `RTI (LR)` | accepts | rejected (RTI is outside the contract, and the TR gives LR to RTS only) |
| fixed multiply without `(SSFR)` | rejects in multifunction | rejected. Only `(SSFR)` is in the contract. |
| `Fn = 3` (integer into F), `Rn = 1.5` | n/a | rejected as ambiguous |
| `Fn = 0.1` (not exact in binary32) | n/a | rejected. The literal must equal its binary32 value. |

The 2319 accepted corpus rows match the TR-derived words bit for bit. Every disagreement with
asm21k is a row that is rejected on purpose and listed above.
