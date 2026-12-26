# A6 — SCOPE runtime architecture: report

Worker: A6 runtime (branch `lab/runtime`, base `aad6c51`). Date: 2026-12-26.
Scope: the Linux snd-pulsar ecosystem and the SCOPE execution model, read from public sources only.
I did not build, install or run anything from the upstream repository. I did not contact any live system.
I did not download or analyse any vendor binary.

## 0. Sources and how claims are tagged

| key | source | pin |
|---|---|---|
| **U** | https://github.com/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver | commit `ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd` (main, 2026-12-19) |
| U@0.6.1 | same repo, tag `v0.6.1` | commit `36bcc392614a180bc514b28e8a052850f49b3b11` (2026-10-15); release asset `snd-pulsar_0.6.1_all.deb` published 2026-10-15T15:51Z |
| **W** | https://pulsar.faghy.it/ | fetched 2026-12-26 |
| **ADI-UM** | ADSP-21065L SHARC DSP User's Manual, Rev 2.0, July 2003, sha256 `f13a9673…5efb5ef` (matches `manuals.sha256`) | |
| **ADI-TR** | ADSP-21065L SHARC DSP Technical Reference, Rev 2.0, July 2003, sha256 `2395faeb…4c69` (matches) | |
| **ADI-LNK** | VisualDSP++ 5.0 Linker and Utilities Manual, Rev 3.5, Jan 2011, sha256 `8c7d6d73…85d8` (matches) | |
| **OBS-S** | private export `reference/baseline-status.json`, sha256 `1557ffa2…2803` (24 Dec 2026 snapshot, pulsard `status` reply) | read-only, untrusted |
| **OBS-A** | private export `reference/STUDIOPC-analysis.md`, sha256 `214990c7…7b00` | read-only, untrusted |
| HC | Harmony Central news item "SCOPE SDK Being Made Available at No Cost" (https://www.harmonycentral.com/news/uncategorized/scope-sdk-being-made-available-at-no-cost-r27370/) | page returned HTTP 403. Only the search-engine summary was seen. Secondary. |

Citation form: `U:path#Lx-Ly` means `https://github.com/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver/blob/ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd/path#Lx-Ly`.

Evidence classes, following SPEC.md:
- **DOC-ADI**: a manual page, with the revision and hash above.
- **DOC-UP**: an upstream source or document line. This is a *secondary* source. Its own notes say they come from
  reverse engineering the Windows SCOPE 5.1 binaries (`Sim2k.dll`, `scScope.sys`) and from disassembling the DSP OS
  images (U:README.md#L9-L11). I did **not** independently verify any DOC-UP claim about proprietary behaviour.
  I did verify the claims about the *open-source code itself*, for example "pulsard accepts only basenames in its
  DSP dir", by reading that code at the pinned commit.
- **OBS**: the private 24 Dec export. It is correlated here but not copied.
- **HYP**: my inference. Each one names the experiment that would falsify it.
- **TEST**: none. This lane is documentation-only and added no executable tests.

Upstream uses its own sub-tags inside DOC-UP: [C] for code read, [V] for verified, [L] for likely and [?] for a
guess. This report keeps them. A DOC-UP[L] claim is weaker than a DOC-UP[C] claim.

### Version pin: 0.6.1 vs HEAD
- `v0.6.1` = `36bcc39`. Only four commits follow it on main up to `ff06f21`: `107a8bf`, `d593f7a`, `bad3d43` and
  `ff06f21`.
- `git diff v0.6.1 ff06f21` touches 36 files (+42/−244). It adds copyright headers, changes MODULE_AUTHOR and the
  deb maintainer, removes absolute local paths in two doc lines, and stops tracking a 237-line `CLAUDE.md`.
- **The diff changes no functional code** (DOC-UP, verified by reading the diff).
- Source-file line numbers at `ff06f21` are shifted by +1 relative to `v0.6.1`, because each source file gains one
  copyright line. The `docs/*.md` line numbers are unchanged.
- OBS-A states that STUDIOPC ran "snd-pulsar 0.6.1" at 48 kHz (OBS-A line 3). The pinned behaviour is therefore
  `v0.6.1` = `ff06f21` minus metadata.
- Earlier tags: v0.2.0 `dbd0994`, v0.3.0 `8d81d12`, v0.5.1 `3b92821` and v0.6.0 `e384d43`. All were committed
  between 2026-10-07 and 2026-10-08.
- There is one PR (#1, closed) and one open issue (#4, a Luna II question).

## 1. Component classification

| component | status | evidence |
|---|---|---|
| `snd-pulsar.ko` (pulsar_core/hwdep/pcm/mixer/delay/dsp.c) | **open source**, GPL-2.0-or-later | U:pulsar_core.c#L21, U:README.md#L139-L143 |
| userspace loader / linker / daemon / GUI (`tools/*.py`) | **open source**, GPL-2+ (sharc_dis.py BSD-3, derived from MAME) | U:README.md#L139-L143, U:packaging/deb/copyright#L10-L16 |
| reverse-engineering notes `docs/*.md` | **open, documented**, but secondary and derived from proprietary binaries | U:docs/boot_sequence.md#L8-L14 |
| the notes' own sources (`decompiled/*.c`, `re_notes/sram_after_linux_boot.txt`) | **inaccessible**: local to the author and not in the repo | U:docs/boot_sequence.md#L8, U:docs/dsp_boot_analysis.md#L33 |
| Windows `scScope.sys`, `Sim2k.dll`, `base.dll`, `Scope.exe` | **proprietary**. Behaviour is known only through DOC-UP | U:README.md#L9-L11 |
| DSP OS images `puls2os0..5.21k` (one per DSP) | **proprietary binary firmware**, not redistributed, imported by the user from `SONIC_CORE_SCOPE_PCI_v5.1.2709-x64_EN.exe` | U:README.md#L70-L77, U:CONTRIBUTING.md#L11-L15 |
| DSP modules `*.dsp`, libraries `*.ol`, devices `.dev/.mdl/.pro/.io`, presets `.pre` | **proprietary**, Sonic Core copyright, "keep their own licence" | U:README.md#L141-L143 |
| licence key file `*.v5`, per-board serial | **proprietary / credential**. Out of scope (AGENTS.md: no licence access) | U:packaging/pulsar-import-dsp#L9 |
| Cebulon board ASIC (host bus, FIFO, inter-DSP bus engine) | **inferred**. No public datasheet. Named only in DOC-UP[L] | U:docs/dsp_boot_analysis.md#L66, #L631-L634 |
| ADSP-21065L core semantics | **documented** (ADI manuals) | ADI-UM, ADI-TR |
| chip identity on the boards (21065L) | **inferred**. Upstream asserts it from the Sim2k DSP class `pluto` and 60 MHz core clock. I have not seen chip markings | U:README.md#L9-L10, U:docs/dsp_boot_analysis.md#L17-L30 |
| historical SCOPE SDK | **proprietary, NDA-gated**. Secondary press report only | HC |

Firmware binaries are recorded by existence and name only: `puls2os0.21k` … `puls2os5.21k`, about 1117 `.dsp` and
53 `.ol` files in the installer's `App/Dsp` folder (U:docs/module_loading.md#L93,
U:docs/module_loading.md#L541-L542). Their licence statement is "The DSP files belong to Sonic Core and are not
distributed" (U:README.md#L72). Neither I nor this repository hold any of them.

## 2. Findings by question

### 2.1 Kernel driver responsibilities (open source; DOC-UP code read at pinned commit)
- **PCI binding.** The ID table covers 8 Creamware device IDs (vendor 0x14b5): 0x0200, 0x0300, 0x0400, **0x0600
  (Pulsar2)** and 0x0800–0x0b00 (U:pulsar_core.c#L34-L45, U:pulsar.h#L27-L34).
  - The kernel therefore binds every listed card, which is consistent with SPEC's "bound both PCI functions".
  - The udev auto-boot rule fires only for `0x0600` (U:packaging/70-snd-pulsar.rules#L2-L3).
  - The loader refuses any board id other than 6 (Pulsar2) (U:tools/pulsar_loader.py#L555-L556).
  - **HYP-1:** a second card such as a 0x0200 board is enumerated and gets a hwdep node but is never booted.
    *Falsify:* a dated `status` or loader log that shows DSP activity on the second card.
- **Probe.** The driver enables the PCI device and sets bus master. It maps BAR0 only (4 MB) and sets a 32-bit DMA
  mask. It requests a shared IRQ and creates the hwdep device. It does **not** create a PCM device at probe time
  (U:pulsar_core.c#L102-L142).
- **No DSP boot or firmware upload in kernel.** The kernel driver has no `request_firmware`. The DSP boot is driven
  from userspace through an mmap of BAR0. The hwdep device requires `CAP_SYS_RAWIO`
  (U:pulsar_hwdep.c#L17-L21, U:pulsar_hwdep.c#L92-L99, U:pulsar_uapi.h#L4-L8).
  - Upstream reports that the Windows `scScope.sys` behaves the same way: it never boots the DSPs
    (U:docs/scScope_sys.md#L13-L18, DOC-UP[C]).
- **ioctls** (U:pulsar_uapi.h#L70-L115):
  - `GET_INFO`.
  - `SET_ROUTE`: rate, block 64..1024, playback/capture slot ↔ DSP DM addresses. This ioctl creates the ALSA PCM.
  - `SET_CONTROLS`: up to 4 ALSA mixer controls backed by DSP DM value slots, 1.31 gain.
  - `SEND_MSG`: raw host→DSP frames, serialized with the kernel's own SetValue.
  - `DELAY_ALLOC/FREE/PARAM`: host-RAM delay lines.
- **DMA.** The kernel allocates coherent host rings. For PCM it writes their physical addresses into an SRAM slot
  table at BAR+0x80000/0x80800. The card or the DSP firmware bus-masters from them. The driver does not program a
  DMA engine itself (U:pulsar_delay.c#L254-L258; U:docs/scScope_sys.md#L26-L33, where the Windows interpretation is
  DOC-UP[L]).
- **Interrupts.** There is one IRQ per `route.block` frames. The ISR calls `snd_pcm_period_elapsed` and services the
  delay rings (U:pulsar_pcm.c#L212-L248). The PCM has at least 4 periods (U:pulsar_pcm.c#L70-L73). The README
  states 4×1024 frames for PipeWire (U:README.md#L94-L95).
- **sysfs.** None beyond the standard ALSA/PCI entries. There is no custom sysfs in the source (verified by grep).

### 2.2 pulsard responsibilities (open source; DOC-UP code read)
- pulsard is a Python daemon. It boots the card through `pulsar_loader`, then keeps the hwdep fd open and owns the
  board (U:tools/pulsard.py#L5-L9).
- It holds the authoritative host-side model of every DSP:
  - heaps;
  - library refcounts;
  - sync and async chain order;
  - EPB1 sync-slot allocation (through `pulsar_modules.Rack`).
- That model is lost if the daemon dies. The DSP cannot be queried for it (HYP-2; see OPEN-QUESTIONS Q6).
- It places modules by cycle budget: `budget = 60 MHz / rate × (1 − 0.25)`, which is 937 cycles at 48 kHz
  (U:tools/pulsard.py#L55-L56, #L270-L278, #L331-L346).
  - **The 25 % reserve is a pulsard heuristic, not a vendor figure.**
  - This matches OBS-S: `budget = 937` on all six DSPs at `rate = 48000`.
- It builds SCOPE devices (`.dev`) into module graphs. It runs presets, the MIDI client and host delay atoms. It
  autosaves the rack to `/var/lib/snd-pulsar/current-project.json` (U:tools/pulsard.py#L21-L29).

### 2.3 Public control interfaces (open source)
- **pulsard socket:** a Unix stream socket at `/run/pulsard.sock`, group `audio`, mode 0660. It carries one JSON
  object per line (U:tools/pulsard.py#L11-L27, #L1473-L1479).
  - Commands: `status`, `catalog`, `load`, `unload`, `connect`, `disconnect`, `set`, `save_project`,
    `load_project`, `reset`, `set_gui`, `devices`, `load_device`, `set_param` (plus `load_preset`, per the README).
  - Values for `set` are raw 32-bit words.
  - There is no authentication beyond the Unix group.
- **CLI:** `pulsarctl` sends one JSON request per invocation (U:tools/pulsarctl.py#L4-L32). The other tools are
  `pulsar_test.sh` (`info|diag|dump|peek|clock`), `pulsar_loader.py boot --dry-run` and `pulsar_modules.py
  link|selftest|dryrun` (U:README.md#L121-L135, U:docs/module_loading.md#L515-L518).
- **File formats:**
  - `.pulsar` / `current-project.json` is the pulsard rack.
  - The SC/COFF module container is described in U:docs/sc_format.md#L46-L80.
  - SCOPE `.dev/.io/.pre` are described in docs/io_format.md, device_format.md and presets_license.md.
- **ALSA:** "Pulsar2 Stereo" PCM, mixer controls ("DSP Out", "Input Monitor") and the ALSA sequencer client
  "Pulsar2 MIDI" (U:README.md#L18-L44).

### 2.4 DSP OS responsibilities (proprietary firmware; DOC-UP from upstream disassembly, not verified here)
- One image per DSP (`puls2os<n>.21k`). DSP *n* boots image *n* (U:docs/boot_sequence.md#L33-L35). The images
  differ slightly in addresses (U:docs/module_loading.md#L13-L15, U:docs/dsp_boot_analysis.md#L782).
- **Main loop (polled):**
  1. run the async module chain `_firstasync`;
  2. poll the sysmsg mailbox (`sysMsg`, DM 0xC419);
  3. idle-poll sysmsgs until `wclk` passes `alastClk + asRatio`.

  Sysmsgs are polled, not interrupt-driven (U:docs/dsp_boot_analysis.md#L321-L355, DOC-UP[V]).
- **IRQ1 = word clock:** `os_sync` switches to the secondary register set and increments `wclk`. It sets
  `I7 = wclk & 1`, which selects the half of each double buffer. It then runs the driver hook chain and jumps
  through `_firstsync` into the sync module chain (U:docs/module_loading.md#L276-L284).
  - The wclk rate was measured as approximately equal to the sample rate (44,095/s at 44.1 kHz;
    U:README.md#L25, U:tools/pulsar_loader.py#L756-L773).
- **Sysmsg services** (U:docs/module_loading.md#L245-L255):
  - 1 setvalue;
  - 2 addmodule, which runs fnInit and links the module;
  - 3 movemodule;
  - 6 patchinstruction, which patches the low 16 bits at up to 96 PM sites through `codeBuf`;
  - 7 callfunction;
  - 8 readvalue;
  - 9 loadcode (unused);
  - 0xA/0xB sync-block head/tail;
  - 0x11 clearMem.
- **What the OS does not do:** it has no allocator, no relocator, no stack for modules and no symbol table on the
  DSP. All of that lives on the host (U:docs/module_loading.md#L130-L144).
- **The host is the linker; the DSP OS is a tiny executive.** HYP-3, strong. It rests on DOC-UP[C] plus the fact
  that the open loader works on hardware (README status table).
- **Inter-DSP and host messaging:** frames are queued and leave only inside the IRQ1 handler, over EPB1 master DMA
  gated by a token in MSGR5 (U:docs/dsp_boot_analysis.md#L419-L440, #L483-L520, #L618-L634; DOC-UP[V] for the code,
  [L] for the ring interpretation).

### 2.5 Module loading and instantiation (all host-side; DOC-UP[C])
- **Container.** Modules are relocatable ADI 21k COFF with SCOPE-specific `seg_*` sections. The vendor files are
  byte-scrambled with a per-file key held in the optional header. **Plain, unscrambled COFF (magic 0x521C) is
  accepted unchanged** by the open loader (U:tools/sc_decode.py#L74-L80; verified by reading the code).
- **Linking** (U:docs/module_loading.md#L20-L24, #L73-L114):
  - first-fit placement in PM 0x8000..0x97FF and DM 0xC400..0xDFFF, minus the OS sections;
  - relocation types 2, 3, 4 and 6;
  - externals resolve to, in order: the module's `inputN` pins (unconnected → OS `_null`), OS EXT symbols, then
    EXT symbols of already-placed `.ol` libraries;
  - there is **no module-to-module symbol linking**.
- **Upload.** PM code goes up in 10-instruction batched FIFO frames, DM data in interleaved frames. The host-only
  sections are `seg_desc/name/info/id/attr/junc/cfg/md` (U:docs/module_loading.md#L25-L26, #L178-L190).
- **Activation:**
  - library init runs through sysmsg 7;
  - module init and async-chain insert run through sysmsg 2;
  - sync-chain insert is done by patching the `JUMP ret_sync` exits of the module and its predecessor through
    sysmsg 6. The predecessor is patched last, so the chain is never broken (U:docs/module_loading.md#L337-L359).
  - `seg_init` and `seg_inda` are temporary and are freed after activation.
- **Sharing.** Code and class data (`seg_pmco/asyn/exit/dmda`) are shared and refcounted per DSP. `seg_mod` and
  `seg_sync` are per instance (U:docs/module_loading.md#L166-L190).
- **Unload:** unlink, then sysmsg 7 exit, then free (U:docs/module_loading.md#L361-L372).
- **Status of the open implementation:**
  - Open and working on hardware: `pulsar_modules.PlutoDsp/Rack` and the pulsard `load/connect/unload` path
    (U:README.md#L33).
  - Not implemented upstream: moving modules, click-free fades, live `copySyncOut`, polyphonic VoiceDef
    substitution, and neighbour sync-block moves (U:docs/module_loading.md#L544-L551).
- **OBS correlation (OBS-S, OBS-A line 13).** The snapshot places P2_AINIT on DSP0; P2_ANI, P2_ANO, LINVOL and
  ADD2N on DSP1; SNC2MIDI on DSP2; and nothing on DSP3–5. Free PM and DM fit inside the heap sizes (pm_free about
  5.35–5.47 kwords of 6144; dm_free about 6.56–6.79 kwords of 7168).
  - This is consistent with DOC-UP's fixed-DSP flags: P2_ANO and P2_ANI are fixed to DSP1, P2_AINIT to DSP0
    (U:docs/io_format.md#L245-L273).

### 2.6 DSP resource allocation
- **Memory:** each DSP has one PM heap (6 kwords of 48-bit) and one DM heap (7 kwords of 32/40-bit). Allocation is
  host-side first-fit with no alignment. Free memory after the OS loads differs per image
  (U:docs/module_loading.md#L130-L164).
- **Cycles:**
  - Each module declares `syncCycles` in `seg_desc[3]`. Polyphonic modules add per-voice cycles in the high half.
  - The host sums the declared values. Nothing on the DSP measures or enforces them
    (U:docs/module_loading.md#L396-L411, U:tools/pulsard.py#L70-L80).
  - **HYP-4:** an over-budget sync chain overruns the word clock and corrupts or drops samples. The OS does not
    detect it. *Falsify:* load synthetic modules of known cycle cost until audio breaks, and compare the break
    point with 1250 cycles per sample at 48 kHz (60 MHz). This needs hardware and is out of this lane's scope.
- **Fixed placement:** module flag bits `(flags>>17)&0xF` pin a module to a DSP. A separate flag allows only one
  instance per board (U:docs/io_format.md#L247-L254). The I/O drivers sit on fixed DSPs: SPORT0/P-Plate on DSP1,
  sync-plate timer on DSP4, µC on DSP5 (U:docs/io_format.md#L270-L273, DOC-UP[L]).
- **Inter-DSP bandwidth:** each DSP's EPB1 sync block holds about 13 slots before neighbours must move. Upstream
  has not implemented that move (U:docs/module_loading.md#L446-L462, #L545).

### 2.7 Inter-DSP communication
- **The ADSP-21065L has no link ports.** "link port" occurs 0 times in ADI-UM and in ADI-TR (DOC-ADI, text search
  of the hashed manuals).
- Native 21065L multiprocessing covers **two** processors sharing one external bus (ADI-UM p.7-1/7-2 and
  Figure 7-1, PDF p.327–329). It offers MSGR7-0 and VIRPT for interprocessor messages (ADI-UM p.7-36, PDF p.362).
- A six-DSP board therefore needs board logic outside the SHARC multiprocessing model (HYP-5, strong).
- DOC-UP attributes this to the "Cebulon" ASIC. Each DSP's external port 0x20000 is "the Cebulon/host side". A
  DSP's EPB1 sync block is master-DMA'd out every word clock in a round-robin token ring signalled through MSGR5
  (U:docs/dsp_boot_analysis.md#L66, #L618-L634; [L]).
- **Connection kinds** (U:docs/module_loading.md#L432-L481):
  - Same-DSP sync or async: a direct DM address.
  - Cross-DSP sync: a 2-word slot in the source DSP's EPB1 block at `0xC080 + 0x20·d + 4 + 2k`. Upstream infers
    that the slot is visible at the *same DM address on every DSP* ([L]; "not yet seen on hardware",
    U:docs/module_loading.md#L549-L550).
  - Cross-DSP async: an export-header list. The DSP sends values with `os_sendmsgPX2`, which queues a 10-word
    frame.
- **Latency:** DOC-UP does not state the inter-DSP latency. HYP-6: a cross-DSP sync connection adds at least one
  word clock of delay, because the slot is DMA'd at the start of the next IRQ1. *Falsify:* a cross-DSP impulse
  test that compares a same-DSP path with a cross-DSP path.

### 2.8 Audio-rate versus asynchronous processing
- **Sync (audio rate):** every word clock (one sample), IRQ1 runs the `seg_sync` chain.
  - Each `seg_sync` is straight-line code ending in `JUMP ret_sync (DB)` plus two delay slots.
  - Signals are double-buffered 2-word pairs selected by `I7 = wclk&1`.
  - It runs on the secondary register set, with fixed M/L register presets (U:docs/module_loading.md#L276-L284).
  - Processing is **sample-by-sample, not block-based.**
- **Async (control rate):** the main loop walks `_firstasync`, gated by `asRatio = clamp(rate/3125, 10, 30)`. That
  is 15 at 48 kHz (U:docs/clock_rate.md#L255-L262, U:docs/boot_sequence.md#L406-L407).
  - **HYP-7:** async modules run at most once per asRatio word clocks (about 3.2 kHz at 48 kHz), with jitter that
    depends on sysmsg load. *Falsify:* sample an async counter with `peek` against `wclk`. This needs hardware.
- **Host block rate:** PCM and delay lines move per IRQ block of 64..1024 frames. Block 1024 gives 21 ms at 48 kHz
  (U:pulsar_uapi.h#L32-L40, U:README.md#L104).

### 2.9 Parameter update mechanisms (DOC-UP[C])
- **Parameters are input pads** (U:docs/module_loading.md#L44-L46, #L484-L499).
  - On first use the host allocates a DM value slot: 1 word for async, 2 words for a sync pair.
  - It links the pad input to that slot once. After that, each change is a plain SetValue, which is a FIFO frame
    and needs no sysmsg.
  - A sync pad gets both halves written. The writes are not atomic relative to the word clock (HYP-8; a possible
    one-sample tear).
- `ModuleSetValue` writes an EXT DM symbol directly.
- ALSA mixer controls use the same mechanism from the kernel, writing a 1.31 gain into both words
  (U:pulsar_uapi.h#L42-L60).
- Scaling from display units to the raw word is host-side, from device metadata and host scripts
  (U:docs/device_format.md#L201-L315). There is no smoothing in the OS. A module either smooths internally or
  zippers (HYP-9).

### 2.10 Requirements for an independently authored DSP module
This list is inferred from the ABI as upstream describes it. Each item is DOC-UP unless marked.
1. **Container:** a relocatable 21k COFF with magic 0x521C (plain), 20-byte file header, 16-byte opt header and
   40-byte section headers. PM words are 6 bytes big-endian, DM words 5 bytes. Relocations are 10 bytes. Only types
   2, 3, 4 and 6 are allowed (U:docs/sc_format.md#L46-L80).
   - **VisualDSP++ 5.0 emits ELF, not this COFF.** Its archiver only *converts legacy COFF to ELF* (ADI-LNK
     p.A-6, PDF p.350).
   - A conforming module therefore needs a custom COFF emitter, or a historical COFF-era ADI toolchain that is not
     a baseline dependency (HYP-10).
2. **Required sections** (U:docs/module_loading.md#L262-L270, #L396-L416; U:tools/pulsar_modules.py#L247-L255):
   - `seg_mod`: the instance struct. Its layout is `next, fnInit, fnSync, fnAsync, changed`, then async outputs
     (value + export word), then sync outputs (+1 spare), then input pointers, then preset and state words.
   - `seg_desc`: numIn, numAsyncOut, numSyncOut, syncCycles, asyncCycles, flags, and per pad `type`/min/max.
   - `seg_name`: short and long names and pad names.
   - Optional: `seg_sync`, `seg_asyn`, `seg_init`, `seg_inda`, `seg_pmco`, `seg_dmda` and `seg_exit`.
   - Not available on pluto: `seg_mod2/3`, `dmd2/3` and `sram_*` (the loader rejects them).
3. **Sync code contract** (U:docs/module_loading.md#L96-L100, #L276-L284):
   - straight-line code with a single exit, `JUMP ret_sync (DB)`;
   - reads and writes in the form `DM(addr, I7)`, as type-3 relocations on 0xAE/0xAF forms;
   - absolute self-addressing (no base register);
   - secondary register set only, preserving the preset M5/M6/M7/M13/M14/L values;
   - no stack;
   - a declared, honest `syncCycles`.
4. **Externals:** only `inputN`, OS EXT symbols, and EXT symbols of `.ol` libraries
   (U:docs/module_loading.md#L102-L114). An original module must not need proprietary `.ol` code. It must still
   link against the proprietary OS image's symbol table (`_null`, `ret_sync`, `os_sendmsgPX2` …). **That is an
   unavoidable dependency on the vendor firmware**, but a dependency at interface level only.
5. **Licence gating** applies only to modules that carry a `seg_id` section (U:tools/pulsar_license.py#L6-L12). A
   module with no `seg_id` is not gated. This lane does not study the gate further: AGENTS.md forbids licence work.
6. **Placement:** pulsard loads only `basename(file)` from its configured DSP directory
   (U:tools/pulsard.py#L348-L350). A custom module would have to sit in that directory, or be loaded through
   `pulsar_modules` directly.

### 2.11 Is there a supported custom-module loading interface?
- **Vendor:** no public one.
  - The historical SCOPE SDK was offered free for non-commercial use **after signing an NDA**, from SCOPE 4.0 on.
    It required a 14- or 15-DSP board (HC; secondary, page 403).
  - Forum and press reports indicate the SDK built devices from existing atoms. "Native" DSP code was reserved to
    Creamware (secondary search summary; not verified, HYP-11).
  - Pulsar II is a 6-DSP board, so the SDK's hardware requirement excludes it in any case.
- **Upstream open source:** no *supported* interface. W and the README do not mention any SDK or custom-module
  path (W fetched 2026-12-26). Mechanically, however, the open stack already accepts any plain-COFF object that
  meets §2.10:
  - `sc_decode` passes 0x521C through;
  - `pulsar_modules` links any object with `seg_mod` and `seg_desc`;
  - pulsard `load` takes any file in its DSP dir.

  This capability is incidental and unsupported, but it exists in code (DOC-UP, verified by reading the code).

## 3. Verdict: feasibility of native custom module loading (path C)

**Verdict: technically feasible on the open Linux stack. It is unsupported and unverified on hardware.
Confidence: medium.**

No closed component has to change. The open host linker already performs every step that Sim2k performs: allocate,
relocate, upload, init, chain-patch and connect. It also accepts unscrambled COFF.

Things that remain unknown:
- whether the DSP OS executes such a module correctly;
- whether the declared `syncCycles` budget can be trusted;
- whether the cross-DSP slot model holds.

**Dependencies path C would need:**

| # | dependency | status |
|---|---|---|
| D1 | A COFF 21k relocatable **object writer** with SCOPE `seg_*` sections, from our own assembler or encoder output | to build. Not provided by VisualDSP++ 5.0 (ELF). The format is documented only by DOC-UP |
| D2 | A verified **21065L encoder/decoder** for the instructions used: the `DM(imm,I7)` forms, `JUMP (DB)` and the compute ops | G1/G2 decoder and oracle lanes. ADI-TR is the authority |
| D3 | The **OS ABI symbol values** per image (`_null`, `ret_sync`, `wclk`, `os_sendmsgPX2`, `sysMsg`) | they exist only inside the proprietary `puls2os*.21k`, which the user's own installer provides. Our module must take them as link-time inputs and never embed them |
| D4 | The open host stack (`pulsar_modules` + pulsard) at `v0.6.1`, unchanged, plus a way to place the object in the DSP dir | available (GPL-2+). Reuse of its code inside SHARC Lab needs a licence decision. Interfacing with it as an external tool does not |
| D5 | An **offline linker-equivalence check**: our object relocated by a reimplementation of the documented relocation semantics. Compare against `pulsar_modules.py link --ops` output generated *by the user* on their machine. Never run here | to design. Deterministic, no hardware |
| D6 | **Hardware validation** on STUDIOPC by the authorized operator: load/unload repeatability, cycle overrun boundary, cross-DSP latency, parameter tearing | blocked by policy for agents (no STUDIOPC). Needs a human-run protocol |
| D7 | A **cycle-accurate or at least cycle-bounded model** of the sync code, to declare `syncCycles` honestly | G2 machine lane plus ADI-TR timing. Not yet established |

**Main risks:**
1. Everything about the DSP OS is secondary DOC-UP from disassembly of proprietary firmware. Upstream itself marks
   key points [L].
2. A bad module can hang a DSP (for example a missing `ret_sync` exit or a register-set violation). Recovery needs a
   card reset by pulsard.
3. Legal and provenance: the upstream notes derive from decompiling vendor binaries. SHARC Lab should cite them as
   behaviour descriptions only. It should not copy code or disassembly from them, and it should use only cleared
   sources (AGENTS.md).
4. Being able to load does not show that LINVOL-style behaviour matches. G1/G2 must still establish semantics
   independently.

**Effort estimate (HYP):** D1+D5 is about 1–2 weeks of offline work once D2 covers the needed instruction subset. The
first hardware trial (D6) is a half-day operator session with a scripted protocol. The total is dominated by D2 and
D7, which are already G1/G2/G3 work.

## 4. Discrepancies kept visible
- `docs/boot_sequence.md` carries a dated CORRECTION header. Its older layout (0x27FFF, 0x24201, `{type,a,b}`) is
  wrong for Pulsar2. dsp_boot_analysis.md takes precedence (U:docs/boot_sequence.md#L1-L4).
- The default `asRatio` after boot is 0x10 (U:docs/clock_rate.md#L15). The rate formula gives 15 at 48 kHz
  (U:docs/clock_rate.md#L262). Both may be true at different times. This is unresolved.
- The upstream CONTRIBUTING forbids "disassembler dumps of Sonic Core binaries" (U:CONTRIBUTING.md#L15), yet
  `docs/dsp_boot_analysis.md` and `docs/module_loading.md` contain short OS listings. SHARC Lab copies none of them.
- SPEC says "Linux driver bound both PCI functions". The upstream kernel binds all 8 IDs, but userspace boots only
  0x0600 (§2.1). Binding does not imply that the board is operational.

## 5. Reproduction (read-only)
```bash
D=/tmp/claude-1000/s/467824994861/scratchpad/runtime/driver   # any empty scratch dir outside the repo
mkdir -p "$D" && git clone https://github.com/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver.git "$D/repo"
git -C "$D/repo" checkout ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd
git -C "$D/repo" rev-list -n1 v0.6.1            # 36bcc392614a180bc514b28e8a052850f49b3b11
git -C "$D/repo" diff --stat v0.6.1 ff06f21     # metadata-only changes
grep -c -i 'link port' <(pdftotext -layout ~/sharc-manuals/37788354774923823818314265L_book_um.pdf -)   # 0
grep -c -i 'link port' <(pdftotext -layout ~/sharc-manuals/3789835185494138226006565L_book_tr.pdf -)    # 0
```
Do not run `make`, `install.sh`, `pulsar_test.sh`, or any upstream tool. Read only.
