# mismatch/ — MM-001 offline tooling (LINVOL gain law and Vol update timing)

Behavioural track (SPEC.md), record `integration/MISMATCH-LINVOL.md`. Everything
here is offline. It uses the Python standard library only and has no hardware,
network or STUDIOPC access. It prepares an operator run under
HARDWARE-VALIDATION.md and analyses the returned files on the day they arrive. No
file in this folder is a measurement.

| Path | Purpose |
|---|---|
| `mm001/plan.json` | Single source of truth: Vol codes, event indices, trial offsets, signs, layout, analysis windows, **pre-fixed tolerances**, hypotheses, pinned stimulus-set digest |
| `mm001/RUNSHEET.md` | Operator procedure: preconditions, step 0, sweep, thresholds, files to return |
| `mm001lib.py` | Layout, binary32 I/O, gain laws (from `reference-models`), SSFR 1.31 product per `include/lab/DOMAIN_V2.md` |
| `make_stimulus.py` | `generate` run templates, `digest`, `seal` (operator: graph_hash, tolerance, SHA256SUMS) |
| `analyze.py` | Validate, check plan conformance, measure latency three ways, classify law and timing; write the JSON and Markdown report |
| `synth_capture.py` | **Test only.** Fabricates SYNTHETIC responses for each hypothesis or defect |
| `tests/test_{stimulus,discriminate,reject}.py` | CTest `mismatch.stimulus`, `mismatch.discriminate`, `mismatch.reject` |

## Usage

```bash
python3 -I mismatch/make_stimulus.py generate RUNS [--path-class analog]   # 17 run templates
cat RUNS/STIMULUS-SET.sha256        # = plan.json stimulus_set_sha256
# ... operator capture per mm001/RUNSHEET.md, then per run:
python3 -I mismatch/make_stimulus.py seal RUN && python3 -I oracle/validate_capture.py RUN
python3 -I mismatch/analyze.py RETURNED/ --out REPORT     # REPORT/mm001-report.{json,md}
```

Tests: `LAB_JOBS=4 bash scripts/test.sh` or
`ctest --test-dir build -L mismatch --output-on-failure` (about 30 s in total).
Each test can also run directly, e.g.
`python3 -I -B mismatch/tests/test_discriminate.py`. It prints a confusion
summary on stderr.

## Template validity

The generated templates fail `oracle/validate_capture.py` on purpose, for exactly
three reasons. `response.f32le` is missing, so `SHA256SUMS` does not list it, and
`utc_timestamp` still holds a `REQUIRED:` placeholder. `mismatch.stimulus`
asserts this exact list. All other `REQUIRED:` placeholders are non-empty strings,
so they pass the structural validator. They are caught by `seal`, which refuses
to seal, and by `analyze.py`, which reports "INCOMPLETE METADATA – not hardware
evidence". The top-level `synthetic` field defaults to `true` (fail-safe). The
operator sets it to `false` only for a real capture. A filled template passes the
validator (tested with a SYNTHETIC fill).

## Assumptions and conventions

- **Volt↔FS scaling is unknown until step 0.** The binary32 capture value 1.0 is
  full scale (int32 1.31 code 2³¹). The VCV-on-SCOPE bridge mapping
  (`mm001.bridge_scaling`) is not documented. Step 0 (Vol = 2³¹−1, ±½ FS DC)
  measures scale a = y₊ − y₋ and offset b = (y₊ + y₋)/2. On a digital loopback,
  no fit is applied: step 0 must give y = x within 2⁻²⁰ FS, otherwise the result
  is `CALIBRATION_FAILED`. On an analog path, a and b are applied before the
  dB comparison.
- **Capture conversion.** A SCOPE int32 1.31 sample R is recorded as
  binary32(R / 2³¹), rounded to nearest, with no dither, resampling or
  normalisation. The operator records this in `manifest.conversions`. Rounding
  to binary32 (≤ 2⁻²⁵ at ½ FS) is inside the digital tolerance.
- **HYP-L1 with SSFR.** For the digital path, HYP-L1 accepts the real product
  x·Vol/2³¹ and the SSFR result per DOMAIN_V2. Where the contract calls a case
  manual-ambiguous (an exact tie such as x = ½ FS with Vol = 2³¹−1, or the MU
  region), both candidates T and T+1 are accepted. They differ by 2⁻³¹ FS, which
  is invisible in binary32 at these levels.
- **Hypothesis sources** (MISMATCH-LINVOL.md decision 2): linear and u⁴ come from
  `vcvref.vca.vca1_gain`, (50^u−1)/49 from `vcvref.vca.vca2_exp_curve`, and the
  square law is analytic. A lab interpreter run or a simulated trace is never
  used as the observed value.
- **Latency.** Three methods are used: the step-edge midpoint crossing (marker
  steps), the impulse peak, and the cross-correlation of first differences, with
  lags 0..1500. All must agree (exactly for digital, within 1 sample for analog).
  The cross-correlation lag is used for alignment. Latency is measured per run.
- **Optional measured Vol channel** (`vol.f32le`, declared in
  `manifest.extra_files`, format and unit from `plan.json` `vol_channel`). It
  is assumed to be tapped at the LINVOL Vol pad and captured with the same
  latency as Out. When present, the delay of each gain change is measured from
  the measured Vol change (`timing_reference: measured_vol`), and the Vol
  delivery delay and jitter versus the nominal events are reported as
  `vol_delivery`. When absent, the delay is measured from the nominal events
  (`nominal_events`). `seal` fills the sha256 of every declared extra and lists
  it in SHA256SUMS. Undeclared files are rejected by the validator.
- **HYP-L2 vs HYP-L3.** A non-linear law cannot be attributed to the atom (L2)
  or the bridge (L3) from the signals alone. `mm001.vol_driver` and
  `bridge_scaling` decide which: raw DSP codes mean L2, bridge control means L3.
- **Synthetic data is never evidence.** Any synthetic flag in a manifest or
  graph produces "SYNTHETIC – not hardware evidence" (class TEST). The analyser
  trusts the operator's `synthetic: false`. It cannot detect a fabricated
  capture that has been relabelled.

## Limits

- The block size of a block-rate update is bounded **below** only (by the 1..7
  sample offset spread). The 960-sample event spacing makes every divisor of 960
  consistent. Pinning B needs a follow-up with offsets spanning B.
- Async delays > 480 samples or early changes > 64 samples are reported as
  `unresolved`. Latency > 1500 samples is outside the marker design.
- Analog paths with ringing or AC coupling: the DC method needs a DC-coupled
  path. Droop is flagged (`DC_DROOP`), not corrected.
