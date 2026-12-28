# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for mixer models."""
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.mixer import mix6, vcmixer


class Mix6Test(unittest.TestCase):
    ins = [[1.0, 0.0], [2.0, 4.0], None, None, None, [-0.5, -1.0]]

    def test_sum(self):
        self.assertEqual(mix6(self.ins), [2.5, 3.0])

    def test_level_and_invert(self):
        self.assertEqual(mix6(self.ins, level=0.5), [1.25, 1.5])
        self.assertEqual(mix6(self.ins, invert=True), [-2.5, -3.0])

    def test_average_counts_patched_inputs(self):
        out = mix6(self.ins, average=True)
        self.assertAlmostEqual(out[0], 2.5 / 3.0, places=15)
        self.assertEqual(out[1], 1.0)

    def test_no_headroom_limit(self):
        self.assertEqual(mix6([[10.0]] * 6), [60.0])

    def test_all_unpatched(self):
        self.assertEqual(mix6([None] * 6, n=3, average=True), [0.0, 0.0, 0.0])


class VCMixerTest(unittest.TestCase):
    def test_mix_and_strips(self):
        r = vcmixer([[1.0], [2.0], None, [4.0]], [None, [5.0], [5.0], None], [1.0, 1.0, 1.0, 0.5])
        self.assertEqual([s[0] for s in r["strips"]], [1.0, 1.0, 0.0, 1.0])
        self.assertEqual(r["mix"], [3.0])

    def test_mix_level_and_cv(self):
        r = vcmixer([[1.0], None, None, None], [None] * 4, [1.0] * 4, mix_level=2.0, mix_cv=[5.0])
        self.assertEqual(r["mix"], [1.0])
        r = vcmixer([[1.0], None, None, None], [None] * 4, [1.0] * 4, mix_cv=[5.0], mix_exp=True)
        self.assertEqual(r["mix"], [0.0625])


if __name__ == "__main__":
    unittest.main()
