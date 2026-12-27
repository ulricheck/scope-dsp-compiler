"""oracle.v8.ops: ops mode (lab.v8ops.v1) against the second method
(v8_second: integer conversions, adder bit formulas, decision list), the
fixed rows, and coverage: every op ok and every rejection reason, both carry
values, FIX/TRUNC ties, +-2^31 edges, scales -128/127/+-128, FLOAT operands
with more than 24 significant bits, conditions true/false/unsupported, unused fields ignored."""
import unittest
from collections import Counter

from common_v8 import ROW_IN, ROW_OUT, outcome, rows_v8
import v3_second as s2
import v8_second as s8
import generate_v8 as g8

OPS = g8.v8.OP_NAMES
NUMBER_OPS = ("clip_i32", "abs_f32", "neg_f32", "min_f32", "max_f32", "fix_f32", "trunc_f32", "fix_by_f32",
              "trunc_by_f32", "float_by_i32")
UNUSED = {"comp_i32", "pass_i32", "not_i32", "abs_f32", "neg_f32", "fix_f32", "trunc_f32", "float_i32"}


def signed(v):
    return v - (1 << 32) if v & 0x80000000 else v


def x_y(r):
    x = int(r["in"][f"R{r['rx']}"], 16)
    y = int(r["in"][f"R{r['ry']}"], 16) if f"R{r['ry']}" in r["in"] and r["op"] in s8.SHAPE \
        and s8.SHAPE[r["op"]][2] else None
    return x, y


def fix_parts(r):
    """-> (v numerator, v as (sig, exp)) of a fix/trunc row: v = sig * 2^exp."""
    x, y = x_y(r)
    sign, sig, ex = s2.unpack(x)
    k = signed(y) if r["op"].endswith("_by_f32") else 0
    return (-sig if sign else sig), ex + k


class OpsV8(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v8(21065, 1024, "ops")
        cls.rows_b = rows_v8(7, 1024, "ops")

    def check_rows(self, rows):
        for r in rows:
            self.assertEqual(list(r), list(ROW_IN + ROW_OUT), r)
            self.assertEqual(s8.row_outcome(r), outcome(r), r)
            if r["status"] != "ok":
                self.assertEqual([r[k] for k in ROW_OUT[1:]], [None] * 3, r)
            elif not r["computed"]:
                self.assertEqual((r["result"], r["status_out"]), ({}, r["status_in"]), r)
                self.assertNotEqual(r["cond"], "always", r)
            elif r["op"] == "comp_i32":
                self.assertEqual(r["result"], {}, r)
            else:
                self.assertEqual(list(r["result"]), [f"R{r['rn']}"], r)

    def test_second_method_agrees(self):
        self.check_rows(self.rows)
        self.check_rows(self.rows_b)

    def test_in_is_every_register_read(self):
        for r in self.rows + self.rows_b:
            used = g8.v8.OPS[r["op"]][0]
            want = []
            for f in used:
                if f != "rn" and r[f] <= 15 and f"R{r[f]}" not in want:
                    want.append(f"R{r[f]}")
            self.assertEqual(list(r["in"]), want, r)

    def test_fixed_rows(self):
        n = len(g8.FIXED_OPS)
        for r, (note, args, (status, res, st)) in zip(self.rows[:n], g8.FIXED_OPS):
            self.assertEqual({k: r[k] for k in ROW_IN}, g8._fixed_ins(args), note)
            got = s8.row_outcome(r)
            self.assertEqual(got["status"], status, note)
            self.assertEqual(got["status_out"], st, note)
            if res is not None:
                self.assertEqual(got["result"], {f"R{r['rn']}": f"{res:08x}"}, note)

    def test_coverage(self):
        c = Counter()
        for r in self.rows:
            op = r["op"]
            c[op, r["status"]] += 1
            if any(r[f] for f in ("rn", "rx", "ry") if f not in g8.v8.OPS[op][0]):
                c[op, "unused nonzero", r["status"]] += 1
            if r["status"] != "ok":
                continue
            c[op, "computed", r["computed"]] += 1
            c[op, "cond", r["cond"] != "always", r["computed"]] += 1
            if not r["computed"]:
                continue
            x, y = x_y(r)
            st = int(r["status_in"], 16)
            if op in g8.v8.CARRY_OPS:
                c[op, "c", st >> 3 & 1] += 1
            if op in g8.v8.ADDER_OPS:
                st_out = int(r["status_out"], 16)
                c[op, "av", st_out >> 1 & 1] += 1
                c[op, "ac", st_out >> 3 & 1] += 1
            if op in g8.TO_FIXED and x & 0x7FFFFFFF:
                sig, ex = fix_parts(r)
                if ex < 0 and abs(sig) % (1 << -ex) == 1 << (-ex - 1):
                    c[op, "tie"] += 1
                    c[op, "tie", int(r["result"][f"R{r['rn']}"], 16) & 1] += 1
                if abs(sig).bit_length() - 1 + ex == 30:
                    c[op, "lead30"] += 1
            if op in g8.TO_FLOAT:
                v = abs(signed(x))
                if v.bit_length() > 24:
                    c[op, ">24"] += 1
                    if v & ((1 << (v.bit_length() - 24)) - 1):
                        c[op, "inexact"] += 1
            if op.endswith("_by_f32") or op.endswith("_by_i32"):
                c[op, "s", signed(y)] += 1
        for r in self.rows:                       # rejected rows by scale and bound
            op = r["op"]
            if r["status"] == "unsupported_number" and (op.endswith("_by_f32") or op.endswith("_by_i32")):
                c[op, "rejected_s", signed(int(r["in"][f"R{r['ry']}"], 16))] += 1
            if r["status"] == "unsupported_number" and op in g8.TO_FIXED:
                x = int(r["in"][f"R{r['rx']}"], 16)
                if x & 0x7FFFFFFF == 0x4F000000 or (op.endswith("_by_f32") and x & 0x7FFFFF == 0):
                    c[op, "2^31 edge rejected"] += 1
        for op in OPS:
            self.assertGreaterEqual(c[op, "ok"], 15, op)
            self.assertGreaterEqual(c[op, "unsupported_state"], 3, op)
            self.assertGreaterEqual(c[op, "bad_register"], 2, op)
            self.assertGreaterEqual(c[op, "cond", True, False], 1, op)
            self.assertGreaterEqual(c[op, "cond", True, True], 1, op)
            self.assertEqual(c[op, "unsupported"], 0, op)        # unused fields are ignored (DOMAIN_V8 §1)
            if op in UNUSED:
                self.assertGreaterEqual(c[op, "unused nonzero", "ok"], 1, op)
            if op in NUMBER_OPS:
                self.assertGreaterEqual(c[op, "unsupported_number"], 3, op)
            elif op != "float_i32":
                self.assertEqual(c[op, "unsupported_number"], 0, op)
        self.assertEqual(c["float_i32", "unsupported_number"], 0)
        for op in g8.v8.CARRY_OPS:
            self.assertGreaterEqual(c[op, "c", 0], 5, op)
            self.assertGreaterEqual(c[op, "c", 1], 5, op)
        for op in g8.v8.ADDER_OPS:
            for f in ("av", "ac"):
                self.assertGreaterEqual(c[op, f, 0], 3, (op, f))
                self.assertGreaterEqual(c[op, f, 1], 3, (op, f))
        for op in g8.TO_FIXED:
            self.assertGreaterEqual(c[op, "tie"], 4, op)
            self.assertGreaterEqual(c[op, "lead30"], 1, op)
        for op in ("fix_f32", "fix_by_f32"):
            self.assertEqual(c[op, "tie", 1], 0, op)          # ties to even
        for op in ("fix_by_f32", "trunc_by_f32", "float_by_i32"):
            for s in (-128, 127):
                self.assertGreaterEqual(c[op, "s", s] + c[op, "rejected_s", s], 1, (op, s))
            for s in (128, -129):
                self.assertGreaterEqual(c[op, "rejected_s", s], 1, (op, s))
        for op in g8.TO_FLOAT:
            self.assertGreaterEqual(c[op, ">24"], 10, op)
            self.assertGreaterEqual(c[op, "inexact"], 10, op)
        for op in g8.TO_FIXED:
            self.assertGreaterEqual(c[op, "2^31 edge rejected"], 1, op)
        self.__class__.counts = c

    def test_rz_and_rne_facts(self):
        """FLOAT truncates; FIX ties to even; TRUNC drops toward zero."""
        def one(op, x, y=0):
            r = s8.row_outcome(g8.op_row(g8.make_ins(op, x, y)))
            return r["result"]["R0"]
        self.assertEqual(one("float_i32", 0x01000003), "4b800001")
        self.assertEqual(one("float_i32", 0x7FFFFFFF), "4effffff")
        self.assertEqual(one("float_i32", 0xFEFFFFFD), "cb800001")
        self.assertEqual([one("fix_f32", b) for b in (0x3FC00000, 0x40200000, 0xC0200000)],
                         ["00000002", "00000002", "fffffffe"])
        self.assertEqual([one("trunc_f32", b) for b in (0x3FC00000, 0xBFC00000)], ["00000001", "ffffffff"])


if __name__ == "__main__":
    unittest.main()
