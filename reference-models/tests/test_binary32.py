# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Binary32 effect checks (fast cases). Long runs: tools/binary32_effects.py."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest

from vcvref.binary32 import (euler_stall, legato_onset_samples, phase_step_error, predicted_stall_gap,
                             slew_step_error)


class Binary32Test(unittest.TestCase):
    def test_legato_onset(self):
        # 1 ms at 48 kHz is nominally 48 samples; binary32 accumulation of 1/48000 needs 49.
        self.assertEqual(legato_onset_samples(48000.0), 49)
        self.assertEqual(legato_onset_samples(1024.0), 2)   # dyadic case, exact

    def test_slew_step_quantisation(self):
        # 10 s/V (0.1 V/s) at 48 kHz: step 2.08e-6 V; ulp(9.5 V) = 9.5e-7 V -> step rounds to 2 ulp.
        err = slew_step_error(9.5, 0.1, 48000.0)
        self.assertAlmostEqual(err, 2 * 2.0 ** -20 / (0.1 / 48000.0) - 1.0, delta=1e-6)
        self.assertLess(err, -0.08)
        self.assertLess(abs(slew_step_error(0.3, 0.1, 48000.0)), 0.002)

    def test_decay_stall_gap(self):
        # tau = 1 s at 48 kHz toward S = 0.5: stall when |S - e| * lam * dt < ulp(e)/2.
        e, n = euler_stall(1.0, 0.5, 1.0, 48000.0)
        gap = e - 0.5
        pred = predicted_stall_gap(0.5, 1.0, 48000.0)
        self.assertGreater(n, 0)
        self.assertGreater(gap, 0.9 * pred)
        self.assertLessEqual(gap, 1.01 * pred)

    def test_slow_lfo_phase_step(self):
        # 2**-8 Hz at 48 kHz: increment 1.37 ulp at phase 0.75 rounds to 1 ulp (-26.8 %).
        err = phase_step_error(0.75, 2.0 ** -8, 48000.0)
        self.assertAlmostEqual(err, -0.268, delta=0.01)


if __name__ == "__main__":
    unittest.main()
