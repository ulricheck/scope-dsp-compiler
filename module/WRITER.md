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
