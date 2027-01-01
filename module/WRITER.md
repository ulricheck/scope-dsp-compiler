# Plain 0x521c COFF module writer

- `writer/coff21k.py` is a generic plain ADI 21k COFF serialiser.
- `writer/write_module.py` builds the original gain module.
- `writer/read_module.py` is an independent reader and validator. It shares no code with the writer.

Pipeline: `lab_module_encode kernels/gain.kernel.tsv > enc.tsv`, then `write_module.py enc.tsv labgain.dsp --json facts.json`.

Output (TEST, this commit): **885 bytes, sha256 `60ea5a232edbe37dfcbd55ff3a2de66a8ef0a6f646656455ec04259763773af0`**.
The output is deterministic: timdat is 0 and nothing depends on the environment. `module.writer.deterministic`
checks this with TZ and SOURCE_DATE_EPOCH changed. `*.dsp` is git-ignored, so the file is regenerated in the
build tree and only its hash is pinned.

Only the plain form is written. The writer has no code path, constant or parameter for 'SC'/'XG' scrambling
(guarded by `module.writer.no_scrambled`). No `seg_id` is written, so no licence gate applies
(runtime REPORT §2.10 item 5).

Evidence: DOC-3P = FORMAT.md / upstream docs @ ff06f21, OBS-cat = private catalog (aggregate only),
HYP = assumption chosen by this lane.

## 1. File header (FORMAT.md §1)

| field | value | evidence |
|---|---|---|
| magic | 0x521c | DOC-3P |
| nscns | 4 | — |
| timdat | 0 | HYP: chosen for determinism. The loader ignores it (no use in pulsar_modules.py) |
| symptr / nsyms | 791 / 5 | computed |
| opthdr | 16, all zero | DOC-3P size. The content is UNK for plain files. The upstream parser skips it (sc_decode.py:110) |
| flags | 0x0000 | DOC-3P: 0 = relocatable `.dsp` |

## 2. Layout

Order: header, optional header, 4 section headers (40 bytes each), raw data, relocations (10 bytes each),
symbols (18 bytes each), string table.
- The headers end exactly at the first scnptr (196).
- The string table is only its u32 length 4 (every name has 8 characters or fewer), and it ends at EOF.
- Both checks pass in `modinspect.py`.

| # | section | space/flags | words | relocations |
|---|---|---|---|---|
| 1 | seg_sync | PM / 1 | 5 | 4: word 0 t3 `input0`, word 1 t3 `input1`, word 2 t2 `ret_sync`, word 4 t3 `_out` |
| 2 | seg_mod | DM / 2 | 9 | 3: word 2 t4 `sync` (fnSync), word 7 t4 `input0`, word 8 t4 `input1` |
| 3 | seg_desc | DM / 2 | 15 | 0 |
| 4 | seg_name | DM / 2 | 75 | 0 |

In every section header: paddr = vaddr = 0, lnnoptr = nlnno = 0 (DOC-3P: relocatable objects use 0).
PM words are 6 bytes big-endian. DM words are 5 bytes with the 32-bit value in bytes 0..3 and byte 4 = 0
(DOC-3P FORMAT §3, consistent with `_dm32` at pulsar_modules.py:178).

## 3. Contents

**seg_sync.** The encoder output for `kernels/gain.kernel.tsv`: `ae0000000000 ae0100000000 063e04000000
013e00179201 af0200000005`.
- These are the coordinator's gain words with the addresses left as relocation fields.
- Following DOC-3P FORMAT §4, the field holds the addend (0) for undefined symbols and
  sym.value + addend (5) for the defined `_out`.
- Reads and writes use `DM(x, I7)` with type-3 relocations on the 0xAE/0xAF forms. That is the form the upstream
  docs say Sim2k expects (DOC-3P module_loading §1.2, OPEN-QUESTIONS Q13).
- The single exit is `JUMP ret_sync (DB)`, third from last, with a type-2 relocation. The loader retargets it
  (DOC-3P §0.4).

**seg_mod** (FORMAT §7, nA = 0, nS = 1, nIn = 2):

| word | content | why |
|---|---|---|
| 0 next | 0 | the OS chain link. The host never writes it for sync-only modules (async chain not used) |
| 1 fnInit | 0 | no seg_init, so no sysmsg 2 is sent (pulsar_modules.py:618-624). HYP: 0 is never dereferenced |
| 2 fnSync | t4 reloc → `sync` (seg_sync+0) | DOC-3P §2 layout. The chain itself uses the patched jumps |
| 3 fnAsync | 0 | "0 = none" (DOC-3P) |
| 4 changed | 0 | reserved (DOC-3P [L]) |
| 5, 6 | syncOut[0] + spare | the double-buffered pair written as `DM(_out, I7)` (DOC-3P) |
| 7, 8 | input[0], input[1] | t4 reloc → `inputN`. Unconnected resolves to `_null` (DOC-3P) |

There are no preset or private state words.

**seg_desc** (FORMAT §8): `2, 0, 1, syncCycles = 6, asyncCycles = 0, flags = 0`, then per pad `type, min, max`:

| pad | type | min | max | evidence |
|---|---|---|---|---|
| In | 0x8001 (sync, fix) | 0x80000000 | 0x7FFFFFFF | DOC-3P type bits. OBS-cat: LINVOL's In/Vol/Out are sync type 0x8001 |
| Vol | 0x8001 | 0 | 0x7FFFFFFF | OBS-cat: LINVOL Vol range 0..2³¹−1 (D-013) |
| Out | 0x8001 | 0x80000000 | 0x7FFFFFFF | HYP H8: outputs carry type/min/max |

- Vol must be a sync pad because the kernel reads it with I7. The host then gives it a 2-word value slot
  (pulsar_modules.py:796).
- flags = 0 means free DSP placement and no special bits (FORMAT §8.1). The host ORs in 0x01 itself.
- syncCycles comes from `cycles/cycle_model.py` (CYCLES.md).

**seg_name**: one character per DM word in the low byte, NUL-separated (DOC-3P §6):
`LabGain`, `SHARC Lab gain 1.31 (original)`, `In`, `Input`, `Vol`, `Volume 1.31`, `Out`, `Output`.
The short name was checked against the private catalog: no entry with this name or file stem (aggregate check only).

**Symbols** (18 bytes each; type field 0, which is UNK; no aux entries):

| # | name | value | scnum | sclass | note |
|---|---|---|---|---|---|
| 0 | input0 | 0 | 0 | 2 EXT | import (pin) |
| 1 | input1 | 0 | 0 | 2 | import (pin) |
| 2 | ret_sync | 0 | 0 | 2 | import (OS EXT symbol) |
| 3 | sync | 0 | 1 | 3 STAT | entry, read by `Module.entry` (pulsar_modules.py:345-347) with any storage class. STAT is HYP: it keeps the export surface minimal |
| 4 | _out | 5 | 2 | 3 STAT | own syncOut[0] word. Upstream maps it to an allocated sync slot (pulsar_modules.py:487-493) |

The only imports are `input0`, `input1` and `ret_sync`. No `.ol` library is needed (Q9). The reader and the
loader check both enforce this.

## 4. Validation (TEST)

- `tools/module-inspector/modinspect.py` (A5, not modified) parses the file with no errors.
  - magic `adi21k-coff-plain`; both layout checks are true;
  - 4 sections with the sizes and relocation types above, 3 undefined symbols;
  - the long name is visible as a 5-byte strided string.
  - (`module.writer.inspector`)
- `read_module.py` (independent) reports no errors and the expected descriptor, names, pads, code and imports
  (`module.writer.reader`). It also checks:
  - no overlapping file regions;
  - zero opt header;
  - syncCycles ≥ seg_sync length;
  - exactly one ret_sync relocation, on the exit jump;
  - every type-3 site is a 0xAE/0xAF I7 form whose field equals sym.value + addend.
- Negative cases (`module.writer.negative`):
  - the writer refuses bad relocation types and spaces, unknown or duplicate symbols, oversized words and long
    section names;
  - the reader rejects truncation, scrambled magic, trailing bytes, an understated syncCycles, a missing exit
    relocation, a non-I7 site and a vendor import.

## 5. What changes if assumptions fail

- **A-7 wrong (D sense):** the 0xAE/0xAF words swap meaning. Encoder D bit, seg_sync words and the pinned sha256
  all change. The upstream docs' 0xAE = read via I7 would then also be wrong.
- **seg_mod or seg_desc layout differs on real modules (H8, [L] items):** compare against an authorized plain
  module (A5 ARTIFACT-REQUESTS A1) before any operator trial.
- **The loader needs a non-zero fnInit or a seg_init:** add an empty seg_init with `RTS (DB)`. That needs new
  forms beyond v0.2, so it would be a contract change.

## 6. No-op module (`--kind noop`, operator trial step 1)

Build: `lab_module_encode kernels/noop.kernel.tsv > n.tsv`, then `write_module.py n.tsv labnoop.dsp --kind noop`.
The output is **509 bytes, sha256 `62fa515901b1f130625b2f0fdfd29d13a79d46840c388eb360fe9dc47bd85b38`**
(pinned in `module.noop.build`; deterministic).

| item | value | evidence |
|---|---|---|
| seg_sync (PM, 3 words) | `063e04000000` `JUMP ret_sync (DB)` (encoder, type-2 relocation → `ret_sync`), then `000000000000` NOP twice | the exit convention as in §3 |
| NOP | literal `000000000000`, **not** produced by the encoder (NOP is outside contract v0.2) | TR p. A-77, Type 21: 47:45 `000`, 44:40 `00000`, bit 39 `0`, all other bits blank (written 0). asm21k: all 5 `NOP;` rows of `research/g21k/fixtures/asm21k_words.tsv` are `000000000000` (`module.noop.nop_literal`). Upstream sharc_dis prints `NOP` |
| seg_mod (DM, 6 words) | next, fnInit, fnSync (t4 → `sync`), fnAsync, changed, 1 syncOut spare; all 0 except the reloc | FORMAT §7 with nA = nS = nIn = 0 ("nS words + 1 spare") |
| seg_desc (DM, 6 words) | `0, 0, 0, syncCycles = 3, 0, flags = 0`, no pads | FORMAT §8. Cycle model: 3 single-cycle instructions with no DAG access, so no entry margin |
| seg_name | `LabNoop`, `SHARC Lab no-op (original)` | §3 convention, no pads |
| symbols | `ret_sync` (import, EXT), `sync` (seg_sync+0, STAT) | the only import is the OS exit symbol |

Checks:
- inspector-clean (`module.noop.inspector`);
- reader-clean (`module.noop.reader`);
- re-implemented loader: placement 0x8200/0xC520, exit patch 0x8200 → ret_sync, `_firstsync` = 0x8200,
  no data access (`module.noop.reimpl`);
- upstream host-only load/link/unload agrees exactly; unload restores `_firstsync` and both heaps
  (`module.noop.upstream`);
- execution of the relocated words (`module.noop.exec`):
  - pure lab_machine runs the jump and then returns `unsupported` at the first NOP (pc 0x8201), because NOP is
    not in v0.2;
  - the test harness then supplies only the documented NOP semantics ("only increments the fetch address") with
    the contract's own delay-slot bookkeeping;
  - result: 3 steps, stop at ret_sync 0x8192 after both delay slots, no DM touched.

## 7. Licence obligations of `loader/upstream_harness.py`

(This records facts and a conservative reading. It is not legal advice. Decisions belong to the owner, D-010.)

- **What it uses.** At run time it imports from a separate checkout outside every lab checkout
  (`LAB_SNDPULSAR_DIR`, snd-pulsar @ ff06f21, or `LAB_SNDPULSAR_FORK_DIR`, the owner's fork, branch
  integration @ 6a1f116 (D-032) or @ f13e583 (round 7, SYNC-SLOTS.md); each pinned by file sha256,
  `upstream_harness.PINS`):
  - `tools/pulsar_modules.py` and `tools/sc_decode.py`, which are **GPL-2.0-or-later** (SPDX headers;
    packaging/deb/copyright "GPL-2+");
  - `tools/sharc_dis.py`, which is **BSD-3-Clause** (MAME-derived; it keeps the copyright notice and
    disclaimer);
  - fork only: `tools/pulsar_boards.py` (imported by the fork's `pulsar_modules.py`), **GPL-2.0-or-later**
    (SPDX header). No other file of the checkout may be opened (audit hook), and no bytecode is read from or
    written into it.
- **What is in the lab repo.**
  - No upstream line is copied into `module/`. The harness contains only our code and the import statements.
  - Upstream is not vendored, packaged or distributed by the lab. The generated `.dsp` files are produced by our
    writer and contain no upstream material.
  - The upstream functions `descramble` and `keystream_byte` are replaced so they never run. The harness only
    uses them as names to overwrite.
- **Current state: no obligation is triggered.**
  - GPL-2.0 §0: running the program is not restricted, and private modification and use are not distribution.
  - The obligations of §1–§3 (keep the notices, provide or offer the corresponding source, license derived works
    under the GPL, no further restrictions) attach when copies are **distributed** ("conveyed").
- **What would trigger them:**
  1. distributing any upstream file together with the lab (vendoring, a container image, a tarball containing
     the external checkout);
  2. distributing `upstream_harness.py` itself while it is designed to run only as part of the same Python
     process as the GPL modules. The FSF treats such a combination as one work based on the Program. On a
     conservative reading, the harness would then need to be distributed under GPL-2.0-or-later or a compatible
     licence. **SHARC Lab currently declares no licence** (no LICENSE file), so this choice is still open;
  3. copying or adapting upstream code into any lab file. D-010 conditions then apply: keep the GPL-2.0 notice,
     record the upstream commit, and mark the component GPL-2.0.
- **Not affected:**
  - the encoder, writer, reader, cycle model and `reimpl_check.py`. `reimpl_check.py` re-implements behaviour
    from reading the code and copies no expression; only a reviewer can confirm that, so treat it as an item for
    a licence review before publication;
  - test outputs (data);
  - distributing `sharc_dis.py`, which would need the BSD-3 notice only.
- **Before any publication of the lab:** decide the harness licence or exclude the harness, and record the
  decision in DECISIONS.md.

## 8. G4 kernel modules (`writer/write_kernel_module.py`, D-031)

Binding interface: include/lab/MODULE-PACKAGING.md §4 with G4-A1 (§6), G4-A2 (§7), G4-A3 (§8) and G4-A4 (§9,
param routing through scratch words).

Pipeline: `lab-asm --format obj K.s > K.obj.json`, then
`write_kernel_module.py K.obj.json K.abi K.dsp [--json facts.json] [--trip WORD=N]`.
The kernel list is `kernels/modules.tsv` (name, source, abi, trips, pin, note). Adding a kernel is one row.
It holds the 4 own test sources (`kernels/kmod/*.s`, `*.abi`, sha256 pinned) and the 30 llvm `--module` sources
(`experimental/llvm-sharc/expected/module/*.s`; determinism checked, hashes not pinned), delayv included (G4-A4:
params d, step routed through scratch words `_priv + 17`, `+ 18`; 1730 bytes, syncCycles 29).
`clip_knee_abs` uses `clip_knee.abi`.

| item | value | evidence |
|---|---|---|
| input | lab.obj.v1: keys in order, schema/section/space, 12-digit words, relocs sorted, field = addend in the field width, signed addend range (Q-G4-7), `externs` = referenced names sorted (Q-G4-8) | MODULE-PACKAGING §3, §6 |
| symbols | imports EXT scnum 0: `input0..input<nIn-1>`, `ret_sync`. Defined STAT: `sync` seg_sync 0; `_out<j>` seg_mod 5 + j; `_priv` seg_mod 6 + nS + nIn (only with private words). Defined EXT: `<instance>.<slot>` per param_array (s.8.4) | §4 (DOC-3P loader facts §1) |
| seg_sync | object words. Defined-symbol fields are rewritten to `sym.value + addend` (sync: the internal offset; `_out<j>`: 5 + j; `_priv`: 6 + nS + nIn + k). Import fields stay = addend (0) | §1, FORMAT §4 |
| allowed sites | `ret_sync`: t2 Type 8 JUMP; `sync`: t2 Type 8, 0 ≤ k < n; `inputN`: t3 0xAE (read via I7), k = 0, N < nIn; `_out<j>`: t3 0xAE/0xAF, k = 0, j < nS; `_priv`: t3 Type 14 (0x10/0x11) or Type 17 into I/B, 0 ≤ k < §2 layout; k ≥ layout (scratch): Type 14 only. Anything else is refused | §2, §3, §9 |
| scratch words (G4-A4) | `_priv` offsets past the §2 layout. They must be exactly layout, layout + 1, … (no gap: an offset that leaves an unreferenced word between it and the layout is refused), every reference is Type 14, and each word has at least one Type 14 store (0x11) and one Type 14 load (0x10). Whether the load targets a DAG register and the store precedes it on every path is not checked (instruction selection; the value is the same) | §9 |
| seg_mod | `next 0, fnInit 0, fnSync (t4 → sync), fnAsync 0, changed 0`, nS sync-out words + 1 spare, nIn input words (t4 → inputN), private region in .abi order (state 1, state_array/param_array N, circ L buffer words + pointer), then the scratch words (0). Region size = max(§2 layout, highest referenced `_priv` offset + 1). No preset words (HYP-P2). All 0 except the circ pointer = `_priv.value + buffer offset` with a t4 relocation against `_priv` (G4-4). param_array words are 0 (G4-2, HYP-P4) | §4, §7 |
| seg_desc | `nIn, 0, nS, syncCycles, 0, flags 0`, then per pad (inputs = sync_in + param in slot order, then sync_out): i32 `0x8001, 0x80000000, 0x7FFFFFFF`; f32 `0x8002, 0xBF800000 (-1.0f), 0x3F800000 (1.0f)` | §4 (HYP-P1 params are pads, HYP-P3 ranges) |
| syncCycles | `max(flow_model bound, seg_sync length)`. The length floor keeps the upstream convention "syncCycles = seg_sync length" (FORMAT §8) as a lower bound and the reader's check; it only matters for kernels whose worst path skips code (clip_knee 17 → 18, clip_knee_abs 18 → 19) | CYCLES.md §5 |
| seg_name | `lab_<kernel>`, `SHARC Lab <kernel> kernel (original, sharc-kc)`, then per pad `<slot name>`, `<slot name> (<kind> <type>)` | names from the .abi; format chosen here (HYP, no vendor rule known) |
| facts JSON `layout` | `priv_base`; `priv_size` = whole private region (slots + scratch); `slot_words` = §2 layout; `scratch` = `[{"off": k, "seg_mod_word": priv_base + k}, …]` (empty without routed params); `private` = the slot list; `inputs`, `outputs` | §9 |
| determinism | timdat 0, no environment input; `module.kmod.build` builds twice with TZ / SOURCE_DATE_EPOCH changed and compares bytes | TEST |

Own test sources (all slot kinds between them; `module.kmod.build` checks the coverage):

| kernel | slots | control flow | bytes | syncCycles | sha256 (pinned) |
|---|---|---|---|---|---|
| kscalar | sync_in, param, state, sync_out | 2-word loop ×4, non-delayed conditional PC-relative jump | 1156 | 21 | `2c81f067…5a570f51` |
| karrays | sync_in, param_array 4, circ 4, state_array 3, sync_out f32 + i32 | circ via B0/L0/I0, Type 3/4 streams, loop ×4, non-delayed CALL/RTS, absolute internal `IF GE JUMP` (t2 → sync) | 1394 | 46 | `4e89a33e…042ea1` (1366, `04cc872d…5fe8b8` before the s.8.4 table symbol `karrays.c`) |
| kregloop | sync_in, param i32, sync_out | `LCNTR = R1` guarded to 1..255 (trip 7=255), Type 9 with ELSE | 1117 | 269 | `dd7d5094…89d2f843` |
| kroute | sync_in, 2 routed params i32 (d → M0, s → M1 via scratch `_priv + 10`, `+ 11`), param f32, circ 8, state, sync_out | straight line; routed M used as circ modify (Type 3), 3 DAG stalls | 1611 | 25 | `349f3757…93ec6f0d` |
| labmode1 (T2b, D-033; `kernels/labmode1.s`) | sync_out i32 `mode1` only | `DM(_out0, I7) = MODE1;` (contract v0.11 mode1_store, Type 15 UREG 0x7B, word `af7b00000000` + type-3 `_out0`), `JUMP ret_sync (DB); NOP; NOP;` | 823 | 5 | `ed85a348…bacc34ad4` |

Validation (TEST, every listed kernel):
- `module.kmod.reader`: `read_module.py MODULE --abi K.abi` reports no error. The reader (no writer code) checks every
  relocation site and form, field = sym.value + addend, the one exit (unconditional `JUMP ret_sync (DB)` with two
  delay slots, no longer required to be third from last: shaper2 has subroutines after it), internal targets inside
  seg_sync, the pads (types and f32 range), the seg_mod header and input relocations, the private region (all words
  0 except `_priv` pointers into the region), `_out<j>`/`_priv` symbol values, syncCycles ≥ length, and with
  `--abi` an independent re-reading of the .abi (pads, outputs, private size, circ pointer offsets, pad types and
  names).
- `module.kmod.inspector`: tools/module-inspector parses each module with no errors and both layout checks true.
- `module.kmod.negative`: 16 object, 4 writer and 6 .abi refusals; 5 scratch refusals on kroute (gap after a used
  scratch word, a referenced offset past the layout leaving a gap, scratch only in Type 17, never read, never
  written; each checked for its reason); 18 reader rejections of mutated modules (4 scratch: unreferenced word after
  the scratch words, Type 17 site, never read, non-zero); 9 link_image refusals (2 scratch: non-zero scratch word,
  `.abi` layout larger than the region) and `private.scratch` = null without `--abi`.
- `module.kmod.build` also checks the `.s` header `scratch <param> <off>` lines against `layout.scratch` and that the
  routed params are scalar params in `.abi` slot order; the header's `private words N` must equal the whole region,
  scratch words included (coordinator rule; delayv 19).
- `module.kmod.link` passes `--abi` and checks `private.slot_words` and `private.scratch` (offset, DM address) at the
  3 placements for both loaders.
- labgain.dsp and labnoop.dsp are unchanged (`module.writer.build`, `module.noop.build`, pinned hashes).
- labmode1 (T2b): `module.kmod.mode1_decode` links it on DSP 3 (slot 0xC0E4) and checks every linked word with
  `lab::v11::decode` (word 0 = mode1_store I7, imm = slot; v0.10 decode `unsupported`); `module.kmod.mode1_exec` runs it
  on `lab::v11::run` once the machine lane's v0.11 is in the tree (skips, 77, until then). The writer and reader accept
  any Type 15 DM write via I7 at an `_out<j>` site (top 0xAF), so no writer change was needed.

### 8.1 Local arrays (IR-SUBSET-V15.md s.3, sharc-kc `local` line)

- **`.abi` line `local <addr> <N>`.** Checked like `spill` and then the address is ignored: one line at most,
  `<addr>` and `<N>` decimal or `0x` hex up to 0xFFFFFFFF, N 1..1024 (V15 s.3; the spill limit is 256, V13 s.2),
  no wrap past 0xFFFFFFFF, no word in 0x10000-0x1FFFF, no slot word (both words of a sync pair, array, buffer
  and circ pointer words), no overlap with the spill area.
- **Local area.** In `--module` text the local words are `_priv + off` after the slot layout, the scratch words and
  the spill words. They are referenced by Type 14 `DM(_priv + k)` and by Type 17 `B/I = _priv + k` (an array base),
  and most are reached only through DAG registers (Type 3 premodify `DM(Mm, Ia)`, Type 4/15 streams). No relocation
  names them, so the object alone cannot size the area. The writer puts the area at the **lowest `_priv` offset past
  the layout that a Type 17 references** (the first DAG-addressed array; with no such Type 17, right after the last
  referenced offset) and makes it **N words** long. The words between the layout and the area are G4-A4 scratch
  words (contiguous, Type 14 only, written and read). Inside the area the references may leave gaps. A `_priv`
  offset at or past the area's end is refused ("_priv + k is past the local area"). Without a `local` line a
  Type 17 past the layout is refused as before (G4-A4). Local words start 0; their value does not matter (sharc-kc
  proves each is written before it is read in every sample, V15 s.4).
- The private region is `local off + N` words, which can be more than the `--module` header's `private words`
  (median5: 8 for 6 used, wavelut: 17 for 12): the area is reserved as declared, so a DAG access anywhere in it stays
  inside the module.
- facts `layout.local` = `{"off", "words", "seg_mod_word"}`. The reader re-reads the `local` line independently:
  the area is the last N private words, it must start where the rule above puts it, and its words may only be
  referenced by Type 14 or Type 17 (facts `private.local`).
- TEST: `module.writer.local` (median5, wavelut written; facts, reader, the header's Local words inside the area,
  syncCycles = max(cycles.tsv, words), determinism; modesel, drumsw and chordtab without an area),
  `module.writer.local.negative` (15 refused `.abi` lines, 4 accepted edges, 6 refused objects, 1 reader refusal),
  `module.loader.local_exec` (two placements, lab::v16, C reference).

### 8.2 MODE1 save word (IR-SUBSET-V16.md s.3, contract v0.17, sharc-kc `mode1save` line)

- **`.abi` line `mode1save <addr>`.** sharc-kc's refusals: a duplicate line, a missing or extra field, a bad number
  (decimal or `0x` hex up to 0xFFFFFFFF), an address in 0x10000-0x1FFFF, on a slot word (both words of a sync pair,
  array, buffer, circ pointer), in the spill area or in the local area. The address is then ignored.
- **Save word.** In `--module` text it is `_priv + k` after the slot layout, the routed-param scratch words and the
  spill words, and before the local area. The module header says `mode1save k`. It is the **last G4-A4 scratch word**:
  written once by Type 14 `DM(_priv + k) = MODE1` (0x117b...) and read by `MODE1 = DM(_priv + k)` (0x107b...), and
  touched by no other form. Refused: a MODE1 access without the line, MODE1 saved to or restored from several words, a
  save word that is not the last scratch word (the G4-A4 gap rule catches most), a word written twice or never read,
  another access to it, and a Type 18 word without a save word. A kernel without the sequence may carry the line;
  it then gets no save word (as sharc-kc). The word starts 0 like every scratch word. facts `layout.mode1save` =
  `{"off", "seg_mod_word"}`; the reader re-checks it (facts `private.mode1save`).
- **syncCycles.** The flow model covers Type 18 `BIT SET/CLR MODE1` and the Type 14 MODE1 load and store, 1 cycle each,
  no stall (HYP-C5, CYCLES.md). Over the 10 golden kernels the model equals expected/v16/cycles.tsv `sync_cycles_c17`.
- TEST: `module.writer.mode1` (10 golden kernels of expected/v16 written; save word = header = last scratch word,
  syncCycles = max(cycles.tsv c17, words), reader, determinism), `module.writer.mode1.negative` (12 refused and 4
  accepted `.abi` lines, the line on a kernel without the sequence, 6 refused and 1 accepted object edits, the
  stress13 save word moved, flow-model forms and refusals, 1 reader refusal), `module.loader.mode1_exec` (two
  placements on lab::v17 from MODE1 0x14FC against the absolute golden text: same error, steps, outputs, state and
  buffers; MODE1 0x14FC and nothing settling after each run; the save word holds 0x14FC).

### 8.3 Async inputs (`async_in`, module/ASYNC-PADS.md phase 1)

- **`.abi` slot:** `slot <n> <name> async_in <f32|i32|midi> <addr>` (6 fields; the syntax agreed with the llvm
  lane). `midi` is valid for async_in only. An async_in slot is a pad, numbered with sync_in and param in `.abi`
  order. Its address is a 1-word slot for the overlap checks.
- **seg_desc pad type:** `0x0001` i32 (0x80000000..0x7FFFFFFF), `0x0002` f32 (-1.0f..1.0f), `0x000E` midi
  (0..0xFFFFFFFF). `type & 0xC000 == 0` is what makes the pad async: the host gives it a 1-word cell and one `set`
  (DOC-3P pulsar_modules.py:57, :888-905).
- **Access form (check_site):** an async_in `input<i>` site must be Type 14 `Rn = DM(input<i>)`: type-3
  relocation, addend 0, top byte 0x10 and UREG column 0 (R0-R15 / F0-F15). The decoder lane answered OPEN-1
  (decoder.v17.type14_reloc, DOC/TEST): ADDR is bits 31-0, every address decodes to `dm_load_abs`, and sysmsg 6
  rewrites bits 15-0. Refused: `DM(input<i>, I7)`, DAG1 loads (0x101x-0x104x), the MODE1 load (0x107B), and stores.
  A sync_in or param site must stay Type 15 with I7 (0xAE), as before. The refusal now names the async_in form.
- facts `layout.inputs[*].kind` and `pad_type`. The reader decides by the pad type alone. An async input (0x0001 /
  0x0002 / 0x000E) needs Type 14 Rn sites; a sync input needs 0xAE sites. With `--abi`, the kinds must also match.
- numAsyncOut stays 0, with no seg_asyn and fnAsync 0. The seg_mod layout does not change, and modules without
  async_in keep their bytes.
- TEST: `module.writer.async` (kernels/kmod/kasync), `module.writer.async.negative` (7 edits: 5 refused, F and
  R15 loads accepted; 4 refused `.abi` lines; 1 reader refusal), `module.loader.async_exec` (two placements on
  lab::v16; each cell is a single readable word, so an I7 read faults; I7 0/1), and
  `module.loader.async_{value,wire}_fork[_old]` (loader model against f13e583 / 6a1f116).

### 8.4 Host-writable tables (param_array symbols, module/TABLES.md)

- **Symbol.** Each param_array slot gets one defined symbol `<instance>.<slot>`: storage class C_EXT (2), section
  seg_mod, value `priv_base + off` (the array's first private word, seg_mod vaddr 0), type 0, no aux entry.
  `instance` is the kernel name unless `--instance NAME` is given. Both parts are C identifiers
  (`[A-Za-z_][A-Za-z0-9_]*`), joined by one `.`. No identifier contains a dot, so a name never collides with
  `input<i>`, `ret_sync`, `sync`, `_out<j>` or `_priv`. It also stays unique when one module later holds several
  kernel instances: each instance gets its own prefix. Kernels without a param_array keep their bytes.
  karrays changes (1366 to 1394 bytes: one symbol entry and `karrays.c` in the string table).
- **Why C_EXT.** The pin's ModuleSetValue takes the first symbol with the exact name and class C_EXT. The symbol must
  be defined in a DM section that is loaded. The address is `section base + (value − vaddr) + index`. No module
  can link against it: the loader resolves imports against the OS and libraries only. DOC-3P: fork
  pulsar_modules.py:199-204 and :911-920, docs/module_loading.md §1.1, §2 and §5.
- **Native name match.** Fork docs/module_loading.md §1.1 says: "Names of 8 characters or fewer are compared with
  `strncmp(8)`". So a stored name of exactly 8 characters also matches any longer query that starts with it. The
  writer refuses a module in which one symbol starts with another symbol's 8-character name. An example is
  `--instance ret_sync`, which gives `ret_sync.table`. The reader refuses it too. The pin itself compares exact
  names.
- **N.** N is in the facts JSON: `layout.tables[] = {symbol, slot, type, off, n, seg_mod_word}`, plus
  `layout.instance`. The reader with `--abi` reports the same under `tables[].n`. The file has no field that the
  pin reads and that could hold N. The pin reads each symbol's name, value, scnum, sclass and numaux, and skips
  the aux entries unread (sc_decode.py:142-153). So N is not written into the .dsp.
- **Element e.** Element e is DM word `seg_mod + priv_base + off + e`, one 32-bit word per index (index is not
  scaled). The kernel only reads it (IR-SUBSET-V18 §3). Within a sample, a write between two reads can mix old and
  new elements.
- **Reader.** A defined symbol with a dot in its name must be C_EXT, in seg_mod, and on a private word. With
  `--abi`, there is exactly one such symbol per param_array, at `_priv + off`, and all of them share one instance.
- **Local area and MODE1 word (fix).** When no Type 17 points into the local area, the area now starts right after
  the MODE1 save word (IR-SUBSET-V16 s.3: the save word precedes the local area). Before this fix, ptable's Type 14
  transfer word `_priv + 17` was taken for a scratch word, and the module was refused. Without a MODE1 word, the
  old rule still applies. seq3 therefore still gets one spare private word (transfer word 18 is counted as
  scratch, and the local area is word 19). That costs nothing, but the size is one word too large. See
  TABLES.md, uncertainty.
- TEST:
  - `module.writer.tables.build`: ptable, seq3, chordstep and karrays, checking facts, the reader with and
    without `--abi`, `--instance` and determinism. No table symbol without a param_array.
  - `module.writer.tables.negative`: 6 writer refusals, 4 reader refusals, 1 accepted rename, two tables.
  - `module.loader.tables_fork[_old]`: the pin's module_set_value at two placements.
  - `module.loader.tables_exec[_fork]`: lab::v17 bit-exact with host C, with the table written through
    module_set_value.

### 8.5 Sync output pairs (`--output-pairs`, module/OUTPUT-PAIRS.md)

- **Problem.** The driver places declared sync output k at seg_mod `5 + 2nA + k` (fork pulsar_modules.py:296-297).
  Code writes it as `DM(_out<k>, I7)`, so outputs k and k + 1 share word `5 + k + 1`. A same-DSP reader that runs
  before the writer sees a neighbour's value every other sample (OUTPUT-PAIRS.md s.1).
- **Flag.** `--output-pairs` applies to kernels with 2 or more sync outputs and changes the layout as follows:
  - the declared nS is 2 nS in seg_desc;
  - `_out<j>` is STAT seg_mod `5 + 2j`, i.e. declared output 2j;
  - declared output 2j + 1 is the pair's second word: pad `<name>_w2`, long name `<name> 2nd word (unused)`, the
    same pad type;
  - the input words start at `6 + 2nS`, and `_priv` starts at `6 + 2nS + nIn`.
- **Facts.** `numSyncOut` is 2 nS, `output_pairs: true`, and `layout.outputs._out<j>.out_pad` is 2j.
- **Unchanged cases.** Without the flag, or with fewer than 2 outputs, the bytes are unchanged.
- **Reader.** It recognises the layout when there are 2 or more `_out<j>`, at `out_lo + 2j`, with
  numSyncOut = 2 × count. It checks the `_w2` names and pad types. With `--abi` it expands the outputs with their
  `_w2` pads.
- TEST:
  - `module.writer.outpairs`;
  - `module.writer.outpairs.negative` (4 reader refusals);
  - `module.loader.outpairs_graph[_old]`: 30 graphs built with the pin's Rack and run on lab::v17.
