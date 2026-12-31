"""oracle.v17.repeat: byte-identical regeneration with the recorded seed, the pinned hash and counts, the
committed oracle/v17/ops.json, python3.10 / 3.11 / 3.12 when installed, seeds and the drawn rows as a prefix,
bad arguments, the v0.13 / v0.14 / v0.15 / v0.16 outputs (and so the committed files the generators read)
unchanged, and Python 3.10 syntax for every v0.17 file."""
import ast
import hashlib
import json
import shutil
import subprocess
import unittest

from common_v17 import COUNT, ORACLE, ROWS_FILE, SEED, gen_v17, run_script
from test_v13_repeat import SHA as V13_SHA
from test_v14_repeat import SHA as V14_SHA
from test_v15_repeat import SHA as V15_SHA
from test_v16_repeat import SHA as V16_SHA

SHA = "38e6dc3123f195b1c46d0cc8f97134187d8c1295a01bf1f563a525fe6babdeab"
ROWS, PROGRAMS, WORDS = 2128, 2363, 44
FILES = ("v17_exact.py", "v17_encode.py", "generate_v17.py", "tests/v17_second.py", "tests/common_v17.py",
         "tests/test_v17_exact.py", "tests/test_v17_repeat.py", "tests/test_v17_coverage.py", "tests/test_v17_diff.py",
         "tests/test_v17_words.py", "v13_exact.py")
PINS = (("generate_v13.py", 21065, 1024, V13_SHA, "v13"), ("generate_v14.py", 21414, 512, V14_SHA, "v14"),
        ("generate_v15.py", 21515, 512, V15_SHA, "v15"), ("generate_v16.py", 21616, 512, V16_SHA, "v16"))


class RepeatV17(unittest.TestCase):
    def test_pinned_and_committed(self):
        a = gen_v17()
        b = run_script("generate_v17.py", "--seed", SEED, "--count", COUNT).stdout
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
            out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_v17.py"), "--seed", str(SEED), "--count",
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
        self.assertNotEqual(gen_v17(SEED, 40), gen_v17(SEED + 1, 40))
        short = json.loads(gen_v17(SEED, 40))
        long = json.loads(gen_v17(SEED, COUNT))
        self.assertEqual(short["rows"], long["rows"][:len(short["rows"])])
        self.assertEqual(short["words"], long["words"])
        base = json.loads(gen_v17(SEED, 0))["rows"]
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
            p = run_script("generate_v17.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
