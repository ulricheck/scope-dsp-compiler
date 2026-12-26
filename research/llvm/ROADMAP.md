# A8 — Roadmap (strategy B first)

Each step keeps the rules of this lane:

- an explicit subset entry with DOC semantics
- rejection of everything else
- golden + executor tests, with emulator tests once the lab contract has
  the forms

Estimates are HYP, in person-weeks (pw).

| # | Step | Needs | Est. |
|---|---|---|---|
| 1 | **Emulator coverage:** ask the coordinator for a contract v0.3 with float add/sub, COMP, PASS, IF-cond compute, Type 14, Type 17 and int add (REPORT.md §5). Then add mixer2, muladd, onepole, phase_* to `llvm_sharc.emulator` | machine, decoder and oracle lanes | 0.5 (A8 side) |
| 2 | **1.31 ↔ float interface:** `FIX`/`FLOAT`/`TRUNC` and scaled `FIX x BY n` (TR, g21k 21k.md:2225-2286 as a pointer) mapped from `fptosi`/`sitofp` plus constant scaling. SCOPE signals are 1.31 (D-013), so float kernels need conversion at the slot boundary. Define overflow and saturation semantics or reject them | DOC review of FIX rounding (TRUNC bit) | 1-2 |
| 3 | **Arrays and delay lines:** allow `getelementptr` on a manifest `array` slot of N words with constant offsets (`offset % 4 == 0`, word = offset/4). Then add a circular-buffer slot kind as an explicit builtin (`__sharc_circ_load/store`, Hexagon-style) with B/L handling, plus the sync-ABI question of L-register preservation | A6 ABI answer on L registers | 2-3 |
| 4 | **More ops:** `fneg`, `llvm.fabs`, `llvm.minnum`/`maxnum` (`MIN`/`MAX`, with domain rules for ±0/NaN), select of i32, `fdiv` by a power-of-two constant via `SCALB`, `and/or/xor/shl/lshr` on i32 | TR B-pages per op | 1-2 |
| 5 | **Multifunction packing:** a post-RA pass pairing independent multiply and ALU ops under the R0-3×R4-7 / R8-11±R12-15 bank rules (TR Type 2 multifunction tables), with bank-aware register allocation. Gains of 0-2 cycles on current kernels, more on filters | TR multifunction encoding review | 2 |
| 6 | **Delay-slot guard:** optionally adopt g21k's "no flag-setting op in slot 1" rule until a trace or simulator settles it; add a test kernel ending in COMP/IF | simulator or hardware trace (G5) | 0.2 |
| 7 | **Assembler integration:** when the g21k lane's `asm21k` builds, assemble `expected/*.s`, compare the words with gain.tsv, and adapt the syntax (case, comments, `ret_sync` symbol) | research/g21k lane | 0.5 |
| 8 | **Module packaging (G4):** emit relocations (type 3 for slots) and the `seg_mod`/`seg_desc` contents (syncCycles from `--stats`), feeding the G4 COFF emitter. Independent of LLVM | G4 scope decision | 2-4 |
| 9 | **Graph compiler driver:** read a patch graph (JSON), generate the graph C or IR directly, link and opt, partition by DSP (partition.py with measured cycle costs), emit one module per DSP plus cross-DSP slots. Warn on cuts inside feedback loops | steps 1, 8 | 3-4 |
| 10 | **Decision point for strategy C:** if async/control code with loops or library C is required, start an LLVM target. Reuse sharc-kc's checker, executor and tests as its conformance suite. Budget 9-12 person-months to a usable target | owner decision | — |

Assumption-dependent items (ASSUMPTIONS.md):

- **A-1** (21065L): memory map and slot address ranges; the ISA subset is
  common to the 2106x core.
- **A-2** (60 MHz): the partition budget only (`partition.py --mhz`).
- **A-4** (silicon rev per TR/UM): a delay-slot or DAG anomaly would add
  emitted-code restrictions (step 6).
- **A-8** (32-bit DM words, RND32 = 1): the exactness domain (IR-SUBSET.md §5).
