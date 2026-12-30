# Decoder field derivations, contract v0.16 (G3l, D-051)

v0.16 adds two condition codes and no new op (DOMAIN_V16 §2):

| Code | 37-33 | Mnemonic | `lab::v16::Cond` | True if |
|---|---|---|---|---|
| 8 | `01000` | SZ | `sz` | SZ = 1 |
| 24 | `11000` | NOT SZ | `not_sz` | SZ = 0 |

The decoder accepts them in every condition field where v0.13 (and v0.15, whose decoder is v0.13's) accepts
EQ…GT. It does not accept them in the DO UNTIL termination field: Type 13 TERM 8 / 24 stay `unsupported`. Codes
outside {EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31, SZ 8, NOT SZ 24} stay `unsupported`, as before.

**Sources:** TR Rev 2.0 (sha256 `2395faeb…4c69`; page A-n is PDF page n+20), UM Rev 2.0
(sha256 `f13a9673…85d8`). Page numbers only; no manual text is copied. The field positions are the ones already
render-checked for earlier contracts (FIELDS_V2…V13). This note does not change any of them.

## Citations

| ID | Source | Content used |
|---|---|---|
| Z1 | UM Table 3-4, p. 3-13 | number 8, SZ, shifter zero, true if SZ = 1 |
| Z2 | UM Table 3-4, p. 3-14 | number 24, NOT SZ, not shifter zero, true if SZ = 0; numbers 16-30 are the complements of 0-14 |
| Z3 | TR Table A-2, p. A-13 | SZ is the ninth entry (code 8) of the shared IF / DO UNTIL code list |
| Z4 | TR Table A-2, p. A-14 | NOT SZ is the 25th entry (code 24). The DOMAIN_V16 citation "A-13" covers SZ; NOT SZ is on the continuation page A-14 |
| Z5 | TR A-39 (Type 6 syntax) | example `IF NOT SZ R3=FEXT R1 BY 8:4;` (worked word S6 below) |
| Z6 | TR A-56 (Type 11 examples) | example `IF SZ RTS, ELSE R0=LSHIFT R1 BY R15;` (worked word R1 below) |
| Z7 | TR A-32 (T2), A-34 (T3), A-40 (T6), A-46 / A-47 (T8), A-50 (T9), A-56 (T11), A-60 (T13) | COND (TERM in T13) is bits 37-33 in every one of these layouts (FIELDS_V2 E12, FIELDS_V6, FIELDS_V9, FIELDS_V10 S4, FIELDS_V13 W4/W8/W9) |

The code table is one list for IF conditions and DO UNTIL terminations (Z3/Z4, FIELDS_V13 W6). So TR and UM
allow SZ as a termination too. Its exclusion from Type 13 is a contract choice (DOMAIN_V16 §2), not an encoding
fact.

## Affected instruction types and fields

All the affected fields are COND at 37-33. Every other field rule is v0.13's and is unchanged.

| Type | 47-40 (47-45) | Ops with a v0.13 condition | Field | v0.16 |
|---|---|---|---|---|
| 2 (A-32) compute | `00000001` | every Type 2 compute op of v0.13 (ALU, multiplier, multifunction, shifter `*_r`) | COND 37-33 | + SZ, NOT SZ |
| 6 (A-40) immediate shift, no access | `00000010` | the 15 shifter `*_i` ops | COND 37-33 | + SZ, NOT SZ |
| 8 (A-46) direct | `00000110` | jump, call | COND 37-33 | + SZ, NOT SZ |
| 8 (A-47) PC-relative | `00000111` | jump_pc, call_pc | COND 37-33 | + SZ, NOT SZ |
| 9 (A-50) PC-relative + compute | `00001001` | jump_pc6 (with / without ELSE, B1), call_pc6 | COND 37-33 | + SZ, NOT SZ |
| 11 (A-56) RTS + compute | `00001010` | rts (with / without compute or ELSE, (DB)) | COND 37-33 | + SZ, NOT SZ |
| 3 (A-34) postmodify | (`010`) | dm_load_post, dm_store_post (B3) | COND 37-33 | + SZ, NOT SZ |
| 13 (A-60) DO UNTIL | `00001110` | do_until | TERM 37-33 | **unchanged**: 8 / 24 `unsupported` |
| 7 (A-42) MODIFY | `00000100` | modify (COND TRUE only) | COND 37-33 | unchanged (no condition in v0.13) |
| 4 (A-36) | (`011`) | dm_*6 (COND TRUE only) | COND 37-33 | unchanged |

`decoder.v16.sweep` lists the ops it found accepted with SZ / NOT SZ. It found 48 distinct Type 2 ops (every op the earlier contracts accept in Type 2 with a condition), all 15
Type 6 ops, the four Type 8 ops, jump_pc6 and call_pc6, rts, dm_load_post and dm_store_post. No word outside
Types 2, 3, 6, 8, 9 and 11 was accepted with sz / not_sz.

## Decoder rule

`decode_v16.cpp`: if `lab::v13::decode(w)` is not `unsupported`, return it (Cond values 0-6 coincide). Otherwise,
if 37-33 holds 8 or 24, put each of the six v0.13 codes into 37-33 and decode with `lab::v13::decode`. The word is
accepted only if all six decode `ok` with exactly that condition and all other fields equal, and the op is not
`do_until`. The result is the EQ reading with cond = `sz` / `not_sz`. This both proves that 37-33 is that word's
condition field and inherits every other v0.13 field rule.

## Worked words (cases_v16.tsv; every row is composed from the TR layouts above)

One or more per affected type. Only the COND field differs from the v0.13 word with EQ (`00000`).

| ID | Text | Fields | Word |
|---|---|---|---|
| C1 | `IF SZ R1 = LSHIFT R3 BY R1;` | T2: `00000001`, 39-38 `00`, COND `01000`, 32-23 0, COMPUTE `0x200131` (CU `10`, OPC `00000000`, RN 1, RX 3, RY 1) | `011000200131` |
| C2 | `IF NOT SZ F10 = F6 * F13;` | T2, COND `11000`, COMPUTE `0x130a6d` (CU `01`, OPC `00110000`) | `013000130a6d` |
| C3 | `IF SZ BTST R15 BY R0;` | T2, COND `01000`, COMPUTE `0x2cc0f0` (CU `10`, OPC `11001100`, TR Table B-6 p. B-63; RN 0) | `0110002cc0f0` |
| S6 | `IF NOT SZ R3 = FEXT R1 BY 8:4;` (Z5) | T6: `00000010`, COND `11000`, DATAEX `0001`, 22 `0`, SHIFTOP `010000`, DATA `00001000`, RN 3, RX 1. imm = {DATAEX, DATA} = `0x108` | `023008100831` |
| S7 | `IF SZ R5 = LSHIFT R6 BY 3;` | T6, COND `01000`, SHIFTOP `000000`, DATA `0x03`, RN 5, RX 6 | `021000000356` |
| J1 | `IF SZ JUMP 0x000010 (DB);` | T8 direct: `00000110`, B 0, A 0, COND `01000`, 32-27 0, J 1, 25 0, CI 0, ADDR `0x000010` | `061004000010` |
| J2 | `IF NOT SZ CALL 0x000123 (DB);` | T8 direct, B 1, COND `11000`, J 1, ADDR `0x000123` | `06b004000123` |
| J3 | `IF SZ JUMP (PC, -4) (DB);` | T8 PC-relative: `00000111`, COND `01000`, J 1, RELADDR `0xfffffc` | `071004fffffc` |
| K1 | `IF SZ JUMP (PC, 5), R1 = R2 + R3;` | T9: `00001001`, B 0, A 0, COND `01000`, RELADDR `000101`, J 0, E 0, CI 0, 23 0, COMPUTE `0x001123` | `091028001123` |
| K2 | `IF NOT SZ JUMP (PC, 1), ELSE R2 = LSHIFT R0 BY R4;` | T9, COND `11000`, RELADDR `000001`, E 1, COMPUTE `0x200204` | `09300a200204` |
| K3 | `IF SZ CALL (PC, 21), ELSE R2 = LSHIFT R0 BY R4;` | T9, B 1, COND `01000`, RELADDR `010101`, E 1 | `0990aa200204` |
| R1 | `IF SZ RTS, ELSE R0 = LSHIFT R1 BY R15;` (Z6) | T11: `00001010`, 39-38 0, COND `01000`, 32-27 0, J 0, E 1, LR 0, 23 0, COMPUTE `0x20001f` | `0a100220001f` |
| R2 | `IF NOT SZ RTS (DB);` | T11, COND `11000`, J 1, E 0, COMPUTE 0 | `0a3004000000` |
| D1 | `IF SZ R3 = DM(I0, M0);` | T3: `010`, U 1, I `000`, M `000`, COND `01000`, G 0, D 0, UREG `00000011`, COMPUTE 0 | `501001800000` |
| D2 | `IF NOT SZ DM(I1, M2) = R5;` | T3, U 1, I `001`, M `010`, COND `11000`, G 0, D 1, UREG `00000101` | `52b082800000` |
| X1 | `DO (PC, 8) UNTIL SZ;` → `unsupported` | T13: `00001110`, 39-38 0, TERM `01000`, 32-24 0, RELADDR `0x000008` | `0e1000000008` |
| X2 | `DO (PC, 8) UNTIL NOT SZ;` → `unsupported` | T13, TERM `11000` | `0e3000000008` |

## Rows (cases_v16.tsv; new rows only, 170)

- 44 ok: 22 per condition. Types 2 (lshift_r, mul_f32, add_i32, btst_r), 6 (fext_i, lshift_i, btst_i), 8 (jump
  with and without (DB), call, jump_pc, call_pc), 9 (jump_pc6 with a compute, jump_pc6 with ELSE, call_pc6 with
  ELSE), 11 (rts with ELSE, plain, (DB), (DB) with ELSE), 3 (two loads, one store).
- 120 unsupported. With SZ / NOT SZ:
  - TERM in Type 13, for 4 RELADDRs;
  - MODIFY, which takes no condition;
  - a conditional Type 4 word;
  - Type 3 premodify and G = 1;
  - Type 9 with J = 1 or A = 1;
  - Type 2 with a blank bit set, or with COMPUTE = 0;
  - Type 8 with A = 1.

  Also every code outside the v0.16 set (3-7, 9-15, 19-23, 25-30) in Types 2, 9 and 3, and as TERM in Type 13.
- 6 bad_word.
- The TSV composer was scratch-only and is not committed.

## Tests

- `decoder.v16.valid`: every cases_v16 row. Each ok row also equals, field for field, the v13 decode of the same
  word with COND = EQ. Every ok row of cases_v11.tsv and cases_v13.tsv decodes unchanged. 35 earlier error rows
  became ok, all of them only for COND 8 / 24, and each is checked against the oracle.
- `decoder.v16.invalid`: every error row. Bits 48-63 on every ok row give bad_word. The 23 outside codes on every
  ok row are rejected. TERM 8 / 24 are rejected for every 24-bit RELADDR (blanks 0) and for every blank
  combination at 4 RELADDRs: 33.57 M words.
- `decoder.v16.sweep` checks structural equivalence over 7.2 M checks:
  - The control bits of each affected type (and of Type 13) are enumerated exhaustively. Each combination is
    crossed with a pool of low fields taken from every decoder fixture plus random values.
  - Every fixture word is checked with COND 8 / 24, with its single-bit flips and with random double flips.
  - All 256 opcode heads are checked with random low bits.
  - The oracle: ok with sz / not_sz iff v13 accepts the EQ word with cond eq and op ≠ do_until. Each accepted
    word must also be accepted by v13 under all six codes with identical fields, and must lie in Types 2, 3,
    6, 8, 9 or 11. The test also requires accepted words in each of those types and for 13 named ops.
- `decoder.v16.v13_equiv` covers every word of the 13 decoder fixture files, their single-bit flips and all 32
  COND values, plus 8 M random words (half with uniform opcode heads), 9.7 M words in total. Where v13 gives ok
  or bad_word, v16 gives the identical result. Where v13 gives unsupported, v16 gives unsupported, or ok with
  sz / not_sz when 37-33 holds 8 / 24.

## Uncertainty and open checks

- Encodings are DOC (Z1-Z4). DOMAIN_V16 §2 requires a cross-check against asm21k words for `IF SZ` / `IF NOT
  SZ` (g21k lane). I did not read research/g21k/ or the assembler for this work.
- TR Table A-2 gives the order only, not the numbers. Codes 8 / 24 come from UM Table 3-4, and the TR order
  agrees with them.
- Type 13 TERM SZ is a valid hardware encoding (Z3/Z4) that v0.16 excludes. If a later contract admits it,
  the change is one line in `decode_v16.cpp`.
