# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Attenuverter reference model (8vert-style bank, mono).

Model (REPORT.md section 2.1):
    y[n] = g * x_eff[n],  g in [-1, 1] (knob, linear)
where the effective input of row i is
    * its own signal if patched,
    * otherwise the effective input of the nearest patched row above it,
    * otherwise a constant normal voltage (10 V), so the knob acts as a
      +-10 V DC source.

The gain is a plain parameter: no smoothing, no clipping. Output is unbounded
(|y| <= |x|). Polyphony is not modelled.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .common import Signal, block_len, clamp, const, require_finite

NORMAL_VOLTAGE = 10.0
GAIN_MIN, GAIN_MAX = -1.0, 1.0


def attenuvert(x: Sequence[float], gain: float) -> List[float]:
    """Scalar attenuverter: multiply a block by a gain clamped to [-1, 1]."""
    require_finite(x, "x")
    g = clamp(float(gain), GAIN_MIN, GAIN_MAX)
    return [g * v for v in x]


def attenuverter_bank(inputs: Sequence[Signal], gains: Sequence[float], n: Optional[int] = None) -> List[List[float]]:
    """Process a bank of rows with downward normalling.

    ``inputs``: one entry per row, a sample list or ``None`` (unpatched).
    ``gains``: one knob value per row; clamped to [-1, 1].
    ``n``: block length, required only when no row is patched.
    Returns one output block per row.
    """
    if len(inputs) != len(gains):
        raise ValueError("inputs and gains must have the same number of rows")
    if n is None:
        n = block_len(*inputs)
    current: List[float] = const(NORMAL_VOLTAGE, n)
    outputs: List[List[float]] = []
    for row, (sig, gain) in enumerate(zip(inputs, gains)):
        if sig is not None:
            if len(sig) != n:
                raise ValueError(f"row {row} length {len(sig)} != {n}")
            require_finite(sig, f"inputs[{row}]")
            current = list(sig)
        outputs.append(attenuvert(current, gain))
    return outputs


def describe() -> Dict[str, str]:
    return {"model": "attenuverter", "law": "linear signed", "normal": "10 V, chained downward"}
