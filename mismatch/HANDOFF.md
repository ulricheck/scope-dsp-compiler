# HANDOFF — mismatch lane (MM-001 offline tooling)

- Branch `lab/mismatch`, base commit `4236c74` (main). Paths changed: `mismatch/**` only.
- Scope: everything for MM-001 that can be done offline. No hardware, STUDIOPC,
  network or capture was used, and none is required.

## Paths

`mismatch/mm001/plan.json`, `mismatch/mm001/RUNSHEET.md`, `mismatch/mm001lib.py`,
`mismatch/make_stimulus.py`, `mismatch/analyze.py`, `mismatch/synth_capture.py`
(test only), `mismatch/tests/{mmtest,test_stimulus,test_discriminate,test_reject}.py`,
`mismatch/CMakeLists.txt`, `mismatch/README.md`, this file.

## Commands and results (TEST, Ubuntu, GCC 13.3, Python 3.12.3)

```bash
LAB_JOBS=4 bash scripts/test.sh                       # 45/45 at ba0f640; 65/65 on main 506a3f8 (Debug)
rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 \
  cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release && \
  cmake --build build-release --parallel 4 && ctest --test-dir build-release --parallel 4   # 45/45 passed
ctest --test-dir build -L mismatch --output-on-failure   # stimulus 0.6 s, reject 6 s, discriminate 22 s
python3 -I mismatch/make_stimulus.py generate /tmp/x    # set digest 3b45b1bd…d7540 (pinned in plan.json)
```

- `mismatch.stimulus` (12 cases after the follow-up): byte-identical regeneration, the pinned set
  digest, layout and event indices, the template failing the validator for
  exactly the three documented reasons, a filled template passing
  `validate_capture` (module and CLI), `seal` refusing REQUIRED fields, SSFR
  contract cases (including the tie and x = y = −2³¹ rejection), and the law
  sources from reference-models.
- `mismatch.discriminate`: 15 SYNTHETIC cases after the follow-up (13 originally), each with step 0 plus sweeps at
  pos/neg k = 1, 4, 7. Confusion summary: every law case is classified as its
  true law with **all other laws rejected**. Those cases are linear-SSFR
  (digital), linear (analog, with scale 0.8, offset 2e-5 and noise 1e-6), square,
  u⁴ (latency 0), exp50, block-32, block-4, async jitter (0..200) and a fixed
  control delay of 3. Timing is classified as sync, block_quantised (32 among the
  candidates; B = 4 exact), async_jitter or sync_fixed_control_delay(3). The
  defect cases end in INCONCLUSIVE with the right flag, and no law is accepted:
  clipping (analog scale 2.5) → CLIPPING; digital noise 1e-5 → CALIBRATION_FAILED;
  rectifier → CALIBRATION_FAILED + SIGN_NOT_PRESERVED; AC-coupled → DC_DROOP.
  Latency is recovered exactly in every run by all three methods (edge, impulse
  and cross-correlation).
- `mismatch.reject` (15 cases after the follow-up): these are rejected with exit 1 and a REJECTED
  report: missing unit, response bit flip (hash), template without response,
  stimulus or events differing from the plan (even when rehashed), tolerance
  changed after collection, plan hash mismatch, duplicate runs and mixed path
  classes. The synthetic headline is always "SYNTHETIC – not hardware evidence",
  including when only graph.json is synthetic. A remaining REQUIRED field gives
  "INCOMPLETE METADATA" (class null), and an incomplete set gives INCONCLUSIVE.
  Input directories are never modified.

## Evidence

All of it is TEST evidence (synthetic). It shows that the analyser discriminates
the hypotheses under the pre-fixed thresholds. Nothing here is OBS, and nothing
says anything about LINVOL's real law or timing.

## Uncertainty

1. The volt↔FS scaling of the bridge is unknown. Step 0 measures it, but only
   for the path used.
2. Block size is bounded from below only. The event spacing of 960 makes all
   divisors of 960 consistent with the data, so a follow-up with offsets
   spanning the block is needed to pin B.
3. Vol must be applied sample-accurately (`dsp_sample_accurate`) for the timing
   result to mean anything. With `host_async`, delays are relative to nominal
   event indices only.
4. Analog paths: AC coupling defeats the DC method (it is flagged, not
   corrected). Real converter group delay or ringing could split the latency
   methods by more than 1 sample → LATENCY_METHODS_DISAGREE. That is never
   exercised with real data.
5. The analyser trusts the operator's `synthetic: false`.
6. The HYP-L1 SSFR emulation follows DOMAIN_V2, which leaves the tie and MU
   cases undecided. Both candidates are accepted, and the difference (2⁻³¹ FS)
   is below the binary32 resolution at these levels.
7. The thresholds are copied from MISMATCH-LINVOL.md decision 3. Only the
   coordinator may change them, and any change alters the plan hash.

## Follow-up: declared extra files (main 506a3f8, oracle 13e3b96)

- Fast-forwarded to main `506a3f8`. `seal` now fills the sha256 of every
  `manifest.extra_files` entry and adds it to SHA256SUMS. `plan.json` gains
  `vol_channel` (`vol.f32le`, f32le, unit `vol_code_over_2^31`). This changes the
  plan hash, but the stimulus-set digest `3b45b1bd…d7540` is unchanged, which is
  tested. A wrong format or unit for `vol.f32le` is rejected.
- With `vol.f32le`, `analyze.py` measures the gain-change delay against the
  measured Vol change and reports `vol_delivery` delay and jitter. Without it,
  behaviour is unchanged. A set with Vol in some sweeps only gives timing
  `unresolved`.
- New tests:
  - `mismatch.stimulus`: seal with vol.f32le passes validate_capture; a modified
    vol without reseal fails; a stray undeclared file is rejected even after
    seal; the plan digest is pinned.
  - `mismatch.discriminate`: jittered Vol delivery to a sync atom → `sync`
    (measured_vol, delivery jitter > 0); nominal Vol to a block-32 atom →
    `block_quantised`.
  - `mismatch.reject`: an undeclared vol.f32le and a wrong vol unit.
- Assumption: Vol and Out share the capture latency. If they do not, the
  measured_vol delays shift by the latency difference. That is visible as a
  constant non-zero delay.

## Needed changes elsewhere

None.

## Blockers

Collection needs R8/R9 (an owner issue and an authorised operator run). This
lane has no offline blocker.

## Next check

When a returned set arrives, run `python3 -I mismatch/analyze.py RETURNED/ --out
REPORT`. Analyse step 0 alone first (RUNSHEET §B).
