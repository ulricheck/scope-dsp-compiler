# SHARC Lab studio kit T2b — MODE1 read-back and fresh rows on DSP 3

T2b follows up finding R1 from T2 (2026-12-28): the float results matched MODE1 RND32 = 0. Contract
v0.11 (D-033) now models MODE1 and the 40-bit registers. T2b checks that model on the card in two ways:

1. **mode1:** a module whose only instruction is `DM(_out0, I7) = MODE1;` (plus its exit) reports the
   MODE1 word a sync module runs with. It is loaded 3 times.
   - Expected: RND32 (bit 16) = 0. TRUNC (15), ALUSAT (13), BR0 (1) and BR8 (0) must all be 0, otherwise
     contract v0.11 cannot describe the card.
   - The other bits are recorded as they are.
2. **t2:** the same 17 kernel modules as T2, with 136 **fresh** rows that were not measured before. Their
   expected words are v0.11 predictions under RND32 = 0. Each prediction is cross-checked against the
   independent oracle, or for the four pure-float kernels against an exact model.
   - Rows are chosen where RND32 = 0 and RND32 = 1 give different words wherever such rows exist, so a
     wrong mode shows up.

Operator **sharc-lab-verification01**, target **DSP 3** only. Running T2b needs the owner's explicit
go-ahead. The kit contains no snd-pulsar code and nothing is compiled on the host. It needs Python 3 and
the installed snd-pulsar.

## 0. Before you start

Same as the T2 kit:
- `sha256sum -c SHA256SUMS`;
- outputs muted;
- pulsard running;
- run the kit **with the privileges the card needs (sudo)**. The first T1 attempt stopped because it
  had none.

`TOOLS` is the snd-pulsar `tools/` directory, `DSPDIR` pulsard's DSP directory (`/var/lib/snd-pulsar/dsp`).

## 1. Steps

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| mode1 | `sudo python3 studio_kit.py mode1 --tools TOOLS --dsp-dir DSPDIR` | yes: lab_mode1.dsp loaded/unloaded 3× on DSP 3 | phrase |
| T2 | `sudo python3 studio_kit.py t2 --tools TOOLS --dsp-dir DSPDIR` | yes: 17 modules, one at a time | phrase |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | phrase |
| collect | `python3 studio_kit.py collect` | no | – |

The confirmation phrase is `sharc-lab-verification01 DSP3`. The `t1` step is still in the kit but is
not part of T2b.

- **Run order:** stop at the first step that ends in `RESULT FAIL`, except `mode1` and `t2`. Their
  mismatches are the data we want, so always run both, then `cleanup` and `collect`.
- **Bring back:** the `sharc-lab-studio-results-*.tar.gz` file.

## 2. Abort criteria and restore

As in the T2 kit README (module/TRIAL-NOOP.md §5):
- stop on load/unload errors, wclk stopping, DSP 3 not returning to its baseline, or any audible
  change;
- restore with `sudo python3 studio_kit.py restore`.
