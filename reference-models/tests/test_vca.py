# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for the VCA laws (hand-derived)."""
import math
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.vca import gain_db, vca1, vca1_gain, vca2, vca2_exp_curve, vcmixer_strip, vcmixer_strip_gain


class VCA1Test(unittest.TestCase):
    def test_linear_law(self):
        self.assertEqual(vca1([4.0, 4.0, 4.0, 4.0], [0.0, 5.0, 10.0, 2.5]), [0.0, 2.0, 4.0, 1.0])

    def test_cv_clamped_to_0_10V(self):
        self.assertEqual(vca1([4.0, 4.0], [12.0, -3.0]), [4.0, 0.0])

    def test_unpatched_cv_uses_level(self):
        self.assertEqual(vca1([4.0, -2.0], None, level=0.75), [3.0, -1.5])

    def test_level_times_cv(self):
        self.assertEqual(vca1([8.0], [5.0], level=0.5), [2.0])

    def test_exponential_is_quartic(self):
        self.assertEqual(vca1_gain(1.0, 5.0, "exponential"), 0.0625)
        self.assertEqual(vca1([8.0, 8.0], [5.0, 10.0], response="exponential"), [0.5, 8.0])

    def test_linear_half_cv_is_minus_6dB(self):
        self.assertAlmostEqual(gain_db(vca1_gain(1.0, 5.0)), -6.020599913279624, places=12)
        self.assertEqual(gain_db(0.0), -math.inf)

    def test_bad_response(self):
        with self.assertRaises(ValueError):
            vca1_gain(1.0, 1.0, "log")


class VCA2Test(unittest.TestCase):
    def test_exp_curve_endpoints_and_midpoint(self):
        self.assertEqual(vca2_exp_curve(0.0), 0.0)
        self.assertEqual(vca2_exp_curve(1.0), 1.0)
        # (50**0.5 - 1) / 49 = (5*sqrt(2) - 1) / 49
        self.assertAlmostEqual(vca2_exp_curve(0.5), (5.0 * math.sqrt(2.0) - 1.0) / 49.0, places=15)

    def test_combined(self):
        out = vca2([4.0, 4.0], cv_lin=[5.0, 5.0], cv_exp=[10.0, 0.0], level=0.5)
        self.assertEqual(out, [1.0, 0.0])
        self.assertEqual(vca2([4.0], level=1.0), [4.0])


class VCMixerStripTest(unittest.TestCase):
    def test_fader_square_law_up_to_plus_6dB(self):
        self.assertAlmostEqual(vcmixer_strip_gain(math.sqrt(2.0), None), 2.0, places=15)
        self.assertEqual(vcmixer_strip_gain(0.5, None), 0.25)
        self.assertEqual(vcmixer_strip_gain(1.0, None), 1.0)

    def test_cv_not_clamped_above_10V(self):
        self.assertEqual(vcmixer_strip_gain(1.0, 20.0), 2.0)
        self.assertEqual(vcmixer_strip_gain(1.0, -5.0), 0.0)

    def test_exponential_cv(self):
        self.assertEqual(vcmixer_strip([8.0], [5.0], exponential=True), [0.5])


if __name__ == "__main__":
    unittest.main()
