# Contract v0.15 numeric and state domain (coordinator-owned, binding; D-046)

This builds on DOMAIN_V14 (and through it V13…V3.1, V2). Everything there still holds unless this file
changes it.
- **Why:** the T3 round 5 run (2026-12-30 12:18, DSP 3 after a reset, OBS,
  `integration/studio_kit/observed/t3r5-20261230-121854.tsv`, HARDWARE-VALIDATION.md "T3 round 5") attributed
  STKY.MVS to a written overflowing product (HV-mvw-s, closed), and recorded the single-function form. Check:
  `integration.studio.t3r5run.facts`.
- **Scope:** one numeric case lifted. No new op, no new encoding, no new form; `decode` is lab::v13::decode.
- **Evidence classes:** as DOMAIN_V14.

## 1. The written overflowing product (H1)

**Ops:** mul_f32, and the multiplier part of mf_mul_add, mf_mul_sub and mf_mul_addsub when the product is
written (its destination is not also the ALU destination; a discarded product stays L8/G3).

**Case:** the operands are in N0₄₀ and the product would be rejected only by DOMAIN_V12 L8's rule 4 (|RN₃₂(e)|
above the largest finite F40), under RND32 = 0. v0.14: `unsupported_number`. **v0.15:**

| item | value | evidence |
|---|---|---|
| result register | **±Inf**: r = sign·0x80000000 \| 0x7F800000, x = 0 (the 8 extension bits) | OBS for the 32-bit word r (±Inf in every row below); x = 0 HYP (IEEE overflow under round-to-nearest has a zero significand) |
| mn | the sign of the product (sign(a) xor sign(b)) | OBS |
| mv | 1 | OBS |
| mu, mi | 0 | OBS |
| mvs | 1 | OBS attributed: t5_mvw pos (1e38 × 1e38, multifunction), STKY 0x04000004 at the gate row, 0x04000084 after. HYP for the other sign orders and for mul_f32 (MVS was already set) |
| mos, mus, mis | unchanged | OBS (t5_mvw pos: still 0) |
| the ALU part of a multifunction | as v0.14, unaffected by the product | OBS (t4_mvw, t5_mvw: F10 = 2.0) |
| ALU flags of mul_f32 | unchanged, as for every multiply | as DOMAIN_V3 |

- **Rows (OBS):** multifunction `F9 = F0 * F4, F10 = F8 + F12` (mf_mul_add, product written) with 1e38 × 1e38,
  1e38 × −1e38, −1e38 × 1e38, −1e38 × −1e38 (t4_mvw, t5_mvw; t3_mffl and the draft t4_mvneg as DOMAIN_V14 §3);
  single-function `F9 = F0 * F4` (mul_f32) with 1e38 × 1e38 and 1e38 × −1e38 (t5_mvx). mf_mul_sub and
  mf_mul_addsub: HYP (the same multiplier result and flags; their ALU part is unchanged).
- **Mode:** RND32 = 0 only (as L8). Under RND32 = 1 the case stays `unsupported_number`. TRUNC stays required 0
  (DOMAIN_V11 §2), so round-to-nearest is the only rounding.
- **Boundary:** exactly the products L8's rule 4 rejects. Products that round to the largest finite F40 stay
  finite (unchanged). The rounding boundary itself is HYP (IEEE 754 round-to-nearest-even to the F40 significand),
  as for L8.
- **Rulings (2026-12-30, machine lane questions):**
  - **R15-1:** H1 removes only the rule-4 rejection; the DOMAIN_V8 §5 error order stays binding. A later check of
    the same instruction still applies (example: `JUMP (PC, -1), F9 = F0 * F4` at pc = 0 with F0 = F4 = 1e38 →
    `unsupported_state` from the target check, Machine unchanged; v0.14 gave `unsupported_number`).
  - **R15-2:** if the ALU part of a multifunction is out of domain, the instruction stays `unsupported_number`.
  - **R15-3:** a product whose destination is an ALU *input* (rxa, rya) but not the ALU destination is written (H1).
  - **R15-4:** the HYP items of the table are binding contract rules (x = 0, mvs = 1 for every sign order and op,
    the round-to-nearest-even boundary); their hardware status stays HYP.
  - **R15-5 (clarification, every version since v0.4; found by integration.v15.ops):** step() returns
    `bad_address`, Machine unchanged, before execute() when the next sequential pc would be pc + 1 ≥ 2²⁴. The bound
    is waived only for a taken nondelayed branch outside a delay slot and in the last delay slot (v0.6), and at a
    loop end the loop rule decides the next pc first (DOMAIN_V7 §3). This is the "v0.4 rule" DOMAIN_V6 and V7
    refer to; it was implemented by the machine lane since v0.4 (NOTES_V4/V7) but never written out. Example: pc =
    0xFFFFFF, `IF EQ JUMP (PC, 1), F9 = F0 * F4` with EQ false → `bad_address`, 0 steps (not one step to
    0x1000000).
  - **O15-2 (oracle lane question):** the waiver needs a branch that is *known* to be taken. A nondelayed branch at
    0xFFFFFF whose condition cannot be decided (a flag it reads is unknown, DOMAIN_V12 §1) is not known to be taken,
    so the bound applies first: `bad_address`, 0 steps (example: `IF EQ JUMP (PC, -1)` with az unknown). Decoder
    errors still come before the bound (DOMAIN_V2 step order); an Instruction with invalid fields cannot come from
    decode, so it never reaches step().
- **Consumers:** ±Inf is outside N0₄₀, so every later float read of that register is still `unsupported_number`
  (unchanged rule). Integer reads and stores of the register see its bits (a DM store writes r).

## 2. Machine state

Unchanged: contract_v15.hpp reuses every lab::v13 type (Op, Instruction, Loop, Machine, RunResult, Decoded).

## 3. Not in v0.15

- H1 under RND32 = 1; float add/subtract overflow (t4_zsum big, ±Inf); an Inf or NaN operand.
- Everything DOMAIN_V14 §3 lists except the written overflowing product (P1, HV-cb7, HV-lbr, Type 19, Type 7 with
  a compute).
- **Probe facts recorded, not modelled** (T3 round 5): IMASK, IRPTL and IMASKP stay outside the Machine (P1 is
  probe-only). The overflow and circular-buffer interrupts are masked on the card (IMASK 0x00020003, OBS), so no
  in-scope instruction is interrupted by them; the contract does not model interrupts.

## 4. Text encodings

- Runner and oracle encodings as DOMAIN_V14 §4.
- **Oracle schema lab.v15ops.v1:** lab.v14ops.v1, with the expected results per v0.15.
  - **Coverage:**
    - H1 for each op (mul_f32, mf_mul_add, mf_mul_sub, mf_mul_addsub) and each sign pair, with mvs, mus, mis = 0
      and = 1 before (mvs becomes 1, mus and mis keep their value), mos = 0 and = 1;
    - both sides of the boundary: the largest products that stay finite, and the smallest that overflow;
    - the same-destination multifunction (product discarded) still G3; H1 under RND32 = 1 still
      `unsupported_number`;
    - a later float read of the Inf register → `unsupported_number`; a DM store of it → the ±Inf word;
    - every row where v0.14 and v0.15 differ, and a regression sample of v0.14 rows that are unchanged.

## 5. Relation to v0.14

For every Machine and every instruction:
- where v0.14 returns anything other than `unsupported_number`, v0.15 returns the same error and the same
  registers, memory, PC, stacks, status and unknown set;
- where v0.14 returns `unsupported_number`, v0.15 returns the same, **except** in the H1 case: there the product is
  the §1 value and the instruction continues under the binding error order (R15-1), so v0.15 returns ok with the
  §1 state, or the error of a later check with the Machine unchanged. No flag in §1 is unknown.

So v0.15 extends v0.14: every v0.14 result that is not `unsupported_number` is unchanged.

## 6. Hardware checks (open)

| ID | Check |
|---|---|
| HV-cb7 | MODIFY / postmodify through I7. Precondition measured (round 5): CB7I is masked, so an overflow only latches CB7I; reset DSP 3 after the run |
| HV-lbr | loop exit by a delayed jump (excluded) |
| HV-h1x | the extension bits x of the Inf register (needs a 40-bit readout; not observable with 32-bit stores) |
