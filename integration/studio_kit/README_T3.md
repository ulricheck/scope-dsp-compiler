# SHARC Lab studio kit T3 — shifter and 40-bit edge probes on DSP 3

T3 records what the card computes in cases that contract v0.11 leaves out, or that the manuals leave
unclear. This round observes values only; flags (SV, SZ, AV) need instructions outside the contract and
come later.

Four probe modules run one at a time, each with its rows:

| module | probes |
|---|---|
| t3_shift | LSHIFT, ASHIFT, ROT and the OR forms with register counts: the count source (Ry = 0x100, 0x1FF, …), counts ±32/±40, and an OR with a zero shifted value (HV-shcount, HV-shfill, HV-rot, HV-orsz) |
| t3_bit | BSET, BCLR and BTGL at positions −1, −32, 0x100, 0x101 (HV-bitneg, HV-shcount) |
| t3_fd | FDEP and FEXT (plus SE and OR forms) with len6 = 0, len6 > 32, bit6 + len6 > 32, and y[31:12] ≠ 0 (HV-fd) |
| t3_fix | FLOAT and FIX around ±2³¹ with the card's MODE1: 2³¹ − ½, −(2³¹ − ½), 2³¹, −2³¹ (HV-fix40edge, HV-float40) |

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
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 4 modules, one at a time | phrase |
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
