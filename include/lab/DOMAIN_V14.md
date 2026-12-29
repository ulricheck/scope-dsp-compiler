# Contract v0.14 numeric and state domain (coordinator-owned, binding; D-044)

This builds on DOMAIN_V13 (and through it V12…V3.1, V2). Everything there still holds unless this file
changes it.
- **Why:** the T3 round 4 draft run (2026-12-29 17:31, OBS, `integration/studio_kit/observed/t3r4draft-20261229-173158.tsv`,
  HARDWARE-VALIDATION.md "T3 round 4 draft kit") recorded the shifter and multiplier flags that v0.13 left
  unknown. The corrected round 4 kit (run 2026-12-29 19:25, DSP 3 after a reset,
  `observed/t3r4-20261229-192501.tsv`) repeated them and attributed MVS (G3 amendment). Checks:
  `integration.studio.t3r4.flags_v13` (43 of 43, then 44 of 44, unknown sv values follow F1) and
  `integration.studio.t3r4.condl_v13`, for both tables.
- **Scope:** flags only. No new op, no new encoding, no new form; `decode` is lab::v13::decode.
- **Evidence classes:** as DOMAIN_V13 (OBS = a recorded row shows the value; HYP = the rule extends observed rows
  to cases with no row, each listed).

## 1. Flag rules

All flags below are written as **known** values (DOMAIN_V12 §1), unless marked unknown. Rows not listed keep
their v0.13 rule.

| ID | Ops | v0.13 | v0.14 | Evidence |
|---|---|---|---|---|
| G1 (F2) | or_ashift_r | sv unknown for n > 0 and for n ≤ −32 (A13-1); 0 for −31 ≤ n ≤ 0 | **sv as F1, for every n**: sv = 1 iff n > 0 and ashift(x, n) overflows (for n ≥ 32 iff x ≠ 0); sv = 0 for n ≤ 0. sv depends on x and n only, not on the register OR'ed in. | OBS (t4_shz, x·n): 0x87654321·32, 0x40000000·1, 3·31 → 1; 0xC0000000·1, 0·4, 0·32, 0·33, 0·256, 0·−32, 0x80000000·−32, 0xFFFFFFFF·−40, 0x80000000·−31 → 0. HYP: other x and n. |
| G2 (F2i) | ashift_i, or_ashift_i | sv unknown for n > 0 (A13-2); 0 for n ≤ 0 | **sv as F1** (n = the immediate count). | OBS (t4_ashi): ashift_i n = 1, 4, 31 and or_ashift_i n = 1 for x = 0, 1, 3, 0x40000000, 0xC0000000, 0x80000001, 0x12345678, 0xFFFFFFFF (both values of sv in each count). HYP: other counts. |
| G3 (F10) | discarded overflowing product (L8), either sign | negative: mn, mv, mu, mi unknown (Q13-2); positive: mn = 0, mv = 1, mu = mi = 0. Both: mvs unknown unless already 1; mus, mis unknown unless already 1 (negative) or unchanged (positive) | **mn = the sign of the product, mv = 1, mu = 0, mi = 0; mvs = 1; mus, mis unchanged.** | OBS (draft t4_mvneg and corrected t4_mvd, `F8 = F0 * F4, F8 = F8 + F12`): mn/mv/mu/mi for 1e38 × −1e38, −1e38 × 1e38 (mn = 1) and 1e38 × 1e38, −1e38 × −1e38 (mn = 0), in both runs. **mvs = 1 attributed** (amendment, run 2026-12-29 19:25): STKY = 0x04000000 after the non-overflowing gate row, MVS set at the first discarded overflowing product (1e38 × −1e38), MUS and MIS still 0. HYP: mvs = 1 for the other three sign orders (MVS was already set). |

- **So F10 is now sign-symmetric and complete:** a discarded overflowing product gives mn = the sign of the
  product, mv = 1, mu = mi = 0, mvs = 1, mus and mis unchanged.
- **Mode:** G1, G2 under every MODE1 that passes DOMAIN_V11 §2 (as F1); G3 as L8 (RND32 = 0 only).
- **Evidence-only updates (no rule change):**
  - F11 (exact zero sum, az = 1, an = 0): also OBS for x − x at ±1.5, ±2⁻¹²⁶ and 1e30, and 0 + 0 (t4_zsum).
  - B3 (conditional Type 3): OBS with L = 4 for IF EQ and IF GE, true and false, including the circular wrap of
    the postmodify when true (t4_condl). Other conditions stay HYP.
  - F1, F3 for x = 0 with n ≥ 32 (ashift_r → 0, lshift_r → 1): OBS (t4_shz z32, z33, z256).

### Rulings

- **A14-1 (oracle lane question, 2026-12-29):** G2 applies where the immediate forms are in the contract, i.e. counts
  −31 ≤ n ≤ 31 (V10). Immediate counts with |n| ≥ 32 stay `unsupported_number` as in v0.13; v0.14 changes flags
  only. The §4 coverage items "n ≥ 32" and "n ≤ −32" are for G1 (or_ashift_r); for G2 they are rows that check the
  unchanged `unsupported_number`.

## 2. Machine state

Unchanged: contract_v14.hpp reuses every lab::v13 type (Op, Instruction, Loop, Machine, RunResult, Decoded).

## 3. Not in v0.14

- **Written overflowing product** (mul_f32 or the multiplier part of mf_mul_* whose result is written, not
  discarded): stays `unsupported_number`. OBS 8 rows (±Inf result with round-to-nearest, mn = sign, mv = 1, mu = mi = 0;
  t3_mffl, draft t4_mvneg, t4_mvw), but MVS of a written product is not attributable (already set by t4_mvd).
  Candidate for a later version.
- Float add/subtract overflow (t4_zsum big, ±Inf): unchanged, `unsupported_number`.
- Everything DOMAIN_V13 §4 lists (P1, HV-cb7, HV-lbr, Type 19, Type 7 with a compute).

## 4. Text encodings

- Runner and oracle encodings as DOMAIN_V13 §5.
- **Oracle schema lab.v14ops.v1:** lab.v13ops.v1, with the expected flags per v0.14.
  - **Coverage:**
    - G1, G2: sv on both sides of the overflow boundary for n = 1, 2, 30, 31 (x just inside and just outside
      the signed range, positive and negative x), n ≥ 32 with x = 0 and x ≠ 0, n = 0, n < 0 and n ≤ −32;
      or_ashift with the OR'ed register = 0 and ≠ 0;
    - G3: discarded overflowing products of each sign pair, with STKY.mvs, mus, mis = 0 and = 1 before (mvs
      becomes 1, mus and mis keep their value), and the non-overflowing and the written cases unchanged;
    - every row where v0.13 and v0.14 differ, and a regression sample of v0.13 rows that are unchanged.

## 5. Equivalence with v0.13

For every Machine and every instruction, v0.14 agrees with v0.13 on error, registers, memory, PC, stacks and
status, **except** the flags of §1: where v0.13 marks sv (G1, G2) or mn, mv, mu, mi, mvs, mus, mis (G3) unknown,
v0.14 writes the listed known value (ruling R14-1: mvs becomes 1; mus and mis keep their value). No v0.13 known value changes. So the v0.14 state refines the v0.13 state: same errors, and
`unknown_v14 ⊆ unknown_v13`, with the known bits of v0.13 equal in v0.14.

## 6. Hardware checks (open)

| ID | Check |
|---|---|
| HV-mvw-s | MVS of a written overflowing product, attributable (needs a run where it is the first overflow) |
| HV-cb7 | MODIFY / postmodify through I7; first record IMASK and IRPTL read-only (P1 extension) |
| HV-lbr | loop exit by a delayed jump (excluded) |
