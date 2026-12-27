"""oracle.v4.kernels: kernels mode (lab.v4kernels.v1) against the second
method (the V4-KERNELS.md listings parsed and interpreted instruction by
instruction), fixed rows, and coverage of branches, loop counts and
taken-path / skipped-path domain cases."""
import unittest
from collections import Counter

from common_v4 import rows_v4
import v3_second as s2
import v4_second as s4
import generate_v4 as g4

SLOTS = {"mf_mac3": ("a", "b", "c", "d", "e"), "mf_mac3_sub": ("a", "b", "c", "d", "e"),
         "midside": ("l", "r"), "ms_gain": ("l", "r", "x", "g"), "clip_hi": ("x", "lim"),
         "clip_lo_gain": ("x", "floor", "h"), "repeat_gain": ("x", "g", "n"), "phase_wrap": ("phase", "dp")}
OUTS = {"midside": ("mid", "side"), "ms_gain": ("mid", "side", "y")}
STATES = {"phase_wrap": ("phase",)}
# Component tags of the multifunction line in each listing, in written order.
MF_TAGS = {"mf_mac3": ("m", "a"), "mf_mac3_sub": ("m", "a"), "midside": ("a", "s"), "ms_gain": ("m", "a", "s")}
TWO_WAY = {"clip_hi": (8, 9), "clip_lo_gain": (10, 11), "phase_wrap": (9, 10)}   # (taken, not taken)


def second(r):
    ins = {k: int(v, 16) for k, v in r["inputs"].items()}
    try:
        return s4.run_kernel(r["kernel"], ins)
    except s2.Reject as e:
        return e


def mul_rejects(x, y):
    try:
        s2.mul_f32(x, y)
        return False
    except s2.Reject:
        return True


class KernelsV4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v4(21065, 1024, "kernels")
        cls.rows_b = rows_v4(5, 512, "kernels")
        cls.res = [second(r) for r in cls.rows]

    def check(self, rows, res):
        for r, got in zip(rows, res):
            self.assertEqual(tuple(r["inputs"]), SLOTS[r["kernel"]], r)
            if isinstance(got, s2.Reject):
                self.assertEqual(got.error, "unsupported_number", r)
                for k in ("out", "state", "steps", "status_out_00000", "status_out_7ffff"):
                    self.assertIsNone(r[k], r)
                self.assertEqual(r["error"], "unsupported_number", r)
                continue
            self.assertEqual(got["result"], "ok", r)
            self.assertNotIn("error", r, r)
            self.assertEqual(list(r["out"]), list(OUTS.get(r["kernel"], ("out",))), r)
            self.assertEqual(list(r["state"]), list(STATES.get(r["kernel"], ())), r)
            self.assertEqual(r["out"], {k: f"{v:08x}" for k, v in got["out"].items()}, r)
            self.assertEqual(r["state"], {k: f"{v:08x}" for k, v in got["state"].items()}, r)
            self.assertIs(type(r["steps"]), int)
            self.assertEqual(r["steps"], got["steps"], r)
            self.assertEqual(r["status_out_00000"], f"{got['st0']:05x}", r)
            self.assertEqual(r["status_out_7ffff"], f"{got['st1']:05x}", r)

    def test_second_method_agrees(self):
        self.check(self.rows, self.res)
        self.check(self.rows_b, [second(r) for r in self.rows_b])

    def test_fixed_rows_hand_values(self):
        for name, inputs, expect, steps, sts, note in g4.FIXED_KERNELS:
            got = second({"kernel": name, "inputs": inputs})
            if isinstance(expect, str):
                self.assertIsInstance(got, s2.Reject, note)
                continue
            self.assertEqual({k: f"{v:08x}" for k, v in got["out"].items()}, expect, note)
            if steps is not None:
                self.assertEqual(got["steps"], steps, note)
            if sts is not None:
                self.assertEqual((f"{got['st0']:05x}", f"{got['st1']:05x}"), sts, note)

    def test_listing_facts(self):
        """Jump semantics seen through the interpreter: repeat_gain n = 0 loops
        to step_limit at 128; a suppressed instruction is never traced."""
        r = s4.run_kernel("repeat_gain", {"x": 0x3F800000, "g": 0x3F800000, "n": 0})
        self.assertEqual((r["result"], r["steps"]), ("step_limit", 128))
        keep = s4.run_kernel("clip_hi", {"x": 0x3F800000, "lim": 0x40000000})
        self.assertNotIn(4, keep["trace"])           # PASS (index 4) suppressed
        wrap = s4.run_kernel("phase_wrap", {"phase": 0x3E800000, "dp": 0x3E800000})
        self.assertNotIn(6, wrap["trace"])           # F2 = F2 - F3 suppressed
        lo = s4.run_kernel("clip_lo_gain", {"x": 0x3F800000, "floor": 0, "h": 0x40000000})
        self.assertIn(4, lo["trace"])                # delay slot R2 = DM(0xC302) runs
        self.assertNotIn(6, lo["trace"])             # PASS skipped by the taken jump

    def test_coverage(self):
        c = Counter()
        for r, got in zip(self.rows, self.res):
            k = r["kernel"]
            ins = {s: int(v, 16) for s, v in r["inputs"].items()}
            if isinstance(got, s2.Reject):
                c[k, "rej"] += 1
                if got.cls.startswith("mf:"):
                    tags = [MF_TAGS[k][int(t)] for t in got.cls[3:].split("+")]
                    c[k, "mf_rej", "+".join(tags)] += 1
                if k == "clip_lo_gain" and got.cls not in ("operand",):
                    try:   # COMP passed: the failure is the product on the path taken
                        s2.order_key(ins["x"]), s2.order_key(ins["floor"])
                        taken = s2.order_key(ins["x"]) >= s2.order_key(ins["floor"])
                        c[k, "rej_taken_path", taken] += 1
                    except s2.Reject:
                        pass
                if k == "phase_wrap" and got.cls == "zero":
                    try:
                        s = s2.add_f32(ins["phase"], ins["dp"])
                        if s == 0x3F800000:
                            c[k, "rej_s_one"] += 1
                    except s2.Reject:
                        pass
                continue
            c[k, "ok"] += 1
            if k in TWO_WAY:
                c[k, "outcome", TWO_WAY[k].index(got["steps"])] += 1
            if k == "repeat_gain":
                c[k, "n", ins["n"]] += 1
                if mul_rejects(got["out"]["out"], ins["g"]):
                    c[k, "skipped_bad"] += 1             # one more product would leave the domain
            if k == "clip_lo_gain":
                taken = got["steps"] == 10
                other = ins["floor"] if taken else ins["x"]
                if mul_rejects(other, ins["h"]):
                    c[k, "skipped_bad", taken] += 1
        for k in SLOTS:
            self.assertGreaterEqual(c[k, "ok"], 64, k)
        for k in TWO_WAY:
            self.assertGreaterEqual(c[k, "outcome", 0], 16, k)
            self.assertGreaterEqual(c[k, "outcome", 1], 16, k)
        for n in range(1, 9):
            self.assertGreaterEqual(c["repeat_gain", "n", n], 4, n)
        for k, tags in MF_TAGS.items():
            for t in tags:
                self.assertGreaterEqual(c[k, "mf_rej", t], 3, (k, t))
        for taken in (True, False):
            self.assertGreaterEqual(c["clip_lo_gain", "rej_taken_path", taken], 4, taken)
            self.assertGreaterEqual(c["clip_lo_gain", "skipped_bad", taken], 4, taken)
        self.assertGreaterEqual(c["repeat_gain", "skipped_bad"], 4)
        self.assertGreaterEqual(c["phase_wrap", "rej_s_one"], 2)
        self.__class__.counts = c


if __name__ == "__main__":
    unittest.main()
