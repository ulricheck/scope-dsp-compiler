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
| `dm_load_post` / `dm_store_post` / `dm_load_pre` / `dm_store_pre` (v0.9) | Type 3, p. A-34 (syntax A-33) | 47-45 = `010`, U 44 (1 = postmodify with update, 0 = premodify), I 43-41, M 40-38, COND 37-33 = TRUE, G 32 = 0, D 31, UREG 30-23 (R0-R15), COMPUTE 22-0 = 0 |
| `dm_load_post6` / `dm_store_post6` / `dm_load_pre6` / `dm_store_pre6` (v0.9) | Type 4, p. A-36 (syntax A-35) | 47-45 = `011`, 44 = 0, I 43-41, G 40 = 0, D 39, U 38, COND 37-33 = TRUE, DATA 32-27 (6-bit two's complement), DREG 26-23, COMPUTE 22-0 = 0 |
| `dag_load_imm` (v0.9) | Type 17, p. A-69 | as `load_imm`, UREG = DAG1 I/M/L/B register |
| `dag_load_abs` / `dag_store_abs` (v0.9) | Type 14, p. A-63 | as `dm_load_abs` / `dm_store_abs`, UREG = DAG1 I/M/L/B register |
| shifter `*_i` ops (v0.10) | Type 6 without data access, p. A-40 (syntax A-39) | 47-40 = `000 00010`, 39-38 blank, COND 37-33, 32-31 blank, DATAEX 30-27, 26-23 blank, bit 22 = 0, SHIFTOP 21-16, DATA 15-8, RN 7-4, RX 3-0 |
| `mode1_store_abs` (v0.11) | Type 14, p. A-63 | 47-42 = `000 100`, G 41 = 0, D 40 = 1, UREG 39-32 = 0x7B (MODE1), ADDR 31-0 |
| `mode1_store` (v0.11) | Type 15, p. A-66 (syntax A-65) | 47-45 = `101`, G 44 = 0, I 43-41, D 40 = 1, UREG 39-32 = 0x7B (MODE1), DATA 31-0 |
| `nop` | Type 21, p. A-77 | all 0 |

D and G come from TR Table A-5 (pp. A-20/A-21: DMD/D 0 = read, 1 = write; G 0 = DAG1 / data memory). U comes
from Table A-5 p. A-22 (0 = premodify, no update; 1 = postmodify with update). The UREG codes come from
TR Table A-9 (p. A-26): R0-R15 = 0x00-0x0F, I0-I7 = 0x10-0x17, M0-M7 = 0x20-0x27, L0-L7 = 0x30-0x37,
B0-B7 = 0x40-0x47, MODE1 = 0x7B (column 0111, row 1011) (bits 7-4 select the column, bits 3-0 the row).
The brief cites Table A-9 as p. A-25; in the TR render the table title and body are on p. A-26 (A-25 holds
Tables A-7/A-8). The asm21k rows `DM(0xC100) = MODE1;` -> `117b0000c100` and `MODE1 = DM(0x2, I2);` ->
`a47b00000002` (research/g21k/fixtures) give the same UREG code (OBS). Logical `dag` i/m/l/b = column 1/2/3/4.
F and R name the same universal register, so `F1 = DM(...)` and `R1 = DM(...)` give the same word.

COND (UM Table 3-4, pp. 3-13 to 3-15; the TR condition names are on pp. A-13/A-14): EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18,
TRUE 31.

## COMPUTE field (bits 22-0)

Single function, TR p. B-2: bit 22 = 0, CU 21-20 (00 ALU, 01 multiplier), OPCODE 19-12, RN 11-8,
RX 7-4, RY 3-0 (CU 10 = shifter, v0.10). COMP and BTST leave RN = 0. One-operand ops leave RY = 0.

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
| lshift_r | Rn = LSHIFT Rx BY Ry | 2 | 0x00 | Table B-6, p. B-63 |
| or_lshift_r | Rn = Rn OR LSHIFT Rx BY Ry | 2 | 0x20 | B-63 |
| ashift_r | Rn = ASHIFT Rx BY Ry | 2 | 0x04 | B-63 |
| or_ashift_r | Rn = Rn OR ASHIFT Rx BY Ry | 2 | 0x24 | B-63 |
| rot_r | Rn = ROT Rx BY Ry | 2 | 0x08 | B-63 |
| bclr_r / bset_r / btgl_r | Rn = BCLR/BSET/BTGL Rx BY Ry | 2 | 0xC4/0xC0/0xC8 | B-63 |
| btst_r | BTST Rx BY Ry (RN = 0) | 2 | 0xCC | Table B-6 cont., p. B-64 |
| fdep_r / fdep_se_r | Rn = FDEP Rx BY Ry [(SE)] | 2 | 0x44/0x4C | B-64 |
| or_fdep_r / or_fdep_se_r | Rn = Rn OR FDEP Rx BY Ry [(SE)] | 2 | 0x64/0x6C | B-64 |
| fext_r / fext_se_r | Rn = FEXT Rx BY Ry [(SE)] | 2 | 0x40/0x48 | B-64 |

The `*_i` ops use the same OPCODE: SHIFTOP (Type 6 bits 21-16) = OPCODE[7:2]. The TR does not state
this mapping (p. A-40 says only "specifies the Shifter operation"). It is OBS from asm21k, binding in
DOMAIN_V10 s.1, and every Table B-6 opcode ends in `00`. Corpus evidence: `R0 = ASHIFT R1 BY -3` ->
`023e7801fd01`, `R0 = BSET R1 BY 5` -> `023e00300501`, `BTST R1 BY 3` -> `023e00330301` (f04_fixed.asm).
`imm` = the raw 12-bit {DATAEX, DATA} field (TR p. A-40: DATAEX adds 4 MSBs to DATA). For the shift and bit
ops the operand is DATA (`<data8>`, -128..127, TR p. B-65) and DATAEX must be its sign extension. For
FDEP/FEXT, bit6 = imm[5:0] and len6 = imm[11:6] (TR p. A-40: "the six LSBs are the shift value, and the
six MSBs are the length value").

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

- `encode(const lab::v10::Instruction&)` is the encoder. `encode(const lab::v9::Instruction&)` copies
  the fields into a v10 Instruction and returns the same result as the v0.9 encoder: an op value outside
  `lab::v9::Op` is `bad_op`, and a cop value outside it fails as an invalid cop (`bad_cop`), so it can
  never name a v0.10 shifter op. `encode(const lab::v8::Instruction&)` copies into a v9 Instruction
  (`mreg = 0`, `dag = none`), as before. The v9-typed name functions (`op_from_name`, `cond_from_name`,
  `dag_from_name`) keep the v0.9 range; `op_from_name_v10` etc. cover v0.10. `Item::ins10` is the
  assembled v0.10 instruction; `Item::ins` is its v0.9 projection (op value 63 for a v0.10-only op).
  Checked byte-identical against the 2c54f94 encoder on 300000 random 17-field `--encode` lines and on
  every corpus source (see HANDOFF.md).
- v0.10 (DOMAIN_V10 s.1): the `*_r` ops are compute ops (Type 2 and cop of `rts`/`jump_pc6`/`call_pc6`),
  using rn, rx, ry, cond (`btst_r`: rn must be 0, `bad_field`). The `*_i` ops are Type 6 only, using rn,
  rx, imm, cond (`btst_i`: rn = 0); they are never a cop (`bad_cop`) and take no cop. `imm` >= 4096, and
  for the data8 ops DATAEX (imm[11:8]) != sext(imm[7]), are `bad_range` (the decoder returns
  `unsupported` for such words). FDEP/FEXT accept any 12-bit imm (len6 = 0, bit6 + len6 > 32 are
  execute-level domain checks, DOMAIN_V10 s.3).
- v0.9 (DOMAIN_V9 s.1): Type 3/4 take `cond = always` only (`bad_cond` otherwise, A9-6) and never a
  `cop` (`bad_cop`; COMPUTE = 0). `ireg` and `mreg` > 7 (DAG2) and `rn` > 15 are `bad_register`. Type 4
  `imm` >= 64 is `bad_range`. The dag ops need `dag` in i/m/l/b (`bad_field` for `none` or an
  out-of-range value) and `ireg` <= 7. `mreg` and `dag` must stay at their defaults on every other op.
- `dm_load_pre6` / `dm_store_pre6` are encodable (Type 4, U = 0), but the text assembler never selects
  them (see the Type 4/15 overlap below).
- Every field that an op does not use must hold its default value. Otherwise the encoder returns
  `bad_field`, or `bad_cop`, `bad_else` or `bad_cond` for those fields. The used fields per op are
  the ones listed in `include/lab/contract_v9.hpp`.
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

- v0.11 (DOMAIN_V11 s.1, D-033): `encode(const lab::v11::Instruction&)` adds `mode1_store_abs` (imm)
  and `mode1_store` (ireg 0-7, imm). Both take `cond = always` (`bad_cond`), no cop (`bad_cop`), no ELSE
  (`bad_else`), and every other field at its default (`bad_field`; for `mode1_store_abs` that includes
  `ireg`). `ireg` > 7 is `bad_register`. A v0.10 op goes through the v0.10 encoder unchanged (same error,
  word and reason; assembler.v11.encode checks this on random field sets). A mode1 op as the cop of
  `rts`/`jump_pc6`/`call_pc6` is `bad_cop`. `op_from_name_v11` etc. add the two names. lab-asm assembles
  into `lab::v11::Instruction` (`Item::ins11`); `Item::ins10` and `Item::ins` are the v0.10 / v0.9
  projections, with op values 127 / 63 for a v0.11-only op, so they never equal a v0.10 / v0.9 decode.

## Text assembler (`lab-asm`, `lab_assembler::assemble`)

Accepted syntax, case-insensitive, with optional spaces:
- comments `! ...`, `/* ... */` and `{ ... }`. Statements end with `;`. Labels are `name:`.
- `.SEGMENT [/PM] name;`, `.ENDSEG;`, `.EXTERN a, b;` and `.GLOBAL a;`. Any other directive is rejected.
- `IF <cond>` where cond is one of EQ, NE, LT, GE, LE, GT or TRUE. `IF TRUE` gives the same word as no condition.
- the compute forms in the table above. `Fn = -Fx` and `Fn = - Fx` are accepted.
- `Rn = DM(<addr>, Ik)`, `DM(<addr>, Ik) = Rn`, `Rn = DM(<addr>)` and `DM(<addr>) = Rn`. Fn is accepted in place of Rn.
- v0.9: `Rn = DM(Ia, Mb)`, `Rn = DM(Mb, Ia)` and their stores (Type 3); `Rn = DM(Ia, <-32..31>)` and its
  store (Type 4 postmodify); `Ia|Ma|La|Ba = <int>` (Type 17, 32-bit, negative allowed); `Ia|Ma|La|Ba =
  DM(<addr>)` and `DM(<addr>) = Ia|Ma|La|Ba` (Type 14). a, b = 0-7. `IF TRUE` is accepted on Types 3/4
  (COND = TRUE); any other condition is rejected. `IF TRUE Rn = DM(<-32..31>, Ia)` and its store are
  Type 4 premodify (see below).
- `Rn = <int>` (32-bit, negative values allowed, e.g. `R2 = -31`) and `Fn = <float literal>`.
  The float literal must be exactly representable in binary32.
- `[IF c] JUMP|CALL <addr|label> [(DB)]` (Type 8 absolute), `[IF c] JUMP|CALL (PC, <n|label>) [(DB)]` (Type 8 relative).
- `JUMP|CALL (PC, <n|label>) [(DB)], [ELSE] <compute>` (Type 9), `[IF c] RTS [(DB)] [, [ELSE] <compute>]` (Type 11).
- v0.10 shifter (TR Table B-6), all registers R (an F prefix is rejected as fixed-point only):
  `Rn = LSHIFT|ASHIFT|ROT|BCLR|BSET|BTGL Rx BY Ry|<data8>`, `Rn = Rn OR LSHIFT|ASHIFT Rx BY Ry|<data8>`,
  `BTST Rx BY Ry|<data8>`, `Rn = FDEP|FEXT Rx BY Ry|<bit6>:<len6> [(SE)]` and
  `Rn = Rn OR FDEP Rx BY Ry|<bit6>:<len6> [(SE)]`. `BY Ry` is Type 2 (CU = 10) with `[IF c]`, and may be
  the compute of `JUMP|CALL (PC, n)` and `RTS` (with ELSE as before). An immediate operand selects
  Type 6 without data access, with `[IF c]`. `<data8>` is -128..127 (decimal or hex); bit6 and len6 are
  0..63 each.
- v0.11 (DOMAIN_V11 s.1): `DM(<addr32>) = MODE1` (Type 14, `mode1_store_abs`) and `DM(<data32>, Ia) = MODE1`
  (Type 15, `mode1_store`, a = 0-7). The address or modifier takes the same literals and the same symbolic
  `sym [+|- k]` forms (abs32 fixup, lab.obj.v1 type 3 relocation) as `DM(...) = Rk`, e.g.
  `DM(_out0, I7) = MODE1`. No condition (Types 14/15 have no COND field). Rejected with a diagnostic:
  every load into MODE1 (`MODE1 = DM(...)`, `MODE1 = PM(...)`, `MODE1 = <data|sym>`, `MODE1 = Rk`);
  `Rk = MODE1`; `PM(...) = MODE1`; MODE1 in Type 3/4 (`DM(Ia, Mb)`, `DM(Mb, Ia)`, `DM(Ia, <data6>)`,
  `IF TRUE DM(<n>, Ia)`); MODE1 with a parallel compute; and a DM store of any other system register
  (MODE2, ASTAT, STKY, IMASK, IRPTL, USTAT1/2, PX, LCNTR, ...). `LCNTR = MODE1, DO ...` stays rejected
  (DOMAIN_V7 s.1).
- `LCNTR = <1..0xFFFF>, DO <label> UNTIL LCE`, `LCNTR = <n>, DO (PC, <n|label>) UNTIL LCE`
  and `LCNTR = Rk, DO ... UNTIL LCE`. `DO label` and `DO (PC, label)` both encode label minus the DO address.

Frame: the default base is 0x9000 and the default `ret_sync` is 0x8192 (external). Both can be set with
`--base` and `--extern SYM=ADDR`. Every reference to a label or external is listed as a relocation
(abs24, pcrel24 or pcrel6). References to externals are flagged as external. `--object` gives
the asm21k object convention: base 0, externals 0, and Type 8 `(PC, label)` and Type 12 `DO label`
fields hold the raw label value, as in the asm21k `.21k` relocation tables.

### Symbolic operands and `--format obj` (lab.obj.v1, D-031, include/lab/MODULE-PACKAGING.md s.3)

- `sym`, `sym + k` and `sym - k` (k a non-negative integer constant, decimal or hex) are accepted in
  exactly these fields:
  - the Type 8 absolute target: `[IF c] JUMP|CALL sym [+|- k] [(DB)]` (a label or an extern);
  - Type 14 `DM(sym [+|- k])`, Type 15 `DM(sym [+|- k], Ia)`, Type 17 `Rn|Ia|Ma|La|Ba = sym [+|- k]`
    (externs only).
- Rejected with a diagnostic: a symbol in any other field (Type 4 DATA6, also via `IF TRUE DM(sym, Ia)`,
  the DO count, compute and shifter operands, `Fn = sym`, Type 16), a label in a DM or data field,
  `(PC, sym + k)`, symbol sums and differences, `k + sym`, a second constant and `sym + -k`.
- `--format words` (and listing/tsv/relocs): a symbol needs an address, from a label or from
  `--extern NAME=ADDR` (`ret_sync` has the D-011 default 0x8192). The field is value + k, range-checked
  as the literal form (Type 8: 0..0xFFFFFF; Type 14: 0..0xFFFFFFFF; Type 15/17: -2^31..2^32-1).
  k itself must fit the two's-complement field width (Type 8: 24 bits, Types 14/15/17: 32 bits). Every
  source without such operands assembles byte-identically to the previous version (checked on 83
  sources x 8 option sets, stdout, stderr and exit status).
- `--format obj` writes one compact JSON line, keys in the MODULE-PACKAGING.md order:
  `{"schema":"lab.obj.v1","section":"seg_sync","space":"pm","entry":E,"words":[...],"relocs":[...],"externs":[...]}`.
  - The section is at offset 0. Every symbol is a label or declared `.EXTERN`; `--extern`, `--base`
    and `--object` are usage errors with it.
  - Type 3 relocation: a Type 14/15/17 field with an extern. Type 2: a Type 8 absolute target, with the
    extern or, for a label, `sync` and addend = label offset + k. The field holds the addend in two's
    complement (`ret_sync - 1` -> `ffffff`). The addend must fit the signed field width.
  - PC-relative references to labels (Type 8/9 `(PC, label)`, Type 12 `DO label`) carry no relocation.
    A PC-relative reference to an extern is rejected (it would need type 6, which is not emitted).
  - `relocs` are sorted by word, at most one per word; an extern is named as first declared.
    `externs` lists the referenced declared names once, in ascending byte order; declared but unused
    names are allowed and left out (G4-A1 Q-G4-8).
  - Section rules: at most one `.SEGMENT`, written `.SEGMENT /PM seg_sync` (none is also accepted,
    coordinator answer to G4-A1 Q-G4-3); any other `.SEGMENT`, `.VAR` and PM/MODIFY forms are rejected; exactly one
    `.GLOBAL`, which must be a label at offset 0 and becomes `entry`; a label `sync` must be at
    offset 0; `.EXTERN sync` and a name that is both `.EXTERN` and a label are rejected.
  - On any error nothing is written to stdout (also with `--keep-going`) and the exit status is 1.

### Type 4 / Type 15 overlap: `DM(<n>, Ia)` (DOMAIN_V9 s.1, s.6)

The rule is the one asm21k follows, as recorded by the g21k lane (lab/g21k f70c830,
`asm21k_words_v9.tsv`, `asm21k_reject_v9.tsv`):
- `Rn = DM(<n>, Ia)` / `DM(<n>, Ia) = Rn` without IF is **Type 15** (`dm_load` / `dm_store`,
  DATA = the 32-bit value of n), also for small n. Examples: echo4 `R4 = DM(2, I5)` -> `aa0400000002`
  (v9_words.tsv), `F0 = DM(0x4, I5)` -> `aa0000000004`, and cc `r5=dm(-2,i6)` -> `ac05fffffffe`.
- `IF TRUE Rn = DM(<n>, Ia)` and its store is **Type 4 premodify** (`dm_*_pre6`, U = 0, COND = TRUE),
  because Type 15 has no COND field (TR p. A-65) and Type 4 has one (TR p. A-35). Example: f16_v9.asm
  460-587 (all 128 rows), `IF TRUE R4 = DM(2, I5);` -> `6a3e12000000`. Here n must be in -32..31.
  asm21k wraps 32..63 with a warning, and lab-asm rejects them.
- asm21k also picks Type 4 for compute + move spellings, which are outside v0.9 and rejected.

### Decisions where the TR, asm21k and the contract differ### Decisions where the TR, asm21k and the contract differ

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
| `IF c Rn = DM(Ia, Mb)`, `IF c DM(Ia, <n>) = Rn` (c != TRUE) | accepts (corpus `IF EQ R0 = DM(I0, M0);` -> `500000000000`) | rejected: DOMAIN_V9 s.1, A9-6 |
| compute plus move (`R0 = R1 + R2, DM(I1, M1) = R3;`), Type 1 dual moves | accepts (TR A-33, A-35) | rejected: COMPUTE = 0 in v0.9 |
| PM / DAG2 (`R0 = PM(I8, M8)`, `DM(I8, M0)`, `I12 = 0`, `DM(0x10) = B15`) | accepts PM forms | rejected (G = 0 and DAG1 only, DOMAIN_V9 s.1) |
| `MODIFY (I0, M1)`, `MODIFY (I2, 5)`, `BITREV` | accepts | rejected (Types 7/19 out of scope, A9-3) |
| other uregs in Types 3/14/15/17 (`I0 = DM(0x1, I1)`, `I0 = DM(I1, M1)`, `ASTAT = DM(I0, M0)`, `MODE1 = DM(0x2)`, `USTAT1 = 0x1`) | accepts | rejected: DOMAIN_V9 s.1 allows R0-R15 in Types 3/4/15, and DAG1 I/M/L/B0-7 in Types 14/17 only |
| `DM(Ia, <n>)` with n outside -32..31, e.g. `DM(I0, 0x3F)` | n/a | rejected (TR p. A-36: 6-bit two's complement; the value is read as written, not as a raw field) |
| `DM(Ia, Mb) = <data>` | accepts (Type 16) | rejected (Type 16 out of scope) |
| unary `+` on a DM modifier or address (`R4 = DM(I5, +2)`, `R4 = DM(+2, I5)`) | rejects (asm21k_reject_v9.tsv) | rejected with a diagnostic |
| Type 4 `<data6>` 32..63 (`DM(I5, 33)`, `IF TRUE R4 = DM(40, I5)`) | accepts with a warning and wraps (33 -> -31) | rejected (outside -32..31, TR p. A-36) |
| 32-bit values out of range (`DM(0x100000000, I5)`, `L0 = 0x100000000`, `M0 = -0x80000001`) | accepts and clamps | rejected |
| same-DAG transfers (`I1 = DM(M0, I0)`, `I1 = DM(2, I0)`, `L7 = DM(0, I7)`) | accepts | rejected (TR p. A-33 forbids the same DAG; v0.9 moves DAG registers only via Type 14) |
| `EXP`, `EXP (EX)`, `LEFTZ`, `LEFTO`, `FPACK`, `FUNPACK` (TR Table B-6) | accepts (corpus f04_fixed.asm 58/59, f10_misc.asm 20/21) | rejected: DOMAIN_V10 s.1 |
| shifter op + data move (`IF GT R2 = LSHIFT R6 BY 30, DM(I4, M4) = R0`, TR p. A-39; also `BY Ry` + move, Types 3/4) | accepts (TR A-39/A-40) | rejected: Type 6 with a data access and compute + move are outside v0.10 |
| `IF SV`, `IF SZ`, `IF NOT SV`, `IF NOT SZ` (e.g. `IF NOT SZ R3 = FEXT R1 BY 8:4`, TR p. A-39) | accepts | rejected: DOMAIN_V10 (the SV/SZ conditions wait for HV-shsv, HV-orsz) |
| `Rn = Rm OR LSHIFT ...` with Rm != Rn | n/a | rejected: TR Table B-6 writes `Rn = Rn OR ...`; RN is both source and result (TR p. B-2) |
| `Rn = Rn OR ROT/BSET/FEXT ...` | n/a | rejected: Table B-6 has OR forms of LSHIFT, ASHIFT and FDEP only |
| `<data8>` outside -128..127 (`BY 128`, `BY 0xFF`) | n/a | rejected (TR p. B-65: -128..127; not wrapped) |
| bit6 or len6 outside 0..63 (`BY 64:4`, `BY -1:4`) | n/a | rejected (6-bit fields, TR p. A-40). len6 = 0 and bit6 + len6 > 32 are accepted: they are execute-level `unsupported_number` (DOMAIN_V10 s.3) |
| `LSHIFT Rx BY 4:8`, `FEXT Rx BY 8`, `(SE)` on a non-field op, `(EX)` on FEXT | n/a | rejected (TR Table B-6 operand forms) |
| a shifter op inside a multifunction (`R0 = LSHIFT R1 BY R2, F3 = F4 + F5`) | n/a | rejected: TR p. B-94 lists no shifter multifunction |
| an immediate shifter op as a branch compute (`JUMP (PC, 3), R2 = LSHIFT R3 BY 4`) | n/a | rejected: immediate shifts are Type 6 only (TR p. B-63) |
| `R0 = BTST R1 BY R2` | n/a | rejected: BTST writes no register |

The 2337 accepted corpus rows match the TR-derived words bit for bit (2319 before v0.9; the 9 new v1
rows per table are the Type 3/4/17 rows of f05_memory.asm and f01_moves.asm). Every disagreement with
asm21k is a row that is rejected on purpose and listed above.

## Contract v0.13: P2-P5 as ordinary forms (D-042, include/lab/DOMAIN_V13.md s.2)

Since v0.13, P2-P5 below are contract forms B1-B4 (B1 = P2, B2 = P3, B3 = P4, B4 = P5). lab-asm accepts them
**without** `--probe-ext`, with exactly the words of the table below (the parse is shared; `finish()` encodes
them through `encode(const lab::v13::Instruction&)` and cross-checks every word against `encode_probe`).
Only P1 stays probe-only. Logical form (`Item::ins13`, contract_v13.hpp field usage):

| form | lab::v13::Instruction | word |
|---|---|---|
| B1 / P2 | `jump_pc6`, cond in EQ..GT, `cop` = the compute op with its register fields, imm = raw RELADDR6, delayed = else_compute = false | the TRUE-form Type 9 word with COND 37-33 = cond |
| B2 / P3 | `modify`, ireg, mreg 0-7, every other field default | Type 7 as below |
| B3 / P4 | `dm_load_post` / `dm_store_post`, cond in EQ..GT, rn, ireg, mreg | the TRUE-form Type 3 word with COND 37-33 = cond |
| B4 / P5 | `do_until`, cond = the termination in EQ..GT, imm = raw RELADDR24 | Type 13 as below |

- **Narrower than the hardware (rejected with a diagnostic, as DOMAIN_V13 says):** B1 with `(DB)`, with CALL
  or RTS, or with an absolute target; a Type 3 premodify `DM(Mb, Ia)` or a Type 4 move with a condition; DO
  UNTIL with a termination outside EQ NE LT GE LE GT (LCE keeps its "without an LCNTR load" diagnostic);
  **DO UNTIL with end label < DO address + 3** (a body under three instructions; the machine reports
  bad_sequence, DOMAIN_V13 B4). The body rule uses the label distance in every frame, also with `--object`,
  where the field holds the raw label value.
- **The field encoder** `encode(lab::v13::Instruction)` does not apply the body rule (RELADDR is any 24-bit
  value; the rule is about the program, not the word). It rejects: `modify` with a condition, a compute,
  imm or any other field (bad_cond / bad_cop / bad_field), ireg/mreg > 7 (bad_register); `do_until` with
  cond = always (bad_cond), imm >= 2^24 (bad_range); call_pc6 / rts / delayed jump_pc6 with a condition and
  a cop without ELSE (bad_else, as v0.11); dm_*_pre, the Type 4 ops and every other memory op with a
  condition (bad_cond); modify / do_until as a cop (bad_cop). Every other instruction encodes exactly as
  `encode(lab::v11::Instruction)` (word, error and reason; seeded check in `assembler.v13.encode`).
- **`--probe-ext` now adds** P1 and the DO UNTIL loops whose body is under three instructions (kept as probe
  items, `Item::probe` set, so the probe corpus with end distances 1 and 2 still assembles). Every statement
  accepted without the option assembles to the same word with it.
- **Item views:** a v0.13 item has `ins13` set and `probe` empty; `ins11` / `ins10` / `ins` hold op 255 / 127
  / 63 (no enumerator). Every older item has `ins13` = `ins11` with the same op numbers.
- **asm21k (OBS):** the corpus rows this admits are bit-exact against asm21k: f05_memory.asm 30 `MODIFY (I0,
  M1);` -> 043e08000000 and 33 `IF EQ R0 = DM(I0, M0);` -> 500000000000 (v1); f16_v9.asm 766-786 `IF <c> R4 =
  DM(I5, M2);` for the six conditions and 791/792 `MODIFY(I1, M2);` / `MODIFY(I7, M0);` (v9);
  asm21k_reject_v6.tsv `IF EQ JUMP (PC, 2), R1 = R1 + R2;` -> 090010001112 (= TR word). The 44 v8 and 30 v10
  HV-par rows stay rejected: each has `(DB)`, CALL or RTS. The g21k probe corpus (research/g21k/fixtures/
  probe_ext): 27 sources accepted without the option, all equal to the asm21k linked words (281 words);
  17 need the option for P1, 8 for a short DO UNTIL, 56 are rejected both ways (`assembler.v13.corpus`).

## Contract v0.16: the conditions SZ and NOT SZ (D-051, include/lab/DOMAIN_V16.md s.2)

- **Selection:** `Options::contract` (lab-asm `--contract N`, N = 13, 14, 15 or 16; default 15). 13, 14 and
  15 accept the same forms (lab::v14 / v15 reuse the lab::v13 Instruction). Only 16 accepts `IF SZ` and
  `IF NOT SZ`; without it they are refused with the unchanged v0.10 diagnostic ("condition SZ is outside
  contract v0.10 ..."). Every other statement gives the same word, Item views and diagnostics at 13..16
  (`assembler.v16.normal`: every repository source, 3 output modes, 4 values). `--contract` is independent of
  `--probe-ext`. `lab-asm --contract 16 --encode` (the option before `--encode`) accepts the cond names `sz`
  and `not_sz` and encodes through `encode(lab::v16::Instruction)`.
- **Codes (DOC):** COND 37-33 = 8 for SZ, 24 for NOT SZ (UM Table 3-4, p. 3-13 "8 SZ Shifter zero SZ = 1",
  p. 3-14 "24 NOT SZ not shifter zero SZ = 0"; same order as EQ 0 ... GT 18 already used).
- **Where:** exactly where IF EQ..GT is accepted: Type 2 compute (ALU, multiplier, shifter, multifunction),
  Type 6 immediate shift, Type 8 JUMP / CALL absolute and (PC, n) with or without (DB), Type 9 JUMP / CALL
  (PC, n) with ELSE, Type 9 jump_pc6 with a compute (B1), Type 11 RTS (with (DB) / ELSE), Type 3
  dm_load_post / dm_store_post (B3). The parse uses the stand-in EQ (so the acceptance rules and every
  other diagnostic are those of IF EQ) and `finish()` puts 8 / 24 into COND 37-33; the word is cross-checked
  against `encode(lab::v16::Instruction)`. A form that refuses IF EQ refuses IF SZ (with the IF EQ
  diagnostic, e.g. Type 14, MODIFY, premodify, NOP).
- **Not:** the DO UNTIL termination (`DO lbl UNTIL SZ;` / `UNTIL NOT SZ`, also after `LCNTR = n,`):
  "the DO UNTIL termination does not take SZ or NOT SZ (DOMAIN_V16 s.2 ...)" at 16; at 13..15 the old
  diagnostics. SV, NOT SV, TF, AC, ... unchanged at 16.
- **Encoder:** `encode(const lab::v16::Instruction&)`: cond always..gt = `encode(lab::v13)` (word, error and
  reason identical); sz / not_sz = the eq word with COND 37-33 = 8 / 24, after checking that the eq and ne
  words differ only there; the eq error otherwise; do_until with sz / not_sz is bad_cond.
- **Item views:** `Item::ins16` = ins13 with the same values for every v0.13 form. For an SZ item it is the
  only view (cond sz / not_sz); ins13 / ins11 / ins10 / ins hold op 255 / 255 / 127 / 63. Probe-only items
  hold ins16.op = 255.
- **Words:** assembler/V16_SZ_WORDS.tsv (26 rows over every condition field above, 2 negative rows), built
  from the TR fields in tests/v16.cpp. One row is a TR example with its printed word (TR p. A-39,
  `IF NOT SZ R3=FEXT R1 BY 8:4;` -> 023008100831, DOC). The asm21k comparison is the g21k lane's (DOMAIN_V16
  s.2 cross-check, required before integration); not done by this lane.

## Contract v0.17: MODE1 load and BIT SET / CLR MODE1 (D-053, include/lab/DOMAIN_V17.md s.1-2)

- **Selection:** `Options::contract = 17` (lab-asm `--contract 17`). 17 accepts everything 16 does (same words, Item
  views and diagnostics; `Item::ins17` added) plus the three forms below. Default (15) and 13..16 are unchanged: `BIT
  ...` is refused with "BIT is outside the contract" and `MODE1 = ...` with the v0.11 load diagnostic, as before
  (`assembler.v17.refuse`, `assembler.v17.cli`); every repository source gives byte-identical output at 16 and 17
  (`assembler.v17.normal`). `lab-asm --contract 17 --encode` takes the op names `mode1_load_abs`, `bit_set_mode1`,
  `bit_clr_mode1` (any 32-bit imm) and encodes through `encode(lab::v17::Instruction)`.
- **Encodings (DOC; Type 18 also TEST against asm21k):**

| op | text | TR type, page | bits |
|---|---|---|---|
| mode1_load_abs | `MODE1 = DM(<addr32>)` | Type 14, p. A-63 | 47-42 = `000 100`, G 41 = 0 (DM), D 40 = 0 (read), UREG 39-32 = 0x7B, ADDR 31-0 |
| bit_set_mode1 | `BIT SET MODE1 0x00010000` | Type 18, p. A-72 (syntax A-71) | 47-40 = `000 10100`, BOP 39-37 = 000, 36 = 0 (blank), SREG 35-32 = 1011, DATA 31-0 |
| bit_clr_mode1 | `BIT CLR MODE1 0x00010000` | Type 18, p. A-72 | as above, BOP = 001 |

  - BOP codes: TR p. A-19 (000 Set, 001 Clear, 010 Toggle, 100 Test, 101 XOR).
  - SREG: TR p. A-23 gives "0-15 (see Universal Register Codes on page A-24)"; the system registers (Table A-7,
    p. A-25) all sit in column 0111 of Table A-9 (p. A-26), so the 4-bit SREG is the row; MODE1 is row 1011 =
    0xB (UREG 0x7B, as in the v0.11 store). The page render shows bit 36 as an unlabelled blank cell; it is 0.
  - The asm21k fixture rows `BIT SET MODE1 0x1000;` -> 140b00001000 and `BIT CLR MODE1 0x1000;` -> 142b00001000
    (research/g21k/fixtures/asm21k_words.tsv, f10_misc.asm lines 14/15) equal `encode(bit_set_mode1 / bit_clr_mode1,
    imm 0x1000)` (`assembler.v17.cli`): the Type 18 layout and the MODE1 SREG code agree with asm21k (TEST). No
    asm21k row for the Type 14 MODE1 load exists in the fixtures yet; it differs from the v0.11 store (asm21k TEST)
    only in D 40 (g21k lane, D-053).
  - Words: `MODE1 = DM(0xC000);` 107b0000c000, `BIT SET MODE1 0x00010000;` 140b00010000, `BIT CLR MODE1
    0x00010000;` 142b00010000 (assembler/V17_MODE1_WORDS.tsv, 8 accepted rows and 16 negative rows, rebuilt from the
    TR fields in tests/v17.cpp).
- **Masks (decision):** `encode(lab::v17::Instruction)` accepts every 32-bit mask, because every one is encodable
  and the DOMAIN_V17 s.2 rule is a machine check (unsupported_state). **lab-asm --contract 17 refuses** a BIT mask
  other than exactly 0x00010000 with "contract v0.17 lets a MODE1 write change only RND32, so the mask must be
  0x10000 (DOMAIN_V17 s.2) ...". Refusing (not warning) because lab-asm has no warning channel, every other
  out-of-contract form in lab-asm is an error, and a warning in a build log would let a word reach a kit that the
  machine then refuses. Such a word is still available through `--contract 17 --encode` (probes, asm21k
  comparisons). A mask may be written in hex or decimal; negative values, values above 0xFFFFFFFF and symbols are
  refused (the Type 18 DATA field is not a lab.obj.v1 relocation field).
- **Refused at 17 with a v0.17 diagnostic:** BIT TGL / TST / XOR; BIT on any other system register (MODE2, IRPTL,
  IMASK, IMASKP, ASTAT, STKY, USTAT1, USTAT2) or a non-register; `IF c BIT ...` and `IF c MODE1 = DM(...)` (Types 14
  and 18 have no COND field); MODE1 loads through Type 3 (`DM(Ia, Mb)`, `DM(Mb, Ia)`), Type 4 (`DM(Ia, <data6>)`),
  Type 15 (`DM(<data32>, Ia)`), Type 17 (`MODE1 = <data>`), Type 5 (`MODE1 = Rn`, `MODE1 = USTAT1`) and PM; a
  v0.17 form with a parallel clause.
- **Symbolic address:** `MODE1 = DM(sym [+|- k])` is an abs32 fixup exactly like `DM(sym) = MODE1` (link value
  with `--extern`, lab.obj.v1 type 3 relocation; tests: the DOMAIN_V17 s.4 save / set / restore sequence with an
  `.EXTERN` save word).
- **Placement (DOMAIN_V17 s.1):** `assemble()` at 17 refuses a v0.17 form (a) in delay slot 1 or 2 of any branch
  with `(DB)` in the same source (JUMP / CALL absolute or (PC, n), RTS, conditional or not), and (b) at the end
  address of a DO loop of the same source (`LCNTR = n|Rk, DO lbl|(PC, n) UNTIL LCE`, `DO lbl UNTIL c`; nested loops
  each checked). The diagnostic names the branch or DO. Not detectable and left to the machine (unsupported):
  `assemble_statement` (one statement), a slot or loop end reached from code outside the source, and a loop end
  outside the source.
- **Not checked by lab-asm:** the MODE1 effect-latency rule (DOMAIN_V17 s.3, the settling instruction after a MODE1
  write must be settling-safe) and the value rule for `MODE1 = DM(...)` (the loaded word may differ from MODE1 only
  in RND32): both depend on execution, the machine checks them (unsupported_state).
- **Encoder:** `encode(const lab::v17::Instruction&)`: ops up to do_until = `encode(lab::v16)` (word, error and reason
  identical; a v0.17 op as a cop is bad_cop). The three new ops use imm only: cond != always is bad_cond, cop != nop
  bad_cop, any other non-default field bad_field.
- **Item views:** `Item::ins17` = ins16 with the same values for every v0.16 form. For a v0.17 item it is the only
  view; ins16 / ins13 / ins11 / ins10 / ins hold op 255 / 255 / 255 / 127 / 63. Probe-only items hold ins17.op = 255.

## Probe-only extension (`lab-asm --probe-ext`, D-040, include/lab/PROBE-EXT.md)

*Contract v0.13 (section above) admits P2-P5 without the option; the rest of this section is the D-040 text,
whose statements about "outside the contract" now hold for P1 (and short DO UNTIL bodies) only.*

These five forms are **not contract forms**. lab-asm accepts them only with `--probe-ext` (API:
`Options::probe_ext`, `assemble_statement(..., probe_ext = true)`), for hardware probe modules. Without
the option every one of them is rejected with the same diagnostic as before (pinned in
`assembler.probeext.reject`), and every other statement assembles byte-identically with or without it.
The words come from `encode_probe(const ProbeInstruction&)` (`include/lab_assembler/probe_ext.hpp`,
`src/probe_ext.cpp`), not from `encode()`: the contract encoder still rejects them. A probe item has
`Item::probe` set; its contract views `ins11` / `ins10` / `ins` hold op 255 / 127 / 63, which name no
enumerator. All fields below were read from the TR rev 2.0 page renders (PDF page = A-page + 20).

| form | text | TR type, page | bits |
|---|---|---|---|
| P1 | `DM(<addr32>) = S` | Type 14, p. A-63 | 47-42 = `000 100`, G 41 = 0, D 40 = 1, UREG 39-32 = S, ADDR 31-0 |
| P1 | `DM(<data32>, Ia) = S` | Type 15, p. A-66 (syntax A-65) | 47-45 = `101`, G 44 = 0, I 43-41, D 40 = 1, UREG 39-32 = S, DATA 31-0 |
| P2 | `IF c JUMP (PC, <reladdr6>\|<label>), <compute>` | Type 9 PC-relative, p. A-50 (fields A-50/A-51, function A-48) | 47-40 = `000 01001`, B 39 = 0, A 38 = 0, COND 37-33 = c, RELADDR 32-27, J 26 = 0, E 25 = 0, CI 24 = 0, 23 = 0, COMPUTE 22-0 |
| P3 | `MODIFY (Ia, Mb)` | Type 7, p. A-42 (fields A-43) | 47-40 = `000 00100`, 39 blank, G 38 = 0, COND 37-33 = TRUE (31), I 32-30, M 29-27, 26-23 blank, COMPUTE 22-0 = 0 |
| P4 | `IF c Rn = DM(Ia, Mb)`, `IF c DM(Ia, Mb) = Rn` | Type 3, p. A-34 (syntax A-33) | 47-45 = `010`, U 44 = 1, I 43-41, M 40-38, COND 37-33 = c, G 32 = 0, D 31 (0 load, 1 store), UREG 30-23 = Rn, COMPUTE 22-0 = 0 |
| P5 | `DO <label> UNTIL c` | Type 13 (relative addressing), p. A-60 (fields A-61) | 47-40 = `000 01110`, 39-38 blank, TERM 37-33 = c, 32-24 blank, RELADDR 23-0 |

- **S (UREG, TR Table A-9, p. A-26; bits 7-4 = column, bits 3-0 = row):** ASTAT = 0x7C (0111 1100),
  STKY = 0x7E (0111 1110), CURLCNTR = 0x67 (0110 0111), LCNTR = 0x68 (0110 1000), and since D-045 the
  interrupt registers IRPTL = 0x79 (0111 1001), IMASK = 0x7D (0111 1101), IMASKP = 0x7F (0111 1111).
  MODE1 (0x7B) is the contract form and unchanged; every other system register (MODE2, USTAT1/2, PX, PC,
  PCSTK, LADDR, ...) stays rejected.
- **D-045 words (DOC, TR Type 14 p. A-63, Type 15 p. A-66, Table A-9 p. A-26):** `DM(0xC106) = IRPTL;`
  → `11790000c106`, `DM(0xC106) = IMASK;` → `117d0000c106`, `DM(0xC106) = IMASKP;` →
  `117f0000c106`, `DM(0x1, I7) = IRPTL;` → `af7900000001`, `DM(0x1, I7) = IMASK;` → `af7d00000001`,
  `DM(0x1, I7) = IMASKP;` → `af7f00000001`. Not yet compared with asm21k (OBS by the g21k lane). P1 only
  stores these three: every load (`IMASK = DM(...)`), `Rk = IMASK`, `IMASK = Rk|<data>|MODE1` and
  `BIT SET|CLR IMASK ...` stay rejected with and without the option (UM p. 3-44: writing the IRPTL reset bit
  is an illegal state).
- **G, D, U, B, J, E, A, CI:** TR Table A-5 (pp. A-19…A-22): G 0 = DAG1 or data memory, DMD/D 1 = write,
  U 1 = postmodify with update (DM(Ia, Mb) is the postmodify spelling, p. A-33), B 0 = jump, J 0 =
  nondelayed, E 0 = no ELSE.
- **COND and TERM codes:** TR Table A-5 gives both as 5-bit codes 0-31 (pp. A-20, A-22) and Table A-2
  (pp. A-13/A-14, "Condition and termination codes (IF & DO UNTIL)") the names; the numbers are in UM
  Table 3-4 ("Condition and loop termination codes", pp. 3-13…3-15), one numbering for both: EQ 0, LT 1,
  LE 2, NE 16, GE 17, GT 18, TRUE 31. The two codes that differ between IF and DO UNTIL (15 LCE / NOT
  LCE, 31 FOREVER / TRUE) are not in the probe set.
- **P2 COMPUTE:** the same 23-bit field as Types 2/9/11 (TR p. B-2, Appendix B), produced by
  `encode_compute()` for exactly the existing cop set (`is_compute_op`): no Type 6 immediate shifts, no
  compute with a data move. A word equals the contract `jump_pc6` + cop word with COND changed from
  TRUE to c (checked in `assembler.probeext.encode`). Only JUMP, no CALL/RTS, no `(DB)`, no ELSE (an ELSE
  form is the contract form). The TR states that a compute without ELSE runs in parallel with a
  conditional jump (p. A-48); what the hardware does is HV-par.
- **P3:** no condition (also not `IF TRUE`) and no compute: the probe text is exactly `MODIFY (Ia, Mb)`.
  `MODIFY (Ia, <data32>)` is Type 19 and stays rejected.
- **P4:** `DM(Ia, Mb)` only (postmodify); `DM(Mb, Ia)`, `DM(Ia, <data6>)`, F registers, DAG2 and any
  non-R register are rejected. With `IF TRUE` (or no IF) it is the contract v0.9 form, unchanged. A P4
  word equals the contract `dm_*_post` word with COND changed (checked).
- **P5:** the end is a label (as `LCNTR = n, DO <label> UNTIL LCE`); RELADDR = label − DO address, 24-bit
  two's complement, range −0x800000…0x7FFFFF. `DO (PC, n)`, a numeric end, IF, a compute and modifiers are
  rejected. Like `do_lce`, an end symbol resolves through labels or, in an absolute frame, `--extern`; in
  `--object` the field holds the raw symbol value; in `--format obj` a label carries no relocation and an
  extern is rejected.
- **Operands and relocation:** P1 takes the `DM(...)` address/modifier syntax and ranges of the MODE1
  stores, including `sym [+|- k]` (abs32 fixup; lab.obj.v1 type 3 relocation, addend in the field). P2/P5
  labels are PC-relative (pcrel6 / pcrel24) and resolved at assembly. Conditions: EQ NE LT GE LE GT only.
- **TR ambiguities:** none found for these fields; see HANDOFF.md.
