"""oracle.exact: exact verification of generated and rejected rows."""
import json
import math
import struct
import unittest
from fractions import Fraction

from common import ORACLE, ROOT, run_generate
import f32exact as fx

# Valid boundary products (not in rejected.json by design).
BOUNDARY_VALID = [
    ("7f7fffff", "3f800000", "7f7fffff"),   # max normal * 1
    ("ff7fffff", "bf800000", "7f7fffff"),   # -max * -1 = max
    ("7effffff", "40000000", "7f7fffff"),   # max/2 * 2 = max
    ("00800000", "3f800000", "00800000"),   # min normal * 1
    ("01000000", "3f000000", "00800000"),   # 2^-125 * 0.5 = min normal
    ("80800000", "3f800000", "80800000"),   # -min normal
    ("00800000", "7f000000", "40000000"),   # 2^-126 * 2^127 = 2
    ("00ffffff", "40000000", "017fffff"),   # (2-2^-23)2^-126 * 2
    ("4b7fffff", "3f800000", "4b7fffff"),   # 2^24-1 (all significand bits)
    ("45800000", "45800000", "4b800000"),   # 4096^2 = 2^24
    ("40400000", "40a00000", "41700000"),   # 3*5 = 15
    ("4aaaaaaa", "40400000", "4b7fffff"),   # 5592405*3 = 2^24-1
    ("00000000", "00000000", "00000000"),   # +0 * +0
    ("00000000", "7f7fffff", "00000000"),   # +0 * max
    ("7f7fffff", "00000000", "00000000"),   # max * +0
    ("00800000", "00000000", "00000000"),   # min normal * +0
]


def struct_value(h):
    return struct.unpack(">f", bytes.fromhex(h))[0]


def struct_check(row):
    """Independent path: host double arithmetic via struct (not the oracle)."""
    x, g, y = (struct_value(h) for h in row)
    p = x * g           # 24x24-bit significands: exact in binary64, no overflow
    assert Fraction(p) == Fraction(x) * Fraction(g)
    got = struct.pack(">f", p).hex()
    assert got == row[2], (row, got)
    assert math.isfinite(p) and (p == 0 or abs(p) >= 2.0 ** -126)


class Exact(unittest.TestCase):
    def test_decode_matches_struct(self):
        probes = ["3f800000", "bf800000", "00800000", "7f7fffff", "ff7fffff", "4b7fffff", "33800001", "c2f6e979"]
        for h in probes:
            self.assertEqual(Fraction(struct_value(h)), fx.decode_normal(int(h, 16)), h)
            self.assertEqual(fx.encode_exact_normal(Fraction(struct_value(h))), int(h, 16), h)

    def test_encoder_rejects(self):
        with self.assertRaises(fx.Unsupported):
            fx.encode_exact_normal(Fraction(1, 3))
        with self.assertRaises(fx.Unsupported):
            fx.encode_exact_normal(fx.MAX_NORMAL * 2)
        with self.assertRaises(fx.Unsupported):
            fx.encode_exact_normal(fx.MIN_NORMAL / 2)
        self.assertEqual(fx.encode_exact_normal(fx.MAX_NORMAL), 0x7F7FFFFF)
        self.assertEqual(fx.encode_exact_normal(-fx.MIN_NORMAL), 0x80800000)

    def test_boundary_valid(self):
        for row in BOUNDARY_VALID:
            fx.check_row(list(row))
            struct_check(row)

    def test_fixture_rows(self):
        rows = json.loads((ROOT / "fixtures" / "gain.json").read_text())["rows"]
        for r in rows:
            fx.check_row(r)
            struct_check(r)

    def test_generated_rows(self):
        for seed, count in ((21065, 1024), (0, 300), (2 ** 64 - 1, 300)):
            data = json.loads(run_generate("--seed", seed, "--count", count).stdout)
            rows = data["rows"]
            self.assertEqual(len(rows), 5 + count)
            self.assertEqual(len({tuple(r[:2]) for r in rows}), len(rows), "rows must be distinct")
            for r in rows:
                fx.check_row(r)
                struct_check(r)
                x, g = int(r[0], 16), int(r[1], 16)
                if x == 0 or g == 0:
                    self.assertEqual(r[2], "00000000")
                    self.assertFalse((x | g) >> 31, r)
            if count == 1024:
                gen = rows[5:]
                exps = [(int(r[2], 16) >> 23) & 0xFF for r in gen if r[2] != "00000000"]
                self.assertLessEqual(min(exps), 8)
                self.assertGreaterEqual(max(exps), 247)
                self.assertGreater(sum(int(r[2], 16) >> 31 for r in gen), 300)
                odd_sigs = sum((int(r[2], 16) & 0x7FFFFF) not in (0,) for r in gen)
                self.assertGreater(odd_sigs, 900, "not just powers of two")
                self.assertGreater(sum(r[2] == "00000000" for r in gen), 0)

    def test_rejected(self):
        text = (ORACLE / "rejected.json").read_text()
        data = json.loads(text)
        self.assertEqual(data["schema"], "lab.reject.v1")
        self.assertEqual(set(data), {"schema", "rows"})
        classes = set()
        for x, g, err in data["rows"]:
            self.assertEqual(err, "unsupported_number")
            with self.assertRaises(fx.Unsupported) as cm:
                fx.gain_product(fx.parse_hex(x), fx.parse_hex(g))
            classes.add(cm.exception.cls)
        self.assertEqual(classes, {"neg_zero", "pos_zero_times_negative", "inf", "qnan", "snan", "subnormal",
                                   "inexact", "overflow", "underflow_exact_subnormal",
                                   "underflow_inexact_subnormal", "underflow_to_zero"})
        rej = {(x, g) for x, g, _ in data["rows"]}
        self.assertFalse(rej & {(x, g) for x, g, _ in BOUNDARY_VALID})
        # Independent: for finite operands the struct/double path must also
        # show the product is not an exact normal binary32 (or a zero case).
        for x, g, _ in data["rows"]:
            a, b = struct_value(x), struct_value(g)
            normal = lambda v: math.isfinite(v) and abs(v) >= 2.0 ** -126
            if normal(a) and normal(b):
                p = Fraction(a) * Fraction(b)
                in_dom = Fraction(2) ** -126 <= abs(p) <= fx.MAX_NORMAL and \
                    Fraction(struct.unpack(">f", struct.pack(">f", float(p)))[0]) == p
                self.assertFalse(in_dom, (x, g))
            else:
                # some operand is zero, subnormal or nonfinite: in-domain only
                # if both are +0/positive-normal with at least one +0
                zero_ok = (x == "00000000" or (normal(a) and a > 0)) and \
                    (g == "00000000" or (normal(b) and b > 0))
                self.assertFalse(zero_ok, (x, g))

    def test_rejected_reproducible(self):
        import subprocess, sys
        subprocess.run([sys.executable, "-B", str(ORACLE / "make_rejected.py"), "--check"], check=True)


if __name__ == "__main__":
    unittest.main()
