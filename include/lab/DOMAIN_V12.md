# Contract v0.12 numeric and state domain (coordinator-owned, binding; D-039)

This builds on DOMAIN_V11 (and through it V10…V3.1, V2). Everything there still holds unless this file
changes it.
- **Why:** studio T3 rounds 1 and 2 (2026-12-28/29, OBS) measured the values of several forms the
  contract excluded. v0.12 brings in exactly those values, no more.
  - **Sources:** `integration/studio_kit/observed/t3-20261228-224105.tsv` (model
    `integration.studio.t3.model`) and `observed/t3r2-20261229-094758.tsv` (`integration.studio.t3r2.model`).
- **Flags:** for most of these forms the card's flags were not observed. v0.12 does not guess them: it
  marks them **unknown** (§1), and nothing in the lab may depend on an unknown flag.
- **Evidence classes:** OBS for every lifted value unless marked otherwise. Flag values that are not
  unknown follow the cited v0.3–v0.11 rule (DOC or HYP as recorded there).
- **No new forms.** Encodings, decoder, assembler and Op numbering are those of v0.11.

## 1. Unknown flags

- `Machine::unknown` is a `Status` with the same fields as `Machine::status`. `unknown.f = true` means
  the value of flag f is not known. The matching `status.f` is then **false** (canonical form, so
  Machine equality stays meaningful).
- **Writes:** when an op writes flag f, it writes either a known value (`status.f` = value,
  `unknown.f` = false) or an unknown one (`status.f` = false, `unknown.f` = true). §3 lists every
  unknown write.
- **Sticky flags** (aus avs aos ais mos mvs mus mis): new = old OR contribution, evaluated on known
  values only.
  - A known 1 contribution makes the flag known 1, whatever its old state (ruling O12-2).
  - A known 0 contribution changes nothing (an unknown flag stays unknown).
  - An unknown contribution leaves a known 1 known, and otherwise makes the flag unknown.
- **Reads, conditions:** a condition (DOMAIN_V3 "Conditions", including its `unsupported_state` checks)
  reads az, an, af and av.
  - Evaluate it for every assignment of the unknown flags among these four.
  - If every assignment gives the same supported outcome, use it.
  - Otherwise the instruction returns `unsupported_state` and changes nothing. This sits at the
    position of the condition in the DOMAIN_V8 §5 error order.
  - Example: after a FIX that produced +2³¹ (an unknown, af = 1 known), EQ is false and is evaluated
    normally, but LT is `unsupported_state`.
- **Reads, carry in (ruling O12-1):** add_ci_i32 and sub_ci_i32 read ac as their carry in.
  - If ac is unknown when such an op executes (after its condition is true), the op returns
    `unsupported_state` and changes nothing. It sits at the same position as the condition rule.
  - No lifted case makes ac unknown, so this arises only from an unknown set given as input.
- **No other in-scope instruction reads a flag.** Shifter and multiplier flags are not read by any
  contract condition, so unknown sv or mn only show up in the final state.
- **Carried flags:** an unknown flag that an op neither reads nor writes stays unknown, including through
  a false condition and through an error (atomicity).
- **Comparisons:** harnesses compare `status` and `unknown` both. A reference that does not model a
  flag must report it unknown, never guess it.
- **Initial state:** `unknown` is all false. Runner inputs may set it (§4).
- **Canonical form is required on entry (ruling A12-1):** if any `status.f` and `unknown.f` are both
  true, step() and execute() return `unsupported_state` and change nothing. This is checked right after
  the DOMAIN_V11 §2 MODE1 check.

## 2. Lifted domains (each replaces the cited exclusion; everything else in that rule stands)

| ID | Ops | v0.11 | v0.12 | Evidence |
|---|---|---|---|---|
| L1 | lshift_r, ashift_r, rot_r, or_lshift_r, or_ashift_r | −31 ≤ n ≤ 31 (V10 §3) | every n = s32(y) | OBS T3-S1 |
| L2 | bclr_r, bset_r, btgl_r | 0 ≤ p ≤ 127 (V10 §3) | every p = s32(y) | OBS T3-B1 |
| L3 | fdep_r, fdep_se_r, or_fdep_r, or_fdep_se_r, fext_r, fext_se_r | y[31:12] = 0, 1 ≤ len6, bit6 + len6 ≤ 32 (V10 §3) | every y | OBS T3-F1 |
| L4 | fix_f32, fix_by_f32, trunc_f32, trunc_by_f32 | rounded integer of magnitude 2³¹ excluded (V8 §4, O11-1) | the rounded integer may be +2³¹ or −2³¹ | OBS T3-X1 |
| L5 | trunc_f32, trunc_by_f32 | −1 < v < 0 excluded (V8 §4 amendment) | in domain | OBS T3 r2 (HV-truncneg) |
| L6 | add_f32, sub_f32, and the ALU part of mf_mul_add, mf_mul_sub, addsub_f32, mf_mul_addsub | exact sum/difference e = 0 rejected (V3 rule 2) | in domain under RND32 = 0 | OBS T3 r2 (zero sign); see §3 |
| L7 | mul_f32 and the multiplier part of mf_mul_* | zero product with a negative operand (−0) rejected (V3.1) | in domain under RND32 = 0 | OBS T3 r1/r2 |
| L8 | mf_mul_add, mf_mul_sub (rn = ra), mf_mul_addsub (rn = ra or rs) | an overflowing product rejects the instruction (V5 §2) | in domain under RND32 = 0 when the product is discarded | OBS T3 r2 (HV-prec) |
| L9 | dm_load_post, dm_store_post (Type 3), L ≠ 0 | \|M\| < L (V9) | also M = L | OBS T3 r2 (HV-circ) |
| L10 | dm_load_post6, dm_store_post6 (Type 4), L ≠ 0 | `unsupported_state` (V9, A9-2) | circular, with the Type 3 requirements and M = sext6(imm), \|M\| < L; M = L stays `unsupported_state` (ruling A12-3; only Type 3 M = L was observed) | OBS T3 r2 (HV-imm6wrap) |

- **Not lifted:**
  - every `_i` shifter form (the immediate counts and fields were not observed) and btst_r/btst_i
    outside V10 §3;
  - FIX/TRUNC results of magnitude above 2³¹;
  - −0 or other non-N0₄₀ operands (for example 5 × (−0));
  - L6/L7/L8 under RND32 = 1;
  - a discarded product that is tiny (rule 3) or has an operand outside N0₄₀;
  - M = −L;
  - every postmodify through I7 (HV-cb7).
- **Order:** the lifted cases are checked where the old exclusion was; error order unchanged.
- **Modes:** L1–L5, L9 and L10 apply under every MODE1 that passes DOMAIN_V11 §2. The conversion result
  depends only on v, so L4/L5 hold under RND32 = 1 too; the evidence is OBS at RND32 = 0. L6–L8 are
  limited to RND32 = 0.

## 3. Results and flags of the lifted cases

All arithmetic on 32-bit words; x = R[rx], z = the old R[rn] for OR forms.

- **L1 (T3-S1)**, n = s32(y):
  - **Values:**
    - lshift = 0 when |n| ≥ 32, else as V10.
    - ashift = 0 when n ≥ 32; when n ≤ −32 it is 0xFFFFFFFF if x[31] = 1, else 0.
    - rot: rotate left by n mod 32 (the mathematical modulus, 0…31).
    - OR forms: z | the value, also when the value is 0.
  - **Flags:** sz = (final R[rn] = 0) and ss = 0, as V10. rot has sv = 0, as V10. lshift/ashift and
    their OR forms with |n| ≥ 32 have **sv unknown** (HV-shsv); with |n| ≤ 31, sv is as V10.
- **L2 (T3-B1)**, p = s32(y):
  - **Values:** p outside 0…31 → R[rn] = x.
  - **Flags:** sz = (R[rn] = 0). sv = 1 for 32 ≤ p ≤ 127 (V10). For p < 0 or p > 127, **sv is unknown**
    (HV-bitneg).
- **L3 (T3-F1):**
  - **Fields:** bit6 = y[5:0], len6 = y[11:6], and y[31:12] is ignored. w = min(len6, 32).
    - If w = 0 or bit6 ≥ 32, every field op yields 0 (OR forms: z).
    - Otherwise f = x[w−1:0]:
      - fdep = (f << bit6) mod 2³².
      - fdep_se = (sext_w(f) << bit6) mod 2³², where sext_w sign-extends from bit w−1 (no change when
        w = 32).
      - k = min(w, 32 − bit6); fext = (x >> bit6) & (2ᵏ − 1).
      - fext_se = fext sign-extended from bit w − 1 when k = w and w < 32, else fext.
      - OR forms: z | the fdep / fdep_se value.
  - **Flags:** sz = (final R[rn] = 0) and ss = 0. sv is as V10 (0) inside the V10 §3 domain; outside it,
    **sv is unknown** (HV-fd flags).
    - "Outside" includes y[31:12] ≠ 0 with bit6 and len6 in range (ruling A12-6).
- **L4 (T3-X1):** R = v rounded as V8 §4 (FIX: nearest even; TRUNC: toward zero). If R = +2³¹ the result
  is **0xFFFFFFFF**; if R = −2³¹ it is **0x80000000**. Other values as before. x = 0.
  - **Flags:**
    - Known: az = 0, af = 1, ac = as = 0 (TR p. B-40: AC, AS "Cleared").
    - an = 1 when R = −2³¹, **unknown** when R = +2³¹.
    - **av and ai are unknown**, and **avs and ais are unknown** unless already 1 (ruling D12-1).
  - **TR check (DOC, TR rev 2.0 pp. B-39/B-40, read 2026-12-29):**
    - The +2³¹ value agrees: without saturation "a result that overflows returns a floating-point
      result of all 1s", whose 32-bit field is 0xFFFFFFFF.
    - TR p. B-40 sets AI when the result overflows (saturation off), so AI is not 0. It is unknown until
      observed (HV-fix40edge).
    - For −2³¹ the TR is ambiguous. Its AV rule (exponent + bias > 157) calls the conversion an
      overflow, yet the card returns the exact value 0x80000000. OBS governs the value; av stays
      unknown.
    - TRUNC "always truncates toward 0" (p. B-39) agrees with L5.
- **L5:** r = 0, x = 0. The DOMAIN_V8 lower bound stays: v must be 0 or |v| ≥ 2⁻¹²⁶ (ruling A12-5), so
  for example TRUNC −1.0 BY −127 is still `unsupported_number`. Flags are the V8 §4 rule on r: az = 1, an = 0, av = ac = as = ai = 0, af = 1; STKY
  unchanged.
- **L6:** operands in N0₄₀, e = 0 exactly → **+0** (r = 0, x = 0).
  - **Dual forms (addsub_f32, mf_mul_addsub; ruling A12-4):** each result follows L6 or the old rules,
    and the flags combine by the DOMAIN_V4 rule: az = az_sum ∨ az_diff, an = an_sum ∨ an_diff, and so
    on.
    - Example: F8 = F12 = −1.0 gives −2.0 and +0, with az = 1 and an = 1.
  - **Flags:** az = 1, an = 0, av = ac = as = ai = 0, af = 1. STKY unchanged (aus too: an exact zero is
    not a denormal).
    - This is the DOMAIN_V3 add/sub row (az = 0 there only because zero sums were excluded) with az
      read as "result is zero" (TR B-section AZ text).
    - az and an of an exact zero sum were never observed, so this reading is HYP (HV-zsum).
  - **Evidence:** OBS on 5 + (−5) and −5 + 5. That every exact zero sum is +0 is HYP, the IEEE 754
    round-to-nearest rule (new check HV-zsum).
- **L7:** operands in N0₄₀, e = 0, exactly one operand negative (the other +0) → **−0** (r = 0x80000000,
  x = 0).
  - **Flags:** **mn unknown**; mv = mu = mi = 0, as for +0 products (V3.1, HV-zero). STKY unchanged.
  - −0 is outside N0₄₀, so every later float consumer of that register still rejects it.
- **L8:** the product is computed. If it would be rejected only by rule 4 (|RN₃₂(e)| above the largest
  finite F40), the product is discarded and the ALU result is written as V5 §2.
  - **Flags:** mn, mv, mu, mi are **unknown**. mos is unchanged; mvs, mus, mis become **unknown** unless
    already 1. ALU flags as usual.
  - A discarded −0 product is L7 (mn unknown), and the sum is written.
- **L9:** I' = I + M − L when I + M ≥ B + L (UM 4-10), so M = L gives I' = I. The access address is I.
- **L10:** as a Type 3 circular postmodify with M = sext6(imm). Access address I, then I' per UM 4-10.
  - I7 stays `unsupported_state`.
- **DAG ops write no flags** (L9, L10).

## 4. Text encodings

- **Runner state field** `UNK=HEX6` (integration probes): the unknown set as a bitmask in the `st=` bit
  order of DOMAIN_V10 §5 (bit 0 az … bit 21 ss).
  - Absent means all known. Output lines print `UNK=` only when it is nonzero, so v0.11 consumers keep
    working.
  - Field names, in that order: az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis sv sz ss.
- **Oracle ops schema lab.v12ops.v1:** lab.v11ops.v1 plus an `unknown` list (names) in `in` and in
  `result`. Error rows as before.
  - **Coverage:**
    - every L-case in both directions of its old bound;
    - each `unknown` flag both produced and absorbed (a later known write clears it; a sticky stays
      known if already 1);
    - every condition read with each of az, an, af, av unknown, covering both outcomes (same / differ);
    - the "not lifted" list of §2 still rejected;
    - L6/L7/L8 under RND32 = 1 still rejected.

## 5. Equivalence with v0.11

For every Machine with `unknown` all false and every instruction, v0.12 and v0.11 agree on error,
registers, memory and status wherever v0.11 returns something other than `unsupported_number` /
`unsupported_state`.

## 6. Hardware checks

| ID | Check |
|---|---|
| HV-zsum | more exact zero sums (1.5 − 1.5, +0 + +0, large and tiny magnitudes) give +0 |
| HV-shsv, HV-bitneg, HV-fd (flags) | sv after the L1–L3 cases (needs an SV condition; round 3) |
| HV-fix40edge (flags) | av, an, avs after FIX/TRUNC to ±2³¹ (needs the AV condition or an ASTAT store) |
| HV-zero, HV-prec (flags) | mn of a −0 product; multiplier flags of a discarded overflowing product |
