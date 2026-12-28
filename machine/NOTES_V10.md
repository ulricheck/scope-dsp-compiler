# Machine lane notes, contract v0.10 (D-030)

`lab::v10::execute`, `step` and `run` live in `machine/execute_v10.cpp`. They
follow `include/lab/DOMAIN_V10.md` and `include/lab/contract_v10.hpp` at main
8b34f76 (D-030 plus the O10-1 amendment), on top of DOMAIN_V9 … V2.
Everything not listed here is as in NOTES_V9.md and earlier notes. The v0.1
to v0.9 sources and tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`, short
quotes only): TR = Technical Reference rev 2.0, UM = User's Manual rev 2.0
(same files and hashes as NOTES_V9.md).

I did not read decoder/, oracle/, research/g21k/, integration/ or
V10-KERNELS.md. The tests use a test-only stub decoder (tag 0xDD).

## Implementation

- `execute_v10.cpp` is `execute_v9.cpp` copied into `lab::v10`, plus:
  - `is_shift_r`, `is_shift_i`, `shift_base` (the *_i op → its *_r twin; the
    enum keeps the two blocks in the same order), `is_field_op`.
  - `is_cop_compute` = the v0.8 cop set + the *_r ops; `is_compute` =
    that + the *_i ops. So `IF c` is accepted on both forms, and a *_i cop
    is `unsupported` (TR p. B-63: immediate shifts exist only in Type 6).
  - Field checks (step 1), *_i only: imm ≥ 4096 → unsupported; for the
    data8 ops, imm[11:8] ≠ sext(imm[7]) → unsupported (O10-1).
  - `registers_ok` (step 2): rx always; rn unless btst; ry for *_r. Unused
    fields are ignored: rn on btst, ry on *_i, imm on *_r, and ireg, mreg,
    ra, rs, rxa, rya (O8-1 / O9-1 rule).
  - `shifter()`, called from `compute()`, so the standalone and cop paths
    share it (and share the v0.8 order: condition, then domain). It reads
    x, y, z, checks the §3 domain, builds the result in locals and only
    then writes Rn (not for btst) and sv / sz / ss. No other Status field
    is touched; no other op writes sv / sz / ss.
- `static_assert`s pin the fill rules at ±31, rotate both ways, and the
  UM Figures 2-7 / 2-8 values.

## Error precedence

For a shifter op (standalone): 1 unsupported (unknown op/cond, delayed, cop,
ELSE, count, dag, *_i imm ≥ 4096 or DATAEX) → 2 bad_register → 4 condition
(unknown → unsupported_state; false → ok, no change, no domain check) → 5
unsupported_number (§3 domain). Shifter ops are not branches, so a pending
delay slot or an active loop never affects them (they run in delay slots
and at loop ends). As a cop: the v0.8 branch order (bad_sequence, loop,
condition, cop domain, then target / return / stack).

## Manual confirmation of each DOMAIN_V10 rule

| Rule | Manual | Verdict |
|---|---|---|
| Table B-6 opcodes of the 15 ops, EXP / LEFTZ / LEFTO / FPACK / FUNPACK excluded | TR pp. B-63, B-64 | confirmed (every opcode in the §1 table matches) |
| 32-bit fixed-point field (bits 39:8), extension byte zero-filled | TR p. B-63; UM p. 2-41 | confirmed; the 8 LSBs are not modelled |
| Immediate y only in Type 6, so *_i is never a cop | TR p. B-63 | confirmed |
| Shift count: "the 32-bit value in register Ry or the 8-bit immediate", two's complement, + left, − right; data8 −128..127 "off-scale" | TR pp. B-65..B-68 | confirmed. UM p. 2-42 says the Y input is a 32-bit value *or* the shf8 field; for −31..31 both readings give the same n, so the −31..31 domain is exactly where they agree. Off-scale results are not stated exactly → exclusion is conservative |
| LSHIFT logical (zero fill), ASHIFT arithmetic (sign fill on right) | TR pp. B-65, B-67 | confirmed ("logically" / "arithmetically" shifts) |
| ROT: + left, − right, "full right wrap around to full left wrap around" | TR p. B-69 | confirmed for −31..31 (n mod 32); |n| ≥ 32 excluded |
| OR forms: shifted value ORed with Rn | TR pp. B-66, B-68; UM p. 2-41 (Z input) | confirmed |
| sv for shifts = n > 0 | TR pp. B-65..B-68 "shifted to the left by more than 0" | **HYP, as the contract says**: UM p. 2-46 instead says SV is set when it "shifts significant bits to the left". The contract adopts the per-op TR text (HV-shsv); implemented exactly so (e.g. LSHIFT 0 BY 1 → sv = 1) |
| sz of the OR shifts = final Rn | TR pp. B-66, B-68 say "shifted result" | **HYP, as the contract says** (HV-orsz); implemented as final value |
| ROT sv = 0 | TR p. B-69; UM p. 2-47 Table 2-17 | confirmed |
| BCLR/BSET/BTGL: p > 31 (or < 0) → no bit changed; sz = output 0; sv = p > 31 | TR pp. B-70..B-72 | confirmed for 0..127. Negative p: TR SV text says only "> 31", UM p. 2-46 says SV is set for any bit "outside the field" → ambiguous → excluded (HV-bitneg). For p = s32(Ry) in 0..127 the 32-bit and shf8 readings agree |
| BTST: no register write; sz = bit is 0 or p > 31; sv = p > 31 | TR p. B-73; UM p. 2-46 (SZ bullet 2) | confirmed |
| FDEP: field x[len−1:0] at bit6, other bits 0 | TR p. B-74, Fig. B-1, example p. B-75 | confirmed |
| FDEP (SE): MSBs copy the field MSB, bits right of the field 0 | TR p. B-78 | confirmed (in domain the MSB is never off-scale) |
| OR FDEP / OR FDEP (SE): field (sign-extended) value ORed with Rn | TR pp. B-76, B-80 | confirmed; the B-76/B-80 letter examples are consistent with z OR value |
| FEXT / FEXT (SE): right-aligned, upper bits 0 / sign | TR pp. B-82, B-84 | confirmed |
| bit6 = y[5:0], len6 = y[11:6] | TR Figs. B-1, B-3; UM Fig. 2-5 (40-bit bits 13:8, 19:14) | confirmed; UM Figs. 2-7 (FDEP 0xFF BY 16:8 = 0x00FF0000) and 2-8 (FEXT 23:8 → 0x0F) reproduced in tests |
| Field domain 1 ≤ len6, bit6 + len6 ≤ 32 | TR pp. B-74..B-85 ("0 to 63", "0 to 32 bits", SV when len6 + bit6 > 32) | confirmed as a conservative exclusion; in domain sv = 0 by the TR rule |
| sz of field ops = output 0 | TR pp. B-75..B-85 "output operand is 0" | confirmed — note that for OR FDEP this is DOC (output operand), unlike the OR shifts |
| ss = 0 for every in-scope op | each TR page; UM p. 2-46 | confirmed |
| Shifter ops change only SV, SZ, SS | UM p. 2-45 Table 2-16 | consistent; the UM does not say explicitly that the ALU flags are kept (HV-shflags) |

Nothing in the cited pages contradicts the contract.

## Observations

- **O10-1** (now a coordinator amendment, main 8b34f76): data8 *_i with
  imm[11:8] ≠ sext(imm[7]) → unsupported at execute. lshift_i imm 0x0fd →
  unsupported; imm 0xffd → n = −3. Tested.
- **O10-2.** Unused register fields are ignored, matching the oracle lane's
  fixed rows: btst_r rn = 16 → ok; lshift_i ry = 17 → ok; lshift_r
  imm = 0x1234 → ok. Tested in machine.v10.shift and the fields sweep.
- **O10-3.** UM Fig. 2-8 prints R4 as hex 0x8788… but binary 1000 0111
  1000 0000. The extracted bits 30:23 are 0x0F either way.
- **O10-4.** With the contract's sv = (n > 0), LSHIFT 0x80000000 BY 1 gives
  0, sz = 1 and sv = 1, and LSHIFT 0 BY 1 gives sv = 1. Both are only model
  state in v0.10 (no SV/SZ conditions, ASTAT not readable).
