# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for the LFO model. fs = 1024 Hz, f = 1 Hz -> phase step 2**-10 (exact)."""
import math
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.lfo import LFO

FS = 1024.0


class LFOTest(unittest.TestCase):
    def test_phase_advances_before_output(self):
        o = LFO(FS).process(1024, freq_p=0.0, unipolar=False)
        # sample n has phase (n+1)/1024
        self.assertAlmostEqual(o["sin"][255], 5.0, places=12)          # phase 1/4
        self.assertAlmostEqual(o["sin"][511], 0.0, places=12)          # phase 1/2
        self.assertEqual(o["saw"][255], 2.5)                           # 2*(1/4)*5
        self.assertEqual(o["tri"][1023], 0.0)                          # phase wrapped to 0
        self.assertEqual(o["tri"][255], 5.0)
        self.assertEqual(o["sqr"][510], 5.0)
        self.assertEqual(o["sqr"][511], -5.0)                          # phase 0.5 is not < pw

    def test_unipolar_defaults(self):
        o = LFO(FS).process(1024, freq_p=0.0)
        self.assertAlmostEqual(o["sin"][1023], 0.0, places=12)         # starts at 0 V
        self.assertAlmostEqual(o["sin"][511], 10.0, places=12)
        self.assertEqual(o["tri"][1023], 0.0)
        self.assertEqual(o["tri"][511], 10.0)
        # unipolar saw at phase 0: q = -1/2 and round-half-even(-1/2) = 0 -> 0 V (ramp 0 -> 10 V);
        # a round-half-away implementation would give 10 V on this one sample.
        self.assertEqual(o["saw"][1023], 0.0)
        self.assertEqual(o["saw"][511], 5.0)
        self.assertEqual(o["sqr"][0], 10.0)

    def test_invert(self):
        o = LFO(FS).process(256, freq_p=0.0, unipolar=False, invert=True)
        self.assertAlmostEqual(o["sin"][255], -5.0, places=12)

    def test_phase_step_limit(self):
        lfo = LFO(FS)
        lfo.process(1, freq_p=10.0)     # 1024 Hz -> step clamped to 0.5
        self.assertEqual(lfo.phase, 0.5)

    def test_fm_one_volt_per_octave(self):
        lfo = LFO(FS)
        lfo.process(4, freq_p=0.0, fm=[1.0] * 4, fm_amount=1.0)
        self.assertEqual(lfo.phase, 8 / 1024)

    def test_reset_schmitt(self):
        lfo = LFO(FS)
        reset = [0.0] * 10 + [2.0] + [0.0] * 5
        lfo.process(16, freq_p=0.0, reset=reset)
        self.assertEqual(lfo.phase, 5 / 1024)    # phase zeroed at index 10, five steps since
        self.assertTrue(math.isfinite(lfo.phase))


if __name__ == "__main__":
    unittest.main()
