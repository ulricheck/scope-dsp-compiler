"""oracle.v15.coverage: DOMAIN_V15 section 4 coverage of lab.v15ops.v1, each case recomputed from the inputs.

- H1 for each op (mul_f32, mf_mul_add, mf_mul_sub, mf_mul_addsub) and each sign pair, with mvs, mus, mis and mos
  = 0, 1 and unknown before: R[rn] = sign | 0x7F800000, X[rn] = 0, mn = sign, mv = 1, mu = mi = 0, mvs = 1,
  mos / mus / mis unchanged; mul_f32 leaves the ALU flags alone; the ALU part of a multifunction equals v0.14 with
  the product discarded (v14_exact);
- the rule-4 boundary on both sides by exact rational arithmetic (|e| >= (2^32 - 1/2) 2^96 overflows; the exact
  tie rounds to even, 2^128, and overflows); finite rows equal RN_32(e) computed here; pairs one significand ulp
  apart straddle the boundary; the largest finite F40 is reached;
- the same-destination multifunction (product discarded) still G3, RND32 = 1 still rejected, a later float read
  of +-Inf rejected, an integer read and a DM store see the bits (rows and programs);
- nc rows equal v0.14 (v14_exact); the v0.14 slice samples every v0.14 tag.
"""
import collections
import json
import math
import unittest
from fractions import Fraction

from common_v15 import V14_FILE, data_v15, flags
import generate_v12 as g12
import v14_exact as v14

SIGN, INF = 0x80000000, 0x7F800000
H1_OPS = ("mul_f32", "mf_mul_add", "mf_mul_sub", "mf_mul_addsub")
LIMIT = (Fraction(1 << 32) - Fraction(1, 2)) * Fraction(2) ** 96
MAXF = Fraction((1 << 32) - 1) * Fraction(2) ** 96
MUL_FLAGS = ["mn", "mv", "mu", "mi", "mvs", "mos", "mus", "mis"]
ALU_FLAGS = ["az", "av", "an", "ac", "as", "ai", "af"]


def val(reg_hex, x_hex):
    """Exact value of a nonzero normal F40 word (own decoding)."""
    r, x = int(reg_hex, 16), int(x_hex, 16)
    e = (r >> 23) & 0xFF
    assert 0 < e < 255, (reg_hex, x_hex)
    v = Fraction(((1 << 31) | ((r & 0x7FFFFF) << 8) | x), 1 << 31) * Fraction(2) ** (e - 127)
    return -v if r & SIGN else v


def rn32(e):
    """RN (ties to even) of e to a 32-bit significand, -> (r, x) hex; e finite after rounding."""
    a = abs(e)
    E = math.floor(math.log2(a))
    while Fraction(2) ** E > a:
        E -= 1
    while Fraction(2) ** (E + 1) <= a:
        E += 1
    q = a / Fraction(2) ** (E - 31)
    n = math.floor(q)
    if q - n > Fraction(1, 2) or (q - n == Fraction(1, 2) and n & 1):
        n += 1
    if n == 1 << 32:
        n, E = n >> 1, E + 1
    assert -126 <= E <= 127
    f = n - (1 << 31)
    r = (SIGN if e < 0 else 0) | ((E + 127) << 23) | (f >> 8)
    return f"{r:08x}", f"{f & 0xFF:02x}"


def operands(r):
    i = r["in"]
    return (i[f"R{r['rx']}"], i[f"X{r['rx']}"]), (i[f"R{r['ry']}"], i[f"X{r['ry']}"])


def v14_outcome(r, **change):
    ins, m = g12.machine(r)
    ins.update(change)
    try:
        o = v14.execute(ins, m)
    except v14.Rejected as e:
        return e.error, None
    return "ok", o


class CoverageV15(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v15()
        cls.rows, cls.progs = d["rows"], d["programs"]
        cls.by = collections.defaultdict(list)
        for r in cls.rows:
            cls.by[r["tag"].split(":")[0] if r["tag"].startswith("v14:") else r["tag"]].append(r)

    def check_h1(self, r):
        """One H1 row against the section 1 table. -> (sign of x, sign of y)."""
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(int(r["mode1"], 16) & 0x10000, 0, r)
        (xr, _), (yr, _) = operands(r)
        sx, sy = int(xr, 16) >> 31, int(yr, 16) >> 31
        res = r["result"]
        self.assertEqual((res[f"R{r['rn']}"], res[f"X{r['rn']}"]), (f"{(sx ^ sy) << 31 | INF:08x}", "00"), r)
        fi = flags(r["status_in"], r["in"]["unknown"], MUL_FLAGS + ALU_FLAGS)
        fo = flags(r["status_out"], r["result"]["unknown"], MUL_FLAGS + ALU_FLAGS)
        self.assertEqual({f: fo[f] for f in MUL_FLAGS},
                         dict(mn=sx ^ sy, mv=1, mu=0, mi=0, mvs=1, mos=fi["mos"], mus=fi["mus"], mis=fi["mis"]), r)
        if r["op"] == "mul_f32":
            self.assertEqual({f: fo[f] for f in ALU_FLAGS}, {f: fi[f] for f in ALU_FLAGS}, r)
            self.assertEqual(sorted(k for k in res if k[0] == "R"), [f"R{r['rn']}"], r)
        else:
            self.assertNotEqual(r["rn"], r["ra"], r)
            e, o = v14_outcome(r, rn=r["ra"])                  # the product discarded: ALU part as v0.14
            self.assertEqual(e, "ok", r)
            for k, (rv, xv) in o["result"].items():
                self.assertEqual((res[f"R{k}"], res[f"X{k}"]), (f"{rv:08x}", f"{xv:02x}"), r)
            self.assertEqual(o["status"] & v14.v13.ALU_ASTAT, int(r["status_out"], 16) & v14.v13.ALU_ASTAT, r)
        e14, _ = v14_outcome(r)
        self.assertEqual(e14, "unsupported_number", r)
        return sx, sy

    def test_h1(self):
        seen = set()
        for t in ("H1:pos", "H1:neg"):
            for r in self.by[t]:
                sx, sy = self.check_h1(r)
                self.assertEqual(t, "H1:neg" if sx ^ sy else "H1:pos")
                fi = flags(r["status_in"], r["in"]["unknown"], ["mvs", "mus", "mis", "mos"])
                for f, v in fi.items():
                    seen.add((r["op"], sx, sy, f, v))
        for op in H1_OPS:
            for sx in (0, 1):
                for sy in (0, 1):
                    for f in ("mvs", "mus", "mis", "mos"):
                        for v in (0, 1, "U"):
                            self.assertIn((op, sx, sy, f, v), seen)

    def test_boundary(self):
        sides = collections.Counter()
        fin, ovf = set(), set()
        for t in ("bound:finite", "bound:overflow", "bound:tie", "hand"):
            for r in self.by[t]:
                if r["op"] not in H1_OPS or r["status"] != "ok" or int(r["mode1"], 16) & 0x10000:
                    continue
                if r["op"] != "mul_f32" and (r["rn"] == r["ra"] or (r["op"] == "mf_mul_addsub" and r["rn"] == r["rs"])):
                    continue                                   # a discarded product (G3)
                (xr, xx), (yr, yx) = operands(r)
                e = val(xr, xx) * val(yr, yx)
                over = abs(e) >= LIMIT
                if t == "hand":
                    side = "overflow" if over else "finite"
                else:
                    side = t.split(":")[1]
                    self.assertEqual(over, side != "finite", r)
                    if side == "tie":
                        self.assertEqual(abs(e), LIMIT, r)
                if over:
                    self.check_h1(r)
                    ovf.add((r["op"], xr, xx, yr, yx))
                else:
                    res = r["result"]
                    self.assertEqual((res[f"R{r['rn']}"], res[f"X{r['rn']}"]), rn32(e), r)
                    fo = flags(r["status_out"], r["result"]["unknown"], ["mv", "mn"])
                    self.assertEqual(fo, {"mv": 0, "mn": int(e < 0)}, r)
                    fin.add((r["op"], xr, xx, yr, yx))
                    if abs(e) > MAXF:
                        sides["rounds_down_to_max"] += 1
                    if rn32(abs(e)) == ("7f7fffff", "ff"):
                        sides["max"] += 1
                sides[side] += 1
        self.assertGreater(sides["finite"], 50)
        self.assertGreater(sides["overflow"], 50)
        self.assertGreaterEqual(sides["tie"], 16)
        self.assertGreater(sides["max"], 0)
        self.assertGreater(sides["rounds_down_to_max"], 0)
        # straddling pairs: the overflowing y is one 32-bit significand ulp above a finite y
        pairs = 0
        for op, xr, xx, yr, yx in ovf:
            ysig = ((int(yr, 16) & 0x7FFFFF) << 8 | int(yx, 16)) - 1
            if ysig < 0:
                continue
            y2 = (int(yr, 16) & 0xFF800000) | (ysig >> 8)
            if (op, xr, xx, f"{y2:08x}", f"{ysig & 0xFF:02x}") in fin:
                pairs += 1
        self.assertGreater(pairs, 50)

    def test_discarded_still_g3(self):
        n = 0
        for t in ("nc:discarded", "nc:bound_discarded_finite", "nc:bound_discarded_overflow"):
            for r in self.by[t]:
                self.assertTrue(r["rn"] == r["ra"] or (r["op"] == "mf_mul_addsub" and r["rn"] == r["rs"]), r)
                want = {f"R{r['ra']}"} | ({f"R{r['rs']}"} if r["op"] == "mf_mul_addsub" else set())
                self.assertEqual({k for k in r["result"] if k[0] == "R"}, want, r)   # no product written
                n += 1
        self.assertGreater(n, 150)
        self.assertTrue(any(r["result"]["R9"] != f"{INF:08x}" for r in self.by["nc:bound_discarded_overflow"]))

    def test_rnd32_1(self):
        rej = collections.Counter()
        for r in self.by["nc:rnd32_1"]:
            self.assertEqual(int(r["mode1"], 16) & 0x10000, 0x10000)
            if r["status"] == "unsupported_number":
                rej[r["op"]] += 1
        for op in H1_OPS:
            self.assertGreater(rej[op], 5, op)
        for r in self.by["hand"]:
            if int(r["mode1"], 16) & 0x10000:
                self.assertEqual(r["status"], "unsupported_number")

    def test_consumers(self):
        for r in self.by["C:float_read"]:
            self.assertEqual(r["status"], "unsupported_number", r)
        for r in self.by["C:int_read"] + self.by["C:store"]:
            self.assertEqual(r["status"], "ok", r)
        words = {v for r in self.by["C:store"] for v in r["dm_out"].values()}
        self.assertEqual(words, {"7f800000", "ff800000"})
        for r in self.by["C:store"]:
            self.assertEqual(list(r["dm_out"].values()), [r["in"]["R9"]], r)
        self.assertGreater(len(self.by["C:float_read"]), 30)
        # programs: an H1 result stored to DM, then read as a float -> rejected
        line = [p for p in self.progs if p["tag"] == "H:line"]
        self.assertTrue(any(set(p["state_out"]["dm"].values()) == {"ff800000", "7f800000"} for p in line))
        self.assertTrue(any(p["status"] == "unsupported_number" and p["pm"][-1][1]["op"] == "add_f32" for p in line))
        self.assertTrue(all(p["status"] == "unsupported_number" for p in self.progs if p["tag"] == "H:rnd32_1"))

    def test_r15_1_error_order(self):
        """R15-1: H1 lifts only rule 4; a taken JUMP (PC, d) with an H1 compute and an out-of-range target is
        unsupported_state with the Machine unchanged (v0.14: unsupported_number); in range it writes +-Inf."""
        import generate_v13 as g13
        n = collections.Counter()
        for p in self.progs:
            if p["tag"] != "H:r15_1":
                continue
            S = g13.dec_state(p["state_in"], g13.dec_pm(p["pm"]))
            e14 = v14.run(S, int(p["stop_pc"], 16), p["max_steps"])[0]
            w = p["pm"][0][1]
            pc, d = int(p["pm"][0][0], 16), int(w["imm"], 16)
            target = pc + (d - 64 if d & 0x20 else d)
            taken = w["cond"] == "always" or int(p["state_in"]["status"], 16) & 1
            if taken and not 0 <= target < 1 << 24:
                self.assertEqual((p["status"], p["steps"], p["state_out"]), ("unsupported_state", 0, p["state_in"]),
                                 p)
                self.assertEqual(e14, "unsupported_number", p)
                n["order"] += 1
            elif taken:
                self.assertEqual(p["status"], "step_limit", p)
                self.assertIn(p["state_out"]["r"][9], ("7f800000", "ff800000"), p)
                self.assertEqual(e14, "unsupported_number", p)
                n["in_range"] += 1
            elif pc == 0xFFFFFF:                                   # R15-5: the sequential pc would be 2^24
                self.assertEqual((p["status"], p["steps"], p["state_out"]), ("bad_address", 0, p["state_in"]), p)
                n["not_taken_top"] += 1
            else:
                self.assertEqual(p["state_out"]["r"][9], p["state_in"]["r"][9], p)
                n["not_taken"] += 1
        self.assertGreaterEqual(n["order"], 20)
        self.assertGreater(n["in_range"], 0)
        self.assertGreater(n["not_taken"], 0)
        self.assertEqual(n["not_taken_top"], 3)

    def test_r15_5_sequential_bound(self):
        """R15-5: at pc = 0xFFFFFF, step() returns bad_address with 0 steps and the Machine unchanged unless the
        next pc is not sequential: a taken nondelayed jump outside a slot, the last delay slot, a loop-back."""
        n = collections.Counter()
        for p in self.progs:
            if not p["tag"].startswith("H:r15_5"):
                continue
            s = p["state_in"]
            w = dict(p["pm"])[s["pc"]] if s["pc"] in dict(p["pm"]) else None
            if p["tag"] == "H:r15_5:top":
                st = int(s["status"], 16)
                jump = w["op"] == "jump_pc6"
                waived = jump and not w["delayed"] and (w["cond"] == "always" or ("az" not in s["unknown"] and st & 1))
                if jump and not w["delayed"] and w["cond"] == "eq" and "az" in s["unknown"]:
                    self.assertEqual((p["status"], p["steps"], p["state_out"]), ("bad_address", 0, s), p)  # O15-2
                    n["undecided"] += 1
                elif waived:
                    self.assertEqual((p["steps"], p["state_out"]["pc"]), (1, "fffffe"), p)
                    n["waived"] += 1
                else:
                    self.assertEqual((p["status"], p["steps"], p["state_out"]), ("bad_address", 0, s), p)
                    n["bound"] += 1
            elif p["tag"] == "H:r15_5:slot":
                if s["slots"] == 2:
                    self.assertEqual((p["status"], p["steps"], p["state_out"]), ("bad_address", 0, s), p)
                    n["slot2"] += 1
                else:
                    self.assertGreaterEqual(p["steps"], 1, p)             # the last slot goes to the target
                    n["slot1"] += 1
            else:
                self.assertEqual(p["status"], "bad_address", p)
                self.assertEqual(p["pc"], "ffffff", p)
                n[p["tag"]] += 1
        self.assertGreaterEqual(n["bound"], 20)
        for k in ("waived", "undecided", "slot2", "slot1", "H:r15_5:loop", "H:r15_5:line"):
            self.assertGreater(n[k], 0, k)
        loop = [p for p in self.progs if p["tag"] == "H:r15_5:loop"][0]
        self.assertEqual(loop["steps"], 4)                                # two passes; the exit is bad_address

    def test_unchanged_neighbours(self):
        """C:* and nc:* rows equal v0.14 (v14_exact) exactly (incl. the ALU part outside the domain)."""
        n = 0
        for t, rows in self.by.items():
            if not t.startswith(("nc:", "C:")):
                continue
            for r in rows:
                e, o = v14_outcome(r)
                self.assertEqual(r["status"], e, r)
                if e == "ok":
                    res = {f"R{k}": f"{v[0]:08x}" for k, v in o["result"].items()}
                    self.assertEqual({k: v for k, v in r["result"].items() if k[0] == "R"}, res, r)
                    self.assertEqual((int(r["status_out"], 16), v14.mask_of(r["result"]["unknown"])),
                                     (o["status"], o["unknown"]), r)
                n += 1
        for t in ("nc:discarded", "nc:alu_outside", "nc:no_overflow", "nc:rnd32_1", "nc:mul_f32", "nc:cond_false"):
            self.assertTrue(self.by[t], t)
        self.assertGreater(sum(r["status"] == "unsupported_number" for r in self.by["nc:alu_outside"]), 20)
        self.assertGreater(n, 400)

    def test_regression_sample(self):
        v14rows = json.loads(V14_FILE.read_text(encoding="utf-8"))["rows"]
        tags = {r["tag"] for r in v14rows}
        slice_tags = {r["tag"][4:] for r in self.by["v14"]}
        self.assertEqual(slice_tags, tags)
        self.assertGreater(len(self.by["v14"]), 1000)


if __name__ == "__main__":
    unittest.main()
