"""oracle.v2.rejected: every rejected row is in its exclusion class; no valid row is."""
import json
import unittest

from common_v2 import ORACLE, mr_emulate, rows_v2, run_script, s32
import ssfr_exact as sx


def load():
    data = json.loads((ORACLE / "rejected_v2.json").read_text(encoding="utf-8"))
    return data


class RejectedV2(unittest.TestCase):
    def test_schema_and_generated_file(self):
        data = load()
        self.assertEqual(list(data), ["schema", "rows"])
        self.assertEqual(data["schema"], "lab.reject.v2")
        self.assertEqual(run_script("make_rejected_v2.py", "--check", check=False).returncode, 0)

    def test_rows_in_class(self):
        for x, y, err, cls in load()["rows"]:
            self.assertEqual(err, "unsupported_number")
            self.assertIn(cls, sx.CLASSES)
            xi, yi = sx.parse_hex(x), sx.parse_hex(y)
            self.assertEqual(sx.classify(xi, yi), cls, (x, y))
            self.assertEqual(mr_emulate(xi, yi), ("reject", cls), (x, y))
            with self.assertRaises(sx.Unsupported) as ctx:
                sx.ssfr(xi, yi)
            self.assertEqual((ctx.exception.error, ctx.exception.cls), ("unsupported_number", cls))
            # direct restatement of DOMAIN_V2 rule 3
            m = 2 * xi * yi
            t, f = m >> 32, m & 0xFFFFFFFF
            truth = {"a": xi == yi == sx.INT_MIN, "b": f == 1 << 31, "c": t in (0, -1) and f != 0}
            self.assertTrue(truth[cls], (x, y, cls))

    def test_class_coverage(self):
        rows = load()["rows"]
        pairs = {(r[0], r[1]) for r in rows}
        for cls in sx.CLASSES:
            mine = [r for r in rows if r[3] == cls]
            self.assertGreaterEqual(len(mine), 1 if cls == "a" else 6, cls)
            if cls == "a":
                continue
            signs = {(2 * s32(int(r[0], 16)) * s32(int(r[1], 16))) < 0 for r in mine}
            self.assertEqual(signs, {True, False}, cls)                     # both product signs
            self.assertTrue(any((r[1], r[0]) in pairs and r[0] != r[1] for r in mine), cls)  # both orders
            self.assertTrue(any(0 <= s32(int(r[1], 16)) for r in mine), cls)  # kernel-applicable

    def test_no_valid_row_rejected(self):
        rej = {(r[0], r[1]) for r in load()["rows"]}
        for mode in ("ssfr", "kernel"):
            for seed in (21065, 3):
                for r in rows_v2(seed, 1024, mode):
                    self.assertNotIn((r[0], r[1]), rej)
                    x, y = sx.parse_hex(r[0]), sx.parse_hex(r[1])
                    self.assertIsNone(sx.classify(x, y))
                    m = 2 * x * y
                    t, f = m >> 32, m & 0xFFFFFFFF
                    self.assertFalse(x == y == sx.INT_MIN or f == 1 << 31 or (t in (0, -1) and f != 0), r)


if __name__ == "__main__":
    unittest.main()
