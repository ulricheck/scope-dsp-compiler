# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for the sample & hold models (hand-traced sample by sample)."""
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.sample_hold import SHASR, ProcessSH


class ProcessSHTest(unittest.TestCase):
    def test_gate_hysteresis_trace(self):
        x = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
        g = [0.0, 1.5, 5.0, 5.0, 1.0, 0.05, 0.0, 3.0]
        o = ProcessSH(48000.0).process(x, gate=g)
        # 1.5 V does not open (needs >= 2 V); 1.0 V does not close (needs <= 0.1 V).
        self.assertEqual(o["sh1"], [0.0, 0.0, 3.0, 3.0, 3.0, 3.0, 3.0, 8.0])
        self.assertEqual(o["sh2"], [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 3.0])
        self.assertEqual(o["th"], [1.0, 2.0, 3.0, 3.0, 3.0, 6.0, 7.0, 8.0])
        self.assertEqual(o["ht"], [0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 6.0, 8.0])
        self.assertEqual(o["slew"], x)
        self.assertEqual(o["glide"], x)

    def test_threshold_inclusive(self):
        o = ProcessSH(48000.0).process([1.0, 2.0, 3.0], gate=[2.0, 0.1, 2.0])
        self.assertEqual(o["sh1"], [1.0, 1.0, 3.0])

    def test_button_acts_as_gate(self):
        o = ProcessSH(48000.0).process([1.0, 2.0, 3.0], gate=None, button=[False, True, True])
        self.assertEqual(o["sh1"], [0.0, 2.0, 2.0])

    def test_slewed_sample_output(self):
        # fs = 1024, knob 0 -> 1 V/s -> 2**-10 V per sample; slew applies after the sample is taken.
        o = ProcessSH(1024.0).process([1.0, 1.0, 1.0], gate=[5.0, 5.0, 5.0], slew_p=0.0)
        self.assertEqual(o["sh1"], [1 / 1024, 2 / 1024, 3 / 1024])
        self.assertEqual(o["slew"], [1.0, 1.0, 1.0])   # gate high: slew output jumps

    def test_glide_legato_onset(self):
        # fs = 1024: on-time after k high samples is k/1024 s; 2/1024 s > 1 ms first holds at k = 2,
        # i.e. on the second high sample (index 1).
        o = ProcessSH(1024.0).process([0.0, 1.0, 1.0, 1.0], gate=[5.0] * 4, slew_p=0.0)
        self.assertEqual(o["glide"], [0.0, 1 / 1024, 2 / 1024, 3 / 1024])

    def test_slew_when_gate_low(self):
        o = ProcessSH(1024.0).process([1.0, 1.0], gate=[0.0, 0.0], slew_p=-1.0)
        self.assertEqual(o["slew"], [2 / 1024, 4 / 1024])


class SHASRTest(unittest.TestCase):
    def test_shift_with_shared_clock(self):
        ins = [[1.0, 2.0, 3.0, 4.0, 5.0, 6.0]] + [None] * 7
        trigs = [[0.0, 5.0, 0.0, 5.0, 0.0, 5.0]] + [None] * 7
        out = SHASR().process(ins, trigs)
        self.assertEqual(out[0], [0.0, 2.0, 2.0, 4.0, 4.0, 6.0])
        self.assertEqual(out[1], [0.0, 0.0, 0.0, 2.0, 2.0, 4.0])
        self.assertEqual(out[2], [0.0, 0.0, 0.0, 0.0, 0.0, 2.0])
        self.assertEqual(out[7], [0.0] * 6)

    def test_high_at_start_does_not_fire(self):
        ins = [[1.0, 2.0, 3.0, 4.0]] + [None] * 7
        trigs = [[5.0, 5.0, 0.0, 5.0]] + [None] * 7
        out = SHASR().process(ins, trigs)
        self.assertEqual(out[0], [0.0, 0.0, 0.0, 4.0])

    def test_hysteresis_low_0p1_high_1(self):
        ins = [[1.0, 2.0, 3.0, 4.0, 5.0]] + [None] * 7
        trigs = [[0.0, 1.0, 0.2, 1.0, 0.1]] + [None] * 7
        out = SHASR().process(ins, trigs)
        self.assertEqual(out[0], [0.0, 2.0, 2.0, 2.0, 2.0])

    def test_separate_clock_breaks_chain(self):
        ins = [[7.0, 7.0]] + [None] * 7
        trigs = [[0.0, 5.0], None, None, [0.0, 0.0]] + [None] * 4
        sh = SHASR()
        sh.values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
        out = sh.process(ins, trigs)
        self.assertEqual([o[1] for o in out], [7.0, 1.0, 2.0, 4.0, 5.0, 6.0, 7.0, 8.0])

    def test_push_and_clear(self):
        ins = [[3.0, 3.0, 3.0]] + [None] * 7
        out = SHASR().process(ins, [None] * 8, push=[True, False, False], clear=[False, False, True])
        self.assertEqual(out[0], [3.0, 3.0, 0.0])


if __name__ == "__main__":
    unittest.main()
