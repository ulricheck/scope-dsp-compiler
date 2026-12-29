"""oracle.v12.v11: DOMAIN_V12 section 5 against the frozen v0.11 reference.

- the regression slice (tag v11:*) is every row of the pinned v0.11 output
  (seed 21065, count 1024) that v0.11 does not reject with unsupported_number
  or unsupported_state, with the inputs unchanged and unknown empty, and its
  outcome equals v11_exact's (unknown empty in the result);
- the same holds for the v0.11 output of seed 7 and for every row of the
  v0.12 file that has unknown empty: wherever v0.11 returns something other
  than unsupported_number / unsupported_state, v0.12 agrees;
- every v0.11 row v0.12 changes is a lifted case (tag classes L1-L10).
"""
import unittest

from common_v11 import rows_v11
from common_v12 import rows_v12
import generate_v11 as g11
import generate_v12 as g12
import v11_exact as v11
import v12_exact as v12

EXCLUDED = ("unsupported_number", "unsupported_state")


def v11_outcome(row):
    ins, m = g12.machine(row)
    try:
        out = v11.execute(ins, m)
    except v11.Rejected as e:
        return {"status": e.error, "computed": None, "result": None, "dag_out": None, "dm_out": None,
                "status_out": None}
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = f"{r:08x}", f"{x:02x}"
    res["unknown"] = []
    return {"status": "ok", "computed": out["computed"], "result": res,
            "dag_out": {k: f"{v:08x}" for k, v in out["dag_out"].items()},
            "dm_out": {f"{a:08x}": f"{v:08x}" for a, v in sorted(out["dm_out"].items())},
            "status_out": f"{out['status']:06x}"}


class V11Agreement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v12()

    def test_slice_is_the_v11_output(self):
        old = [r for r in rows_v11() if r["status"] not in EXCLUDED]
        sl = [r for r in self.rows if r["tag"].startswith("v11:")]
        self.assertEqual(len(sl), len(old))
        self.assertGreater(len(sl), 3000)
        for a, b in zip(old, sl):
            self.assertEqual(b["tag"], "v11:" + a["tag"])
            self.assertIsNone(b["source"])
            for k in g11.ROW_IN[1:]:
                self.assertEqual(b[k], dict(a["in"], unknown=[]) if k == "in" else a[k], k)
            want = {k: a[k] for k in g11.ROW_OUT}
            if a["status"] == "ok":
                want["result"] = dict(a["result"], unknown=[])
            self.assertEqual({k: b[k] for k in g12.ROW_OUT}, want, a)

    def test_slice_against_v11_exact(self):
        for r in self.rows:
            if r["tag"].startswith("v11:"):
                self.assertEqual({k: r[k] for k in g12.ROW_OUT}, v11_outcome(r), r)

    def test_section5_other_seed(self):
        n = 0
        for a in rows_v11(7, 400):
            ins, m = g12.machine(dict(a, **{"in": dict(a["in"], unknown=[])}))
            want = v11_outcome(dict(a, **{"in": dict(a["in"], unknown=[])}))
            if want["status"] in EXCLUDED:
                continue
            inp = dict(g12.v11_input(a))
            self.assertEqual({k: v for k, v in g12.op_row(inp).items() if k in g12.ROW_OUT}, want, a)
            n += 1
        self.assertGreater(n, 1000)

    def test_section5_every_known_row(self):
        changed = 0
        for r in self.rows:
            if r["in"]["unknown"]:
                continue
            want = v11_outcome(r)
            got = {k: r[k] for k in g12.ROW_OUT}
            if want["status"] in EXCLUDED:
                if got != want:
                    changed += 1
                    self.assertTrue(r["tag"].endswith(":lifted") or r["tag"] in ("hand", "draw")
                                    or r["tag"].startswith(("obs:", "unk:", "cond:")), r)
                continue
            self.assertEqual(got, want, r)
        self.assertGreater(changed, 500)

    def test_unknown_empty_on_v11_domain(self):
        for r in self.rows:
            if r["status"] == "ok" and not r["in"]["unknown"] and v11_outcome(r)["status"] == "ok":
                self.assertEqual(r["result"]["unknown"], [], r)


if __name__ == "__main__":
    unittest.main()
