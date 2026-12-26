# A6 — SCOPE/snd-pulsar runtime architecture (Pulsar II, Linux, snd-pulsar v0.6.1)

The citation keys (U, ADI-UM, OBS-S …) and evidence tags are defined in REPORT.md §0.
Each edge and box below carries its class:

- `[DOC-UP]`: an upstream open source line, or an upstream reverse-engineering note. This is secondary evidence.
- `[DOC-UP/L]`: upstream itself marks the point as "likely".
- `[DOC-ADI]`: a hashed ADI manual.
- `[OBS]`: the 24 Dec private export.
- `[HYP]`: my inference.

Ownership marks: **(O)** open source, **(P)** proprietary, **(I)** inferred / no public documentation.

## 1. Component diagram

```mermaid
flowchart TB
  subgraph Host["Linux host (x86-64)"]
    GUI["Pulsar Scope GUI (O)\ntools/pulsar_scope.py"]
    CTL["pulsarctl CLI (O)"]
    APP["ALSA / PipeWire / JACK apps"]
    D["pulsard (O)\ngraph model, linker state,\ncycle budget, devices, presets"]
    LNK["pulsar_modules + sc_decode (O)\nhost-side COFF linker"]
    LDR["pulsar_loader Board (O)\nreset, OS upload, Run, clock"]
    FILES[("Sonic Core files (P)\npuls2os0..5.21k, *.dsp, *.ol,\n.dev/.pre; user-imported")]
    K["snd-pulsar.ko (O)\nPCI/BAR0, IRQ, hwdep,\nALSA PCM+mixer, delay rings"]
  end
  subgraph Card["Pulsar II PCI card 14b5:0600"]
    CEB["Board ASIC 'Cebulon' (I)\nBAR0 4 MB: regs, SRAM slot table,\ncmd FIFO, reply mailboxes, bus engine"]
    subgraph DSPs["6 x DSP (21065L per upstream; chip marking unverified)"]
      OS0["DSP OS puls2os<n> (P)\nmain loop / IRQ1 os_sync / sysmsg"]
      MODS["module instances (P vendor, or own)\nseg_sync chain + async chain"]
    end
    PLATE["P-Plate codecs, MIDI uC (P/I)"]
  end

  GUI -- "JSON lines, /run/pulsard.sock [DOC-UP]" --> D
  CTL -- "JSON lines [DOC-UP]" --> D
  D --> LNK
  D --> LDR
  LNK -- "reads (basename in DSP dir) [DOC-UP]" --> FILES
  LDR -- "mmap BAR0 via hwdep, CAP_SYS_RAWIO [DOC-UP]" --> K
  LDR -- "ioctl SET_ROUTE / SET_CONTROLS / SEND_MSG / DELAY_* [DOC-UP]" --> K
  APP -- "ALSA PCM 'Pulsar2 Stereo', mixer, seq 'Pulsar2 MIDI' [DOC-UP]" --> K
  K -- "MMIO BAR0; FIFO @BAR+0x81000; slot table @BAR+0x80000 [DOC-UP]" --> CEB
  CEB -- "card bus-masters host rings (PCM, PC delay) [DOC-UP/L]" --> K
  CEB -- "EPB0 slave DMA: code/data frames, sysmsg mailbox writes [DOC-UP]" --> OS0
  OS0 -- "EPB1 master DMA in IRQ1, token ring via MSGR5 [DOC-UP/L]" --> CEB
  OS0 --- MODS
  MODS -- "SPORT0 TDM (DSP1) [DOC-UP/L]" --> PLATE
```

## 2. Control plane (load and connect a module)

```
client --JSON--> pulsard.load(file)                                  [DOC-UP U:tools/pulsard.py#L348-L360]
  ModuleClass(path) -> sc_decode (scrambled SC/XG or plain 0x521C)    [DOC-UP U:tools/sc_decode.py#L74-L93]
  pick DSP: fixed-DSP flag, else least-loaded with cycles <= budget   [DOC-UP U:tools/pulsard.py#L331-L346]
  PlutoDsp.load: first-fit PM/DM, relocate t2/3/4/6, resolve externals
                 (inputN pins -> OS EXT syms -> .ol EXT syms)         [DOC-UP U:docs/module_loading.md#L20-L24]
  ops: UploadCode (10-instr batched FIFO frames), UploadData,
       sysmsg 7 (lib init), sysmsg 2 (fnInit + async link),
       codeBuf + sysmsg 6 (patch JUMP ret_sync), SetValue(_firstsync) [DOC-UP U:docs/module_loading.md#L25-L36]
  execute(board, ops) -> BAR0 writes / FIFO frames -> DSP OS          [DOC-UP]
  DSP OS: polls sysMsg in main loop, runs handler, acks to SRAM mailbox
          BAR+0x82000+8*dsp                                           [DOC-UP/V U:docs/dsp_boot_analysis.md#L321-L355]
connect(src,out,dst,in):
  same DSP     -> dst input word := src output DM address
  cross-DSP    -> allocSyncOutput slot in src EPB1 block (sysmsg 0xB),
                  dst reads DM(slot,I7)                               [DOC-UP/L U:docs/module_loading.md#L446-L462]
  async x-DSP  -> export-header list + os_sendmsgPX2                  [DOC-UP U:docs/module_loading.md#L472-L481]
  then SetValue(input word) + sysmsg 6 patch of the seg_sync input sites
set(id,in,value) -> host value slot (1 or 2 words) -> SetValue        [DOC-UP U:docs/module_loading.md#L484-L499]
```

## 3. Data plane and timing

```
word clock (= sample rate; wclk measured ~= fs)                       [DOC-UP U:README.md#L25]
 └─ IRQ1 on every DSP → os_sync                                       [DOC-UP/V]
      wait MSGR5 token → EPB1 DMA of own sync block + queued msgs     [DOC-UP/L]
      wclk++, I7 = wclk&1, secondary register set
      hook chain (.ol drivers, e.g. P2_IO SPORT0 on DSP1)
      _firstsync → seg_sync(m1) → seg_sync(m2) → … → ret_sync         [DOC-UP]
 main loop (between IRQs):
      _firstasync chain (control rate, gated by asRatio≈fs/3125)      [DOC-UP; rate HYP-7]
      os_sysmsg polling (host control)                                [DOC-UP/V]
host side, per block (64..1024 frames) IRQ:
      ALSA period elapsed; card bus-masters host rings ↔ DSP DM
      0xC000+2*slot; PC delay rings serviced                          [DOC-UP]
```

## 4. Interface inventory

| interface | endpoints | form | class | owner |
|---|---|---|---|---|
| I1 pulsard socket | GUI/CLI ↔ pulsard | Unix stream, JSON per line, group `audio` 0660 | DOC-UP | O |
| I2 project file | pulsard ↔ disk | JSON `.pulsar`, `/var/lib/snd-pulsar/current-project.json` | DOC-UP | O |
| I3 hwdep | pulsard/loader ↔ kernel | `/dev/snd/hwC<n>D0`: mmap BAR0 + 7 ioctls (`pulsar_uapi.h`) | DOC-UP | O |
| I4 ALSA | apps ↔ kernel | PCM (non-interleaved, block-sized periods), ctl, seq | DOC-UP | O |
| I5 BAR0 MMIO | kernel/userspace ↔ card ASIC | regs 0x00..0x24, SRAM 0x80000.., FIFO 0x81000, mailboxes 0x82000 | DOC-UP (RE of P) | I |
| I6 FIFO frame | host ↔ DSP OS | header `0x20000000 \| len<<25 \| dsp<<21 \| flags \| addr` + payload | DOC-UP/C | P (RE) |
| I7 sysmsg | host ↔ DSP OS | `[a,b,type]` at `sysMsg+1`; types 1,2,3,6,7,8,0xA/B,0x11 | DOC-UP/C | P (RE) |
| I8 module ABI | DSP OS ↔ module | seg_mod struct, seg_sync contract, `DM(x,I7)` pairs, `inputN`/`_null` | DOC-UP/C | P (RE) |
| I9 inter-DSP bus | DSP ↔ DSP | EPB1 sync blocks `0xC080+0x20·d`, export headers, MSGR5 token | DOC-UP/L | I |
| I10 SC/COFF container | files ↔ host linker | ADI 21k COFF, optional byte scrambling | DOC-UP/C | P format (RE) |
| I11 SHARC multiprocessing | — | native: 2 processors, shared bus; MSGR/VIRPT; **no link ports on 21065L** | DOC-ADI (UM p.7-1, 7-36) | documented |

## 5. Where SHARC Lab work plugs in (path C)

```
[our assembler/encoder (G1/G2 decoder lane, ADI-TR)] → [our COFF 21k writer (D1)] → plain 0x521C object
   → (operator copies into pulsard DSP dir on STUDIOPC; never by an agent)
   → unchanged pulsard/pulsar_modules link against the user's own puls2os<n>.21k symbols (D3)
   → DSP OS runs our seg_sync inside the chain
```
Every arrow in this path is HYP until D5 (offline link equivalence) and D6 (operator hardware trial) pass.
