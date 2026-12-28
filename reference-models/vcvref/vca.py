# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""VCA reference models (REPORT.md section 2.2).

Three control laws are modelled, all memoryless, per sample:

``vca1``      single VCA with a level knob L in [0, 1] and a CV input.
              u = clamp(cv / 10 V, 0, 1)
              linear response:       G = L * u
              exponential response:  G = L * u**4   (a quartic curve)
              unpatched CV:          G = L
``vca2``      legacy dual VCA channel: level knob, linear CV and
              exponential CV, all multiplied:
              G = L * clamp(cv_lin/10, 0, 1) * (B**clamp(cv_exp/10, 0, 1) - 1) / (B - 1),
              with B = 50; unpatched CV terms are 1.
``vcmixer_strip``  channel strip of a four-channel VCA mixer:
              G = F**2 * w(cv),  F in [0, sqrt 2]  (fader, so G <= 2 = +6 dB)
              w(cv) = max(0, cv/10) (no upper clamp), optionally w**4;
              unpatched CV: w = 1.

Output y[n] = G[n] * x[n]. No smoothing, no output clipping.
"""

from __future__ import annotations

import math
from typing import List, Sequence

from .common import Signal, block_len, clamp, require_finite

EXP_BASE_VCA2 = 50.0
FADER_MAX = math.sqrt(2.0)


def cv_unit(cv: float) -> float:
    """Map a 0..10 V CV to [0, 1] with clamping."""
    return clamp(cv / 10.0, 0.0, 1.0)


def vca1_gain(level: float, cv: float | None, response: str = "linear") -> float:
    level = clamp(float(level), 0.0, 1.0)
    if cv is None:
        return level
    u = cv_unit(cv)
    if response == "linear":
        return level * u
    if response == "exponential":
        return level * u ** 4
    raise ValueError("response must be 'linear' or 'exponential'")


def vca2_exp_curve(u: float, base: float = EXP_BASE_VCA2) -> float:
    """Normalised exponential curve (base**u - 1)/(base - 1); 0 at u=0 and 1 at u=1."""
    return (base ** u - 1.0) / (base - 1.0)


def vca2_gain(level: float, cv_lin: float | None, cv_exp: float | None) -> float:
    g = clamp(float(level), 0.0, 1.0)
    if cv_lin is not None:
        g *= cv_unit(cv_lin)
    if cv_exp is not None:
        g *= vca2_exp_curve(cv_unit(cv_exp))
    return g


def vcmixer_strip_gain(fader: float, cv: float | None, exponential: bool = False) -> float:
    f = clamp(float(fader), 0.0, FADER_MAX)
    g = f * f
    if cv is not None:
        w = max(0.0, cv / 10.0)
        if exponential:
            w = (w * w) * (w * w)
        g *= w
    return g


def _apply(x: Sequence[float], gains: Sequence[float]) -> List[float]:
    return [g * v for v, g in zip(x, gains)]


def vca1(x: Sequence[float], cv: Signal, level: float = 1.0, response: str = "linear") -> List[float]:
    """Block VCA (VCA-1 law). ``cv`` is a block or None (unpatched)."""
    n = block_len(x, cv)
    require_finite(x, "x")
    gains = [vca1_gain(level, None if cv is None else cv[i], response) for i in range(n)]
    return _apply(x, gains)


def vca2(x: Sequence[float], cv_lin: Signal = None, cv_exp: Signal = None, level: float = 1.0) -> List[float]:
    """Block VCA (legacy VCA-2 channel law)."""
    n = block_len(x, cv_lin, cv_exp)
    require_finite(x, "x")
    gains = [vca2_gain(level, None if cv_lin is None else cv_lin[i], None if cv_exp is None else cv_exp[i]) for i in range(n)]
    return _apply(x, gains)


def vcmixer_strip(x: Sequence[float], cv: Signal = None, fader: float = 1.0, exponential: bool = False) -> List[float]:
    n = block_len(x, cv)
    require_finite(x, "x")
    gains = [vcmixer_strip_gain(fader, None if cv is None else cv[i], exponential) for i in range(n)]
    return _apply(x, gains)


def gain_db(g: float) -> float:
    """Gain in dB; -inf for zero."""
    return -math.inf if g <= 0.0 else 20.0 * math.log10(g)
