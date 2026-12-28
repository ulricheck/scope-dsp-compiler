"""oracle.a8v9.second: every row (the committed seed-21065 file and seed 5)
agrees with the second method (tests/a8v9_second.py: .abi-driven DM map,
I7 = 0 and 1, mod-L wrap, domain decided before values, integer binary32)."""
import unittest

from common_a8v9 import committed, expect, rows
import a8v9_second as s2


class SecondA8V9(unittest.TestCase):
    def test_committed(self):
        for r in committed():
            self.assertEqual(s2.outcome(r), expect(r), (r["kernel"], r["tag"], r["chain"], r["seq"]))

    def test_other_seed(self):
        for r in rows(5):
            self.assertEqual(s2.outcome(r), expect(r), (r["kernel"], r["tag"], r["chain"], r["seq"]))


if __name__ == "__main__":
    unittest.main()
