"""oracle.v17.diff: the v0.16 -> v0.17 difference set (DOMAIN_V17: no v0.16 op or flag rule changes), against
oracle/v16/ops.json.

- every row of the v0.16 slice (settling = false) has the v0.16 outcome unchanged, MODE1 unchanged and the flag
  clear;
- completeness: every v0.16 row, run through the v0.17 second method with settling = false, keeps its outcome
  (so the slice holds every changed row: none);
- every T row (a v0.16 instruction with settling = true) is the v0.16 outcome with the flag cleared if the op is
  settling-safe, and unsupported_state otherwise, unless the v0.16 error is unsupported or bad_register (R17-1);
- every v0.16 program keeps its status, step count, pc and final state; the states gain mode1_settling = false.
"""
import json
import unittest

from common_v17 import V16_FILE, as_row, data_v17
import generate_v12 as g12
import v17_exact as v17
import v17_second as sec

US = "unsupported_state"


def key(r):
    return json.dumps([r[k] for k in g12.ROW_IN[2:]], sort_keys=True)


def outcome(r, keys=g12.ROW_OUT):
    return {k: r[k] for k in keys}


class DiffV17(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d16 = json.loads(V16_FILE.read_text(encoding="utf-8"))
        d = data_v17()
        cls.v16rows, cls.v16progs = d16["rows"], d16["programs"]
        cls.slice = [r for r in d["rows"] if r["tag"].startswith("v16:")]
        cls.trows = [r for r in d["rows"] if r["tag"].startswith("T:")]
        cls.pslice = [p for p in d["programs"] if p["tag"].startswith("v16:")]
        cls.idx = {key(r): r for r in cls.v16rows}                 # equal inputs have equal outcomes
        cls.tidx = {(r["tag"], key(r)): r for r in cls.v16rows}

    def test_rows_unchanged(self):
        self.assertGreater(len(self.slice), 600)
        for b in self.slice:
            a = self.tidx[(b["tag"][4:], key(b))]
            self.assertFalse(b["settling"])
            self.assertEqual(outcome(a), outcome(b), b)
            if b["status"] == "ok":
                self.assertEqual((b["mode1_out"], b["settling_out"]), (b["mode1"], False), b)

    def test_complete(self):
        for a in self.v16rows:
            ins, m = g12.machine(a)
            m["settling"] = False
            out = sec.row(ins, m, False, as_row)
            self.assertEqual(outcome(out), outcome(a), a)

    def test_settling_rows(self):
        self.assertGreater(len(self.trows), 200)
        ops = set()
        for t in self.trows:
            a = self.idx[key(t)]
            self.assertTrue(t["settling"])
            self.assertEqual(t["tag"], "T:" + a["op"])
            ops.add(a["op"])
            if v17.settling_safe(a["op"]):
                self.assertEqual(outcome(t), outcome(a), t)
                if t["status"] == "ok":
                    self.assertFalse(t["settling_out"], t)
            elif a["status"] in ("unsupported", "bad_register"):
                self.assertEqual(outcome(t), outcome(a), t)             # R17-1
            else:
                self.assertEqual(t["status"], US, t)
        self.assertEqual(ops, {r["op"] for r in self.v16rows})

    def test_programs(self):
        self.assertEqual(len(self.pslice), len(self.v16progs))
        for a, b in zip(self.v16progs, self.pslice):
            self.assertEqual(b["tag"], "v16:" + a["tag"])
            for k in ("source", "pm", "stop_pc", "max_steps", "status", "steps", "pc"):
                self.assertEqual(a[k], b[k], (k, a["tag"]))
            for s16, s17 in ((a["state_in"], b["state_in"]), (a["state_out"], b["state_out"])):
                self.assertFalse(s17["mode1_settling"])
                self.assertEqual({k: v for k, v in s17.items() if k != "mode1_settling"}, s16, a["tag"])


if __name__ == "__main__":
    unittest.main()
