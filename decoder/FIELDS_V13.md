# Decoder field derivations, contract v0.13 (G3k, D-042)

v0.13 adds four forms (DOMAIN_V13 §2; PROBE-EXT P2-P5):

| ID | Op | Text | Type |
|---|---|---|---|
| B1 | `jump_pc6`, cond ≠ always, cop ≠ nop, no ELSE, nondelayed | `IF cond JUMP (PC, <reladdr6>), <compute>;` | 9 |
| B2 | `modify` (ireg, mreg) | `MODIFY (Ia, Mb);` | 7 |
| B3 | `dm_load_post` / `dm_store_post` with cond ≠ always | `IF cond Rn = DM(Ia, Mb);` / `IF cond DM(Ia, Mb) = Rn;` | 3 |
| B4 | `do_until` (imm = raw RELADDR, cond = TERM) | `DO <reladdr24> UNTIL cond;` | 13 |

cond ∈ {EQ, LT, LE, NE, GE, GT}. All other fields are as in FIELDS_V11.md and the earlier notes.

**Sources:** TR Rev 2.0 (sha256 `2395faeb…4c69`; page A-n is PDF page n+20), UM Rev 2.0
(sha256 `f13a9673…85d8`). I checked the Type 7 (A-42) and Type 13 (A-60) figures on page renders
(`pdftoppm -r 110`). Types 3 and 9 were checked on renders for v0.9 / v0.6 (FIELDS_V9.md, FIELDS_V6.md); their
positions are unchanged here. No manual text is copied; page numbers only.

## Citations

| ID | Source | Content used |
|---|---|---|
| W1 | TR A-42 (PDF 62), Type 7 figure | 47-45 `000`, 44-40 `00100`, 39 empty cell, 38 G, 37-33 COND, 32-30 I, 29-27 M, 26-23 empty cell, 22-0 COMPUTE |
| W2 | TR A-43 (PDF 63), Type 7 bit table | G selects DAG1 or DAG2; COND TRUE when no condition |
| W3 | TR Table A-5, A-20 (PDF 40) | G: 0 = DAG1 / data memory, 1 = DAG2 / program memory |
| W4 | TR A-60 (PDF 80), Type 13 figure | 47-45 `000`, 44-40 `01110`, 39-38 empty cell, 37-33 TERM, 32-24 empty cell, 23-0 RELADDR |
| W5 | TR A-61 (PDF 81); Table A-5, A-22 | RELADDR end-of-loop address relative to the DO; TERM termination condition 0-31 |
| W6 | TR Table A-2, A-13/A-14 (PDF 33/34) | one code table for IF conditions and DO UNTIL terminations |
| W7 | UM Table 3-4, pp. 3-13..3-15 | codes: EQ 0, LT 1, LE 2, LCE / NOT LCE 15, NE 16, GE 17, GT 18, FOREVER / TRUE 31 |
| W8 | TR A-50 (render, FIELDS_V6 K-series) | Type 9: 47-40 `00001001`, 39 B, 38 A, 37-33 COND, 32-27 RELADDR, 26 J, 25 E, 24 CI, 23 empty, 22-0 COMPUTE |
| W9 | TR A-34 (render, FIELDS_V9) | Type 3: 47-45 `010`, 44 U, 43-41 I, 40-38 M, 37-33 COND, 32 G, 31 D, 30-23 UREG, 22-0 COMPUTE |
| W10 | TR A-42 example text | the TR shows `MODIFY` with and without a condition and with a compute; v0.13 accepts only the unconditional, compute-free DAG1 form |

## Field rules

- **B1 (Type 9):** B = 0, A = 0, J = 0, E = 0, CI = 0, bit 23 = 0, COND in the six, COMPUTE ≠ 0 and in scope.
  `decode_v13.cpp` substitutes COND = TRUE and asks `lab::v11::decode`. It accepts the word only if v0.11 returns
  `jump_pc6` with a cop, and then restores the condition. So the blank, A, CI and compute rules are exactly
  v0.11's. imm = RELADDR raw (6 bits).
- **B2 (Type 7):** 39 = 0 and 26-23 = 0 (empty cells, D-004), G = 0, COND = 31, COMPUTE = 0. ireg = 32-30,
  mreg = 29-27. I7 is accepted: `unsupported_state` for I7 is a machine rule (DOMAIN_V13 B2).
- **B3 (Type 3):** COND in the six, then the v0.9 rules through `lab::v11::decode` with COND = TRUE: U = 1
  (postmodify), G = 0, UREG 30-27 = 0 (R0-R15), COMPUTE = 0. U = 0 (premodify) with a condition stays
  `unsupported`, as do Type 4 words with a condition.
- **B4 (Type 13):** 39-38 = 0 and 32-24 = 0 (empty cells, D-004), TERM in the six. imm = RELADDR raw (24 bits).
  TERM 15 (LCE), 31 (FOREVER) and every other code stay `unsupported`. RELADDR 0, 1 or 2 decode ok; e ≥ P + 3 is
  a machine rule (DOMAIN_V13 B4).

No form overlaps a word v0.11 accepts: v0.11 rejects every Type 7 and Type 13 word, conditional Type 3 words
and conditional Type 9 words with a parallel compute and E = 0. `decoder.v13.v11_equiv` checks this on 71 M words.

## Hand examples (field by field, then checked against asm21k)

| Text | Fields | Word | asm21k fixture |
|---|---|---|---|
| `MODIFY (I3, M5);` | T7, 39 0, G 0, COND 11111, I 011, M 101, 26-23 0000, COMPUTE 0 | `043ee8000000` | `043ee8000000` (p3) |
| `MODIFY (I7, M7);` | I 111, M 111 | `043ff8000000` | equal |
| `IF EQ JUMP (PC, 5), R1 = R2 + R3;` | T9, B 0, A 0, COND 00000, RELADDR 000101, J 0, E 0, CI 0, 23 0, COMPUTE 0x001123 | `090028001123` | equal (p2) |
| `IF GT R15 = DM(I7, M7);` | T3, U 1, I 111, M 111, COND 10010, G 0, D 0, UREG 00001111 | `5fe407800000` | equal (p4) |
| `IF LE DM(I1, M2) = R5;` | U 1, I 001, M 010, COND 00010, G 0, D 1, UREG 00000101 | `528482800000` | equal (p4) |
| `DO (PC, 8) UNTIL NE;` | T13, 39-38 00, TERM 10000, 32-24 0, RELADDR 0x000008 | `0e2000000008` | equal (nbr) |
| `DO (PC, -8388608) UNTIL GE;` | TERM 10001, RELADDR 0x800000 | `0e2200800000` | equal (nbr) |

## Acceptance corpus: asm21k probe_ext fixtures

`decoder.v13.fixtures` reads `research/g21k/fixtures/probe_ext_fields.tsv` (529 rows). For each row it derives the
expected result from the g21k lane's field columns (type, cond, g, d, u, i, m, ureg, reladdr, compute, flags) and
checks the decoder on the linked word. The cop of a P2 row is the Type 2 reading of the same COMPUTE field (TR
A-32). The unlinked word and every word of `probe_ext_words.tsv`, `probe_ext_linked.tsv` and
`probe_ext_departures.tsv` (both `word` and `tr_word`) are checked against the oracle and the v0.11 rule.

Result: every row agrees with the TR reading above. Accepted v0.13 forms: modify 64, jump_pc6 57, dm_load_post 25,
dm_store_post 25, do_until 35. **No TR-versus-fixture disagreement for any v0.13 field.**

- **The two departures** (`agree` = DISAGREE, rows `x_p1_dec_2g` and `x_p1_dec_4g`): asm21k encodes the decimal
  addresses 2147483648 and 4294967295 as `…7fffffff` (`117e7fffffff`, `a17c7fffffff`); the TR gives
  `117e80000000` and `a17cffffffff`. The TR wins for the text. Both are P1 stores (STKY, ASTAT) and stay probe-only
  (DOMAIN_V13 §4), so the decoder returns `unsupported` for **both** the asm21k word and the TR word. The test
  pins both words and requires exactly two departures.
- **TR-excluded texts** that asm21k still assembles (`ACCEPTED-TR-EXCLUDES`, e.g. `x_p2_rel32`, `x_p5_pc_big`): the
  decoder judges bits, not source text. Each such word is a well-formed word of some other instruction (for
  example `090100001123` has RELADDR `100000` = −32) and decodes to that instruction. The fixture test checks the
  decoded RELADDR against the source value reduced modulo 2^6 / 2^24, which is what asm21k emitted.
- **Unlinked P5 words** (`DO <label> UNTIL cond` before linking hold a relocation addend in RELADDR) are words
  too; they decode as `do_until` with that raw RELADDR.

## Rows (cases_v13.tsv; new rows only, 4731)

- 835 ok: 582 B1 (48 distinct cops, each from a hand-specified `jump_pc6` row of cases_v11.tsv, under each of
  the six conditions), 127 B3 (every R0-R15 for load and store, every I and M, each condition), 64 modify (every
  I × M), 60 do_until (each condition × RELADDR 0, 1, 2, 3, 0x10, 0x123456, 0x7fffff, 0x800000, 0xfffffd,
  0xffffff), plus two v0.11 neighbours kept for contrast.
- 3888 unsupported: B1 with J = 1, B = 1, A = 1, CI = 1 or bit 23 = 1; other conditions; rts with cond + cop;
  Type 7 with G = 1, a condition, a compute or a blank bit; Type 3 premodify / G = 1 / compute / non-R UREG with
  a condition; Type 4 with a condition; Type 13 with every other TERM or a blank bit; the asm21k neighbour words.
- 8 bad_word.
- Composer (scratch only, not committed): `/tmp/claude-1000/s/467824994861/scratchpad/decoder-v13/gen_cases_v13.py`.

## Uncertainty

- G polarity for Type 7 (W3: 0 = DAG1) is DOC and agrees with asm21k (`MODIFY (I12, M9)` → G = 1).
- The decoder accepts RELADDR values whose loop would be too short (e < P + 3) or whose 6-bit jump lands
  anywhere; those are machine-lane rules.
