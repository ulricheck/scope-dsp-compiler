"""oracle.a8v11.second: every committed lab.a8v11.v1 row and every studio
prediction (both MODE1 values) agrees with tests/a8v11_second.py (integer
40-bit floats, all arms first, the a8v9 kernels on a DM word map for I7 = 0
and 1)."""
import unittest

from common_a8v11 import D, Z, committed, expect, second, studio, studio_second


class SecondA8V11(unittest.TestCase):
    def test_rows(self):
        rows = committed()
        bad = [(r["kernel"], r["chain"], r["seq"], r["mode1"]) for r in rows if second(r) != expect(r)]
        self.assertEqual(bad[:5], [])
        self.assertGreater(len(rows), 9000)

    def test_studio(self):
        for r in studio()["rows"]:
            self.assertEqual(studio_second(r, Z), (r["outcome"], r["error"], r["out"]), r["idx"])
            self.assertEqual(studio_second(r, D)[2], r["out_rnd32_1"], r["idx"])


if __name__ == "__main__":
    unittest.main()
