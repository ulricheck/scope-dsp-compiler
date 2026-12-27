"""oracle.v5.ops: ops mode (lab.v5ops.v1) against the second method
(v5_second: v4 components, then per-register write precedence), fixed rows,
and coverage of overlaps, +0 and signed discarded products, and rejections
caused by the discarded product only."""
import unittest
from collections import Counter

from common_v5 import opnd, rows_v5
import v3_second as s2
import v5_second as s5
import generate_v4 as g4
import generate_v5 as g5

KEYS = {"mf_mul_add": ("m", "a"), "mf_mul_sub": ("m", "a"), "addsub_f32": ("a", "s"),
        "mf_mul_addsub": ("m", "a", "s")}
ALLOWED = {"mf_mul_add": {"none", "m=a"}, "mf_mul_sub": {"none", "m=a"}, "addsub_f32": {"none"},
           "mf_mul_addsub": {"none", "m=a", "m=s"}}
ROW_KEYS = ["op", "xm", "ym", "xa", "ya", "status_in", "overlap", "result", "written", "status_out"]


def second(r):
    try:
        res, w, st = s5.op(r["op"], r["overlap"], opnd(r["xm"]), opnd(r["ym"]), opnd(r["xa"]), opnd(r["ya"]),
                           int(r["status_in"], 16))
    except s2.Reject:
        return None
    hx = (lambda d: {k: f"{d[k]:08x}" for k in KEYS[r["op"]] if k in d})
    return hx(res), hx(w), f"{st:05x}"


def mul_ok(r):
    try:
        s2.mul_f32(opnd(r["xm"]), opnd(r["ym"]))
        return True
    except s2.Reject:
        return False


def alu_ok(r):
    names = {"mf_mul_add": ("add_f32",), "mf_mul_sub": ("sub_f32",),
             "mf_mul_addsub": ("add_f32", "sub_f32"), "addsub_f32": ("add_f32", "sub_f32")}[r["op"]]
    try:
        for n in names:
            s2.op(n, opnd(r["xa"]), opnd(r["ya"]), set())
        return True
    except s2.Reject:
        return False


class OpsV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v5(21065, 1024, "ops")
        cls.rows_b = rows_v5(7, 1024, "ops")

    def check_rows(self, rows):
        for r in rows:
            self.assertIn(r["overlap"], ALLOWED[r["op"]], r)
            got = second(r)
            if got is None:
                self.assertEqual(list(r), ROW_KEYS + ["error"], r)
                for k in ("result", "written", "status_out"):
                    self.assertIsNone(r[k], r)
                self.assertEqual(r["error"], "unsupported_number", r)
                continue
            self.assertEqual(list(r), ROW_KEYS, r)
            self.assertEqual((r["result"], r["written"], r["status_out"]), got, r)
            self.assertEqual(list(r["result"]), list(KEYS[r["op"]]), r)
            if r["overlap"] == "none":
                self.assertEqual(r["written"], r["result"], r)
            else:
                self.assertNotIn("m", r["written"], r)

    def test_second_method_agrees(self):
        self.check_rows(self.rows)
        self.check_rows(self.rows_b)

    def test_fixed_rows(self):
        n4 = 2 * len(g4.FIXED_OPS)
        fixed = self.rows[:n4 + 2 * len(g5.FIXED_OVERLAP)]
        v4rows = [(op, xm, ym, xa, ya) for op, xm, ym, xa, ya, _, _ in g4.FIXED_OPS for _ in (0, 1)]
        self.assertEqual([(r["op"], r["xm"], r["ym"], r["xa"], r["ya"]) for r in fixed[:n4]], v4rows)
        self.assertTrue(all(r["overlap"] == "none" for r in fixed[:n4]))
        for k, (op, ov, xm, ym, xa, ya, expect, note) in enumerate(g5.FIXED_OVERLAP):
            for j, st in enumerate(("00000", "7ffff")):
                r = fixed[n4 + 2 * k + j]
                self.assertEqual((r["op"], r["overlap"], r["xm"], r["ym"], r["xa"], r["ya"], r["status_in"]),
                                 (op, ov, xm, ym, xa, ya, st), note)
                if isinstance(expect, str):
                    self.assertIsNone(second(r), note)
                else:
                    self.assertEqual(second(r)[0], expect, note)
                    self.assertEqual(r["written"], {k2: v for k2, v in expect.items() if k2 != "m"}, note)

    def test_precedence_resolution(self):
        """The register model, not a key filter: the shared register holds the
        ALU value even when the product equals it bit for bit or differs."""
        res, w, _ = s5.op("mf_mul_add", "m=a", 0x40000000, 0x3F800000, 0x3F800000, 0x3F800000, 0)
        self.assertEqual((res["m"], w), (0x40000000, {"a": 0x40000000}))
        res, w, _ = s5.op("mf_mul_addsub", "m=s", 0x40000000, 0x40400000, 0x40000000, 0x3F800000, 0)
        self.assertEqual(w, {"a": 0x40400000, "s": 0x3F800000})
        with self.assertRaises(ValueError):
            s5.resolve([(9, "alu", "a", 1), (9, "alu", "s", 2)])
        with self.assertRaises(ValueError):
            s5.op("mf_mul_add", "m=s", 0x40000000, 0x3F800000, 0x3F800000, 0x3F800000, 0)

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            op, ov = r["op"], r["overlap"]
            c[op, ov] += 1
            if r["result"] is None:
                if ov != "none" and not mul_ok(r) and alu_ok(r):
                    c[op, "overlap_rej_m_only"] += 1
                continue
            c[op, ov, "ok"] += 1
            if ov != "none":
                c[op, "overlap_ok"] += 1
                m = int(r["result"]["m"], 16)
                c[op, "overlap_m", "zero" if m == 0 else "neg" if m >> 31 else "pos"] += 1
        for op in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            self.assertGreaterEqual(c[op, "overlap_ok"], 48, op)
            for kind in ("zero", "neg", "pos"):
                self.assertGreaterEqual(c[op, "overlap_m", kind], 4, (op, kind))
            self.assertGreaterEqual(c[op, "overlap_rej_m_only"], 8, op)
            self.assertGreaterEqual(c[op, "none", "ok"], 32, op)
        for ov in ("m=a", "m=s"):
            self.assertGreaterEqual(c["mf_mul_addsub", ov, "ok"], 24, ov)
        self.assertGreaterEqual(c["addsub_f32", "none", "ok"], 48)
        self.__class__.counts = c


if __name__ == "__main__":
    unittest.main()
