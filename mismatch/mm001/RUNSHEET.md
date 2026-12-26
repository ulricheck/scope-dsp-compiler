# MM-001 operator run sheet: LINVOL gain law and Vol update timing

Status: **plan only, not authorised by this assignment.** It runs only after the
coordinator issues R9 (ARTIFACT-REQUESTS.md) under HARDWARE-VALIDATION.md. A
separate studio operator performs every hardware action. Files are exchanged by
hand. Nothing here connects to STUDIOPC, a board or a daemon.

Machine-readable source of truth: `mismatch/mm001/plan.json`. The thresholds in
it are fixed **before collection** (integration/MISMATCH-LINVOL.md, decision 3).
Changing them after a capture invalidates the analysis. `analyze.py` rejects a
manifest whose tolerance or plan hash differs from the plan.

## A. Preconditions (all must be ticked before any trial; record in each manifest)

| # | Check | Manifest field |
|---|---|---|
| A1 | The coordinator authorised this run (R9), and an operator other than the analyst performs it | `mm001.operator` REQUIRED |
| A2 | Live identity rechecked: board model and PCI slot (candidate 04:01.0 Pulsar2), and the marking of the DSP that runs LINVOL. The owner reported markings "ADSP-21065L KS-240 EDC5245A-0.3 0021". Record the chip actually used | `board.*`, `dsp.identity`, `dsp.chip_marking`, `dsp.index` REQUIRED |
| A3 | Driver version (pinned commit), daemon version, sample rate 48 000 Hz, clock source and lock | `driver_version`, `daemon_version`, `clock_source` REQUIRED |
| A4 | Capture path isolated and muted. Monitoring and amplifiers disconnected. The stimulus contains ½ FS DC | `mm001.isolated_muted_path`, `mm001.monitoring_disconnected` REQUIRED |
| A5 | A written restore procedure exists and has been tried once | `mm001.restore_procedure_tried` REQUIRED |
| A6 | Only existing atoms (LINVOL plus stock sources and sinks). No new native code (G4/G5 review) | `graph.json` export |
| A7 | Path class decided before collection: `digital_loopback` (no converters, preferred) or `analog`. An analog path must be DC-coupled, otherwise the DC method is invalid (`DC_DROOP`) | `mm001.path_class`, `mm001.path_class_confirmed` REQUIRED |
| A8 | Vol is applied at the event samples by a sample-accurate DSP-side source (`dsp_sample_accurate`), or else by host or bridge control (`host_async`; then timing results are relative to nominal events only) | `mm001.vol_event_source`, `mm001.vol_driver` REQUIRED |
| A9 | VCV-on-SCOPE bridge: installed Rack and Fundamental versions, plus the volt↔code mapping if the bridge drives Vol (`none` if Vol codes are raw) | `mm001.rack_version`, `mm001.fundamental_version`, `mm001.bridge_scaling` REQUIRED |

Abort and restore if any check fails, if clipping is observed, or if anything
unexpected reaches a monitor.

## B. Generate the stimulus set (offline, any machine)

```bash
python3 -I mismatch/make_stimulus.py generate RUNS --path-class digital_loopback   # or analog
cat RUNS/STIMULUS-SET.sha256     # must equal plan.json stimulus_set_sha256
# 3b45b1bd002b89a951bb9e36055f1afccf58cd329ca86bf045b0baf5896d7540
```

This creates 17 run directories. Play each `stimulus.f32le` through LINVOL `In`
(mono binary32, 48 kHz, 15 360 samples = 0.32 s). Apply the `events.json` Vol
codes to LINVOL `Vol` at the given sample indices, and capture LINVOL `Out` from
sample 0 of the stimulus.

| Step | Runs | Vol | Input | Purpose |
|---|---|---|---|---|
| 0 (calibration, mandatory first) | `cal-t1` (required), `cal-t2`, `cal-t3` (recommended) | 2³¹−1 throughout | 0, then +½ FS [1920, 3840), then −½ FS [3840, 5760), then markers | bridge/path scale and offset, latency, clipping, DC coupling |
| 1 (sweep) | `sweep-pos-k{1..7}`, `sweep-neg-k{1..7}`; **k = 1, 4, 7 required for both signs** | 0 at 0; 2²⁹ at k+960; 2³⁰ at k+1920; 3·2²⁹ at k+2880; 2³¹−1 at k+3840 | ±½ FS DC [0, 5760), then markers | gain law (HYP-L1..L3), sign, update timing (HYP-L4) |

Latency markers (all runs, Vol at 2³¹−1, levels × run sign): a step to 0 at 5760,
an impulse of ¼ FS at 7680, a step to ∓½ FS at 9600 and a step to 0 at 11520.
The analysis measures latency from these markers by three independent methods.
The latency must be ≤ 1 500 samples (31.25 ms).

Run step 0 first and analyse it before the sweep:
`python3 -I mismatch/analyze.py RUNS-RETURNED/cal-t1 --out REP0`. The report
then shows `INCOMPLETE_SET` (expected). Stop if it shows `CLIPPING`, `DC_DROOP`,
`CALIBRATION_FAILED` (digital path: |y − x| > 2⁻²⁰ FS) or a scale outside
[0.25, 2]. Fix the path or levels, and restart with a new run ID.

## C. Acceptance thresholds (fixed now)

| Path class | Gain criterion per law | Offset | Latency methods must agree |
|---|---|---|---|
| digital_loopback | every steady sample: max\|y − G·x\| ≤ 2⁻²⁰ FS and RMS ≤ 2⁻²⁰ FS, with no fit (HYP-L1 also accepts both SSFR results of a manual-ambiguous tie) | included | exactly (0 samples) |
| analog | every segment with G > 0: \|20·log10(ĝ/G)\| ≤ 0.05 dB (RMS ≤ 0.05 dB) after the step-0 scale and offset | ≤ 1e-4 FS (−80 dBFS); droop ≤ 1e-4 FS | within 1 sample |

Steady windows start at event + latency + 480 and end at the next event +
latency − 64. A law is accepted only if it passes in every sweep run. Exactly one
accepted law gives a verdict. None gives `NONE`, and several give `AMBIGUOUS`.
Timing: all Vol-change delays equal 0 → `sync`; equal and non-zero →
`sync_fixed_control_delay`; change time independent of the 1..7 sample offset
→ `block_quantised` (HYP-L4 supported, B bounded below only); otherwise
`async_jitter` (HYP-L4 supported).

## D. What to return (one directory per run, originals kept immutable elsewhere)

For every run you captured:

1. `stimulus.f32le` and `events.json` **unchanged**. The analysis regenerates
   them from the plan and rejects any difference.
2. `response.f32le`: LINVOL `Out`, mono little-endian binary32, exactly 15 360
   samples, full scale = 1.0. For a SCOPE int32 1.31 capture, convert by
   value / 2³¹ (round to nearest, no dither, no resampling, no normalisation),
   and record that in `conversions`.
3. `graph.json`: the SCOPE graph export actually loaded, with the LINVOL `In`,
   `Vol` and `Out` pad indices. Set `"synthetic": false` only if it is a real
   export.
4. `manifest.json`: fill **every** field whose value starts with `REQUIRED`.
   Also fill `utc_timestamp`, `expected_latency.value` (operator expectation),
   `pins`, `reset_sequence`, `capture_path`, `conversions` and all `mm001.*`
   operator fields. Set `"synthetic": false` only for a real hardware capture.
5. Seal: `python3 -I mismatch/make_stimulus.py seal RUN`. This recomputes
   `graph_hash`, sets the plan tolerance for the path class and rewrites
   `SHA256SUMS`. It refuses while any `REQUIRED` remains. Then check with
   `python3 -I oracle/validate_capture.py RUN` → PASS.
6. Optional but recommended (sweeps): `vol.f32le`, the LINVOL `Vol` pad
   tapped and captured **in the same capture timebase as `Out`**. It is mono
   binary32 with value = code / 2³¹ and 15 360 samples. Declare it in
   `manifest.json`:
   `"extra_files": [{"name": "vol.f32le", "format": "f32le", "unit": "vol_code_over_2^31", "sha256": "filled-by-seal"}]`.
   `seal` fills in the sha256 and adds the file to SHA256SUMS. With it, the
   timing is measured against the **measured** Vol change, so a sync atom fed
   by late or jittered Vol delivery is classified correctly. The Vol delivery
   delay and jitter are then reported separately. Either supply it for all
   sweep runs or for none: a mixed set gives `unresolved` timing. Any other
   file in a run directory must also be declared, or the validator rejects it
   (`undeclared file`).
7. Separately: the operator's restore procedure, and a note of anything
   unexpected (clipping, dropouts, xruns, clock unlock).

## E. Analysis (the day the files arrive)

```bash
python3 -I oracle/validate_capture.py RUN            # per run, structural
python3 -I mismatch/analyze.py RETURNED/ --out REPORT  # all runs; writes mm001-report.{json,md}
```

The report says "SYNTHETIC – not hardware evidence" if any manifest or graph is
marked synthetic. It says "INCOMPLETE METADATA – not hardware evidence" while
any `REQUIRED` remains. Otherwise it is an **OBS candidate** that still needs
coordinator review before STATUS.md records a claim.
