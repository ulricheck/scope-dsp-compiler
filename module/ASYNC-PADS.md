# Async pads (`async_in`, `async_out`): design study

Status: phase 1 (`async_in`) implemented in the writer, reader and loader model (2026-12-31, owner-approved;
WRITER.md s.8.3, HANDOFF.md). OPEN-1 has been answered by the decoder lane (s.8). Card tests C1-C5 are still to come.
Phase 2 (`async_out`) remains a sketch. The text below is the original study (round 7 follow-up).
Asked for by the VCV developer (MIDI control words; "reading an async input from the sync part would do for a
start"). The source is the snd-pulsar fork at f13e583, which is read-only and treated as untrusted. Paths below are
relative to that checkout. Lab records are named by their repository path.

Evidence classes (SPEC.md): **DOC-3P** = fork code or fork documentation (third party; the fork's own `[C]` / `[L]`
marks are kept where they matter). **OBS-cat** = aggregate over the private catalogue `reference/dsp-catalog.json`
(1,098 modules; counts only, no entries). **HYP** = this study's inference, with a way to falsify it. **TEST** = lab
test (none yet for async). **OPEN** = open question, listed again in §8.

## 0. Summary

- An async pad is a pad whose type word has `type & 0xC000 == 0`. Such a pad is one plain 32-bit DM word, not a
  double-buffered pair, and the host writes it with one SetValue (DOC-3P `tools/pulsar_modules.py:57`, `:247-250`,
  `:888-905`).
- **Phase 1 (proposed): `async_in` only.** This is a sync kernel that reads a one-word input with Type 14 `Rn =
  DM(input<i>)` (no I7), and whose pad is declared async in seg_desc. No seg_asyn and no fnAsync are needed, so the
  module stays sync-only. The input word, the relocation and the patching are those of today's inputs. Only the pad
  type and the instruction form change.
- The reason it matters: today a lab `param` is a *sync* pad read as `DM(input<i>, I7)` (HYP-P1). If the daemon wires
  an async source to it, such as the PC MIDI source (SNC2MIDI `MIDI Out`, wired on the reader's own DSP), the
  odd-sample read lands on the word *after* the value word. For an async output that is the export word `(n << 20) |
  list` (§3.1). So the kernel would read the value on every other sample and garbage on the others (HYP-A1, §4.4).
- A sync reader sees whole 32-bit words. A word changes between two samples, or during a sample before or after the
  reader's load. Values of more than one word can tear (§4).
- **Phase 2 (sketched, not proposed yet): `async_out`.** It needs a seg_asyn part (fnAsync, the async chain), because
  an export to another DSP or to the PC must call `os_sendmsgPX2`, and calling that from the sync interrupt is HYP-unsafe
  (§6.6).
- Changes: sharc-kc (new `.abi` kind and its T14 module form), write_kernel_module.py and read_module.py (pad type,
  access form), reimpl_check/link_image and upstream_harness (a 1-word value slot, `set` instead of `both`). The snd-pulsar
  kernel driver needs no change for phase 1 (§6.5).

## 1. How async pads appear in a .dsp

| item | content | evidence |
|---|---|---|
| seg_desc [0..2] | numIn, **numAsyncOut**, numSyncOut | DOC-3P `tools/pulsar_modules.py:267`; docs/module_loading.md §4.1 |
| seg_desc [4] | asyncCycles | DOC-3P `:268` |
| seg_desc [5] flags | host ORs in 0x40 (loaded), \|1 if seg_sync, \|2 if seg_asyn | DOC-3P module_loading.md §4.1; lab research/module-format/FORMAT.md §8 |
| pads | numbered inputs first, then async outputs, then sync outputs; per pad `type, min, max` at seg_desc 6+3p | DOC-3P `:276-288` |
| pad type | `type & 0xC000 != 0` = sync pad (`SYNC_PAD = 0xC000`); low nibble 1 integer/1.31, 2 IEEE single, 0xE MIDI word; 0x40000000 host-writable output; typical 0x8001 sync, 0x0001 async | DOC-3P `:57`, `:247-250`, module_loading.md §4.1; tools/pulsar_midi.py:15 (0xE = MIDI pad); FORMAT.md §8.2 |
| seg_mod +3 | fnAsync (0 = none); the OS calls it with I0 = module | DOC-3P module_loading.md:264, :273-274 |
| seg_mod +5+2k | asyncOut[k].value (1 word) | DOC-3P `:293-294`, module_loading.md:266 |
| seg_mod +6+2k | asyncOut[k].exports = `(n << 20) \| headerListAddr` | DOC-3P module_loading.md:266; `:863`, `:883` |
| seg_mod +5+2nA+j | syncOut[j] (nS words + 1 spare) | DOC-3P `:296-297` |
| seg_mod +6+2nA+nS+i | input[i] = DM address of the source (async *and* sync inputs) | DOC-3P `:299-300` |
| seg_asyn | PM, async code, present when `has_async` | DOC-3P `:360-361`; FORMAT.md §6 |

An async *input* has no extra seg_mod words. It is an input like any other: an input word plus the `inputN`
relocation sites in seg_sync. Only the pad type differs, and it decides how the host feeds it (§2.2). An async
*output* takes two seg_mod words and shifts every later offset by 2.

## 2. How the daemon wires and writes async pads

### 2.1 Wires (`Rack.connect`, `tools/pulsar_modules.py:802-827`; DOC-3P)

| source | what the input word is set to | notes |
|---|---|---|
| async out k, same DSP | `src.seg_mod + 5 + 2k`, the source's own value word | `:809-812` |
| async out k, other DSP | a new 1-word DM cell on the receiver (`dm.alloc(1)`). The source gets an export header `0x20000000 \| (dst & 0xF) << 21 \| (dst & 0x10) << 14 \| cell` appended to a new header list, and its export word is rewritten | `_export_async` `:870-886`; module_loading.md §4.5 |
| sync out j | its slot or local pair, like any sync wire | `:817-822` |
| host value (unwired) | `set_in_pad`: 1 word for an async pad, 2 for a sync pad; the first write also links the input | `:888-905` |

- `link_input` writes the input word and patches every seg_sync relocation site of `input<i>` (`:765-776`). It does
  not depend on the pad kind. It also does not check that a sync output feeds a sync input, or an async output an
  async input. Neither does `pulsard` `connect` (DOC-3P `tools/pulsard.py:788-830`, no kind test). The only kind
  test is that the inputs gathered behind one device port must all be the same kind (`:1080-1083`).
- The current value is not copied when an async wire is made across DSPs. Sim2k copies it (GetValue on the source,
  SetValue on the receiver); the fork does not ("not done by our tool", docs/module_loading.md §4.5 step 3). The new
  receiver cell holds whatever the heap held until the source sends again.
- Disconnect (`_unexport_async`, `:849-868`): the new, shorter list is put in place first, then the old list and
  the receiver's cell are freed. CHANGES.md row 18: a card hung once "with async wires between DSPs, cause not
  proven". OPEN-6.
- The daemon keeps MIDI off cross-DSP wires. `pc_midi` wired to a module on another DSP gets its own SNC2MIDI copy
  on that DSP (`tools/pulsard.py:637-640`, `_midi_copy :910-919`). `MidiFanOut` says "MIDI wires are async and must
  not cross DSPs" (`tools/pulsar_midi.py:243-244`). `_place` never splits a synth: "notes and gates are async; such
  wires between DSPs are not safe" (`tools/pulsard.py:1312`). Control wires (from an async output) are kept on one
  DSP by `_place` (`_control_wires :1284-1291`; CHANGES.md row 29).

### 2.2 Host writes ("host values")

- `set` / `set_many` → `set_in_pad`. An async pad gets op `set` (one word); a sync pad gets `both` (the two halves
  in one message, the f13e583 set-tear fix) (`tools/pulsar_modules.py:18`, `:900-902`; `tools/pulsard.py:841-871`).
- A `set` op becomes `Board.set_value`, one bus message `((dsp | 0x10) << 21) | addr, [value]`. The DSP's EPB0
  slave DMA writes the word; the DSP core does not run code for it (`tools/pulsar_loader.py:502-505`;
  docs/pcm_streaming.md §1.3 [C]). `set_both` exists because two separate writes more than a sample apart were heard as
  "new, old, new" on a Pulsar II (`tools/pulsar_loader.py:507-517`). That is fork-reported card evidence: host words
  land at arbitrary sample positions.
- `set_out_pad` writes an async output's value word directly (pad type 0x40000000, `:907-909`).
- DSP → PC ("host values" export, `tools/pulsard.py:1566-1586`): an async output gets the extra header `HOST_HDR |
  word` (`tools/pulsar_delay.py:227`, `:247-264`), so the DSP's `os_sendmsgPX2` also writes the value into a BAR dword
  that the PC reads without asking. The comment "only changes are sent" (`:1577`) is about the module's own sending
  policy. Whether a module sends on change or on every pass is module code. OPEN-5.

### 2.3 Transport of an async value (DOC-3P docs/dsp_boot_analysis.md §4.1-4.4)

- The main loop (`sloop`) runs the async chain (`_firstasync`, every module with fnAsync != 0), then `os_sysmsg`. It
  then waits until `wclk` passes `alastClk + asRatio`. The rate is at most fs / asRatio. `asRatio = max(10, min(30,
  rate // 3125))`, which is 14 at 44.1 kHz and 15 at 48 kHz (`tools/pulsar_loader.py:319`, `:325`). That gives about
  3,150 / 3,200 passes a second, fewer if the chain runs longer. (Lab research/runtime/OPEN-QUESTIONS.md Q7 is still
  open on the real rate and jitter.)
- `os_sendmsgPX2` (`sendmsgPX2toR7`) writes locally if the header's DSP field is its own DSP (one DM store).
  Otherwise it spins until `msgfifo` has room and queues a 10-word frame `[R7, PX2, 0x0FE0C030, 0x77777777 …
  0x11111111]`, or 2 words for a host target. Nothing is sent at that point (§4.3).
- Every IRQ1 (`os_sync`): if `curDSP == dspID` (round robin over numDSP, so once every 6 word clocks on a Pulsar II),
  the queued FIFO is snapshotted and sent by EPB1 DMA after the sync block (`os_epb1_int`, §4.4). The receiver's
  EPB0 slave DMA writes PX2 at the header's address.

## 3. Memory a sync module sees when it reads an async input

### 3.1 Where the input word points

| source | word read by `DM(input_i)` | word at `input_i + 1` (what an I7 read sees on odd clocks) |
|---|---|---|
| unwired, never set | `_null` (OS pair, 0) | `_null + 1` (0) |
| host value, async pad | the 1-word value cell | the next heap word (another module's cell or data) |
| async out, same DSP | `src.seg_mod + 5 + 2k` (value) | `src.seg_mod + 6 + 2k` (export word, 0 if no export) |
| async out, other DSP | the receiver cell (`dm.alloc(1)`) | the next heap word |
| sync out (pair) | half 0 of the pair (the even-clock value) | half 1 |

### 3.2 Timing

| writer | when the word changes, relative to the reader's sync code | evidence |
|---|---|---|
| same-DSP async code | anywhere in the main loop. IRQ1 preempts async code between instructions, so the sync code runs between two async instructions | DOC-3P dsp_boot_analysis.md §4.1, §4.4 |
| host `set` | any sample. The EPB0 DMA runs alongside the core, so the word may land before or after the reader's load in the same sample | DOC-3P `tools/pulsar_loader.py:507-509` (card observation by the fork) |
| other-DSP async code | queued, then sent in the sender's round-robin turn. Latency is 0..numDSP−1 word clocks of queueing plus up to one async pass, and the DMA then lands it at some point in the receiver's sample | DOC-3P §2.3; latency bounds HYP-A3 |

### 3.3 Atomicity and tearing

- **One word: no tear (HYP-A2).** Each write is one 32-bit word: one core store (`DM(a) = R`), or one 32-bit DMA
  word on EPB0. A SHARC instruction is not interrupted halfway, and a 32-bit DMA word is not split, so the reader sees
  either the old word or the new one. Falsify: a card run (§7 C1) in which a sync reader records a word that was never
  written.
- **More than one word: can tear.** This covers two async inputs that belong together (say a 2-word value, or a
  note and its velocity on separate pads), or an async output written in two steps:
  - same DSP: the async code's two stores can fall on either side of an IRQ1;
  - host: `set_many` sends one message per pad. The f13e583 `both` packing is per sync pad only (`:900-902`), so two
    pads can land in different samples;
  - other DSP: two `os_sendmsgPX2` calls can fall on either side of the FIFO snapshot, and so leave in different turns,
    numDSP samples apart (HYP-A4).
  A kernel that needs a consistent multi-word value must use one word, or a sequence/toggle protocol (§5).
- **MIDI words are built for this.** One MIDI message is one word `status<<16 | d1<<8 | d2`. The sender toggles bit
  31 on every message, and a receiver compares with the last word it saw (DOC-3P `tools/pulsar_midi.py:14-17`;
  docs/midi_synths.md §1.1, §1.3). A sync reader runs every sample, more often than SNC2MIDI can emit (at most one
  word per two async passes, `tools/pulsar_midi.py:169-170`). So it sees every message on a same-DSP wire (HYP-A5).
  Over a cross-DSP wire two messages could land in one DMA burst and the first would be lost. The daemon avoids such
  wires (§2.1).

### 3.4 Why an I7 read of an async input is wrong (HYP-A1)

A Type 15 `DM(input_i, I7)` reads `input_i + (wclk & 1)`. For any async source in §3.1 the odd-clock word is not the
value. For a same-DSP async output it is the export word, `0` without exports and `(n << 20) | list` with them.
Today's lab `param` is a sync pad (HYP-P1, experimental/llvm-sharc/HANDOFF.md "A param read changes from Type 14 …
to Type 15"; module/WRITER.md §8). The daemon does not check kinds on a wire (§2.1), so wiring PC MIDI In into a lab
`param` gives the value on even samples and the export word on odd samples. Falsify: card run C2 (§7).

## 4. Catalogue (OBS-cat, aggregates only)

Over 1,098 modules:

| measure | count |
|---|---|
| modules with any async pad | 833 |
| with an async input | 708 |
| with an async output | 438 |
| async pads only (no sync pad) | 347 |
| async input **and** sync output (a sync part that may read async inputs) | 444 |
| async output and sync input | 73 |
| async inputs in total | 7,394. Per module with any: median 2.5, p90 17, max 256 |
| async outputs in total | 1,674. Median 1, p90 4, max 123 |
| (for comparison) sync inputs / outputs | 5,678 / 3,228 |
| async input type, low nibble | 1 (int/1.31): 4,680; 2 (float): 2,519; 0xE (MIDI): 195 |
| modules with a MIDI (0xE) input | 104 |

The catalogue does not say whether the sync part or the async part reads a given async input. "444 modules with
async inputs and sync outputs" is an upper bound on factory precedent for phase 1, not a count of it. The fork names
one concrete case: Midi2snc's sync part outputs what its async part stored (docs/midi_synths.md §1.4), and SNC2MIDI's
async part reads what its sync part latched (§1.3). Both cross the sync/async boundary through the module's own
memory (DOC-3P).

## 5. Lab records

- research/module-format/FORMAT.md §6-§8 already documents seg_asyn, the seg_mod async words and the pad type bits
  (DOC-3P, OBS-cat). §8.2 marks nibble 0xE "event/MIDI word?" as HYP H3. The fork's `pulsar_midi.py:15` names
  type-0xE pads MIDI pads, which supports H3 (DOC-3P, not OBS).
- research/llvm/MEMORY-MODEL.md: `param` is "one word written by the host asynchronously … `Rn = DM(addr)`" in the
  absolute emission. experimental/llvm-sharc/HANDOFF.md (module form): HYP-P1 turns it into a sync pad read with I7.
  Phase 1 restores the absolute form for a separate kind and leaves `param` as it is.
- research/vcv/REPORT.md: many SCOPE controls the VCV ports rely on are async (Gain, Res, Gate, MLFO3 reset; OBS
  CAT), and control-rate jitter is flagged as a risk.
- research/runtime/OPEN-QUESTIONS.md Q7: the async-chain rate and jitter are unmeasured.
- module/WRITER.md: the writers refuse async outputs (`write_module.py:83-84`) and write numAsyncOut = 0,
  asyncCycles = 0, fnAsync = 0.

## 6. Proposal

### 6.1 sharc-kc: an `.abi` slot kind

```
slot <arg#> <name> async_in <f32|i32|midi> <DM word address>
```

- Storage: one word, not double-buffered. Access: loads only, `Rn = DM(addr)` (Type 14) in the absolute emission.
  In `--module` form it is `Rn = DM(input<i>)` (Type 14 with a type-3 relocation against `input<i>`), **never**
  `DM(input<i>, I7)`. IR rule as for `param`: loads only. The slot is a pad and is numbered with sync_in and param
  in `.abi` order.
- `midi` is an i32 with pad type nibble 0xE. The kernel handles the bit-31 toggle itself (§3.3), e.g. with a `state`
  slot holding the last word.
- A kernel may load an async_in more than once in one sample. The loads can differ if a write lands between them
  (§3.2). **sharc-kc rule (proposed):** load each async_in at most once per sample. That way the kernel acts on one
  value per sample. The verifier rejects a second load of the same slot, unless the kernel routes the value through a
  scratch word as G4-A4 does.
- No `async_out` kind in phase 1.

### 6.2 Writer (write_kernel_module.py)

- `PAD_KINDS` gains `async_in`. seg_desc pad type: `0x0001` for i32 (full range), `0x0002` for f32 (±1.0f, as
  HYP-P3), `0x000E` for midi (bounds 0..0xFFFFFFFF, as the catalogue's 0xE rows). `type & 0xC000 == 0` is the property
  that matters (§1).
- `check_site`: an `input<i>` that is an async_in accepts only the Type 14 load form (top byte 0x10, type-3 reloc,
  addend 0). The Type 15 / I7 form (0xAE) is refused for it, and Type 14 is refused for sync_in and param, so a mixed
  form cannot get through. A store to an input stays refused.
- The count of loads per sample (§6.1) is checked in the verifier, not in the writer.
- numAsyncOut stays 0, seg_asyn absent, fnAsync 0, flags as today. The seg_mod layout does not change.
- facts JSON: `inputs[i].kind = "async_in"`, `pad_type`.

### 6.3 Reader (read_module.py)

- The `.abi` parse gains the kind. The pad type in seg_desc must match the slot's (async or sync), and every
  relocation site of an async_in input must be the Type 14 load form.
- A module read from elsewhere (not lab-written) is reported with its async pad count and kinds, nothing more.

### 6.4 Loader model (reimpl_check, link_image, upstream_harness)

- `link_image --input inputN=addr` is unchanged: the input word and the seg_sync sites get the address. The image
  lists `input_kinds`. (Implemented without the proposed `--allow-pair-half` check: linking an async input to a
  sync pair is legal and reads half 0, §3.1.) `--value inputN=V` models set_in_pad: a 1-word cell and one `set` for
  an async pad. `reimpl_check.async_wire_ops` models the cross-DSP export plus the lab's value copy.
- A host value model: an async pad gets a 1-word cell and op `set`; a sync pad gets 2 words and op `both`, as
  `set_in_pad` does. upstream_harness `rack` mode then compares the op shape for an async_in pad (one `set`
  `"… value"`, no `both`) with the pin's `Rack.set_in_pad`. This is the TEST that ties the lab to f13e583.
- A cross-DSP async wire is modelled only as "the receiver cell is uninitialised until the first send". The lab
  loader writes the source's current value into it at connect time, as Sim2k does (§2.1). OPEN-4: whether the fork
  should, too.

### 6.5 Lab .dsp format and the kernel driver

- .dsp format: no new section and no new seg_mod word for phase 1. Only the pad type word and one instruction form
  change. The fork reads such a module as is (`ModuleClass`: `Pad.sync` is False) (DOC-3P).
- snd-pulsar kernel driver (kmod): no change. Host values use the existing SetValue message path
  (`pulsar_loader.py:502-505`), and wires are daemon ops (DOC-3P). Phase 2 host export uses the existing
  `HOST_HDR` BAR words (f13e583 `pulsar_delay.py:227`).

### 6.6 Phase 2 sketch: `async_out` (not proposed yet)

- A sync kernel could store an async output's value word (seg_mod+5+2k) from seg_sync, and same-DSP readers would
  see it. To export to another DSP or to the PC, `os_sendmsgPX2` must run. It turns IRPTEN off and on and spins until
  `msgfifo` has room, and the FIFO is drained from IRQ1 and EP1I. Called inside the IRQ1 handler, it would re-enable
  interrupts in the handler and could spin forever (HYP-A6, from DOC-3P dsp_boot_analysis.md §4.3). So async_out
  needs a seg_asyn function (fnAsync, I0 = module, primary register set, sysmsg 2 links it into the async chain,
  `pulsar_modules.py:659-665`). That means a second entry point in sharc-kc, a second section in the writer, flags |
  2, and nA shifting every seg_mod offset. Too large for "a start".

## 7. Card test for a future round (owner runs it; DSP 3 / DSP 4 only; nothing is run in this round)

Each test uses a lab-written kernel module with one `async_in` pad, `y = async_in` (bits copied) to a sync output,
and a second sync output `t = wclk & 1`. Both outputs are captured through bridge capture or `trace`.

- **C1 host word, no tear (HYP-A2).** `set_many` with a seeded sequence of 32-bit words, including 0x80000000,
  0x7FFFFFFF, and words with every byte distinct. Pass: every captured sample is a word that was sent, in the order
  sent, never a mix of two words. Also report the sample position of each change.
- **C2 kind mismatch (HYP-A1).** The same kernel built as a `param` (sync pad, I7 read), wired from PC MIDI In
  (SNC2MIDI, same DSP via `_midi_copy`). Expected: odd samples show the export word. Then the async_in build:
  expected value on every sample. This needs the owner's installed SNC2MIDI. The lab holds no factory module.
- **C3 MIDI on a same-DSP wire (HYP-A5).** async_in `midi` wired from PC MIDI In. Send N seeded note on/off
  messages at the ALSA rate limit. Pass: N distinct bit-31-toggled words seen, none lost. Report latency (ALSA send
  → first sample) as a distribution.
- **C4 cross-DSP async wire (HYP-A3, A4; only with explicit owner permission, given CHANGES.md row 18).** A source
  on DSP 3 (a host-set async output via `set_out_pad` on the lab module's own async output; this needs phase 2, or
  a factory module) and the reader on DSP 4. Measure latency in samples against numDSP and asRatio, and the
  initial cell value at connect (OPEN-4). Connect/disconnect 100 times, with a seed. Pass: no DSP stops. On any hang,
  stop and reset (owner).
- **C5 two words (tearing).** Two async_in pads written together with `set_many`. Report how many samples see one
  new and one old word. This tells VCV how much a 2-word value needs a sequence protocol.

## 8. Open questions (flagged)

- **OPEN-1, answered (decoder lane 43e76c8, decoder.v17.type14_reloc, DOC + TEST):** `Rn/Fn = DM(input<i>)` is
  Type 14, G = 0, D = 0, UREG `0000 nnnn` (bits 47-32 `0x100n`, TR p. A-63). The type-3 relocation patches ADDR,
  bits 31-0 (all 68 Type 14 relocation rows in the asm21k/ld21000 fixtures). Every address decodes to `dm_load_abs`,
  and sysmsg 6 rewrites bits 15-0. check_site also requires UREG column 0, so DAG1 loads and the MODE1 load are
  refused. Original question: the Type 14 load form with a type-3 `input<i>` relocation is the form
  `_priv` already uses (top byte 0x10). Whether sharc-kc's absolute `param` emission is exactly that T14 encoding has to
  be confirmed by the decoder lane before the writer accepts it. Nothing is invented here.
- **OPEN-2:** pad type bits beyond the low nibble for async inputs (bit 13 0x2000, bits 16-31; FORMAT.md §8.2 H4)
  are unknown. Does a plain 0x0001 / 0x0002 / 0x000E make SCOPE or the daemon treat the pad differently from factory
  pads (e.g. SNC2MIDI's 0x20000E)? The daemon only looks at `& 0xC000` and `& 0xF` (DOC-3P
  `scope_device.py:1093-1095`, `:1165`).
- **OPEN-3:** the min/max of an async f32 pad. Does anything use them for async pads (scaling is in the caller,
  module_loading.md §5 [L])?
- **OPEN-4:** the initial value of a cross-DSP receiver cell. The fork does not copy it (module_loading.md §4.5
  step 3); Sim2k does.
- **OPEN-5:** does a factory async source send on every pass, or only on change? The rate of cross-DSP traffic and
  the "stale until first send" window depend on it.
- **OPEN-6:** the hang with async wires between DSPs (CHANGES.md row 18), cause not proven. Until it is, phase 1
  should be used only on same-DSP wires and host values. Should link_image warn on a cross-DSP async source?
- **OPEN-7:** whether one 32-bit EPB0 DMA write is atomic against a core read in the same cycle (HYP-A2). The
  manuals in the lab's manual set should be checked for DMA/core arbitration on the 21065L before C1.
- **OPEN-8:** the real async-chain rate and jitter (runtime OPEN-QUESTIONS Q7). It bounds MIDI latency, but does not
  matter for correctness in phase 1.
- **OPEN-9:** the sharc-kc "one load per sample" rule (§6.1). Is it a verifier rule, or a documented property of
  the kernel the VCV developer writes?
- **OPEN-10:** whether the daemon should refuse sync-out → async-in and async-out → sync-in wires. That is a
  coordinator/third-party question, not a lab change. The lab can only refuse the second for its own modules, by
  declaring the right kind.
