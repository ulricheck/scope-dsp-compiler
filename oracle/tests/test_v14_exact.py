"""oracle.v14.exact: lab.v14ops.v1 format, the asserted rows, and both derivations agree.

- top level and every row / program in the lab.v13ops.v1 encoding (keys, order, widths, canonical form);
- the hand rows (the DOMAIN_V14 OBS cells, asserted in the generator) are present and unchanged;
- every row and every program equals the second method (tests/v14_second.py: exact signed-range arithmetic
  for sv, explicit sign logic for G3, its own brute force and program interpreter);
- mutations of the second method (G1 back to unknown, G3 mvs as v0.13, mn from one operand) are caught.
"""
import unittest

from common_v14 import as_row, data_v14
import generate_v12 as g12
import generate_v13 as g13
import generate_v14 as g14
import v11_exact as v11
import v14_exact as v14
import v14_second as sec

NAMES = list(v14.FLAG_NAMES)
PROG_KEYS = ["tag", "source", "pm", "state_in", "stop_pc", "max_steps", "status", "steps", "pc", "state_out"]


def second_row(r):
    ins, m = g12.machine(r)
    return as_row(sec.run(ins, m, m["unknown"]))


class ExactV14(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v14()
        cls.data, cls.rows, cls.progs = d, d["rows"], d["programs"]

    def test_top(self):
        self.assertEqual(list(self.data), ["schema", "mode", "rows", "programs"])
        self.assertEqual((self.data["schema"], self.data["mode"]), ("lab.v14ops.v1", "v14-ops"))

    def test_row_format(self):
        keys = list(g12.ROW_IN + g12.ROW_OUT)
        for r in self.rows:
            self.assertEqual(list(r), keys)
            self.assertEqual((len(r["mode1"]), len(r["status_in"]), len(r["imm"])), (8, 6, 8))
            ins, m = g12.machine(r)
            want = []
            if r["op"] != "modify":
                for k in sorted(v11.reads(ins)):
                    want += [f"R{k}", f"X{k}"]
            self.assertEqual(list(r["in"]), want + ["unknown"], r)
            if r["status"] == "ok":
                uo = r["result"]["unknown"]
                self.assertEqual(uo, [f for f in NAMES if f in uo], r)
                self.assertEqual(int(r["status_out"], 16) & v14.mask_of(uo), 0, r)
            else:
                for k in ("computed", "result", "dag_out", "dm_out", "status_out"):
                    self.assertIsNone(r[k], r)

    def test_program_format(self):
        for p in self.progs:
            self.assertEqual(list(p), PROG_KEYS)
            for s in (p["state_in"], p["state_out"]):
                self.assertEqual(list(s), list(g13.PROG_STATE))
                self.assertEqual(int(s["status"], 16) & v14.mask_of(s["unknown"]), 0, p["tag"])
            for _, w in p["pm"]:
                self.assertEqual(list(w), list(v14.INS_FIELDS))

    def test_hand_rows(self):
        hand = [r for r in self.rows if r["tag"] == "hand"]
        self.assertEqual(len(hand), len(g14.HAND))
        for r, (inp, exp, note) in zip(hand, g14.HAND):
            for k in g12.ROW_IN[2:]:
                self.assertEqual(r[k], inp[k], note)
            g12.check(0, note, r, exp)

    def test_second_method_rows(self):
        for r in self.rows:
            self.assertEqual({k: r[k] for k in g12.ROW_OUT}, second_row(r), r)

    def test_second_method_programs(self):
        for p in self.progs:
            S = g13.dec_state(p["state_in"], g13.dec_pm(p["pm"]))
            e, steps, pc = sec.run_program(S, int(p["stop_pc"], 16), p["max_steps"])
            self.assertEqual((p["status"], p["steps"], p["pc"], p["state_out"]),
                             (e, steps, f"{pc:06x}", g13.enc_state(S)), p["tag"])

    def test_programs_rerun(self):
        for p in self.progs:
            self.assertEqual(g14.prog_row({k: p[k] for k in PROG_KEYS[:6]}), p, p["tag"])

    def test_mutations_are_caught(self):
        g = [r for r in self.rows if r["tag"].startswith("G")]
        orig_sv, orig_core = sec.sv_range, sec.core14
        try:
            sec.sv_range = lambda x, n: int(n > 0)               # the V10 reading
            self.assertGreater(sum(second_row(r) != {k: r[k] for k in g12.ROW_OUT} for r in g), 50)
        finally:
            sec.sv_range = orig_sv

        def mvs_v13(ins, m):                                     # mvs as v0.13: unknown unless already 1
            out = orig_core(ins, m)
            if out[0] == "ok" and out[1] and ins["op"] in sec.MFS and sec.discarded_overflow(ins, m):
                fl = dict(out[3], mvs=1 if m["status"] & sec.BIT["mvs"] else "U")
                out = out[:3] + (fl,) + out[4:]
            return out

        def mn_from_x(ins, m):                                   # mn from the x operand only
            out = orig_core(ins, m)
            if out[0] == "ok" and out[1] and ins["op"] in sec.MFS and sec.discarded_overflow(ins, m):
                fl = dict(out[3], mn=m["r"][ins["rx"]] >> 31)
                out = out[:3] + (fl,) + out[4:]
            return out
        for mut in (mvs_v13, mn_from_x):
            diff = 0
            for r in g:
                if r["tag"].startswith("G3"):
                    ins, m = g12.machine(r)
                    diff += as_row(sec.s13.run(ins, m, m["unknown"], mut)) != {k: r[k] for k in g12.ROW_OUT}
            self.assertGreater(diff, 50, mut.__name__)


if __name__ == "__main__":
    unittest.main()
