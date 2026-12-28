"""oracle.v10.second: every ops and kernels row (seeds 21065 and 7 / 3)
agrees with the second method (tests/v10_second.py: decision list on 32-char
bit strings; V10-KERNELS.md listings parsed and run for I7 0/1 and both start
statuses). This is also the listing-vs-dataflow check: the primary kernels
follow the dataflow prose."""
import unittest

from common_v10 import STEPS, kernel_primary, kernel_second, outcome, rows_v10
import v10_second as s10


class SecondV10(unittest.TestCase):
    def test_ops(self):
        for seed, count in ((21065, 1024), (7, 1024)):
            for r in rows_v10(seed, count, "ops"):
                self.assertEqual(s10.row_outcome(r), outcome(r), r)

    def test_kernels(self):
        for seed, count in ((21065, 1024), (3, 512)):
            for r in rows_v10(seed, count, "kernels"):
                self.assertEqual(kernel_second(s10, r), kernel_primary(r), r)

    def test_listing_steps_match_the_document(self):
        ins = {"shifts": {"x": 1, "n": 1}, "fields": {"x": 1, "s": 1 << 6}, "bits": {"x": 1, "k": 0, "s": 0}}
        for name, (_, _, _, doc_steps) in s10.kernels().items():
            x = s10.run_kernel(name, ins[name])
            self.assertEqual((x["result"], x["steps"]), ("ok", doc_steps), name)
            self.assertEqual(doc_steps, STEPS[name])
        x = s10.run_kernel("bits", {"x": 0x80000000, "k": 0, "s": 0})
        self.assertEqual((x["result"], x["steps"]), ("ok", 17))

    def test_listing_parses_every_line(self):
        n = {name: len(prog) for name, (_, prog, _, _) in s10.kernels().items()}
        self.assertEqual(n, {"shifts": 19, "fields": 17, "bits": 18})


if __name__ == "__main__":
    unittest.main()
