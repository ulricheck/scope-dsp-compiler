# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Linear slew limiter reference model (REPORT.md section 2.9).

Rate law of the 'Process' module family:
    knob p = log2(T) with T the time per volt in s/V, p in [log2 1e-3, log2 10];
    with slew CV c (volts, 1 V per octave of time):
        rate R = 2**-(p + c)   [V/s]
    the hard-left knob position p <= log2(1e-3) means 'no slew' (R = inf),
    regardless of CV.
Per-sample update with step d = R / fs:
    y[n] = y[n-1] + clamp(x[n] - y[n-1], -d, d)
Initial state y[-1] = 0 V. Rise and fall rates are identical.
"""

from __future__ import annotations

import math
from typing import List, Sequence

from .common import Signal, block_len, check_sample_rate, clamp, require_finite

P_MIN = math.log2(1e-3)
P_MAX = math.log2(10.0)


def slew_rate(p: float, cv: float = 0.0) -> float:
    """Return the slew rate in V/s for knob value ``p`` (log2 s/V) and CV ``cv`` (V)."""
    if p <= P_MIN:
        return math.inf
    p = min(p, P_MAX)
    return 2.0 ** (-(p + cv))


def knob_for_time_per_volt(seconds_per_volt: float) -> float:
    """Inverse mapping: knob value giving T s/V (for test construction)."""
    return math.log2(seconds_per_volt)


class SlewLimiter:
    def __init__(self, sample_rate: float = 48000.0, initial: float = 0.0) -> None:
        self.fs = check_sample_rate(sample_rate)
        self.y = float(initial)

    def reset(self, value: float = 0.0) -> None:
        self.y = float(value)

    def step(self, x: float, delta: float) -> float:
        """Advance one sample with maximum step ``delta`` (V); delta=inf passes x through."""
        if math.isinf(delta):
            self.y = x
        else:
            self.y += clamp(x - self.y, -delta, delta)
        return self.y

    def jump(self, x: float) -> float:
        self.y = x
        return self.y

    def process(self, x: Sequence[float], p: float, cv: Signal = None) -> List[float]:
        n = block_len(x, cv)
        require_finite(x, "x")
        out = []
        for i in range(n):
            r = slew_rate(p, 0.0 if cv is None else cv[i])
            out.append(self.step(x[i], r / self.fs))
        return out
