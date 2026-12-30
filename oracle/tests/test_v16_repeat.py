"""oracle.v16.repeat: byte-identical regeneration with the recorded seed, the pinned hash and counts, the
committed oracle/v16/ops.json, python3.10 / 3.11 / 3.12 when installed, seeds and the drawn rows as a prefix,
bad arguments, the v0.13 / v0.14 / v0.15 outputs (and so the committed files the generators read) unchanged, and
Python 3.10 syntax for every v0.16 file."""
import ast
import hashlib
import json
import shutil
import subprocess
import unittest

from common_v16 import COUNT, ORACLE, ROWS_FILE, SEED, gen_v16, run_script
from test_v13_repeat import SHA as V13_SHA
from test_v14_repeat import SHA as V14_SHA
from test_v15_repeat import SHA as V15_SHA

SHA = "9269029f3e0c5ee92c1b0fce69dd1da03687153d3abf88bcf2bc0f88b43ad37d"
ROWS, PROGRAMS, WORDS = 3265, 1774, 95
FILES = ("v16_exact.py", "v16_encode.py", "generate_v16.py", "tests/v16_second.py", "tests/common_v16.py",
         "tests/test_v16_exact.py", "tests/test_v16_repeat.py", "tests/test_v16_coverage.py", "tests/test_v16_diff.py",
         "tests/test_v16_words.py", "v13_exact.py", "tests/v13_second.py")
PINS = (("generate_v13.py", 21065, 1024, V13_SHA, "v13"), ("generate_v14.py", 21414, 512, V14_SHA, "v14"),
        ("generate_v15.py", 21515, 512, V15_SHA, "v15"))


class RepeatV16(unittest.TestCase):
    def test_pinned_and_committed(self):
        a = gen_v16()
        b = run_script("generate_v16.py", "--seed", SEED, "--count", COUNT).stdout
        self.assertEqual(a, b)
        self.assertEqual(hashlib.sha256(a).hexdigest(), SHA)
        self.assertEqual(ROWS_FILE.read_bytes(), a)
        d = json.loads(a)
        self.assertEqual((len(d["rows"]), len(d["programs"]), len(d["words"])), (ROWS, PROGRAMS, WORDS))

    def test_other_python(self):
        exes = [e for e in (shutil.which("python3.10"), shutil.which("python3.11"), shutil.which("python3.12")) if e]
        if not exes:
            self.skipTest("no python3.10 / 3.11 / 3.12 installed")
        for exe in exes:
            out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_v16.py"), "--seed", str(SEED), "--count",
                                  str(COUNT)], capture_output=True, check=True).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), SHA, exe)

    def test_python310_syntax(self):
        for f in FILES:
            ast.parse((ORACLE / f).read_text(encoding="utf-8"), filename=f, feature_version=(3, 10))

    def test_documented(self):
        for f in ("ORACLE.md", "HANDOFF.md"):
            text = (ORACLE / f).read_text(encoding="utf-8")
            self.assertIn(SHA, text, f)
            self.assertIn(f"{ROWS} rows", text, f)
            self.assertIn(f"{PROGRAMS} programs", text, f)
            self.assertIn(f"{WORDS} words", text, f)
            self.assertIn(f"--seed {SEED} --count {COUNT}", text, f)

    def test_seeds_and_prefix(self):
        self.assertNotEqual(gen_v16(SEED, 40), gen_v16(SEED + 1, 40))
        short = json.loads(gen_v16(SEED, 40))
        long = json.loads(gen_v16(SEED, COUNT))
        self.assertEqual(short["rows"], long["rows"][:len(short["rows"])])
        self.assertEqual(short["words"], long["words"])
        base = json.loads(gen_v16(SEED, 0))["rows"]
        self.assertEqual(len(short["rows"]) - len(base), 40)
        self.assertTrue(all(r["tag"] != "draw" for r in base))

    def test_earlier_outputs_unchanged(self):
        for gen, seed, count, sha, d in PINS:
            out = run_script(gen, "--seed", seed, "--count", count).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), sha, gen)
            self.assertEqual((ORACLE / d / "ops.json").read_bytes(), out, gen)

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1"), ("--seed", "1", "--count", "-1"),
                     ("--seed", str(2 ** 64), "--count", "1"), ("--seed", "1")):
            p = run_script("generate_v16.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
