"""oracle.v4.exact: ops mode (lab.v4ops.v1) against the second method, fixed
rows, and coverage of components, ties, +0 products, the an-OR and statuses."""
import unittest
from collections import Counter

from common_v4 import opnd, rows_v4
import v3_second as s2
import v4_second as s4
import v3_exact as v3
import generate_v4 as g4

KEYS = {"mf_mul_add": ("m", "a"), "mf_mul_sub": ("m", "a"), "addsub_f32": ("a", "s"),
        "mf_mul_addsub": ("m", "a", "s")}
COMPONENTS = {"mf_mul_add": (("m", "mul_f32", "m"), ("a", "add_f32", "a")),
              "mf_mul_sub": (("m", "mul_f32", "m"), ("a", "sub_f32", "a")),
              "addsub_f32": (("a", "add_f32", "a"), ("s", "sub_f32", "a")),
              "mf_mul_addsub": (("m", "mul_f32", "m"), ("a", "add_f32", "a"), ("s", "sub_f32", "a"))}


def second(r):
    """-> (result dict of hex, status hex) or None if rejected."""
    try:
        res, st = s4.op(r["op"], opnd(r["xm"]), opnd(r["ym"]), opnd(r["xa"]), opnd(r["ya"]),
                        int(r["status_in"], 16))
    except s2.Reject:
        return None
    return {k: f"{res[k]:08x}" for k in KEYS[r["op"]]}, f"{st:05x}"


def component_ok(r):
    """{tag: bool} per component, computed one at a time with the second method."""
    out = {}
    for tag, name, src in COMPONENTS[r["op"]]:
        x, y = (opnd(r["xm"]), opnd(r["ym"])) if src == "m" else (opnd(r["xa"]), opnd(r["ya"]))
        try:
            s2.op(name, x, y, set())
            out[tag] = True
        except s2.Reject:
            out[tag] = False
    return out


class ExactV4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v4(21065, 1024, "ops")
        cls.rows_b = rows_v4(11, 1024, "ops")

    def check_rows(self, rows):
        for r in rows:
            got = second(r)
            if got is None:
                self.assertIsNone(r["result"], r)
                self.assertIsNone(r["status_out"], r)
                self.assertEqual(r["error"], "unsupported_number", r)
            else:
                self.assertNotIn("error", r, r)
                self.assertEqual((r["result"], r["status_out"]), got, r)
                self.assertEqual(list(r["result"]), list(KEYS[r["op"]]), r)

    def test_second_method_agrees(self):
        self.check_rows(self.rows)
        self.check_rows(self.rows_b)

    def test_row_shape(self):
        for r in self.rows:
            keys = ["op", "xm", "ym", "xa", "ya", "status_in", "result", "status_out"]
            self.assertEqual(list(r), keys + (["error"] if r["result"] is None else []), r)
            self.assertIn(r["op"], KEYS)
            self.assertEqual(r["xm"] == "-", r["op"] == "addsub_f32")
            self.assertEqual(r["ym"] == "-", r["op"] == "addsub_f32")

    def test_fixed_rows_hand_values(self):
        """FIXED_OPS expectations against the second method (the generator
        asserts them against the primary model)."""
        for idx, (op, xm, ym, xa, ya, expect, note) in enumerate(g4.FIXED_OPS):
            r = {"op": op, "xm": xm, "ym": ym, "xa": xa, "ya": ya, "status_in": "00000"}
            got = second(r)
            if isinstance(expect, str):
                self.assertIsNone(got, note)
                bad = sorted(t for t, okv in component_ok(r).items() if not okv)
                want = sorted(c.split(":")[0] for c in expect[len("reject:"):].split("+"))
                self.assertEqual(bad, want, note)
            else:
                self.assertEqual(got[0], expect, note)
        for (idx, st), want in g4.FIXED_OP_STATUS.items():
            op, xm, ym, xa, ya, _, note = g4.FIXED_OPS[idx]
            got = second({"op": op, "xm": xm, "ym": ym, "xa": xa, "ya": ya, "status_in": st})
            self.assertEqual(got[1], want, note)

    def test_status_rules_spot(self):
        """STKY and the other unit's flags: addsub_f32 keeps MUL ASTAT; MUL and
        ALU ASTAT are replaced as a whole; sticky bits never change."""
        for r in self.rows:
            if r["result"] is None:
                continue
            si, so = int(r["status_in"], 16), int(r["status_out"], 16)
            sticky = ~(v3.ALU_ASTAT | v3.MUL_ASTAT) & v3.ALL
            self.assertEqual(si & sticky, so & sticky, r)
            if r["op"] == "addsub_f32":
                self.assertEqual(si & v3.MUL_ASTAT, so & v3.MUL_ASTAT, r)
            else:
                self.assertEqual(bool(so & v3.B["mn"]), r["result"]["m"][0] >= "8", r)
                self.assertEqual(so & (v3.B["mv"] | v3.B["mu"] | v3.B["mi"]), 0, r)
            self.assertEqual(so & (v3.ALU_ASTAT & ~v3.B["an"]), v3.B["af"], r)
            neg = any(r["result"][k][0] >= "8" for k in ("a", "s") if k in r["result"])
            self.assertEqual(bool(so & v3.B["an"]), neg, r)

    def test_coverage(self):
        c = Counter()
        sts = {op: set() for op in KEYS}
        for r in self.rows:
            op = r["op"]
            sts[op].add(r["status_in"])
            comp = component_ok(r)
            if r["result"] is None:
                c[op, "rej"] += 1
                bad = [t for t, okv in comp.items() if not okv]
                self.assertTrue(bad, r)
                if len(bad) == 1:
                    c[op, "only", bad[0]] += 1
            else:
                c[op, "ok"] += 1
                self.assertTrue(all(comp.values()), r)
                res = r["result"]
                if "m" in res:
                    if res["m"] == "00000000":
                        c[op, "zero_product"] += 1
                    if v3.is_tie(v3.f32_value(int(r["xm"], 16)) * v3.f32_value(int(r["ym"], 16))):
                        c[op, "tie"] += 1
                xa, ya = v3.f32_value(int(r["xa"], 16)), v3.f32_value(int(r["ya"], 16))
                if v3.is_tie(xa + ya) or v3.is_tie(xa - ya):
                    c[op, "tie"] += 1
                if "s" in res and res["a"][0] < "8" and res["s"][0] >= "8":
                    c[op, "anor_pos_neg"] += 1
                if "s" in res and res["a"][0] >= "8" and res["s"][0] < "8":
                    c[op, "anor_neg_pos"] += 1
        for op in KEYS:
            self.assertGreaterEqual(c[op, "ok"], 64, op)
            self.assertGreaterEqual(c[op, "rej"], 32, op)
            self.assertGreaterEqual(c[op, "tie"], 8, op)
            for tag in KEYS[op]:
                self.assertGreaterEqual(c[op, "only", tag], 8, (op, tag))
            if "m" in KEYS[op]:
                self.assertGreaterEqual(c[op, "zero_product"], 8, op)
            if "s" in KEYS[op]:
                self.assertGreaterEqual(c[op, "anor_pos_neg"], 8, op)
                self.assertGreaterEqual(c[op, "anor_neg_pos"], 8, op)
            self.assertIn("00000", sts[op])
            self.assertIn("7ffff", sts[op])
            self.assertGreaterEqual(len(sts[op]), 32, op)


if __name__ == "__main__":
    unittest.main()
