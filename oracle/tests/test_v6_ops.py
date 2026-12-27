"""oracle.v6.ops: ops mode (lab.v6ops.v1) against the second method
(v6_second: transactional CPU, decision table, explicit PC stack), the
fixed rows, and coverage of conditions, ELSE vs parallel compute,
taken / not taken, delayed / nondelayed, stack edges, range edges and
compute in and out of domain."""
import unittest
from collections import Counter

from common_v6 import ROW_IN, ROW_OUT, outcome, rows_v6
import v6_second as s6
import generate_v6 as g6

CONDS = ("always", "eq", "ne", "lt", "ge", "le", "gt")
ADDR = 1 << 24


def clause(r):
    return "else" if r["else"] else ("none" if r["cop"] == "nop" else "par")


def target_of(r):
    """Branch target and return address from the row inputs (None for rts)."""
    p, imm = int(r["pc"], 16), int(r["imm"], 16)
    t = {"call": imm, "call_pc": p + (imm - ADDR if imm >> 23 else imm),
         "jump_pc6": p + (imm - 64 if imm >> 5 else imm), "call_pc6": p + (imm - 64 if imm >> 5 else imm),
         "rts": int(r["stack_in"][-1], 16) if r["stack_in"] else None}[r["op"]]
    ret = p + (3 if r["delayed"] else 1) if r["op"].startswith("call") else None
    return t, ret


class OpsV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v6(21065, 1024, "ops")
        cls.rows_b = rows_v6(7, 1024, "ops")

    def check_rows(self, rows):
        for r in rows:
            self.assertEqual(list(r), list(ROW_IN + ROW_OUT), r)
            self.assertEqual(s6.row_outcome(r), outcome(r), r)
            if r["status"] != "ok":
                self.assertEqual([r[k] for k in ROW_OUT[1:]], [None] * 7, r)
            elif not r["computed"]:
                self.assertIsNone(r["result"], r)
                self.assertEqual(r["written"], {}, r)

    def test_second_method_agrees(self):
        self.check_rows(self.rows)
        self.check_rows(self.rows_b)

    def test_forms_in_scope(self):
        for r in self.rows + self.rows_b:
            c = clause(r)
            if r["op"] in ("call", "call_pc"):
                self.assertEqual(c, "none", r)
            if c == "par":
                self.assertEqual(r["cond"], "always", r)
            if c == "else":
                self.assertNotEqual(r["cond"], "always", r)

    def test_fixed_rows(self):
        n = len(g6.FIXED_OPS)
        for r, (note, kw, expect) in zip(self.rows[:n], g6.FIXED_OPS):
            got = s6.row_outcome(r)
            nx = got["next"]
            stack = None if got["stack_out"] is None else [int(a, 16) for a in got["stack_out"]]
            self.assertEqual((got["status"], got["taken"], got["computed"],
                              None if nx is None else int(nx["pc"], 16), None if nx is None else nx["slots"],
                              stack), expect, note)
        by_note = {note: r for r, (note, _, _) in zip(self.rows, g6.FIXED_OPS)}
        r = by_note["ELSE compute sets az, the branch reads the old az"]
        self.assertEqual((r["taken"], r["status_out"]), (False, "00041"))
        r = by_note["call_pc6 delayed, parallel 1 + 2"]
        self.assertEqual((r["result"], r["written"], r["next"]["target"]),
                         ({"r": "40400000"}, {"r": "40400000"}, "00000204"))

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            cl, ok = clause(r), r["status"] == "ok"
            t, ret = target_of(r)
            depth = len(r["stack_in"])
            if ok:
                c["form", r["op"], cl, r["taken"], r["delayed"]] += 1
                c["cond", r["cond"], cl, r["taken"]] += 1
                if r["computed"]:
                    c["computed", cl] += 1
                    c["cop", r["cop"]] += 1
                    if "m" in r["result"] and "m" not in r["written"]:
                        c["overlap"] += 1
            if r["status"] == "unsupported_number":
                c["compute_rej", cl] += 1
            c["status", r["status"]] += 1
            if r["slots_in"] == 0 and (r["status"] != "ok" or r["taken"]) and r["status"] in ("ok", "unsupported_state"):
                # a taken branch (or one rejected after the condition)
                if r["op"] != "rts" and t is not None:
                    for edge in (-1, 0, ADDR - 1, ADDR):
                        if t == edge:
                            c["target_edge", edge, r["status"]] += 1
                if ret is not None and 0 <= t < ADDR:
                    for edge in (ADDR - 1, ADDR):
                        if ret == edge:
                            c["ret_edge", edge, r["status"]] += 1
            if r["slots_in"] == 0 and r["status"] in ("ok", "unsupported_state"):
                taken = r["taken"] if ok else None
                if r["op"] != "rts" and depth in (27, 28) and t is not None and 0 <= t < ADDR \
                        and ret is not None and ret < ADDR:
                    c["depth", depth, r["status"], taken] += 1
                if r["op"] == "rts" and depth in (0, 1):
                    c["rts_depth", depth, r["status"], taken] += 1
        for op in g6.OP_TABLE:
            clauses = ("none", "par", "else") if op in ("rts", "jump_pc6", "call_pc6") else ("none",)
            for cl in clauses:
                for taken in ((True,) if cl == "par" else (True, False)):
                    for d in (0, 1):
                        self.assertGreaterEqual(c["form", op, cl, taken, d], 2, (op, cl, taken, d))
        for cond in CONDS:
            for cl in ("none", "else", "par"):
                if (cl == "par") != (cond == "always") and cl != "none":
                    continue
                for taken in ((True,) if cond == "always" else (True, False)):
                    self.assertGreaterEqual(c["cond", cond, cl, taken], 3, (cond, cl, taken))
        for cl in ("par", "else"):
            self.assertGreaterEqual(c["computed", cl], 60, cl)
            self.assertGreaterEqual(c["compute_rej", cl], 10, cl)
        for cop in g6.v6.COPS:
            self.assertGreaterEqual(c["cop", cop], 5, cop)
        self.assertGreaterEqual(c["overlap"], 5)
        self.assertGreaterEqual(c["status", "bad_sequence"], 30)
        for edge, st in ((-1, "unsupported_state"), (0, "ok"), (ADDR - 1, "ok"), (ADDR, "unsupported_state")):
            self.assertGreaterEqual(c["target_edge", edge, st], 3, (edge, st))
        for edge, st in ((ADDR - 1, "ok"), (ADDR, "unsupported_state")):
            self.assertGreaterEqual(c["ret_edge", edge, st], 2, (edge, st))
        self.assertGreaterEqual(c["depth", 27, "ok", True], 5)
        self.assertGreaterEqual(c["depth", 28, "unsupported_state", None], 5)
        self.assertGreaterEqual(c["depth", 28, "ok", False], 5)
        self.assertGreaterEqual(c["rts_depth", 0, "unsupported_state", None], 5)
        self.assertGreaterEqual(c["rts_depth", 0, "ok", False], 3)
        self.assertGreaterEqual(c["rts_depth", 1, "ok", True], 3)
        self.__class__.counts = c

    def test_second_method_sees_order(self):
        """The decision table, not a re-derivation: a condition read after the
        compute flags would branch here."""
        r = dict(self.rows[0])
        r.update(op="jump_pc6", cond="eq", **{"else": 1}, cop="comp_f32", imm="00000002",
                 regs={"rx": 4, "ry": 5}, **{"in": {"R4": "40000000", "R5": "40000000"}},
                 status_in="00000", stack_in=[])
        o = s6.row_outcome(r)
        self.assertEqual((o["taken"], o["computed"], o["status_out"]), (False, True, "00041"))
        with self.assertRaises(ValueError):
            s6.row_outcome(dict(r, **{"else": 0}))           # conditional + parallel: outside v0.6


if __name__ == "__main__":
    unittest.main()
