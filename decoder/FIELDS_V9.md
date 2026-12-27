# Decoder field derivations, contract v0.9 (G3h, D-029)

v0.9 adds DAG1 data moves: Type 3 (`Rn <-> DM(Ia, Mb)` / `DM(Mb, Ia)`), Type 4
(`Rn <-> DM(Ia, <data6>)` / `DM(<data6>, Ia)`), and Type 17 / Type 14 with a
DAG1 universal register (I0-7, M0-7, L0-7, B0-7). All other fields are as in
FIELDS_V8.md and the earlier field notes.

`lab::v9::decode` calls `lab::v8::decode` first. If v8 accepts the word, the v8
result is returned (converted to v0.9 types, op indices 1:1), so every
v0.8-valid word decodes identically by construction. If v8 rejects it,
`decode_v9.cpp` checks the four v0.9 forms. None of them overlaps a word v8
accepts: v8 accepts nothing with top bits `010` or `011`, and in Types 14/17
it accepts only UREG R0-R15 (`0000 nnnn`), while v0.9 adds only DAG1 codes.
`decoder.v9.v8_equiv` checks this disjointness on 56.5 M words.

I composed every new word in `cases_v9.tsv` from the figures below using a
throwaway Python field composer. It lives in scratch only, is not committed and
shares no code with `src/decode_v9.cpp`. Each row's `comment` column holds the
bit-level working and the TR page. I did not read
`integration/kernels/V9-KERNELS.md`, `research/g21k/` or the `assembler/` and
`oracle/` sources. So the bit positions are not cross-checked against asm21k
output. The coordinator does that.

Sources: TR Rev 2.0, sha256 `2395faeb…4c69`. TR page A-n is PDF page n+20. I
checked every figure below on a page render (`pdftoppm -r 90`), not only in the
extracted text. Column positions in the extracted text are unreliable for the
opcode boxes, so the bit ranges come from the renders.

## Citations

| Ref | Location (render checked) | What it fixes |
|---|---|---|
| R1 | TR A-34 (PDF 54), Type 3 opcode figure | 47-45 `010`, 44 U, 43-41 I, 40-38 M, 37-33 COND, 32 G, 31 D, 30-23 UREG, 22-0 COMPUTE. Every bit named, no blank field |
| R2 | TR A-33 (PDF 53), Type 3 syntax/function | `DM(Ia, Mb)` postmodify with update, `DM(Mb, Ia)` premodify; G selects DM/PM; UREG may not be in the same DAG as Ia/Mb |
| R3 | TR A-36 (PDF 56), Type 4 opcode figure | 47-45 `011`, 44 `0` (fixed), 43-41 I, 40 G, 39 D, 38 U, 37-33 COND, 32-27 DATA, 26-23 DREG, 22-0 COMPUTE. Every bit named, no blank field |
| R4 | TR A-35/A-36 (PDF 55/56), Type 4 text | DATA "Specifies a 6-bit, twos-complement modify value"; DREG "Register File location" |
| R5 | TR A-63 (PDF 83), Type 14 figure | 47-45 `000`, 44-42 `100`, 41 G, 40 D, 39-32 UREG, 31-0 ADDR. No blank field |
| R6 | TR A-69 (PDF 89), Type 17 figure | 47-45 `000`, 44-40 `01111`, 39-32 UREG, 31-0 DATA. No blank field |
| R7 | TR A-26 (PDF 46), Table A-9 (render) | UREG bits 7-4 group, 3-0 number: `0000` R0-R15, `0001` I0-I15, `0010` M0-M15, `0011` L0-L15, `0100` B0-B15, `0101` empty, `0110`/`0111` system registers |
| R8 | TR A-21 (PDF 41), Table A-5 G | G 0 = "DAG1 or Data Memory", 1 = "DAG2 or Program Memory" |
| R9 | TR A-22 (PDF 42), Table A-5 U | U 0 = "Premodify, no update", 1 = "Postmodify with update" |
| R10 | TR A-20 (PDF 40), Table A-5 DMD, DMI, DMM | DMD 0 Read / 1 Write; DMI, DMM 0-7 for DAG1 |
| R11 | TR A-18 (PDF 38), Memory Addressing Summary | Type 3: postmodify-with-M and premodify-with-M; Type 4: postmodify and premodify with immediate; Type 15: premodify with immediate |
| R12 | UM Table 3-4 (pp. 3-13..3-15) | COND TRUE = 31 |

## Fields per form

| Field | Type 3 | Type 4 | Type 14 | Type 17 | Rule | Source |
|---|---|---|---|---|---|---|
| opcode | 47-45 `010` | 47-44 `0110` | 47-42 `000100` | 47-40 `00001111` | dispatch | R1, R3, R5, R6 |
| U | 44 | 38 | – | – | 0 → `*_pre`, 1 → `*_post` | R9 |
| I | 43-41 → `ireg` | 43-41 → `ireg` | – | – | I0-I7 (G = 0) | R1, R3, R10 |
| M | 40-38 → `mreg` | – | – | – | M0-M7 (G = 0) | R1, R10 |
| G | 32 | 40 | 41 | – | must be 0 (DM / DAG1); 1 → unsupported | R8 |
| D | 31 | 39 | 40 | – | 0 → load, 1 → store (U1) | R10 |
| COND | 37-33 | 37-33 | – | – | must be 31 (TRUE) | R12, DOMAIN_V9 §1 |
| UREG / DREG | 30-23 UREG, must be `0000 nnnn` → `rn` | 26-23 DREG → `rn` | 39-32 UREG, DAG1 | 39-32 UREG, DAG1 | | R7 |
| DATA / ADDR | – | 32-27 → `imm` (raw 6 bits) | 31-0 → `imm` | 31-0 → `imm` | | R4, R5, R6 |
| COMPUTE | 22-0, must be 0 | 22-0, must be 0 | – | – | | R1, R3, DOMAIN_V9 §1 |

DAG1 UREG (Types 14/17, R7): bits 7-4 ∈ {`0001` I, `0010` M, `0011` L, `0100` B}
and bit 3 = 0, i.e. codes 0x10-0x17, 0x20-0x27, 0x30-0x37, 0x40-0x47. Output:
`dag` = the class, `ireg` = bits 2-0. Codes 0x18-0x1F etc. (DAG2, I8-I15 …),
0x50-0x5F (empty group), 0x60-0x7F (system registers) and 0x80-0xFF (not in
Map 1) are `unsupported`. R0-R15 (0x00-0x0F) stay v0.8 `load_imm` /
`dm_load_abs` / `dm_store_abs`.

Type 3 UREG (R7): only `0000 nnnn` (R0-R15) is in scope, so bits 30-27 must be
0. The "same DAG" restriction of A-33 never applies to an R register.

## Blank fields

DOMAIN_V9 §1 asks for blank fields inside a recognised type to be 0. On the
renders, **none of the four layouts has a blank bit**: Type 3 is 3+1+3+3+5+1+1+8+23
= 48 named bits, Type 4 is 3+1+3+1+1+1+5+6+4+23 = 48, Type 14 is 3+3+1+1+8+32 = 48,
Type 17 is 3+5+8+32 = 48. So there is no blank-field check. The nearest things
are the fixed opcode bits, all checked:
Type 4 bit 44 must be 0 (`0111` is not Type 4), Type 14 bits 44-42 must be `100`,
Type 17 bits 44-40 must be `01111`. The cases file has rows for Type 4 bit 44 = 1;
single-bit flips of every ok row cover the others.

## Hand examples (re-derived arithmetically by the scratch composer)

| Text | Word | Working |
|---|---|---|
| `R0 = DM(I0, M1)` | `507e00000000` | 010 U=1 I=000 M=001 COND=11111 G=0 D=0 UREG=0x00 |
| `DM(M5, I3) = R6` | `477e83000000` | 010 U=0 I=011 M=101 COND=11111 G=0 D=1 UREG=0x06 |
| `R2 = DM(I1, 1)` | `627e09000000` | 011 0 I=001 G=0 D=0 U=1 COND=11111 DATA=000001 DREG=0010 |
| `B0 = 0xC220` | `0f400000c220` | 00001111 UREG=0x40 DATA=0x0000c220 |
| `I0 = DM(0xC210)` | `10100000c210` | 000100 G=0 D=0 UREG=0x10 ADDR=0x0000c210 |
| `DM(0xC210) = I0` | `11100000c210` | 000100 G=0 D=1 UREG=0x10 ADDR=0x0000c210 |

(`R2 = DM(I1, 1)`: 0b011<<45 = 0x600000000000; I 1<<41 = 0x020000000000;
U 1<<38 = 0x004000000000; COND 31<<33 = 0x003e00000000; DATA 1<<27 =
0x000008000000; DREG 2<<23 = 0x000001000000; sum `627e09000000`.) All six are
ok rows in `cases_v9.tsv`.

## Type 4 / Type 15 overlap (DOMAIN_V9 §1)

`R1 = DM(5, I2)` has two encodings, both valid and decoded to different ops:
Type 4 U = 0 `dm_load_pre6 {rn 1, ireg 2, imm 0x05}` and Type 15
`dm_load {rn 1, ireg 2, imm 0x00000005}`. The cases file holds four such pairs:
load and store, with DATA 5 and DATA 63 (−1 → Type 15 DATA 0xffffffff).
`decoder.v9.valid` checks that each pair is present.

## Row inventory (`cases_v9.tsv`)

Header: the v0.8 columns, then `mreg` and `dag`, then `comment` (20 columns).
- 810 new rows: 245 ok, 557 unsupported, 8 bad_word.
  - ok: 16+ rows per new op (all 16 R values, all 8 I, all 8 M for Type 3; DATA
    0, 1, 31, 32, 63 and more for Type 4; every DAG1 class with index 0 and 7
    for the dag ops), the R0/R15 class boundary for Type 3, the overlap pairs, the six hand examples.
  - unsupported: G = 1, COND ∈ {EQ, LT, LE, NE, GE, GT, 15, 30, 3/14}, nonzero
    COMPUTE (each of the 23 bits and whole fields), Type 3 UREG 0x10, 0x17,
    0x18, 0x1F, 0x20 … 0xFF; Type 4 bit 44 = 1; Types 14/17 UREG at every
    class edge (0x18, 0x1F, 0x28, 0x2F, 0x38, 0x3F, 0x48, 0x4F, 0x50 … 0xFF);
    Type 14 G = 1 with DAG1, DAG2 and R uregs; group-000 neighbours of Types
    14/17 (47-40 = 0x08, 0x0b, 0x0e, 0x14, 0x15, 0x17, 0x18, 0x19, 0x1b, 0x1c,
    0x1d, 0x1f) carrying a DAG1 ureg.
- 1650 v0.8 rows, comment prefixed `v0.8 regression |`. Four former v0.8
  negatives are now ok and marked `v0.8 unsupported, v0.9 ok`:
  `10100000c010` (I0 = DM), `11200000c010` (DM = M0), `0f1000000001`
  (I0 = 1), `0f3700000000` (L7 = 0).

## Uncertainties

- **U1 (D polarity), unchanged from FIELDS_V2 U1 / FIELDS_V3 U1.** Types 3, 4
  and 14 say only "D Selects the access type (read or write)". The decoder
  uses Table A-5 DMD: 0 read, 1 write. DOC by analogy. I did not check any
  Type 3/4/14 word against an assembler (independence rule).
- **U2 (U polarity).** Table A-5 states U explicitly (R9), so this is DOC.
- **U3 (blank fields).** None exist (above). The DOMAIN_V9 blank-field rule is
  vacuous for these four types.
- **U4 (DATA sign).** The decoder outputs the raw 6-bit field; the TR calls it
  two's complement (R4). The machine applies sext6.
- No ambiguity in the TR blocked a v0.9 form. Nothing was invented.
