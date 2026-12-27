"""oracle.v6.kernels: kernels mode (lab.v6kernels.v1) against the second
method (V6-KERNELS.md parsed, labels resolved, Type 8 vs Type 9 by the text
convention, executed with an explicit PC stack), fixed rows, coverage of
both branches of each conditional and of loop6 n = 1..8, and listing facts."""
import unittest
from collections import Counter

from common_v6 import kernel_primary, kernel_second, rows_v6
import v6_second as s6
import generate_v6 as g6

KEYS = ["kernel", "inputs", "out", "state", "steps", "max_depth", "status_out_00000", "status_out_7ffff"]


class KernelsV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v6(21065, 1024, "kernels")
        cls.rows_b = rows_v6(3, 512, "kernels")

    def test_second_method_agrees(self):
        for rows in (self.rows, self.rows_b):
            for r in rows:
                self.assertEqual(list(r), KEYS + (["error"] if r["out"] is None else []), r)
                if r["out"] is None:
                    self.assertEqual(r["error"], "unsupported_number", r)
                    self.assertEqual([r[k] for k in KEYS[2:]], [None] * 6, r)
                self.assertEqual(kernel_second(s6, r), kernel_primary(r), r)

    def test_fixed_rows(self):
        n = len(g6.FIXED_KERNELS)
        for r, (name, inputs, expect, steps, depth, sts, note) in zip(self.rows[:n], g6.FIXED_KERNELS):
            self.assertEqual((r["kernel"], r["inputs"]), (name, inputs), note)
            got = kernel_second(s6, r)
            if isinstance(expect, str):
                self.assertIsNone(got, note)
            else:
                self.assertEqual(got[0], expect, note)
                self.assertEqual((got[2], got[3]), (steps, depth), note)
                self.assertEqual((got[4], got[5]), sts, note)

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            k = r["kernel"]
            if r["out"] is None:
                c[k, "rej"] += 1
                continue
            c[k, "ok"] += 1
            c[k, "steps", r["steps"]] += 1
            c[k, "depth", r["max_depth"]] += 1
            if k == "loop6":
                c[k, "n", int(r["inputs"]["n"], 16)] += 1
        for k in g6.KERNEL_NAMES:
            self.assertGreaterEqual(c[k, "rej"], 10, k)
            self.assertGreater(c[k, "ok"], c[k, "rej"], k)
        for k, steps in (("nest_db", 16), ("nest_db", 17), ("cond_call", 10), ("cond_call", 14),
                         ("call_gain", 9)):
            self.assertGreaterEqual(c[k, "steps", steps], 40, (k, steps))
        for n in range(1, 9):
            self.assertGreaterEqual(c["loop6", "n", n], 8, n)
            self.assertEqual(c["loop6", "steps", 4 + 3 * n + 4], c["loop6", "n", n], n)
        self.assertEqual(c["cond_call", "depth", 1], c["cond_call", "steps", 14])
        self.assertEqual(c["nest_db", "depth", 2], c["nest_db", "ok"])
        self.__class__.counts = c

    def test_listing_facts(self):
        """Fields as the assembler convention gives them, branch events, and
        the stack depth, read from the interpreter."""
        x = s6.run_kernel("call_gain", {"x": 0x40000000, "g": 0x3F000000})
        self.assertEqual(x["fields"], ((2, 0x9007), (8, 0), (4, 0xFFF18E)))
        x = s6.run_kernel("nest_db", {"x": 0xBF800000, "g": 0x3F800000, "c": 0x40000000})
        self.assertEqual(x["fields"][:2], ((3, 7), (10, 4)))
        self.assertEqual(x["events"][2], (15, False, True, 2))       # ELSE ran, no return
        self.assertEqual(x["max_depth"], 2)
        x = s6.run_kernel("loop6", {"x": 0x3F800000, "g": 0x40000000, "n": 3})
        self.assertEqual([f for f in x["fields"] if f[0] == 6], [(6, 0x3E)] * 3)
        x = s6.run_kernel("cond_call", {"x": 0x40400000, "lim": 0x40000000})
        self.assertEqual(x["fields"][:2], ((3, 7), (10, 3)))
        # loop6 with n = 0 counts down through 2^32 values: step_limit.
        x = s6.run_kernel("loop6", {"x": 0x3F800000, "g": 0x3F800000, "n": 0})
        self.assertEqual((x["result"], x["steps"]), ("step_limit", 128))

    def test_text_convention(self):
        p = s6.parse_instr
        self.assertEqual(p("CALL (PC, a), F0 = F0 + F3")[1], "rel6")
        self.assertEqual(p("IF GT CALL (PC, a) (DB)")[1], "rel24")
        self.assertEqual(p("JUMP (PC, a) (DB), F0 = PASS F1")[1:3], ("rel6", False))
        self.assertEqual(p("CALL a")[1:3], ("direct", True))
        self.assertEqual(p("IF GT RTS, ELSE F0 = PASS F3")[3:6], ("GT", False, "else"))
        for bad in ("IF EQ JUMP (PC, a), F0 = F0 + F1", "RTS, ELSE F0 = PASS F1", "JUMP a"):
            with self.assertRaises(ValueError):
                p(bad)
        with self.assertRaises(ValueError):
            s6.assemble(p("JUMP (PC, far), F0 = PASS F1"), s6.ENTRY, {"far": 32})


if __name__ == "__main__":
    unittest.main()
