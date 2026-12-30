# Contract v0.16 numeric and state domain (coordinator-owned, binding; D-051)

This builds on DOMAIN_V15 (and through it V14…V3.1, V2). Everything there still holds unless this file
changes it.
- **Why:** the T3 round 6 run (2026-12-30 20:58, DSP 3, OBS, HARDWARE-VALIDATION.md "T3 round 6") recorded:
  - SSFR products in DOMAIN_V2 regions (b) and (c);
  - the shifter flags after BTST at every count 0…127.

  Both are needed by the VCV-on-SCOPE kernels: SSFR for control voltages near 0 V, and BTST for
  `x & (1 << n) ? a : b`.
- **Scope:**
  - two SSFR exclusions are lifted (§1);
  - two condition codes are added (§2);
  - one flag rule is narrowed so that the new conditions read only observed flags (§3).

  No new op. The decoder changes only for the condition codes (§2).
- **Evidence classes:** as DOMAIN_V15.

## 1. `Rn = Rx * Ry (SSFR)` (mul_ssfr): exclusions (b) and (c) lifted

DOMAIN_V2 steps 1–2 (M, T, F) are unchanged. Exclusion (a) (x = y = −2³¹) stays: `unsupported_number`.

| item | v0.16 | evidence |
|---|---|---|
| R, every in-domain case | R = T + 1 if F > 2³¹, or if F = 2³¹ and T is odd; otherwise R = T (round to nearest at bit 32, **ties to even**) | UM p. 2-30/2-31 (round to nearest at the MR1–MR0 boundary; the tie rule is not stated). Ties OBS: ±0.5, ±2.5, ±3.5 LSB give 0, ±2, ±4 (6 rows, both round 6 SSFR modules). Non-tie values OBS in every round 6 row |
| region (b), F = 2³¹ | in the domain, by the tie rule above | OBS (6 rows); other ties HYP |
| region (c), T ∈ {0, −1} and F ≠ 0 | in the domain. R by the rule above | OBS (7 rows plus the 2 (b)∩(c) ties: results 0, +1 and −1 LSB, both signs) |
| mn | R < 0 (the sign of the rounded result) | OBS (c_neg_to1: R = −1, MN = 1; c_neg_to0: R = 0, MN = 0) |
| mu | **0**, in every in-domain case including (c) | UM p. 2-36/2-37 (MU from the upper bits of the result, Table 2-11); OBS: MU = 0 in all 9 (c) rows |
| mv, mi | 0 | as DOMAIN_V2 step 5; OBS (c), (b) |
| sticky bits | unchanged; MUS stays clear in (c) | OBS: STKY unchanged across all 22 rows, MUS never set |

- **Mode:** observed at the card's MODE1 0x000014FC (lab::v11 `mode1_pulsar2`). The UM documents no MODE1 bit
  that changes fractional rounding, so the rule holds for every MODE1 the contract accepts (HYP for MODE1 values
  other than 0x14FC).
- **v0.15 relation:** DOMAIN_V2 step 4 as written (R = T + (F > 2³¹)) is correct off ties; it was never applied
  to a tie because (b) was excluded. So no v0.2–v0.15 result changes, only `unsupported_number` results become
  values.
- **Still open:** (a) −1 × −1 gave R = 0x80000000 and MV = 1 (OBS). MOS was already set at entry, so the sticky
  bits are not attributed. (a) stays excluded.

## 2. Conditions SZ and NOT SZ

- **Codes (DOC):** COND 8 = SZ (true iff sz = 1) and COND 24 = NOT SZ (true iff sz = 0). Sources: UM Table 3-4,
  pp. 3-13…3-15 ("8 SZ shifter zero SZ = 1", "24 NOT SZ not shifter zero SZ = 0"), and TR Table A-2,
  pp. A-13/A-14 (the same order; NOT SZ is on the continuation page).
- **Type:** `lab::v16::Cond` adds `sz` and `not_sz`; every other condition is as v0.15.
- **Where they are allowed:** in every condition field where v0.15 accepts eq…gt. That covers the conditional
  compute, the jumps, calls and returns, jump_pc6 with a compute (B1), and dm_load_post/dm_store_post (B3).
- **Where they are not:** the DO UNTIL termination field (do_until, B4) does not accept them, and TERM 8 or 24
  stays `unsupported`. COND codes outside v0.15's set and {8, 24} stay `unsupported`, as before.
- **Reading:** a condition that reads sz while `unknown.sz` is true is `unsupported_state` (DOMAIN_V12 §1),
  Machine unchanged.
- **Encoding cross-check, required before integration:** lab-asm's words for `IF SZ` and `IF NOT SZ` must
  equal asm21k's for at least one form of each condition field above (g21k lane fixture). The decoder must not
  be checked only against lab-asm.

## 3. The sz flag: only BTST is observed

- **btst_r, btst_i** (0 ≤ p ≤ 127; btst_r outside that range: below): sz = 1 iff p > 31 or x[p] = 0; sv = (p > 31); ss = 0. This is DOMAIN_V10 §4,
  now **OBS**: 151 of 151 outputs (17 rows × 9 forms, counts 0…127) on the card.
- **Every other op that writes sz** (all other shifter ops of DOMAIN_V10 §1, and any later op whose rule writes
  sz): sz becomes **unknown** (`status.sz` = false, `unknown.sz` = true). Their DOMAIN_V10 readings were
  never observable and stay HYP. Making them unknown keeps every SZ condition on observed flags.
- **sv and ss:** unchanged from v0.15 (no condition reads them).
- **btst_r with p = s32(y) outside 0…127** (DOMAIN_V13 F5, unchanged): no register written, sz = 1, sv = 1,
  ss = 0, and **sz is known**. OBS: round 3 (p = 128, 256, −1, −32) and round 6 (p = −1, −128: SV = SZ = 1, SS = 0).
  btst_i keeps the DOMAIN_V10 domain 0 ≤ p ≤ 127 (no negative immediate count was observed).
- **Rulings (2026-12-30, oracle lane):** R16-1 is the btst_r rule above (Q16-1; an earlier draft of this file said
  p < 0 stays outside, which contradicted F5). R16-3: a taken nondelayed `IF NOT SZ CALL` at 0xFFFFFF behaves
  as the same CALL with any other true condition (R15-5 waiver, then the return-address check): SZ adds no rule.
- **Everything else is unchanged:** ops that do not write sz leave status.sz and unknown.sz as they are.

## 4. Types

- **`lab::v16`:**
  - Cond (§2);
  - Instruction, as lab::v13's with this Cond;
  - Loop and Machine, as lab::v13's with this Cond and Loop.
- **Reused from earlier versions:** Op, Dag, Error, Status and Region (lab::v13 / v11).
- **`decode`:** lab::v13::decode plus the COND codes 8 and 24 (§2).

## 5. Open (HV)

| item | what |
|---|---|
| HV-ssfr-a | SSFR −1 × −1: the sticky bits (MOS, MVS) with STKY clear at entry |
| HV-ssfr-tie | ties at other magnitudes (6 observed) |
| HV-sz-other | sz after the other shifter ops (lshift, ashift, rot, fext, …), so that they can become known |
| HV-cb7, HV-lbr, HV-h1x | as DOMAIN_V15 |
