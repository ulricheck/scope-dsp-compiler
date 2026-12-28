# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Golden tests for the ADSR model.

fs = 1000 Hz. Attack knob 0.25 -> tau 10 ms -> lam*dt = 0.1; decay knob 0.5 -> tau 100 ms
-> lam*dt = 0.01; release knob 0 -> tau 1 ms -> lam*dt = 1 (lands on target in one step).
Closed forms of the Euler recurrence e[n+1] = T + (e[n] - T)(1 - a) are used as goldens.
"""
import math
import unittest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.adsr import ADSR, knob_for_tau, tau

FS = 1000.0
REL = 1e-12


class ADSRTest(unittest.TestCase):
    def make(self, **kw):
        args = dict(sample_rate=FS, attack=0.25, decay=0.5, sustain=0.5, release=0.0)
        args.update(kw)
        return ADSR(**args)

    def test_time_constant_law(self):
        self.assertAlmostEqual(tau(0.0), 1e-3, places=15)
        self.assertAlmostEqual(tau(0.25), 1e-2, places=15)
        self.assertAlmostEqual(tau(1.0), 10.0, places=12)
        self.assertAlmostEqual(knob_for_tau(0.1), 0.5, places=12)

    def test_frozen_until_first_control_update(self):
        out = self.make().process([5.0] * 16)
        self.assertEqual(out[:15], [0.0] * 15)
        self.assertAlmostEqual(out[15], 10.0 * 1.2 * 0.1, delta=REL)

    def test_attack_closed_form_and_end(self):
        out = self.make().process([5.0] * 60)
        # attack from sample 15: e = 1.2 (1 - 0.9**(m+1)), until e >= 1.
        m_end = math.ceil(math.log(1 / 6) / math.log(0.9)) - 1   # = 17
        self.assertEqual(m_end, 17)
        for m in range(m_end + 1):
            self.assertAlmostEqual(out[15 + m], 12.0 * (1 - 0.9 ** (m + 1)), delta=1e-11)
        e_peak = 1.2 * (1 - 0.9 ** (m_end + 1))
        self.assertGreaterEqual(e_peak, 1.0)
        self.assertLess(1.2 * (1 - 0.9 ** m_end), 1.0)
        # decay toward S = 0.5 with a = 0.01 from the sample after the peak.
        for j in range(1, 60 - (15 + m_end)):
            want = 0.5 + (e_peak - 0.5) * 0.99 ** j
            self.assertAlmostEqual(out[15 + m_end + j], 10.0 * want, delta=1e-10)

    def test_release_unit_step(self):
        env = self.make()
        env.process([5.0] * 100)
        # lam*dt = (1/1e-3)*1e-3 is 1 within one ulp in binary64, so the envelope lands on 0
        # up to rounding of the pre-release level (~0.5): |e| <= 2**-52.
        self.assertAlmostEqual(env.process([0.0])[0], 0.0, delta=10 * 2.0 ** -52)

    def test_gate_threshold_1V(self):
        self.assertEqual(self.make().process([0.99] * 20)[-1], 0.0)
        self.assertGreater(self.make().process([1.0] * 20)[-1], 0.0)

    def test_retrigger_restarts_attack(self):
        env = self.make()
        env.process([5.0] * 400)                        # settled near sustain (0.5)
        e0 = env.env
        out = env.process([5.0, 5.0], retrig=[0.0, 5.0])
        # sample 0: decay toward 0.5; sample 1: attack toward 1.2 with a = 0.1
        e1 = 0.5 + (e0 - 0.5) * 0.99
        e2 = e1 + (1.2 - e1) * 0.1
        self.assertAlmostEqual(out[0], 10 * e1, delta=1e-12)
        self.assertAlmostEqual(out[1], 10 * e2, delta=1e-12)

    def test_cv_sampled_every_16_samples(self):
        env = self.make(sustain=0.0, cv_amounts=(0.0, 0.0, 1.0, 0.0))
        cv_s = [0.0] * 20 + [10.0] * 20
        cv = [None, None, cv_s, None]
        env.process([5.0] * 21, cv=[None, None, cv_s[:21], None])
        self.assertEqual(env.sus, 0.0)                  # last update at index 15 saw 0 V
        env.process([5.0] * 11, cv=[None, None, cv_s[21:32], None])
        self.assertEqual(env.sus, 1.0)                  # update at index 31 saw 10 V
        self.assertEqual(len(cv), 4)


if __name__ == "__main__":
    unittest.main()
