# Decoder field derivations, contract v0.5 (G3d, D-023)

v0.5 adds one encoding (Type 8 PC-relative) and relaxes one decoder rule
(multiplier/ALU same destination). Every other field is exactly as in
FIELDS_V4.md (multifunction, Type 8 direct) and FIELDS_V3.md (the v0.3 forms);
`lab::v5::decode` passes every word that is neither Type 8 nor a Type 2
multifunction to `lab::v4::decode`.

I composed every new word in `cases_v5.tsv` from the TR figures below with a
throwaway field composer (Python, scratch only, not committed, no code shared
with `src/decode_v5.cpp`). Each row's `comment` column holds the bit-level
working. Inputs I did not read: `integration/kernels/V5-KERNELS.md`,
`research/g21k/`, `experimental/` and the other lanes' folders.

Sources and page mapping as before: TR Rev 2.0 sha256 `2395faeb…4c69`, TR A-n =
PDF n+20. The A-47 and A-50 figures were checked on page renders
(`pdftoppm -r 70`), not only in the extracted text.

| Ref | Location | What it fixes |
|---|---|---|
| H1 | TR A-47 / PDF 67, Type 8 opcode (with PC-relative branch) | 47-45 `000`, 44-40 `00111`, 39 B, 38 A, 37-33 COND, 32-27 blank, 26 J, 25 blank, 24 CI, 23-0 RELADDR. The layout is identical to the direct form (A-46) except 44-40 and the address field |
| H2 | TR A-47 bit table | "RELADDR Holds a 24-bit, twos-complement value that is added to the current PC value to generate the branch address." B: jump or call; J: delayed or nondelayed; A: loop abort; CI: clear interrupt |
| H3 | TR A-45 | "The PC-relative address is a 24-bit, twos-complement value." (DB) delayed, otherwise nondelayed |
| H4 | TR Table A-5 (A-19..A-23) | B: 0 jump, 1 call. J: 0 nondelayed, 1 delayed. A, CI: 1 activates (as G4 in FIELDS_V4.md) |
| H5 | UM Table 3-4 | EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31 |
| H6 | TR A-50 / PDF 70, Type 9 | indirect 47-40 `00001000`, PC-relative `00001001` (6-bit RELADDR in 32-27, with E and a compute field). Excluded |
| H7 | TR A-53 / PDF 73, Type 10 | indirect 47-45 `110`, PC-relative `111` (with a DM transfer and compute). Excluded |
| H8 | UM p. 2-10 (and p. 13-7) | "If writes to the same location take place in the same cycle, only the write with higher precedence actually occurs … Data memory or universal register, Program memory, ALU, Multiplier, Shifter." No order is stated between two ALU writes |

## Type 8: jump_pc (new)

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 0111` | H1 |
| 39 B | `0` (jump). 1 = CALL is unsupported | H1, H4 |
| 38 A | `0`. (LA) is unsupported | H1, H4 |
| 37-33 COND | ∈ {31, 0, 16, 1, 17, 2, 18}. Any other code is unsupported | H5 |
| 32-27 | `000000` blank (D-004) | H1 |
| 26 J | 1 gives `delayed = true` (DB); 0 gives `delayed = false` | H4 |
| 25 | `0` blank (D-004) | H1 |
| 24 CI | `0`. (CI) is unsupported | H1, H4 |
| 23-0 | RELADDR → `imm`, raw, not sign-extended (contract_v5.hpp) | H1, H2 |

`cond` is the decoded condition; rn, rx, ry, ireg, ra, rs, rxa and rya are 0.
The decoder never interprets RELADDR; rel = imm read as 24-bit two's
complement (e.g. `ffffff` = -1, `800000` = -2^23) and the target are machine
concerns (DOMAIN_V5 §1).

Hand examples:
- `JUMP (PC,-4) (DB)`: 47-40 `00000111` = `07`; B = A = 0, COND 31 = `11111`
  sets bits 37-33, giving 39-32 = `0011 1110` = `3e`; J = 1 sets bit 26, giving
  31-24 = `0000 0100` = `04`; RELADDR = -4 = `fffffc`. Word `073e04fffffc`.
- `IF LE JUMP (PC,4) (DB)` (row in TSV): COND 2 = `00010` sets bit 34, giving
  39-32 = `0000 0100` = `04`; J = 1 gives `04`; word `070404000004`.
- `IF GT JUMP (PC,0x7ffffe)`: COND 18 = `10010` sets bits 37 and 34, giving
  39-32 = `0010 0100` = `24`; J = 0 gives `00`; word `0724007ffffe`.

Flipping bit 40 of any accepted Type 8 word swaps jump and jump_pc with
identical fields (`decoder.v5.sweep` checks this). Flipping bit 43 of a jump_pc
word gives `00001111` = Type 17 load_imm, which is a different v0.3 form.

## Multifunction destinations (D-023)

Field decoding is unchanged (FIELDS_V4.md G6-G12). Only the coincidence rule
changes:

| op | v0.4 | v0.5 |
|---|---|---|
| mf_mul_add, mf_mul_sub | rn ≠ ra | any rn, ra (rn = ra: the ALU write wins, H8) |
| mf_mul_addsub | rn, ra, rs pairwise distinct | ra ≠ rs; rn may equal ra or rs |
| addsub_f32 | ra ≠ rs | ra ≠ rs (unchanged) |

ra = rs stays `unsupported` because two ALU results to one register have no
stated precedence (H8 lists the ALU once). rn = ra = rs is therefore also
`unsupported`. Operand registers may coincide with destinations, as before.

Accepted multifunction words per COND (sweep of all 2^23 compute fields):
mf_mul_add and mf_mul_sub 16·16·256 each, addsub_f32 16·15·256, mf_mul_addsub
16·16·15·256; of these, 2·16·256 + 2·16·15·256 = 131,072 are overlap words.

## Negatives (still unsupported)

- Type 8 PC-relative with B = 1 (CALL), A = 1 (LA), CI = 1, blank bit 25 or
  any of 32-27 set, or COND outside the set.
- Type 9 (`08`, `09`), Type 10 (47-45 `110` / `111`).
- ra = rs in mf_mul_addsub and addsub_f32, for every bank and register
  combination and every COND in the set (`decoder.v5.invalid`).
- Everything else v0.4 rejects, except the forms listed above.

Correction to cases_v4.tsv comments: rows `043e04000000` and `053e00000000`
were labelled "Type 9" there. H6 shows Type 9 is `00001000` / `00001001`; the
two words are simply not v0.5 forms and stay unsupported. Their comments in
cases_v5.tsv are corrected; cases_v4.tsv is left frozen.

## Uncertainty

- U1 (from v0.4, unchanged): bank code k → base + k.
- U2: D-004 blank-bit policy applies to Type 8 PC-relative bits 32-27 and 25,
  as for the direct form. The TR draws them blank in both figures.
- U3: the decoder keeps RELADDR raw; the target rule (own address + rel,
  HV-pcrel) is a machine-lane rule and not exercised here.
- No ISA ambiguity blocked a supported form.
