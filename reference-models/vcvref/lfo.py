# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""LFO reference model, unclocked, mono (REPORT.md section 2.4).

Frequency: f = 2**(p + c * fm) Hz with knob p in [-8, 10] (octaves re 1 Hz),
FM input c (V) and FM attenuverter fm in [-1, 1]. (With a clock input the
base becomes clock_freq / 2; clock tracking is not modelled.)
Phase accumulator in cycles: phi += min(f / fs, 0.5); phi -= trunc(phi).
Reset: Schmitt trigger (low 0.1 V, high 2 V), evaluated after the phase
advance; on an event phi = 0 for this sample's outputs.

Waveforms (amplitude 5 V; 'bipolar' +-5 V, 'unipolar' 0..10 V, the
original's default is unipolar), with r(.) = round-half-even:
    sine     bipolar  sin(2 pi phi)
             unipolar sin(2 pi (phi - 1/4)) + 1       (starts at 0 V)
    triangle bipolar  4|q - r(q)| - 1 with q = phi + 1/4
             unipolar 4|phi - r(phi)| - 1 + 1
    saw      bipolar  2(phi - r(phi))
             unipolar 2(q - r(q)) + 1 with q = phi - 1/2
    square   +1 if phi < pw else -1  (+1 offset when unipolar), pw in [0.01, 0.99]
Invert multiplies the bipolar shape by -1 before the offset.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from .common import SchmittTrigger, Signal, block_len, check_sample_rate, clamp


class LFO:
    def __init__(self, sample_rate: float = 48000.0) -> None:
        self.fs = check_sample_rate(sample_rate)
        self.reset()

    def reset(self) -> None:
        self.phase = 0.0
        self.reset_trig = SchmittTrigger(0.1, 2.0)

    def process(self, n: int, freq_p: float = 1.0, fm: Signal = None, fm_amount: float = 0.0,
                reset: Signal = None, pw: float = 0.5, unipolar: bool = True, invert: bool = False) -> Dict[str, List[float]]:
        if fm is not None or reset is not None:
            if block_len(fm, reset) != n:
                raise ValueError("block length mismatch")
        pw = clamp(pw, 0.01, 0.99)
        s = -1.0 if invert else 1.0
        off = 1.0 if unipolar else 0.0
        out: Dict[str, List[float]] = {k: [] for k in ("sin", "tri", "saw", "sqr")}
        for i in range(n):
            pitch = freq_p + (0.0 if fm is None else fm[i] * fm_amount)
            f = 2.0 ** pitch
            self.phase += min(f / self.fs, 0.5)
            self.phase -= math.trunc(self.phase)
            if self.reset_trig.process(0.0 if reset is None else reset[i]):
                self.phase = 0.0
            p = self.phase
            ps = p - 0.25 if unipolar else p
            out["sin"].append(5.0 * (s * math.sin(2.0 * math.pi * ps) + off))
            pt = p if unipolar else p + 0.25
            out["tri"].append(5.0 * (s * (4.0 * abs(pt - round(pt)) - 1.0) + off))
            pw_ = p - 0.5 if unipolar else p
            out["saw"].append(5.0 * (s * (2.0 * (pw_ - round(pw_))) + off))
            out["sqr"].append(5.0 * (s * (1.0 if p < pw else -1.0) + off))
        return out
