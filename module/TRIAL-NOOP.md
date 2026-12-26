# TRIAL-NOOP: operator load/unload of the original no-op module

> **OWNER-GATED: NOT AUTHORISED. DO NOT RUN.**
> This is a plan only. No agent executes any step. A human studio operator may run it only after the owner gives
> written authorisation under G5 / HARDWARE-VALIDATION.md, with a separate review. Answers A6 OPEN-QUESTIONS Q2:
> does the DSP OS accept a plain 0x521c module and return to baseline on unload?

## 1. Preconditions (all required, record each in the run manifest)

1. Written owner authorisation for this trial ID, naming the operator and the date.
2. Board identity confirmed from photos or markings: the Pulsar II at 04:01.0, board ID 6, six ADSP-21065L
   (ASSUMPTIONS A-1, A-5; D-012, D-015). If it is not a 21065L, **stop**: the encodings need review.
3. Software exactly as in the 24 Dec baseline: snd-pulsar driver/daemon 0.6.1 stack, pulsard running, card
   booted, `status` OK. Record `pulsarctl status` output, the driver and daemon versions, and the upstream commit.
   The open loader must be at 0.6.1 or ff06f21 so that it matches the code exercised offline.
4. Audio safety:
   - outputs muted;
   - monitoring and speakers disconnected;
   - no recording session open;
   - empty rack or a known saved project, with its file hashed.
5. Restore procedure rehearsed: pulsard `reset`, or daemon restart and re-boot of the card, then `load_project`
   of the saved baseline (A6 Q6).
6. Target DSP: one of the **empty DSPs 3, 4 or 5** in the baseline (`status` shows no modules there). Never DSP0
   or DSP1 (I/O drivers) and never DSP4 if the sync-plate timer is in use. Record the choice.
7. Files copied to the operator machine by file exchange only, then verified with `sha256sum`.

## 2. Files and hashes (from lab/module at the commit that adds this file)

| file | how it is produced (offline, lab side) | bytes | sha256 |
|---|---|---|---|
| `labnoop.dsp` | `lab_module_encode module/kernels/noop.kernel.tsv > n.tsv`, then `python3 -I module/writer/write_module.py n.tsv labnoop.dsp --kind noop` | 509 | `62fa515901b1f130625b2f0fdfd29d13a79d46840c388eb360fe9dc47bd85b38` |
| `labgain.dsp` (step 2 only, separately authorised) | the same flow with `gain.kernel.tsv` | 885 | `60ea5a232edbe37dfcbd55ff3a2de66a8ef0a6f646656455ec04259763773af0` |

`labnoop.dsp` contents (WRITER.md §6):
- seg_sync: `JUMP ret_sync (DB); NOP; NOP` (3 words);
- seg_mod: 6 words;
- seg_desc: no pads, syncCycles 3;
- seg_name: `LabNoop`;
- one import, `ret_sync`;
- no seg_init, seg_asyn or seg_id.

The lab's offline evidence for exactly these bytes:
- `module.noop.*` tests: inspector, reader, re-implemented loader, upstream host-only link/unload, lab-machine
  execution.

## 3. Procedure (operator only)

Step 0, dry link on the operator machine (no DSP access):
`pulsar_modules.py link labnoop.dsp --dsp N --ops` against the user's own `puls2os<N>.21k`. Expected:
- zero unresolved symbols, no `.ol` library;
- exactly 4 ops:
  - UploadData seg_mod, 6 words, inside 0xC400–0xDFFF;
  - UploadCode seg_sync, 3 instructions, inside 0x8000–0x97FF;
  - patch of the jump site := the image's `ret_sync`;
  - SetValue `_firstsync` = seg_sync base.
- Offline with the synthetic stub, the lab obtained the same shape at 0xC520 / 0x8200 (addresses will differ on
  the real image).
- Any deviation in shape means **stop**. Send the output back. Do not load.

Step 1, load and unload via pulsard, with the module file placed in its DSP directory (runtime REPORT §2.10 item 6):
1. `status` (baseline): heap free PM/DM and the cycle use of DSP N.
2. `load labnoop.dsp` on DSP N. Wait 10 s. `status`.
3. `unload` the instance. Wait 10 s. `status`.
4. Repeat 2–3 two more times (3 cycles in total).

## 4. Expected observable outcome

| after | expected | basis |
|---|---|---|
| load | the command succeeds. DSP N lists `LabNoop`. PM free −3, DM free −6 against baseline. Declared sync cycles +3 of the budget 937 (A-2). wclk keeps advancing and other DSPs are unchanged. No audible change (outputs muted, and the module touches no data) | offline link ops; budget accounting (pulsard sums syncCycles); the module only jumps on |
| unload | the command succeeds. `status` heap and cycle values equal the baseline exactly. `_firstsync` is back to `ret_sync` (if `peek` is available) | upstream unload ops (offline TEST); heaps returned to baseline in the offline harness |
| 3 repetitions | identical numbers each time | no state is kept |

## 5. Abort criteria and restore

Abort immediately, and do not retry, on any of:
- the dry link deviates from §3 step 0;
- a load/unload error;
- `status` timeouts;
- wclk stops or its rate changes;
- a DSP or daemon becomes unresponsive;
- any change on DSPs other than N;
- heap values not back to baseline after unload;
- any unexpected audio activity.

Restore:
1. pulsard `reset`. If that fails: restart pulsard, re-boot the card through the loader, then `load_project`
   of the hashed baseline.
2. Confirm `status` equals the baseline.
3. If the card does not recover: power-cycle the host per the owner's procedure.
4. Record each step with a timestamp.

## 6. Evidence returned (operator-supplied only)

One directory per run, file exchange only, with `SHA256SUMS`:
- `manifest.json` with:
  - trial ID and authorisation reference;
  - UTC timestamps;
  - board ID, PCI slot, DSP N;
  - driver, daemon and upstream versions;
  - sha256 of the uploaded `.dsp`;
  - the operator's name or role.
- `dry_link.txt`: the step 0 output.
- `status_*.json`: baseline, after each load, after each unload.
- Daemon and kernel log excerpts (pulsard log, `dmesg` lines of snd-pulsar) for the trial window.
- Free-text notes on any deviation and on restore actions.

The lab does not connect to the operator machine, does not run commands there and does not receive live access.
Captures are untrusted data. Results are classified OBS (operator), never TEST.

## 7. What a pass does and does not show

- **Shows:** the OS accepts a plain unscrambled module built by the lab, runs it in the sync chain without
  disturbance, and unload restores the state (Q2).
- **Does not show:** numeric correctness of the gain kernel, cycle accuracy (Q4), cross-DSP behaviour (Q5).
  Step 2 (`labgain.dsp`, unconnected, so it reads `_null`) and step 3 (a signal test) each need their own
  authorisation and review.
