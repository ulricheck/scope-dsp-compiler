"""oracle.a8v11.rows: lab.a8v11.v1 (A8V11-SCHEMA.md).

- the committed file is the generator's output (--check);
- keys and widths; every source row of lab.a8kernels.v1 (oracle/a8/*.tsv),
  lab.a8v9.v1 and lab.a8v10.v1 appears with MODE1 = 0x00010000 and the
  same outcome (a8v10: the edge chains and every 4th drawn chain);
- each MODE1 = 0x00010000 row has its 0x00000000 twin with the same inputs;
- rows with carried bits (IRPTEN | NESTM, or all carried and reserved bits)
  equal the row with only RND32 of that MODE1;
- each required-0 bit gives one rejected row per kernel (unsupported_state
  at 0x00009000);
- MODE1 = 0 changes the outputs of float kernels and never those of the
  integer kernels.
"""
import json
import subprocess
import sys
import unittest

from common_a8v11 import D, ORACLE, OUT_KEYS, ROWS, Z, committed, expect
import generate_a8v11 as g
import v11_exact as v11

INTEGER = ("iclamp", "phase64", "field12", "flagrot")


def mode_key(r):
    return (r["family"], r["kernel"], r["chain"], r["seq"], json.dumps(r["inputs"], sort_keys=True))


class RowsA8V11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = committed()

    def test_generator_reproduces(self):
        p = subprocess.run([sys.executable, "-I", "-B", str(ORACLE / "generate_a8v11.py"), "--check", str(ROWS)],
                           capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr.decode())

    def test_keys(self):
        for r in self.rows:
            self.assertEqual(tuple(r), g.ROW_KEYS)
            self.assertEqual(len(r["mode1"]), 8)
            self.assertIn(r["outcome"], ("ok", "ok_or_rejected", "rejected"))
            if r["outcome"] == "rejected":
                self.assertIsNone(r["out"])
                self.assertIn(r["reject_pc"], ("any", "00009000"))
            for v in (r["out"] or {}).values():
                self.assertEqual(len(v), 8)

    def test_sources_under_default(self):
        mine = {}
        for r in self.rows:
            if r["mode1"] == "00010000":
                mine[(r["family"], r["kernel"], r["chain"], r["seq"])] = r
        n = 0
        for kernel in g.A8_NAMES:
            for idx, tag, inputs, exp in g.read_tsv(kernel):
                r = mine[("a8", kernel, f"{kernel}.r{idx}", 0)]
                self.assertEqual((r["inputs"], g.a8_expect(r)), (inputs, exp))
                n += 1
        for family, names in (("a8v9", g.A9_NAMES), ("a8v10", g.A10_NAMES)):
            src = json.loads((ORACLE / family / "rows.json").read_text(encoding="utf-8"))["rows"]
            seen = 0
            for s in src:
                r = mine.get((family, s["kernel"], s["chain"], s["seq"]))
                if r is None:
                    self.assertEqual(family, "a8v10")
                    self.assertFalse(s["tag"].startswith("edge:"))
                    continue
                self.assertEqual([r[k] for k in ("inputs",) + OUT_KEYS], [s[k] for k in ("inputs",) + OUT_KEYS])
                seen += 1
            self.assertGreaterEqual(seen, len(src) // (1 if family == "a8v9" else 5))
            n += seen
        self.assertGreater(n, 3000)

    def test_twins_and_carried(self):
        by = {}
        for r in self.rows:
            if r["tag"] != "mode1:required0":
                by.setdefault(mode_key(r), {})[int(r["mode1"], 16)] = r
        twins = carried = differ = 0
        for k, g_ in by.items():
            if D in g_ and g_[D]["seq"] == 0:
                self.assertIn(Z, g_, k)
                twins += 1
            for m, r in g_.items():
                if m not in (D, Z):
                    self.assertEqual(m & v11.REQUIRED_ZERO, 0)
                    self.assertEqual(expect(r), expect(g_[m & v11.RND32]), (k, hex(m)))
                    carried += 1
            if Z in g_ and D in g_ and expect(g_[Z]) != expect(g_[D]):
                differ += 1
                self.assertNotIn(k[1], INTEGER)
        self.assertGreater(twins, 2500)
        self.assertGreater(carried, 800)
        self.assertGreater(differ, 300)
        kernels_differ = {k[1] for k, g_ in by.items() if Z in g_ and D in g_ and expect(g_[Z]) != expect(g_[D])}
        self.assertTrue({"clip_knee", "comp_knee", "biquad", "ms_width", "smooth8", "decay_nest", "shaper2",
                         "q31_pan", "quant", "fir8", "blockgain", "comb"} <= kernels_differ, kernels_differ)

    def test_o11_1_rows(self):
        """DOMAIN_V11 section 3.2 ruling: the 40-bit products of exactly
        +-(2^31 - 1/2) make FIX unsupported_number under RND32 = 0."""
        sel = [r for r in self.rows if r["tag"] == "edge:o11_1"]
        self.assertEqual(sorted((r["kernel"], r["chain"], r["mode1"]) for r in sel),
                         sorted((k, f"{k}.o11_{j}", m) for k in ("q31_pan", "quant") for j in (0, 1)
                                for m in ("00000000", "00010000")))
        for r in sel:
            self.assertEqual((r["outcome"], r["error"]), ("rejected", "unsupported_number"))
        import a8v11_exact as k11
        f = k11.F(Z)
        self.assertEqual(f.mul(f.float_((0x55555555, 0)), (0x3FC00000, 0)), (0x4EFFFFFF, 0xFF))
        self.assertEqual(f.mul((0x477FFF00, 0), (0x47000080, 0)), (0x4EFFFFFF, 0xFF))

    def test_required_zero(self):
        req = [r for r in self.rows if r["tag"] == "mode1:required0"]
        kernels = set(g.A8_NAMES + g.A9_NAMES + g.A10_NAMES)
        self.assertEqual(len(req), 4 * len(kernels))
        for bit in v11.REQUIRED_BITS.values():
            sel = [r for r in req if int(r["mode1"], 16) == bit | D]
            self.assertEqual({r["kernel"] for r in sel}, kernels)
            for r in sel:
                self.assertEqual((r["outcome"], r["error"], r["reject_pc"]), ("rejected", "unsupported_state",
                                                                               "00009000"))
        self.assertFalse([r for r in self.rows if int(r["mode1"], 16) & v11.REQUIRED_ZERO and
                          r["tag"] != "mode1:required0"])


if __name__ == "__main__":
    unittest.main()
