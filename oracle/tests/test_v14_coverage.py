"""oracle.v14.coverage: DOMAIN_V14 section 4 coverage of lab.v14ops.v1, each case recomputed from the inputs.

- G1 (or_ashift_r) and G2 (ashift_i, or_ashift_i): for n = 1, 2, 30, 31, x just inside and just outside the
  signed range, positive and negative (sv 0 / 1); n >= 32 with x = 0 and x != 0; n = 0; n < 0; n <= -32;
  the OR'ed register 0 and != 0. For G2, |n| >= 32 stays outside the V10 domain (unsupported_number; v0.14 is
  flags only). sv equals that of ashift_r on the same x and n.
- G3: discarded overflowing products of each sign pair with STKY mvs, mus, mis = 0 and = 1 before: mn = the
  sign, mv = 1, mu = mi = 0, mvs = 1, mus and mis unchanged; the non-overflowing, written and RND32 = 1 cases
  equal v0.13.
- the v0.13 slice: a regression sample of unchanged rows from every v0.13 tag.
"""
import collections
import json
import unittest

from common_v14 import V13_FILE, data_v14, flags
import generate_v12 as g12
import v13_exact as v13
import v14_exact as v14

SIGN = 0x80000000


def s32(v):
    return v - (1 << 32) if v & SIGN else v


def s12(v):
    return v - 4096 if v & 0x800 else v


def sv_exact(x, n):
    return int(n > 0 and not -(1 << 31) <= s32(x) * (1 << min(n, 40)) < (1 << 31))


def sv_of(r):
    return flags(r["status_out"], r["result"]["unknown"], ["sv"])["sv"]


def count_of(r):
    return s32(int(r["in"]["R1"], 16)) if r["op"].endswith("_r") else s12(int(r["imm"], 16))


class CoverageV14(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v14()
        cls.rows = d["rows"]
        cls.by = collections.defaultdict(list)
        for r in cls.rows:
            cls.by[r["tag"].split(":")[0] if r["tag"].startswith("v13:") else r["tag"]].append(r)

    def shifter_cases(self, ops, prefix):
        seen = set()
        for t, rows in self.by.items():
            if not t.startswith(prefix):
                continue
            for r in rows:
                if r["op"] not in ops:
                    continue
                x, n = int(r["in"]["R0"], 16), count_of(r)
                z = int(r["in"]["R2"], 16) if r["op"].startswith("or_") else None
                if r["status"] != "ok":
                    self.assertTrue(r["op"].endswith("_i") and abs(n) >= 32, r)
                    self.assertEqual(r["status"], "unsupported_number", r)
                    seen.add(("outside", n >= 32, x != 0))
                    continue
                self.assertEqual(sv_of(r), sv_exact(x, n), r)
                if 1 <= n <= 31:
                    lim = 1 << (31 - n)
                    side = {lim - 1: "in_pos", lim: "out_pos", (-lim) & 0xFFFFFFFF: "in_neg",
                            (-lim - 1) & 0xFFFFFFFF: "out_neg"}.get(x)
                    if side:
                        seen.add((n, side))
                        self.assertEqual(sv_of(r), int(side.startswith("out")), r)
                elif n >= 32:
                    seen.add(("ge32", x != 0))
                elif n == 0:
                    seen.add("n0")
                elif n <= -32:
                    seen.add("le_m32")
                else:
                    seen.add("neg")
                if z is not None:
                    seen.add(("z", z != 0, sv_of(r)))
        return seen

    def test_g1(self):
        seen = self.shifter_cases(("or_ashift_r",), "G1:")
        for n in (1, 2, 30, 31):
            for side in ("in_pos", "out_pos", "in_neg", "out_neg"):
                self.assertIn((n, side), seen)
        self.assertLessEqual({("ge32", False), ("ge32", True), "n0", "neg", "le_m32", ("z", False, 0),
                              ("z", False, 1), ("z", True, 0), ("z", True, 1)}, seen)

    def test_g2(self):
        seen = self.shifter_cases(("ashift_i", "or_ashift_i"), "G2:")
        for n in (1, 2, 30, 31):
            for side in ("in_pos", "out_pos", "in_neg", "out_neg"):
                self.assertIn((n, side), seen)
        self.assertLessEqual({"n0", "neg", ("z", False, 0), ("z", False, 1), ("z", True, 0), ("z", True, 1),
                              ("outside", True, False), ("outside", True, True), ("outside", False, True)}, seen)
        for op in ("ashift_i", "or_ashift_i"):
            self.assertTrue(any(r["op"] == op and r["status"] == "ok" for r in self.by["G2:sv1"]), op)

    def test_g1_equals_ashift(self):
        sv = {(r["in"]["R0"], r["in"]["R1"]): sv_of(r) for r in self.by["nc:ashift_r"]}
        n = 0
        for t in ("G1:sv1", "G1:sv0", "G1:nle0", "G1:le_m32"):
            for r in self.by[t]:
                k = (r["in"]["R0"], r["in"]["R1"])
                if k in sv:
                    self.assertEqual(sv_of(r), sv[k], r)
                    n += 1
        self.assertGreater(n, 100)

    def test_g3(self):
        seen = set()
        for t in ("G3:pos", "G3:neg"):
            for r in self.by[t]:
                self.assertEqual(r["status"], "ok", r)
                xm, ym = int(r["in"]["R0"], 16), int(r["in"]["R4"], 16)
                neg = (xm ^ ym) >> 31
                self.assertEqual(t, "G3:neg" if neg else "G3:pos")
                fi = flags(r["status_in"], r["in"]["unknown"], ["mvs", "mus", "mis"])
                fo = flags(r["status_out"], r["result"]["unknown"], ["mn", "mv", "mu", "mi", "mvs", "mus", "mis"])
                self.assertEqual(fo, dict(mn=neg, mv=1, mu=0, mi=0, mvs=1, mus=fi["mus"], mis=fi["mis"]), r)
                for f in ("mvs", "mus", "mis"):
                    seen.add((xm >> 31, ym >> 31, f, fi[f]))
        for sx in (0, 1):
            for sy in (0, 1):
                for f in ("mvs", "mus", "mis"):
                    for v in (0, 1, "U"):
                        self.assertIn((sx, sy, f, v), seen)

    def test_unchanged_neighbours(self):
        """nc:* rows equal v0.13 (v13_exact) exactly."""
        n = 0
        for t, rows in self.by.items():
            if not t.startswith("nc:"):
                continue
            for r in rows:
                ins, m = g12.machine(r)
                try:
                    o = v13.execute(ins, m)
                    self.assertEqual((r["status"], int(r["status_out"], 16), v14.mask_of(r["result"]["unknown"])),
                                     ("ok", o["status"], o["unknown"]), r)
                except v13.Rejected as e:
                    self.assertEqual(r["status"], e.error, r)
                n += 1
        for t in ("nc:overflow_written", "nc:no_overflow", "nc:rnd32_1", "nc:imm", "nc:ashift_r"):
            self.assertTrue(self.by[t], t)
        self.assertTrue(all(r["status"] == "unsupported_number" for r in self.by["nc:overflow_written"]))
        self.assertGreater(n, 400)

    def test_regression_sample(self):
        v13rows = json.loads(V13_FILE.read_text(encoding="utf-8"))["rows"]
        tags = {r["tag"] for r in v13rows}
        slice_tags = {r["tag"][4:] for r in self.by["v13"]}
        self.assertEqual(slice_tags, tags)
        self.assertGreater(len(self.by["v13"]), 1500)


if __name__ == "__main__":
    unittest.main()
