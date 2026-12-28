"""oracle.v11.ops: lab.v11ops.v1 rows (DOMAIN_V11 section 5).

- key order, hex widths, `in` = R/X of exactly the registers read;
- the hand rows and their expectations;
- MODE1 = 0x00010000 equals v0.10: every row of the v0.3, v0.5, v0.8, v0.9
  and v0.10 outputs (seed 21065, count 1024) converted to v0.11 gives the
  old outcome (FLOAT: x = the 8 bits below binary32, the one documented
  change);
- coverage for every float op in both RND32 values: x != 0 operands, ties at
  the 32-bit (RND32 = 0) and 24-bit (RND32 = 1) boundary, rows where the modes
  differ in r, COMP/MIN/MAX of equal r with different x, FIX/TRUNC near
  halves and the domain bounds, FLOAT with > 24 significant bits then a
  consumer; fixed-point ops on x != 0; every required-0 MODE1 bit; MODE1
  stores with carried bits; carried bits never change an outcome.
"""
import unittest
from fractions import Fraction

from common_v11 import rows_v11
import generate_v11 as g11
import v11_exact as v11

D, Z = 0x00010000, 0x00000000
ARITH = ("mul_f32", "add_f32", "sub_f32", "mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub")
CVT = ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32")


def regs(row):
    out = {}
    for k, v in row["in"].items():
        out.setdefault(int(k[1:]), [0, 0])[0 if k[0] == "R" else 1] = int(v, 16)
    return {k: tuple(v) for k, v in out.items()}


def rnd(row):
    return int(row["mode1"], 16) >> 16 & 1


def inputs_key(row):
    return tuple((k, str(row[k])) for k in g11.ROW_IN if k not in ("tag", "mode1"))


def exact_parts(row):
    """Exact results of the rounding components of an arithmetic row."""
    r, t = regs(row), rnd(row)

    def val(k):
        a = r[row[k]]
        return v11.value40(a[0], 0 if t else a[1])
    op = row["op"]
    if op in ("mul_f32", "add_f32", "sub_f32"):
        x, y = val("rx"), val("ry")
        return [x * y if op == "mul_f32" else x + y if op == "add_f32" else x - y]
    parts = []
    if op != "addsub_f32":
        parts.append(val("rx") * val("ry"))
    xa, ya = val("rxa"), val("rya")
    parts.append(xa - ya if op == "mf_mul_sub" else xa + ya)
    if op in ("addsub_f32", "mf_mul_addsub"):
        parts.append(xa - ya)
    return parts


class OpsV11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v11()
        cls.ok = [r for r in cls.rows if r["status"] == "ok"]

    def test_keys_and_widths(self):
        keys = list(g11.ROW_IN + g11.ROW_OUT)
        for r in self.rows:
            self.assertEqual(list(r), keys)
            self.assertEqual(len(r["mode1"]), 8)
            self.assertEqual(len(r["status_in"]), 6)
            ins, _ = g11.machine(r)
            want = []
            for k in sorted(v11.reads(ins)):
                want += [f"R{k}", f"X{k}"]
            self.assertEqual(list(r["in"]), want, r)
            for k, v in r["in"].items():
                self.assertEqual(len(v), 8 if k[0] == "R" else 2)
            if r["status"] == "ok":
                self.assertEqual(len(r["status_out"]), 6)
                ks = list(r["result"])
                self.assertEqual(ks[1::2], ["X" + k[1:] for k in ks[0::2]])
            else:
                self.assertEqual([r[k] for k in g11.ROW_OUT[1:]], [None] * 5)

    def test_hand_rows(self):
        hand = g11.hand_rows()
        self.assertEqual(self.rows[:len(hand)], hand)
        self.assertGreaterEqual(len(hand), 60)

    def test_mode1_default_equals_earlier_contracts(self):
        import generate_v3 as g3
        import generate_v5 as g5
        import generate_v8 as g8
        import generate_v9 as g9
        import generate_v10 as g10
        n = 0
        for tag, gen in (("v3", g3), ("v5", g5), ("v8", g8), ("v9", g9), ("v10", g10)):
            for r in gen.generate(21065, 1024, "ops"):
                inp, want = g11.CONVERT[tag](r)
                got = g11.outcome(g11.op_row(inp))
                ok = g11.same_v10_outcome(want, got) if tag == "v10" else want == got
                self.assertTrue(ok, (tag, r, got))
                n += 1
        self.assertGreater(n, 6000)
        # and the converted fixed rows are in the file
        tags = {r["tag"] for r in self.rows}
        self.assertTrue({"v3", "v5", "v8", "v9", "v10"} <= tags)

    def test_float_coverage(self):
        for op in v11.FLOAT_OPS:
            for t in (0, 1):
                with self.subTest(op=op, rnd32=t):
                    sel = [r for r in self.ok if r["op"] == op and rnd(r) == t and r["computed"]]
                    self.assertGreater(len(sel), 10)
                    self.assertTrue(any(any(k[0] == "X" and v != "00" for k, v in r["in"].items()) for r in sel))
                    if op in ARITH:
                        p = 24 if t else 32
                        ties = [r for r in sel if any(v11.is_tie_p(e, p) for e in exact_parts(r))]
                        self.assertGreaterEqual(len(ties), 2)

    def test_modes_differ(self):
        groups = {}
        for r in self.rows:
            m = int(r["mode1"], 16)
            if m in (Z, D):
                groups.setdefault(inputs_key(r), {})[m] = r
        for op in v11.FLOAT_OPS:
            with self.subTest(op=op):
                pairs = [(g[Z], g[D]) for k, g in groups.items() if k[0] == ("op", op) and len(g) == 2]
                self.assertGreater(len(pairs), 5)
                diff = [(a, b) for a, b in pairs if g11.outcome(a) != g11.outcome(b)]
                if op in ("float_i32", "float_by_i32"):
                    self.assertEqual(diff, [])        # FLOAT rounds to 40 bits in both modes
                    continue
                self.assertTrue(diff)
                if op == "comp_f32":
                    self.assertTrue(any(a["status"] == b["status"] == "ok" and a["status_out"] != b["status_out"]
                                        for a, b in diff))
                elif op in ARITH or op in CVT:
                    self.assertTrue(any(a["status"] == b["status"] == "ok" and
                                        [v for k, v in a["result"].items() if k[0] == "R"] !=
                                        [v for k, v in b["result"].items() if k[0] == "R"] for a, b in diff), op)
                else:                                 # PASS/ABS/NEG/MIN/MAX keep r: x or the outcome differs
                    self.assertTrue(any(a["status"] == b["status"] == "ok" and a["result"] != b["result"]
                                        for a, b in diff), op)

    def test_equal_r_different_x(self):
        for op in ("comp_f32", "min_f32", "max_f32"):
            for t in (0, 1):
                sel = [r for r in self.ok if r["op"] == op and rnd(r) == t and r["rx"] != r["ry"]
                       and regs(r)[r["rx"]][0] == regs(r)[r["ry"]][0] and regs(r)[r["rx"]][1] != regs(r)[r["ry"]][1]]
                self.assertGreaterEqual(len(sel), 6, (op, t))
                if op == "comp_f32":
                    az = {bool(int(r["status_out"], 16) & v11.B["az"]) for r in sel}
                    self.assertEqual(az, {True} if t else {False}, (op, t))

    def test_fix_trunc_near_halves_and_bounds(self):
        for op in CVT:
            for t in (0, 1):
                sel = [r for r in self.rows if r["op"] == op and rnd(r) == t and r["status"] in ("ok",
                                                                                                  "unsupported_number")]
                near, top, out = 0, 0, 0
                for r in sel:
                    a = regs(r).get(r["rx"])
                    if a is None or int(r["mode1"], 16) & v11.REQUIRED_ZERO:
                        continue
                    try:
                        v = v11.value40(a[0], 0 if t else a[1])
                    except v11.Rejected:
                        continue
                    s = v11.v8.s32(regs(r)[r["ry"]][0]) if op.endswith("_by_f32") else 0
                    if not -128 <= s <= 127:
                        continue
                    v *= Fraction(2) ** s
                    frac = v - (v.numerator // v.denominator)
                    if a[1] and abs(frac - Fraction(1, 2)) <= Fraction(1, 1 << 29) and r["status"] == "ok":
                        near += 1
                    if r["status"] == "ok" and abs(v) >= (1 << 31) - (128 if t else 2):
                        top += 1
                    if r["status"] != "ok" and abs(v) >= 1 << 31:
                        out += 1
                self.assertGreaterEqual(near, 3, (op, t))
                self.assertGreaterEqual(out, 1, (op, t))
                if op in ("fix_f32", "trunc_f32"):
                    self.assertGreaterEqual(top, 2, (op, t))

    def test_o11_1_ruling(self):
        """DOMAIN_V11 section 3.2 (O11-1): FIX / FIX BY with |v| < 2^31 whose
        RNE value has magnitude >= 2^31 is unsupported_number; TRUNC is not."""
        seen = set()
        for r in self.rows:
            if r["op"] not in CVT or int(r["mode1"], 16) & v11.REQUIRED_ZERO or r["status"] == "bad_register":
                continue
            a = regs(r)[r["rx"]]
            try:
                v = v11.value40(a[0], 0 if rnd(r) else a[1])
            except v11.Rejected:
                continue
            s = v11.v8.s32(regs(r)[r["ry"]][0]) if r["op"].endswith("_by_f32") else 0
            if not -128 <= s <= 127:
                continue
            v *= Fraction(2) ** s
            if not (1 << 31) - Fraction(1, 2) <= abs(v) < 1 << 31:
                continue
            nearest = r["op"].startswith("fix")
            self.assertEqual(r["status"], "unsupported_number" if nearest else "ok", r)
            seen.add((r["op"], v > 0))
        self.assertEqual(seen, {(o, p) for o in CVT for p in (True, False)})

    def test_float_then_consumer(self):
        chains = {}
        for r in self.rows:
            if r["tag"].startswith("chain:"):
                chains.setdefault(r["tag"].rsplit(":", 1)[0], []).append(r)
        self.assertGreaterEqual(len(chains), 100)
        wide = differ = 0
        by_key = {}
        for tag, (f, c) in chains.items():
            self.assertEqual(f["op"], "float_by_i32")
            self.assertEqual(f["status"], "ok")
            self.assertEqual((c["in"]["R3"], c["in"]["X3"]), (f["result"]["R3"], f["result"]["X3"]))
            w = int(f["in"]["R1"], 16)
            m = abs(w - (1 << 32) if w >> 31 else w)
            wide += m.bit_length() > 24 and f["result"]["X3"] != "00"
            by_key.setdefault((c["op"], f["in"]["R1"], c["in"].get("R5")), {})[rnd(c)] = c
        for g in by_key.values():
            if len(g) == 2 and g[0]["status"] == g[1]["status"] == "ok" and g[0]["result"] != g[1]["result"]:
                differ += 1
        self.assertGreaterEqual(wide, 80)
        self.assertGreaterEqual(differ, 10)

    def test_fixed_point_ignores_x(self):
        names = g11.FIXED_PT + v11.SHIFTER_OPS
        for op in names:
            for t in (0, 1):
                sel = [r for r in self.ok if r["op"] == op and rnd(r) == t and r["computed"]
                       and any(k[0] == "X" and v != "00" for k, v in r["in"].items())]
                self.assertTrue(sel, (op, t))
        for r in self.ok:
            if r["op"] in names or r["op"] in CVT or r["op"] in v11.MEM_OPS:
                self.assertTrue(all(v == "00" for k, v in r["result"].items() if k[0] == "X"), r)

    def test_x_rules(self):
        for r in self.ok:
            if r["op"] in v11.FLOAT_OPS and rnd(r) == 1 and r["op"] not in ("float_i32", "float_by_i32"):
                self.assertTrue(all(v == "00" for k, v in r["result"].items() if k[0] == "X"), r)
            if r["op"] in ("dm_store_abs", "dm_store", "dm_store_post", "dm_store_pre", "dm_store_post6",
                           "dm_store_pre6"):
                self.assertEqual(list(r["dm_out"].values()), [r["in"][f"R{r['rn']}"]])
        xs = [r for r in self.ok if r["op"].startswith("dm_store") and r["in"].get(f"X{r['rn']}", "00") != "00"]
        self.assertGreaterEqual(len(xs), 20)

    def test_required_zero_bits(self):
        for name, bit in v11.REQUIRED_BITS.items():
            sel = [r for r in self.rows if int(r["mode1"], 16) & bit]
            self.assertTrue(all(r["status"] == "unsupported_state" for r in sel), name)
            self.assertGreaterEqual(len({r["op"] for r in sel}), 8, name)
        under = set()
        for r in self.rows:
            m = int(r["mode1"], 16)
            if m & v11.REQUIRED_ZERO:
                clear = dict(r, mode1=f"{m & ~v11.REQUIRED_ZERO:08x}")
                o = g11.op_row(clear)
                under.add(o["status"] if o["status"] != "ok" or o["computed"] else "false_condition")
        self.assertTrue({"ok", "unsupported", "bad_register", "bad_address", "false_condition"} <= under, under)

    def test_carried_bits_not_interpreted(self):
        n = 0
        for r in self.rows:
            m = int(r["mode1"], 16)
            if m & ~(v11.RND32 | v11.REQUIRED_ZERO) and not m & v11.REQUIRED_ZERO:
                plain = g11.op_row(dict(r, mode1=f"{m & v11.RND32:08x}"))
                a, b = g11.outcome(r), g11.outcome(plain)
                if r["op"] in v11.MODE1_OPS and a["status"] == "ok":
                    self.assertEqual(list(a["dm_out"].values()), [r["mode1"]])
                    a = dict(a, dm_out=None)
                    b = dict(b, dm_out=None)
                self.assertEqual(a, b, r)
                n += 1
        self.assertGreaterEqual(n, 80)

    def test_mode1_stores(self):
        sel = [r for r in self.ok if r["op"] in v11.MODE1_OPS]
        self.assertGreaterEqual(len(sel), 40)
        seen = set()
        for r in sel:
            self.assertEqual(r["result"], {})
            self.assertEqual(r["status_out"], r["status_in"])
            (addr, val), = r["dm_out"].items()
            self.assertEqual(val, r["mode1"])
            if r["op"] == "mode1_store":
                i = int(r["dag_in"][f"I{r['ireg']}"], 16)
                self.assertEqual(int(addr, 16), (i + int(r["imm"], 16)) % (1 << 32))
                self.assertEqual(r["dag_out"], r["dag_in"])
            else:
                self.assertEqual(addr, r["imm"])
            seen.add((r["op"], int(r["mode1"], 16) & ~v11.RND32 != 0))
        self.assertEqual(seen, {(o, c) for o in v11.MODE1_OPS for c in (False, True)})
        for bad in ("bad_register", "bad_address", "unsupported_state"):
            self.assertTrue(any(r["op"] == "mode1_store" and r["status"] == bad for r in self.rows), bad)


if __name__ == "__main__":
    unittest.main()
