# SHARC Lab — Priority Research Update v1.2 (owner, 2026-12-26)

Recorded by the coordinator from the owner's message. The content is unchanged
in substance; the formatting is condensed.

**Priority.** https://github.com/sergev/g21k, inspected at upstream commit
`4a1ac30113973f051941b1b6a4645f8eb1622011`, is now the highest priority of the
A4 toolchain workstream. It holds historical Analog Devices SHARC development
sources:
- a GCC 2.3.3-based compiler;
- an assembler and a linker;
- object generation and inspection;
- instruction encoding, opcode and register definitions;
- relocation handling.

Assign a dedicated agent to it. G1/G2 development continues independently.

## Tasks

1. **Source inventory.** Cover architecture, provenance, licensing, build
   dependencies and processor variants. Inspect:
   - `binutils/include/opcodes.h` and `reg.h`;
   - `binutils/asm/{assemble,codegen,object,reloc,y_tab}.c`;
   - `binutils/cdump/dump.c`;
   - `gcc/g21k/`.
2. **Build feasibility** in an isolated environment. Evaluate (1) a native
   x86_64 build, (2) a GCC multilib 32-bit build, and (3) a legacy-compatible
   Linux environment. The assembler and object inspection come first; the
   compiler is secondary. Document every patch. No global compiler changes and
   no changes to unrelated software.
3. **Instruction compatibility.** Build a 21060-implementation vs 21065L-TR
   matrix covering encoding, compute units, integer and float arithmetic,
   multifunction instructions, DAGs, PM/DM operations, conditions, hardware
   loops and registers. Do not assume full compatibility.
4. **Independent verification.** If the assembler builds, assemble original
   synthetic programs: NOP, register moves, float multiply, float add and
   subtract, fixed-point arithmetic, loads and stores, conditional branches.
   Extract normalised 48-bit words and compare them with the manual-derived
   decoder and the G1/G2 fixtures. The decoder, interpreter and oracle must
   stay independently derived.
5. **Historical sources.** Check whether `sharcdebug.zip` (binutils README),
   `g21k-3.3-src.tar.Z` (GCC README), and any other legitimately accessible ADI
   sources exist, especially a debugger, simulator or disassembler.

## Deliverables

- `research/g21k/REPORT.md`, `BUILD.md`, `ISA-COMPATIBILITY.md`,
  `LICENSE-REVIEW.md`, `TEST-RESULTS.md`;
- reproducible build scripts and original synthetic instruction fixtures.

## Strategic decision

Evaluate each independently:
- **A.** an independent reference assembler;
- **B.** the foundation of our native assembler;
- **C.** a usable C compiler;
- **D.** a reference for object files and relocations;
- **E.** a source of instruction-level regression tests.

Do not abandon the emulator or the oracle work. Report to the coordinator and
update the roadmap.
