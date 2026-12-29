"""oracle.v12.repeat: byte-identical regeneration, the pinned hash (also under
python3.11 / python3.12 when installed), the committed oracle/v12/ops.json,
seeds, the drawn rows as a prefix, bad arguments, and the v0.11 output
unchanged."""
import hashlib
import json
import shutil
import subprocess
import unittest

from common_v12 import ORACLE, ROWS_FILE, gen_v12, run_script
from test_v11_repeat import SHA as V11_SHA

SHA = "59942e27738edc6dfeea91e0e8d7f21e98aad53a812cc5262c53b50ddb46aa17"
ROWS = 6497


class RepeatV12(unittest.TestCase):
    def test_pinned_and_committed(self):
        a = gen_v12()
        b = run_script("generate_v12.py", "--seed", 21065, "--count", 1024).stdout
        self.assertEqual(a, b)
        self.assertEqual(hashlib.sha256(a).hexdigest(), SHA)
        self.assertEqual(ROWS_FILE.read_bytes(), a)
        self.assertEqual(len(json.loads(a)["rows"]), ROWS)

    def test_other_python(self):
        exes = [e for e in (shutil.which("python3.11"), shutil.which("python3.12")) if e]
        if not exes:
            self.skipTest("neither python3.11 nor python3.12 installed")
        for exe in exes:
            out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_v12.py"), "--seed", "21065", "--count",
                                  "1024"], capture_output=True, check=True).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), SHA, exe)

    def test_documented_hash(self):
        for f in ("ORACLE.md", "HANDOFF.md"):
            text = (ORACLE / f).read_text(encoding="utf-8")
            self.assertIn(SHA, text, f)
            self.assertIn(f"{ROWS} rows", text, f)

    def test_seeds_and_prefix(self):
        self.assertNotEqual(gen_v12(21065, 40), gen_v12(21066, 40))
        short = json.loads(gen_v12(21065, 40))["rows"]
        long = json.loads(gen_v12(21065, 1024))["rows"]
        self.assertEqual(short, long[:len(short)])
        base = json.loads(gen_v12(21065, 0))["rows"]
        self.assertEqual(len(short) - len(base), 40)
        self.assertTrue(all(r["tag"] != "draw" for r in base))
        self.assertEqual(json.loads(gen_v12(21066, 0))["rows"], base)

    def test_v11_output_unchanged(self):
        out = run_script("generate_v11.py", "--seed", 21065, "--count", 1024).stdout
        self.assertEqual(hashlib.sha256(out).hexdigest(), V11_SHA)

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1"), ("--seed", "1", "--count", "-1"),
                     ("--seed", str(2 ** 64), "--count", "1"), ("--seed", "1")):
            p = run_script("generate_v12.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
