"""oracle.v15.diff: the v0.14 -> v0.15 difference set (DOMAIN_V15 section 5), against oracle/v14/ops.json.

On every row of the v0.14 slice (paired with oracle/v14/ops.json) and on every v0.14 program:
- where v0.14 returns anything other than unsupported_number, v0.15 is identical;
- where they differ, v0.14 returns unsupported_number and the row is H1 (mul_f32 or a written mf_mul_*,
  RND32 = 0, nonzero N0_40 multiplier operands whose product overflows; tests/v15_second.h1_overflow), v0.15
  returns ok with no unknown flag written and R[rn] = +-Inf; for a program, v0.14 stops with
  unsupported_number at an H1 instruction (its pc) and v0.15 gets past it;
- completeness: every v0.14 row whose v0.15 outcome (second method, not the generator) differs is in the slice,
  and every differing row is H1.
"""
import json
import unittest

from common_v15 import V14_FILE, as_row, data_v15
import generate_v12 as g12
import generate_v13 as g13
import v15_second as sec

NUM = "unsupported_number"


def key(r):
    return json.dumps([r[k] for k in g12.ROW_IN[2:]], sort_keys=True)


def outcome(r):
    return {k: r[k] for k in g12.ROW_OUT}


class DiffV15(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d14 = json.loads(V14_FILE.read_text(encoding="utf-8"))
        d = data_v15()
        cls.v14rows, cls.v14progs = d14["rows"], d14["programs"]
        cls.slice = [r for r in d["rows"] if r["tag"].startswith("v14:")]
        cls.pslice = [p for p in d["programs"] if p["tag"].startswith("v14:")]
        idx = {(r["tag"], key(r)): r for r in cls.v14rows}
        cls.pairs = [(idx[(b["tag"][4:], key(b))], b) for b in cls.slice]

    def assert_h1(self, a, b):
        self.assertEqual(a["status"], NUM, (a, b))
        self.assertEqual(b["status"], "ok", (a, b))
        ins, m = g12.machine(a)
        self.assertTrue(sec.h1_overflow(ins, m), a)
        self.assertIn(b["result"][f"R{a['rn']}"], ("7f800000", "ff800000"), b)
        self.assertEqual(b["result"][f"X{a['rn']}"], "00", b)
        for f in ("mn", "mv", "mu", "mi", "mvs"):
            self.assertNotIn(f, b["result"]["unknown"], b)

    def test_rows(self):
        changed = 0
        for a, b in self.pairs:
            self.assertEqual(b["tag"], "v14:" + a["tag"])
            if outcome(a) != outcome(b):
                self.assert_h1(a, b)
                changed += 1
            elif a["status"] == NUM:
                ins, m = g12.machine(a)
                self.assertFalse(sec.h1_overflow(ins, m) and sec.h1(ins, m), a)
        self.assertGreater(changed, 20)

    def test_programs(self):
        self.assertEqual(len(self.pslice), len(self.v14progs))
        changed = 0
        for a, b in zip(self.v14progs, self.pslice):
            self.assertEqual(b["tag"], "v14:" + a["tag"])
            for k in ("source", "pm", "state_in", "stop_pc", "max_steps"):
                self.assertEqual(a[k], b[k], (k, a["tag"]))
            if (a["status"], a["steps"], a["pc"], a["state_out"]) == (b["status"], b["steps"], b["pc"], b["state_out"]):
                continue
            changed += 1
            self.assertEqual(a["status"], NUM, a["tag"])
            self.assertGreater(b["steps"], a["steps"], a["tag"])
            w = dict(g13.dec_pm(a["pm"]))[int(a["pc"], 16)]
            self.assertIn("mul", w["op"] + w["cop"], a["tag"])
        self.changed_programs = changed

    def test_complete(self):
        """Every v0.14 row whose v0.15 outcome (second method) differs is H1 and in the slice."""
        have = {key(r) for r in self.slice}
        n = 0
        for a in self.v14rows:
            ins, m = g12.machine(a)
            out = as_row(sec.run(ins, m, m["unknown"]))
            if out != outcome(a):
                n += 1
                self.assertIn(key(a), have, a)
                self.assertEqual(a["status"], NUM, a)
                self.assertTrue(sec.h1_overflow(ins, m), a)
        self.assertGreater(n, 20)


if __name__ == "__main__":
    unittest.main()
