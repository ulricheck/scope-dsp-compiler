"""oracle.v11.second: every lab.v11ops.v1 row (seeds 21065 and 7) agrees with
the second method (tests/v11_second.py: integer 40-bit floats, flag-name
sets, its own MODE1 and X decision list)."""
import unittest

from common_v11 import rows_v11
import generate_v11 as g11
import v11_second as s11


class SecondV11(unittest.TestCase):
    def check(self, rows):
        bad = [(i, r["op"], r["mode1"], g11.outcome(r), s11.row_outcome(r)) for i, r in enumerate(rows)
               if s11.row_outcome(r) != g11.outcome(r)]
        self.assertEqual(bad[:5], [])

    def test_seed_21065(self):
        self.check(rows_v11(21065, 1024))

    def test_seed_7(self):
        self.check(rows_v11(7, 512))


if __name__ == "__main__":
    unittest.main()
