# Decoder field derivations, contract v0.6 (G3e, D-024)

v0.6 adds calls (Type 8 with B = 1), the Type 9 PC-relative jump/call with an
optional compute, and the Type 11 RTS with an optional compute. Every other
field is as in FIELDS_V5.md, FIELDS_V4.md and FIELDS_V3.md. `lab::v6::decode`
decodes Type 8, Type 9 PC-relative (`00001001`) and Type 11 RTS (`00001010`)
itself and passes every other word to `lab::v5::decode`.

I composed every new word in `cases_v6.tsv` from the TR figures below with a
throwaway field composer (Python, scratch only, not committed, no code shared
with `src/decode_v6.cpp`). Each row's `comment` column holds the bit-level
working. Inputs I did not read: `integration/kernels/V6-KERNELS.md`,
`research/g21k/`, `experimental/` and the other lanes' folders.

Sources: TR Rev 2.0 sha256 `2395faeb…4c69`, TR A-n = PDF n+20. I checked the
A-46, A-50, A-56 and A-57 figures on page renders (`pdftoppm -r 110`), not
only in the extracted text.

| Ref | Location | What it fixes |
|---|---|---|
| K1 | TR A-46 / A-47 (PDF 66/67), Type 8 | 47-45 `000`, 44-40 `00110` / `00111`, 39 B, 38 A, 37-33 COND, 32-27 blank, 26 J, 25 blank, 24 CI, 23-0 ADDR / RELADDR (unchanged from FIELDS_V5 H1) |
| K2 | TR A-50 bit table | "B Selects the branch type, jump or call. For calls, A and CI are ignored." |
| K3 | TR A-50 (PDF 70), Type 9 PC-relative figure (render) | 47-45 `000`, 44-40 `01001`, 39 B, 38 A, 37-33 COND, 32-27 RELADDR, 26 J, 25 E, 24 CI, **23 blank** (empty cell), 22-0 COMPUTE. Indirect form: 44-40 `01000`, 32-30 PMI, 29-27 PMM, rest identical |
| K4 | TR A-51 bit table | "RELADDR Holds a 6-bit, twos-complement value that is added to the current PC value"; "COMPUTE … this is a NOP if no compute operation is specified" |
| K5 | TR A-48 | "If a compute operation is specified without the ELSE, it is performed in parallel with the jump or call. If … with the ELSE, it is performed only if the condition specified is false. Note that a condition must be specified if an ELSE compute clause is specified." Syntax: (LA), (CI) for JUMP only |
| K6 | TR A-56 (PDF 76), Type 11 RTS figure (render) | 47-45 `000`, 44-40 `01010`, **39-38 blank**, 37-33 COND, **32-27 blank**, 26 J, 25 E, 24 LR, **23 blank**, 22-0 COMPUTE |
| K7 | TR A-57 (PDF 77), Type 11 RTI figure (render) | 44-40 `01011`; 24 and 23 blank. Excluded |
| K8 | TR Table A-5 (A-19..A-23) | B: 0 jump, 1 call. J: 0 nondelayed, 1 delayed. E: 0 no ELSE clause, 1 ELSE clause. LR: 0 no loop reentry, 1 loop reentry. A, CI: 1 activates |
| K9 | UM Table 3-4 | EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31 |
| K10 | TR A-32, B-2 ff. | Type 2 compute field, decoded as in FIELDS_V3/V4/V5 |

No bit position used by a supported form was ambiguous on the renders. The
text extraction places the `CI` / `LR` label under 24 and leaves 23 empty; the
renders confirm both.

## Type 8: call, call_pc (new; B = 1)

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 0110` (call) / `0000 0111` (call_pc) | K1 |
| 39 B | `1` (call). `0` = jump / jump_pc, as v0.5 | K1, K8 |
| 38 A | `0`. A = 1 is unsupported (D-004; the TR says "ignored" for calls) | K2, DOMAIN_V6 §1 |
| 37-33 COND | ∈ {31, 0, 16, 1, 17, 2, 18} | K9 |
| 32-27, 25 | `0` blank (D-004) | K1 |
| 26 J | 1 → `delayed = true` | K8 |
| 24 CI | `0`. CI = 1 is unsupported (D-004) | K2 |
| 23-0 | ADDR / RELADDR → `imm`, raw | K1 |

Hand examples:
- `CALL 0xffffff (DB)`: 47-40 `06`; B = 1 sets bit 39 and COND 31 sets 37-33,
  so 39-32 = `1011 1110` = `be`; J sets bit 26, so 31-24 = `04`; word
  `06be04ffffff`.
- `IF GE CALL (PC,-1)` (row in TSV): 47-40 `07`; B = 1 and COND 17 =
  `10001` set bits 39, 37 and 33, so 39-32 = `1010 0010` = `a2`; J = 0 gives
  31-24 = `00`; RELADDR `ffffff`; word `07a200ffffff`.

## Type 9 PC-relative: jump_pc6, call_pc6 (new)

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 1001` | K3 |
| 39 B | 0 → jump_pc6, 1 → call_pc6 | K3, K8 |
| 38 A | `0` (LA unsupported; calls: D-004) | K3, K2 |
| 37-33 COND | ∈ the contract set | K9 |
| 32-27 RELADDR | → `imm`, raw 6 bits (0..63); s6 is a machine concern | K3, K4 |
| 26 J | delayed | K8 |
| 25 E | `else_compute` | K8 |
| 24 CI | `0` (CI unsupported; calls: D-004) | K3, K2 |
| 23 | `0` blank (D-004) | K3 |
| 22-0 | COMPUTE → `cop` and its register fields (below) | K10 |

## Type 11 RTS: rts (new)

| Bits | Value | Source |
|---|---|---|
| 47-40 | `0000 1010` (RTI `0000 1011` unsupported) | K6, K7 |
| 39-38 | `00` blank | K6 |
| 37-33 COND | ∈ the contract set | K9 |
| 32-27 | `000000` blank | K6 |
| 26 J | delayed | K8 |
| 25 E | `else_compute` | K8 |
| 24 LR | `0`. (LR) is unsupported | K6, K8 |
| 23 | `0` blank | K6 |
| 22-0 | COMPUTE | K10 |

`imm` is 0 for rts.

## COMPUTE field in Types 9 and 11 (DOMAIN_V6 §2)

- All-zero field: no compute, `cop = nop` (K4: "this is a NOP if no compute
  operation is specified"). Note: the all-zero field is `unsupported` as a
  standalone Type 2 word; here it is the explicit no-compute case.
- Otherwise the field is decoded exactly as the Type 2 word
  `01 3e 0` + field (COND TRUE, blank bits zero) would be under
  `lab::v5::decode`; the result's op becomes `cop` and its rn, rx, ry, ra, rs,
  rxa, rya are copied unchanged (bank rules, D-023 overlap rule, ra ≠ rs,
  unused fields zero). Any field that word rejects makes the branch word
  `unsupported`.
- E = 1 requires COND ≠ TRUE and cop ≠ nop. E = 0 with cop ≠ nop requires
  COND = TRUE (conditional branch + parallel compute: HV-par, unsupported).
  E = 0 with cop = nop is the plain branch under any condition.

Hand examples:
- `IF EQ JUMP (PC,-1) (DB), ELSE F8=F10*F1` (row in TSV): 47-40 `09`; B = A = 0,
  COND 0, RELADDR `111111` puts its top bit at 32, so 39-32 = `0000 0001` =
  `01`; RELADDR bits 31-27 `11111`, J = 1, E = 1, CI = 0 give 31-24 =
  `1111 1110` = `fe`; bit 23 = 0 and compute mul_f32 (CU `01`, opcode
  `00110000`, RN 8, RX 10, RY 1) = `1308a1`; word `0901fe1308a1`.
- `IF LE RTS (DB), ELSE F10=F12*F5`: 47-40 `0a`; COND 2 sets bit 34, giving
  39-32 = `04`; J and E give 31-24 = `06`; compute `130ac5`; word
  `0a0406130ac5`.
- `IF EQ CALL (PC,17) (DB), ELSE R6=R6+R1` (TR A-49 example shape with an
  in-scope compute): RELADDR 17 = `010001`, bit 32 = 0, 31-27 = `10001`;
  39-32 = `1000 0000` = `80`; 31-24 = `1000 1110` = `8e`; compute add_i32
  (CU `00`, opcode `00000001`, RN 6, RX 6, RY 1) = `001661`; word
  `09808e001661`.

## Former negatives that are ok in v0.6 (in the v0.5 regression rows)

| word | v0.6 decode |
|---|---|
| `07be04000010`, `07be00000010`, `078000000010` | call_pc, imm 000010 |
| `06be04000200`, `06be00000200`, `068000000200`, `06be04000100` | call |
| `093e24000000` | jump_pc6 always, imm 04, delayed |
| `093ff8000000` | jump_pc6 always, imm 3f, nondelayed |

Everything else v0.5 rejects stays rejected (A or CI set, blanks, conditions
outside the set, Type 9 indirect, Type 10), checked by `decoder.v6.v5_equiv`.

## Uncertainty

- U1 (v0.4, unchanged): bank code k → base + k.
- U2: D-004 applies to Type 9 bit 23 and Type 11 bits 39-38, 32-27 and 23;
  the renders draw them as empty cells (K3, K6). For calls, A and CI are
  "ignored" per the TR but rejected per DOMAIN_V6 §1.
- U3: RELADDR (6- and 24-bit) is kept raw; sign extension and the target are
  machine-lane rules.
- U4: whether the TR's "COND is true" default for a missing condition plus a
  parallel compute is the hardware encoding COND = 31 is assumed from Type 2
  practice (UM Table 3-4 TRUE = 31); the contract fixes it.
- No ISA ambiguity blocked a supported form.
