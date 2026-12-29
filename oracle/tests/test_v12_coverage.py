"""oracle.v12.coverage: DOMAIN_V12 section 4 coverage of lab.v12ops.v1.

- every L-case on both sides of its old bound, per op: `L<k>:inside` (v0.11
  accepts), `L<k>:lifted` (v0.11 rejects, v0.12 accepts), with the class of
  each row checked against v11_exact;
- the "not lifted" list of section 2, each item, rejected with the v0.11 error;
  L6/L7/L8 under RND32 = 1 (`rnd32_1`);
- each unknown flag of section 3 produced, absorbed (a later known write, or
  a sticky flag already 1), and carried by an op that does not write it;
- every condition with each of az, an, af, av unknown: the "same" outcome,
  and the "differ" outcome (unsupported_state) wherever the flag is read;
- the counts per L-case (minimum per side).
"""
import collections
import unittest

from common_v12 import rows_v12
import generate_v12 as g12
import v11_exact as v11
import v12_exact as v12

LOPS = {
    "L1": v12.LIFT_SHIFT, "L2": v12.LIFT_BIT, "L3": v12.LIFT_FIELD,
    "L4": ("fix_f32", "fix_by_f32", "trunc_f32", "trunc_by_f32"), "L5": ("trunc_f32", "trunc_by_f32"),
    "L6": ("add_f32", "sub_f32", "mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub"),
    "L7": ("mul_f32", "mf_mul_add", "mf_mul_sub", "mf_mul_addsub"), "L8": ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"),
    "L9": ("dm_load_post", "dm_store_post"), "L10": ("dm_load_post6", "dm_store_post6"),
}
MIN_PER_SIDE = {"inside": 8, "lifted": 18}
PRODUCED = ("sv", "an", "av", "ai", "avs", "ais", "mn", "mv", "mu", "mi", "mvs", "mus", "mis")
STICKY = ("avs", "ais", "mvs", "mus", "mis")


def v11_status(row):
    ins, m = g12.machine(row)
    try:
        v11.execute(ins, m)
        return "ok"
    except v11.Rejected as e:
        return e.error


def regs(row):
    return {k: v for k, v in row["in"].items() if k != "unknown"}


class CoverageV12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v12()
        cls.by = collections.defaultdict(list)
        for r in cls.rows:
            if r["tag"].startswith("L"):
                cls.by[tuple(r["tag"].split(":"))].append(r)

    def test_classes(self):
        for (lk, side), rows in self.by.items():
            for r in rows:
                old = v11_status(r)
                if side == "inside":
                    self.assertEqual(old, "ok", r)
                elif side == "lifted":
                    self.assertIn(old, ("unsupported_number", "unsupported_state"), r)
                    self.assertEqual(r["status"], "ok", r)
                else:
                    self.assertEqual(r["status"], old, r)
                    self.assertNotEqual(old, "ok", r)

    def test_both_sides_per_op(self):
        counts = {}
        for lk, ops in LOPS.items():
            for side in ("inside", "lifted"):
                got = collections.Counter(r["op"] for r in self.by[(lk, side)])
                counts[(lk, side)] = sum(got.values())
                self.assertGreaterEqual(sum(got.values()), MIN_PER_SIDE[side], (lk, side))
                for op in ops:
                    if lk == "L8" and side == "inside":
                        continue
                    self.assertGreater(got[op], 0, (lk, side, op))
            self.assertGreater(len(self.by[(lk, "notlifted")]) + len(self.by[(lk, "rnd32_1")]), 0, lk)
        self.assertEqual(sorted({k[0] for k in self.by}), sorted(LOPS))

    def test_old_bound_neighbours(self):
        """The bound itself on both sides: n = +-31 / +-32, p = 127 / 128 and -1 / 0, FIX to 2^31 - 1 / 2^31,
        TRUNC of -1 / just above, M = L - 1 / L."""
        def has(lk, side, pred):
            return any(pred(r) for r in self.by[(lk, side)])

        def y(r):
            return int(r["in"]["R1"], 16)
        for n in (31, -31):
            self.assertTrue(has("L1", "inside", lambda r: r["op"].endswith("_r") and y(r) == n & 0xFFFFFFFF), n)
        for n in (32, -32):
            self.assertTrue(has("L1", "lifted", lambda r: y(r) == n & 0xFFFFFFFF), n)
        for p, side in ((0, "inside"), (127, "inside"), (128, "lifted"), (0xFFFFFFFF, "lifted")):
            self.assertTrue(has("L2", side, lambda r: y(r) == p), p)
        for want, side in ((0x7FFFFFFF, "inside"), (0xFFFFFFFF, "lifted"), (0x80000000, "lifted")):
            self.assertTrue(has("L4", side, lambda r: r["result"] and r["result"]["R2"] == f"{want:08x}"), want)
        self.assertTrue(has("L5", "inside", lambda r: r["result"]["R2"] == "ffffffff"))
        self.assertTrue(has("L5", "lifted", lambda r: r["in"]["R1"] == "bf7fffff"))
        for side, md in (("inside", 3), ("lifted", 4)):
            self.assertTrue(has("L9", side, lambda r: r["dag_in"].get("L1") == "00000004"
                                and int(r["dag_in"]["M2"], 16) == md), side)

    def test_not_lifted_list(self):
        nl = [r for (lk, side), rows in self.by.items() if side in ("notlifted", "rnd32_1") for r in rows]
        items = {
            "_i shifter forms": lambda r: r["op"].endswith("_i") and r["op"][:-2] in
            [o[:-2] for o in v12.LIFTED_SHIFTER],
            "btst outside V10": lambda r: r["op"].startswith("btst"),
            "FIX/TRUNC above 2^31": lambda r: r["op"] in LOPS["L4"] and r["tag"].startswith("L4"),
            "-0 operand": lambda r: any(v == "80000000" and regs(r).get("X" + k[1:]) == "00"
                                         for k, v in regs(r).items() if k[0] == "R") and r["op"] in LOPS["L6"] + ("mul_f32",),
            "RND32 = 1 L6": lambda r: r["tag"] == "L6:rnd32_1",
            "RND32 = 1 L7": lambda r: r["tag"] == "L7:rnd32_1",
            "RND32 = 1 L8": lambda r: r["tag"] == "L8:rnd32_1",
            "tiny discarded product": lambda r: r["tag"] == "L8:notlifted" and r["in"].get("R0") == "00800000"
            and r["rn"] == r["ra"],
            "invalid discarded product": lambda r: r["tag"] == "L8:notlifted" and r["in"].get("R0") == "7f800000",
            "M = -L, Type 3": lambda r: r["op"] in LOPS["L9"] and r["ireg"] != 7 and
            int(r["dag_in"]["M2"], 16) == (-int(r["dag_in"]["L1"], 16)) & 0xFFFFFFFF,
            "M = -L, Type 4": lambda r: r["op"] in LOPS["L10"] and r["ireg"] != 7 and
            (int(r["imm"], 16) - 64) == -int(r["dag_in"]["L1"], 16),
            "I7 postmodify, Type 3": lambda r: r["op"] in LOPS["L9"] and r["ireg"] == 7,
            "I7 postmodify, Type 4": lambda r: r["op"] in LOPS["L10"] and r["ireg"] == 7,
        }
        for name, pred in items.items():
            got = [r for r in nl if pred(r)]
            self.assertTrue(got, name)
            for r in got:
                self.assertNotEqual(r["status"], "ok", (name, r))

    def test_unknown_produced_absorbed_carried(self):
        produced, absorbed, carried, sticky1 = set(), set(), set(), set()
        for r in self.rows:
            if r["status"] != "ok":
                continue
            u_in, u_out = set(r["in"]["unknown"]), set(r["result"]["unknown"])
            st_in, st_out = int(r["status_in"], 16), int(r["status_out"], 16)
            produced |= u_out - u_in
            absorbed |= u_in - u_out
            if r["computed"]:
                carried |= u_in & u_out
            for f in STICKY:
                if st_in & v12.B[f] and st_out & v12.B[f] and r["tag"].startswith(("L4", "L8", "unk:sticky1", "hand")) \
                        and any(g in u_out for g in ("av", "mv")):
                    sticky1.add(f)
        for f in PRODUCED:
            self.assertIn(f, produced, f)
            self.assertIn(f, carried, f)
            if f not in STICKY:
                self.assertIn(f, absorbed, f)
        self.assertEqual(sticky1, set(STICKY))
        for f in v12.FLAG_NAMES:
            self.assertIn(f, carried, f)

    def test_conditions(self):
        seen = collections.defaultdict(set)
        for r in self.rows:
            if not r["tag"].startswith("cond:"):
                continue
            _, cond, flags, label = r["tag"].split(":")
            if label == "differ":
                self.assertEqual(r["status"], "unsupported_state", r)
            elif label == "same":
                self.assertEqual(r["status"], "ok", r)
            if flags != "unread" and "+" not in flags:          # one unknown condition flag
                seen[(cond, flags)].add(label)
            if "+" in flags:
                seen[(cond, "multi")].add(label)
        for cond in v12.CONDS[1:]:
            for f in v12.COND_FLAGS:
                # which labels can occur at all: the v0.3 condition (v6_exact) over the 8 known assignments
                possible = set()
                others = [g for g in v12.COND_FLAGS if g != f]
                for bits in range(8):
                    st = sum(v12.B[g] for i, g in enumerate(others) if bits >> i & 1)
                    outs = set()
                    for v in (0, v12.B[f]):
                        try:
                            outs.add(v11.v6.cond_true(cond, st | v))
                        except v11.Rejected:
                            outs.add("us")
                    possible.add("same" if len(outs) == 1 and "us" not in outs else "differ")
                self.assertEqual(seen[(cond, f)], possible, (cond, f))
        self.assertIn("fixed", seen[("always", "az")])
        for cond in v12.CONDS[1:]:
            self.assertIn("differ", seen[(cond, "multi")], cond)

    def test_counts(self):
        c = collections.Counter(r["tag"] for r in self.rows if r["tag"].startswith("L"))
        for lk in LOPS:
            self.assertGreaterEqual(c[f"{lk}:lifted"], MIN_PER_SIDE["lifted"], lk)
            self.assertGreaterEqual(c[f"{lk}:inside"], MIN_PER_SIDE["inside"], lk)


if __name__ == "__main__":
    unittest.main()
