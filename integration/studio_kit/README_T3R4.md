# SHARC Lab studio kit T3 round 4 — the hardware checks contract v0.13 left open, on DSP 3

T3 round 4 records the flags and behaviour that contract v0.13 (D-042) still marks unknown or excludes (D-043,
DOMAIN_V13 §7). The flag probes store ASTAT/STKY with `lab-asm --probe-ext` (include/lab/PROBE-EXT.md P1); their
rows are recorded only. t4_condl uses contract v0.13 forms only and is assembled without the flag.

Seven modules run one at a time, in alphabetical order (the order matters for STKY, below):

| module | probes |
|---|---|
| t3_fix | control module (round 2, contract forms only): its rows are judged against lab::v11 |
| t4_ashi | ASTAT after ASHIFT / OR ASHIFT / LSHIFT by an immediate count (HV-ashi, F2i) |
| t4_shz | ASTAT after ASHIFT and LSHIFT of 0 by n ≥ 32, and OR ASHIFT for n > 0 and n ≤ −32 (HV-ashsv0, F2, A13-1) |
| t4_zsum | ASTAT after exact zero sums and differences: ±1.5, +0, large, tiny (HV-zsum, F11) |
| t4_mvd | ASTAT and STKY around a discarded overflowing product of either sign (HV-mvneg, F10) |
| t4_mvw | ASTAT and STKY around a written overflowing product of either sign (recorded only) |
| t4_condl | conditional Type 3 load (IF EQ) and store (IF GE) on a circular buffer, L1 = 4 (HV-condL, B3) |

Safety properties (reviewed independently before the kit is released):
- **Before this run, reset DSP 3 (power-cycle the card).** The round 4 draft kit (run 2026-12-29 17:31, with
  t4_cb7) set STKY.CB7S, and probably latched the circular-buffer interrupt CB7I in IRPTL. It is masked (DOC-3P, the fork's static
  analysis; not measured), but it would fire as soon as anything unmasks it. A reset clears both, and gives t4_mvd a clear MVS.
- No module changes I7, M7, L7 or B7 (HV-cb7 is deferred again, see D-043), and none writes STKY, MODE1 or any
  other system register explicitly. Computes set ASTAT, and the float-overflow rows set sticky bits in STKY.
- No module uses a DAG register except t4_condl (I1, M1, L1, B1).
- t4_condl uses only I1, M1, L1 and B1. It saves them on entry and restores them (B first) before the exit jump.
  L1 = 4 is in effect only between the setup and the readback; every access goes to the module's 20-word private
  buffer (words B+0..B+7). Its offset and modifier inputs are clamped in the code (offset 0..3, M 1..3, so
  |M| < L), so an unconnected input (before `set`) or a wrong row cannot reach outside the buffer.
- Rows deliberately raise float overflow (t4_mvd, t4_mvw). As in rounds 1–3, the exception interrupts are masked during
  the sync chain, and STKY bits stay set until the DSP is reset.
- No module contains a loop or a branch other than the exit jump.

Expect the T3 step to end with `RESULT FAIL (n)`: the two halves of some ASTAT words differ only in CACC
(bits 24–31, compare history), which the probes do not prime. The draft run had 14 of these. They are not faults;
always run T3 to the end.

Reading the records (for the analysis, not for the operator):
- STKY bits are running totals, as in round 3 (README_T3R3), and every row is read after it has run for thousands
  of samples, so a STKY word also holds the bits that earlier samples of the same module set. A sticky bit is
  attributable only to the first row (in run order) that shows it. Run order is alphabetical by module, rows in
  rows.tsv order. t4_mvd runs after t3_fix, t4_ashi and t4_condl; only t3_fix multiplies, and none of its rows or
  intermediate input states overflows. t4_mvd's first row (small_neg) does not overflow either, and its s_out is the
  gate: it shows whether MVS is still clear at that point. So if that row's `s_out` shows MVS clear (the DSP was reset since round 3 and
  its round 4 draft run), the next row's `s_out` attributes MVS to the discarded product alone. If MVS is already
  set there, the MVS part of HV-mvneg stays open; the multiplier flags in ASTAT are recorded either way. Residual
  caveat: an MVS set by the DSP OS itself in the 0.1 s between the small_neg and neg readouts would be attributed
  to the product; the draft run showed MVS clear after three modules of OS activity.
- t4_zsum: the dual combines the flags of the sum and the difference (AN = AN_sum OR AN_diff, TR pp. B-98/B-99),
  so a zero difference's AN is read from `a_sub`, not from `a_dual`.
- Mask the flags the probed unit does not write, as in round 3 (FLG0–3, BTF, CACC always; multiplier flags in the
  shifter probes; shifter flags in the float probes).

Operator **sharc-lab-verification01**, target **DSP 3** only. The kit contains no snd-pulsar code and
nothing is compiled on the host.

## Steps

As in the T2b kit:
- check the files with `sha256sum -c SHA256SUMS`;
- keep the outputs muted;
- run with `sudo`.

`TOOLS` is the snd-pulsar `tools/` directory, `DSPDIR` is `/var/lib/snd-pulsar/dsp`.

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 7 modules, one at a time | phrase |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | phrase |
| collect | `python3 studio_kit.py collect` | no | – |

The confirmation phrase is `sharc-lab-verification01 DSP3`.

- **Run order:** stop at the first `RESULT FAIL` from preflight or T0. Always run T3 to the end, then
  `cleanup` and `collect`.
- **Bring back:** the `sharc-lab-studio-results-*.tar.gz` file.

## Abort criteria and restore

As in the T2 kit README (module/TRIAL-NOOP.md §5):
- stop on load or unload errors, wclk stopping, DSP 3 not returning to its baseline, or any audible
  change;
- also stop if a module's `set` or readout step does not return within its normal time (a hung DSP);
- restore with `sudo python3 studio_kit.py restore`.
