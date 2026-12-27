# sharc-kc IR subset, contract v0.4–v0.7 extension

Lane A8 (lab/llvm), D-026 strategy B. This file extends
`research/llvm/IR-SUBSET.md` (sections 1–8 there stay valid: module and
function level, S1 instructions, numeric domain, S2 compare/select, register
limits). sharc-kc diagnostics cite this file as `IR-SUBSET-V7.md §n`.
Everything not listed here is rejected with exit status 2 and a diagnostic; there is no
fallback. Each rejection has a case in `negative/cases.tsv`.

Contract and domain references: `include/lab/contract_v4.hpp` … `contract_v7.hpp`,
`include/lab/DOMAIN_V4.md` … `DOMAIN_V7.md`.

## 1. Control flow and phi nodes

- Terminators: `br` and `ret` only (no `switch`, `indirectbr`, `unreachable`).
  Exactly one `ret` per function.
- A conditional `br` must be one of:
  - the latch of a counted loop (§3);
  - a range guard on an i32 value (§2);
  - a branch on an `fcmp` in the same block whose only use is the branch.
    It becomes `COMP(Fx, Fy); IF cond JUMP …` with the S2 predicate mapping
    (IR-SUBSET.md §6). The jump goes to the successor that is not laid out
    next, so the condition is negated if needed.
- Block layout is reverse post-order with the return block last. A loop's
  blocks are contiguous and its preheader comes directly before its header.
- Phi nodes must be float. Phi copies are `Fd = PASS Fs` on the incoming
  edge. They are ordered so that no source is overwritten first. Copies that
  read each other in a cycle are rejected, because contract v0.7 has no
  register swap and no integer copy.
- Stores: on every path from entry to `ret`, each sync_out slot is written
  exactly once and each state slot at most once.

## 2. Range guards

`if (lo <= x && x <= hi)` on an i32 value with constants 0 ≤ lo ≤ hi ≤ 0x7FFFFFFF.
clang forms such as `icmp ult (add x, -lo), hi-lo+1`, `icmp sgt x, c` and
`icmp eq/ne` are recognised. The guard is lowered with `add_i32` flags:

    t = x + 0;            IF LE JUMP out      (lo >= 1; IF LT for lo = 0)
    t = x + (-lo);        IF LT JUMP out      (only for lo > 1)
    t = x + (-(hi + 1));  IF GE JUMP out      (only for hi < 0x7FFFFFFF)

x ≥ 0 is established first, so neither subtraction can overflow. The flag
reads therefore stay inside the D-020 condition domain: LT/GE/LE/GT are
never evaluated after a fixed-point overflow, and AZ and AN are never both
set. All constants are loaded before the first test, so each later test can
become the ELSE compute of the previous jump (§6). Other integer compares are
rejected.

## 3. Counted loops (DO UNTIL LCE)

A natural loop (LoopInfo) is lowered to `LCNTR = n, DO end UNTIL LCE;`
(immediate count) or `LCNTR = Rk, DO end UNTIL LCE;` (count from a register)
only if all of the following hold:

- one preheader, and one latch that is the only exiting block, with one exit
  block;
- the exit test is `icmp eq (add iv, 1), N` (or `ne` with the successors
  swapped), with `iv = phi [0, preheader], [iv + 1, latch]`. The induction
  variable has no other use, because LCNTR is not readable in contract v0.7;
- N is a constant in 1..65535, or an i32 value that a range guard (§2) bounds
  to [lo, hi] with 1 ≤ lo and hi ≤ 65535. The guard's in-range edge must
  reach the preheader through single-predecessor blocks. DOMAIN_V7 §2 limits
  the count to 1..0xFFFF;
- the body has no conditional branch except the latch's. Branches while a
  loop is active are `unsupported_state` in DOMAIN_V7 §3. Selects (conditional
  PASS) are allowed;
- no store and no call in the body;
- nesting depth ≤ 6 (loop stack), and PC stack use ≤ 28 (DOMAIN_V6/V7).

Emission:
- Loop constants are hoisted to the outermost preheader.
- A loop whose body would be empty gets a NOP. A nested loop whose end is
  closer than 3 instructions to the outer end gets NOP padding, because
  DOMAIN_V7 §2 requires e_in ≤ e_out − 3.
- The DO end is a label on the last body instruction, never a numeric
  address. asm21k stores a numeric end raw (research/g21k fixtures).
- One- and two-instruction loops are inside DOMAIN_V7 (UM Tables 3-9…3-12).
  Hardware timing of short loops is still open (HV-short). `pow_n` emits a
  one-instruction loop.

## 4. Internal functions (CALL / RTS)

- Exactly one externally visible definition (the kernel). Every other
  defined function must be `internal`, must be reached by direct calls, and
  must take and return `float`. Recursion is rejected: the call graph must be
  acyclic. Total PC stack use, including loops, must be ≤ 28.
- Helpers take no pointers, so they access no memory. They may contain
  branches and counted loops (§1, §3). Calls inside loop bodies are rejected.
- Calling convention (lane-local): each helper gets fixed argument and result
  registers. They are coloured top-down (helpers from F15, the kernel from
  F0). Values live across a call cannot use the callee's clobbered registers.
  Without spilling, a conflict is rejected with a register-allocation
  diagnostic.
- A call is `CALL (PC, lbl);` and a return is `RTS;`. When safe, an argument
  copy is folded into the call (Type 9 `CALL (PC, lbl), compute`), and the
  last helper compute into the return (Type 11 `RTS, compute`).

## 5. Multifunction and dual add/subtract

In straight-line segments (between labels, branches, DO, COMP, conditional
PASS and integer adds), sharc-kc pairs operations as follows:
- `Fa = Fx + Fy` and `Fs = Fx - Fy` with the same operands become `addsub_f32`;
- an independent `fmul` and `fadd`/`fsub`/`addsub` become `mf_mul_add` /
  `mf_mul_sub` / `mf_mul_addsub`. The register classes are multiplier inputs
  F0–3 × F4–7 and ALU inputs F8–11 ± F12–15 (DOMAIN_V4).

No operation is reordered across a dependence and nothing is reassociated, so
the float results stay bit-identical (no contraction). If the constrained
allocation fails, sharc-kc retries without pairing.

## 6. Emitted branch forms and options

| form | when |
|---|---|
| `IF c JUMP (PC, lbl);` (Type 8 PC-relative, v0.5) | default for intra-kernel flow |
| `[IF c] JUMP (PC, lbl), [ELSE] compute;` (Type 9, v0.6) | an adjacent independent compute folds into the jump; ELSE only with c ≠ TRUE (DOMAIN_V6); target within −32…31 |
| `JUMP lbl;` (Type 8 direct, v0.4) | `--abs-branches` |
| `CALL (PC, lbl)[, compute];`, `RTS[, compute];` | §4 |
| `JUMP ret_sync (DB);` + 2 delay slots | the single exit, unchanged from v0.2 |

Options: `--abs-branches` (Type 8 direct jumps and calls),
`--no-multifunction`, `--no-short-branches` (no Type 9/11 folding),
`--listing7 FILE` (contract v0.7 logical listing). The golden test checks
that every option combination computes the same words.
