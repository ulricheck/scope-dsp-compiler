"""oracle.v10.kernels: lab.v10kernels.v1 schema, fixed rows (also on the
second method), steps 19/17/17, rejection class and PC, the coverage of
V10-KERNELS.md "Oracle row requirements", both start statuses (I7 0/1 are
run by the second method), and the final status rules."""
import re
import unittest
from collections import Counter

from common_v10 import ERR_KEYS, KEYS, STEPS, kernel_primary, kernel_second, rows_v10
import v10_second as s10
import generate_v10 as g10

HEX8 = re.compile(r"^[0-9a-f]{8}$")
HEX6 = re.compile(r"^[0-3][0-9a-f]{5}$")
PCS = {"shifts": {"00009002"}, "fields": {"00009002"}, "bits": {"00009003", "00009008"}}
SV, SZ, SS = 1 << 19, 1 << 20, 1 << 21
ALU = 0x7F


def s32(v):
    return v - (1 << 32) if v >> 31 else v


def ival(r, k):
    return int(r["inputs"][k], 16)


class KernelsV10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v10(21065, 1024, "kernels")

    def test_schema(self):
        for r in self.rows:
            name = r["kernel"]
            slots, outs, _ = g10.v10.KERNELS[name]
            self.assertEqual(list(r["inputs"]), list(slots))
            for v in r["inputs"].values():
                self.assertRegex(v, HEX8)
            if r["out"] is None:
                self.assertEqual(list(r), KEYS + ERR_KEYS)
                self.assertEqual([r[k] for k in KEYS[2:]], [None] * 7)
                self.assertEqual(r["error"], "unsupported_number")
                self.assertIn(r["reject_pc"], PCS[name], r)
                continue
            self.assertEqual(list(r), KEYS)
            self.assertEqual(list(r["out"]), list(outs))
            for v in r["out"].values():
                self.assertRegex(v, HEX8)
            self.assertEqual((r["state"], r["steps"], r["max_depth"], r["max_loops"]), ({}, STEPS[name], 0, 0))
            a, b = int(r["status_out_000000"], 16), int(r["status_out_3fffff"], 16)
            self.assertRegex(r["status_out_000000"], HEX6)
            self.assertRegex(r["status_out_3fffff"], HEX6)
            self.assertEqual((a & SS, b & SS), (0, 0))
            run = SV | SZ | (0 if name == "fields" else ALU)            # what the run writes (fields: no ALU op)
            self.assertEqual(a & run, b & run, r)
            self.assertEqual(b & ~(run | SS), 0x3FFFFF & ~(run | SS))
            self.assertEqual(a & ~run, 0)

    def test_counts(self):
        c = Counter(r["kernel"] for r in self.rows)
        for k in STEPS:
            self.assertGreaterEqual(c[k], 150, k)
        rej = Counter(r["kernel"] for r in self.rows if r["out"] is None)
        for k in STEPS:
            self.assertGreater(rej[k], 10, k)

    def test_fixed_rows(self):
        for idx, (name, inputs, expect, sts, note) in enumerate(g10.FIXED_KERNELS):
            r = self.rows[idx]
            self.assertEqual((r["kernel"], r["inputs"]), (name, inputs), note)
            self.assertEqual(kernel_second(s10, r), kernel_primary(r), note)

    def test_shifts_coverage(self):
        ok = {s32(ival(r, "n")) for r in self.rows if r["kernel"] == "shifts" and r["out"] is not None}
        self.assertEqual(ok, set(range(-31, 32)))
        bad = {ival(r, "n") for r in self.rows if r["kernel"] == "shifts" and r["out"] is None}
        self.assertLessEqual({32, (-32) & 0xFFFFFFFF, 128, (-128) & 0xFFFFFFFF, 0x100}, bad)
        for r in self.rows:
            if r["kernel"] == "shifts" and r["out"] is not None:
                a = int(r["status_out_000000"], 16)
                self.assertEqual((bool(a & SV), bool(a & SZ)), (True, r["out"]["e"] == "00000000"))
                self.assertEqual(bool(a & 1), r["out"]["f"] == "00000000")   # AZ from the XOR

    def test_fields_coverage(self):
        seen = set()
        for r in self.rows:
            if r["kernel"] != "fields":
                continue
            s, x = ival(r, "s"), ival(r, "x")
            b6, l6 = s & 63, s >> 6 & 63
            if r["out"] is None:
                seen.add("high" if s >> 12 else "len0" if l6 == 0 else "wide")
                self.assertTrue(s >> 12 or l6 == 0 or b6 + l6 > 32, r)
                continue
            seen.update({"len1"} if l6 == 1 else set())
            seen.update({"len32"} if l6 == 32 else set())
            seen.update({"sum32"} if b6 + l6 == 32 else set())
            seen.add(f"x31={x >> 31}")                                    # fext_se 24:8 sign
            seen.add(f"r_sign={x >> (24 + min(l6, 8) - 1) & 1 if l6 <= 8 else x >> 31}")
            seen.add(f"t_sign={int(r['out']['p'], 16) >> 11 & 1}")         # fdep_se 4:12 sign
            a = int(r["status_out_000000"], 16)
            self.assertEqual(a, SZ if r["out"]["t"] == "00000000" else 0)  # no ALU op in the listing
        for k in ("len1", "len32", "sum32", "x31=0", "x31=1", "r_sign=0", "r_sign=1", "t_sign=0", "t_sign=1",
                  "high", "len0", "wide"):
            self.assertIn(k, seen)

    def test_bits_coverage(self):
        seen = set()
        for r in self.rows:
            if r["kernel"] != "bits":
                continue
            x, k, s = ival(r, "x"), s32(ival(r, "k")), s32(ival(r, "s"))
            neg = x >> 31
            if r["out"] is None:
                if r["reject_pc"] == "00009003":
                    self.assertFalse(0 <= k <= 127)
                    seen.add(f"k_bad,x<0={neg}")
                else:
                    self.assertTrue(0 <= k <= 127 and not neg and not -31 <= s <= 31)
                    seen.add("s_bad,x>=0")
                continue
            self.assertTrue(0 <= k <= 127)
            if k in (0, 3, 31, 32, 127):
                seen.add(f"k={k},x<0={neg}")
            if neg and not -31 <= s <= 31:
                seen.add("s_bad,x<0 ok")
            a = int(r["status_out_000000"], 16)
            v = r["out"]["v"]
            self.assertEqual(bool(a & 4), bool(neg))                        # AN from the PASS
            self.assertEqual(bool(a & SV), (not neg) and s > 0)
            self.assertEqual(bool(a & SZ), v == "00000000")
            if k > 31:
                self.assertEqual(r["out"]["g"], r["inputs"]["x"])
        for k in (0, 3, 31, 32, 127):
            for n in (0, 1):
                self.assertIn(f"k={k},x<0={n}", seen)
        for t in ("k_bad,x<0=0", "k_bad,x<0=1", "s_bad,x>=0", "s_bad,x<0 ok"):
            self.assertIn(t, seen)

    def test_steps_from_listing(self):
        for name, (_, prog, _, doc) in s10.kernels().items():
            self.assertEqual(doc, STEPS[name])
        for r in self.rows[:40]:
            if r["out"] is not None:
                self.assertEqual(s10.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
                                 ["steps"], STEPS[r["kernel"]])


if __name__ == "__main__":
    unittest.main()
