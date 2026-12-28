# Decoder field derivations, contract v0.11 (G3j, D-033)

v0.11 adds two MODE1 stores (DOMAIN_V11 §1):
- `mode1_store_abs`: `DM(<addr32>) = MODE1`, Type 14;
- `mode1_store`: `DM(<data32>, Ia) = MODE1`, Type 15.

All other fields are as in FIELDS_V10.md and the earlier field notes.

`lab::v11::decode` calls `lab::v10::decode` first. If v10 returns anything
other than `unsupported` (an instruction, or `bad_word` for bits 48-63), that
result is returned, converted to v0.11 types with op indices 1:1. So every
v0.10 word decodes identically by construction, error results included.

If v10 returns `unsupported`, `decode_v11.cpp` re-examines the word only when
47-45 = `101` (Type 15) or 47-42 = `000100` (Type 14). It accepts the word only
as a MODE1 store; otherwise it returns `unsupported`. No new form overlaps a
word v10 accepts: in Types 14/15 v10 accepts only UREG R0-R15 (Types 14 and 15)
and DAG1 I/M/L/B 0-7 (Type 14). `decoder.v11.v10_equiv` checks this on 4.4 M
words.

**Independence:** I did not read `research/g21k/`, the integration kernels, or
the `assembler/` and `oracle/` sources. The asm21k fixtures for
`DM(0xC106)=MODE1;` and `DM(0xC106,I7)=MODE1;` were not available to me; the
coordinator compares them at integration. Every word below is composed from the
TR figures with a scratch-only Python composer
(`/tmp/claude-1000/s/467824994861/scratchpad/decoder-v11/gen_cases_v11.py`),
which shares no code with `src/decode_v11.cpp`.

**Sources:** TR Rev 2.0, sha256 `2395faeb…4c69`. Page A-n is PDF page n+20.
I checked each figure below on a page render (`pdftoppm -r 90` / `-r 110`).

## Citations

| ID | Source | Content |
|---|---|---|
| V1 | TR A-63 (PDF 83), Type 14 opcode figure | 47-45 `000`, 44-42 `100`, 41 G, 40 D, 39-32 UREG, 31-24 ADDR upper 8, 23-0 ADDR lower 24. No COND, no blank bit. TR example on the same page: `DM(temp)=MODE1;` |
| V2 | TR A-64 (PDF 84), Type 14 bit table | D "Selects the access type (read or write)"; G "Selects the memory type (data or program)"; ADDR "the immediate address value" |
| V3 | TR A-65 (PDF 85), Type 15 text | `DM(<data32>, Ia) = ureg`; I premodified by the immediate, not updated; the ureg may not be from the same DAG as Ia |
| V4 | TR A-66 (PDF 86), Type 15 opcode figure | 47-45 `101`, 44 G, 43-41 I, 40 D, 39-32 UREG, 31-24 DATA upper 8, 23-0 DATA lower 24. No COND, no blank bit. D and G described as in V2 |
| V5 | TR Table A-9, **A-26** (PDF 46) | Map 1 universal register codes: column bits 7-4 = `0111`, row bits 3-0 = `1011` is MODE1, so UREG = 0x7B. Same column: `1001` IRPTL (0x79), `1010` MODE2 (0x7A), `1100` ASTAT (0x7C), `1101` IMASK, `1110` STKY, `1111` IMASKP, `0000`/`0001` USTAT1/2 |
| V6 | TR Table A-5, A-20 / A-21 (PDF 40/41) | DMD "Memory access direction 0 Read, 1 Write" (A-20); G "DAG/Memory select 0 DAG1 or Data Memory, 1 DAG2 or Program Memory" (A-21) |
| V7 | TR A-37 (PDF 57), Type 5 figure | 47-45 `011`, 44 `1`, 43-36 SRC UREG, 35-31 COND, 30-23 DEST UREG, 22-0 COMPUTE (used for the Type 5 rejections only) |
| V8 | TR A-34, A-69 | Type 3 UREG at 30-23 (FIELDS_V9); Type 17 UREG at 39-32 (used for rejections only) |

**Page note.** The task brief and DOMAIN_V11 cite Table A-9 as p. A-25. On this
TR revision A-25 holds Tables A-7/A-8 (map 1 system registers, map 2); Table A-9
is on **A-26**, as FIELDS_V9 already cites. The code value 0x7B is the same.

## Field table

| Field | Type 14 bits | Type 15 bits | Rule for the MODE1 store | Source |
|---|---|---|---|---|
| opcode | 47-42 = `000100` | 47-45 = `101` | fixed | V1, V4 |
| G | 41 | 44 | must be 0 (DM); 1 = PM is `unsupported` | V2, V4, V6 |
| I | — | 43-41 | any 0-7 (`ireg`); with G = 0 this is DAG1 I0-I7 | V4, V6 |
| D | 40 | 40 | must be 1 (write = store); 0 (load into MODE1) is `unsupported` | V2, V4, V6 (HYP by analogy, below) |
| UREG | 39-32 | 39-32 | must be 0x7B | V5 |
| ADDR / DATA | 31-0 | 31-0 | `imm`, raw 32 bits | V1, V4 |

These are the same positions the v0.9/v0.10 decoder already uses: Type 14 for
DAG1 registers (`decode_v9.cpp` `type14`: G 41, D 40, UREG 39-32, ADDR 31-0) and
Type 15 for R registers (`decode_v2.cpp`/`decode_v3.cpp`: G 44, I 43-41, D 40,
UREG 39-32, DATA 31-0). No disagreement.

**D polarity.** The TR describes D only as "read or write" (V2, V4). D = 1 =
write follows Table A-5 DMD (V6), the reading used since G1 (FIELDS_V2 U1,
FIELDS_V3 U1). DECISIONS D-018 records g21k mapping Type 15 D = 0 to a load.
For Type 14 there is still no explicit TR statement. This is not a new ambiguity, but for these two forms it is still DOC by
analogy. The asm21k fixtures will settle it.

**Same-DAG rule (V3).** It does not apply: MODE1 is not a DAG register
(DOMAIN_V11 §1). Every I0-I7 is accepted.

## Hand examples

| Text | Bits | Word |
|---|---|---|
| `DM(0xC106)=MODE1;` | 47-42 `000100`, G `0`, D `1`, UREG `01111011`, ADDR `0x0000C106` | `117b0000c106` |
| `DM(0xC106,I7)=MODE1;` | 47-45 `101`, G `0`, I `111`, D `1`, UREG `01111011`, DATA `0x0000C106` | `af7b0000c106` |
| `MODE1=DM(0xC106);` (load, out of scope) | D `0` | `107b0000c106` → `unsupported` |
| `PM(0xC106)=MODE1;` (out of scope) | G `1` | `137b0000c106` → `unsupported` |
| `DM(0xC106,I7)=MODE2;` (neighbour) | UREG `01111010` | `af7a0000c106` → `unsupported` |

## cases_v11.tsv

5252 rows, in the cases_v10.tsv layout.
- 4651 v0.10 rows, every one, prefixed `v0.10 regression |`. No v0.10 row holds
  UREG 0x7B, so none changes status.
- 601 new rows: 88 ok, 473 unsupported, 40 bad_word.
  - ok: 20 `mode1_store_abs` (ADDR 0, 1, 0x3f, 0xC106, 0x7fffffff, 0x80000000,
    0xffffffff, …), 68 `mode1_store` (all I0-I7 × 8 DATA values, plus 4).
  - unsupported, Type 14: D = 0; G = 1 with both D; neighbours 0x79/0x7A/0x7C in
    every G × D; 25 other system, blank, DAG2 and R/B codes (0x7D-0x7F, 0x70,
    0x71, 0x60-0x68, 0x50, 0x5B, 0x6B, 0x72, 0x78, 0x18, 0x1B, 0x2B, 0x3B,
    0x4B, 0x8B, 0xFB) with both D.
  - unsupported, Type 15: the same for every I.
  - unsupported, MODE1 in Type 3 (every U, D, G), Type 5 (source and
    destination), Type 17, and Type 17 neighbours.
  - unsupported, opcode neighbours of Types 14 and 15 with a MODE1-store tail.
  - bad_word: bits 48-63 on the new ok words.

## Uncertainties

- **D polarity** (above): DOC by analogy; asm21k decides.
- Nothing else: every bit of both layouts is named on the renders, and the
  UREG code is read directly off Table A-9.
