# Decoder field derivations, contract v0.7 (G3f, D-025)

v0.7 adds the two Type 12 forms, `LCNTR = <data16>, DO (PC, <reladdr24>) UNTIL LCE`
(`do_lce`) and `LCNTR = Rk, DO (PC, <reladdr24>) UNTIL LCE` (`do_lce_r`). All
other fields are as in FIELDS_V6.md and the earlier field notes.
`lab::v7::decode` decodes 47-40 = `00001100` and `00001101` itself. It passes
every other word to `lab::v6::decode` and converts the result to v0.7 types
(count = 0). Type 13 (`00001110`) stays `unsupported`, because
`lab::v6::decode` already rejects it.

I composed every new word in `cases_v7.tsv` from the TR figures below using a
throwaway field composer. It is Python, lives in scratch only, is not committed
and shares no code with `src/decode_v7.cpp`. Each row's `comment` column holds
the bit-level working. I did not read `integration/kernels/V7-KERNELS.md`,
`research/g21k/`, `experimental/` or the other lanes' folders.

Sources: TR Rev 2.0, sha256 `2395faeb…4c69`. TR page A-n is PDF page n+20. I
checked the A-58, A-59 and A-26 figures on page renders (`pdftoppm -r 110`, and
crops at `-r 250` for the two opcode figures), not only in the extracted text.

| Ref | Location | What it fixes |
|---|---|---|
| L1 | TR A-58 (PDF 78), Type 12 immediate figure (render) | 47-45 `000`, 44-40 `01100`, **39-24 DATA** (one cell spanning all 16 bits), 23-0 RELADDR |
| L2 | TR A-59 (PDF 79), Type 12 ureg figure (render) | 47-45 `000`, 44-40 `01101`, **39-32 UREG** (8 bits), **31-24 empty cell** (blank), 23-0 RELADDR |
| L3 | TR A-59 bit table | RELADDR "Specifies the end-of-loop address relative to the DO LOOP instruction address"; DATA "a 16-bit value to load into the loop counter"; UREG "a register containing a 16-bit value" |
| L4 | TR A-58 examples | `LCNTR=100, DO fmax UNTIL LCE;` and `LCNTR=R12, DO (PC,16) UNTIL LCE;` |
| L5 | TR A-26 (PDF 46), Table A-9 "Map 1, universal register codes" (render) | Columns are bits 7-4 and rows are bits 3-0. Column `0000` holds R0…R15 in rows `0000`…`1111`, so Rk = `0000 kkkk` = 0x00…0x0F. Column `0001` holds I0-I15 (0x10-0x1F), `0010` M, `0011` L, `0100` B, `0101` is empty, `0110` holds FADDR, DADDR, PC, PCSTK, PCSTKP, LADDR, CURLCNTR and LCNTR, and `0111` holds USTAT1/2, IRPTL, MODE2, MODE1, ASTAT, IMASK, STKY and IMASKP |
| L6 | TR A-27, Table A-10 (Map 2) | PX 0xDB, PX1 0xDC, PX2 0xDD. All other 0x80-0xFF codes are empty |
| L7 | TR A-22, Table A-5 | "UREG Universal Register code 0–256 (see Universal Register Codes)" |
| L8 | TR A-60 (PDF 80), Type 13 figure | 44-40 `01110`, TERM, RELADDR 23-0. Excluded |

On the renders, every bit used by a supported form was unambiguous. In the
immediate figure, DATA fills 39-24 with no inner borders. In the ureg figure,
the border after bit 32 closes the UREG cell, and 31-24 is a separate empty cell.

## Type 12 immediate: do_lce

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 1100` | L1 |
| 39-24 DATA | → `count`, raw (0…0xFFFF) | L1, L3 |
| 23-0 RELADDR | → `imm`, raw 24 bits (two's complement; s24 is a machine concern) | L1, L3 |

The immediate form has no blank bits and no condition. Count 0 and RELADDR ≤ 0
decode `ok`. DOMAIN_V7 §2 rejects them in the machine as
`unsupported_state`.

## Type 12 ureg: do_lce_r

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 1101` | L2 |
| 39-32 UREG | `0000 kkkk` → `rx = k` (R0…R15). Any other code is `unsupported` (DOMAIN_V7 §1) | L2, L5 |
| 31-24 | `0` blank (D-004) | L2 |
| 23-0 RELADDR | → `imm`, raw | L2, L3 |

`count` is 0 for do_lce_r.

## Hand examples

- `LCNTR=100, DO (PC,16) UNTIL LCE` (L4, with the label replaced by RELADDR 16):
  47-40 `0c`. DATA 100 = 0x0064, so 39-32 = `00` and 31-24 = `64`. RELADDR
  `000010`. Word `0c0064000010`, count 0x64, imm 0x10.
- `LCNTR=R12, DO (PC,16) UNTIL LCE` (L4 verbatim): 47-40 `0d`. UREG R12 =
  `0000 1100` = `0c`, 31-24 = `00`, RELADDR `000010`. Word `0d0c00000010`,
  rx 12.
- `LCNTR=0xffff, DO (PC,-1) UNTIL LCE`: `0c` `ff` `ff` `ffffff`, word
  `0cffffffffff`, count 0xffff, imm 0xffffff. It decodes `ok`. The machine
  rejects it because e ≤ P.
- `LCNTR=R15, DO (PC,-0x800000)`: `0d` `0f` `00` `800000`, word `0d0f00800000`.
- `LCNTR=LCNTR` (UREG 0x68), `LCNTR=I0` (0x10) and `LCNTR=PX` (0xDB) give
  `0d6800000010`, `0d1000000010` and `0ddb00000010`. All three are
  `unsupported`.

## Former negative that is ok in v0.7 (in the v0.6 regression rows)

| word | v0.7 decode |
|---|---|
| `0d0000000000` | do_lce_r, rx 0, imm 000000 |

`0e0000000000` (Type 13) stays `unsupported`. Every other word decodes exactly
as `lab::v6::decode` does, checked by `decoder.v7.v6_equiv`.

## Uncertainty

- U1: the TR gives UREG a "0–256" range (L7) and calls the register value
  "16-bit" (L3). Decoding takes only the 8-bit field. The 16-bit versus 32-bit
  LCNTR question is a machine-lane rule (DOMAIN_V7 §2).
- U2: D-004 applies to Type 12 ureg bits 31-24, which the render draws as an
  empty cell.
- U3: RELADDR is kept raw. s24, the loop end, and the count range rules belong
  to the machine lane.
- I did not cross-check the encodings against the g21k assembler corpus. The
  independence rule excludes `research/g21k` for this lane. The coordinator's
  integration comparison is the cross-check.
- No ambiguous ISA semantics blocked a supported form.
