"""oracle.v13.equivalence: DOMAIN_V13 section 6 on every lab.v12ops.v1 row (oracle/v12/ops.json).

Where v0.12 returns something other than unsupported_number / unsupported_state, v0.13 agrees on error,
computed, registers, memory and DAG registers, and on every flag except the section 1 changes:
- shifter _r ops: sv only. ashift_r (F1, MM-002): v0.13 sv is known. or_ashift_r (F2): v0.12's known sv may
  become unknown (n > 0). Every other op: v0.12 unknown -> v0.13 known (F3, F4, F6).
- FIX/TRUNC (F8): an, av, ai, avs, ais, from unknown to known (avs/ais may stay unknown).
- mul_f32 and the multiplier of mf_mul_* (F9, F10): mn mv mu mi mvs mus mis, from unknown to known.
Where v0.12 rejects with unsupported_number / unsupported_state, v0.13 is the same error except btst_r
(F5, the only lift of a v0.12 rejection on these rows). Rows on an open point (Q13-2) are not in the
v0.13 output; they are counted and checked to be exactly those cases.
"""
import json
import unittest

from common_v13 import V12_FILE, data_v13
import generate_v12 as g12
import v12_exact as v12
import v13_exact as v13

SHIFTER_R = tuple(op for op in v12.v10.OP_NAMES if op.endswith("_r"))
FIX = ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32")
MUL = ("mul_f32", "mf_mul_add", "mf_mul_sub", "mf_mul_addsub")
NUM, US = "unsupported_number", "unsupported_state"


def flags(row):
    st, unk = int(row["status_out"], 16), set(row["result"]["unknown"])
    return {f: ("U" if f in unk else int(bool(st & v13.B[f]))) for f in v13.FLAG_NAMES}


def allowed(op):
    if op in SHIFTER_R or op in ("ashift_i", "or_ashift_i"):    # F2i (A13-2) for the _i forms
        return {"sv"}
    if op in FIX:
        return {"an", "av", "ai", "avs", "ais"}
    if op in MUL:
        return {"mn", "mv", "mu", "mi", "mvs", "mus", "mis"}
    return set()


class EquivalenceV13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v12rows = json.loads(V12_FILE.read_text(encoding="utf-8"))["rows"]
        slice_ = [r for r in data_v13()["rows"] if r["tag"].startswith("v12:")]
        # pair the rows in order (the slice keeps the v0.12 order and skips only the open points)
        cls.pairs, j = [], 0
        for a in cls.v12rows:
            if j < len(slice_) and [slice_[j][k] for k in g12.ROW_IN[2:]] == [a[k] for k in g12.ROW_IN[2:]]:
                cls.pairs.append((a, slice_[j]))
                j += 1
            else:
                cls.pairs.append((a, None))
        assert j == len(slice_)

    def test_section6(self):
        changed = {"F1": 0, "F2": 0, "F2i": 0, "other_sv": 0, "F8": 0, "mul": 0}
        skipped = 0
        n = 0
        for a, b in self.pairs:
            if b is None:
                skipped += 1
                ins, m = g12.machine(a)
                with self.assertRaises(v13.Ambiguous, msg=a):
                    v13.execute(ins, m)
                continue
            self.assertEqual(b["tag"], "v12:" + a["tag"])
            if a["status"] in (NUM, US):
                if b["status"] != a["status"]:
                    self.assertEqual(a["op"], "btst_r", (a, b))
                    self.assertEqual((a["status"], b["status"]), (NUM, "ok"), (a, b))
                continue
            n += 1
            for k in ("status", "computed", "dag_out", "dm_out"):
                self.assertEqual(a[k], b[k], (k, a, b))
            if a["status"] != "ok":
                continue
            self.assertEqual({k: v for k, v in a["result"].items() if k != "unknown"},
                             {k: v for k, v in b["result"].items() if k != "unknown"}, (a, b))
            fa, fb = flags(a), flags(b)
            diff = {f for f in fa if fa[f] != fb[f]}
            self.assertLessEqual(diff, allowed(a["op"]), (a, b))
            for f in diff:
                if a["op"] in ("or_ashift_r", "ashift_i", "or_ashift_i"):
                    self.assertEqual(fb[f], "U", (a, b))
                    self.assertNotEqual(fa[f], "U", (a, b))
                    changed["F2i" if a["op"].endswith("_i") else "F2"] += 1
                elif a["op"] == "ashift_r":
                    self.assertNotEqual(fb[f], "U", (a, b))
                    changed["F1"] += 1
                else:
                    self.assertEqual(fa[f], "U", (f, a, b))
                    if a["op"] in FIX and f in ("avs", "ais"):
                        self.assertIn(fb[f], (0, 1, "U"))
                    else:
                        self.assertNotEqual(fb[f], "U", (f, a, b))
                    key2 = "other_sv" if f == "sv" else "F8" if a["op"] in FIX else "mul"
                    changed[key2] += 1
        self.assertGreater(n, 5000)
        for k, v in changed.items():
            self.assertGreater(v, 0, k)
        self.assertEqual(skipped, 0)                    # no open point after ruling Q13-2
        self.skipped = skipped

    def test_mm002_both_ways(self):
        down = up = 0
        for a, b in self.pairs:
            if a["op"] != "ashift_r" or a["status"] != "ok" or not a["computed"]:
                continue
            fa, fb = flags(a)["sv"], flags(b)["sv"]
            down += (fa, fb) == (1, 0)
            up += (fa, fb) == ("U", 1)
        self.assertGreater(down, 2)
        self.assertGreater(up, 2)


if __name__ == "__main__":
    unittest.main()
