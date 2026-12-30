"""oracle.v16.exact: lab.v16ops.v1 format, the asserted rows, and both derivations agree.

- top level ("schema", "mode", "rows", "programs", "words") and every row / program in the lab.v15ops.v1 encoding
  (keys, order, widths, canonical form; cond also "sz" / "not_sz");
- the hand rows (the DOMAIN_V16 OBS cells, asserted in the generator) are present and unchanged;
- every row and every program equals the second method (tests/v16_second.py: Fraction round-half-even for SSFR,
  per-family checks before the condition, its own branch interpreter for the seven branch ops);
- programs re-run through the generator's prog_row unchanged;
- mutations of the second method are caught: ties away from zero, ties truncated, mn from the operands, sz kept
  known after a shifter op, BTST sz unknown, IF SZ read as IF NOT SZ, unknown sz read as 0, a call pushing pc + 2,
  rts not popping, the R15-5 bound off.
"""
import unittest
from fractions import Fraction

from common_v16 import as_row, data_v16
import generate_v12 as g12
import generate_v13 as g13
import generate_v16 as g16
import v11_exact as v11
import v16_exact as v16
import v16_second as sec

NAMES = list(v16.FLAG_NAMES)
PROG_KEYS = ["tag", "source", "pm", "state_in", "stop_pc", "max_steps", "status", "steps", "pc", "state_out"]
CONDS = set(v16.CONDS)


def second_row(r, core=None):
    ins, m = g12.machine(r)
    return as_row(sec.s13.run(ins, m, m["unknown"], core or sec.core16))


def second_prog(p, core=None, bound=True, hooks=None):
    S = g13.dec_state(p["state_in"], g13.dec_pm(p["pm"]))
    e, steps, pc = sec.s13.run_program(S, int(p["stop_pc"], 16), p["max_steps"], core or sec.core16, bound,
                                       hooks or sec.HOOKS)
    return (e, steps, f"{pc:06x}", g13.enc_state(S))


def outcome(r):
    return {k: r[k] for k in g12.ROW_OUT}


def prog_out(p):
    return (p["status"], p["steps"], p["pc"], p["state_out"])


class ExactV16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v16()
        cls.data, cls.rows, cls.progs = d, d["rows"], d["programs"]

    def test_top(self):
        self.assertEqual(list(self.data), ["schema", "mode", "rows", "programs", "words"])
        self.assertEqual((self.data["schema"], self.data["mode"]), ("lab.v16ops.v1", "v16-ops"))

    def test_row_format(self):
        keys = list(g12.ROW_IN + g12.ROW_OUT)
        for r in self.rows:
            self.assertEqual(list(r), keys)
            self.assertIn(r["cond"], CONDS)
            self.assertEqual((len(r["mode1"]), len(r["status_in"]), len(r["imm"])), (8, 6, 8))
            ins, m = g12.machine(r)
            want = []
            if r["op"] != "modify":
                for k in sorted(v11.reads(ins)):
                    want += [f"R{k}", f"X{k}"]
            self.assertEqual(list(r["in"]), want + ["unknown"], r)
            if not r["tag"].startswith("v15:"):
                self.assertEqual(int(r["status_in"], 16) & v16.mask_of(r["in"]["unknown"]), 0, r)
            if r["status"] == "ok":
                uo = r["result"]["unknown"]
                self.assertEqual(uo, [f for f in NAMES if f in uo], r)
                self.assertEqual(int(r["status_out"], 16) & v16.mask_of(uo), 0, r)
            else:
                for k in ("computed", "result", "dag_out", "dm_out", "status_out"):
                    self.assertIsNone(r[k], r)

    def test_program_format(self):
        for p in self.progs:
            self.assertEqual(list(p), PROG_KEYS)
            for s in (p["state_in"], p["state_out"]):
                self.assertEqual(list(s), list(g13.PROG_STATE))
                self.assertEqual(int(s["status"], 16) & v16.mask_of(s["unknown"]), 0, p["tag"])
                for loop in s["loop_stack"]:
                    self.assertNotIn(loop["term"], v16.SZ_CONDS, p["tag"])
            for _, w in p["pm"]:
                self.assertEqual(list(w), list(v16.INS_FIELDS))
                self.assertIn(w["cond"], CONDS)

    def test_hand_rows(self):
        hand = [r for r in self.rows if r["tag"] == "hand"]
        self.assertEqual(len(hand), len(g16.HAND))
        for r, (inp, exp, note) in zip(hand, g16.HAND):
            for k in g12.ROW_IN[2:]:
                self.assertEqual(r[k], inp[k], note)
            g12.check(0, note, r, exp)

    def test_second_method_rows(self):
        for r in self.rows:
            self.assertEqual(outcome(r), second_row(r), r)

    def test_second_method_programs(self):
        for p in self.progs:
            self.assertEqual(prog_out(p), second_prog(p), p["tag"])

    def test_programs_rerun(self):
        for p in self.progs:
            self.assertEqual(g16.prog_row({k: p[k] for k in PROG_KEYS[:6]}), p, p["tag"])

    def test_row_mutations_are_caught(self):
        s_rows = [r for r in self.rows if r["tag"].startswith(("S:", "hand"))]
        z_rows = [r for r in self.rows if r["tag"].startswith(("Z:", "F:", "hand"))]

        def ssfr(fn):
            def core(ins, m):
                out = sec.core16(ins, m)
                if out[0] == "ok" and out[1] and ins["op"] == "mul_ssfr":
                    x, y = m["r"][ins["rx"]], m["r"][ins["ry"]]
                    out = fn(ins, x, y, out)
                return out
            return core

        def set_r(ins, out, r):
            return out[:2] + ({ins["rn"]: (r & 0xFFFFFFFF, 0)},) + out[3:]

        def away(ins, x, y, out):
            q = Fraction(sec.s12.s32(x) * sec.s12.s32(y), 1 << 31)
            f = q - (q.numerator // q.denominator)
            if f == Fraction(1, 2):
                return set_r(ins, out, int(q + Fraction(1, 2)) if q > 0 else int(q - Fraction(1, 2)))
            return out

        def trunc(ins, x, y, out):
            return set_r(ins, out, (2 * sec.s12.s32(x) * sec.s12.s32(y)) >> 32)

        def mn_ops(ins, x, y, out):
            return out[:3] + (dict(out[3], mn=(x ^ y) >> 31),) + out[4:]

        for mut in (away, trunc, mn_ops):
            diff = sum(second_row(r, ssfr(mut)) != outcome(r) for r in s_rows)
            self.assertGreater(diff, 20, mut.__name__)

        def sz_kept(ins, m):
            out = sec.core16(ins, m)
            if out[0] == "ok" and out[1] and out[3].get("sz") == "U":
                out = out[:3] + (dict(out[3], sz=int(not out[2] or all(v == (0, 0) for v in out[2].values()))),) \
                    + out[4:]
            return out

        def btst_unknown(ins, m):
            out = sec.core16(ins, m)
            if out[0] == "ok" and out[1] and ins["op"].startswith("btst"):
                out = out[:3] + (dict(out[3], sz="U"),) + out[4:]
            return out

        def inverted(ins, m):
            if ins["cond"] in sec.SZC:
                ins = dict(ins, cond="not_sz" if ins["cond"] == "sz" else "sz")
            return sec.core16(ins, m)

        for mut in (sz_kept, btst_unknown, inverted):
            diff = sum(second_row(r, mut) != outcome(r) for r in z_rows)
            self.assertGreater(diff, 50, mut.__name__)

    def test_program_mutations_are_caught(self):
        z = [p for p in self.progs if p["tag"].startswith("Z:")]

        class H:
            pass

        def hooks(**kw):
            h = H()
            h.branch_ops, h.branch_word, h.next_is_sequential = sec.BRANCHES, sec.branch_word, sec.next_is_sequential
            for k, v in kw.items():
                setattr(h, k, v)
            return h

        def unknown_is_zero(c, st, unknown):
            if c in sec.SZC:
                return bool(st & sec.BIT["sz"]) == (c == "sz")
            return sec.s13.cond_u(c, st, unknown)

        def bw_with(cond_fn=None, push=0, pop=True):
            def bw(ins, S, frames, core=None):
                saved = sec.cond_u16
                if cond_fn is not None:
                    sec.cond_u16 = cond_fn
                stack0 = list(S["pc_stack"])
                try:
                    t = sec.branch_word(ins, S, frames, core)
                finally:
                    sec.cond_u16 = saved
                if push and ins["op"].startswith("call") and len(S["pc_stack"]) > len(stack0):
                    S["pc_stack"][-1] += push
                if not pop and ins["op"] == "rts" and len(S["pc_stack"]) < len(stack0):
                    S["pc_stack"] = stack0
                return t
            return bw

        cases = {"unknown_is_zero": hooks(branch_word=bw_with(unknown_is_zero)),
                 "call_pc_plus_2": hooks(branch_word=bw_with(push=1)),
                 "rts_no_pop": hooks(branch_word=bw_with(pop=False))}
        for name, h in cases.items():
            diff = sum(second_prog(p, hooks=h) != prog_out(p) for p in z)
            self.assertGreater(diff, 10, name)
        diff = sum(second_prog(p, bound=False) != prog_out(p) for p in z if p["tag"] == "Z:r15_5")
        self.assertGreater(diff, 5)


if __name__ == "__main__":
    unittest.main()
