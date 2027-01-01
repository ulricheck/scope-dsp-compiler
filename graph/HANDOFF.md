# Graph lane handoff (study v0.1: graph semantics, per-module overhead, fusion v0 design)

## Round 2 (2027-01-01, after the VCV developer's reply)

- **Base:** main 3437ef0 merged into lab/graph (merge bbd7c20, clean) on top of 31b94ae.
- **Paths:** `graph/GRAPH-SEMANTICS.md` (third-party latency OBS beside the fork reading; requirements R1–R3; E11),
  `graph/FUSION-V0.md` (new, design only), `graph/tools/fusion_sketch.py` (new), `graph/CMakeLists.txt`
  (`graph.fusion.sketch`), `graph/kernels.tsv` and `graph/OVERHEAD.md` (v18/ptable packages now: 72 kernels).
- **Agreement:** the VCV developer's measurements (0 samples after the source, 2 before; a multi-output part read
  before it alternates with its neighbour, MAXMIN) agree with W1, W2 and W3 as read from the fork. Both are
  third-party or derived; Q1/Q2 stay the lab's own card checks.
- **Design choices (FUSION-V0.md §0):** offline JSON `lab.graph.v0` → one sharc-kc module through the existing
  LLVM inline path; first target repeated instances, fully unrolled (a pad loop costs about 9 cycles per channel
  against 4 unrolled, and needs two forms contract v0.17 refuses); flat `<instance>.<slot>` pads and C_EXT tables;
  one MODE1 sequence, mixed roundings refused; budget report (cycles, PM, DM, outputs) and refusals; equivalence
  with every topological load order of the unfused members (0-latency wires), not with orders that contain a
  backward wire.
- **Numbers (flow model):** mixer with N channels + sum, unrolled: 4N + 3 cycles at contract 16 (saves 42–49 %),
  4N + 6 at contract 17 (saves 53–65 %); pointer loop about 9N + 7 (HYP, worse than unfused at N = 8).
- **Measurement:** M1 (peek `_tcount`, read only) first; M2 needs the owner's OK (one write to an OS word); M3 needs
  a probe form. The VCV idle count measures nothing as proposed (the background loop is paced by wclk); a spinning
  variant works but needs phase-2 async code. Missed samples: owner's OK required, overload risk, last resort.
- **Tests:** `graph.overhead.table`, `graph.overhead.sum`, `graph.fusion.sketch`: 3/3 in a scratch copy with
  `graph` added to the root list (Debug). The root line below is unchanged.
- **Module-lane blocker from round 1 resolved:** v18/ptable packages at 3437ef0 (793f8eb).
- **`LAB_JOBS=24 bash scripts/test.sh` at bbd7c20 + this commit's graph files (graph/ not built):** 822/824 passed,
  59 skipped, 2 failed: `integration.studio_kit.t3r8.guards` and the new `integration.studio_kit.t3r9.guards`, both with
  "fork checkout . is not at the kit pin f13e583" because `LAB_SNDPULSAR_FORK_DIR` is unset (the round 1 defect; the
  t3r9 guard copies it). Not caused by this lane; the fork was not run.

## Round 1

- **Branch / base:** lab/graph at 61e9512 (v0.1.0). The final commit ID is in the report to the coordinator.
- **Paths written (only `graph/`):**
  - `graph/GRAPH-SEMANTICS.md`: proposal v0, what a graph of lab modules computes on a Pulsar II (rules N, S, W,
    I, H with evidence classes; the semantic function; equivalence E1–E10 for a fused module; limits L1–L6; open
    questions Q1–Q9, each with a card check).
  - `graph/OVERHEAD.md`: the overhead table (71 kernels), group summary, fusion estimates for 5 chains, what
    cannot be measured today and a proposed measurement method (M1–M3).
  - `graph/tools/overhead.py`: the tool (stdlib only). `graph/kernels.tsv` (kernel list), `graph/chains.tsv`
    (chains).
  - `graph/tests/test_overhead.py`, `graph/CMakeLists.txt`.
- **Nothing implemented for fusion.** No file outside `graph/` was edited; module/ and the fork were only read
  (the fork snapshot was never run or imported).

## For the coordinator: root CMake

`graph/` is not in the build until the root includes it. It needs the `lab-asm` target, so it must come after
`assembler` (and `module`, whose Python files it uses). Exact change in the root `CMakeLists.txt`, line 65:

```cmake
foreach(component IN ITEMS decoder machine oracle assembler tools/module-inspector reference-models mismatch experimental/llvm-sharc module research/g21k integration graph)
```

(equivalently, after that `endforeach()`: `add_subdirectory(graph)`). Checked in a scratch copy of this worktree
with that one edit (not in the worktree): Debug and Release, `cmake --build … --target lab-asm`, then
`ctest -R '^graph\.'`: 2/2 passed (table 5.7 s, sum 6.1 s).

## Commands

```
LAB_JOBS=24 bash scripts/test.sh                       # whole tree (graph/ not included yet, see above)
python3 -I graph/tools/overhead.py --root . --lab-asm build/assembler/lab-asm --work /tmp/ow table --check graph/OVERHEAD.md
python3 -I -B graph/tests/test_overhead.py --root . --lab-asm build/assembler/lab-asm --work /tmp/ow2
ctest --test-dir <build with graph> -R '^graph\.' --output-on-failure
```

## Results

- `graph.overhead.table`: the three generated regions of OVERHEAD.md regenerate byte for byte (71 kernels, 5 chains).
- `graph.overhead.sum`: 362 checks pass: for every kernel fixed + body = header syncCycles; header =
  max(flow bound, words) as read back from the `.dsp` by the independent reader; the worst-path walk equals
  `flow_model.model_words`; hand-derived rows for module/gain_f32 (6), v16/gain_f32 (10) and own/labmode1 (5);
  v15/modesel floor 33 (cycles.tsv); the rnd32 chain header sum 149 (= round 8 OBS, DSP 3 +149); one mutation
  (kregloop's .dsp analysed with the trip bound 254 instead of 255 disagrees with its header).
- `LAB_JOBS=24 bash scripts/test.sh` at 61e9512 (this worktree, Debug, gcc-13): **811/812 passed, 51 skipped,
  1 failed**: `integration.studio_kit.t3r8.guards`. Not caused by this lane (graph/ is not built). Minimal
  reproduction: with `LAB_SNDPULSAR_FORK_DIR` unset, `ctest -R integration.studio_kit.t3r8.guards` fails its 10
  `build.*` cases with "fork checkout . is not at the kit pin f13e583 (HEAD 61e9512…)": the empty `${_fork_tools}`
  argument (integration/CMakeLists.txt:750-754) becomes ".", the worktree itself, instead of a skip (77). The other
  fork-dependent tests skip. I did not set the variable, because the fork must not be run.

## Headline findings (flow-model cycles; HYP-C1..C5 and the usual model caveat)

- **Fixed per-module cost:** the boundary (exit jump, unfilled exit slots, L = 0 restores, the HYP-C1 entry stall)
  is 1–4 cycles, median 2, without the MODE1 sequence, and 4–7, median 6, with it (contract 17 adds the 3 MODE1
  words and in 6 of 11 kernels two NOP exit slots, and loses the entry stall). I/O (pad loads, output stores) is
  1–33, median 5. Total fixed 3–49 cycles, median 10; median share of syncCycles 31 % (83 % for gain_f32, 90 % at
  contract 17).
- **The length floor is the biggest header overhead in round 8's chain:** 67 of the 149 header cycles (both modesel
  builds), 238 over all kernels. It is a budget cost, not a time cost.
- **Fusion savings (high / low):** rnd32 chain as run (no wires) 11 / 4 of an 82-cycle flow bound (header 149 →
  139–143); att_mix 8 / 4 of 20 (the high estimate equals the flow cost of the real LLVM-fused att_mix, 12 cycles);
  fx17 (biquad → clip_knee → gain_f32, contract 17) 14 / 10 of 56; clk16 (gate_hyst → clock_div → step_seq) 8 / 4
  of 174. Plus 6 DM words per merged module.
- **Graph semantics, new from reading the fork (DOC-3P/HYP, not yet on a card):**
  - same-DSP forward wire latency 0; backward wire latency 2 with a slot;
  - a backward wire from the default local output area of a module with two or more outputs reads a
    *neighbouring* output every other sample (W3). A fused module should refuse it (E4);
  - after a disconnect an input reads 0, not its old host value (I5);
  - run order is load history, so an unload/reload reorders the chain (S1).
- **A time source exists in the OS (DOC-3P, untested):** timer 0 runs free, TCOUNT0 is zeroed at every IRQ1, and
  `ret_sync` keeps minus the longest chain time in `_tcount` (DM 0xC40D). A read-only peek (M1) shows whether it
  works; then M2 could measure real module costs and settle HYP-C5.
- **v18/ptable does not package at 61e9512** (see Blockers).

## Evidence

- TEST: the two graph tests (above); every number in OVERHEAD.md comes from the packaged `.dsp` words.
- OBS: round 7 (2 samples per hop, no tear over 32 sets), round 8 (load order = run order, 149 = Σ syncCycles,
  preflight "cycles 0 of 1020, PM free 5473, DM free 6794" from results x-20270101-172744, archive sha256
  b9080fcb…, read only), T1, T2, T2b, rounds 5 and 6 (MODE1, IMASK, inherited flags).
- DOC-3P: fork f13e583 source and docs (hashes in GRAPH-SEMANTICS.md header); the VCV developer's quantizer
  report and their 2027-01-01 reply.
- DOC: UM pp. 3-53, 11-11, 11-12 (timer), 13-1 (cycle rules via the flow model).

## Uncertainty

- Every cycle number is the flow model's. HYP-C1 (entry stall) decides 44 of the 879 fixed cycles.
- W2–W4 and W5's position independence are derived from the fork's code and docs, not observed.
- The worst-path split takes flow_model's tie rule (taken branch on ties); another equal-cost path could split the
  categories differently, with the same total.
- The chain estimates ignore dead-output elimination, scheduling across kernels and register pressure.
- The `_tcount` method rests on the fork's disassembly notes; the UM calls TCOUNTx read-only, which the OS's write
  contradicts. M1 is the test.

## Blockers / for other lanes (minimal examples)

- **Module lane: v18/ptable is refused by the writer.** `lab-asm --contract 17 --format obj
  experimental/llvm-sharc/expected/v18/module/ptable.s17 > p.json; python3 module/writer/write_kernel_module.py
  p.json experimental/llvm-sharc/tables/ptable.abi p.dsp` → "the MODE1 save word _priv + 16 is not the last word
  after the slot layout, scratch and spill words (scratch [16, 17])". sharc-kc puts the save word at 16 and the
  one-word local area (the table-index transfer word, `local 0xC3E0 1`) at 17, reached only by Type 14; the writer
  places a local area only at a Type 17 reference, so it takes 17 for scratch. chordstep and seq3 package. This is
  the kernel the param_array host-write path is for.
- **Coordinator:** the t3r8.guards skip above.

## Next checks

1. Coordinator: add `graph` to the root foreach; review GRAPH-SEMANTICS.md as a proposal (E1–E10 especially).
2. Round 9 or later, owner-run: M1 (peek DM 0xC40D, read only) on DSP 3; if it works, M2 with permission.
3. Q1/Q2 as one small kit step: forward and backward same-DSP wires, local and slot (settles W1–W4).
4. Module lane: ptable packaging; then re-run this tool to add it to the table.
