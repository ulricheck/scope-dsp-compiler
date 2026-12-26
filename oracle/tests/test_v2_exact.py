"""oracle.v2.exact: re-verify every v0.2 row with a second exact method.

Method 1 (the generator): ssfr_exact, fractions.Fraction value arithmetic.
Method 2 (here): 80-bit MR bit emulation with integer shifts (common_v2.mr_emulate).
"""
import json
import unittest

from common_v2 import ROOT, mr_emulate, rows_v2, run_script, s32
import f32exact as fx
import generate as g1
import ssfr_exact as sx

SEEDS = (21065, 7)


def check_with_emulation(tc, row, kernel):
    x, y, r = (int(h, 16) for h in row[:3])
    st = int(row[3], 16)
    res = mr_emulate(s32(x), s32(y))
    tc.assertEqual(res[0], "ok", f"row {row} rejected by MR emulation: {res}")
    tc.assertEqual(res[1], r, f"row {row}: emulated r = {res[1]:08x}")
    tc.assertEqual(st, res[2], f"row {row}: status {st:02x}, MR sign {res[2]}")
    tc.assertIn(st, (0x00, 0x01))                  # MV, MU, MI and sticky bits never set
    tc.assertEqual(st & sx.MN, r >> 31)            # MN = sign of Rn
    if kernel:
        tc.assertTrue(0 <= y <= 0x7FFFFFFF, f"vol out of range in {row}")


class ExactV2(unittest.TestCase):
    def test_ssfr_rows(self):
        for seed in SEEDS:
            for row in rows_v2(seed, 1024, "ssfr"):
                check_with_emulation(self, row, kernel=False)

    def test_kernel_rows(self):
        for seed in SEEDS:
            for row in rows_v2(seed, 1024, "kernel"):
                check_with_emulation(self, row, kernel=True)

    def test_methods_agree_on_grid(self):
        # Exhaustive agreement (valid and rejected) on a structured grid that
        # contains all class boundaries: small multiples at many binary scales
        # plus the int32 extremes.
        base = set()
        for v in range(-9, 10):
            for s in (0, 1, 2, 14, 15, 16, 17, 29, 30, 31):
                w = v << s
                if sx.INT_MIN <= w <= sx.INT_MAX:
                    base.add(w)
        base |= {sx.INT_MIN, sx.INT_MIN + 1, sx.INT_MAX, sx.INT_MAX - 1, 0x7FFF, 0xFFFF, -0xFFFF}
        n = {"ok": 0, "a": 0, "b": 0, "c": 0}
        for x in sorted(base):
            for y in sorted(base):
                emu = mr_emulate(x, y)
                cls = sx.classify(x, y)
                if cls is None:
                    r, st = sx.ssfr(x, y)
                    self.assertEqual(emu, ("ok", r & 0xFFFFFFFF, st), (x, y))
                    n["ok"] += 1
                else:
                    self.assertEqual(emu, ("reject", cls), (x, y))
                    with self.assertRaises(sx.Unsupported):
                        sx.ssfr(x, y)
                    n[cls] += 1
        self.assertEqual(n["a"], 1)
        self.assertTrue(n["ok"] > 1000 and n["b"] > 10 and n["c"] > 10, n)

    def test_fixed_rows_hand_values(self):
        import generate_v2 as g2
        for table in (g2.FIXED_SSFR, g2.FIXED_KERNEL):
            for x, y, r, st, _ in table:
                self.assertEqual(mr_emulate(s32(int(x, 16)), s32(int(y, 16))), ("ok", int(r, 16), int(st, 16)))

    def test_overflow_only_minus_one_squared(self):
        # The UM Table 2-10 overflow test (upper 17 bits) fires for (-1)*(-1) only.
        for x in (sx.INT_MIN, sx.INT_MIN + 1, sx.INT_MAX):
            for y in (sx.INT_MIN, sx.INT_MIN + 1, sx.INT_MAX):
                emu = mr_emulate(x, y)
                self.assertEqual(emu[0] == "reject", x == y == sx.INT_MIN, (x, y))

    def test_coverage(self):
        rows = rows_v2(21065, 1024, "ssfr")
        near_tie = round_up = round_down = mu_adjacent = neg = minus_one = 0
        for row in rows:
            x, y = s32(int(row[0], 16)), s32(int(row[1], 16))
            m = 2 * x * y
            t, f = m >> 32, m & 0xFFFFFFFF
            near_tie += 0 < abs(f - (1 << 31)) <= (1 << 24)
            round_up += f > (1 << 31)
            round_down += 0 < f < (1 << 31)
            mu_adjacent += t in (1, 2, -2, -3) or (t in (0, -1) and f == 0 and m != 0)
            neg += row[3] == "01"
            minus_one += sx.INT_MIN in (x, y)
        self.assertGreater(near_tie, 100)
        self.assertGreater(round_up, 200)
        self.assertGreater(round_down, 200)
        self.assertGreater(mu_adjacent, 10)
        self.assertGreater(neg, 200)
        self.assertGreater(minus_one, 5)

    def test_f32_status(self):
        out = run_script("f32_status.py", "--seed", 21065, "--count", 1024).stdout
        data = json.loads(out)
        self.assertEqual(list(data), ["schema", "mode", "rows"])
        self.assertEqual((data["schema"], data["mode"]), ("lab.f32status.v1", "synthetic-f32"))
        g1rows = g1.generate(21065, 1024)
        self.assertEqual([r[:3] for r in data["rows"]], g1rows)
        for r in data["rows"]:
            fx.check_row(r[:3])
            # second path: sign of the exact Fraction product, not the result bit
            p, q = fx.decode_normal(int(r[0], 16)), fx.decode_normal(int(r[1], 16))
            self.assertEqual(r[3], "01" if p * q < 0 else "00", r)


if __name__ == "__main__":
    unittest.main()
