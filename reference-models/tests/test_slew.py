# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for the linear slew limiter. fs = 1024 Hz and 1 V/s give a dyadic step 2**-10, so ramps are exact."""
import math
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.slew import P_MIN, SlewLimiter, knob_for_time_per_volt, slew_rate


class SlewTest(unittest.TestCase):
    def test_rate_law(self):
        self.assertEqual(slew_rate(0.0), 1.0)            # 1 s/V
        self.assertEqual(slew_rate(0.0, 1.0), 0.5)       # +1 V CV doubles the time
        self.assertEqual(slew_rate(-3.0), 8.0)
        self.assertEqual(slew_rate(P_MIN), math.inf)     # hard-left = no slew
        self.assertEqual(slew_rate(-math.inf), math.inf)
        self.assertAlmostEqual(knob_for_time_per_volt(0.5), -1.0, places=15)

    def test_exact_rise_ramp(self):
        s = SlewLimiter(1024.0)
        out = s.process([1.0] * 1030, p=0.0)
        for n in range(1023):
            self.assertEqual(out[n], (n + 1) / 1024.0)
        self.assertEqual(out[1023:], [1.0] * 7)

    def test_symmetric_fall(self):
        s = SlewLimiter(1024.0, initial=1.0)
        out = s.process([0.0] * 4, p=0.0)
        self.assertEqual(out, [1 - 1 / 1024, 1 - 2 / 1024, 1 - 3 / 1024, 1 - 4 / 1024])

    def test_small_step_lands_exactly(self):
        s = SlewLimiter(1024.0)
        self.assertEqual(s.process([2 ** -12], p=0.0), [2 ** -12])

    def test_cv_slows(self):
        s = SlewLimiter(1024.0)
        self.assertEqual(s.process([1.0, 1.0], p=0.0, cv=[1.0, 1.0]), [1 / 2048, 2 / 2048])

    def test_passthrough(self):
        s = SlewLimiter(48000.0)
        self.assertEqual(s.process([3.0, -7.5, 0.1], p=P_MIN), [3.0, -7.5, 0.1])


if __name__ == "__main__":
    unittest.main()
