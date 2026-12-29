"""oracle.v13.exact: lab.v13ops.v1 format and the asserted rows (DOMAIN_V13 sections 1, 2, 5).

- rows: the lab.v12ops.v1 keys in order, hex widths, `in` = R/X of exactly the registers read plus `unknown`,
  names in Status order, canonical form; error rows write nothing;
- the hand rows (asserted in the generator) are present and unchanged;
- a false condition (B3 and every other op) changes nothing;
- programs: keys, widths, logical words with every field, a canonical full state in and out; an error leaves
  the state of the failing step (DOMAIN_V2 run()), so a 0-step error row has state_out = state_in;
- re-running every program with the primary gives the committed outcome (run() is deterministic).
"""
import unittest

from common_v13 import data_v13
import generate_v12 as g12
import generate_v13 as g13
import v11_exact as v11
import v13_exact as v13

NAMES = list(v13.FLAG_NAMES)
PROG_KEYS = ["tag", "source", "pm", "state_in", "stop_pc", "max_steps", "status", "steps", "pc", "state_out"]
STATE_KEYS = list(g13.PROG_STATE)


class ExactV13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v13()
        cls.data, cls.rows, cls.progs = d, d["rows"], d["programs"]

    def test_top(self):
        self.assertEqual(list(self.data), ["schema", "mode", "rows", "programs"])
        self.assertEqual((self.data["schema"], self.data["mode"]), ("lab.v13ops.v1", "v13-ops"))

    def test_row_keys_and_widths(self):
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
            u = r["in"]["unknown"]
            self.assertEqual(u, [f for f in NAMES if f in u], r)
            noncanon = int(r["status_in"], 16) & m["unknown"]
            if noncanon:
                self.assertEqual(r["status"], "unsupported_state", r)
            if r["status"] == "ok":
                uo = r["result"]["unknown"]
                self.assertEqual(list(r["result"])[-1], "unknown", r)
                self.assertEqual(uo, [f for f in NAMES if f in uo], r)
                self.assertEqual(int(r["status_out"], 16) & v13.mask_of(uo), 0, r)
                for k, v in r["result"].items():
                    if k != "unknown":
                        self.assertEqual(len(v), 8 if k[0] == "R" else 2)
            else:
                for k in ("computed", "result", "dag_out", "dm_out", "status_out"):
                    self.assertIsNone(r[k], r)

    def test_hand_rows(self):
        hand = [r for r in self.rows if r["tag"] == "hand"]
        self.assertEqual(len(hand), len(g13.HAND))
        for r, (inp, exp, note) in zip(hand, g13.HAND):
            for k in g12.ROW_IN[2:]:
                self.assertEqual(r[k], inp[k], note)
            g13.check(0, note, r, exp)

    def test_false_condition_changes_nothing(self):
        n = 0
        for r in self.rows:
            if r["status"] == "ok" and not r["computed"]:
                self.assertEqual(r["status_out"], r["status_in"], r)
                self.assertEqual(r["result"], {"unknown": r["in"]["unknown"]}, r)
                self.assertEqual((r["dag_out"], r["dm_out"]), ({}, {}), r)
                n += 1
        self.assertGreater(n, 100)

    def test_program_format(self):
        for p in self.progs:
            self.assertEqual(list(p), PROG_KEYS)
            for a, w in p["pm"]:
                self.assertEqual(len(a), 6)
                self.assertEqual(list(w), list(v13.INS_FIELDS))
                self.assertEqual((len(w["imm"]), len(w["count"])), (8, 8))
            for s in (p["state_in"], p["state_out"]):
                self.assertEqual(list(s), STATE_KEYS)
                self.assertEqual((len(s["r"]), len(s["x"]), len(s["dag"])), (16, 16, 32))
                self.assertEqual(int(s["status"], 16) & v13.mask_of(s["unknown"]), 0, p["tag"])
                for L in s["loop_stack"]:
                    self.assertEqual(list(L), ["end", "remaining", "term", "ending"])
                    if not p["tag"].startswith("A13-5:"):          # A13-5 inputs carry ignored fields
                        self.assertEqual(L["remaining"] == "00000000", L["term"] != "always", p["tag"])
                self.assertLessEqual(len(s["loop_stack"]), len(s["pc_stack"]))
            self.assertIn(p["status"], ("ok", "step_limit", "unsupported_state", "unsupported", "bad_sequence",
                                        "bad_register", "unsupported_number", "bad_address"))
            self.assertLessEqual(p["steps"], p["max_steps"])
            if p["status"] == "step_limit":
                self.assertEqual(p["steps"], p["max_steps"])
            if p["status"] not in ("ok", "step_limit") and p["steps"] == 0:
                self.assertEqual(p["state_out"], p["state_in"], p["tag"])
            self.assertEqual(p["pc"], p["state_out"]["pc"])

    def test_programs_rerun(self):
        for p in self.progs:
            self.assertEqual(g13.prog_row({k: p[k] for k in PROG_KEYS[:6]}), p, p["tag"])


if __name__ == "__main__":
    unittest.main()
