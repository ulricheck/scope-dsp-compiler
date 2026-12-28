# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Shared helpers for the SHARC Lab VCV reference models.

Independent reimplementation written from the mathematical descriptions in
research/vcv/REPORT.md. No VCV source code is copied here.

Conventions (Rack voltage domain, see REPORT.md section 1):
  * audio  +-5 V nominal, CV 0..10 V unipolar or +-5 V bipolar,
  * gates/triggers 0 V / 10 V,
  * an unpatched input is represented by ``None``.

All models compute in Python float (IEEE binary64). ``to_f32`` rounds to
binary32 for comparison with float32 implementations (Rack, SHARC 32-bit
storage). Models are deterministic: no randomness, no wall clock.
"""

from __future__ import annotations

import math
import struct
from typing import Iterable, List, Optional, Sequence

Signal = Optional[Sequence[float]]


def to_f32(x: float) -> float:
    """Round a binary64 value to the nearest binary32 value (round-to-nearest-even)."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


def f32_bits(x: float) -> str:
    """Return the binary32 bit pattern of ``x`` as eight lowercase hex digits."""
    return struct.pack(">f", x).hex()


def clamp(x: float, lo: float, hi: float) -> float:
    """Clamp ``x`` to [lo, hi]. Assumes lo <= hi."""
    return lo if x < lo else hi if x > hi else x


def block_len(*signals: Signal) -> int:
    """Return the common length of all connected signals; raise on mismatch or if none connected."""
    lengths = {len(s) for s in signals if s is not None}
    if not lengths:
        raise ValueError("at least one connected signal is required to infer the block length")
    if len(lengths) != 1:
        raise ValueError(f"signal length mismatch: {sorted(lengths)}")
    return lengths.pop()


def const(value: float, n: int) -> List[float]:
    """Return a constant block of ``n`` samples."""
    return [float(value)] * n


def require_finite(values: Iterable[float], name: str) -> None:
    """Reject NaN/Inf inputs: the models document behaviour only for finite voltages."""
    for i, v in enumerate(values):
        if not math.isfinite(v):
            raise ValueError(f"{name}[{i}] is not finite")


def check_sample_rate(sample_rate: float) -> float:
    if not (isinstance(sample_rate, (int, float)) and math.isfinite(sample_rate) and sample_rate > 0):
        raise ValueError("sample_rate must be a positive finite number")
    return float(sample_rate)


class SchmittTrigger:
    """Edge detector with hysteresis, matching the scalar Rack semantics described in REPORT.md 1.4.

    States: LOW, HIGH, UNKNOWN (initial). A rising event is reported only on a
    LOW -> HIGH transition (input >= high). From UNKNOWN the trigger settles to
    HIGH or LOW silently, so an input that is already high at start does not
    fire.
    """

    LOW, HIGH, UNKNOWN = 0, 1, 2

    def __init__(self, low: float = 0.0, high: float = 1.0) -> None:
        if not low < high:
            raise ValueError("low threshold must be below high threshold")
        self.low = float(low)
        self.high = float(high)
        self.state = self.UNKNOWN

    def reset(self) -> None:
        self.state = self.UNKNOWN

    def process(self, x: float) -> bool:
        if x >= self.high:
            fired = self.state == self.LOW
            self.state = self.HIGH
            return fired
        if x <= self.low:
            self.state = self.LOW
        return False

    def is_high(self) -> bool:
        return self.state == self.HIGH
