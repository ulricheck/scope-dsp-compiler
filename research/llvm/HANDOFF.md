# A8 LLVM lane — HANDOFF

- **Branch:** lab/llvm. **Base commit:** 0537d2e (main). main 590ac4f
  (ASSUMPTIONS.md) is not merged, as instructed; A-1/A-2/A-4/A-8 are cited
  where they apply.
- **Owner paths (only these changed):** `research/llvm/`, `experimental/llvm-sharc/`.
- **Toolchain:** Ubuntu LLVM/Clang 18.1.3 (`/usr/lib/llvm-18`, D-016), GCC 13,
  CMake, Python 3.10+.
  - No LLVM build, no packages installed, nothing downloaded at configure time.
  - g21k was cloned for study only, to `/home/ecku/projects/sharc-lab-external/llvm/g21k`
    @ 4a1ac30. It is untracked and nothing from it was copied.

## Paths

- `experimental/llvm-sharc/CMakeLists.txt`: guarded `find_package(LLVM 18.1
  CONFIG)`. Without LLVM it prints a STATUS message and is skipped; checked
  with `-DCMAKE_DISABLE_FIND_PACKAGE_LLVM=TRUE`, which registers 0 llvm_sharc
  tests and configures cleanly. It links LLVM core, irreader, asmparser and
  support (static).
  - The emulator test is built only `if(TARGET lab_machine)`, the G3 listing
    test only `if(TARGET lab_decoder)`, and the graph test only if llvm-link
    and opt are found.
- `src/`: sharc-kc (abi, subset, interp, codegen, mexec, main).
- `kernels/`: original C kernels and their committed `.ll` files
  (`tools/build_kernels.sh` regenerates them; tests never run clang).
- `abi/`: slot manifests.
- `negative/`: 13 rejection cases plus `cases.tsv`.
- `graph/`: graph C files, `.ll` and manifests.
- `expected/`: expected `.s`, `.tsv` and `.nolisting` files, plus `graph_*.s`.
- `tests/`:
  - `golden.cpp`, `host_kernels.cpp`
  - `emulator.cpp` and `stub_decode.cpp` (a lane-local stub; its words are
    table indices, not encodings)
  - `g3_listing.cpp`
- `tools/`: check_asm.py, check_reject.py, check_abi.py, check_refmodel.py,
  graph.py, partition.py, build_kernels.sh.
- `research/llvm/`: REPORT, ARCHITECTURE, MEMORY-MODEL, IR-SUBSET,
  G21K-MAPPING, GRAPH-COMPILATION, ROADMAP, HANDOFF.

## Commands

```
LAB_JOBS=4 bash scripts/test.sh
rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
  && cmake --build build-release -j4 && ctest --test-dir build-release --output-on-failure
ctest --test-dir build -R '^llvm_sharc\.' --output-on-failure
build/experimental/llvm-sharc/sharc-kc experimental/llvm-sharc/kernels/onepole.ll --abi experimental/llvm-sharc/abi/onepole.abi
```

## Results (2026-12-26, this machine)

- `LAB_JOBS=4 bash scripts/test.sh` (Debug): **81/81 passed**, 16 of them
  `llvm_sharc.*`.
- Clean Release build: **81/81 passed**, with no warnings (`-Wall -Wextra
  -Wpedantic -Wshadow -Werror` on lane code).
- Tests:
  - `llvm_sharc.golden` (seed 21065, 4096 vectors per kernel, 16 samples for
    stateful kernels, I7 = 0 and 1): native C = IR interpreter = lane executor
    for all 8 kernels, 0 vectors out of domain. 12 fcmp predicates × 2 select
    forms agree.
  - `llvm_sharc.emulator` (seed 21065, 2048 vectors): gain_f32, attenuverter
    and gain_q31 on `lab::v2::run` match the golden value, 5 steps each. The
    other five kernels are refused with a reason; **they are not
    emulator-verified.**
  - `llvm_sharc.g3_listing`: compiled gain_q31 equals the decoded words of
    `integration/kernels/gain.tsv`.
  - `llvm_sharc.refmodel`, `llvm_sharc.asm.*` (8), `llvm_sharc.reject`
    (13 cases), `llvm_sharc.abi` (11 cases), `llvm_sharc.graph`,
    `llvm_sharc.partition`: pass.
- Manual mutation check of codegen.cpp (not committed): 9 mutants were run.
  Killed: LT→GE, LT→LE, GT→GE, EQ→LE, GE→GT, NE→EQ, early register release,
  wrong op in `x+(−c)`, and a select tie without the liveness check. Survived:
  only the legal "release at the same instruction".
- Resource use: build about 1 min on 4 jobs (static LLVM link of 4 test
  binaries), tests about 3 s.

## Evidence classes

- TEST: the commands above.
- DOC: TR/UM pages cited in IR-SUBSET.md. UM Table 3-4 footnotes were read
  from the rendered PDF page 117, because pdftotext drops the overbars.
- DOC-3P: g21k file:line citations (G21K-MAPPING.md).
- DOC-ext: LLVM 18.1.3 source paths and Embecosm/LLVM RFC pages (REPORT.md,
  ARCHITECTURE.md §5).
- HYP: cycle counts (one cycle per instruction), K-1 (MODE1 RND32 = 1,
  TRUNC = 0, ALUSAT = 0), the availability of all of R0-R15 in the sync
  context, and the strategy effort estimates.

## Dependence on ASSUMPTIONS.md (what changes if wrong)

- **A-1 (21065L):** the instruction forms used (Types 2, 8, 14, 15, 17, 21)
  are 2106x-core forms. If the chip is a 21060/21062, re-check them in that TR.
  The slot and code addresses in `abi/*.abi` are synthetic anyway, so the real
  memory map changes only the relocation values (G4).
- **A-2 (60 MHz):** only the partition budget. `tools/partition.py --mhz F`
  gives budget = floor(F·1e6/48000·0.75): 937 at 60 MHz, 625 at 40 MHz, 1031
  at 66 MHz. The self-test checks 60 and 40 MHz. Update the
  GRAPH-COMPILATION.md §7 numbers.
- **A-4 (silicon per TR/UM Rev 2.0):** if errata exist (delay-slot, DAG or
  premodify), add emitted-code restrictions. ROADMAP step 6 covers the
  delay-slot guard.
- **A-8 (32-bit DM words, RND32 = 1):** the IR-SUBSET.md §5 exactness domain
  relies on RND32 = 1 (and TRUNC = 0). With RND32 = 0 (40-bit), results would
  keep 8 extra mantissa bits in registers and differ from binary32 golden
  values. Either the kernel prologue would have to set MODE1 (not allowed for
  sync modules without A6 confirmation) or the golden model would need 40-bit
  semantics.

## Uncertainty

- The emitted assembly was never assembled. Syntax of Type 14 `DM(addr)`,
  Type 17 immediates, `COMP`, `IF LT F = PASS F` and the `.SEGMENT`
  directives follows TR and the asm manual, but no encoder has checked it.
- The g21k define_delay forbids flag-setting insns in delay slot 1. The UM's
  delay-slot restrictions (pp. 3-20..3-23) do not, and sharc-kc does not
  enforce it. No current kernel has a flag setter in a slot.
- COMP flag behaviour with NaN is undocumented. NaN is excluded from the domain.
- SSFR in the golden test shares `ssfr_mul` between the interpreter and the
  native build. The independent SSFR check is the machine lane's `run()` in
  `llvm_sharc.emulator`.

## Blockers

None for this scope. Request to the coordinator (not a blocker): to make
kernels 3-6b emulator-verifiable, contract v0.3 would need:

- float add/sub, `COMP`, `PASS` and IF-cond compute
- Type 14 `ureg ↔ DM(addr32)` and Type 17 `ureg = data32`
- `Rn = Rx + Ry`

Minimal failing example: `sharc-kc kernels/mixer2.ll --abi abi/mixer2.abi
--listing x.tsv` exits 3 with "no contract v0.2 logical form for `F2 = F0 +
F1;` (T2)" (`experimental/llvm-sharc/expected/mixer2.nolisting`).

## Next check

1. When the g21k lane has a working `asm21k`, assemble `expected/gain_q31.s`
   and compare the words with `integration/kernels/gain.tsv` (ROADMAP step 7).
2. Once contract v0.3 lands, add mixer2, muladd, onepole and phase_* to
   `llvm_sharc.emulator`.
