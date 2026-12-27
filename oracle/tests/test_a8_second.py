"""oracle.a8.second: the integer second method (tests/a8_second.py) agrees with
every committed lab.a8kernels.v1 row (outcome and every output word), and with
the primary on a second seed. A few rows are also checked against hand values."""
import unittest

import a8_second as s2
from common_a8 import KERNELS, io_columns, load
import a8_exact as a8
import generate_a8 as g8

# (kernel, tag) -> expected (outcome, {column: hex8}) worked out by hand.
HAND = {
    ("q31_pan", "edge:tie_in=00000003"): ("ok", {"outl": "00000002", "outr": "00000002", "outa": "00000002"}),
    ("q31_pan", "edge:tie_in=00000005"): ("ok", {"outl": "00000002", "outr": "00000002", "outa": "00000002"}),
    ("q31_pan", "edge:in=7fffffff"): ("ok", {"outl": "5fffff80", "outr": "1fffffe0"}),
    ("q31_pan", "edge:pan_one"): ("rejected", {}),                      # 1 - p = 0: zero sum
    ("q31_pan", "edge:sh=ffffff80"): ("rejected", {}),                  # -sh = 128: FIX scale
    ("quant", "edge:tie_in=40200000"): ("ok", {"code": "00000002", "rcode": "00000002", "tcode": "00000002"}),
    ("quant", "edge:tie_in=40600000"): ("ok", {"code": "00000003", "rcode": "00000004"}),
    ("quant", "edge:tie_in=bf000000"): ("rejected", {}),                # TRUNC of -0.5 (HV-truncneg)
    ("quant", "edge:v_2^31-128"): ("ok", {"code": "7fffff80", "tcode": "007fffff", "recon": "46200000"}),
    ("quant", "edge:v_2^31"): ("rejected", {}),
    ("phase64", "edge:carry_exact"): ("ok", {"ph_lo'": "00000000", "ph_hi'": "00000001", "out": "00000001",
                                              "out2": "00000001"}),
    ("phase64", "edge:p_minus_1"): ("ok", {"ph_lo'": "00000000", "ph_hi'": "00000005", "out2": "00000004"}),
    ("iclamp", "edge:lim_int_min"): ("rejected", {}),
    ("iclamp", "edge:lo_gt_hi"): ("ok", {"q": "00000005", "over": "fffffffe", "mag": "00000002", "cl": "00000000",
                                          "sel": "f0f0f0f0"}),
    ("rect_limit", "edge:in_plus0"): ("ok_or_rejected", {"out": "00000000", "rect": "00000000", "env'": "3f000000"}),
    ("rect_limit", "edge:in_minus0"): ("rejected", {}),
    ("rect_limit", "edge:neg_above"): ("ok", {"out": "bf800000", "rect": "40000000", "env'": "40000000"}),
    ("pow_n", "edge:n=00010000"): ("ok", {"out": "40400000"}),          # guard fails: out = in
    ("pow_n", "edge:n=00000002"): ("ok", {"out": "40400c00"}),          # 3 (1 + 2^-13)^2 = 3 + 3072 ulp + 0.1875 ulp, RN
    ("clip_knee", "edge:t_eq_x"): ("rejected", {}),                     # d = x - t = 0
    ("comp_knee", "edge:t_eq_x"): ("ok_or_rejected", {"out": "40400000"}),   # 2 * 1.5; x - t = 0 unselected
    ("shaper2", "edge:k_minus_one"): ("rejected", {}),
    ("shaper2", "edge:tie"): ("ok", {"oa": "40700002", "ob": "40700000"}),  # x k = 1.5 + 1.5 ulp: tie -> +2 ulp (even)
    ("biquad", "edge:state0_negcoef"): ("rejected", {}),                # b1 * +0 with b1 < 0: -0
    ("smooth8", "edge:state_eq_in"): ("rejected", {}),
    ("decay_nest", "edge:a_zero_b_zero"): ("rejected", {}),
}


def words(r, cols):
    return {c: int(r[c], 16) for c in cols}


class SecondA8(unittest.TestCase):
    def test_committed_rows(self):
        total = 0
        for k in KERNELS:
            comments, _, rows = load(k)
            ins, outs = io_columns(comments)
            for r in rows:
                o, vals = s2.evaluate(k, words(r, ins))
                self.assertEqual(o, r["outcome"], (k, r["idx"], r["tag"]))
                if o != "rejected":
                    self.assertEqual({c: f"{vals[c]:08x}" for c in outs}, {c: r[c] for c in outs},
                                     (k, r["idx"], r["tag"]))
                total += 1
        self.assertGreater(total, 14 * 150)

    def test_hand_values(self):
        for (k, tag), (outcome, vals) in HAND.items():
            _, _, rows = load(k)
            r = [x for x in rows if x["tag"] == tag]
            self.assertEqual(len(r), 1, (k, tag))
            self.assertEqual(r[0]["outcome"], outcome, (k, tag))
            for c, v in vals.items():
                self.assertEqual(r[0][c], v, (k, tag, c))

    def test_other_seed(self):
        for k in KERNELS:
            _, ins, outs, rows = g8.make_rows(k, 3, 60)
            for tag, d, outcome, vals, _ in rows:
                o, v2 = s2.evaluate(k, d)
                self.assertEqual(o, outcome, (k, tag))
                if o != "rejected":
                    self.assertEqual({c: v2[c] for c in outs}, {c: vals[c] for c in outs}, (k, tag))

    def test_ub_agrees(self):
        """C undefined behaviour (abs(INT_MIN) in iclamp) is recognised by both methods."""
        d = {"in": 0x7FFFFFFF, "lo": 0xFFFFFFFF, "hi": 0xFFFFFFFF, "mask": 0, "lim": 1}
        with self.assertRaises(a8.Excluded):
            a8.evaluate("iclamp", d)
        with self.assertRaises(s2.UB):
            s2.evaluate("iclamp", d)


if __name__ == "__main__":
    unittest.main()
