# Cross-DSP sync-output slots (D-048)

> **Update 2026-12-31 (round 7, module lane pin f13e583):** the sections below describe the fork at 739a2a6
> (also 6a1f116 and ff06f21 for this code) and stay as recorded. From f13e583 on the blocks lie 0x40 apart on a
> Pulsar II: **28** cross-DSP slots on DSPs 0-4 and **156** on DSP 5. See "Pin f13e583" at the end. The lab's
> default model is now f13e583; `--driver 739a2a6` gives the old one.

Module lane, 2026-12-30. Question: our loader re-implementation refused a module with 17 sync outputs
("sync block full"), while the private catalogue lists 73 modules with more than 12 sync outputs. Which
part is wrong?

Evidence classes (SPEC.md): **DOC-3P** = third-party source or document, cited by file:line (owner's
snd-pulsar fork, `sharc-lab-external/studio/fork-739a2a6`, GPL-2.0-or-later; its `tools/pulsar_modules.py`
is byte-identical to pin 6a1f116, sha256 `b9cbbd05…`). Its own tags: [C] = read from code, [L] = likely.
**OBS-cat** = aggregate over the private catalogue `reference/dsp-catalog.json` (24 Dec export, untrusted;
no module names or rows here). **TEST** = a CTest in this lane. **HYP** = assumption with a falsifying test.

## Answer

The re-implementation was wrong, not the catalogue and not the hardware model. `reimpl_check.link_image`
gave **every** sync output a slot in the DSP's sync block. The driver gives a slot only to an output that
is **read on another DSP** (or by the PC). Every other output, connected on its own DSP or not connected,
keeps its own word in `seg_mod`. So a module with 17 or 64 sync outputs loads on any DSP. The limit
applies to the number of cross-DSP sync wires that leave a DSP.

The limit is:

| | DSPs 0-4 (Pulsar II) | DSP 5 (last) | Evidence |
|---|---|---|---|
| owner's fork, cross-DSP sync outputs per DSP, all modules together | **12** | **236** | DOC-3P + TEST |
| original SCOPE software (Sim2k) | not fixed per DSP: it moves neighbour blocks, the whole comm area ends at 0xC300 | | DOC-3P [C], number HYP |

The fork really rejects a 13th cross-DSP sync output from DSPs 0-4 (case c). That is a gap in the fork:
moving neighbour blocks is not implemented. It is not a limit of the card. It matters only when more than
12 outputs on one DSP go to other DSPs. Modules with many sync outputs are not the issue.

## Findings

1. **Constants and slot arithmetic are read correctly** (DOC-3P, TEST). `COMM_BASE = 0xC080`,
   `TCB_SPAN = 0x20`, `SYNCPC_LIMIT = 0xC300` (pulsar_modules.py:46-48). Boot leaves `tcb_count = 3` at
   base `0xC080 + 0x20·d` (:403-405). The append path is `count += 1`, slot `base − 4 + 2·count`, i.e.
   `base + 4 + 2k`, a 2-word pair (:743-744; docs/module_loading.md:446-454). Refusal when
   `base + 2·(count+1) + 1 >= limit` (:739-740). The limit is the next DSP's base, or 0xC300 for the last
   DSP (:752-757). That gives 12 slots on DSPs 0-4 and 236 on DSP 5 (TEST `module.syncslots.capacity`;
   `module.syncslots.dsp5`: 236 fit, 237 do not). The fork's prose is looser: "≈13 slots per DSP"
   (docs/module_loading.md:545) and "11 per DSP" (tools/pulsard.py:291). The code gives 12.
2. **Not every sync output takes a slot** (DOC-3P [C]). `Rack.connect` uses the module's own word
   (`_map_syncout`, :515-521: slot if allocated, else `seg_mod + 5 + 2·nA + j`) for a same-DSP sync wire.
   It calls `share_sync_output` → `alloc_sync_output` only for another DSP or with `slot=True`
   (:797-822, :824-835). `alloc_sync_output` is idempotent per output (:737-738). The daemon checks only
   cross-DSP sync wires before placing a device ("%d cross-DSP sync wires from DSP%d", pulsard.py:1305-1320),
   reuses freed slots, and hands idle ones back (:291-351). This is where our model went wrong (case a): it
   allocated all outputs at load time.
3. **Original SCOPE software** (DOC-3P, from the fork's reverse-engineering notes, not checked by us).
   Sim2k gives a slot to every *connected* sync output, probably even on the same DSP [L]
   (docs/module_loading.md:440-443). When a block would hit its neighbour it shifts the neighbours
   (moveSyncOutput), up to 0xC300, and fails only with "Required audio transfer bandwidth between DSPs too
   high" (:457-460). **HYP-S1**: the board-wide capacity is the whole comm area 0xC080..0xC2FF (640
   words). Each block takes 7 + 2k words (base+0..3 header, k pairs, EOM at base + 2·count). That gives
   at most about 299 slots for six DSPs together. Falsify: a Sim2k project on STUDIOPC with more than 12
   cross-DSP outputs from DSP 0 (owner only, not in this lane).
4. **Board size** (DOC-3P). `tcb_base_limit` uses the board's last DSP (13 on the 14-DSP SCOPE board,
   tests/test_boards.py:428-440). Our `tcb_limit` fixes the last DSP at 5 and is valid for Pulsar II only.
   `link_image` accepts only DSPs 0-5.
5. **Catalogue `sync` flag** (DOC-3P, OBS-cat). The exporter writes `sync = bool(pad.type & 0xC000)`
   for every non-input pad, async outputs included (pulsard.py:411-425; pulsar_modules.py:57, :242-250).
   This is a pad *type* bit: it means audio rate. It is not a slot request, and it does not count
   `numSyncOut` directly. OBS-cat: in none of 1098 modules does a `sync` output come before a non-sync
   output. That fits the descriptor order (async outputs, then sync outputs) but does not prove the count.
   656 modules have at least one sync output. 73 have more than 12, with counts 14 (8 modules), 15 (1),
   16 (35), 32 (9), 36 (1), 45 (1), 48 (7) and 64 (11). None has more than 236. Their `fixed_dsp` values
   are none (60), 0 (4), 1 (4) and 2 (5). The catalogue does not contradict the fork. It says nothing
   about how many outputs are wired across DSPs (cases b/d: the catalogue counts pads, not slots).
6. **Type-dependent slot size** (case d): none found (DOC-3P). Every slot is a 2-word I7 pair whatever the
   pad type (:742-744). Async outputs never use the sync block. They export through header lists
   (`_export_async`, pulsar_modules.py:865-882).

## Code change (TEST)

- `reimpl_check.link_image(..., shared=None)`: `shared` lists the outputs that get a slot. They are
  allocated in ascending order. The others keep `seg_mod + 5 + 2·nA + j`, as `_map_syncout` does. The
  default `None` = all outputs, the earlier behaviour and the worst case. It is unchanged, so every
  existing image and test stays identical. A refusal now says how many slots were asked for, the
  capacity, and that only cross-DSP outputs need one. New helpers: `sync_slot_capacity(dsp)` and
  `parse_shared(spec)`.
- `link_image.py --shared-outputs all|none|J,K,...`. It is passed to both loaders.
  `upstream_harness.upstream_image(shared=)` and `kmod --shared-outputs` call the fork's
  `alloc_sync_output` for exactly those outputs.
- Tests `module.syncslots.{capacity,full,local,shared,dsp5,cli}` use synthetic modules with 4, 17, 64,
  236 and 237 sync outputs, built with the lane writer. `module.syncslots.fork` (skip 77 without
  `LAB_SNDPULSAR_FORK_DIR`) runs `--loader both` on DSP 3 for `none`, `0,5,16` and 12 shared outputs.
  It requires identical images and checks that the fork itself refuses all 17. It passed against
  `studio/fork` (6a1f116) on 2026-12-30.
- **For the coordinator** (integration/ is not this lane's folder): the kit tools call
  `link_image.py --dsp 3` with the default `all`: `integration/studio_kit/v11run.py`, `mock_pulsard.py`
  and `integration/g4_exec.py`. For a module with more than 12 sync outputs they should pass the outputs
  that the plan actually wires to another DSP.

## Open, and a silent card test (plan only, not run)

The fork's behaviour is clear from its code. Two things are not established on a card: (i) whether 12
cross-DSP slots from one DSP really travel correctly, and (ii) whether a same-DSP reader of a module's own
output word sees the right I7 half (docs/module_loading.md:440-442, "Overlap of the local syncOut words").
Plan, owner approval needed, no audio path, outputs never reach a converter:

1. Build `so17` (17 sync outputs, output j writes the constant j+1, no inputs) and a reader module with
   13 sync inputs and no outputs, both with this lane's writer.
2. With the fork's daemon, load `so17` on DSP 3. Expect it to load, with `tcb_count` still 3 (no sysmsg 0xB).
3. Wire 12 outputs to the reader on DSP 4. Expect 12 sysmsg 0xB, count 15 at 0xC0E0. Read DM
   0xC0E0..0xC0FF and the reader's input words read-only. Expect slot k = 0xC0E4 + 2k to hold j+1.
4. Wire the 13th output. Expect the refusal "sync block full" / "does not fit" and no change on the card.
5. Wire one output to a reader on DSP 3. Expect it to read the own word `seg_mod + 5 + j` (no slot) and
   get j+1.
Unload everything and check `_firstsync` → `ret_sync` and the block count.

## Pin f13e583 (2026-12-31, round 7)

The owner moved the driver pin to the fork's integration commit f13e583 for round 7. Between 739a2a6 and
f13e583 there are 31 commits (20 without merges). Only feature/wider-sync-blocks (fda113a, merged 2437edb) changes what this file
models. Evidence class DOC-3P (fork at f13e583, `sharc-lab-external/studio/fork-f13e583`, read only) unless
marked. `pulsar_modules.py` sha256 `cc1a725e…`, `pulsar_boards.py` `7e6381ef…`. `sc_decode.py` and
`sharc_dis.py` are unchanged.

### What changed

| | 739a2a6 | f13e583 | Evidence |
|---|---|---|---|
| block base of DSP d | 0xC080 + 0x20·d (pulsar_modules.py:46-47, :404) | 0xC080 + `sync_span`·d (:405), `sync_span` = 0x40 for PULSAR2 (pulsar_boards.py:30), 0x2C for SCOPE (:31-32) | DOC-3P |
| who sets the span | constant `TCB_SPAN` | `Rack` passes `board.sync_span` to each `PlutoDsp` (pulsar_modules.py:786); a bare `PlutoDsp` keeps 0x20 (:388) | DOC-3P |
| limit | next block's base, 0xC300 on the last DSP (:752-757) | `tcb_base + tcb_span`, 0xC300 on the last DSP (:757-762) | DOC-3P |
| refusal | `base + 2·(count+1) + 1 >= limit` (:739-740) | `tcb_room() <= 0` (:740), `tcb_room = (limit − base − 2) // 2 − count` (:753-755) | DOC-3P |
| slot k | `base + 4 + 2k` (:741-742) | the same (:742-743) | DOC-3P |
| boot | sysmsg 0xB, count 3, base 0xC080 + 0x20·d | the same with `sync_span`, sent from the last DSP down so no block lands on one not yet moved (pulsar_loader.py:264-268, :326) | DOC-3P |
| capacity, Pulsar II | 12 on DSPs 0-4, 236 on DSP 5 | **28** on DSPs 0-4, **156** on DSP 5 | DOC-3P + TEST |
| first slot on DSP 3 | 0xC0E4 | **0xC144** | DOC-3P + TEST, OBS (round 6) |

Arithmetic for f13e583: DSPs 0-4, (0x40 − 2) // 2 − 3 = 28. DSP 5: base 0xC080 + 5·0x40 = 0xC1C0,
(0xC300 − 0xC1C0 − 2) // 2 − 3 = 156. The two refusal tests give the same capacity for the same span. The
fork's own test asserts 28 and 156 (tests/test_boards.py:437-447, `test_sync_blocks_fill_the_area_and_never_meet`; boot order :449-458).
`docs/device_format.md:586` now says "28 per DSP on a Pulsar II, 18 on a Scope card". `docs/module_loading.md:545`
("≈13 slots per DSP") and the comment at pulsard.py:1329 ("past 11") were not updated in the fork. The code
gives 28.

**OBS, round 6** (HARDWARE-VALIDATION.md, T3 round 6): the installed tools were at 57f785d, which already
contains fda113a. The card's loader put the sync-out slots at 0xC144…0xC154. That is base + 4 + 2k for
DSP 3 at 0xC140, as f13e583 computes. The lab rehearsal used 0xC0E4 (the 739a2a6 model). So the card and
f13e583 agree, and the round-6 difference is explained.

### Other changes between the pins that touch this lane

- **`set` on a sync input** (fix/both-halves-at-once, 67eb9c7): `Rack.set_in_pad` now emits one op
  `("both", dsp, addr, value, label)` for a sync pad instead of two `set` ops (pulsar_modules.py:888-903, op
  documented at :18). `execute` sends it as `Board.set_both`: the two `set_value` messages go to the card in
  one FIFO write (:942-943; pulsar_loader.py:507-517). It does not change any image or slot. The harness now
  accepts the op shape `both(...)` for pin f13e583 only. `module.*.rack_fork` checks one `both` per sync pad
  (f13e583) and one `(2nd half)` set per sync pad (6a1f116).
- **The daemon also counts the bus** (pulsard.py:353-366, not in `pulsar_modules`): a fresh slot is given only
  while `bus_words − 1 − pc_window − used` stays above 0, where `bus_words = int(30e6 / rate − 8·num_dsp − 29 − 67)`
  and `used` = slots in use on all DSPs. For a Pulsar II (6 DSPs) that is 536 words at 44.1 kHz, 481 at 48 kHz
  and 168 at 96 kHz (our arithmetic). `pc_window` is at least 2 (two playback slots, pulsar_loader.py:904) and
  at most 74 with 64 bridge channels and 8 glide lines (0x1C9 − 0x180 + 1). At 44.1 and 48 kHz the 296 block
  slots (5·28 + 156) all fit, so the blocks are the limit. At 96 kHz the bus is the limit (CHANGES.md says the
  same). The lab's re-implementation models `pulsar_modules` only. It does not model this daemon check (HYP:
  the kits run at 44.1 kHz, where it never binds).
- **Placement in the daemon** (`_sync_slots_left` and `_place`, pulsard.py:1281-1433): control wires keep modules on one DSP, and a
  split device keeps a slot for each of its outputs (1a714aa). This is daemon placement of SCOPE devices, not
  the lab loader's job. No change here.
- pulsar_boards.py: only `sync_span` changed. pulsar_loader.py: `tcb_init` order, `set_both`, the bridge
  ioctl (64 channels). Neither is imported by the harness except `pulsar_boards`.

### Uncertain (not stopped on)

- The fork's test exempts the last DSP from "the length in a bus header has five bits" (count − 3 < 32,
  tests/test_boards.py:446). DSP 5's block may hold 156. How the OS sends a block longer than 31 pairs is not
  explained in the fork [L]. It only matters for more than 31 cross-DSP outputs from DSP 5. No kit uses that.
- The fork reports a card test of all outputs of all DSPs (CHANGES.md, feature/wider-sync-blocks). That is the
  fork's claim (DOC-3P), not a lab measurement.

### Code change (TEST)

- `reimpl_check`: `SYNC_SPAN = {"739a2a6": 0x20, "f13e583": 0x40}`, `DEFAULT_DRIVER = "f13e583"`, and
  `PIN_DRIVER` (ff06f21, 6a1f116 → 739a2a6; f13e583 → f13e583). `tcb_base`, `tcb_limit`,
  `sync_slot_capacity` and `link_image` take `driver=`. Each model keeps its own refusal test. `check()`
  (the bare `PlutoDsp(stub, 1)` of ff06f21, `--connect`) is unchanged: a bare `PlutoDsp` keeps 0x20 in
  f13e583 too.
- `link_image.py --driver f13e583|739a2a6`. The default is f13e583. With `--loader upstream|both` the model
  follows the checkout's pin, and a conflicting `--driver` is exit 2.
- `upstream_harness`: pin `f13e583` (4 file hashes). `upstream_image` builds `PlutoDsp(..., sync_span=
  PULSAR2.sync_span)` for that pin, as `Rack` does, and checks that the value is 0x40. `rack` checks the six
  block bases, the DSP 3 limit and `tcb_room()` after boot against `reimpl_check`.
- Tests: `module.syncslots.{capacity,full,local,shared,dsp5,cli}` now use the f13e583 model (28 / 156;
  `full` uses 33 outputs, `dsp5` 156 fit and 157 do not). `module.syncslots.driver739` runs the same cases
  under 739a2a6 (12 / 236, first DSP 3 slot 0xC0E4). `module.syncslots.fork` (pin f13e583) and
  `module.syncslots.fork_old` (pin 6a1f116) run `--loader both` on DSP 3 for `none`, three outputs and a full
  block. They check that the fork refuses one output more, and that a conflicting `--driver` is refused.
