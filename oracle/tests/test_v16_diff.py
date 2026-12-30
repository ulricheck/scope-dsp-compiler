"""oracle.v16.diff: the v0.15 -> v0.16 difference set (DOMAIN_V16 sections 1 and 3), against oracle/v15/ops.json.

On every row of the v0.15 slice (paired with oracle/v15/ops.json) and on every v0.15 program:
- a row differs only if it is (S1) mul_ssfr with v0.15 unsupported_number, (x, y) in region b or c, and v0.16 ok
  with the round-half-even value, or (F1) a computed shifter op other than BTST whose v0.15 sz was known and whose
  v0.16 sz is unknown, everything else identical;
- a program keeps its status, step count and pc; its final state differs at most in sz (known -> unknown);
- completeness: every v0.15 row whose v0.16 outcome (second method) differs is in the slice;
- R16-1: the v0.15 btst_r rows with p outside 0..127 are in the slice with their v0.15 outcome (F5).
"""
import json
import unittest

from common_v16 import V15_FILE, as_row, data_v16
import generate_v12 as g12
import v16_second as sec

NUM = "unsupported_number"
SZ = 1 << 20


def key(r):
    return json.dumps([r[k] for k in g12.ROW_IN[2:]], sort_keys=True)


def outcome(r):
    return {k: r[k] for k in g12.ROW_OUT}


def without_sz(o):
    o = json.loads(json.dumps(o))
    if o["status"] == "ok":
        o["status_out"] = f"{int(o['status_out'], 16) & ~SZ:06x}"
        o["result"]["unknown"] = [f for f in o["result"]["unknown"] if f != "sz"]
    return o


class DiffV16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d15 = json.loads(V15_FILE.read_text(encoding="utf-8"))
        d = data_v16()
        cls.v15rows, cls.v15progs = d15["rows"], d15["programs"]
        cls.slice = [r for r in d["rows"] if r["tag"].startswith("v15:")]
        cls.pslice = [p for p in d["programs"] if p["tag"].startswith("v15:")]
        idx = {(r["tag"], key(r)): r for r in cls.v15rows}
        cls.pairs = [(idx[(b["tag"][4:], key(b))], b) for b in cls.slice]

    def test_rows(self):
        changed = {"S1": 0, "F1": 0}
        for a, b in self.pairs:
            self.assertEqual(b["tag"], "v15:" + a["tag"])
            if outcome(a) == outcome(b):
                continue
            if a["op"] == "mul_ssfr":
                self.assertEqual((a["status"], b["status"]), (NUM, "ok"), a)
                changed["S1"] += 1
                continue
            self.assertIn(a["op"], sec.SHIFTERS, a)
            self.assertFalse(a["op"].startswith("btst"), a)
            self.assertEqual(without_sz(outcome(a)), without_sz(outcome(b)), a)
            self.assertNotIn("sz", a["result"]["unknown"], a)
            self.assertIn("sz", b["result"]["unknown"], b)
            changed["F1"] += 1
        self.assertGreater(changed["F1"], 100)

    def test_programs(self):
        self.assertEqual(len(self.pslice), len(self.v15progs))
        changed = 0
        for a, b in zip(self.v15progs, self.pslice):
            self.assertEqual(b["tag"], "v15:" + a["tag"])
            for k in ("source", "pm", "state_in", "stop_pc", "max_steps", "status", "steps", "pc"):
                self.assertEqual(a[k], b[k], (k, a["tag"]))
            if a["state_out"] == b["state_out"]:
                continue
            changed += 1
            sa, sb = dict(a["state_out"]), dict(b["state_out"])
            self.assertEqual(int(sa.pop("status"), 16) & ~SZ, int(sb.pop("status"), 16) & ~SZ, a["tag"])
            ua, ub = sa.pop("unknown"), sb.pop("unknown")
            self.assertEqual([f for f in ua if f != "sz"], [f for f in ub if f != "sz"], a["tag"])
            self.assertIn("sz", ub, a["tag"])
            self.assertEqual(sa, sb, a["tag"])
        self.assertGreater(changed, 100)

    def test_complete(self):
        """Every v0.15 row whose v0.16 outcome (second method) differs is in the slice."""
        have = {key(r) for r in self.slice}
        n = 0
        for a in self.v15rows:
            ins, m = g12.machine(a)
            out = as_row(sec.run(ins, m, m["unknown"]))
            if out != outcome(a):
                n += 1
                self.assertIn(key(a), have, a)
        self.assertGreater(n, 100)

    def test_r16_1_rows_restored(self):
        """R16-1: the btst_r rows with p outside 0..127 are in the slice, unchanged from v0.15 (F5, sz known)."""
        f5 = [(a, b) for a, b in self.pairs if a["op"] == "btst_r"
              and not 0 <= sec.s12.s32(int(a["in"]["R" + str(a["ry"])], 16)) <= 127]
        self.assertGreaterEqual(len(f5), 2)
        for a, b in f5:
            self.assertEqual(outcome(a), outcome(b), a)


if __name__ == "__main__":
    unittest.main()
