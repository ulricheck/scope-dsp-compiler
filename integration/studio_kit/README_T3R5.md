# SHARC Lab studio kit T3 round 5 — interrupt registers (read-only) and the MVS of a written product, on DSP 3

T3 round 5 (D-045) records two things contract v0.14 leaves open (DOMAIN_V14 §6):
- the interrupt state during the sync chain: MODE1 (IRPTEN, NESTM), IMASK, IRPTL and IMASKP. Every overflow row
  since round 1 relied on the exception and circular-buffer interrupts being masked (DOC-3P, the fork's static
  analysis, never measured), and HV-cb7 needs this first;
- STKY.MVS after a written overflowing product (HV-mvw-s), and its ASTAT in the single-function form.

The probes store registers with `lab-asm --probe-ext` (include/lab/PROBE-EXT.md P1, extended by D-045 to IMASK,
IRPTL and IMASKP); their rows are recorded only. t3_fix uses contract forms only and is assembled without the flag.

Five modules run one at a time, in alphabetical order (the order matters for STKY, below):

| module | probes |
|---|---|
| t3_fix | control module (round 2, contract forms only): its rows are judged against lab::v11 |
| t5_irq | MODE1, IMASK, IRPTL, IMASKP and STKY at the baseline (before any round 5 overflow) |
| t5_mvw | STKY and IRPTL around a written overflowing product, `F9 = F0 * F4, F10 = F8 + F12` (t4_mvw's form; t4_mvd's five sign orders, pos first) |
| t5_mvx | ASTAT and STKY after a written overflowing product, single-function `F9 = F0 * F4` (recorded only) |
| t5_post | the t5_irq readout again, after the overflows |

Safety properties (reviewed independently before the kit is released):
- **Before this run, reset DSP 3 (power-cycle the card).** Rounds 1–4 left float-overflow sticky bits set, and the
  arithmetic interrupts are derived from STKY (UM p. 3-45). A reset clears IRPTL and IMASKP and the STKY flags
  (TR Table E-1, pp. E-3/E-4), and gives t5_mvw a clear MVS.
- **Read-only:** IMASK, IRPTL, IMASKP, MODE1, ASTAT and STKY are only ever stored *from*, to the module's own
  output words (P1 has no load form). No module writes a system register, changes I7, M7, L7 or B7, or uses any other DAG
  register. Writing the reset bit of IRPTL places the processor in an illegal state (UM p. 3-44); nothing here
  writes IRPTL.
- Rows deliberately raise float overflow (t5_mvw, t5_mvx), as in rounds 1–4. The overflow interrupts are expected
  to be masked; t5_irq and t5_post now record whether they are. Masked interrupts are still latched and are
  processed once unmasked (UM p. 3-46), and the arithmetic interrupts follow the STKY flags, which stay set until
  cleared (UM p. 3-45). So **reset DSP 3 again after the run**, whatever the records show.
- No module contains a loop or a branch other than the exit jump.

Expect the T3 step to end with `RESULT FAIL (n)`: the two halves of some ASTAT words differ only in CACC
(bits 24–31, compare history), which the probes do not prime, and the IRPTL and IMASKP words (t5_irq, t5_post,
t5_mvw `i_in`/`i_out`) may differ between the two halves because they show the OS's own interrupt activity. They
are not faults; always run T3 to the end.

Reading the records (for the analysis, not for the operator):
- IMASK and IRPTL bits: TR Table E-5, pp. E-14/E-15 (CB7I bit 21, FIXI 24, FLTOI 25, FLTUI 26, FLTII 27); a set
  IMASK bit means unmasked (UM p. 3-46). MODE1 bit 12 is IRPTEN, bit 11 NESTM.
- The registers are read inside the sync chain, so IRPTL and IMASKP also show the OS's own interrupt activity
  (the interrupt that runs the chain, nesting). Treat them as data from the OS, not as properties of a module.
- STKY bits are running totals, and every row is read at steady state after thousands of samples, so a STKY word
  also holds the bits that earlier samples of the same module set. A sticky bit is attributable only to the first
  row (in run order) that shows it. Run order is alphabetical by module, rows in rows.tsv order.
- **MVS gate:** t5_mvw runs after t3_fix (multiplies, no row or intermediate input state overflows) and t5_irq (no
  compute). Its first row (small_neg) does not overflow; its `s_out` shows whether MVS is still clear. If it is,
  the next row's (pos) `s_out` attributes MVS to the written product alone (the ALU op of the multifunction does
  not set MVS). If MVS is already set at the gate, HV-mvw-s stays open. Residual caveat, as round 4: an MVS set by
  the DSP OS itself between the two readouts would be attributed to the product; t5_irq's STKY shows the OS's
  state before.
- `i_in`/`i_out` (IRPTL before and after the product, within one sample) and t5_post show whether FLTOI latches.
- Mask the flags the probed unit does not write, as in rounds 3 and 4 (FLG0–3, BTF, CACC always; shifter flags in
  the multiplier probes).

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
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 5 modules, one at a time | phrase |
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
