"""oracle.repeat: determinism, count, format and fixed-row placement."""
import hashlib
import json
import re
import unittest

from common import ORACLE, ROOT, run_generate

# Canonical output hash, also recorded in oracle/ORACLE.md.
SHA_21065_1024 = "e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141"
HEX8 = re.compile(r"^[0-9a-f]{8}$")


def gen(seed, count):
    return run_generate("--seed", seed, "--count", count).stdout


class Repeat(unittest.TestCase):
    def test_byte_identical(self):
        a, b = gen(21065, 1024), gen(21065, 1024)
        self.assertEqual(a, b)
        self.assertEqual(hashlib.sha256(a).hexdigest(), SHA_21065_1024)

    def test_documented_hash(self):
        self.assertIn(SHA_21065_1024, (ORACLE / "ORACLE.md").read_text())

    def test_seed_changes_output(self):
        self.assertNotEqual(gen(21065, 64), gen(21066, 64))
        self.assertNotEqual(gen(0, 64), gen(1, 64))

    def test_prefix_stable(self):
        # Rows depend only on the seed: a shorter run is a prefix of a longer one.
        short = json.loads(gen(21065, 100))["rows"]
        long = json.loads(gen(21065, 1024))["rows"]
        self.assertEqual(short, long[:105])

    def test_count_and_format(self):
        fixed = json.loads((ROOT / "fixtures" / "gain.json").read_text())["rows"]
        for count in (0, 1, 7, 1024):
            out = gen(21065, count)
            self.assertTrue(out.endswith(b"]}\n"))
            data = json.loads(out)
            self.assertEqual(list(data), ["schema", "mode", "rows"])
            self.assertEqual(data["schema"], "lab.gain.v1")
            self.assertEqual(data["mode"], "synthetic-f32")
            self.assertEqual(len(data["rows"]), 5 + count)
            self.assertEqual(data["rows"][:5], fixed)
            for r in data["rows"]:
                self.assertEqual(len(r), 3)
                for h in r:
                    self.assertRegex(h, HEX8)

    def test_count_zero_is_fixture(self):
        out = gen(21065, 0)
        self.assertEqual(json.loads(out)["rows"], json.loads((ROOT / "fixtures" / "gain.json").read_text())["rows"])
        self.assertEqual(out, (ROOT / "fixtures" / "gain.json").read_bytes())

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1"), ("--seed", "1", "--count", "-1"),
                     ("--seed", str(2 ** 64), "--count", "1"), ("--seed", "x", "--count", "1"), ("--count", "1",)):
            p = run_generate(*args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
