"""oracle.a8v10.second: every row (the committed seed-21065 file and seed 5)
agrees with the second method (tests/a8v10_second.py: .abi-driven DM map,
I7 = 0 and 1, words as bit strings, the bitcrush domain decided on the
string)."""
import unittest

from common_a8v10 import committed, expect, rows
import a8v10_second as s2


class SecondA8V10(unittest.TestCase):
    def test_committed(self):
        for r in committed():
            self.assertEqual(s2.outcome(r), expect(r), (r["kernel"], r["tag"], r["chain"], r["seq"]))

    def test_other_seed(self):
        for r in rows(5):
            self.assertEqual(s2.outcome(r), expect(r), (r["kernel"], r["tag"], r["chain"], r["seq"]))


if __name__ == "__main__":
    unittest.main()
