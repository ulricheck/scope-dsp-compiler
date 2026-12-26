# A8 — Architecture of the experimental pipeline (`experimental/llvm-sharc`)

Strategy B is a restricted LLVM IR to SHARC assembly translator for
sync-module DSP kernels. All code is original. No g21k (GPL) code is used
(D-016).

## 1. Pipeline

```
 kernel.c ──clang-18 -O1 -ffp-contract=off──▶ kernel.ll   (host layout, layer 1)
 kernel.abi (manifest, layer 2)
        │
        ▼
 [1] parse + llvm::verifyModule        (LLVMIRReader, LLVMCore)
 [2] subset/ABI checker                src/subset.cpp   → CheckedKernel or diagnostics (exit 2)
 [3] lowering to machine IR            src/codegen.cpp  (MInst, virtual registers)
 [4] linear-scan register allocation   src/codegen.cpp  (R0-R15, no spill → reject)
 [5] exit + delay-slot filling         src/codegen.cpp  (JUMP ret_sync (DB) + 2 slots)
 [6a] assembly emitter                 emit_asm()        → .s (ADI syntax, readable)
 [6b] contract v0.2 logical listing    logical_listing() → .tsv (gain.tsv columns), or exit 3
```

Graph mode adds a front step: `llvm-link-18` of the kernels plus a graph
function, then `opt-18 -passes=internalize,cgscc(inline),function(sroa,instcombine,early-cse,dce),globaldce`
(GRAPH-COMPILATION.md).

## 2. Components

| File | Role | LLVM dependency |
|---|---|---|
| `src/sharc_kc.hpp` | all interfaces (ABI, CheckedKernel, MInst, executors) | forward declarations only |
| `src/abi.cpp` | manifest parser, overlap and gap checks | none |
| `src/subset.cpp` | verifier call and subset rules (IR-SUBSET.md) | Core, IRReader, AsmParser |
| `src/interp.cpp` | **golden** IR interpreter over llvm::Instruction, with domain checks; SSFR per DOMAIN_V2 | Core |
| `src/codegen.cpp` | lowering, RA, scheduling, emitters | Core |
| `src/mexec.cpp` | lane-local executor of the scheduled machine code (not the lab emulator) | none |
| `src/main.cpp` | CLI `sharc-kc` (`-o`, `--listing`, `--stats`, `--interpret`) | — |

- LLVM components linked: `core irreader asmparser support`, the static
  libraries from `llvm_map_components_to_libnames`.
- CMake: `find_package(LLVM 18.1 CONFIG QUIET)`. When it is not found, the
  directory prints a STATUS message and returns, so other lanes keep building.
- Host FP is compiled with `-ffp-contract=off -fno-fast-math`. On x86-64 that
  is SSE binary32 with round-to-nearest-even.

## 3. Design decisions

1. **No LLVM backend, no SelectionDAG.** The subset is small enough that
   direct lowering from IR instructions is clearer and auditable. It has no
   legalisation and no DAG combines that could change FP semantics. In
   strategy C this would become TableGen patterns.
2. **Explicit rejection, not lowering by approximation.** Every
   unsupported construct stops compilation with the instruction text and the
   IR-SUBSET.md section.
3. **Semantics are pinned to a domain** (IR-SUBSET.md §5) rather than claimed
   globally. SHARC FP is not IEEE at the edges: denormal flush, all-ones NaN,
   no inexact flag (UM p. 2-4).
4. **Program order is kept** for memory operations. The only reordering is
   moving the last two body instructions into the delay slots after the exit
   jump, and that order is identical in execution (UM p. 3-19: the two
   instructions after a delayed branch execute before the target).
5. **Registers:** a single pass with no spilling. A destination never reuses
   a register that dies in the same instruction. That is legal on SHARC
   either way (reads happen before writes in one instruction), but this policy
   reproduces the coordinator's G3 listing exactly.
6. **Select lowering is flag-aware.** The copy `PASS` goes before `COMP`,
   because PASS overwrites AZ/AN.

## 4. Verification chain (all offline and deterministic; CTest `llvm_sharc.*`)

```
 C source ──GCC 13 native (strict FP)──┐
 .ll ──IR interpreter (interp.cpp)──────┼── bitwise equal ──  llvm_sharc.golden  (8 kernels × 4096 vectors, 16 samples if stateful,
 machine code ──lane executor (mexec)───┘                                         I7 = 0 and 1; 12 fcmp predicates × 2 select forms)
 .ll ──interpreter── vs reference-models/vcvref (A7) ────────── llvm_sharc.refmodel
 logical listing ──lab::v2::run (machine lane, unmodified)── vs interpreter   llvm_sharc.emulator (gain_f32, attenuverter, gain_q31)
 gain_q31 listing  ==  lab::v2::decode(gain.tsv words) (decoder lane)      llvm_sharc.g3_listing
 emitted .s / .tsv == expected/ + structural rules                         llvm_sharc.asm.<kernel>
 13 negative kernels → exit 2 + diagnostic                                 llvm_sharc.reject
 manifest errors                                                           llvm_sharc.abi
 graph link/opt/compile + delay preservation                               llvm_sharc.graph
 partition sketch                                                          llvm_sharc.partition
```

- **Independence.** The native C build and the IR interpreter share no code
  with the code generator. The lane-local executor implements the documented
  SHARC rules (COMP flags, Table 3-4 conditions) separately from the lowering.
- **Not fully independent: SSFR.** For `gain_q31`, `ssfr_mul` is shared by
  the interpreter, the executor and the native build. Independent evidence
  comes from the machine lane's own SSFR in `llvm_sharc.emulator` and from the
  oracle lane through the G3 acceptance tests.
- **Emulator integration.** A lane-local stub `lab::v2::decode` maps the
  made-up words `0xEE…i` to entry *i* of the compiled listing. The words are
  not encodings. This lets the unmodified machine-lane `run()` fetch,
  sequence the delay slots and execute. The test checks steps = 5 and the
  final pc; that only the `sync_out` word of the selected half changed; that
  the other half and the untouched registers are preserved; and that
  out = golden.

## 5. Reusable LLVM design patterns (for strategy C; DOC-ext, llvmorg-18.1.3)

| SHARC need | LLVM precedent |
|---|---|
| Harvard PM/DM | AVR address spaces: DataLayout `P1`, `__flash` addrspace(1) (AVRTargetMachine.cpp:30-31, AVR.h:43-49) |
| hardware loops `LCNTR/DO UNTIL` | generic `HardwareLoops.cpp` (set/start.loop.iterations, loop.decrement; Intrinsics.td:2423-2455); MachineIR conversion as in `HexagonHardwareLoops.cpp`; also PPC CTR loops, ARM low-overhead loops |
| 2 delay slots | `MipsDelaySlotFiller.cpp`, Sparc `DelaySlotFiller.cpp`, `LanaiDelaySlotFiller.cpp` (all one slot; SHARC needs two) |
| multifunction packing | `DFAPacketizer`/`VLIWPacketizerList`, `HexagonVLIWPacketizer.cpp`; SHARC's register-bank rules need a custom legality check (g21k does it in a peephole, 21k.c:4338-4524) |
| circular buffers | Hexagon `llvm.hexagon.circ.*` intrinsics (IntrinsicsHexagon.td:69-76, HexagonISelDAGToDAG.cpp:198) |
| strict FP | no `contract` and `-ffp-contract=off`; `"denormal-fp-math-f32"` to describe flush-to-zero (LangRef.rst:2313-2349) |
| word addressing | none upstream; Embecosm out-of-tree 16-bit char work (REPORT.md §5) |
