# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Mixer reference models (REPORT.md section 2.3).

``mix6``: six-input summing mixer with a master level L in [0, 1]:
    y = s * L * sum_i x_i,   s = -1 if invert else +1
    average mode divides by max(1, number of patched inputs).
    Unpatched inputs contribute 0 V. No clipping, no headroom limit.

``vcmixer``: four VCA strips (see vca.vcmixer_strip_gain) summed, then
    mix level M in [0, 2] (linear) and optional mix CV with the same
    w(cv) law as the strips. A strip with an unpatched signal contributes 0.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .common import Signal, block_len, clamp, require_finite
from .vca import vcmixer_strip_gain


def mix6(inputs: Sequence[Signal], level: float = 1.0, invert: bool = False, average: bool = False,
         n: Optional[int] = None) -> List[float]:
    if len(inputs) != 6:
        raise ValueError("mix6 takes exactly six input slots")
    if n is None:
        n = block_len(*inputs)
    connected = [s for s in inputs if s is not None]
    for k, s in enumerate(connected):
        if len(s) != n:
            raise ValueError("input length mismatch")
        require_finite(s, f"inputs[{k}]")
    gain = clamp(float(level), 0.0, 1.0)
    if invert:
        gain = -gain
    if average:
        gain /= max(1, len(connected))
    out = []
    for i in range(n):
        acc = 0.0
        for s in connected:
            acc += s[i]
        out.append(acc * gain)
    return out


def vcmixer(channels: Sequence[Signal], cvs: Sequence[Signal], faders: Sequence[float],
            mix_level: float = 1.0, mix_cv: Signal = None, ch_exp: bool = False, mix_exp: bool = False,
            n: Optional[int] = None) -> Dict[str, List[List[float]] | List[float]]:
    """Return {'strips': [4 blocks], 'mix': block}."""
    if not (len(channels) == len(cvs) == len(faders) == 4):
        raise ValueError("vcmixer has four strips")
    if n is None:
        n = block_len(*channels, *cvs, mix_cv)
    m = clamp(float(mix_level), 0.0, 2.0)
    strips: List[List[float]] = []
    for k in range(4):
        x, cv = channels[k], cvs[k]
        if x is None:
            strips.append([0.0] * n)
            continue
        require_finite(x, f"channels[{k}]")
        strips.append([vcmixer_strip_gain(faders[k], None if cv is None else cv[i], ch_exp) * x[i] for i in range(n)])
    mix = []
    for i in range(n):
        s = strips[0][i] + strips[1][i] + strips[2][i] + strips[3][i]
        s *= m
        if mix_cv is not None:
            w = max(0.0, mix_cv[i] / 10.0)
            if mix_exp:
                w = (w * w) * (w * w)
            s *= w
        mix.append(s)
    return {"strips": strips, "mix": mix}
