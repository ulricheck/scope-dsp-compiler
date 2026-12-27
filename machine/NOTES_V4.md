# Machine lane notes, contract v0.4 (D-022)

`lab::v4::execute`, `step` and `run` live in `machine/execute_v4.cpp`. They
follow `include/lab/DOMAIN_V4.md` (main 9335a85) and DOMAIN_V3.md v0.3.1 as
written, plus the coordinator's execute()/step() clarification for jumps
(2026-12-27, see "Jumps" below). Where I read a manual passage differently,
the code still follows the contract, and the point is listed under
"Observations" with a minimal example. The v0.1, v0.2 and v0.3 sources and
tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`; no manual
text committed beyond short quotes):
- UM = User's Manual, sha256 f13a9673…b5ef
- TR = Technical Reference, sha256 2395faeb…4c69

I did not read decoder/, oracle/, research/g21k/ or the V4-KERNELS.md
listings.

## Implementation

- The v0.3 ops are a verbatim copy of the execute_v3.cpp v0.3.1 code (numeric
  core, conditions, memory), in namespace `lab::v4`. This keeps lab::v3 frozen
  and independent. `machine.v4.v3same` runs both on 200k random v0.3
  instructions and requires the same error and the same Machine.
- **Multifunction** (`multifunction()`):
  1. read all four operand registers into locals;
  2. compute every component with the v0.3.1 `f32_mul`, `f32_add` and
     `f32_sub` (exact integer arithmetic, ties to even, +0 products);
  3. if any component is out of domain, return `unsupported_number` before
     any write;
  4. otherwise write Fm, Fa and Fs, then set the status.
  Destinations are pairwise distinct (checked earlier), so the write order
  does not matter.
- **Status:** MUL bits as mul_f32 (mn = sign of the product, mv = mu = mi = 0),
  only for the forms with a multiplier. ALU bits: az = 0, an = sign(a), or
  sign(a) ∨ sign(s) for the dual forms, av = ac = as = ai = 0, af = 1. STKY
  is unchanged. addsub_f32 leaves mn mv mu mi untouched.
- **Jumps** (execute/step split, as v0.2 and the coordinator clarification):
  - `execute(m, jump)`: bad_sequence, then the condition.
    - false: no change at all (pc unchanged);
    - taken and delayed: pending_slots = 2, pending_target = imm, pc
      unchanged;
    - taken and nondelayed: pc = imm (pending_slots stays 0).
  - `step()`: pc = pc + 1 after a false jump and after a taken delayed jump.
    After a taken nondelayed jump it leaves pc as execute set it, so the jump
    is one step and the next two PM words are never looked up or decoded.
  - `run()` is unchanged from v0.2/v0.3.

## Error precedence

`execute()` (first match wins):

1. `unsupported`: unknown op or condition; a condition other than TRUE on an
   op that is neither compute (the seven v0.3 compute ops and the four new
   ones) nor `jump`; `delayed` on a non-jump op; jump imm ≥ 2^24.
2. `bad_register`: any index the op uses is ≥ 16 (ireg ≥ 8); a multifunction
   operand outside its bank (rx ∈ 0–3, ry ∈ 4–7, rxa ∈ 8–11, rya ∈ 12–15;
   addsub_f32 accepts 0–15); coincident destinations (rn = ra; ra = rs;
   rn, ra, rs not pairwise distinct for mf_mul_addsub). Fields an op does not
   use are ignored, as in v0.3.
3. `bad_sequence`: a jump while pending_slots ≠ 0, **before** the condition
   is evaluated (DOMAIN_V4 step 1). A jump with an unknown condition or a bad
   imm in a delay slot is still `unsupported` (rule 1 first).
4. Condition: LT/GE/LE/GT with az ∧ an or ¬af ∧ av → `unsupported_state`;
   false → `ok` and nothing changes, with no numeric check.
5. `unsupported_state`: L[ireg] ≠ 0 (dm_load/dm_store).
6. `bad_address`: region or initialisation checks.
7. `unsupported_number`: any out-of-domain component.

For the v0.3 ops this is the v0.3 order. Moving bad_sequence ahead of the
condition changes nothing for them, because v0.3 accepted only TRUE jumps.

`step()`:

1. pc ≥ 2^24, or no pm[pc] → `bad_address`;
2. decoder errors are returned unchanged; `{ok, nullopt}` → `unsupported`;
3. the next sequential pc = pc + 1 must be < 2^24, otherwise `bad_address`.
   This does not apply in the last delay slot (the next pc is the target) or
   to a taken nondelayed jump outside a delay slot (the next pc is imm).
   This is the lane's own rule. For example, at pc = 0xFFFFFF, `JUMP 0x10`
   steps ok to 0x10, while a false `IF EQ JUMP 0x10` gives `bad_address`.
4. `execute()` precedence as above;
5. pc and slot bookkeeping (above).

Any error leaves the Machine bit-identical (`machine.v4.atomic`, and
`exec_atomic` in every hand test).

## Manual confirmation of each DOMAIN_V4 rule

| Rule | Manual | Verdict |
|---|---|---|
| `jump` is Type 8 direct, with COND, J = delayed/nondelayed, B = 0, A = 0, CI = 0 | TR p. A-45 (syntax `IF COND JUMP <addr24> (DB)`, "If the delayed branch (DB) modifier is specified, the branch is delayed; otherwise, it is nondelayed"); TR p. A-46 (Type 8 opcode figure with direct branch: 000 00110 B A COND … J CI, ADDR 23:0); TR p. A-47 (bit table: COND, B jump or call, J delayed or nondelayed, ADDR 24-bit, A loop abort, CI clear interrupt) | confirmed |
| Default condition TRUE | TR p. A-47: "If no condition is specified, COND is TRUE, and the instruction is executed" | confirmed |
| CALL, (LA), (CI) excluded | TR p. A-45 (LA pops the loop and PC stacks; CI clears the current interrupt), p. A-46 (CI resets IRPTL/IMASKP). None of those stacks are modelled | consistent, conservative |
| PC-relative excluded | TR p. A-47 RELADDR: "added to the current PC value"; UM p. 3-17: "the Program Sequencer adds this value to the current PC value". Neither says whether that is the address of the jump, or of an instruction in the fetch or decode stage | confirmed that the reference point is not stated |
| Delayed: the two following instructions execute | UM p. 3-17: "In a delayed branch, the processor executes the two instructions that immediately follow the branch instruction" | confirmed (v0.2 rule) |
| Nondelayed: the two following instructions are suppressed; the lab does not execute, decode or count them | UM p. 3-17: "the Program Sequencer suppresses the execution of the two immediately following instructions, so the processor executes NOPs instead"; UM p. 3-18: "the processor does not execute the two instructions after the branch, which are in the fetch and decode stages", Table 3-5 (n+1→nop, n+2→nop, then j) | confirmed for visible state. See observation O4-1 on "not decoded" |
| Condition false: only pc = pc + 1, no slots | TR p. A-45 gives no extra behaviour for a false condition; UM p. 3-17 describes delay slots only for a branch that is taken ("the branch is delayed") | consistent. For a false delayed jump, the next two instructions run in PM order either way, and the visible state is the same |
| A jump in a delay slot is rejected | v0.2 rule (UM p. 3-19, see NOTES_V2.md). With a condition the manual adds nothing; checking before the condition is a contract choice | consistent |
| Conditions on the jump use the v0.3 rules | UM p. 3-15 Table 3-4, the same codes for every conditional instruction (NOTES_V3.md, D-020) | confirmed |
| Multifunction semantics are the single-function ops | UM p. 2-50: "The processor performs multifunction operations the same way it performs the two operations in corresponding single-function computations. It also determines flags … the same way …" | confirmed: ⊗, ⊕ and ⊖ are mul_f32, add_f32 and sub_f32 |
| Dual add/subtract ALU flags are ORed | UM p. 2-50: "… except that in the dual add and subtract computation, it ORs together the ALU flags from the two operations"; TR p. B-98/B-99 (Fa = Fx + Fy, Fs = Fx − Fy): AZ "either postrounded result is a denormal … or 0", AN "either of the floating-point results is negative", AV "either … overflows", AC and AS cleared, AI on NaN or Inf inputs | confirmed: in domain az = 0, an = sign(a) ∨ sign(s), av = ac = as = ai = 0 |
| mf_mul_addsub flags ORed too | TR p. B-104 points to the individual dual add/subtract descriptions for the ALU part. UM p. 2-50 names "the dual add and subtract computation" | consistent (the B-104 reference implies the dual rule) |
| af = 1 | UM p. 2-19 (AF set by a floating-point ALU op). The TR flag lists do not mention AF | confirmed by UM |
| Operand banks: Fxm F0–F3, Fym F4–F7, Fxa F8–F11, Fya F12–F15; results to any register | UM p. 2-50 ("Each of the four input operands … constrained to a different set of four locations … R8, R9, R10 and R11 are the only valid X-inputs to the ALU"), UM p. 2-51 Tables 2-20/2-21, UM p. 2-52 Figure 2-9; TR p. B-94, p. B-95 Figure B-4, p. B-101 Table B-9 ("The result operands can be returned to any registers"), p. B-105 Table B-11 | confirmed |
| addsub_f32: Fx, Fy any register | UM p. 2-50 ("In all other operations, the input operands can be any location"); TR p. B-98 compute field with 4-bit FS, FA, FX and FY | confirmed |
| Opcodes 011000 / 011001 are the float mul ∥ add / sub | TR p. B-103 Table B-10 | confirmed (the decoder lane uses this; the machine only takes the logical op) |
| Read before write; a destination may equal a source | UM p. 2-10: "the read occurs in the first half of the cycle, and the write occurs in the second half … This enables the processor to use the old data as the operand" | confirmed |
| Coincident destinations excluded | UM p. 2-10 write precedence: data memory or universal register, program memory, ALU, multiplier, shifter. Nothing covers two ALU results to the same register | consistent, conservative (ALU over multiplier is stated, but excluded by the contract for now) |
| Domain: in domain iff every component is | Lab rule. The UM p. 2-50 "same way" sentence means each component would show its own special-value behaviour (TR p. B-98: "Postrounded overflow returns ±Infinity …"), which DOMAIN_V3 excludes | consistent |
| Condition applies to the whole instruction | TR p. B-94 describes the compute field of one instruction. The condition is the instruction's, not one component's (TR p. A-47 as above) | consistent |
| Fixed-point / FLOAT / FIX / ABS / MIN / MAX / average excluded | TR pp. B-100, B-102, B-103 Table B-10 list them; MRF is not modelled | consistent |

## Observations (no change of behaviour)

- **O4-1. "Not decoded" is a lab abstraction.** UM p. 3-18 says the two
  suppressed instructions "are in the fetch and decode stages", so the
  hardware does fetch them. The manuals say nothing about an invalid or
  missing word there. The lab follows DOMAIN_V4: they are never looked up.
  Minimal example: pm[0x700] = `JUMP 0x800` (nondelayed), pm[0x701] = a
  word the decoder rejects (`bad_word`), pm[0x702] missing, pm[0x800] =
  `R3 = 0x3333`. `run(stop 0x801)` gives ok in 2 steps (`machine.v4.jump`).
  On hardware this is only a question for unimplemented-opcode handling,
  which the lab does not model. No action needed. HV-candidate only.
- **O4-2. mf_mul_addsub flag OR.** UM p. 2-50 says the OR applies "in the
  dual add and subtract computation". TR p. B-104 gives no flag list for the
  parallel multiplier and dual add/subtract form and refers to the dual
  add/subtract pages. I read it the same way as DOMAIN_V4 (ORed). Minimal
  example where the reading matters: F0 = F4 = 2.0, F8 = −1.0, F12 = −2.0,
  `F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12` gives F2 = −3.0 and
  F3 = +1.0. The OR gives an = 1. A reading where only the difference sets
  the flags would give an = 0. This agrees with the contract; the residual
  risk is HV only (`machine.v4.mf` status_masks covers the case).
- **O4-3. AU in TR p. B-98.** As D3-4: the TR's "AU" in the dual add/subtract
  flag list is the sticky AUS bit area; in domain it never sets. No effect.

No disagreement with DOMAIN_V4.

## Tests (machine.v4.*)

- `jump`: execute() over 7 conditions × 64 statuses (all 16 az/an/av/af
  combinations on 4 backgrounds) × delayed/nondelayed, with the expectation
  written out in the test. The same grid through step() and run(), checking
  pc, slots and step counts. bad_sequence in slot 1 and slot 2 for every
  condition and status, before the condition. Backward loops to step_limit
  for both kinds, with exact pc at several limits. A counted IF NE loop with
  exact step counts. Suppressed words (bad_word, unsupported, {ok, nullopt},
  non-stub, a jump, a bad load, missing) after a taken nondelayed jump. The
  pc = 0xFFFFFF bound. Field validation.
- `mf`: every destination choice for all four forms (3840 cases), including
  every source register; one component out of domain in each position
  (operand, −0 product, zero sum or difference, tiny, overflow, NaN), with
  the destinations aliasing the sources; +0 products in both banks; ties in
  each component; status masks from four initial statuses; a false condition
  with out-of-domain operands; bank and coincidence violations ahead of the
  condition.
- `random`: 200k random instructions (all 18 ops, half of them v0.4 forms,
  25 % with wild fields) on random machines with random status and slots.
  Whole-machine equality with `tests/ref_v4.hpp`, both for execute() and for
  step() through the stub, plus a coverage guard per op and outcome.
- `program`: 20k random programs of conditional, delayed and nondelayed
  jumps (forward and backward), an add_i32 counter and random ops, run with
  random limits. RunResult and the whole machine must equal the reference
  run loop.
- `atomic`: 40k random machines and instructions. Identity on every error
  of execute() and step(); a run error must reproduce with one more step.
- `v3same`: lab::v4 against lab::v3 on 200k random v0.3 instructions.

`tests/ref_v4.hpp` is the independent reference model. It uses the 640-bit
ref_v3.hpp float reference, a condition truth table, a per-field register
range list, and copy-then-commit. Its step() computes the next pc/slot pair
before executing.
