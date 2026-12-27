# Machine lane notes, contract v0.6 (D-024)

`lab::v6::execute`, `step` and `run` live in `machine/execute_v6.cpp`. They
follow `include/lab/DOMAIN_V6.md` at main 3c40d55 (D-024 plus the step 0
field-check amendment), which builds on DOMAIN_V5/V4/V3.1. Everything not
listed here is as in NOTES_V5.md and NOTES_V4.md. Where I read a manual
passage differently, the code still follows the contract; such points are
under "Observations", each with a minimal example. The v0.1 to v0.5 sources
and tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`; only short
quotes are committed):
- UM = User's Manual, sha256 f13a9673…b5ef
- TR = Technical Reference, sha256 2395faeb…4c69

I did not read decoder/, oracle/, research/g21k/ or the V6-KERNELS.md
listings.

## Implementation

- `execute_v6.cpp` is `execute_v5.cpp` copied into `lab::v6`. The compute
  ops were moved into one function `compute(regs, status, ins)` that works
  on a register array and a Status. Standalone compute ops call it on
  `m.r`/`m.status` directly (as before, it validates everything before it
  writes). The Type 9/11 `cop` calls the same function on local copies,
  with the instruction `compute_of(ins)` = {op = cop, the same register
  fields, cond = TRUE}.
- All seven branch ops (jump, jump_pc, call, call_pc, rts, jump_pc6,
  call_pc6) share one function `branch()`:
  1. condition on the old status (D-020 / az∧an rows → unsupported_state);
  2. `runs` = cop ≠ nop and (ELSE ? condition false : condition true);
     if it runs, compute into local copies, and any error rejects;
  3. not taken: commit the local registers/status (the ELSE compute, or
     nothing), done;
  4. taken: target (imm; P + s24(imm); P + s6(imm); top of stack for rts,
     with an empty stack → unsupported_state), then the target range
     [0, 2²⁴), then for calls the return address P + 1 / P + 3 < 2²⁴, then
     the depth (a call needs fewer than 28 entries);
  5. commit: registers and status, push or pop, then pc (nondelayed) or
     pending_slots = 2 / pending_target (delayed).
  A call reserves the vector slot before the first write, so even an
  allocation failure leaves the Machine unchanged.
- jump and jump_pc now go through `branch()` too; machine.v6.v5same checks
  they behave exactly as in lab::v5.
- step() is the v0.5 step with `is_branch` in place of `is_jump`: a taken
  nondelayed branch of any kind outside a delay slot skips the pc + 1
  bound and ends the step with pc = target.

## Error precedence

`execute()` (first match wins):

1. `unsupported` (DOMAIN_V6 §3 step 0):
   - unknown op or condition;
   - a condition other than TRUE on an op that is neither compute nor
     branch; `delayed` on a non-branch op;
   - cop ≠ nop or else_compute on any op other than rts, jump_pc6,
     call_pc6;
   - cop not one of the 11 in-scope compute ops;
   - ELSE with TRUE, ELSE with cop = nop, cop ≠ nop without ELSE under a
     non-TRUE condition;
   - imm ≥ 2²⁴ on jump, jump_pc, call, call_pc; imm ≥ 64 on jump_pc6,
     call_pc6; imm ≠ 0 on rts.
2. `bad_register`: the op's own registers (as v0.5), and for rts, jump_pc6,
   call_pc6 with cop ≠ nop the registers of cop exactly as standalone
   (range, multifunction banks, ra ≠ rs; rn = ra / rn = rs allowed). With
   cop = nop the register fields are unused and ignored, as are the unused
   register fields of call and call_pc (as for jump in v0.5).
3. `bad_sequence`: any branch op while pending_slots ≠ 0.
4. Condition unknown (LT/GE/LE/GT with az ∧ an, or ¬af ∧ av) →
   `unsupported_state`. This also holds for an ELSE form, whose compute
   then does not run.
5. `unsupported_number`: a compute that runs (standalone, parallel TRUE, or
   ELSE with a false condition).
6. `unsupported_state`: taken branch with target outside [0, 2²⁴), a call
   whose return address is ≥ 2²⁴, a call with 28 or more entries, an rts
   with an empty stack; L[ireg] ≠ 0 (dm_load/dm_store).
7. `bad_address`: region or initialisation checks (memory ops only).

Notes on 5/6: for a branch with a parallel compute, a compute error wins
over every branch error (the DOMAIN_V6 order, step 3 before step 4). For
rts, emptiness is checked before the target range; both are
unsupported_state, so the order is invisible. A false condition never
checks range or stack.

`step()`:

1. pc ≥ 2²⁴, or no pm[pc] → `bad_address`;
2. decoder errors are returned unchanged; `{ok, nullopt}` → `unsupported`;
3. the next sequential pc = pc + 1 must be < 2²⁴, otherwise `bad_address`,
   except in the last delay slot or for a taken nondelayed branch (any of
   the seven ops) outside a delay slot. Examples at pc = 0xFFFFFF:
   - `CALL 0x10` (nondelayed): unsupported_state (return address 2²⁴);
   - `CALL 0x10 (DB)`: bad_address (the bound comes first);
   - `JUMP (PC, -1)` (Type 9): ok, pc = 0xFFFFFE;
   - `RTS` with stack {0x20}: ok, pc = 0x20;
   - `IF EQ JUMP (PC, 1), ELSE F3 = F1 + F2` with EQ false: bad_address
     (sequential instruction).
4. `execute()` precedence as above;
5. pc and slot bookkeeping as v0.4/v0.5. A delayed call or rts pushes or
   pops in the branch's own step; the two slots then run and the step
   after the second one goes to pending_target.

Any error leaves the Machine bit-identical, the PC stack included. This is
checked by `machine.v6.atomic` and by `exec_atomic` in every hand test.

## Manual confirmation of each DOMAIN_V6 rule

| Rule | Manual | Verdict |
|---|---|---|
| call/call_pc are Type 8 with B = 1 | TR pp. A-46/A-47 (opcode figures `00110`/`00111 B A COND … J CI`; B "Selects the branch type, jump or call. For calls, A and CI are ignored.") | confirmed (encoding is the decoder's; A = CI = 0 is the D-004 policy) |
| jump_pc6/call_pc6 are Type 9 PC-relative (01001) with a COMPUTE field | TR pp. A-48, A-50 (opcode figure `01001 B A COND RELADDR J E CI`, COMPUTE in bits 22–0) | confirmed |
| rts is Type 11 (01010) with LR, E, J and a COMPUTE field | TR pp. A-55/A-56 (opcode figure `01010 COND J E LR`, COMPUTE 22–0) | confirmed |
| Type 9 RELADDR is 6-bit two's complement added to the current PC | TR p. A-48 ("The PC-relative address is a 6-bit, twos-complement value"), p. A-51 (RELADDR "added to the current PC value") | confirmed; reference point P as D-023 (O5-1, HV-pcrel) |
| Call target: imm, P + s24(imm), P + s6(imm); rts target = top of PC stack | TR p. A-47; UM p. 3-16 ("A return causes the processor to branch to the address stored at the top of the PC stack"); TR p. A-55 (same sentence) | confirmed |
| Return address P + 1 nondelayed | UM p. 3-18 ("For a call, the decode address (the address of the instruction after the call) is the return address"; Table 3-5 "for call, n+1 pushed on PC stack") | confirmed |
| Return address P + 3 delayed | UM p. 3-19 ("In the case of a call, the return address is the third address after the branch instruction"; Table 3-7 "For call, n+3 pushed on PC stack") | confirmed |
| Push/pop in the branch's own execute(), also when delayed | UM pp. 3-18/3-19 Tables 3-5…3-8 (push/pop in CLK2, before the slots retire); UM p. 3-24 ("You can read the PC stack … immediately after a delayed call or return, but the result will indicate that the return address on the PC stack has been pushed or popped, even though the branch has not actually occurred") | confirmed |
| At most 28 entries; call at 28 and rts on empty are unsupported_state | UM p. 3-24 ("thirty locations deep by 24-bits wide"; "A PC stack interrupt occurs when twenty-nine locations in the PC stack are filled"); empty-stack RTS is not described | consistent: a call at 28 would reach the almost-full interrupt state, which is not modelled; empty RTS is a lab rule |
| Target and return address range [0, 2²⁴) | UM p. 3-24 (24-bit stack entries); TR p. A-47 (24-bit ADDR/RELADDR), no wrap-around rule | consistent, conservative (lab rule, as D-023) |
| Condition: branch taken iff true | TR p. A-48 ("The jump or call is executed if a condition is specified and is true"); TR p. A-55 ("The return is executed if a condition is specified and is true"); UM p. 3-16 | confirmed |
| ELSE compute runs exactly when the condition is false | TR p. A-48 and p. A-55 ("If a compute operation is specified with the ELSE, it is performed only if the condition specified is false") | confirmed |
| ELSE requires a condition | TR pp. A-48, A-55 ("Note that a condition must be specified if an ELSE compute clause is specified") | confirmed (ELSE + TRUE → unsupported) |
| Compute without ELSE runs in parallel; under a non-TRUE condition excluded | TR pp. A-48, A-55 ("If a compute operation is specified without the ELSE, it is performed in parallel with the jump or call / with the return") | consistent: the text does not say what happens under a false condition (HV-par), so the exclusion is a lab choice |
| ELSE with no compute is unsupported | TR p. A-50 (E "Specifies whether or not an ELSE clause is used"), p. A-51 (COMPUTE "is a NOP if no compute operation is specified") | consistent (lab rule: the encoding is meaningless) |
| Condition on the old status; compute flags never decide the branch | UM p. 2-10 (reads in the first half-cycle, writes in the second); UM pp. 3-13…3-15 Table 3-4 (conditions are functions of the ASTAT flags) | consistent |
| COMPUTE decoded as Type 2, same register rules | TR p. A-50/A-56 (COMPUTE field 22–0, same width and position as Type 2) | consistent (decoder confirms the bits) |
| Delayed / nondelayed exactly as jump | UM pp. 3-17…3-20, Tables 3-5 to 3-8 (identical pipeline for jump, call and return); TR p. A-47 and p. A-56 J bit | confirmed |
| Every branch op in a delay slot is bad_sequence | UM p. 3-22 ("You cannot have a jump, call, or return after a jump in a delay branch"); the mutually exclusive EQ/NE exception stays excluded (D-022) | consistent, wider than the text (O6-1) |
| RTI, RTS (LR), LA, CI, indirect and Type 10 stay excluded | TR pp. A-45…A-56 | consistent (out of scope) |

## Observations (no change of behaviour)

- **O6-1. Delay-slot rule after call/rts.** UM p. 3-22 states the
  restriction for a jump, call or return "after a jump in a delay branch".
  It does not name the delay slots of a delayed call or return. The
  contract excludes every branch op in every delay slot, which the code
  follows. Minimal example: `CALL 0x40 (DB); RTS; NOP` — the contract and
  this lane give bad_sequence at the RTS; the text alone does not say. Not
  a disagreement (conservative).
- **O6-2. Out-of-range stack entries.** The hardware stack is 24 bits wide
  (UM p. 3-24), so an rts target ≥ 2²⁴ cannot occur from calls. The lane
  still checks the popped value against [0, 2²⁴) and reports
  unsupported_state, for a Machine built with such an entry. Minimal
  example: pc_stack = {0x1000000}, `RTS` → unsupported_state, Machine
  unchanged.
- **O6-3. step() bound before the return-address check.** As O5-3, a
  delayed call at 0xFFFFFF gives bad_address through step() (pc + 1 bound)
  but unsupported_state through execute() (return address 2²⁴ + 2). The
  lane's own v0.4 rule; DOMAIN_V6 does not order them.
- **O6-4. Unused fields.** Register fields of call/call_pc, and of
  rts/jump_pc6/call_pc6 with cop = nop, are ignored (not checked), as the
  v0.5 lane ignored them for jump. DOMAIN_V6 step 0 lists only the imm and
  cop rules. Minimal example: `CALL 0x200` with rn = 99 → ok.
- **O6-5. TR examples outside the domain.** TR p. A-49
  `IF EQ CALL(PC,17)(DB), ELSE R6=R6-1;` and p. A-56
  `IF SZ RTS, ELSE R0=LSHIFT R1 BY R15;` use computes (and SZ) that are not
  in scope, so they are unsupported words. No v0.6 rule is affected.

No disagreement with DOMAIN_V6.

## Tests (machine.v6.*)

- `call`: hand expectations. Return addresses P + 1/P + 3 for all three call
  forms, targets including the raw 6-bit field 0x20 = −32 and 0x3F = −1,
  rts popping back(); depth 27 → 28 ok and 28/29 rejected for every call
  form, false conditions at 28 and on empty, rts on empty, jumps ignoring
  the stack; 28 nested calls and 28 returns through step(); target and
  return-address ranges at both ends of PM; every branch op (with and
  without compute) in slot 1 and slot 2, before the empty/full stack and
  the condition; ELSE and parallel compute (taken and not, flags, mf with a
  MUL/ALU overlap); compute error before full stack, range and empty stack;
  step() at 0xFFFFFF; run() of a delayed call/return (8 steps), a
  nondelayed one (4 steps), a stray RTS and unbounded recursion (28 steps).
- `fields`: the step 0 field checks, each in and out of a delay slot and
  through step(): cop/else on all 21 other ops, 13 non-compute cops, the
  ELSE/TRUE rules for 11 cops × 6 conditions, imm bounds, rts imm ≠ 0,
  cop register range/banks/ra = rs, overlaps allowed, unused fields
  ignored, and field errors over stack/range/state errors.
- `random`: 200k random instructions (half v0.6 branch ops; random PC
  stacks of depth 0…28) against `tests/ref_v6.hpp`, through execute() and
  step(), whole machines. Coverage guard per new op and per sub-case.
- `program`: 20k random programs with three subroutines (balanced
  returns), stray returns, recursion to the depth limit and non-empty
  initial stacks (unbalanced), Type 9 compute, against the reference run
  loop.
- `atomic`: 40k random machines and instructions; the machine is unchanged
  on every error of execute(), step() and run(), with coverage of every
  error class of the new ops.
- `v5same`: lab::v6 against lab::v5 on 200k random v0.5 instructions,
  through execute() and step(); the v6 PC stack must stay untouched.

`tests/ref_v6.hpp` is the independent reference. It reuses the ref_v5
compute body (`exec_plain`) and adds a separate branch sequence: field
checks by an imm-maximum per op, the compute as a standalone instruction on
a Machine copy, targets by arithmetic shifts of the raw field, and stack
and range checks on 64-bit values.
