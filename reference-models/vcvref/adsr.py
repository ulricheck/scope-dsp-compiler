# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""ADSR envelope reference model (REPORT.md section 2.5).

One-pole ("RC") segments, forward-Euler update per sample:
    e[n] = e[n-1] + (target - e[n-1]) * lam * dt,   output = 10 V * e
    attack : target 1.2, ends when e >= 1 (overshoot target makes the
             attack finite: t_att ~= tau_a * ln 6)
    decay  : target S (sustain in [0, 1]) while the gate is high
    release: target 0 while the gate is low
Time constants from knobs k in [0, 1] (plus CV/10 * attenuator, clamped):
    tau(k) = 1 ms * 10000**k   (1 ms .. 10 s), lam = 1 / tau
Gate: high when g >= 1 V (no hysteresis). A rising gate, or a retrigger
Schmitt event (low 0 V, high 1 V) while the gate is high, starts attack.

Control-rate schedule (reproduced deliberately): the time constants and
sustain level are recomputed every 16th sample (on sample indices
15, 31, 47, ... counted from reset), and all of them are 0 before the first
recomputation. The envelope is therefore frozen for the first 15 samples
after reset, and CV is sampled at 1/16 of the audio rate.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence

from .common import SchmittTrigger, Signal, block_len, check_sample_rate, clamp

MIN_TIME = 1e-3
MAX_TIME = 10.0
LAMBDA_BASE = MAX_TIME / MIN_TIME
ATTACK_TARGET = 1.2
GATE_THRESHOLD = 1.0
CV_DIVISION = 16


def tau(k: float) -> float:
    """Segment time constant in seconds for a normalised knob value k (clamped to [0, 1])."""
    return MIN_TIME * LAMBDA_BASE ** clamp(k, 0.0, 1.0)


def knob_for_tau(t: float) -> float:
    return math.log(t / MIN_TIME) / math.log(LAMBDA_BASE)


class ADSR:
    def __init__(self, sample_rate: float = 48000.0, attack: float = 0.5, decay: float = 0.5,
                 sustain: float = 0.5, release: float = 0.5, cv_amounts: Sequence[float] = (0.0, 0.0, 0.0, 0.0)) -> None:
        self.fs = check_sample_rate(sample_rate)
        self.dt = 1.0 / self.fs
        self.knobs = [float(attack), float(decay), float(sustain), float(release)]
        self.cv_amounts = [float(a) for a in cv_amounts]
        if len(self.cv_amounts) != 4:
            raise ValueError("cv_amounts needs four values (A, D, S, R)")
        self.reset()

    def reset(self) -> None:
        self.env = 0.0
        self.gate = False
        self.attacking = False
        self.retrig = SchmittTrigger(0.0, 1.0)
        self.clock = 0
        self.lam_a = self.lam_d = self.lam_r = 0.0
        self.sus = 0.0

    def _recompute(self, cv: Sequence[float]) -> None:
        a, d, s, r = (clamp(self.knobs[j] + cv[j] / 10.0 * self.cv_amounts[j], 0.0, 1.0) for j in range(4))
        self.lam_a = 1.0 / tau(a)
        self.lam_d = 1.0 / tau(d)
        self.lam_r = 1.0 / tau(r)
        self.sus = s

    def process(self, gate: Signal, retrig: Signal = None, cv: Optional[Sequence[Signal]] = None,
                push: Optional[Sequence[bool]] = None, n: Optional[int] = None) -> List[float]:
        """Return the envelope in volts. ``cv`` is [A, D, S, R] blocks or None entries."""
        cvs: List[Signal] = list(cv) if cv is not None else [None] * 4
        if n is None:
            n = block_len(gate, retrig, *cvs)
        out = []
        for i in range(n):
            self.clock += 1
            if self.clock >= CV_DIVISION:
                self.clock = 0
                self._recompute([0.0 if c is None else c[i] for c in cvs])
            old_gate = self.gate
            g = 0.0 if gate is None else gate[i]
            self.gate = (push is not None and bool(push[i])) or g >= GATE_THRESHOLD
            if self.gate and not old_gate:
                self.attacking = True
            if self.retrig.process(0.0 if retrig is None else retrig[i]):
                self.attacking = True
            self.attacking = self.attacking and self.gate
            if self.attacking:
                target, lam = ATTACK_TARGET, self.lam_a
            elif self.gate:
                target, lam = self.sus, self.lam_d
            else:
                target, lam = 0.0, self.lam_r
            self.env += (target - self.env) * lam * self.dt
            if self.env >= 1.0:
                self.attacking = False
            out.append(10.0 * self.env)
        return out
