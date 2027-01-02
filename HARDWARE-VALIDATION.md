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
- **HV-tie (D-021, DOC; OBS at 32-bit precision, T3 round 2):** `F2 = F0 + F1` with 1.0 + 2⁻²⁴ should give
  3f800000 (to even), and 1.0 + 2⁻²³ + 2⁻²⁴ should give 3f800002.
- **HV-mfor (D-022, DOC reading):** `F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12`
  with F8 = −1 and F12 = −2 gives sum −3 and difference +1. The contract
  predicts AN = 1, because the flags are ORed as for dual add/sub (UM
  p. 2-50); TR p. B-104 gives no flag list for this form (machine lane O4-2).
- **HV-nd (D-022, lab abstraction):** for a taken nondelayed jump, the lab
  never decodes the two following words. On hardware they are fetched and
  decoded but not executed (UM p. 3-18). Only the timing differs; the
  contract models no cycles.
- **HV-pcrel (D-023; OBS T3 round 2: P + 2):** `JUMP (PC, 2)` at
  0x9000 should continue at 0x9002, not 0x9003. A one-instruction marker
  program distinguishes the two readings.
- **HV-prec (D-023; OBS T3 round 2, value: the sum wins):** `F8 = F0 * F4, F8 = F8 + F12` should leave the sum
  in F8 while MN reflects the product.
  The manuals do not say whether the discarded, lower-precedence product is
  still checked and still sets flags; the contract assumes it is. Minimal
  example (oracle lane): F0 = −1, F4 = +0, F8 = F12 = 1.0. The contract
  rejects this (−0 product). If the hardware ignores discarded products,
  F8 = 2.0.
- **HV-call (D-024; OBS T3 round 2: P + 1 and P + 3):** a nondelayed `CALL` at P returns to P + 1 and a
  delayed one to P + 3. Marker stores at P + 1…P + 3 distinguish them.
- **HV-par (D-024, open):** `IF EQ JUMP (PC, 2), R1 = R1 + R2;` with EQ false.
  Does the parallel compute execute? The contract excludes this form until a
  trace decides it.
- **HV-stk (D-024, DOC):** the contract stops at 28 PC stack entries. No
  hardware check is needed unless kernels need deeper nesting.
- **HV-short (D-025; OBS T3 round 2: n passes):** one- and two-instruction counter loops run the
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
- **HV-fixtie (D-027; OBS T3 rounds 1 and 2):** FIX of 2.5 and of 3.5 gives 2 and 4 with TRUNC = 0.
- **HV-cvtaf (D-027, reading):** after FIX, TRUNC and FLOAT, ASTAT AF = 1.
- **HV-truncneg (D-027; OBS T3 round 2: 0):** TRUNC of −0.5 (0xBF000000). Is the result 0 or −1? Excluded until run.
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

## Studio trials T0/T1/T2, 2026-12-28 (D-032), first hardware results

- **Run:**
  - Operator sharc-lab-verification01, on the studio PC: Debian 13, Python 3.13.5, pulsard board `pulsar2`,
    44100 Hz.
  - Tools checkout be1aacc (`fix/feedback-order`). The six pinned files are identical to fork 6a1f116.
  - Kit built from main b32bc92 plus fix 5194289. Kit sha256 ec59f9a8…; expected.json sha256 8c54232e….
- **Results:** tarball sha256 9aae7d6a… (70 files), kept outside the repo in
  sharc-lab-external/studio/results/. The T2 rows are committed as
  `integration/studio_kit/observed/t2-20261228-182048.tsv`.
- **Preflight PASS (OBS):**
  - DSP 3 empty: budget 1020 cycles, PM free 5473, DM free 6794.
  - wclk advancing; the trace node is present.
  - The sha256 of the six OS images is recorded; no images were copied.
- **T0 PASS (OBS):**
  - All 18 modules dry-link on DSP 3 against the real puls2os3.21k at PM 0x80ff / DM 0xc576.
  - The installed loader's uploaded code and seg_mod words are identical to the kit's own relocation.
  - Nothing is unresolved, the only patch is the exit, and _firstsync is set to the entry.
- **T1 PASS (OBS):**
  - Three load/unload cycles of labnoop on DSP 3. Each load gave +1 module, +3 cycles, −3 PM, −6 DM,
    and _firstsync 0x8192 → 0x80ff. Each unload returned exactly to the baseline, with wclk alive.
  - This confirms TRIAL-NOOP's predictions and the real loader path for a lab-written module.
  - An earlier T1 attempt (18:15) stopped after the confirmation and before any load. The owner reports
    it was started without the privileges the card needs; all later steps ran under sudo. The log
    agrees: the status and peek reads succeeded, and the first write (the copy of labnoop.dsp into
    /var/lib/snd-pulsar/dsp) did not happen. The kit did not log the error; it now does.
- **T2: 103/136 rows equal, 33 mismatches (OBS):**
  - Every module loaded, ran, moved its outputs to sync slots, unloaded, and returned DSP 3 to the
    baseline. No error replies, and both slot halves always held the same word.
  - **Integer, fixed-point and shifter kernels are exact:** bitcrush, field12, flagrot, iclamp and
    gain_q31, 40/40 rows. This is the first hardware confirmation of the v0.10 shifter, of the
    ALU/compare paths, and of the I7 double-buffer convention.
  - **Every mismatch is in a float kernel, by 1–3 ulp.** In q31_pan the input path keeps more
    precision than binary32 (0x5fffffff where binary32 gives 0x5fffff80).
- **Finding R1 (TEST against OBS, `integration.studio.t2.rnd32`):**
  - The independent exact model "MODE1 RND32 = 0" is: every float op rounds to nearest with a 32-bit
    significand, a load zero-fills 8 bits, and the 32-bit DM store truncates.
  - It reproduces all 32 rows of gain_f32, attenuverter, muladd and mixer2. RND32 = 1 (assumption A-8)
    gets 23/32, and RND32 = 0 with a rounding store also gets 23/32.
  - **HYP-R1:** the Pulsar II OS runs sync modules with MODE1 RND32 = 0. This contradicts A-8 for floats;
    integer results are unaffected.
  - The 7 compare and conversion kernels (clip_knee, clip_knee_abs, comp_knee, decay_nest, ms_width,
    q31_pan, quant, shaper2) are consistent with R1 by sign and size of the difference. They need a lab
    model with RND32 = 0 to be checked row by row.
- **Not established:**
  - MODE1 itself was not read; R1 is inferred from arithmetic.
  - TRUNC = 0 is supported only indirectly: with TRUNC = 1, op rounding would be toward zero and gain_f32
    would differ.
  - A direct check needs a module that stores MODE1 to a sync output. That needs a new authorisation.

## T2b (D-033): prepared; run 2026-12-28 (results below)

- **Purpose:**
  - HV-mode1bits: read MODE1 in a sync module (lab_mode1.dsp, `DM(_out0, I7) = MODE1`), 3 loads.
  - HV-rnd32: 136 fresh rows for the 17 T2 kernels, predicted by contract v0.11 at RND32 = 0.
- **Expected under HYP-R1:**
  - MODE1 bit 16 = 0, and bits 0, 1, 13 and 15 = 0; the other bits are recorded.
  - 136/136 rows equal.
- **Outcomes:**
  - A required-0 bit reading 1 means contract v0.11 cannot describe the card: stop, and amend.
  - RND32 = 1 would contradict R1 and the T2 replay.
- **Kit:** `scripts/build_studio_kit.sh --t2b`, procedure in integration/studio_kit/README_T2B.md.
  Operator and DSP as D-032.

### T2b results (OBS), 2026-12-28 20:45-20:54, DSP 3, operator sharc-lab-verification01

- **Kit:** sharc-lab-studio-kit-t2b, sha256 70085d18…. The SHA256SUMS fingerprint 297f472a… appears in
  every step log.
- **Results tarballs:**
  - …-20261228-205129: preflight, t0, t2, cleanup. sha256 11ed2747….
  - …-20261228-205428: the same plus mode1 and a second cleanup. sha256 9482b100….
  - Both are kept in sharc-lab-external/studio/results/. The derived tables are
    `integration/studio_kit/observed/t2b-20261228-204616.tsv` and `mode1-20261228-205414.tsv`.
- **Preflight:** PASS. The studio tools are at 739a2a6 ("feedback_order in status"), and `pulsard.py`
  differs from the fork pin 6a1f116; the other five pinned files match. The kit uses only the pulsard
  socket commands, and no request got an error reply.
- **t0:** PASS, 19/19 dry links, lab_mode1.dsp included.
- **mode1:** PASS (HV-mode1bits).
  - MODE1 = **0x000014FC** on all 3 loads, in both slot halves, through output slots 0xC0EC, 0xC0EE and
    0xC0E4.
  - Set: SRCU, SRD1H, SRD1L, SRD2H, SRD2L, SRRFH, SRRFL and IRPTEN.
  - Clear: BR8, BR0, NESTM, ALUSAT, SSE, TRUNC and RND32.
  - **R1 is now OBS:** the Pulsar II OS runs sync modules with RND32 = 0.
- **t2:** PASS (HV-rnd32). 136/136 fresh rows equal, with both halves equal on every row.
  - 72 rows on 12 kernels give different words under RND32 = 1. lab::v11 at RND32 = 1 reproduces only 64
    of the 136.
  - The exact float model gives M32 32/32, against M24 8/32.
- **Cleanup:** DSP 3 and all other DSPs were back at their baseline status after both mode1 and t2, and
  the kit files were removed from the DSP directory.
- **Replay (TEST against OBS):** lab::v11 with the measured word 0x000014FC reproduces all 136 T2b rows
  and all 136 T2 rows, so the carried bits are consistent with HYP-M1.
- **Two implications (HYP):** no contract change follows from either.
  - Sync modules run on the secondary register file, DAG registers and MR (SRRF, SRD1/SRD2, SRCU = 1).
    In-scope code cannot switch banks; a module that wrote MODE1 would leave the OS's registers.
  - IRPTEN = 1: interrupts are enabled while sync modules run, so the cycle estimates (HYP-C) are
    lower bounds when an interrupt arrives.

## T3 round 1 (D-036): value probes, run 2026-12-28 22:41 (OBS)

- **Kit:** sharc-lab-studio-kit-t3, sha256 33f26b69…. The SHA256SUMS fingerprint ec9912bf… appears in
  every step log.
- **Results:** tarball …-20261228-224141, sha256 597f39ab…, kept in
  sharc-lab-external/studio/results/. Derived table: `integration/studio_kit/observed/t3-20261228-224105.tsv`.
- **Run:** studio tools at 739a2a6, and preflight found all pinned files equal. 17/17 control rows were
  equal to lab::v11 at MODE1 0x000014FC, and all 30 HV rows were recorded with both halves equal. No
  request got an error reply, and the DSPs were back at baseline.
- **Observation model (TEST against OBS, `integration.studio.t3.model`):** it reproduces 47/47 rows. Five
  alternative readings each miss 2-11 rows.
  - **T3-S1 (HV-shcount, HV-shfill, HV-rot, HV-orsz):**
    - Register counts are the whole signed 32-bit Ry, not the 8-bit field.
    - LSHIFT with |n| ≥ 32 gives 0. ASHIFT with n ≥ 32 gives 0, and with n ≤ −32 the sign fill.
    - ROT rotates by n mod 32. The OR forms are Rn OR result, also when the result is 0.
  - **T3-B1 (HV-bitneg, value part):** BSET, BCLR and BTGL at positions outside 0..31 (−1, −32, 0x100,
    0x101) leave Rx unchanged.
  - **T3-F1 (HV-fd):**
    - y[31:12] is ignored.
    - The field is clipped to bits 0..31: len6 > 32 acts as 32, bits at or above 32 are dropped,
      bit6 ≥ 32 and len6 = 0 give an empty field.
    - SE extends from bit len6−1 of the clipped field.
  - **T3-X1 (HV-fix40edge):**
    - FIX(2³¹ − ½) rounds to 2³¹ and returns 0xFFFFFFFF, as do FIX and TRUNC of 2³¹.
    - FIX(−(2³¹ − ½)) = FIX(−2³¹) = 0x80000000.
    - The two tie controls confirm ties-to-even (HV-fixtie).
    - The returned overflow value is not in the contract notes (DOMAIN_V8 cites TR p. B-40 for AV only).
      **Checked 2026-12-29 (D-039):** TR p. B-39 says that without saturation an overflowing
      result returns all 1s, which agrees for +2³¹. TR p. B-40 also sets AI, which is still open.
  - **HV-float40:** consistent with the model. FLOAT is exact in 40 bits and the DM store truncates.
- **Contract:** unchanged. These behaviours stay excluded (`unsupported_number`) until a contract
  amendment brings them in.
- **Not covered:** flags (SV, SZ, AV), HV-shsv, HV-shflags, HV-dataex and HV-shiftop. They need
  instructions outside lab-asm.

## T3 round 2 (D-038): run 2026-12-29, results below

- **Kit:** sharc-lab-studio-kit-t3r2 (`scripts/build_studio_kit.sh --t3r2`).
  - Six probe modules and 33 rows: 17 judged against lab::v11 at MODE1 0x000014FC, and 16 recorded.
  - Rehearsed offline: `integration.studio_kit.t3r2.rehearsal`.
- **Items:**
  - HV-pcrel, HV-call and HV-short (t3_flow);
  - HV-tie at the card's 32-bit precision (t3_fadd);
  - HV-prec (t3_prec);
  - HV-fixtie, HV-truncneg, and the sign of x + (−x) and x × 0 (t3_fix, the round 1 module with new
    rows);
  - HV-circ, HV-premod and HV-lwrite (t3_dagc);
  - HV-imm6wrap (t3_dagi).
- **Register use:** only I1, M1, L1 and B1, saved on entry and restored before the exit. Nothing is
  written through I1 (reads only, within or next to the module's private buffer).
- **Already run on the card:** counter loops and CALL/RTS ran in T2/T2b (decay_nest, shaper2).
- **Still open after round 2:**
  - HV-par, HV-modwrap and HV-condmove: lab-asm rejects those forms.
  - HV-dot and HV-lbr: outside lab-asm. HV-lbr also risks a runaway loop.
  - Flags: HV-zero, HV-mfor, HV-cvtaf, HV-sub, HV-cb7, HV-shsv and HV-shflags.
  - HV-lcnt: CURLCNTR is not readable as a value in the contract.

### T3 round 2 results (OBS, 2026-12-29)

- **Run:**
  - Results tarball …-20261229-094816, sha256 512665ea…, kept in sharc-lab-external/studio/results/.
  - The SHA256SUMS fingerprint ff06748e… matches the kit. The tools match the 739a2a6 pin.
  - preflight, t0 (7 dry links equal) and cleanup passed. The DSP status after the run is identical to
    the baseline.
- **Rows:** 33 in total, in `observed/t3r2-20261229-094758.tsv`.
  - 14 judged rows are equal to lab::v11.
  - 16 rows are recorded.
  - 3 judged rows differ: t3_dagc wrap_down, wrap_mm3 and wrap8. This is a **probe design fault**, not a
    contract disagreement.
    - In these rows the premodify address B + off + M lies outside the 8-word marker buffer: B − 1, or B + 8,
      where the probe saves the OS's I1.
    - The word read there depends on the environment. lab::v11's image holds other data at those addresses
      than the card, and at B + 8 the two halves differ.
    - The postmodify, I and B outputs of these rows are equal.
    - The value read is not the wrapped marker, which confirms that premodify does not wrap.
    - **Lesson for later kits:** judge only outputs whose address lies inside the probe's own data.
- **Observation model (TEST against OBS, `integration.studio.t3r2.model`):** it reproduces 33/33 rows on
  both halves, and each of 12 alternative readings misses 1–6 rows.
  - **HV-pcrel:** `JUMP (PC, 2)` lands on P + 2.
  - **HV-call:** a nondelayed CALL returns to P + 1. A delayed CALL returns to P + 3, and its two delay
    slots run once.
  - **HV-short:** 1- and 2-instruction counter loops run their body n times, for n = 1, 2, 3.
  - **HV-tie, at the card's 32-bit significand (RND32 = 0):** add and multiply round to nearest even
    (1 + 2⁻³² → 1.0). The DM store truncates to 24 bits: (2⁻³² − 1) is stored as 0xBF7FFFFF, not −1.0.
    The original 24-bit reading (RND32 = 1) is not tested, because the card runs with RND32 = 0.
  - **HV-prec (value):** `F8 = F0 * F4, F8 = F8 + F12` writes the sum, also when the product is −0 or
    overflows. Whether the discarded product sets flags is still open.
  - **HV-fixtie:** FIX of 2.5, 3.5 and −2.5 gives 2, 4 and −2.
  - **HV-truncneg:** TRUNC of −0.25, −0.5 and −0.75 gives 0. FIX of −0.75 gives −1.
  - **Zero sign (the "still excluded" item above):** x + (−x) = +0. A zero product has the xor sign, and −0 is
    stored as 0x80000000. The AZ/AN part is open.
  - **HV-circ:** postmodify wraps by ±L at both edges, for M = ±1, M = ±3 with L = 4, |M| = L, and L = 8.
  - **HV-premod:** `DM(M, I)` reads I + M without wrap and leaves I unchanged.
  - **HV-lwrite:** writing L leaves I and B unchanged.
  - **HV-imm6wrap:** a Type 4 `DM(I, imm)` with L ≠ 0 wraps like a register M.
- **Contract:** unchanged. The contract excludes HV-truncneg's −1 < v < 0, Type 4 with L ≠ 0, and the −0
  product forms (`unsupported_*`). Bringing them in is a contract amendment for the owner (v0.12, together
  with T3-S1/B1/F1/X1).
- **Open after round 2:** HV-par, HV-modwrap, HV-condmove, HV-dot, HV-lbr, HV-lcnt and all flag items
  (round 3).

## T3 round 3 (D-040): flags and probe-only forms, run 2026-12-29 14:21 (OBS)

- **Run:** DSP 3, operator sharc-lab-verification01. Kit sha256 61bfc66e…, results tarball sha256 2d101091…
  (kept outside the repository). Preflight, T0 and cleanup PASS; DSP 3 status after the run equals the baseline,
  the other DSPs are unchanged.
- **Rows:** 89 in `integration/studio_kit/observed/t3r3-20261229-142157.tsv`; 2 judged (t3_fix controls, both
  equal), 87 recorded. The T3 step printed `RESULT FAIL (4)`: in t3_shfl n0, t3_btfl p0/p127 and t3_fdfl
  in_204 the two halves of the first ASTAT word differ only in CACC (bits 24–31, compare history), which the
  probes do not prime and README_T3R3 masks. Not a fault.
- **Flags against lab::v12** (`integration.studio.t3r3.flags`; each flag probe's compute instructions replayed
  on lab::v12, unit flags compared at every recorded ASTAT):
  - 1140 flags equal, 188 register values equal.
  - **MM-002 (contract defect): ASHIFT SV.** TR pp. B-65..B-68 say SV is set when the input is shifted left
    by more than 0; lab::v10–v12 follow that. The card sets SV for ASHIFT only on arithmetic overflow (the result
    shifted back differs from the input): 0 by 1, 0 by 4 and 0xC0000000 by 1 leave SV clear, 0x40000000 by 1
    sets it (15 rows consistent). LSHIFT follows the TR (SV for every left shift, also of 0). OBS governs.
  - Outside v0.12 (not run): BTST with a bit position outside V10 (4 rows), a multifunction instruction with an
    overflowing product (1 row).
  - **Flags v0.12 leaves unknown, now observed (72; v0.13 candidates):**
    - −0 product: MN = 1 (single and multifunction multiply).
    - FIX/TRUNC to +2³¹: AV = 1, AI = 1, AN = 0. FIX/TRUNC to −2³¹ (exact): AV = 0, AI = 0.
    - Register-count shifts outside V10: SV = 1 for a left shift of a nonzero value by ≥ 32 (LSHIFT also for 0
      by ≥ 1), SV = 0 for right shifts.
    - BSET/BCLR/BTGL with a bit position outside 0..31: SV = 1.
    - FDEP/FEXT: SV = 1 exactly when the field extends past bit 31, else 0.
  - STKY: already saturated by earlier rounds (AUS, AVS, AOS, AIS, MOS, MIS set at entry); MVS appears first in
    t3_mffl prec_ovf (float multiply overflow). MUS never appears.
- **Forms** (`integration.studio.t3r3.model`, 33 rows, both halves; alternatives ruled out):
  - **HV-par:** `IF c JUMP (PC, n), compute` executes the compute only when c holds (110 / 11).
  - **HV-modwrap:** MODIFY wraps like a circular postmodify.
  - **HV-condmove:** a false condition suppresses the access and the postmodify.
  - **HV-lcnt:** CURLCNTR at e−2 of pass p is k − p; at e−1 it is k − p − 1, except on the last pass, where it
    reads 0xFFFFFFFF (the counter stack has popped). After the loop LCNTR reads 1.
  - **HV-dot:** the termination test at e−2 sees the flags as they stand before the e−2 instruction executes
    (written at e−3 or earlier in the pass, or in the previous pass). Ruled out: "sees e−2's own result"
    (t3_dot) and "one extra pass after a true test" (t3_dot4).
  - All input clamps behaved as designed (0, −1, 0x80000000 and large inputs).
- **DAG7 at sync entry:** L7 = 0, M7 = −1, B7 = 0xFFFFFFFF, I7 = wclk & 1 (prerequisite for HV-cb7).
- **Open:** HV-cb7 (now designable: with B7 = 0xFFFFFFFF and L7 = 0 the CB7 test I + M ≥ B + L cannot fire for
  I7 ∈ {0, 1}; still needs the round-4 review), HV-lbr, MUS, clearing STKY for attributable sticky bits.

## T3 round 4 draft kit (D-043): run 2026-12-29 17:31 (OBS)

- **Run:** DSP 3, operator sharc-lab-verification01, with the **unreviewed draft kit** (sha256 92f54cb6…; it
  still held t4_cb7, which the independent review then blocked). Results tarball sha256 6e7d7c34… (kept outside
  the repository). Preflight, T0 and cleanup PASS; DSP 3 status after the run equals the baseline (902 values).
- **Rows:** 45 in `integration/studio_kit/observed/t3r4draft-20261229-173158.tsv`; 2 judged (t3_fix controls,
  both equal), 43 recorded. The T3 step printed `RESULT FAIL (14)`; every one is a CACC-only half difference in
  an unprimed ASTAT word (bits 24–31), as in round 3. Not a fault.
- **Shifter flags** (`integration.studio.t3r4.flags_v13`, t4_ashi and t4_shz replayed on lab::v13): 552 flags and
  96 values equal; no difference. The 43 sv values lab::v13 leaves unknown (F2i: immediate ASHIFT and OR ASHIFT
  for n > 0; F2: OR ASHIFT for n > 0 and n ≤ −32) **all follow the register-form rule F1** (sv iff n > 0 and the
  signed result does not fit; 0 for right shifts). The TR wording (sv = n > 0) fits only 20 of the 43. ASHIFT
  and LSHIFT of 0 by n ≥ 32 (HV-ashsv0) match the v0.13 F1/F3 values. v0.14 candidate: F2 and F2i = F1.
- **Zero sums** (t4_zsum, same test): every compared flag equals lab::v13. x − x at ±1.5, ±2⁻¹²⁶ and 1e30, and
  0 + 0, give AZ = 1, AN = 0 (F11 HYP rows now OBS). The dual add/subtract ORs AN of both results. Not run: `big`
  (the float sum overflows to +Inf, outside the contract; replaced in the corrected kit).
- **Conditional Type 3 with L = 4** (`integration.studio.t3r4.condl_v13`, the whole t4_condl module on lab::v13,
  both halves): 9 rows equal, every output word. A true IF EQ load and a true IF GE store wrap the postmodify in
  the circular buffer; a false condition makes no access and no postmodify; the clamps hold for 0, −1, 0x80000000
  and 0x7FFFFFFF. HV-condL closed for EQ and GE: the B3 HYP rows are OBS.
- **Multiplier flags** (t4_mvneg as drafted, recorded only): a discarded overflowing product gives MV = 1,
  MU = MI = 0 and MN = the sign of the product (1 for either negative order, 0 for both positive orders). The
  written product gives the same flags and ±Inf. MN = 1, MV = 0 for −2 × 3. v0.14 candidate: F10 for both signs.
  The draft loaded no R8, so its ALU flags and F8/F10 are not interpretable (F8 differs between the halves).
  MVS cannot be attributed: STKY is read at steady state, and both products overflow in one module.
- **STKY:** at t4_cb7 (the third module) STKY = 0x04020266. AUS and MVS are clear, but both were set at the end
  of round 3, so DSP 3 was reset in between. MVS appears in t4_mvneg.
- **I7 modify (t4_cb7, outside every contract):** MODIFY (I7, M7) twice gives I7 − 1 and I7 − 2 in both halves
  (linear, L7 = 0). **STKY.CB7S (bit 17) is set**; it was clear in round 3. The CB7 condition fires with L7 = 0,
  as UM p. 4-13 says. The circular-buffer interrupt CB7I is then probably latched in IRPTL. It is masked during
  the run (DOC-3P, not measured), and a DSP reset clears it. HV-cb7 stays deferred (D-043 review amendment).

## T3 round 4 corrected kit (D-043): run 2026-12-29 19:25 (OBS)

- **Run:** DSP 3, after a reset (STKY 0x04000000 at the first STKY read: no sticky flag set), operator
  sharc-lab-verification01, released kit sha256 78f585ec… (SHA256SUMS 05867530…, the hash the log records).
  Results tarball sha256 622b2672… (kept outside the repository). Preflight, T0 and cleanup PASS; DSP 3 status
  after the run equals the baseline (903 values).
- **Rows:** 51 in `integration/studio_kit/observed/t3r4-20261229-192501.tsv`; 2 judged (t3_fix, both equal), 49
  recorded. `RESULT FAIL (5)`: six CACC-only half differences in unprimed ASTAT words. Not a fault.
- **Repeat of the draft run:** on the 38 rows the two runs share (t3_fix, t4_ashi, t4_shz, t4_zsum, t4_condl),
  616 of 624 words are equal. The other 8 differ only in CACC (bits 24–31, unprimed ASTAT words).
  - `integration.studio.t3r4run.flags_v13`: 672 flags and 115 values equal lab::v13, no difference. All 44
    unknown sv values follow F1, including the new or_pm32 row (0x12345678 by −32 → 0).
  - The new add-form cancellations (±1.5, ±2⁻¹²⁶, ±2¹²⁶, ∓1e30) give AZ = 1, AN = 0, as F11.
  - `integration.studio.t3r4run.condl_v13`: 9 of 9 rows equal.
- **MVS of a discarded overflowing product, attributed (t4_mvd):**
  - After the non-overflowing gate row (−2 × 3), STKY is 0x04000000.
  - At the next row, 1e38 × −1e38 with the product discarded (F8 = 2.0, the ALU result), MVS is set. MOS, MUS
    and MIS stay 0.
  - Multiplier flags: MN = sign, MV = 1, MU = MI = 0 for all four sign orders, as in the draft.
  - Contract: DOMAIN_V14 G3 amended (mvs = 1).
- **Written overflowing product (t4_mvw):** ±Inf (round to nearest), MN = sign, MV = 1, MU = MI = 0. MVS was
  already set by t4_mvd, so it is not attributable here. It stays outside the contract (DOMAIN_V14 §3).

## T3 round 5 (D-045): interrupt registers read-only, MVS of a written product — run 2026-12-30 12:18 (OBS)
- Kit sha256 b56bbb59bb1b11ac80556e3d646548caf23b5c8ea570c02574e9f11320cacd26 (lab_commit 2e2f482), README_T3R5.md.
  Results tarball sha256 36326d3308e2263ad320db0a7a6e1a807dfc5217385386164b091a2eaba23c58. DSP 3 reset before the run.
- Preflight and T0 PASS (the tool files that differ from the fork pin are the same three as in round 4). T3: all 5
  modules loaded, ran and unloaded; DSP 3's final status equals its baseline. `RESULT FAIL (2)`: both are t5_mvx
  ASTAT words whose halves differ only in ALU flags and CACC, which a single-function multiply does not write.
- **Rows:** 14 in `integration/studio_kit/observed/t3r5-20261230-121854.tsv`; 2 judged (t3_fix, both equal), 12
  recorded. Every conclusion below is a check in `integration.studio.t3r5run.facts`.
- **Interrupt state during the sync chain (OBS; before and after the overflows, identical except FLTOI):**
  - MODE1 = 0x000014FC: IRPTEN = 1 (interrupts globally enabled), NESTM = 0.
  - IMASK = 0x00020003: only bit 0, RSTI and EP1I (bit 17) are unmasked. **CB7I, FIXI, FLTOI, FLTUI and FLTII are
    masked** (TR Table E-5). This replaces the DOC-3P assumption every overflow row since round 1 relied on.
  - IMASKP = 0. EP1I is not latched while the chain runs, which fits the chain running in the EP1I service routine
    (HYP; a latched bit stays cleared during its own service routine, UM p. 3-44).
  - IRPTL at the baseline = 0x01000140: IRQ2I and IRQ0I (masked, pending) and **FIXI**, with STKY.AOS set
    (STKY 0x04000004). Source not attributed: t3_fix's rows and intermediate states do not overflow, and round 4
    showed AOS clear at the same point, so probably the OS after the reset (HYP).
  - **FLTOI latches while masked:** IRPTL gains bit 25 at the first overflowing row and keeps it (0x03000140 in
    t5_post). It would be taken as soon as anything unmasked it, so DSP 3 must be reset after any overflow run.
- **HV-mvw-s (OBS):** t5_mvw's gate row shows MVS clear (s_out 0x04000004); the first written overflowing product
  sets MVS (s_out 0x04000084) and leaves MOS, MUS and MIS clear. ASTAT: mn = sign, mv = 1, mu = mi = 0; F9 = ±Inf;
  the multifunction ALU result F10 = 2.0 is unaffected (all four sign orders, as t4_mvw).
- **Single-function form (t5_mvx, OBS):** the same multiplier flags in both halves (no overflow: mn = 1 for −6.0;
  overflow: mn = sign, mv = 1, mu = mi = 0) and ±Inf.
- **Consequences:** the written overflowing product can be lifted (a v0.15 candidate: result ±Inf, mn = sign,
  mv = 1, mu = mi = 0, mvs = 1, mus/mis unchanged). HV-cb7's precondition is measured: CB7I is masked, so a CB7
  overflow would only latch CB7I (as the round 4 draft's CB7S suggests) and stay pending until reset.
- **Owner action:** reset DSP 3 now; FIXI and FLTOI are latched.


## T3 round 6 (D-049), run 2026-12-30 20:58 (OBS)

Kit sha256 7fe2ea7d…, lab_commit 2af0b81, DSP 3 only, run by the owner. Preflight PASS. The installed snd-pulsar tools were at
57f785d, not the kit pin 739a2a6 (pulsar_boards.py, pulsar_modules.py and pulsard.py differ; preflight only reports this). T0: the
installed loader's dry link equals the kit's relocation for all 6 modules. Sync-out slots were allocated at 0xC144…0xC154, not
0xC0E4… as in the rehearsal (driver difference, OBS). Cleanup PASS. T3 ended "RESULT FAIL (23 failures)"; all 23 are record rows
whose two I7 halves differ, and only in bits 0x0D00000D of ASTAT outputs (AZ, AN, AC and CACC bits), see below.

- **gate_hyst (first sharc-kc module on the card):** 25/25 judged rows equal, as one stateful sequence (state carried across rows).
  t3_fix 2/2 and t6_ssfrv 8/8 judged rows equal. 35/35 judged in total.
- **ASTAT halves:** BTST and SSFR write no ALU flag, so the stored ASTAT carries AZ/AN/AC and CACC from code that ran before the
  module (the OS); they differ between the even and odd sample (low nibble 0x9 vs 0x4). The kit's rule "recorded halves must
  agree" does not fit ASTAT outputs. Kit defect, not a card fault; the shifter and multiplier bits agree in every pair.
- **SSFR region (c) (T ∈ {0, −1}, F ≠ 0), 7 rows, both modules:** R equals the DOMAIN_V2 step 4 rule in every row; MU = 0 in ASTAT
  and MUS stays clear in STKY for every row, including results 0, +1 and −1 LSB; MN = sign of the rounded result.
- **SSFR ties (b):** ±2.5 → ±2, ±3.5 → ±4, ±0.5 → 0: **round half to even**. Step 4's F > 2³¹ rule would give 3, −3 and −1 for
  3.5, −2.5 and −0.5, so it is wrong for ties (it was excluded, so no contract result changes).
- **SSFR (a) −1 × −1:** R = 0x80000000, ASTAT MV = 1, MN = 0. STKY was 0x04000045 at entry of every row (AUS, AOS, MOS already
  set by earlier modules), so MOS cannot be attributed to this row.
- **BTST:** all 151 in-domain outputs (17 rows × 9 forms, count 0…127) give SZ = (p > 31 or bit clear), SV = (p > 31), SS = 0, as
  DOMAIN_V10 §4 states. Negative counts (HV-bitneg): −1 and −128 give SV = 1, SZ = 1, SS = 0.

## Third-party run: sharc-kc quantizer on a Pulsar II (VCV developer, 2026-12-30; OBS, third party)

Reported by the VCV-on-SCOPE developer from their own card and driver; the lab has not seen the logs and did not run it.
Module: the sharc-kc quantizer kernel (39 words) built at lab 0987713, on DSP 3. 10 runs × 19,992 samples equal the host
reference bit for bit, including when its output is read by a following module on the same DSP. Driver-counted cycles 40,
equal to the lab flow model; latency 0 samples.

Details they sent on 2026-12-31 (third party, untrusted metadata):
- Run on 2026-12-30 at 21:56 local, at 44.1 kHz with no audio playing.
- Driver: their fork at 57f785d, the same commit as the round 6 studio PC (not our pin 739a2a6). Kernel module from the 0.6.1+vos8 package.
- Part: vos-quantizer.dsp, 1695 bytes, sha256 018a46b6018db0ad2535f3356ae0e83a394d00285d9f1fa1ff75ce0c555a62e2. Built with lab 0987713 and Debian clang 18.1.8; they report 4ca7d80 and 0d4eddc without `--contract 16` give the same bytes.
- Inputs: ramp and noise, five settings each, 19,992 samples per comparison.
- Log: only that summary was kept; the raw output of this run was not saved as a file, so a lab-kit rerun is needed for an OBS of our own.

**Reported driver defect (third party):** up to 57f785d the daemon's `set` on a sync input
writes the two halves of a value in two messages. In their Pulses run, 28 of 64 changes reached the part as new, old, new
(one sample each), so edge detectors and stateful parts see an extra edge; a later read-back looks correct. They report a fix
at f13e583 on their fork's `integration` branch (one message); on their Pulsar II on 2026-12-31, 64 changes, none doubled
(their file pulsar2-pulses-repaired.txt, not seen by the lab). Lab kits must not judge edge or
stateful rows across a `set` on 57f785d without detecting this pattern.

**Files received and checked by the lab (2026-12-31; TEST, D-053).** The owner passed on their quantizer.c, quantizer.abi,
quantizer.dsp and own_check.py. They are GPL-3.0-or-later third-party files and are kept outside this repository, which
holds only their hashes:

| file | sha256 |
|---|---|
| quantizer.c | 8c6f5fe3042f97e26f281fec0f33ce3d53917d6203f6da4b64c1452205aac5f9 |
| quantizer.abi | 2fe03997949ad8021d7ddc799b43911062a6e57377ad42be7a71d39f2bc545f2 |
| quantizer.dsp | 018a46b6018db0ad2535f3356ae0e83a394d00285d9f1fa1ff75ce0c555a62e2 |
| own_check.py | edc509f44bdaf9836a5d9ad4aa6f1fbaa572012535d10ed392444554a18cc4e9 (read only, not run) |

- **Reproduced byte for byte.** Rebuilt from their .c and .abi at lab 0987713 (clang 18.1.3 rather than their 18.1.8,
  gcc-13 Release, the pipeline of `module.kmod.build`), the .dsp has the same sha256 and `cmp` finds no difference.
  0d4eddc and 4ca7d80 without `--contract` give the same bytes. The compiler version reaches only `!llvm.ident` and a
  comment in the .s, never the .dsp.
- **Machine model.** Both files were run on lab::v16 at two placements (DSP 3 and DSP 4), with I7 0 and 1 and MODE1 0x14FC
  and 0x10000. Over 400 seeded vectors (seed 20261231) that is 1600 runs per file, and all of them equal a host build of
  quantizer.c. Every run is 39 steps (syncCycles 40), and nothing but the output word is written.
- Their card result above remains a third-party OBS; the lab's own OBS of this part would need a kit run.

## T3 round 7 (D-052), run 2026-12-31 12:40 (OBS)

The owner ran kit sha256 298d4f43…, lab_commit dd741d3, on DSP 3 only, with preflight, T0, T3 and cleanup all PASS. The xdsp step (DSP 3 → DSP 4) was not run.

**Driver**
- pulsard pid 931 sits behind /run/pulsard.sock on board pulsar2 at 44.1 kHz. Its tools in /usr/local/lib/vos-cards/tools equal the pin f13e583 in all 8 files, the set fix is present, and it started after the install.
- The checkout is at 99ea928, which changes only CHANGES.md after f13e583.
- A second pulsard (pid 924) serves the SCOPE SP and was not checked.

**T0:** all 8 modules dry-link and equal the kit's relocation, t7_rd on DSP 4's image included.

**First card run of sharc-kc `--contract 16` code**
- bitgate: 13/13 rows equal.
- trigmask: 8/8 rows equal.
- Both are judged on steady state against lab::v16 and the C formula. These are the first BTST + IF SZ / IF NOT SZ words on the card.

**BTST with a register count (t7_sz)**
- 12/12 judged rows (counts 0..31) are equal.
- Counts 32, 63, 127, 128, −1 and −128 are recorded only. In all of them, out0 and out1 (which depend on the register count) take the SZ = 1 branch in both halves, as lab::v16 predicts and as DOMAIN_V16 R16-1 states. out2 and out3 test fixed bits of x and match x.

**Control:** t3_fix 2/2 equal.

**Set tear (t7_tear, recorded only)**
- 32 sets reached the module as 32 changes, so the excess is 0 and no set was torn.
- The counter ran from 1 to 0x21 in both halves.
- This is the lab's own observation of the f13e583 fix. Round 6 drivers 57f785d and 739a2a6 are known to tear.

**Slots:** DSP 3 outputs used slots 0xC144…0xC170, inside the f13e583 block (0xC144 + 2k, k < 28), reused in FIFO order across modules.

### T3 round 7, second run with the xdsp step, 2026-12-31 13:09 (OBS)

The kit was the same, 298d4f43…, and the driver check was the same: pid 931 behind /run/pulsard.sock, f13e583 in 8 files, set fix present. The results tarball has sha256 ba3b43c7…. Preflight, T0, T3, xdsp and cleanup all PASS.

**T3 repeated**
- bitgate 13/13, trigmask 8/8, t7_sz 12/12 judged (+7 recorded) and t3_fix 2/2, all equal.
- Tear excess 0 over 32 sets again.
- The slots differ from the first run because of FIFO reuse.

**xdsp step: first lab cross-DSP sync on the card**
- **Placement:** t7_cnt on DSP 3 (+10 cycles, as expected) and t7_rd on DSP 4 (+6, as expected).
- **Slots:**
  - DSP 3's outputs got sync slots 0xC15A and 0xC154. Both are inside DSP 3's f13e583 block [0xC144, 0xC17C), reused from the slots T3 freed; a fresh block would give 0xC144/0xC146.
  - DSP 4's outputs got 0xC184 and 0xC186, the first slots of DSP 4's block, as the 0x40 span predicts.
  - The sync block at 0xC140 (64 words) is recorded.
- **Values:** the constant 0x5A0F3C96 crossed unchanged: it was equal in DSP 3's slot and at DSP 4's output in both halves, and in every one of 8896 traced samples. The counter advanced by 1 per sample.
- **Latency**
  - Forward: 2 samples, DSP 3's output → DSP 4's reader → its output. This is trace-relative and assumes both traces share the same capture phase (HYP).
  - Round trip: 4 samples, DSP 3 → DSP 4 → DSP 3, both ends on DSP 3, in one timebase (OBS). That gives 2 samples per hop, consistent with the forward lag.

## T3 round 8 (D-053, RND32 per module), run 2027-01-01 17:27 (OBS)

The owner ran kit sha256 1d53905211aa01e2c11cdd84a018f518d954bac7320290cad2692afeacb9eda0, lab_commit 861ea06, on
DSP 3 only. Results archive sha256 b9080fcb4fb857f23fed1c0a5813a4daca7dafa31ec21318607d2b098ac66111, unpacked into a new
directory outside the repository. The observed words are in
`integration/studio_kit/observed/t3r8-20270101-172719.tsv`.

- **Steps.** Preflight, T0, T3, rnd32 and cleanup all gave RESULT PASS.
- **Driver.** The running pulsard (behind /run/pulsard.sock, tools /usr/local/lib/vos-cards/tools) equals the pin
  f13e583 in all 8 files and has the set fix. The studio checkout is at 99ea928, the fork's `integration` head; its
  8 pinned files equal f13e583 too.
- **T3.** 11 modules, one at a time, 93 of 93 rows equal.
  - **HV-rnd32-switch confirmed.** The contract 17 float kernels gave the host IEEE single words (M24) in every row:
    gain_f32, modesel, clip_knee, decay_nest, shaper2, drumsw and the spilled stress13 (8 outputs).
  - **The contract 16 controls** (gain_f32, modesel) gave the card's RND32 = 0 words (M32), as predicted.
  - In all 49 rows where the two roundings give different words, the card's word is the predicted one and never the
    other rounding's.
  - The V15 kernels chordtab and median5 are exact (14 rows).
  - **Independent recheck.** The coordinator recomputed every row from the repository's `t3r8_model.py` and
    `rows.tsv` at 861ea06, not the kit's copy: 93 of 93 equal, 49 of 49 rounding-distinguishing rows on the predicted
    side, and every peek steady.
- **rnd32 chain.** Five modules were loaded together on DSP 3: gain17, gain16, modesel17, modesel16 and the MODE1
  read-back module.
  - **Run order.** `_firstsync` moved to r8_gain17's entry at the first load and stayed there, so the chain runs in
    load order on the card (OBS).
  - 4 of 4 chain rows are equal.
  - **The trace.** Over 8896 samples all 7 outputs equal their expected words in every sample. No no-restore word
    appeared, and the traced MODE1 is 000014fc.
  - **HV-rnd32-restore confirmed.** A contract 16 module that runs right after a contract 17 one keeps the card's
    rounding, and MODE1 is back to 0x14FC at the end of the chain.
  - **HV-rnd32-nest** is recorded only. RTI restores MODE1 for IRQ, timer and VIRPT interrupts (UM p. 3-48), so the
    trace cannot show a nested case.
- **Cycles.** DSP 3's cycle count rose by 149, the sum of the modules' header syncCycles. This is the header value
  the driver counts, not a measurement, so HYP-C5 (BIT SET costs 1 cycle) stays open.
- **Not tested in this round:** stateful float kernels (biquad, fir8), the V12 chooser/mul_const, wavelut,
  arp8/chord4/shift16, the DOMAIN_V16 §5 items and async_in (round 9).

## Third-party runs: strip1 and strip2 with v0.1.0 (VCV developer, reported 2027-01-01; OBS, third party)

Reported by the VCV-on-SCOPE developer from their own cards and driver. The lab has not seen the logs, the sources
or the .dsp files.
- **Result:** strip1 and strip2, built with lab v0.1.0 (61e9512), are bit-exact on both of their cards at 68 and
  56 cycles.
- **Output overlap:** they confirm that the lab's explanation (module/OUTPUT-PAIRS.md §1) matches their driver
  code. They will use `--output-pairs` once the lab's DSP 3 card check has passed, rebuilding all their parts and
  repeating their checks on both cards before they drop the MIX1 copies.
- **Factory parts** such as MAXMIN keep the MIX1 copy, because `connect(slot=True)` costs bus words.

## T3 round 9 (D-054, async_in phase 1; M1 D-055), run 2027-01-01 20:03 (OBS)

The owner ran kit sha256 4cd940bb54a04931a3c2294f659c72df2b8732bf14e2885f9103f9a037fc62cd, lab_commit 7c1a0bc, on
DSP 3 only. Results archive sha256 a0f7e3e9ada3b8ea477b1a844f9a854fc74d5c05247016d77e08cc173b245c2b, unpacked into a new
directory outside the repository. The observed words and summary lines are in
`integration/studio_kit/observed/t3r9-20270101-200318.tsv`.

- **Steps.** Preflight, T0, T3, async and cleanup all gave RESULT PASS. The driver was the same as in round 8:
  the running pulsard equals f13e583 in all 8 files.
- **T3: an async_in read from a host-written cell.** kasync and asyncgain, 16 of 16 rows equal.
  - The rows use Type 14 `DM(input<i>)` reads of one-word async cells.
  - asyncgain uses IEEE single rounding, with RND32 set per module as in round 8.
- **C1 (HYP-A2): a host `set` of an async_in word reaches the module whole.**
  - kasync: 144 sets, 47 words on each of 3 pads; 62016 output samples traced, with all 3 batches traced whole.
  - asyncgain: 32 sets on its float pad; 19968 samples, with 2 of 2 batches traced whole.
  - Torn words: 0. Returns to an older word: 0. Set words no sample showed: 0.
  - The words include the edges 0x80000000 and 0x7FFFFFFF.
  - Set replies took 0.2 to 1.5 ms. A tear shorter than one sample would be seen only with a probability of about
    its duration / 22.7 µs per set.
- **C2 is narrowed to what C1 shows.** A one-word async cell reads correctly on even and odd samples, because the
  Type 14 read does not use I7. The wired param-versus-async_in comparison (HYP-A1) waits for a source module with
  an async output.
- **C3: midiclk on host-set MIDI words, bit 31 toggling.**
  - Full rate at div 0x7FFFFFFF: 64 clocks, ticks 64, 0 pulses.
  - Full rate at div 4: 32 clocks, ticks 0, 8 pulses.
  - Paced, at least 10 ms apart: 16 clocks, ticks 16. Sets were at least 640 samples apart, and each word was
    first seen 81 to 130 samples after the trace position read after its reply.
  - None of the 115 messages was lost, in the peeks or in the traces. This holds at the rates tried; the host,
    not a MIDI source module, set the words.
- **Independent recheck.** The coordinator recomputed every check from the repository's `t3r9_model.py`,
  `rows.tsv` and `async.tsv` at 7c1a0bc, not the kit's copy.
  - T3: 16 of 16 rows equal, every peek steady.
  - C1: every one of the 62016 + 19968 traced channel samples is a model output of a sequence step, no channel
    goes back, and each channel ends at the last step.
- **M1: the DM 0xC40D (`_tcount`) word, record only.**

  | state | word (signed) | header syncCycles on DSP 3 |
  |---|---|---|
  | T3 baseline, DSP 3 empty | −76 | 0 |
  | after loading asyncgain | −86 | 17 |
  | after loading kasync (asyncgain unloaded) | −88 | 10 |
  | async step, all states (kasync, asyncgain, midiclk loaded in turn) | −88 | 10, 17, 32 |

  - The word is live and nonzero, and it only ever became more negative. This fits a high-water mark of minus
    the longest chain time since boot (fork docs/dsp_boot_analysis.md:553-560), not a per-state measurement.
  - It did not move when midiclk (32 header cycles) was loaded, so without a reset it cannot give per-module
    costs.
  - M2 (D-055: clear the word, then re-read) is what can turn it into a measurement. The units (timer 0 ticks)
    are not established; only differences are meaningful. Evidence class HYP.
- **Not tested:** C4 (the cross-DSP async wire; excluded, needs the owner's permission), C5, async_out (phase 2).


## T3 round 10 (D-055, `--output-pairs`), run 2027-01-02 09:36 (OBS)

The owner ran kit sha256 a5feb070aa7e977190a2125d478f3675f1dc6861b4fca227ce65ab6dcb202614, lab_commit 60e2e73, on
DSP 3 only. Results archive sha256 0448763d92c900fd24ba98681d1f2c201b098d816c8af6e833d76e98d3ff95c1, unpacked into a
new directory outside the repository. The record is `integration/studio_kit/observed/t3r10-20270102-093602.tsv`.

- **Steps.** Preflight, T0, pairs and cleanup all gave RESULT PASS. DSP 3 was empty before and after (0 modules,
  0 cycles, the same PM and DM free).
- **Driver.** The running pulsard equals f13e583 in all 8 files. The `--tools` source checkout on the studio PC was
  already at 53ea7cdb ("Merge feature/clear-high-water"), where pulsard.py differs. That checkout was not running,
  so it does not affect the run. It is the VCV developer's `poke` work for round 11.
- **The graph, in load order:** kread_before, then kout3 (kout3p in run B), then kread_after. Both readers' input 0
  is wired to kout3's sync output 1.
  - `_firstsync` moved from 0x8192 to 0x80ff when kread_before was loaded and did not change after that, so the
    reader before kout3 runs first.
  - Each run added 21 cycles to DSP 3, as predicted.
- **Run A, the default layout (MAXMIN).** y1 sits at 0xc584. In all 109824 traced samples, the reader before kout3
  gets y0 = c(n−1) on samples of one I7 parity and y2 = 3c(n−1) on the other, never y1. This is the neighbour
  alternation of OUTPUT-PAIRS.md §1, now seen on the card.
- **Run B, `--output-pairs`.** y1 sits at 0xc585, the first word of its pair. In all 109568 samples the reader before
  kout3 gets only y1, two samples old: 2c(n−2), the value after minus 4. No neighbour word appears.
- **Control C, the reader after kout3.** In both runs it gets 2c(n) with delay 0.
- **Independent recheck.** The coordinator decoded all 18 trace replies from the pairs `log.jsonl`. They are
  contiguous, with no gaps. Every sample was checked against the `t3r10_model.py` arithmetic at 60e2e73:
  - kout3's counter steps by 1 in every sample;
  - 0 mismatches in 219392 samples.
- **What this supports (OBS):** `--output-pairs` removes the same-DSP neighbour alternation for a reader loaded before
  the writer. The cost is the documented delay of 2 samples, which matches the pin's R1/W-rule arithmetic.
  Cross-DSP wires and audio outputs were not tested.

## T3 round 11 (D-055 M2, `_tcount` cleared by poke), run 2027-01-02 11:01 (OBS)

The owner ran kit sha256 152a8699ac2c59feac7bbe962e60519b867e59453b4c2ab0482a71d924ff860d, lab_commit 0705b92, on
DSP 3 only. Results archive sha256 066cd21ea1e1aaf87ba8cda46dac8a520dfb4ef477b5b44fbf3266d1956bb403, unpacked into a
new directory outside the repository. The record is `integration/studio_kit/observed/t3r11-20270102-110141.tsv`.

- **Steps.** Preflight, T0, m2 and cleanup all gave RESULT PASS.
  - The running pulsard equals the new pin 53ea7cdb in all 8 files.
  - DSP 3 was empty before and after: 0 modules, 0 cycles, the same PM and DM free.
- **Writes, audited by the coordinator from log.jsonl.**
  - 17 pokes, each exactly `{dsp: 3, addr: 0xC40D, value: 0}` with integer types.
  - Apart from those, only status, save_project, peek, and 9 loads and 9 unloads on DSP 3.
- **Mechanics.** The three judged states moved towards 0 after a single clear: nop200, nset64 and nop20. Every
  read was steady, six equal words per state. An empty DSP 3 reads −69 both first and last.
- **Values, in timer 0 ticks relative to an empty DSP 3 (OBS):**

  | header syncCycles | 3 | 20 | 99 | 100 | 103 | 134 | 134 (BIT SET) | 200 | 400 |
  |---|---|---|---|---|---|---|---|---|---|
  | ticks | 3 | 20 | 99 | 100 | 103 | 134 | ≤ 134 | 243 | ≤ 442 |

  - "≤" marks states whose clear could not move the word, because their cost was not below the previous state's.
    Their value is the minimum of the old mark and their own, so it only bounds their cost from above.
  - **From 3 to 134 cycles, 1 tick = 1 header cycle, exactly**, in 6 states: labnoop, nop20, rnd0, nop100, rnd1,
    nset64. This fits TCOUNT counting core-clock cycles (UM p. 3-53) and the header syncCycles being the cycles the
    module really takes.
  - **Above that the chain takes longer.** nop200 took 243 ticks, 43 over, after a clear that moved. nop400 took at
    most 442, 42 over. A fixed stall of about 42 cycles once the chain passes somewhere between 134 and 200 cycles
    fits both. It could be, for example, a wait for the bus token or a DMA event during the chain, which D-055 says
    the value includes. That explanation is HYP and untested. The kit's linear fit (1.13 ticks per cycle) mixes the
    two regions and should not be used.
- **HYP-C5 settled (OBS, upper bound):** bset64, with 64 `BIT SET MODE1` instead of 64 NOPs, costs no more than
  nset64's 134 ticks. Since no instruction takes less than a cycle, BIT SET MODE1 takes 1 cycle, as flow_model
  assumes.
- **RND32 sequence:** rnd1 − rnd0 = 4 ticks, equal to the flow model's 4 cycles for the save, BIT SET, restore and
  settling NOP.
- **Empty DSP 3:** the −69 ticks are the OS path of the chain (entry, `ret_sync`, the bus token), not a module.
  Round 9's −76 to −88 were high-water marks since boot.
- **Not tested:** other DSPs, cross-DSP chains, and where exactly between 134 and 200 cycles the step lies.
