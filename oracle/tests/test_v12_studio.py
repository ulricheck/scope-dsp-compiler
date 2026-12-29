"""oracle.v12.studio: the T3 OBS rows reproduced from the observed tables.

Reads integration/studio_kit/observed/t3-20261228-224105.tsv and
t3r2-20261229-094758.tsv as data (OBS; no other integration/ file is read).

- the measured inputs embedded in generate_v12.T3_IN equal the tables', and
  every row of every replayed module is replayed;
- every replay row (tag obs:*, `source` set) reproduces its outputs on both
  slot halves (I7 = 0 and I7 = 1), recomputed from the inputs;
- the only rejected replay rows are the two "not lifted" -0 operand forms of
  t3r2 t3_fix prod_pos_m0 (5 + (-0), 5 x (-0));
- every row that v0.11 left out (judged "-") and that the replayed modules
  observe in a lifted form is reproduced, and lifted cases L1-L10 except
  none are exercised by the replays.
"""
import collections
import unittest

from common_v12 import OBSERVED, rows_v12
import generate_v12 as g12
import v11_exact as v11

TABLES = {"t3": "t3-20261228-224105.tsv", "t3r2": "t3r2-20261229-094758.tsv"}
NOT_REPLAYED = {"t3_flow.dsp"}                     # control flow: not an ops row (v0.5/v0.6 forms)
NOT_LIFTED = {("t3r2-20261229-094758.tsv", "t3_fix.dsp", "prod_pos_m0", op) for op in ("add_f32", "mul_f32")}


def read_table(name):
    rows = {}
    for line in (OBSERVED / name).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        module, tag, hv, ins, got, judged = line.split("\t")
        rows[(module, tag)] = {"hv": hv, "in": [int(w, 16) for w in ins.split(",")],
                               "got": [[int(h, 16) for h in g.split("/")] for g in got.split(";")], "judged": judged}
    return rows


class StudioV12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = {k: read_table(v) for k, v in TABLES.items()}
        cls.rows = [r for r in rows_v12() if r["source"] is not None]

    def test_inputs_are_the_measured_ones(self):
        for (tk, module), entries in g12.T3_IN.items():
            table = self.tables[tk]
            want = [(tag, row["in"]) for (mod, tag), row in table.items() if mod == module]
            self.assertEqual([(tag, list(ins)) for tag, ins in entries], want, module)
        modules = {mod for t in self.tables.values() for mod, _ in t}
        replayed = {mod for _, mod in g12.T3_IN}
        self.assertEqual(modules - replayed, NOT_REPLAYED)

    def test_outputs_reproduced(self):
        n = 0
        covered = collections.defaultdict(set)
        for r in self.rows:
            s = r["source"]
            tk = next(k for k, v in TABLES.items() if v == s["table"])
            self.assertEqual(r["tag"], f"obs:{tk}")
            self.assertEqual(r["mode1"], "000014fc")
            obs = self.tables[tk][(s["module"], s["tag"])]
            if r["status"] != "ok":
                self.assertIn((s["table"], s["module"], s["tag"], r["op"]), NOT_LIFTED, r)
                self.assertEqual(r["status"], "unsupported_number")
                continue
            for out, what in s["outputs"].items():
                k = int(out[3:]) - 1
                if what == "I1-B1":
                    val = (int(r["dag_out"]["I1"], 16) - int(r["dag_in"]["B1"], 16)) & 0xFFFFFFFF
                else:
                    val = int(r["result"][what], 16)
                self.assertEqual(obs["got"][k], [val, val], (s, out, r))
                covered[(s["table"], s["module"], s["tag"])].add(out)
                n += 1
        self.assertEqual(n, 361)
        # every output of the shifter, field, bit, conversion, float and precedence modules; the DAG modules'
        # postmodify outputs (t3_dagc out3-out6: premodify and the L write, inside v0.11 and not replayed)
        for tk, table in self.tables.items():
            for (module, tag), obs in table.items():
                if module in NOT_REPLAYED:
                    continue
                key = (TABLES[tk], module, tag)
                outs = {f"out{k + 1}" for k in range(len(obs["got"]))}
                if module == "t3_dagc.dsp":
                    outs = {"out1", "out2"}
                if tag == "prod_pos_m0":
                    outs -= {"out1", "out2", "out3", "out4"}
                self.assertEqual(covered[key], outs, key)

    def test_lifted_cases_exercised(self):
        lifted = collections.Counter()
        for r in self.rows:
            ins, m = g12.machine(r)
            try:
                v11.execute(ins, m)
            except v11.Rejected:
                if r["status"] == "ok":
                    lifted[r["op"]] += 1
        for op in ("lshift_r", "ashift_r", "rot_r", "or_lshift_r", "or_ashift_r", "bset_r", "bclr_r", "btgl_r",
                   "fdep_r", "fdep_se_r", "fext_r", "fext_se_r", "or_fdep_r", "or_fdep_se_r", "fix_f32", "trunc_f32",
                   "sub_f32", "add_f32", "mul_f32", "mf_mul_add", "dm_load_post", "dm_load_post6"):
            self.assertGreater(lifted[op], 0, op)


if __name__ == "__main__":
    unittest.main()
