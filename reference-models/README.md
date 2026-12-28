# reference-models — independent VCV behaviour references

**Licence: GPL-3.0-or-later** (see `NOTICE.md`; D-037). The rest of SHARC Lab is GPL-2.0-or-later.

Offline verification only. Portable, standard-library-only Python 3.10+
models of selected VCV Rack / Fundamental behaviours, written from the
mathematical descriptions in `research/vcv/REPORT.md` (SHARC Lab lane A7).
No VCV source code or assets are included; constants that define the
interface (thresholds, ranges, bases) are quoted with citations in the
REPORT. Not a Rack emulator, not for deployment, no hardware access.

## Layout

| Path | Content |
|---|---|
| `vcvref/common.py` | `to_f32`, `f32_bits`, `clamp`, block helpers, `SchmittTrigger` |
| `vcvref/attenuverter.py` | `attenuvert`, `attenuverter_bank` (8vert-style rows, 10 V normal) |
| `vcvref/vca.py` | `vca1` (linear / quartic), `vca2` (lin × (50^u−1)/49), `vcmixer_strip` |
| `vcvref/mixer.py` | `mix6` (sum, invert, average), `vcmixer` (4 strips + mix) |
| `vcvref/slew.py` | `slew_rate`, `SlewLimiter` (linear, 2^−(p+cv) V/s) |
| `vcvref/sample_hold.py` | `ProcessSH` (S&H 1/2, T&H, H&T, slew, glide), `SHASR` (8-stage) |
| `vcvref/adsr.py` | `ADSR` (Euler one-pole segments, 16-sample control schedule) |
| `vcvref/lfo.py` | `LFO` (unclocked; sine, triangle, saw, square) |
| `vcvref/binary32.py` | strict binary32 emulation of slew, envelope and phase recurrences |
| `tests/test_*.py` | hand-derived / closed-form golden tests (unittest) |
| `tools/binary32_effects.py` | long-running figures quoted in the REPORT (~30 s) |

## API conventions

* Rack voltage domain: audio ±5 V, CV 0..10 V, gates 0/10 V, 1 V/oct.
* A block is a Python sequence of floats; an unpatched input is `None`.
  All connected blocks in a call must have equal length; when nothing is
  connected pass `n=`.
* Stateful models are classes constructed with `sample_rate` (Hz) and keep
  state between `process(...)` calls, so a long signal may be split into
  blocks of any size with identical results. `reset()` restores power-on state.
* Stateless laws are functions (`vca1_gain`, `slew_rate`, `tau`, ...).
* Arithmetic is binary64. Use `to_f32` to round for comparison with binary32
  implementations; `vcvref.binary32` emulates binary32 rounding per operation.
* Deterministic: no randomness, clocks or I/O. Random sources of the
  originals (VCF noise, SHASR randomize) are excluded.
* Non-finite audio inputs raise `ValueError` (Rack replaces them with 0 V on
  cables; that engine behaviour is not modelled).

Example:

```python
from vcvref.vca import vca1
from vcvref.adsr import ADSR
vca1([4.0, 4.0], cv=[5.0, 10.0])               # [2.0, 4.0]
env = ADSR(48000.0, attack=0.25, decay=0.5, sustain=0.5, release=0.5)
volts = env.process(gate=[10.0] * 480)
```

## Tests

CTest names `refmodel.<name>`, run with `${Python3_EXECUTABLE} -I -B` (no
bytecode written into the tree):

```bash
LAB_JOBS=4 bash scripts/test.sh                       # whole lab
ctest --test-dir build -R '^refmodel\.' --output-on-failure
python3 -I -B reference-models/tests/test_adsr.py     # one file directly
python3 -I -B reference-models/tools/binary32_effects.py
```

Goldens are dyadic inputs with exact results, hand traces of event
sequences, or closed forms of the discrete recurrences (e.g.
e[n] = T + (e0 − T)(1 − λΔt)^n); none were produced by running Rack.

## Limits

* Mono only; no polyphony channel-count semantics.
* No VCO, VCF or MIDI-to-CV model (see REPORT §2.6, §2.7, §2.10).
* LFO clock input, Rescale reflection, Unity and CV Mix are documented but
  not modelled.
* Models describe the *intended* behaviour of the pinned commits; they are
  not evidence of SCOPE behaviour and cannot replace a capture.
* The models are an independent work; any port that instead translates VCV
  code is subject to GPL-3.0-or-later (REPORT §0.1).
