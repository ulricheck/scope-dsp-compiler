"""oracle.v14.diff: the v0.13 -> v0.14 difference set (DOMAIN_V14 section 5).

On every row of the v0.13 slice (paired with oracle/v13/ops.json) and on every v0.13 program:
- error, computed, registers, memory, DAG, pc, stacks, steps are equal;
- flags differ only in the G1-G3 sets (sv of or_ashift_r / ashift_i / or_ashift_i; mn mv mu mi mvs mus mis of
  mf_mul_*), and only from unknown in v0.13 to known in v0.14; no v0.13 known value changes;
- completeness: every v0.13 row whose v0.14 outcome differs (computed with the second method, not the
  generator) is in the slice.
"""
import json
import unittest

from common_v14 import V13_FILE, as_row, data_v14, flags
import generate_v12 as g12
import v14_exact as v14
import v14_second as sec

NAMES = list(v14.FLAG_NAMES)
G12_OPS = ("or_ashift_r", "ashift_i", "or_ashift_i")
G3_OPS = ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub")
G3_FLAGS = {"mn", "mv", "mu", "mi", "mvs", "mus", "mis"}


def allowed(op):
    return {"sv"} if op in G12_OPS else G3_FLAGS if op in G3_OPS else set()


def key(r):
    return json.dumps([r[k] for k in g12.ROW_IN[2:]], sort_keys=True)


class DiffV14(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d13 = json.loads(V13_FILE.read_text(encoding="utf-8"))
        d = data_v14()
        cls.v13rows, cls.v13progs = d13["rows"], d13["programs"]
        cls.slice = [r for r in d["rows"] if r["tag"].startswith("v13:")]
        cls.pslice = [p for p in d["programs"] if p["tag"].startswith("v13:")]
        idx = {(r["tag"], key(r)): r for r in cls.v13rows}
        cls.pairs = [(idx[(b["tag"][4:], key(b))], b) for b in cls.slice]

    def refine(self, a_st, a_unk, b_st, b_unk, op, ctx):
        fa, fb = flags(a_st, a_unk, NAMES), flags(b_st, b_unk, NAMES)
        diff = {f for f in NAMES if fa[f] != fb[f]}
        self.assertLessEqual(diff, allowed(op), ctx)
        for f in diff:
            self.assertEqual(fa[f], "U", (f, ctx))
            self.assertNotEqual(fb[f], "U", (f, ctx))
        return diff

    def test_rows(self):
        changed = {"G1": 0, "G2": 0, "G3": 0}
        for a, b in self.pairs:
            self.assertEqual(b["tag"], "v13:" + a["tag"])
            for k in ("status", "computed", "dag_out", "dm_out"):
                self.assertEqual(a[k], b[k], (k, a, b))
            if a["status"] != "ok":
                continue
            self.assertEqual({k: v for k, v in a["result"].items() if k != "unknown"},
                             {k: v for k, v in b["result"].items() if k != "unknown"}, (a, b))
            d = self.refine(a["status_out"], a["result"]["unknown"], b["status_out"], b["result"]["unknown"],
                            a["op"], (a, b))
            if d:
                changed["G1" if a["op"] == "or_ashift_r" else "G2" if a["op"] in G12_OPS else "G3"] += 1
        for k, v in changed.items():
            self.assertGreater(v, 20, k)
        self.changed = changed

    def test_programs(self):
        self.assertEqual(len(self.pslice), len(self.v13progs))
        for a, b in zip(self.v13progs, self.pslice):
            self.assertEqual(b["tag"], "v13:" + a["tag"])
            for k in ("source", "pm", "state_in", "stop_pc", "max_steps", "status", "steps", "pc"):
                self.assertEqual(a[k], b[k], (k, a["tag"]))
            sa, sb = a["state_out"], b["state_out"]
            for k in sa:
                if k not in ("status", "unknown"):
                    self.assertEqual(sa[k], sb[k], (k, a["tag"]))
            ops = {w["op"] for _, w in a["pm"]} | {w["cop"] for _, w in a["pm"]}
            allow = set().union(*(allowed(op) for op in ops))
            fa, fb = flags(sa["status"], sa["unknown"], NAMES), flags(sb["status"], sb["unknown"], NAMES)
            for f in NAMES:
                if fa[f] != fb[f]:
                    self.assertIn(f, allow, a["tag"])
                    self.assertEqual(fa[f], "U", a["tag"])

    def test_complete(self):
        """Every v0.13 row whose v0.14 outcome (second method) differs is in the slice."""
        have = {key(r) for r in self.slice}
        n = 0
        for a in self.v13rows:
            ins, m = g12.machine(a)
            out = as_row(sec.run(ins, m, m["unknown"]))
            if out != {k: a[k] for k in g12.ROW_OUT}:
                n += 1
                self.assertIn(key(a), have, a)
        self.assertGreater(n, 500)


if __name__ == "__main__":
    unittest.main()
