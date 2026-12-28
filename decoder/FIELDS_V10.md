# Decoder field derivations, contract v0.10 (G3i, D-030)

v0.10 adds the 15 in-scope shifter operations (DOMAIN_V10 §1):
- the Ry form (`*_r`) as a Type 2 compute with CU = 10, standalone with `IF c`
  and as the cop of `rts`, `jump_pc6` and `call_pc6`;
- the immediate form (`*_i`) as Type 6 without a data access.

All other fields are as in FIELDS_V9.md and the earlier field notes.

`lab::v10::decode` calls `lab::v9::decode` first. If v9 accepts the word, the
v9 result is returned, converted to v0.10 types with op indices 1:1. So every
v0.9-valid word decodes identically by construction.

If v9 rejects the word, `decode_v10.cpp` re-examines it when the top byte is:
- `00000001` (Type 2);
- `00000010` (Type 6 without access);
- `00001001` (Type 9 PC-relative);
- `00001010` (Type 11 RTS).

It accepts the word only with a shifter compute. No new form overlaps a word v9
accepts:
- v9 accepts no compute field with CU = 10 in any of these types;
- v9 accepts nothing with top byte `00000010`.

`decoder.v10.v9_equiv` checks this on 69.1 M words.

I composed every new word in `cases_v10.tsv` from the figures below, with a
throwaway Python field composer. It lives in scratch only, is not committed and
shares no code with `src/decode_v10.cpp`. Each row's `comment` column holds the
bit-level working and the TR page.

**Independence:** I did not read `integration/kernels/V10-KERNELS.md`,
`research/g21k/`, or the `assembler/` and `oracle/` sources. The only asm21k
word I used is the one quoted in DOMAIN_V10 §1 (`023e7801fd01`, ASHIFT BY −3).
It is a hand-example row, and my field reading reproduces it.

**Sources:** TR Rev 2.0, sha256 `2395faeb…4c69`.
- Page A-n is PDF page n+20, and page B-n is PDF page n+104.
- I checked every figure and table below on a page render (`pdftoppm -r 90`
  or `-r 110`), not only in the extracted text.

## Citations

| Ref | Location (render checked) | What it fixes |
|---|---|---|
| S1 | TR B-2 (PDF 106), single-function compute field figure | 22 `0`, 21-20 CU, 19-12 OPCODE, 11-8 RN, 7-4 RX, 3-0 RY. "CU=10 Shifter operations". "In some Shifter operations, data register RN is used both as a destination for a result operand and as source for a third input operand" (the OR forms) |
| S2 | TR B-63 (PDF 167), Table B-6, part 1 | LSHIFT `0000 0000`, OR LSHIFT `0010 0000`, ASHIFT `0000 0100`, OR ASHIFT `0010 0100`, ROT `0000 1000`, BCLR `1100 0100`, BSET `1100 0000`, BTGL `1100 1000`. Text above the table: the Ry and the immediate form "uses the same opcode"; the immediate form "is allowed only with instruction type 6" |
| S3 | TR B-64 (PDF 168), Table B-6, cont. | BTST `1100 1100`; FDEP `0100 0100`; OR FDEP `0110 0100`; FDEP (SE) `0100 1100`; OR FDEP (SE) `0110 1100`; FEXT `0100 0000`; FEXT (SE) `0100 1000`; EXP `1000 0000`; EXP (EX) `1000 0100`; LEFTZ `1000 1000`; LEFTO `1000 1100`; FPACK `1001 0000`; FUNPACK `1001 0100` |
| S4 | TR A-40 (PDF 60), Type 6 opcode figures | With access: 47-45 `100`, 44 `0`, 43-41 I, 40-38 M, 37-33 COND, 32 G, 31 D, 30-27 DATAEX, 26-23 DREG. Without access: 47-45 `000`, 44-40 `00010`, **39-38 blank**, 37-33 COND, **32-31 blank**, 30-27 DATAEX, **26-23 blank**. Both: 22 `0`, 21-16 SHIFTOP, 15-8 DATA, 7-4 RN, 3-0 RX |
| S5 | TR A-40 (PDF 60), Type 6 bit descriptions | "SHIFTOP Specifies the Shifter operation." DATA: "an 8-bit immediate shift value. For Shifter operations requiring two 6-bit values … the DATAEX field adds 4 MSBs to the DATA field, creating a 12-bit immediate value. The six LSBs are the shift value, and the six MSBs are the length value." |
| S6 | TR A-39 (PDF 59), Type 6 syntax | `IF COND shiftimm [, DM/PM access]`; examples `IF GT R2=R6 LSHIFT BY 30, DM(I4,M4)=R0;` and `IF NOT SZ R3=FEXT R1 BY 8:4;` |
| S7 | TR A-32, A-50, A-56 (as FIELDS_V6/V8) | Type 2, Type 9 PC-relative and Type 11 RTS layouts, unchanged |
| S8 | UM Table 3-4 (pp. 3-13..3-15) | COND codes: EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31 |

### TR versus contract

The TR and the contract agree on every field, opcode and blank bit:
- S1 against DOMAIN_V10 §1 (Type 2 fields);
- S2 and S3 against the opcode table and the excluded list;
- S4 against the Type 6 layout.

**SHIFTOP mapping not stated in the TR.** The TR gives SHIFTOP only as
"Specifies the Shifter operation" (S5). It gives no table and no rule that
maps the 6-bit SHIFTOP to the 8-bit OPCODE of Table B-6.

DOMAIN_V10 §1 fixes SHIFTOP = OPCODE[7:2]. That is OBS (asm21k), and it is
checked by HV-shiftop. I implemented it as specified.

The mapping is at least consistent with the TR in two ways:
- All 21 opcodes in Table B-6 have OPCODE[1:0] = `00`, so the mapping is
  injective on the table.
- S2 says that the immediate form "uses the same opcode".

For the in-scope ops this gives these SHIFTOP values:

| Op | SHIFTOP | Op | SHIFTOP | Op | SHIFTOP |
|---|---|---|---|---|---|
| lshift | 000000 | bclr | 110001 | fdep_se | 010011 |
| or_lshift | 001000 | bset | 110000 | or_fdep | 011001 |
| ashift | 000001 | btgl | 110010 | or_fdep_se | 011011 |
| or_ashift | 001001 | btst | 110011 | fext | 010000 |
| rot | 000010 | fdep | 010001 | fext_se | 010010 |

## Fields per form

| Field | Type 2 (`*_r`) | Type 9 / 11 cop (`*_r`) | Type 6 (`*_i`) | Rule | Source |
|---|---|---|---|---|---|
| top | 47-40 `00000001` | `00001001` / `00001010` | 47-40 `00000010` | dispatch | S4, S7 |
| COND | 37-33 | 37-33 | 37-33 | v0.3 set, else unsupported (SV, SZ, … excluded) | S8 |
| blank | 39-38, 32-23 | T9: 23 (A 38 = CI 24 = 0); T11: 39-38, 32-27, 23 (LR 24 = 0) | 39-38, 32-31, 26-23, and bit 22 | must be 0 | S4, S7, DOMAIN_V10 §1 (HYP), D-004 |
| CU | 21-20 = `10` | 21-20 = `10` | – | `11`, `00`, `01` are not v0.10 forms | S1 |
| OPCODE / SHIFTOP | 19-12 | 19-12 | 21-16 = OPCODE[7:2] | one of the 15 | S2, S3, DOMAIN_V10 §1 (OBS) |
| RN | 11-8 → `rn` | 11-8 → `rn` | 7-4 → `rn` | BTST: must be 0 | S1, S4 |
| RX | 7-4 → `rx` | 7-4 → `rx` | 3-0 → `rx` | | S1, S4 |
| RY | 3-0 → `ry` | 3-0 → `ry` | – | | S1 |
| DATAEX | – | – | 30-27 → `imm[11:8]` | data8 ops: must equal sext(DATA[7]) | S4, S5, DOMAIN_V10 §1 |
| DATA | – | – | 15-8 → `imm[7:0]` | | S4, S5 |
| J, E, B, RELADDR | – | as FIELDS_V6 | – | ELSE rule DOMAIN_V6 §2 | S7 |

- **data8 ops:** lshift, or_lshift, ashift, or_ashift, rot, bclr, bset, btgl
  and btst. The DATAEX rule applies to them.
- **Field ops:** fdep, or_fdep, fdep_se, or_fdep_se, fext and fext_se. Every
  DATAEX value is valid for them: bit6 = imm[5:0], len6 = imm[11:6].
- **Domain checks are not done in the decoder.** The decoder outputs the raw
  12-bit `imm`. Domain checks (len6 = 0, bit6 + len6 > 32, |n| ≥ 32, …) are
  done at execute (DOMAIN_V10 §3). For example, `LSHIFT BY 33` decodes.

## Hand examples (re-derived arithmetically by the scratch composer)

| Text | Word | Working |
|---|---|---|
| `R0 = ASHIFT R1 BY -3` | `023e7801fd01` | 00000010 COND=11111 DATAEX=1111 SHIFTOP=000001 DATA=0xfd RN=0 RX=1 (matches DOMAIN_V10 §1) |
| `R3 = FEXT R1 BY 8:4` | `023e08100831` | imm = 4<<6 \| 8 = 0x108: DATAEX=0001 SHIFTOP=010000 DATA=0x08 RN=3 RX=1 |
| `IF GT R2 = LSHIFT R6 BY 30` | `022400001e26` | COND=10010 DATAEX=0000 SHIFTOP=000000 DATA=0x1e RN=2 RX=6 |
| `R4 = ASHIFT R5 BY R6` | `013e00204456` | Type 2, COND TRUE, CU=10 OPC=00000100 RN=4 RX=5 RY=6 |
| `BTST R7 BY R8` | `013e002cc078` | Type 2, CU=10 OPC=11001100 RN=0 RX=7 RY=8 |

`R3 = FEXT R1 BY 8:4` works out as 0x020000000000 + COND 31<<33
(0x003e00000000) + DATAEX 1<<27 (0x08000000) + SHIFTOP 0x10<<16 (0x100000) +
DATA 8<<8 (0x800) + 0x31, which is `023e08100831`.

## Row inventory (`cases_v10.tsv`)

The header is identical to `cases_v9.tsv` (20 columns).

### Field conventions for the new ops

- `*_r` rows hold rn, rx and ry. `imm` is `-`.
- `*_i` rows hold rn, rx and imm (8 hex digits, < 0x1000). `ry` is `-`.
- btst rows show `rn` as `-`, meaning 0.
- Branch rows with a shifter cop hold the cop's rn, rx and ry, plus cond,
  delayed and else. They also hold imm for the pc6 forms.

### 2213 new rows

**755 ok rows:**
- 287 Type 2 rows, 19 per op, plus the hand examples:
  - every RN, RX and RY value 0-15 for each op;
  - every one of the 7 conditions for each op.
- 180 cop rows: each of the 15 ops in rts, jump_pc6 and call_pc6, without ELSE
  (COND TRUE) and with ELSE (COND ≠ TRUE), each with J = 0 and J = 1.
- 288 Type 6 rows, 19 per op, plus the hand examples:
  - every RN, RX and condition for each op;
  - data8 ops: DATA 0x00, 0x01, 0x7f, 0x80, 0xfd, 0xff and more;
  - field ops: imm 0, 0xfff, 0:32, 31:1, DATAEX ∉ {0, F}, and bit6 + len6 > 32.

**1438 unsupported rows:**
- every one of the 241 CU = 10 OPCODEs outside the 15;
- the 6 named exclusions in Type 2, as an rts / jump_pc6 / call_pc6 cop, and as
  a Type 6 SHIFTOP;
- every one of the 49 SHIFTOPs outside the 15;
- CU = 11, and compute bit 22 = 1;
- each Type 2, Type 9 and Type 11 blank bit;
- each Type 6 blank bit and bit 22;
- COND codes outside the set (including 3, 4, 14, 15, 30);
- ELSE-rule violations (both directions), and A, CI or LR set;
- Type 6 *with* access (47-40 = 0x80, 0x81, 0x90, 0x9f);
- 47-40 neighbours: of Type 6 (0x00, 0x03, 0x12, 0x22, 0x42) with a valid Type 6 tail, and of Type 2 (0x00, 0x03, 0x05, 0x11, 0x21, 0x41, 0x81) with a valid shifter compute;
- DATAEX ≠ sext(DATA[7]) for every data8 op (8 patterns each);
- BTST with RN = 1-15, in both forms, and as a cop.

**20 bad_word rows.**

### 2438 v0.9 regression rows

The comment of each is prefixed `v0.9 regression |`.

- **22 rows merged.** Another 22 v0.9 rows have the same word as a new row:
  CU = 10 opcodes the v0.8 composer had already used as negatives. All 22 are
  `unsupported` in both files, so the new row is kept.
- **6 rows flipped.** Six former v0.9 negatives are now ok and are marked
  `v0.9 unsupported, v0.10 ok`:
  - `013e00240123` is FEXT R1 BY R2 → R1;
  - four Type 6 words that the v0.8 composer used as "not a contract type";
  - `0a3e00200321` is RTS with an LSHIFT cop.

## Uncertainties

- **U1 (SHIFTOP mapping, OBS).** The TR does not state SHIFTOP = OPCODE[7:2]
  (see "TR versus contract"). It is implemented as DOMAIN_V10 §1 specifies.
  HV-shiftop is the check.
- **U2 (DATAEX for data8 ops, HYP/OBS).** The TR says that DATAEX extends DATA
  only for the two-6-bit-value ops (S5). It says nothing about DATAEX for the
  data8 ops. The rule DATAEX = sext(DATA[7]) comes from the contract (asm21k
  behaviour). HV-dataex is the check.
- **U3 (Type 6 blank bits, HYP).** The blank bits are blank on the render (S4).
  Rejecting a word with any blank bit set is lab policy (v0.6 precedent), not
  a TR rule.
- **U4 (BTST RN).** BTST has no result register (Table B-6 syntax
  `BTST Rx BY Ry`). RN = 0 is the contract's rule. The TR does not say what
  the hardware does with RN ≠ 0.
- **The TR does not contradict the contract anywhere.** Nothing was invented.
