"""oracle.v7.kernels: kernels mode (lab.v7kernels.v1) against the second
method (V7-KERNELS.md parsed, labels and `DO (PC, n)` resolved to RELADDR
fields, executed with explicit PC and loop stacks), fixed rows, coverage of
pow_loop n = 1..8, nest_acc m = 1..6 and rejected runs, and listing facts."""
import unittest
from collections import Counter

from common_v7 import KEYS, kernel_primary, kernel_second, rows_v7
import v7_second as s7
import generate_v7 as g7


class KernelsV7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v7(21065, 1024, "kernels")
        cls.rows_b = rows_v7(3, 512, "kernels")

    def test_second_method_agrees(self):
        for rows in (self.rows, self.rows_b):
            for r in rows:
                self.assertEqual(list(r), KEYS + (["error"] if r["out"] is None else []), r)
                if r["out"] is None:
                    self.assertIn(r["error"], ("unsupported_number", "unsupported_state"), r)
                    self.assertEqual([r[k] for k in KEYS[2:]], [None] * 7, r)
                self.assertEqual(kernel_second(s7, r), kernel_primary(r), r)

    def test_fixed_rows(self):
        n = len(g7.FIXED_KERNELS)
        for r, (name, inputs, expect, steps, depth, nloops, sts, note) in zip(self.rows[:n], g7.FIXED_KERNELS):
            self.assertEqual((r["kernel"], r["inputs"]), (name, inputs), note)
            got = kernel_second(s7, r)
            if isinstance(expect, str):
                self.assertEqual(got, ("error", expect.split(":", 1)[1]), note)
            else:
                self.assertEqual((got[0], got[2], got[3], got[4]), (expect, steps, depth, nloops), note)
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
            c[k, "loops", r["max_loops"]] += 1
            if k == "pow_loop":
                c[k, "n", int(r["inputs"]["n"], 16)] += 1
            if k == "nest_acc":
                c[k, "m", int(r["inputs"]["m"], 16)] += 1
        for k in g7.KERNEL_NAMES:
            self.assertGreaterEqual(c[k, "unsupported_number"], 10, k)
            self.assertGreater(c[k, "ok"], c[k, "unsupported_number"] + c[k, "unsupported_state"], k)
        for k in ("pow_loop", "nest_acc"):
            self.assertGreaterEqual(c[k, "unsupported_state"], 10, k)
        for n in range(1, 9):
            self.assertGreaterEqual(c["pow_loop", "n", n], 8, n)
            self.assertEqual(c["pow_loop", "steps", 8 + n], c["pow_loop", "n", n], n)
        for m in range(1, 7):
            self.assertGreaterEqual(c["nest_acc", "m", m], 10, m)
            self.assertEqual(c["nest_acc", "steps", 2 * m + 18], c["nest_acc", "m", m], m)
        self.assertEqual(c["two_step", "steps", 14], c["two_step", "ok"])
        self.assertEqual(c["mf_loop", "steps", 22], c["mf_loop", "ok"])
        self.assertEqual(c["nest_acc", "loops", 2], c["nest_acc", "ok"])
        self.__class__.counts = c

    def test_listing_facts(self):
        """RELADDR fields as the assembler gives them, read from the interpreter."""
        x = s7.run_kernel("pow_loop", {"x": 0x3F800000, "g": 0x40000000, "n": 3})
        self.assertEqual(x["do_fields"], ((3, 1),))
        self.assertEqual(x["trace"].count(4), 3)
        x = s7.run_kernel("two_step", {"x": 0x3F800000, "a": 0x40000000, "b": 0x3F800000})
        self.assertEqual(x["do_fields"], ((3, 2),))
        x = s7.run_kernel("nest_acc", {"x": 0x3F800000, "g": 0x40000000, "c": 0x3F800000, "m": 2})
        self.assertEqual(x["do_fields"], ((5, 5), (6, 1), (6, 1)))
        self.assertEqual((x["max_depth"], x["max_loops"]), (2, 2))
        x = s7.run_kernel("mf_loop", {"a": 0x3F800000, "s": 0x3F800000, "k": 0x3F800000, "d": 0x41000000})
        self.assertEqual(x["do_fields"], ((4, 3),))
        self.assertEqual([x["trace"].count(i) for i in (5, 6, 7)], [4, 4, 4])

    def test_parser(self):
        p = s7.parse_instr
        self.assertEqual(p("LCNTR = R2, DO a UNTIL LCE"), ("do", "ureg", 0, 2, None, "a"))
        self.assertEqual(p("LCNTR = 4, DO (PC, 3) UNTIL LCE"), ("do", "imm", 4, 0, 3, None))
        for bad in ("DO a UNTIL EQ", "LCNTR = R2, DO a UNTIL FOREVER", "LCNTR = 3"):
            with self.assertRaises(ValueError):
                p(bad)


if __name__ == "__main__":
    unittest.main()
