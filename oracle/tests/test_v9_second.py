"""oracle.v9.second: every ops and kernels row (seeds 21065 and 7 / 3)
agrees with the second method (tests/v9_second.py: decision list with the
modular circular update; V9-KERNELS.md listings parsed and executed)."""
import unittest

from common_v9 import kernel_primary, kernel_second, outcome, rows_v9
import v9_second as s9


class SecondV9(unittest.TestCase):
    def test_ops(self):
        for seed, count in ((21065, 1024), (7, 1024)):
            for r in rows_v9(seed, count, "ops"):
                self.assertEqual(s9.row_outcome(r), outcome(r), r)

    def test_kernels(self):
        for seed, count in ((21065, 1024), (3, 512)):
            for r in rows_v9(seed, count, "kernels"):
                self.assertEqual(kernel_second(s9, r), kernel_primary(r), r)

    def test_listing_steps_match_the_document(self):
        for name, (_, prog, _, doc_steps) in s9.kernels().items():
            x = s9.run_kernel(name, {"delay4": {"x": 1, "p": 0xC220, "buf": [0] * 4},
                                     "fir4": {"x": 0x3F800000, "h": 0xC230, "hist": [0x3F800000] * 4,
                                              "c": [0x3F800000] * 4},
                                     "echo4": {"x": 0x3F800000, "p": 0xC240, "buf": [0x3F800000] * 4,
                                               "g": 0x3F800000, "k": 0x3F800000}}[name])
            self.assertEqual((x["result"], x["steps"]), ("ok", doc_steps), name)
            self.assertEqual(doc_steps, {"delay4": 13, "fir4": 31, "echo4": 26}[name])

    def test_sync_input_pointer_depends_on_i7(self):
        """Why the generator never draws p = C100 / C101 for delay4: the class
        (unsupported_state vs bad_address) would depend on I7."""
        with self.assertRaises(AssertionError):
            s9.run_kernel("delay4", {"x": 1, "p": 0xC100, "buf": [0] * 4})


if __name__ == "__main__":
    unittest.main()
