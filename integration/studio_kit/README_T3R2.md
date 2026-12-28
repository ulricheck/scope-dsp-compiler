# SHARC Lab studio kit T3 round 2 — control flow, float ties and DAG probes on DSP 3

T3 round 2 records what the card computes for the remaining value-observable checks of contracts
v0.3–v0.9. Flags (SV, SZ, AV, MU, CB7S) and three forms the lab assembler does not produce yet
(HV-par, HV-modwrap, HV-condmove) come in a later round.

Six probe modules run one at a time:

| module | probes |
|---|---|
| t3_flow | the PC-relative jump target, CALL return points with and without a delay slot, and 1- and 2-instruction counter loops for n = 1, 2, 3 (HV-pcrel, HV-call, HV-short) |
| t3_fadd | round-to-even at the card's 32-bit float precision, seen through the residue (HV-tie) |
| t3_prec | multiply and add with the same destination (HV-prec) |
| t3_fix | FIX ties (2.5, 3.5, −2.5), TRUNC of −0.25/−0.5/−0.75, and the sign of x + (−x) and x × 0 (HV-fixtie, HV-truncneg) |
| t3_dagc | circular postmodify at the wrap edges, premodify, and an L write (HV-circ, HV-premod, HV-lwrite) |
| t3_dagi | Type 4 immediate postmodify with L ≠ 0 (HV-imm6wrap) |

The DAG probes use only I1, M1, L1 and B1. They save these four registers on entry and restore them before
the exit jump, and they never touch I7, I8 or the OS's preset M registers.

- **Control rows** (inside the contract) have expected words: lab::v11 at the card's MODE1, 0x000014FC.
  They check the probe itself and must be equal.
- **HV rows** are recorded only and printed as `RECORD`. Nothing is judged except that both slot halves
  agree.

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
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 6 modules, one at a time | phrase |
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
- restore with `sudo python3 studio_kit.py restore`.
