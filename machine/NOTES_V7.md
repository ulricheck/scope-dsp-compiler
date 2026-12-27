# Machine lane notes, contract v0.7 (D-025)

`lab::v7::execute`, `step` and `run` live in `machine/execute_v7.cpp`. They
follow `include/lab/DOMAIN_V7.md` at main b478030 (D-025 plus the §2
field-check amendment of 82f47d9 and the §3 address-bound amendment), which builds on DOMAIN_V6/V5/V4/V3.1. Everything not
listed here is as in NOTES_V6.md and the earlier notes. Where I read a
manual passage differently, the code still follows the contract; such
points are under "Observations", each with a minimal example. The v0.1 to
v0.6 sources and tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`; only short
quotes are committed):
- UM = User's Manual, sha256 f13a9673…b5ef
- TR = Technical Reference, sha256 2395faeb…4c69

I did not read decoder/, oracle/, research/g21k/ or the V7-KERNELS.md
listings.

## Implementation

- `execute_v7.cpp` is `execute_v6.cpp` copied into `lab::v7`, plus:
  - `do_loop()` for do_lce/do_lce_r. With P = pc: e = P + s24(imm),
    n = count or R[rx]. The domain checks below run on 64-bit values. The
    commit reserves both vectors and then pushes b = P + 1 on `pc_stack`
    and {e, n} on `loop_stack`. DO changes no register, status or pc;
    step() advances pc to P + 1 as for any sequential instruction.
  - In `exec_impl`, every branch op returns unsupported_state when
    `loop_stack` is non-empty. This check comes after bad_sequence and
    before `branch()`, so before the condition, the compute, the target
    and the stack.
  - In `step()`, the loop end is tested before execution, on the old
    state: `at_end` = no slot pending, loop_stack non-empty, and pc =
    back().end. `loop_back` = at_end and back().remaining > 1. After the
    instruction succeeds:
    - loop_back: decrement remaining, pc = pc_stack.back() (= b);
    - at_end otherwise: pop loop_stack and pc_stack, pc = pc + 1.
    The instruction at e can never change back(). A DO there breaks the
    nesting rule, and a branch is rejected.
- With an empty loop stack and no DO instruction, every path is the v0.6
  code (machine.v7.v6same).

## Error precedence

`execute()` (first match wins):

1. `unsupported`, the step 0 field checks:
   - all v0.6 rules (unknown op/cond, cond on non-compute non-branch, which
     includes DO; delayed on non-branch, which includes DO; cop/else on ops
     other than rts/jump_pc6/call_pc6, which includes DO; …);
   - DO: imm ≥ 2²⁴, count ≥ 2¹⁶, rx ≠ 0 on do_lce, count ≠ 0 on do_lce_r;
   - count ≠ 0 on any non-DO op.
2. `bad_register`: as v0.6, plus rx > 15 on do_lce_r.
3. `bad_sequence`: any branch op or DO while pending_slots ≠ 0.
4. Branch op with loop_stack non-empty → `unsupported_state`, whatever the
   condition and the compute.
5. Condition unknown → `unsupported_state` (as v0.6).
6. `unsupported_number` (a compute that runs).
7. `unsupported_state`:
   - v0.6 branch range and stack errors; L[ireg] ≠ 0;
   - DO domain: e ≤ P; e ≥ 2²⁴; n = 0; n > 0xFFFF; 6 loops already active;
     28 or more PC stack entries; with a loop active, a PC stack with no
     entry (O7-3), e > e_out − 3, P < b_out, or P > e_out − 3.
   All of these give the same class, so their order cannot be seen.
8. `bad_address` (memory ops).

`step()`:

1. pc ≥ 2²⁴ or no pm[pc] → `bad_address`;
2. decoder errors are returned unchanged; `{ok, nullopt}` → `unsupported`;
3. the address bound → `bad_address`:
   - at the innermost loop end (no slot pending), the next pc is decided
     by the loop rule first (DOMAIN_V7 §3 amendment): a loop-back goes to
     b and never fails; the exit goes to e + 1 and fails iff e + 1 ≥ 2²⁴.
     This applies whatever the instruction at e is, a branch included;
   - elsewhere, the v0.4 pc + 1 < 2²⁴ rule, waived in the last delay slot
     and for a taken nondelayed branch outside a slot (as v0.6);
4. at a loop end with an empty PC stack → `unsupported_state` (O7-3);
5. `execute()` precedence as above;
6. the next pc, in this order:
   - a slot was pending: v0.4 slot bookkeeping, no loop test (O7-2);
   - else a taken nondelayed branch: pc = target. This cannot happen
     inside a loop;
   - else at the loop end: loop back or exit, as above;
   - else pc + 1.

Every error leaves the Machine bit-identical, both stacks and `remaining`
included. This is checked by machine.v7.atomic, by `exec_atomic` and
`step_atomic` in every hand test, and by the fields sweep.

## Manual confirmation of each DOMAIN_V7 rule

| Rule | Manual | Verdict |
|---|---|---|
| Type 12 immediate (01100, DATA 16 bits) and ureg (01101, UREG) forms with RELADDR 23–0 | TR pp. A-58/A-59 (opcode figures; DATA "a 16-bit value to load into the loop counter") | confirmed (bit positions are the decoder's) |
| e = P + s24(RELADDR) | TR p. A-59 (RELADDR "Specifies the end-of-loop address relative to the DO LOOP instruction address"); TR p. A-58 ("a PC-relative 24-bit twos-complement address") | confirmed |
| b = P + 1 pushed on the PC stack | UM p. 3-25 ("the top-of-loop address, which is the address of the instruction following the DO UNTIL instruction, onto the PC stack"); TR p. A-58 ("The loop start address is pushed on the PC stack") | confirmed |
| {e, n} pushed on the loop stacks | UM p. 3-25 (end address and termination condition on the loop address stack); UM p. 3-35 ("The DO UNTIL LCE instruction pushes the value of LCNTR on the loop count stack"); TR p. A-58 | confirmed |
| Body b…e runs n times, then exit to e + 1 with both stacks popped | UM pp. 3-25/3-26 Tables 3-9/3-10 (loop-back to the top of the PC stack, termination pops the PC and loop stacks and goes on at e + 1); TR p. A-58 ("The loop executes until the CURLCNTR reaches zero") | confirmed |
| One- and two-instruction counter loops run the body n times | UM pp. 3-28/3-29 Tables 3-11, 3-12 (one instruction, 3 and 2 passes); UM pp. 3-31/3-32 Tables 3-13, 3-14 (two instructions, 2 and 1 passes); short loops add NOP cycles only | confirmed |
| n = 0 excluded; it is 2³² passes on hardware | UM p. 3-35 ("A value of 0 in LCNTR causes a loop to execute 2^32 times") | consistent (lab exclusion) |
| n > 0xFFFF from a register excluded | TR p. A-59 (UREG "a register containing a 16-bit value"); UM p. 3-34 (the loop counter stack is 32 bits wide) | consistent (the sources disagree, so the case is excluded) |
| At most 6 loops | UM p. 3-32 ("The loop address stack is six levels deep"); UM p. 3-34 ("The loop counter stack is six levels deep … both stacks always have the same number of locations occupied") | confirmed (a 7th push would overflow, UM p. 3-33) |
| PC stack shared with calls, ≤ 28 | UM p. 3-25 (DO pushes on the PC stack); UM p. 3-24 (30 entries, interrupt at 29) | consistent (the DOMAIN_V6 bound) |
| Nesting e ≤ e_out − 3, b_out ≤ P ≤ e_out − 3 | UM p. 3-27 ("Nested loops cannot terminate on the same instruction"; "The last three instructions of a loop cannot be a branch"); UM pp. 3-29/3-30 (for a noncounter outer loop, an end "at least two addresses after the end address of the inner loop") | consistent, stricter than the text (lab rule, see O7-1) |
| No branch while a loop is active | UM p. 3-27 (no branch in the last three instructions; the CALL/RTS (LR) exception); UM p. 3-34 (a jump out of a loop needs (LA)) | consistent, stricter than the text (lab rule) |
| DO in a delay slot is bad_sequence | UM pp. 3-20/3-21 ("A loop that is inside the delay branch does a sequential operation after executing the loop and does not jump to the label … the loop is restricted inside the delay branch") | confirmed |
| `remaining` instead of CURLCNTR timing | UM pp. 3-34/3-35 (CURLCNTR is decremented when the instruction at e − 2 executes, so a read at either of the last two instructions gives the next pass's count; the stacks pop "two instructions before the end of the last loop iteration"); UM p. 3-33 (LADDR, same) | consistent: not observable in v0.7 (HV-lcnt) |
| Type 13 and LCNTR from other registers stay unsupported | TR pp. A-58…A-60 | consistent (out of scope) |

## Observations (no change of behaviour)

- **O7-1. The P ≤ e_out − 3 rule is implied.** A legal inner DO has
  e > P and e ≤ e_out − 3, so P ≤ e_out − 4 already. Any DO at
  P ≥ e_out − 3 fails the end rule first. The code checks the rule anyway.
  Mutating it (to e_out − 2 or e_out − 4) gives an equivalent program.
  Minimal example: outer loop b = 0x101, e = 0x120, `DO (PC,1)` at 0x11D →
  unsupported_state, by both rules. Not a disagreement.
- **O7-2. A delay slot at a loop end.** "No delay slot is pending" (§3) is
  read as: no slot was pending when the instruction began. A slot
  instruction at e then follows the slot bookkeeping, and the loop is not
  tested. Inside the domain this cannot happen, because a DO in a slot is
  bad_sequence and branches are rejected inside loops. Minimal example:
  pending_slots = 1, pending_target = 0x400, loop {e = 0x106, rem 3},
  `NOP` at pc = 0x106 → pc = 0x400, loop unchanged.
- **O7-3. A loop stack without its PC stack entry.** A Machine built
  with loop_stack non-empty and pc_stack empty is inconsistent, since b
  is missing. At its loop end, step() returns unsupported_state before
  execution, and a nested DO returns unsupported_state. The contract
  does not say this. Minimal example: pc_stack = {}, loop_stack =
  {{0x106, 2}}, any word at pc = 0x106 → unsupported_state, Machine
  unchanged. This state cannot be reached through DO/step.
- **O7-4. (Settled by the §3 address-bound amendment.)** The lane first
  waived the bound on a loop-back. The amendment states this and also
  makes the loop rule decide the bound for a branch at e. Tested: a
  2-instruction loop ending at 0xFFFFFF (the loop-back works, the last
  pass is bad_address), a 1-instruction loop at 0xFFFFFF, and a JUMP at
  e = 0xFFFFFF (last pass → bad_address, before the branch rule;
  loop-back → unsupported_state from the branch rule).
- **O7-5. Unused register fields on a DO.** The §2 amendment lists the
  non-default fields that are unsupported: cond, delayed, cop, else, rx
  on do_lce, count on do_lce_r. The lane checks exactly these. It ignores
  rn, ry, ireg, ra, rs, rxa and rya on a DO, as v0.6 ignored unused
  registers (O6-4). Minimal example: `LCNTR = 2, DO (PC,2) UNTIL LCE`
  with rn = 77 → ok. If "any other field" was meant to cover these too,
  the coordinator should say so. The decoder never sets them, so
  integration cannot see the difference.
- **O7-6. Wording on UM p. 3-25.** "The last instruction resides at
  location e − 2" refers to the instruction during which the termination
  condition is tested, not the last loop instruction (e is "the address
  of the last loop instruction" in the same section, and Tables 3-9/3-10
  test at e − 2). The model is not affected.
- **O7-7. A branch at 0xFFFFFF inside a loop, not at its end.** The v0.4
  bound waiver for a taken nondelayed branch is kept there, so the branch
  reaches execute() and gets unsupported_state. A plain instruction gets
  bad_address from the bound. Minimal example: pc = 0xFFFFFF, loop
  {e = 0xFFFFF8}, `JUMP 0x10` → unsupported_state; `R1 = R1 + R15` →
  bad_address. Both leave the Machine unchanged.
- **O7-8. remaining = 0.** This is unreachable from a DO. A constructed
  Machine with remaining 0 exits at its end, like remaining 1.

No disagreement with DOMAIN_V7.

## Tests (machine.v7.*)

- `loop`: hand expectations.
  - Bodies and counts: bodies of 1, 2, 3 and 5 instructions × counts 1, 2,
    3, 7 and 0xFFFF × DATA and register count, through run(), with the
    step count, the per-instruction pass counts and both stacks empty
    afterwards.
  - Traces: a step trace of a 2-instruction loop with count 2, and of a
    1-instruction loop (b = e).
  - DO execute(): the pushes, with no register or status change; e at
    P + 0x7FFFFF, e ≤ P (0, −1, raw 0x800000), and e at 0xFFFFFF and 2²⁴.
  - Count: 0, 0x10000, 2³¹ and 2³²−1 from a register; 1 and 0xFFFF ok.
  - Limits: depth 5 → 6 ok, 6 → rejected; PC stack 27 → ok, 28 and 29
    rejected.
  - Nesting: every limit exactly and one past (e_out − 3/−2/e_out/past;
    P = b_out/b_out − 1; P = e_out − 4/−3/−2/e_out). A nested pair through
    run(), and an inner end at e_out − 2 rejected at the inner DO.
  - Depth: 6-deep nesting with counts 2 (innermost body runs 64 times, the
    filler counts checked); a 7th DO rejected.
  - Calls: a loop inside a called subroutine followed by RTS; a DO taking
    PC stack entry 28 under 27 call entries, whose exit leaves those
    entries untouched; a DO at 28 entries rejected.
  - Branches inside a loop: 13 branch forms (all 7 ops, delayed and
    nondelayed, conditional, with parallel and ELSE compute) give
    unsupported_state under a true, a false and an unknown condition, and
    through step(). bad_sequence, the field errors and the cop register
    errors still come first. A jump in a body through run().
  - Delay slots: DO in slot 1 and slot 2 gives bad_sequence before every
    domain check, also through run().
  - Field checks: every case of the amendment, in and out of a slot; count
    ≠ 0 on all 24 other ops; unused DO register fields ignored.
  - Edge cases: the top of PM (both e = 0xFFFFFF cases of the §3 address
    bound, a branch at that end, and O7-7), the missing PC stack entry (O7-3),
    an error at e leaving `remaining` unchanged, execute() never
    sequencing, remaining 0 (O7-8), a slot at e (O7-2), and an outer end
    reached while an inner loop is active.
- `fields`: a sweep of every subset of the 8 DO field violations × both
  ops × slots 0/1/2 × three machines whose domain checks would fail. The
  expected class is computed from the precedence rule, through execute()
  and step(). Also count ≠ 0 on every other op × condition × loop × slot.
- `random`: 200k random instructions (a quarter of them DO forms) on
  machines with random loop stacks, mostly consistent nests, sometimes
  inconsistent ones, with pc often at the loop end. Compared with
  `tests/ref_v7.hpp` through execute() and step(), as whole machines.
  Coverage is guarded per DO outcome, for loop-backs, exits, rejected
  branches and nested pushes.
- `program`: 20k random programs, each a random tree of loops (nesting up
  to 7, counts 1–3 from DATA or R13, sometimes too few fillers, ends moved
  into the body, count 0, DO in a slot, calls into a looping subroutine,
  branches in bodies). run() is compared with the reference run loop.
- `atomic`: 40k random machines and instructions, with loop ends inside
  the program window. The Machine is unchanged on every error of
  execute(), step() and run(). Coverage of every error class of both DO
  ops and of errors at a loop end.
- `v6same`: lab::v7 against lab::v6 on 200k random v0.6 instructions,
  with an empty loop stack and count = 0, through execute() and step().

`tests/ref_v7.hpp` is the independent reference. For everything that is
not a loop it delegates to ref_v6 (which is independent of execute_v6.cpp)
on a converted machine. Branches inside a loop keep ref_v6's errors up to
bad_sequence and turn every other result into unsupported_state. DO has its
own flat predicate lists. step() decides the next state from a case table
before execution. ref_v7 shares no code with execute_v7.cpp.
