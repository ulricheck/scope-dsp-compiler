"""oracle.v10.ops: lab.v10ops.v1 schema, fixed rows (hand expectations, also
on the second method), and the coverage of the task: every n in -31..31 per
shift op and form, out-of-domain counts, bit positions, field edges and
out-of-domain specs, both SE signs, OR forms with Rn != 0, btst, a false
IF c skipping the domain check, the shifter changing only sz/sv/ss."""
import re
import unittest
from collections import defaultdict

from common_v10 import ROW_IN, ROW_OUT, outcome, rows_v10
import v10_second as s10
import generate_v10 as g10

HEX8 = re.compile(r"^[0-9a-f]{8}$")
HEX6 = re.compile(r"^[0-3][0-9a-f]{5}$")
SHF = 0x380000
STATUSES = {"ok", "unsupported", "bad_register", "unsupported_state", "unsupported_number"}
OPS = g10.v10.OP_NAMES
SHIFTS = [o for o in OPS if g10.v10.kind_of(o) == "shift"]
BITS = [o for o in OPS if g10.v10.kind_of(o) == "bit"]
FIELDS = [o for o in OPS if g10.v10.kind_of(o) == "field"]


def s32(v):
    return v - (1 << 32) if v >> 31 else v


def operand(r):
    """The raw operand of a row: _r y = R[ry], _i imm (None if not readable)."""
    if r["op"].endswith("_r"):
        v = r["in"].get(f"R{r['ry']}")
        return None if v is None else int(v, 16)
    return int(r["imm"], 16)


def computed(r):
    if r["status"] != "ok":
        return False
    return s10.condition(r["cond"], s10.flags_of(r["status_in"]))


def count_of(r):
    v = operand(r)
    if r["op"].endswith("_r"):
        return s32(v)
    return (v & 0xFF) - 256 if v & 0x80 else v & 0xFF


class OpsV10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v10(21065, 1024, "ops")

    def test_schema(self):
        self.assertEqual(len(self.rows), len(g10.FIXED_OPS) + len(g10.sweep_rows()) + 1024)
        for r in self.rows:
            self.assertEqual(tuple(r), ROW_IN + ROW_OUT)
            self.assertIn(r["op"], OPS)
            self.assertIn(r["cond"], ("always", "eq", "ne", "lt", "ge", "le", "gt"))
            self.assertRegex(r["imm"], HEX8)
            self.assertRegex(r["status_in"], HEX6)
            for k, v in r["in"].items():
                self.assertRegex(k, r"^R([0-9]|1[0-5])$")
                self.assertRegex(v, HEX8)
            self.assertIn(r["status"], STATUSES)
            if r["status"] != "ok":
                self.assertEqual((r["result"], r["status_out"]), (None, None))
                continue
            self.assertRegex(r["status_out"], HEX6)
            if not computed(r) or r["op"].startswith("btst"):
                self.assertEqual(r["result"], {})
            else:
                self.assertEqual(list(r["result"]), [f"R{r['rn']}"])
            if r["op"].endswith("_i") and r["status"] != "unsupported":
                self.assertLess(int(r["imm"], 16), 4096)

    def test_fixed_rows(self):
        for idx, (inp, exp, note) in enumerate(g10.FIXED_OPS):
            r = self.rows[idx]
            self.assertEqual({k: r[k] for k in ROW_IN}, inp, note)
            self.assertEqual(tuple(r[k] for k in ROW_OUT), exp, note)
            self.assertEqual(s10.row_outcome(r), outcome(r), note)

    def test_flags_only_shifter(self):
        n = 0
        for r in self.rows:
            if r["status"] != "ok":
                continue
            a, b = int(r["status_in"], 16), int(r["status_out"], 16)
            self.assertEqual(a & ~SHF, b & ~SHF, r)
            if computed(r):
                self.assertEqual(b >> 21, 0, r)                     # ss = 0
                n += 1
            else:
                self.assertEqual(a, b, r)
        self.assertGreater(n, 1500)
        for st in ("000000", "3fffff"):
            self.assertTrue(any(r["status_in"] == st and computed(r) for r in self.rows), st)

    def test_every_count_per_shift_op(self):
        seen = defaultdict(set)
        bad = defaultdict(set)
        for r in self.rows:
            if r["op"] in SHIFTS and r["cond"] == "always" and r["status"] in ("ok", "unsupported_number") \
                    and operand(r) is not None:
                (seen if r["status"] == "ok" else bad)[r["op"]].add(count_of(r))
        for op in SHIFTS:
            self.assertEqual(seen[op], set(range(-31, 32)), op)
            want = {32, -32, 128, -128, 0x100, -(1 << 31)} if op.endswith("_r") else {32, -32, -128, 127}
            self.assertLessEqual(want, bad[op], op)
            self.assertFalse(bad[op] & set(range(-31, 32)), op)

    def test_bit_positions(self):
        ok, bad = defaultdict(set), defaultdict(set)
        for r in self.rows:
            if r["op"] in BITS and r["cond"] == "always" and operand(r) is not None:
                if r["status"] == "ok":
                    ok[r["op"]].add(count_of(r))
                elif r["status"] == "unsupported_number":
                    bad[r["op"]].add(count_of(r))
        for op in BITS:
            self.assertLessEqual({0, 31, 32, 127}, ok[op], op)
            self.assertLessEqual({-1, 128} if op.endswith("_r") else {-1, -128}, bad[op], op)
            self.assertFalse(bad[op] & set(range(0, 128)), op)

    def test_btst_writes_nothing(self):
        n = 0
        for r in self.rows:
            if r["op"].startswith("btst") and computed(r):
                self.assertEqual(r["result"], {})
                p = count_of(r)
                x = int(r["in"][f"R{r['rx']}"], 16)
                st = int(r["status_out"], 16)
                self.assertEqual(bool(st >> 20 & 1), p > 31 or not x >> p & 1, r)
                self.assertEqual(bool(st >> 19 & 1), p > 31, r)
                n += 1
        self.assertGreater(n, 60)

    def test_field_edges_and_signs(self):
        ok, bad, signs = defaultdict(set), defaultdict(set), defaultdict(set)
        for r in self.rows:
            if r["op"] not in FIELDS or r["cond"] != "always" or operand(r) is None:
                continue
            sp = operand(r)
            if r["status"] == "unsupported_number":
                if sp >> 12:
                    bad[r["op"]].add("high")
                elif (sp >> 6) & 63 == 0:
                    bad[r["op"]].add("len0")
                elif (sp & 63) + (sp >> 6 & 63) == 33:
                    bad[r["op"]].add("sum33")
                continue
            if r["status"] != "ok":
                continue
            b6, l6 = sp & 63, sp >> 6 & 63
            ok[r["op"]].update({"len1"} if l6 == 1 else set())
            ok[r["op"]].update({"len32"} if l6 == 32 else set())
            ok[r["op"]].update({"sum32"} if b6 + l6 == 32 else set())
            x = int(r["in"][f"R{r['rx']}"], 16)
            sign = (x >> (l6 - 1) if "fdep" in r["op"] else x >> (b6 + l6 - 1)) & 1
            signs[r["op"]].add(sign)
            if r["op"].startswith("or_") and int(r["in"][f"R{r['rn']}"], 16) and r["rn"] not in (r["rx"], r["ry"]):
                ok[r["op"]].add("z")
        for op in FIELDS:
            self.assertLessEqual({"len1", "len32", "sum32"}, ok[op], op)
            self.assertLessEqual({"len0", "sum33"} | ({"high"} if op.endswith("_r") else set()), bad[op], op)
            self.assertEqual(signs[op], {0, 1}, op)
            if op.startswith("or_"):
                self.assertIn("z", ok[op], op)

    def test_or_forms_rn_nonzero(self):
        for op in OPS:
            if not op.startswith("or_"):
                continue
            hits = [r for r in self.rows if r["op"] == op and computed(r) and int(r["in"][f"R{r['rn']}"], 16)]
            self.assertGreater(len(hits), 20, op)

    def test_false_condition_skips_domain(self):
        hit = set()
        for r in self.rows:
            if r["status"] == "ok" and not computed(r):
                self.assertEqual((r["result"], r["status_out"]), ({}, r["status_in"]))
                f = dict(r, cond="always")
                if s10.row_outcome(f)["status"] == "unsupported_number":
                    hit.add(r["op"])
        self.assertEqual(hit, set(OPS))

    def test_dataex_rule(self):
        """O10-1: a data8 _i op with imm[11:8] != sext(imm[7]) is unsupported, before every other check."""
        n = 0
        for r in self.rows:
            imm = int(r["imm"], 16)
            if r["op"].endswith("_i") and r["op"] not in FIELDS and imm < 4096 \
                    and imm >> 8 != (0xF if imm & 0x80 else 0):
                self.assertEqual(r["status"], "unsupported", r)
                n += 1
        self.assertGreaterEqual(n, 8)

    def test_error_order(self):
        kinds = {r["status"] for r in self.rows}
        self.assertEqual(kinds, STATUSES)


if __name__ == "__main__":
    unittest.main()
