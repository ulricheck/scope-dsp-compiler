"""oracle.v15.exact: lab.v15ops.v1 format, the asserted rows, and both derivations agree.

- top level and every row / program in the lab.v14ops.v1 encoding (keys, order, widths, canonical form);
- the hand rows (the DOMAIN_V15 OBS cells, asserted in the generator) are present and unchanged;
- every row and every program equals the second method (tests/v15_second.py: integer decoding and rounding
  for the rule-4 test, explicit sign logic for the Inf word and the flags, its own program interpreter);
- mutations of the second method (H1 off, Inf with the extension bits set, mvs left alone, mn from one operand,
  mos set, the ALU flags of mul_f32 written) are caught, and so is the second method without ruling R15-5.
"""
import unittest

from common_v15 import as_row, data_v15
import generate_v12 as g12
import generate_v13 as g13
import generate_v15 as g15
import v11_exact as v11
import v15_exact as v15
import v15_second as sec

NAMES = list(v15.FLAG_NAMES)
PROG_KEYS = ["tag", "source", "pm", "state_in", "stop_pc", "max_steps", "status", "steps", "pc", "state_out"]


def second_row(r, core=None):
    ins, m = g12.machine(r)
    if core is None:
        return as_row(sec.run(ins, m, m["unknown"]))
    return as_row(sec.s13.run(ins, m, m["unknown"], core))


def outcome(r):
    return {k: r[k] for k in g12.ROW_OUT}


class ExactV15(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v15()
        cls.data, cls.rows, cls.progs = d, d["rows"], d["programs"]

    def test_top(self):
        self.assertEqual(list(self.data), ["schema", "mode", "rows", "programs"])
        self.assertEqual((self.data["schema"], self.data["mode"]), ("lab.v15ops.v1", "v15-ops"))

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
                self.assertEqual(int(r["status_out"], 16) & v15.mask_of(uo), 0, r)
            else:
                for k in ("computed", "result", "dag_out", "dm_out", "status_out"):
                    self.assertIsNone(r[k], r)

    def test_program_format(self):
        for p in self.progs:
            self.assertEqual(list(p), PROG_KEYS)
            for s in (p["state_in"], p["state_out"]):
                self.assertEqual(list(s), list(g13.PROG_STATE))
                self.assertEqual(int(s["status"], 16) & v15.mask_of(s["unknown"]), 0, p["tag"])
            for _, w in p["pm"]:
                self.assertEqual(list(w), list(v15.INS_FIELDS))

    def test_hand_rows(self):
        hand = [r for r in self.rows if r["tag"] == "hand"]
        self.assertEqual(len(hand), len(g15.HAND))
        for r, (inp, exp, note) in zip(hand, g15.HAND):
            for k in g12.ROW_IN[2:]:
                self.assertEqual(r[k], inp[k], note)
            g12.check(0, note, r, exp)

    def test_second_method_rows(self):
        for r in self.rows:
            self.assertEqual(outcome(r), second_row(r), r)

    def test_second_method_programs(self):
        for p in self.progs:
            S = g13.dec_state(p["state_in"], g13.dec_pm(p["pm"]))
            e, steps, pc = sec.run_program(S, int(p["stop_pc"], 16), p["max_steps"])
            self.assertEqual((p["status"], p["steps"], p["pc"], p["state_out"]),
                             (e, steps, f"{pc:06x}", g13.enc_state(S)), p["tag"])

    def test_bound_mutation_is_caught(self):
        """Without ruling R15-5 (the sequential pc + 1 < 2^24 bound before execute) the second method disagrees."""
        diff = 0
        for p in self.progs:
            if not p["tag"].startswith(("H:r15_1", "H:r15_5")):
                continue
            S = g13.dec_state(p["state_in"], g13.dec_pm(p["pm"]))
            e, steps, pc = sec.s13.run_program(S, int(p["stop_pc"], 16), p["max_steps"], sec.core15, bound=False)
            diff += (p["status"], p["steps"], p["state_out"]) != (e, steps, g13.enc_state(S))
        self.assertGreater(diff, 20)

    def test_programs_rerun(self):
        for p in self.progs:
            self.assertEqual(g15.prog_row({k: p[k] for k in PROG_KEYS[:6]}), p, p["tag"])

    def test_mutations_are_caught(self):
        h = [r for r in self.rows if r["tag"].startswith(("H1:", "bound:", "hand"))]

        def tweak(fn):
            def core(ins, m):
                out = sec.core15(ins, m)
                if out[0] == "ok" and out[1] and sec.h1_overflow(ins, m) and sec.s14.core14(ins, m)[0] == "err":
                    out = fn(ins, m, out)
                return out
            return core

        def off(ins, m, out):
            return ("err", sec.NUM)

        def x_bits(ins, m, out):
            res = dict(out[2])
            res[ins["rn"]] = (res[ins["rn"]][0], 0xFF)
            return out[:2] + (res,) + out[3:]

        def mvs_kept(ins, m, out):
            return out[:3] + (dict(out[3], mvs=int(bool(m["status"] & sec.BIT["mvs"]))),) + out[4:]

        def mn_from_x(ins, m, out):
            return out[:3] + (dict(out[3], mn=m["r"][ins["rx"]] >> 31),) + out[4:]

        def mos_set(ins, m, out):
            return out[:3] + (dict(out[3], mos=1),) + out[4:]

        def alu_written(ins, m, out):
            if ins["op"] != "mul_f32":
                return out
            return out[:3] + (dict(out[3], af=int(not m["status"] & sec.BIT["af"])),) + out[4:]   # af toggled
        for mut in (off, x_bits, mvs_kept, mn_from_x, mos_set, alu_written):
            diff = sum(second_row(r, tweak(mut)) != outcome(r) for r in h)
            self.assertGreater(diff, 50, mut.__name__)


if __name__ == "__main__":
    unittest.main()
