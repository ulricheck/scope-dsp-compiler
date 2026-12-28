"""oracle.v11.repeat: byte-identical regeneration, the pinned hash (also under
python3.11 / python3.12 when installed), seeds, the drawn rows as a prefix,
bad arguments, and every older output unchanged (the 19 v1-v10 hashes, the
A8 manifest, the a8v9 and a8v10 rows)."""
import hashlib
import json
import shutil
import subprocess
import unittest

from common_v11 import ORACLE, gen_v11
from common_v2 import run_script
from test_a8v10_repeat import A8_MANIFEST_SHA, A8V9_SHA, PINNED_OLD, SHA as A8V10_SHA

SHA = "fa6283809712c025f9c0747f2e348c01ce50e90649cfbdf34ae625c175467b35"


class RepeatV11(unittest.TestCase):
    def test_pinned(self):
        a, b = gen_v11(), gen_v11()
        self.assertEqual(a, b)
        self.assertEqual(hashlib.sha256(a).hexdigest(), SHA)

    def test_other_python(self):
        exes = [e for e in (shutil.which("python3.11"), shutil.which("python3.12")) if e]
        if not exes:
            self.skipTest("neither python3.11 nor python3.12 installed")
        for exe in exes:
            out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_v11.py"), "--seed", "21065", "--count",
                                  "1024"], capture_output=True, check=True).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), SHA, exe)

    def test_documented_hash(self):
        for f in ("V11-SCHEMA.md", "HANDOFF.md"):
            self.assertIn(SHA, (ORACLE / f).read_text(encoding="utf-8"), f)

    def test_seeds_and_prefix(self):
        self.assertNotEqual(gen_v11(21065, 40), gen_v11(21066, 40))
        short = json.loads(gen_v11(21065, 40))["rows"]
        long = json.loads(gen_v11(21065, 1024))["rows"]
        self.assertEqual(short, long[:len(short)])
        base = json.loads(gen_v11(21065, 0))["rows"]
        self.assertEqual(len(short) - len(base), 40)
        self.assertTrue(all(r["tag"] != "draw" for r in base))

    def test_old_outputs_unchanged(self):
        for args, h in PINNED_OLD.items():
            out = run_script(args[0], "--seed", 21065, "--count", 1024, *args[1:]).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), h, args)
        man = (ORACLE / "a8" / "MANIFEST.sha256").read_bytes()
        self.assertEqual(hashlib.sha256(man).hexdigest(), A8_MANIFEST_SHA)
        self.assertEqual(hashlib.sha256((ORACLE / "a8v9" / "rows.json").read_bytes()).hexdigest(), A8V9_SHA)
        self.assertEqual(hashlib.sha256((ORACLE / "a8v10" / "rows.json").read_bytes()).hexdigest(), A8V10_SHA)

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1"), ("--seed", "1", "--count", "-1"),
                     ("--seed", str(2 ** 64), "--count", "1"), ("--seed", "1")):
            p = run_script("generate_v11.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
