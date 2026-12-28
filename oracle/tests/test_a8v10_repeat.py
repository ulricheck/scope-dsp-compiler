"""oracle.a8v10.repeat: byte-identical regeneration, the pinned hash, the
committed oracle/a8v10/rows.json equal to the generator output (also under
python3.11 / python3.12 when installed), seeds, prefix per kernel, bad
arguments; every older output (v1 to v10, 19 hashes, the A8 rows and the
A8 v0.9 rows) unchanged."""
import hashlib
import json
import shutil
import subprocess
import unittest

from common_a8v10 import COUNT, ORACLE, ROWS, gen
from common_v2 import run_script

SHA = "5589cdfcfb2e9d77ad4a4af560d04889ef64fd979f2b30b6ea2aaefcbe1c7fef"
A8V9_SHA = "e7b77a8a9244785ba0b3bed41d95bc9c813b163acf7aaef64e268128791b50b9"
PINNED_OLD = {
    ("generate.py",): "e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141",
    ("generate_v2.py", "--mode", "ssfr"): "1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14",
    ("generate_v2.py", "--mode", "kernel"): "5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a",
    ("generate_v3.py", "--mode", "ops"): "5cecf5a3549b4781e2fca718c85b97dd31aa56961e1dd3e9ae3b2149fd5c1927",
    ("generate_v3.py", "--mode", "kernels"): "2be4cd8f8c46e5feaf27b75a7586b1f700a6d36a9e7441778e66deb0ba6fcc37",
    ("generate_v4.py", "--mode", "ops"): "16f8a2689c64af6b8776721dba2888c71765d5064ee05c21a84b0e2cde6eb9dc",
    ("generate_v4.py", "--mode", "kernels"): "91ab443609c5682740e445f7e78176454e72931e0414619e8944b85d2639a3a1",
    ("generate_v5.py", "--mode", "ops"): "723ce5949d55254883831bcffee75f4282871bb7fe56919c70b35f1193183474",
    ("generate_v5.py", "--mode", "kernels"): "8018e41f783d739b3633307b4bb57f983b0f17145319dfd9c05bf90aed5a5b1d",
    ("generate_v6.py", "--mode", "ops"): "a05b382a07110e0739284b8cd9b0901da0bee2a178b4c575e07d2dcb86c6bfad",
    ("generate_v6.py", "--mode", "kernels"): "f561a0a00ebf2379f26b3cd4d709c39bcb3178bde6498614ffe9f42290ba4fcc",
    ("generate_v7.py", "--mode", "ops"): "e56aa39358d49a83a3e68469fbffcedd07975179e060c1d5d05386d94ace4bd3",
    ("generate_v7.py", "--mode", "kernels"): "d6e0ebe0072e39bf956a9828a7fb67154165ca2e8b3217bbbe228eba1d931486",
    ("generate_v8.py", "--mode", "ops"): "3d0cba3e1ea1cc66532f09b51ada00708a3f97d9df0a0e768b570b7593385b6e",
    ("generate_v8.py", "--mode", "kernels"): "f8a40694660b9eb36d6403e28c16c2e3d72c34debc25cb4ade08db700117b1f2",
    ("generate_v9.py", "--mode", "ops"): "eba8701ddf7cf1158a87dd78345297067d6339e2798341590484cdc850bf1df4",
    ("generate_v9.py", "--mode", "kernels"): "b072b355cfb42f56c19752bfc045ef867b087407a5fd4b5e456839a9af689cbf",
    ("generate_v10.py", "--mode", "ops"): "04b9a7e3a557ff83046d901b87bb46e961bd972eb9378f473887c0d89e482c8b",
    ("generate_v10.py", "--mode", "kernels"): "97d06a951deae7288088077e5643c19449e98a3bcb2973aeae3a0da50935ffc2",
}
A8_MANIFEST_SHA = "5b1c3a4fc9f2aa7d75623d41089703371f20b34995428eccd419eaf1b574fb36"


class RepeatA8V10(unittest.TestCase):
    def test_pinned_and_committed(self):
        a, b = gen(21065), gen(21065)
        self.assertEqual(a, b)
        self.assertEqual(hashlib.sha256(a).hexdigest(), SHA)
        self.assertEqual(ROWS.read_bytes(), a)
        p = run_script("generate_a8v10.py", "--seed", 21065, "--count", COUNT, "--check", ROWS, check=False)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_other_python(self):
        exes = [e for e in (shutil.which("python3.11"), shutil.which("python3.12")) if e]
        if not exes:
            self.skipTest("neither python3.11 nor python3.12 installed")
        for exe in exes:
            out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_a8v10.py"), "--seed", "21065", "--count",
                                  str(COUNT)], capture_output=True, check=True).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), SHA, exe)

    def test_documented_hash(self):
        for f in ("A8V10-SCHEMA.md", "HANDOFF.md"):
            self.assertIn(SHA, (ORACLE / f).read_text(encoding="utf-8"), f)

    def test_old_outputs_unchanged(self):
        for args, h in PINNED_OLD.items():
            out = run_script(args[0], "--seed", 21065, "--count", 1024, *args[1:]).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), h, args)

    def test_a8_rows_unchanged(self):
        man = (ORACLE / "a8" / "MANIFEST.sha256").read_bytes()
        self.assertEqual(hashlib.sha256(man).hexdigest(), A8_MANIFEST_SHA)
        p = run_script("generate_a8.py", "--seed", 21065, "--count", 150, "--check", ORACLE / "a8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a8v9_rows_unchanged(self):
        self.assertEqual(hashlib.sha256((ORACLE / "a8v9" / "rows.json").read_bytes()).hexdigest(), A8V9_SHA)
        out = run_script("generate_a8v9.py", "--seed", 21065, "--count", 160).stdout
        self.assertEqual(hashlib.sha256(out).hexdigest(), A8V9_SHA)

    def test_seeds_and_prefix(self):
        self.assertNotEqual(gen(21065, 40), gen(21066, 40))
        short = json.loads(gen(21065, 40))["rows"]
        long = json.loads(gen(21065))["rows"]
        for k in ("xorshift", "bitcrush", "field12", "flagrot"):
            a = [r for r in short if r["kernel"] == k]
            b = [r for r in long if r["kernel"] == k]
            self.assertEqual(a, b[:len(a)], k)
        rows = json.loads(gen(21065, 0))["rows"]
        self.assertTrue(rows and all(r["chain"].split(".")[1].startswith("e") for r in rows))
        self.assertEqual(len(rows), 557)

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1"), ("--seed", "1", "--count", "-1"),
                     ("--seed", str(2 ** 64), "--count", "1"), ("--seed", "1")):
            p = run_script("generate_a8v10.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
