# Contract v0.6 domain (coordinator-owned, binding for decoder, machine and oracle)

v0.6 extends v0.5. **Every rule of DOMAIN_V5.md, and through it DOMAIN_V4.md
and DOMAIN_V3.md v0.3.1, applies unchanged**, except the additions below. As
before, lanes confirm each rule against `~/sharc-manuals` and cite pages, and
report any disagreement with a minimal example rather than changing
behaviour. Bit positions not stated here are to be confirmed by the decoder
lane from the TR page renders and the g21k assembler corpus; if they
disagree, stop and report.

## 1. New forms

| op | Encoding | Fields |
|---|---|---|
| `call` | Type 8 direct (44–40 = 00110), B = 1, A = CI = 0 | imm (24-bit absolute), delayed, cond |
| `call_pc` | Type 8 PC-relative (00111), B = 1, A = CI = 0 | imm = raw 24-bit RELADDR, delayed, cond |
| `jump_pc6` | Type 9 PC-relative (01001), B = 0, A = CI = 0 | imm = raw 6-bit RELADDR, delayed, cond, cop, else_compute |
| `call_pc6` | Type 9 PC-relative (01001), B = 1, A = CI = 0 | as jump_pc6 |
| `rts` | Type 11 RTS (01010), LR = 0 | delayed, cond, cop, else_compute |

TR pp. A-45…A-48, A-55. For calls the TR says "A and CI are ignored"; under
the D-004 policy the contract requires them to be 0 and treats a set bit as
`unsupported`. Blank bits must be zero, as for Type 8.

Still `unsupported`: RTI, RTS (LR), (LA), (CI), the indirect forms of Types
9 and 10 (Md, Ic), all of Type 10, and every form v0.5 excluded.

## 2. Compute in Types 9 and 11

The COMPUTE field (bits 22–0) is decoded exactly as a Type 2 compute field:
cop is one of the in-scope compute ops (contract_v6.hpp) or `nop` for an
all-zero field, and the register fields carry that op's operands with the
same rules as standalone (banks, overlap, ra ≠ rs). A compute field that
would be `unsupported` standalone makes the whole word `unsupported`.

The TR (pp. A-48, A-55) says: "If a compute operation is specified without
the ELSE, it is performed in parallel with the jump or call. If a compute
operation is specified with the ELSE, it is performed only if the condition
specified is false. Note that a condition must be specified if an ELSE
compute clause is specified."

- **ELSE (E = 1):** requires COND ≠ TRUE and cop ≠ nop. The compute executes
  exactly when the condition is false; the branch exactly when it is true.
- **No ELSE (E = 0) with cop ≠ nop:** requires COND = TRUE. The TR does not
  say whether a parallel compute under a false condition still executes, so
  conditional branch + parallel compute is `unsupported` in v0.6
  (HARDWARE-VALIDATION HV-par).
- E = 1 with TRUE, or E = 1 with cop = nop, is `unsupported`.
- The condition is evaluated on the status before the instruction: the TR
  ties the ELSE compute to the condition being false (TR pp. A-48, A-55), so
  the decision precedes the compute. The compute's own flag updates never
  affect the branch decision.

## 3. Branch semantics

Let P be the address of the branch instruction (m.pc in execute()).

- **Targets.** call: imm. call_pc: P + s24(imm). jump_pc6, call_pc6:
  P + s6(imm), where s6 reads imm as 6-bit two's complement (TR Type 9, RELADDR:
  "a 6-bit, twos-complement value that is added to the current PC value";
  P as in D-023 / HV-pcrel). rts: the top of the PC stack.
- **Return address** pushed by a call: P + 1 if nondelayed, P + 3 if delayed
  (UM pp. 3-18/3-19 "the decode address … is the return address"; UM p. 3-19 "the
  return address is the third address after the branch instruction").
- **PC stack** (UM p. 3-24): Machine::pc_stack, back() = top. The hardware
  stack holds 30 entries and raises a maskable interrupt at 29. Interrupts
  are not modelled, so the domain is at most 28 entries: a taken call with 28
  entries is `unsupported_state`. A taken rts with an empty stack is
  `unsupported_state`.
- **Range.** A taken branch whose target or return address lies outside
  [0, 2²⁴) is `unsupported_state`.
- **Delayed/nondelayed** exactly as jump (DOMAIN_V4): delayed arms the two
  slots with pending_target = target; nondelayed sets pc = target. The push
  (call) or pop (rts) happens in the same execute() call. Every branch op
  (jump, jump_pc, call, call_pc, rts, jump_pc6, call_pc6) in a delay slot is
  `bad_sequence` (UM pp. 3-20…3-22, delayed-branch restriction list; the mutually exclusive EQ/NE exception stays
  excluded, as in D-022).
- step() treats every branch op as jump: pc + 1 except after a taken
  nondelayed branch. execute() never advances pc for a branch that is not
  taken; at P = 0xFFFFFF the following step() reports `bad_address` under the
  v0.4 rule (oracle `next.pc` = P + 1 describes that step, not execute()).
- The PC stack full/empty sticky flags (STKY, UM p. 3-54) are not modelled;
  in-domain runs never reach them except PCEM, which a hardware comparison
  must mask.

**Order of checks in execute():**
0. field checks, as in v0.5 (fields before `bad_sequence`): an Instruction the
   decoder could never produce is `unsupported`. That covers cop ≠ nop or
   else_compute on an op other than rts/jump_pc6/call_pc6, cop outside the
   in-scope compute ops, the ELSE/TRUE rules of §2, imm ≥ 2²⁴ (call,
   call_pc) or imm ≥ 64 (jump_pc6, call_pc6), and imm ≠ 0 on rts. Register
   fields of cop out of range or in the wrong bank are `bad_register`, as
   for the standalone op;
1. `bad_sequence` if pending_slots ≠ 0 (any branch op);
2. evaluate the condition (old status);
3. if the compute executes (no ELSE and TRUE, or ELSE and false): compute it
   with the standalone rules; any compute error rejects the instruction;
4. if the branch is taken: range of target and return address, then stack
   depth (call) or emptiness (rts);
5. commit atomically: compute writes and flags, then push/pop and pc or
   pending state.
Any error leaves the Machine unchanged.

## 4. Kernel-level semantics and text encodings

As DOMAIN_V5, with the kernel set in integration/kernels/V6-KERNELS.md and
these additions:

- Kernels start with an empty PC stack and must end with it empty; the
  oracle reports `"max_depth"` per row.
- **Runner `decode`/`exec`:** 15 fields, the 13 of v0.4 plus
  `<cop> <else>` (cop as an op name, `nop` if none; else as 0/1). New op
  names: `call call_pc rts jump_pc6 call_pc6`. imm is printed as 8 hex digits.
- **Runner state:** `dump` appends ` stk=<hex6,...>` (top last, `-` when
  empty); a new command `stack <hex6,...|->` sets it.
- **Oracle ops schema `lab.v6ops.v1`:** rows for the branch-with-compute ops,
  each with `"op"`, `"cond"`, `"else"`, `"cop"`, operands, `"status_in"`,
  `"stack_in"`, `"pc"`, and the outcome: `"status"` (ok or the error),
  `"taken"`, `"computed"`, `"result"`/`"written"` as lab.v5ops.v1,
  `"status_out"`, `"stack_out"`, `"next"` (pc or pending target). The v5
  compute rows are not repeated.
- **Oracle kernels schema `lab.v6kernels.v1`:** lab.v5kernels.v1 plus
  `"max_depth"`.
