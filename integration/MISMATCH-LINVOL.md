# Mismatch record MM-001: LINVOL vs Rack VCA-1 / 8vert gain (coordinator-adopted)

Status: **planned, not measured.** The full draft with citations is in
`research/vcv/REPORT.md` §4 (A7, lab/vcv 9abc1c7). This file adopts that draft
as the coordinator's record and adds the decisions it needs. Execution requires
an owner-supplied issue (R8) and an operator capture under
HARDWARE-VALIDATION.md (R9). This assignment includes neither.

## Coordinator decisions on the draft

1. **Step 0: calibrate the volt ↔ full-scale mapping before any gain claim.**
   Every MM-001 expectation depends on the undocumented scaling of the
   VCV-on-SCOPE bridge (A7 risk 1). Run the same capture with Vol held at
   2³¹−1, with input DC at +½ FS and −½ FS. This measures the bridge offset and
   scale and the path latency. Only after that run the five-code Vol sweep.
2. **Expected values come from independent sources only.** These are
   `reference-models` (`vcvref.vca.vca1`, linear law y = L·clamp(cv/10, 0, 1)·x)
   and the analytic ratios {0, ¼, ½, ¾, 1}. Never use a lab interpreter run or a
   simulated trace as the "observed" field.
3. **Tolerances are fixed now, before collection.**
   - Digital loopback: |y − G·x| ≤ 2⁻²⁰ FS.
   - Analog: ±0.05 dB and ≤ −80 dBFS offset.
   - Latency is measured independently and removed first.
4. **Discriminating hypotheses** (from A7): HYP-L1 linear 1.31, HYP-L2 tapered,
   HYP-L3 bridge non-linear, HYP-L4 block-rate update. One sample at Vol = ½
   separates the linear, square and u⁴ laws by ≥ 0.25 relative. The Vol step
   timing separates sync from async updates.
5. **Fields still TODO:**
   - Rack and Fundamental versions actually installed with VCV on SCOPE;
   - graph and pad indices of LINVOL `In`/`Vol`/`Out`;
   - raw control mapping of the bridge;
   - observed values.

## Reproducible offline part (available now)

```bash
cd ~/projects/sharc-lab
LAB_JOBS=4 bash scripts/test.sh                 # includes refmodel.* goldens
python3 -I oracle/validate_capture.py oracle/capture-example   # exchange-format check
```

Once a real run directory exists, use `python3 -I oracle/validate_capture.py
<run>` first, then compare it against the reference-model prediction for the
recorded events.json.
