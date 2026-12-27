# Contract v0.7 domain (coordinator-owned, binding for decoder, machine and oracle)

v0.7 extends v0.6. **Every rule of DOMAIN_V6.md, and through it DOMAIN_V5,
V4 and V3 v0.3.1, applies unchanged**, except the additions below. As before,
lanes confirm each rule against `~/sharc-manuals` and cite pages, and report
any disagreement with a minimal example rather than changing behaviour. Bit
positions not stated here are to be confirmed by the decoder lane from the TR
page renders and the g21k assembler corpus; if they disagree, stop and report.

## 1. Forms

| op | Encoding (TR pp. A-58/A-59) | Fields |
|---|---|---|
| `do_lce` | Type 12 immediate, bits 47–40 = 00001100, DATA (16 bits), RELADDR 23–0 | imm = raw RELADDR, count = DATA |
| `do_lce_r` | Type 12 ureg, bits 47–40 = 00001101, UREG, RELADDR 23–0 | imm = raw RELADDR, rx = k for UREG = R0…R15 |

- A UREG other than R0–R15 is `unsupported`.
- Blank bits must be zero (D-004 policy).
- Text forms are `LCNTR = <n>, DO <lbl> UNTIL LCE;`,
  `LCNTR = <n>, DO (PC, <n>) UNTIL LCE;`, and the same with `LCNTR = Rk`.
  The assembler converts an absolute or label end address to RELADDR (TR
  p. A-59).
- Still `unsupported`: Type 13 (`DO … UNTIL <condition>`, including
  FOREVER). Whether the termination test of a condition loop reads the flags
  before or after the instruction at e − 2, and the extra passes of short
  condition loops (UM pp. 3-29…3-32), are not settled well enough to model
  (HV-dot).

## 2. DO execution

Let P be the address of the DO instruction.

- **Loop end:** e = P + s24(imm). TR p. A-59 says RELADDR "specifies the
  end-of-loop address relative to the DO LOOP instruction address".
- **Top of loop:** b = P + 1, pushed on the PC stack (TR p. A-58, UM
  p. 3-26).
- **Count:** n = count (do_lce) or R[rx] (do_lce_r). It must satisfy
  1 ≤ n ≤ 0xFFFF; otherwise `unsupported_state`.
  - n = 0 is defined (UM p. 3-35: "A value of 0 in LCNTR causes a loop to
    execute 2^32 times"). It is excluded only to keep runs bounded.
  - n > 0xFFFF from a register is excluded because the sources disagree: TR
    p. A-59 calls the operand "a 16-bit value", while LCNTR is 32 bits wide
    (UM p. 3-35 and the sequencer register table).
- **Push:** Machine::loop_stack.push_back({e, n}).

**Domain checks** (`unsupported_state`, Machine unchanged):
- e ≤ P (a loop needs at least one instruction), or e ≥ 2²⁴;
- 6 loops already active (the loop address and counter stacks are "six
  levels deep", UM pp. 3-32 and 3-34);
- the PC stack already holds 28 entries (shared with calls, DOMAIN_V6);
- **nesting:** when a loop is already active with end e_out, the new loop
  must satisfy e ≤ e_out − 3 and P ≥ b_out, where b_out is the outer loop's
  top-of-loop address (the PC stack entry pushed with it). The new loop must
  also not begin among the outer loop's last three instructions: P ≤ e_out − 3.
  (Given e > P, the last rule is implied by e ≤ e_out − 3; it is kept for
  clarity.) The UM requires different end addresses (General Restrictions,
  p. 3-27) and keeps branches out of
  a loop's last three instructions. The contract also keeps the inner loop
  and its DO out of those three positions, so the outer loop's counter test
  never interacts with an inner loop.

**Other errors:**
- A DO in a delay slot is `bad_sequence` (UM pp. 3-20/3-21: "the loop is
  restricted inside the delay branch").
- Field checks come before `bad_sequence`, as in v0.6.
  - `unsupported`: count ≥ 2¹⁶ or imm ≥ 2²⁴; any other field not at its
    default on a DO (cond ≠ always, delayed, cop ≠ nop, else_compute, and
    for do_lce rx ≠ 0, for do_lce_r count ≠ 0); count ≠ 0 on any non-DO op.
  - `bad_register`: rx > 15 on do_lce_r.

DO has no condition and no compute, and it changes no register or status.

## 3. Loop sequencing (step)

The contract's architectural model:
- the body b…e runs exactly n times;
- the loop then exits to e + 1, popping the loop stack and the PC stack.

This follows UM pp. 3-26…3-28 and Tables 3-9…3-12, including the one- and
two-instruction counter loops, which "execute" the body for every count (the
special handling only adds NOP cycles).

**step(),** after the instruction at pc executes without error and no delay
slot is pending:
- If loop_stack is non-empty and pc = back().end:
  - if back().remaining > 1: decrement it and set pc = pc_stack.back() (= b);
  - otherwise pop loop_stack and pc_stack, and set pc = pc + 1.
- Otherwise pc advances as in v0.6.
- Only the innermost loop is tested. The nesting rules make an outer end
  unreachable while an inner loop is active.
- **Unused register fields** (rn, ry, ireg, ra, rs, rxa, rya) on a DO are ignored, as
  on v0.6 ops (machine O7-5). The decoder never sets them.
- **Address bound (amends the v0.4 step rule):** when the instruction at pc is
  the innermost loop end, step() determines the next pc by the loop rule
  first. It returns `bad_address`, Machine unchanged, only if that next pc
  is ≥ 2²⁴. A loop-back from e = 0xFFFFFF is therefore fine; the last pass
  of a loop ending at 0xFFFFFF is `bad_address`. Elsewhere the v0.4 rule is
  unchanged.

**Representation:** `remaining` counts the passes left including the current
one. On hardware CURLCNTR is decremented when e − 2 executes and pops the loop stacks two instructions before the end of the last pass
(UM pp. 3-33/3-34). This difference is not observable in v0.7, because no in-scope instruction
reads LCNTR, CURLCNTR or the loop stacks. A hardware comparison must not
compare these registers mid-loop (HV-lcnt).

**Branches:** while loop_stack is non-empty, every branch op (jump, jump_pc,
call, call_pc, rts, jump_pc6, call_pc6) is `unsupported_state` when executed
(checked after `bad_sequence`, before the condition).

The UM forbids branches only in the last three instructions (p. 3-27).
Elsewhere in the body, a taken branch interacts with the e − 2 counter
decrement in ways the manual does not describe: a delayed jump whose slot is
e − 2, a jump out of the loop without (LA), or a call into code that contains
e − 2. So v0.7 keeps loop bodies straight-line. A DO inside a loop body
nests, under §2.

**run()** stops at stop_pc as before. Kernels end with the loop stack empty.

## 4. Kernel-level semantics and text encodings

As DOMAIN_V6, with the kernel set in integration/kernels/V7-KERNELS.md and
these additions:

- **Runner `decode`/`exec`:** 16 fields, the 15 of v0.6 plus `<count8>`
  (8 hex digits). New op names: `do_lce do_lce_r`.
- **Runner state:**
  - `dump` appends ` lstk=<end6>:<remaining8>,...` (innermost last, `-` when
    empty);
  - a new command `loops <end6>:<rem8>,...|-` sets it.
- **Oracle ops schema `lab.v7ops.v1`:** rows for do_lce and do_lce_r, each
  with:
  - inputs: `op imm count rx in pc stack_in loops_in slots_in`;
  - outcome: `status stack_out loops_out next`.

  Also loop-step rows, `"op": "step_end"`: a machine at pc = e with a given
  loop stack, after a NOP at e executes, giving `loops_out stack_out next`.
- **Oracle kernels schema `lab.v7kernels.v1`:** lab.v6kernels.v1 plus
  `"max_loops"` (the deepest loop nesting reached); `max_depth` is the
  deepest PC stack, so it counts DO pushes too.
