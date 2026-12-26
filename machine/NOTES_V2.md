# Machine lane notes, G3 (contract v0.2)

`lab::v2::execute`, `lab::v2::step` and `lab::v2::run` live in
`machine/execute_v2.cpp`. The binding semantics are in `include/lab/DOMAIN_V2.md`
(coordinator, main 8bce7ba). This file records the manual confirmations, the
choices DOMAIN_V2 leaves to the lane, and the projection. v0.1 `lab::execute`
(execute.cpp) is unchanged. v2 `mul_f32` calls it on a scratch `lab::State`,
so the domain is the same by construction.

Manual references (DOC, ~/sharc-manuals, printed page numbers):
- UM = ADSP-21065L SHARC DSP User's Manual, sha256 f13a9673…b5ef
- TR = ADSP-21065L SHARC DSP Technical Reference, sha256 2395faeb…4c69

The manual text was read through `pdftotext -layout` in a scratch directory. It
is not committed.

## Manual confirmation of DOMAIN_V2

| DOMAIN_V2 claim | Manual | Verdict |
|---|---|---|
| Signed fractional inputs: the product is shifted left by one (M = 2P) | UM p. 2-27: "If both inputs are fractional and signed, the Multiplier automatically shifts the result left one bit to remove the redundant sign bit" | confirmed |
| 1.63 result in MR bits 63:0, Rn gets bits 63:32 | UM p. 2-28 Fig. 2-2 (fractional result in 63:0, overflow in 79:64) and its text "bits 63:32 for a fraction result"; TR p. B-54 Function, same wording | confirmed |
| Extension (8 LSBs) zero | UM p. 2-28 "zero-fills the eight LSBs"; TR p. B-54 "The floating-point extension field in Rn is set to all 0s"; UM p. 2-7 fixed-point format | confirmed |
| Round to nearest at bit 32 for (…R) | UM p. 2-31, top (section "Rounding MR Register" starts on p. 2-30): "rounds the 80-bit MR value to nearest at bit 32; that is, at the MR1-MR0 boundary"; TR p. B-52 Table B-4 "(R) rounded-to-nearest"; TR p. B-54 "If rounding is specified (fractional data only), the result is rounded" | confirmed. Citation detail: the sentence is printed on p. 2-31, not 2-30 |
| Tie rule not stated | UM pp. 2-28 to 2-33 and TR p. B-54 give no tie rule for fixed-point fractions | confirmed, so (b) is excluded |
| TRUNC does not affect fixed-point multiplier rounding | UM p. 2-32 (after Table 2-7): "the Multiplier performs the round-to-nearest operation only … reads only the upper bits … implicitly rounding-to-zero" | confirmed. The wording is self-contradictory taken alone; read with p. 2-28 ("Otherwise … truncates") it means the mode bit is not used and (…R) or its absence decides |
| MN = result negative | TR p. B-54; UM p. 2-35 "Multiplier Negative Flag" | confirmed. Outside (c), "result" is unambiguous: R and MR have the same sign, except T = −1, F = 0, which gives R = −1 and is negative either way |
| MV = 0 outside (a) | UM p. 2-35 Table 2-10: fractional two's complement, upper 17 bits of MR (79:63) not all equal. Outside (a), \|M\| < 2^63, so bits 79:63 are a sign extension and MV = 0 (also after rounding, see below) | confirmed against UM. **TR p. B-54 says 33 upper bits** for a signed fractional result (see Disagreements) |
| MU region = T ∈ {0, −1} and F ≠ 0 | UM p. 2-37 Table 2-11 and TR p. B-54: "upper 48 bits of MR (79:32) all 0s or all 1s and lower 32 bits not all 0s". With MR sign-extended, upper 48 bits all 0 or all 1 ⇔ T ∈ {0, −1} | confirmed. Neither source says whether MU uses the value before or after rounding, so (c) is excluded |
| MI = 0 | TR p. B-54 "MI Cleared" | confirmed |
| Sticky bits unchanged | UM p. 2-34 Table 2-9: "Once set, a sticky flag remains high until it is explicitly cleared". MOS is set together with MV (UM p. 2-35 Table 2-10 title "MR values that set the MV and MOS flags"), MUS with MU (UM p. 2-36, Table 2-11). Both are 0 in the domain | confirmed |
| Rn= form does not write MR | TR p. B-54 Function: "placed either in the fixed-point field in register Rn **or** one of the MR accumulation registers" | confirmed. The Machine has no MR, so nothing is projected |
| Type 15: premodify, I not updated, 32-bit modifier | TR p. A-64 (Type 15 function text, printed on the page before the opcode figure on p. A-65): "The I register is premodified with an immediate value … The I register is not updated. Data memory address modifiers are 32 bits wide" | confirmed (the text is on p. A-64, the bit figure on p. A-65) |
| L register and premodify | UM p. 4-6: "Neither the L register nor modulo logic affect a premodified address. Premodify addressing is always linear, never circular." | DOMAIN_V2 rejects L ≠ 0 with `unsupported_state`. That is stricter than the manual, a conservative lab exclusion and not a contradiction (see Disagreements) |
| 32-bit DM data into the 40-bit register | UM p. 5-11: "Thirty-two-bit fixed-point and 32-bit single-precision floating-point data is aligned to the upper 32 bits of the DM Data bus"; UM p. 2-8 register writes fill the 8 LSBs with zeros (computation units) | consistent with r[rn] = dm[A] and extension 0, **if** the DM block holds 32-bit words (see Unmodelled) |
| Delayed branch: the two following instructions execute, then the target | UM p. 3-17: "In a delayed branch, the processor executes the two instructions that immediately follow the branch instruction"; UM p. 3-19 Table 3-7 (execute stage n, n+1, n+2, j) and its text | confirmed |
| Jump in a delay slot is outside the model | UM p. 3-21: "You cannot have a jump, call, or return after a jump in a delay branch". The hardware then does something defined but surprising (it jumps to the second target and drops a slot), so `bad_sequence` is the right lab answer | consistent |

## Disagreements and notes for the coordinator

1. **MV bit count, UM against TR (DOC conflict, no effect on the domain).** UM
   p. 2-35 Table 2-10 gives 17 upper MR bits for signed fractional. TR p. B-54
   gives 33. Taken literally, 33 bits (79:47) would set MV for any
   \|M\| ≥ 2^47, for example 0.5·0.5. That is implausible, and it conflicts with
   UM. DOMAIN_V2's MV = 0 follows UM. If TR were right, every kernel vector
   with \|M\| ≥ 2^47 would have MV = 1 and MOS set. Minimal example: x = y =
   0x40000000 gives M = 2^61, MV = 0 per UM, MV = 1 per TR read literally.
   Needs OBS to settle. HYP: TR typo.
2. **L ≠ 0 is stricter than the manual.** UM p. 4-6 says premodify ignores L.
   Rejecting is safe, but it is a lab choice, not processor behaviour. The
   kernel uses L7 = 0, so nothing changes for G3.
3. **Bit-reverse mode (BR0, MODE1 bit 1) affects premodify addresses through
   I0** (UM p. 4-13 to 4-14, "affects both premodify and postmodify
   operations"). The Machine has no MODE1, so A = I0 + imm assumes BR0 = 0.
   The kernel uses I7, which bit-reversal never affects (I0 and I8 only).
   Consider `unsupported_state` for ireg 0 once MODE1 is modelled.
4. **Older-silicon premodify restriction.** UM p. 4-6 refers to "restrictions
   on the use of premodify addressing operations" for older silicon, "see
   Memory Organization, p. 5-16". The text at p. 5-16 in this revision states
   no such restriction. The chip revision (D-012, "-0.3") is not mapped to
   silicon errata. HYP: no restriction applies. Falsify with the ADI anomaly
   list for the 21065L.
5. **Contract compile defect.** `lab::v2::Region` has no `operator==`, so
   `Machine`'s defaulted `operator==` cannot be used. GCC 13 gives a hard error
   when it is called. Minimal example:
   `#include "lab/contract_v2.hpp"` then `lab::v2::Machine a, b; return a == b;`
   gives "no match for operator== (const Region, const Region)". Suggested fix:
   `friend bool operator==(const Region&, const Region&) = default;` in Region.
   The machine tests work around it with an explicit field-wise `mt2::same`.
6. **Full-scale Vol hits a tie for two inputs.** With Vol = 0x7FFFFFFF,
   M = In·2^32 − 2·In, so F = 2^31 ⇔ In ≡ 2^30 (mod 2^31), that is
   In ∈ {0x40000000, 0xC0000000} (±0.5). Those vectors are `unsupported_number`
   by (b). The oracle's kernel vectors should expect that. This is a property
   of DOMAIN_V2, not a disagreement.

## SSFR proof sketch

Let x, y be int32 values and P = x·y. Then \|P\| ≤ 2^62, with equality only for
x = y = −2^31, which is (a) and rejected first. So M = 2P lies in
(−2^63, 2^63) and fits int64. The code forms M as uint64 (two's complement,
no signed overflow), F = M mod 2^32 and T = M >> 32 as uint32.

- (b) F = 2^31; (c) T ∈ {0, 0xFFFFFFFF} and F ≠ 0. These are DOMAIN_V2's
  conditions taken literally.
- R = T + (F > 2^31) mod 2^32. **No wrap:** T = 2^31 − 1 means
  M ≥ 2^63 − 2^32. The largest M outside (a) is 2·2^31·(2^31 − 1) =
  2^63 − 2^32 (x = −2^31, y = −2^31 + 1), with F = 0. So T + 1 is never
  computed from T = 2^31 − 1. Downward wrap cannot happen because only +1 is
  added. The same bound shows that MR bits 79:63 stay a sign extension after
  rounding, which is why MV = 0 still holds.
- Independent reference (tests/random_v2.cpp): sign-magnitude with 16-bit
  limbs. \|M\| = 2·\|x\|·\|y\| as (hi, lo) words. Then (c) ⇔ hi = 0 ∧ lo ≠ 0,
  (b) ⇔ lo = 2^31, and R = ±(hi + (lo > 2^31)).
  - Equivalence for M < 0: T = −hi − (lo ≠ 0) and F = (2^32 − lo) mod 2^32.
    So F = 2^31 ⇔ lo = 2^31, and T ∈ {0, −1} ∧ F ≠ 0 ⇔ hi = 0 ∧ lo ≠ 0.
  - Away from ties, round-to-nearest of −\|M\|/2^32 is −round(\|M\|/2^32).
  - So both models define the same function. They share no code path: no
    int64 multiply, no arithmetic shift, no two's-complement split.

## Error precedence (lane choice, DOMAIN_V2 does not order these)

`execute`:
1. `unsupported`:
   - an op value outside the enum;
   - `delayed` ≠ (op == jump), that is, a non-DB jump or a DB flag on any
     other op;
   - a jump with imm ≥ 2^24. The form does not exist; it is not a register
     index.
2. `bad_register`: an index the op uses is out of range (mul: rn, rx, ry
   ≤ 15; dm: rn ≤ 15, ireg ≤ 7). Fields the op does not use are ignored. For
   example, rx of a dm_load is not checked: Instruction fields are logical and
   the decoder lane defines their contents.
3. `bad_sequence`: a jump while pending_slots ≠ 0.
4. `unsupported_state`: L[ireg] ≠ 0, which comes before the address check.
5. `bad_address`: no region covers A with the required permission, or the
   load finds no dm word there. Regions may overlap. Access is allowed if
   **any** region covering A grants it. A region with first > last covers
   nothing. A dm word outside every readable region cannot be read.
6. `unsupported_number`: numeric domain (mul ops only).

`step`:
1. pc ≥ 2^24 or pm[pc] absent → `bad_address`.
2. decode error → passed through unchanged. `{ok, nullopt}` from the decoder
   breaks the contract → `unsupported` (never guessed).
3. If the next pc would be the sequential pc + 1 and that is ≥ 2^24 →
   `bad_address`, checked before execute. The 24-bit space has no documented
   wrap. A last delay slot at 0xFFFFFF that branches to the target is fine.
4. execute error → returned unchanged.
5. Bookkeeping exactly as DOMAIN_V2 step 3.

`run`: as DOMAIN_V2 and the 8bce7ba clarification. The stop check comes
before the limit check, so run(m, stop = pc, 0) with nothing pending returns
`ok` with 0 steps. steps counts successful steps, and pc = m.pc on return.

Atomicity: each path validates into locals, then writes. None of the writes
can fail except `std::map` allocation on store, which is out of scope. step
computes every failure condition before execute. Its bookkeeping after execute
cannot fail.

## Projected vs unmodelled

Projected:
- 32-bit fields of R0–R15 and DAG1 I0–I7/L0–L7;
- ASTAT MN/MV/MU/MI and STKY MOS/MVS/MUS/MIS;
- pc and the delay-slot counter;
- sparse PM and DM.

Not modelled, with no claim made:
- **40-bit registers and extension bits.** The Machine assumes them zero (D-005,
  and the RND32 = 1 note for mul_f32).
- **MR registers** (MRF/MRB) are not written by the Rn= forms (TR p. B-54).
  They are absent here.
- **Other ASTAT/STKY bits** (ALU, shifter, compare, circular-buffer
  overflow), and the explicit-write-wins rule of UM p. 2-34 bottom for
  writes to ASTAT/STKY in the same cycle.
- **MODE1:** BR0 (see note 3), SRCU, alternate register sets, TRUNC and
  RND32 (mul_f32 assumes RND32 = 1).
- **DM word width.** A block configured for 40-bit data (IMDW) would load 40
  bits. The model assumes 32-bit data words.
- **Timing and control flow:** cycles, pipeline, stalls, interrupts in delay
  slots (UM p. 3-17ff, Table 3-18), conditions, loops, and the LA/CI forms.
- **DAG2, B and M registers, and PM data access.**

Evidence class: semantics DOC as cited above, behaviour TEST (HANDOFF.md). No
OBS: no hardware and no trace.
