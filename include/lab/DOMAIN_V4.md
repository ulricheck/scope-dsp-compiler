# Contract v0.4 domain (coordinator-owned, binding for decoder, machine and oracle)

v0.4 extends v0.3.1. **Every rule of DOMAIN_V3.md (v0.3.1, D-021) applies
unchanged** to the v0.3 ops, including:
- the float domain N0, ties-to-even and +0 products;
- the status table and the conditions with D-020;
- memory, flow and atomicity;
- the text encodings.

This file adds only the new forms. As before, anything the manuals leave
ambiguous is excluded and never guessed. Each lane confirms every rule below
against `~/sharc-manuals` and cites the page. A disagreement goes to the
coordinator as a minimal example and does not change the lane's behaviour.

## Conditional and nondelayed direct jumps

`jump` is Type 8 direct (TR p. A-45 to A-47) with B = 0 (jump), A = 0
(no LA) and CI = 0. COND is one of the v0.3 conditions, and the J bit selects
delayed (`(DB)`) or nondelayed. Anything else is `unsupported`. That covers:
- CALL;
- (LA) and (CI);
- PC-relative jumps (Type 8 with 00111), excluded because the reference point
  of "the current PC value" (UM p. 3-17) is not stated;
- indirect jumps (Type 9);
- any other condition.

A jump step proceeds as follows, in this order:
1. If pending_slots ≠ 0, i.e. the jump sits in a delay slot, return
   `bad_sequence`. This check comes before the condition is evaluated.
2. Evaluate the condition on the status before the instruction, with the v0.3
   rules (EQ, NE, then LT/GE/LE/GT with the `unsupported_state` cases).
3. **Condition false:** nothing changes except pc = pc + 1. No delay slots
   are armed. The two following instructions are then simply the next
   instructions in PM order.
4. **Condition true, delayed:** as v0.2 (pending_slots = 2, pending_target =
   imm, pc = pc + 1).
5. **Condition true, nondelayed:** pc = imm and pending_slots stays 0. UM
   p. 3-17 and p. 3-18 say the two following instructions are suppressed and
   replaced by NOPs. In the lab they are **not executed, not decoded and not
   counted as steps**, so the jump is one step. No cycle count is modelled.

**execute() and step() split (as v0.2):**
- `execute(m, jump)` does the following:
  1. checks bad_sequence and the condition;
  2. does nothing more if the condition is false, so pc is unchanged;
  3. arms pending_slots = 2 and pending_target = imm if taken and delayed,
     with pc unchanged;
  4. sets **pc = imm** if taken and nondelayed.
- `step` then adds pc = pc + 1 for a false condition and for a taken delayed
  jump, exactly as for any other non-slot instruction. For a taken
  nondelayed jump, step leaves pc as execute set it.
- So `exec` of a taken nondelayed jump in the runner is observable as
  pc = imm.

`run` is unchanged: before each step it stops with `ok` if pc = stop_pc and
pending_slots = 0, and otherwise with `step_limit` once steps = max_steps.
A backward jump can therefore loop until `step_limit`.

## Float multifunction (TR pp. B-94 to B-101, UM pp. 2-50 to 2-52)

| op | meaning | operand banks |
|---|---|---|
| mf_mul_add | Fm = Fxm ⊗ Fym ∥ Fa = Fxa ⊕ Fya | Fxm ∈ F0–F3, Fym ∈ F4–F7, Fxa ∈ F8–F11, Fya ∈ F12–F15 |
| mf_mul_sub | Fm = Fxm ⊗ Fym ∥ Fa = Fxa ⊖ Fya | same |
| addsub_f32 | Fa = Fx ⊕ Fy ∥ Fs = Fx ⊖ Fy | Fx, Fy any of F0–F15 |
| mf_mul_addsub | Fm = Fxm ⊗ Fym ∥ Fa = Fxa ⊕ Fya ∥ Fs = Fxa ⊖ Fya | as mf_mul_add |

⊗, ⊕ and ⊖ are mul_f32, add_f32 and sub_f32 under DOMAIN_V3 v0.3.1. The
other rules:

- **Read before write:** all operands are read before any result is written
  (UM p. 2-10: "the read occurs in the first half of the cycle, and the write
  occurs in the second half"). A destination may equal any source.
- **Distinct destinations:** the destinations must be pairwise distinct (rn ≠
  ra; ra ≠ rs; rn, ra and rs for mf_mul_addsub). The decoder returns
  `unsupported` for a word that violates this. execute() returns
  `bad_register` for an Instruction that violates it or any bank. UM p. 2-10
  gives write precedence (ALU over multiplier) but nothing for two ALU
  results, so all coincident destinations are excluded for now.
- **Domain:** the instruction is in domain iff **every** component operation
  is in domain under DOMAIN_V3 v0.3.1. Otherwise it returns
  `unsupported_number` and the Machine is bit-identical: no partial result
  and no flag change.
- **Status (in domain):**
  - MUL ASTAT (mn mv mu mi) as for mul_f32: mn = sign of the product, mv = mu =
    mi = 0. This includes the +0 product, with mn = 0.
  - ALU ASTAT:
    - mf_mul_add and mf_mul_sub: as add_f32 and sub_f32, i.e. az = 0, an =
      sign(a), av = ac = as = ai = 0, af = 1.
    - addsub_f32 and mf_mul_addsub: the two ALU results' flags are ORed (UM
      p. 2-50). That gives az = 0, an = sign(a) ∨ sign(s), av = ac = as = ai
      = 0, af = 1.
  - STKY: unchanged.
  - The ALU and multiplier flags of the other unit are unchanged where a form
    has no such unit; addsub_f32 leaves mn mv mu mi unchanged.
- **Condition:** COND applies to the whole instruction. If it is false,
  nothing changes and no numeric check is done (as v0.3).
- **Excluded:** fixed-point multifunction (MRF/MR is not modelled), FLOAT,
  FIX, ABS, MIN, MAX and average variants, and multifunction combined with
  data moves (Type 1 and the compute-with-move forms of Types 3–7).

## Kernel-level semantics

See integration/kernels/V4-KERNELS.md. A kernel run is the sequential
composition of the ops above in executed order, following the jump rules.
- A vector is in domain iff every **executed** op is in domain. An
  instruction skipped by a not-taken path, or suppressed by a taken
  nondelayed jump, is not checked.
- `steps` is the number of executed steps until pc = 0x8192 with no pending
  slots, i.e. RunResult.steps of a run that ends `ok`.

## Text encodings (binding, extends DOMAIN_V3)

- **Runner `decode` reply:**
  `<err> <op> <cond> <rn> <rx> <ry> <ireg> <imm8> <delayed> <ra> <rs> <rxa> <rya>`
- **Runner `exec`:**
  `exec <op> <cond> <rn> <rx> <ry> <ireg> <imm8> <delayed> <ra> <rs> <rxa> <rya>`
- **Oracle ops schema `lab.v4ops.v1`:** a JSON object with `"schema"` and
  `"rows"`. Each row is:
  `{"op", "xm", "ym", "xa", "ya", "status_in", "result", "status_out"[, "error"]}`
  - xm and ym are "-" for addsub_f32.
  - `result` is an object with the keys of the results the op produces: "m"
    (product), "a" (sum or the mf ALU result) and "s" (difference), each as 8
    hex digits.
  - A rejected row has result = null, status_out = null and error =
    "unsupported_number".
- **Oracle kernels schema `lab.v4kernels.v1`:**
  `{"kernel", "inputs": {slot: hex8}, "out": {slot: hex8} | null, "state": {slot: hex8}, "steps", "status_out_00000", "status_out_7ffff"[, "error"]}`
  - `steps` is an integer, independent of the initial status and of I7.
  - A rejected row has out = null, state = null, steps = null, both statuses
    null and error = "unsupported_number".
- Statuses use 5 hex digits and values 8 hex digits, as DOMAIN_V3.
