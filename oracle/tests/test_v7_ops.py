"""oracle.v7.ops: ops mode (lab.v7ops.v1) against the second method
(v7_second: loop records whose top-of-loop address is read from the PC stack,
transactional DO, interval nesting test), the fixed rows, and coverage of
counts, end offsets, depths, nesting limits, delay slots and loop ends."""
import unittest
from collections import Counter

from common_v7 import ROW_IN, ROW_OUT, outcome, rows_v7
import v7_second as s7
import generate_v7 as g7

ADDR = 1 << 24


def s24(v):
    return v - ADDR if v & 0x800000 else v


class OpsV7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v7(21065, 1024, "ops")
        cls.rows_b = rows_v7(7, 1024, "ops")

    def check_rows(self, rows):
        for r in rows:
            self.assertEqual(list(r), list(ROW_IN + ROW_OUT), r)
            self.assertEqual(s7.row_outcome(r), outcome(r), r)
            if r["status"] != "ok":
                self.assertEqual([r[k] for k in ROW_OUT[1:]], [None] * 3, r)
            self.assertLessEqual(len(r["loops_in"]), len(r["stack_in"]), r)

    def test_second_method_agrees(self):
        self.check_rows(self.rows)
        self.check_rows(self.rows_b)

    def test_states_reachable(self):
        """Every loops_in nesting obeys DOMAIN_V7 section 2 with the top-of-loop
        addresses on the PC stack (rows describe reachable machines)."""
        for r in self.rows + self.rows_b:
            loops = [(int(x["end"], 16), int(x["remaining"], 16)) for x in r["loops_in"]]
            stack = [int(a, 16) for a in r["stack_in"]]
            self.assertLessEqual(len(loops), 6, r)
            self.assertLessEqual(len(stack), 28, r)
            tops = stack[len(stack) - len(loops):]
            for k, ((e, n), b) in enumerate(zip(loops, tops)):
                self.assertTrue(1 <= n <= 0xFFFF and 1 <= b <= e < ADDR, r)
                if k:
                    (eo, _), bo = loops[k - 1], tops[k - 1]
                    self.assertTrue(bo <= b - 1 and e <= eo - 3, r)
            if r["op"] == "step_end":
                self.assertTrue(loops and int(r["pc"], 16) == loops[-1][0] and r["slots_in"] == 0, r)

    def test_fixed_rows(self):
        n = len(g7.FIXED_OPS)
        for r, (note, kw, expect) in zip(self.rows[:n], g7.FIXED_OPS):
            o = s7.row_outcome(r)
            got = (o["status"], None if o["next"] is None else int(o["next"]["pc"], 16),
                   None if o["loops_out"] is None else
                   [(int(x["end"], 16), int(x["remaining"], 16)) for x in o["loops_out"]],
                   None if o["stack_out"] is None else [int(a, 16) for a in o["stack_out"]])
            self.assertEqual(got, expect, note)

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            st, op = r["status"], r["op"]
            c["status", op, st] += 1
            loops = [(int(x["end"], 16), int(x["remaining"], 16)) for x in r["loops_in"]]
            stack = [int(a, 16) for a in r["stack_in"]]
            if op == "step_end":
                c["step", loops[-1][1] == 1, len(loops) > 1] += 1
                continue
            imm, p = int(r["imm"], 16), int(r["pc"], 16)
            if r["slots_in"]:
                c["slot", st] += 1
                continue
            if imm >= ADDR or (op == "do_lce" and int(r["count"], 16) >= 1 << 16) or r["rx"] > 15:
                c["field", st] += 1
                continue
            n = int(r["count"], 16) if op == "do_lce" else int(r["in"][f"R{r['rx']}"], 16)
            e = p + s24(imm)
            for edge in (0, 1, 0xFFFF, 0x10000):
                if n == edge:
                    c["count", op, edge, st] += 1
            if n > 0x10000:
                c["count", op, "big", st] += 1
            rel = s24(imm)
            c["rel", "0" if rel == 0 else "1" if rel == 1 else "neg" if rel < 0 else "pos", st] += 1
            if e in (ADDR - 1, ADDR):
                c["end_edge", e, st] += 1
            c["depth", len(loops), st] += 1
            if len(stack) in (27, 28):
                c["pcs", len(stack), st] += 1
            ok_count = 1 <= n <= 0xFFFF and p < e < ADDR and len(loops) < 6 and len(stack) < 28
            if loops and ok_count:
                eo, bo = loops[-1][0], stack[-1]
                if p >= bo:
                    if e == eo - 3:
                        c["nest_e", "limit", st] += 1
                    if e == eo - 2:
                        c["nest_e", "past", st] += 1
                if e <= eo - 3:
                    if p == bo:
                        c["nest_p", "limit", st] += 1
                    if p == bo - 1:
                        c["nest_p", "past", st] += 1
                if p == eo - 3:
                    c["nest_pe", st] += 1
                if e == eo:
                    c["same_end", st] += 1
        US, OK = "unsupported_state", "ok"
        for op in ("do_lce", "do_lce_r"):
            self.assertGreaterEqual(c["status", op, OK], 60, op)
            self.assertGreaterEqual(c["count", op, 0, US], 5, op)
            self.assertGreaterEqual(c["count", op, 1, OK], 5, op)
            self.assertGreaterEqual(c["count", op, 0xFFFF, OK], 3, op)
        self.assertGreaterEqual(c["count", "do_lce_r", 0x10000, US], 5)
        self.assertGreaterEqual(c["count", "do_lce_r", "big", US], 10)
        for k in (("rel", "0", US), ("rel", "1", OK), ("rel", "neg", US), ("rel", "pos", OK),
                  ("end_edge", ADDR - 1, OK), ("end_edge", ADDR, US),
                  ("depth", 0, OK), ("depth", 5, OK), ("depth", 6, US),
                  ("pcs", 27, OK), ("pcs", 28, US),
                  ("nest_e", "limit", OK), ("nest_e", "past", US),
                  ("nest_p", "limit", OK), ("nest_p", "past", US), ("nest_pe", US), ("same_end", US),
                  ("slot", "bad_sequence"), ("field", "unsupported"), ("field", "bad_register")):
            self.assertGreaterEqual(c[k], 2 if k[0] == "field" else 4, k)
        for last in (True, False):
            for nested in (True, False):
                self.assertGreaterEqual(c["step", last, nested], 15, (last, nested))
        self.__class__.counts = c


if __name__ == "__main__":
    unittest.main()
