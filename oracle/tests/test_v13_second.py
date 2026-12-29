"""oracle.v13.second: every lab.v13ops.v1 row and program equals the second method
(tests/v13_second.py: the v0.12 second method plus concrete F-rule formulas, brute force over the unknown
flags, and a separate program interpreter with e - 2 snapshots)."""
import unittest

from common_v13 import as_row, data_v13
import generate_v12 as g12
import generate_v13 as g13
import v13_second as sec


class SecondV13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v13()
        cls.rows, cls.progs = d["rows"], d["programs"]

    def test_rows(self):
        for r in self.rows:
            ins, m = g12.machine(r)
            self.assertEqual({k: r[k] for k in g12.ROW_OUT}, as_row(sec.run(ins, m, m["unknown"])), r)
        self.assertGreater(len(self.rows), 9000)

    def test_programs(self):
        for p in self.progs:
            S = g13.dec_state(p["state_in"], g13.dec_pm(p["pm"]))
            e, steps, pc = sec.run_program(S, int(p["stop_pc"], 16), p["max_steps"])
            self.assertEqual((p["status"], p["steps"], p["pc"], p["state_out"]),
                             (e, steps, f"{pc:06x}", g13.enc_state(S)), p["tag"])
        self.assertGreater(len(self.progs), 500)

    def test_mutations_are_caught(self):
        """The comparison is not vacuous: v0.12's ashift sv and the 'test after e - 2' timing each change
        rows / programs."""
        orig = sec.sv_formula
        try:
            sec.sv_formula = lambda op, x, y: int(sec.s32(y) > 0) if op == "ashift_r" else orig(op, x, y)
            diff = 0
            for r in self.rows:
                if r["op"] == "ashift_r":
                    ins, m = g12.machine(r)
                    diff += {k: r[k] for k in g12.ROW_OUT} != as_row(sec.run(ins, m, m["unknown"]))
            self.assertGreater(diff, 40)
        finally:
            sec.sv_formula = orig
        sec.TEST_AT = 1                          # the ruled-out reading: the test sees e - 2's own result
        try:
            late = 0
            for p in self.progs:
                if p["tag"] == "obs:t3r3" and p["source"]["module"] == "t3_dot.dsp":   # writer at e - 2
                    S = g13.dec_state(p["state_in"], g13.dec_pm(p["pm"]))
                    sec.run_program(S, int(p["stop_pc"], 16), p["max_steps"])
                    late += g13.enc_state(S) != p["state_out"]
            self.assertEqual(late, 6)
        finally:
            sec.TEST_AT = 2


if __name__ == "__main__":
    unittest.main()
