# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for the attenuverter model. Values are dyadic, so results are exact."""
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.attenuverter import NORMAL_VOLTAGE, attenuvert, attenuverter_bank


class AttenuverterTest(unittest.TestCase):
    def test_scalar(self):
        self.assertEqual(attenuvert([4.0, -2.0, 0.25], 0.5), [2.0, -1.0, 0.125])
        self.assertEqual(attenuvert([4.0, -2.0], -1.0), [-4.0, 2.0])
        self.assertEqual(attenuvert([3.0], 0.0), [0.0])

    def test_gain_range_clamped(self):
        self.assertEqual(attenuvert([1.0], 1.5), [1.0])
        self.assertEqual(attenuvert([1.0], -7.0), [-1.0])

    def test_no_output_clipping(self):
        self.assertEqual(attenuvert([12.0], -1.0), [-12.0])

    def test_bank_normalling(self):
        x = [1.0, -1.0, 4.0]
        rows = [None, x, None, None, None, None, None, None]
        gains = [0.5, 1.0, -0.25, 0.0, -1.0, 1.0, 1.0, 1.0]
        out = attenuverter_bank(rows, gains)
        self.assertEqual(out[0], [5.0, 5.0, 5.0])          # 0.5 * 10 V DC normal
        self.assertEqual(out[1], x)
        self.assertEqual(out[2], [-0.25, 0.25, -1.0])        # normalled from row 2 input
        self.assertEqual(out[3], [0.0, 0.0, 0.0])
        self.assertEqual(out[4], [-1.0, 1.0, -4.0])

    def test_bank_all_unpatched_is_dc_source(self):
        out = attenuverter_bank([None] * 8, [-1.0, -0.5, 0.0, 0.25, 0.5, 0.75, 1.0, 0.125], n=2)
        self.assertEqual([r[0] for r in out], [-10.0, -5.0, 0.0, 2.5, 5.0, 7.5, 10.0, 1.25])
        self.assertEqual(NORMAL_VOLTAGE, 10.0)

    def test_rejects_nonfinite(self):
        with self.assertRaises(ValueError):
            attenuvert([float("nan")], 1.0)


if __name__ == "__main__":
    unittest.main()
