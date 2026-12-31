# Contract v0.17 decoder fields (D-053)

`lab::v17::decode` = `lab::v16::decode` plus three MODE1 writes. Sources: ADSP-21065L Technical Reference (TR)
and User's Manual (UM), Rev 2.0. Page numbers only. The Type 18 figure (TR p. A-72) was checked on a page render,
not only in the text extract.

## Citations

| id | what | where |
|---|---|---|
| E1 | Type 14 layout: 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG, 31-0 ADDR | TR p. A-63 |
| E2 | Type 18 syntax `BIT SET/CLR/TGL/TST/XOR sreg <data32>`, function | TR p. A-71 |
| E3 | Type 18 layout: 47-45 000, 44-40 10100, 39-37 BOP, 36 blank, 35-32 SREG, 31-0 DATA | TR p. A-72 (render) |
| E4 | BOP: 000 Set, 001 Clear, 010 Toggle, 100 Test, 101 XOR (011, 110, 111 undefined) | TR Table A-5, p. A-19 |
| E5 | SREG: "System Register code 0-15 (see Universal Register Codes on page A-24)" | TR Table A-5, p. A-22 |
| E6 | Map 1 system registers MODE1 ... USTAT2 | TR Table A-7, p. A-25 |
| E7 | Map 1 universal register codes: column 0111 holds the system registers, MODE1 = row 1011 (UREG 0x7B) | TR Table A-9, p. A-26 |
| E8 | G: 0 DAG1 / data memory, 1 DAG2 / program memory | TR Table A-5, p. A-21 |
| E9 | DMD / PMD: 0 read, 1 write (the D reading used since v0.2) | TR Table A-5, pp. A-20 / A-21 |
| E10 | TR examples `BIT SET MODE2 0x00000070;` `BIT TST ASTAT 0x00002000;` | TR p. A-71 |
| E11 | `BIT SET MODE1 SRRFL;` and SRRFL = MODE1 bit 10 | UM p. 2-11 |
| E12 | `bit set mode1 IRPTEN;` | UM p. 9-95 |
| E13 | IRPTEN = MODE1 bit 12 | UM p. 3-46 |

## SREG code of MODE1

The SREG field is 4 bits (E3) and holds "0-15" (E5). Table A-9 (E7) puts every Map 1 system register (E6) in
column 0111, rows 0000-1111, so SREG is the row (bits 3-0) of that column: MODE1 = 1011 = 0xB, MODE2 = 1010,
ASTAT = 1100, STKY = 1110. The asm21k corpus agrees on every one of these (research/g21k/fixtures/
asm21k_words.tsv, f10_misc.asm lines 14-18): `BIT SET MODE1 0x1000;` 140b00001000, `BIT CLR MODE1 0x1000;`
142b00001000, `BIT TGL ASTAT 0x8;` 144c00000008, `BIT TST ASTAT 0x8;` 148c00000008, `BIT XOR STKY 0x1;`
14ae00000001. These also confirm BOP at 39-37 (000, 001, 010, 100, 101) and bit 36 = 0. Table and asm21k agree;
no choice was needed.

## Forms

| op | mask / value (bits 47-32) | fields |
|---|---|---|
| mode1_load_abs | `ffff` / `107b`: T14, G = 0 (DM), D = 0 (read), UREG 0x7B | imm = ADDR 31-0 |
| bit_set_mode1 | `ffff` / `140b`: T18, BOP 000, bit 36 = 0, SREG 1011 | imm = DATA 31-0 |
| bit_clr_mode1 | `ffff` / `142b`: T18, BOP 001, bit 36 = 0, SREG 1011 | imm = DATA 31-0 |

All other Instruction fields are default (cond = always, cop = nop, delayed = 0). Any DATA / ADDR decodes; the
DOMAIN_V17 §2 value rule (mask == RND32, load differs only in RND32) and the §3 settling rule are execution
rules for the machine lane.

## Worked words

- `MODE1=DM(0xC106);` 000 100 0 0 01111011 0000c106 = `107b0000c106` (asm21k c04_mode1_load_abs, identical).
- `BIT SET MODE1 0x00010000;` 000 10100 000 0 1011 00010000 = `140b00010000` (the contract use).
- `BIT CLR MODE1 0x00010000;` 000 10100 001 0 1011 00010000 = `142b00010000`.
- `BIT SET MODE1 SRRFL;` (E11) = `140b00000400` (ok). `bit set mode1 IRPTEN;` (E12, E13) = `140b00001000` (ok).
- `BIT SET MODE2 0x00000070;` (E10) = `140a00000070` (unsupported: SREG 1010).
- `BIT TST ASTAT 0x00002000;` (E10) = `148c00002000` (unsupported: BOP 100, SREG 1100).

## Rule

1. Run `lab::v16::decode`. Any result other than `unsupported` is returned, converted (Op index 1:1).
2. Otherwise, 47-42 = 000100 (Type 14): accept G = 0, D = 0, UREG 0x7B as `mode1_load_abs`.
3. Otherwise, 47-40 = 00010100 (Type 18): accept bit 36 = 0, SREG 1011, BOP 000 / 001.
4. Everything else is `unsupported`.

Still `unsupported`: BIT TGL / TST / XOR and BOP 011 / 110 / 111; every SREG other than MODE1; bit 36 = 1 (D-004
blank-bit policy; the TR does not name the bit); MODE1 loads with G = 1; MODE1 loads in Type 3 (`503e3d800000`,
asm21k f16_v9.asm:809), Type 15 (`ae7b0000c106`, `a47b00000002`, asm21k), Type 17 (`0f7b00010000`) and Type 5;
Type 14 loads of every other non-v16 UREG (MODE2, IRPTL, ASTAT, IMASK, STKY, IMASKP, USTAT1/2, unassigned codes).

## Rows

cases_v17.tsv: 75 rows. 19 ok (8 set, 5 clr, 6 load), 50 unsupported, 6 bad_word. The words were composed with a
scratch field composer (not committed) from E1 / E3 and agree with all asm21k words they share.

## Type 14 relocation (ASYNC-PADS.md §8 OPEN-1)

Question: does `Rn = DM(input<i>)`, a Type 14 load whose ADDR is filled in by a type-3 relocation, decode exactly,
with no I register, for every address the loader can write?

| id | what | where |
|---|---|---|
| R1 | Type 14 ADDR = bits 31-0, the only field below bit 32; no I field, no COND, no blank bit | TR p. A-63 (E1) |
| R2 | type-3 relocation patches bytes 2..5 of the 6-byte big-endian PM word (`p, nb = 6 * off + 2, 4`), mod 2^32; a resolved value < 1 is refused | module/loader/reimpl_check.py `relocate_section` |
| R3 | input addresses must be 1..0xFFFF; unlinked inputs get `_null` 0xC514; a later rewire (sysmsg 6) rewrites the low 16 bits of the PM word | reimpl_check.py `link_image`; module/HANDOFF.md op tuples |
| R4 | asm21k emits a Type 14 access to an extern as R_ADDR32 (type 3), field_bits 31:0, word field = addend; ld21000 changes only that field | research/g21k/fixtures/reloc_g4_relocs.tsv, reloc_kmod_relocs.tsv (68 Type 14 rows) |
| R5 | `F4 = DM(_priv + 0x10);` assembles to `100400000010`, the R4 word: Fn and Rn share UREG 0000 nnnn | reloc_g4_relocs.tsv r01_extern_data line 11; TR Table A-9 p. A-26 |
| R6 | sharc-kc's absolute `param` read is `Rn = DM(<abs>)`; asm21k assembles every such line to `10 0n AAAAAAAA` (and `10 2m ...` for a param step into Mm) | experimental/llvm-sharc/expected/*.s, asm21k_words*.tsv |

Answer: bits 47-32 of the load are `0x100n` (Rn/Fn) and the relocation and the rewire touch only bits 31-0. The
decoder reads ADDR only into `imm` (`decode_v3.cpp` type14 for Rn, `decode_v9.cpp` for DAG1, `decode_v17.cpp` for
MODE1). So every 32-bit address gives the same Instruction (`dm_load_abs`, rn = n, ireg 0, dag none, cond always)
with only imm changing. The decoder refuses no address: not 0, not the short-word region 0x10000-0x1FFFF, not
bit 31. Address limits come from elsewhere: the loader (1..0xFFFF for inputs, R3), the writer's `_priv`
rules (no area in 0x10000-0x1FFFF), and the machine's `bad_address` region check when it runs (DOMAIN_V2/V3).
`decoder.v17.type14_reloc` checks this (HANDOFF G3n).
