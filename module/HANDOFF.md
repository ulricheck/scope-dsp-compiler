# HANDOFF: module lane

## Sync output pairs (VCV developer: a reader before a multi-output part sees a neighbour)

- Branch `lab/module` on main `3437ef0`. Paths changed (only `module/`):
  - `writer/write_kernel_module.py`: `--output-pairs`, facts `output_pairs` and `out_pad`;
  - `writer/read_module.py`: pair layout checks;
  - `loader/upstream_harness.py`: new mode `chain SPEC WORK`, with the pin's Rack load, set_in_pad and connect;
    it prints per-DSP memory, the chain entry and exit, and per module its addresses;
  - new `kernels/kmod/kout2.{s,abi}`, `kout3.{s,abi}` and `kread.{s,abi}` (test-only, not in modules.tsv);
  - new `tests/test_outpairs.py`, `CMakeLists.txt`, `WRITER.md` s.8.5, new `OUTPUT-PAIRS.md`, this file.
- **Finding.** The layout is decided by the .dsp, through the declared nS and `_out<j>`. The driver only
  computes `5 + 2nA + k` (pulsar_modules.py:296-297). All modules in the chain share one I7 per sample (OS
  08183-08187). Output k writes `5 + k + I7`, so neighbours share a word. Slots are 2-word pairs (:743) and never
  overlap. See OUTPUT-PAIRS.md s.1.
- **Design.** `--output-pairs` gives each output its own pair. The module declares 2 nS outputs, output j is
  declared output 2j at `5 + 2j`, and each odd declared output is a never-wired `<name>_w2` pad. The default is
  off, so every existing module is byte-identical. A kernel with one output is byte-identical even with the flag.
  **Recommended:** the flag, not a contract minor, because it is packaging only. Make it the default for 2 or
  more outputs after the card check.
- **TEST** (new CTest names for g4p.sh): `module.writer.outpairs`, `module.writer.outpairs.negative`,
  `module.loader.outpairs_graph`, `module.loader.outpairs_graph_old`.
  - The graph tests ran 30 graphs of 12 samples on lab::v17 on both pins. With the default layout and the reader
    before the writer, the reader sees neighbour values on alternate samples, exactly as predicted. With pairs,
    and on the slot path, it sees its own output with delay 2. With the reader after the writer, delay 0.
    Cross-DSP, only the wired output gets a slot.
  - Hand mutation: reverting the layout to 5 + j fails all four tests.
- Build/test: `LAB_JOBS=24` with both fork dirs and LAB_SNDPULSAR_DIR set.
  - Debug: `bash scripts/test.sh` on a clean build/. 828 tests, 0 failed, 3 skipped (research.g21k.*.fixture), no
    warnings.
  - Release (gcc-13, scratch tree, `ctest --parallel 24`, run after the Debug suite): 827 passed and 1 failed,
    `integration.studio_kit.t3r9.rehearsal.sigint`. That is a kit test; nothing of it changed here. It passed when
    run on its own (144 s).
  - Its t3r8 sibling did the same in the last task. The sigint rehearsals look timing-sensitive under
    `--parallel 24`. No warnings.
- **Evidence:** DOC-3P for the OS I7 code and the driver arithmetic. TEST for the offline graphs. OBS (third
  party) for MAXMIN. HYP: that Sim2k and the SCOPE UI accept the unwritten `_w2` pads, and the card result.
- **Daemon alternative** (the developer's side, not edited; OUTPUT-PAIRS.md s.4): either `connect(slot=True)` for
  a reader before a writer with 2 or more outputs (costs a slot and a bus word), or a new `alloc_local_output`
  that gives each output a 2-word DM cell. Either would also fix factory parts such as MAXMIN.
- **Card check proposal:** OUTPUT-PAIRS.md s.6 (DSP 3 only, kout3 plus kread, runs A, B and C). Do not run yet.
- **Blockers:** none.

### Answer for the VCV developer (output layout)

- **Our writer decides it, so no daemon change is needed.**
  - The driver places declared sync output k at seg_mod `5 + 2nA + k` (pulsar_modules.py:296-297), and the code
    writes it with `DM(_out<k>, I7)`.
  - The OS sets one I7 = wclk & 1 for the whole chain in each sample (OS 08183-08187).
  - Output k therefore writes words `5 + k` and `5 + k + 1` on alternate samples, and neighbouring outputs share
    a word. A same-DSP reader that runs first reads a word the neighbour wrote in the previous sample. That is
    your MAXMIN result.
  - Sync-block slots are 2-word pairs (pulsar_modules.py:743), so readers on other DSPs or the PC are not
    affected.
- **Our fix: `write_kernel_module.py --output-pairs`.** It applies to modules with 2 or more outputs.
  - The module declares 2 nS outputs. Our output j is declared output **2j**, which owns words `5 + 2j` and
    `5 + 2j + 1`.
  - Each odd declared output is a pad named `<name>_w2`. **Never wire or share it.**
  - The facts JSON gives the pad to wire as `layout.outputs._out<j>.out_pad`.
  - A reader then sees only its own output: delay 0 after the part, 2 before it.
  - This holds across DSPs too, and no slot or bus word is spent.
  - Tested offline with your fork's own loader and connect, on lab::v17. It has not been run on the card yet;
    a DSP 3 check is planned.
  - With it, you can drop the MIX1 behind our parts' outputs. Factory parts such as MAXMIN keep the overlap.
- **For factory parts**, your daemon could do either of these:
  - call `Rack.connect(..., slot=True)` when the reader runs before a part with 2 or more outputs on the same DSP.
    It works today, but costs a sync-block slot and a bus word per output;
  - add a private 2-word cell per output, as `alloc_sync_output` does but from the DM heap.

## Host-writable param_array tables (VCV developer's proposal): EXT symbol per table

- Branch `lab/module` on main `61e9512` (v0.1.0). Paths changed (only `module/`):
  - `writer/write_kernel_module.py` (`table_symbols`, `--instance`, facts `layout.tables` / `instance`, local
    area after the MODE1 word)
  - `writer/read_module.py` (table symbols, `--abi` N, the same local-area rule)
  - `loader/reimpl_check.py` (`module_set_value`, `link_image(tables=)`, image `table_ops`)
  - `loader/link_image.py` (`--table`)
  - `loader/upstream_harness.py` (`upstream_image(tables=)` through the pin's `Rack.module_set_value`; new mode
    `tables MODULE WORK NAME N [DM_BASE...]`)
  - new `tests/test_tables.py`, new `tests/table_host.cpp`, `CMakeLists.txt`
  - `kernels/modules.tsv` (karrays pin), `WRITER.md` s.8 row, the karrays row and s.8.4, new `TABLES.md`, this file
- **Emission:**
  - One defined symbol `<instance>.<slot>` per param_array: C_EXT (2), seg_mod, value `priv_base + off`, type 0,
    no aux entry. The instance defaults to the kernel name; `--instance NAME` overrides it.
  - C identifiers joined by `.` never collide with existing names. The rule stays unique with several kernel
    instances in one (fused) module.
  - The writer refuses names that the native 8-character `strncmp` match cannot tell apart.
  - N is in the facts JSON only (`layout.tables[].n`). The pin reads no symbol field that could hold it.
  - Modules without a param_array keep their bytes. Of the pinned kmod hashes only **karrays** changes:
    `04cc872d…5fe8b8` (1366 bytes) becomes `4e89a33e…042ea1` (1394 bytes). The cause is the new symbol entry
    (18 bytes) plus `karrays.c\0` in the string table (10 bytes). Nothing else in the file moves.
- **Fix found on the way:**
  - ptable (the VCV example) was refused: "MODE1 save word _priv + 16 is not the last word". The writer took the
    Type 14 transfer word 17 for a scratch word.
  - The local area now starts after the MODE1 save word when no Type 17 points into it (IR-SUBSET-V16 s.3). The
    reader applies the same rule.
  - Earlier modules do not change. All the mode1 and local tests pass.
- **TEST** (new CTest names for g4p.sh):
  - `module.writer.tables.build`, `module.writer.tables.negative`
  - `module.loader.tables_fork`, `module.loader.tables_fork_old` (skip 77 without the fork dirs)
  - `module.loader.tables_exec`, `module.loader.tables_exec_fork` (skip 77 without the fork)
  - Results are in TABLES.md s.2-3. Mutation check by hand: shifting the model's index by one fails both
    `tables_fork` and `tables_exec`.
- Build/test: `LAB_JOBS=24` with LAB_SNDPULSAR_FORK_DIR (f13e583), LAB_SNDPULSAR_FORK_DIR_OLD (739a2a6) and
  LAB_SNDPULSAR_DIR set.
  - Debug: `bash scripts/test.sh` on a clean build/. 818 tests, 0 failed, 3 skipped (research.g21k.*.fixture), no
    warnings.
  - Release (gcc-13, scratch tree, `--parallel 24`, run at the same time as the Debug suite): 817 passed and 1
    failed, `integration.studio_kit.t3r8.rehearsal.sigint` (a kit test; nothing of it changed here). Run again on
    its own it passed, in 224 s. It is a timing-sensitive kit test under double load. No warnings.
- **Evidence:** TEST for the writer, the reader, the pin's lookup and address at two placements, and v17 versus
  host C. DOC-3P for the native replay on reload and the native `strncmp(8)`. HYP: that Sim2k accepts a `.` in
  the name (TABLES.md s.4, with a writer-only fallback).
- **Uncertainty:** the `.` character on the real loader. seq3 carries one spare private word (TABLES.md s.4).
- **Blockers:** none. **Next check:**
  - the developer's daemon command writing a table to `ptable.table` on the card;
  - then a reload, to see the native replay.

### Answer for the VCV developer

Line references are to the fork at f13e583.

1. **The symbol resolves in seg_mod.** Each param_array has a symbol `<instance>.<slot>`, for example
   `ptable.table` or `seq3.pattern`. The instance is the kernel name unless the module is written with
   `--instance`. It is a defined C_EXT symbol in seg_mod at the array's first word.
   - `module_set_value` (tools/pulsar_modules.py:911-920) finds it with `_find_sym(..., ext_only=True)`
     (:199-204). That lookup takes the first exact, case-sensitive name match with storage class 2.
   - It then checks that the section is DM and loaded, and writes `mod.base["seg_mod"] + sym.value - vaddr +
     index`.
   - Tested with the pin's own loader at two placements (seg_mod 0xC520 and 0xD601). Every index 0..N−1 landed
     exactly on `_priv + off + e`.
   - Other names are refused with `LinkError "no EXT symbol"`: `_priv`, `sync`, `input0`, wrong case, the first 8
     characters of the name, and the name with an extra character.
   - Module symbols are never linked across modules (:443-463; docs/module_loading.md:114), so the name cannot
     clash with another module's.
2. **N is in the `.json`.** Read `layout.tables[]` in the facts file: `symbol`, `slot`, `type` (f32/i32), `off`,
   `n`, `seg_mod_word`. `read_module.py FILE --abi K.abi` also reports `tables[].n`.
   - N is not in the `.dsp`. The pin reads no symbol field that could carry it: it skips aux entries
     (tools/sc_decode.py:142-153).
3. **Index semantics.** The index counts DM words. One element is one 32-bit word, and the index is not scaled.
   The value is the raw 32-bit pattern (f32 bits for an f32 table) and goes out as one plain SetValue
   (pulsar_loader.py:502-505).
   - Old and new elements can mix within one sample, as you accepted. A single word never tears.
4. **Bounds: the daemon must check.** `module_set_value` has no bounds check.
   - Index N, −1 and N + 1 are accepted and go to the neighbouring words. At index N that is kernel state
     (seq3 `rows[0]`) or the MODE1 save word (ptable). At index −1 it is an input pointer word (the address a pad
     is read from).
   - An address of 2^21 or more, or a negative one, spills into the DSP field of the SetValue header
     (pulsar_loader.py:470-480, 502-505).
   - Refuse any index outside `0 <= index < n`.
5. **Reload: write the whole table again.** The pin does not replay earlier writes. A reload uploads the file's
   seg_mod, so the table reads 0 until it is written, and `mod.base` moves.
   - The native library remembers and replays ModuleSetValue values after a load (docs/module_loading.md:207,
     :497; DOC-3P, not tested here).
   - Writing the table again after every (re)load, as you planned, is correct with either behaviour.

## async_in pads, phase 1 (owner-approved): writer, reader, loader model

- Branch `lab/module` on main `f9aec07` (contains decoder 43e76c8). The contract 17 commit was rebased onto it
  without changes; its id is now b230a72, and its section below still names its original base 3176bce. Paths changed
  (only `module/`): `writer/write_kernel_module.py`, `writer/read_module.py`, `loader/reimpl_check.py`,
  `loader/link_image.py`, `loader/upstream_harness.py`, new `kernels/kmod/kasync.{s,abi}`, new `tests/test_async.py`,
  `CMakeLists.txt`, `WRITER.md` s.8.3, `ASYNC-PADS.md` (status, OPEN-1 answered, s.6.4 as built), this file.
- **.abi syntax** (as agreed for sharc-kc): `slot <n> <name> async_in <f32|i32|midi> <addr>`. `midi` is valid only
  for async_in.
- **Writer:** pad types 0x0001 / 0x0002 / 0x000E (bounds as i32, ±1.0f, 0..0xFFFFFFFF).
  - check_site accepts only Type 14 `Rn = DM(input<i>)` for an async_in input: top 0x10, UREG column 0 (the decoder
    lane's OPEN-1 answer). It refuses Type 15/I7, the DAG1 loads, the MODE1 load and stores. Sync_in and param
    inputs stay 0xAE only.
  - facts: `inputs[*].kind`, `pad_type`. Modules without async_in keep their bytes.
- **Reader:** decides from the pad type alone. Async inputs need Type 14 Rn sites, sync inputs need 0xAE sites. With
  `--abi` the kinds and types must match.
- **Loader model:**
  - `link_image --value inputN=V` models set_in_pad: a 1-word cell and one `set` for an async pad; 2 words and
    `both` (f13e583) or two `set` (6a1f116) for a sync pad. `--loader both` runs the pin's own `Rack.set_in_pad`
    and gives identical images on both pins.
  - Images list `input_kinds` and `value_ops`.
  - `reimpl_check.async_wire_ops` models the cross-DSP export (header `0x20000000 | dst << 21 | cell`, list, export
    word `(n << 20) | list`) plus the lab's value copy into the cell at connect (Sim2k step 3; the pin sends none,
    OPEN-4).
  - `upstream_harness.py asyncwire SRC DST WORK` compares this with the pin's `Rack.connect`. SRC is a test-only
    module with one async output, built by the test in its work dir and never shipped. It checks the same-DSP
    wire (SRC.seg_mod + 5, no export), that DST's seg_sync equals link_image, and that disconnect clears the export
    word and both heaps return.
- **TEST** (new CTest names for g4p.sh): `module.writer.async`, `module.writer.async.negative`,
  `module.loader.async_exec`, `module.loader.async_value_fork`, `module.loader.async_value_fork_old`,
  `module.loader.async_wire_fork`, `module.loader.async_wire_fork_old` (fork cases skip 77 without the dirs).
  - exec: kasync at two placements on lab::v16, I7 0/1, seed 21065, 33 vectors. Each async cell is one readable
    word.
  - Mutation checks by hand: an I7 read of a cell gives bad_address at I7 = 1, and a wrong header model is reported
    by asyncwire.
- Build/test: `LAB_JOBS=24` with LAB_SNDPULSAR_FORK_DIR (f13e583), LAB_SNDPULSAR_FORK_DIR_OLD (739a2a6) and
  LAB_SNDPULSAR_DIR set, `bash scripts/test.sh` (clean build/): 797 tests, 0 failed, 3 skipped
  (research.g21k.*.fixture). Release (gcc-13, scratch tree): 797 / 0 / 3, no warnings.
- Uncertainty: no card run (ASYNC-PADS.md C1-C5). HYP-A1..A6 are still open. The value copy is a lab choice the
  daemon does not make. async_out (phase 2) has not been started.
- Next: sharc-kc emitting `async_in` (llvm lane), then a VCV MIDI kernel through this path. Card test C1/C3 on DSP 3/4
  (owner).

## Contract 17 kernels in a module: `.abi` `mode1save`, flow model Type 18 (round 8)

- Branch `lab/module`, fast-forwarded to main `3176bce`. Paths changed (only `module/`): `writer/write_kernel_module.py`,
  `writer/read_module.py`, `cycles/flow_model.py`, new `tests/test_mode1.py`, new `tests/kernel_exec_v17.cpp`,
  `CMakeLists.txt`, `WRITER.md` s.8.2, `CYCLES.md` (HYP-C5), this file.
- Request: experimental/llvm-sharc/HANDOFF.md (IR-SUBSET-V16) requests 1-2. Both minimal failing examples now pass:
  `gain_f32.abi:9: unrecognised line 'mode1save 0xC3FF'` and `word 1: instruction type (top byte 0x14) not covered`.
- **Writer:** `mode1save <addr>` with sharc-kc's refusals (duplicate, fields/number, short-word space, slot word,
  spill area, local area). The save word is the last G4-A4 scratch word (after routed-param and spill words, before
  the local area), written once by `DM(_priv + k) = MODE1` and read by `MODE1 = DM(_priv + k)`, no other access.
  A MODE1 access without the line, several MODE1 words, and a Type 18 word with no save word are refused. A kernel
  without the sequence may carry the line (no word, as sharc-kc). facts `layout.mode1save`; reader `private.mode1save`.
- **Flow model:** Type 18 BIT SET/CLR MODE1 (140b..., 142b...) and the Type 14 MODE1 load/store (107b..., 117b...)
  cost 1 cycle, no stall, not DAG writes (**HYP-C5**). Other Type 18 words are refused. The model equals
  expected/v16/cycles.tsv `sync_cycles_c17` on all 10 golden kernels.
- **TEST:** `module.writer.mode1` (the 10 golden kernels written; save word = header `mode1save k` = last scratch word;
  syncCycles = max(c17 model, words); reader; deterministic). `module.writer.mode1.negative` (12 refused and 4
  accepted `.abi` lines, 6 refused object edits plus BIT CLR accepted, a moved stress13 save word, flow-model
  forms/refusals, reader refusal). `module.loader.mode1_exec` (new runner `module_kernel_exec_v17`): each .dsp linked
  at two placements (DSP 3 0x8400/0xC700, DSP 4 0x9013/0xD601) and run on lab::v17 from MODE1 0x14FC with junk
  registers, I7 0/1, seed 21065, until 32 in-domain runs per kernel. Reference = the absolute golden text
  `expected/v16/<k>.s17` at the .abi addresses on lab::v17. Same error, steps, outputs, state, arrays, circ buffers
  and pointer; MODE1 0x14FC with nothing settling after every run, the save word holds 0x14FC, no stray DM write.
  Out-of-domain vectors (unsupported_number) give the same error in both; fir8 has the narrowest domain (32 of 152).
- Earlier outputs: unchanged (all pinned writer/kmod hashes pass). New CTest names for g4p.sh:
  `module.writer.mode1`, `module.writer.mode1.negative`, `module.loader.mode1_exec`.
- Build/test: `LAB_JOBS=24 LAB_SNDPULSAR_FORK_DIR=<fork-f13e583> LAB_SNDPULSAR_FORK_DIR_OLD=<fork-739a2a6>
  LAB_SNDPULSAR_DIR=<snd-pulsar ff06f21> bash scripts/test.sh` (clean build/): 789 tests, 0 failed, 3 skipped
  (research.g21k.*.fixture). Release (gcc-13/g++-13, scratch tree): 789 / 0 failed / 3 skipped, no warnings.
- Uncertainty: HYP-C5 (BIT SET timing); the reference is the llvm lane's absolute text, itself checked against the IR
  interpreter and C (not re-derived here). No card run.
- Next: round 8 card check of the modules; async_in phase 1 (next commit).

## Bus-full refusal (f13e583 daemon check) and the async pad design study

- Branch `lab/module`, fast-forwarded to main `8e5644b` (the requested `cfd9b0e` is not an object in the repository;
  8e5644b was main's head). Paths changed (only `module/`): `loader/reimpl_check.py`, `loader/link_image.py`,
  `loader/upstream_harness.py`, `tests/test_sync_slots.py`, `CMakeLists.txt`, `SYNC-SLOTS.md` (section "Bus full",
  DSP 5 > 31 pairs unproven), new `ASYNC-PADS.md`, this file.
- **Bus check, verified against f13e583 source** (DOC-3P): `_fresh_slots` pulsard.py:353-356, `bus_words` :358-360,
  `pc_window` :362-366, `_reuse_sync_slot` :333-351, `_take_slot_back` :378-391. The VCV formula is exact. Correction:
  Pulsar II bus_words at 32 kHz is 793; pulsard `--rate` only takes 32000/44100/48000 (:2086), so 96 kHz is
  arithmetic only. TEST also shows the take-back is tried before a block-full refusal, too.
- Model: `reimpl_check.bus_words/bus_room/slot_limit`; `link_image(..., rate=44100, pc_window=66, used=0)`;
  CLI `--rate`, `--pc-window N|stereo|bridge16|bridge64|glide`, `--used`. f13e583 only. Defaults never bind, so every
  earlier image is unchanged (all pinned hashes pass).
- Fork comparison: `upstream_harness.py bus MODULE WORK` reads pinned pulsard.py / pulsar_loader.py / pulsar_delay.py
  (sha256 in `SOURCE_PINS`), extracts via ast only the four Graph methods and three slot constants, runs them around
  the pin's `Rack(board=PULSAR2).alloc_sync_output`. 96 cases (4 rates x 4 PC windows x DSP 3/5 x used 0/100/140):
  slot counts, refusal reason (17 bus, 79 block) and addresses equal the model.
- New CTest names (for g4p.sh): `module.syncslots.bus`, `module.syncslots.fork_bus` (skips 77 without
  LAB_SNDPULSAR_FORK_DIR).
- **ASYNC-PADS.md** (proposal only, no code): phase 1 `async_in` = one-word pad with async type (0x0001/0x0002/0x000E),
  read by Type 14 `DM(input<i>)`, never I7; no seg_asyn. Key hazard HYP-A1: today's `param` is a sync pad read with I7,
  so a daemon wire from an async source (PC MIDI In) gives the export word on odd samples. Catalogue aggregates only.
- Build/test: `LAB_JOBS=24 LAB_SNDPULSAR_FORK_DIR=<fork-f13e583> LAB_SNDPULSAR_FORK_DIR_OLD=<fork-739a2a6>
  LAB_SNDPULSAR_DIR=<snd-pulsar ff06f21> bash scripts/test.sh` (clean build/): 771 tests, 0 failed, 3 skipped
  (research.g21k.*.fixture, LAB_G21K_BUILD unset). Release (g++-13, scratch tree): same, 771 / 0 failed / 3 skipped.
- Uncertainty: bus model is the daemon's estimate, never driven on a card; pc_delay tap slots enter only as a number;
  take-back/reuse not modelled for a single link. DSP 5 > 31 pairs: HYP, unproven.
- Blockers: none. Next check: coordinator rules on ASYNC-PADS.md §8 (OPEN-1 needs the decoder lane for the T14
  `input<i>` form) before any writer change; card tests C1-C5 in a future round (owner, DSP 3/4).

## IR-SUBSET-V15 local arrays: the `.abi` line `local <addr> <N>` and the module's local area

- Branch `lab/module`, fast-forwarded to main `ba667fb` (lab/llvm eb57f4d merged; from `66c69b2`). Paths changed
  (only `module/`): `writer/write_kernel_module.py`, `writer/read_module.py`, new `tests/test_local.py`, new
  `tests/kernel_exec_v16.cpp`, `CMakeLists.txt`, `WRITER.md` s.8.1, this file.
- Request: experimental/llvm-sharc/HANDOFF.md "Requests for the module lane" items 1-2. Both minimal failing
  examples now pass: `median5.abi:13: unrecognised line 'local 0xC380 8'` and the G4-A4 "referenced by Type 17"
  refusal of wavelut.
- **`local` line** (writer `parse_abi`): checks as for `spill` (one line, the U32 syntax, no wrap, no short-word
  space, no slot word, including the second word of a sync pair), plus no overlap with the spill area. **N is 1..1024,
  as IR-SUBSET-V15.md s.3 and sharc-kc say. The coordinator's brief said 1..256 (the spill limit).** With 256, a
  valid sharc-kc kernel with a larger area would be refused, so I followed the spec. Change `MAX_LOCAL` if 256 is
  wanted.
- **Local area** (writer `private_words`, WRITER.md s.8.1): it starts at the lowest `_priv` offset past the layout
  that a Type 17 references (or after the last referenced offset if none) and is N words long. Before it: G4-A4
  scratch words (unchanged rules, and no gap up to the area). Inside it: Type 14 and Type 17 (I/B only) references,
  gaps allowed. Any `_priv + k` at or past its end is refused, and a Type 17 past the layout without a `local` line is
  refused as before. Words are 0 and relocate like the other private words (`_priv` value + addend). The region is
  sized `off + N`, because words reached only through DAG registers carry no relocation: median5 8 words (header 6
  used), wavelut 17 (12 used).
- The reader (no writer code) re-reads the `local` line: the area is the last N words and starts where the rule says;
  local words only Type 14/17. facts `private.local`.
- **Existing outputs are byte-identical** (by hand, old writer from main vs this one, every
  experimental/llvm-sharc `expected/module*/` and `expected/v15/module/` text with an `.abi`): 42 identical, 1 refused
  by both (pow_n, as before), 2 refused before and written now (median5, wavelut). The pinned writer/kmod hashes
  (`module.kmod.build`, `module.writer.*`) pass.

### New tests (for scripts/g4p.sh)

- `module.writer.local`: median5 and wavelut written to .dsp; area = `.abi` N after the layout; header "Local words"
  and the index transfer word inside the area; syncCycles = max(cycles.tsv auto, words) (212, 75); reader with
  `--abi` clean; deterministic; modesel, drumsw and chordtab write without an area.
  sha256 median5 `35b4090d…`, wavelut `ed14cfbb…`.
- `module.writer.local.negative`: 15 refused `.abi` lines (syntax ×4, duplicate, N = 0 and 1025, wrap, short-word
  space ×2, slot state / sync-pair second word / param, spill overlap ×2), 4 accepted edges (N = 1024, decimal, the
  word after a sync pair, a spill area next to it), 6 refused objects (no `local` line, area too small ×2, a Type 17
  past the area, a scratch gap before the area, Type 17 into L), 2 accepted objects (exact area, lowest Type 17),
  1 reader refusal (N mismatch).
- `module.loader.local_exec`: each .dsp is linked by link_image at P0 (DSP 3, 0x8400/0xC700) and P1 (DSP 4,
  0x9013/0xD601, other pad addresses), and P0 also with both loaders when `LAB_SNDPULSAR_FORK_DIR` is set (pin
  f13e583). Then it runs on lab::v16 (new `module_kernel_exec_v16`), 40 vectors × I7 0/1 per kernel, with junk
  registers (L7 = 0) and junk local words. Results equal the C reference of kernels/<k>.c, P0 = P1 in results and
  steps, steps <= syncCycles, and no DM word outside the outputs' I7 half, the state and the local area changes. A
  mutated reference (rank & 1, one scale entry) gives 100 failures (checked by hand). The default lab::v16 MODE1 is
  used. median5 only compares floats; wavelut has no float arithmetic, so K-1 (RND32) does not matter here.

### Build and test

```
LAB_JOBS=24 LAB_SNDPULSAR_FORK_DIR=<fork at f13e583> LAB_SNDPULSAR_FORK_DIR_OLD=<fork at 739a2a6> \
  LAB_SNDPULSAR_DIR=<snd-pulsar at ff06f21> bash scripts/test.sh          # clean build/
# Release, gcc-13, scratch tree outside the worktree: the same three -D values, -DCMAKE_BUILD_TYPE=Release
```

Results (2026-12-31, all three checkouts set): Debug (`scripts/test.sh`, clean `build/`) and Release (gcc-13,
scratch tree) **742 tests, 739 pass, 0 fail, 3 skip**. The skips are `research.g21k.*.fixture` (`LAB_G21K_BUILD`
not set, as before). The three new tests pass in both trees.

### Next check

- Owner kit (DSP 3/4): median5.dsp on the card, to see Type 3 premodify and the local area in situ (llvm HANDOFF).
- Optional, not done: initialised private words (a `table` line, V15 s.2) would let constant tables stay tables.

## Round 7: driver pin moved from snd-pulsar fork 739a2a6 to f13e583

- Branch `lab/module`, fast-forwarded to main `53b056d` (from `5ca50be`). Paths changed (only `module/`):
  `loader/reimpl_check.py`, `loader/link_image.py`, `loader/upstream_harness.py`, `loader/os_stub.py` (comment),
  `tests/test_sync_slots.py`, `tests/test_kmod.py`, `tests/test_pipeline.py` (help text), `CMakeLists.txt`,
  `SYNC-SLOTS.md` (new section "Pin f13e583", earlier sections kept as recorded), `WRITER.md` s.7, this file.
- Source read (DOC-3P, read only, Python with `-I`): the fork at f13e583 and at 739a2a6, and
  `git diff 739a2a6 f13e583` (31 commits, 20 without merges). Numbers re-derived from f13e583 with file:line
  in SYNC-SLOTS.md "Pin f13e583".

### What changed in the driver, and in the lab model

| | 739a2a6 (also 6a1f116, ff06f21) | f13e583 | f13e583 source |
|---|---|---|---|
| DSP d block base | 0xC080 + 0x20·d | 0xC080 + 0x40·d | pulsar_modules.py:405, Rack :786, pulsar_boards.py:30 |
| block limit | next base / 0xC300 on DSP 5 | base + 0x40 / 0xC300 on DSP 5 | pulsar_modules.py:757-762 |
| refusal | base + 2(count+1) + 1 >= limit | tcb_room() <= 0, room = (limit − base − 2)//2 − count | :740, :753-755 |
| slot k | base + 4 + 2k | the same | :742-743 |
| capacity DSPs 0-4 / DSP 5 | 12 / 236 | **28 / 156** | arithmetic + fork tests/test_boards.py:437-447 |
| DSP 3 first slot | 0xC0E4 | **0xC144** | also OBS round 6 (0xC144…0xC154 on 57f785d) |
| set on a sync pad | two `set` ops | one `both` op | pulsar_modules.py:18, :888-903, :942-943 |

The daemon now also refuses a slot when the bus between the DSPs is full (pulsard.py:353-366). For a Pulsar
II that binds only at 96 kHz (536 words at 44.1 kHz, 481 at 48 kHz, 168 at 96 kHz against 296 block slots).
The lab models `pulsar_modules` only, not this daemon check (SYNC-SLOTS.md).

- `reimpl_check`: `SYNC_SPAN`, `DEFAULT_DRIVER = "f13e583"`, `PIN_DRIVER`. `tcb_base`, `tcb_limit`,
  `sync_slot_capacity` and `link_image` take `driver=`. Each model has its own refusal test, cited.
- `link_image.py --driver f13e583|739a2a6`. **The default is now f13e583**: a module linked with the default
  `--shared-outputs all` gets its slots at 0xC080 + 0x40·d + 4 + 2k. With `--loader upstream|both` the model
  follows the checkout's pin. A conflicting `--driver` is exit 2. The old model: `--driver 739a2a6`.
- `upstream_harness`: new pin `f13e583` (pulsar_modules.py `cc1a725e…`, pulsar_boards.py `7e6381ef…`,
  sc_decode/sharc_dis unchanged). `upstream_image` builds the bare `PlutoDsp` with `sync_span=PULSAR2.sync_span`
  for that pin (as `Rack` does) and checks that the value is 0x40. `rack` checks the six bases, the DSP 3 limit,
  `tcb_room()` after boot and the `set` ops on sync pads (one `both` at f13e583, one `(2nd half)` set at 6a1f116).
  The op shape `both(...)` is accepted for pin f13e583 only. `link` mode (`check --connect`, bare PlutoDsp on
  DSP 1) is unchanged: a bare PlutoDsp keeps 0x20 in f13e583 too (pulsar_modules.py:388).

### Tests

- `*_fork` tests now require pin **f13e583** at `LAB_SNDPULSAR_FORK_DIR`. Same names: `module.loader.upstream_fork`,
  `module.noop.upstream_fork`, `module.loader.rack_fork`, `module.noop.rack_fork`, `module.kmod.upstream_fork`,
  `module.kmod.link_fork`, `module.kmod.rack_fork`, `module.kmod.mode1_link3_fork`, `module.syncslots.fork`.
- `module.syncslots.{capacity,full,local,shared,dsp5,cli}` now test the f13e583 model (28 / 156).
  `module.kmod.mode1_decode` / `mode1_exec` link labmode1 with the default model (slot 0xC144).
- **New tests (for scripts/g4p.sh):**
  - `module.syncslots.driver739`: every syncslots case under the 739a2a6 model (12 / 236, 0xC0E4).
  - `module.kmod.mode1_decode.driver739`: labmode1 as in the T2b kit (slot 0xC0E4).
  - Against 739a2a6 (pin 6a1f116, `LAB_SNDPULSAR_FORK_DIR_OLD`, skip 77 without it):
    `module.loader.upstream_fork_old`, `module.noop.upstream_fork_old`, `module.loader.rack_fork_old`,
    `module.noop.rack_fork_old`, `module.kmod.upstream_fork_old`, `module.kmod.link_fork_old`,
    `module.kmod.rack_fork_old`, `module.kmod.mode1_link3_fork_old`, `module.syncslots.fork_old`.
- No test renamed or removed.

### Build and test

```
LAB_JOBS=24 LAB_SNDPULSAR_FORK_DIR=<fork at f13e583> LAB_SNDPULSAR_FORK_DIR_OLD=<fork at 739a2a6> \
  LAB_SNDPULSAR_DIR=<snd-pulsar at ff06f21> bash scripts/test.sh          # clean build/
# Release, gcc-13, scratch tree outside the worktree: the same three -D values, -DCMAKE_BUILD_TYPE=Release
```

Results (2026-12-31, both trees, all three checkouts set):
- Debug (`scripts/test.sh`, clean `build/`) and Release (gcc-13, scratch tree): 725 tests, 708 pass, 3 skip
  (`research.g21k.*.fixture`, `LAB_G21K_BUILD` unset, as before), **14 fail: every `integration.studio_kit.*`
  rehearsal/guards test**, all with "fork checkout … is not at the kit pin 739a2a6" from build_kit.py. That is
  root item 3 below, not this lane. With `LAB_SNDPULSAR_FORK_DIR` at 739a2a6 the same 14 pass on this commit.
- All 26 module fork / syncslots / driver739 tests pass, none skipped. `*_fork` ran at pin f13e583 with the
  0x40 model, and `*_fork_old` at 6a1f116 with the 0x20 model (checked in the reports: `"pin"`, `"driver"`,
  "sync-block model").
- Before this change, every module `*_fork` test skipped (77) at f13e583: it required pin 6a1f116.

### Root changes the coordinator must make (not done here)

1. **scripts/g4p.sh**: `LAB_SNDPULSAR_FORK_DIR` default to the f13e583 checkout; export
   `LAB_SNDPULSAR_FORK_DIR_OLD` (default `$EXT/studio/fork-739a2a6`, checked like the others) and add the 11
   new tests above to the required list. The gate fails on a skipped required test, so without
   `LAB_SNDPULSAR_FORK_DIR_OLD` the `*_fork_old` tests must stay off the list.
2. **CMake cache**: `LAB_SNDPULSAR_FORK_DIR` and `LAB_SNDPULSAR_FORK_DIR_OLD` are read from the environment
   only at the first configure (`CACHE PATH`). An existing build tree keeps its old value. Use clean trees, as
   g4p does.
3. **integration/** shares `LAB_SNDPULSAR_FORK_DIR` (integration/CMakeLists.txt:357). With it at f13e583, all
   14 `integration.studio_kit.*` rehearsal/guards tests **fail** (not skip). `build_kit.py` refuses the checkout:
   "fork checkout … is not at the kit pin 739a2a6" (`FORK_COMMIT`, build_kit.py:80). This does not depend on this
   commit. With the 739a2a6 checkout the same 14 pass on this commit (checked). Options: move `FORK_COMMIT` to
   f13e583 for round 7, and feed the rounds ≤ 6 kits from `LAB_SNDPULSAR_FORK_DIR_OLD`.
4. **Kit link calls** (`integration/studio_kit/v11run.py`, `mock_pulsard.py`, `integration/g4_exec.py`) call
   `link_image.py` without `--driver`. From this commit they get the f13e583 slots (DSP 3: 0xC144 + 2k), which is
   what the card's loader did in round 6 and does at f13e583. To rebuild a kit of rounds ≤ 6 exactly as
   recorded, pass `--driver 739a2a6`. `README_T3R7.md` "the 32 words of DSP 3's sync block at 0xC080 + 0x20·3"
   becomes 0xC140, 64 words (block span 0x40) under f13e583.
5. Docs outside module/ that cite "12 per DSP" or 739a2a6 as the module pin (STATUS.md, DECISIONS.md D-048,
   HARDWARE-VALIDATION.md) are history; add a note that the round 7 pin gives 28 / 156.

### Uncertainty, next check

- DSP 5's block may hold 156 pairs, but the fork's own test exempts the last DSP from the five-bit length of a
  bus header (tests/test_boards.py:446) [L]. Matters only above 31 cross-DSP outputs from DSP 5.
- The fork's prose is still loose (docs/module_loading.md:545 "≈13", pulsard.py:1329 "past 11"). The code wins.
- Next check (owner, card): in round 7's xdsp step, the recorded slot addresses of t7_cnt should be 0xC144 and
  0xC146, and the loader's sysmsg 0xB for DSP 3 should carry base 0xC140 and count 5 (two slots).

## D-050: the `.abi` line `spill <addr> <N>` (IR-SUBSET-V13 register spilling)

- Branch `lab/module`, fast-forwarded to main `2872d21` (from `87df506`). Paths changed (only
  `module/`): `writer/write_kernel_module.py`, new `tests/test_spill.py`, `CMakeLists.txt`, this file.
- **Fix** (`parse_abi`): `spill <addr> <N>` is checked by the rule of experimental/llvm-sharc/IR-SUBSET-V13.md
  s.2 and then ignored, as `code_base`/`ret_sync` are. Refused (exit 1, `<file>:<line>:`, V13 s.2 wording,
  nothing written): not exactly two numbers (decimal or `0x` hex, <= 0xFFFFFFFF; `-1`, `1.5`, `0b11`, `0xC38G`
  are bad), N outside 1..256, a second spill line, an area that wraps past 0xFFFFFFFF, touches
  0x10000-0x1FFFF, or overlaps a slot word (both words of a sync pair, array/buffer words, a circ pointer word;
  the message names the slot). Slot addresses are only parsed when a spill line is present, so no existing
  `.abi` is read differently. The scratch-word "never written/read" message now names spill words too.
- **Why ignoring is right (checked, not assumed):** in `--module` mode sharc-kc puts spill word w at
  `_priv + (slot layout + scratch) + w` (V13 s.4), Type 14 only. The existing G4-A4 `scratch_words()` sees these
  as scratch words (contiguous after the layout, each Type 14 written and read) and sizes `_priv` by them; the
  spill `addr` is meaningless in a module. `module.writer.spill` proves for each V13 kernel:

  | kernel | private words (slot + spill) | header `spill off n` | syncCycles (= cycles.tsv) | .dsp bytes |
  |---|---|---|---|---|
  | shift16 | 27 = 17 + 10 | 17 10 | 262 | 6640 |
  | arp8 | 23 = 14 + 9 | 14 9 | 326 | 5688 |
  | chord4 | 10 = 2 + 8 | 2 8 | 210 | 7592 |
  | stress13 | 8 = 2 + 6 | 2 6 | 392 | 6082 |

  Checked against `expected/module_v13/<k>.s`: `Module: pads, outputs, private words`, every `_priv + off` slot
  line, the `spill off n` line (= writer scratch words `off..off+n-1` right after `slot_words`), every
  `T14 spill store/reload (spill word w)` comment at `_priv + off + w` (147 sites = header counts), all n words
  used; syncCycles = `cycles.tsv` and = max(model, words); the independent reader (with the `.abi`) is clean and
  agrees; output deterministic; the image is byte-identical with the spill line removed.
- **Tests:** `module.writer.spill`, `module.writer.spill.negative` (26 arp8 spill lines, 6 accepted incl.
  N = 1/256, decimal, 0xFFFFFFF0+16, 0xFFE0+32, first free word after a sync pair; 20 refused; plus circ
  pointer/buffer overlap on a synthetic `.abi`). Python runs with `-I`.
- **No image changed:** writer/kmod golden and pin tests pass (`module.kmod.build` pins, `module.writer.*`).
  By hand: main's writer vs this one on all 35 `modules.tsv` kernels and all 36 llvm `expected/module{,_v11,_v12}`
  kernels with an `.abi`: 70 byte-identical, 1 (pow_n, no trip bound given by hand) refused identically.

### Build and test

```
git merge --ff-only main
LAB_JOBS=24 bash scripts/test.sh          # GCC 13 (scripts/test.sh default), Debug
build/assembler/lab-asm --format obj experimental/llvm-sharc/expected/module_v13/arp8.s > arp8.obj.json
python3 -I -B module/writer/write_kernel_module.py arp8.obj.json experimental/llvm-sharc/abi/arp8.abi arp8.dsp
```

Results (TEST, 2026-12-30, GCC 13): **672/672 pass** (0 failed, 28 skipped: upstream/fork/studio checkouts
absent, as before), 0 compiler warnings; both new tests pass.

### Evidence, uncertainty, next check

- Evidence: TEST (above); layout rule DOC (IR-SUBSET-V13.md s.2/s.4, MODULE-PACKAGING.md G4-A4).
- Uncertainty: none of the V13 modules has run on a card or in the loaders' link/rack cases (they are not in
  `modules.tsv`, whose build case expects `scratch <param>` header lines for every scratch word). Spill words
  are zero-initialised like scratch words, which V13 s.2 allows (no initial value needed).
- Blockers: none.
- Next check: add the V13 kernels to `modules.tsv` (teach `t_build` that header `spill` words are scratch
  words) so they join `module.kmod.{link,rack,reimpl}`; then a dry-run load of the four on the vos8 loader.

## D-048: cross-DSP sync-output slots ("sync block full" with 17 sync outputs)

- Branch `lab/module`, fast-forwarded to main `7c394c9` (from `12df7b2`). Paths changed (only `module/`):
  new `SYNC-SLOTS.md`, new `tests/test_sync_slots.py`, `loader/reimpl_check.py`, `loader/link_image.py`,
  `loader/upstream_harness.py`, `CMakeLists.txt`, this file.
- **Answer** (SYNC-SLOTS.md): our `link_image` gave every sync output a slot. The driver (fork 739a2a6 =
  pin 6a1f116 `pulsar_modules.py` :797-835) allocates one only for an output read on another DSP or by the
  PC. Other outputs keep their own seg_mod word. Constants, 2-word slots, boot count 3 and the limit were
  read correctly: the fork holds **12** cross-DSP sync outputs per DSP on DSPs 0-4 and **236** on DSP 5
  (DOC-3P + TEST). The fork really refuses a 13th: it does not implement moving neighbour blocks. The
  original SCOPE software does move them (DOC-3P [C]; board-wide capacity of about 299 slots is HYP-S1).
  Catalogue `sync` = pad type bit 0xC000, not a slot request (OBS-cat aggregates only).
- **Fix**: `link_image(shared=...)` / `link_image.py --shared-outputs all|none|J,K,..` (both loaders;
  harness `kmod --shared-outputs`). The default `all` is unchanged (worst case), so all existing images are
  identical. The refusal message now names the count and the capacity.
- **Tests**: `module.syncslots.{capacity,full,local,shared,dsp5,cli}` (synthetic 4/17/64/236/237-output
  modules) and `module.syncslots.fork` (skip 77 without `LAB_SNDPULSAR_FORK_DIR`; passed by hand against
  `studio/fork` 6a1f116).
- **For the coordinator**: integration kit callers (`integration/studio_kit/v11run.py`, `mock_pulsard.py`,
  `integration/g4_exec.py`) use the default `all`. They should pass the outputs the plan wires across
  DSPs. `scripts/g4p.sh` could add the `module.syncslots.*` names.
- **Uncertainty / next check**: nothing has been run on a card. A silent plan (so17 on DSP 3, 12 then 13
  wires to DSP 4, read-only DM read of 0xC0E0..0xC0FF) is in SYNC-SLOTS.md, and needs owner approval.
  `tcb_limit` is valid for Pulsar II only (last DSP 5).

## T3 round 3: flow cycle model for the probe-only forms P1-P5 (D-040)

- Branch `lab/module`, fast-forwarded to coord/t3r3 `9a2e675` (from `e58b384`). Paths changed (only `module/`):
  `cycles/flow_model.py`, `writer/write_kernel_module.py` (`--trip` help text only), new
  `tests/test_probeext_cycles.py`, `CMakeLists.txt`, `CYCLES.md` (§5 refusal list, new §6), this file.
- **Model changes** (CYCLES.md §6; manuals read with pdftotext into a scratch dir, pages cited only):
  - P3 `MODIFY (Ia, Mb)` (Type 7, top 0x04): 1 cycle; DAG use (UM pp. 4-16, 13-4: "modify instructions", DOC) and
    DAG write (**HYP-C3**, conservative; the UM names only DAG register loads). Only the probe form is accepted
    (DAG1, COND TRUE, compute 0, blank bits 0); anything else in Type 7 is refused.
  - P5 `DO <label> UNTIL c` (Type 13, top 0x0E; TERM EQ NE LT GE LE GT only, blank bits 0): needs a caller pass
    bound N (`trips` / `--trip WORD=N`, **HYP-C2** as for `LCNTR = ureg`), refused without one, with N < 1 or with a
    bound on a word that is no such loop. Cost 1 + N x worst pass (worst case over 1..N, monotone in n); no exit
    overhead for >= 3-word loops (UM pp. 3-25/3-26, Tables 3-9/3-10, DOC); +2 for 1- and 2-word condition loops for
    every N (**HYP-C4**, the counter-loop maximum; UM p. 3-30 gives the extra passes but no exit cycle count). An
    outer condition loop must end >= 2 words after an inner loop (UM p. 3-30), else refused.
  - P4: conditional Type 3 costs 1 on both outcomes (unchanged); **fix:** a Type 3 load into I/M/L/B now counts as a
    DAG write (UM p. 4-16). No existing kernel has one (all pinned syncCycles unchanged).
  - P1 (ASTAT/STKY/CURLCNTR/LCNTR stores, Types 14/15) and P2 (`IF c JUMP (PC, n), compute`, Type 9) were already
    classified correctly: 1 cycle, read latency 0 (UM Tables 3-2/3-3), no DAG write; the conditional jump takes the
    max of taken (+2) and not taken. Now covered by tests.
- **Tests** (new CTest names `module.cycles.probeext.{modify,forms,dot,reject,mutation}`, lab-asm `--probe-ext`,
  hand-counted; values in CYCLES.md §6). `mutation` rebuilds the model with 8 wrong rules (MODIFY not a write / not a
  use / costing 2, condition loop counted once, no short overhead, conditional jump taken path only, non-delayed jump
  without +2, Type 3 DAG load not a write); each breaks at least one hand count.
- **Real targets** (coord/t3r3 `e2fc00e` sources via `git show` into scratch, not edited; writer syncCycles):
  t3_lcnt **72** (`--trip 25=3`), t3_modw **33**, t3_dot **55** (`--trip 20=8`), t3_dote1 **55** (`20=8`), t3_dot4
  **63** (`20=8`), t3_dag7 **15**. On the base `9a2e675` sources: t3_cb7 22, t3_modw 33, t3_lcnt 61 (`19=3`),
  t3_dot 32 (`10=4`); all 13 base modules built.

### Build and test

```
git merge --ff-only 9a2e675
LAB_JOBS=4 bash scripts/test.sh
build/assembler/lab-asm --probe-ext --format obj T.s > T.obj.json
python3 -I -B module/writer/write_kernel_module.py T.obj.json T.abi T.dsp [--trip WORD=N]
```

Results (TEST, 2026-12-29, GCC 13, Python 3.12): `scripts/test.sh` (Debug): **555/556 pass**, the 5 new
`module.cycles.probeext.*` pass, every existing `module.*` test passes or skips as before, 0 compiler warnings.
**1 failure, not in module/:** `assembler.probeext.normal` (assembler lane test) fails at the base `9a2e675`: it
assembles every tree source with and without `--probe-ext` and requires identical output, but the coordinator's
t3r3 probe sources (t3_alufl, t3_btfl, t3_cb7, ...) need `--probe-ext`. Unrelated to this change (no file outside
module/ touched); for the coordinator / assembler lane (exclude t3r3 sources or the probe-ext kits from that scan).

### Evidence and uncertainty

| item | class | if wrong |
|---|---|---|
| MODIFY 1 cycle, DAG use | DOC (UM pp. 13-1, 4-16, 13-4) | — |
| MODIFY counted as DAG write | HYP-C3 (conservative) | over-declares 1 cycle per MODIFY -> DAG use pair (t3_lcnt: 3, t3_modw: 1) |
| condition loop 1 + N x pass, no exit overhead for >= 3 words | DOC (UM pp. 3-25/3-26) | — |
| N (passes, incl. the short-loop extra passes of UM p. 3-30) | HYP-C2, caller bound | under-declares if the probe runs more passes than the bound |
| +2 for 1-/2-word condition loops | HYP-C4 (upper bound) | at most 2 cycles high; no current probe has a short condition loop |
| P1 reads 1 cycle | DOC (read latency 0, UM Tables 3-2/3-3) | — |
| syncCycles of the real targets | TEST (this model) | hardware not measured |

### Blockers

None for this task. `assembler.probeext.normal` fails in the tree (see above), outside module/.

### Next checks

1. Coordinator: pass `--trip 25=3` (t3_lcnt) and `--trip 20=8` (t3_dot, t3_dote1, t3_dot4) in build_kit for the
   probe-ext rows, or record those bounds in the kit list; expected syncCycles as above.
2. A card measurement of a MODIFY -> DAG-use pair would settle HYP-C3.

---

## T2b MODE1 read-back module `labmode1` (D-033, DOMAIN_V11 §6 HV-mode1bits; prepared, not run)

- Branch `lab/module`, base main `a1af824`. Paths changed (only `module/`): new `kernels/labmode1.{s,abi}`,
  `kernels/modules.tsv` (+1 row), new `tests/kernel_exec_v11.cpp`, `tests/test_kmod.py` (cases `mode1_decode`,
  `mode1_exec`, `mode1_link3`), `loader/upstream_harness.py` (kmod report: `placed` = ops and unload ops of the
  requested placement/DSP, additive), `CMakeLists.txt`, WRITER.md §8, CYCLES.md §5, this file.
- **Source** `kernels/labmode1.s` (path as asked; the other own sources are in `kernels/kmod/`):
  `DM(_out0, I7) = MODE1; JUMP ret_sync (DB); NOP; NOP;`. lab-asm word 0 `af7b00000000` (Type 15, G = DM, I7,
  D = write, UREG 0x7B) with a type-3 relocation against `_out0`, addend 0; exit type 2 at word 1.
  `.abi`: `slot 0 mode1 sync_out i32 0xC104`. No inputs, params or private words.
- **List:** a row in `modules.tsv` (pin = sha256). Chosen because rows need no oracle rows: `integration/g4_exec.py`
  skips every source not under `experimental/` ("own test sources have no oracle"), and studio_kit's build_kit
  only reads its own T2 list. The `.abi` kind coverage check is unchanged (sync_out is already covered).
- **Module:** `lab_labmode1`, **823 bytes**, sha256 `ed85a348f8da3ed8f9666df1985088f9f3981f79d16bf0968054f4ebacc34ad4`
  (pinned, deterministic). **syncCycles 5** (flow model: 4 words, all 1 cycle, + entry margin HYP-C1; no DAG write,
  so no stall). **PM 4 words** (seg_sync), **DM 7 words** (seg_mod: header 5 + 1 output + 1 spare, nIn 0, private 0).
  seg_desc 9 words, seg_name 87. Writer, reader (`--abi`), inspector, reimplementation: clean. The writer and the
  reader already accept any Type 15 DM write via I7 at an `_out<j>` site (top 0xAF), so they needed no change.
- **Loaders on DSP 3** (synthetic OS stub; first fit PM 0x8200, DM 0xC520). `link_image --dsp 3 --loader both`
  agrees for both pins and the images are identical (after dropping `pin`/`upstream`): seg_sync
  `af7b0000c0e4 063e04008192 000000000000 000000000000`, `_out0` → slot **0xC0E4**, exit site 0x8201. Dry-link
  ops (harness `kmod --dsp 3`, `placed`), identical for ff06f21 and 6a1f116:
  ```
  DSP3 UploadData 0xC520    7 words  lab_labmode1:seg_mod
  DSP3 UploadCode 0x8200    4 instr  lab_labmode1:seg_sync
  DSP3 patch 0x8201 := 0x8192  lab_labmode1: chain exit -> ret_sync
  DSP3 SetValue   0xC406 = 0x00008200  _firstsync -> lab_labmode1
  connect: DSP3 sysmsg 0xb a=0x4 b=0xC0E0  sync block: 4 words at 0xc0e0 (sys_syncmsghead)
           DSP3 patch 0x8200 := 0xC0E4  lab_labmode1: sync out 0 -> slot 0xc0e4
  unload:  DSP3 SetValue   0xC406 = 0x00008192  _firstsync -> ret_sync
  ```
  **Rack DSP 3** (fork, `rack` mode): the same load ops; `share_sync_output(mod, 0)` gives the same sysmsg and
  patch to 0xC0E4; unload restores `_firstsync` and both heaps (pm 0x8200+0x1600 free, dm 0xC520+0x1AE0 free),
  `placed_syms` empty. Also covered by `module.kmod.{upstream,link,rack}{,_fork}` (labmode1 is a row).
  As before: on the card the slot comes from pulsard's pool, not from `0xC0E0 + 4 + 2j`; read it from the ops.
- **Execution check (lab::v11):** not run. The machine lane's v0.11 is not in the tree (no `machine/execute_v11.cpp`;
  `lab::v11::step/run` are undefined), and the integration v11 probe does not exist. Prepared instead:
  - `module_kernel_exec_v11 decode` (runs now, `module.kmod.mode1_decode`): `lab::v11::decode` of the linked words:
    word 0 = `mode1_store` ireg 7, imm 0xC0E4, every other field default; `lab::v10::decode` = `unsupported` for it;
    word 1 = `jump 0x8192` delayed, cond always; words 2-3 = `nop`. Mutations (data-register store, wrong slot, D = 0)
    each fail it.
  - `module_kernel_exec_v11 run` (`module.kmod.mode1_exec`, **skips 77** until `machine/execute_v11.cpp` exists; CMake
    then links lab_machine and defines `LAB_MODULE_HAVE_V11_MACHINE`): for M ∈ {0x00000000, 0x00010000, 0x00001800,
    0x00011C84} and I7 = 0, 1: `run(pc 0x8200, stop 0x8192)` must be ok in 4 steps, DM[0xC0E4 + I7] = M, the other
    half keeps its sentinel, mode1 and every other field unchanged; then MODE1 with each required-0 bit (0x1, 0x2,
    0x2000, 0x8000, and 0xA003), alone and with 0x00011C84, must give `unsupported_state`, 0 steps, machine
    unchanged. The run code is compiled now (object library `module_kernel_exec_v11_run_obj`, -Werror) and its
    logic was checked against a scratch stand-in for lab::v11::run (3 ops only, not committed): all 18 checks pass,
    and a wrong slot fails 8. **Coordinator:** run `module.kmod.mode1_exec` once the machine lane merges v0.11
    (or the same against the v11 probe).

### Build and test (T2b)

```
LAB_JOBS=4 bash scripts/test.sh
LAB_SNDPULSAR_DIR=<projects>/sharc-lab-external/module/snd-pulsar \
LAB_SNDPULSAR_FORK_DIR=<projects>/sharc-lab-external/studio/fork \
  CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-rel-mode1 -DCMAKE_BUILD_TYPE=Release
cmake --build build-rel-mode1 --parallel 4 && ctest --test-dir build-rel-mode1 --parallel 4
python3 -I -B module/loader/link_image.py labmode1.dsp --dsp 3 --loader both --sndpulsar $FORK --pin 6a1f116 --abi module/kernels/labmode1.abi
python3 -I -B module/loader/upstream_harness.py --sndpulsar=$FORK --pin=6a1f116 rack labmode1.dsp WORK
```

Results (TEST, 2026-12-28, GCC 13, Python 3.12):
- `scripts/test.sh` (Debug, no checkout): **485/485 pass**, 17 skipped (the 4 ff06f21 upstream tests, the 7 `_fork`
  tests, `module.kmod.mode1_link3{,_fork}`, `module.kmod.mode1_exec`, the 3 studio_kit rehearsals), 0 compiler warnings.
- Release `build-rel-mode1` with both `LAB_SNDPULSAR_DIR` and `LAB_SNDPULSAR_FORK_DIR`: **485/485 pass, 1 skipped**
  (`module.kmod.mode1_exec`, no lab::v11 machine), 0 compiler warnings (481 at base + the 4 new names).
- New CTest names: `module.kmod.mode1_decode`, `.mode1_exec`, `.mode1_link3`, `.mode1_link3_fork`. Every existing
  `.dsp` is unchanged (pinned tests pass). No `__pycache__` written into either checkout (harness `-B`, checked).

### Evidence and uncertainty (T2b)

| item | class | if wrong |
|---|---|---|
| word `af7b00000000` = DM(_out0, I7) = MODE1 | TEST (lab-asm, lab::v11::decode agree); asm21k OBS agreement is the g21k lane's (f179cf8) | stop: the module stores another register |
| packaging, relocation, DSP 3 ops | TEST, both pins, synthetic OS stub | real puls2os3.21k placement differs (T0 showed PM 0x80ff / DM 0xc576); relocation rule does not |
| syncCycles 5 | DOC (1 cycle per word) + HYP-C1 entry margin + HYP (MODE1 read adds no stall) | at most 1 cycle more |
| read-back = MODE1 at sync time, both halves | interface (DOMAIN_V11 §4) + test prepared, **not executed** (no lab::v11 machine) | the coordinator's run decides |
| what the card stores | not known: HYP-R1 predicts RND32 = 0, TRUNC = ALUSAT = BR0 = BR8 = 0 | a required-0 bit read back as 1 means lab::v11 cannot model that DSP state |

### Blockers

- lab::v11 machine (machine lane) for the execution check. Everything else is done.

### Next checks

1. Coordinator: `ctest -R module.kmod.mode1_exec` after the v0.11 machine merge (must pass, not skip).
2. Kit: take labmode1's slot from the installed ops on DSP 3; expected read-back is one word, the same in both
   halves, with MODE1 bits 0, 1, 13, 15 = 0 and bit 16 (RND32) = 0 under HYP-R1. Running T2b needs the owner's go-ahead.

---

## Fork pin: upstream harness against the studio driver (D-032; snd-pulsar fork, integration 6a1f116)

- Branch `lab/module`, base main `bd5939d`. Paths changed (only `module/`): `loader/upstream_harness.py`,
  `loader/link_image.py`, `tests/test_kmod.py`, `tests/test_pipeline.py`, `CMakeLists.txt`, WRITER.md §7, this file.
- **Second pin.** `upstream_harness.PINS` holds one sha256 set per upstream: `ff06f21` (pulsar_modules, sc_decode,
  sharc_dis) and `6a1f116` (pulsar_modules `b9cbbd05…`, new pulsar_boards `ef8dd1e7…`, sc_decode and sharc_dis
  byte-identical to ff06f21). The pin is detected from the hashes; `--pin=NAME` (harness), `--pin NAME`
  (link_image) or `LAB_SNDPULSAR_PIN` require one; a mismatch is exit 77 with the differing files named. Reports
  carry `"pin"` and the upstream label. pulsar_boards imports only `os`; no other new upstream import.
- **Same safety, tightened.** Same audit hook (socket, subprocess, ctypes, mmap, /dev /sys /proc /run) and the same
  `descramble`/`keystream_byte` replacement and plain-0x521c `sc_decode.load`. New: a second audit hook refuses
  opening any file in the checkout's `tools/` that is not in the active pin set (blocks lazy imports such as
  `pulsar_modules -> pulsar_loader`; checked: `import pulsar_loader` raises), and any file in a subdirectory
  (`__pycache__`); `sys.dont_write_bytecode` + a non-existent `sys.pycache_prefix`, so no bytecode is read from or
  written into the checkout; after import, every module loaded from `tools/` must be pinned.
- **New harness mode `rack`** (fork only, 77 on ff06f21): the studio path. `Rack(dsp_dir, board=PULSAR2)` with the
  synthetic OS stub copied as every `puls2os<d>.21k`, `Rack.load(MODULE, 3)`; its ops must equal a bare
  `PlutoDsp(stub, 3, last=5).load`, the as-loaded relocated words must equal `reimpl_check.check`, then every input
  gets a constant with `Rack.set_in_pad` (as pulsard `set`), every sync output a slot with
  `Rack.share_sync_output`, and the patched seg_sync and slots must equal `reimpl_check.link_image(dsp=3,
  inputs=<value slots>)`; `Rack.unload` must restore `_firstsync`, both heaps and leave `placed_syms` empty.
- **kmod report** now also has `unload_ops`, `op_shapes` and `heap` (blocks after load and after unload, default
  and requested placement); every op is checked against the recorded shapes (below).
- **CTest** (skip 77 when `LAB_SNDPULSAR_FORK_DIR` is unset; CMake cache var of the same name):
  `module.loader.upstream_fork`, `module.noop.upstream_fork`, `module.loader.rack_fork`, `module.noop.rack_fork`,
  `module.kmod.upstream_fork`, `module.kmod.link_fork` (`link_image --loader both`, 3 placements, skips instead
  of falling back to reimpl), `module.kmod.rack_fork`. The existing `module.*.upstream`, `module.kmod.*` and
  `module.encoder.sharc_dis` now require `--pin ff06f21`. `module.kmod.negative` gains (no upstream code): a
  checkout matching no pin, `--pin ff06f21` / `6a1f116` / `bogus` on it, and link_image `--pin` on it all exit 77;
  an import of an unpinned file from a synthetic `tools/` is blocked.

### Results: ff06f21 vs fork 6a1f116 (TEST, 2026-12-28, GCC 13, Python 3.12, synthetic OS stub)

Modules: labgain, labnoop, the 4 own sources (kscalar, karrays, kregloop, kroute) and the 30 llvm kernels
(34 `modules.tsv` rows, delayv and pow_n included).
- **No difference.** Every report of `module.kmod.upstream` vs `.upstream_fork` (34 kernels) and of
  `module.loader.upstream` / `module.noop.upstream` vs `_fork` is identical after dropping the `upstream`/`pin`
  fields: placement (default first fit and 0x8400/0xC700), relocated seg_sync and seg_mod words, load, connect and
  unload ops (text and tuple shapes), branch targets checked, heap blocks after load and after unload (back to
  baseline `pm [0x8000+0x200 used, 0x8200+0x1600 free]`, `dm [0xC400+0x120 used, 0xC520+0x1AE0 free]`), and the
  `_firstsync -> ret_sync` restore. `link_image --loader both` agrees for every module at DSP 1 0x8400/0xC600,
  DSP 0 first fit 0x8200/0xC520 and DSP 5 0x9000/0xD000 with both pins.
- **Rack on DSP 3** (fork): agrees for all 34 kernels, labgain and labnoop; ops all addressed to DSP3; labnoop and
  labgain unload is exactly `DSP3 SetValue 0xC406 = 0x00008192 _firstsync -> ret_sync`.
- **Host-state differences found (data, not in the ops):**
  1. `placed_syms` after unload: ff06f21 keeps the module's symbols (9 left for fir8), the fork removes them (0).
     Only affects disassembly labels, not ops.
  2. `_allocate` is all-or-nothing in the fork (heap save/restore on a failed reservation); not exercised (no
     failing load here). ff06f21 leaves a partial reservation on failure.
  3. `tcb_base_limit` uses `last` (`Rack(board=PULSAR2)` → 5, as ff06f21's hard-coded 5). DSP 3 limit 0xC100.
- **Both pins (relevant to the studio kit):** sync slots are never given back. Three load / `alloc_sync_output` /
  unload cycles of fir8 on DSP 3 get slots 0xC0E4, 0xC0E6, 0xC0E8 (`tcb_count` 4 → 6). pulsard wraps
  `alloc_sync_output` with a slot pool (`pulsard.py:289-310`, `_reuse_sync_slot`), so on the card the slot depends
  on pulsard state and on modules already on DSP 3, and `tcb_count` starts from the constant 3
  (`pulsar_modules.py:405`), not from the OS image. The kit must take the slot from the installed ops / pulsard,
  not from `0xC0E0 + 4 + 2j`.

### Op tuples (fork 6a1f116 = ff06f21, pulsar_modules.py:14-19; checked for every op produced here)

| kind | tuple | meaning (upstream docstring / `execute`) |
|---|---|---|
| code | `("code", dsp:int, addr:int, data:bytes, label:str)` | UploadCode at PM addr; 6 bytes per 48-bit word, big endian |
| data | `("data", dsp:int, addr:int, words:list[int], label:str)` | UploadData at DM addr; each = top 32 bits of a 40-bit DM word; a long all-zero list may go as sysmsg 0x11 clearMem |
| set | `("set", dsp:int, addr:int, value:int, label:str)` | SetValue of one DM word |
| patch | `("patch", dsp:int, addrs:list[int], value:int, label:str)` | UploadData(addrs → codeBuf, default 0xC41D) + sysmsg 6 (len, value): low 16 bits of each PM word := value |
| sysmsg | `("sysmsg", dsp:int, type:int, a:int, b:int, label:str)` | sysmsg {a, b, type}, wait for ack (seen here: 0xB sync block head) |

`_upload_op` builds code/data with `dsp=None`; `_fix` fills in the DSP before `load` returns. `execute` also knows a
`("sleep", ms)` kind (not produced by load/connect/unload). Rack.load = PlutoDsp.load (same ops, checked).

### Build and test

```
LAB_JOBS=4 bash scripts/test.sh                                  # Debug, no checkout: fork tests skip
LAB_SNDPULSAR_DIR=<projects>/sharc-lab-external/module/snd-pulsar \
LAB_SNDPULSAR_FORK_DIR=<projects>/sharc-lab-external/studio/fork \
  CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-rel-fork -DCMAKE_BUILD_TYPE=Release
cmake --build build-rel-fork --parallel 4 && ctest --test-dir build-rel-fork --parallel 4
python3 -I module/loader/upstream_harness.py --sndpulsar=$FORK --pin=6a1f116 rack fir8.dsp WORK
```

`scripts/test.sh` (Debug, no checkout): **463/463 pass**, 11 skipped (the 4 ff06f21 upstream tests and the 7 `_fork`
tests), 0 compiler warnings. Release `build-rel-fork` with both `LAB_SNDPULSAR_DIR` and `LAB_SNDPULSAR_FORK_DIR`:
**463/463 pass, 0 skipped**, 0 compiler warnings (456 before + 7 new CTest names).

### Evidence and uncertainty

| item | class | if wrong |
|---|---|---|
| fork loader = ff06f21 loader for these modules | TEST (identical reports, 36 modules, synthetic stub) | the card's OS images reserve other blocks: placement differs, relocation rule does not |
| op tuple shapes | DOC-3P (docstring) + TEST (every op checked) | — |
| Rack(board=PULSAR2) on DSP 3 path | TEST host-only; pulsard's own wrappers (slot pool, trace wiring) not run | slot addresses on the card differ (see above) |
| sync slot growth | TEST (both pins) + DOC-3P (pulsard.py:291 comment) | — |

### Blockers

None. Note: `<projects>/sharc-lab-external/studio/fork/tools/__pycache__/` appeared at 15:09/15:16 with
3.11 and 3.12 bytecode of pulsar_boards, sc_decode, sharc_dis (no pulsar_modules). Not written by this harness
(checked on a scratch copy: no `__pycache__` created); some other process imports those files from the read-only
clone. Left untouched.

### Next checks

1. Coordinator kit: compare installed-loader ops on DSP 3 against `link_image --dsp 3 --loader both` words, with
   input and output addresses taken from the ops (slot pool), not from the formula.
2. T0 with the card's OS images: the same `rack` comparison with real `puls2os3.21k` placement (operator side).

---

## G4-A4 param routing (MODULE-PACKAGING.md §9; owner: "go ahead with delayv param routing")

- Branch `lab/module`, base main `2a39be4` (G4-A4 amendment). Paths changed (only `module/`):
  `writer/write_kernel_module.py`, `writer/read_module.py`, `loader/link_image.py`, `tests/test_kmod.py`,
  `kernels/modules.tsv` (+1 row), new `kernels/kmod/kroute.{s,abi}`, WRITER.md §8, CYCLES.md §5, this file.
  `reimpl_check.py` and `upstream_harness.py` are unchanged: both load the larger region generically; their images are
  compared as before and the scratch report is added by `link_image.py` after the comparison.
- **Writer.** Private region = max(§2 layout, highest referenced `_priv` offset + 1). Offsets past the layout are
  scratch words: initialised 0, every reference Type 14, at least one Type 14 store and one Type 14 load each, and
  contiguous after the layout (a referenced offset that leaves a gap is refused). Type 17 against a scratch offset is
  refused. Facts JSON `layout`: `priv_size` = whole region (unchanged value for every existing kernel),
  new `slot_words` (§2 layout) and `scratch` = `[{"off", "seg_mod_word"}]`.
- **Reader** (`--abi`): words past the independently re-read layout must each be referenced, only by Type 14, written
  and read; they are 0 by the existing seg_mod rule. Facts `private.slot_words`, `private.scratch` (offsets).
- **link_image** `--abi K.abi`: `private.slot_words` and `private.scratch` = `[{"off", "addr"}]` (DM address at the
  placement); exit 1 if the region is smaller than the layout or a scratch word is not 0 in the linked image. Without
  `--abi`, `private.scratch` is `null`. **Coordinator:** `integration/g4_exec.py` does not pass `--abi` yet; either pass
  it, or take the scratch words from the facts JSON `layout.scratch` (`priv_base`-relative, translate by the seg_mod base).
- **Cycle model.** No new rule needed: the routed `<dag> = DM(_priv + s)` is a Type 14 load into I/M/L/B, already a DAG
  write, so the following DAG access pays +1 (UM p. 13-4). New unit checks: routed load into M0 then `DM(I0, M0)` = 9,
  same with the load into a data register = 8. kroute = 25 (22 words, stalls at 3, 6, 11; hand-counted).
- **Own test source kroute**: params d, s routed into M0/M1 via `_priv + 10`, `+ 11` and used as circ modifies;
  g read as data; circ 8, state, sync_out. 1611 bytes, syncCycles 25, sha256 `349f375754e0753c5012f6fa8b32dc5c1aa522553f7078d4fa0fb12793ec6f0d` (pinned).
- **Negative cases** (`module.kmod.negative`, each checked for its reason): writer: gap after a used scratch word,
  offset past the layout leaving a gap, scratch only in Type 17, never read, never written; reader: unreferenced word
  after the scratch words, Type 17 site, never read, non-zero; link_image: non-zero scratch word, `.abi` layout
  larger than the region.
- **delayv** (follow-up commit): fast-forwarded to integration `fbf4153` (llvm 83ac948 delayv.s merged with
  928f284) and added the one `modules.tsv` row. delayv: **1730 bytes, syncCycles 29** (model 29, 26 words, DAG stalls
  at words 6, 11, 18), private region 19 words = 17 slot words + **scratch `_priv + 17` (d), `_priv + 18` (step)**
  (seg_mod words 28, 29), sha256 `16649b8a…bc09ac6f1b` (not pinned, like the other llvm rows). Header check
  tightened: `Module: … private words N` must equal the whole region including scratch (coordinator).
  Results at this follow-up (TEST, base `fbf4153`): every `module.kmod.*` passes in `scripts/test.sh` (Debug: 7
  pass and `.upstream` skipped) and in a clean Release `build-rel-g4a4` with `LAB_SNDPULSAR_DIR` (all 8 pass, 0 skipped),
  0 compiler warnings. Overall 450/456 in both builds. The 6 failures are outside `module/`:
  - `research.g21k.kmod.{fixture,consistency,findings}` ("status sources != fixtures/reloc/*.s") and
    `integration.g4.reloc.kmod` ("delayv: lab-asm accepted a source outside the comparable set") fail on
    `fbf4153` without any module change (checked with this change stashed): the g21k lane has no asm21k fixture for delayv
    and the reloc list does not name it.
  - `integration.g4.exec` and `.exec.negative` run delayv because of the new row. Every output equals the oracle; the
    only failure is `stray DM` at the two scratch addresses (e.g. `c53c`, `c53d` at the 0x8200 placement). This is the
    §9 rule "scratch words may change", which g4_exec does not yet apply (coordinator-owned; Next checks 1).
- Every existing `.dsp` is byte-identical: kscalar/karrays/kregloop pins, labgain `60ea5a23…`, labnoop `62fa5159…`
  (pinned tests pass); the 29 llvm modules have no scratch, so writer output is unchanged.

### Build and test (G4-A4)

```
LAB_JOBS=4 bash scripts/test.sh
LAB_SNDPULSAR_DIR=<projects>/sharc-lab-external/module/snd-pulsar \
  CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-rel-g4a4 -DCMAKE_BUILD_TYPE=Release
cmake --build build-rel-g4a4 --parallel 4 && ctest --test-dir build-rel-g4a4 --parallel 4
python3 module/loader/link_image.py kroute.dsp --abi module/kernels/kmod/kroute.abi --loader both
```

Results (TEST, 2026-12-28, GCC 13, Python 3.12):
- `scripts/test.sh` (Debug): **456/456 pass**, 4 skipped (upstream-only), 0 compiler warnings.
- Clean Release `build-rel-g4a4` with `LAB_SNDPULSAR_DIR`: **456/456 pass, 0 skipped**, 0 compiler warnings.
- Mutation checks (by hand, reverted): dropping the writer's contiguity check fails 2 `module.kmod.negative` cases;
  dropping the reader's "scratch word not referenced" check fails 1.

### Evidence and uncertainty (G4-A4)

| item | class | if wrong |
|---|---|---|
| scratch sizing, contiguity, value 0 | interface (§9) + TEST (writer, reader, both loaders agree) | — |
| scratch form rule (Type 14 only, ≥ 1 store and ≥ 1 load) | my reading of §9 ("routed param" pattern); not stated as a rule | a legitimate routing that reads the scratch word by another form would be refused; say so and I relax it |
| not checked: load targets a DAG register; store precedes load on every path | — | a read-before-write reads 0 (initial value), not the param; the coordinator's lab::v10 run catches it |
| `.s` header `private words` = whole region incl. scratch | coordinator rule (delayv 19) | — |
| routed-load stall | DOC (UM p. 13-4), existing rule | — |

### Next checks (G4-A4)

1. Coordinator: pass `--abi` (or use `layout.scratch`) in g4_exec and exclude the scratch words from the
   "no other DM word changes" check; run delayv against its oracle rows.
2. Settle the scratch form rule (table above) if the llvm delayv uses another form.

---

## G4 kernel modules (D-031, MODULE-PACKAGING.md §4 + G4-A1 + G4-A2)

- Branch `lab/module`. Base: integration `30ac9ec`, fast-forwarded (`git merge --ff-only`) to `0543aca`
  (llvm `--module` sources + lab-asm `--format obj`, as asked by the coordinator). `module/` untouched by that.
- Paths changed (only `module/`):
  - new `writer/write_kernel_module.py` (OBJ.json + .abi → .dsp), `cycles/flow_model.py` (loops/branches/calls),
    `loader/link_image.py` (host-only link at a placement with a link map), `tests/test_kmod.py`,
    `kernels/modules.tsv` (data-driven kernel list), `kernels/kmod/{kscalar,karrays,kregloop}.{s,abi}`;
  - extended `writer/read_module.py` (kernel-module rules, `--abi`), `loader/reimpl_check.py` (relocation factored
    out unchanged, `link_image()`), `loader/upstream_harness.py` (`kmod` mode, `upstream_image()`),
    `CMakeLists.txt` (8 tests), WRITER.md §8, CYCLES.md §5, this file.
- No upstream code copied; the harness still imports the pinned ff06f21 files at run time only (WRITER.md §7).

### Build and test

```
LAB_JOBS=4 bash scripts/test.sh                                         # Debug, build/
LAB_SNDPULSAR_DIR=<projects>/sharc-lab-external/module/snd-pulsar \
  CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-rel-g4 -DCMAKE_BUILD_TYPE=Release
cmake --build build-rel-g4 --parallel 4 && ctest --test-dir build-rel-g4 --parallel 4
# one module by hand
build/assembler/lab-asm --format obj experimental/llvm-sharc/expected/module/fir8.s > fir8.obj.json
python3 module/writer/write_kernel_module.py fir8.obj.json experimental/llvm-sharc/abi/fir8.abi fir8.dsp --json f.json
python3 module/writer/read_module.py fir8.dsp --abi experimental/llvm-sharc/abi/fir8.abi
python3 module/loader/link_image.py fir8.dsp --input input0=0xC100 --pm-base 0x8400 --dm-base 0xC600 --loader both
```

Results (TEST, 2026-12-28, Ubuntu 24.04, GCC 13, Python 3.12):
- `scripts/test.sh` (Debug): **449/449 pass**, 4 skipped (the upstream-only tests `module.loader.upstream`,
  `module.encoder.sharc_dis`, `module.noop.upstream`, `module.kmod.upstream`), 0 compiler warnings.
- Clean Release (`build-rel-g4`) with `LAB_SNDPULSAR_DIR`: **449/449 pass, 0 skipped**, 0 compiler warnings.
- New tests: `module.kmod.build`, `.reader`, `.inspector`, `.reimpl`, `.negative`, `.cycles`, `.link`, `.upstream`.
  `.link` uses `--loader both` when the checkout is configured, else the re-implementation only.
- Mutation checks (by hand, reverted): shifting the sync-slot formula in `reimpl_check.link_image` fails
  `module.kmod.link` and `.upstream`; dropping the reader's input field check fails `.negative`.
- labgain.dsp `60ea5a23…` and labnoop.dsp `62fa5159…` are byte-identical (pinned tests unchanged, pass).

### What was built (all 32 kernels of `kernels/modules.tsv`)

Every kernel: writer ok, reader ok (`--abi`), inspector clean, re-implemented loader ok with every seg_sync site
and the seg_mod image equal to an independent link of the object (§1/§3 invariant), upstream host-only load,
link, `check_code` (no branch target outside the uploaded code) and unload (heaps and `_firstsync` restored) equal to
the re-implementation, and `link_image` equal for both loaders at 3 placements (DSP 1 `0x8400/0xC600`, DSP 0 first
fit `0x8200/0xC520`, DSP 5 `0x9000/0xD000`).

| kernel | bytes | syncCycles | | kernel | bytes | syncCycles |
|---|---|---|---|---|---|---|
| kscalar (own) | 1156 | 21 | | gain_q31 | 1135 | 6 |
| karrays (own) | 1366 | 46 | | iclamp | 2512 | 29 |
| kregloop (own) | 1117 | 269 | | mixer2 | 1275 | 8 |
| attenuverter | 1175 | 6 | | ms_width | 1560 | 12 |
| biquad | 1913 | 24 | | muladd | 1245 | 8 |
| bitcrush | 1924 | 20 | | onepole | 1152 | 9 |
| blockgain | 2328 | 143 | | phase64 | 1852 | 15 |
| clip_knee | 1697 | 18 | | phase_acc | 1040 | 10 |
| clip_knee_abs | 1723 | 19 | | phase_u32 | 1016 | 6 |
| comb | 1635 | 28 | | pow_n | 1261 | **65550** |
| comp_knee | 1543 | 13 | | q31_pan | 1889 | 23 |
| decay_nest | 1305 | 36 | | quant | 2336 | 34 |
| field12 | 2296 | 21 | | rect_limit | 1615 | 21 |
| fir8 | 1202 | 65 | | shaper2 | 1424 | 26 |
| flagrot | 2133 | 21 | | smooth8 | 1168 | 32 |
| gain_f32 | 1145 | 6 | | xorshift | 1308 | 15 |

delayv is not listed (refused, G4-1); `module.kmod.build` fails if an `expected/module/*.s` is missing from the list
or a `.refused` kernel is listed. Model bound vs emitted value and seg_sync length per kernel: CYCLES.md §5.

### link_image output (for the coordinator's lab::v10 run)

`link_image.py MODULE.dsp [--pm-base A] [--dm-base A] [--dsp N] [--input inputN=ADDR ...] [--map MAP.json]
[--loader reimpl|upstream|both]` prints `lab.module.image.v1`: `seg_sync.base` + relocated/linked words,
`seg_mod.base` + initial contents (input words = linked addresses, private region as in the file with circ pointers
relocated), `inputs` (unlinked → `_null` 0xC514), `outputs` (`_out<j>` → allocated sync-block slot, DSP d:
`0xC080 + 0x20·d + 4 + 2j`), `private.base/words`, `entry`, `ret_sync` 0x8192, `exit_sites`. With `both` it exits 1
unless the images are identical. Notes for the run:
- the output sites in seg_sync point to the **allocated slot**, not to seg_mod 5 + j (upstream `_map_syncout`);
  read outputs at `slot + I7`;
- param_array words are 0 in the file (HYP-P4): write each row's values into `private.base + off` before the run
  (offsets: facts JSON `layout.private`);
- input addresses must be < 0x10000 (upstream patches the low 16 bits, sysmsg 6);
- the OS is the synthetic stub (`loader/os_stub.py`), so placements are synthetic.

### Evidence and uncertainty

| item | class | if wrong |
|---|---|---|
| layout, symbols, relocations | DOC-3P (MODULE-PACKAGING §1, upstream ff06f21) + TEST (two loaders agree) | not verified against real module bytes (A5 A1, unchanged) |
| params as pads, no preset words, f32 range, param_array = 0 | HYP-P1..P4 (interface) | seg_mod/seg_desc change; compare against an authorised module |
| cycle rules | DOC (UM pp. 3-27..3-29, 13-1..13-4, Table 12-22) | errata or external memory add cycles |
| entry stall | HYP-C1 | at most 1 cycle |
| register trip bounds | HYP-C2 (kernel list, guard named) | pow_n bound 65535 from its guard; a wrong bound under-declares |
| syncCycles ≥ steps of the oracle rows | not checked here (coordinator, G4p §5) | the model counts ≥ 1 per executed word, so it bounds any accepted path |
| seg_name format | HYP (chosen here) | names only; no loader effect upstream |

### Questions on MODULE-PACKAGING.md (coordinator)

1. **Trip bounds.** §4 asks for loop trip counts "from the listing"; the .abi has no field. I keep them in
   `kernels/modules.tsv` keyed by the DO word index (pow_n `8=65535`). Should the .abi (or the `.s` header) carry a
   per-loop bound instead? Minimal example: `pow_n.s` `LCNTR = R1, DO pow_n_e0 UNTIL LCE;` with no bound in
   `pow_n.abi`; the writer refuses it without `--trip 8=65535`.
2. **pow_n over budget.** syncCycles 65550 ≫ 937 (60 MHz, A-2). §4/§5 have no budget rule. Accept as is, or
   exclude pow_n from G4p loading?
3. **syncCycles floor.** I emit `max(model, seg_sync length)` so the "syncCycles ≥ code length" reader check (and the
   upstream convention) holds for kernels whose worst path skips code (clip_knee 17 → 18, clip_knee_abs 18 → 19).
   Please confirm this is acceptable under §4.
4. **seg_name.** No naming rule in §4; I use `lab_<kernel>` and `<slot>` / `<slot> (<kind> <type>)`.

### Blockers

None for offline work. Inspector request (relocation symbol list) from the earlier delivery still open.

### Next checks

1. Coordinator: run each `link_image` image on lab::v10 against the oracle rows (G4p §5) and compare syncCycles with
   the maximum step count.
2. Settle HYP-P1..P4 against an authorised plain module (A5 A1).
3. Add a kernel: one row in `kernels/modules.tsv` (trip bound if it has `LCNTR = ureg`).

---

# Earlier deliveries (G4 offline preparation, D-017)

- Branch `lab/module`.
- Base: main `0f0f78c` for the follow-up (no-op module, licence note, TRIAL-NOOP).
- The first delivery 8b8dc33 was on 9c2bc4c. It was fast-forwarded from c13e7a7 to pick up D-018 and
  `research/g21k/fixtures/asm21k_words.tsv`.
- Paths changed: `module/` only. No other directory and no sibling worktree was edited.
- External clone (untracked, outside all checkouts):
  `<projects>/sharc-lab-external/module/snd-pulsar` at `ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd`.

## Build and test

```
LAB_JOBS=4 bash scripts/test.sh                                   # Debug, build/ (upstream tests skip: 77)
LAB_SNDPULSAR_DIR=<projects>/sharc-lab-external/module/snd-pulsar \
  CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-rel -DCMAKE_BUILD_TYPE=Release
cmake --build build-rel --parallel 4 && ctest --test-dir build-rel --parallel 4
```

Results (TEST, 2026-12-26, Ubuntu 24.04, GCC 13, Python 3):
- `scripts/test.sh`: 88/88 pass. `module.loader.upstream` and `module.encoder.sharc_dis` are skipped there
  because no checkout is configured.
- Clean Release build with `LAB_SNDPULSAR_DIR`: **88/88 pass, 0 skipped, 0 compiler warnings** (`-Werror`).
- There are 21 `module.*` tests.
- Mutation check (by hand, reverted): flipping the Type 15 D bit or changing COND fails 11 module tests,
  including every external check.

## Results

**Encoder** (ENCODER.md):
- External agreements:
  - coordinator words 8/8 (gain.tsv 5, review_cases ok rows 3);
  - asm21k 29/29 in-scope rows (D-018 fixture);
  - upstream sharc_dis (MAME tables) 11,272/11,272.
- Round trip with `lab::v2::decode`: 16,868,864 instructions, 0 mismatches. This is consistency only.

**Module** (WRITER.md): `labgain.dsp`, 885 bytes, sha256 `60ea5a232edbe37dfcbd55ff3a2de66a8ef0a6f646656455ec04259763773af0`.
- Plain 0x521c with sections seg_sync, seg_mod, seg_desc, seg_name. Imports: `input0`, `input1`, `ret_sync`.
- The inspector (tools/module-inspector, unchanged) parses it cleanly: both layout checks true, all fields as
  expected. The independent reader reports no errors.

**Cycles** (CYCLES.md):
- 5 cycles (DOC, UM ch. 13) + 1 entry margin (HYP) gives **syncCycles = 6**.
- At 60 MHz (A-2): budget 937, so 0.64 % (0.53 % for the DOC part alone).

**Loader.** Method and outcome:
1. *Upstream, host-only* (`module.loader.upstream`). The pinned upstream `pulsar_modules.PlutoDsp` runs
   `load`, `link_input`, `alloc_sync_output` and `unload` on our module, against a synthetic OS stub built by our
   writer. Safety measures:
   - upstream's `pulsar_modules` is op-generating by design and never touches hardware (pulsar_modules.py:7-12);
   - `sc_decode.load` is replaced by a plain-only loader that uses only `CoffObject`, and the descrambler is
     replaced by a function that raises;
   - an audit hook blocks socket, subprocess, ctypes, mmap and /dev, /sys, /proc, /run opens;
   - `execute()`, `pulsar_loader`, Board and SimBar are never used.

   Outcome:
   - The module links with no unresolved symbol and no `.ol` library.
   - Ops: UploadData seg_mod 9 words @0xC520, UploadCode seg_sync 5 @0x8200, patch 0x8202 := ret_sync,
     SetValue `_firstsync` = 0x8200.
   - `check_code` finds 1 branch target, all valid.
   - Connecting gives patches at 0x8200, 0x8201 and 0x8204 (Out goes to sync slot 0xC0A4).
   - Unload restores `_firstsync` → ret_sync, and both heaps return exactly to baseline.
   - Every result is identical to (2).
2. *Re-implementation* (`module.loader.reimpl`, `reimpl_negative`). The upstream checks are re-implemented from
   the source with file:line citations, without upstream code.
   - It rejects: no seg_desc, seg_mod2, a `.ol` import, inputN ≥ numIn, a missing ret_sync site, absolute
     symbols, scrambled magic, relocation type 7.
3. *Execution* (`module.loader.exec`). The relocated and connected seg_sync runs in the lab machine
   (lab::v2::run): 5 steps, Out = In·Vol in 1.31 written to slot + I7, the other half untouched, I7 ∈ {0, 1}.

## Follow-up: no-op module (operator trial step 1)

- `write_module.py --kind noop` builds `labnoop.dsp`: 509 bytes, sha256
  `62fa515901b1f130625b2f0fdfd29d13a79d46840c388eb360fe9dc47bd85b38`.
  - seg_sync is `JUMP ret_sync (DB); NOP; NOP`, there are no pads, syncCycles is 3 and the only import is
    `ret_sync`.
  - Details are in WRITER.md §6.
- NOP is the documented literal `000000000000` (TR p. A-77, Type 21).
  - All 5 asm21k `NOP;` rows agree, and upstream sharc_dis prints `NOP`.
  - The encoder still rejects NOP, because it is not a v0.2 form.
- 8 new tests, `module.noop.*`: build (sha pinned), nop_literal, inspector, reader, cycles, reimpl, upstream,
  exec. All pass.
- Execution: pure lab_machine returns `unsupported` at the first NOP. That is a contract gap, recorded and
  tested as such. The test harness then supplies only the TR NOP semantics with the contract bookkeeping: 3 steps,
  stop at ret_sync after both delay slots.
- The upstream GPL obligations are recorded in WRITER.md §7: runtime import only, nothing distributed, so none
  are triggered. The open item is a harness licence decision before any publication.
- The precise trial plan is now `TRIAL-NOOP.md`. It is **owner-gated, not authorised, do not run**.

## Request to the A5 / inspector owner (tools/ not edited)

- **Show the symbol index per relocation.** `modinspect.py` currently reports only a count of relocation types
  per section (`reloc_types`). Request: a bounded list of `{vaddr, symndx, symbol name, type}` per section, capped
  like the symbol list.
  - Minimal example: in `labgain.dsp`, section `seg_sync`, the inspector shows `{"2": 1, "3": 3}`. It cannot show
    that word 2 carries type 2 → symbol 2 `ret_sync` and words 0, 1, 4 carry type 3 → `input0`, `input1`, `_out`.
  - That mapping is what the loader patches (exit and input sites). Today only `module/writer/read_module.py`
    checks it.
- A symndx check that flags indices pointing at aux entries or past nsyms would also help.

## Evidence and uncertainty

| item | class | depends on | if wrong |
|---|---|---|---|
| bit layouts and opcodes | DOC (TR/UM pages in ENCODER.md) | A-1 (21065L) | a 21060/62 has the same type 2/8/15 layouts (HYP), but re-check the TR |
| Type 15 D sense | HYP A-7 (asm21k agrees) | A-7 | encoder D bit, all 0xAE/0xAF words and the module sha change |
| container, seg_* layout, relocation semantics | DOC-3P (FORMAT.md, upstream @ ff06f21) | — | **not verified against any real module bytes.** Compare with an authorized plain module (A5 A1) |
| loader acceptance | TEST on the upstream host code only | — | says nothing about the DSP OS (Q2) |
| cycle costs | DOC with conditions; entry stall HYP | A-1, A-4 (no errata) | errata could add stalls. Placement outside Block 1 would add cycles |
| budget | HYP | A-2 (60 MHz), pulsard 25 % reserve | 40 MHz gives 625, 66 MHz gives 1031. syncCycles is unchanged |
| target board/DSP | HYP | A-5 (Pulsar II, board 6), stub uses DSP1 | only the sync-slot base changes (0xC080 + 0x20·d) |
| OS symbol values in the stub | DOC-3P puls2os0 values (D-010); reserved ranges synthetic | — | real placement addresses differ. The module never embeds them (D3) |

Assumptions used: A-1, A-2, A-4, A-5, A-7, A-8 (DM 32-bit data in the machine exec test).

## Blockers / for the coordinator

- None for offline work.
- Inspector request: see the section above.
- Nothing in contracts v0.1/v0.2 needs to change.

## Next checks

1. Compare the writer's seg_mod/seg_desc conventions against an authorized plain module or SDK example
   (A5 ARTIFACT-REQUESTS A1). This is the largest remaining unknown.
2. A5 H2: confirm whether catalog cycles equal seg_desc[3], using such a module.
3. If v0.3 grows: extend the encoder form by form, each with asm21k rows as the external check.

## Operator no-op trial plan (owner-gated: PLAN ONLY, nothing executed; precise version: TRIAL-NOOP.md)

Preconditions:
- owner approval (A6 Q2, G5 rules);
- board identity confirmed (photos R3; A-1, A-2, A-5);
- isolated muted setup, monitoring disconnected;
- known restore procedure (pulsard reset, card re-boot);
- dated `status` captured before.

1. **Step 0, dry run on the operator machine.** `pulsar_modules.py link labgain.dsp --dsp N --ops` with the
   user's real OS image. Check:
   - zero unresolved symbols;
   - no library pulled in;
   - ops of the same shape as above (2 uploads, 1 patch, 1 SetValue);
   - addresses inside the PM/DM heaps.
   Compare with `reimpl_check.py` (D5). No DSP access in this step.
2. **Step 1, no-op module.** `labnoop.dsp` (`--kind noop`). The full procedure is in TRIAL-NOOP.md. Load and unload it on an empty DSP (3–5). Pass: `status` heap counts and the chain
   return exactly to baseline, audio path unaffected.
3. **Step 2, gain module unconnected.** Load it on an empty DSP. Its inputs read `_null`, so it writes zero to its
   own output word. Pass: the DSP keeps running (wclk advancing), `status` budget increases by 6, unload restores
   the baseline.
4. **Step 3 (separate review, G5).** Connect it to a test signal at conservative levels. Compare against the
   oracle and machine. Thresholds must be set beforehand.

Abort on any hang: reset through pulsard and record the logs. Exchange files only. Agents run none of these steps.
