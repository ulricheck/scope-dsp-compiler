# SHARC Lab studio kit T3 round 3 — flags and probe-only forms on DSP 3

T3 round 3 records the flags the card sets (ASTAT and STKY after each probed operation) and the behaviour of
the remaining forms the earlier rounds could not express (D-040). The probe modules are assembled with
`lab-asm --probe-ext` (include/lab/PROBE-EXT.md); these forms are not part of the lab contract, so their rows
are recorded only.

Fifteen modules run one at a time:

| module | probes |
|---|---|
| t3_fix | control module (round 2, contract forms only): its rows are judged against lab::v11 |
| t3_dag7 | read-only: I7, M7, L7, B7 and STKY at sync entry (prerequisite for HV-cb7) |
| t3_shfl, t3_btfl, t3_fdfl | ASTAT after shifter, bit and field operations (HV-shsv, HV-shflags, HV-orsz, HV-bitneg, HV-fd) |
| t3_fixfl, t3_alufl, t3_mffl | ASTAT and STKY around conversions, fixed-point ALU and multifunction operations (HV-cvtaf, HV-fix40edge, HV-zsum, HV-zero, HV-sub, HV-mfor, HV-prec) |
| t3_lcnt | CURLCNTR inside a counter loop (HV-lcnt) |
| t3_par | conditional PC-relative jump with a parallel compute (HV-par) |
| t3_modw | MODIFY on a circular buffer, without memory access (HV-modwrap) |
| t3_cmov | conditional Type 3 load and store (HV-condmove) |
| t3_dot, t3_dote1, t3_dot4 | DO UNTIL EQ with the flag written at e−2, e−1 and e−3 (HV-dot) |

Safety properties (reviewed independently before the kit was released):
- No module writes I7, M7, L7, B7 or any system register except LCNTR: t3_lcnt's `LCNTR = k, DO` leaves
  LCNTR = k (1..3). The OS's own loops load LCNTR together with their DO (fork docs/dsp_boot_analysis.md,
  DOC-3P), so this is not expected to matter. t3_dag7 only reads the DAG7 registers.
- Rows deliberately raise fixed-point overflow, FIX overflow and float overflow. Their STKY bits stay set until
  the DSP is reset. The matching exception interrupts are masked during the sync chain (IMASK = EP1I only,
  fork docs/dsp_boot_analysis.md, DOC-3P), and rounds 1 and 2 ran FIX-overflow rows with DSP 3 back at its
  baseline (OBS).
- The modules that use a DAG use only I1, M1, L1 and B1, save them on entry and restore them (B first) before
  the exit jump. Every memory access goes to the module's own slots or its 20-word private buffer.
- Every input that sets a loop count or a buffer offset is clamped in the code (loops 1..3, offsets 0..5), so
  an unconnected input (before `set`) or a wrong row cannot run a long loop or reach outside the buffer.
- The condition loops end under every reading of the termination-test timing (at most k + 3 passes).

Reading the records (for the analysis, not for the operator):
- STKY bits stay set until cleared, and a module runs thousands of times per row. `s_in`/`s_out` therefore
  hold the running total of all earlier rows and modules. A sticky bit is attributable only to the first row
  whose `s_out` shows it, or to the input transition into that row (pads are set one at a time while the
  module keeps running).
- In each ASTAT word, mask every flag the probed operation's unit does not write: FLG0–3, BTF and CACC always,
  the multiplier flags in the shifter, bit, field and fixed-ALU probes, the shifter flags in the ALU,
  conversion and multifunction probes.
- Some outputs may differ between the two halves (I7 = 0 / 1 samples) without a fault: t3_lcnt's entry
  baselines and its last-pass e−1 value reflect the interrupted code's loop. Such a row prints
  `RECORD FAIL`; it is data, not an abort criterion. t3_dag7 clears I7 bit 0 (wclk parity) so its halves agree.
- t3_lcnt's post-loop CURLCNTR/LCNTR are compared with its entry baseline (`*_in`), which reflects any loop the
  interrupted code was in.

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
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 15 modules, one at a time | phrase |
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
