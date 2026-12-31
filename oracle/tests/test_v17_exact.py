"""oracle.v17.exact: lab.v17ops.v1 format, the asserted rows, and both derivations agree.

- top level ("schema", "mode", "rows", "programs", "words"); every row in the lab.v16ops.v1 encoding plus the
  input key "settling" and the outcome keys "mode1_out" / "settling_out" (null on an error); every program state
  with "mode1_settling" after "mode1";
- the hand rows (asserted in the generator) are present and unchanged;
- every row and every program equals the second method (tests/v17_second.py: the forms from the DOMAIN_V17 table,
  the safe set built by name, the forms run as a NOP through the v0.16 program interpreter with the MODE1 effect on
  top);
- programs re-run through the generator's prog_row unchanged;
- mutations of the second method are caught: no settling rule, the flag not cleared, a safe set without the DM
  forms, every mask accepted, no delay-slot refusal, no loop-end refusal.
"""
import unittest

from common_v17 import as_row, data_v17
import generate_v12 as g12
import generate_v17 as g17
import v17_exact as v17
import v17_second as sec

PROG_KEYS = ["tag", "source", "pm", "state_in", "stop_pc", "max_steps", "status", "steps", "pc", "state_out"]
OPS = set(v17.v11.OP_NAMES) | {"modify", "nop", "jump", "jump_pc", "call", "call_pc", "rts", "jump_pc6", "call_pc6",
                               "do_lce", "do_lce_r", "do_until"} | set(v17.NEW_OPS)


def second_row(r, rules=None):
    ins, m = g17.machine(r)
    return sec.row(ins, m, r["settling"], as_row, rules)


def second_prog(p, rules=None):
    S = g17.dec_state(p["state_in"], g17.g13.dec_pm(p["pm"]))
    e, steps, pc = sec.run_program(S, int(p["stop_pc"], 16), p["max_steps"], rules)
    return (e, steps, f"{pc:06x}", g17.enc_state(S))


def outcome(r):
    return {k: r[k] for k in g17.ROW_OUT}


def prog_out(p):
    return (p["status"], p["steps"], p["pc"], p["state_out"])


class ExactV17(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v17()
        cls.data, cls.rows, cls.progs = d, d["rows"], d["programs"]

    def test_top(self):
        self.assertEqual(list(self.data), ["schema", "mode", "rows", "programs", "words"])
        self.assertEqual((self.data["schema"], self.data["mode"]), ("lab.v17ops.v1", "v17-ops"))

    def test_row_format(self):
        keys = list(g12.ROW_IN) + ["settling"] + list(g12.ROW_OUT) + ["mode1_out", "settling_out"]
        for r in self.rows:
            self.assertEqual(list(r), keys)
            self.assertIn(r["op"], OPS, r)
            self.assertIsInstance(r["settling"], bool)
            if r["status"] == "ok":
                self.assertEqual(len(r["mode1_out"]), 8, r)
                self.assertIsInstance(r["settling_out"], bool)
                self.assertEqual(r["settling_out"], r["op"] in v17.NEW_OPS, r)
                if r["op"] not in v17.NEW_OPS:
                    self.assertEqual(r["mode1_out"], r["mode1"], r)
                else:
                    self.assertEqual(int(r["mode1_out"], 16) ^ int(r["mode1"], 16) in (0, v17.RND32), True, r)
            else:
                for k in ("computed", "result", "dag_out", "dm_out", "status_out", "mode1_out", "settling_out"):
                    self.assertIsNone(r[k], r)
            if r["op"] in v17.NEW_OPS:
                self.assertEqual(r["in"], {"unknown": r["in"]["unknown"]}, r)
                self.assertEqual(r["cond"], "always", r)

    def test_program_format(self):
        for p in self.progs:
            self.assertEqual(list(p), PROG_KEYS)
            for s in (p["state_in"], p["state_out"]):
                self.assertEqual(list(s), list(g17.PROG_STATE))
                self.assertIsInstance(s["mode1_settling"], bool)
            for _, w in p["pm"]:
                self.assertEqual(list(w), list(v17.INS_FIELDS))
                self.assertIn(w["op"], OPS)
                if w["op"] in v17.NEW_OPS:
                    self.assertEqual((w["cond"], w["cop"], w["else"], w["delayed"], w["count"]),
                                     ("always", "nop", False, False, "00000000"))

    def test_hand_rows(self):
        hand = [r for r in self.rows if r["tag"] == "hand"]
        self.assertEqual(len(hand), len(g17.HAND))
        for r, (inp, exp, note) in zip(hand, g17.HAND):
            for k in g17.ROW_IN[2:]:
                self.assertEqual(r[k], inp[k], note)
            g17.check(0, note, r, exp)

    def test_second_method_rows(self):
        for r in self.rows:
            self.assertEqual(outcome(r), second_row(r), r)

    def test_second_method_programs(self):
        for p in self.progs:
            self.assertEqual(prog_out(p), second_prog(p), p["tag"])

    def test_programs_rerun(self):
        for p in self.progs:
            self.assertEqual(g17.prog_row({k: p[k] for k in PROG_KEYS[:6]}), p, p["tag"])

    def test_row_mutations_are_caught(self):
        rows = [r for r in self.rows if not r["tag"].startswith("v16:")]
        no_dm = lambda op: sec.safe(op) and not op.startswith("dm_")             # noqa: E731
        for name, rules, least in (("no_settling", {"no_settling": True}, 100), ("flag_kept", {"flag_kept": True}, 20),
                                   ("no_dm_safe", {"safe": no_dm}, 5), ("settling_first", {"settling_first": True}, 1)):
            diff = 0
            for r in rows:
                try:
                    diff += second_row(r, rules) != outcome(r)
                except sec.Open:
                    diff += 1
            self.assertGreater(diff, least, name)

    def test_program_mutations_are_caught(self):
        k = [p for p in self.progs if p["tag"].startswith("K:")]
        no_dm = lambda op: sec.safe(op) and not op.startswith("dm_")             # noqa: E731
        for name, rules, least in (("no_settling", {"no_settling": True}, 100), ("flag_kept", {"flag_kept": True}, 100),
                                   ("no_dm_safe", {"safe": no_dm}, 40), ("any_mask", {"any_mask": True}, 10),
                                   ("no_slot", {"no_slot": True}, 30), ("no_loop_end", {"no_loop_end": True}, 4),
                                   ("innermost_only", {"innermost_only": True}, 1),
                                   ("settling_first", {"settling_first": True}, 10)):
            diff = 0
            for p in k:
                try:
                    diff += second_prog(p, rules) != prog_out(p)
                except sec.Open:
                    diff += 1
            self.assertGreater(diff, least, name)


if __name__ == "__main__":
    unittest.main()
