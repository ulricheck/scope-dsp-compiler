"""oracle.v13.studio: the T3 round 3 records reproduced (OBS).

Reads integration/studio_kit/observed/t3r3-20261229-142157.tsv as data. For every replayed row:
- the measured inputs embedded in generate_v13 (T3R3_FLAGS and the form programs) equal the table's;
- every flag the row reports *known* equals the recorded ASTAT / STKY bit on both slot halves, and every
  value output equals both halves; unknown flags are counted, never compared;
- the DO UNTIL programs reproduce the pass counts (t3_dot: k + 2; t3_dote1, t3_dot4: k + 1);
- the DOMAIN_V13 section 1 OBS cells are among the compared flags (MM-002 ashift sv rows, F3-F6, F8-F10).
ASTAT bits: az 0 av 1 an 2 ac 3 as 4 ai 5 mn 6 mv 7 mu 8 mi 9 af 10 sv 11 sz 12 ss 13; STKY bits: aus 0 avs 1
aos 2 ais 5 mos 6 mvs 7 mus 8 mis 9 (ADSP-2106x ASTAT/STKY layout; the alufl rows check the ALU bits).
"""
import collections
import unittest

from common_v13 import OBSERVED, data_v13
import generate_v13 as g13

TABLE = OBSERVED / g13.T3R3_TABLE
NOT_REPLAYED = {"t3_fix.dsp", "t3_lcnt.dsp", "t3_dag7.dsp"}   # value controls (v0.11), CURLCNTR, I7 entry state


def read_table():
    rows = {}
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        module, tag, hv, ins, got, judged = line.split("\t")
        rows[(module, tag)] = {"in": [int(w, 16) for w in ins.split(",")],
                               "got": [[int(h, 16) for h in g.split("/")] for g in got.split(";")]}
    return rows


def out_index(name):
    return int(name[3:])


class StudioV13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = read_table()
        d = data_v13()
        cls.rows = [r for r in d["rows"] if r["tag"] == "obs:t3r3"]
        cls.progs = [p for p in d["programs"] if p["tag"] == "obs:t3r3"]

    def test_inputs(self):
        for module, entries in g13.T3R3_FLAGS.items():
            want = [(tag, row["in"]) for (mod, tag), row in self.table.items() if mod == module]
            self.assertEqual([(tag, list(ins)) for tag, ins in entries], want, module)
        replayed = set(g13.T3R3_FLAGS) | {p["source"]["module"] for p in self.progs}
        self.assertEqual({m for m, _ in self.table} - replayed, NOT_REPLAYED)
        for p in self.progs:
            s = p["source"]
            self.assertIn((s["module"], s["tag"]), self.table)
        self.assertEqual({(p["source"]["module"], p["source"]["tag"]) for p in self.progs},
                         {k for k in self.table if k[0] in {p["source"]["module"] for p in self.progs}})

    def test_flags_and_values(self):
        compared = collections.Counter()
        cells = set()
        unknown = 0
        for r in self.rows:
            s = r["source"]
            got = self.table[(s["module"], s["tag"])]["got"]
            for out, what in s["outputs"].items():
                halves = got[out_index(out)]
                self.assertEqual(halves[0] & 0x3FFF if what == "ASTAT" else halves[0],
                                 halves[1] & 0x3FFF if what == "ASTAT" else halves[1], (s, out))
                if r["status"] != "ok":
                    continue
                if what in ("ASTAT", "STKY"):
                    bits = g13.ASTAT_BIT if what == "ASTAT" else g13.STKY_BIT
                    st, unk = int(r["status_out"], 16), r["result"]["unknown"]
                    for f, b in bits.items():
                        if f in unk:
                            unknown += 1
                            continue
                        for h in halves:
                            self.assertEqual(bool(st & g13.B[f]), bool(h >> b & 1), (s, out, f, r))
                        compared[f] += 1
                        cells.add((s["module"], s["tag"], r["op"], f))
                else:
                    self.assertIn(what, r["result"], (s, out))
                    for h in halves:
                        self.assertEqual(int(r["result"][what], 16), h, (s, out))
        # the section 1 OBS cells are compared (known in v0.13)
        for cell in [("t3_shfl.dsp", t, "ashift_r", "sv") for t in ("n1", "n4", "n31", "n32", "n33", "x0", "lost0",
                                                                     "lost1", "c100", "m1", "m31", "m32", "m40")] + \
                [("t3_shfl.dsp", t, "lshift_r", "sv") for t in ("n32", "n33", "c100", "x0")] + \
                [("t3_btfl.dsp", t, op, "sv") for t in ("p128", "p100", "pm1", "pm32") for op in
                 ("bset_r", "bclr_r", "btgl_r", "btst_r")] + \
                [("t3_btfl.dsp", t, "btst_r", "sz") for t in ("p128", "pm1")] + \
                [("t3_fdfl.dsp", t, "fdep_r", "sv") for t in ("len0", "len33", "over_28_8", "over_63_1", "hi_1204")] + \
                [("t3_fixfl.dsp", t, op, f) for t in ("edge_p", "over_p") for op in ("fix_f32",)
                 for f in ("an", "av", "ai")] + \
                [("t3_fixfl.dsp", t, op, f) for t in ("edge_n", "min") for op in ("fix_f32", "trunc_f32")
                 for f in ("av", "ai")] + \
                [("t3_fixfl.dsp", t, "mul_f32", "mn") for t in ("prod_neg0", "trunc_m0p5", "min")] + \
                [("t3_mffl.dsp", "prec_ovf", "mf_mul_add", f) for f in ("mn", "mv", "mu", "mi")] + \
                [("t3_mffl.dsp", "prec_neg0", "mf_mul_add", "mn")] + \
                [("t3_fixfl.dsp", t, "add_f32", f) for t in ("zsum", "zsum_neg") for f in ("az", "an")]:
            self.assertIn(cell, cells, cell)
        self.assertGreater(sum(compared.values()), 2000)
        self.assertEqual(sum(r["status"] != "ok" for r in self.rows), 1)     # prec_ovf: product written (NUM)

    def test_programs(self):
        passes = {}
        for p in self.progs:
            s = p["source"]
            got = self.table[(s["module"], s["tag"])]["got"]
            self.assertEqual(p["status"], "ok", s)
            st = p["state_out"]
            base = int(st["dag"]["B1"], 16)
            for out, what in s["outputs"].items():
                if what == "I1-B1":
                    v = int(st["dag"]["I1"], 16) - base
                elif what.startswith("DM(") and what.endswith("-B1"):
                    v = int(st["dm"][what[3:11]], 16) - base
                elif what.startswith("DM("):
                    v = int(st["dm"][what[3:11]], 16)
                else:
                    v = int(st["r"][int(what[1:])], 16)
                for h in got[out_index(out)]:
                    self.assertEqual(v & 0xFFFFFFFF, h, (s, out))
            if s["module"].startswith("t3_dot"):
                passes[(s["module"], s["tag"])] = int(st["dag"]["I1"], 16) - base
        for k in (1, 2, 3):
            self.assertEqual(passes[("t3_dot.dsp", f"k{k}")], k + 2)
            self.assertEqual(passes[("t3_dote1.dsp", f"k{k}")], k + 1)
            self.assertEqual(passes[("t3_dot4.dsp", f"k{k}")], k + 1)


if __name__ == "__main__":
    unittest.main()
