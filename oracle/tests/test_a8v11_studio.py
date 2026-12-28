"""oracle.a8v11.studio: oracle/a8v11/studio_t2_predicted.json, the blind
predictions for the studio T2 vectors under MODE1 = 0x00000000.

- the generator reproduces the committed file (--studio --check);
- it names the source TSV and its SHA-256, and the columns it reads
  (1 module, 2 tag, 4 inputs); the generator splits each line once at
  most 4 times and never indexes field 4 (columns 5-7);
- 136 rows, 17 kernels, 8 rows each; the inputs are column 4 in the pad
  order of experimental/llvm-sharc/abi/<kernel>.abi (sync_in and param
  slots in .abi order), the outputs are the sync_out slots;
- the integer kernels predict the same words under both MODE1 values.
"""
import hashlib
import subprocess
import sys
import unittest

from common_a8v11 import ORACLE, STUDIO, T2, studio
import generate_a8v11 as g


class StudioA8V11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = studio()
        cls.rows = cls.doc["rows"]

    def test_generator_reproduces(self):
        p = subprocess.run([sys.executable, "-I", "-B", str(ORACLE / "generate_a8v11.py"), "--studio", "--check",
                            str(STUDIO)], capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr.decode())

    def test_head(self):
        self.assertEqual(self.doc["schema"], "lab.a8v11.studio.v1")
        self.assertEqual(self.doc["mode1"], "00000000")
        self.assertEqual(self.doc["source_sha256"], hashlib.sha256(T2.read_bytes()).hexdigest())
        self.assertEqual(self.doc["columns_read"], [1, 2, 4])
        src = (ORACLE / "generate_a8v11.py").read_text(encoding="utf-8")
        self.assertEqual(src.count('ln.split("\\t", 4)'), 1)
        self.assertNotIn("f[4]", src)

    def test_rows(self):
        self.assertEqual(len(self.rows), 136)
        self.assertEqual([r["idx"] for r in self.rows], list(range(136)))
        per = {}
        for r in self.rows:
            per[r["kernel"]] = per.get(r["kernel"], 0) + 1
            self.assertEqual(r["module"], f"lab_{r['kernel']}.dsp")
            slots = g.read_abi(g.abi_stem(r["kernel"]))
            self.assertEqual(list(r["inputs"]), [n for n, k in slots if k in ("sync_in", "param")])
            if r["outcome"] != "rejected":
                outs = [n for n, k in slots if k == "sync_out"]
                self.assertEqual(list(r["out"]), outs)
                self.assertEqual(list(r["out_rnd32_1"]), outs)
            self.assertEqual(r["modes_differ"], r["out"] != r["out_rnd32_1"])
            if r["kernel"] in ("gain_q31", "iclamp", "bitcrush", "field12", "flagrot"):
                self.assertFalse(r["modes_differ"])
        self.assertEqual(set(per), set(g.STUDIO))
        self.assertEqual(set(per.values()), {8})
        self.assertGreater(sum(r["modes_differ"] for r in self.rows), 20)


if __name__ == "__main__":
    unittest.main()
