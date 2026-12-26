# SHARC Lab — Research Extension v1.3 (owner, 2026-12-26)

Recorded by the coordinator from the owner's message; the substance is
unchanged.

**A8 — LLVM/Clang SHARC compiler architecture.** Assess whether a modern
LLVM-based pipeline is feasible for first-generation SHARC (ADSP-21065L). The
historical g21k backend files are `gcc/g21k/config/21k/21k.{c,h,md}`, about
12,300 lines (sergev/g21k).

## Strategies to compare

- **A.** Restore the historical GCC compiler.
- **B.** A restricted LLVM IR → SHARC assembly translator for DSP kernels.
  **This is the priority for the prototype.**
- **C.** A full LLVM/Clang target.

## Requirements to investigate

- the BITS_PER_UNIT = 32 memory model against LLVM's byte addressing;
- separate PM and DM spaces;
- register classes and addressing modes;
- float semantics and calling conventions;
- persistent DSP state;
- hardware loops and scheduling;
- multifunction instructions and circular buffers;
- integration with the g21k assembler and the lab emulator;
- reusable patterns from existing DSP and Harvard LLVM targets.

## Prototype

- A standalone pipeline on a pinned LLVM version, using LLVM libraries to
  parse and verify IR.
- Kernels:
  1. float multiply
  2. attenuverter
  3. two-input mixer
  4. multiply-add
  5. one-pole low-pass
  6. phase accumulator
- Start with straight-line scalar float. Define the IR subset explicitly and
  reject everything else; never approximate silently.
- FP contraction is off initially.
- Keep three things distinct: the host data layout, the kernel ABI and the
  SHARC memory model.
- Readable assembly comes first. Reuse the assembler and emulator lanes when
  they are ready, without blocking on them.

## Graph compilation

Investigate combining several VCV kernels at IR level: inlining, constant
propagation, dead-code elimination, register reuse, state allocation,
feedback-delay preservation, runtime parameters, and resource-aware
partitioning.

## Deliverables

- `research/llvm/` with REPORT, ARCHITECTURE, MEMORY-MODEL, IR-SUBSET,
  G21K-MAPPING, GRAPH-COMPILATION and ROADMAP;
- `experimental/llvm-sharc/` with original kernels and reproducible tests,
  under independent ownership.

Constraints:
- G1/G2 contracts stay unchanged.
- Prefer installed LLVM packages over building LLVM.
- No GPL compiler code goes into differently licensed components without a
  licence review.
- This is a feasibility study and restricted proof of concept. No hardware.
