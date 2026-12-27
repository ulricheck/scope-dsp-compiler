"""oracle.v9.kernels: lab.v9kernels.v1 schema, fixed rows (also on the
second method), steps, depths, every pointer position, out-of-buffer
pointers on both sides with their error class and rejection PC, FIR sums out
of the domain."""
import re
import unittest
from collections import Counter

from common_v9 import ERR_KEYS, KEYS, kernel_second, rows_v9
import v9_second as s9
import generate_v9 as g9

HEX8 = re.compile(r"^[0-9a-f]{8}$")
HEX5 = re.compile(r"^[0-7][0-9a-f]{4}$")
STEPS = {"delay4": 13, "fir4": 31, "echo4": 26}
DEPTH = {"delay4": (0, 0), "fir4": (1, 1), "echo4": (0, 0)}
BUFFER = {"delay4": ("p", 0xC220), "fir4": ("h", 0xC230), "echo4": ("p", 0xC240)}
# (kernel, error) -> rejection PCs the listing allows
PCS = {("delay4", "bad_address"): {"00009006"}, ("delay4", "unsupported_state"): {"00009007"},
       ("fir4", "unsupported_state"): {"00009008"}, ("fir4", "unsupported_number"): {"0000900c", "0000900d"},
       ("echo4", "unsupported_state"): {"00009008"},
       ("echo4", "unsupported_number"): {"00009010", "00009011", "00009012"}}


def check_value(t, v, n):
    if n == 1:
        t.assertRegex(v, HEX8)
    else:
        t.assertEqual(len(v), n)
        for x in v:
            t.assertRegex(x, HEX8)


class KernelsV9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v9(21065, 1024, "kernels")

    def test_schema(self):
        for r in self.rows:
            name = r["kernel"]
            slots, outs, states, lists, _ = g9.v9.KERNELS[name]
            self.assertEqual(list(r["inputs"]), list(slots))
            for k, v in r["inputs"].items():
                check_value(self, v, 4 if k in lists else 1)
            if r["out"] is None:
                self.assertEqual(list(r), KEYS + ERR_KEYS)
                self.assertEqual([r[k] for k in KEYS[2:]], [None] * 7)
                self.assertIn(r["reject_pc"], PCS[name, r["error"]], r)
                continue
            self.assertEqual(list(r), KEYS)
            self.assertEqual(list(r["out"]), list(outs))
            self.assertEqual(list(r["state"]), list(states))
            for k, v in list(r["out"].items()) + list(r["state"].items()):
                check_value(self, v, 4 if k in lists else 1)
            self.assertEqual(r["steps"], STEPS[name])
            self.assertEqual((r["max_depth"], r["max_loops"]), DEPTH[name])
            for k in ("status_out_00000", "status_out_7ffff"):
                self.assertRegex(r[k], HEX5)
            if name == "delay4":
                self.assertEqual((r["status_out_00000"], r["status_out_7ffff"]), ("00000", "7ffff"))

    def test_fixed_rows(self):
        n = len(g9.FIXED_KERNELS)
        for r, (name, inputs, expect, state, sts, note) in zip(self.rows[:n], g9.FIXED_KERNELS):
            self.assertEqual((r["kernel"], r["inputs"]), (name, inputs), note)
            got = kernel_second(s9, r)
            if isinstance(expect, str):
                err, pc = expect.split(":", 1)[1].split("@")
                self.assertEqual(got, ("error", err, pc), note)
            else:
                self.assertEqual((got[0], got[1], got[2]), (expect, state, STEPS[name]), note)
                if sts is not None:
                    self.assertEqual(got[5:], sts, note)

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            name = r["kernel"]
            slot, base = BUFFER[name]
            p = int(r["inputs"][slot], 16)
            c[name] += 1
            if r["out"] is None:
                c[name, r["error"], r["reject_pc"]] += 1
                if not base <= p < base + 4:
                    c[name, "outside", "below" if p < base else "above", r["error"]] += 1
                continue
            self.assertTrue(base <= p < base + 4, r)
            c[name, "ok"] += 1
            c[name, "pos", p - base] += 1
            new = int(r["state"][slot], 16)
            step = -1 if name == "echo4" else 1
            self.assertEqual(new, base + (p - base + step) % 4, r)
            if name == "echo4":
                self.assertEqual(r["out"]["q"], f"{base + (p - base + 1) % 4:08x}")
                self.assertEqual((r["out"]["l"], r["out"]["m"]), ("00000004", "ffffffff"))
        for name in STEPS:
            self.assertGreaterEqual(c[name], 150, name)
            self.assertGreaterEqual(c[name, "ok"], 100, name)
            for k in range(4):
                self.assertGreaterEqual(c[name, "pos", k], 20, (name, k))
            self.assertGreaterEqual(c[name, "outside", "below", "unsupported_state"], 5, name)
            if name != "delay4":
                self.assertGreaterEqual(c[name, "outside", "above", "unsupported_state"], 5, name)
        self.assertGreaterEqual(c["delay4", "outside", "below", "bad_address"], 5)
        self.assertGreaterEqual(c["delay4", "outside", "above", "bad_address"], 5)
        self.assertGreaterEqual(c["fir4", "unsupported_number", "0000900d"], 10)       # FIR sums
        self.assertGreaterEqual(c["fir4", "unsupported_number", "0000900c"], 10)
        self.assertGreaterEqual(c["echo4", "unsupported_number", "00009012"], 10)


if __name__ == "__main__":
    unittest.main()
