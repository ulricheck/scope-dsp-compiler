"""oracle.v8.kernels: kernels mode (lab.v8kernels.v1) against the second
method (V8-KERNELS.md parsed and executed with integer conversions), fixed
rows, coverage of ok and rejected runs per kernel, and listing facts."""
import unittest
from collections import Counter

from common_v8 import KEYS, kernel_primary, kernel_second, rows_v8
import v8_second as s8
import generate_v8 as g8

STEPS = {"cvt_gain": 11, "clamp_i": 16, "carry64": 14, "rect_lim": 17}


class KernelsV8(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v8(21065, 1024, "kernels")
        cls.rows_b = rows_v8(3, 512, "kernels")

    def test_second_method_agrees(self):
        for rows in (self.rows, self.rows_b):
            for r in rows:
                self.assertEqual(list(r), KEYS + (["error"] if r["out"] is None else []), r)
                if r["out"] is None:
                    self.assertEqual(r["error"], "unsupported_number", r)
                    self.assertEqual([r[k] for k in KEYS[2:]], [None] * 7, r)
                self.assertEqual(kernel_second(s8, r), kernel_primary(r), r)

    def test_fixed_rows(self):
        n = len(g8.FIXED_KERNELS)
        for r, (name, inputs, expect, state, sts, note) in zip(self.rows[:n], g8.FIXED_KERNELS):
            self.assertEqual((r["kernel"], r["inputs"]), (name, inputs), note)
            got = kernel_second(s8, r)
            if isinstance(expect, str):
                self.assertEqual(got, ("error", expect.split(":", 1)[1]), note)
            else:
                self.assertEqual((got[0], got[1], got[2]), (expect, state, STEPS[name]), note)
                if sts is not None:
                    self.assertEqual(got[5:], sts, note)

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            k = r["kernel"]
            if r["out"] is None:
                c[k, r["error"]] += 1
                continue
            c[k, "ok"] += 1
            c[k, "steps", r["steps"]] += 1
            c[k, "depth", r["max_depth"], r["max_loops"]] += 1
            st0 = int(r["status_out_00000"], 16)
            if k == "carry64":
                c[k, "aos", st0 >> 13 & 1] += 1
                c[k, "carry", int(r["state"]["lo"], 16) < int(r["inputs"]["lo"], 16)] += 1
            if k == "rect_lim":
                x = s8.run_kernel(k, {n: int(v, 16) for n, v in r["inputs"].items()})
                c[k, "gt", x["conds"][0]] += 1
            if k == "cvt_gain":
                c[k, "out0", r["out"]["out"] == "00000000"] += 1
        for k in g8.KERNEL_NAMES:
            self.assertEqual(c[k, "steps", STEPS[k]], c[k, "ok"], k)
            self.assertEqual(c[k, "depth", 0, 0], c[k, "ok"], k)
            self.assertGreater(c[k, "ok"], 100, k)
        for k in ("cvt_gain", "clamp_i", "rect_lim"):
            self.assertGreaterEqual(c[k, "unsupported_number"], 20, k)
        self.assertEqual(c["carry64", "unsupported_number"], 0)     # every input is in domain
        for v in (0, 1):
            self.assertGreaterEqual(c["carry64", "aos", v], 10, v)
        for v in (False, True):
            self.assertGreaterEqual(c["carry64", "carry", v], 20, v)
            self.assertGreaterEqual(c["rect_lim", "gt", v], 20, v)
            self.assertGreaterEqual(c["cvt_gain", "out0", v], 3, v)
        self.__class__.counts = c

    def test_listing_facts(self):
        x = s8.run_kernel("rect_lim", {"x": 0x40400000, "lim": 0x3F800000, "s": 0})
        self.assertEqual((x["steps"], x["conds"], x["trace"][8]), (17, (True,), 8))
        x = s8.run_kernel("rect_lim", {"x": 0x3F000000, "lim": 0x3F800000, "s": 0})
        self.assertEqual(x["conds"], (False,))
        x = s8.run_kernel("carry64", {"a": 1, "b": 0, "lo": 0xFFFFFFFF, "hi": 0})
        self.assertEqual((x["out"], x["state"]), ({"d": 0}, {"lo": 0, "hi": 1}))
        prog, _ = s8.kernels()["cvt_gain"][1:]
        self.assertEqual(prog[3], ("v8", "float_by_i32", 3, 0, 2))
        self.assertEqual(prog[5], ("imm", 4, 31))
        self.assertEqual(prog[6], ("v8", "fix_by_f32", 5, 3, 4))

    def test_parser(self):
        p = s8.parse_instr
        self.assertEqual(p("R5 = R1 - R3 + CI - 1"), ("v8", "sub_ci_i32", 5, 1, 3))
        self.assertEqual(p("R1 = R1 + R3 + CI"), ("v8", "add_ci_i32", 1, 1, 3))
        self.assertEqual(p("COMP(R1, R2)"), ("v8", "comp_i32", None, 1, 2))
        self.assertEqual(p("F3 = -F2"), ("v8", "neg_f32", 3, 2, None))
        self.assertEqual(p("IF GT F3 = PASS F2"), ("ifc", "GT", ("pass", 3, 2)))
        for bad in ("R1 = -R2", "R1 = ABS R2", "R1 = R2 + 1", "R1 = R2 + CI", "R1 = (R1 + R2)/2",
                    "F1 = RND F2", "F1 = CLIP F2 BY F3", "R1 = MANT F2", "F1 = SCALB F2 BY R3"):
            with self.assertRaises(ValueError, msg=bad):
                p(bad)


if __name__ == "__main__":
    unittest.main()
