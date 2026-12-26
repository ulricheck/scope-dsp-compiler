# A5: SCOPE module format research report

Worker: A5 module-format · branch `lab/module-format` · base `aad6c51` · 2026-12-26

## 0. Summary

- **No module file was inspected.** This server holds no `.dsp`/`.ol`/`.21k`/`.dev` file, no SDK and no firmware, and none was obtained. Every format statement below comes from a public third-party source or from the private catalog exports. Nothing has been reproduced on real bytes.
- **The only detailed public description** is the GPL-2.0 Linux driver repository by faghy (S1). It describes SCOPE DSP modules (`.dsp`), libraries (`.ol`) and DSP OS images (`.21k`) as **Analog Devices 21k (SHARC) COFF objects** wrapped in a byte-wise scrambling layer with magic `SC` or `XG`. Inside are named sections: `seg_mod`, `seg_desc`, `seg_name`, `seg_sync`, `seg_asyn`, `seg_init`, `seg_pmco`, `seg_dmda`, `seg_id`, and others. PM words are 6 bytes big-endian, DM words are 5 bytes big-endian. There are four relocation types (2, 3, 4, 6). Imports resolve against the OS image, `.ol` libraries and the `inputN` pins.
- **The scrambling layer is a protection measure.** It is out of scope, was not reproduced and was not circumvented. The same applies to `seg_id` (licence check), the licence-unlock path, `.v5` key files and the scrambled `S3` container used for `.dev/.mdl/.pre/.pro`. The inspector identifies these magics and stops there.
- **The private catalog agrees with the published descriptor layout:**
  - On every input pad, `sync == (type & 0xC000) != 0` (13,072/13,072).
  - Async outputs always come before sync outputs (79/79 mixed modules).
  - Low type nibble 2 goes with IEEE-754 bit-pattern bounds of ±1.0 (4,610/4,686).
  - The `fixed_dsp` values match `((flags>>17)&0xF)-1`, including the sentinel 14.
  - The free PM/DM word counts for DSPs 3–5 match the published OS heap tables exactly, and DSP0/DSP1 usage matches exactly too.
  - **Caveat:** the exports were most likely produced by the daemon built on the same parser, so these checks show internal consistency. They are not an independent reading of module bytes (§4).
- **Bottom line for G4:** the container and loader are well described by one secondary source. Authoring a loadable module would still need the protection layer and the licence path, both out of scope. P1 artifact: an authorized, unprotected (plain `0x521c`) module or SDK example (ARTIFACT-REQUESTS.md).

## 1. Sources (accessed 2026-12-26)

| id | source | status | use |
|---|---|---|---|
| S1 | https://github.com/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver, commit `ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd` (2026-12-19), `packaging/VERSION` 0.6.1, GPL-2.0 | public, used (read only, cloned into session scratch, not vendored) | primary format description (secondary to the vendor) |
| S1a | `docs/sc_format.md` sha256 `0c339ec425465e0da188d89404407324e66fbda7fbf851a2e59058ba0782e1bb` | §1, §3, §4 used; §2 (descrambling algorithm and keys) **deliberately not used or reproduced** | COFF container, sections, relocations, symbols |
| S1b | `docs/module_loading.md` sha256 `2ab276ed9ef7ce20411d9bb2ea9fd4899a5850e669355bafa83264ceb61bab0e` | used | seg_mod/seg_desc/seg_name layout, heaps, link order, chains, pad semantics |
| S1c | `docs/device_format.md` sha256 `fd3de6816de754173e4318dba1abda5ce7b30a71f2db33f3770f39b86940acfb` | §1.2–1.4, §2.1, §3.4 used; §1.5 licence atoms noted only | atom → `.dsp` name binding, pad order, units, fixed DSP |
| S1d | `docs/io_format.md` (same commit) | §0, §2.1, §4.1 used; §1.2 scrambled deflate noted only | descriptor flags table, S3 container existence |
| S1x | `tools/sc_decode.py`, `tools/pulsar_license.py`, `docs/presets_license.md §L` | **not used** (descrambler and licence-unlock code) | – |
| S2 | https://pulsar.faghy.it/ | public, no format content | release history only (v0.2.0–v0.6.1, Oct 2026) |
| S3 | https://forums.scopeusers.com/viewtopic.php?p=11749 (Aug 2001) | public forum | a moderator quotes the Creamware site: the "DSP SDK" imports "SHARC DSP object code into SCOPE". Consistent with modules being ADI COFF objects (DOC-weak). |
| S4 | forums.scopeusers.com p=283968, p=168489 ("Scope SDK Learning Curve", "sdk example?") | search-engine snippets only; the TLS fetch failed | per those snippets, the SCOPE SDK is a high-level, graphical, Java-like environment, and native atoms came from a separate DSP kit for registered third-party developers. Not verified. |
| S5 | https://en.wikipedia.org/wiki/Sonic_Core | public | Sonic Core continued the Creamware SCOPE platform from 2007 |
| – | Vendor installers, the "decompiled" Ghidra output referenced by S1 (not in the repo), leaked SDKs, cracked tools | **not used** | – |

There is no vendor-published SDK or format document on the public web. S1 states that it was produced by reverse engineering SCOPE 5.1 (Ghidra on `Sim2k.dll`, `base.dll` and others), and the legal status of that work is the author's concern. We use only S1's prose descriptions, as a secondary source. We copy no code from it and no file contents.

## 2. Evidence labels used here

SPEC.md defines DOC/OBS/TEST/HYP. This report adds two refinements:

- **DOC-3P**: a statement documented by a pinned third-party source (S1 commit + file sha256 + section). It is *not* a vendor manual and has *not* been reproduced by us. S1's own labels ([C] read from code, [L] likely, [?] guess, [V] corpus-verified) are kept where relevant.
- **OBS-cat**: a dated observation in the private 24-Dec catalog exports (`dsp-catalog.json`, `device-catalog.json`, `baseline-status.json`). The files are not tracked, and only aggregates are reported.
- **TEST**: a property of our own tool on our own synthetic fixtures (see HANDOFF.md). It says nothing about real module files.

## 3. Findings

### 3.1 CONFIRMED by a documented source (DOC-3P) and consistent with the catalog (OBS-cat)

| topic | statement | evidence |
|---|---|---|
| file kinds | `.dsp` = relocatable module, `.ol` = relocatable library ("init overlay"), `.21k` = linked absolute DSP OS image (`puls2os0..5`) | DOC-3P S1a §3 |
| container | Little-endian COFF with a 20-byte file header, an optional header (16 bytes), 40-byte section headers, 10-byte relocations, 18-byte symbols and a string table ending exactly at EOF. Plain ADI magic `0x521c`; scrambled variants `SC` (0x4353) and `XG` (0x4758). | DOC-3P S1a §1, §3 ([C], corpus check of 1,217 files by S1) |
| word storage | Section flag bit 0 = PM, 48-bit words stored as 6 bytes big-endian. Bit 1 = DM, 40-bit words as 5 bytes big-endian, with the 32-bit value in bytes 0..3. | DOC-3P S1a §3 |
| addresses | Relocatable objects have paddr = vaddr = 0. The loader chooses bases first-fit in the PM heap 0x8000–0x97FF and the DM heap 0xC400–0xDFFF, minus the OS sections. | DOC-3P S1b §1.4. OBS-cat: the free PM/DM counts of the empty DSP3/4/5 equal S1b's per-OS free table exactly (5473/6794, 5388/6790, 5354/6784). |
| relocations | Types 2 (24-bit absolute in PM bytes 3..5), 3 (32-bit in PM bytes 2..5), 4 (32-bit DM data word), 6 (24-bit PC-relative). Any other type is a loader error. | DOC-3P S1a §3, S1b §1.2 |
| imports | Undefined symbols resolve, in order, against the module's `inputN` pins (unconnected = OS `_null`), OS EXT symbols, then `seg_pmco`/`seg_dmda` EXT symbols of `.ol` libraries already on that DSP. There is no module-to-module linking. | DOC-3P S1b §1.3 |
| segments to DSP | `seg_mod`, `seg_sync` per instance; `seg_pmco/asyn/exit/dmda` per class (shared, refcounted); `seg_init/inda` temporary. Host-only: `seg_desc, seg_name, seg_info, seg_id, seg_attr, seg_junc, seg_cfg, seg_md`. | DOC-3P S1b §1.4 table |
| identifiers | `seg_name` holds one character per DM word, NUL-separated. String 0 = short name, 1 = long name, then a short/long pair per pad. Device atoms bind by short name, long name or file stem (case-insensitive). | DOC-3P S1b §4.1, S1c §1.2. OBS-cat: the snapshot module `P2_AINIT.dsp` has short `p2ANl`, long `P-Plate Analog Init Loader`, as in S1b §1.5 / S1d §4.1. Only 555/1,098 catalog names equal the file stem, so the binding cannot assume the file name. |
| pad descriptor | `seg_desc` words: numIn, numAsyncOut, numSyncOut, syncCycles, asyncCycles, flags, then `{type,min,max}` per pad. Order: inputs, async outputs, sync outputs. `type & 0xC000` ≠ 0 = sync pad. | DOC-3P S1b §4.1. OBS-cat: sync flag ⇔ `type&0xC000` on 13,072/13,072 inputs; async-before-sync output order in 79/79 modules with mixed outputs. |
| float pads | A low type nibble of 2 marks an IEEE single (bit pattern), 1 marks an integer/fix word (S1c §3.4). S1b says "1 = scalar, 5 = string": this is a **discrepancy between S1's own documents**, kept visible. | OBS-cat: of 4,686 nibble-2 inputs, 4,610 have min/max = 0xBF800000/0x3F800000 or 0/0x3F800000 (±1.0f). All 8,191 nibble-1 inputs have integer bounds. No pad has nibble 5. |
| fixed DSP | `((flags >> 17) & 0xF) - 1`; 0 = free, 0xF = choose via plate (shown as 14) | DOC-3P S1d §4.1. OBS-cat: `fixed_dsp` ∈ {None ×919, 0–7, 14 ×3}, and 14 appears only on TCDEST/TCREAD/VRCmon. |
| cycles | `syncCycles` = `seg_sync` length (straight-line code). The catalog `cycles` behaves like syncCycles. | DOC-3P S1b §4.1. OBS-cat: 341/348 modules without sync pads report 0 cycles, against 19/750 with sync pads. Snapshot DSP1 load 57 = 11 + 8 + 4·7 + 2·5 (P2_ANO, P2_ANI, 4×LINVOL, 2×ADD2N), and S1b lists P2_ANO `seg_sync` = 11 instructions. |
| per-instance PM | Each instance gets its own `seg_sync`. Libraries are pulled in once per DSP. | OBS-cat: DSP1 PM used = 108 = 57 (sync words) + 51 (P2_IO.ol pmco 34 + exit 17, S1b §1.5). DSP0 PM used 34 = PINIT.ol exit, DM used 9 = PINIT dmda 1 + P2_AINIT seg_mod 8 (S1b §1.5 listing). Assumes OS image index = DSP index, as S1a calls "probably". |
| parameters | Parameters are async input pads holding a raw 32-bit value. Scaling happens host-side: Unit 1 = phase increment, F/fs·2³²; Unit 2 = samples at 48 kHz; gains fix 1.31. | DOC-3P S1b §5, S1c §3.4 |
| init/state | `seg_mod` = {next, fnInit, fnSync, fnAsync, changed, asyncOut pairs, syncOut words (+1 spare), input pointers, preset words [L], private state}. `fnInit` runs once on add; init memory is then freed. Sync signals are double-buffered 2-word pairs selected by I7 = wclk & 1. | DOC-3P S1b §2 (partly [L]) |

### 3.2 HYPOTHESES (HYP, each with a falsifying experiment)

| id | hypothesis | falsifying experiment |
|---|---|---|
| H1 | The catalog exporter derived `sync`, `fixed_dsp`, `cycles` and pad order with S1's parser. The §3.1 agreement is then internal consistency, not independent confirmation. | Run `modinspect.py` and an independent COFF reader on an authorized **plain** module (A1), and compare `seg_desc` words against the catalog row. |
| H2 | Catalog `cycles` = `seg_desc[3]` (syncCycles), excluding asyncCycles. | Find a module with non-empty `seg_asyn` in A1/A2 and compare `seg_desc[3]`, `seg_desc[4]` and the catalog value. |
| H3 | Low type nibble 0xE (195 inputs, all async, bounds 0..0xFFFFFFFF, mostly FIFO2MIDI/MIDI MultiMerge) marks a MIDI/event word. | Find a nibble-0xE pad in A1 SDK docs or an authorized descriptor, and check its documented type. |
| H4 | Type bits above 16 (464 inputs in 92 modules, e.g. 0x80002001, 0x20008001, 0x100002) are attribute flags orthogonal to the sync/float bits. Bit 13 (0x2000, 1,244 pads) has no stated meaning. | Look for a documented type-bit table (A2), or vary one flag in an owner-authored module (A3) and observe the host UI/behaviour. |
| H5 | `min > max` integer bounds (226 inputs, e.g. 0/‑1) are unsigned ranges stored as signed int32. | Check the A2 documentation, or check that host knobs on such pads span 0..2³²‑1. |
| H6 | Only the 19 files beyond the catalog's 1,098 explain the 1,117-file corpus cited by S1 (cache/recursion, see STUDIOPC-analysis). | Compare the filename list against a directory listing under the owner's supervision. |
| H7 | Generations: `SC` and `XG` scrambling variants carry the same COFF payload layout. `PULS_*` (Pulsar 1) and Xite/"satellite" modules (COFF flag 0x4000, S1b §1.1) differ in loader handling, not container layout. | Owner-supplied plain examples from each family (A1/A4). Compare header flags, section sets and relocation types. |
| H8 | The pad min/max in `seg_desc` are the values the catalog reports. Outputs also carry type/min/max that the catalog export drops. | Inspect `seg_desc` of an authorized module; count words = 6 + 3·(nIn+nA+nS) (+3 if flags & 0x01000000). |

### 3.3 UNKNOWN

- The format of `seg_info`, `seg_attr`, `seg_junc`, `seg_cfg`, `seg_md` and `seg_mod2/3`, `sram_*` (named in S1, not described).
- The preset-word region of `seg_mod` (S1b marks it [L]), and the full `seg_mod` private-state conventions.
- The polyphonic `VoiceDef` substitution rule beyond its existence (flag 0x400000).
- Whether modules from earlier SCOPE releases (pre-5.x, Pulsar 1 era, XTC/Xite) share the 2008-built COFF layout. S1 saw only timestamps of 2008-08 (`.dsp/.ol`) and 2010-11 (`.21k`) from one 5.1 install.
- Any vendor-defined versioning field inside a module. The COFF timestamp is the only date seen.
- The scrambled layer's role beyond obfuscation, and the `seg_id` licence semantics: **out of scope, not investigated**.
- The `.dev`/`.mdl`/`.pre` object schema at field level. S1c/S1d describe it, but the container is scrambled (S3) and therefore out of scope for direct inspection here.

### 3.4 Generation and variant differences (as documented)

| variant | documented difference | evidence |
|---|---|---|
| plain ADI COFF `0x521c` | accepted by the loader; no scrambling | DOC-3P S1a §1 |
| `SC` (1,210 of 1,217 files in S1's corpus) | scrambled, mode 1 | DOC-3P S1a §2 (algorithm not used) |
| `XG` (7 files, e.g. SAITE2N, SPLADSP3) | scrambled, mode 2 | DOC-3P S1a §2 |
| OS images `puls2os0..5` | linked, absolute, 4 sections; os4/os5 shift PM code; os1/2/3 shift DM by −1. 12 `uc*` MIDI modules need os5. | DOC-3P S1a §5, S1b §0/§6 |
| Pulsar 1 `PULS_*`, Xite/satellite, TCDEST/midi2pc | 43 of 1,117 modules do not link on puls2os0; satellite flag 0x4000 is never set on Pulsar2 files | DOC-3P S1b §1.1, §6 |
| Xite boards | SPI boot path and SDRAM delay modules (`xite_sdram_delay*.dsp`) | DOC-3P S1 docs/boot_sequence.md, docs/pc_delay.md (mention only) |

## 4. Correlation with the catalog: method and limits

All figures were computed read-only from `/home/ecku/projects/sharc-lab/reference/*.json` on 2026-12-26, with Python 3 and no copies made. The catalog has 1,098 `.dsp` entries with fields `file, name, long, cycles, fixed_dsp, inputs[name,long,sync,type,min,max], outputs[name,long,sync]`. There are 17,974 pads: 13,072 inputs and 4,902 outputs, of which 5,213 inputs and 534 outputs are unnamed. The maximum is 384 inputs and 170 outputs per module. One module has no pads. Cycles range from 0 to 3,250 (median 11, 360 zero). Example identifiers: `LINVOL.dsp`/`LinVol`/7 cycles/2 in/1 out; `MMF12S.dsp`/26 cycles; `P2_AINIT.dsp`/`p2ANl`.

Limits:
- **H1 (circularity).** The exporter runs on STUDIOPC with the driver 0.6.1 stack. It almost certainly applies S1's rules. Agreements of the form "field X equals rule(Y)", with both X and Y produced by the exporter, are therefore weak. The more informative checks relate raw file values to each other, and are less circular:
  - type nibble ↔ float-pattern bounds;
  - free memory ↔ the published OS layout;
  - DSP1 cycle sum ↔ the documented seg_sync length.
- The catalog has no section sizes, relocation counts or flags words. These cannot be correlated.

## 5. Protection mechanisms (noted only)

S1 documents the following:
- a byte-wise scrambling layer on `.dsp/.ol/.21k` (`SC`/`XG`);
- a scrambled deflate inside the `S3` container of `.dev/.mdl/.pre/.pro`;
- licence atoms whose async code is enabled only by a board-computed unlock word derived from `seg_id` and the owner's `.v5` key file.

All three are **out of scope and not circumvented**. This work contains no algorithm, key, or decoded output for them. The inspector recognises the magics and stops. A test (`module_inspector.scrambled_not_decoded`) guards against a descrambler being added. Any future analysis of real vendor modules requires the owner to supply plain, authorized material (ARTIFACT-REQUESTS.md A1/A3), or an explicit written authorization decision that is out of this worker's remit.

## 6. Implications for G3/G4

- **G3 (ISA work):** if the S1 description holds, PM code is stored as 6-byte big-endian words, so a lab decoder fed from modules must byte-swap nothing and only slice 6-byte words. Relocated fields sit in the low 24/32 bits of a word, so decoded immediates of unrelocated code are addends, not addresses.
- **G4 (original kernels):** a minimal module needs at least:
  - `seg_mod`;
  - `seg_desc` (with consistent cycle counts);
  - `seg_name`;
  - `seg_sync`, ending in a relocatable `JUMP ret_sync (DB)` plus 2 delay slots;
  - type-4 relocations to `inputN`.

  Whether the loader accepts a **plain** `0x521c` file is DOC-3P (S1a §1, "also knows 0x521c") but untested on hardware. That is the cheapest feasibility question for G4. It needs an owner-run trial under G5 rules, not this worker.
