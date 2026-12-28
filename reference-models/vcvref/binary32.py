# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Binary32 emulation of selected recurrences (REPORT.md sections 2.4, 2.5, 2.9).

Every arithmetic result is rounded to IEEE binary32 (round-to-nearest-even),
operation by operation, in the order written in the REPORT equations. This
shows what a strict float32 implementation (e.g. SHARC 32-bit float with
RND32, or Rack without compiler reassociation) does; it is *not* a capture of
Rack itself, which is compiled with -funsafe-math-optimizations.
"""

from __future__ import annotations

import math
from typing import Tuple

from .common import to_f32 as f


def legato_onset_samples(sample_rate: float, delay_s: float = 1e-3) -> int:
    """Number of high-gate samples until the binary32 on-time accumulator exceeds ``delay_s``."""
    dt = f(1.0 / sample_rate)
    th = f(delay_s)
    t = 0.0
    k = 0
    while True:
        t = f(t + dt)
        k += 1
        if t > th:
            return k


def slew_step_error(level: float, rate_v_per_s: float, sample_rate: float) -> float:
    """Relative error of one binary32 slew step taken at output ``level`` volts."""
    step = f(f(rate_v_per_s) * f(1.0 / sample_rate))
    y = f(level)
    return (f(y + step) - y) / step - 1.0


def slew_ramp_samples(target: float, rate_v_per_s: float, sample_rate: float, limit: int = 10 ** 8) -> int:
    """Samples a binary32 linear slew needs to go from 0 V to ``target`` volts."""
    step = f(f(rate_v_per_s) * f(1.0 / sample_rate))
    y, n = 0.0, 0
    while y < target and n < limit:
        y = f(y + min(step, f(target - y)))
        n += 1
    return n


def euler_stall(start: float, target: float, tau_s: float, sample_rate: float, limit: int = 10 ** 8) -> Tuple[float, int]:
    """Run e <- e + ((T - e) * lam) * dt in binary32 until e stops changing.

    Returns (final e, number of updates). For T = 0 the update is relative to e
    and does not stall before underflow; for T != 0 it stalls once
    |T - e| * lam * dt < ulp(e) / 2.
    """
    lam = f(1.0 / tau_s)
    dt = f(1.0 / sample_rate)
    e, tgt, n = f(start), f(target), 0
    while n < limit:
        e2 = f(e + f(f(f(tgt - e) * lam) * dt))
        if e2 == e:
            break
        e, n = e2, n + 1
    return e, n


def predicted_stall_gap(level: float, tau_s: float, sample_rate: float) -> float:
    """Analytic estimate of the stall distance: ulp(level) / (2 * lam * dt)."""
    m, ex = math.frexp(level)
    ulp = 2.0 ** (ex - 24)
    return ulp / (2.0 * (1.0 / tau_s) / sample_rate)


def phase_step_error(phase: float, freq_hz: float, sample_rate: float) -> float:
    """Relative error of one binary32 phase increment taken at ``phase`` (cycles)."""
    dp = f(f(freq_hz) * f(1.0 / sample_rate))
    p = f(phase)
    return (f(p + dp) - p) / dp - 1.0


def phase_after(seconds: float, freq_hz: float, sample_rate: float) -> Tuple[float, int]:
    """Binary32 phase accumulator with wrap; returns (phase, wraps) after ``seconds``."""
    dp = f(f(freq_hz) * f(1.0 / sample_rate))
    p, wraps = 0.0, 0
    for _ in range(int(round(seconds * sample_rate))):
        p = f(p + dp)
        if p >= 1.0:
            p = f(p - math.trunc(p))
            wraps += 1
    return p, wraps
