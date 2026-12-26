# A8 — LLVM/Clang for first-generation SHARC (ADSP-21065L): feasibility report

Lane lab/llvm (D-016). Base commit 0537d2e. Toolchain: Ubuntu LLVM/Clang
18.1.3, `/usr/lib/llvm-18`. No LLVM build, no new packages. Hardware: none.

**Bottom line:**

- A restricted LLVM IR to SHARC translator (strategy B) is feasible. It is
  demonstrated here for six VCV-style kernels plus the G3 1.31 gain kernel.
- The compiled C version of the G3 gain kernel is **identical, instruction by
  instruction, to the coordinator's hand-assembled G3 listing**, as decoded by
  the decoder lane's real `lab::v2::decode`.
- Three kernels run on the lab emulator and match the IR golden model. The
  other five are verified only against the native build, the IR interpreter
  and a lane-local executor. The emulator does not yet implement their
  instruction forms; this is stated, not faked.
- **Recommendation:** continue with B, grown kernel by kernel. Keep C as an
  option for later. Use A (g21k) as a reference and an assembler source, not
  as the product.

## 1. What was built (`experimental/llvm-sharc/`)

- `sharc-kc` (C++20, about 1.45 k lines in src/, plus 0.9 k lines of tests and tools) reads `.ll` and a slot manifest,
  verifies the module, checks the IR subset, lowers, allocates registers,
  fills delay slots, and emits ADI assembly plus a contract v0.2 logical
  listing.
- Original kernels in C, with committed `.ll` (clang-18 `-O1
  -ffp-contract=off -fno-fast-math`):

| # | Kernel | Instr. (cycles, HYP) | Regs | Compiles | Golden (native = IR = executor) | Lab emulator |
|---|---|---|---|---|---|---|
| 1 | `gain_f32` out = in·gain | 5 | 3 | yes | yes | **yes** (`mul_f32`) |
| 2 | `attenuverter` out = in·att | 5 | 3 | yes | yes; vs vcvref attenuvert (40 dyadic cases) | **yes** |
| 3 | `mixer2` out = (a+b)·level | 7 | 3 | yes | yes; vs vcvref mix6 | no: `fadd`, Type 14 param |
| 4 | `muladd` out = a·b + c (no FMA) | 7 | 3 | yes | yes; a vector where FMA would differ | no: `fadd` |
| 5 | `onepole` y += k(x−y), state | 9 | 4 | yes | yes, 16-sample runs; vs strict binary32 recurrence | no: `fsub`/`fadd`, Type 14 |
| 6 | `phase_acc` float phase with wrap (fcmp + select, S2) | 10 | 3 | yes | yes; vs vcvref `phase_after` (1000 samples, 9 wraps) | no: COMP/IF/PASS, Type 14/17 |
| 6b | `phase_u32` integer phase, wraps mod 2³² | 6 | 3 | yes | yes | no: `iadd`, Type 14 |
| 0 | `gain_q31` 1.31 SSFR (G3 kernel in C) | 5 | 3 | yes | yes | **yes** (`mul_ssfr`); **listing == gain.tsv** |

Rejections, each with a precise diagnostic (13 cases, `llvm_sharc.reject`):

- `contract` flags (`-ffp-contract=fast`), `fdiv`, a data-dependent loop,
  binary64 (`fpext`)
- `llvm.maxnum`/`minnum` clamp, global state, `add nsw`, volatile, array
  indexing (GEP), `fneg`, compare used as a value
- two functions (unlinked graph), and register pressure above 16

## 2. Evidence

All commands run from a clean build on lab/llvm. Results are in HANDOFF.md.

- **TEST `llvm_sharc.golden`** (seed 21065, 4096 vectors per kernel): native
  C (GCC 13, strict FP), the LLVM IR interpreter and the lane-local executor
  of the scheduled SHARC code agree bit for bit for I7 = 0 and 1, with 0
  vectors outside the domain. It also checks all 12 fcmp predicates in 2 select
  forms with equal and opposite-sign operands.
- **Mutation check (manual, not committed):** the tests killed these code
  generator mutants:
  - LT→GE, LT→LE, GT→GE, EQ→LE, GE→GT, NE→EQ
  - releasing registers one instruction early
  - the wrong op for `x+(−c)`
  - tying a select to a still-live register

  The only survivor was "release at the same instruction", which is legal
  code.
- **TEST `llvm_sharc.emulator`** (seed 21065, 2048 vectors × I7 ∈ {0, 1}):
  `lab::v2::run` of the machine lane, linked unmodified, executes the compiled
  listings of gain_f32, attenuverter and gain_q31. Each run takes exactly 5
  steps and ends at `ret_sync`. Out equals the golden value. The other
  buffer half, the untouched registers and I/L are preserved. For the other
  five kernels the test asserts that the listing is refused, with the reason.
- **TEST `llvm_sharc.g3_listing`:** the five decoded words of
  `integration/kernels/gain.tsv` equal the compiled `gain_q31` listing (pm,
  op, registers, I7, imm, DB).
- **TEST `llvm_sharc.refmodel`:** IR semantics against the A7 reference
  models (`reference-models/vcvref`).
- **TEST `llvm_sharc.asm.*`:** emitted text equals `expected/`. Structural
  rules: one `JUMP ret_sync (DB)` followed by exactly two delay slots,
  registers ≤ R15, sync accesses only through I7.
- **DOC:** all instruction semantics are cited in IR-SUBSET.md (TR B-26/B-27,
  B-31, A-63, A-65, A-69; UM p. 2-4, 2-14, 3-15 Table 3-4 footnotes from the
  rendered page, 3-19..3-23). The g21k facts are DOC-3P with file:line
  citations (G21K-MAPPING.md). The LLVM facts are DOC-ext with paths at
  llvmorg-18.1.3 (ARCHITECTURE.md §5).

## 3. Answers to the required investigations

| Topic | Finding | Where |
|---|---|---|
| BITS_PER_UNIT = 32 vs LLVM bytes | LLVM cannot express a 32-bit byte (clang `getCharWidth()` returns 8; DataLayout has literal 8s; the 2019 RFCs stalled). B avoids it with a slot ABI where one scalar is one word. C needs either an out-of-tree byte-size patch set (Embecosm did it for a 16-bit DSP) or 8-bit IR with i8/i16 made illegal and GEP offsets divided by 4 | MEMORY-MODEL.md |
| PM/DM | AVR-style address spaces (`P1`); g21k's PMmode/DMmode is the same idea. Sync kernels need DM only | MEMORY-MODEL.md §3 |
| Register classes | R0-15 shared F/R, DAG1/DAG2 I/M, B/L (must be reserved), MR, and the R0-3/4-7/8-11/12-15 banks for multifunction | G21K-MAPPING.md §2 |
| Addressing | prototype: Type 15 `DM(imm, I7)` and Type 14 absolute. Full: post-modify, pre-modify, ±6-bit immediates | G21K-MAPPING.md §4 |
| FP semantics | exact inside a stated domain (finite, normal or +0, no exact-zero sums); RND32 = 1 and round-nearest assumed (K-1); denormal flush, all-ones NaN and no inexact flag make SHARC differ from IEEE at the edges | IR-SUBSET.md §5 |
| Calling convention | sync kernels have none (I7 is the buffer selector, no stack). g21k and VisualDSP++ use R4/R8/R12 arguments, R0 return, I6/I7 FP/SP; this conflicts with the sync ABI's I7 | G21K-MAPPING.md §5 |
| Persistent state | ABI `state` slots (absolute DM words) outside the optimisation unit; tested over 16 samples and in the feedback graph | MEMORY-MODEL.md §2, GRAPH-COMPILATION.md §4-5 |
| Hardware loops | not needed for per-sample sync code; LLVM `HardwareLoops` + a Hexagon-style MIR pass for C | ARCHITECTURE.md §5 |
| Scheduling | straight-line, single-cycle (HYP); the only scheduling is delay-slot filling | ARCHITECTURE.md §3 |
| Multifunction | Type 15 sync accesses cannot carry compute, so only compute∥compute packing remains (0-2 cycles on these kernels; deferred) | G21K-MAPPING.md §9 |
| Circular buffers | none in g21k; plan explicit intrinsics as Hexagon does; the L/B preservation rule in the sync ABI is open | MEMORY-MODEL.md §3.1 |
| g21k assembler | `asm21k`/`a21000` exist (COFF, 32-bit host, yacc source missing); integration plan written, not executed | G21K-MAPPING.md §10 |
| Lab emulator | contract v0.2 logical listing plus a lane-local stub decode; 3 kernels verified. Needed for the rest: ALU float add/sub, COMP/IF/PASS, Type 14, Type 17, int add | §5 below |
| Reusable LLVM targets | AVR (Harvard), Hexagon (HW loops, packetizer, circular intrinsics), Mips/Sparc/Lanai (delay slots), MSP430/Lanai (size) | ARCHITECTURE.md §5 |

## 4. Strategy comparison

| | A. Restore g21k (GCC 2.x) | B. Restricted IR → SHARC translator | C. Full LLVM/Clang target |
|---|---|---|---|
| Scope | full C (K&R/C89), 2106x | sync DSP kernels: straight-line scalar code, slots, state | full C/C++ |
| Status | sources exist (12.3 k lines + core patches + binutils); no 21065L variant; 32-bit host assumed; yacc source missing for the assembler | **working prototype**, 8 kernels, G3 listing reproduced | none (no SHARC LLVM target exists publicly) |
| FP strictness | division/sqrt by Newton iteration (not IEEE); MODE1 left to the runtime | explicit domain, contraction rejected, division rejected | controllable (strict FP, constrained intrinsics) |
| Sync-module ABI | does not exist; I7 is the stack pointer (conflict); needs a new no-stack, I7-selector code model and `seg_sync` | native: designed around GAIN.md and A6 | must be added as a calling convention or code model |
| Memory model | native 32-bit unit and PM/DM | sidestepped (slots) | the hardest part: non-8-bit byte (out-of-tree patches) or i8-illegal emulation |
| Graph compilation | no IR-level linking | **yes**, via llvm-link and opt (demonstrated) | yes |
| Licence | GPL; output is not affected, but no reuse in lab code without a licence review | original code | Apache-2.0-with-LLVM-exception plus original code |
| Effort to useful (my estimate, HYP) | 1-2 person-months to build and run on a modern host, plus 1-2 for a sync-module code model; ongoing GCC 2.x maintenance | **done for the PoC; 1-3 person-months** for a VCV kernel library (conversions, min/max/clamp, abs, tables, delay lines, multifunction, encoder/COFF via G4) | 3 months PoC + 6-9 months full = **9-12 person-months** for a first usable target, 1-3 engineer-years for production (Embecosm 2018 figures, DOC-ext). Comparable in-tree targets: Lanai 10.5 k, MSP430 8.1 k, AVR 17.1 k lines |
| Main risk | toolchain archaeology, a dead code base | the subset grows ad hoc; every new op needs DOC semantics and emulator support | the byte-size problem; delay slots, multifunction and circular addressing all need custom passes; maintenance of 0.5-1 engineer-month per month |

**Recommendation:**

1. **B now.** It already handles what SCOPE sync modules need: per-sample
   straight-line code, absolute slots, persistent state. It composes graphs
   with standard LLVM passes, and it reproduces the accepted G3 kernel exactly.
2. **A as a reference only.** Build `asm21k` in the g21k lane, if that lane
   succeeds, as an independent encoder to check assembled words. Use g21k's
   multifunction and division patterns as documentation.
3. **C deferred.** Revisit if general C (async modules with loops, library
   code) becomes a requirement. B's checker, executor and test harness carry
   over to C as its test suite.

## 5. Gaps and requests (for the coordinator; no contract edits made)

For the emulator to verify kernels 3-6b, contract v0.2 would need:

- `Fn = Fx + Fy` and `Fn = Fx − Fy` (TR B-26/B-27; AZ/AU/AN/AV/AI flags)
- `COMP(Fx, Fy)` (B-31), `Fn = PASS Fx`, and `IF cond` compute with EQ/NE/LT/GE/LE/GT
- Type 14 `ureg ↔ DM(addr32)` and Type 17 `ureg = data32`
- `Rn = Rx + Ry` for phase_u32

Minimal failing example: `experimental/llvm-sharc/expected/mixer2.nolisting`
gives "no contract v0.2 logical form for `F2 = F0 + F1;` (T2)". This is a
request, not a blocker. It is recorded in HANDOFF.md.

## 6. Risks and uncertainties

- **K-1, MODE1 in the sync chain** (RND32, TRUNC, ALUSAT) is unobserved. If
  TRUNC = 1, every inexact float result differs by up to 1 ulp from the
  golden value.
- **Delay slots:** the code generator follows UM 3-20..3-23. g21k's extra
  "no flag-setter in slot 1" rule is not applied. It does not arise in these
  kernels, but it may matter (G21K-MAPPING.md §7).
- **Cycle estimates** assume one cycle per instruction (HYP). The budget uses
  60 MHz (A-2). If the clock is wrong, only partition.py's parameter changes.
- **Register availability** in the sync context (all of R0-R15?) is HYP.
  Use `max_regs` to restrict.
- **Assembly syntax** was not run through an assembler. The Type 14/17 forms
  and `IF LT F1 = PASS F2;` come from the TR syntax but are not encoded or
  decoded anywhere in the lab yet.
- **A-1:** if the chip is not a 21065L, the ISA subset used here is common to
  the 2106x core, but the memory map (slot addresses) would change.
- **clang -O1 output can change** between LLVM versions. The pinned 18.1.3
  .ll files are committed and tests never run clang.
