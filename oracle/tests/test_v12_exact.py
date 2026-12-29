"""oracle.v12.exact: lab.v12ops.v1 rows (DOMAIN_V12 sections 1-4).

- key order, hex widths, `in` = R/X of exactly the registers read plus
  `unknown`, `result` = R/X of the written registers plus `unknown`, names in
  Status order, canonical form (no flag both set and unknown);
- the hand rows (asserted in the generator) are present and unchanged;
- every row equals the second method (tests/v12_second.py: integer formulas
  for L1-L10, v11_exact for the rest, brute force over the unknown flags);
- error rows: unknown is not reported and nothing is written.
"""
import unittest

from common_v12 import rows_v12
import generate_v12 as g12
import v11_exact as v11
import v12_second as sec

NAMES = list(sec.FLAGS)


def expected(row):
    ins, m = g12.machine(row)
    return sec.run(ins, m, int(m["unknown"]))


def as_row(out):
    if out[0] == "err":
        return {"status": out[1], "computed": None, "result": None, "dag_out": None, "dm_out": None,
                "status_out": None}
    _, computed, result, st, unk, dag_out, dm_out = out
    res = {}
    for k in sorted(result):
        r, x = result[k]
        res[f"R{k}"], res[f"X{k}"] = f"{r:08x}", f"{x:02x}"
    res["unknown"] = unk
    return {"status": "ok", "computed": computed, "result": res,
            "dag_out": {k: f"{v:08x}" for k, v in dag_out.items()},
            "dm_out": {f"{a:08x}": f"{v:08x}" for a, v in sorted(dm_out.items())}, "status_out": f"{st:06x}"}


class ExactV12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v12()

    def test_keys_and_widths(self):
        keys = list(g12.ROW_IN + g12.ROW_OUT)
        for r in self.rows:
            self.assertEqual(list(r), keys)
            self.assertEqual(len(r["mode1"]), 8)
            self.assertEqual(len(r["status_in"]), 6)
            ins, m = g12.machine(r)
            want = []
            for k in sorted(v11.reads(ins)):
                want += [f"R{k}", f"X{k}"]
            self.assertEqual(list(r["in"]), want + ["unknown"], r)
            u = r["in"]["unknown"]
            self.assertEqual(u, [f for f in NAMES if f in u], r)
            if r["tag"] == "rule:A12-1" or (r["tag"] == "hand" and int(r["status_in"], 16) & m["unknown"]):
                self.assertNotEqual(int(r["status_in"], 16) & m["unknown"], 0, r)
                self.assertEqual(r["status"], "unsupported_state", r)
            else:
                self.assertEqual(int(r["status_in"], 16) & m["unknown"], 0, r)
            if r["status"] == "ok":
                self.assertEqual(list(r["result"])[-1], "unknown", r)
                uo = r["result"]["unknown"]
                self.assertEqual(uo, [f for f in NAMES if f in uo], r)
                mask = sum(sec.BIT[f] for f in uo)
                self.assertEqual(int(r["status_out"], 16) & mask, 0, r)
                for k in r["result"]:
                    if k != "unknown":
                        self.assertEqual(len(r["result"][k]), 8 if k[0] == "R" else 2)
            else:
                self.assertIsNone(r["result"], r)
                self.assertIsNone(r["status_out"], r)

    def test_hand_rows(self):
        hand = [r for r in self.rows if r["tag"] == "hand"]
        self.assertEqual(len(hand), len(g12.HAND))
        for r, (inp, exp, note) in zip(hand, g12.HAND):
            for k in g12.ROW_IN[2:]:
                self.assertEqual(r[k], inp[k], note)
            g12.check(0, note, r, exp)

    def test_second_method(self):
        n = 0
        for r in self.rows:
            got = {k: r[k] for k in g12.ROW_OUT}
            self.assertEqual(got, as_row(expected(r)), r)
            n += 1
        self.assertEqual(n, len(self.rows))

    def test_false_condition_changes_nothing(self):
        for r in self.rows:
            if r["status"] == "ok" and not r["computed"]:
                self.assertEqual(r["status_out"], r["status_in"], r)
                self.assertEqual(r["result"], {"unknown": r["in"]["unknown"]}, r)

    def test_lifted_rows_need_the_formulas(self):
        """Every lifted row is rejected by v0.11 and accepted by the second method's formulas."""
        lifted = [r for r in self.rows if r["tag"].endswith(":lifted")]
        self.assertGreater(len(lifted), 500)
        for r in lifted:
            ins, m = g12.machine(r)
            with self.assertRaises(v11.Rejected, msg=r):
                v11.execute(ins, m)
            self.assertEqual(expected(r)[0], "ok", r)


    def test_rulings(self):
        """O12-1: a carry op that executes with ac unknown is unsupported_state; O12-2: a known 1 into an
        unknown sticky flag is a known 1; A12-1: non-canonical input is unsupported_state."""
        o1 = [r for r in self.rows if r["tag"] == "rule:O12-1"]
        self.assertTrue(any(r["status"] == "unsupported_state" for r in o1))
        self.assertTrue(any(r["status"] == "ok" and not r["computed"] for r in o1))
        for r in self.rows:
            if r["op"] in ("add_ci_i32", "sub_ci_i32") and "ac" in r["in"]["unknown"]:
                self.assertFalse(r["status"] == "ok" and r["computed"], r)
        known1 = [r for r in self.rows if r["status"] == "ok" and "aos" in r["in"]["unknown"]
                  and "aos" not in r["result"]["unknown"]]
        self.assertTrue(known1)
        for r in known1:
            self.assertTrue(int(r["status_out"], 16) & sec.BIT["aos"], r)
        self.assertGreaterEqual(sum(r["tag"] == "rule:A12-1" for r in self.rows), 6)


if __name__ == "__main__":
    unittest.main()
