"""oracle.v9.ops: lab.v9ops.v1 schema, the hand-derived fixed rows (checked
on the second method's outcome as well), and coverage of every DOMAIN_V9
edge the rows must carry."""
import re
import unittest
from collections import Counter

from common_v9 import ROW_IN, ROW_OUT, rows_v9
import v9_second as s9
import generate_v9 as g9

HEX8 = re.compile(r"^[0-9a-f]{8}$")
STATUSES = ("ok", "unsupported", "bad_register", "unsupported_state", "bad_address")
RULES = ("i7_post", "imm6_circular", "l_max", "b_plus_l", "i_outside", "m_range")


def u(v):
    return int(v, 16)


class OpsV9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v9(21065, 1024, "ops")

    def test_schema(self):
        for r in self.rows:
            self.assertEqual(list(r), list(ROW_IN + ROW_OUT), r)
            self.assertIn(r["op"], g9.v9.OP_NAMES)
            self.assertIn(r["status"], STATUSES)
            self.assertRegex(r["imm"], HEX8)
            for k in ("rn", "ireg", "mreg"):
                self.assertIs(type(r[k]), int)
            if r["op"] in g9.v9.DAG_OPS:
                self.assertIn(r["dag"], g9.v9.DAGS)
                self.assertEqual((r["rn"], r["mreg"]), (0, 0))
            else:
                self.assertEqual(r["dag"], "none")
                if g9.v9.OPS[r["op"]][0] != "t3":
                    self.assertEqual(r["mreg"], 0)
            self.assertEqual(list(r["dag_in"]), g9.v9.dag_keys(r["op"], r["ireg"], r["mreg"], r["dag"]))
            for d in (r["dag_in"], r["in"], r["dm_in"]):
                for k, v in d.items():
                    self.assertRegex(v, HEX8)
            self.assertEqual(list(r["dm_in"]), sorted(r["dm_in"]))
            for reg in r["regions"]:
                self.assertEqual(list(reg), ["first", "last", "readable", "writable"])
                self.assertLessEqual(u(reg["first"]), u(reg["last"]))
                self.assertFalse(u(reg["first"]) <= 0x1FFFF and u(reg["last"]) >= 0x10000, "short-word space")
            if r["status"] == "unsupported_state":
                self.assertIn(r["rule"], RULES)
            else:
                self.assertIsNone(r["rule"])
            if r["status"] != "ok":
                self.assertEqual([r[k] for k in ROW_OUT[2:]], [None] * 4)
                continue
            self.assertEqual(list(r["dag_out"]), list(r["dag_in"]))
            if r["address"] is not None:
                self.assertFalse(0x10000 <= u(r["address"]) <= 0x1FFFF)

    def test_fixed_rows(self):
        n = len(g9.FIXED_OPS)
        for idx, (r, (note, kw, exp)) in enumerate(zip(self.rows[:n], g9.FIXED_OPS)):
            self.assertEqual({k: r[k] for k in ROW_IN}, g9.make_row(**kw), note)
            second = dict(r)
            second.update(s9.row_outcome(r))
            g9.check_fixed(idx, note, second, exp)

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            op, st = r["op"], r["status"]
            kind, access, mode = g9.v9.OPS[op]
            c[op, st] += 1
            if st == "unsupported_state":
                c["rule", r["rule"], kind] += 1
            if st == "bad_address":
                c["bad_address", access] += 1
            if st != "ok":
                continue
            a = r["ireg"]
            if kind in ("t3", "t4", "t15"):
                i0, i1 = u(r["dag_in"][f"I{a}"]), u(r["dag_out"][f"I{a}"])
                ln, b = u(r["dag_in"][f"L{a}"]), u(r["dag_in"][f"B{a}"])
                if mode == "pre":
                    self.assertEqual(i0, i1, r)
                    c["pre", kind, "L!=0" if ln else "L=0"] += 1
                elif ln:
                    m = g9.v9.s32(u(r["dag_in"][f"M{r['mreg']}"]))
                    c["circ", "wrap" if i1 != i0 + m else "plain"] += 1
                    if i0 == b + ln - 1 and m == 1:
                        c["edge", "top+1"] += 1
                    if i0 == b and m == -1:
                        c["edge", "bottom-1"] += 1
                    if abs(m) == ln - 1 and ln > 1:
                        c["edge", "|M|=L-1"] += 1
                    if ln == 1 and m == 0:
                        c["edge", "L=1"] += 1
                    if b + ln == 1 << 32:
                        c["edge", "B+L=2^32"] += 1
                    if a == 7:
                        c["I7 circular"] += 1
                else:
                    c["post linear", kind] += 1
            if kind == "dimm" or (kind == "dabs" and access == "load"):
                k = r["dag"].upper()
                c["dag write", r["dag"]] += 1
                for reg in "IMLB":
                    old, new = r["dag_in"][f"{reg}{a}"], r["dag_out"][f"{reg}{a}"]
                    if reg == k or (k == "B" and reg == "I"):
                        continue
                    self.assertEqual(old, new, r)
                if k == "B":
                    self.assertEqual(r["dag_out"][f"I{a}"], r["dag_out"][f"B{a}"], r)
        for op in g9.v9.OP_NAMES:
            self.assertGreaterEqual(c[op, "ok"], 20, op)
        for op in g9.v9.DM_OPS + ("dag_load_abs", "dag_store_abs"):
            self.assertGreaterEqual(c[op, "bad_address"], 5, op)
        for rule in RULES:
            self.assertGreaterEqual(sum(v for k, v in c.items() if k[:2] == ("rule", rule)), 5, rule)
        self.assertGreaterEqual(c["rule", "i7_post", "t3"], 5)
        self.assertGreaterEqual(c["rule", "i7_post", "t4"], 5)
        self.assertGreaterEqual(c["bad_address", "load"], 20)
        self.assertGreaterEqual(c["bad_address", "store"], 20)
        self.assertGreaterEqual(c["pre", "t15", "L!=0"], 20)
        self.assertGreaterEqual(c["pre", "t3", "L!=0"], 10)
        self.assertGreaterEqual(c["pre", "t4", "L!=0"], 10)
        self.assertGreaterEqual(c["circ", "wrap"], 10)
        self.assertGreaterEqual(c["circ", "plain"], 10)
        for e in ("top+1", "bottom-1", "|M|=L-1", "L=1", "B+L=2^32"):
            self.assertGreaterEqual(c["edge", e], 1, e)
        for d in "imlb":
            self.assertGreaterEqual(c["dag write", d], 10, d)
        self.assertGreaterEqual(c["post linear", "t3"], 10)
        self.assertGreaterEqual(c["post linear", "t4"], 10)
        self.assertEqual(c["I7 circular"], 0)
        for op in ("dm_load_post6", "dm_store_post6", "dm_load_pre6", "dm_store_pre6"):
            self.assertGreaterEqual(c[op, "unsupported"], 1, op)
        self.assertGreaterEqual(sum(v for k, v in c.items() if k[1:] == ("bad_register",)), 30)


if __name__ == "__main__":
    unittest.main()
