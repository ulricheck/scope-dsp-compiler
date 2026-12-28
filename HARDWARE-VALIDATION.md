# Hardware validation plan (G5, not authorized in this assignment)

Status: **planning only.** This assignment does not authorize hardware
deployment or access to STUDIOPC. Nothing in this repository connects to a
board, daemon or studio host. A simulated trace is never hardware evidence.

## Preconditions (all must hold before any trial)

1. A separate studio operator controls every hardware action. Files are
   exchanged only; there is no automatic server connection.
2. Live identity is rechecked: board (initial candidate PCI 04:01.0 Pulsar2),
   chip markings or reliable board documentation for the DSP type (the
   ADSP-21065L is a working hypothesis), driver and daemon versions, and clock
   source.
3. The capture path is isolated and muted, monitoring is disconnected, and a
   written restore procedure has been tried.
4. Acceptance thresholds are fixed *before* collection, derived from the
   intended Rack behaviour and from capture precision.
5. Existing atoms are measured first. Any new native code needs a separate
   review (G4/G5 scope decision).

## Exchange format

One directory per run, as specified in SPEC.md G5:

- `manifest.json` with schema `lab.capture.v1`;
- `stimulus.f32le` and `response.f32le`: mono, little-endian binary32;
- `events.json`: ordered changes, indexed by sample;
- `graph.json`;
- `SHA256SUMS`: covers all data files and the manifest, not itself.

Synthetic example: `oracle/capture-example/`. Validator:
`python3 oracle/validate_capture.py <dir>`. It rejects:

- invalid lengths and nonfinite samples;
- missing units;
- events that are out of range or out of order;
- hash mismatches and a wrong schema.

It checks structure only. Signal comparison is a later deliverable.

## Measurement sequence (first mismatch: gain / LINVOL hypothesis)

1. **Baseline loopback.** Measure latency independently (impulse; cross-check
   with a cross-correlation), plus noise floor and clipping level.
2. **Gain steps.** Use conservative levels with bipolar DC and sine stimuli,
   several control values per decade. Record the raw control value and its
   units.
3. **Impulses and bipolar values.** Check sign handling and saturation.
4. **Event modules.** Vary event offsets within a block and repeat identical
   trials to measure jitter.
5. **Report.** Give maximum and RMS error after latency alignment, latency,
   jitter and clipping. Keep original captures immutable and record any
   resampling.

The comparison target comes from the independent models in
`reference-models/` (research lane A7) and the oracle, never from the lab
interpreter alone.

## Contract readings to confirm on hardware (no trial authorised)

- **HV-zero (D-021, DOC reading, not OBS):** `F2 = F0 * F1` with F0 = +0 and
  F1 = 1.0, from ASTAT with MU = 1. The contract predicts F2 = 00000000,
  MN = MU = MV = MI = 0. TR p. B-62 could also be read as MU = 1 for a zero
  result. If the hardware sets MU, amend DOMAIN_V3 so that +0 products set
  mu = 1, and check the sticky MUS too (UM p. 2-36 sets them together;
  machine lane). The contract predicts ASTAT 7f87f from 7ffff; the literal
  reading predicts 7fa7f. Only the mul status rule and the harness model change; the kernels
  do not.
- **HV-tie (D-021, DOC):** `F2 = F0 + F1` with 1.0 + 2⁻²⁴ should give
  3f800000 (to even), and 1.0 + 2⁻²³ + 2⁻²⁴ should give 3f800002.
- **HV-mfor (D-022, DOC reading):** `F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12`
  with F8 = −1 and F12 = −2 gives sum −3 and difference +1. The contract
  predicts AN = 1, because the flags are ORed as for dual add/sub (UM
  p. 2-50); TR p. B-104 gives no flag list for this form (machine lane O4-2).
- **HV-nd (D-022, lab abstraction):** for a taken nondelayed jump, the lab
  never decodes the two following words. On hardware they are fetched and
  decoded but not executed (UM p. 3-18). Only the timing differs; the
  contract models no cycles.
- **HV-pcrel (D-023, DOC by analogy + assembler OBS):** `JUMP (PC, 2)` at
  0x9000 should continue at 0x9002, not 0x9003. A one-instruction marker
  program distinguishes the two readings.
- **HV-prec (D-023, DOC):** `F8 = F0 * F4, F8 = F8 + F12` should leave the sum
  in F8 while MN reflects the product.
  The manuals do not say whether the discarded, lower-precedence product is
  still checked and still sets flags; the contract assumes it is. Minimal
  example (oracle lane): F0 = −1, F4 = +0, F8 = F12 = 1.0. The contract
  rejects this (−0 product). If the hardware ignores discarded products,
  F8 = 2.0.
- **HV-call (D-024, DOC):** a nondelayed `CALL` at P returns to P + 1 and a
  delayed one to P + 3. Marker stores at P + 1…P + 3 distinguish them.
- **HV-par (D-024, open):** `IF EQ JUMP (PC, 2), R1 = R1 + R2;` with EQ false.
  Does the parallel compute execute? The contract excludes this form until a
  trace decides it.
- **HV-stk (D-024, DOC):** the contract stops at 28 PC stack entries. No
  hardware check is needed unless kernels need deeper nesting.
- **HV-short (D-025, DOC):** one- and two-instruction counter loops run the
  body exactly n times, for n = 1, 2 and 3 (UM Tables 3-11/3-12). Marker
  stores in the body count the passes.
- **HV-lcnt (D-025, DOC):** CURLCNTR is decremented at e − 2, so the lab's
  `remaining` differs from CURLCNTR during the last two instructions. Do not
  compare loop registers mid-loop.
- **HV-dot (D-025, open):** a condition loop `DO e UNTIL EQ`, where e − 2
  itself sets AZ. Does the test at e − 2 see the old flags or the new ones?
  Excluded until a trace decides it.
- **HV-lbr (D-025, open):** a delayed jump inside a counter loop with e − 2
  in its slot. Is the counter decremented? Excluded until traced.
- **HV-float40 (D-027, DOC + inference):** `R0 = 0x01000003; F1 = FLOAT R0;`
  then store R1 and store F1 × 1.0. Both should read 0x4B800001
  (round toward zero). Round to nearest would give 0x4B800002.
- **HV-fixtie (D-027, DOC):** FIX of 2.5 and of 3.5 gives 2 and 4 with TRUNC = 0.
- **HV-cvtaf (D-027, reading):** after FIX, TRUNC and FLOAT, ASTAT AF = 1.
- **HV-truncneg (D-027, open):** TRUNC of −0.5 (0xBF000000). Is the result 0 or −1? Excluded until run.
- **HV-sub (D-027, DOC + inference):** after `R2 = R0 - R1` with R0 = 1 and R1 = 2,
  AC = 0. With R0 = 2 and R1 = 1, AC = 1. The +CI−1 form follows the same
  convention.
- **Still excluded, a candidate for a later trace:** the sign and AZ/AN of
  x + (−x), and of x × (+0) with x < 0.

## Open dependencies

See ARTIFACT-REQUESTS.md: board identity evidence, the operator's restore
procedure, and authorized captures of existing atoms.

## Contract v0.9 (D-029, DOMAIN_V9 §5)

| ID | Check |
|---|---|
| HV-circ | UM 4-10 wrap rule at its edges: I = B + L − 1 with M = +1; I = B with M = −1; \|M\| = L − 1 |
| HV-imm6wrap | does `DM(Ia, <data6>)` wrap when L ≠ 0? (UM 4-9 vs 4-10) |
| HV-modwrap | does MODIFY(Ia, Mb) wrap? |
| HV-cb7 | is STKY CB7S set by a postmodify through I7 when L7 = 0? |
| HV-lwrite | does writing L change I or B? |
| HV-premod | premodify restrictions on silicon rev 0.3 (UM 4-6) |
| HV-condmove | with a false COND on a Type 3/4 postmodify, is the I update also suppressed? (A9-6) |

## Contract v0.10 (D-030, DOMAIN_V10 §6)

HV-shsv, HV-shcount, HV-shfill, HV-rot, HV-orsz, HV-bitneg, HV-fd,
HV-dataex, HV-shiftop and HV-shflags. Each check is defined in
include/lab/DOMAIN_V10.md §6.

**Priority:** HV-shsv, HV-orsz and HV-shiftop must be settled before the SV
or SZ conditions are added to any contract.
