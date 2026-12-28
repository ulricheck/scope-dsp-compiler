# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for shared helpers (hand-derived)."""
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.common import SchmittTrigger, block_len, f32_bits, to_f32


class CommonTest(unittest.TestCase):
    def test_f32_rounding(self):
        # 0.1 is not representable; nearest binary32 is 0x3dcccccd.
        self.assertEqual(f32_bits(to_f32(0.1)), "3dcccccd")
        self.assertEqual(f32_bits(1.0), "3f800000")
        self.assertEqual(to_f32(0.5), 0.5)

    def test_block_len(self):
        self.assertEqual(block_len([1, 2], None, [3, 4]), 2)
        with self.assertRaises(ValueError):
            block_len([1], [1, 2])
        with self.assertRaises(ValueError):
            block_len(None)

    def test_schmitt_hysteresis(self):
        t = SchmittTrigger(0.1, 1.0)
        # Starts unknown: a high input at start must not fire.
        self.assertFalse(t.process(5.0))
        self.assertFalse(t.process(0.5))   # inside the band: stays high
        self.assertFalse(t.process(2.0))   # still high, no event
        self.assertFalse(t.process(0.1))   # reaches low threshold (inclusive)
        self.assertFalse(t.process(0.99))  # band, stays low
        self.assertTrue(t.process(1.0))    # high threshold inclusive -> event
        self.assertFalse(t.process(1.0))

    def test_schmitt_unknown_band(self):
        t = SchmittTrigger(0.0, 1.0)
        self.assertFalse(t.process(0.5))   # stays unknown
        self.assertFalse(t.process(1.5))   # unknown -> high silently
        self.assertFalse(t.process(0.0))
        self.assertTrue(t.process(1.5))

    def test_schmitt_rejects_bad_thresholds(self):
        with self.assertRaises(ValueError):
            SchmittTrigger(1.0, 1.0)


if __name__ == "__main__":
    unittest.main()
