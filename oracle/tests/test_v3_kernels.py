"""oracle.v3.kernels: every kernel row re-derived from V3-KERNELS.md by the second method."""
import unittest

from common_v3 import rows_v3
import generate_v3 as g3
import v3_second as m2

STATEFUL = {"onepole": "y1", "phase_acc": "phase", "phase_u32": "phase", "graph_fb_comb": "z"}
SLOTS = {
    "gain_f32": ["a", "b"], "attenuverter": ["in", "att"], "gain_q31": ["in", "vol"],
    "mixer2": ["a", "b", "level"], "muladd": ["a", "b", "c"], "onepole": ["x", "k", "y1"],
    "phase_acc": ["dp", "phase"], "phase_u32": ["dp", "phase"],
    "graph_att_mix": ["in1", "att1", "in2", "att2", "level"],
    "graph_att_mix_const": ["in1", "att1", "in2", "att2"], "graph_fb_comb": ["x", "g", "z"],
}
KEYS = ["kernel", "inputs", "out", "state", "status_out_00000", "status_out_7ffff"]


def expected(row):
    i = {k: int(v, 16) for k, v in row["inputs"].items()}
    outs = []
    for start in (set(), set(m2.ORDER)):
        try:
            o, s, fl = m2.kernel(row["kernel"], i, set(start))
        except m2.Reject as e:
            return {"error": e.error}
        outs.append((o, s, fl))
    (o, s, f0), (o1, s1, f1) = outs
    assert (o, s) == (o1, s1)
    return {"out": f"{o:08x}", "state": None if s is None else f"{s:08x}",
            "status_out_00000": f"{m2.to_mask(f0):05x}", "status_out_7ffff": f"{m2.to_mask(f1):05x}"}


class KernelsV3(unittest.TestCase):
    def test_rows(self):
        for seed in (21065, 5):
            for row in rows_v3(seed, 1024, "kernels"):
                self.assertEqual(list(row["inputs"]), SLOTS[row["kernel"]], row)
                exp = expected(row)
                if "error" in exp:
                    self.assertEqual(list(row), KEYS + ["error"], row)
                    self.assertEqual(row["error"], exp["error"], row)
                    self.assertTrue(all(row[k] is None for k in KEYS[2:]), row)
                else:
                    self.assertEqual(list(row), KEYS, row)
                    self.assertEqual({k: row[k] for k in KEYS[2:]}, exp, row)
                    if row["kernel"] in STATEFUL:
                        self.assertEqual(row["state"], row["out"])     # every stateful kernel stores o
                    else:
                        self.assertIsNone(row["state"])

    def test_fixed_rows_first(self):
        rows = rows_v3(21065, 22, "kernels")
        fixed = [(k, i) for k, i, _, _ in g3.FIXED_KERNELS]
        self.assertEqual([(r["kernel"], r["inputs"]) for r in rows[:len(fixed)]], fixed)
        for r, (_, _, expect, _) in zip(rows, g3.FIXED_KERNELS):
            self.assertEqual(r["out"] if r["out"] else "reject", expect if not expect.startswith("reject") else "reject")

    def test_coverage(self):
        rows = rows_v3(21065, 1024, "kernels")
        per = {}
        for r in rows:
            per.setdefault(r["kernel"], []).append(r)
        self.assertEqual(set(per), set(SLOTS))
        for k, rs in per.items():
            ok = [r for r in rs if r["out"] is not None]
            self.assertGreater(len(ok), 60, k)
        rej = sum(1 for r in rows if r["out"] is None)
        self.assertGreater(rej, 50)
        # phase_acc: both paths often. PASS path leaves an = sign(s) = 0 and az = 0;
        # wrap path leaves COMP flags (an = 0, az = 0) too, so distinguish by value.
        wrap = nowrap = 0
        for r in per["phase_acc"]:
            if r["out"] is None:
                continue
            ph = int(r["inputs"]["phase"], 16)
            o = int(r["out"], 16)
            s = m2.add_f32(ph, int(r["inputs"]["dp"], 16))
            if s >= 0x3F800000:
                wrap += 1
                self.assertEqual(o, m2.sub_f32(s, 0x3F800000))
            else:
                nowrap += 1
                self.assertEqual(o, s)
        self.assertTrue(wrap > 30 and nowrap > 30, (wrap, nowrap))
        carry = sum(1 for r in per["phase_u32"] if int(r["status_out_00000"], 16) & 0x8)
        self.assertTrue(20 < carry < len(per["phase_u32"]) - 20, carry)

    def test_v031_zero_gains_and_ties(self):
        """D-021: per mul kernel, >= 8 in-domain rows with a +0 gain/att/level/k/g/z,
        >= 3 in-domain rows with an exact tie in some float op, and rejected -0 rows."""
        import v3_exact as v3
        ties = []
        orig = m2.op

        def traced(name, x, y, flags):
            if name in ("mul_f32", "add_f32", "sub_f32"):
                try:
                    a, b = v3.value_n0(x), v3.value_n0(y)
                    if v3.is_tie({"mul_f32": a * b, "add_f32": a + b, "sub_f32": a - b}[name]):
                        ties.append(name)
                except v3.Rejected:
                    pass
            return orig(name, x, y, flags)
        zero_ok, zero_rej, tie_ok = {}, 0, {}
        m2.op = traced
        try:
            for r in rows_v3(21065, 1024, "kernels"):
                k = r["kernel"]
                if k not in g3.ZERO_SLOTS:
                    continue
                zslots = [s for s, _ in g3.ZERO_SLOTS[k]]
                hit = any(r["inputs"][s] == "00000000" for s in zslots)
                if hit and r["out"] is not None:
                    zero_ok[k] = zero_ok.get(k, 0) + 1
                ties.clear()
                try:
                    m2.kernel(k, {s: int(v, 16) for s, v in r["inputs"].items()}, set())
                except m2.Reject as e:
                    zero_rej += e.cls == "neg_zero"
                if ties and r["out"] is not None:
                    tie_ok[k] = tie_ok.get(k, 0) + 1
        finally:
            m2.op = orig
        self.assertEqual(set(g3.ZERO_SLOTS), set(g3.MUL_KERNELS))
        for k in g3.MUL_KERNELS:
            self.assertGreaterEqual(zero_ok.get(k, 0), 8, (k, zero_ok))
            self.assertGreaterEqual(tie_ok.get(k, 0), 3, (k, tie_ok))
        self.assertGreaterEqual(zero_rej, 8)

    def test_vcv_ranges(self):
        from fractions import Fraction
        import v3_exact as v3
        n_fixed = len(g3.FIXED_KERNELS)
        for r in rows_v3(21065, 1024, "kernels")[n_fixed:]:
            i = {k: int(v, 16) for k, v in r["inputs"].items()}
            if r["kernel"] == "phase_acc":
                self.assertTrue(0 < v3.f32_value(i["dp"]) < Fraction(1, 10), r)
                self.assertTrue(0 <= v3.f32_value(i["phase"]) < 1, r)
            if r["kernel"] == "onepole":
                self.assertTrue(0 <= v3.f32_value(i["k"]) < 1, r)        # k = +0 is in domain (v0.3.1)
                for s in ("x", "y1"):
                    self.assertTrue(abs(v3.f32_value(i[s])) <= 10, r)
            if r["kernel"] == "gain_q31":
                self.assertTrue(0 <= i["vol"] <= 0x7FFFFFFF, r)


if __name__ == "__main__":
    unittest.main()
