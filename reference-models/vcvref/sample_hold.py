# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Sample-and-hold reference models (REPORT.md section 2.8).

``ProcessSH`` (mono): gate-driven sample & hold family with shared slew.
  Gate detector with hysteresis: goes high when g >= 2 V (or button), low
  when g <= 0.1 V (and button released). On the rising edge:
      sample2 <- sample1, sample1 <- x, hold <- x
  On the falling edge: hold <- x.
  Outputs per sample (d = slew step, see slew.py):
      sh1   = slew(sample1),  sh2 = slew(sample2)       (separate slew states)
      th    = hold if gate high else x                  (track & hold)
      ht    = x if gate high else hold                  (hold & track)
      slew  = x while gate high (state jumps), else slewed toward x
      glide = slewed toward x only while the gate has been high for more
              than 1 ms (legato), otherwise jumps to x
  The 1 ms timer accumulates the sample period in binary32, like the
  reference implementation, so the legato onset sample is reproduced.

``SHASR``: eight-stage shift register / sample & hold bank.
  Per-row Schmitt trigger (low 0.1 V, high 1 V); an unpatched trigger input
  reuses the trigger event of the row above (all rows share one clock if only
  row 1 is patched). On a trigger event row i takes its own input if patched,
  else the value row i-1 held *before* this sample (row 0 normal: 0 V; the
  random source of the original is not modelled). Clear zeroes all rows after
  sampling in the same sample.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from .common import SchmittTrigger, Signal, block_len, check_sample_rate, require_finite, to_f32
from .slew import SlewLimiter, slew_rate

GATE_HIGH = 2.0
GATE_LOW = 0.1
LEGATO_DELAY_S = 1e-3


class ProcessSH:
    def __init__(self, sample_rate: float = 48000.0) -> None:
        self.fs = check_sample_rate(sample_rate)
        self.reset()

    def reset(self) -> None:
        self.state = False
        self.on_time = 0.0
        self.sample1 = 0.0
        self.sample2 = 0.0
        self.hold = 0.0
        self.f_sh1 = SlewLimiter(self.fs)
        self.f_sh2 = SlewLimiter(self.fs)
        self.f_slew = SlewLimiter(self.fs)
        self.f_glide = SlewLimiter(self.fs)

    def process(self, x: Sequence[float], gate: Signal = None, slew_p: float = -math.inf,
                slew_cv: Signal = None, button: Optional[Sequence[bool]] = None) -> Dict[str, List[float]]:
        """``x`` must be patched. ``slew_p`` is the knob (log2 s/V); -inf or the minimum means no slew."""
        n = block_len(x, gate, slew_cv)
        require_finite(x, "x")
        dt32 = to_f32(1.0 / self.fs)
        legato32 = to_f32(LEGATO_DELAY_S)
        out: Dict[str, List[float]] = {k: [] for k in ("sh1", "sh2", "th", "ht", "slew", "glide")}
        for i in range(n):
            xi = x[i]
            g = 0.0 if gate is None else gate[i]
            b = bool(button[i]) if button is not None else False
            rate = slew_rate(slew_p, 0.0 if slew_cv is None else slew_cv[i])
            d = rate / self.fs
            if not self.state:
                if g >= GATE_HIGH or b:
                    self.state = True
                    self.on_time = 0.0
                    self.hold = xi
                    self.sample2 = self.sample1
                    self.sample1 = xi
            elif g <= GATE_LOW and not b:
                self.state = False
                self.hold = xi
            th = self.hold if self.state else xi
            ht = xi if self.state else self.hold
            if self.state:
                self.f_slew.jump(xi)
                self.on_time = to_f32(self.on_time + dt32)
            else:
                self.f_slew.step(xi, d)
            if self.state and self.on_time > legato32:
                self.f_glide.step(xi, d)
            else:
                self.f_glide.jump(xi)
            out["sh1"].append(self.f_sh1.step(self.sample1, d))
            out["sh2"].append(self.f_sh2.step(self.sample2, d))
            out["th"].append(th)
            out["ht"].append(ht)
            out["slew"].append(self.f_slew.y)
            out["glide"].append(self.f_glide.y)
        return out


class SHASR:
    STAGES = 8
    TRIG_LOW = 0.1
    TRIG_HIGH = 1.0

    def __init__(self) -> None:
        self.triggers = [SchmittTrigger(self.TRIG_LOW, self.TRIG_HIGH) for _ in range(self.STAGES)]
        self.values = [0.0] * self.STAGES

    def reset(self) -> None:
        for t in self.triggers:
            t.reset()
        self.values = [0.0] * self.STAGES

    def process(self, inputs: Sequence[Signal], trigs: Sequence[Signal], push: Optional[Sequence[bool]] = None,
                clear: Optional[Sequence[bool]] = None, n: Optional[int] = None) -> List[List[float]]:
        """``push``/``clear`` are per-sample button *events* (already edge-detected)."""
        if len(inputs) != self.STAGES or len(trigs) != self.STAGES:
            raise ValueError("SHASR has eight rows")
        if n is None:
            n = block_len(*inputs, *trigs)
        outs: List[List[float]] = [[] for _ in range(self.STAGES)]
        for i in range(n):
            last_trig = False
            last_value = 0.0
            p = bool(push[i]) if push is not None else False
            c = bool(clear[i]) if clear is not None else False
            for k in range(self.STAGES):
                if trigs[k] is not None:
                    last_trig = self.triggers[k].process(trigs[k][i])
                if k == 0 and p:
                    last_trig = True
                normal = 0.0
                if last_trig and k > 0:
                    normal = last_value
                last_value = self.values[k]
                if last_trig:
                    self.values[k] = inputs[k][i] if inputs[k] is not None else normal
                if c:
                    self.values[k] = 0.0
                outs[k].append(self.values[k])
        return outs
