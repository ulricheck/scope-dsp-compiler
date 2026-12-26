# A8 — g21k backend → LLVM mapping (study notes, no code copied)

Source: sergev/g21k pinned at `4a1ac30113973f051941b1b6a4645f8eb1622011`,
cloned outside the repository at
`/home/ecku/projects/sharc-lab-external/llvm/g21k`. Paths are relative to
`gcc/g21k/config/21k/` unless prefixed.

- **Licence:** the compiler is GPL v1-or-later (21k.h:9-23) and binutils is
  GPLv2+ (binutils/asm/Makefile:9-20). This document paraphrases and cites
  only (D-016). Nothing from g21k is in `experimental/llvm-sharc`.
- **Evidence class:** DOC-3P (source reading). Nothing was built or run.
- **Version:** "rel3.3.4 21k/SHARC 3.3.4" (version.c:2), a GCC 2.x base
  (cc0, define_function_unit).

**Size of the port.** It is more than the three files (12,300 lines: c 5384,
h 2221, md 4695). Core-tree patches under `ADI && MEMSEG` add:

- the PMmode/DMmode machine modes (gcc/g21k/machmode.def:69-74)
- the `pm`/`dm` keywords (gcc/g21k/c-lex.c:213-216)
- `TREE_MEMSEG` (gcc/g21k/tree.h:1004)
- a hardware-loop pass, gcc/g21k/doloop.c (925 lines)
- a peephole parallelizer, gcc/g21k/parallel.c (367 lines) with hooks in
  final.c:2343-2508
- an anomaly hook (final.c:1136)

## 1. Storage model

| g21k | Where | Meaning | LLVM / sharc-kc |
|---|---|---|---|
| `BITS_PER_UNIT` 32, `UNITS_PER_WORD` 1 | 21k.h:2062-2071 | the smallest addressable unit is a 32-bit word | no LLVM equivalent; the kernel ABI makes every scalar one word (MEMORY-MODEL.md §2) |
| char = short = int = long = float = pointer = 32 bits | 21k.h:2106-2113; also CCM p. 1-79 (VisualDSP++ data types) | `sizeof(int) == 1` | only `float`/`i32` accepted; i8/i16 would need promotion rules |
| QImode aliased to SImode | 21k.h:55 | byte mode does not exist | same: reject i8 |
| double 32-bit by default (`flag_short_double`, `__DOUBLES_ARE_FLOATS__`), 64-bit only with `-ansi` | 21k.h:749-751, 765-767; default target_flags 017 includes the 64-bit bit (21k.h:659), unresolved | double = float unless strict ANSI | reject `double` (`negative/double.c`); a full target would make C `double` 32-bit, as CCM `-double-size-32` does (CCM p. 1-27) |
| big-endian word order for 64-bit values | 21k.h:2047-2058; 21k.c:3065-3076 | MSW at the lower address | not needed yet |

## 2. Registers

| g21k | Where | Mapping |
|---|---|---|
| 112 hard registers: R0-15, DAG I/B/L/M 0-15, system registers, MRF/MRB | 21k.h:964-1084 | the prototype uses R0-R15 only; a full target needs the RegisterInfo classes GPR (R), DAG1 I/M, DAG2 I/M, B/L (reserved), MR (accumulator), SYS |
| hardwired M5/M6/M7 = 0/+1/−1, M13/M14/M15 = 0/+1/−1 | 21k.h:1091-1096 | the same presets that A6 reports the OS keeps for sync modules; mark them reserved |
| fixed I6/I7 (FP/SP), I14/I15 (PM stack) | 21k.h:1103-1131 | **conflict:** in the sync ABI, I7 = wclk & 1 is the double-buffer selector, not a stack pointer. Sync code must not use g21k's call ABI |
| caller-saved R0, R1, R2, R4, R8, R12, DAG4, DAG12/13 | 21k.h:1139-1166; save order 21k.c:103-109 | relevant only for callable functions (strategy C) |
| sub-bank classes r0-3, r4-7, r8-11, r12-15 | 21k.h:1353-1395 | required for multifunction operand constraints (§9) |
| float and int share R (printed Fn/Rn), no 40-bit mode | 21k.c:1157-1182, 3842-3879 | same in sharc-kc: Fn for float compute, Rn for moves and int |
| allocation order: scratch first (R2, R4, R8, R12…) | 21k.h:2188-2200 | sharc-kc allocates lowest-free; order does not matter for straight-line sync code |
| B/L registers allocatable via GENERAL_REGS (latent circular-addressing hazard) | 21k.h:1450-1491; 21k.c:5271-5299 | a new target must reserve B/L, or track them explicitly |

## 3. Memory spaces

- g21k tracks the PM/DM segment of each pointee in the tree and picks the
  pointer mode from it (21k.c:3346-3387). The DM address mode selects DAG1
  (I0-7/M0-7) and the PM address mode DAG2 (I8-15/M8-15) (21k.h:84-88,
  1228-1256).
- Sections are `seg_pmco`, `seg_dmda` and `seg_pmda` (21k.c:77-79,
  21k.h:210-233). There is no 48-bit PM data and no PX use.
- **LLVM:** address spaces (addrspace(1) = PM) with DataLayout `P` for code,
  as AVR does. The address space selects the register class of the base
  register. sharc-kc rejects any addrspace other than 0. Sync modules need
  `seg_sync`/`seg_mod` (A6 §2.10), which g21k does not know.

## 4. Addressing modes

g21k accepts:

- a bare I register
- absolute addresses
- post-increment/decrement through M6/M7
- post-modify by M or by a constant in −32..31
- I+const and I+M pre-modify without write-back

(21k.c:3591-3736, 21k.h:2205-2210). It has **no circular buffers and no
bit-reverse** (no L/B use).

sharc-kc uses `DM(imm32, I7)` (Type 15) and `DM(addr)` (Type 14). A full
target would add the post-modify forms as ISel patterns plus a
pre-/post-modify formation pass, which LLVM's generic indexed load/store
support covers (`setIndexedLoadAction`).

## 5. Calling convention (for strategy C; not used by sync kernels)

- Arguments: the first 3 named one-word arguments in R4, R8, R12; the rest
  and all varargs on the stack (21k.c:3018-3050). The VisualDSP++ convention is
  the same (CCM pp. 1-338/1-339).
- Return value in R0 (R0:R1 for 64-bit); struct-return pointer in R1
  (21k.h:1834-1850, 2021).
- DM stack with SP = I7 and FP = I6, growing down; return address at FP−1.
- Call: `CJUMP f (DB)` on 2106x, with the old FP and PC pushed in the two
  delay slots. Return: through I12 with `JUMP (M14, I12) (DB)` and `RFRAME`
  (21k.c:407-495).
- **LLVM:** a TableGen `CallingConv` with `CCAssignToReg<[R4, R8, R12]>`
  and a stack fallback. Prologue/epilogue go in `FrameLowering`. A
  `CJUMP`/`RFRAME` pseudo needs expansion after delay-slot filling.

## 6. Floating point

- SFmode is IEEE single.
- Constants are printed as hex of the host float (21k.h:279-282). sharc-kc
  does the same: `R0 = 0x3F800000`, Type 17.
- The compiler never sets MODE1 and leaves RND32/TRUNC to the runtime header
  (21k.c:313-316). sharc-kc makes this assumption K-1, explicitly.
- **Division is not exact:** a RECIPS seed plus 3 Newton steps, or `scalb`
  for powers of two (21k.md:1890-2087). sqrt uses RSQRTS plus 3 steps
  (2092-2165). sharc-kc **rejects** `fdiv` (`negative/fdiv.c`). A future
  version could accept `fdiv` by a power-of-two constant as `SCALB`, which is
  exact.
- float↔int: `FIX`/`TRUNC`/`FLOAT`, plus scaled `FIX x BY n` (21k.md:2225-2286,
  3405-3486). These are needed for 1.31 ↔ float interfacing (D-013), and form
  the next subset extension.
- Compares use cc0 and record whether the flags came from the ALU, the
  multiplier (MS) or the shifter (SZ) (21k.c:4136-4228). Unsigned conditions
  are emulated with AC (21k.md:2962-3091). sharc-kc keeps COMP and its
  conditional use adjacent, so it needs no flag tracking.
- There is **no fma**. Float multiply in parallel with add/sub/min/max uses
  bank restrictions (21k.md:1567-1619).

## 7. Delay slots

- `define_delay` gives branches **2 slots, never annulled**. Slot 1 excludes
  flag-setting insns (mode CCSET) and both slots exclude branches, calls and
  loop insns (21k.md:176-188).
- Unfilled slots get NOPs (21k.c:2947-2974).
- sharc-kc fills both slots of the unconditional exit `JUMP ret_sync (DB)`
  with the last two body instructions. The UM lists only branches, PC-stack
  operations and IDLE as forbidden in delay slots (UM pp. 3-20..3-23).
  g21k's slot-1 exclusion of flag-setting insns concerns its cc0 conditional
  branches. An unconditional jump reads no flags.
- **Open point (HYP):** whether a COMP in slot 1 feeding an IF in slot 2
  behaves like straight-line code. The prototype's kernels never put a COMP
  in a delay slot, because the last two body instructions are stores. The
  restriction is therefore untested; ROADMAP.md item 6 adds a guard.

## 8. Hardware loops

- `LCNTR = N, DO end-1 UNTIL LCE` up to 6 deep (21k.h:57; gcc/g21k/doloop.c).
- No branch in the last 3 instructions of a loop body (21k.c:767-814).
- Loop-pipelining peepholes exist for dot products and reductions
  (21k.md:3999-4464).
- **LLVM:** `HardwareLoops` IR pass plus a Hexagon-style MachineIR pass. Sync
  kernels are per-sample and straight-line, so loops matter only for block or
  async code. They are out of scope for the prototype.

## 9. Multifunction instructions and scheduling

- Explicit patterns cover float multiply plus ALU op. The register banks are
  restricted: multiplier operands R0-3 × R4-7, ALU operands R8-11 ± R12-15
  (21k.md:1567-1619). There are also dual add/sub (1628-1638) and integer MAC
  via MRF.
- A generic post-pass **peephole parallelizer** packs 2-5 consecutive insns by
  type attribute and checks register independence (21k.md:4505-4560,
  21k.c:4338-4752).
- `define_function_unit` values look like placeholders (ready delay 10, issue
  delay 4; 21k.md:212-236) and scheduling is off by default. The real
  "scheduling" is delay-slot filling plus the parallelizer.
- A silicon anomaly workaround inserts a NOP between a DAG2 M/L write and a
  following DAG2 I read (21k.c:4958-5245). Strategy C must reproduce it
  if the anomaly applies to the 21065L (A-4).
- **For sync kernels:** Type 15 slot accesses cannot carry a compute
  (MEMORY-MODEL.md §4), so the only packing available is compute ∥ compute.
  In `onepole`, `F3 = F2 - F0` and `F2 = F1 * F3` are dependent, so nothing
  packs. In `att_mix` (graph), the two attenuverter multiplies are independent
  but both are multiplies. A multiply and an add pair only when independent
  and bank-legal. Expected gain for these kernels: 0-2 cycles. Packing is
  therefore deferred (ROADMAP.md).

## 10. Assembly syntax and the g21k assembler

- g21k emits lowercase ADI algebraic syntax with `!` comments, `;`
  terminators, `.segment /pm seg_pmco; … .endseg;`, `.global`, `.extern`, `.var`
  and `_`-prefixed symbols (21k.h:184-488, 21k.c:1427-1455).
- binutils provides `asm21k` (preprocessor + `a21000`, COFF output), `ld21k`,
  `ldr` and `cdump`. The yacc source is missing; only `y_tab.c` exists. It
  assumes 32-bit hosts. 2106x instructions need `-ADSP21060`
  (binutils/asm/main.c ~210).
- sharc-kc emits `.SEGMENT /PM seg_sync; … .ENDSEG;`, `.EXTERN ret_sync;`,
  `.GLOBAL k_sync;`, uppercase mnemonics and `/* */` comments. The assembler
  manual's directive list covers `.SEGMENT`/`.ENDSEG` as legacy directives
  (asm manual rev 3.4 p. 1-131), and `asm21k` runs a C preprocessor first.
- **Integration plan, not executed:** once the research/g21k lane provides
  a built `asm21k`, assemble `expected/*.s` with `-ADSP21060`, dump with
  `cdump`, and compare the words of the gain kernels with
  `integration/kernels/gain.tsv`. Expect to need lowercase output, `!` comments
  or a symbol for `ret_sync`. No assembler is built in this lane, and the
  prototype does not depend on one (D-016).

## 11. Takeaways

1. g21k shows that a SHARC C compiler works with a 32-bit unit and two pointer
   kinds. LLVM cannot express the first, so strategy B confines programs to
   word-sized scalars.
2. g21k has no circular buffers, no 21065L variant (no "21065" anywhere in
   gcc/ or binutils/) and no sync-module ABI. What a VCV-on-SCOPE compiler
   needs most is absent from it.
3. The reusable knowledge is the register constraints of multifunction
   instructions, the delay-slot rules, the call convention (shared with
   VisualDSP++), and the division/sqrt sequences. They are needed
   in strategy C as documentation, not code.
