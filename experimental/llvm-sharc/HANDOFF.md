# A8 LLVM lane: IR-SUBSET-V18 (`table[i]` with a proven run-time index)

- **Branch:** lab/llvm. **Base commit:** 312d4f3 (main; fast-forwarded). The final commit
  is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V18.md` (new): the proof rules, the lowering, the table layout assumption,
    kernels, the cost against a switch, tests, open items;
  - `src/subset.cpp`: `idx_range` (a new range function; `i32_range` is unchanged),
    `branch_bounds` (dominating icmp edges), `FunctionChecker::index_proven`; the
    data-dependent index path (`local_index`) also accepts an array-slot base; a proof is
    required for array slots and V15 locals; refusals name the missing bound; the transfer
    word needs a `local` line for slot tables; offset I registers for `x + k`; zext of a
    table index is absorbed as for locals;
  - `src/sharc_kc.hpp` (`MemAccess::table`), `src/codegen.cpp`: "table index" comments, M reuse
    for the same index in a block (reset at block start and at calls);
  - `tables/` (new): `ptable`, `seq3`, `chordstep` (.c, clang-18 .ll, .abi);
    `tools/build_kernels.sh` covers tables/;
  - `tests/v18.cpp`, `tests/host_kernels18.cpp` (new), `CMakeLists.txt` (g9 block),
    `tools/check_cycles18.py` (new);
  - `expected/v18/` (`<k>.s17`, `module/<k>.s17`, `asm21k_words.tsv`, `cycles.tsv`),
    `tools/asm21k_words.sh` (expected/v18 branch).
  - Kernels without a data-dependent array-slot access are byte-identical: all earlier
    goldens pass.
- **Build / test:** `LAB_JOBS=24 bash scripts/test.sh` (Debug): 796/796 passed, no warnings;
  after the last codegen edit, `ctest -R llvm_sharc` in Debug: 160/160 passed.
  Release scratch tree (GCC 13, `-DCMAKE_BUILD_TYPE=Release`, `--parallel 24`), `ctest -R llvm_sharc`:
  160/160 passed, no warnings. The asm21k fixture comes from
  `bash tools/asm21k_words.sh <g21k build-m32> <fresh dir> expected/v18`, run twice with
  identical output. The .ll files regenerate byte-identically from the .c files.
- **New CTests for g4p:** `llvm_sharc.v18.golden`, `llvm_sharc.v18.negative`,
  `llvm_sharc.v18.emulator`, `llvm_sharc.v18.module`, `llvm_sharc.v18.cycles`.
- **Results (TEST):**
  - IR interpreter == native C == lane-local executor (x8) on 64 vectors x 24 samples per
    kernel, with index sources that include INT32_MIN/MAX, -1, N - 1, N and 2N. Nine IR proof
    cases agree on 1,280 runs each.
  - On the real lab::v17 decoder and machine under MODE1 0x14FC: 6,144 runs per kernel are
    bit-exact, with the same step counts as the executor. The module texts with the tables at
    `_priv = 0xD601` agree.
  - asm21k words == lab-asm words. The access is the existing Type 3 premodify
    (`dm_load_pre` / `dm_store_pre`): no new form.
  - Cost (flow model, syncCycles): the table form costs 17 cycles for N = 4, 8 and 16, against
    26, 29 and 33 for a switch lookup (IR-SUBSET-V18.md §5).
  - Negative tests: 14 refusals, each with the bound it names (IR-SUBSET-V18.md §6).
- **Evidence:** TEST for all of the above. HYP: the cycle counts on hardware, and how a real
  host writes a table (below).
- **Uncertainty:**
  - V15 locals now need the same proof. No earlier kernel or test was affected (TEST), but a
    user kernel that relied on an unproven local index is now refused.
  - `urem` by a constant that is not a power of two stays refused: the contract has no exact
    lowering for it.
- **Blockers:** none.
- **Next check:** an HV run of ptable with a host-written param_array, once the module lane
  decides how the host writes tables.

## For the module lane: how the compiler sees a table

The compiler does not design the host side. It assumes the following (IR-SUBSET-V18.md §3):

1. A table of N elements is N consecutive 32-bit DM words: element `e` is at `base + e`
   (stride 1, no double buffer, no I7 offset).
2. `base` is fixed when the code is linked: the `.abi` address in the absolute form, or
   `_priv + off` in the module form, where param_array and state_array are private words
   (`.abi` order, N words each), as today. The prologue sets `B a = base` at every sample
   entry. There is no pointer word, so the table cannot move at run time.
3. The kernel never writes a param_array. A state_array is kernel state.
4. Each access reads one word. A host write in the middle of a sample can mix old and new
   elements within that sample, but never tears a word. A consistent table is the host's
   job, for example by double-buffering whole tables under a select param.
5. The kernel guarantees `0 <= index < N`, so the host need not pad or clamp.
6. Each kernel with a table index also needs one private word, the index transfer word
   (`local <addr> 1` in the `.abi`; `_priv + off` after the spill words in the module form,
   as in V15).

Open questions for the module/driver lane, with a minimal example (tables/ptable.abi:
`slot 0 table param_array f32 0xC000 16`; module form `_priv + 0 .. _priv + 15`):

- How does the host set a param_array's words? There is no pad for it today, because
  private words are not host-visible.
- A "table made of pads that lie one after the other" matches assumption 1 only if the pads
  are single words at consecutive addresses (like the V17 async pads). Double-buffered
  sync/param pads are pairs selected by I7, and would need a stride-2 form that this subset
  does not have. If the module lane picks a contiguous pad block, the compiler side would be a
  new slot kind (for example `async_array`). That change is small, but it needs the layout
  first.

# A8 LLVM lane: IR-SUBSET-V17 (`async_in`, phase 1)

- **Branch:** lab/llvm. **Base commit:** 3176bce (main; fast-forwarded). The final commit
  is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V17.md` (new): slot kind, the one-load rule and why, refusals, module form,
    kernels, tests, the writer request, open HV;
  - `src/sharc_kc.hpp`, `src/abi.cpp`: `SlotKind::async_in`, `Slot::midi`; `.abi`
    `slot <n> <name> async_in <f32|i32|midi> <addr>` (one word); `async_out` refused (phase 2);
    `midi` only on async_in;
  - `src/subset.cpp`: `hoist_async_loads` (loads only; one load at the entry; store, call, select,
    GEP, volatile, two types refused); store to async_in refused;
  - `src/codegen.cpp`: async_in is an input pad read as Type 14 `DM(input<i>)` (never I7),
    header lines, `async_rule_violation` (internal error);
  - `src/mexec.cpp`: second load or I7 read of an async word in one sample refused;
  - `async/` (new): `midiclk`, `asyncgain` (.c, clang-18 .ll, .abi); `tools/build_kernels.sh`
    covers async/;
  - `tests/v17.cpp`, `tests/host_kernels17.cpp` (new), `CMakeLists.txt` (g8 block);
    `tests/{module,v13,v14,v15,v16}.cpp`: `case async_in` in their slot switches (unchanged behaviour);
  - `expected/v17/` (`<k>.s17`, `module/<k>.s17`, `asm21k_words.tsv`), `tools/asm21k_words.sh`
    (expected/v17 branch).
  - Kernels with no async_in slot are byte-identical: all earlier goldens pass.
- **Build / test:** `LAB_JOBS=24 bash scripts/test.sh` (Debug): 790/790 passed, no warnings.
  Release scratch tree (GCC 13, `-DCMAKE_BUILD_TYPE=Release`, `--parallel 24`), `ctest -R llvm_sharc`:
  155/155 passed, no warnings. The asm21k fixture comes from
  `bash tools/asm21k_words.sh <g21k build-m32> <fresh dir> expected/v17`, run twice with
  identical output.
- **New CTests for g4p:** `llvm_sharc.v17.golden`, `llvm_sharc.v17.negative`, `llvm_sharc.v17.emulator`,
  `llvm_sharc.v17.module`.
- **Results (TEST):**
  - IR interpreter == native C == lane-local executor (x8) on 64 vectors x 40 samples per kernel.
    midiclk gives 199 clock pulses.
  - On the real lab::v17 decoder and machine under MODE1 0x14FC: 7,680 runs per kernel are
    bit-exact.
  - Mid-sample overwrites of the async word at every instruction boundary (8,956 and 4,320)
    always give the result for exactly one word: the new word before the load, the old word after.
  - The module texts agree. Declared as `param` (I7 read) with the same async cell, they differ
    on 32/32 vectors (HYP-A1 shown in the emulator).
  - asm21k words == lab-asm words. The async load is Type 14 `100x0000c30x`: no new form.
  - Negative tests: see IR-SUBSET-V17.md §5.
- **Request to the module lane (writer, ASYNC-PADS.md §6.2):**
  - Accept `async_in` with pad types 0x0001 i32, 0x0002 f32 and 0x000E midi.
  - In `check_site`, accept only the Type 14 load (0x10, type-3 relocation against `input<i>`,
    addend 0) for an async_in input.
  - Minimal example: `lab-asm --contract 17 --format obj expected/v17/module/midiclk.s17` plus
    `async/midiclk.abi`. Today: `write_kernel_module: midiclk.abi:5: unknown slot kind 'async_in'`.
  - The syntax is exactly ASYNC-PADS.md §6.1.
- **Uncertainty:**
  - HYP-A2 (one word does not tear) and HYP-A1 on a card (C1 and C2 of ASYNC-PADS.md §7).
  - OPEN-9 is answered here by making one load per sample a compiler rule.
- **Blockers:** none for this lane. Packaging an async kernel needs the writer change above.
- **Next check:** the module lane's writer, then card runs C1 to C3.

# A8 LLVM lane: IR-SUBSET-V16 (per-module RND32, contract v0.17, D-053)

- **Branch:** lab/llvm. **Base commit:** 282465d (main; fast-forwarded). The final commit
  is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V16.md` (new): which kernels get the MODE1 sequence and why (the
    RND32-dependent list), the sequence, the checker, the `mode1save` ABI line, the cycle
    table, tests, open HV;
  - `src/sharc_kc.hpp`, `src/abi.cpp`: `.abi` `mode1save <addr>` (checks: duplicate, fields,
    short-word space, slot/spill/local overlap); `MOp::mode1_save` / `mode1_restore` /
    `bit_set_mode1`; `MInst::mode1_seq`; `CompileOptions::mode1_fault` (test only);
    `rnd32_dependent`, `needs_rnd32`, `settling_safe`, `mode1_rule_violation`, `uses_v17`;
    `ModuleLayout::mode1_off`;
  - `src/codegen.cpp`: the sequence at `--contract 17` (entry save + BIT SET + settling
    instruction, restore in the exit block after its last unsafe instruction + settling
    instruction; never folded or moved into a delay slot), the checker (internal error),
    text / Type / listing17 names, module operand `_priv + k` and header line;
  - `src/main.cpp`: `--contract 17`, `--listing17`; older listings refused (exit 3) when the
    sequence is present;
  - `src/mexec.cpp`: lane-local executor starts at MODE1 0x14FC and enforces settling, RND32
    in effect for RND32-dependent ops, restore at the exit;
  - `tests/v16.cpp` (new), `CMakeLists.txt` (g7 block), `tools/check_v16.py`,
    `tools/check_cycles16.py` (new), `tools/asm21k_words.sh` (expected/v16 branch);
  - `expected/v16/` (10 goldens: `<k>.s17`, `<k>.v17.tsv`, `module/<k>.s17`, `abi/<k>.abi`;
    `cycles.tsv`, `asm21k_words.tsv`). The suffix is `.s17`, and the table is not under
    expected/asm21k_words*.tsv. assembler.v17.normal (every repository `.s` must assemble
    the same at contract 16 and 17) and integration.a8v11.threeway (every
    expected/asm21k_words*.tsv naming kernel k must match expected/k.s) would otherwise fail.
    Both scans assume no repository source has v0.17 forms. Coordinator: if contract 17
    texts should be `.s`, those two tests need an exclusion, e.g. sources containing
    `BIT SET MODE1`. Minimal failing example: any expected/v16/<k>.s17 renamed to `.s`
    makes assembler.v17.normal report "output differs between --contract 16 and 17".
  - `abi/*.abi` are unchanged: the module writer does not accept `mode1save` yet (request 1).
- **Build / test:**
  - `LAB_JOBS=24 bash scripts/test.sh` (Debug): 778/778 passed (the skips are the existing
    environment-gated ones), no warnings.
  - Release in a scratch tree: `CC=gcc-13 CXX=g++-13 cmake -S . -B <scratch> -DCMAKE_BUILD_TYPE=Release && cmake --build <scratch> --parallel 24 && ctest --test-dir <scratch> -R llvm_sharc --parallel 24`: 151/151 passed, no warnings.
  - asm21k fixture: `bash tools/asm21k_words.sh <g21k build-m32> <fresh dir> expected/v16`, run
    twice, byte-identical. The preprocessor's known double free (rc 134) is handled by the
    script.
- **New CTests for g4p** (all `llvm_sharc.v16.*`):
  - `llvm_sharc.v16.golden`, `.negative`, `.emulator`, `.module`, `.cycles`;
  - `.asm.gain_f32`, `.asm.biquad`, `.asm.clip_knee`, `.asm.shaper2`, `.asm.decay_nest`,
    `.asm.fir8`, `.asm.stress13`, `.asm.modesel`, `.asm.drumsw`, `.asm.q31_pan`.
- **Results (TEST):**
  - 26 of 49 kernels get the sequence. The 23 others are byte-identical at contract 17, and
    they run under 0x14FC on lab::v17 with the IR interpreter's results.
  - The 26 float kernels run on the real lab::v17 decoder and machine under MODE1 0x14FC. They
    are bit-exact with the IR interpreter and native C, with 4 option sets, I7 0/1 and 48
    seeded vectors.
  - MODE1 = 0x14FC with nothing settling after every run.
  - Steps are equal to the lane-local executor's.
  - The contract 16 text under 0x14FC differs on 3..48 of 48 vectors for every float kernel
    (modesel 3, quant 5, gain_f32 23, biquad 48).
  - Module texts give the same results.
  - The asm21k words equal the lab-asm `--contract 17` words (30 MODE1 words: 117b…, 140b00010000,
    107b…, the same as research/g21k/fixtures/v17_mode1_words.tsv).
  - Faults and mutations are internal errors.
- **syncCycles** (flow model, module text, BIT SET counted as 1 cycle = HYP):
  - c16 -> c17: arp8 326->328, attenuverter 6->10, biquad 24->26, blockgain 143->148,
    chord4 210->212, clip_knee 17->20, comb 28->31, comp_knee 13->17, decay_nest 36->39,
    delayv 29->32, drumsw 36->38, fir8 65->68, gain_f32 6->10, mixer2 8->12, modesel 29->32,
    ms_width 12->15, muladd 8->12, onepole 9->13, phase_acc 10->14, pow_n unbounded both,
    q31_pan 23->27, quant 34->37, rect_limit 21->25, shaper2 26->29, smooth8 32->35,
    stress13 392->394.
  - +2..+5, mean 3.2 (IR-SUBSET-V16.md §5).
- **Requests to the module lane** (minimal examples):
  1. Accept (or ignore) `.abi` line `mode1save <addr>`.
     - `abi`: `kernel gain_f32`, its slots, then `mode1save 0xC3FF`. Today:
       `write_kernel_module: gain_f32.abi:9: unrecognised line 'mode1save 0xC3FF'`.
     - The save word itself is `_priv + k` after the layout/scratch/spill words. It is
       written by `DM(_priv+k) = MODE1` (0x117b) and read by `MODE1 = DM(_priv+k)` (0x107b),
       so it already fits the G4-A4 scratch-word rule.
     - With the line removed and Type 18 replaced by NOP, the writer builds gain_f32, fir8,
       stress13 and modesel (checked by hand).
  2. Cover Type 18 in `module/cycles/flow_model.py`. `BIT SET MODE1 0x00010000;` = word
     140b00010000. Today: `word 1: instruction type (top byte 0x14) not covered by the model`.
- **Uncertainty:**
  - BIT SET timing is HYP (1 cycle, no settling stall).
  - HV-rnd32-switch, HV-rnd32-restore and HV-rnd32-nest (DOMAIN_V17 §5) are for round 8.
  - The RND32 rule is conservative: FLOAT + PASS + store gets the sequence although its
    result does not depend on RND32.
- **Blockers:** none for this lane. The kernels' modules need requests 1 and 2 before
  `--contract 17` modules can be packaged.
- **Next check:** round 8 card results for the 26 kernels, and MODE1 read back by the next module.

# A8 LLVM lane: IR-SUBSET-V15 (`switch`, switch lookup tables, local arrays)

- **Branch:** lab/llvm. **Base commit:** 6b7b461 (main; fast-forwarded). The final commit
  is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V15.md` (new): rules, lowering, exactness, the uninitialised-read rule,
    the indirect-jump and table proposals (TR/UM pages), kernels, cycle table, tests;
  - `src/switch.cpp` (new): IR rewrites before the check: memset/memcpy into local arrays
    -> constant stores; `@switch.table.*` and other private constant i32/float arrays ->
    `switch` (select chain inside loops); `switch i32` -> compare chain or balanced
    compare tree (`--switch auto|chain|tree`), branches tagged `!sharc.switch`;
  - `src/sharc_kc.hpp`, `src/abi.cpp`: `SwitchMode`, `lower_switch_ir`; `.abi`
    `local <addr> <N>` (checks as for spill); `LocalArray`, `Acc::vidx`, `MOp::load_mpre`
    / `store_mpre` (Type 3 premodify `DM(Mm, Ia)`), `ModuleLayout::local_off`;
  - `src/subset.cpp`: runs the rewrite, re-verifies; local arrays (scan, layout, escape
    check, must-written analysis, data-dependent index through the transfer word, streams
    over locals); `!sharc.switch` branches skip range-guard matching; the `indirectbr` /
    terminator diagnostic names §1;
  - `src/interp.cpp` (per-sample local memory, unwritten / out-of-bounds reads flagged),
    `src/codegen.cpp` (vidx lowering, Type 3 text/listing, local-area header, module
    `_priv + off` local words), `src/mexec.cpp` (Type 3 premodify), `src/main.cpp`
    (`--switch`);
  - `kernels/{modesel,drumsw,chordtab,median5,wavelut}.{c,ll}`, `abi/<same>.abi` (new);
  - `expected/v15/<k>.s`, `<k>.v10.tsv`, `module/<k>.s`, `cycles.tsv`,
    `expected/asm21k_words_v15.tsv` (new);
  - `expected/v14/cycles.tsv`: **5 rows added** (the new kernels; check_cycles14 lists
    every kernel; no BTST, contract 15 == 16 text). No existing row changed.
  - `negative/switch.*` -> `accepted/switch.*` (a switch is no longer rejected; row
    removed from `negative/cases.tsv`; `.ll` regenerated for the new path, the IR is
    unchanged); checked by `llvm_sharc.v15.golden`;
  - `tests/v15.cpp`, `tests/v15_inputs.hpp`, `tests/host_kernels15.cpp` (new);
  - `tools/check_v15.py`, `tools/check_cycles15.py` (new); `tools/asm21k_words.sh`
    (SRC_DIR `expected/v15` writes `asm21k_words_v15.tsv`); `CMakeLists.txt`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13). No new dependency.
- **Contract:** v0.15 forms only (COMP + IF cond JUMP of v0.8, Types 3/4/14/15/17 of v0.9).
  No indirect jump. No ISA ambiguity met, no STOP.
- **Existing goldens:** none changed except the 5 added rows above. Every earlier kernel
  gives the same text in all three switch modes (`llvm_sharc.v15.cycles`), and every
  earlier `llvm_sharc.*` golden test passes.

## Design summary

- switch: clusters of consecutive values; chain (fewest instructions) or balanced
  `slt`-pivot tree with range leaves (fewest tests on the longest path); auto picks the
  fewer worst-path tests, then mean. Signed i32 compares: negatives and extremes exact.
- Lookup tables: the module writer has no initialised data (private words start 0,
  HYP-P2), so tables are turned back into switches in the IR. Refused tables name
  `-fno-jump-tables` / `-mllvm -switch-to-lookup=false` (both verified on Clang 18.1.3).
- Local arrays: `.abi local` area; constant index Type 14, loop-affine index Type 4
  streams, data-dependent index `DM(xfer)=Ri; Mm=DM(xfer); DM(Mm, Ia)` (Type 3 premodify,
  no register-to-M move in the contract). Reads must be provably written in the same
  sample (must-analysis), else rejected; values carried between samples are rejected.

## Cycle table (instructions / syncCycles, flow model on the lab-asm object)

| kernel | auto | chain | tree | lab::v16 steps |
|---|---|---|---|---|
| modesel (8-way mode selector) | 62 / 29 | 61 / 39 | 62 / 29 | 17..22 |
| drumsw (sparse drum map, -1, INT32_MIN/MAX) | 107 / 36 | 79 / 53 | 107 / 36 | 21..27 |
| chordtab (Clang lookup tables -> switch) | 48 / 42 | 42 / 45 | 52 / 42 | 13..35 |
| median5 (local float[5] sort + rank pick) | 40 / 212 | 40 / 212 | 40 / 212 | 211 |
| wavelut (local table filled per sample) | 75 / 71 | 71 / 80 | 75 / 71 | 60..65 |

## Commands and results

- `git merge --ff-only main` (-> 6b7b461).
- `LAB_JOBS=24 bash scripts/test.sh` (Debug, GCC 13): **100% passed, 0 failed of 739** (41 skipped: environment-gated module/integration
  tests, as on main).
- Scratch Release build (`CC=gcc-13 CXX=g++-13 cmake -DCMAKE_BUILD_TYPE=Release`, all
  targets, `--parallel 24`, outside the checkout), `ctest -R llvm_sharc`: **136/136 passed**,
  no warning in the build log.
- asm21k fixture: `tools/asm21k_words.sh <route-2 build-m32> <fresh dir outside checkout>
  expected/v15` (one `--network none` container, image sharc-lab-g21k-multilib:1): all 5
  kernels assembled and linked with no warning, 332 words including 4 Type 3
  `Rn = DM(Mm, Ia)` words; two runs identical ("same").
- Mutation checks: tree pivot `slt` -> `sle`, and leaf bound `sgt` -> `sge`, each make
  `llvm_sharc.v15.golden` fail (40 reported failures); restored.

## Evidence (SPEC.md)

- DOC: Type 9 / Type 10 indirect jumps TR p. A-48 / p. A-52, DAG2 supplies the indirect
  branch address UM p. 3-17 (proposal only, not used); DAG write stall UM p. 13-4.
- OBS (through DOMAIN_V9 A9-1): Type 3 premodify `DM(Mm, Ia)` does not update I and
  ignores L.
- TEST: the CTests below; asm21k words == lab-asm words decoded by the real
  lab::v16::decode and run on lab::v16::run bit-exact against the IR interpreter and GCC
  native C (6144 runs per kernel, junk registers and junk local words); module texts at
  two placements; every rejection.
- HYP: none used for the lowering. Indirect-jump cost (proposal) not measured.

## Uncertainty

- syncCycles is the flow-model bound, not a hardware measurement. No hardware run.
- K-1 (RND32 = 1) is assumed by every sharc-kc text. The lab::v16 default MODE1 is the
  observed Pulsar II word 0x14FC (RND32 = 0, D-034); with it the emulator gives 1-ulp
  different float products for `modesel` (developer run). The V15 emulator tests set
  RND32 as K-1 says. Earlier emulator tests used lab::v10 or float-free kernels, so this
  had not shown. It concerns every sharc-kc kernel with float arithmetic run under the
  Pulsar II MODE1; not a V15 issue, but the coordinator should know (a kernel prologue
  that sets RND32, or a DOMAIN note).

## Requests for the module lane (via coordinator)

The writer must accept local arrays before median5 / wavelut (or any kernel with a
`local` line) can become a .dsp. modesel, drumsw and chordtab already write.

1. Accept the `.abi` line `local <addr> <N>` with the spill-line checks (N 1..1024, one
   line, no wrap, no short-word space, no slot or spill overlap), then ignore the address
   as for spill (module 5ca50be). Minimal failing example:
   `lab-asm --format obj expected/v15/module/median5.s > m.json;
   write_kernel_module.py m.json abi/median5.abi m.dsp` ->
   `median5.abi:13: unrecognised line 'local 0xC380 8'`.
2. Allow local words past the s.2 layout and the scratch/spill words: they are `_priv + k`
   referenced by Type 17 (`B a = _priv + k`, the array base) and accessed through DAG
   registers (Types 3, 4, 15), not only Type 14; their initial value does not matter (each
   is written before it is read in every sample). With the `local` line removed:
   `seg_sync[0] _priv: scratch word _priv + 1 (past the s.2 layout of 1 words) is
   referenced by Type 17; scratch words are only Type 14 DM(_priv + k) (G4-A4)`
   (wavelut). The --module header block "Local words" gives the offsets and sizes
   (`_priv + local_off`, local_off = slot words + scratch words + spill words).
3. Optional (not needed now): initialised private words (e.g. a `table` line) would
   let constant tables stay tables; sharc-kc converts them to switches instead.

## Blockers / requests for the coordinator

- None blocking. Please add the tests below to `scripts/g4p.sh`.

## Next check

- Module lane: items 1-2 above, then a median5 .dsp on the owner-run DSP 3/4 kit to see
  Type 3 premodify and the local area in situ.
- Decide K-1 vs the Pulsar II MODE1 (above).

## New tests (all `llvm_sharc.v15.*`)

- `llvm_sharc.v15.asm.modesel`, `llvm_sharc.v15.asm.drumsw`, `llvm_sharc.v15.asm.chordtab`,
  `llvm_sharc.v15.asm.median5`, `llvm_sharc.v15.asm.wavelut`
- `llvm_sharc.v15.cycles`
- `llvm_sharc.v15.golden`
- `llvm_sharc.v15.negative`
- `llvm_sharc.v15.emulator` (needs lab_machine, lab_decoder, lab_assembler)
- `llvm_sharc.v15.module` (same)
- Removed: the `switch` row of `llvm_sharc.reject` (now accepted).

---

# A8 LLVM lane: D-051, IR-SUBSET-V14 (single-bit tests: BTST + IF SZ / IF NOT SZ)

- **Branch:** lab/llvm. **Base commit:** 32f2718 (main, contract v0.16; fast-forwarded from
  d9dd04b). The final commit is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V14.md` (new): the lowered IR, the semantics relied on (with evidence class),
    the exactness argument incl. variable positions, the SZ rule, cost, kernels, tests;
  - `src/sharc_kc.hpp`: `MOp::sh_btst`, `Cond::sz`/`not_sz`, `CompileOptions::contract`
    (15 default, 16 enables BTST), `sz_rule_violation`, `uses_v16`;
  - `src/codegen.cpp`: bit-test matching (`match_bit_test`, `plan_bit_tests`), BTST as the
    flag setter in `flag_prep`/`flag_emit`, guard-branch override, `last_use_is` through
    skipped `and`s, BTST text/listing, the v0.16 header note, `sz_rule_violation` (checked
    on every contract 16 compile; violation = internal error);
  - `src/mexec.cpp`: BTST and sz (unknown at entry and after every other shifter op);
  - `src/main.cpp`: `--contract 15|16`, `--listing16`; older listings refused (exit 3) when
    the kernel reads SZ;
  - `kernels/{bitgate,trigmask,bitrev,clkdiv2n}.{c,ll}`, `abi/<same>.abi` (new);
  - `expected/v14/<k>.s`, `expected/v14/<k>.v16.tsv`, `expected/v14/module/<k>.s`,
    `expected/v14/cycles.tsv`, `expected/asm21k_words_v14.tsv` (new; k = the four kernels
    and step_seq);
  - `tests/v14.cpp`, `tests/v14_inputs.hpp`, `tests/host_kernels14.cpp` (new);
  - `tools/check_v14.py`, `tools/check_cycles14.py` (new); `tools/asm21k_words.sh` (a
    SRC_DIR with `*.v16.tsv` writes the single V14 table; before, a SRC_DIR without
    `*.v8.tsv` etc. stopped the script under `set -e -o pipefail` after the container run);
  - `CMakeLists.txt`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3). No new dependency.
- **Contract:** v0.16 forms only (COND 8/24 in compute, PASS and JUMP conditions; BTST of
  v0.10). No DO UNTIL SZ. No ISA ambiguity met, no STOP.
- **Existing goldens:** none changed. The default (contract 15) output is byte-identical
  for all 44 kernels (`llvm_sharc.v14.cycles` compares the texts; every earlier
  `llvm_sharc.*` golden test passes).

## Design summary

- `icmp eq|ne (and X, 1<<p), 0`, `and X, (shl 1, N)`, `and (lshr X, K|N), 1` read by a
  select, a branch (also a range-guard branch) or as a value become `BTST X BY p|Rn` +
  `IF SZ` (eq) / `IF NOT SZ` (ne). The BTST is re-emitted directly before each reader group,
  like COMP. The `and` / `shl` / `lshr` are dropped when only bit tests read them.
- Variable position: no count check. IR is poison for N ≥ 32; BTST BY Rn is total on v0.16
  (sz = 1, R16-1), so the machine refines the IR. Relied-on count range: none.
- Bit 31 from C is `icmp slt X, 0` (Clang) and stays COMP (same cost); `and X, 0x80000000`
  in IR gives `BTST BY 31` (IR case `bits`).
- Only where no slower: each BTST replaces one COMP; `llvm_sharc.v14.cycles` fails if any
  kernel gets more instructions or syncCycles at contract 16.

## Cycle table (instructions / syncCycles, flow_model on the lab-asm `--contract 16` object)

| kernel | BTST | instr 15 → 16 | syncCycles 15 → 16 | lab::v16 steps (seeded) |
|---|---|---|---|---|
| bitgate (flag word gates 4 floats, swap, reset, lamp) | 8 | 58 → 45 | 59 → 46 | 45 |
| trigmask (trigger/mode bitmask selector, variable channel bit) | 8 | 87 → 65 | 83 → 60 | 45..57 |
| bitrev (bit-reversed 16-step pattern, variable BTST, 16-pass DO) | 3 | 67 → 63 | 188 → 169 | 162..168 |
| clkdiv2n (÷2/4/8/16 from counter bits, selectable bit) | 5 | 73 → 64 | 74 → 65 | 58..64 |
| step_seq (V12 kernel, unchanged C) | 1 | 78 → 77 | 75 → 74 | 63..71 |

The other 39 kernels: identical at both contracts (`expected/v14/cycles.tsv`). The existing
VCV-style kernels (gate_edge, clock_div, flagrot, …) have no single-bit test in their IR, so
none was rewritten (that would change their goldens for no reason).

## Commands and results

- `git merge --ff-only main` (d9dd04b → 32f2718).
- `LAB_JOBS=24 bash scripts/test.sh` (Debug, GCC 13): **100% passed, 0 failed of 712**
  (28 skipped: environment-gated module/integration tests, as on main).
- Scratch Release build (`CC=gcc-13 CXX=g++-13 cmake -DCMAKE_BUILD_TYPE=Release`, all
  targets, `--parallel 24`, outside the checkout), `ctest -R llvm_sharc`: **126/126 passed**, no warning in the build log.
- `ctest -R llvm_sharc.v14` (Debug): 10/10 passed (golden 51 s, emulator 22 s, module 22 s).
- asm21k fixture: `tools/asm21k_words.sh <route-2 build-m32> <fresh dir outside checkout>
  expected/v14` (one `--network none` container, image sharc-lab-g21k-multilib:1); asm21k
  accepted `BTST Rx BY n`, `BTST Rx BY Ry`, `IF SZ`/`IF NOT SZ` compute and PASS forms and
  `IF SZ JUMP`, with no warning; 314 words, two identical runs. Tests never run asm21k.
- Mutation check: swapping SZ/NOT SZ in the lowering makes `llvm_sharc.v14.golden` fail
  (40 failures reported); restored.

## Evidence (SPEC.md)

- DOC: COND 8 = SZ, 24 = NOT SZ (UM Table 3-4, pp. 3-13…3-15; TR Table A-2, pp. A-13/A-14);
  BTST (TR p. B-73).
- OBS (through DOMAIN_V16 §3): BTST sz at counts 0…127 (151/151); btst_r out-of-range counts.
- TEST: asm21k words == lab-asm `--contract 16` words for all 5 kernels (314 words, 50 of
  them BTST or SZ), decoded by the real lab::v16::decode to sharc-kc's listing
  (`llvm_sharc.v14.emulator`); real lab::v16::run bit-exact against the IR interpreter and
  native C (12288 samples per kernel at I7 = 0/1, sz unknown at entry); module placements
  (`.module`); SZ rule and refusals (`.negative`).
- HYP: none used for the lowering. BTST with immediate > 31 is never emitted.

## Uncertainty

- The lane-local executor and lab::v16 agree on steps for every run; syncCycles is the
  flow-model bound, not a hardware measurement.
- No hardware run of the new kernels (offline lane).

## Blockers / requests for the coordinator

- None. Please add the new tests below to `scripts/g4p.sh`.

## Next check

- On hardware (owner-run, DSP 3/4 kit only): one bitgate or trigmask module, to confirm the
  BTST + IF SZ words in situ.
- If HV-sz-other is observed, LSHIFT/FEXT results could feed IF SZ directly (not used now).

## New tests (all `llvm_sharc.v14.*`; no `module.asm.*` added)

- `llvm_sharc.v14.asm.bitgate`, `llvm_sharc.v14.asm.trigmask`, `llvm_sharc.v14.asm.bitrev`,
  `llvm_sharc.v14.asm.clkdiv2n`, `llvm_sharc.v14.asm.step_seq`
- `llvm_sharc.v14.cycles`
- `llvm_sharc.v14.golden`
- `llvm_sharc.v14.negative`
- `llvm_sharc.v14.emulator` (needs lab_machine, lab_decoder, lab_assembler)
- `llvm_sharc.v14.module` (same)

# A8 LLVM lane: D-050, IR-SUBSET-V13 (register spilling)

- **Branch:** lab/llvm. **Base commit:** 4ca7d80 (main, fast-forwarded from 25a77ce). The
  final commit is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V13.md` (new): the ABI field, the allocator, the exactness argument, module
    packaging, the kernels, the rejections and the tests;
  - `src/codegen.cpp`:
    - the spill block (`flag_groups`, `spillable`, `spill_rewrite`, `loop_depth`) and the
      iterated allocation loop in `compile()`;
    - `Alloc` reports the failing node and its blockers. Its clash test uses occupancy
      bit-words, with the same results;
    - the spill header and note in `emit_asm` and `emit_module_asm`, and `module_operand` and
      `module_layout` for the spill words;
    - the `last_use_is` fix (V13 §6);
  - `src/sharc_kc.hpp`: `Abi::spill_addr`/`spill_len`, `MInst::spill`/`spill_word`,
    `MachineKernel` counters, `ModuleLayout::spill_off`;
  - `src/abi.cpp`: the `spill <addr> <N>` line. `src/main.cpp`: `--stats` fields;
  - `kernels/{shift16,arp8,chord4,stress13}.{c,ll}`, `abi/<same>.abi` (new);
  - `expected/<k>.s`, `expected/<k>.v13.tsv`, `expected/module_v13/<k>.s`,
    `expected/module_v13/cycles.tsv`, `expected/asm21k_words_v13.tsv` (new);
  - `tests/v13.cpp`, `tests/v13_inputs.hpp`, `tests/host_kernels13.cpp` (new);
  - `negative/cases.tsv` and `negative/spill_{noarea,small,helper_args}.{ll,abi}` (new);
  - `tools/check_asm.py` (`--v13`), `tools/check_module.py` (module_v13 dir, spill words),
    `tools/check_abi.py` (12 spill cases), `tools/asm21k_words.sh` (V13 table),
    `tools/check_nospill.py` and `tools/check_cycles13.py` (new);
  - `CMakeLists.txt`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3). No new dependency.
- **Contract:** no new form. Spill stores and reloads are the Type 14 absolute moves
  (`DM(a) = Rn`, `Rn = DM(a)`). Rematerialised constants are the Type 17 immediate.
  Nothing about the ISA was ambiguous, so there was no STOP.

## Design summary

- **ABI.** The `.abi` line `spill <addr> <N>` (N 1..256) declares a spill area. It must not
  overlap a slot word, must not touch 0x10000-0x1FFFF, and must not wrap. At most one line.
  - Absolute mode: spill word w = DM `addr + w`.
  - Module mode: spill word w = `_priv + (slot layout + scratch words) + w`, with the header
    line ` *   spill <off> <n>`, counted in `private words`.
  - The words are not state: each is written before it is read in every sample.
- **When.** Only when colouring fails after the existing no-pairing retry. Kernels that fit are
  byte-identical: `llvm_sharc.v13.nospill` covers 37 kernels and variants (.s, listing,
  --module), and no earlier expected file changed.
- **Allocator.** Iterated spill-everywhere:
  - The candidates are the failing node and the nodes that block it. Excluded are precoloured
    call operands and results, spill temporaries, a helper's parameters, and values defined
    in a flag group that ends in a branch and live after it.
  - Remat if every def is the same unconditional immediate.
  - Score = occupied instructions / Σ 10^min(loop depth, 4) over references (×2 for remat).
    Ties go to the earlier first occupancy, then the lower root. Deterministic.
  - Rewrite by runs of flag groups. Spill code goes only between groups, so the setter/reader
    rule holds. One reload before a run and one store after it (only if live after), and the
    pending store before a branch group. Phi copies become stores or reloads. Dead stores of
    a never-read node are dropped.
  - Repeat until colouring succeeds. One word per spilled node, across kernel and helpers.
  - Exactness argument: IR-SUBSET-V13.md §3.
- **Cost.**
  - `--stats` ends with `spills S reloads R remats M spill_words W`.
  - The asm and module headers carry a spill note.
  - syncCycles counts each spill instruction (1 cycle, no DAG stall), checked by
    `llvm_sharc.v13.cycles` against `module/cycles/flow_model.py`.
- **Lowering fix (V13 §6).** `select` dropped its false-value copy when the false value was
  also an operand of a compare whose COMP is re-emitted at a later select or branch. arp8 hit
  this: the executor differed from the interpreter. Fixed in `last_use_is`. No earlier output
  changed.

## Kernels

| kernel | instructions | regs | spills | reloads | remats | spill words | steps on lab::v10 | syncCycles |
|---|---|---|---|---|---|---|---|---|
| shift16 (16-stage i32 shift register, one pass) | 260 | 16 | 11 | 32 | 0 | 10 | 253..260 | 262 |
| arp8 (arpeggiator: clock/gate edges, 8-note table in state, up/down/up-down, octave range) | 325 | 16 | 16 | 30 | 0 | 9 | 206..325 | 326 |
| chord4 (4 chords × 4 voices, step state, 12 outputs) | 209 | 16 | 12 | 21 | 16 | 8 | 201..209 | 210 |
| stress13 (8 f32 + 6 i32 across a 6-pass loop and a branch) | 147 | 16 | 8 | 17 | 11 | 6 | 387..389 | 392 |

`--module` private words (layout + spill): shift16 17 + 10, arp8 14 + 9, chord4 2 + 8,
stress13 2 + 6. The module images take the same steps as the absolute image.

## Tests (new, all `llvm_sharc.v13.*`)

- `asm.<k>` (4) and `module.asm.<k>` (4): goldens plus the spill rules (Type 14 inside the
  area, Type 17 remat, the header note, the module placement and Type 14 only).
- `nospill`: 37 kernels and variants report zero spill code and give byte-identical output
  with a spill area added.
- `cycles`: `--stats` and the flow-model syncCycles == `expected/module_v13/cycles.tsv`.
- `golden` (seed 21065, 512 vectors × 24 samples, states carried):
  - interpreter == native C (GCC 13) == lane-local executor, for 4 options × I7 = 0/1;
  - four IR cases at max_regs 4..6: values across helper calls, an i64 carry with i1 values, a
    register-count DO loop, a six-phi diamond;
  - both diagnostics.
- `squeeze` (48 vectors): 36 earlier kernels × max_regs 12/8/6/5/4/3, with 216 variants.
  - 207 compile, and 54 of them spill. All agree with the interpreter and keep
    regs ≤ max_regs.
  - The other 9 are refused with the documented "even with spilling" diagnostic: 8 at
    max_regs 3, and phase64 at 4.
- `random.{21065..21068}`: the allocator property test, 4 × 40 seeded high-pressure IR
  programs (straight code, diamonds with f32/i32/i1 phis, counted loops with carried values,
  selects) at max_regs 16/8/5.
  - All 160 compile and all spill: 4382 spill stores, 8255 reloads in total.
  - 3840 vectors × 4 samples agree.
  - `llvm_sharc_v13_test dump <seed> <i>` prints one program.
- `emulator` (256 vectors × 24 samples):
  - asm21k words == lab-asm words, and decode == listing on the real `lab::v10`;
  - `lab::v10::run` with junk registers, flags and spill words is bit-exact against the
    interpreter and native C, with the same steps as the executor and no stray DM change;
  - the setter rule holds on the decoded listing;
  - the IR cases, 40 squeeze variants and 40 random programs also run there.
- `module` (128 vectors × 24 samples): the module texts, the spill header and words, two
  substituted placements on lab::v10 (3 images), the same steps, steps ≤ syncCycles.
- `abi`: 12 new `v13_*` cases. `reject`: 3 new cases (`spill_noarea`, `spill_small`,
  `spill_helper_args`).

## Commands and results

- Build: `cmake --build build --parallel 24` (GCC 13). Checks:
  - `ctest --test-dir build -R llvm_sharc --parallel 24`: 116/116 passed;
  - `LAB_JOBS=24 bash scripts/test.sh`: 100% of 668 tests passed, 0 failed (26 skipped: existing module.* upstream/fork and integration.studio_kit rehearsal tests whose optional inputs are absent offline; none is llvm_sharc).
- `tools/build_kernels.sh` regenerates the four new `.ll` unchanged. It also rewrites the
  ModuleID/source_filename lines of five old `.ll` files (iclamp, phase64, q31_pan, quant,
  rect_limit: `'quant.c'` → `'kernels/quant.c'`). That is a header-only, pre-existing
  difference, so I reverted it and left those files untouched.
- The asm21k fixture comes from
  `tools/asm21k_words.sh <route-2 build> <fresh dir outside the checkout>`. The other six
  tables came out "same".

## Evidence (SPEC.md)

- **OBS-sim:** the lab::v10 runs (emulator, module), the lane-local executor runs (golden,
  squeeze, random).
- **OBS-tool:** asm21k route-2 words.
- **Analytic:** the §3 exactness argument and the flow-model cycle bound.
- Nothing has run on hardware.

## Uncertainty

- Spill code quality: spill-everywhere with one word per node, no splitting and no word
  sharing. It is correct but not minimal. For example, arp8 needs 9 words where a smarter
  allocator might need fewer.
- Pressure that rule 1 excludes is still refused. In practice only max_regs ≤ 4 hits this.

## Blockers / requests for the coordinator

- **Module writer:** `module/writer/write_kernel_module.py` `parse_abi` rejects the new
  `.abi` line. Minimal failing example:

  ```
  lab-asm --format obj experimental/llvm-sharc/expected/module_v13/arp8.s > arp8.obj.json
  python3 module/writer/write_kernel_module.py arp8.obj.json experimental/llvm-sharc/abi/arp8.abi arp8.kmod
  -> write_kernel_module: arp8.abi:32: unrecognised line 'spill 0xC380 32'
  ```

  Suggested fix: accept `spill <addr> <N>` (two integer fields) and ignore it, as
  `code_base`/`ret_sync` are ignored. The spill words are already in the object as `_priv`
  offsets past the layout, so `scratch_words()` sees them as G4-A4 scratch words: contiguous,
  each Type 14 written and read.
  - I checked this on a scratch copy of the writer with only that one `parse_abi` change. All
    four kernels package (`.kmod` 6640/5688/7592/6082 bytes), with `syncCycles` 262/326/210/392,
    equal to `cycles.tsv`.
  - Only the writer's error wording ("a routed param is stored and loaded through it") would
    then be slightly off for spill words.
  - I did not edit the writer, since it is not my folder.
- BTST (vos-dev feedback) is out of scope for D-050 and was not touched.

## Next check

- Coordinator: apply the `parse_abi` change. Then `.kmod` packaging of the V13 kernels can join
  the module lane's tests.
- Optional: spill-word sharing (colour the spill words) to reduce `spill_words`.

---

# A8 LLVM lane: D-048, IR-SUBSET-V12 (chosen slot pointers, constant stores, mul by a constant)

- **Branch:** lab/llvm. **Base commit:** 7c394c9 (main, fast-forwarded). The final commit is in
  the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V12.md` (new): rules, lowering, exactness arguments, bounds, kernels, rejections;
    `IR-SUBSET-V11.md` §7 gets a pointer to V12 (the workaround is no longer needed);
  - `src/subset.cpp` (checker), `src/codegen.cpp` (`mul_naf`, `lower_mul`, `chosen_value`,
    `load_slot`, pointer-phi loads in the phi copies), `src/sharc_kc.hpp`, `src/interp.cpp`
    (mul nsw/nuw poison, pointer select/phi);
  - `kernels/{chooser,step_seq,mul_const}.{c,ll}`, `abi/<same>.abi` (new);
  - `expected/<k>.s`, `expected/<k>.v12.tsv`, `expected/module_v12/<k>.s`,
    `expected/asm21k_words_v12.tsv` (new);
  - `tests/v12.cpp`, `tests/v12_inputs.hpp`, `tests/host_kernels12.cpp` (new),
    `tests/module.cpp` (the three kernels added);
  - `negative/cases.tsv` and 15 new `negative/v12_*.{ll,abi}`; `v11_selptr_load` and
    `v9_store_const` moved to `accepted/`;
  - `tools/check_asm.py` (`--v12`), `tools/check_module.py` (module_v12 dir),
    `tools/asm21k_words.sh` (V12 table), `CMakeLists.txt`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3). No new dependency.
- **Contract:** no new form. The code uses v0.8 forms (immediate, slot moves, COMP, conditional
  PASS, add/sub), v0.9 DAG1 moves (constant stores into arrays and circular buffers) and the
  v0.10 `LSHIFT Rx BY n` immediate, n in 1..31 (DOMAIN_V10 §1/§3/§4, value DOC). The shift form
  was checked before use, so no STOP was needed. No integer multiply is used.

## Summary per feature

- **1. Load through a chosen pointer.** A load whose address is a tree of `select ptr` (any
  block) with an optional root `phi ptr` (in the load's block), with leaves = sync_in, param or
  state slot arguments of the load's type, and at most 8 leaves. Every candidate is loaded (a
  slot read has no side effect and is always in range), then the values are selected with the
  V8 COMP + conditional PASS (tied, no copies). A phi root is lowered as a value phi: the
  candidates of each incoming tree are loaded at the end of that predecessor, then copied.
  Restrictions (each with a negative case): no store through a chosen pointer, no GEP, array,
  output or circ candidates, no phi in a counted loop or with a back edge, no phi nested in a
  select, no store to a candidate before the load in the phi's block. Argument: V12 §1
  (side-effect free reads; the loaded word equals the IR's word; select of values = select of
  addresses; domain only on the chosen candidate).
- **2. Constant stores.** Any i32 constant and any N0 f32 constant to sync_out, state,
  state_array (constant index and loop stream) and circ (`__sharc_circ_write`). NaN, ±Inf, −0
  and subnormals are rejected with a diagnostic. The code is the shared Type 17 immediate plus
  the ordinary store.
- **3. mul by a constant.** i32 `mul x, C` / `mul C, x` (nsw/nuw too) become a NAF Horner
  chain: LSHIFT by the digit gaps, ± x, a final LSHIFT, and a negation when needed (with a
  negated-partial-sum trick, so a negative top digit costs at most one `0 − acc`). Proof: the
  digit bounds (highest bit ≤ 31, ≤ 16 digits) and exactness mod 2^32 (every step is
  Z-linear, so x = 1 gives the coefficient for all x). At most 32 words, so there is no length
  rejection (V12 §3). nsw/nuw overflow is poison (out of domain), as V11 §3. Variable mul and
  non-i32 mul stay rejected.

## Kernels

| kernel | instr (body) | regs | steps on lab::v10 | `--module` syncCycles (flow_model) |
|---|---|---|---|---|
| chooser | 50 (49) | 7 | 36..50 | 51 |
| step_seq | 78 (77) | 7 | 64..72 | 75 |
| mul_const | 53 (52) | 4 | 53 | 54 |

`--module`: chooser pads 9 / outputs 6 / private 1; step_seq 3/6/2; mul_const 3/6/1. The
module texts are in `expected/module_v12/` (same reason as Q11-1).

## Tests (new)

- `llvm_sharc.v12.asm.{chooser,step_seq,mul_const}`: expected .s and .v12.tsv; `--listing7`
  is refused.
- `llvm_sharc.v12.golden` (seed 21065, 512 vectors): IR interpreter == native C (GCC 13) ==
  lane-local executor (option variants × I7), with states carried over 16 samples. Also the
  hand-written IR cases selptr, phiptr, store_const, store_const_dag (circ + array stream),
  mul and mul_nsw, and the two `accepted/` cases. Floats outside N0 at every float input are
  reported as agree, stop, or only moved (the false side of a chosen-pointer select).
- `llvm_sharc.v12.mul` (seed 21065):
  - `mul_naf` digit strings checked for 3.15 M constants: all of [−2^20, 2^20], every
    ±2^k ±2^j, and random ones;
  - 226 constants compiled as `mul x, C` and `mul C, x` (0, 1, −1, powers of two, 2^31,
    0xFFFFFFFF, 0xAAAAAAAB, 0x55555555, LCG constants, random) and run on 3 · 1024 dense words
    plus edge and random words (x = 1 included): about 3.0 M executor runs;
  - instruction set and ≤ 32 words per product checked.
- `llvm_sharc.v12.emulator`:
  - asm21k words (`expected/asm21k_words_v12.tsv`, route-2 build) == lab-asm words;
  - decode == listing;
  - lab::v10::run bit-exact vs interpreter and native, steps == executor, setter adjacency
    rule, no DM change outside outputs and state;
  - covers the three kernels, all IR cases, the accepted cases and 48 mul constants.
- `llvm_sharc.module.emulator` / `llvm_sharc.module.asm.<k>` now include the three kernels.
- `llvm_sharc.reject`: 85 cases, all ok (15 new; `v9_selptr` and `i64_mul` unchanged).

## Commands and results

- `ctest --test-dir build -R llvm_sharc --parallel 24`: **98/98 passed**.
- `LAB_JOBS=24 bash scripts/test.sh` (GCC 13, Debug): **100% passed, 0 failed out of 643** (25 skipped: the upstream/kit tests that need external inputs, as on main; 110 s).
- `bash tools/asm21k_words.sh <route-2 g21k build-m32> <scratch dir>`: `same:` for
  asm21k_words.tsv, _v8, _v9, _v10 and _v11; _v12 is new (181 rows) and copied to expected/.
- Older outputs: no file under `expected/` changed (git status shows only new files there).
- syncCycles: `lab-asm --format obj expected/module_v12/<k>.s` →
  `python3 module/cycles/flow_model.py` (cross-check: gate_hyst 20 and clock_div 79, as in V11).

## Evidence

- OBS-sim: bit-exact runs on lab::v10 (the real decoder and machine), agreeing with native C
  and the IR interpreter, seeded (21065).
- Analytic: the NAF bounds and the exactness of the shift/add chain mod 2^32 (V12 §3), plus the
  linearity check at x = 1 for every tested constant. The chosen-pointer exactness argument is
  in V12 §1.
- OBS-tool: asm21k (route-2 build) words == lab-asm words for the three kernels.
- No hardware claim.

## Uncertainty

- If a chosen float candidate is outside N0, the IR is out of domain. The machine either stops
  (`unsupported_number`, when the word reaches PASS) or moves the word unchanged (false side,
  tied register). Both are outside the claim, and the tests count both.
- The mul chains are NAF, not the shortest addition chains. 1664525 costs 18 instructions; a
  factored chain could be shorter.
- Equality chains still become `switch` (rejected); documented in V12 §7.

## Blockers / questions

- None for D-048. Q11-1 (module text directory) applies to `expected/module_v12/` as well.

## Next check

- The vos-dev developer compiles `c ? *a : *b` and constant stores without workarounds. An LCG
  noise kernel would exercise the mul path on a real module.

# A8 LLVM lane: golden comparisons independent of the LLVM 18 point release (+ V11 doc note)

- **Branch:** lab/llvm. **Base commit:** 1861224 (main). Final commit in the coordinator report.
- **Problem:** with Debian 13's llvm-18-dev (18.1.8) 73 llvm_sharc tests failed: sharc-kc writes
  `LLVM_VERSION_STRING` into the first header line of every .s, the goldens say 18.1.3.
  Reproduced by a scratch build whose sharc-kc writes "18.1.8": 73 of 86 llvm_sharc tests fail
  before this change, 0 after. No other version-dependent difference was found (the
  `clang version 18.1.3` ident in kernels/*.ll is input only; tests never run clang; .tsv
  listings, .refused notes and asm21k word tables have no version).
- **Fix:** the header keeps the real version. Each golden comparison normalises only the token
  `LLVM [0-9]+.[0-9]+.[0-9]+[^)]*` in a first line starting `/* Generated by sharc-kc`, on
  both sides; every other byte stays exact. No expected/ file regenerated, no output change.
  Sites: `tools/check_asm.py` (`version_neutral`, `golden_equal`, new `--expected DIR`),
  `tools/check_module.py` (.s comparison, `--expected DIR`), `tools/graph.py`,
  `src/abi.cpp` + `src/sharc_kc.hpp` (`sharc::version_neutral`, `sharc::golden_text_equal`),
  `tests/v9.cpp`, `tests/v10.cpp`, `tests/v11.cpp`, `tests/module.cpp`.
- **New tests:** `llvm_sharc.golden.version_neutral` (temp copy of expected/ with 18.1.3,
  18.1.8, 19.1.0 headers passes check_asm.py and check_module.py),
  `llvm_sharc.golden.version_neutral.negative` (changes in the same header line, the body or
  the end of a temp copy fail with "differs"), `llvm_sharc.golden.version_neutral.cxx`
  (`tests/version_neutral.cpp`, the C++ helper, both directions). Script:
  `tools/check_version_neutral.py`.
- **Doc:** IR-SUBSET-V11.md §7 "Known Clang patterns" (old §7 is now §8): `c ? *a : *b`
  becomes a load through a `select` of pointers and is rejected; new negative case
  `v11_selptr_load` pins the message. Finding: `-mllvm -simplifycfg-sink-common=false` does
  not avoid it with clang 18.1.3 -O1 (InstCombine merges the loads); only "load both first"
  is documented as a workaround.
- **Build/test:** `LAB_JOBS=24 bash scripts/test.sh` (GCC 13, LLVM 18.1.3) and
  `ctest --test-dir build -R llvm_sharc --parallel 24`. Results in the coordinator report.
- **Evidence:** lane-local tests; the 18.1.8 case is simulated (scratch build, temp copies),
  not run with a real 18.1.8 package.
- **Next check:** the reporter reruns the gate with llvm-18-dev 18.1.8.

# A8 LLVM lane: D-047, IR-SUBSET-V11 (compares as values, nsw/nuw, unsigned compares)

- **Branch:** lab/llvm. **Base commit:** f347007 (main, D-047 scope). The final commit is in
  the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `IR-SUBSET-V11.md` (new): rules, hard limits, input domains, proof kernels, rejections;
  - `src/subset.cpp` (checker), `src/interp.cpp` (umin/umax, nsw/nuw poison),
    `src/codegen.cpp`, `src/sharc_kc.hpp` (lowering, `int_copy` for i32/i1 phi copies);
  - `kernels/{gate_hyst,gate_hyst_f,gate_edge,clock_div}.{c,ll}`, `abi/<same>.abi` (new);
  - `expected/<k>.s`, `expected/<k>.v11.tsv`, `expected/module_v11/<k>.s`,
    `expected/asm21k_words_v11.tsv` (new);
  - `tests/v11.cpp`, `tests/v11_inputs.hpp`, `tests/host_kernels11.cpp` (new),
    `tests/module.cpp` (the four kernels added);
  - `negative/cases.tsv` and nine new `negative/v11_*.{ll,abi}`; seven former negative cases
    moved to `accepted/` (nsw, sub_nsw, icmp_two_uses, icmp_ult, icmp_ult_br, umin, int_phi);
  - `tools/check_asm.py` (`--v11`), `tools/check_module.py` (module_v11 dir),
    `tools/asm21k_words.sh` (V11 table), `tools/build_kernels.sh` (also `accepted/*.c`),
    `CMakeLists.txt`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3). No new dependency.
- **Contract:** no new form; everything is v0.8 (COMP, PASS, AND, OR, XOR, MIN, MAX, add, sub,
  immediate load, conditional compute/jump). No STOP was needed.

## Summary per need

- **Need 1, compare as value.** icmp (all ten predicates, i32) and in-domain fcmp may have any
  number of uses in any block. A compare used only as select/branch condition is not
  materialised: its COMP is re-emitted directly before every reader (old outputs unchanged).
  Otherwise it becomes a 0/1 register (`Rv = 0; COMP; IF cond Rv = PASS Rone`). zext i1 = the
  register; sext i1 = `0 - v`; i1 and/or/xor = AND/OR/XOR; Clang's `select c, x, false` /
  `select c, true, x` = AND/OR; other i1 selects are integer selects. A non-compare i1
  condition is `PASS Rv` + `IF NE`. i32 and i1 phis accepted, copies are `PASS` (pass_i32).
  Setter rule kept: every conditional directly follows its COMP/PASS (checked on every listing
  by `llvm_sharc.v11.emulator`), except across the exit `JUMP (DB)` (already accepted in
  iclamp).
- **Need 2, unsigned.** ult/ule/ugt/uge = signed COMP of operands xor 0x80000000 (constants
  folded; one shared bias constant; per-block memo). A single-use `add x, k` feeding an unsigned
  compare in the same block folds into the bias as `x + (k xor B)`: `x > 0 && x <= 8` is
  `R2 = R0 + 0x7FFFFFFF; COMP(R2, 0x80000008)`. umin/umax = bias, MIN/MAX, unbias (XOR).
  nsw/nuw on i32 add/sub accepted (code wraps; interpreter marks overflow as poison / out of
  domain). Exactness: the proof in IR-SUBSET-V11.md §2, plus the exhaustive 2^32 check of both
  identities (`llvm_sharc.v11.bias`), plus every pair of 18 edge words through all 10 icmp
  predicates, umin/umax/smin/smax, unsigned selects/branches and the folded range check, on
  the interpreter, the lane-local executor and the real lab::v10 machine.

## Kernels

| kernel | instr (body) | regs | steps on lab::v10 | `--module` syncCycles (flow_model) |
|---|---|---|---|---|
| gate_hyst | 19 (18) | 5 | 8..19 | 20 |
| gate_hyst_f | 23 (22) | 5 | 13..23 | 25 |
| gate_edge | 32 (31) | 8 | 27..32 | 33 |
| clock_div | 77 (76) | 10 | 57..76 | 79 |

`--module`: gate_hyst pads 3 / outputs 1 / private 1; gate_hyst_f 3/2/1; gate_edge 4/5/1;
clock_div 4/4/3. Module texts are in `expected/module_v11/`, **not** `expected/module/` (see
Blockers/questions).

Input domain: gate_hyst, gate_edge, clock_div none (every word at every input, param and state
is in domain; the tests require all vectors accepted). gate_hyst_f: in/on/off in N0; NaN, ±Inf,
−0 and subnormals give interpreter out-of-domain and machine `unsupported_number` exactly when
read (tested at every float input); an unread one (off when in ≥ on) is exact.

## Tests (new)

- `llvm_sharc.v11.asm.<k>` (4): expected .s and .v11.tsv, `--listing7` refused.
- `llvm_sharc.v11.golden` (seed 21065, 512 vectors): IR interpreter == native C (GCC 13) ==
  lane-local executor (4 option variants × I7 0/1), states carried over 16 (clock_div 24)
  samples; edge and random 32-bit words at every i32 input; hand-written IR cases (icmp_all,
  minmax, ucmp_const, logic, nsw, fcmp_val) on all 324 edge pairs + 128 random; the seven
  `accepted/` cases; floats outside N0 agree with the executor; six nsw/nuw poison vectors are
  out of domain.
- `llvm_sharc.v11.bias`: exhaustive over 2^32 words (~18 s Debug).
- `llvm_sharc.v11.emulator`: asm21k words (`expected/asm21k_words_v11.tsv`, route-2 build) ==
  lab-asm words; lab::v10::decode == listing field by field; lab::v10::run with junk registers
  and flags (AZ/AN preset) bit-exact vs interpreter and native, steps == executor, stacks empty,
  unnamed registers / DAG / PM unchanged, no DM change outside outputs and state; setter
  adjacency rule; IR cases and accepted cases via lab-asm; floats outside N0 →
  unsupported_number.
- `llvm_sharc.module.emulator` and `llvm_sharc.module.asm.<k>` now include the four kernels.
- `llvm_sharc.reject`: 71 cases, all ok.

## Commands and results

- `LAB_JOBS=24 bash scripts/test.sh` (GCC 13, Debug): **630/630 passed** (108 s).
- Clang 18 Release build of the tree + `ctest -R llvm_sharc`: **86/86 passed**, no warning in
  this folder. Note: the Clang build of `machine/execute_v1{1..4}.cpp` fails with
  `-Werror,-Wunused-const-variable` (`mask40`), not in this lane; I built with
  `-DCMAKE_CXX_FLAGS=-Wno-error=unused-const-variable` to get the lab_machine library.
- `bash tools/asm21k_words.sh <route-2 g21k build-m32> <scratch dir>`: `same:` for
  asm21k_words.tsv, _v8, _v9, _v10; _v11 new (152 rows) and copied to expected/.
- Older outputs: every `expected/*.s`, `*.tsv` and `expected/module/*.s` unchanged (git diff
  shows no change under expected/ except new files).
- syncCycles: `sharc-kc kernels/<k>.ll --abi abi/<k>.abi --module` → `lab-asm --format obj` →
  `python3 module/cycles/flow_model.py`.

## Evidence

- OBS-sim: bit-exact runs on lab::v10 (real decoder/machine) and agreement with native C and the
  IR interpreter, seeded (21065).
- Exhaustive (proof by enumeration) for the two sign-bias identities; analytic proof in
  IR-SUBSET-V11.md §2.
- OBS-tool: asm21k (route-2 build) words == lab-asm words for the four kernels.
- No hardware claim.

## Uncertainty

- gate_hyst reloads the constant 1 in the second block (one redundant immediate; correct, not
  optimal). Constants are not shared across blocks.
- A steering-only compare re-emits COMP at every reader; its operands stay live across blocks,
  which costs registers (no spilling; >16 still refused).
- The setter rule is checked structurally on every generated listing; the delay-slot exception
  (`JUMP ret_sync (DB)` between COMP and reader) is the existing iclamp pattern.

## Blockers / questions

- **Q11-1 (coordinator).** `expected/module/` is read by module/tests/test_kmod.py
  (modules.tsv), research/g21k (fixtures/reloc) and integration.g4.reloc.kmod. Adding the four
  kernels there broke five tests in other lanes (`source missing from modules.tsv`, `status
  sources != fixtures/reloc/*.s`, `asm21k=None`). I kept them in `expected/module_v11/`. To
  promote them, the module lane adds rows to `module/kernels/modules.tsv` and the g21k lane
  regenerates fixtures/reloc; then the files move to `expected/module/`. Minimal example: copy
  `expected/module_v11/gate_hyst.s` to `expected/module/` and run `ctest -R module.kmod.build`.
- `tools/build_kernels.sh` (unchanged loop apart from `accepted/*.c`) rewrites the ModuleID
  line of five older kernels (iclamp, phase64, q31_pan, quant, rect_limit were generated from
  inside kernels/); I reverted those header-only diffs.

## Next check

- After Q11-1: move module_v11 texts, run `integration.g4.reloc.kmod` and `module.kmod.build`.
- asm21k on the symbolic `--module` text of the V11 kernels (g21k lane).

---

# A8 LLVM lane: G4-A4 param routing in `sharc-kc --module` (delayv)

- **Branch:** lab/llvm. **Base commit:** 2a39be4 (main: MODULE-PACKAGING.md §9, amendment G4-A4),
  plus the coordinator note on delayv.s (private words N = whole private region including scratch,
  so 19; scratch directly after the layout; one Type 14 store before one Type 14 load per
  scratch word; matches the module writer at integration 8536a18, not merged here). The final
  commit is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `src/codegen.cpp`, `src/sharc_kc.hpp`: G4-A4 routing in `emit_module_asm`;
  - `expected/module/delayv.s` (new), `expected/module/delayv.refused` (removed);
  - `tools/check_module.py`, `tests/module.cpp`, `CMakeLists.txt` (comment only).
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11). No new dependency.

## Summary

- A param that the absolute emission loads straight into a DAG register (`<dag> = DM(<param addr>)`,
  Type 14) is emitted under `--module` as exactly
  `Rk = DM(input<i>, I7);` (T15), `DM(_priv + s) = Rk;` (T14), `<dag> = DM(_priv + s);` (T14).
  The third line keeps the absolute comment. No other instruction changes.
- **Rk:** the lowest data register that the kernel already writes and that is dead at the site
  (its next reference in the straight-line code is an unconditional plain write, or there is none;
  conditional and `OR` destinations count as reads). Rk therefore never widens the register set.
- **s:** one scratch word per routed param, `priv_size + n` in `.abi` order, right after the §2
  layout.
- **Header:** `Module: pads P, outputs S, private words N`, where N includes the scratch words
  (coordinator note). After it come three comment lines and one `scratch <param> <off>` line per
  routed param. The instruction count and cycle estimate include the +2 words per site.
- **Refused (exit 4) instead of routed**, none of which occurs today: a kernel with branches,
  loops or calls (the added words would move branch targets, loop ends and the Type 9 range); a
  DAG load in an exit delay slot; a param loaded into a DAG register more than once (one store
  and one load per scratch word); no dead register the kernel writes.
- **Only delayv is affected:** d → M0 via R0 (scratch `_priv + 17`), step → M2 via R1 (scratch
  `_priv + 18`). delayv: absolute 22 words, module **26 words**, steps 22 → **26** (+2 per routed
  param). Private region 17 slot words + 2 scratch = **19**.
- **Byte-identical:** every absolute expected output and every other `expected/module/*.s`. The
  only change under `expected/` is delayv.refused → delayv.s (see Evidence).

## Tests (changes)

- **`llvm_sharc.module.asm.<k>`** (`tools/check_module.py`):
  - Routed params are found independently, from the absolute text: a `[IMLB]n = DM(addr)` whose
    address is a param slot. Their scratch offsets are computed in `.abi` order.
  - The header must have the scratch lines and `private words` = slots + scratch. The header's
    instruction count must equal the body's (checked for every kernel).
  - **G4-A4 structural rule:**
    - each scratch word appears only in its triple, exactly
      `Rk = DM(input<i>, I7); DM(_priv + s) = Rk; <dag> = DM(_priv + s);`, with the param's own pad
      and T15/T14/T14;
    - each scratch word has exactly one triple;
    - Rk is a register the absolute file writes, and it is dead afterwards;
    - the code is straight-line;
    - `_priv` addends are < slots + scratch, and scratch words only in Type 14.
  - The line mapping expands the absolute DAG load into the triple (Rk taken from the module body,
    whose deadness is checked by the rule above). Every other line must be unchanged.
  - **Self-check:** 14 mutated delayv texts, one per violation (live Rk, Rk outside the kernel's
    set, store register, pad, missing I7, store word, load word, load register, store dropped,
    store/load swapped, scratch read elsewhere, header line, triple repeated, an extra
    instruction). Every one is flagged, and the test fails if any is not.
- **`llvm_sharc.module.emulator`** (`tests/module.cpp`, seed 21065, 512 vectors). delayv is now
  an emitted kernel, and the refusal list is gone.
  - Scratch words are read from the header and checked to be the next words after the layout, in
    `.abi` order. They are placed in the private region with junk initial values
    (0x5C0A0000 + addr).
  - **Words:** every routed absolute DAG load maps to its module triple. The checks:
    `dm_load` I7 with rn = Rk; `dm_store_abs` with rn = Rk and imm = the placed scratch address;
    then the absolute `dag_load_abs` apart from imm, which is the scratch address.
  - **Run:** results are bit-exact against the IR interpreter, native C and the absolute image.
    Module steps = absolute + 2 × routed. The lane-local executor equals the absolute image.
  - **DM:** a word may change only if it is an output, a private word or a scratch word.
  - **Out of domain (as tests/v9.cpp):** p ∈ {B−1, B+L, B+L+1, B+2L, 0, 0xFFFFFFFF}, and d, step ∈
    {16, −16, 17, INT32_MAX, INT32_MIN}, at I7 = 0/1. In every case the interpreter is out of
    domain and the absolute image gives unsupported_state. Each module image gives the same error,
    at the mapped PC, with steps = absolute + 2 × (routed sites before the fault): 96 runs.
- `lab-asm --format obj expected/module/delayv.s` (this tree): accepted, 26 words, 16
  relocations: type 3 for input0..3, `_out0` and `_priv` + {0, 16, 17, 18}, type 2 for
  `ret_sync`. With the relocations applied at P0 (`_priv` = 0xD400 …), the words equal `--format
  words --extern …` of the same file.

Commands:

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/g4p.sh
    python3 -I -B experimental/llvm-sharc/tools/check_module.py build/experimental/llvm-sharc/sharc-kc experimental/llvm-sharc delayv
    build/experimental/llvm-sharc/llvm_sharc_module_test 21065 512
    build/assembler/lab-asm --format obj experimental/llvm-sharc/expected/module/delayv.s

Final runs [TEST, base 2a39be4 plus this commit, 2026-12-28, GCC 13, LLVM 18.1.3]:
- `scripts/test.sh` (Debug): **447 passed, 5 failed, 4 skipped, 456 total**. All 75
  `llvm_sharc.*` tests pass (module.emulator 63 s). The 5 failures belong to other lanes and come
  only from the new delayv.s (see "Other lanes"): module.kmod.build,
  research.g21k.kmod.fixture, **research.g21k.kmod.consistency** (expected until the g21k lane
  regenerates its tables), research.g21k.kmod.findings, and integration.g4.reloc.kmod. The 4
  skips are the upstream-loader tests, because LAB_SNDPULSAR_DIR is unset in test.sh.
- `scripts/g4p.sh`: clean Debug tree with the upstream loader: 456 tests listed (every expected name present),
  **451 passed, the same 5 failed, 0 skipped**. The script stops after the failing Debug config.
  So the Release tree (`build-g4p-release`, clean, the same CC/CXX and LAB_SNDPULSAR_DIR) was
  then built and run with the script's ctest command: **451/456, the same 5 failed, 0 skipped**
  (module.emulator 6.6 s). Every upstream-loader test passed in both.
- Logs: (kept in a scratch directory, not committed) (`test_debug.log`, `g4p.log`).

## Evidence

- [TEST, `llvm_sharc.module.emulator 21065 512`] delayv relocated at P0 and P1 on lab::v10::run:
  35840 runs × 3 images, bit-exact against the interpreter, native C and the absolute image.
  Steps were 22 + 4. 96 out-of-domain runs gave the absolute image's unsupported_state at the
  mapped PC. The other 29 kernels were unchanged.
- [TEST, `llvm_sharc.module.asm.*`] all 30 pass. delayv's rule self-check flagged 14/14.
- [TEST, mutation by hand, source restored from a scratch copy]
  - Rk forced to R0: killed by module.asm.delayv (R0 live after the step routing) and by
    module.emulator (P0/P1 error 4 after 20 steps).
  - Scratch offset one lower (the pointer word): killed by module.asm.delayv (header/scratch) and
    module.emulator (scratch not after the layout). On the machine this mutant was harmless, because the
    pointer word is rewritten later. So the structural rule is what catches it.
- [OBS] lab-asm `--format obj` accepts delayv.s, and the relocated words equal `--format words`
  (above).
- [DOC] MODULE-PACKAGING.md §9 (G4-A4) and the coordinator note on the private-region size.

## Uncertainty and limits

- Routing is implemented only for straight-line kernels. That is enough for delayv, the only
  affected kernel. A routed site in a kernel with branches or loops is refused (exit 4) rather
  than emitted.
- The deadness analysis is lane-local, over the final machine code (MInst operand fields). The
  Python rule re-checks it on the text, and the emulator checks the results.
- HYP-P1 (params are sync pads read with I7) is unchanged and untested on hardware.

## Other lanes (outside this folder; expected, not touched)

- module lane: `module/kernels/modules.tsv` needs a delayv row (`module.kmod.build`: "delayv.s:
  llvm --module source missing from modules.tsv"). The writer at 8536a18 is needed for
  scratch sizing.
- g21k lane: `research.g21k.kmod.{fixture,consistency,findings}` fail with "status sources !=
  fixtures/reloc/*.s" until the tables are regenerated with delayv.s.
- coordinator: `integration.g4.reloc.kmod` fails with "FAIL delayv: lab-asm accepted a source
  outside the comparable set". Its kernel list in integration/CMakeLists.txt, and the asm21k
  fixture, need delayv.

## Blockers

None in this lane.

## Next check

- g21k lane: asm21k on the new delayv.s (2 more `_priv` type-3 sites, 17/18, and words 6–8,
  15–17).
- Module lane: build delayv with 19 private words (scratch 17, 18 = 0) and add the modules.tsv row.
- Coordinator: add delayv to integration.g4.reloc.kmod / g4_exec, and its oracle rows
  (lab.a8v9.v1) on the relocated image.

## Previous step: sharc-kc `--module` (G4p, 7a1a8be/eb7fcbd)


- **Branch:** lab/llvm. **Base commit:** 289b9e3 (main: D-031,
  include/lab/MODULE-PACKAGING.md), then `git merge --ff-only main` to
  5d5b489: amendment G4-A1 (§6, e4498d4 and 5d5b489, documents only). The final commit is in the
  coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`:
  - `src/codegen.cpp`, `src/sharc_kc.hpp`, `src/main.cpp`: `--module`;
  - `expected/module/<k>.s` (28 kernels and the variant `clip_knee_abs`),
    `expected/module/delayv.refused`;
  - `tools/check_module.py`, `tests/module.cpp`, `CMakeLists.txt`;
  - `tests/v9_inputs.hpp`, `tests/v10_inputs.hpp`: the v0.9/v0.10 input
    generators, moved verbatim out of `tests/v9.cpp` and `tests/v10.cpp`
    so the module test can reuse them. The old tests still use them
    unchanged.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11).
  No new dependency, no network and no fast-math.

## Summary

`sharc-kc <k>.ll --abi <k>.abi --module -o <k>.s` writes the relocatable text
of MODULE-PACKAGING.md §2:
- **Same instructions.** Instruction selection, registers, scheduling, labels,
  branches and comments are those of the absolute emission. Only slot
  operands change:
  - sync_in and scalar param slots become pads `input<i>`, numbered from 0
    in `.abi` order. They are read as `DM(input<i>, I7)` (Type 15).
    - A **param read changes from Type 14 `Rn = DM(addr)` to Type 15
      `Rn = DM(input<i>, I7)`** (HYP-P1). This is the only instruction-form
      change.
  - sync_out slots become `_out<j>`, written as `DM(_out<j>, I7)` (Type 15).
  - Every private word is `_priv` or `_priv + off`:
    - Type 14 `Rn/Ia/... = DM(_priv + off)` and `DM(_priv + off) = ...`;
    - Type 17 `Ia/Ba = _priv + off` (array-stream and circular-buffer
      bases).
    - Offsets follow `.abi` order: a state takes 1 word, a
      state_array/param_array N words, and a circ L buffer words then its
      pointer word.
    - An address inside an array or buffer gets base + element index, for
      example blockgain `B1 = _priv + 14` is w[14].
  - Offset 0 is written `_priv`, otherwise `_priv + k` (decimal k, with
    spaces).
- **Header:** one layout line per slot (`symbol arg name kind type`,
  `pad i` / `output j` / `private n words`, and for circ the pointer word),
  then `Module: pads P, outputs S, private words N`.
- **Declarations:** `.EXTERN ret_sync, input0.., _out0.., _priv;` lists only
  the symbols used, in that order. `.GLOBAL <k>_sync;` and the entry label
  are unchanged.
- **Refusal:** if an access has no §2 form, sharc-kc exits with **status 4**
  and a diagnostic, and writes no file. `--module` cannot be combined with
  a listing option or `--interpret` (usage, exit 1), because the listings
  describe the absolute words.
- **Unchanged output:** the absolute emission and every existing expected
  output are byte-identical. The emission code was only refactored into a
  shared header trailer and body. `git diff 289b9e3 --
  experimental/llvm-sharc/expected` shows only the new `expected/module/`
  files, and every old `llvm_sharc.*asm*` check and both emulator word
  fixtures pass.

## Kernels (29 `.abi` kernels plus 1 variant; 28 + 1 emitted, 1 refused)

`abi/` holds **29** `.abi` kernels, not 26. All of them were processed.

| kernel | words | pads | outputs | private words | private layout (.abi order) |
|---|---|---|---|---|---|
| gain_f32 | 5 | 2 | 1 | 0 | – |
| attenuverter | 5 | 2 | 1 | 0 | – |
| mixer2 | 7 | 3 | 1 | 0 | – |
| muladd | 7 | 3 | 1 | 0 | – |
| onepole | 9 | 2 | 1 | 1 | y1 state 1 |
| phase_acc | 10 | 1 | 1 | 1 | phase state 1 |
| phase_u32 | 6 | 1 | 1 | 1 | phase state 1 |
| gain_q31 | 5 | 2 | 1 | 0 | – |
| clip_knee | 18 | 5 | 1 | 0 | – |
| clip_knee_abs (variant, `--abs-branches`) | 19 | 5 | 1 | 0 | – |
| biquad | 23 | 6 | 1 | 4 | x1, x2, y1, y2 state 1 each |
| ms_width | 11 | 4 | 2 | 0 | – |
| pow_n | 13 | 3 | 1 | 0 | – |
| smooth8 | 10 | 2 | 1 | 1 | state state 1 |
| decay_nest | 12 | 3 | 1 | 0 | – |
| shaper2 | 13 | 3 | 2 | 0 | – |
| comp_knee | 12 | 4 | 1 | 0 | – |
| q31_pan | 22 | 4 | 3 | 0 | – |
| iclamp | 28 | 5 | 6 | 0 | – |
| phase64 | 15 | 4 | 2 | 2 | ph_lo, ph_hi state 1 each |
| rect_limit | 16 | 3 | 2 | 1 | env state 1 |
| quant | 33 | 5 | 4 | 0 | – |
| fir8 | 22 | 1 | 1 | 25 | c param_array 8; hist circ 8 + pointer; snap state_array 8 |
| comb | 26 | 3 | 2 | 13 | buf circ 12 + pointer |
| blockgain | 32 | 2 | 2 | 160 | w param_array 16; buf state_array 16; mat state_array 128 |
| xorshift | 15 | 0 | 3 | 1 | state state 1 |
| bitcrush | 19 | 2 | 6 | 0 | – |
| field12 | 20 | 4 | 6 | 0 | – |
| flagrot | 20 | 2 | 7 | 0 | – |
| **delayv** | – | (4) | (1) | (17) | **refused**, see below |

**delayv is refused (exit 4):**
- Its params d and step are loaded directly into M registers (`M0 =
  DM(0xC300)`, `M2 = DM(0xC301)`, Type 14; IR-SUBSET-V9.md, Acc::mload).
- Under §2 a param is a pad that must be read with I7, which would be
  `M0 = DM(input1, I7)`. That is a Type 15 ureg move of a DAG register.
  - Contract v0.9/v0.10 move DAG registers only with `DM(<addr32>)`
    (Type 14; DOMAIN_V9 §1).
  - lab-asm rejects the form ("Type 15 move of M0 is outside contract
    v0.9").
  - lab::v10 has no such op.
- Every other route changes the instruction selection, which §2 forbids.
  So the kernel is not emitted (question G4-1).
- Diagnostic: `expected/module/delayv.refused`.

## Tests (unique CTest names)

- **`llvm_sharc.module.asm.<k>`** (30 tests: the 29 `.abi` kernels plus
  clip_knee_abs), `tools/check_module.py`:
  - **Expected text.** The `--module` text equals `expected/module/<k>.s`.
    For delayv, exit 4, no output file, and the diagnostic equals
    `delayv.refused`.
  - **Structural rules**, independent of the expected text and of
    sharc-kc's code:
    - The layout (pads, outputs, private offsets) is recomputed in Python
      from the `.abi` and must match the header.
    - Each symbol is allowed only as `DM(input<i>|_out<j>, I7)` (Type 15,
      no addend), `DM(_priv[ + k])` (Type 14) or `Ia/Ba = _priv[ + k]`
      (Type 17). The type comment must agree, and 0 ≤ k < private size.
    - No absolute DM address remains: no Type 14 literal address, no
      `DM(literal, I7)`, and no Type 17 I/B literal.
    - Params are read into a data register and never written, and input
      pads are never written.
    - I7/M7/L7/B7 are never written, and I7 is never postmodified (the
      v0.9/v0.10 rules of `check_asm.py` also run).
    - `.EXTERN` holds exactly ret_sync and the symbols used, in order.
    - **G4-A1 (§6)**, so the `.s` does not rely on lab-asm rejecting these:
      - exactly one section, `.SEGMENT /PM seg_sync;`;
      - no symbol difference, symbol in a shifter immediate,
        `LCNTR = sym`, `(PC, ext)`, `DO ext UNTIL`, MODIFY, `PM(...)` or
        `.VAR`;
      - the exit is the Type 8 absolute `JUMP ret_sync (DB);` (type-2
        relocation), and internal branches stay PC-relative.
      - A self-check fed 9 mutated texts (one per form) to the rule
        function, and each was flagged.
  - **Same instruction selection.** The absolute text is mapped with the
    Python layout: slot addresses become symbols, and a param's
    `DM(addr)`/T14 becomes `DM(input<i>, I7)`/T15. The result must equal
    the module body line for line, comments included.
- **`llvm_sharc.module.emulator`** (`tests/module.cpp`, seed 21065, 512
  vectors), for every emitted kernel:
  - The module text equals `expected/module/<k>.s`.
  - **Two placements**, both away from the `.abi` addresses, with symbols
    replaced textually and the text assembled by the real lab-asm
    (`lab::assembler::assemble`, the `--format words` path):
    - P0: pads at 0xD100 + 4i, outputs at 0xD200 + 2j, `_priv` = 0xD400;
    - P1: pads in reverse order at 0xD3F0 − 2i, outputs at 0xD180 + 6j,
      `_priv` = 0xD601 (odd).
  - **Words.** A word without a relocated operand equals the absolute
    emission's word. A relocated word has the absolute word's instruction
    apart from imm, and apart from the param read
    (dm_load_abs → dm_load, I7).
  - **Run.** Each sample runs on the **real lab::v10::run** on 3 images:
    absolute, P0 and P1.
    - Setup: I7 = 0/1; junk in R, I0–6, M, L0–6, B, SV/SZ/AZ/AN.
    - Every pad value, params included, is at pad + I7, with a marker in
      the other half.
    - The circ pointer word is relocated with its buffer.
    - DM regions are only the placed pads (read only), the outputs and the
      private region (read/write), so any leftover absolute address faults.
  - **Results.**
    - Bit-exact against the IR interpreter and native C (GCC 13). The
      inputs come from the per-contract generators and samples carry
      state (circ: 2L + 3 samples).
    - Error and steps equal the absolute image's, and steps equal the
      lane-local executor's.
    - Empty stacks and no pending delay slots.
    - No DM change outside the outputs (this half) and the
      state/array/circ words. Pads, param arrays and the other halves are
      unchanged.
    - Unnamed registers and I7/L7/B7/M7 are unchanged, named L registers
      are 0, and PM is unchanged.
  - bitcrush: 7 out-of-domain counts, read from the pad, give
    `unsupported_number` on all three images (42 runs).
  - delayv: `emit_module_asm` must refuse it, naming the M0 load.

Commands:

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/g3v10.sh
    ctest --test-dir build -R 'llvm_sharc\.module' --output-on-failure
    build/experimental/llvm-sharc/sharc-kc experimental/llvm-sharc/kernels/<k>.ll \
        --abi experimental/llvm-sharc/abi/<k>.abi --module -o <k>.s
    python3 -I -B experimental/llvm-sharc/tools/check_module.py <sharc-kc> experimental/llvm-sharc <k> [--update]

Final runs [TEST, base 289b9e3 plus this commit, 2026-12-28, GCC 13, LLVM
18.1.3]:
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` (Debug): **100%
  tests passed, 0 failed out of 434**. The 3 `module.*` tests of the module
  lane were skipped by design.
- `bash scripts/g3v10.sh`: clean Debug and Release trees, **434/434 passed
  in each** (module.emulator 45.8 s Debug, 4.7 s Release). The G4-A1 rules
  were added to `check_module.py` while this run was in progress, and the
  30 `module.asm` tests were then rerun: 30/30 passed.
- 75 tests are `llvm_sharc.*`: the 44 from before, 30 `module.asm.<k>` and
  `module.emulator`.
- Time: module.emulator 45 s (Debug, in the parallel run).
- Logs are in the scratch directory
  a scratch directory (not committed) (`test_debug.log`,
  `g3v10.log`).

## Evidence

- [TEST, `llvm_sharc.module.emulator 21065 512`] For all 28 emitted kernels
  and clip_knee_abs, the relocated images ran on lab::v10::run in two
  placements. They were bit-exact against the IR interpreter, native C and
  the absolute image, with identical step counts.
  - Runs per image: 1024–19456 (fir8 19 samples, comb 27).
  - Domain exclusions were the same as in the per-contract tests: smooth8,
    q31_pan, iclamp, rect_limit and quant vectors outside the interpreter's
    domain were skipped.
  - No machine-narrower case occurred.
- [TEST, `llvm_sharc.module.asm.*`] The structural rules and the
  absolute-to-module line mapping hold for every kernel.
- [TEST, mutation by hand]
  - Circ pointer offset off by one (`off + L − 1`): killed by
    module.emulator (fir8 bad_address after 7 steps; the expected text is
    stale) and by module.asm.comb (line mapping).
  - Param read left without I7 (`R1 = DM(input1)`): killed by
    module.emulator (mixer2 I7 = 1 reads the marker half) and by
    module.asm.bitcrush (symbol form).
  - In both cases the source was restored from a scratch copy and rebuilt.
- [OBS, 2026-12-28, not merged] lab-asm `--format obj` from lab/assembler
  2c9951f (built from `git archive` in scratch) **accepts all 29
  `expected/module/*.s`**. With every relocation applied at placement P0
  (ret_sync 0x8192, type 3 on bits 31:0, type 2 on bits 23:0), the object
  words equal the main lab-asm `--format words` words of the substituted
  text for all 29. The relocations seen were type 3 for every slot operand
  and type 2 for ret_sync (and `sync` + offset in clip_knee_abs). All
  addends are 0..175, inside the signed type-3 range.
- [DOC] MODULE-PACKAGING.md §2 (D-031) and §6 (G4-A1). DOMAIN_V9 §1: DAG-register moves are
  Type 14 only.
- [HYP] HYP-P1, a param is a sync pad read with I7, is the coordinator's
  hypothesis. Nothing here tests it on hardware or with the real loader.

## Uncertainty and limits

- **lab-asm and symbols.** Main's lab-asm does not yet take symbolic DM
  operands, so the CTest resolves the symbols textually. The `lab.obj.v1`
  path (2c9951f) was only checked by hand (OBS above). Once it is merged, a
  CTest can compare obj words with every relocation applied against these
  substituted words.
- **Spelling.** asm21k has not yet been run on the symbolic `.s` (the g21k
  lane's G4p check). The spellings `_priv + 5` and the multi-symbol
  `.EXTERN` line are standard asm21k syntax but have not been tested with
  asm21k here.
- **Own outputs.** Reading back an own `_out<j>` would be emitted as Type 15
  with I7. No kernel does this.
- **Cycle model.** `--module` writes no listing. The cycle count equals the
  absolute kernel's: the instruction stream is the same and Type 14 → 15
  does not change it. `--listing10` of the absolute emission gives the
  stream.

## Interface questions (coordinator, MODULE-PACKAGING.md)

- **G4-1 (delayv).** A param used as a circ offset/step is loaded into an M
  register. Under HYP-P1 that would need `M0 = DM(input1, I7)`, which is
  outside contract v0.10, lab-asm and lab::v10. Options:
  - (a) Extend the contract with Type 15 DAG-register moves (ureg ↔
    DM(data32, Ia), TR p. A-65).
  - (b) Allow `--module` to route the param through a data register and a
    private scratch word: `R = DM(input1, I7); DM(_priv + s) = R;
    M0 = DM(_priv + s)`. This costs +2 words and +1 private word per param,
    and it changes the instruction selection, which §2 forbids now.
  - (c) Leave delayv absolute-only.
  - Until this is decided, delayv is refused. Minimal example:
    `sharc-kc kernels/delayv.ll --abi abi/delayv.abi --module` → exit 4
    (`expected/module/delayv.refused`).
- **G4-2 (param_array).**
  - §2/§4 place param_array (fir8 c, blockgain w) in the private region,
    initialised "from the `.abi` default (0 if none)". The `.abi` format
    has no default syntax, so these coefficient tables would be all zero.
  - With no preset words (HYP-P2) nothing can set them.
  - Should param_array get a default syntax, or become pads? The current
    emission follows §2 as written.
- **G4-3 (entry symbol): resolved by G4-A1 (5d5b489).** `entry` is the
  single `.GLOBAL` label at offset 0. Every `.s` has one `.GLOBAL <k>_sync;`
  with the label at word 0, so nothing changes here.
- **G4-4 (circ pointer word).** The pointer word (`_priv + off + L`) holds
  an absolute DM address (B ≤ p < B + L). Its initial value "buffer start"
  (§4) therefore needs a type-4 relocation in seg_mod (→ `_priv + off`),
  not a constant. This is for the module lane. fir8 and comb have one each.
- **G4-5 (spelling).** Offset 0 is written `_priv`, not `_priv + 0`. The
  assembler lane's `symbol + k` parser and asm21k must accept both forms.

## Blockers

None for the emitted 28 kernels and the variant. delayv waits for G4-1. No
root contract change is required for the rest.

## Next check

- Assembler lane: assemble `expected/module/*.s` with `--format obj`. Words
  with every extern resolved to the P0/P1 addresses must equal this test's
  substituted words. A test can be added here once `lab.obj.v1` lands.
- g21k lane: asm21k on `expected/module/*.s`, comparing relocation sites,
  types and fields.
- Module lane: build `.dsp` from the objects and the `.abi` (§4). The
  layout lines of the `.s` header give nIn, nS and the private order.

## Previous step: contract v0.10 emission, the shifter (68a30c3)

- **Branch:** lab/llvm. **Base commit:** b026b86 (main, reached with
  `git merge --ff-only main` from 2e889c8). It contains G3i: lab::v10 decode
  and run, and lab-asm v0.10. The final commit is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`. The new subset rules
  are in `experimental/llvm-sharc/IR-SUBSET-V10.md`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11).
  No new dependency, no network and no fast-math.

### Summary

sharc-kc now emits the contract v0.10 shifter (DOMAIN_V10, D-030;
IR-SUBSET-V10.md):
- **Shifts:** `shl/lshr/ashr i32` by a constant 1..31 become Type 6
  `LSHIFT/ASHIFT Rx BY ±C`. A count of 0 folds away, and ≥ 32 is rejected.
  A register count becomes Type 2 `LSHIFT/ASHIFT Rx BY Ry`; right shifts use
  `0 − y`, computed once per block.
  - Input domain 0 ≤ y ≤ 31. Unless the count is proven in 0..31, one
    `Rd = BCLR Ry BY Ry` per count and block makes the machine stop with
    `unsupported_number` exactly when y lies outside 0..31 (BCLR: y outside
    0..127; the shift: |±y| > 31).
- **Rotates:** `fshl/fshr(x, x, c)` become ROT BY ±(c mod 32), or ROT BY Rt
  with `Rt = FEXT Rc BY 0:5` (left out if c is proven in 0..31), negated for
  fshr. Exact for every c, so there is no domain restriction.
- **Fields and bits:** FEXT, FEXT (SE), FDEP, OR FDEP, BSET, BCLR and BTGL,
  each matched exactly (the IR-SUBSET-V10.md §3 table), and OR
  LSHIFT/ASHIFT/FDEP with the OR operand tied (§4). `trunc i32 → iN` is
  accepted only when it feeds sext/zext back to i32 (FEXT 0:N [(SE)]).
- **Never emitted:** BTST, SV/SZ conditions, EXP/LEFTZ/LEFTO/FPACK/FUNPACK,
  Type 6 with memory access, conditional shifter ops, FDEP (SE). Every data8
  immediate is in −31..31, so DATAEX = sext(DATA[7]) (O10-1). Shifter ops
  are pairing barriers (no Type 9/11 fold, never a branch cop).
- **Flags:** not relied on. Every flag setter directly precedes its
  conditional reader, as before. The emitted code reads no SV/SZ/SS.
  `check_asm.py --v10` and the emulator test check that no shifter op
  directly precedes a conditional instruction, and the emulator starts each
  run with SV = SZ = AZ = AN = 1.
- **Listings:** `--listing10` (lab::v10::Op names, `_i` imm = the raw 12-bit
  field). v0.10 kernels refuse `--listing7/8/9` (exit 3, "uses contract
  v0.10 forms").
- The former v0.8 negative case `ashr` (`ashr i32 %a, 3`) is now accepted.
  It was removed from `negative/` and became the positive IR case `ashr3`.

Older outputs are byte-identical:
- every committed `expected/` file of the older programs: `git diff b026b86
  -- experimental/llvm-sharc/expected` shows only new files, and all old
  `llvm_sharc.*asm*` checks pass;
- `asm21k_words.tsv`, `asm21k_words_v8.tsv` and `asm21k_words_v9.tsv`
  regenerated `same` [OBS, 2026-12-28];
- the 4 new `.ll` files regenerate identically with the pinned clang 18 and
  `tools/build_kernels.sh` flags. No old `.ll` was regenerated or touched.

### New kernels (original C, committed `.ll`, `.abi`, `expected/<k>.s` and `<k>.v10.tsv`)

Sync slots are at 0xC100…, params at 0xC300…, code at 0x9000 and ret_sync
at 0x8192. All four are straight-line: words = steps on lab::v10::run.

| kernel | shifter forms used | words / steps | ABI slots | exact input domain |
|---|---|---|---|---|
| `xorshift`: xorshift32 13/17/5, raw word, noise24 = x >> 8 (signed), x as float | LSHIFT BY 13, −17, 5 (T6); ASHIFT BY −8 (T6); FLOAT BY −31 | 15 / 15 | state i32 0xC200, raw/noise24 sync_out i32 0xC104/0xC106, noisef sync_out f32 0xC108 | **every** 32-bit state word. Tested: 20 edge words then random, 8 chained samples per vector (0 is a fixed point) |
| `bitcrush`: q = (x >> s) << s, a = x >> s, u = (unsigned)x >> s, h = x << s, g = x >> 3, qf = float(q) | BCLR Ry BY Ry (count check); ASHIFT/LSHIFT by Ry and by 0 − Ry (T2); ASHIFT BY −3 (T6) | 19 / 19 | in sync_in i32 0xC100, drop param i32 0xC300, q/a/u/h/g sync_out i32 0xC104…0xC10C, qf sync_out f32 0xC10E | **any x; 0 ≤ s ≤ 31.** Tested: every s ∈ 0..31 against 24 x edges and random x. Out of domain (unsupported_number on the machine): s ∈ {32, 33, 63, 64, 100, 127, 128, 255, 256, 0x1000, −1, −2, −16, −31, −32, −33, −127, −128, −129, INT32_MIN, INT32_MAX, 0x80000005, 0xFFFFFF00, 0x120} |
| `field12`: unpack u12 at bit 4, s12 at bit 12, s16 at bit 4, s8; pack a<<20 \| (b & 0xFFF)<<8 \| 4; c<<16 \| (w & 0xFFFF) | FEXT 4:12; FEXT 12:12 (SE), 4:16 (SE), 0:8 (SE); LSHIFT BY 20; OR FDEP 8:12; BSET 2; FEXT 0:16; OR LSHIFT BY 16 | 20 / 20 | word sync_in i32 0xC100, a/b/c param i32 0xC300…0xC302, ua/sb/s16/s8/packed/pk2 sync_out i32 0xC104…0xC10E | **any** word, a, b and c. Tested: 24 edge words (0, ±1, sign bit, 0x55…, field boundaries 0x800, 0xFFF, 0x8000, 0xFFFF, …) in all slots |
| `flagrot`: set bit 3, clear bit 17, toggle bit 31, rotl 7, rotl/rotr by k, toggled \| x >> 9 | BSET 3, BCLR 17, BTGL 31; ROT BY 7 (T6); FEXT 0:5 + ROT BY Rt; 0 − t + ROT BY Ru; OR LSHIFT BY −9 | 20 / 20 | in sync_in i32 0xC100, k param i32 0xC300, set/clr/tgl/r7/rl/rr/mix sync_out i32 0xC104…0xC110 | **any** x and k (the rotate uses k mod 32). Tested: every k ∈ 0..31 and k ∈ {32, 33, 63, 64, 2³²−1, 2³¹, 2³¹−1, 0xFFFFFFE0, 0xFFFFFFE1, 0x80000020} against 24 x edges |

Hand-written IR cases (golden, and the real machine from lab-asm words):
- `ashr3`: the former negative case;
- `alias_rot`: shl 0 and fshl 32 aliases, an `or` whose operand has an
  alias user (no tie), fshr 5 (ROT BY −5), fshl 37 (ROT BY 5), lshr 0 then
  ashr 31;
- `vshift`: shl/lshr/ashr by one register y (one check, one negation), a
  count proven by `and x, 31` (no check), fshr by a proven count (shares the
  negation);
- `fields`: lshr(and), shl(and), lshr(shl), and(lshr 28) (len clamped to
  4), ashr(shl), shl(and 15) into a non-tied or, OR ASHIFT, `or h, shl h`,
  sext/zext of one trunc i8, sext(trunc(lshr 4)) to i12, and(ashr 20)
  read-through, and a zext i5 count (no check);
- `or_live`: an OR whose z stays live (no tie), and a value used both by a
  field and by an OR form;
- `loop_shift`: ashr by a param count and BSET inside a DO loop over a
  state_array (the check runs in every pass);
- `shift_select`: shifter results feeding compares and selects;
- `poison_flags`: shl nuw/nsw, lshr/ashr exact (poison inputs out of the
  interpreter's domain).

### Tests (all unique CTest names)

- `llvm_sharc.v10.asm.<k>` (4): expected `.s` and `.v10.tsv`; `--listing7`,
  `--listing8` and `--listing9` must be refused. Structural checks
  (`shifter_rules`): data8 immediates in the emitted range (O10-1), fields
  inside DOMAIN_V10 §3, OR forms tied, no BTST, no shifter op directly
  before a conditional instruction.
- `llvm_sharc.v10.golden` (seed 21065, 1024 vectors; IR cases 512):
  - **IR interpreter == native C (GCC 13, `tests/host_kernels10.cpp`) ==
    lane-local executor** (I7 = 0/1 and the 4 option sets) on every count,
    bit and field edge above.
  - Out-of-domain counts must be out of the interpreter's domain and stop
    the executor (96 per kernel or IR case with a register count).
  - The executor's shifter semantics (`v10_shift`, `v10_field`) are checked
    against a bit-by-bit definition from DOMAIN_V10 §4: every n ∈ −40..140
    for the 8 shift/bit ops and every (bit6, len6) ∈ 0..63² for the 4 field
    ops, on 64 words, 179904 cases, including the domain boundaries.
- `llvm_sharc.v10.emulator` (seed 21065, 1024 vectors; IR cases 256):
  - **Words.** `expected/asm21k_words_v10.tsv` (74 rows) == the lab-asm
    words of `expected/<k>.s`, and `expected/<k>.s` == the current emission.
  - **Decode.** Each word goes through the **real lab::v10::decode** and
    equals the v0.10 listing field by field.
  - **Run.** Each kernel runs on the **real lab::v10::run** with I7 = 0/1,
    bit-exact against the interpreter and native C, with junk in every R,
    I0–6, M, L0–6, B and in SV/SZ/AZ/AN; steps equal the lane-local
    executor's; empty stacks and no pending delay slots; no DM change
    outside the output and state words; unnamed registers and I7/L7/B7/M7
    unchanged; PM unchanged.
  - **Out of domain.** The 24 counts above give `unsupported_number` on the
    machine (bitcrush 48 runs, IR vshift 48, IR loop_shift 48).
  - **IR cases** run on the machine from lab-asm words.
  - **Coverage.** Required: lshift_i/_r, ashift_i/_r, rot_i/_r, or_lshift_i,
    or_ashift_i, bset_i, bclr_i/_r, btgl_i, fext_i, fext_se_i, fdep_i and
    or_fdep_i.
- `llvm_sharc.reject`: 69 cases (60 old, minus `ashr`, plus 10 new):
  v10_shl_32 (count ≥ 32), v10_fsh_two (not a rotate), v10_fsh_i64,
  v10_fsh_const, v10_shift_const (unfolded constants), v10_trunc_use (a
  trunc i8 used by an add), v10_ext_notrunc (sext of a non-trunc i16),
  v10_shl_i16, v10_ashr_i64 (non-i32 shifts), v10_ctlz (LEFTZ is out of
  scope). The older `sext` (i32 → i64) and `shl_31` (i64) cases stay
  rejected with their message substrings.

Commands:

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/g3v10.sh
    ctest --test-dir build -R llvm_sharc --output-on-failure
    bash experimental/llvm-sharc/tools/asm21k_words.sh <route-2 build> <fresh dir outside the checkout>

Final runs [TEST, base b026b86 plus this commit, 2026-12-28, GCC 13, LLVM
18.1.3]:
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` (Debug): **100%
  tests passed, 0 failed out of 398**.
- `bash scripts/g3v10.sh`: clean Debug and Release trees, **398/398 passed
  in each**.
- In both runs the 3 `module.*` tests were skipped by design.
- 44 tests are `llvm_sharc.*`: the 38 from before, plus 4 `v10.asm`,
  `v10.golden` and `v10.emulator`.
- Times (Debug, parallel full run): v10.golden 3.6 s, v10.emulator 3.2 s,
  llvm_sharc.golden 57 s.
- Logs are in the scratch directory
  a scratch directory (not committed).

### asm21k fixture (self-generated)

- `tools/asm21k_words.sh` now also writes `asm21k_words_v10.tsv` (kernels
  with a `.v10.tsv`: 4 kernels, 74 rows) and excludes them from the base
  table.
- Route-2 build at `sharc-lab-external/g21k/build-m32`, read-only, in
  `sharc-lab-g21k-multilib:1` with `--network none`, into a fresh scratch
  directory outside the checkout.
- [OBS, 2026-12-28] asm21k/a21000/ld21k accepted all 4 kernels without
  warnings (the known rc 134 "double free" of `asm21k -pp` is tolerated as
  before). The three older tables regenerated `same`.

### Evidence

- [TEST, `llvm_sharc.v10.emulator 21065 1024`] All 74 asm21k words equal
  lab-asm's words and decode with lab::v10::decode to sharc-kc's v0.10
  listing. Runs on lab::v10::run, bit-exact against the IR interpreter and
  native C: xorshift 16384, bitcrush 2048, field12 2048, flagrot 2048; IR
  cases 328–2048 each. Every out-of-domain count gave `unsupported_number`.
- [TEST, `llvm_sharc.v10.golden 21065 1024`] Native == interpreter ==
  executor on the 4 kernels; interpreter == executor on the 8 IR cases; no
  in-domain kernel vector was rejected.
- [OBS] The asm21k route-2 build accepted every emitted v0.10 text form.
- [DOC] Shifter semantics and domains: DOMAIN_V10 §3–§5 (count domain
  −31..31, bit domain 0..127, field domain, SV/SZ/SS only, O10-1).
- [HYP] The hardware behaviour of these forms has not been measured. The
  machine lane's model is the only executable reference.

### Mutation check

Two mutants of `src/codegen.cpp` were run by hand. Each was applied with
sed, rebuilt and run, and the file was then restored from a scratch copy and
rebuilt:
- count check always skipped: killed by v10.emulator (bitcrush `.s` stale,
  IR vshift y = −1 runs without `unsupported_number`) and v10.golden (the
  executor does not stop for drop = −1);
- `ashr (shl)` emitted as FEXT without (SE): killed by v10.golden (field12,
  executor != interpreter).

### Uncertainty and limits

- **Count check cost.** A register shift count that is not proven in 0..31
  costs one extra instruction and a dead scratch register per block. BTST
  would avoid the register but is out of scope (Q10-1 below).
- **Patterns are local.** Fields are matched only within a block and only
  in the exact forms of IR-SUBSET-V10.md §3. Other spellings fall back to
  shifts and ALU logic, which are still exact.
- **Read-through.** A field or OR form reads through a shift operand. The
  operand's own instruction is dropped only when no remaining instruction
  reads it. In field12 both users of `lshr w, 4` read through it (FEXT 4:12
  and FEXT 4:16 (SE)), so it is dropped. An operand that is also used by an
  ordinary op keeps its own instruction.
- Not supported: BTST/SV/SZ, EXP/LEFTZ/LEFTO/FPACK/FUNPACK, conditional
  shifter ops, i8/i16 arithmetic, funnel shifts of two values.

### Contract questions (coordinator)

- **Q10-1.** May a later step emit `BTST Ry BY Ry`-style checks, or another
  op that faults outside 0..31 without writing a register, for the count
  check? This is not needed now. The current BCLR check is exact
  (DOMAIN_V10 §4) and only costs a scratch register.

### Blockers

None. No root contract change is needed.

### Next check

- Hardware (coordinator HV items): bitcrush with s = 0 and 31, field12 with
  sign-bit fields, flagrot with k = 32 and k = 2³²−1. Out-of-domain s is not
  for hardware (unsupported_number by contract).
- The g21k lane can independently assemble
  `expected/{xorshift,bitcrush,field12,flagrot}.s` and compare with
  `expected/asm21k_words_v10.tsv`.

## Previous step: contract v0.9 emission (2e889c8)

- **Branch:** lab/llvm. **Base commit:** 6c0eef0 (main, reached with
  `git merge --ff-only main` from 3614037). It contains G3h: lab::v9 decode
  and run, and lab-asm v0.9. The final commit is in the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`. The new subset rules,
  the register convention and the open I7 point are in
  `experimental/llvm-sharc/IR-SUBSET-V9.md`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11).
  No new dependency, no network and no fast-math. The new test also links
  the in-tree `lab_assembler` library.

### Summary

sharc-kc now emits the contract v0.9 DAG1 forms (IR-SUBSET-V9.md):
- **ABI:**
  - new slot kinds `param_array`, `state_array` (N ≤ 1024 words) and `circ`
    (base, 2 ≤ L ≤ 1024, pointer word);
  - overlap, self-overlap and short-word-space checks.
- **Linear arrays:**
  - A GEP with a constant index becomes Type 14 absolute.
  - A GEP with an affine index of the innermost DO loop's IV becomes a
    stream:
    - Type 15 `DM(0x0, Ik)` for all accesses of the pass but the last;
    - then Type 4 `DM(Ik, s)` (−32 ≤ s ≤ 31, L = 0) or Type 3
      `DM(Ik, Mm)`.
  - Bounds are proven over the IV range. clang's `k ^ 15`, `(r << 5) | 3`
    and `and 0xFFFFFFFF` are proven affine.
  - IVs may now start at a constant.
- **Circular buffers:**
  - `__sharc_circ_read/write/advance` have exact UM 4-10 wrap semantics,
    the same in the IR interpreter and in native C (independent code).
  - Every circular access is a validating Type 3 (an M register, |M| < L).
    A read(0) or write fuses with a following constant advance.
  - An offset read uses a cursor register.
  - A param offset or step is loaded into M with Type 14.
  - Entry is `B, L, I = DM(ptr)`; exit is `DM(ptr) = I` (Type 14), then
    `L = 0`.
- **Registers:**
  - I0–I6 and M0–M7 are allocated; I7 is reserved and never postmodified.
  - Every L is set (linear: 0). B is written for every used I register
    (a B write also sets I).
  - An 8th I register or a 9th M register is rejected.
- **Listings:** `--listing9` adds the `mreg` and `dag` columns. v0.9 kernels
  refuse `--listing7` and `--listing8` (exit 3).

Older outputs are byte-identical:
- all 22 programs (`.s`, `.tsv`, `.nolisting`, `.v7.tsv`, `.v8.tsv`), the
  graph outputs, and gain_q31 vs `integration/kernels/gain.tsv`
  (llvm_sharc.g3_listing);
- `expected/asm21k_words.tsv` and `asm21k_words_v8.tsv`: the regenerated
  tables compared `same`;
- `git diff 6c0eef0 -- experimental/llvm-sharc/expected` shows only new
  files. `tools/build_kernels.sh` regenerated every old `.ll` identically.
  The exception is five v0.8 `.ll` files, which differed only in
  `source_filename` (they had been generated from another cwd). They were
  restored unchanged.

### New kernels (original C, committed `.ll`, `.abi`, `expected/<k>.s` and `<k>.v9.tsv`)

Sync slots are at 0xC100…, params at 0xC300…, code at 0x9000 and ret_sync
at 0x8192. The word count includes the exit jump and its two delay slots.
"Steps" is the run length on lab::v9::run.

| kernel | forms used (count) | words / steps | ABI slots | exact input domain |
|---|---|---|---|---|
| `delayv`: varispeed delay line, y = buf[p + d]·g, buf[p] = x, p += step | Type 17 B×2, L×4, M×1; Type 14 I×2 and M×2 (param d and step), DM(ptr) = I ×2; Type 3 load×2 (cursor, dummy advance), store×1 (M = 0 write); Type 15 cursor read; Type 14 param load; mul_f32 | 22 / 22 | x sync_in, d param i32 0xC300, step param i32 0xC301, g param f32 0xC302, buf circ B = 0xC240 L = 16 ptr 0xC210, out sync_out | 0xC240 ≤ p < 0xC250; −16 < d < 16; −16 < step < 16; buf[wrap(p + d)]·g in the mul domain (IR-SUBSET §5). Tested: every p against d, step ∈ {0, ±1, ±15, 8} and random values in (−16, 16); 35 chained samples; out of domain: p ∈ {B−1, B+L, B+L+1, B+2L, 0, 2³²−1}, d and step ∈ {±16, 17, INT32_MAX, INT32_MIN} |
| `fir8`: 8-tap FIR (c[0..7]) over a circular history, plus a linear snapshot snap[0..7] | Type 17 B×3 (1 circ, 2 streams), L×4, M×1; Type 14 I and DM(ptr) = I; Type 3 write + advance 1 and read + advance 1 (fused); Type 15 store snap (pre); Type 4 load c and snap (+1); DO 8 | 22 / 64 | x sync_in, c param_array 0xC300 ×8, hist circ B = 0xC230 L = 8 ptr 0xC211, snap state_array 0xC240 ×8, y sync_out | 0xC230 ≤ p < 0xC238; every product and partial sum in the f32 domain. p ends at p + 1 (wrapped). Tested: every p, 19 chained samples (2 wraps); p out of domain as above |
| `comb`: feedback comb walking backwards (advance −1), extra tap at offset 5 | Type 17 B×2, L×4, M×3 (0, 5, −1); Type 14 I×2 and DM(ptr) = I ×2; Type 3 read (M = 0), cursor read, write + advance −1 (fused); Type 15 cursor read | 26 / 26 | x sync_in, g param f32, t param f32, buf circ B = 0xC250 L = 12 ptr 0xC212, out and tap sync_out | 0xC250 ≤ p < 0xC25C; x + g·d and m·t in the f32 domain. Tested: every p, 27 chained samples (backward wrap from B to B + L − 1); p out of domain |
| `blockgain`: in-place block gain, a backward-indexed dot product, a strided matrix column, constant elements | Type 14 store/load buf[0], w[15], buf[15], mat[99]; Type 17 B×4, L×2, M = 32; Type 15 pre loads; Type 4 post +1, −1 (load) and +1 (store); Type 3 store with M = 32 (L = 0); DO 16, 15, 4 | 32 / 142 | x sync_in, g param f32, w param_array 0xC310 ×16, buf state_array 0xC240 ×16, mat state_array 0xC280 ×128, y and edge sync_out | all products and sums in the f32 domain (no circular state). Tested: 4 chained samples |

Hand-written IR cases (golden and the real machine with lab-asm words):
- `i8gep`: byte GEP + shl;
- `i32iv`: i32 IV from 2, sext/zext;
- `regcount`: register trip count n ∈ 0..10 with guard;
- `nested`: streams of two loop levels;
- `two_circ`: two circular buffers, a negative offset, param advance, offset
  read after an advance;
- `circ_loop`: circular ops in a loop with a param step, |s| = L − 1 edges;
- `stride3`: Type 4 with +3 and −5;
- `stride40`: Type 3 with M = −40 and repeated loads of one element.

### Tests (all unique CTest names)

- `llvm_sharc.v9.asm.<k>` (4): expected `.s` and `.v9.tsv`. `--listing7`
  and `--listing8` must be refused. Structural checks:
  - no I7 postmodify;
  - no write of I7/M7/L7/B7;
  - no conditional move;
  - every I used is set.
- `llvm_sharc.v9.golden` (seed 21065, 512 vectors, chained samples), with
  every pointer position, wrap edge and domain edge as listed above:
  - **IR interpreter == native C == lane-local executor.** The executor runs
    with I7 = 0/1 and the 4 option sets.
  - The 8 IR cases × 400 vectors are checked against the executor.
  - `circ_step` is checked against an independent single-step definition at
    every p ∈ [B−3, B+L+3] and every k edge, for L ∈ {2, 3, 8, 16, 1024} and
    B near 0 and near 2³².
- `llvm_sharc.v9.emulator` (seed 21065, 1024 vectors):
  - **Words.** `expected/asm21k_words_v9.tsv` (102 rows) == the lab-asm words
    of `expected/<k>.s` (library `lab_assembler`). `expected/<k>.s` must equal
    the current emission.
  - **Decode.** Each word goes through the **real lab::v9::decode** and must
    equal the v0.9 listing field by field.
  - **Run.** Each kernel runs on the **real lab::v9::run** with I7 = 0/1 and
    must be bit-exact against the interpreter and native C, with:
    - junk in every R, I0–6, M0–7, L0–6 and B0–7;
    - steps equal to the lane-local executor's;
    - empty PC and loop stacks and no pending delay slots;
    - no new DM words, and no DM change outside the output, state, array,
      circ and pointer words;
    - unnamed R/I/M/L/B and I7/L7/B7/M7 unchanged, every named L = 0 at
      exit, and PM unchanged.
  - **Out of domain.** Out-of-domain pointers and offsets must be out of the
    interpreter's domain **and** give `unsupported_state` on the machine
    (56 cases over the 3 circ kernels, plus 36 for the IR circ cases).
  - **IR cases.** The 8 IR cases also run on the machine, from lab-asm
    words.
  - **Coverage.** Required: Type 3 load/store, Type 4 load/store, Type 17
    M/L/B, Type 14 I/M load, Type 14 I store, Type 15 through a DAG1
    register, Type 14 data, and DO.
- `llvm_sharc.reject`: 60 cases (41 old + 19 new):
  - array access: v9_nonaffine, v9_oob, v9_misaligned, v9_store_param,
    v9_store_const, v9_escape, v9_selptr (a conditional address);
  - registers: v9_iregs (would need I7), v9_mregs (9th M);
  - loops: v9_condstore (a conditional store in a loop), v9_outer_iv,
    v9_reg_init;
  - circular builtins: v9_circ_k (|k| = L), v9_circ_step (|s| = L),
    v9_circ_var (step computed in R), v9_circ_uses (param with another use),
    v9_circ_direct, v9_circ_wrongarg, v9_circ_sig.
- `llvm_sharc.abi`: 23 cases (12 new):
  - circular buffer: L = 1025 and L = 1 (L too large or small), circ i32,
    pointer inside its own buffer, pointer overlapping a param, a missing
    field, kind state_array for a circ use;
  - arrays: array length 0, array overlap, short-word space, param_array
    stored.

Commands:

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    ctest --test-dir build -R llvm_sharc --output-on-failure
    bash experimental/llvm-sharc/tools/asm21k_words.sh <route-2 build> <fresh dir outside the checkout>

Final run [TEST, base 6c0eef0 plus this commit, 2026-12-28, GCC 13 Debug, LLVM
18.1.3]: `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` gave **100%
tests passed, 0 failed out of 365**.
- 3 `module.*` tests were skipped by design.
- 38 tests are `llvm_sharc.*`: the 32 from before, plus 4 `v9.asm`,
  `v9.golden` and `v9.emulator`.
- Times: llvm_sharc.v9.golden 30 s, llvm_sharc.v9.emulator 19 s and
  llvm_sharc.golden 54 s.

### asm21k fixture (self-generated)

- `tools/asm21k_words.sh` now writes three tables:
  - `asm21k_words.tsv`, without the v8/v9 kernels;
  - `asm21k_words_v8.tsv`;
  - `asm21k_words_v9.tsv` (new: kernels with a `.v9.tsv`; 4 kernels, 102
    rows).
- It uses the route 2 build at `sharc-lab-external/g21k/build-m32`,
  read-only, in `sharc-lab-g21k-multilib:1` with `--network none`.
- [OBS, 2026-12-28] asm21k/a21000/ld21k accepted all 4 kernels without
  warnings. The two older tables were regenerated `same`.
- Every asm21k word equals the lab-asm word (llvm_sharc.v9.emulator).

### Evidence

- [TEST, `llvm_sharc.v9.emulator 21065 1024`] All 102 asm21k words equal
  lab-asm's words and decode with lab::v9::decode to sharc-kc's v0.9
  listing.
  - The runs on lab::v9::run are bit-exact against the IR interpreter and
    native C: delayv 12288, fir8 12288, comb 12288, blockgain 8192.
  - The IR cases ran 512–3072 times each.
  - The interpreter marked no committed-kernel vector out of domain.
  - Every out-of-domain pointer or modify vector gave `unsupported_state`.
- [TEST, `llvm_sharc.v9.golden 21065 512`] Native == interpreter ==
  executor for the 4 kernels and the 8 IR cases. circ_step matches the
  independent definition on every edge.
- [OBS] The asm21k route-2 build accepted every emitted v0.9 text form.
- [DOC] Form semantics: DOMAIN_V9 §2–§3 (B write sets I, Type 4 needs
  L = 0, circular rule UM 4-10/4-11, I7 postmodify unsupported). The
  circular wrap formula is the UM 4-10 rule restricted to |M| < L.
- [HYP] Hardware behaviour of these forms has not been measured. The
  machine lane's model is the only executable reference. The B-sets-I side
  effect used for linear streams is a DOMAIN_V9 statement, not a lab
  measurement.

### Mutation check (scratch-only script, not committed)

Each mutant edits one line of `src/`. The script rebuilds `sharc-kc` and
`llvm_sharc_v9_test`, then runs:
- the 4 v9.asm checks, reject and abi;
- `golden 21065 48` and `emulator 21065 48`.

The file is restored in try/finally.

22 mutants were run, and all are killed:

| mutants | killed by |
|---|---|
| post6 sign, stream start + 1, no post (all pre), post first, M stride + 1, no linear L = 0, circ L − 1, no cursor sync store, fused step negated, xor/or affine rules wrong, cursor without the Type 15 read, cursor wrong M, pointer saved to ptr + 1 | asm and golden and emulator |
| no L = 0 restore at exit | asm and emulator ("L not 0 at exit") |
| bounds off by one, M limit 9 | reject |
| pointer inside its own buffer accepted | abi |
| circ wrap +L−1 | golden and emulator |
| Type 4 strides 2..31 off by one (`t4_range`) | golden and emulator, after the `stride3` IR case was added. The first run left it alive: no test had a Type 4 stride other than ±1 |
| circ_step domain `p > B+L` (`circ_dom`) | golden, after the direct circ_step edge check was added. In the first run it survived because the interpreter then wrote the pointer word and failed later by chance |

`no_save` was first written as a line deletion that did not compile; it was
rerun as "save to ptr + 1".

### Uncertainty and limits

- The B write for linear streams. With L = 0, B is not read (DOMAIN_V9).
  sharc-kc still writes `Bk = start` instead of `Ik = start`, so no DAG1
  register the code depends on is undefined. This relies on "a B write also
  sets I". The machine model and the decoder agree with this. If the
  coordinator prefers `Ik =` with no B write, it is a one-line change in
  `plan_dag`.
- **Stream rule.** Each stream must be accessed once per pass in one block
  that dominates the latch. v0.7 loop bodies are straight line anyway, so
  this is defensive.
- **Cursor read.** A circular read at k ≠ 0 costs 4 words. The pointer is
  stored before it only if the kernel advances the buffer. A Type 3 with an
  M register is the only validating way to compute wrap(p + k), and v0.9
  has no MODIFY.
- **Param offsets.** A param offset or step load may have no other use,
  because it is read straight into M. A second load of an asynchronous param
  could differ.
- **Not supported:**
  - arrays in internal functions;
  - streams driven by an outer IV;
  - an IV that is used other than as an index;
  - i32 data arrays (the slot type is accepted, but no kernel uses one);
  - constant stores.
- **Open point (coordinator, ABI owner).** The ADI C-runtime convention
  (I7 = stack pointer, reserved M constants) is not implemented. See
  IR-SUBSET-V9.md §4. The M/I-register note there is from memory, not from a
  cleared document.
- llvm_sharc.v9.golden takes about 30 s and llvm_sharc.v9.emulator about
  19 s (Debug, in the parallel full run).

### Blockers

None. No root contract change is needed.

### Next check

- Hardware (coordinator HV items):
  - delayv on hardware with p at B + L − 1 and d = ±15 checks the wrap;
  - comb checks a backward wrap from B;
  - out-of-domain p is not for hardware (it is unsupported_state by
    contract).
- The g21k lane can independently assemble `expected/{delayv,fir8,comb,
  blockgain}.s` and compare with `expected/asm21k_words_v9.tsv`.
- Coordinator decisions:
  - I7 role under the ADI C runtime;
  - whether `Bk =` or `Ik =` is preferred for linear streams.


## Previous step: contract v0.8 emission (3614037)

- **Branch:** lab/llvm. **Base commit:** 9a722dd (main, reached with
  `git merge --ff-only main` from b9e1618; it contains G3g: lab::v8::decode
  and lab::v8::run). Final commit: see the coordinator report.
- **Written paths:** only `experimental/llvm-sharc/`. New subset rules are in
  `experimental/llvm-sharc/IR-SUBSET-V8.md`.
- **Toolchain:** unchanged (LLVM/Clang 18.1.3, GCC 13, CMake, Python 3.11). No
  new dependency, no network, no fast-math.

### Summary

sharc-kc now emits every contract v0.8 form where the IR needs it
(IR-SUBSET-V8.md):
- **Integer ops:**
  - `sub` → `Rn = Rx - Ry`;
  - `and/or/xor` → AND/OR/XOR, and `xor x, -1` → NOT;
  - `llvm.smin/smax` and the icmp+select patterns → MIN/MAX;
  - `llvm.abs` → `0 - x` then `MAX` (exact, abs(INT_MIN) = INT_MIN);
  - i64 values as (lo, hi) halves: add → `+`, `+ CI`; sub → `-`,
    `- Ry + CI - 1`; logic per half; zext, `shl/lshr 32` and trunc move
    halves.
- **Compares:** signed and equality `icmp` → `COMP(Rx, Ry)`, then `IF c JUMP`
  or a conditional PASS. i32 selects use `Rn = PASS Rx`.
- **Float ops:** `fabs` → ABS, `fneg` → `Fn = -Fx`, `minnum/maxnum` → MIN/MAX.
- **Conversions:**
  - `fptosi` → TRUNC;
  - `sitofp` → FLOAT, only with a proven range of ±2²⁴;
  - builtins `__sharc_float_q31`, `__sharc_fix_q31`, `__sharc_float`,
    `__sharc_float_by`, `__sharc_fix`, `__sharc_fix_by`, `__sharc_trunc_by`
    and `__sharc_clip`.
- **Coverage:** a single-use v0.8 compute that feeds a select becomes the
  IF-conditional compute (`IF LT F3 = -F3`). v0.8 computes fold into Type 9/11
  branches like the older computes.

Older outputs are byte-identical:
- all 17 programs (`.s`, `.tsv`, `.nolisting`, `.v7.tsv`), the 3 graph outputs,
  and gain_q31 vs `integration/kernels/gain.tsv` (llvm_sharc.g3_listing);
- `expected/asm21k_words.tsv`: the regenerated v0.7 fixture compared `same`;
- `git diff b9e1618 -- experimental/llvm-sharc/expected` shows only new files.

Two former negative cases are now accepted, because v0.8 has the forms:
`fneg` (fneg) and `clamp` (maxnum/minnum). Their files were removed, and the
same IR is now a positive golden case (`clamp_const`, `fneg_mul`).

### New kernels (original C, committed `.ll`, `.abi`, `expected/<k>.s` and `<k>.v8.tsv`)

Addresses: sync 0xC100…, params 0xC300…, state 0xC200…, code 0x9000,
ret_sync 0x8192. The word count includes the exit jump and its delay slots,
and it equals the steps of a straight-line run.

| kernel | v0.8 forms (and others) | words | input domain (restrictions are checked: the IR interpreter marks them out of domain) |
|---|---|---|---|
| `q31_pan` (1.31 in, float pan law, 1.31 out) | float_by_i32 (BY −31 and BY Ry), fix_by_f32 (BY 31 and BY Ry), sub_i32 (0 − s); load_imm scale constants, sub_f32, mul_f32 | 22 | pan ∈ (0, 1). sh such that −128 ≤ sh ≤ 127, −128 ≤ −sh ≤ 127 and 2⁻¹²⁶ ≤ \|aux·2^sh\| < 2¹²⁸ (or aux = 0). Products in the mul domain (no −0, no underflow), and FIX accepts each product · 2³¹ (\|p\| < 1 holds for pan in (0, 1) unless in = INT_MIN with pan near 1). Tested: in edges 0, ±1, INT_MAX, INT_MIN, ±2³⁰, 2²⁴−1; FIX ties (odd in, pan = 0.5); sh edges −128, 127, 128, −129, 0, ±31, −1 |
| `iclamp` (integer clamp, mask, overshoot, CLIP, select) | max_i32, min_i32, and_i32, not_i32, or_i32, sub_i32, xor_i32, clip_i32, comp_i32, pass_i32 with IF GT; abs as sub_i32 + max_i32 | 28 | every word, except CLIP with in or lim = INT_MIN, and abs(over) with over = INT_MIN (poison in IR). Tested: in edges INT_MIN, INT_MAX, 0, ±1; lo = in, hi = in, lo > hi, full range; mask 0 and ~0; lim = in, −in, 0, INT_MIN |
| `phase64` (64-bit phase accumulator in two state words, detuned second phase) | add_i32 → add_ci_i32, sub_i32 → sub_ci_i32 (the sub_ci in an exit delay slot) | 15 | every word. Tested: carry out of the low half, wrap at 2⁶⁴, borrow, zero increment, p − 1; 16 samples of state |
| `rect_limit` (rectifier, limiter, envelope) | abs_f32, min_f32 as `RTS, F13 = MIN(F15, F14)` (Type 11 with a v0.8 compute), comp_f32 + `IF LT F3 = -F3` (conditional neg_f32), max_f32; call_pc6 with PASS | 16 | in ≠ 0 (neg of +0), ceil > 0 normal, decay ∈ (0, 1), env ≥ 0. Tested: in = +0 (out of domain), ceil = \|in\| and + 1 ulp, env = \|in\| |
| `quant` (float → int quantiser) | trunc_f32 (fptosi), fix_f32, trunc_by_f32, max_i32/min_i32 clamp to ±2²⁴, float_i32 (proven sitofp), comp_i32 + `IF LE JUMP (PC, …), ELSE F0 = ABS F3` (Type 9 ELSE with a v0.8 compute) | 33 | in·steps with \|v\| < 2³¹ and **not −1 < v < 0** (TRUNC, HV-truncneg); trunc_by: −128 ≤ sh ≤ 127, \|in·2^sh\| < 2³¹, not −1 < v < 0; no exact-zero float sums (r = step). Tested: in ∈ {0.5, 1.5, 2.5, −2.5, −0.5, −1, 3, −1.5} with steps = 1 (FIX ties and TRUNC edges), knee = 0 and ±2²⁴, sh edges −128, 127, 128 |

All 22 v0.8 ops appear in decoded words. At least one v0.8 op is the compute
of a Type 9 (abs_f32 ELSE) and of a Type 11 (min_f32) word. Both are
required by llvm_sharc.v8.emulator.

### Tests (all unique CTest names)

- `llvm_sharc.v8.asm.<k>` (5): expected `.s` and `.v8.tsv`, plus the
  structural checks. The `--listing7` request must be refused (exit 3).
- `llvm_sharc.v8.emulator` (seed 21065, 2048 vectors):
  - the fixture `expected/asm21k_words_v8.tsv` (113 rows) must match the
    listing source lines;
  - every word is decoded with the **real lab::v8::decode** and must equal
    sharc-kc's v0.8 listing field by field;
  - an independent opcode check (TR Tables B-1/B-2, bits 19:12 and CU) runs
    for every v0.8 op and cop;
  - each kernel runs on the **real lab::v8::run** with I7 = 0/1 and must be
    bit-exact against the IR interpreter and native C. Stacks must be empty,
    steps must equal the lane-local executor's, and unnamed registers, the
    other buffer half, I/L and PM must be untouched;
  - an `unsupported_number` from the machine on an interpreter-in-domain
    vector is a failure.
- `llvm_sharc.golden` (seed 21065, 4096 vectors):
  - the 5 new kernels run interpreter first, then native, then the
    lane-local executor (I7 = 0/1) and the 3 option variants. A native
    excluded-builtin input on an in-domain vector fails;
  - the skipped vectors are listed per reason;
  - 64 hand-written IR cases × 4 option sets cover:
    - 6 icmp predicates × 2 operand orders in an i32 select, a float select,
      a diamond and a triangle branch;
    - 8 MIN/MAX select patterns;
    - IF-conditional AND/MAX on the true and the false side;
    - i64 with constant halves;
    - abs(INT_MIN) without poison;
    - the former fneg/clamp cases.
- `llvm_sharc.reject`: 41 cases (23 old: fneg and clamp were removed; 18
  new): sitofp_wide, uitofp, fptoui, fptosi_i64, icmp_ult (select),
  icmp_ult_br, icmp_i64, icmp_two_uses, i64_mul, shl_31, ashr, sext,
  select_i64, umin, copysign, sub_nsw, fneg_nsz, builtin_sig.

Commands:

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    ctest --test-dir build -R llvm_sharc --output-on-failure

Final run [TEST, base 9a722dd plus this commit, 2026-12-27, GCC 13 Debug, LLVM
18.1.3]: `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` gave **100%
tests passed, 0 failed out of 327**.
- 3 `module.*` tests were skipped by design.
- 32 tests are `llvm_sharc.*` (26 before, plus 5 `v8.asm` and `v8.emulator`).
- llvm_sharc.golden took 61 s and llvm_sharc.v8.emulator 1.8 s. Other lanes
  ran at the same time.

### asm21k fixture (self-generated)

- `tools/asm21k_words.sh BUILD OUT [SRC]` now writes two tables:
  - `asm21k_words.tsv` for kernels without a `.v8.tsv`; it is unchanged;
  - `asm21k_words_v8.tsv` (new, 5 kernels, 113 rows).
- The optional SRC lets a scratch probe file be assembled for syntax checks.
- It runs the route-2 build read-only, in `sharc-lab-g21k-multilib:1` with
  `--network none`.
- [OBS, 2026-12-27] asm21k accepted every v0.8 form (probe of all 22 ops,
  `IF c` forms and Type 9 with a v0.8 cop) without a21000 warnings. The
  probe words had the TR opcodes.

### Evidence

- [TEST, `llvm_sharc.v8.emulator 21065 2048`] All 113 asm21k words decode
  with lab::v8::decode to sharc-kc's listing. All 5 programs are bit-exact on
  lab::v8::run against the IR interpreter and native C, with I7 = 0/1. The
  machine raised no `unsupported_number`.
  - Runs: q31_pan 3584, iclamp 3584, phase64 4096, rect_limit 3840, quant 2548.
  - Interpreter out of domain: 256, 256, 0, 128 and 774 vectors.
- [TEST, `llvm_sharc.golden 21065 4096`] Native == interpreter == executor
  for 21 kernels, plus the 64 IR cases.
  - Skipped per reason:
    - q31_pan: fix_by 128, float_by 384 (scale edges);
    - iclamp: clip INT_MIN 512;
    - rect_limit: fneg(+0) 256;
    - quant: trunc_by 813, fptosi −1 < v < 0 327, \|v\| ≥ 2³¹ 8,
      exact-zero sum 406.
- [TEST] The native C builtins (host double arithmetic, nearbyint/trunc/
  nextafter) agree with `src/v8num.cpp` (integer arithmetic) on every
  in-domain vector. The real lab::v8 machine agrees with both.
- [DOC] Form choices cite DOMAIN_V8 §1-§5. The opcodes follow TR Tables
  B-1/B-2 (pp. B-3…B-5). Exactness arguments are in IR-SUBSET-V8.md.
- [HYP] Each restriction (fneg +0, TRUNC −1 < v < 0, CLIP INT_MIN, scale and
  range bounds) comes only from the contract domain, not from hardware
  measurements. HV-truncneg, HV-fixtie and HV-float40 remain open.

### Mutation check (scratch-only script, not committed)

Each mutant edits one line of `src/` and rebuilds. It then runs, separately:
- `llvm_sharc.golden 21065 512`;
- `llvm_sharc.v8.emulator 21065 512`;
- the text tests (asm, v7.asm, v8.asm, reject).

The file is restored in try/finally.

| mutant | golden | v8.emulator | text |
|---|---|---|---|
| C1 i64 add high half without carry | kills | kills | kills |
| C2 i64 sub high half as add_ci | kills | kills | kills |
| C3 icmp slt as LE | kills | – | – |
| C4 false-side fold without negation | kills | – | – |
| C5 MIN/MAX pattern swapped | kills | – | – |
| C6 llvm.abs with MIN | kills | kills | kills |
| C7 fix_q31 scale 30 | kills | kills | kills |
| C8 float_q31 scale -32 | kills | kills | kills |
| C9 fptosi as FIX | kills | kills | kills |
| C10 icmp branch as float COMP | kills | kills | kills |
| C11 shl 32 keeps the low half | kills | kills | kills |
| C12 i64 or | kills | kills | kills |
| C14 no IF-conditional fold | – | kills | kills |
| C15 v0.8 ops not foldable into branches | – | kills | kills |
| C16 v0.8 ops not pairing barriers | – | – | – |
| C17 i32 select copy with float PASS | kills | – | – |
| T1 text | – | kills | kills |
| L1 listing | – | kills | kills |
| L2 listing | – | kills | kills |
| S1 checker | – | – | kills |
| S2 checker | – | – | kills |
| N1 v8num | kills | kills | – |
| N2 v8num | kills | kills | – |
| C13 NOT not recognised (xor -1) | – | kills | kills |

24 mutants were run:
- 23 are killed by at least one test.
- C16 survives. It removes v0.8 ops as pairing barriers. It is equivalent:
  pairing merges only float mul/add/sub, it respects register dependences,
  and no merged instruction can land between a COMP and its IF compute, or
  between the two halves of an i64 add/sub (they are adjacent). The barrier
  is defensive.
- C13 was rerun after a first variant failed to build (unused lambda under
  -Werror). It is also semantically equivalent (`R = R XOR -1` instead of
  NOT), and it is killed by the text and v8.emulator checks.
- C3, C4, C5 and C17 change paths that only the hand-written golden IR cases
  reach. The golden test kills them.
- N1 and N2 change `src/v8num.cpp`, which both the interpreter and the
  executor use. The independent native C builtins and the real lab::v8
  machine kill them.

### Uncertainty and limits

- An i32 phi is still rejected (`int_phi`), although `pass_i32` would now
  allow integer copies. Not needed by the v0.8 kernels.
- Unsigned compares of two values are rejected. A carry condition is not in
  scope.
- The sitofp range proof is deliberately small: constants, smin/smax,
  `and` with a mask, and select.
- The IF-conditional fold applies only to v0.8 ops, so older kernels keep
  `IF c PASS` and stay byte-identical.
- An i64 add/sub can be split by the exit `JUMP (DB)`. phase64 has its
  sub_ci in a delay slot, and the real machine runs it correctly. This
  relies on branches not writing AC (DOMAIN_V8 §5).
- The golden test now takes about 61 s in Debug.

### Blockers

None. No root contract change is needed.

### Next check

- Hardware (coordinator HV items):
  - quant with v ∈ (−1, 0) decides HV-truncneg;
  - q31_pan with odd in and pan = 0.5 decides HV-fixtie;
  - phase64 checks the carry chain and AC across a delayed branch;
  - rect_limit checks a Type 11 with a v0.8 compute.
- The coordinator can write oracle rows from the table above. The g21k lane
  can assemble `expected/<k>.s` independently and compare with
  `expected/asm21k_words_v8.tsv`.

## Previous step: contract v0.4–v0.7 emission (b9e1618)

### Summary

sharc-kc now accepts restricted control flow and emits these contract forms
where the IR calls for them:

- v0.4: conditional and direct Type 8 jumps (`--abs-branches`); float
  multifunction `Fm = F3-0 * F7-4, Fa = F11-8 ± F15-12`; dual add/subtract and
  `mf_mul_addsub`.
- v0.5: PC-relative Type 8 jumps. This is the default for intra-kernel flow.
- v0.6: `CALL (PC, lbl)` / `RTS` for internal (noinline) helpers. Type 9
  `JUMP/CALL (PC, lbl), [ELSE] compute` and Type 11 `RTS, compute` are used where
  a fold is safe.
- v0.7: `LCNTR = n, DO lbl UNTIL LCE` (constant 1..65535) and `LCNTR = Rk, DO …`
  (an i32 count guarded to 1..65535). Up to six nested levels, with NOP padding
  for the e_in ≤ e_out − 3 rule. Loop bodies have no branches.

Everything else is rejected with exit status 2 and a diagnostic. FP stays
strict: no contraction, no reassociation.

The 8 original kernels emit byte-identical `.s`, `.tsv` and `.nolisting` files
(`git diff expected/` shows no change). `gain_q31` still equals
`integration/kernels/gain.tsv` (llvm_sharc.g3_listing). The 3 graph outputs are
also unchanged (llvm_sharc.graph). Each existing kernel gains a
`expected/<k>.v7.tsv`.

Every program is checked on the lab emulator: the real `lab::v7::decode` and
the real `lab::v7::run` (lab_decoder + lab_machine). The input is the asm21k
words of the committed `.s`, against the IR interpreter and native C.

### New kernels (original C, committed `.ll`, `.abi`, expected `.s` / `.v7.tsv`)

| kernel | forms used (v0.7 listing) | words | slot / input domain tested |
|---|---|---|---|
| `clip_knee` (two-slope knee, diamond) | `comp_f32`, `IF GT JUMP (PC, …)` (jump_pc), `JUMP (PC, …), F2 = F3 + F0` (jump_pc6 + add_f32), `mf_mul_add`, exit `JUMP ret_sync (DB)` | 18 (16 body + jump + 1 NOP) | in, thr, hi, lo, makeup: random normal binary32, exponent −6…6, random sign; every 4th vector has thr = in + 1 ulp |
| `clip_knee_abs` (same IR, `--abs-branches`) | `IF GT JUMP lbl` and `JUMP lbl` (Type 8 direct, v0.4) | 19 | as clip_knee |
| `comp_knee` (hard knee, triangle) | `IF LE JUMP (PC, …)` on the negated `fcmp ogt` | 12 | as clip_knee |
| `biquad` (DF-I, 4 state words) | `mf_mul_add` ×2 | 23 | b0..a2 uniform in [−0.5, 0.5); in and state normal |
| `ms_width` (mid/side) | `mf_mul_addsub`, `addsub_f32` | 11 | normal |
| `pow_n` (x·gⁿ, n an i32 param) | range guard: `add_i32`; `IF LE JUMP (PC, …), ELSE R2 = R1 + R3` (Type 9 ELSE); `IF GE JUMP (PC, …)`; `LCNTR = R1, DO … UNTIL LCE` (1-instruction body) | 13 | n: every edge 0, 1, 2, 0xFFFE, 65535, 65536, 0x10000, −1, INT_MIN, INT_MAX, 0xFFFF0001, 0x7FFF0000, then 1..40 or any 32-bit word; g ∈ 1 ± 2⁻¹³ |
| `smooth8` (8 one-pole steps) | `LCNTR = 8, DO …` (3-instruction body) | 10 | k uniform in [−1, 1); in and state normal |
| `decay_nest` (4 × (3 × mul) + add) | nested `do_lce` with 3 NOPs of nesting padding | 12 | a uniform in [−1, 1); in and b normal |
| `shaper2` (helper for two channels) | `CALL (PC, lbl), F14 = PASS F0` ×2 (call_pc6 + pass), `RTS, F15 = F13 + F14` (Type 11) | 13 | normal |

Slot addresses follow the existing manifests: sync 0xC100…, params 0xC300…,
state 0xC200…, code 0x9000, ret_sync 0x8192.

Two vector sets are outside the numeric domain and are skipped:
- clip_knee/comp_knee with x == t exactly, because x − t is an exact zero sum
  (IR-SUBSET.md §5). The test therefore uses t = x + 1 ulp.
- smooth8 vectors whose differences cancel exactly (the reported out-of-domain
  counts).

### Tests (all unique CTest names)

- `llvm_sharc.v7.asm.<k>` for the 7 new kernels, comp_knee and clip_knee_abs:
  expected `.s` and `.v7.tsv`, plus structural checks. Structural checks: one
  exit, two delay slots, labels for every `(PC, …)` target, DO ends are labels,
  registers ≤ 15.
- `llvm_sharc.asm.<k>` (8 existing): now also checks `<k>.v7.tsv`.
- `llvm_sharc.v7.emulator` (seed 21065, 1024 vectors). It checks:
  - the fixture text matches each listing source line (a staleness check);
  - each fixture word is decoded with `lab::v7::decode` and must equal
    sharc-kc's v0.7 logical instruction field by field;
  - each kernel is run with `lab::v7::run` from 0x9000 to ret_sync with I7 = 0
    and 1. Results must equal the IR interpreter and native C bit for bit;
  - stacks are empty at ret_sync, and no delay slots are pending;
  - steps equal the lane-local executor's;
  - registers the listing never names are untouched, and so are the other
    buffer half, I/L and PM;
  - every new op is covered.
  It covers all 17 programs (8 old + 9 new/variant).
- `llvm_sharc.golden` (seed 21065, 4096 vectors): native == IR interpreter ==
  lane-local executor (I7 = 0/1) for all 16 kernels. It also requires that
  `--abs-branches`, `--no-multifunction` and `--no-short-branches` compute the
  same words. A new branch test covers 12 fcmp predicates × {diamond, triangle}
  × {x,y order} × 4 option sets.
  A helper_cfg test covers an internal helper with a branch (Type 9 ELSE) and
  a counted loop ending just before its RTS, called twice. It is lane-local
  only: it is not in the asm21k fixture, so it does not run on the lab
  emulator.
- `llvm_sharc.reject`: 25 cases (13 old + 12 new). The old `loop` case now fails
  because its trip count is not guarded to 1..65535 (new message). New cases:

| case | rejection |
|---|---|
| loop_big | constant trip count 70000 > 65535 |
| loop_wide | trip count guarded only to [1, 100000] |
| loop_iv | induction variable used in the body (LCNTR not readable) |
| loop_store | store in a loop body |
| loop_branch (hand-written .ll) | conditional branch in a loop body (DOMAIN_V7 §3) |
| loop_call | call in a loop body |
| loop_deep | nesting depth 7 > 6 |
| loop_two | clang's `icmp eq iv, 0` two-pass form (not the recognised exit test) |
| recursion (hand-written .ll) | recursive internal call |
| helper_int | integer helper argument |
| int_phi (hand-written .ll) | i32 phi |
| switch | `switch` terminator |

Commands:

    cd <worktree>
    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    # lane only:
    ctest --test-dir build -R llvm_sharc --output-on-failure

Final run [TEST, base 406af78 plus this commit, 2026-12-27, GCC 13.3 Debug,
LLVM 18.1.3]: `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` gave
**100% tests passed, 0 failed out of 278** (3 `module.*` skipped by design, as
on the base).
- 26 tests are `llvm_sharc.*`; the base had 16, so 9 `v7.asm` tests and 1 `v7.emulator` test are new (268 → 278 overall).
- `llvm_sharc.golden` took 33.9 s and `llvm_sharc.v7.emulator` 2.8 s.
- The run was made while other lanes were running tests, so timings are
  approximate.

### asm21k fixture (self-generated, stated here as required)

`expected/asm21k_words.tsv` holds 185 rows: kernel, pm_addr, linked word and
instruction text, for all 17 programs. It was produced by
`tools/asm21k_words.sh` (original), which follows
`research/g21k/build/assemble_v7.sh`:
- it runs the route-2 build at
  `<projects>/sharc-lab-external/g21k/build-m32` read-only, in
  `sharc-lab-g21k-multilib:1` with `--network none`;
- the pipeline is asm21k -pp, a21000 -adsp21060, then ld21k with
  `research/g21k/fixtures/a8/a8_lab.ach` and the `a8_ret_sync` stub;
- words are read with `research/g21k/build/coff21k.py` (lab code, imported read-only).

No assembler code or other output is committed; tests never run the assembler.
- [OBS, 2026-12-27] asm21k assembled every `.s` without a21000 warnings. The
  known asm21k -pp "double free" (rc 134, output present) was tolerated, as in
  the g21k lane.
- [TEST] The fixture words of the 8 original kernels equal the g21k lane's
  `research/g21k/fixtures/a8_words.tsv`, except the relocated low 24 bits of
  `JUMP ret_sync (DB)`: that table holds object words, this one holds linked
  words. Checked by a scratch comparison.
- Regenerate after any `.s` change:
  `bash tools/asm21k_words.sh <build-m32> <fresh dir outside the checkout>`.
  Then copy the result to `expected/`. The emulator test reports stale rows.

### Evidence

- [TEST 406af78+this commit, `llvm_sharc.v7.emulator 21065 1024`, GCC 13
  Debug] 185 asm21k words decode to sharc-kc's v0.7 listing field by field. All
  17 programs give the same results as the IR interpreter and native C on the
  real v7 machine. pow_n reached 65 547 steps (n = 65535).
- [TEST, `llvm_sharc.golden 21065 4096`] Native == interpreter == lane-local
  executor for 16 kernels and 3 option variants, plus 12 × 4 × 4 branch-form
  checks.
- [TEST, scratch mutation check, not committed] 15 mutants of the new emission
  and checking paths (table in "Mutation check"). Every mutant is killed by at
  least one llvm_sharc test.
- [DOC] Form choices follow contract_v4..v7.hpp and DOMAIN_V4..V7.md:
  - ELSE only with cond ≠ TRUE;
  - no conditional branch with a parallel compute without ELSE;
  - no branch while a loop is active;
  - DO count 1..0xFFFF;
  - e_in ≤ e_out − 3;
  - ≤ 6 loops, ≤ 28 PC stack entries;
  - the multifunction register classes.
- [DOC, DOMAIN_V7 §3; HYP for hardware] One-instruction counter loops (pow_n)
  are inside the contract domain. Their hardware timing is open (HV-short).
  Falsifying experiment: run pow_n on hardware with n ∈ {1, 2, 65535}.
- [HYP] The guard lowering keeps flag reads inside D-020 (no LT/GE/LE/GT
  after AV, never AZ∧AN). This is argued in IR-SUBSET-V7.md §2 and checked by
  the emulator at all guard edges. A hardware falsifier is the same pow_n
  run.

### Mutation check (scratch-only script, not committed)

Each mutant edits one line of `src/`, rebuilds, and runs `llvm_sharc.golden`
(semantic, lane-local executor), `llvm_sharc.v7.emulator` (real decoder and
machine), and the text tests (`asm`, `v7.asm`, `reject`) separately. The file is
restored after each mutant. The emulator column for C mutants mostly reflects
the fixture staleness check, because the emitted text changes. For L mutants
(listing only) it reflects the field-by-field decode comparison.

| mutant | golden | v7.emulator | text |
|---|---|---|---|
| C1 fcmp branch not negated (triangle) | kills | kills | kills |
| C2 guard lower test LE → LT | kills | kills | kills |
| C3 guard upper bound hi+1 → hi | kills | kills | kills |
| C4 Type 9 ELSE dropped | kills | kills | kills |
| C5 nesting padding 3 → 2 | kills | kills | kills |
| C6 addsub sum/diff swapped (listing) | – | kills | kills |
| C7 multifunction bank constraint dropped | kills | kills | kills |
| L1 Type 9 RELADDR + 1 | – | kills | kills |
| L2 DO end = loop_end (not −1) | – | kills | kills |
| L3 multifunction rxa/rya swapped | – | kills | kills |
| L4 ELSE flag not listed | – | kills | kills |
| L5 Type 8 PC-relative RELADDR + 1 | not separated (run 1) | kills | kills |
| L6 do_lce_r count register wrong | not separated (run 1) | kills | kills |
| S1 checker: trip count limit + 5000 | – (run 1) | – | kills (reject) |
| S2 checker: guard range ×2 | – (run 1) | – | kills (reject) |

All 15 mutants are killed.

C1 survived the first run, because no kernel took the negated branch. That
led to adding `comp_knee` and the golden branch-form test, and C1 is now killed.

L5–S2 were not repeated in the second run. "(run 1)" marks the first run,
which counted golden and the emulator together:
- for S1/S2 neither of them killed;
- for L5/L6 the emulator killed (its decode comparison).

The second run was cut short by the incident below; C7 was then run alone.
L mutants change only the logical listing, which golden does not read.
S mutants change only the checker; their rejection cases are in reject.

### Uncertainty and limits

- The two-pass loop shape that clang -O1 produces (`icmp eq iv, 0`) is
  rejected (loop_two) rather than recognised. Other canonical exit forms
  (`icmp ult`, a decrementing iv) are rejected as well.
- `mf_mul_sub` is implemented and mapped, but no kernel emits it. The
  emulator test does not require it.
- There is no spilling. Values live across calls must avoid the helper's
  registers, otherwise the call is rejected.
- Cycle estimates for kernels with branches, loops or calls are not given
  ("cycles depend on the path and trip counts").
- The emitted header still says "Not assembled and not run on hardware". This
  keeps the 8 original files byte-identical. The `.s` files are now assembled
  by asm21k (OBS above) but have not been run on hardware.
- In the Debug build `llvm_sharc.golden` takes about 35 s (it was 9 s). Most
  of the time goes to the n ≤ 65535 pow_n runs and the option variants.

### Incident (needs coordinator attention)

At 2026-12-27 about 19:20 CET I stopped my own scratch mutation run with
`kill -INT $(pgrep -f "python3 mutate.py")`. That pattern also matched the
machine lane's v8 mutation run (scratch-only script, not committed),
which received SIGINT and stopped with KeyboardInterrupt.

That script has no try/finally, so its scratch copy
`<scratch>/machine-v8/src/machine/execute_v8.cpp`
is left with its active mutant "xor is or" applied (line 446: `v = x | y;`).
Its `mut.log` stops after "max is min".

The machine worktree file `machine/machine/execute_v8.cpp` is not affected:
it still has `v = x ^ y;`. I did not touch the other lane's files. That
lane's scratch copy needs line 446 restored before its mutation run is
repeated.

### Blockers

None. No root contract change is needed.

### Next check

- Hardware (coordinator-owned HV items): pow_n at n ∈ {1, 2, 65535} for
  HV-short and LCNTR=Rk; shaper2 for HV-call; clip_knee/comp_knee for HV-par
  (Type 9 compute timing) and conditional PC-relative jumps.
- Extend the exit-test recogniser (loop_two shape, `icmp ult`) once a
  coordinator decision covers it.
