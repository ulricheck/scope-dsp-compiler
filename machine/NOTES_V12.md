# Machine lane notes, contract v0.12 (D-039)

`lab::v12::execute`, `step` and `run` live in `machine/execute_v12.cpp`. They follow
`include/lab/DOMAIN_V12.md` and `include/lab/contract_v12.hpp` at coord/v12 33ef08a (D-039), on top of
DOMAIN_V11 … V2. Everything not listed here is as in NOTES_V11.md and earlier notes. The v0.1 to v0.11
sources and tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`, short quotes only): UM = User's Manual
rev 2.0 (sha256 f13a9673…), TR = Technical Reference rev 2.0 (2395faeb…), both in `~/sharc-manuals`.
OBS = `integration/studio_kit/observed/t3-20261228-224105.tsv` and `t3r2-20261229-094758.tsv`, read as data
only (the probe mapping of the shifter, bit, field and t3_prec rows is plain from the table; the
`*_model.py` files, `oracle/` and the rest of `integration/` were not read).

## API and implementation

- Unchanged signatures (contract_v12.hpp). New state `Machine::unknown`. `lab::v12::decode` is
  `lab::v11::decode`; step() decodes with it (the tests use the v11 stub decoder, tag 0xDE).
- `execute_v12.cpp` is `execute_v11.cpp` copied into `lab::v12` with these changes:
  - **Flags** (`struct Flags { Status v, u; }`): every flag write in every op goes through
    `set` (known: v = b, u = 0), `unk` (v = 0, u = 1), `sticky` (known contribution: 1 sets a known 1,
    0 changes nothing) or `sticky_unk` (unknown contribution: a known 1 stays, otherwise unknown). Ops
    write exactly the flags they wrote in v0.11, so "known writes clear unknown" holds by construction
    and unwritten flags keep their unknown bit.
  - **Conditions**: `evaluate(c, status, unknown)` enumerates every assignment of the unknown flags among
    az, an, af, av (at most 16), applies the v0.11 rule (`evaluate_known`, DOMAIN_V3 "Conditions" with
    the az∧an and ¬af∧av `unsupported_state` checks), and returns the common outcome, or "unknown" →
    `unsupported_state` if any assignment is unsupported or two outcomes differ. TRUE reads nothing. It is
    used at the same place as in v0.11 (step 4), for computes, branches, ELSE computes, and in step()'s
    pc-bound pre-check (an indeterminate nondelayed jump counts as not taken there, as v0.11 does for
    its `unsupported_state` conditions).
  - The float helpers report why a v0.11 operation is out of domain (`Rej`: operand, zero, negzero,
    tiny, overflow), so L6/L7/L8 lift exactly rules 2 and 4 under RND32 = 0 and nothing else.
  - FIX/TRUNC accept a biased exponent e ≤ 158 and return |R| ≤ 2³¹ (L4); TRUNC of −1 < v < 0 is 0
    (L5).
  - The shifter register forms (not btst_r) take every Ry (L1–L3); the `_i` forms and btst_r keep the
    V10 §3 domain.
  - `post_index` admits Type 3 M = L (L9) and Type 4 with L ≠ 0 (L10).
  - Atomicity as before: computes run on a copy of r, x, status and unknown and commit on success.

## Rules relied on (DOMAIN_V12 section → code, with the DOC / OBS behind it)

| Rule | DOMAIN_V12 | Code | DOC / OBS |
|---|---|---|---|
| unknown state, canonical form | §1 "Unknown flags" | `Flags`, `canonical()` | — (contract) |
| known / unknown writes, sticky rule | §1 "Writes", "Sticky flags" | `Flags::set/unk/sticky/sticky_unk` | — |
| condition over unknown az an af av | §1 "Reads, conditions"; DOMAIN_V3 "Conditions"; D-020 | `evaluate` | UM p. 3-15 Table 3-4 (as v0.3) |
| error position of the condition | §1; DOMAIN_V8 §5 step 5 | `exec_impl`, `branch` | — |
| L1 values, sv unknown for \|n\| ≥ 32 | §2 L1, §3 L1 | `shifter` | OBS T3-S1 (t3_shift rows); TR p. B-65 SV "shifted to the left by more than 0" (not used: unknown) |
| L2 values, sv unknown for p < 0 or p > 127 | §2 L2, §3 L2 | `shifter` | OBS T3-B1 (t3_bit rows); TR p. B-70 BCLR "greater than 31 or less than 0, no bits are cleared", SV "greater than 31" |
| L3 values (w, k, sext_w), sv unknown outside V10 §3 | §2 L3, §3 L3 | `field_l3`, `shifter` | OBS T3-F1 (t3_fd rows); TR pp. B-75…B-85 (SV "len6 + bit6 > 32" for FEXT, not used) |
| L4 ±2³¹ → 0xFFFFFFFF / 0x80000000, an / av / avs | §2 L4, §3 L4 | `f40_to_i32`, `compute_v8` | OBS T3-X1; TR p. B-39 "a result that overflows returns … all 1s" (see D12-1) |
| L5 TRUNC −1 < v < 0 → 0 | §2 L5, §3 L5 | `f40_to_i32` | OBS T3 r2 trunc_m0p25 / m0p5 / m0p75; TR p. B-39 "TRUNC … always truncates toward 0" |
| L6 exact zero sum → +0 (RND32 = 0), az = 1 | §2 L6, §3 L6 | `compute` add/sub, `multifunction` | OBS t3r2 sum_x_negx / sum_negx_x; HYP (HV-zsum) beyond them |
| dual ALU flags ORed | DOMAIN_V4 "Status", UM p. 2-50 | `multifunction` | see A12-4 |
| L7 −0 product (RND32 = 0), mn unknown | §2 L7, §3 L7 | `compute` mul, `multifunction` | OBS prod_neg_p0 / prod_pos_m0 |
| L8 discarded overflowing product | §2 L8, §3 L8; DOMAIN_V5 §2 | `multifunction` | OBS t3_prec ovf / negzero / c_sum |
| L9 Type 3 M = L | §2 L9, §3 L9; DOMAIN_V9 §3 | `post_index` | OBS t3_dagc m_eq_l; UM p. 4-10 (I + M − L when I + M ≥ B + L) |
| L10 Type 4 circular, \|M\| < L, I7 excluded | §2 L10, §3 L10; DOMAIN_V9 §3 | `post_index`, `dag_move` | OBS t3_dagi imm_l4_*; UM p. 4-10 |
| "not lifted" list | §2 | each site above | — |
| v0.11 equivalence | §5 | the whole file | TEST machine.v12.v11same, machine.v12.v11vec.*, machine.v12.v10vec.* |

## Error precedence

The v0.11 order (NOTES_V11.md) with:
- **0** a required-0 MODE1 bit → `unsupported_state` (v0.11);
- **0b (new)** a non-canonical flag state (some f with `status.f` and `unknown.f`) → `unsupported_state`,
  in execute() and step() right after 0 (before step()'s pc bound, PM lookup and decode). See A12-1;
- **4** the condition: indeterminate over the unknown flags → `unsupported_state` (same place as the
  v0.3 `unsupported_state` checks);
- **5 (new, carry ops)** add_ci_i32 / sub_ci_i32 with AC unknown → `unsupported_state` when the compute
  runs (after a true condition; standalone or cop). See A12-2;
- lifted cases are checked where the old exclusions were (§2 "Order").

## Coordinator rulings (coord/v12 7b30ffc) and how the code meets them

The rulings arrived after the first commit (c2e833d). No change to execute_v12.cpp was needed; tests were
added (machine.v12.unknown, `o12_rulings`). 7b30ffc does **not** fast-forward lab/machine (it is a
sibling of c2e833d on top of 33ef08a), so it is not merged here; it changes only DOMAIN_V12.md and
integration/.
- **O12-1** (resolves A12-2): add_ci_i32 / sub_ci_i32 with ac unknown, condition true →
  `unsupported_state`, nothing changed. The check is the first thing the compute does after the
  condition; these ops have no other domain check, so it is observably at the condition's position.
  Tested standalone, with a false and an indeterminate condition, as an ELSE cop (run and not run) and
  through step().
- **O12-2**: `Flags::sticky` (known contribution: 1 → known 1 whatever the old state, 0 → no change) and
  `Flags::sticky_unk` (unknown contribution: known 1 stays, otherwise unknown). Tested for old 0 / 1 /
  unknown × contribution 0 / 1 / unknown (aos via add_i32, avs via FIX, mvs mus mis via L8).
- **Carried flags**: unknown flags not written survive a false condition and an error (tested).
- **Modes**: L1–L5, L9, L10 have no MODE1 test in the code; L6–L8 test `!rnd32`. L4/L5 tested under
  RND32 = 1 and MODE1 = 0x14FC.
- **addsub_f32 az** = OR of both parts (A12-4's az half confirmed; the an half follows the same V4 rule).
- **UNK=HEX6**: integration only; the bit order is the `fields` order of tests/check_v12.hpp.

## Coordinator rulings (coord/v12 7b06b53)

- A12-1, A12-3, A12-4, A12-5, A12-6 accepted as implemented; A12-2 = O12-1; A12-7 noted.
- **D12-1 is now a contract change and is implemented:** at R = ±2³¹ (L4) ai is unknown and ais is
  unknown unless already 1 (`compute_v8`, FIX/TRUNC); ac = as = 0 stay known. Tested in
  machine.v12.lifted (every FIX/TRUNC form, both RND32 values, ais already 1 stays known 1) and
  machine.v12.unknown (§1 example, ais with old 0 / 1 / unknown).
- O12-2: a known 1 contribution into an unknown sticky gives a known 1. In scope only aos has a known-1
  writer (the fixed-point overflow of add_i32, sub_i32, add_ci_i32, sub_ci_i32); tested for all four.
- 7b06b53 (and 7b30ffc) do not fast-forward lab/machine (siblings of c2e833d on 33ef08a); not merged.

## Ambiguities and under-specified points (each with a minimal example)

Where a point was open I implemented the conservative reading (reject or unknown) and did not invent a value.

- **A12-1 (non-canonical input).** §1 says `status.f` "is then false" but not what an input Machine with
  `status.f = unknown.f = true` means. **Implemented:** `unsupported_state`, nothing changed, checked
  right after the MODE1 rule. Example: `Machine m; m.status.az = m.unknown.az = true;` execute(`nop`) →
  `unsupported_state`. If the coordinator prefers "unknown wins" (normalise), it is a one-line change.
- **A12-2 (AC is read; resolved by O12-1, same behaviour).** §1 says "No other in-scope instruction reads a flag", but add_ci_i32 and
  sub_ci_i32 read AC (DOMAIN_V8 §2, c = AC). No v0.12 op makes AC unknown, but runner input can (§4
  `UNK=ac`). **Implemented:** `unsupported_state` when the op runs with AC unknown (the result
  differs for AC = 0 / 1). Example: `UNK=ac`, `R3 = R1 + R2 + CI` → `unsupported_state`; with a false
  condition → ok, no change; sub_i32 does not read AC and writes it known.
- **A12-3 (Type 4 M = L).** §2 L10 says "with the Type 3 requirements and M = sext6(imm), \|M\| < L", while
  Type 3 itself now admits M = L. **Implemented:** the explicit \|M\| < L, so Type 4 M = L stays
  `unsupported_state`. Example: L1 = 4, B1 = I1 = 0x1000, `R5 = DM(I1, 4)` (Type 4, imm = 4) →
  `unsupported_state` (Type 3 with M1 = 4: ok, I1 unchanged).
- **A12-4 (dual ALU flags with one zero part).** L6 gives az = 1, an = 0 for an exact zero sum; DOMAIN_V4
  ORs the two ALU results' flags for addsub_f32 / mf_mul_addsub, and §2 keeps "everything else in that
  rule". **Implemented:** az = az(a) ∨ az(s), an = an(a) ∨ an(s). Example (RND32 = 0): F8 = F12 = −1.0,
  `F2 = F8 + F12, F3 = F8 − F12` → F2 = −2.0, F3 = +0, az = 1, **an = 1**. A literal reading of the L6
  flag list (an = 0) would differ; please confirm. (Both parts zero only for +0 ± +0: az = 1, an = 0.)
- **A12-5 (L5 and the lower bound).** §2 L5 says "−1 < v < 0 … in domain"; the DOMAIN_V8 §4 lower bound
  2⁻¹²⁶ ≤ \|v\| is not mentioned. **Implemented:** the lower bound stands (§2 "everything else in that rule
  stands"): a tiny negative v is still `unsupported_number`. Example: F1 = −1.0, R2 = −127,
  `R3 = TRUNC F1 BY R2` (v = −2⁻¹²⁷) → `unsupported_number`; R2 = −126 → 0.
- **A12-6 (L3 sv with only y[31:12] ≠ 0).** §3 L3: sv "is as V10 (0) inside the V10 §3 domain; outside
  it, sv is unknown". The V10 §3 domain includes y[31:12] = 0, so **implemented:** sv unknown whenever
  y[31:12] ≠ 0, even if bit6 / len6 alone are in range. Example: `R3 = FEXT R1 BY R2`, R2 = 0x00001204 →
  value as for 0x204, sv unknown.
- **A12-7 (indeterminate condition in step()'s pc-bound pre-check).** Not new: a nondelayed jump whose
  condition is indeterminate counts as "not taken" for the pc + 1 bound, so at pc = 2²⁴ − 1 step()
  returns `bad_address` before execute() would return `unsupported_state` — the v0.11 behaviour for
  the az∧an / ¬af∧av cases. Recorded for the oracle's kernel rows only.

## Documentation notes (no rule changed)

- **D12-1 (FIX/TRUNC at ±2³¹ vs TR pp. B-39/B-40; ruled at 7b06b53: ai / ais unknown, implemented).** The manuals are on this host (DOMAIN_V12 L4 says
  they were not). TR p. B-39, non-saturating mode: "an Infinity input or a result that overflows returns a
  floating-point result of all 1s"; that matches OBS 0xFFFFFFFF for +2³¹. For −2³¹ the TR AV rule (p.
  B-40, "floating-point exponent + scale bias is > 157") also calls the conversion an overflow, yet OBS
  gives 0x80000000; whether "a result that overflows" covers −2³¹ is not stated. **AI:** TR p. B-40 says
  AI is "Set if … when saturation mode is not set, either input is an Infinity or the result overflows".
  DOMAIN_V12 L4 fixes ai = 0 (known). Implemented as DOMAIN_V12 says (ai = 0), but I recommend making
  ai **unknown** at R = +2³¹ (and at −2³¹) until HV-fix40edge observes it. Example: `R3 = FIX F1`,
  F1 = 0x4F000000 → R3 = 0xFFFFFFFF, ai = 0 (contract) vs AI = 1 (TR reading).
- The TR states sv values that v0.12 leaves unknown (LSHIFT p. B-65 "shifted to the left by more than 0";
  BCLR p. B-70 "bit position is greater than 31"; FEXT "len6 + bit6 > 32"). Unknown is the contract
  choice (not observed); these are the values HV-shsv / HV-bitneg / HV-fd should check.

## Tests (machine.v12.*)

| Test | What |
|---|---|
| machine.v12.lifted | every L-case on both sides of its bound (hand-derived, plus the OBS shifter / bit / field / t3_prec rows): L1 n = ±31 / ±32 / INT_MIN, rot mod 32; L2 p = 31 / 32 / 127 / 128 / −1; L3 bit6 + len6 = 32 / 33, len6 = 0 / > 32, bit6 ≥ 32, y[31:12] ≠ 0, fext_se and fdep_se clipping; L4 FIX / TRUNC (BY) at exactly ±2³¹ and the next F40 value beyond, 2³¹ − 128, the 40-bit 2³¹ − ½ (O11-1), both RND32; L5 −0.25 / −0.5 / −0.75 / −(1 − 2⁻²⁴) / −2⁻¹²⁶; L6 add / sub / mf / addsub zero sums (incl. +0 + +0, 40-bit operands) and a one-ulp non-zero; L7 −0 products, later consumers reject −0; L8 mf_mul_add / sub / addsub with rn = ra and rn = rs, overflowing and −0 discarded products, rn ≠ ra, tiny / −0 / ∞ operand, largest finite product; L9 M = L, M = −L, \|M\| > L, L = 1; L10 +1 / −1 / +3 wraps, \|M\| = L, I outside, B + L > 2³², L > 2³¹ − 1, I7, L = 0; the `_i` forms and btst_r still rejected; RND32 = 1 variants of L6–L8 rejected; run() and a cop |
| machine.v12.unknown | 16 flag states × 6 conditions × 3 forms (conditional compute, conditional jump, ELSE compute) against a hand-derived table, covering az / an / af / av unknown alone and together, same outcome and indeterminate; the §1 FIX example; error order (unsupported, bad_register, bad_sequence, loop-active branch, before unsupported_number, before a branch range error); produced and absorbed sv / an / av / mn / mv / mu / mi; avs, mvs, mus, mis stay unknown; a known 1 sticky stays known; aos with a known 1 / 0 contribution; A12-1 for all 22 fields (execute, step, run); A12-2; a step/run program |
| machine.v12.brute | 300000 seeded cases (seed 21065), all 14 register-form shifter ops on random canonical flag states, against an independent bit-by-bit formula of L1–L3 (values, sz, ss, sv known / unknown); ~83 % of the cases are lifted |
| machine.v12.v11same | 250000 seeded cases (seed 21065): half gen10 instructions, half aimed at the lifted bounds (9 families), random MODE1 and extension bytes; execute() and step() of lab::v12 vs the real lab::v11, §5 equality where v0.11 is not unsupported_*, atomic errors otherwise; coverage guard (≥ 500 equal and ≥ 200 lifted rows per family) |
| machine.v12.v11vec.{rnd32,mode1,random,v10same} | the machine.v11.* sources linked against tests/v11vec_adapter_v12.cpp: every execute/step/run call runs lab::v12 and the frozen v0.11 code (execute_v11.cpp compiled again as lab::v11ref) with the §5 check |
| machine.v12.v10vec.{shift,cop,fields,random} | the machine.v10.* sources through v10vec_adapter_v11.cpp and the same v12 adapter |

## Mutation check (TEST, 15 mutants of execute_v12.cpp, each caught)

| Mutant | Caught by |
|---|---|
| M1 sticky_unk ignores an existing known 1 | lifted, unknown |
| M2 conditions ignore unknown flags | unknown |
| M3 L6 also under RND32 = 1 | lifted |
| M4 L8 discards without rn = ra / rs | lifted |
| M5 Type 3 M = −L admitted | static_assert |
| M6 L1 sv known (n > 0) for \|n\| ≥ 32 | lifted, unknown, brute |
| M7 fext_se sign-extends a clipped field | static_assert |
| M8 L4 +2³¹ → 0x7FFFFFFF | static_assert |
| M9 canonical check dropped in execute() | unknown |
| M10 unknown AC read allowed | unknown |
| M11 Type 4 M = L admitted | static_assert |
| M12 a known write keeps the unknown bit | lifted, unknown, brute |
| M13 L7 mn known 0 | lifted |
| M14 L5 TRUNC of −1 < v < 0 still rejected | static_assert |
| M15 L4 avs left unchanged | lifted, unknown |
| M16 the `*_i` bit ops (bclr_i, bset_i, btgl_i) lifted for p < 0 (the integration.v12.ops finding) | lifted, v11same (after the fix below) |

### Bug found by integration.v12.ops (fixed)

`shifter()` rejected an out-of-V10 bit position only for btst; bclr_i / bset_i / btgl_i with
DATA8 = 0xff (p = −1) or 0x80 (p = −128) returned ok, but §2 does not lift the `_i` forms. Fixed: the
bit-op case now rejects `!v10` for btst and for every `_i` form, as the shift and field cases do.
Example: `bset_i rn=2 rx=0 imm=fff`, R0 = 0x12345678 → `unsupported_number` (v0.11, oracle, and now v0.12).
Why the tests missed it:
- machine.v12.lifted checked the `_i` shift and field forms, but not the `_i` bit ops;
- machine.v12.v11same and the v11vec / v10vec adapters accept any v12 result where v0.11 returns
  unsupported_*, because §5 allows lifted cases there, so a wrong lift was counted as "lifted";
- the v11same F_BIT family drew only `_r` ops.
Added: `_i` bit-op vectors in machine.v12.lifted (p = −1, −128 rejected; p = 0, 31, 32, 127 accepted,
with values and sv); the F_BIT family now also draws bclr_i / bset_i / btgl_i; and v11same now fails if
an `_i` shifter form gets a different result in v12 than in v0.11 where v0.11 rejects it (no `_i` form
is lifted).
