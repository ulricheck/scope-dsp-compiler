"""oracle.v3.exact: re-verify every v0.3 op row with the second exact method."""
import json
import struct
import unittest

from common_v3 import ORACLE, rows_v3
import v3_second as m2
import v3_exact as v3

KEYS_OK = ["op", "x", "y", "status_in", "result", "status_out"]
KEYS_REJ = KEYS_OK + ["error"]


def second(row):
    x = int(row["x"], 16)
    y = None if row["y"] == "-" else int(row["y"], 16)
    flags = m2.from_mask(int(row["status_in"], 16))
    try:
        r, out = m2.op(row["op"], x, y, flags)
    except m2.Reject as e:
        return None, None, e.error, e.cls
    return ("-" if row["op"] == "comp_f32" else f"{r:08x}"), f"{m2.to_mask(out):05x}", None, None


class ExactV3(unittest.TestCase):
    def test_ops_rows(self):
        for seed in (21065, 11):
            for row in rows_v3(seed, 1024, "ops"):
                res, st, err, _ = second(row)
                if err:
                    self.assertEqual(list(row), KEYS_REJ, row)
                    self.assertEqual((row["result"], row["status_out"], row["error"]), (None, None, err), row)
                else:
                    self.assertEqual(list(row), KEYS_OK, row)
                    self.assertEqual((row["result"], row["status_out"]), (res, st), row)

    def test_host_float_crosscheck(self):
        # Third path where host binary64 is exact: mul always (24x24 bits), add/sub
        # when the exponents differ by at most 29. struct packs with ties-to-even,
        # which is the v0.3.1 rule, so exact-tie rows are cross-checked too.
        n = 0
        for row in rows_v3(21065, 1024, "ops"):
            if row["op"] not in ("mul_f32", "add_f32", "sub_f32") or row["result"] is None:
                continue
            xb, yb = int(row["x"], 16), int(row["y"], 16)
            fx, fy = (struct.unpack(">f", b.to_bytes(4, "big"))[0] for b in (xb, yb))
            ex, ey = (xb >> 23) & 0xFF, (yb >> 23) & 0xFF
            if row["op"] == "mul_f32":
                p = fx * fy
            elif xb and yb and abs(ex - ey) > 29:
                continue
            else:
                p = fx + fy if row["op"] == "add_f32" else fx - fy
            self.assertEqual(struct.pack(">f", p).hex(), row["result"], row)
            n += 1
        self.assertGreater(n, 250)

    def test_status_rules(self):
        # Bits outside the op's unit are untouched; sticky bits only ever set.
        for row in rows_v3(21065, 1024, "ops"):
            if row["status_out"] is None:
                continue
            si, so = int(row["status_in"], 16), int(row["status_out"], 16)
            sticky = v3.ALL & ~(v3.ALU_ASTAT | v3.MUL_ASTAT)
            self.assertEqual(so & si & sticky, si & sticky, row)
            if row["op"] in ("mul_f32", "mul_ssfr"):
                self.assertEqual(so & ~v3.MUL_ASTAT, si & ~v3.MUL_ASTAT, row)
            else:
                self.assertEqual(so & v3.MUL_ASTAT, si & v3.MUL_ASTAT, row)
                if row["op"] != "add_i32":
                    self.assertEqual(so & sticky, si & sticky, row)

    def test_coverage(self):
        rows = rows_v3(21065, 1024, "ops")
        ops = {r["op"] for r in rows}
        self.assertEqual(ops, {"mul_f32", "add_f32", "sub_f32", "pass_f32", "comp_f32", "add_i32", "mul_ssfr"})
        sts = {r["status_in"] for r in rows}
        self.assertTrue({"00000", "7ffff"} <= sts and len(sts) > 100)
        classes = {}
        for r in rows:
            res = second(r)
            if res[2]:
                classes[res[3]] = classes.get(res[3], 0) + 1
        for c in ("operand", "zero", "neg_zero", "tiny", "overflow", "ssfr_a", "ssfr_b", "ssfr_c"):
            self.assertIn(c, classes, classes)
        self.assertNotIn("tie", classes)             # v0.3.1: float ties round to even
        near = 0
        for r in rows:          # accepted float rows within 2^-8 ulp of a tie
            if r["op"] in ("mul_f32", "add_f32", "sub_f32") and r["result"] not in (None, "00000000"):
                near += self.near_tie(r)
        self.assertGreater(near, 20)
        av = sum(1 for r in rows if r["op"] == "add_i32" and int(r["status_out"], 16) & v3.B["av"])
        ac = sum(1 for r in rows if r["op"] == "add_i32" and int(r["status_out"], 16) & v3.B["ac"])
        eq = sum(1 for r in rows if r["op"] == "comp_f32" and r["x"] == r["y"])
        self.assertTrue(av > 10 and ac > 10 and eq > 20, (av, ac, eq))

    def test_v031_ties_and_zero_products(self):
        """D-021 coverage: ties per op in both directions, +0 products, -0 rejects."""
        rows = rows_v3(21065, 1024, "ops")
        up, down, zero_ok, zero_rej, max_tie = {}, {}, [], 0, 0
        for r in rows:
            op = r["op"]
            if op not in ("mul_f32", "add_f32", "sub_f32"):
                continue
            try:
                x, y = v3.value_n0(int(r["x"], 16)), v3.value_n0(int(r["y"], 16))
            except v3.Rejected:
                continue
            e = {"mul_f32": x * y, "add_f32": x + y, "sub_f32": x - y}[op]
            if op == "mul_f32" and e == 0:
                if r["result"] is None:
                    self.assertTrue(x < 0 or y < 0, r)
                    zero_rej += 1
                else:
                    self.assertTrue(x >= 0 and y >= 0, r)
                    self.assertEqual(r["result"], "00000000", r)
                    si, so = int(r["status_in"], 16), int(r["status_out"], 16)
                    self.assertEqual(so, si & ~v3.MUL_ASTAT, r)   # mn = mv = mu = mi = 0, rest unchanged
                    zero_ok.append((r["x"], r["y"]))
                continue
            if not v3.is_tie(e):
                continue
            if r["result"] is None:
                self.assertGreater(abs(e), v3.MAX_F32, r)          # only the MAX/2^128 tie
                max_tie += 1
                continue
            res = int(r["result"], 16)
            self.assertEqual(res & 1, 0, r)                        # to even
            rr = v3.f32_value(res)
            (up if abs(rr) > abs(e) else down)[op] = (up if abs(rr) > abs(e) else down).get(op, 0) + 1
        for op in ("mul_f32", "add_f32", "sub_f32"):
            self.assertGreaterEqual(up.get(op, 0) + down.get(op, 0), 16, (op, up, down))
            self.assertGreater(up.get(op, 0), 0, op)
            self.assertGreater(down.get(op, 0), 0, op)
        self.assertGreaterEqual(len(zero_ok), 16)
        self.assertIn(("00000000", "00000000"), zero_ok)
        self.assertTrue(any(x == "00000000" and y != x for x, y in zero_ok))
        self.assertTrue(any(y == "00000000" and y != x for x, y in zero_ok))
        self.assertGreaterEqual(zero_rej, 8)
        self.assertGreaterEqual(max_tie, 4)

    def test_hand_checked_v031(self):
        # HV-tie and HV-zero predictions (HARDWARE-VALIDATION.md), via the second method.
        cases = [("add_f32", 0x3F800000, 0x33800000, 0x3F800000), ("add_f32", 0x3F800001, 0x33800000, 0x3F800002),
                 ("mul_f32", 0x00000000, 0x3F800000, 0x00000000), ("mul_f32", 0x3FC00000, 0x3F800001, 0x3FC00002)]
        for op, x, y, want in cases:
            r, fl = m2.op(op, x, y, {"mu", "mn", "mv", "mi", "az"})
            self.assertEqual(r, want, (op, hex(x), hex(y)))
            if op == "mul_f32" and want == 0:
                self.assertEqual(fl, {"az"})                       # MU = 1 before -> 0 after
        for x, y in ((0x00000000, 0xBF800000), (0xBF800000, 0x00000000)):
            with self.assertRaises(m2.Reject) as cm:
                m2.op("mul_f32", x, y, set())
            self.assertEqual(cm.exception.cls, "neg_zero")
        with self.assertRaises(m2.Reject) as cm:
            m2.op("add_f32", 0x7F7FFFFF, 0x73000000, set())
        self.assertEqual(cm.exception.cls, "overflow")

    @staticmethod
    def near_tie(r):
        x, y = v3.value_n0(int(r["x"], 16)), v3.value_n0(int(r["y"], 16))
        e = {"mul_f32": x * y, "add_f32": x + y, "sub_f32": x - y}[r["op"]]
        rr = v3.f32_value(int(r["result"], 16))
        ulp = v3.f32_value(int(r["result"], 16) + 1) - rr if (int(r["result"], 16) & 0x7FFFFFFF) < 0x7F7FFFFF else 1
        d = abs(abs(e - rr) / ulp - v3.Fraction(1, 2))
        return d < v3.Fraction(1, 256)

    def test_rejected_v3(self):
        data = json.loads((ORACLE / "rejected_v3.json").read_text())
        self.assertEqual(list(data), ["schema", "rows"])
        self.assertEqual(data["schema"], "lab.reject.v3")
        seen = set()
        for op, x, y, err, cls in data["rows"]:
            self.assertEqual(err, "unsupported_number")
            res = second({"op": op, "x": x, "y": y, "status_in": "00000"})
            self.assertEqual(res[2:], ("unsupported_number", cls), (op, x, y))
            seen.add(cls)
        self.assertEqual(seen, {"operand", "zero", "neg_zero", "tiny", "overflow", "ssfr_a", "ssfr_b", "ssfr_c"})
        from common_v2 import run_script
        self.assertEqual(run_script("make_rejected_v3.py", "--check", check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
