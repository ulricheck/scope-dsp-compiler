# SCOPE DSP module container: field tables

Status 2026-12-26. Base `aad6c51`. **No row was verified against real module bytes** (none are available here).
Evidence:
- **DOC-3P**: third-party documentation, pinned (REPORT.md §1, S1 = faghy driver @ `ff06f21`).
- **OBS-cat**: consistent with the private catalog exports (aggregate only).
- **HYP**: hypothesis (falsifier in REPORT.md §3.2).
- **UNK**: unknown.

All container integers are little-endian. Section *contents* are big-endian DSP words. Offsets are bytes from the start of the decoded COFF. For `SC`/`XG` files the bytes after offset 2 are scrambled. Decoding them is a protection measure, **out of scope, not done**.

## 1. File header (offset 0, 20 bytes)

| off | size | type | field | meaning | evidence |
|---|---|---|---|---|---|
| 0 | 2 | u16 | magic | 0x521c plain ADI 21k COFF; 'SC' 0x4353 / 'XG' 0x4758 scrambled | DOC-3P S1a §3 |
| 2 | 2 | u16 | nscns | section count (< 0x100) | DOC-3P S1a §3 |
| 4 | 4 | u32 | timdat | time_t build time (2008-08 modules, 2010-11 OS images in S1's corpus) | DOC-3P S1a §3 |
| 8 | 4 | u32 | symptr | file offset of the symbol table | DOC-3P |
| 12 | 4 | u32 | nsyms | symbol entries including aux | DOC-3P |
| 16 | 2 | u16 | opthdr | optional header size; 16 in SCOPE files | DOC-3P |
| 18 | 2 | u16 | flags | 0x0003 linked `.21k`; 0 relocatable `.dsp/.ol`; 0x4000 "satellite" (never on Pulsar2) | DOC-3P S1a §3, S1b §1.1 |

## 2. Optional header (offset 0x14, `opthdr` bytes)

| off | size | field | meaning | evidence |
|---|---|---|---|---|
| 0x14 | 16 | – | holds the scrambling key in SCOPE files. **Protection; content not described here.** For plain files: UNK. | DOC-3P S1a §1 (noted only) |

## 3. Section header (offset 0x14 + opthdr + 40·i)

| off | size | type | field | meaning | evidence |
|---|---|---|---|---|---|
| +0 | 8 | char[8] | name | `seg_*`, NUL-padded | DOC-3P |
| +8 | 4 | u32 | paddr | word address; 0 in relocatable objects; the loader writes the new base | DOC-3P S1a §3, S1b §1.1 |
| +12 | 4 | u32 | vaddr | original word base | DOC-3P |
| +16 | 4 | u32 | size | **bytes**; divisible by the word size | DOC-3P (corpus check by S1) |
| +20 | 4 | u32 | scnptr | file offset of the raw data | DOC-3P |
| +24 | 4 | u32 | relptr | file offset of the relocations | DOC-3P |
| +28 | 4 | u32 | lnnoptr | line numbers (unused?) | UNK |
| +32 | 2 | u16 | nreloc | relocation count | DOC-3P |
| +34 | 2 | u16 | nlnno | line-number count | UNK |
| +36 | 4 | u32 | flags | bit0 = PM (6-byte words), bit1 = DM (5-byte words) | DOC-3P |

The layout check documented by S1 is header + opthdr + 40·nscns == first scnptr, with the string table ending at EOF. `modinspect.py` reports both checks (TEST on synthetic data only).

## 4. Relocation entry (10 bytes, at relptr)

| off | size | type | field | meaning | evidence |
|---|---|---|---|---|---|
| +0 | 4 | u32 | vaddr | word offset within the section | DOC-3P |
| +4 | 4 | u32 | symndx | symbol index | DOC-3P |
| +8 | 2 | u16 | type | 2: PM bytes 3..5, abs 24-bit; 3: PM bytes 2..5, 32-bit; 4: DM bytes 0..3, 32-bit; 6: PM bytes 3..5, PC-relative 24-bit | DOC-3P S1a §3, S1b §1.2 |

The addend is the field minus the symbol value for defined symbols, or the raw field for undefined ones (DOC-3P S1b §1.2). Corpus counts per S1: t4 16,798, t3 15,670, t2 6,285, t6 702.

## 5. Symbol entry (18 bytes, at symptr) and string table

| off | size | type | field | meaning | evidence |
|---|---|---|---|---|---|
| +0 | 8 | char[8] or {u32 0, u32 stroff} | name | long names live in the string table | DOC-3P |
| +8 | 4 | u32 | value | word offset/address | DOC-3P |
| +12 | 2 | i16 | scnum | 1-based; 0 = undefined import (`os_sendmsgPX2`, `inputN`, library symbols) | DOC-3P |
| +14 | 2 | u16 | type | – | UNK |
| +16 | 1 | u8 | sclass | 2 = EXT, 3 = STATIC | DOC-3P |
| +17 | 1 | u8 | numaux | aux entries that follow | DOC-3P |

String table: a u32 total length (including itself), then NUL-terminated names, ending exactly at EOF (DOC-3P). Name matching is case-sensitive; names of 8 characters or fewer compare with strncmp(8) (DOC-3P S1b §1.1).

## 6. Sections of a `.dsp` module

| section | space | to DSP | lifetime | content | evidence |
|---|---|---|---|---|---|
| seg_mod | DM | yes | per instance | module struct (§7) | DOC-3P S1b §1.4, §2 |
| seg_desc | DM | no | host | descriptor (§8) | DOC-3P S1b §4.1 |
| seg_name | DM | no | host | one char per word (low byte / byte 3), NUL-separated strings | DOC-3P S1b §4.1, S1a §3 |
| seg_sync | PM | yes | per instance | straight-line sync code ending `JUMP ret_sync (DB)` + 2 delay slots | DOC-3P S1b §2 |
| seg_asyn | PM | yes | per class | async code, called with I0 = module | DOC-3P |
| seg_pmco, seg_exit | PM | yes | per class | shared code, exit hook | DOC-3P |
| seg_dmda (dmd2/dmd3) | DM | yes | per class | shared data | DOC-3P |
| seg_init / seg_inda | PM / DM | yes | temporary | fnInit code/data, freed after activation | DOC-3P |
| seg_id | – | no | host | licence check input. **Protection: out of scope.** | DOC-3P (noted only) |
| seg_info, seg_attr, seg_junc, seg_cfg, seg_md, seg_mod2/3, sram_* | – / DM | mostly host | – | named only | UNK |

`.ol` libraries have `seg_desc` (3 words: syncCycles, asyncCycles, flags), `seg_dmda`, `seg_init`, `seg_exit` and optionally `seg_pmco`/`seg_exda`. Only `seg_pmco`/`seg_dmda` EXT symbols are exported (DOC-3P S1a §3, S1b §1.3).

## 7. `seg_mod` layout (DM word indices; nA = numAsyncOut, nS = numSyncOut)

| word | field | evidence |
|---|---|---|
| 0 | next (chain link) | DOC-3P S1b §2 [C] |
| 1 | fnInit → seg_init | DOC-3P [C] |
| 2 | fnSync → seg_sync | DOC-3P [C] |
| 3 | fnAsync (0 = none) | DOC-3P [C] |
| 4 | reserved / "changed" | DOC-3P [L] |
| 5+2k | asyncOut[k] value | DOC-3P [C] |
| 6+2k | asyncOut[k] export word = (n<<20) \| headerListAddr | DOC-3P [C] |
| 5+2nA+j | syncOut[j], nS words + 1 spare | DOC-3P [C] |
| 6+2nA+nS+i | input[i] = DM address of the source (type-4 reloc to `inputN`, default `_null`) | DOC-3P [C] |
| 6+2nA+nS+numIn+… | preset parameter words, then private state | DOC-3P [L] / UNK |

## 8. `seg_desc` layout (top 32 bits of each DM word)

| word | field | catalog field | evidence |
|---|---|---|---|
| 0 | numIn | len(inputs) | DOC-3P; OBS-cat consistent |
| 1 | numAsyncOut | outputs with sync=false (listed first) | DOC-3P; OBS-cat order 79/79 |
| 2 | numSyncOut | outputs with sync=true | DOC-3P |
| 3 | syncCycles (= seg_sync length) | `cycles` | DOC-3P; OBS-cat / HYP H2 |
| 4 | asyncCycles | not exported | DOC-3P |
| 5 | flags | `fixed_dsp` = ((flags>>17)&0xF)−1 | DOC-3P S1d §4.1; OBS-cat |
| 6+3p, 7+3p, 8+3p | pad p: type, min, max | inputs[].type/min/max | DOC-3P; OBS-cat |
| after pads | 2–3 board words if flags & 0x01000000 | – | DOC-3P |

### 8.1 Module flags bits (`seg_desc[5]`)

| bits | meaning | evidence |
|---|---|---|
| 0x20000000 | one instance per board | DOC-3P S1d §4.1 |
| 0x01000000 | extra plate/board words follow the pads | DOC-3P |
| 0x001E0000 | fixed DSP + 1 (0 = free, 0xF = by plate) | DOC-3P; OBS-cat |
| 0x00400000 | polyphonic `VoiceDef` substitution | DOC-3P S1c §1.4 |
| 0x40000000 | DSP id 0xE (special) | DOC-3P |
| 0x01, 0x02, 0x40 | OR'ed in by the host: has sync / has async / loaded | DOC-3P S1b §4.1 |
| others | – | UNK |

### 8.2 Pad type word

| bits | meaning | catalog count (13,072 inputs) | evidence |
|---|---|---|---|
| 0xC000 ≠ 0 (bit 15 seen) | sync pad (2-word double-buffered pair) | 5,678 | DOC-3P; OBS-cat 100 % match with `sync` |
| low nibble 1 | integer / fix 1.31 word | 8,191 | DOC-3P S1c §3.4; OBS-cat integer bounds |
| low nibble 2 | IEEE-754 single bit pattern | 4,686 (4,610 with ±1.0f bounds) | DOC-3P S1c §3.4; OBS-cat |
| low nibble 5 | string (S1b) | 0 | DOC-3P, conflicts with S1c; not observed |
| low nibble 0xE | event/MIDI word? | 195 (all async, bounds 0..0xFFFFFFFF) | HYP H3 |
| 0x40000000 | host-writable output | 0 (inputs only in the catalog) | DOC-3P |
| bit 13 (0x2000), bits 16–31 | attributes | 1,244 / 464 | UNK, HYP H4 |
| min/max | raw 32-bit words (int32 or float bits); `min > max` in 226 rows | – | DOC-3P [L]; HYP H5 |

## 9. Generic inspector output

`tools/module-inspector/modinspect.py` reports these fields without knowledge of any vendor layout:
- size, sha256 and magic;
- entropy overall and per block;
- strings, and strided strings (one character per 4-, 5- or 6-byte word);
- stride-4/5/6 column entropy and zero-word counts;
- chunk chains.

It parses §1/§3/§4/§5 **only for the plain 0x521c magic**, with bounds and count caps. It never decodes `SC`/`XG`/`S3`.
